# VC8: three late back-end decisions, and forcing one to prove a residue `[vc8]`

Referenced from `SKILL.md`, from the symptom index of `byte-matching.md` and
from `vc8-regalloc.md`. Read it when the residue of a port is one of:

- the scratch registers (`eax`, `ecx`, `edx`) are one or two steps off from
  some point on, with the same instructions;
- two instructions of one block stand in the other order (two loads, a load
  and a store), nothing else differs;
- an instruction common to both arms of an `if` stands above the branch in
  one listing and inside the arms, or behind a store and reload, in the other.

Each of the three is ONE pass of the back end, and each was read out of the
compiler with the method of `vc8-operand-order.md` ('How it was found': the
vendor's public symbols, decompiling by name, the compiler under gdb). The
rules below are in our words; nothing of the vendor's is reproduced. Measured
on one build, `c2.dll` 14.00.50727.762 at `/O2 /Gy /GR /EHsc`.

**Status.** The three descriptions explain their residues and say what cannot
be the cause; none has closed a port yet. What they buy is the end of blind
respelling: a residue is now stated as 'this pass, this decision, this input',
and for the head merge it was PROVEN to be one decision ('The forced
experiment'). The source form that makes the original's decision is still
open in each case.

The order of the passes matters for reading a listing:

```
global register allocation (values that cross a block)
-> scratch allocation of the remaining temporaries     (1)
-> peepholes over the coloured code, stack dead stores
-> late flow optimisations, among them the head merge  (3)
-> instruction scheduling, per block                   (2)
-> a pair-removal pass, the SSE peephole, encoding
```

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
call in the image only). This was read off one listing, not traced: the next
step there is a breakpoint in the global allocator's routines that fold cheap
definitions, printing the piece and its use count.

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
```

The ready list is sorted by priority, ties by original order. So:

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
`FgMdInstrsMatch`). It moves instructions that START both arms of a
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
  defines or uses what it touches (`esp`, flags), and no label or pragma
  marker stands between the arm's start and it. The search gives up after 30
  instructions.
- **It does not interfere with the flag setter:** none of its sources is
  defined, and none of its non-flag destinations used, between the compare
  and the conditional jump.
- When the instruction in front of the conditional jump is NOT the flag
  setter (or reads flags), merged instructions go directly in front of the
  jump, and everything that defines flags stays in the arms: neither a `sub`
  nor a call is merged then.

**Consequence.** Merging is all-or-nothing per instruction but not per arm:
the image can have the common `fld; fld; call` above the branch and the
`sub esp,N` left in the arms. The scheduler then places the `sub` by its own
rule, which gives the familiar `fstp [tv]; sub esp,N; fld [tv]` (the entry
'The slot between a cast's `fstp [tv]` and `fld [tv]`' in `vc8-regalloc.md`
is this).

**What did not move it** (one port, figure unchanged): an unreferenced user
label in either arm or both; `for (;;) { ... break; }`, `switch (0) {
default: }` and `while (1) { ... if (1) break; }` round the call. Computing
the common value once in front of the `if` moved registers everywhere (far
worse): the call was in both arms in the original too. Moving the leading
statements into the arms: far worse.

**Working it.** `C2_MODE=headmerge` prints every pair compared with the
verdict, the flag-setter verdict, and the arm's first instructions at each
attempt. Read which pairs merged in our compile; the image's listing says
which merged in the original.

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
| `headmerge` | `T` per attempt with the arm's head, `M` per pair compared, `CC` flag-setter verdict | section 3 |
| `force` | as `headmerge`, plus `FORCED different` | the forced experiment |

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
the instruction and node fields and three data addresses (the rotation's
next position, the table of physical registers, the scheduler's current
graph) belong to the SP1 build and are constants at the top of the script.
For another build decompile the named routines and re-read them. Check the
set-up on a micro: a function that loads two members into two call
arguments in a row must show two `rot` lines with picks 1 and 2 and `next`
going 1->2, 2->3; and `deleted` on a unit known to hold a virtual call with
a call among its arguments must print one `DEL` line for the vtable load.

## Limits and open points

- One build, one flag set.
- Section 1 does not cover the global allocator. Residues that are a live
  range (a callee-saved register choice, a value kept in a register across a
  call in one listing and reloaded in the other) are decided before it.
- The survey's causes for the vtable-load, merged-arm and copy cases were
  read off the allocation context, not confirmed one by one.
- The scheduler's bonus for flag setters and the handling of blocks cut at
  0x50 instructions were read, not exercised.
- Open on the three ports these were read for: the source form that gives a
  load one more dependent in its block; the form that leaves an
  argument-area `sub` unmerged while the call's loads merge; a hidden step
  without a cell in a window with no indirect store, virtual call or branch.
