#!/usr/bin/env python3
"""Altered Beast (SLES-53024): name every function of the program for eerecomp, also those reached only through pointers.

  abeast_entries.py <games/ABEAST/disc/SLES_530.24> <games/ABEAST/entries.txt>

The program has no symbols, and the Switch cannot translate code it meets while the game runs. A function starts behind an
always-taken jump and its delay slot (past padding), or where a word in the data points at such a place. Adds to entries.txt; safe to run again."""
import os, struct, sys

d = open(sys.argv[1], 'rb').read()
at, base, _, size = struct.unpack_from('<4I', d, struct.unpack_from('<I', d, 28)[0] + 4)
w = struct.unpack_from(f'<{size // 4}I', d, at)
RETURN = 0x03E00008


def known(x):
    """A word that can be an instruction of the main processor (its main opcode is in use)."""
    return x >> 26 not in (0x13, 0x1D, 0x32, 0x34, 0x35, 0x38, 0x3A, 0x3C, 0x3D)


returns = [i for i, x in enumerate(w) if x == RETURN]
# blocks of code: the program's own, and the film decoder's far behind it, among the data
blocks = []
for a in returns:
    if blocks and a - blocks[-1][1] < 0x8000:
        blocks[-1][1] = a + 2
    else:
        blocks.append([max(0, a - 64) if blocks else 0, a + 2])
starts, inside = set(), lambda v: any(base + 4 * a <= v < base + 4 * b for a, b in blocks)
for first, end in blocks:
    k = first
    for i in range(first, end):
        x = w[i]
        if x == RETURN or x >> 26 == 2 or x >> 16 == 0x1000 or (x >> 26 == 0 and x & 0x3F == 8):
            k = i + 2
            while k < end and w[k] == 0:
                k += 1
            room = k < end and w[k] >> 16 == 0x27BD and w[k] & 0x8000
            # behind a return: any place; behind another jump only what makes room on the stack
            if k < end and known(w[k]) and (room or x == RETURN):
                starts.add(base + 4 * k)
# in the film decoder also what stands behind padding
starts |= {base + 4 * i for a, b in blocks[1:] for i in range(a + 2, b) if w[i] and known(w[i]) and not w[i - 1] and not w[i - 2]}
pointed = {v for i, v in enumerate(w) if not v & 3 and inside(v) and not inside(base + 4 * i) and (v in starts or w[(v - base) // 4] >> 16 == 0x27BD)}
path = sys.argv[2]
have = set(open(path).read().split()) if os.path.exists(path) else set()
new = {f'{v:x}' for v in starts | pointed} - have
print(f'text {[(hex(base + 4 * a), hex(base + 4 * b)) for a, b in blocks]}, {len(returns)} returns, {len(starts)} starts, {len(pointed)} pointed at; recorded ones it finds too: '
      f'{sum(int(h, 16) in starts | pointed for h in have)} of {len(have)}: missed {[h for h in have if int(h, 16) not in starts | pointed][:20]}')
with open(path, 'a', newline='\n') as out:
    out.writelines(e + '\n' for e in sorted(new))
