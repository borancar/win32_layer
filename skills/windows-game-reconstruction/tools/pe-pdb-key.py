#!/usr/bin/env python3
# pe-pdb-key.py FILE.dll|FILE.exe
# Print the PDB name, the GUID+age key of the image's CodeView (RSDS) record and the
# path under which a symbol server stores that PDB: <name>/<GUID><age>/<name>.
import struct, sys

d = open(sys.argv[1], 'rb').read()
pe = struct.unpack_from('<I', d, 0x3c)[0]
nsec, optsz = struct.unpack_from('<H', d, pe + 6)[0], struct.unpack_from('<H', d, pe + 20)[0]
opt = pe + 24
magic = struct.unpack_from('<H', d, opt)[0]
ddir = opt + (96 if magic == 0x10b else 112)
dbg_rva, dbg_size = struct.unpack_from('<II', d, ddir + 6 * 8)
secs = [struct.unpack_from('<IIII', d, opt + optsz + 40 * i + 8) for i in range(nsec)]  # vsize, va, rawsize, raw

def off(rva):
    for vs, va, rs, raw in secs:
        if va <= rva < va + max(vs, rs): return rva - va + raw
    return rva

found = 0
for o in range(off(dbg_rva), off(dbg_rva) + dbg_size, 28):
    typ, size, rva, raw = struct.unpack_from('<IIII', d, o + 12)
    if typ != 2 or d[raw:raw + 4] != b'RSDS': continue
    g = d[raw + 4:raw + 20]
    age = struct.unpack_from('<I', d, raw + 20)[0]
    name = d[raw + 24:d.index(b'\0', raw + 24)].decode('latin1').replace('\\', '/').split('/')[-1]
    a, b, c = struct.unpack_from('<IHH', g)
    key = '%08X%04X%04X%s%X' % (a, b, c, g[8:].hex().upper(), age)
    print('pdb   %s\nkey   %s\npath  %s/%s/%s' % (name, key, name, key, name))
    found = 1
if not found: sys.exit('no RSDS record (an image older than VC7 has an NB10 record or none)')
