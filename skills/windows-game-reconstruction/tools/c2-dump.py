# c2-dump.py: a gdb script. Dump what the VC8 back end (c2.dll) decides operand order with,
# from the compiler running under a PE host that is an ordinary ELF process.
#
#   C2_SYMS=fn.txt C2_MODE=sort gdb -q -batch -x c2-dump.py --args <host> cl.exe /c /O2 ... file.cpp
#
# C2_SYMS   0xVMA=name list of c2.dll's functions (pdb-publics.py), at the base the DLL loads at
# C2_MODE   sort   one line per commutative node as its operands enter the sort:
#                  S <op> ty=<type> <key> <operand> || <key> <operand> ...   (larger key goes first)
#           alloc  one line per symbol allocation:  A <symkey> <exit> <caller> < <outer caller>
#                  C2_NAMES=1 puts the symbol's name behind the key (read one allocation late, when the
#                  caller has filled it in): a key printed for several names in turn is a slot that was
#                  freed and given out again
#           hash   one line per global-optimizer hash entry:  H <symkey of its temporary> <op> <operands>
# C2_OPS    sort mode: comma list of opcodes (hex) to keep, e.g. 2a7,2a5
# C2_AT     breakpoint override, 'Name+0xOFF' (alloc: 'Name+0xOFF:tag,...', the first entry being the function itself)
# C2_HASHOPS  hash mode: address of the operand array of the entry being inserted
#
# The defaults below are for c2.dll 14.00.50727.762 (VC8 SP1). Offsets, registers and node
# fields belong to that build: for another one, decompile the named functions and re-read them
# (docs/vc8-operand-order.md, 'Rebuilding the dumps').
import bisect, os
import gdb

MODE = os.environ.get('C2_MODE', 'sort')
SYMS = sorted((int(l.split('=')[0], 16), l.strip().split('=', 1)[1]) for l in open(os.environ['C2_SYMS']) if '=' in l)
ADDR = [a for a, n in SYMS]
BYNAME = {}
for a, n in SYMS: BYNAME.setdefault(n, a)
DEFAULT = {
    'sort': 'OptLeftWeightTree+0x178',      # the call of the merge sort; ebp = the node
    'hash': 'HshInsertEntry+0x36',          # ebx = the entry's temporary, ebp = the opcode
    'alloc': 'SymAlloc+0x0:entry,SymAlloc+0x41:r0,SymAlloc+0xd6:c1,SymAlloc+0x151:c2,SymAlloc+0x1ae:n0',  # eax = the symbol
}
HASHOPS = int(os.environ.get('C2_HASHOPS', '0'), 0) or BYNAME['HshInsertEntry'] - 0x5f880 + 0x211798
OPN = {0x2a5: 'add', 0x2a6: 'sub', 0x2a7: 'mul', 0x291: 'cvt', 0x294: 'par', 0x28d: 'asg'}
ONLY = [x for x in os.environ.get('C2_OPS', '').split(',') if x]

def resolve(spec):
    name, _, off = spec.partition('+')
    return BYNAME[name] + int(off or '0', 0)

def who(a):
    i = bisect.bisect_right(ADDR, a) - 1
    return SYMS[i][1] if i >= 0 and a < ADDR[-1] + 0x1000 else '%x' % a

inf = None
def mem(a, n): return bytes(inf.read_memory(a, n))
def u32(a): return int.from_bytes(mem(a, 4), 'little')
def u16(a): return int.from_bytes(mem(a, 2), 'little')
def u8(a): return mem(a, 1)[0]
def reg(r): return int(gdb.parse_and_eval('$' + r)) & 0xffffffff
def cstr(a):
    b = mem(a, 48)
    return b[:b.index(b'\0')].decode('latin1') if b'\0' in b else '?'

def symname(sy):
    try:
        e = u32(sy)
        if e: return cstr(u32(e + 4))
    except Exception: pass
    return 't'

# node: +4 opcode (u16), +8 kind, +9 type, +0x10 key (depth<<24 | count<<16 | hash), +0 next sibling.
# kinds 1-3 symbol leaf (+0x18 symbol), 5-6 memory leaf (+0x28 displacement, +0x2c base, +0x30 index),
# 7 constant (+0x18 value), 13 and up operator (+0x28 first operand).
# symbol: +0 name entry, +4 kind (3 = optimizer temporary), +0x14 defining tree, +0x1c key.
def desc(c, top=0):
    k, op, key = u8(c + 8), u16(c + 4), u32(c + 0x10)
    if k in (1, 2, 3):
        sy = u32(c + 0x18); t = u32(sy + 0x14)
        s = '%s#%x' % (symname(sy), u32(sy + 0x1c))
        if u8(sy + 4) == 3: s += '~'
        if t and not top: s += '{' + desc(t) + '}'
    elif k in (5, 6):
        b, i = u32(c + 0x2c), u32(c + 0x30)
        s = '[' + (desc(b) if b else '') + ('+' + desc(i) if i else '') + '+%x]' % u32(c + 0x28)
    elif k == 7: s = '%d' % u32(c + 0x18)
    elif k >= 13:
        ch = u32(c + 0x28); L = []
        while ch: L.append(desc(ch)); ch = u32(ch)
        s = OPN.get(op, 'o%x' % op) + '(' + ', '.join(L) + ')'
    else: s = 'k%d' % k
    return s + ':%04x' % (key & 0xffff) if k >= 13 or k in (5, 6) else s

class Sort(gdb.Breakpoint):
    def stop(self):
        n = reg('ebp'); op = u16(n + 4)
        if ONLY and ('%x' % op) not in ONLY: return False
        ch = u32(n + 0x28); L = []
        while ch: L.append((u32(ch + 0x10), desc(ch))); ch = u32(ch)
        print('S %s ty=%x ' % (OPN.get(op, 'o%x' % op), u8(n + 9)) + ' || '.join('%08x %s' % x for x in L))
        return False

class Hash(gdb.Breakpoint):
    def stop(self):
        sy, op = reg('ebx'), reg('ebp')
        L = []; a = HASHOPS
        while len(L) <= 6:
            p = u32(a)
            if not p: break
            try: L.append(desc(p, 1))
            except Exception: L.append('?')
            a += 4
        print('H %x %s %s' % (u32(sy + 0x1c), OPN.get(op, 'o%x' % op), ' , '.join(L)))
        return False

NAMES = os.environ.get('C2_NAMES')
pending = []
def flush():
    if pending:
        sy, rest = pending.pop()
        try: print('A %x %s %s' % (u32(sy + 0x1c), symname(sy), rest))
        except Exception: print('A ? ? ' + rest)
class Alloc(gdb.Breakpoint):
    def __init__(self, a, tag):
        gdb.Breakpoint.__init__(self, '*%d' % a); self.tag = tag
    def stop(self):
        esp = reg('esp'); ra = u32(esp); outer = ''
        for i in range(1, 24):          # the next return address on the stack that is another function
            w = u32(esp + 4 * i)
            if ADDR[0] <= w < ADDR[-1] + 0x1000 and who(w) != who(ra): outer = who(w); break
        if NAMES: flush(); pending.append((reg('eax'), '%s %s < %s' % (self.tag, who(ra), outer)))
        else: print('A %x %s %s < %s' % (u32(reg('eax') + 0x1c), self.tag, who(ra), outer))
        return False

class Once(gdb.Breakpoint):
    def stop(self): return True

gdb.execute('set pagination off'); gdb.execute('set confirm off')
gdb.execute('starti')                   # the DLL is not mapped yet: only hardware breakpoints can be set
inf = gdb.selected_inferior()
at = os.environ.get('C2_AT', DEFAULT[MODE])
if MODE == 'alloc':
    specs = [s.rpartition(':') for s in at.split(',')]
    first = Once('*%d' % resolve(specs[0][0]), type=gdb.BP_HARDWARE_BREAKPOINT)
    gdb.execute('continue'); first.delete()         # mapped now: software breakpoints for the exits
    for spec, _, tag in specs[1:]: Alloc(resolve(spec), tag)
else:
    (Sort if MODE == 'sort' else Hash)('*%d' % resolve(at), type=gdb.BP_HARDWARE_BREAKPOINT)
gdb.execute('continue')
flush()
