#!/usr/bin/env python3
"""Turns the hardware renderer's programs (runtime/src/gs/gpu/hw.wgsl, blit.wgsl) into deko3d shaders (.dksh) and writes
runtime/src/gs/gpu/deko/dksh_table.cpp, which the build compiles in. The deko3d counterpart of scripts/wgsl_spirv.py.

  python scripts/wgsl_dksh.py [--naga path/to/naga] [--uam path/to/uam]

Two programs are needed, and neither speaks WGSL:

  naga  WGSL -> GLSL 450, one entry point at a time (naga-cli; the same program wgsl_spirv.py uses)
  uam   GLSL -> deko3d shader module, for the Tegra X1 (github.com/PalindromicBreadLoaf/uam, zlib licence; meson build:
        meson setup build && ninja -C build, then build/uam)

uam wants every uniform block, storage block, sampler and image to say its binding (`layout(binding = N)`), because that number is
the deko3d binding ID. naga does not write bindings, but it does name each block after the binding it came from
(`_group_0_binding_3_vs`), so this script puts the number back. deko3d allows 16 UBOs, 16 SSBOs, 32 samplers and 8 images per stage,
which is what the WebGPU bindings of these shaders already fit into.

naga is told `--keep-coordinate-space`. Without it, its GLSL writer adds the adjustment a *Vulkan* driver needs — it negates
gl_Position.y and rewrites z as `z * 2 - w`, so that WebGPU's 0..1 depth lands in Vulkan's -1..1. deko3d's depth is 0..1 like WebGPU's,
so that rewrite puts every vertex behind the near plane and nothing is drawn, with no error from anywhere: the first console run of the
triangle showed exactly that. The Y axis is the device's business instead (`DkDeviceFlags_OriginLowerLeft`), not the shader's.
"""

import argparse
import hashlib
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEKO_DIR = ROOT / "runtime" / "src" / "gs" / "gpu" / "deko"
SHADERS = [ROOT / "runtime" / "src" / "gs" / "gpu" / "hw.wgsl", ROOT / "runtime" / "src" / "gs" / "gpu" / "gs.wgsl",
           ROOT / "runtime" / "src" / "gs" / "gpu" / "blit.wgsl", ROOT / "runtime" / "src" / "gs" / "gpu" / "mako.wgsl",
           DEKO_DIR / "stage_draw.wgsl"]
OUT = DEKO_DIR / "dksh_table.cpp"

# entry point -> naga's extension (which picks the GLSL stage) and uam's name for the same stage
STAGES = {"vert": ("vert", "vert"), "frag": ("frag", "frag"), "comp": ("comp", "comp")}
# What the renderer draws with, and the memory moves it can do on the GPU, per shader file. hw_writeback_depth is the exception: it
# reads back through a textureLoad of a depth texture, which naga cannot write as GLSL at all ("not supported in GLSL"). The colour
# writeback next to it is a separate program and compiles, which is what matters: only the depth half of the writeback is missing.
WANTED = {
    "hw.wgsl": ("hw_vs", "hw_full_vs", "hw_fs", "hw_fs_single", "hw_fs_opaque", "hw_fs_single_opaque", "hw_fs_dec_opaque", "hw_fs_untex", "hw_fs_pass", "hw_fs_fail", "hw_fs_dec_pass", "hw_fs_dec_fail", "hw_load_depth", "hw_load_color", "hw_fs_img", "hw_fs_flat", "hw_fs_flat_pass", "hw_fs_img_near", "hw_fs_img_smooth", "hw_fs_img_index", "hw_fs_quick", "hw_fs_quick_test", "hw_fs_quick_pass", "hw_fs_quick_fail", "hw_fs_quick_tx", "hw_fs_quick_test_tx", "hw_fs_quick_pass_tx", "hw_fs_quick_fail_tx", "hw_fs_quick_memory", "hw_shift", "hw_writeback32", "hw_writeback", "hw_writeback_depth"),
    # the hardware path still uses these for video memory: uploads, the two halves of a local copy, CLUT loads, texture decoding, the
    # display (which is where the picture on the screen comes from), the snapshot and the resolve. `raster` is not needed: hw.wgsl draws
    # the triangles on this path.
    "gs.wgsl": ("upload", "copy_read", "copy_write", "load_clut", "display", "display_lines", "upload32", "upload8", "decode", "decode_lean", "snapshot", "resolve"),
    "blit.wgsl": ("vs", "fs", "fs_fast"),
    "mako.wgsl": ("mako_take", "vs_mako", "fs_mako"),
    "stage_draw.wgsl": ("triangle_vs", "triangle_fs"),
}
NOT_YET = ()
# The same programs with the unpacked textures read through the chip's texture units, which keep what they read near by, instead of straight
# from memory (texels(); PS2_DECODED_TEXTURE=0 on the console goes back to the plain ones). WGSL has no such reads: they are put in here.
TEXELS = {f"{n}_tx": n for n in ("hw_fs_quick", "hw_fs_quick_test", "hw_fs_quick_pass", "hw_fs_quick_fail")}
TEXELS_BINDING = 5
# the program of the other stage that wgsl2glsl makes a pipeline with (hw_vs or hw_fs when not named)
PARTNERS = {"hw_full_vs": "hw_load_depth", "hw_load_depth": "hw_full_vs", "vs": "fs", "fs": "vs", "fs_fast": "vs", "vs_mako": "fs_mako", "fs_mako": "vs_mako", "triangle_vs": "triangle_fs", "triangle_fs": "triangle_vs"}
# naga cannot write a depth texture read (textureLoad of texture_depth_2d) as GLSL, but deko3d can sample a depth image as a plain float
# texture, so these entries are compiled from a copy of the shader that declares the depth texture as texture_2d<f32> and takes .x
DEPTH_AS_FLOAT = ("hw_writeback_depth",)




def wgsl_hash(text: str) -> int:
    h = 1469598103934665603
    for b in text.replace("\r", "").encode("utf-8"):
        h ^= b
        h = (h * 1099511628211) & 0xFFFFFFFFFFFFFFFF
    return h


def entry_points(text: str) -> dict:
    """{name: stage} for every @vertex/@fragment/@compute function in a WGSL module."""
    found = {}
    for stage, name in re.findall(r"@(vertex|fragment|compute)\b[^\n]*\n\s*fn\s+(\w+)\s*\(", text):
        found[name] = {"vertex": "vert", "fragment": "frag", "compute": "comp"}[stage]
    return found


def bindings(text: str) -> dict:
    """{name: (group, binding)} for every @group(G) @binding(N) global in a WGSL module."""
    return {name: (int(g), int(n)) for g, n, name in re.findall(r"@group\((\d+)\)\s*@binding\((\d+)\)\s*var(?:<[^>]*>)?\s+(\w+)", text)}


def add_bindings(glsl: str, wgsl: str) -> str:
    """naga leaves the binding off each global; uam needs it, and it is the deko3d binding ID the pipeline must match."""
    out = []
    for line in glsl.splitlines():
        layout = re.match(r"\s*layout\(([^)]*)\)", line)
        # uniform and storage blocks, samplers and images: any of them, naga writes no binding:
        #   layout(std140) uniform Name { ... }   layout(std430) readonly buffer Name { ... }
        #   layout(rgba8) writeonly uniform image2D Name;   layout(...) uniform sampler2D Name;
        if layout and "binding" not in layout.group(1) and re.search(r"\b(uniform|buffer)\s", line):
            found = re.search(r"_group_\d+_binding_(\d+)", line)
            if not found:
                sys.exit(f"naga wrote a global this script cannot give a binding to:\n{line}")
            line = line[:layout.start(1)] + f"{layout.group(1)}, binding = {found.group(1)}" + line[layout.end(1):]
        elif re.match(r"\s*uniform\s+\w*(sampler|image)\w*", line) and "layout(" not in line:
            # a sampler or image, which naga writes with no layout at all: uam still needs the binding, and it is the same number
            found = re.search(r"_group_\d+_binding_(\d+)", line)
            if not found:
                sys.exit(f"naga wrote a sampler or image this script cannot give a binding to:\n{line}")
            line = f"layout(binding = {found.group(1)}) " + line.lstrip()
        elif re.search(r"\b(sampler\w*|image\w*)\b", line) and "binding" not in line:
            # a global of a kind this script does not know how to bind: guessing would be worse than stopping
            sys.exit(f"naga wrote a global this script cannot give a binding to:\n{line}")
        out.append(line)
    used = set(re.findall(r"_group_\d+_binding_(\d+)", glsl))
    known = {str(n) for _, n in bindings(wgsl).values()}
    if used - known:
        sys.exit(f"naga used bindings this shader does not declare: {', '.join(sorted(used - known))}")
    # each number is the one in the shader: a wrong one compiles, and on the console the program then writes to whatever another left there
    for line in out:
        if re.match(r"\s*(layout\([^)]*\) )?.*\b(uniform|buffer)\s", line) and "_group_" in line:
            want = re.search(r"_group_\d+_binding_(\d+)", line).group(1)
            got = re.search(r"^\s*layout\([^)]*\bbinding = (\d+)", line)
            if not got or got.group(1) != want or line.count("binding = ") != 1:
                sys.exit(f"this global should have binding {want}:\n{line}")
    return "\n".join(out) + "\n"


def single_exit(glsl: str) -> str:
    """main() calls the body, so that its early returns are lowered before code generation: a return in the middle of main itself
    becomes the Maxwell instructions PRET/RET, which Ryujinx's shader translator lacks (the program then draws nothing there)."""
    if glsl.count("void main()") != 1:
        sys.exit("expected exactly one main() in naga's output")
    return glsl.replace("void main()", "void ps2_body()") + "\nvoid main() {\n    ps2_body();\n}\n"


LEAN = set(os.environ.get("DKSH_LEAN", "fetch,linear,once").split(","))


def lean(glsl: str, stage: str) -> str:
    """The same program without what naga and uam add for nothing:
    fetch: naga asks for the picture's size and levels around every texel it fetches (two more texture operations each). Every program here
    keeps its coordinates inside the picture itself, and the chip gives zeros outside it.
    linear: every corner has w = 1, so an interpolation with perspective is a plain one with a division and a product around it.
    once: uam interpolates an input again wherever it is named in another branch, up to 150 times in the general programs; behind a change of
    type and back, which costs nothing, each is read once at the start."""
    if "fetch" in LEAN:
        glsl = re.sub(r"\(0 < textureQueryLevels\((\w+)\) && all\(lessThan\((.+?), textureSize\(\1, 0\)\)\) \? (texelFetch\(\1, \2, 0\)) : vec4\(0\.0\)\)", r"\3", glsl)
        if "textureQueryLevels" in glsl:
            sys.exit("naga's check around a texel fetch looks different now: update lean() in this script")
    if "linear" in LEAN:
        glsl = re.sub(r"^(layout\([^)]*\) )smooth ((?:in|out) )", r"\1noperspective \2", glsl, flags=re.M)
    if "once" in LEAN and stage == "frag":
        types = {name: kind for kind, name in re.findall(r"^layout\([^)]*\) \w+ in (\w+) (\w+);", glsl, re.M)}
        head, body = glsl.split("void ps2_body()", 1)
        for name, kind in types.items():
            body = re.sub(rf"\b{name}\b", f"max({name}, 0u)" if kind[0] == "u" else f"max({name}, -3.0e38)", body)
        glsl = head + "void ps2_body()" + body
    return glsl


def texels(glsl: str, entry: str) -> str:
    """The storage buffer `decoded` (binding 6) as a buffer texture (texture binding TEXELS_BINDING, Kind::texels in wgpu_deko.cpp)."""
    glsl, blocks = re.subn(r"layout\(std430, binding = 6\) readonly buffer \w+ \{ uint \w+\[\]; \};", f"layout(binding = {TEXELS_BINDING}) uniform usamplerBuffer decoded_texels;", glsl)
    glsl, reads = re.subn(r"_group_0_binding_6_fs\[([^\[\]]*)\]", r"texelFetch(decoded_texels, int(\1)).x", glsl)
    if blocks != 1 or not reads or "_binding_6_" in glsl:
        sys.exit(f"{entry}: the reads of the unpacked textures look different now: update texels() in this script")
    return glsl


def add_waits(data: bytes, entry: str) -> bytes:
    """Every integer multiplication IMAD / IMUL gets the barrier uam 1.1.0 leaves out. The chip takes a varying time for these two, so what
    uses the result has to wait for a barrier; uam takes them for quick ones and lets the next instructions go on after six cycles. The late
    result then lands in a register that is already something else: in `upload` in the upper half of an address, and the console's graphics
    chip stopped at the first upload pixel by pixel (another game, 2026-12-23). No emulator shows it. The instruction puts down a barrier no
    other instruction of the program uses, and the next one waits for it."""
    q = list(struct.unpack(f"<{len(data) // 8}Q", data[:len(data) // 8 * 8]))
    first = struct.unpack_from("<I", data, 8)[0] // 8  # the control part comes first
    end = first + struct.unpack_from("<I", data, 12)[0] // 8

    def fit(at):  # how much looks like: one control word (small), three instructions (not small)
        r = range(at, end - 3, 4)
        return sum(q[i] >> 52 < 8 and q[i + 1] >> 52 >= 8 for i in r) / max(len(r), 1)
    start = max(range(first, first + 28), key=lambda at: (round(fit(at), 2), -at))
    if fit(start) < max(fit(at) for at in range(first, first + 28) if (at - start) % 4) + 0.2:  # one place in four must stand out
        sys.exit(f"{entry}: where do its instructions begin?")
    places = [(i, k) for i in range(start, end - 3, 4) for k in range(3)]
    control = lambda n: q[places[n][0]] >> 21 * places[n][1] & 0x1FFFFF

    def put(n, value):
        i, k = places[n]
        q[i] = q[i] & ~(0x1FFFFF << 21 * k) | value << 21 * k
    code = [q[i + 1 + k] for i, k in places]
    last = max(n for n, v in enumerate(code) if v >> 52 == 0xE30)  # EXIT
    slow = [n for n in range(last) if code[n] >> 48 & 0xFF80 in (0x5A00, 0x4A00, 0x5200) or code[n] >> 48 & 0xFE80 == 0x3400 or code[n] >> 48 & 0xFEF8 in (0x5C38, 0x4C38, 0x3838)]
    slow = [n for n in slow if control(n) >> 5 & 7 == 7]
    if not slow:
        return data
    used = {control(n) >> shift & 7 for n in range(last) for shift in (5, 8)}
    free = [b for b in range(6) if b not in used]
    if not free:
        sys.exit(f"{entry}: a multiplication without a barrier, and no barrier is free")
    for n in slow:
        c = control(n)
        put(n, c & ~0xFF | max(c & 15, 2) | free[0] << 5)  # two cycles at least until a barrier counts, not issued together with the next
        put(n + 1, control(n + 1) | 1 << 11 + free[0])
    print(f"  {entry}: {len(slow)} multiplication(s) given the barrier uam leaves out")
    return struct.pack(f"<{len(q)}Q", *q) + data[len(q) * 8:]


def compile_program(naga, uam, wgsl_path: Path, wgsl_text: str, entry: str, stage: str, tmp: str):
    ext, uam_stage = STAGES[stage]
    glsl = Path(tmp) / f"{entry}.{ext}"
    dksh = Path(tmp) / f"{entry}.dksh"
    out, entry = entry, TEXELS.get(entry, entry)
    if "wgsl2glsl" in Path(naga).name:  # wgpu-native's own naga (scripts/wgsl2glsl.cpp), for a PC without naga-cli
        r = subprocess.run([naga, str(wgsl_path), entry, stage, str(glsl), PARTNERS.get(entry, "hw_fs" if stage == "vert" else "hw_vs")], capture_output=True, text=True)
        if glsl.is_file():  # it numbers the bindings on its own; add_bindings gives them the shader's numbers
            text = re.sub(r", ?binding = \d+(?=[,)])", "", glsl.read_text(encoding="utf-8"))  # layout(std430, binding = 3)
            text = re.sub(r"layout\(binding = \d+, ?", "layout(", text)  # layout(binding = 0,rgba8), an image that is written
            glsl.write_text(re.sub(r"layout\(binding = \d+\) ", "", text), encoding="utf-8", newline="\n")
    else:
        r = subprocess.run([naga, "--profile", "core450", "--keep-coordinate-space", "--entry-point", entry, str(wgsl_path), str(glsl)],
                           capture_output=True, text=True)
    if r.returncode != 0 or not glsl.is_file():
        sys.exit(f"naga failed on {wgsl_path.name}:{entry}:\n{r.stdout}{r.stderr}")
    done = lean(single_exit(add_bindings(glsl.read_text(encoding="utf-8"), wgsl_text)), stage)
    glsl.write_text(texels(done, out) if out != entry else done, encoding="utf-8", newline="\n")
    r = subprocess.run([uam, str(glsl), "-s", uam_stage, "-o", str(dksh)], capture_output=True, text=True)
    if r.returncode != 0 or not dksh.is_file():
        sys.exit(f"uam failed on {wgsl_path.name}:{entry}:\n{r.stdout}{r.stderr}")
    data = add_waits(dksh.read_bytes(), entry)
    if len(data) < 16 or len(data) % 4:
        sys.exit(f"uam's output for {entry} is not a deko3d shader module ({len(data)} bytes)")
    return [int.from_bytes(data[i:i + 4], "little") for i in range(0, len(data), 4)]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--naga", default=os.environ.get("NAGA", "naga"), help="the naga program (naga-cli)")
    parser.add_argument("--uam", default=os.environ.get("UAM", "uam"), help="the uam program (deko3d's shader compiler)")
    parser.add_argument("--only", help="compile only these programs (names with commas); the others stay as they are in the table now, for when their source did not change")
    parser.add_argument("--keep", help="also leave every program's GLSL and .dksh in this folder")
    args = parser.parse_args()
    naga = shutil.which(args.naga) or args.naga
    uam = shutil.which(args.uam) or args.uam

    programs = []  # (name, stage, words)
    only = set(args.only.split(",")) if args.only else None
    current = {}  # the programs in the table now
    if only:
        text = OUT.read_text(encoding="utf-8")
        words_of = {n: [int(x, 16) for x in re.findall(r"0x[0-9a-f]+", body)] for n, body in re.findall(r"kProgram(\d+)\[\] = \{(.*?)\};", text, re.S)}
        current = {name: words_of[n] for name, n in re.findall(r'\{"(\w+)", \w+, kProgram(\d+),', text)}
    hashes = []
    with tempfile.TemporaryDirectory() as tmp:
        if args.keep:
            tmp = args.keep
            Path(tmp).mkdir(parents=True, exist_ok=True)
        for path in SHADERS:
            text = path.read_text(encoding="utf-8")
            hashes.append((path, hashlib.sha256(text.replace("\r", "").encode("utf-8")).hexdigest()))
            stages = entry_points(text)
            stages.update({n: stages[base] for n, base in TEXELS.items() if base in stages})
            for entry in WANTED[path.name]:
                if entry not in stages:
                    sys.exit(f"{path.name} no longer has {entry}: update WANTED in this script")
                if only and entry not in only:
                    programs.append((entry, stages[entry], current[entry]))
                    continue
                src_path, src_text = path, text
                if entry in DEPTH_AS_FLOAT:
                    src_text = text.replace("texture_depth_2d", "texture_2d<f32>").replace("textureLoad(depth_in, vec2<i32>(xy), 0)", "textureLoad(depth_in, vec2<i32>(xy), 0).x")
                    src_path = Path(tmp) / path.name
                    src_path.write_text(src_text, encoding="utf-8", newline="\n")
                words = compile_program(naga, uam, src_path, src_text, entry, stages[entry], tmp)
                programs.append((entry, stages[entry], words))
                print(f"{path.name}:{entry} ({stages[entry]}): {len(words) * 4} bytes")
            for entry in sorted(stages):
                if entry not in WANTED[path.name]:
                    print(f"{path.name}:{entry} ({stages[entry]}): not compiled"
                          f"{' (see NOT_YET)' if entry in NOT_YET else ''}")

    lines = [
        "// Made by scripts/wgsl_dksh.py from " + ", ".join(p.name for p in SHADERS) +
        ": do not edit, run the script again after changing them.",
        *(f"// {path.name} sha256 {sha}" for path, sha in hashes),
        '#include "dksh.hpp"',
        "",
        "#include <cstring>",
        "",
        "namespace ps2::gs::gpu::deko {",
        "",
        "namespace {",
    ]
    for n, (_, _, words) in enumerate(programs):
        # deko3d reads a module's control block from this address: keep it aligned like the file format's own sections
        lines.append(f"alignas(256) const std::uint32_t kProgram{n}[] = {{")
        for i in range(0, len(words), 12):
            lines.append("    " + ", ".join(f"0x{w:08x}" for w in words[i:i + 12]) + ",")
        lines.append("};")
    lines += ["}  // namespace", "", "const DkshProgram kDkshPrograms[] = {"]
    for n, (name, stage, words) in enumerate(programs):
        lines.append(f'    {{"{name}", DkshStage_{stage.capitalize()}, kProgram{n}, sizeof kProgram{n} / 4}},')
    lines += ["};", "const std::size_t kDkshProgramCount = sizeof kDkshPrograms / sizeof kDkshPrograms[0];", "",
              "const DkshProgram *dksh_program(const char *name) {",
              "    for (std::size_t i = 0; i < kDkshProgramCount; ++i)",
              "        if (std::strcmp(kDkshPrograms[i].name, name) == 0) return &kDkshPrograms[i];",
              "    return nullptr;",
              "}",
              "", "}  // namespace ps2::gs::gpu::deko", ""]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
