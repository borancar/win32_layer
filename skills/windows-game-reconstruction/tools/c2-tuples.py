# c2-tuples.py: a gdb script. Trace four decisions of the VC8 back end (c2.dll) on the lowered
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
#                       G fn=<n> blk=<k>                                one per scheduled block (k counts within the function)
#                       N <node> op=<opcode> prio=<x> path=<n> succ=<n> seq=<n> fl=<flags> | <successor>/<edge kind>/<weight> ...
#                          flags: 1 on the block's longest path, 2 flag setter of the branch, 4 load, 8 store,
#                          0x20 control point (nothing is scheduled across it)
#                     C2_OPERANDS=1 adds each node's operands
#                     C2_PRIO='7:b400;5:bc00' the what-if on priorities: in block C2_PBLOCK (the blk= number) of
#                          function C2_FN, sets the priority of the node with seq 7 to 0xb400 (and of seq 5 to
#                          0xbc00), in the static field AND in the working copy the selection reads, prints
#                          PRIO, and lets the compiler run on: compare the object it writes
#          select     as sched, plus the scheduler's cycle simulation, one line per candidate looked at:
#                       SEL cyc=<cycle> n=<node> op=<opcode> seq=<n> prio=<x> dyn=<x> early=<cycle> unit=<n> -> <verdict>
#                     early: the first cycle the node may go in; verdict ffff: not taken in this cycle
#          split      the global allocator's live-range splitting:
#                       EV <COLOR reg|SPILLDEFER|DEFER|UNCOL|FAIL> g<n> key=<n> pri=<n> refs=<n> c<a>..c<b> <home>
#                          every decision of the colouring loop; a globreg is located by the number of calls
#                          in front of its first and last reference and by its home variable; key is what
#                          the loop is ordered by (descending). UNCOL: the candidate's register set was
#                          already empty at its turn (nothing is ever taken back from a coloured one).
#                          FAIL: the chooser was entered and returned no register
#                       POP g<n> key=<n> pri=<n> refs=<n>                    every candidate as it comes off the
#                          worklist: the order of the loop, and who was never reached in a round
#                       BL affected=<globregs> all=<registers>              one per bulk split, then per block:
#                       BL b<n> c<calls> reg=<region> used=<registers> P=<predecessor blocks> S=<successor blocks>
#                       NL <n> g<n> b<n>/c<calls>:<flags> ...                with C2_VAR=<home variable, as the listing
#                          names it: _name>: its pieces' blocks at each re-split; flags i live in, o live out,
#                          S split point
#                     C2_BLOCKS=3,17 adds the tuples of those blocks (BT lines)
#                     C2_MARK='175:4;136:4' the what-if: at the first bulk split of function C2_FN, ORs register
#                          4 (ebx) into the used-register set of block 175 (and of 136), prints MARK, and lets
#                          the compiler run on: compare the object it writes
#                     C2_PFIRST='133:124' the same for a predecessor list: moves block 124 to the front of block
#                          133's predecessors at that split, prints PFIRST with the new list
#                     C2_MARKN=2 applies C2_MARK, C2_PFIRST and C2_USED at the second bulk split instead
#                     C2_SC=1 the costing pass that computes the order keys:
#                       SC <n> class=<c>                                    one per run of the pass
#                       SB b<n> N=<n> w=<weight> dead=[g<n>:<cost><flags> ...] live=[...]   one per block
#                          N: distinct candidates referenced in the block; first list: candidates that end in
#                          the block, second: those live out of it; cost: the candidate's reference costs
#                          there; flags r referenced, A already has a register. c2-keys.py sums them
#                     C2_KEYADJ='9:15;1c:-9' the what-if on keys: adds 15 to the key of globreg g9 and -9 to
#                          g1c's (numbers in hex, as EV prints them) during the first costing pass of
#                          function C2_FN, prints KEYADJ. Needs C2_SC=1
#                     C2_CH=1 the register chooser, one line per candidate it is entered for:
#                       CH g<n> cost=<reg>:<n> ... own=[<reg>:<weight> ...] set=<registers>
#                          cost: what the chooser has summed per register when it picks (the lowest wins; only
#                          non-zero ones are printed): 100 x priority of every neighbour for which that register
#                          is the only one left, a neighbour's weight on a register it prefers, minus the
#                          candidate's own preference weights (own); set: the registers still possible
#                     C2_USED=175 prints, at the first bulk split, US b175 watch=<address> used=<registers>;
#                          a second run with C2_WADDR=<that address> prints WW <routine+offset> for every write
#                          to it (who puts a register into the block's set, and when). The cell is reused
#                          memory: read the lines from the set's last allocation in function C2_FN on.
#          insert     the forced experiment with a tuple: links a pragma tuple of kind C2_PRAGMA (hex, default
#                     2fa) in front of the C2_NTH-th (0 = first) tuple with opcode C2_FORCE_OP (hex) of
#                     function C2_FN, C2_BACK tuples earlier, at the first head-merge attempt of that function.
#                     Without C2_NTH it lists the candidates (CAND lines) and changes nothing.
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
            sy = u32(c + 0x1c); n = u32(sy + 0x1c)
            if u8(sy + 4) == 2:         # a globreg: a candidate of the global allocator, with its home variable
                try: q = u32(u32(sy + 0x2c) + 0x1c); return 'g%x(%s)' % (n, symname(q))
                except Exception: return 'g%x' % n
            return REGS.get(n, 't%x' % n)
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
# node: +0 next, +0xc successor edges, +0x1c tuple, +0x26 successors, +0x2c static priority, +0x30 its
# working copy (what the selection compares), +0x38 longest path to the block end, +0x3a original order,
# +0x40 flags. edge: +0 next, +0xc target, +0x10 kind (1 register, 2 anti, 4 output, 0x40 memory anti,
# 0x80000 control), +0x14 weight.
PRIO = dict((int(x.split(':')[0]), int(x.split(':')[1], 16)) for x in (os.environ.get('C2_PRIO') or '').split(';') if x)
PBLOCK = int(os.environ.get('C2_PBLOCK', '0'))
schblk = [0, 0]
def sched():
    g = u32(BASE + SCHGRAPH); n, tail = u32(g), u32(g + 4)
    if schblk[0] != fn[0]: schblk[0] = fn[0]; schblk[1] = 0
    schblk[1] += 1
    print('G fn=%d blk=%d' % (fn[0], schblk[1]))
    for i in range(200):
        t = u32(n + 0x1c); succ = []; e = u32(n + 0xc)
        while e: succ.append('%05x/%x/%d' % (u32(e + 0xc) & 0xfffff, u32(e + 0x10), u16(e + 0x14))); e = u32(e)
        print(' N %05x op=%-6s prio=%04x path=%d succ=%d seq=%d fl=%02x | %s' % (n & 0xfffff, opname(u32(t + 4)) if t else '-',
              u32(n + 0x2c), u16(n + 0x38), u16(n + 0x26), u16(n + 0x3a), u8(n + 0x40), ' '.join(succ)))
        if t and os.environ.get('C2_OPERANDS'): print('     ' + tline(t))
        if PRIO and ONLY and schblk[1] == PBLOCK and u16(n + 0x3a) in PRIO:
            v = PRIO[u16(n + 0x3a)]; old = u32(n + 0x2c)
            for off in (0x2c, 0x30): inf.write_memory(n + off, v.to_bytes(4, 'little'))
            print('PRIO seq=%d %x -> %x' % (u16(n + 0x3a), old, v))
        if n == tail: break
        n = u32(n)

SCHCYCLE = 0x20fb4c   # the scheduler's current cycle
def sel():
    n = reg('edi'); t = u32(n + 0x1c)
    print(' SEL cyc=%d n=%05x op=%-6s seq=%d prio=%04x dyn=%x early=%d unit=%d -> %x%s' % (u32(BASE + SCHCYCLE), n & 0xfffff,
          opname(u32(t + 4)) if t else '-', u16(n + 0x3a), u32(n + 0x2c), u32(n + 0x30), u32(n + 0x34), u16(n + 0x3e),
          reg('eax') & 0xffff, '  ' + tline(t) if t and os.environ.get('C2_OPERANDS') else ''))

# --- split ---
# function: +8 -> first block. block: +0 next, +8 predecessor edges (linked through +4, block at +8),
#   +0xc successor edges (linked through +0, block at +0xc), +0x1c first tuple, +0x24/+0x28/+0x34 live-in,
#   live-out and split masks, +0x38 region, +0x54 used-register set.
# globreg: +0x10 chosen register record (during a split: its bit in the block masks), +0x14 next,
#   +0x1c number, +0x24 reference count, +0x28/+0x2c first and last block, +0x40 priority.
FUNC = [0]
VAR = os.environ.get('C2_VAR')
def first_tuple(): return u32(u32(u32(FUNC[0] + 8)) + 0x1c)
def is_instr(t): return u8(t + 9) & 1
def opsyms(t):
    R = []
    for off in (0x28, 0x2c):
        c = u32(t + off); n = 0
        while c and n < 8:
            k = u8(c + 8)
            if k == 1: R.append((u32(c + 0x1c), 0))
            elif k in (2, 3): R.append((0, u32(c + 0x18)))
            elif k in (5, 6):
                for o in (0x2c, 0x30):
                    b = u32(c + o)
                    if b and u8(b + 8) == 1: R.append((u32(b + 0x1c), 0))
            c = u32(c); n += 1
    return R
def walk():
    # (tuple, calls in front, symbols) for every instruction of the function
    t = first_tuple(); calls = 0; n = 0
    while t and n < 20000:
        n += 1
        try:
            if is_instr(t):
                yield t, calls, opsyms(t)
                if u32(t + 4) == 0xe: calls += 1
            else: yield t, calls, None
            t = u32(t)
        except Exception: return
def homes():
    # globreg -> ([calls in front of each reference], home variable): the home is the memory operand of its enter-load or exit-store
    M = {}
    for t, calls, S in walk():
        if S is None: continue
        for a, b in S:
            if a and u8(a + 4) == 2:
                m = M.setdefault(a, [[], ''])
                m[0].append(calls)
                if u32(t + 4) in (0x295, 0x296):
                    for a2, b2 in S:
                        if b2: m[1] = symname(b2)
    return M
def bitset(p):
    R = []
    try:
        n = u32(p); k = 0
        while n and k < 64:
            base, lo, hi = u32(n), u32(n + 4), u32(n + 8)
            R += [base + i for i in range(32) if lo >> i & 1] + [base + 32 + i for i in range(32) if hi >> i & 1]
            n = u32(n + 0xc); k += 1
    except Exception: pass
    return sorted(R)
def regset(p): return ','.join(REGS.get(x, str(x)) for x in bitset(p))
def blockindex():
    BI = {}; b = u32(u32(FUNC[0] + 8)); i = 0
    while b and i < 2000: BI[b] = i; b = u32(b); i += 1
    return BI
def chain(p, link, n=16):
    R = []
    while p and len(R) < n: R.append(p); p = u32(p + link)
    return R
last_ev = [None]
def ev(tag):
    def f():
        g = reg('ebp')
        if tag == 'CHOSEN':
            if last_ev[0]: print('EV COLOR %-3s %s' % (REGS.get((u32(g + 0x10) - (BASE + REGTAB)) // 0x60, '?'), last_ev[0]))
            last_ev[0] = None; return
        refs, home = homes().get(g, ([], ''))
        pri = u32(g + 0x40); pri -= (1 << 32) if pri >> 31 else 0
        key = u32(g + 0xc); key -= (1 << 32) if key >> 31 else 0
        s = 'g%x key=%d pri=%d refs=%d %s %s' % (u32(g + 0x1c), key, pri, len(refs), 'c%d..c%d' % (refs[0], refs[-1]) if refs else '-', home)
        if tag == 'COLOR':
            if last_ev[0]: print('EV FAIL %s' % last_ev[0])
            last_ev[0] = s
        else: print('EV %s %s' % (tag, s))
    return f
def pop():
    g = reg('ebp'); pri = u32(g + 0x40); pri -= (1 << 32) if pri >> 31 else 0
    key = u32(g + 0xc); key -= (1 << 32) if key >> 31 else 0
    print('POP g%x key=%d pri=%d refs=%d' % (u32(g + 0x1c), key, pri, u32(g + 0x24)))
# the chooser: at the point where it picks, the candidate is on the stack and the cost of each register
# is in a table indexed by register number. candidate: +0x20 the set still possible, +0x38 its
# preference list (+0 next, +4 register record, +8 weight).
CHCOST = 0x214f10
def s32(v): return v - (1 << 32) if v >> 31 else v
def ch():
    g = u32(reg('esp') + 0x20)
    own = ['%s:%d' % (REGS.get((u32(p + 4) - (BASE + REGTAB)) // 0x60, '?'), u32(p + 8)) for p in chain(u32(g + 0x38), 0, 20)]
    cost = ['%s:%d' % (REGS[r], s32(u32(BASE + CHCOST + 4 * r))) for r in (1, 2, 3, 4, 6, 7, 8) if u32(BASE + CHCOST + 4 * r)]
    print('CH g%x cost=%s own=[%s] set=%s' % (u32(g + 0x1c), ' '.join(cost), ','.join(own), regset(u32(g + 0x20))))
def regions():
    sp = reg('esp'); BI = blockindex(); C = {}
    if last_ev[0]: print('EV FAIL %s' % last_ev[0]); last_ev[0] = None
    for t, calls, S in walk(): C[t] = calls
    print('BL affected=%s all=%s' % (','.join('g%x' % x for x in bitset(u32(sp + 0x30))), regset(u32(sp + 0x34))))
    want_b = (os.environ.get('C2_BLOCKS') or '').split(',')
    for b, i in sorted(BI.items(), key=lambda x: x[1]):
        ft = u32(b + 0x1c)
        print('BL b%d c%s reg=%d used=%s P=%s S=%s' % (i, C.get(u32(ft), C.get(ft, '?')), u32(b + 0x38), regset(u32(b + 0x54)),
              ','.join(str(BI.get(u32(p + 8), -1)) for p in chain(u32(b + 8), 4)),
              ','.join(str(BI.get(u32(p + 0xc), -1)) for p in chain(u32(b + 0xc), 0))))
        if str(i) in want_b:
            t = ft; e = u32(u32(b) + 0x1c) if u32(b) else 0; n = 0
            while t and t != e and n < 80: print('BT b%d %s' % (i, tline(t))); t = u32(t); n += 1
nl_n = [0]
def newranges():
    nl_n[0] += 1
    if not VAR: return
    ids = set(g for g, m in homes().items() if m[1] == VAR)
    BI = blockindex(); C = {}
    for t, calls, S in walk(): C[t] = calls
    g = u32(reg('esp') + 4); k = 0
    while g and k < 64:
        k += 1
        if g in ids:
            m, b, last = u32(g + 0x10), u32(g + 0x28), u32(g + 0x2c); out = []
            while b:
                ft = u32(b + 0x1c)
                fl = ('i' if u32(b + 0x24) & m else '') + ('o' if u32(b + 0x28) & m else '') + ('S' if u32(b + 0x34) & m else '')
                if fl: out.append('b%d/c%s:%s' % (BI.get(b, -1), C.get(u32(ft), C.get(ft, '?')), fl))
                if b == last: break
                b = u32(b)
            print('NL %d g%x %s' % (nl_n[0], u32(g + 0x1c), ' '.join(out)))
        g = u32(g + 0x14)
# the used-register set is a sparse bit vector: block+0x54 -> head -> nodes (+0 base, +4 and +8 bits, +0xc next)
split_fn = [0]; split_n = [0]
def whatif():
    if split_fn[0] != fn[0]: split_fn[0] = fn[0]; split_n[0] = 0
    split_n[0] += 1
    if split_n[0] != int(os.environ.get('C2_MARKN', '1')): return
    B = sorted(blockindex().items(), key=lambda x: x[1])
    for spec in (os.environ.get('C2_MARK') or '').split(';'):
        if not spec: continue
        bi, r = [int(x) for x in spec.split(':')]; p = u32(B[bi][0] + 0x54); n = u32(p)
        while n and u32(n): n = u32(n + 0xc)
        if not n: print('MARK b%d: no node for registers 0..31' % bi); continue
        inf.write_memory(n + 4, (u32(n + 4) | 1 << r).to_bytes(4, 'little'))
        print('MARK b%d %s -> used=%s' % (bi, REGS.get(r, r), regset(p)))
    # predecessor edges: block+8 -> first edge, linked through +4, the predecessor at +8
    for spec in (os.environ.get('C2_PFIRST') or '').split(';'):
        if not spec: continue
        bi, pi = [int(x) for x in spec.split(':')]; b = B[bi][0]; E = chain(u32(b + 8), 4, 64)
        k = [e for e in E if u32(e + 8) == B[pi][0]]
        if not k: print('PFIRST b%d: no predecessor %d' % (bi, pi)); continue
        N = k + [e for e in E if e not in k]
        inf.write_memory(b + 8, N[0].to_bytes(4, 'little'))
        for x, y in zip(N, N[1:] + [0]): inf.write_memory(x + 4, y.to_bytes(4, 'little'))
        print('PFIRST b%d P=%s' % (bi, ','.join(str(dict(B).get(u32(p + 8), -1)) for p in chain(u32(b + 8), 4, 64))))
    for bi in (os.environ.get('C2_USED') or '').split(','):
        if bi:
            p = u32(B[int(bi)][0] + 0x54); n = u32(p)
            print('US b%s watch=%#x used=%s' % (bi, n + 4 if n else 0, regset(p)))
ADDRS = sorted((a, n) for n, a in BYNAME.items())
def routine(pc):
    import bisect
    i = bisect.bisect_right(ADDRS, (pc, '~')) - 1
    return '%s+%x' % (ADDRS[i][1], pc - ADDRS[i][0]) if i >= 0 and pc - ADDRS[i][0] < 0x4000 else '%x' % pc
class Watch(gdb.Breakpoint):
    def stop(self):
        sp = reg('esp')
        print('WW %s value=%x fn=%d stack: %s' % (routine(reg('eip')), u32(int(os.environ['C2_WADDR'], 0)), fn[0],
              ' '.join(routine(u32(sp + 4 * i)) for i in range(4))))
        return False
# the costing pass: at the per-block point N is in edi, the weight in ebp, the block and its two
# candidate lists on the stack. candidate: +6 bit 0x10 referenced in this block, +0xc key,
# +0x10 register record, +0x14 next, +0x18 reference cost in this block, +0x1c number.
sc_n = [0]
ADJ = dict((int(x.split(':')[0], 16), int(x.split(':')[1])) for x in (os.environ.get('C2_KEYADJ') or '').split(';') if x)
def sc_entry():
    sc_n[0] += 1
    print('SC %d class=%d' % (sc_n[0], u32(reg('esp') + 8)))
def sc_block():
    sp = reg('esp'); b = u32(sp + 0x1c); heads = (u32(sp + 0x20), u32(sp + 0x18))
    def lst(p):
        R = []
        for q in chain(p, 0x14, 200):
            R.append('g%x:%d%s%s' % (u32(q + 0x1c), u32(q + 0x18), 'r' if u8(q + 6) & 0x10 else '', 'A' if u32(q + 0x10) else ''))
        return ' '.join(R)
    print('SB b%d N=%d w=%d dead=[%s] live=[%s]' % (blockindex().get(b, -1), reg('edi'), reg('ebp'), lst(heads[0]), lst(heads[1])))
    if sc_n[0] == 1 and ADJ:
        for h in heads:
            for q in chain(h, 0x14, 200):
                n = u32(q + 0x1c)
                if n in ADJ:
                    inf.write_memory(q + 0xc, ((u32(q + 0xc) + ADJ.pop(n)) & 0xffffffff).to_bytes(4, 'little'))
                    print('KEYADJ g%x' % n)
def arm_split():
    def setf(): FUNC[0] = reg('edi')
    At(at('InsertAdditionalSplits'), whatif)
    if os.environ.get('C2_WADDR'): Watch('*(int*)%s' % os.environ['C2_WADDR'], gdb.BP_WATCHPOINT, gdb.WP_WRITE)
    At(at('Globregs', 0x1a0), setf)
    for off, tag in ((0x43e, 'SPILLDEFER'), (0x46a, 'DEFER'), (0x485, 'UNCOL'), (0x524, 'COLOR'), (0x536, 'CHOSEN')):
        At(at('Color', off), ev(tag))
    At(at('Color', 0x401), pop)
    if os.environ.get('C2_CH'): At(at('ChoosePhysReg', 0x2aa), ch)
    if os.environ.get('C2_SC'):
        At(at('Spillcosts'), sc_entry); At(at('Spillcosts', 0x1067), sc_block)
    At(at('InsertAdditionalSplits', 0x2be), regions)
    At(at('NewLiveRanges'), newranges)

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

# --- insert ---
# The tuple maker is called from gdb's top level: an inferior call made inside a breakpoint's stop() hangs.
target = []
class Insert(gdb.Breakpoint):
    def stop(self):
        if fn[0] != ONLY or target: return False
        t = u32(reg('esp') + 4); n = 0; C = []
        while u32(t + 0x10) and n < 30000: t = u32(t + 0x10); n += 1      # back to the function's first tuple
        while t and len(C) < 1000:
            if u32(t + 4) == FORCE: C.append(t)
            t = u32(t)
        nth = os.environ.get('C2_NTH')
        if nth is None:
            for i, c in enumerate(C): print('CAND %d\n%s' % (i, around(c, 3, 3)))
            target.append(0); return False
        target.append(C[int(nth)]); return True
def run_insert():
    Count(at('dop2_GetInitialTuples'), lambda: Insert('*%#x' % at('FgTryHeadMerge')))
    gdb.execute('continue')
    if not target or not target[0]: return
    c = target[0]
    for i in range(int(os.environ.get('C2_BACK', '0'))): c = u32(c + 0x10)
    gdb.execute('set $np = ((void*(*)(int))%#x)(0x%s)' % (at('TupMakePragma'), os.environ.get('C2_PRAGMA', '2fa')))
    p = int(gdb.parse_and_eval('$np')) & 0xffffffff; pv = u32(c + 0x10)
    for a, v in ((p + 0x10, pv), (c + 0x10, p), (p, c), (pv, p)): inf.write_memory(a, int(v).to_bytes(4, 'little'))
    print('INSERTED in front of\n' + around(c, 3, 3))
    gdb.execute('continue')

gdb.execute('set pagination off'); gdb.execute('set confirm off')
gdb.execute('starti')       # the DLL is not mapped yet: the first breakpoint must be a hardware one
inf = gdb.selected_inferior()
if MODE in ('regassign', 'deleted'): Count(at('RegSimpleAssignBody'), arm_ra)
elif MODE in ('sched', 'select'):
    Count(at('Schedule')); At(at('SchSchedGraph'), sched, hw=True)
    if MODE == 'select': At(at('SchSelectInstrs', 0x6e), sel, hw=True)    # ax = the unit verdict for the candidate in edi
elif MODE == 'split': Count(at('Globregs'), arm_split)
elif MODE in ('headmerge', 'force'): Count(at('dop2_GetInitialTuples'), arm_hm)
elif MODE == 'insert': run_insert()
else: raise gdb.GdbError('C2_MODE?')
if MODE != 'insert': gdb.execute('continue')
