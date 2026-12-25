# VC8: four back-end decisions, and forcing one to prove a residue `[vc8]`

Referenced from `SKILL.md`, from the symptom index of `byte-matching.md` and
from `vc8-regalloc.md`. Read it when the residue of a port is one of:

- the scratch registers (`eax`, `ecx`, `edx`) are one or two steps off from
  some point on, with the same instructions;
- two instructions of one block stand in the other order (two loads, a load
  and a store), nothing else differs;
- an instruction common to both arms of an `if` stands above the branch in
  one listing and inside the arms, or behind a store and reload, in the other;
- a value sits in a register over one stretch of a long function and is read
  from its home (or reloaded behind every call) over another, and the
  stretches differ between the listings.

Each of the four is ONE pass of the back end, and each was read out of the
compiler with the method of `vc8-operand-order.md` ('How it was found': the
vendor's public symbols, decompiling by name, the compiler under gdb). The
rules below are in our words; nothing of the vendor's is reproduced. Measured
on one build, `c2.dll` 14.00.50727.762 at `/O2 /Gy /GR /EHsc`.

**Status.** The head merge (section 3) has closed its port: the residue was
proven to be one decision by forcing it, a first reading of the pass gave a
wrong cause, a second forced experiment refuted that cause, and the pass
BEHIND the merge gave the source form (two consecutive `if` statements on
one condition; 15 lines to 0, no device). The global allocator's splitting
(section 4) took its port from 56 lines to 25 with a text that was not
applied (a redundant statement). Its last line pair has since been read
down to the allocator's arithmetic: the order key of the colouring loop is
known exactly and can be predicted per block, the residue is a second
candidate for one variable (a copy whose definition does not dominate its
uses) plus a WINDOW of two keys, and forcing the keys into that window
gives the image byte for byte. That port is now closed BY A STEERING
DEVICE: two no-code tests in two later blocks lower the copy's key and
the keys of its rivals together (section 4, 'A device that lands in the
window'). It is a match by device, on top of two statements placed for
their allocator effect; what the original had there is still unknown.
The rotation (section 1) has closed
two ports without a device: a dead arm that still takes its picks, and two
values that were named, not picks. The scheduler explains its residue and
says what cannot be the cause; its port is open, and its residue is now
one number: forced priorities give the image inside a window of one unit
of (path + successors) (section 2, 'The what-if on priorities'). What
all four buy is the end of blind respelling: a residue is stated as 'this
pass, this decision, this input'.

The order of the passes matters for reading a listing:

```
early tail duplication
-> global register allocation (values that cross a block)   (4)
-> scratch allocation of the remaining temporaries          (1)
-> peepholes over the coloured code, stack dead stores
-> late flow optimisations, up to 17 rounds; in the final
   group the head merge                                     (3)
-> code motion (a jump's target range moved up behind the
   jump), label coalescing, dead code behind a branch
-> a clean-up of moves, instruction scheduling, per block   (2)
-> a pair-removal pass, the SSE peephole, encoding
```

Two things follow from the order alone. A block boundary that exists while
the flow passes run can be gone when the scheduler runs (section 3 turns on
this). And nothing behind the final flow group changes the flow or removes a
marker: only the move clean-up (a register copy inside one value group, a
redundant `xor r,r`, a `push imm; pop r` whose value the register holds,
memory operands replaced by registers that hold them), the scheduler and the
encoder's own fix-ups.

## 1. The scratch rotation

**Where.** One routine walks the function's lowered instructions in block
order and colours, per instruction, first the sources and then the
destinations (public names `RegSimpleAssignBody`, `RegAssignSrcs`,
`RegAssignDsts`, `RegAssign`). Every destination that is still a temporary
register is coloured there, by the first rule that applies:

1. **Preference.** The instruction is a plain copy `mov t, reg` of a
   compatible type: `t` takes the source's register when that register is
   free and not in `t`'s conflict set. NO step of the rotation.
2. **Rotation.** Otherwise the list `eax, ecx, edx` is walked from a saved
   'next position', skipping a register that is busy or in `t`'s conflict set
   (a physical register defined inside `t`'s lifetime). The register taken is
   the pick; the next position becomes the one behind it.
3. **Spill** when none is free.

**What is not a step.** Everything that is already a physical register when
this pass runs:

- values that live across a block edge: they belong to the global allocator
  (the result of a ternary, a constant kept in a register because it is used
  several times, loop variables);
- the registers of `cdq` and of a division: the expansion is `eax <- value;
  cdq; sub eax,edx; mov t,eax; sar t,1`, and the `mov t,eax` is a preference
  copy;
- `this` for a call (`lea ecx,[...]` and `mov ecx,r` are physical);
- return values read in `eax`.

**The order of allocation is the order of the lowered instructions, not of
the emitted ones.** The scheduler runs later (section 2): a load that the
listing shows in front of a `cdq`, or stores that the listing shows delayed,
were coloured where the source put them. Count steps in source order.

**A hidden step** is a temporary coloured by rule 2 whose defining
instruction is deleted AFTER this pass: the rotation moved, the listing shows
nothing. The passes that delete behind the colouring are the peepholes over
the coloured code (a load from `[reg+off]` that another load or store of the
same base already covers; a dead indirect store; register copies;
rematerialisation) and the stack dead-store pass. The stack pass removes
stores into compiler temporaries only: a dead store into an address-taken
aggregate stays.

Measured over a whole tree (about 2,700 units, `C2_MODE=deleted`): a hidden
step is RARE, about a dozen true cases. Their sources:

| source of the vanished definition | leaves a frame cell |
|---|---|
| a struct copied and then partly overwritten through a pointer (`a[i] = a[j]; a[i].x = 0;`): the block copy is split at lowering, the overwritten member's store is a dead indirect store, it and its load go (seen in ports; a bare micro of the form did not reproduce it, so the surrounding code matters) | no |
| the vtable load of a virtual call whose arguments contain a call: loaded in front of the arguments, loaded again behind the inner call, the first load dead | no |
| two arms merged after allocation (section 3, and the tail merge) | no |
| an arm that a later pass proves dead: the failing arm of a checked accessor expanded inside the same check ('A dead arm still takes its picks', below) | no |
| a test temporary shared by two reads (the both-arms device `if (m * k) x = 1; else x = 1;` of `vc8-regalloc.md`, 'A scratch definition that vanishes'): the load and the store into the temporary's cell are both deleted, the cell stays | YES |
| pseudo instructions of an EH frame's register set-up | no (and not a lever) |

So when the image needs one more step at a point and has NO spare frame
cell, only the first four can be the cause. Check the window for them
before trying a spelling: a store through a register, a virtual call with a
call among its arguments, a branch whose arms could have been merged, a
test the compiler can prove from an enclosing one. If the
window has none of the four, no codeless read will supply the step:
scalar self-assignments, double reads of a member and struct
self-assignments of 4, 8 and 16 bytes are folded BEFORE lowering and never
reach this pass (about 30 forms measured on one port; narrows `vc8-regalloc.md`,
'A codeless second read of a value the function loads anyway': that works
only where the second read survives to lowering). A pair copied into a
record with one half overwritten gives the right picks and frame but keeps
its two instructions, because the record is address-taken.

**Working it.** `C2_MODE=regassign` prints every instruction as the pass
visits it and one line per coloured temporary with `pref` or `rot`, the
register and the next position before and after. Trace a micro of the window
first, then the port. Write the image's picks as a sequence and find the
first place where the two sequences differ by a step: that is where a
definition is missing or surplus, in source order.

**When the picks are not a rotation at all.** If one register is absent from
the picks over a stretch (the others alternate), a value is live in it across
the stretch: that is the GLOBAL allocator's live range, decided before this
pass, and the residue is where a live range was split or ended (a value
compared in memory in ours and in a register in the image, a reload behind a
call in the image only). Go to section 4.

**Which values are picks: named against unnamed.** `C2_MODE=regassign` with
the symbol behind each register operand shows what was physical before the
pass. On one port an inline's bounds-checked table read, expanded at two
sites, had the table pointer (a named local of the inline), a count that
crosses two nested checks and the first member of a pair all physical
already (the global allocator's), and only the last member was a pick. The
image's second site was the same trace with two MORE values as picks: the
table pointer read BEHIND the test and unnamed, and the first member as a
temporary.

- *Symptom:* at one expansion site of an inline the picks start from another
  position than ours and a pointer is loaded behind the test that guards it.
- *Source form:* the value unnamed, so that it is read where it is used: `if
  (i < p->n) return p->tab[i]; return 0;` (or the ternary) in place of a
  named `T *v = p->tab;` in front of the test; the two members assigned as
  two statements in place of a constructor or aggregate.
- *Evidence:* one port, about 40 texts. The unnamed form gave every register
  of the site (2 lines left, one store one place early: with `b = h; a = w;`
  the second load cannot pass the first store, because the destination is an
  address-taken local the source pointer may alias); every form that reads
  both members first makes the first one a field or parameter symbol again,
  physical, and the pick moves (12 lines). Not applied.
- *Confidence:* the reading (picks against physical) is measured; the source
  form was half of the answer. CLOSED by the next entry: with the unnamed
  form the site was one pick short, and the pick was in the accessor's dead
  arm. The named table local had been a compensation that fitted one site
  and a matched sibling only.

**A dead arm still takes its picks.** Code in an arm that a pass BEHIND the
colouring proves unreachable is coloured like any other: each temporary in
it takes its rotation step, then the arm is deleted. The listing shows
nothing and every pick behind is one step on.

- *Symptom:* a checked read through an inline accessor, expanded inside
  another test of the same bound (`n > i ? get(p, i) : 0`, with `get`
  testing `i < p->n` again). The image keeps ONE compare; our scratch
  picks behind the site are a step off, at one expansion site or at all,
  and a named local or a device that fixes one site breaks another.
- *Why:* the inner test repeats the outer one, but both survive the
  colouring; one compare and the inner failing arm go afterwards. What the
  accessor does when the check FAILS is therefore invisible in the image
  and still counts picks: `return 0;` has none, `return p->tab[0];` has one
  (the table load).
- *Source form:* the natural fail arms of a checked accessor, before any
  device: return the first element (`return p->tab[0];`, `return
  *p->tab;`, or the ternary: same code), return the last, a load-and-return
  of some default. On the port: `if (i < p->n) return p->tab[i]; return
  p->tab[0];`.
- *Evidence:* one port, 4 lines -> 0, both expansion sites from ONE text,
  and a matched sibling that expands the same accessor stays identical with
  it. Found by placing a codeless-read device inside the accessor's fail
  arm (0 lines at once, which says 'one vanishing pick in the dead arm'),
  then trying natural spellings of that arm: first element, pointer
  dereference and ternary all 0; last element 0 at one site only; a cast of
  the table pointer and clamping the index: not. About 70 texts on the size
  record, by-value getters, constructors and `__restrict` round the site
  had moved nothing.
- *Confidence:* **held** *(match, no device)*. One port; the mechanism
  (redundant compare deleted behind the colouring) was traced.
- *Behaviour:* the arm never runs where the accessor is only reached under
  the outer check; say so in the report, and check every caller.
- *Method note:* a device that gives 0 inside a dead arm is a LOCATOR, not
  a result: it says how many picks the arm holds. Replace it with the
  source that has that many loads.

**One step ahead is two steps behind: two NAMED values.** The rotation has
period 3. A site whose picks run one step ahead of ours (`lea eax` / `lea
ecx` in the image for our `lea edx` / `lea eax`) reads equally as two steps
BEHIND: two values in front of it that we compute as temporaries (two
picks) are named values in the original, coloured by the global allocator,
physical before this pass, no step.

- *Symptom:* scratch registers one step off from a point on, every search
  for one vanishing extra pick empty (ten rounds on the port: codeless
  reads, both-arms devices, named/unnamed single sweeps). The image looks
  like a plain rotation, because the global allocator hands its values the
  first free registers too.
- *Method:* solve it as a small system. Walk back from the residue to the
  last pick that is certain. List the loads between. Ask which SUBSET can
  be non-picks so that the remaining picks still land on the image's
  registers. On the port three loads stood in the window (image: `edx`,
  `eax`, `ecx`); only 'first a pick, the other two named' works. Then look
  for what names exactly those.
- *What makes a value a named one* (each measured with `C2_MODE=regassign`:
  the load shows a physical destination and no `rot` line):
  - an ARGUMENT OF AN INLINE CONSTRUCTOR (or inline function) whose use
    stands behind other stores of the body: `Box(0, k, s->w, H() / 2)` with
    `{ x = a; y = b; w = c; h = d; }`. The same load written `box.w =
    s->w;` is a temporary and a pick;
  - a named local initialised from a load and used in the NEXT statement's
    condition: `T *c = g->cfg; if (c->flag) v = 1;`. Statement order
    counts: an unrelated store written behind the declaration moved behind
    both loads (2 lines); in front of it, as the image orders it, 0.
- *Each alone looks wrong.* Only the constructor form: 30 lines for 24,
  the picks moved the wrong way. That is why sweeps that name or un-name
  ONE value at a time had recorded both as inert. A period-3 residue needs
  the pair; test pairs.
- *Evidence:* one port (a constructor), 24 lines -> 0, 858 of 858
  instructions, no device, no dead local. The record and a colour are
  temporaries with inline constructors passed by address to another
  constructor (`Prim p(&Box(..), &Colour(..), ..)`); the settings pointer
  is a named local.
- *Confidence:* **held** *(match)*. One port; both naming rules read off
  traces of the port and of a matched sibling.
- *A view or accessor kept only to stop a step may be needless:* on the
  matched sibling an integer read through a reference-view helper gives
  the same code as a plain read once it is a constructor argument (a named
  value, no step). Not changed there; check before copying such helpers.

**Read every matched caller of the same callee first.** The spelling above
was in the tree: a matched sibling builds the same kind of object from the
same member with temporaries passed by address, and its image, like the
port's, stores the colour BEFORE the box (arguments are evaluated right to
left, so the later argument's temporary is built first). A member-by-member
inline had never explained that store order. Before a micro bench of an
argument site, list the matched functions that call the same constructor
or function, read how each spells its arguments, and try those spellings.
*(one match; the rounds before it cost about ten sweeps)*

## 2. The instruction scheduler

**Where.** Per function, late: after the flow optimisations and the clean-up
of self-moves, before the pair-removal pass and encoding (public names
`Schedule`, `SchSchedGraph`, `DagBuildGraph`, `SchComputeStaticPriority`).

**Blocks.** A scheduling block ends at a branch, a label, the start of the
epilogue and a few pseudo instructions, or after 0x50 instructions. A call
does not end a block, but nothing moves across it.

**Edges** of the dependence graph, per pair of instructions: true register
dependence, anti, output, memory anti, control.

**Priority.**

```
priority = 0x8000 if the instruction is a load
         + 0x400 * (longest path to the block end + number of successors)
         (+ a large bonus for the flag setter in front of a branch)
path     = 1 + the largest (successor's path + edge weight)
```

The edge weight is the producer's latency on a true register dependence (1
for a load, 2 for an `add r,[m]`), 1 on a store followed by a load of
exactly that symbol, 0 on every other edge.

**The terms, exactly.** Read from the routine and checked against every
node of one function's dump: the priority is a sum of node flags and
counts, each shifted by an amount from a per-processor table. With the
table of the build measured:

| term | value |
|---|---|
| the flag setter of the block's branch (node flag 2) | 0x800000 |
| a load (flag 4) | 0x8000 |
| the longest path to the block end | 0x400 each |
| the node's outgoing EDGES (a control edge counts) | 0x400 each |
| on the block's longest path (flag 1), a store (flag 8) | 0 in every node dumped (the second has a term for one instruction class only) |

The routine then copies the sum into a SECOND field of the node, the
working priority, and the selection loop compares that copy. A routine
behind it can reset the copy from the static field (its conditions were
read, not exercised). Ties go by original order. The path of a node is
1 + the largest (successor's path + edge weight), so one unit of the sum
is one more dependent in the chain behind a node, one more edge out of it,
or one edge on that chain with weight 1 where the rival's has weight 0.

**It is a cycle simulation.** Each cycle the scheduler walks the ready list
in (priority, original order) and takes the first node whose execution unit
is free and whose earliest cycle has come. In the build measured every pick
used the cycle's one unit, so the result is one instruction per cycle in
priority order (`C2_MODE=select` prints each candidate with its cycle,
earliest cycle and unit verdict). So:

- **the schedule is a function of the instructions, the alias class of their
  symbols and the extent of the block, and of nothing else.** When two nodes
  have different priorities, no declaration order and no statement order can
  exchange them: compute the priorities of the IMAGE's instructions first.
  If they give our order, the original's block did not hold exactly these
  instructions when it was scheduled, and no respelling of them will do;

- loads float up, in front of everything that does not feed them;
- **two loads swap exactly when (path + successors) of the later one exceeds
  the earlier one's.** A two-line residue of two exchanged loads is a
  difference of ONE in that sum: one more instruction hanging off one load's
  chain when the block was scheduled, or one more user;
- a block of more than 0x50 instructions is cut, and the cut moves with any
  instruction added in front: a long straight-line function can reschedule
  far from an edit.

**What does not move it** (one port, same edges and priorities in the dump):
the global declared as `*const` extern, as a reference, as a static;
`__declspec(noalias)` on the callee. Making the callee's body visible or
inline moved it, and for the worse (the callee's instructions enter the
block).

**Why no declaration of a global helps.** Read from the graph builder: a
load of a global always goes on the generic memory list, so it has an edge
to the next call whatever the global is. Measured inert on the same port,
same code each: a static member, a struct member, an array element, `extern
"C"`, an integer cast of the address, `operator->` of a wrapper, a `const`
struct, `__restrict`. A `volatile` operand is different: it chains with the
next volatile access, so `volatile` on both loads does order them, but it
un-shares every other read of them (far more instructions): not a source.

**What can make a block differ with the same final bytes** (the list to work
from when the image's own instructions give our order):

- a block boundary between the two instructions at scheduling time (a
  branch, a switch, a label, the exit, the start of the epilogue, the 0x50
  cut);
- a control point between them: a call, inline assembly, a stack adjustment
  pseudo instruction, a state push, `fwait`/`emms`/`pushf`/`int`;
- one more successor of one of them (an instruction in front of the call
  that uses or redefines its register).

**Two intrinsics are control points that emit nothing.** `__annotation(L"x")`
and `_ReadWriteBarrier()` (declared `extern "C"` and named in `#pragma
intrinsic`) each become a node of their own with the control-point flag:
every earlier node of the block gets a control edge to it, every later one
an edge from it, and the object has the same length (the same instruction
count in ten texts). So the second item of the list can be TESTED from
source, as a locator: put one between two statements and read the
schedule.

- *What it does:* everything written in front of it is scheduled in front
  of it, everything behind it behind. Both intrinsics gave the same code
  at four of five positions.
- *What it cannot do:* exchange two instructions against statement order;
  and it does not leave a SHRINK-WRAPPED SAVE where the image has it. The
  save of a callee-saved register that is placed in a block (not in the
  prologue) is a pseudo instruction at the head of that block and an
  ordinary node: an anti edge to the first definition of the register,
  stack edges to the pushes, no load bonus. It therefore sinks below every
  ready load (`mov edi,[..]; mov ebx,[..]; push ebp; mov ebp,[..]`). Which
  BLOCK gets the save is decided before scheduling, from which blocks use
  the register and whether all of a block's predecessors do (read from the
  placement routine); a control point is neither a block boundary nor a
  register use, so it never moves the save to another block. Inside the
  block the save stays in FRONT of the control point: with the control
  point leading the block's statements the save is pinned at the block's
  top, above loads the image has in front of it.
- *Evidence:* one port, base 2 lines; two intrinsics at five positions of
  an inline copy constructor expanded into the block: 4, 4, 6, 6 and 14
  lines (one position 4 against 14 between the two intrinsics). The dump
  shows the node (flag 0x20, control edges both ways) and the save in
  front of it. *Confidence:* measured on one block; no match.
- *Use:* a block whose image has loads ABOVE a shrink-wrapped save, or two
  loads against statement order, held no control point among them when it
  was scheduled. That closes the second item of the list for such a block
  in ten compiles; do not sweep barriers further.

Ruled out as sources of the first on one port (2 lines, two exchanged
loads, **open**): an unreferenced user label behind the first load (a user
label is no control point and is taken out of the graph), `do { } while
(0)`, an empty or all-default `switch` on the loaded value (folded early),
a record whose address is taken. And over a whole tree's listings (about
2,800) a label that no jump or table refers to stands only behind a
conditional jump or inside a duplicated epilogue: phantom mid-block labels
do not occur, so do not look for one.

**Delayed stores come out in reverse statement order,** and a load passes a
store only when the two cannot alias: a store into an address-taken local
keeps every later load through a pointer behind it.

**The pair-removal pass behind it** deletes `mov T,rA; mov rB,T` pairs. Over
a whole tree it fired 7 times in about 2,500 units: it is not a general
explanation for 'an instruction that existed when the block was scheduled',
and no self-move reaches the scheduler (they are cleaned first). The pseudo
instructions present at scheduling time are only prologue, epilogue, entry,
exit and block markers, the EH state push, the switch and inline-asm
markers.

**The what-if on priorities: the residue as a window of one number.**
`C2_MODE=sched C2_FN=<n> C2_PBLOCK=<k> C2_PRIO='<seq>:<hex>;...'` overwrites
the priority of single nodes when the block's graph is complete and lets
the compiler run on.

- **Write both fields:** the static priority and its working copy.
  Measured: the static field alone leaves the object unchanged (the copy
  was already made); the copy alone worked on the block tried, but it can
  be reset from the static field.
- *On the open port* (two exchanged loads, 2 lines): the first load of a
  pointer chain `g->m` has 0xbc00 (path 13, two edges), the member load the
  image has in front of it 0xb800 (12 + 2), original order member first.

  | forced | object against the image |
  |---|---|
  | chain load 0xb800, 0xb400 or 0xb000 | identical (135 of 135 instructions) |
  | chain load 0xac00 or lower | 4 lines: it ties with three other loads and goes by original order |
  | member load 0xbc00 or higher, chain unchanged | identical |

  So the window is: the chain's first load at (path + successors) 12 to 14
  where ours has 15, or the member load at 15 or more where ours has 14.
  ONE unit, and nothing else in the function differs.
- *Where the unit sits:* both loads have two edges (their dependent and
  the call, the second a memory edge). The chain's path is one longer
  because its dependent is a load that feeds the call in a register (edge
  weight 1), and the member's dependent is a store into an outgoing
  temporary (weight 0 into the call). The image's block therefore had the
  chain one shorter, or one more edge out of the member load, with the
  same final bytes.
- *What does not supply the unit* (same port, each compiled; 2 lines
  unless noted): the copied member declared as a full-width bit-field,
  `unsigned`, `long`, `mutable`, `__w64`, aligned, inside an anonymous
  struct or union; an empty destructor or a user copy constructor on
  either record; the global DEFINED in the unit, `selectany`, `static`
  with a setter, in an anonymous namespace, in a data or bss section of
  its own, `allocate`d; `const` in a read-only section of its own: 6;
  `volatile` on either operand, by declaration or by cast: over 100.
- **No-code devices cannot supply it either, alone or in pairs.** A device
  that leaves no instruction leaves no node, and the priority is made of
  nodes and edges only. Swept on the same block: 1,115 single devices at 15
  points of the block's statements and of the two inlines expanded into it
  (dead reads and copies, self-assignments, address-taking, empty-arm and
  both-arms tests, a dead local), 1,030 compiled, 702 inert, the rest
  worse; 50,784 pairs with at least one non-inert member: none below the
  base, 33 back at it; a random 20,000 of the 246,051 pairs of two inert
  devices: 19,991 inert, one worse, none better. With the 67,000 single
  variants of the round before (`rewrite-search.md`, 'Template sweeps over
  structure'), that closes the device route for a scheduler residue: TWO
  INERT DEVICES STAY INERT here, unlike reference counts, where two halves
  add up.
- A forced object is evidence, never a result ('The forced experiment').

**Working it.** `C2_MODE=sched C2_OPERANDS=1` prints each block's nodes with
priority, path, successor count, original order, flags and edges (kind and
weight). Find the block (grep the operands), read the two nodes, and state
the residue as 'node A needs path + successors one higher (or B one
lower)'. FORCE that statement before anything else (`C2_PRIO`): ten runs
give the window and prove the block is otherwise right. Then look for the
source form that gives A one more dependent instruction, or one more
edge, in that block with the same final bytes; if none exists, stop. Do
not sweep devices at it.

## 3. The late head merge of two arms

**Where.** In the last flow optimisations, after register allocation and
before scheduling (public names `FgTryHeadMerge`, `FgDoHeadMerge`,
`FgMdInstrsMatch`; the caller is `FgDoLateFlowOpts`, and the group that runs
it is `dop2_FinalFlowOpts`, which then runs `FgCodeMotion`,
`FgCoalesceLabels` and a dead-code pass). It is tried at every conditional
jump whose target label has ONE reference and an unconditional jump or
return in front, with both arms non-empty, and it is tried AGAIN in each of
the late rounds (five times at one jump in one compile): a blocker that
exists only in an early round, such as a label nothing refers to or a jump
to the next instruction, does not survive to the last try. It moves
instructions that START both arms of a
conditional in front of the branch. This, not a hoist in the optimizer, is
what puts an argument-area `sub esp,N` or a common call's argument loads
above an `if` whose two arms make the same call.

**What merges.** The pass compares the heads of the two arms pairwise
(instructions with no dependence on an earlier one in the arm) and moves a
pair when all of these hold:

- **The two instructions match:** same opcode, and both operand lists equal
  operand by operand (same count, kind, compatible type, register,
  constant). For an argument-area `sub esp,N` the destination list holds its
  own stack temporary, the flags, and one stack temporary for every further
  push of the call that was turned into a store; the sources are `esp` and
  N. A different number of converted pushes, or another N, in one arm breaks
  the match.
- **Each is a head in its arm:** no unmatched instruction in front of it
  defines or uses what it touches (`esp`, flags). The arm, for this pass,
  ENDS AT THE FIRST LABEL: the dependence graph of an arm is built once per
  attempt over the instructions up to a label, a marker pseudo instruction
  (a user label is not one: it is skipped and taken out of the graph), a
  branch, or 30 instructions. What stands behind a label in the arm is not
  offered to the merge at all.
- **It does not interfere with the flag setter:** none of its sources is
  defined, and none of its non-flag destinations used, between the compare
  and the conditional jump.
- When the instruction in front of the conditional jump is NOT the flag
  setter (or reads flags), merged instructions go directly in front of the
  jump, and everything that defines flags stays in the arms: neither a `sub`
  nor a call is merged then. The pass also falls into this mode after a
  sweep in which nothing merged and one pair interfered with the flag
  setter.
- The comparison refuses instructions that touch the stack pointer or a
  stack symbol only while a flag is set that the TAIL merge sets for itself
  (frame register `esp`); it is never set during the head merge. Do not
  look there.

**Two consecutive `if` statements on one condition keep the second
statement's heads in the arms.** This is the source form behind 'the common
`sub esp,N` stays in the arms while the call's loads are above the branch'.

- *Symptom:* identical instructions at the top of both arms of an `if/else`
  that the image did NOT merge in front of the test (an argument-area `sub
  esp,N`, equal loads or stores), while EARLIER identical instructions of
  the same arms were merged; the `sub` then sits between a cast's store and
  its reload, or above the arm's first x87 instructions. More generally: one
  conditional jump where the source needs the same condition for two
  separate things.
- *Source form:* `if (c) X1; else Y1; if (c) X2; else Y2;` in place of `if
  (c) { X1; X2; } else { Y1; Y2; }`. On the port: the assignment of a
  computed heading (plain in one arm, plus a constant in the other) as its
  own `if/else`, then `if (c) { call(...); test } else { call(...); test }`.
- *Why:* the two statements compile to ONE test (the second is redundant
  once the common head of X1/Y1 is merged in front of it and X1/Y1 leave the
  flags alone) and to the layout X1 X2 / Y1 Y2, but while the flow passes
  run each arm is still two blocks, `X1; jmp L` ... `L: X2`. The merge sees
  X1 and Y1 only. Code motion then moves X2 up behind X1, deletes the jump
  and the label, and the scheduler, which runs later, sees one block and
  interleaves X1 with X2. The final bytes show one arm and no trace of the
  split.
- *Evidence:* a micro bench of the site, where two or three consecutive
  `if`s (locals inside or outside the arms, the second test inverted) all
  gave the image's order and `goto` forms did not; reproduced on a fresh
  two-function micro (the one-statement form merges the `sub` above the
  compare, the two-statement form leaves it in the arms above the first
  `fld`); the port 15 lines -> 0, 371 of 371 instructions, no device, no
  behaviour change.
- *Confidence:* **held** *(match)*. One port so far; the mechanism was read
  from the passes and predicts the micro.
- *Not the same thing,* and measured as still merged in earlier benches: `if
  (a) X; if (!a) Y;` (no `else`, so no second pair of arms), and a repeated
  test of the condition round the call alone. The form needs each ARM cut in
  two: both statements have both arms.

**Consequence.** Merging is all-or-nothing per instruction but not per arm:
the image can have the common `fld; fld; call` above the branch and the
`sub esp,N` left in the arms. The scheduler then places the `sub` by its own
rule, which gives the familiar `fstp [tv]; sub esp,N; fld [tv]` (the entry
'The slot between a cast's `fstp [tv]` and `fld [tv]`' in `vc8-regalloc.md`
is this).

**What did not move it** (one port, figure unchanged; the port was closed
later by the two-statement form above): an unreferenced user
label in either arm or both; `for (;;) { ... break; }`, `switch (0) {
default: }` and `while (1) { ... if (1) break; }` round the call. Computing
the common value once in front of the `if` moved registers everywhere (far
worse): the call was in both arms in the original too. Moving the leading
statements into the arms: far worse. Also inert, on a micro of the site: a
by-value record argument (the image's order in one arm, but the other arm
builds the record through integer copies; this compiler never fills a
by-value record in the argument area with x87 stores), `__assume` and
`__noop` (no instruction, no marker), every `#pragma` the compiler accepts
inside a function body, nested blocks with locals in one arm or both, an
inline call (even an empty one) between the common call and the arm's call.
The markers that bracket an inline expansion are removed before code
generation, and an optimised compile gets no block markers from the front
end (its object has no block records even with debug information on).

**Working it.** `C2_MODE=headmerge` prints every pair compared with the
verdict, the flag-setter verdict, and the arm's first instructions at each
attempt. Read which pairs merged in our compile; the image's listing says
which merged in the original.

## 4. The global allocator's live-range splitting

**Where.** In front of everything above (public names `Globregs`, `Color`,
`InsertAdditionalSplits`, `NewLiveRanges`, `SpillObvious`). `Globregs` makes
one candidate ('globreg') per value that crosses a block: each named local
and parameter, each enregistered constant (0, 1, -1 and the small constants
a function uses repeatedly), each `static` local and the guard word of
function-level statics. After it a variable is ONE candidate with one load
at its entry. The PIECES of a variable that a listing shows (in `edx` here,
in memory there, in `ebx` further down) are made later, by the colouring
loop:

- Candidates are coloured in priority order (about 2 per reference). Each
  keeps a set of registers still possible; every coloured neighbour that
  conflicts removes its register from the set.
- A candidate whose set becomes empty is SPLIT, the pieces that are not
  worth a load go to memory at once, and the other pieces re-enter the list
  with their own priorities.
- A piece that crosses calls can still take a scratch register: it is split
  again with a reload behind the calls. The reload stands behind a call that
  ends its block's body or in a guard block; a call in the middle of a body
  inside the piece showed none on the one function read (so 'no reload
  behind this call' in the image means only that the body lies inside the
  piece, nothing special about the body).

**The bulk split works on regions shared by every candidate split in that
round.** With three or more uncolourable candidates and a function of 100
blocks or more, the splitter walks the blocks in LAYOUT order:

- a block that holds none of the affected candidates is skipped;
- a block whose used-register set (physical uses, calls, candidates already
  coloured there) is full gets cuts inside the block;
- otherwise the block JOINS THE REGION OF ITS FIRST PREDECESSOR, in the
  order of its predecessor list (then its successors), for which a register
  is still free once the block's used set is added; the region absorbs the
  block's used set. If no neighbour's region can take it, it opens a new
  region;
- split points go on every edge between two regions, and EVERY candidate of
  the round is cut at the same borders.

So a piece border is decided by three things: the registers coloured so far
in all blocks since the region began, the layout, and the ORDER of a block's
predecessor list. A rule that fitted every text measured: a block with a
successor in another region gets the split bit, and a variable that is live
across that border has its references IN that block sent to memory. That
was the outside view; the routine's second phase, read since, is more
exact:

- **A register a block already uses does not keep it out of a region that
  holds the same register.** Only the union counts. (A mark of register R
  on a block inside a region that already has R is a no-op: measured.)
- **Split bits go on the minority side of a join.** For a block B:
  - some but not all predecessors of B are in B's region: each predecessor
    OUTSIDE it gets the split bit;
  - no predecessor is in B's region: B itself gets it and the predecessors
    are untouched;
  - successors are handled the same way: a test block with ONE successor in
    another region marks that successor, not itself.
- *Consequence, and the exact reason the `else` form below works:* the tests
  of an `if` chain lose a variable's register only when the join behind the
  body has SOME predecessors in its own region (the body's end, the airlock)
  and the tests' false edges are among the others. A block of its own on
  the false edges takes the tests off the join's predecessor list.
- *Evidence:* read from the routine; consistent with the marked-block sweep
  below and with the region dumps of every text measured. *Confidence:* read and measured on one
  function; no match rests on it.

**The order of a predecessor list is not a source lever.** Read from the
flow-graph builder and forced:

- A block's predecessors are one arc per entry of its label's
  branch-reference list, in list order, then the FALL-THROUGH arc last.
  Measured list order for nested tests: the innermost `if`'s false edge
  first, then the enclosing tests in source order.
- **An airlock's arc is always PREPENDED.** So an airlock into a join is its
  first predecessor whatever the source looks like, and no spelling of the
  condition in front reorders it.
- **Whether there is an airlock is forced too.** A candidate that the
  predecessor's call kills is reloaded at the END of a predecessor with one
  successor, and in an airlock block when the predecessor has two; the
  routine has no placement on the join's side. (The liveness-extension test
  in front of it was read, not traced.)
- *Evidence:* moving another predecessor to the front under gdb
  (`C2_PFIRST='<join>:<test block>'`), so that the join takes the tests'
  region, wrecked the function (855 lines), and so did the one source form
  that does the same (the redundant `else` on all three nested tests). On
  that port the image therefore needs the join OUTSIDE the tests' region: a
  round spent on reordering predecessors was aimed at a state the image
  does not have. *Confidence:* read and forced; it closes a lead, no match.

**Airlocks.** `Globregs` puts a small block on the edge that leaves a block
ending in a call, to reload a candidate there (the guard word of statics is
the usual one). Such a block is a predecessor like any other, and it hangs
off the body it leaves. When it is the FIRST predecessor of the join behind
an `if` chain, the join takes the region of the chain's body, every test
block of the chain then has a successor in another region, and a variable
tested there is read from memory in those tests.

**An `else` arm that emits nothing changes the regions.**

- *Symptom:* in a long function (a message or state dispatcher with many
  guarded handlers) a variable is compared in memory in the tests of one
  handler and in a register in the image, and from there on the piece
  structure differs: which register the next stretch takes, where the
  reloads are. The port often carries compensations in the body behind (a
  getter where a member read would do, a setter) that exist only to steer
  scratch registers the lost piece should have held.
- *Source form:* one block on the FALSE edges of the handler's tests: `if (a
  && b && c) { body } else X;`. With it the tests' successors are X and the
  next test, all in the tests' own region; only X borders the body's region,
  and the tests keep the variable's register. X has to exist when the
  colouring runs and leave no code.
- *Evidence:* one port, 56 lines -> 25, every instruction of the image but
  one (a home read against a register push at the function's last call).
  The block dumps of the two texts show the region of the join and of each
  test changing exactly as the rule says, and the compensations in the body
  behind became plain statements again. The only X found is a REDUNDANT
  assignment (`else flag = 0;` where the flag is 0 on that path: a
  definition of a variable with several definitions, removed when the
  constant is rematerialised). Folded before the colouring and so without
  effect: an empty `else`, a cast copy of a pointer, `v = v`, `v |= 0`, a
  dead local, a named condition, a ternary, three inline predicate forms. A
  trailing statement at the END of the body (`flag = 0;`, a second `done =
  1;`, `done |= 1;`) also moves the join to the tests' region and gives the
  image's borders at the first split, but the long piece then takes another
  register (far worse).
- *Confidence:* the mechanism is measured (region dumps, two rounds); the
  text was NOT applied: a redundant statement placed for its effect on the
  allocator is padding in the sense of `vc8-operand-order.md`, 'Devices that
  move numbering without code', and it is not a match. What it establishes
  is the shape of the original: a block on those false edges that survived
  until the colouring. The natural construct for it is open; untried
  candidates are an `else` whose content is removed late for another
  reason and a shared exit the failing tests jump to.
- *It is fragile in a telling way:* a second redundant assignment of the
  same kind at the function's end, or on one particular other handler, undid
  it; on five further handlers it was neutral; on all handlers it wrecked
  the function. One edge's block moved one join.

- *More on what X can be (three later rounds, about 450 texts, same port):*
  - `else;`, `else v = v;` on any variable: the result of no `else`. X must
    be an assignment that survives.
  - **A variable whose definitions are all the same constant is folded
    before the colouring, whatever uses it.** A third flag `z` (0 at its
    declaration, 0 on the edge, 0 in the `else`) leaves nothing; with a tail
    that tests it, jump threading makes the other constant dead and it folds
    again. Only a variable whose DIFFERENT constants really meet at a use
    (the function's result: 0 and 1 at the `return`) keeps equal definitions
    until the colouring. So in a given function there may be exactly one
    variable that can carry such a block.
  - **Any block on the flag-true edge at the join works too; what it holds
    decides the price.** `if (flag) v = -1;`, `if (flag) result = 0;` and
    `if (flag) flag = 1;` in front of the next handler each gave the image's
    block at the last call in a REAL compile (no what-if). The first two
    cost their own instructions or the entry picks; the third moves the
    flag's store.
  - **Two redundant definitions that together cover every path cut the top
    definition off.** With the `else` arm and the join block both defining
    the result, the definition at the top reaches only the early exit and
    becomes a short candidate of its own, coloured early; it is copied to
    `eax` at the exit and so prefers `eax`, and the entry's scratch picks
    exchange. Reads of the variable in front of the join do not lengthen
    it (folded). So at most ONE of two such blocks is a definition.
  - `__assume`, `__noop`, an empty `__asm { }` block: no tuple, no effect.
    A label-only `__asm` block is a barrier (worse).
  - It is also a KEY device ('The order key, exactly', below): it adds a
    block with references inside the ranges that cross it and lowers their
    keys. Judge a variant of it by the keys it moves, not only by regions.

**What the redundant `else` really does.** Read from the tuples in front of
the colouring: without it the flag is constant-propagated (the exit holds
the constant, the flag is no long candidate). With `else flag = 0;` there
are two equal definitions, propagation fails, the flag is one of the
round's uncolourable long candidates and X is a real block. So the shape
the image needs is: that variable LIVE and not constant across the
handlers, with a definition on the tests' false edges. A second definition
of the same kind near the function's end undoes it.

**The order of the colouring loop is a key, not the priority.** Each
candidate carries an order key beside its priority (`EV` lines print both).
The loop takes candidates by DESCENDING key: first every candidate with a
positive key, then those with priority <= 0 are deferred to memory, then
the negative keys. The key falls with the span of the candidate (how it is
computed is the next entry): on the
function read, `this` had 530, a parameter 43, a pointer used through two
handlers 35, a constant 1 used in one block 24, a constant used across ten
calls -56, across ten further ones -145. A candidate is coloured when its
priority is at least 1, or 0 with first block = last block and three or
more references. Consequences:

- the candidate whose colouring empties another's set and starts the bulk
  split is the first NEGATIVE key (there: a small constant held across
  many calls). Everything short was coloured before it;
- 'coloured before the split' therefore means SHORT (a few blocks). A use
  added far away to make a candidate count more lengthens it and moves it
  BEHIND the trigger: a fourth use of a held constant at a handler's end
  extended the constant's register and changed nothing at the split.

**The order key, exactly.** The costing pass (public name `Spillcosts`)
computes it in front of every round, as a sum over the function's blocks.
For one block let N = the number of DISTINCT candidates referenced in it
(every kind counts: variables, enregistered constants even at cost 0, the
values of statics, the guard word), times the block's weight (1 outside
loops; loops were not measured):

| the candidate in that block | adds to its key |
|---|---|
| is referenced there | + (the sum of its reference costs in the block) x N |
| is live through it without a reference | - N |
| already has a register | nothing |

A reference costs 2 for a use or a definition of a variable and 0 or 1 for
an immediate. The enter-loads and exit-stores of a piece lower its
PRIORITY, not its key. The list is sorted by descending key; ties go by
another field of the candidate that was not identified.

- *Evidence:* with the per-block trace (`C2_SC=1`, `SB` lines) summed by
  `tools/c2-keys.py`, every key the colouring loop printed on the function
  read was reproduced EXACTLY. Two worked cases: a copy variable with one
  definition block (+6), eight use blocks (+4 each) and the blocks it crosses
  (-80) has -42; a small constant referenced in two blocks (+2, +5) and
  live through 24 others (-63) has -56. *Confidence:* exact on one function
  of about 180 blocks without loops; no match rests on it.
- So the key is not 'about 8 times the priority minus the span', which is
  what the events suggest and what one round worked from. A crossed block
  costs its N: a busy block (a call with many arguments, a test of three
  candidates) costs five to eight, an empty edge block one.
- **What moves a key without moving code** follows from the table:
  - a block added or removed inside a candidate's live-through stretch: its
    N, on every candidate that crosses it;
  - one more candidate referenced in a block (a constant that gets a
    register, a static's value): +1 on that block's N, so -1 for every
    candidate crossing it and +cost for every candidate referenced in it;
  - the form of a condition: `if (flag != 1) m = v;` against `if (!flag) m
    = v;` gave identical code and a key of -36 against -42 (priority 20
    against 16). The only spelling found that moved a key with the same
    code; one measurement.
- **Predict before compiling.** `c2-keys.py TRACE g<n>` lists the
  contribution of every block to one key; edit the list by hand for the
  planned change and read the new key. A compile-and-score takes a tenth of
  a second and a trace five, so screen wide sweeps by score and trace only
  the survivors.

**Rounds, and when a bulk split fires.** `POP` lines print every candidate
as it comes off the worklist.

- The split fires IMMEDIATELY behind the colouring that leaves three or
  more candidates without a register, not at the end of the list. That
  colouring is the trigger.
- Candidates behind the trigger in key order are not looked at in that
  round. They keep their keys and are coloured in the next round, among
  the pieces the split made.
- A block's used set at the first split therefore holds the round-1
  colourings only: every candidate of the split's affected set is still
  uncoloured.
- So one key relation decides two things at once: whether a short
  candidate is coloured as a WHOLE in round 1 (key above the trigger's) or
  in round 2 after the pieces with higher keys, and WHICH colouring is the
  trigger. A text in which a new candidate took the last callee-saved
  register early made that candidate the trigger; the former trigger was
  never popped in round 1, the early regions had no such register in their
  used sets, and the function's first third recoloured (length off by 44).
- **Nothing takes a register back.** The `UNCOL` event is the handling of
  the CURRENT candidate when its set is already empty at its turn; it is not
  an un-colouring and it did not fire once on the function read. Constants
  go back to immediates only for candidates that are split or affected, that
  is not yet coloured. 'A constant coloured before the split that later
  vanishes' does not exist.
- A what-if at the second split (`C2_MARKN=2`) is possible, but check the
  trace first: on the port the piece in question triggers the second split
  itself and is not in its affected set, so nothing there can cut it.

**Which register the chooser takes.** Partly read from the chooser
(`ChoosePhysReg`), partly from events:

- It builds a cost per register from the candidate's conflicting
  neighbours: a neighbour with priority 1 or more adds weight to ITS
  preferred registers, and a register that is a neighbour's ONLY remaining
  choice gets that neighbour's priority times 100. A candidate therefore
  avoids the register its long neighbours still need. *(read, then
  measured: `C2_CH=1` prints the cost per register at each pick)*
- **So a first-round candidate cannot take the last register.** Late in
  round 1 the long candidates that conflict with everything coloured so
  far have one register left, the same one, and each adds 100 times its
  priority to it.
  On the function read the costs stood at 18,900 for that register and 0
  for the other when a short candidate with BOTH in its set had its turn,
  just in front of the trigger: it took the other. The trigger itself took
  the pressed register only because nothing else was in its set (cost
  18,000, one choice). In round 2, with the long candidates split, the
  same register cost 1,000 to 1,900. Consequence for a residue 'two values
  hold each other's callee-saved register': if the image has the short
  one in the register the long ones needed, the short one was NOT coloured
  in round 1, whatever its neighbours were. Move it behind the trigger
  (its key), not its preferences.
- The candidate's own preference weights are subtracted from the same
  cost (a candidate with weight 10 on `ecx` showed -9 there). *(measured)*
- A candidate copied to a physical register prefers it (a result copied to
  `eax` at the exit takes `eax`). *(read off events)*
- With both free and no neighbour pressing, a call-crossing dword took `ebp`
  before `ebx` in every event read; `ebx` came first only when `ebp`, `esi`
  and `edi` were busy. A byte-sized value needs a byte register and takes
  `ebx` anywhere; but `bool` or `char` flags as a way to place `ebx`
  changed 225 to 320 lines on the port. *(observed, not read)*
- After a split, a piece prefers a register already in its region's used
  set. *(observed)*
- *Symptom this explains:* two values hold each other's callee-saved
  register from some point on, nothing else differs. It is the ORDER in
  which the two were coloured (their keys, and the round each was coloured
  in), not a property of either value.

**Who writes a block's used-register set.** Found with a hardware
watchpoint on one block's set (`C2_USED`, `C2_WADDR`). Three writers only:

1. the split-point initialiser (`InitialSplitPoints`): the PHYSICAL
   register operands of the block's tuples, and the kill-set operand of
   its call tuples;
2. the same routine's pressure path, which makes a split point where seven
   or more values are live at a tuple (the maximum on the function read
   was 3: not a factor in ordinary code);
3. the register chooser (`ChoosePhysReg`), once per candidate coloured in
   the block.

So 'register R is in block B's used set at the first split' has three
possible sources and no others, and two are closed for a callee-saved R:

- **A call's kill set never holds a callee-saved register.** The back end
  does keep, per function compiled earlier in the unit, the set of
  registers its tuples define, and uses it when it builds a call's kill
  set (`LoAddCallScratchRegs`). But a fixed per-register flag excludes
  `ebx`, `ebp`, `esi`, `edi` and `esp` before the callee's set is looked
  at. The callee's known set can only REMOVE `eax`, `ecx`, `edx` and the
  x87/SSE classes from the kill set. Confirmed by experiment: the callee's
  body in view as a non-leaf, and as a `noinline` leaf that pushes `ebx`:
  the caller's block had the same integer used set, the object was the
  same. Custom conventions need link-time code generation and a static
  callee. *(read from the routine and measured; closes 'a callee whose
  known kill set holds the register' as a lead for good)*
- **A physical callee-saved operand in front of the colouring exists only
  for inline assembly.** What lowering emits for C++ names `ecx`, `eax`,
  `edx` (calls, returns, division), `cl` (shifts), `esi`/`edi`/`ecx`
  (block moves). Nothing names `ebx`. The inline-asm tuple does, and it
  leaves code.
- **What is left is a candidate coloured there and gone afterwards, and
  only one kind goes:** a COPY between two candidates of the same colour
  (`r <- r`, deleted). A coloured candidate's dead definition does NOT
  vanish: a real value held across a call to occupy the register cut the
  block off as wanted, and stayed as a web that exchanged two other
  registers through half the function (160 lines). The invisible user
  must be a copy web whose partner is the visible web of those blocks: a
  second variable the compiler cannot identify with the first when the
  candidates are built, and which shares its register afterwards.
  - Not it: `int m = v;` in any position (the compiler proves `m == v`
    and makes one candidate: same code); `m` assigned in both arms of an
    earlier `if`; the call through inline wrappers of five kinds (by-value
    parameters, `__forceinline`, a member of a derived view: all coalesced
    before the colouring).
  - A copy the compiler can tell apart (from another parameter, from an
    opaque call) recolours the whole function (150 to 200 lines).
  - Tried since, all unified with the original before the colouring (same
    code): the copy as a by-value or const-reference parameter of an inline
    predicate; a copy of another type (`long`, `unsigned`, an enum, a
    pointer, a cast chain); the variable as the single member of a by-value
    record parameter. Also closed: the value of a `static` and the pieces of
    the guard word (the first would keep its load, the second is never
    coloured at priority 0 over several blocks, and a coloured piece is
    never folded back into a memory operand).
  - **Resolved in kind** by the next entry: the user does not vanish. It is
    a second candidate for the same variable, short enough to be coloured
    before the trigger.

**The what-if on used sets: the residue as one bit of allocator state.**
The forced experiment below overwrites a verdict. The same works for
STATE: at the first bulk split, OR one register into one block's used set
and let the compiler run on (`C2_MARK='<block>:<register>'`).

- On the port, the unmodified text plus `ebx` marked in ONE block gave the
  image instruction for instruction. That replaces 'a home read against a
  register push at the last call' by an exact statement: at the first
  split, that block cannot join the region whose only free register is
  `ebx`.
- **Sweep it.** Every single block marked (179 runs), then ranges. Four
  blocks gave the image, every other was neutral or worse. The four fit
  the region rule above with no exception: a marked block cannot join its
  neighbour's region, so it opens one with the register used; that helps
  only when the main chain then FOLLOWS it, that is when it is the first
  predecessor of the next chain block, or the chain block itself. The map
  is a second confirmation of the first-predecessor rule and it lists
  every place a source construct could act.
- **Check both halves.** The text WITHOUT the redundant `else` plus the
  same mark was 65 lines: the block on the false edges and the mark are
  both needed. A what-if on the wrong base text proves nothing.
- Then ask who could have written that bit (the three writers above), and
  close each by the compiler's own code before sweeping source forms. On
  this port two of the three were closed that way in two rounds, after
  about 150 swept texts, many of them aimed at a writer that cannot exist.
- **Mark the image's stretch, not only single blocks.** The register
  marked over exactly the blocks where the image holds a variable in it
  says more than a single-block hit: on the port it showed that the late
  stretch is a candidate of its own, coloured BEFORE the first split
  ('A copy whose definition does not dominate its uses', below). A mark
  over a range that stops one block short of the single-block hit was
  neutral: the region rule decides, not the count of marked blocks.
- **Ask what could own the bit in round 1.** Only candidates already
  coloured are in a used set at the first split. List the round-1
  candidates that cross the marked block: if the only one takes another
  register in the image too, no state of the present candidates gives the
  bit, and the text lacks a candidate.
- A marked run is evidence, never a result (the rules of the forced
  experiment apply).

**A copy whose definition does not dominate its uses is a separate
candidate.**

- *Symptom:* the image holds a variable (often a parameter) in register R
  over one late stretch of a long function, loads it there from its home
  beside the stretch's first test, and reads the HOME again at a later use
  (`mov r,[home]; push r` at the last call where ours pushes R). In the
  trace our variable is one long candidate whose late piece runs to the
  end. The what-if that names it: R marked at the first split over exactly
  the blocks where the image holds the variable in R gives the image
  (starting one block earlier too); starting one block later wrecks it
  (217 lines).
- *What does not make a second candidate:* a copy whose definitions cover
  every path (`int m = v;` anywhere, `m` assigned in both arms of an
  earlier `if`, at the top and on the false edges, at the top and in a
  body) is folded by the optimizer; a copy between two candidates of which
  one has a single dominating definition is merged at the start of the
  colouring (`SubsumeGlobregs`). In a grid of 256 second-stage copies of two
  variables every plain copy coalesced back to the base text.
- *Source form:* `int m; if (!flag) m = v;` at the head of the stretch, the
  stretch's tests reading `m` under the same `!flag`, the later use still
  reading `v`. The conditional definition leaves no branch (the load is
  hoisted into the test block). Every read of `m` must stay behind the
  condition that defined it: an unguarded read is a read of an unset
  variable.
- *Evidence:* one port. The text has the image's length and instruction
  stream throughout, the home read at the last call included; left is one
  exchange of two callee-saved registers between `m` and a flag (24
  bytes). With one key forced ('The what-if on keys', below) the same text
  gives the image byte for byte. Moving the definition (into an `else` arm,
  in front of a static's initialiser, behind the next handler) changed the
  code; of the 64 choices of which uses read `m` and which `v`, two score.
- *Confidence:* the mechanism is measured three ways (trace, used-set
  what-if, forced key). NO MATCH rests on it, the port still carries the
  redundant `else`, and as written the statement is placed for its effect
  on the allocator. What it stands for in the original is open: something
  that gave the late stretch its own copy of the variable on the paths
  that reach it.

**The what-if on keys: find the window before searching source.** With the
order key exact, the residue can be forced one level lower than a used
set: `C2_SC=1 C2_KEYADJ='<g>:<delta>;...'` adds to a candidate's key during
the first costing pass and lets the compiler run on.

| forced on the copy text (trigger = the small constant that takes the last register; `m` = the copy) | object against the image |
|---|---|
| trigger +15 or more (above `m`) | identical |
| trigger +14 (a tie with `m`) | 24 bytes: `m` still first |
| `m` -15 or lower, trigger unchanged | 515 bytes, length off |
| trigger +3 with `m` -12; +4/-11; +5/-10; +6/-9 | identical |
| trigger +2 with `m` -13; +1 with -14 | fails |

- The round before had inferred its target from events alone ('`m` needs a
  key below the trigger's') and swept 200 texts at it. Half of it was
  wrong: `m` lowered alone is far worse, because a late piece with a key
  just under the floor then takes the register in round 2. The window is
  `key(trigger) > key(m)` AND `key(m) >= floor`, here the trigger up by at
  least 3 and `m` down by at most 12.
- **Force the keys first; it costs ten runs.** It turns 'two registers
  exchanged' into two integers, says which of them may move and how far,
  and gives every later source idea a prediction to be checked against
  (`c2-keys.py`) before it is compiled.
- Why it works (from the loop and the chooser): popped before the trigger,
  `m` is coloured in round 1 and avoids the one register every long
  neighbour still needs; popped behind it, `m` waits, the flag's late piece
  (higher key) takes the other register in round 2 and `m` gets the one
  the image has.
- What was NOT found: a codeless source change that raises the trigger's
  key by 3. Its range and the N of the blocks it crosses come from
  instructions the image fixes. Still open; the port was closed from the
  other side (next entry).
- **A window read off forced keys holds for the forced text only.** The
  row '`m` -15 or lower: 515 bytes' was read as 'lowering `m` is closed'.
  It is not: forcing moves ONE key, a source change that lowers `m` lowers
  every candidate that crosses the same blocks, the round-2 rivals that
  made the row fail included. Test the change itself.
- A forced-key object is evidence, never a result.

**A device that lands in the window: two candidates lowered together.**

- *Symptom:* as in the entry above. A short candidate (here the copy `m`)
  is coloured just in front of the trigger and takes the register the
  image gives to a flag's late piece; the two hold each other's
  callee-saved register over one late stretch, 24 bytes, same length. The
  trace shows key(`m`) above key(trigger) by 14.
- *What fails, and why:* `m` forced below the trigger alone. `m` then
  waits for round 2, where the flag's late piece (key -2) takes the free
  register first, as wanted, but a constant's late piece (key -54,
  priority 3, no home: a held constant) is popped in front of `m` (-57)
  and takes the other one:
  `m` is split again. `m` has to go down AND that rival with it.
- *Source form:* the both-arms test of several values (`vc8-regalloc.md`,
  'The weight dial'), used for its BLOCKS and not for its weight, twice:

  ```
  #define TESTS4(v, k, S) if ((v) != (k) && (v) != (k) + 1 && (v) != (k) + 2 && (v) != (k) + 3) { S } else { S }
  ...
  TESTS4(a, 0x61, done_a = 1;)      /* in the body of one late handler */
  ...
  TESTS4(a, 0x61, done_b = 1;)      /* in the body of another */
  ```

  The arms merge and the tests go: no instruction. While the keys are
  computed each test is a block that references `v` (and the constant,
  once it is a candidate), so every candidate that crosses the site
  without a reference loses that block's N.
- *Choosing the blocks:* inside the stretch that BOTH candidates to be
  lowered cross (the copy and its round-2 rivals: read their ranges off
  the `EV` lines as call counts), and OUTSIDE the trigger's range, so that
  the trigger's key does not move. Statement bodies of the late handlers
  did; any two of the four tried gave the image (five pairs, all 0), with
  a store or a call as `S`.
- *Choosing the variable:* a FREE one: a value the function holds in a
  register from end to end and colours first whatever happens (here a
  parameter with the highest key of the function; the device raised it
  from 47 to 91 and nothing followed). Not free, and measured: another
  parameter that is a short candidate in those blocks (96 and 331 bytes),
  the variable the copy is made from (497 bytes), the flag the stretch
  tests (folded: the path knows its value; no block, key unchanged).
- *Choosing the constants:* values the function uses NOWHERE else and does
  not hold in registers. The stock form of the device tests 3, 4, 5, 6.
  The function held small constants in registers and one of them WAS the
  trigger candidate: the shared constants added references to it, it grew
  from a short candidate (ten calls, key -56, priority 1) into one that
  spans the function (key -109, priority 66), and everything recoloured
  (2,030 of 2,807 bytes) at each of four sites. With 0x61..0x64 the
  trigger's key stayed at -56 in every text.
- *Choosing the count: it is a dial with two stops.* One site: key(`m`)
  -42 to -48 or -50, still above the trigger, object unchanged. One site with
  eight tests: -54, unchanged. Two sites of four: -70 (not twice one site:
  a constant tested at two sites becomes a candidate itself, deferred to
  memory at once, and raises N in every test block), the flag's late piece
  -2 to -21, and the held constants' pieces over the stretch come out
  with negative priorities and are deferred. Round 2 then gives the flag's pieces the
  free register and `m` the pressed one: the image, 0 of 2,871 bytes.
  Three sites: `m` at -76, but a piece of another variable (key -74,
  priority 40) now comes first and takes the register: 1,544 bytes.
- *Predict it:* `c2-keys.py` on the trace of each variant, the copy, the
  trigger and every candidate with a range in the stretch; a variant whose
  trigger key moved is wrong before it is scored.
- *Evidence:* one port (a dispatcher of about 180 blocks), 24 bytes to 0;
  about 50 texts in two rounds, each with its split trace; the chooser's
  costs traced on the base and on the final text.
- *Confidence:* **number win** *(one match, by a steering device; mark it
  in the source)*. It is not source: no programmer wrote two tests of a
  parameter against 0x61, and the text still carries the redundant `else`
  and the conditional copy, both placed for their allocator effect. What
  it establishes about the original is weaker than a form: the late
  stretch held MORE BLOCKS (or blocks with more candidates) than our text
  when the keys were computed, at two handlers or more, and they left no
  code. Candidates not tried: handler bodies that were inline functions
  with their own tests, assertions compiled out late.
- *Method note:* the device is only worth trying once the residue is a
  window of named keys. As a blind sweep the stock form at four sites
  wrecked the function four times and said nothing.

**Not the cause, same pieces** (one port): the body behind the tests, even
removed; the spelling of a call in the tests; one `&&` chain against nested
`if`s (identical code); a named pointer; a member-wise copy; a both-arms
test that is folded before the colouring. From later rounds: the statics
as `const`, `unsigned`, `long` or class-typed, their initialisers through
an inline wrapper, a static's value read into a named local; the result
set at the head of every handler; the sibling functions' tail (`if (!flag)
call = 1; if (call) Base();`), identical code; which spelling compares
against -1 (`m + 1 != 0`, `~m`, an unsigned compare, a named constant:
folded early or real code, 248 texts).

**Two facts about the source that the image gives for free**, worth
reading before any of the above:

- **Function statics that lie contiguously in declaration order under ONE
  guard word, its bits running straight through, were all declared in this
  function's body.** An inline helper's statics have their own guard word.
  That rules out 'the late handlers were an inline function' in one look.
- **A temporary spilled into a dead PARAMETER home says the parameters are
  separate scalars.** With the same parameters as one by-value record the
  stack layout is the same but the temporary gets a cell of its own.

**Working it.** `C2_MODE=split`:

1. `EV` lines give every decision of the colouring loop: which candidate got
   which register at which key and priority, which were deferred or uncolourable.
   Find the event after which the variable has no register left (on the port:
   a small constant taking the last callee-saved register).
2. `BL` lines give, per bulk split, each block's region, used set,
   predecessor list and successor list. Read the blocks round the wrong
   stretch and ask ONE question: which blocks have a neighbour in another
   region, and through which predecessor did the join get its region?
3. `NL` lines (`C2_VAR=_name`) give the variable's pieces at each re-split as
   block lists. Write the image's pieces the same way from its listing
   (register over these blocks, memory over those) and compare.
4. When the pieces differ at one border, find the block and register whose
   mark gives the image (`C2_MARK`, above), and which writer could have set
   it.
5. When two values have exchanged registers, or a mark over a whole stretch
   gives the image: read the `POP` order round the trigger, sum the keys
   (`C2_SC=1`, `c2-keys.py`), and force them (`C2_KEYADJ`) until the object
   is the image. Write the window down as inequalities between named keys.
6. Only then edit, and edit STRUCTURE: what adds, removes or reorders a
   predecessor of the join, or gives the tests a successor of their own.
   Statement-level devices in front of statements do not reach this (a
   blind sweep of such devices over the same function had found nothing: it
   never tried an `else` arm; `rewrite-search.md`).

## The forced experiment

A residue of 10 or 20 lines can be one decision or five. Before searching
for a source form, prove which:

1. From the trace, name the single decision that differs (this pair merged,
   that one not).
2. **Force it under gdb and change nothing else:** at the point where the
   pass has its verdict in a register, overwrite the verdict for that one
   case and let the compiler run on. `C2_MODE=force C2_FN=<n>
   C2_FORCE_OP=<opcode>` makes the pair comparison of the head merge answer
   'different' for one opcode in one function.
3. Compare the object the forced run writes with the image.

On the port where this was done, forcing one `sub` pair to 'different' gave
the image exactly: all 371 instructions, 0 diff lines, from the unmodified
port text. That proves three things at once: the text is otherwise right,
the residue is that one decision, and every later difference (the store and
reload, the order of two `lea`) follows from it by the scheduler. It also
ends the search for causes elsewhere in the function.

**Forcing a tuple in, and a refuted conclusion.** The next round read the
merge routine in full and concluded BY ELIMINATION: on the image's final
instructions both `sub`s are equal and both are heads, so one arm must have
held a marker pseudo instruction in front of its `sub` (the only thing in
the routine that ends an arm and leaves no byte). No source form produced
one, and the round ended with that as the open lead. The round after tested
the conclusion directly instead of searching for a source: `C2_MODE=insert`
links a marker tuple in front of the `sub` of one arm at the first merge
attempt and lets the compiler run on.

- The merge left the `sub` in that arm, as predicted.
- The object was NOT the image: 4 to 14 lines off for every position tried,
  in either arm, directly in front of the `sub` and one to seven tuples
  earlier. The scheduler moves nothing across a marker, and the image has
  the `sub` scheduled ABOVE the arm's first x87 instructions.
- So the blocker existed during the flow passes and was gone before
  scheduling. That pointed at the passes BEHIND the merge in the same group,
  which the elimination had not read, and code motion removing a label was
  the answer (section 3).

What to keep from it:

- **An elimination over one routine is not an elimination.** 'Nothing else
  in this algorithm can produce the image' was true of the routine and false
  of the compiler. Before accepting such a conclusion, read the routine's
  caller to the end of the group, and list what runs between the decision
  and the encoder.
- **Force the conclusion before searching for its source.** The insertion
  took minutes and would have saved the round that swept pragmas, blocks and
  inlines for a marker that was never there. A forced run that does NOT give
  the image refutes the cause as firmly as one that does proves it.
- **What the second pass does with the forced state is evidence too.** Here
  the scheduler's refusal to cross the marker said when the blocker had to
  be gone.
- Mechanics: make the tuple with the back end's own constructor, called from
  gdb's TOP LEVEL after the breakpoint has stopped (an inferior call inside
  a Python breakpoint's `stop()` hangs), then write the four links of the
  doubly linked list. Of the marker kinds, the block and inline-site markers
  encode to nothing; the inline-expansion brackets and the warning markers
  crash the encoder, which itself shows that they never reach it in a real
  compile.

Rules for the method:

- A forced object is evidence, never a result. It is not committed, not
  counted, and the port stays unmatched until a source form makes the
  compiler take the decision by itself.
- Force ONE verdict. If two are needed, the residue is two decisions; say so.
- State can be forced like a verdict: one bit of a block's used-register
  set at the first bulk split (section 4, 'The what-if on used sets'), with
  a sweep over every block to map where the bit acts.
- A predecessor list can be forced (`C2_PFIRST`) and so can an order key
  (`C2_KEYADJ`, section 4). The key what-if is the cheapest of all: no
  sweep over blocks, two integers, and it returns a window instead of a
  yes or no.
- A scheduler priority can be forced (`C2_PRIO`, section 2): write the
  static field and the working copy, and sweep the value in steps of
  0x400 until the object changes on both sides. The result is a window in
  units of (path + successors).
- **A window from a forced run is the forced text's window.** A source
  change moves several inputs at once (every key that crosses a block,
  every node of a chain); a bound that a single forced value hit can move
  with them (section 4, 'A device that lands in the window').
- **A target inferred from a trace is a hypothesis until it is forced.**
  'This candidate must come behind that one' was read off the events,
  swept at with 200 texts, and was half wrong; ten forced runs gave the
  real window.
- **Make sure the forced run measured a fresh object.** Delete the object
  before every run and fail when none was written. Two traps met: a
  wrapper that changed directory and was given a RELATIVE text path
  compiled the stale copy in the work directory; and an output filter
  that closed the pipe early (`head` with a count of 0) killed the compile,
  so the diff ran on the previous run's object and reported its figure.
  And the reverse: a what-if wrapper that writes the object and listing
  under the text's own name leaves a FORCED listing where the plain
  compile's was; recompile plainly before reading the port's listing
  again (a forced listing was once read as the port's).
- The same works for any pass with a testable verdict: a comparison's
  result, a priority, a chosen register. Find the instruction behind the
  call that returns the verdict, set the register there.
- Then read, from the decompile of the routine that gives the verdict, the
  complete list of inputs that could flip it (as the list in section 3), and
  turn each into a source hypothesis. A hypothesis that is not on that list
  is not worth a compile.

## Rebuilding the traces

`tools/c2-tuples.py` is the gdb script; set-up as for `c2-dump.py`
(`vc8-operand-order.md`, 'Rebuilding the dumps').

| `C2_MODE` | lines | use |
|---|---|---|
| `regassign` | `I` per instruction visited, `RA pref\|rot reg= next=a->b tmp=` per coloured temporary | section 1 |
| `deleted` | `DEL` per rotation-coloured definition removed afterwards, with its neighbours | hidden steps; run it over every unit of a tree for a survey |
| `sched` | `G` per block (numbered within the function), `N` per node: priority, path, successors, order, flags, edges with kind and weight | section 2 |
| `sched` with `C2_PBLOCK=k C2_PRIO='seq:hex;...'` | `PRIO seq=<n> old -> new`: the node's static priority and working copy overwritten in block `k` of function `C2_FN` | the what-if on priorities |
| `select` | as `sched`, plus `SEL` per candidate of each cycle: cycle, priority, earliest cycle, unit verdict (`ffff` not taken) | section 2, the cycle simulation |
| `headmerge` | `T` per attempt with the arm's head, `M` per pair compared, `CC` flag-setter verdict | section 3 |
| `force` | as `headmerge`, plus `FORCED different` | the forced experiment |
| `insert` | `CAND n` per tuple of opcode `C2_FORCE_OP` in function `C2_FN`; with `C2_NTH=n` (and `C2_BACK`, `C2_PRAGMA`) links a marker tuple in front of it, `INSERTED` | the forced experiment, a tuple forced in |
| `split` | `EV` per colouring decision (with the order key), `BL` per block of each bulk split (region, used registers, `P=` predecessors, `S=` successors), `NL` per piece of `C2_VAR` at each re-split; `C2_BLOCKS=` adds the tuples of blocks | section 4 |
| `split` with `C2_MARK='b:r;b:r'` | `MARK` per block: register `r` (4 `ebx`, 6 `ebp`, ...) ORed into block `b`'s used set at the first bulk split of function `C2_FN`; the compile runs on | the what-if of section 4 |
| `split` with `C2_PFIRST='b:p'` | `PFIRST b<n> P=`: block `p` moved to the front of block `b`'s predecessor list at that split | the what-if on predecessor order |
| `split` with `C2_MARKN=2` | applies `C2_MARK`, `C2_PFIRST` and `C2_USED` at the second bulk split | a break suspected in round 2 |
| `split` (always) | `POP g<n> key= pri= refs=` per candidate taken off the worklist; `EV FAIL` when the chooser returned nothing | the loop's order, the trigger, who was never reached in a round |
| `split` with `C2_SC=1` | `SC n` per costing pass, `SB b<n> N= w= dead=[...] live=[...]` per block | the order key; summed by `tools/c2-keys.py` |
| `split` with `C2_SC=1 C2_KEYADJ='g:d;g:d'` | `KEYADJ g<n>`: `d` added to the key of candidate `g` (hex number) in the first costing pass | the what-if on keys |
| `split` with `C2_CH=1` | `CH g<n> cost=<reg>:<n> ... own=[...] set=<registers>` per candidate the chooser is entered for | which register is pressed, and by how much (section 4, 'Which register the chooser takes') |
| `split` with `C2_USED=b`, then `C2_WADDR=<address>` | `US b<n> watch=<address> used=`; in the second run `WW <routine+offset>` per write to that address | who writes a block's used set |

```
C2_SYMS=<dir>/fn.txt C2_MODE=regassign C2_FN=2 \
  gdb -q -batch -x tools/c2-tuples.py --args <host> <vc8>/bin/cl.exe /nologo /c /O2 ... file.cpp
```

`C2_FN` restricts the output to the N-th function the back end compiles
(they are counted on an `F n` line). Opcodes print as numbers except a few
common ones; `C2_OPNAMES` names a file of your own with one name per line.
In `deleted` output a line whose instruction is now `r <- r` is the remains
of a spill, not a hidden step; and the cause of a true case is read off the
neighbouring instructions the line prints.

The breakpoint offsets, the registers that hold the arguments and verdicts,
the instruction, node, block and candidate fields and four data addresses
(the rotation's next position, the table of physical registers, the
scheduler's current graph and cycle) belong to the SP1 build and are constants at the top of the script.
For another build decompile the named routines and re-read them. Check the
set-up on a micro: a function that loads two members into two call
arguments in a row must show two `rot` lines with picks 1 and 2 and `next`
going 1->2, 2->3; and `deleted` on a unit known to hold a virtual call with
a call among its arguments must print one `DEL` line for the vtable load.
For `insert`, a micro with `if (c) { h = f(x) * K; g(.., floats); } else {
h = f(x) * K + k; g(.., floats); }` merges the `sub esp,N` above the
compare; `C2_FORCE_OP=32 C2_NTH=0` must leave it in the first arm, behind
the arm's first `fld`. `split` prints `BL` lines only for a function large
enough to get a bulk split; `EV` lines appear for every function. A
candidate is located by the number of calls in front of its first and last
reference (`c14..c26`) and by its home variable, since its number means
nothing between runs. Checks for the what-if: a `MARK` line must print the
register inside the new used set, and the object must differ from the
unmarked run's for at least one block of a function that splits (a mark
on a block that holds none of the affected candidates changes nothing).
The watched address is reused memory: read the `WW` lines from the last
allocation of the set inside function `C2_FN` on. Give `C2_FN` with
`C2_MARK`, or the mark is applied in every function large enough.

Two readers for a split trace: `tools/c2-regions.py TRACE [k]` prints each
region of the k-th bulk split with its blocks and the registers it has
used and still has free; `tools/c2-keys.py TRACE [g<n> ...]` recomputes
the order keys from the `SB` lines, for all candidates or with every
block's contribution for the named ones (`C2_PASS=2` for the round behind
the first split). Checks: `c2-keys.py` must print, for a candidate that is
coloured in round 1, the same key as its `EV` line (a difference means the
candidate lists or the referenced flag moved in another build); a
`KEYADJ` line must be followed by an `EV` line of that candidate with the
shifted key; and a `C2_KEYADJ` of 0 must write the plain compile's object.
Candidate numbers are per run and per text: take them from the same
text's unforced trace. For `C2_PRIO`: take the block number and the
`seq` from an unforced `sched` run of the same text, a `PRIO` line must
print, forcing a node to its own priority must write the plain compile's
object, and a load forced below every other node of its block must move
in the listing. For `C2_CH`: the candidate coloured by the trigger event
must show a set of one register, and a candidate with a register in `own`
must show a negative cost there when no neighbour presses on it.

## Limits and open points

- One build, one flag set.
- Section 4 was read on ONE function of about 175 blocks. The region rule
  and the split-bit rule fit every text measured there (over a hundred); the
  small-function path (fewer than 100 blocks, or fewer than three
  uncolourable candidates) was not read, nor how priorities are recomputed
  for pieces. A callee-saved register exchanged through a whole function is
  still the use-count question of `vc8-regalloc.md`.
- Open on that port: the last call reads the variable from its home in the
  image and from a register in ours. Pinned since to one bit (the last
  callee-saved register in the used set of one of four blocks at the first
  split), with two of its three possible writers closed by the compiler's
  code. Since resolved in kind: not a copy that vanishes but a second
  candidate for the variable, coloured in round 1 (section 4); with it the
  residue is a window of two order keys.
- The order key of the colouring loop is exact on one function without
  loops (section 4, 'The order key, exactly'). Not read: the block weight
  inside loops, the tie-break field, how priorities are computed, and the
  floor piece that takes the register when the copy's key is forced too
  low (seen in the trace, not identified).
- The chooser's preference among free callee-saved registers was read in
  part and otherwise observed on one function; the cost of a pressed
  register was measured there (`C2_CH`).
- That port is closed by a device (two no-code tests in two late blocks).
  Open behind it: the natural constructs behind all three steering texts
  (the redundant `else`, the conditional copy, the two tests). Leads not
  worked: one construct at that source point that explains the first two;
  handler bodies that were inlines with tests of their own, which would
  explain the third; a form of the copy's condition that lowers its
  priority the way `!= 1` raised it.
- The survey's causes for the vtable-load, merged-arm and copy cases were
  read off the allocation context, not confirmed one by one.
- The scheduler's bonus for flag setters and the handling of blocks cut at
  0x50 instructions were read, not exercised.
- Open: the source form that gives a load one more dependent in its block,
  or a block boundary behind it at scheduling time (section 2). The
  priority has since been forced there and gives the image inside a window
  of one unit; a control point between the loads is ruled out, and so are
  no-code devices, singly and in pairs. Also open: a
  hidden step without a cell in a window with no indirect store, virtual
  call or branch. CLOSED since: the form that leaves an argument-area `sub`
  unmerged while the call's loads merge (two consecutive `if` statements,
  section 3).
