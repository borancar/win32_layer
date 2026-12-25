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
applied (a redundant statement). The rotation and the scheduler explain
their residues and say what cannot be the cause; their ports are open. What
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
| a test temporary shared by two reads (the both-arms device `if (m * k) x = 1; else x = 1;` of `vc8-regalloc.md`, 'A scratch definition that vanishes'): the load and the store into the temporary's cell are both deleted, the cell stays | YES |
| pseudo instructions of an EH frame's register set-up | no (and not a lever) |

So when the image needs one more step at a point and has NO spare frame
cell, only the first three can be the cause. Check the window for them
before trying a spelling: a store through a register, a virtual call with a
call among its arguments, a branch whose arms could have been merged. If the
window has none of the three, no codeless read will supply the step:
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
  form is a lead, no match.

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

**Working it.** `C2_MODE=sched C2_OPERANDS=1` prints each block's nodes with
priority, path, successor count, original order and edges. Find the block
(grep the operands), read the two nodes, and state the residue as 'node A
needs path + successors one higher (or B one lower)'. Then look for the
source form that gives A one more dependent instruction in that block with
the same final bytes; if none exists, stop.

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
across that border has its references IN that block sent to memory.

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

**Not the cause, same pieces** (one port): the body behind the tests, even
removed; the spelling of a call in the tests; one `&&` chain against nested
`if`s (identical code); a named pointer; a member-wise copy; a both-arms
test that is folded before the colouring.

**Working it.** `C2_MODE=split`:

1. `EV` lines give every decision of the colouring loop: which candidate got
   which register at which priority, which were deferred or uncolourable.
   Find the event after which the variable has no register left (on the port:
   a small constant taking the last callee-saved register).
2. `BL` lines give, per bulk split, each block's region, used set,
   predecessor list and successor list. Read the blocks round the wrong
   stretch and ask ONE question: which blocks have a neighbour in another
   region, and through which predecessor did the join get its region?
3. `NL` lines (`C2_VAR=_name`) give the variable's pieces at each re-split as
   block lists. Write the image's pieces the same way from its listing
   (register over these blocks, memory over those) and compare.
4. Only then edit, and edit STRUCTURE: what adds, removes or reorders a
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
| `sched` | `G` per block, `N` per node: priority, path, successors, order, edges | section 2 |
| `select` | as `sched`, plus `SEL` per candidate of each cycle: cycle, priority, earliest cycle, unit verdict (`ffff` not taken) | section 2, the cycle simulation |
| `headmerge` | `T` per attempt with the arm's head, `M` per pair compared, `CC` flag-setter verdict | section 3 |
| `force` | as `headmerge`, plus `FORCED different` | the forced experiment |
| `insert` | `CAND n` per tuple of opcode `C2_FORCE_OP` in function `C2_FN`; with `C2_NTH=n` (and `C2_BACK`, `C2_PRAGMA`) links a marker tuple in front of it, `INSERTED` | the forced experiment, a tuple forced in |
| `split` | `EV` per colouring decision, `BL` per block of each bulk split (region, used registers, `P=` predecessors, `S=` successors), `NL` per piece of `C2_VAR` at each re-split; `C2_BLOCKS=` adds the tuples of blocks | section 4 |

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
nothing between runs.

## Limits and open points

- One build, one flag set.
- Section 4 was read on ONE function of about 175 blocks. The region rule
  and the split-bit rule fit every text measured there (over a hundred); the
  small-function path (fewer than 100 blocks, or fewer than three
  uncolourable candidates) was not read, nor how priorities are recomputed
  for pieces. A callee-saved register exchanged through a whole function is
  still the use-count question of `vc8-regalloc.md`.
- Open on that port: the last call reads the variable from its home in the
  image and from a register in ours. Its block would need a neighbour in
  another region with the variable live across, or a region whose free
  register is another one; a generated grid of 56 texts and a dozen hand
  forms did not give it.
- The survey's causes for the vtable-load, merged-arm and copy cases were
  read off the allocation context, not confirmed one by one.
- The scheduler's bonus for flag setters and the handling of blocks cut at
  0x50 instructions were read, not exercised.
- Open: the source form that gives a load one more dependent in its block,
  or a block boundary behind it at scheduling time (section 2; forcing a
  boundary there under gdb to confirm it gives the image was not done); a
  hidden step without a cell in a window with no indirect store, virtual
  call or branch. CLOSED since: the form that leaves an argument-area `sub`
  unmerged while the call's loads merge (two consecutive `if` statements,
  section 3).
