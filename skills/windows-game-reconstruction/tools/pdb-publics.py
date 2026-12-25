#!/usr/bin/env python3
# pdb-publics.py FILE.pdb IMAGEBASE [all]
# List a PDB's public symbols as 0xVMA=name, sorted by address (needs llvm-pdbutil).
# Functions only unless 'all' is given. The names lose their decoration (@f@8, _f, _f@8);
# C++ names stay mangled. The output is the --define-function list of a decompiler and
# the symbol table of c2-dump.py. It is derived from the vendor's PDB: keep it out of any repository.
import re, subprocess, sys

pdb, base = sys.argv[1], int(sys.argv[2], 0)
every = len(sys.argv) > 3
out = subprocess.run(['llvm-pdbutil', 'dump', '-publics', '-section-headers', pdb],
                     capture_output=True, text=True, check=True).stdout
va = [int(m, 16) for m in re.findall(r'^\s*([0-9A-Fa-f]+) virtual address', out, re.M)]
rows = set()
for name, flags, sec, o in re.findall(r'S_PUB32 \[size = \d+\] `([^`]*)`\s+flags = ([^,]*), addr = (\d+):(\d+)', out):
    if not every and 'function' not in flags: continue
    if int(sec) < 1 or int(sec) > len(va): continue
    if not name.startswith('?'):
        name = re.sub(r'@\d+$', '', name.lstrip('@_'))
    rows.add((base + va[int(sec) - 1] + int(o), name))
for a, n in sorted(rows): print('0x%x=%s' % (a, n))
