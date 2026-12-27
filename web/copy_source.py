#!/usr/bin/env python3
"""For whoever publishes the website: source/ from the port's own folder.   copy_source.py <the port's folder> [OLD=NEW ...]

Only files git knows there are taken, without the parts that have nothing to do with this game or the Switch.
OLD=NEW replaces a word in them."""
import re
import shutil
import subprocess
import sys
from pathlib import Path

port, out = Path(sys.argv[1]).resolve(), Path(__file__).resolve().parent.parent / "source"
KEEP = ("CMakeLists.txt", "LICENSE", "cmake", "host", "recomp", "runtime", "scripts", "tests", "tools", "docs", "web")
LEAVE = re.compile(r"^docs/handoff/|hctp\.profdata|oni3|switch_clang/update\.sh|\.(nro|elf|iso|bin|jpg|png)$")
files = subprocess.run(["git", "-C", str(port), "ls-files", "-z", "--", *KEEP], check=True, capture_output=True).stdout.decode().split("\0")
own = {"README.md", "art"}
for p in out.iterdir():
    if p.name not in own:
        shutil.rmtree(p) if p.is_dir() else p.unlink()
n = 0
for f in filter(None, files):
    if LEAVE.search(f):
        continue
    data = (port / f).read_bytes()
    if not f.startswith("tests/"):
        for change in sys.argv[2:]:
            data = data.replace(*(w.encode() for w in change.split("=")))
    (out / f).parent.mkdir(parents=True, exist_ok=True)
    (out / f).write_bytes(data)
    n += 1
print(n, "files")
