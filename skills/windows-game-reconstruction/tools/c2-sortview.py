#!/usr/bin/env python3
# c2-sortview.py SORTFILE [from-line]
# Compact view of the two-operand products in a 'sort' dump of c2-dump.py: line number, both
# keys and operands in the order they entered the sort, '>' where the first one stays first.
# Member reads through a pointer are shortened to base#symkey[offset].
import re, sys

for n, l in enumerate(open(sys.argv[1]), 1):
    if len(sys.argv) > 2 and n < int(sys.argv[2]): continue
    m = re.match(r'S mul ty=\w+ (.*)$', l.rstrip('\n'))
    if not m: continue
    l = m.group(1)
    l = re.sub(r'cvt\(\[t#\w+~\{add\((\w+)#(\w+), (\d+)\):\w+\}\+0\]:\w+\):\w+', lambda m: '%s#%s[%d]' % (m.group(1), m.group(2), int(m.group(3))), l)
    l = re.sub(r'\[t#\w+~\{add\((\w+)#(\w+), (\d+)\):\w+\}\+0\]:\w+', lambda m: 'f:%s#%s[%d]' % (m.group(1), m.group(2), int(m.group(3))), l)
    l = re.sub(r'cvt\(\[(\w+)#(\w+)\+0\]:\w+\):\w+', lambda m: '%s#%s[0]' % (m.group(1), m.group(2)), l)
    ops = l.split(' || ')
    if len(ops) != 2: continue
    k = [int(o[:8], 16) for o in ops]; t = [o[9:] for o in ops]
    t = [x if len(x) < 60 else x[:25] + '..' + x[-25:] for x in t]
    print('%4d %08x %-40s %s %08x %s' % (n, k[0], t[0], '> ' if k[0] >= k[1] else ' <', k[1], t[1]))
