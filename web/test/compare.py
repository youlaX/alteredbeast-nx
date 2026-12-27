"""The page's folder against the PC: compare.py PAGE_FOLDER PC_PROGRAM.elf DISC.iso   (serve.py keeps only the disc's SHA-256)"""
import hashlib, struct, sys
from pathlib import Path
home = Path(sys.argv[1]) / "switch/ABEAST"
nro, elf = (home / "ABEAST.nro").read_bytes(), Path(sys.argv[2]).read_bytes()
size, bss = struct.unpack_from("<I", nro, 0x18)[0], struct.unpack_from("<I", nro, 0x38)[0]
assert nro[:0x18][0x10:0x14] == b"NRO0" and nro[size:size + 4] == b"ASET"
at, count = struct.unpack_from("<Q", elf, 0x20)[0], struct.unpack_from("<H", elf, 0x38)[0]
load = [struct.unpack_from("<QQQQQ", elf, at + i * 56 + 8) for i in range(count) if struct.unpack_from("<I", elf, at + i * 56)[0] == 1]
bad = 0
for i, (name, (offset, address, _, filled, memory)) in enumerate(zip(("code", "read-only data", "data"), load)):
    a, n = struct.unpack_from("<II", nro, 0x20 + i * 8)
    x, y = bytearray(nro[a:a + filled]), bytearray(elf[offset:offset + filled])
    if i == 0: x[:0x80] = y[:0x80] = bytes(0x80)  # the NRO's own head
    diff = [k for k in range(filled) if x[k] != y[k]] if x != y else []
    where = f", {len(diff)} bytes differ from {diff[0]:#x} to {diff[-1]:#x}" if diff else ""
    print(f"{name:15} {filled} bytes at {address:#x}", "same" if a == address and not diff else f"at {a:#x}{where}")
    bad += a != address or len(diff) > 20  # the build id is 20 bytes
h = hashlib.sha256()
with open(sys.argv[3], "rb") as f:
    while part := f.read(1 << 24): h.update(part)
same = (home / "disc.sha256").read_text() == h.hexdigest()
print("disc", "same" if same else "DIFFERENT")
print("others:", {p.relative_to(home).as_posix(): p.stat().st_size for p in home.rglob("*") if p.is_file()})
sys.exit(bool(bad) or not same)
