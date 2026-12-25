#!/usr/bin/env python3
"""c2-regions.py TRACE [k]

Summarise the regions of the k-th bulk split (default the first) of a split trace
(c2-tuples.py, C2_MODE=split): per region its blocks, as ranges, and the union of the integer
registers in its blocks' used sets. A block can join a region only while a register stays free
there, so the line answers 'which register does this stretch still have' at a glance
(docs/vc8-backend-passes.md, section 4).
"""
import re, sys

if len(sys.argv) < 2: sys.exit(__doc__)
k = int(sys.argv[2]) if len(sys.argv) > 2 else 1
INT = ('eax', 'ecx', 'edx', 'ebx', 'ebp', 'esi', 'edi')
n = 0; R = {}
for l in open(sys.argv[1], errors='replace'):
    if l.startswith('BL affected'): n += 1; continue
    m = re.match(r'BL b(\d+) c(\S+) reg=(\d+) used=(\S*) P=(\S*) S=(\S*)', l)
    if m and n == k:
        r = R.setdefault(int(m[3]), [[], set()])
        r[0].append(int(m[1])); r[1] |= set(x for x in m[4].split(',') if x in INT)
def ranges(L):
    out = []; s = p = L[0]
    for x in L[1:] + [None]:
        if x != p + 1:
            out.append('%d-%d' % (s, p) if s != p else str(s)); s = x
        p = x
    return ','.join(out)
for r in sorted(R):
    free = [x for x in INT[3:] if x not in R[r][1]]
    print('region %d blocks %s used %s free %s' % (r, ranges(sorted(R[r][0])), ','.join(x for x in INT if x in R[r][1]), ','.join(free) or '-'))
