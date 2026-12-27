"""vu0_sticky.py FOLDER: the units of a translated game (generated/GAME) that may be compiled with -DPS2_VU4_NO_STICKY, one a line.

The sticky bits of VU0's status register cost several instructions after every operation, and only a CFC2 of register 16 can see them.
Where every such read of the whole game comes after a CTC2 of 0 to the register in the same straight piece of code, nothing done before that
piece can be seen: only the units with a read need the bits. If one read is not of that kind, or a VU0 program is among the units (it could
read the register itself), nothing is printed.
"""
import glob, os, re, sys

READ = re.compile(r'cfc2\(c, 16u\)')
CLEAR = re.compile(r'^\s*ctc2\(c, 16u, 0u\);')
BREAK = re.compile(r'^L_[0-9A-F]+:|\bgoto\b|\breturn\b|f_[0-9A-F]{8}\(')
units = sorted(p for p in glob.glob(os.path.join(sys.argv[1], '*.cpp')) if 'unit_' in os.path.basename(p))
readers = set()
if glob.glob(os.path.join(sys.argv[1], 'vu0_*.cpp')):
    sys.exit('a VU0 program: the bits stay everywhere')
for p in units:
    text = open(p, encoding='utf-8').read()
    if not READ.search(text):
        if 'ctc2(c, 16u' in text and not re.search(r'ctc2\(c, 16u, 0u\)', text):
            readers.add(p)
        continue
    readers.add(p)
    lines = text.split('\n')
    for i, line in enumerate(lines):
        if not READ.search(line):
            continue
        k = i - 1
        while k >= 0 and not CLEAR.match(lines[k]):
            if BREAK.search(lines[k]):
                sys.exit(f'{p}:{i + 1}: the register is read without having been cleared just before: the bits stay everywhere')
            k -= 1
for p in units:
    if p not in readers:
        print(p.replace('\\', '/'))
