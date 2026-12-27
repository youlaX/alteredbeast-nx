#!/usr/bin/env python3
"""For whoever publishes the website: everything the page needs to build the game, except what comes from the player's disc.

    make_kit.py <the port's folder, with a finished Switch build> <LLVM 19 bin folder> <profile for clang 19> <out folder>

It takes the inputs of the PC build's link, leaves out every object made from the game, strips debug data, and adds the headers
the game's code is compiled with. It stops if anything made from the game is left. The page's version of the program is linked here
too when objects of the game are given with --objects FOLDER (to compare the page's result with).
"""
import argparse
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

GAME = "ABEAST"
DISC_PROGRAM = "SLES_530.24"
NATIVE = {0x003EDB08: "idle_server(c)", 0x00193884: "copy32(c)", 0x001938EC: "copy_bytes(c)"}  # scripts/native_functions.py


def run(*cmd, **kw):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, **kw)
    if r.returncode:
        sys.exit(f"{cmd[0]} stopped with {r.returncode}:\n{(r.stdout + r.stderr)[:4000]}")
    return r.stdout


def write_kit(path, info, files):
    """A JSON index, then the data, gzip over all of it. Equal files are stored once."""
    data, where, index = io.BytesIO(), {}, {}
    for name, d in files.items():
        digest = hashlib.sha256(d).digest()
        if digest not in where:
            where[digest] = [data.tell(), len(d)]
            data.write(d)
        index[name] = where[digest]
    head = json.dumps(dict(info, files=index), separators=(",", ":")).encode()
    whole = struct.pack("<I", len(head)) + head + data.getvalue()
    path.write_bytes(gzip.compress(whole, 9, mtime=0))
    print(f"{path.name}: {len(whole) >> 20} MB, {path.stat().st_size / 1048576:.1f} MB packed")


def no_game_bytes(files, program, count=2000):
    """Names can mislead: look for pieces of the game itself, spread over its whole program."""
    data, step, found, tried = b"".join(files), len(program) // (count * 2), [], 0
    for at in range(0x1000, len(program) - 32, step):
        piece = program[at:at + 32]
        if len(set(piece)) < 14:  # padding and tables of small numbers are everywhere
            continue
        tried += 1
        if piece in data:
            found.append(at)
    print(f"{tried} pieces of the game looked for, {len(found)} found")
    if found or tried < count // 4:
        sys.exit(f"this kit has game data in it: {[hex(a) for a in found[:8]]}")


def vector_programs(port, program):
    """The programs the game loads into the vector units, as places in the game's own program. No byte of them is stored here."""
    folder, out = port / f"games/{GAME}/vu1", []
    if list((port / f"games/{GAME}/vu0").glob("*.bin")):
        sys.exit("VU0 programs are not handled")
    def rest(b, pieces):  # what the pieces leave out
        b = bytearray(b)
        for to, n, _ in pieces:
            b[to:to + n] = bytes(n)
        return b

    seen, known = [], {}
    recordings = sorted(folder.glob("*.bin"), key=lambda p: (p.stat().st_mtime_ns, p.name))
    times = {t: i for i, t in enumerate(sorted({p.stat().st_mtime_ns for p in recordings}))}
    for p in recordings:
        b, i, pieces = p.read_bytes(), 0, []
        again = next((q for q in seen if all(b[to:to + n] == program[at:at + n] for to, n, at in q) and not any(rest(b, q))), None)
        if again:  # the same code from another start
            out.append([p.stem, times[p.stat().st_mtime_ns], again])
            continue
        while i < len(b):
            if not any(b[i:i + 8]):
                i += 8
                continue
            best, at = (0, 0), -1
            for q in known.get(b[i:i + 16], ()):  # where it was found before
                if b[i:i + 512] == program[q:q + 512]:
                    at = q
                    break
            if at < 0:
                at = program.find(b[i:i + 16])
            while at >= 0 and best[0] < 2048:
                n = 16
                while i + n < len(b) and at + n < len(program) and b[i + n] == program[at + n]:
                    n += 1
                best = max(best, (n, -at))
                at = program.find(b[i:i + 16], at + 1)
            n = best[0] & ~7
            if n < 16:
                sys.exit(f"{p.name}: a piece at {i:#x} is not in the game's program")
            pieces.append([i, n, -best[1]])
            known.setdefault(b[i:i + 16], set()).add(-best[1])
            i += n
        made = bytearray(len(b))
        for to, n, at in pieces:
            made[to:to + n] = program[at:at + n]
        if bytes(made) != b:
            sys.exit(f"{p.name}: not the same when put together again")
        seen.append(pieces)
        out.append([p.stem, times[p.stat().st_mtime_ns], pieces])  # the order of recording decides the order in the output
    return dict(programs=out, hops=(folder / "hops.txt").read_text())


def make(port, llvm, profile, objects):
    build, gen = port / "build/switch-deko", port / f"generated/{GAME}"
    link = (build / "CMakeFiles/ps2run.dir/link.txt").read_text().replace("/opt/devkitpro/", "C:/devkitPro/")
    link = re.sub(r"(?<![\w:])/([a-z])/", lambda m: m[1].upper() + ":/", link)
    dkp = Path("C:/devkitPro")
    env = dict(os.environ, DEVKITPRO="C:/devkitPro")
    sdk = Path(re.search(r"\S+/portlibs/switch/lib/libvulkan\.a", link)[0]).parents[3]
    roots = {port.resolve().as_posix() + "/": "/w/", dkp.as_posix() + "/": "/t/", sdk.as_posix() + "/": "/n/"}
    kit, began = {}, time.monotonic()

    def web(path):  # this PC's paths as the page's
        text = path.replace("\\", "/")
        for root, short in roots.items():
            text = re.sub(re.escape(root), short, text, flags=re.I)
        if re.search(r"(?<![A-Za-z])[A-Za-z]:/", text):
            sys.exit(f"still a PC path: {text}")
        return text

    # 1. The link: the PC build's own command, for lld, which writes down every file it opens.
    parts = link.split()
    dry = subprocess.run([parts[0], "-###", *parts[1:]], cwd=build, env=env, capture_output=True, text=True).stderr
    line = next(l for l in dry.splitlines() if "collect2" in l)
    words = [(a or b).replace("\\\\", "/") for a, b in re.findall(r'"([^"]*)"|(\S+)', line)][1:]
    (port / "build/web").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=port / "build/web") as tmp:
        tmp = Path(tmp)
        roots = {tmp.as_posix() + "/": "/w/link/", **roots}
        script = (dkp / "libnx/switch.ld").read_text().replace("\r", "")
        for old, new in (("dyn    PT_DYNAMIC;\n", "dyn    PT_DYNAMIC;\n\ttls    PT_TLS;\n"), ("*(.relr.*)", "*(.relr.dyn)"),
                         (".gnu.linkonce.td.*)\n\t\t. = ALIGN(8);\n\t} :data", ".gnu.linkonce.td.*)\n\t\t. = ALIGN(8);\n\t} :data :tls"),
                         ("*(.tcommon)\n\t\t. = ALIGN(8);\n\t} :data", "*(.tcommon)\n\t\t. = ALIGN(8);\n\t} :data :tls"),
                         ("ALIGNOF(.tbss))) :", "ALIGNOF(.tbss))) (TYPE=SHT_NOBITS) :")):
            if script.count(old) != 1:
                sys.exit(f"libnx's switch.ld has changed: {old!r}")
            script = script.replace(old, new)
        (tmp / "switch-lld.ld").write_text(script, newline="\n")
        (tmp / "name.s").write_text('.section .nx-module-name,"a"\n.word 0\n.word 6\n.asciz "ps2run"\n')  # ld's --nx-module-name
        run(llvm / "clang++.exe", "--target=aarch64-none-elf", "-c", tmp / "name.s", "-o", tmp / "nx_module_name.o")
        args, skip = ["--strip-debug", "-m", "aarch64elf", "--script", (tmp / "switch-lld.ld").as_posix()], False
        after_start = False
        for i, a in enumerate(words):
            if skip:
                skip = False
                continue
            if a in ("-plugin", "-T", "-o"):
                skip = True
            elif re.match(r"-plugin-opt|--sysroot|-EL$|-X$|-maarch64elf|--spare-dynamic-tags|--nx-module-name", a):
                pass
            elif a == "-z" and words[i + 1] == "nodynamic-undefined-weak":
                skip = True
            elif a.startswith("--require-defined="):
                args += [f"--undefined={a.split('=')[1]}", (tmp / "nx_module_name.o").as_posix()]
            elif a == "libps2game.a":
                args.append("@game@")
            elif a.startswith("-L"):
                p = os.path.normpath(a[2:]).replace("\\", "/")
                if os.path.isdir(p):
                    args += ["-L", p]
            elif re.search(r"\.(o|a)$", a):
                args.append(os.path.normpath(a if ":" in a else str(build / a)).replace("\\", "/"))
            else:
                args.append(a)
        real = [x for a in args for x in ([a] if a != "@game@" else ["--start-lib", *sorted(p.as_posix() for p in objects.glob("*.o")), "--end-lib"])]
        elf = port / "build/web/ps2run.elf"
        rsp = tmp / "args.rsp"
        rsp.write_text("\n".join(f'"{a}"' for a in [*real, "-o", elf.as_posix()]))
        print(run(llvm / "ld.lld.exe", f"@{rsp}", f"--reproduce={tmp / 'r.tar'}", f"--print-archive-stats={tmp / 'stats.txt'}").strip()[:2000])
        # Libraries the link takes nothing from are not needed.
        taken = {}
        for l in (tmp / "stats.txt").read_text().splitlines()[1:]:
            _, count, name = l.split("\t")
            name = name.replace("\\", "/").lower()
            taken[name] = taken.get(name, 0) + int(count)
        unused = {n for n, count in taken.items() if not count}
        print("taken:", {n.rsplit("/", 1)[1]: c for n, c in taken.items() if c})
        print("not used:", sorted(u.rsplit("/", 1)[1] for u in unused))
        plain = lambda p: p.replace(":", "", 1)  # lld writes G:/x as G/x
        made = plain(objects.resolve().as_posix()) + "/"
        with tarfile.open(tmp / "r.tar") as tar:
            tar.extractall(tmp / "r", members=[m for m in tar if made.lower() not in m.name.lower() and "args.rsp" not in m.name], filter="data")
        top = tmp / "r/r"
        for p in sorted(top.rglob("*")):
            if not p.is_file() or p.suffix not in (".o", ".a", ".ld"):
                continue
            path = re.sub(r"^([A-Za-z])/", r"\1:/", p.relative_to(top).as_posix())
            if p.suffix != ".ld":
                run(llvm / "llvm-objcopy.exe", "--strip-debug", p)
            if p.suffix == ".a" and re.search(r"^(unit_|vu[01]_|table\.)", run(llvm / "llvm-ar.exe", "t", p), re.M):
                sys.exit(f"objects of the game in {path}")
            if path.lower() in unused:
                continue
            kit[web(path)] = p.read_bytes()
        args = [a for a in args if a.lower() not in unused and not (a.startswith("-l") and not any(n.endswith(f"/lib{a[2:]}.a") for n in kit))]
        link_args = [a if a == "@game@" or "/" not in a else web(a) for a in args]
        dirs = {name.rsplit("/", 1)[0] for name in kit}
        link_args = [a for i, a in enumerate(link_args) if not (a == "-L" and link_args[i + 1] not in dirs) and not (i and link_args[i - 1] == "-L" and a not in dirs)]

    print(f"linked and packed, {time.monotonic() - began:.0f} s")
    # 2. How the game's code is compiled, and the headers it includes.
    text = (port / "scripts/switch_clang/clangsw.sh").read_text().replace("\\\n", " ").replace('"$W', '"' + port.resolve().as_posix())
    flags = [a.replace('"', "") for a in re.search(r'--no-default-config (.*) "\$@"', text)[1].split()] + ["-w", "-I", (gen).resolve().as_posix()]
    nosticky = run(sys.executable, "-I", port / "scripts/vu0_sticky.py", gen).split()
    headers = set()
    samples = [*sorted(gen.glob("unit_*.cpp"))[:12], *[p for p in gen.glob("unit_*.cpp") if "native_loops.hpp" in p.read_text()], *sorted(gen.glob("vu*.cpp")), gen / "table.cpp"]
    with ThreadPoolExecutor(8) as pool:
        lists = list(pool.map(lambda f: run(llvm / "clang++.exe", *flags, "-M", f), samples))
    for found in lists:
        for h in found.replace("\\\n", " ").replace("\\ ", "\0").split()[2:]:
            p = Path(h.replace("\0", " ")).resolve()
            if p.parent != gen.resolve():
                headers.add(p.as_posix())
    own = [h for h in headers if "/lib/clang/" in h.lower()]
    for h in sorted(headers):
        kit["/clang/include/" + h.split("/include/")[-1] if h in own else web(h)] = Path(h).read_bytes()
    kit["/w/game.profdata"] = profile.read_bytes()
    kit["/in/entries.txt"] = (port / f"games/{GAME}/entries.txt").read_bytes().replace(b"\r", b"")

    print(f"headers, {time.monotonic() - began:.0f} s")
    # 3. The parts of the finished folder that do not come from the disc.
    kit["/nro/nacp"] = (build / "ps2run.nacp").read_bytes()
    program = (port / f"games/{GAME}/disc/{DISC_PROGRAM}").read_bytes()
    no_game_bytes([d for n, d in kit.items() if not n.startswith("/n/")], program)
    no_game_bytes([d for n, d in kit.items() if n.startswith("/n/")], program, 250)  # Mesa, as others built it: large, and slow to search
    for name in kit:
        if re.search(r"/generated/|/unit_|/vu[01]_|libps2game", name):
            sys.exit(f"{name} must not be in a kit")
    for word in (os.environ.get("USERNAME", "?"), "Users/"):
        hit = [n for n, d in kit.items() if word.encode() in d and not n.startswith(("/t/", "/n/"))]
        if hit:
            sys.exit(f"{word} is written in {hit[:5]}")
    info = dict(program=dict(name=DISC_PROGRAM, size=len(program), sha256=hashlib.sha256(program).hexdigest()), link=link_args,
                flags=[web(a) if "/" in a else a for a in flags], nosticky=[Path(p).name for p in nosticky],
                native={f"{k:08X}": v for k, v in NATIVE.items()}, vu=vector_programs(port, program))
    print(f"all, {time.monotonic() - began:.0f} s")
    print(f"{len(kit)} files, {len(headers)} headers, {len(link_args)} link arguments, {len(info['vu']['programs'])} vector programs")
    return info, kit


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    for n in ("port", "llvm", "profile", "out"):
        a.add_argument(n, type=Path)
    a.add_argument("--objects", type=Path, required=True)
    a = a.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    write_kit(a.out / "alteredbeast.kit", *make(a.port.resolve(), a.llvm.resolve(), a.profile, a.objects.resolve()))
    (a.out / "manifest.json").write_text(json.dumps({p.name: p.stat().st_size for p in sorted(a.out.iterdir()) if p.suffix in (".gz", ".kit")}))
