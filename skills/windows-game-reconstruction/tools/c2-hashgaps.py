#!/usr/bin/env python3
"""c2-hashgaps.py FILE.hsh BASE[,BASE...] [FIRSTLINE]

Key arithmetic for the hash class of member reads (docs/vc8-operand-order.md, 'The numbering
of hashed expressions'). FILE.hsh is the hash dump of c2-dump.py (C2_MODE=hash, lines
'H <key> <op> <operands>'). BASE is the pointer the members are read through, as the dump names
it (_m, _cam: give every name the pointer has in the dump, comma separated; they count as one).

For every pass over the function (an offset seen again starts the next pass) it prints the
address entries add(BASE, offset) in key order:

    pass 2  off  4  key 74a  class 2
    pass 2  off  8  key 760  class 0  gap 22
    ...

class is key mod 4: what the operand sort compares. gap is the number of keys from the previous
listed entry, that is the hash entries between the two addresses. Write the image's classes as
differences between neighbours (mod 4) and compare them with the gaps: an interval that is off
by 2 wants one float parenthesis node inside it (two second-pass entries), and nothing outside
that interval has to change.

FIRSTLINE restricts the dump to its lines from that number on (a unit with several functions).
"""
import re, sys

if len(sys.argv) < 3: sys.exit(__doc__)
names = sys.argv[2].split(','); first = int(sys.argv[3]) if len(sys.argv) > 3 else 1
passes = [[]]; seen = set()
for i, l in enumerate(open(sys.argv[1], errors='replace'), 1):
    if i < first: continue
    m = re.match(r'H ([0-9a-f]+) add (\S+)#[0-9a-f]+ , (\d+)\s*$', l)
    if not m or m[2] not in names: continue
    off = int(m[3])
    if off in seen: passes.append([]); seen = set()
    seen.add(off); passes[-1].append((int(m[1], 16), off))
for n, P in enumerate(passes, 1):
    prev = None
    for key, off in sorted(P):
        print('pass %d  off %3d  key %x  class %d%s' % (n, off, key, key & 3, '' if prev is None else '  gap %d' % (key - prev)))
        prev = key
