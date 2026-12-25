# c2-tuples.py: a gdb script. Trace three decisions of the VC8 back end (c2.dll) on the lowered
# machine tuples, and force one of them, with the compiler running under a PE host that is an
# ordinary ELF process (docs/vc8-backend-passes.md).
#
#   C2_SYMS=fn.txt C2_MODE=regassign gdb -q -batch -x c2-tuples.py --args <host> cl.exe /c /O2 ... file.cpp
#
# C2_SYMS  0xVMA=name list of c2.dll's functions (pdb-publics.py), at the base the DLL loads at
# C2_BASE  that base (default 0x10b00000); the data addresses below are offsets from it
# C2_FN    only report the N-th function the back end compiles (1 = first); default all
# C2_MODE  regassign  the scratch-register allocation, in allocation order:
#                       I  op=<opcode> <dests> <- <sources>            every instruction as it is visited
#                       RA <pref|rot> reg=<n> next=<a>-><b> tmp=<key>  one line per coloured temporary
#                     reg: 1 eax 2 ecx 3 edx 4 ebx 6 ebp 7 esi 8 edi; next: the rotation's position before and after
#          deleted    DEL lines: a temporary coloured by ROTATION whose defining instruction is removed
#                     afterwards (a step of the rotation that leaves no instruction), with its neighbours
#          sched      the instruction scheduler's blocks:
#                       G fn=<n>                                        one per scheduled block
#                       N <node> op=<opcode> prio=<x> path=<n> succ=<n> seq=<n> | <successor>/<edge kind> ...
#                     C2_OPERANDS=1 adds each node's operands
#          headmerge  the late merge of the common head of two arms:
#                       T <function>                                    entry of the merge routines
#                       M <0|1> A: <tuple>  B: <tuple>                  every pair compared, 1 = equal
#                       CC <0|1> <tuple>                                the verdict 'interferes with the flag setter'
#          force      as headmerge, and makes the pair comparison answer 'different' for tuples whose
#                     opcode is C2_FORCE_OP (hex), in function C2_FN: the forced experiment. Prints FORCED.
# C2_OPNAMES  optional file, one opcode name per line (line 1 = opcode 0), to print names for numbers
#
# Offsets, registers, fields and data addresses are those of c2.dll 14.00.50727.762 (VC8 SP1).
# For another build, decompile the named functions and re-read them.
import os, re
import gdb

MODE = os.environ.get('C2_MODE', 'regassign')
BASE = int(os.environ.get('C2_BASE', '0x10b00000'), 0)
ONLY = int(os.environ.get('C2_FN', '0'))
BYNAME = {}
for l in open(os.environ['C2_SYMS']):
    if '=' in l:
        a, n = l.strip().split('=', 1); BYNAME.setdefault(n, int(a, 16))
OPN = open(os.environ['C2_OPNAMES']).read().split('\n') if os.environ.get('C2_OPNAMES') else []
# a few machine opcodes, for reading the output without a name file
KNOWN = {1: 'mov', 0xd: 'push', 0xe: 'call', 0x12: 'lea', 0x2d: 'add', 0x32: 'sub', 0x60: 'fld', 0xdf: 'cdq'}
REGS = {1: 'eax', 2: 'ecx', 3: 'edx', 4: 'ebx', 5: 'esp', 6: 'ebp', 7: 'esi', 8: 'edi'}
# data, as offsets from the image base
NEXTPOS = 0x20f854    # pointer into the rotation list eax, ecx, edx: the next position
REGTAB = 0x209f70     # the physical register symbols, 0x60 bytes each
SCHGRAPH = 0x20fb88   # pointer to the scheduler's graph of the current block: +0 head node, +4 tail node

def at(name, off=0): return BYNAME[name] + off

inf = None
fn = [0]
def mem(a, n): return bytes(inf.read_memory(a, n))
def u32(a): return int.from_bytes(mem(a, 4), 'little')
def u16(a): return int.from_bytes(mem(a, 2), 'little')
def u8(a): return mem(a, 1)[0]
def reg(r): return int(gdb.parse_and_eval('$' + r)) & 0xffffffff
def want(): return not ONLY or ONLY == fn[0]
def opname(op): return OPN[op] if 0 <= op < len(OPN) and OPN[op] else KNOWN.get(op, '%x' % op)
def cstr(a):
    b = mem(a, 48)
    return b[:b.index(b'\0')].decode('latin1') if b'\0' in b else '?'
def symname(sy):
    try:
        e = u32(sy)
        if e: return cstr(u32(e + 4))
    except Exception: pass
    return 't'

# tuple: +0 next, +4 opcode, +8 kind (0xd, 0xf instruction and call; 0x12 branch; 0x1b label),
#        +0x10 previous, +0x28 source operands, +0x2c destination operands (lists linked through +0).
# operand: +8 kind (1 register, 2-3 symbol, 5-6 memory, 7 constant), +0x18 symbol or value,
#          +0x1c register symbol, +0x28 displacement, +0x2c base, +0x30 index.
# symbol: +0 name entry, +0x1c key (1..8 = a physical register, larger = a temporary register).
def leaf(c, d=0):
    try:
        k = u8(c + 8)
        if k == 1:
            n = u32(u32(c + 0x1c) + 0x1c); return REGS.get(n, 't%x' % n)
        if k in (2, 3):
            sy = u32(c + 0x18) or u32(c + 0x1c); return '%s#%x' % (symname(sy), u32(sy + 0x1c))
        if k in (5, 6):
            b, i, sy = u32(c + 0x2c), u32(c + 0x30), u32(c + 0x18)
            return '[%s%s%s+%x]' % (symname(sy) + ' ' if sy else '', leaf(b, 1) if b and d < 2 else '',
                                    '+' + leaf(i, 1) if i and d < 2 else '', u32(c + 0x28))
        if k == 7: return '#%x' % u32(c + 0x18)
        return 'k%d' % k
    except Exception: return '?'
def oplist(c, n=14):
    L = []
    while c and len(L) < n: L.append(leaf(c)); c = u32(c)
    return ','.join(L)
def tline(t):
    try:
        k = u8(t + 8); s = '%-6s k=%02x' % (opname(u32(t + 4)), k)
        if k in (0x0d, 0x0f): s += '  %s <- %s' % (oplist(u32(t + 0x2c)), oplist(u32(t + 0x28)))
        return s
    except Exception: return '?'
def around(t, before=4, after=8):
    L = []; p = t
    for i in range(before):
        p = u32(p + 0x10)
        if not p: break
        L.insert(0, '     ' + tline(p))
    L.append('   * ' + tline(t)); p = t
    for i in range(after):
        p = u32(p)
        if not p: break
        L.append('     ' + tline(p))
    return '\n'.join(L)

class Count(gdb.Breakpoint):
    # the per-function entry of the pass: counts functions, then arms the software breakpoints
    def __init__(self, a, arm=None):
        gdb.Breakpoint.__init__(self, '*%#x' % a, type=gdb.BP_HARDWARE_BREAKPOINT); self.arm = arm
    def stop(self):
        fn[0] += 1
        if fn[0] == 1 and self.arm: self.arm()
        picks.clear()
        if want(): print('F %d' % fn[0])
        return False
class At(gdb.Breakpoint):
    def __init__(self, a, f, hw=False):
        gdb.Breakpoint.__init__(self, '*%#x' % a, type=gdb.BP_HARDWARE_BREAKPOINT if hw else gdb.BP_BREAKPOINT); self.f = f
    def stop(self):
        if want():
            try: self.f()
            except Exception as e: print('ERR', e)
        return False

# --- regassign, deleted ---
cur = [None]; picks = {}
def ra_entry():
    sp = reg('esp'); cur[0] = (u32(sp + 4), u32(sp + 8), u32(u32(BASE + NEXTPOS)))   # destination operand, instruction
def ra_exit(tag):
    def f():
        dst, ins, nx = cur[0]
        r = (reg('eax') - (BASE + REGTAB)) // 0x60
        if MODE == 'deleted':
            if tag == 'rot': picks[ins] = (r, u32(ins + 4), tline(ins), around(ins))
            return
        print('RA %-4s reg=%d next=%d->%d tmp=%x  %s' % (tag, r, nx, u32(u32(BASE + NEXTPOS)), u32(u32(dst + 0x1c) + 0x1c), tline(ins)))
    return f
def ra_instr(): print('I  ' + tline(reg('ebp')))
def removed():
    t = reg('ecx')
    if t not in picks: return
    r, op, was, ctx = picks.pop(t)
    now = tline(t); d = now.split('  ', 1)[-1].split(' <- ')[0]
    # a re-used tuple, or one whose destination is still a temporary, is not a vanished step;
    # a line 'r <- r' is the remains of a spill
    if u32(t + 4) != op or re.search(r'\bt[0-9a-f]+\b|\bk\d', d): return
    print('DEL reg=%d  %s   now: %s\n%s' % (r, was, now, ctx))
def arm_ra():
    At(at('RegAssign'), ra_entry)
    At(at('RegAssign', 0x120), ra_exit('pref')); At(at('RegAssign', 0x376), ra_exit('rot'))
    if MODE == 'regassign': At(at('RegAssignDsts', 9), ra_instr)
    else: At(at('TupRemove', 6), removed)

# --- sched ---
# node: +0 next, +0xc successor edges, +0x1c tuple, +0x26 successors, +0x2c priority, +0x38 longest
# path to the block end, +0x3a original order. edge: +0 next, +0xc target, +0x10 kind
# (1 register, 2 anti, 4 output, 0x40 memory anti, 0x80000 control).
def sched():
    g = u32(BASE + SCHGRAPH); n, tail = u32(g), u32(g + 4)
    print('G fn=%d' % fn[0])
    for i in range(200):
        t = u32(n + 0x1c); succ = []; e = u32(n + 0xc)
        while e: succ.append('%05x/%x' % (u32(e + 0xc) & 0xfffff, u32(e + 0x10))); e = u32(e)
        print(' N %05x op=%-6s prio=%04x path=%d succ=%d seq=%d | %s' % (n & 0xfffff, opname(u32(t + 4)) if t else '-',
              u32(n + 0x2c), u16(n + 0x38), u16(n + 0x26), u16(n + 0x3a), ' '.join(succ)))
        if t and os.environ.get('C2_OPERANDS'): print('     ' + tline(t))
        if n == tail: break
        n = u32(n)

# --- headmerge, force ---
FORCE = int(os.environ.get('C2_FORCE_OP', '-1'), 16)
def hm_match():
    a, b, eq = u32(reg('esi') + 0x1c), reg('ebx'), reg('eax') & 0xff
    print('M %d  A: %s\n     B: %s' % (eq, tline(a), tline(b)))
    if MODE == 'force' and eq and u32(a + 4) == FORCE:
        gdb.execute('set $eax=0'); print('FORCED different')
def hm_cc(): print('  CC %d  %s' % (reg('eax') & 0xff, tline(reg('edi'))))
def hm_try():
    print('T FgTryHeadMerge')
    try: print(around(u32(reg('esp') + 4), 2, 8))
    except Exception as e: print('ERR', e)
def arm_hm():
    At(at('FgTryHeadMerge'), hm_try); At(at('FgDoHeadMerge'), lambda: print('T FgDoHeadMerge'))
    At(at('FgTryHeadMerge', 0x13b), hm_match)      # behind the call that compares two tuples; al = equal
    At(at('FgTryHeadMerge', 0x173), hm_cc)         # behind the flag-setter interference test

gdb.execute('set pagination off'); gdb.execute('set confirm off')
gdb.execute('starti')       # the DLL is not mapped yet: the first breakpoint must be a hardware one
inf = gdb.selected_inferior()
if MODE in ('regassign', 'deleted'): Count(at('RegSimpleAssignBody'), arm_ra)
elif MODE == 'sched': Count(at('Schedule')); At(at('SchSchedGraph'), sched, hw=True)
elif MODE in ('headmerge', 'force'): Count(at('dop2_GetInitialTuples'), arm_hm)
else: raise gdb.GdbError('C2_MODE?')
gdb.execute('continue')
