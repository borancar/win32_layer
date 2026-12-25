#!/usr/bin/env python3
"""c2-keys.py TRACE [gN ...] [--below K]

Recompute the order keys of the VC8 global allocator's colouring loop from a split trace made
with C2_SC=1 (c2-tuples.py, C2_MODE=split), and show where each key comes from.

The key of a candidate is a sum over the blocks of the function. With N = the number of distinct
candidates referenced in the block, times the block's weight:
    referenced in the block             + (sum of its reference costs there) * N
    live through, not referenced        - N
    already has a register              nothing
(docs/vc8-backend-passes.md, section 4, 'The order key, exactly'.)

  c2-keys.py t.split                 every key of the first costing pass, ascending
  c2-keys.py t.split --below -40     only keys below -40
  c2-keys.py t.split g9 g1c          those candidates, with the contribution of every block
  C2_PASS=2 c2-keys.py ...           the second costing pass (after the first bulk split), and so on

Candidate numbers are the hexadecimal g<n> of the trace's EV lines, valid for that run only.
Use it to predict a key before a compile: a block added to or removed from a candidate's
live-through stretch moves the key by that block's N.
"""
import os, re, sys

args = sys.argv[1:]; below = None
if '--below' in args:
    i = args.index('--below'); below = int(args[i + 1]); del args[i:i + 2]
if not args: sys.exit(__doc__)
trace, want = args[0], args[1:]
PASS = int(os.environ.get('C2_PASS', '1'))
n = 0; K = {}; D = {g: [] for g in want}
for l in open(trace, errors='replace'):
    if l.startswith('SC '): n += 1; continue
    if n != PASS or not l.startswith('SB '): continue
    m = re.match(r'SB b(-?\d+) N=(\d+) w=(\d+) dead=\[(.*)\] live=\[(.*)\]', l)
    if not m: continue
    b, N = int(m[1]), int(m[2])
    for part, live in ((m[4], 0), (m[5], 1)):
        for e in part.split():
            g, c = e.split(':'); ref = 'r' in c; has = 'A' in c; c = int(c.rstrip('rA'))
            # first list: candidates whose range ends in the block; second: those live out of it
            d = (0 if has else c * N) if not live else (c * N if ref else -N)
            K[g] = K.get(g, 0) + d
            if g in D and d: D[g].append('b%d:%+d(N%d)' % (b, d, N))
if not K: sys.exit('no SB lines of pass %d: make the trace with C2_SC=1' % PASS)
if want:
    for g in want: print(g, K.get(g), ' '.join(D[g]))
else:
    for g, k in sorted(K.items(), key=lambda x: x[1]):
        if below is None or k < below: print(g, k)
