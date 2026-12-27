#!/usr/bin/env python3
"""The recorded profile (clang 23) for clang 19.   profile19.py <port> <LLVM 19 bin> <clang 23 bin> <out.profdata>

Both versions count the same things in a function, but the check number ("hash") they store with the counts differs, and clang ignores
counts with another number. This asks both compilers for their numbers of every function of the game, and writes clang 19's into the
profile. Only the game's functions are kept: names like f_00123456 and how often each part ran."""
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

port, old, new = (Path(a).resolve() for a in sys.argv[1:4])
gen, work = port / "generated/ABEAST", port / "build/web"
W = port.as_posix()
text = (port / "scripts/switch_clang/clangsw.sh").read_text().replace("\\\n", " ").replace('"$W', '"' + W)
flags = [a.replace('"', "") for a in re.search(r'--no-default-config (.*) "\$@"', text)[1].split()]
COUNT = re.compile(r'@"?__profn_([^,"]+)"?, i64 (-?\d+), i32 (\d+)')


def numbers(job):
    folder, f = job
    p = subprocess.Popen([str(folder / "clang++.exe"), "--no-default-config", *flags, "-w", "-I", gen.as_posix(), "-fprofile-instr-generate", "-S", "-emit-llvm",
                          "-Xclang", "-disable-llvm-passes", str(f), "-o", "-"], stdout=subprocess.PIPE, text=True)
    found = {m[1]: (int(m[2]) & (1 << 64) - 1, int(m[3])) for line in p.stdout if "llvm.instrprof.increment" in line and (m := COUNT.search(line))}
    if p.wait():
        sys.exit(f"{f} does not compile")
    return found


files = sorted(gen.glob("*.cpp"), key=lambda p: -p.stat().st_size)
with ThreadPoolExecutor(max(1, (os.cpu_count() or 4) - 2)) as pool:
    tables = [{}, {}]
    for i, folder in enumerate((old, new)):
        for found in pool.map(numbers, [(folder, f) for f in files]):
            tables[i].update(found)
tool = new / "llvm-profdata.exe"
subprocess.run([str(tool), "merge", "--text", "-o", str(work / "profile.txt"), str(port / "build/profile/abeast.profdata")], check=True)
out, other = [], 0
for block in (work / "profile.txt").read_text().split("\n\n"):
    l = [x for x in block.strip("\n").split("\n") if x[:1] != ":"]
    if len(l) < 6 or l[0] not in tables[0] or l[0] not in tables[1]:
        continue
    (to, a), (at, b) = tables[0][l[0]], tables[1][l[0]]
    if a != b or int(l[2]) != at or int(l[4]) != b:
        other += 1
        continue
    l[2] = str(to)
    out.append("\n".join(l))
(work / "profile19.txt").write_text("\n\n".join(out) + "\n", newline="\n")
subprocess.run([str(tool), "merge", "--write-prev-version", "-o", sys.argv[4], str(work / "profile19.txt")], check=True)
print(f"{len(out)} functions, {other} left out")
