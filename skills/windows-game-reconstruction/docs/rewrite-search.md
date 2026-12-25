# An unattended rewrite search over the unmatched functions

Referenced from `SKILL.md`, later stages, and from `byte-matching.md`, section 10. Measured with `[vc8]`
(Visual C++ 2005 SP1, `/O2 /Gy /GR /EHsc`) on a reconstruction with about 320 unmatched functions left
after every hand method had been through them.

The search applies ONE behaviour-preserving source rewrite at a time to an unmatched function, compiles the
one object, measures the function against the image and keeps the rewrite only if the function is strictly
closer and nothing else in the object got worse. It runs for hours without supervision, so most of this file
is about what makes that safe. What to expect of it is under 'What it found' and 'Limits': read those
before building one.

## The loop

- **Targets.** Every function the screen lists as unmatched that has a source body and an object. Find the
  object by the function's SYMBOL (`byte-matching.md`, section 13, 'Method'). Order by current distance,
  smallest first, so a time limit cuts the far ones. Skip a target whose baseline does not build or has no
  body; record why.
- **One mutation per site.** Each rule returns every single-site rewrite of the function body as a
  candidate (rule name, site, new body). Deduplicate candidates by text. Only the function's own body is
  rewritten.
- **Compile only that object.** Delete the object first: a failed compile must not measure the old one. A
  candidate that does not compile is a rejected candidate, not an error. The delete has to be in the innermost
  script, and the measuring step must FAIL when no object exists: two harnesses that had the delete still measured
  a stale object, one because a wrapper changed directory and a relative text path then named the old copy in the
  work directory (give absolute paths), one because an output filter closed the pipe early (`head` with a count of
  0) and killed the compiler, after which a later step diffed the previous object. A figure exactly equal to the
  last run's is the sign.
- **Measure the whole function.** Masked instruction diff against the image from the function's start to
  the next function start, our side not cut at its last `ret`, the diff library's junk heuristic off. A
  measure that stops at the first `ret` scores a rewrite that only moves a block behind an exit as a gain
  (`byte-matching.md`, section 13, 'Method'). Use one measure for the whole run.
- **Accept** only when BOTH hold: the target's figure drops strictly, and every function of the same object
  that was identical before is identical after. The second test is not a formality: an unmatched function
  can be inlined into a matched one in the same file, and a rewrite that helped the target broke its matched
  caller. Equal figures are rejected (no drift through neutral rewrites).
- **Headers are never edited.** A header change moves code in files the run does not measure
  (`byte-matching.md`, section 11). Refuse by path: the writer accepts source files under the source tree
  and nothing else.
- **Greedy with a depth limit.** Measure every candidate against the current base, apply the best accepted
  one, regenerate the candidates from the new body, repeat up to a small depth (four here) or until nothing
  is accepted. Most improved targets took one step; two of 80 reached four.
- **Pair mode** for near misses: every single mutation is measured (it need not help), then for the best
  few first steps every second mutation on top, capped per function by count and by time; the pair is
  accepted under the same rule. It costs the square of the single pass, so restrict it to the short
  residues.
- **State file and ledger.** After each function write its result (same, closer with the steps taken,
  identical, no source, no build) to a state file; a restart skips what is done. A second flag ignores the
  done set, for a run with new rules. Append every trial to a log (target, rule, site, before, after,
  matched functions lost): the per-rule yield below comes from it, and it is the record of what was tried.
- **Dry run before the first unattended one.** Print a random sample of each rule's rewrites as diffs and
  read them. Do not skip it: the guards are textual, and a sample shows what they let through.

## Safety when nobody is watching

The tool overwrites reconstruction sources for hours. Each property below answers a way such a run leaves the
tree wrong.

- **Journal before write.** Before the first trial write to a file, store its current good text in a journal
  entry. Accepting a mutation rewrites the file and drops the entry; the next trial journals the new base.
- **Atomic writes** for sources, journal and state: write a temporary beside the target, flush, sync,
  rename. A kill in mid-write then leaves either the old or the new file.
- **Restore on signal and at the next start.** Interrupt, terminate and hang-up raise a stop that unwinds
  to a handler restoring every journalled file and deleting its object; signals are ignored while it runs.
  A hard kill leaves the journal on disk, so the FIRST action of every start is the same restore. Offer a
  restore-only mode.
- **Single-instance lock** (a non-blocking exclusive lock on a file in the ledger directory). Two instances
  would journal each other's trial text as the good base.
  The same holds for small hand tools that swap a variant into the tree file, build and restore: a
  background sweep plus a foreground test on one file produced a false law (formatting seemed to change
  the code). Take the lock per SOURCE FILE in every such tool, or work on a private copy with its own
  object name.
- **One compiler at a time**, in its own process group with a timeout, the group killed on timeout or
  stop. Objects go to the shared build directory under fixed names, so parallel trials of one file race;
  an orphaned compiler writes an object after the restore.
- **Leave the build as the sources say.** After restoring, rebuild every object the run deleted or built
  from a trial, so the next screen does not read a trial's object.
- **Resource guard before every function**: stop cleanly when free space or free inodes fall under a
  threshold on the build directory or the temporary directory. A filesystem that reports ZERO total inodes
  does not count them: treat that as 'not limited', not as 'none free' (a guard without this case stops
  at once on such a filesystem).
- **Never write where the run can exhaust a shared resource.** A measuring script that left one temporary
  file per call in the system temporary directory used up that filesystem's inodes in the course of the
  runs; compiles then failed and 31 baselines read as 'no build'. Give the run its own
  temporary directory under the ledger (set `TMP`/`TMPDIR` for the children too), remove each file in a
  `finally`, and have the guard watch that directory.
- **Stop on repeated baseline failures** (three unchanged baselines in a row that do not build): that is
  an environment fault, not thirty unbuildable functions. Do not record such targets as done.
- **A time limit** checked between trials, ending through the same stop path.

## The rules, with the condition that keeps the value

Every rule keeps the value of every expression and the order and count of every side effect, for every
input. The guards are textual, so each rule states what it refuses. Skip a function that mentions
`volatile` (reads are effects) and any site whose operator the file overloads (collect the `operator`
declarations the file and its headers see: a mirrored `<` on a class calls another function). "Pure" below
means no call, assignment, `++`/`--`, `new`/`delete` or comma; "cannot fault" adds no dereference, index or
division.

| rule | rewrite | holds when | yield |
|---|---|---|---|
| mirror a comparison | `a < b` to `b > a`, `a == b` to `b == a` | both operands pure, builtin types. Exact for floats too | the most productive: 45 of the 69 steps kept in the first two runs |
| negate a comparison | `c ? x : y` to `!c ? y : x`, `a < b ? x : y` to `a >= b ? y : x` | `==`/`!=` and `!` for every scalar; an ORDERED comparison only between integers or pointers. A float `!(a < b)` is true for NaN where `a >= b` is not: mirror floats, never negate them | the `?:` condition forms together (negated, mirrored, `!` dropped): 15 kept steps |
| swap `&&` / `\|\|` operands | `a && b` to `b && a` | BOTH pure and the moved one cannot fault: the right operand used to be guarded by the left, and now runs first | second most productive: 18 kept steps, among them several of the largest single gains |
| commutative operand swap | `a + b` to `b + a` for `+ * & \| ^ == !=` | both pure, builtin types; exchange the two children of ONE node only. Never regroup: `(a + b) + c` is not `a + (b + c)` in floating point | little: 4 kept of about 4,000 trials (VC8 sorts the operands of every commutative node by a key and the written order survives only a tie: `vc8-operand-order.md`. The few kept steps were ties or changes of association) |
| chain through a flag | `if (A \|\| B) S` to `int f = A \|\| B; if (f) S`; the same for `&&`, for `!(A && B)` with `if (!f)`, and for a loop test (`for (;;) { int f = C; if (!f) break; ...`) | the condition is already 0/1 (a comparison, `!`, `&&`, `\|\|`) or an integer. A float or 64-bit condition stored in an `int` is truncated (0.5 becomes false) | pays where a chain's arm or a loop's rotation is the residue |
| split and merge tests | `if (A \|\| B) S` to `if (A) S else if (B) S`; consecutive `if (A) return; if (B) return;` to one `\|\|` and back | S is one simple statement (it is duplicated); the test order is kept | few |
| `?:` against `if`/`else` | `r = c ? x : y;` both ways | same target, arms without effects on `c` | few |
| loop forms | `for (i; c; n) {..}` to `{ i; while (c) {.. n;} }`; `while (C) {..}` to `if (C) do {..} while (C);`; the test as a first-statement `break` | no `continue` in the body (it would skip the moved increment or the bottom test); braces around a moved declaring initialiser keep its scope; C is evaluated the same number of times | some (loop rotation and exit duplication, `byte-matching.md`, 'Loop forms') |
| adjacent assignments swapped | `x = e1; y = e2;` exchanged | plain locals whose address is never taken, both expressions pure, neither reads the other's target | rare, large when it hits (register roles) |
| adjacent declarations swapped; a declaration lifted to the function top | | uninitialised or constant-initialised scalars. A lifted declaration can HIDE an outer name or collide with a later block's: require the name to be declared once in the function and not mentioned above | 3 kept; lifting none |
| declaration split and merge | `T x = e;` to `T x; x = e;` and back | scalar `T`, not `const`/`static`, single declarator, no `goto` across | none in about 3,700 trials |
| single-use local spelled out | `T x = e; ... use(x)` to `use((T)(e))` | `e` pure, exactly one use, and nothing between writes an operand of `e`, calls, or (if `e` reads memory) stores at all; the cast keeps the conversion to `T` | 2 kept |
| result through a new local | `x = e;` to `T n = e; x = n;` | `T` is the declared type of `x` | none |
| `x = x op y` against `x op= y`; `i++;` against `++i;` as statements | | builtin local `x`; for `x = y op x` a commutative `op` and pure `y` | none |

A rule that needs a type (integer against float, the declared type of a local) reads it from the function's
own declarations and REFUSES when it cannot find it. Refusing is the default everywhere: an expression with
a cast in front of a unary operator, a string, a template cast or an unbalanced group is not parsed and not
rewritten.

## What it found `[vc8]`

No byte match from any run. Over about 320 targets:

| run | closer | diff lines removed |
|---|---|---|
| condition-layout rules applied by a hand-driven sweep (the precursor) | 25 | |
| the tool, first rule set (mirror, loop forms, flags, declarations, adjacent swaps), two sessions | 31, then 13 | 1,156 |
| extended rules (operand swaps, `?:` forms, declaration split, single-use locals), time-limited trial | 14 | 221 |
| all rules, full pass | 22 | 423 |
| pair mode over the 110 targets under 40 diff lines (about 11,000 pairs) | 0 | 0 |

The gains are concentrated: the eight largest of the 80 improvements carry 1,021 of the tool's 1,800
lines (309 -> 186 by one mirrored loop test, 770 -> 640 by one `&&` swap, 74 -> 28 by two adjacent
assignments exchanged, 641 -> 296 by a guarded `do`, a flag and a declaration swap); the median improvement
is 8 lines. Of the targets under 40 diff lines two moved in any run (28 -> 14 -> 6 and 24 -> 23), none to
zero.

## Statement exchange and move sweeps `[vc8]`

Two cheap sweeps outside the guarded search, run by hand over the parked ports after the search had converged.
Their hits are LEADS: the tools prove nothing about independence.

- **Exchange every pair of adjacent one-statement lines of equal indentation** (no keyword lines), not only
  assignments to plain locals: declarations with initialisers, member stores and `char m = 'R';` are
  candidates the search's 'adjacent assignments swapped' rule never generated. About 2,500 compiles over 150
  ports in minutes; a greedy variant applies the best exchange and repeats.
- **Move one statement two to four places inside a run of simple lines** (what adjacent exchanges cannot
  reach): about 6,300 compiles over 108 ports.
- **Check every hit by hand, against the image first.** Of some twenty hits four were kept. Rejected: a store
  moved in front of the `new` that sets the pointer it writes through; a store exchanged with a call that
  reads it; and every hit where the image's own load or store order shows the other statement order (the
  figure fell, the image says no). An exchange of a call with a store is not independent until the callee
  has been read.
- **What a hit means.** Two independent adjacent statements in the other order change which variable is
  live across a small temporary, and so which register the temporary takes: one exchange removed two
  constants held function-wide (`vc8-regalloc.md`, 'Constants held function-wide are a scratch register
  taken by a temporary': a match, 73 -> 0); a second closed the last four lines of a port whose frame cells
  had been fixed by another lever (each alone left a residue: the two were independent and both needed).

- **Copy the code behind an `if` into both of its arms, as a sweep** (cross-jumping merges the copies again, but the
  reference and constant counts were taken before). Moves: the next statement; the rest of the block; a closing
  `if (c) X` as an early exit in both arms; the statement behind a `switch` in front of every `break`; `if (A || B) X` as
  two `if`s with X copied; depth 2 from the best few texts. 10 to 50 distinct codes a port, a few seconds each. Over 74 parked ports:
  one matched outright (2 -> 0, the split `||`), one gave the first half of a match (11 -> 7), two more got lower figures that
  were not kept; the inverse moves (merging copies) found nothing more. **Run it first on any port left with exchanged frame
  cells or an exchanged register pair** (`byte-matching.md`, 'Two tied cells in the wrong order'). It rewrites control flow:
  read every hit for declarations and exits.

- **Put a statement into both arms of an ADDED test, as a sweep**: every statement (or two neighbours) by every visible
  scalar or member as the condition (`vc8-regalloc.md`, 'The same statement in BOTH arms of an added test'). One function
  closed within 36 compiles. Restrict the conditions to variables that are set on every path, and discard hits whose
  instruction count is off: many low figures were one or the other.
- **The same sweep with a constant new to the function**: every one-line statement by every identifier of the function,
  `{ if (X == K) { S } else { S } }` with `K` a value the function does not use (`vc8-regalloc.md`, 'Reload order', the
  new-constant test, which closed one function by hand). Eight parked ports of 2 to 37 lines, some 2,400 variants, about 370
  of them code-free: none lower. The two lower figures (37 -> 9, 32 -> 11) kept the test's own instructions or a dead
  reload: they are diagnostics of where a use or a rotation step is missing, not candidates. Variants with exception
  states inside `S` never fold. Count instructions before reading a figure.
- **`noalias` on one callee declaration at a time, as a probe** for a missing callee body (`byte-matching.md`, 'Callees the
  compiler can see'): the callees come from the port's listing, each declaration gets the attribute in place, the file is
  restored. Half a second a declaration; 80 declarations over twelve ports, 76 inert, none a gain.
- **`__restrict` on each pointer local, as a sweep**: every existing pointer local, then an added restricted local in front
  of each statement that reads through a pointer, four greedy rounds. About 1,600 compiles in 3 minutes over 66 ports. The
  tool cannot know whether the promise is true: read the function for each hit.

- **Move statements ACROSS a brace, as a sweep that changes the meaning on purpose.** Every rule above keeps the value, so none
  of them can find a port that has a statement on the wrong side of an `if`. Variants: a statement out of a block or into
  the one in front of it, from a head to the first line of the body and back, neighbours exchanged, a one-line condition
  dropped. As a control it finds a known case (6 -> 0) within 30 texts. Over 41 parked ports there was no second one, and its
  smaller gains (14 -> 10, 24 -> 13, 40 -> 34) moved stores away from the image's place. A hit is a question to the listing,
  never a text to keep; compare the jump targets first, which needs no search (`byte-matching.md`, 'Method: jump targets,
  literals and when to stop').
- **Cross the head's exits with the last statement and the `return`** when some difference is common to every text of the
  ledger (`byte-matching.md`, 'THE END OF A FUNCTION DECIDES ITS MIDDLE'): 9 x 8 x 3 texts closed a 1,495-instruction port on which
  forty rounds of single edits had stopped, because each half alone was worse or inert.
- **Added tests with two or more terms are a separate sweep from added tests with one** (`vc8-regalloc.md`, 'The same statement in
  BOTH arms of an added test'): statement by variable by n; statement by `E - 1 && x`; runs of one to five statements by a
  two-term condition; then pairs. Three functions closed with these forms, two of them after some twenty and forty rounds of other edits.

## Many variants in one compile `[vc8]`

Most of a trial's time is compiler start-up and headers, not the function. Put N variants of the target into ONE translation
unit: 40 variants took 0.5 to 1 second where 40 separate compiles took 8 to 10. A climber on top measured about 170 texts a second.

- **How.** All copies stand at the target's place in its file, between the unchanged text in front and behind, each under its
  own name. A free function is renamed. A member function goes into an empty class derived from the real one,
  `struct V17 : Real { int f(int); }; int V17::f(int a) { ... }`, with `private` and `protected` defined to `public`. For a
  constructor the class text itself is copied and renamed per variant. When the variants change types, inline helpers or a header's
  text, give each its whole block (header text, types, helpers, function) in a namespace of its own.
- **Prove it on every target first**: the unchanged text, batched, must give the same code as the normal compile. It did on every
  parked port tried. The reason to check is that some residues depend on what stands in front of the function
  (`vc8-regalloc.md`, the declaration count), and that a helper or a visible body is shared by all copies.
- **One bad variant fails the whole unit.** Keep the line range of each variant, drop those the error lines point at and compile
  again; if that does not converge, split the batch in half.
- **Compile every zero again alone, in its real file, by the normal build**, with the check that no other function moved.
- **A renamed class can lose an inline.** On one constructor a member that the real build expands stayed a call in the
  renamed copy: 3 raw lines more and one instruction fewer than the real build. Where the control differs, either score
  against the batch's own figure for the known text or do not batch that function.
- **No port at all: standalone batches.** For a small function that depends on one small class, put some 300 members with
  different bodies in one unit without the project's headers: about 1,000 bodies a second. It found the body of a dead
  double loop after some 113,000 random ones (`byte-matching.md`, 'Dead empty nested loops are deleted').
- **A micro bench of ONE site that reproduces the residue line for line.** For a residue of a few instructions at one site,
  write a generator that turns a list of variants `(tag, text in front, body)` into one small function each, all in one
  unit, and prints per variant the instructions between two anchors of the site (or only their classes: call, `sub`, x87
  store, x87 load), with the image's sequence flagged. Copy the STATE of the real function into the frame round the body:
  the object pointer in a callee-saved register (a call in front, a use behind), the scratch picks in front (one
  dereference per pick), the same two-arm shape, the callee's signature. Accept the bench only on two controls: the
  tree's text gives the tree's residue exactly, and a device whose effect on the function is known gives that effect
  (on one bench: the image's lines with the frame 4 larger). Then about 100 variants take 2 seconds against a second per
  text on the function, and the text in front can vary what the function fixes: the phase of the scratch cycle, a call
  in front of the block, whether two arms are alike. Three such benches turned two residues into rules
  (`vc8-regalloc.md`, 'The rotation is a strict cycle' and 'Identical LEADING instructions of two arms'); neither
  residue closed. Limits: where the bench differs from the function away from the site (constants pushed as immediates
  where the function holds them in registers), show that the difference does not move the picks; a text found on the
  bench is measured again on the function, whole figure and frame size; and keep the variant lists, because the next
  round's rule is checked against them (one first reading was refuted that way a round later).
- **Runners for what stands AROUND the text** (option sets, a pragma behind the includes, another compiler build, the
  file compiled for link-time code generation and linked with the function exported): print raw and register-blind
  figures and both instruction counts per port and set, and include a set that must change the code. One port's pragma
  column was void because its file's last `#include` stands behind the function. Result on seven ports:
  `byte-matching.md`, section 10, 'Flag sweeps'.
- **Image scans that pick the next text**: the byte pattern of the image's order at the site over all MATCHED functions
  (their sources are the candidate spellings); every caller of the port's callee (a sibling may show the spelling; a
  callee with no other caller has none); for each callee whether it is a leaf, which scratch registers it writes and
  whether it stores (`byte-matching.md`, 'Callees the compiler can see', only leaves).
## Template sweeps over structure `[vc8]`

A third kind, run by hand on ONE parked port: a template of the function with a few named holes, each with
its alternative texts, compiled over the full product or at random (10 to 20 compiles a second for a small
object). The alternatives are structures read from the image, not expression spellings.

- **Pays when the holes are structures.** Builders of a pair against clamp forms against cell sizes, a box
  as four stores against one assignment, the member order of an inline copy constructor (24 orders, exactly
  one right). The last is worth a routine sweep wherever a loop pointer's bias is the only residue
  (`byte-matching.md`, 'The bias of a stepped pointer').
- **Does not pay on a register residue whose structure is missing.** 2,500 combinations on one port, 625 on
  a second and about 700 forms on a third never moved the value in question; the figures sat on two or three
  plateaus. A few plateaus over hundreds of forms say the deciding structure is not among the holes: stop
  and read the listing again.
- **Alternatives that need each other.** Several closings had a lever that was worse alone (6 -> 42, then 0;
  193 -> 222, then 40). Sweep the product of the promising holes, not each hole against the base.
- **Anchors must be unique in the file.** A first-match text replacement silently edits an EARLIER function
  that contains the same line, and the variant then measures the untouched target as 'inert'. Refuse a
  variant whose anchor occurs more than once.
- **An identity-inline sweep** (every member read wrapped in an inline getter, up to three at once) over 33
  more small ports lowered nothing: like the greedy search it is spent once it has been through the list.
- **The naming sweep.** NAME wraps a codeless template (`vc8-regalloc.md`, 'The rotation is a strict cycle over UNNAMED
  temporaries', the codeless stand-in) round every read, address, call argument, right-hand side, returned value,
  parenthesised group, cast operand and binary operand the regular expressions find on one line; UNNAME substitutes a
  local used one to four times by its initialiser. Run it over the whole file and every project header it includes
  (shadow copies), singly, then in pairs and triples over the DISTINCT codes only. Validate the device on a matched
  function first: remove a named local it is known to need, and check that the wrap restores zero. Limits: 10 to 40
  in a hundred of the wraps do not compile (declarations, lvalues, references to temporaries) and are skipped, not
  retried in another form; UNNAME of a local used more than once can move a read across a store, so any hit needs a
  behaviour check; a file that does not build under the warning-as-error guard for temporaries bound to references
  is swept without that guard, and a hit there is read by hand.
- **The context sweep.** One tool lists, per port, the direct callees read from the IMAGE (thunks followed), the object
  that owns each, whether its body stands in front of the port in our listing, and whether the call bypasses the link
  thunk table; a second measures whole merged texts out of tree. Put each near, lower-addressed callee's REAL body in
  front, one compile each. Never substitute empty bodies: that sweep made every port worse and shorter and measured
  nothing (`byte-matching.md`, 'Callees the compiler can see').
- **Sweep parameter TYPES in a cookie function.** Each parameter as a pointer or an `int`, all masks (32 for five
  parameters), casts at the uses. Only the types move the shadows and the scratch cycle, so the right mask stands out at
  once (`vc8-regalloc.md`, 'The rotation is a strict cycle over UNNAMED temporaries'). The mask is a reading of the
  original's types: confirm it by what the callees do with each value.
- **Sweep the fence.** Write each subset of up to three zeroed members of a constructor through a pointer to the member.
  The member common to all the subsets that hit has a class type (`byte-matching.md`, 'A store through an address is a
  fence'); then write the class and drop the pointers.
- **Sweep first references for a reload pair.** Initialise each local at its declaration, at the top of the block and at the
  top of the function, singly. A dead initialiser leaves no code, so the instruction count must not change; when it does
  (a kept float store), discard the text.
  - *Automated, over every local.* Per local (plain declarations, declarations without an initialiser, `for` counters): a
    zero initialiser hoisted to the function top, to the top of the enclosing block, written in place, and put in front of
    every earlier declaration; the bare declaration moved the same ways; class-typed locals as `T x = T();`; and the inverse,
    a zero or unset declaration SUNK to its first assignment. Then ordered pairs of these, and every ordered triple of scalar
    locals at the top. Ten workers gave about 50 texts a second; each result row holds the edit's tag, the raw and
    register-blind figures, both instruction counts and a hash of the diff, so distinct codes can be counted.
  - *Control first.* Run the tool on the text of a function as it was BEFORE a known match of this kind and require that it
    finds the match. Then a null result is a result.
  - *Exhaustion.* About 76,000 texts on ten parked ports (some 9,000 rejected by the compiler): none below its base. Count the
    distinct codes per port: ONE code for every text means the lever is inert and the residue is not a reload order of
    locals (three ports, and the triples of two more); 26 to 850 codes, all worse, means the lever moves code and the base
    already has its best setting. Do not run the pass again on these shapes; it is worth one run on a NEW port with an
    exchanged reload pair.
- **Sweep reads through a view of their own type.** For the two-type rule (`vc8-regalloc.md`, 'A cell read through two
  types'): every member, element and plain-identifier read of a line range is wrapped in a struct view of its own type
  (`template <class T> struct View { T v; };` and `((View<T> *)&x)->v` behind a macro), singly AND in groups: the same text,
  the same base object, the same line. About 0.2 s a text.
  - *Groups are the point.* On the control (the text before a known match of this kind) the hit was BOTH reads of one member
    in one arm; either alone was inert, which is why single-site wrapping passes had never seen it.
  - *Limit.* A view of a cell reached through a POINTER (`p->n`) is still merged by the early pass, which works on addresses:
    the detector sees locals and by-value records only.
  - *Exhaustion.* Over every remaining parked port, bodies and the inline helpers in front (16 runs, about 2,400 texts):
    nothing below a base; one helper read moved one line at the wrong instruction count. Run it once on a new port that
    shows a dead `lea` or one exchanged commutative operation, not again on this population.
- **Member-by-member orders as a locator.** A block copy rewritten as member assignments in all 24 orders is not the source,
  but it tells which RELATIVE order of two members an operand order depends on; then look for the accessor that gives that
  order without moving the loads (24 orders located it, 28 accessor texts closed it, after 340 spellings of the odd
  operation itself had moved nothing).
- **Print the frame cells beside the site signature.** For a store's place against an x87 chain: per variant, the diff
  figure, the site's signature and, from the `/FAs` listing, every frame cell with the symbols packed into it. Variants that
  flip the site with the cells unchanged isolate the cause (an address taken on a cell mate); an empty inline taking the
  mate's address is the control and flips it back (`vc8-regalloc.md`, the two-wide clock, item 7).
- **Stand-alone micros beside the port.** A fifteen-line function that keeps only the construct in question compiles in
  about 30 ms and answers one question per compile (which of two values is reloaded first; which operand a product loads).
  Two rounds settled three rules with some 340 micros where 60,000 texts on the port had moved nothing. Print, per
  variant, the few instructions in question, not a figure.
- **Cross a context with a spelling.** A callee's body, a header or a type that is inert on the tuned text goes into the grid
  again beside the natural text: one match needed both; the body alone was inert and the text alone was worse than the tree.
- **Print a site signature on every line of a sweep.** One letter per site (the site's instructions equal the image's)
  or a dot, plus a short hash of each wrong site's code. The figure alone hides which sites a change moves; the
  signature shows at once the sites that NO variant moves, which are structure and not a dial, and the sites that are
  right only in bands of a dial.
- **A template whose instruction count nobody can explain is not a result.** One generated family came out about 15
  instructions longer than every hand text of the same form. Redo one member by hand before concluding anything, in
  either direction.
- **Do not read or copy the tree file while a background sweep is swapping variants into it.** A copy taken as 'the
  original' was a dialled variant. Wait for the sweep, then check the version control status; better, sweep out of
  tree.
- **A named-local getter sweep** (every member read wrapped in `{ T n = o->n; return n; }`, greedy) is cheap and
  rare: over about 90 parked ports it moved three. One of those was a loop bound that also gave the image's
  instruction count (`vc8-regalloc.md`, 'Use counts, coalescing and where a flag is declared'); try that one place
  by hand first, in every loop whose counter starts at 0.
- **Climb over code-free dials and rewrites TOGETHER.** The moves that closed ports in the latest rounds were mixtures:
  a wrapper on a read (`v ? v : 0`, an identity inline, an inline with a named local), a dead read, a repeated constant
  store, a declaration split or moved into the block of its uses, an exchange of independent neighbours. One function
  needed three dead reads and a moved declaration at once (397 trials); separate sweeps of each kind had stopped at 4
  lines. The devices are listed in `byte-matching.md`, section 9; they are matching tools, not recovered source.
- **Expand every distinct CODE, not only the best figures**, and start again from texts whose structure is right though
  their count is higher (`byte-matching.md`, 'Pairs of changes'). A greedy climb from the tree's text cannot see a pair
  whose halves are each worse.
- **After a hit, minimise.** Remove each edit in turn: one 70 -> 0 result carried an operand swap and a named return that
  did nothing, one 19 -> 0 needed a single line.
- **Climb over a template of the WHOLE function.** When a rewrite from the listing leaves several independent doubts, write
  the function once with every doubt marked in place, `<<a||b>>` for one of several texts and `<<%a||b>>` for an order of
  statements, and let a climber change one mark at a time (15 to 25 compiles a second). Two matches in one round, in
  72 and 13 seconds: 258 -> 0 (unpacking and sum orders per `switch` case) and 10 -> 0 (39 marks, three of which mattered), and
  237 -> 132 on a third port. The marks are readings of the listing (which conversion at which product, which accessor body,
  which arm first), so it combines levers a sweep would try one at a time. It does not help when the residue is numbering:
  76 orders of products and sums on one port gave 45 codes, none better.
- **Anneal the template, do not only descend.** Two-line residues that had stood for forty rounds were pairs whose halves
  are each worse or inert, so a climber that accepts only gains cannot reach them. Write the whole function with 2 to 13 NATURAL
  spellings per statement (helper returning a value or the comparison, member or local as the bound, `break` in the arm or
  behind it, block-scoped or shared object, the traits of every matched twin); change one to three choices a step; score raw
  lines plus twice the difference in instruction count; accept a worse text with a probability that falls with the loss (`exp(-loss/2)`);
  restart at random in 1% of the steps. Two functions closed after 16 or 172 and after 207 texts, where some 4,000 single forms had not
  moved the second. Then take the needless choices back out one at a time. **held** *(two matches, natural text)*. It finds only what the choices
  contain: climbs and plain sweeps of such templates on ten other ports, up to 60,000 texts each, gave no match.
- **Sample at random with devices, then minimise WITHOUT them.** Three ports that had stood at one to ten lines for some fifteen rounds closed by one procedure: write the block that is left as a template with every value a named local, every spelling of each read, and two sites for a both-arms test with about twenty conditions; compile 6,000 to 15,000 random texts (100 to 600 a second for a small function); take the zeros and run a second, exhaustive template that leaves the devices out. In one function all devices fell away and plain source remained; the other two kept one and two. **held** *(three matches)*. The same method on four further ports (6,000 to 34,000 texts each) gave nothing.
- **Check that the devices compiled, per device and per site.** A sweep tool inserts a prelude (the device macros and
  helpers) into the unit. Placed behind the project's headers, the prelude is not yet declared where an inline or
  macro-generated member BODY inside a header is compiled, so every device inserted into such a body fails to
  compile, is counted as a rejected candidate, and the sweep reports 'nothing found' for places it never tested.
  One tool ran that way for some fifteen rounds; its empty results inside header bodies covered only the devices
  that need no declaration. Put the prelude in front of the FIRST include, print the number of compile failures
  per device beside the hits, and treat a device with only failures as untested. With the fix the first sweep
  inside an accessor's body located a residue that had stood for several rounds (`vc8-backend-passes.md`, section 1,
  'A dead arm still takes its picks').
  - *The same loss from a LATE include.* A tool that places its prelude 'behind the includes' by looking for the
    LAST `#include` line fails on a unit with an include further down (a header pulled in behind the function under
    test, in front of a later one): the prelude lands behind every body the sweep edits. Symptom: an unusually low
    compile rate (977 of 5,719 on the unit where it was noticed) and whole device families missing from the hits
    while the families that need no declaration look normal. With the prelude in front of the first include the same
    sweep compiled 8,948 of 27,733, and every remaining failure was the expression's own (not in scope in that body,
    a type name or a record as the operand). The full re-run on that unit (33 devices, among them empty-arm tests,
    two consecutive `if`s on one condition, empty `else` arms, and a device inside an arm that is dead at one
    expansion site only; other base texts; 13 spellings of a test the path already decides) came to 67,483
    variants, 26,555 compiled, none below the base: a negative result that now counts, where the earlier one did
    not.
  - **Print compiled / failed PER DEVICE with the error codes, every run.** 'Undeclared identifier' on the device's
    own name means the prelude; on the expression it means scope and is expected. A device with no compiles was not
    tested, and a round's 'nothing found' may only be quoted for the devices that have a count.
- **Pairs of no-code devices at a SCHEDULER residue: two inert ones stay inert.** On a 2-line residue of two exchanged
  loads, 1,030 compiled single devices at 15 points gave 702 inert and the rest worse. All 50,784 pairs with at
  least one non-inert member: none below the base. A random 20,000 of the 246,051 inert-with-inert pairs: 19,991
  inert, one worse. Devices that leave no instruction leave no node in the scheduler's graph
  (`vc8-backend-passes.md`, section 2), so there is nothing for a pair to add up. This is the opposite of residues
  that are COUNTS (references, weights, cell order: 'Search PAIRS of both-arms sites', below), where two halves that are neutral or worse
  alone give 0 together. Decide which kind the residue is first; for the scheduler kind force the priority
  (`C2_PRIO`) and skip the pair product. *(one port, measured; no match)*
- **Check the objective before an anneal or a climb.** Three checks, each cheaper than the run: (1) the score of
  the known reference (a matched sibling, a device zero) is 0 under the objective and the start text's score is
  what the hand count says; (2) when the moves were chosen by a MODEL (single-lever effects added up), a dozen
  predicted texts are compiled first: on one port 216 predicted sets were all wrong in the twelve checked, because
  the levers interact; (3) the same space, run on a matched sibling of the port, re-finds the sibling's match.
  When (3) fails the space lacks the source's form and the run is not worth starting
  (`vc8-operand-order.md`, 'Devices that move numbering without code').
- **Check that the helper under test was really expanded.** Two sweeps were void because VC8 called the plain `inline` helper: the instruction count was far off in every text. Test with `__forceinline`, then see whether plain `inline` holds. A `static inline` that RETURNS an object with a destructor by value is not expanded at all and gets a private register convention; where the image has an ordinary member call, the source had no such function.
- **Every combination of marks must be a correct program.** A climber took an option that left a variable unset, because
  that scored better. Check each alternative for definite assignment and for the same value before the run, not after it.
- **Combine the climbers, then READ the result.** One climber that mixes the moves (locals put back into their uses,
  exchanges, dead reads, late-folded selects) rarely ends in source; its best text says what the function reacts to. The
  matches came from the reading: one text said that a held constant lacked a use and that one store had to stay in front of
  a load, which became a tail written in both arms and a store through a select (38 -> 2 -> 0); another needed
  eight edits none of which could be dropped, which said that only the NUMBER of declarations mattered; a split that
  lowered the figure to 1 said that there was one variable too many. One text that already matched had been lying in a
  ledger marked 'unread': read every low figure before starting another sweep.
- **Start the climber from the structurally right text.** On one port the same climber stopped at 121 from the tree's text
  and went 98 -> 64 -> 62 -> 8 from a text whose instructions had first been read off the listing slot-blind, and
  to 0 after that.
- **Put classes among the marks, not only expressions.** The marks that closed ports in the latest rounds: the body as a
  member or a free function, a setter taking a point, how each argument is spelled at each call, a local or the
  expression at each use. A random descent over such marks closed in 15 seconds and in 52 to 60 texts what thousands of
  spellings of the formula had not. Afterwards minimise inside the set of zero texts with a cost for length and devices, so
  that the plainest text is kept.
- **Score by the cell PARTITION when the residue is the frame.** Raw lines are a bad gradient there (one site of a needed pair
  gave 41 or 263 lines from 242). Score which variables share a cell, against the image's grouping, measure the effect of every
  single alternative, and minimise the zero. It helps once the marks are objects (one or several points, a pair or two scalars,
  a variable per case or per function); 9,900 texts on another port whose marks did not hold the answer stayed at 4 slot-blind lines.
- **Null-test selects belong among the climb's moves** (`vc8-regalloc.md`, 'A null test of a pointer already
  dereferenced'), with the instruction count checked: where nothing dominates the test it is emitted.
- **Score a window when one block is left**, and first compile the statement alone (`byte-matching.md`, 'Cut the function
  down to the block that is left'): if the block is then right, no template of that statement can help, and the marks
  belong in the code in front of it.
- **Walk by a ROLE SIGNATURE when the residue is roles.** Print beside each text's figure the register of each named role
  (`this`, the three or four long-lived values, the instruction count) and sort a grid by signature first: 720 texts of one
  port had three signatures. Accept a step that is worse in raw lines when the signature or the register-blind count is
  right: one port closed over five changes as 64 -> 127 -> 100 -> 40 -> 0. Try the edits alone, then in pairs from the
  best text (one pair of 78 gave 0). The first experiment that paid on the next port was REMOVING things from the failing
  region (the call, then each of its arguments) to see which one changed the signature.
- **Let the wrapped sites include `int` locals and every prefix of a member chain**, not only members and pointers: one
  match needed the select on an `int` loop variable and had been missed by the narrower sweep. A site that lowers the
  figure without closing is a place: permute the statements round it next (8 -> 4 -> 0).
- **A population search over single edits**, for the device sweeps above once each has stopped alone. An individual is a SET of edits to
  one base text (both-arms tests, selects, dead reads, exchanges, up to a dozen); a step adds, drops or exchanges an edit or crosses two
  sets, and favours edits that have helped before. Keep three populations under three scores (the usual one; structure first, that is slot-blind
  lines and instruction count; raw lines only) and let them exchange members: a text that is right in structure survives in one
  while its raw figure is bad. One function went 2 -> 0 in 71 seconds after five separate sweeps had stayed at 2; removing edits left two
  null-negated reads. **held** *(match, by matching devices)*.
- **Search PAIRS of both-arms sites exhaustively, neutral and worse singles included.** When the cell order's key says that two
  objects each lack references, the two halves measured alone 8 and 16 from a base of 8, and a greedy search never joins them;
  together 0 (`byte-matching.md`, 'Two tied cells in the wrong order'). Let the key say how many references are missing and
  the pairs shrink to the statements that have that many. **held** *(match, by a matching device)*.
- **A search cannot leave a wrong declaration.** 6,516 orders with a hand-written head, or 60,000 texts round a `volatile`, are searches
  inside one wrong premise. Before the next sweep check the declarations (rule 18 of `byte-matching.md`), the jump targets
  (rule 16) and whether the start text still carries a device.
- **A device zero does not end the search for the source.** The same function was closed in another tree by two natural
  changes and no select (the annealed template above). Keep the natural text; and take a device zero as proof that the function is
  within reach, not as what the original said.
- **Start from every text that is right in ONE of the differing points**, however bad its figure: one match (14 -> 0) came from a text at
  52 raw / 14 slot-blind that had one of the points right. A beam over hand-made structural choices (single changes plus random pairs) supplied such
  texts, and the device sweep ran from each. The same beam closed another function by itself in 45 seconds (30 -> 0).
- **Wrap whole right-hand values too**: initialisers, right sides, call arguments, address-of, sums, chains with a call in
  them. A sweep that wraps names and members only does not reach them; one match came from there.
- **A template can wrap the value with a condition on ANOTHER variable.** `!p ? 0 : v->f` scored 0 and is not an identity;
  `p ? v->f : v->f` gives the same code and is. Check every hit for this, or generate only forms that are identities.
- **Give a new sweep a control**: it must find a known zero from the text before it. One sweep over parameter orders was void,
  because its pattern took a declaration keyword for the helper's name, and looked like a negative result.
- **When a device closes a function, look for the natural form at the SAME place.** A dead read of a member in front of
  another turned a base/index order; the source was a test that names that member first (`byte-matching.md`, 'The
  base/index order of an indexed address').
- **Every device in front of every statement: the systematic sweep, and its exhaustion.** One script per port: for each statement of the named bodies (the function and the inlines it expands) and each expression E (every identifier and member chain of the body plus a hand list), insert one device, compile, score, print whatever is below the base. The devices: an address-taking helper call on E, `E = E;`, a dead read through an inline, a dead record copy through an inline taking a `const` reference, a use-count macro, `if (E) { S } else { S }` round the next simple statement S, the same test round two consecutive statements, a dead initialised `int` or `float`, an unset `int` with its address taken, a self-assigned function static, `{ S }`, `do { S } while (0);`, a one-pass `for` round S; plus null-test devices (`if (!E) return;` with E known on the path) and a declaration dial (0..40 at file scope and at each function head). Beside it a pair script (the same test round every pair of marked statements). Cost 0.15 to 0.6 s a variant and no reading. **Result over six parked ports of 2 to 56 lines, about 24,000 variants plus 25,000 generated natural spellings of one block: no traceless improvement.** The only below-base results were compensations already known: a device that leaves an instruction the image lacks, or one that moves a load. So ports that survive the hand rounds are not one inserted device away from the image; run this sweep once per port as a cheap closing check, record the count, and do not repeat it with more devices. What it is good for besides: the below-base rows say WHERE the schedule is one step off (`vc8-regalloc.md`, last entries). Give the sweep a control (a known device match it must rediscover), and wait on the process id of the sweep, not on a name pattern that also matches the waiting shell.
  - *What the sweep never tried, and what was there.* Every device went IN FRONT of a statement. None went into an `else` arm, at the end of a body, or split a statement in two, and on two of the six ports that is where the answer or the best lead was: one closed by writing one `if/else` as two consecutive `if/else` on the same condition (15 -> 0, no device; `vc8-backend-passes.md`, section 3), one went 56 -> 25 with a codeless `else` on a handler's test chain, which changes the blocks the global allocator's regions are built from (section 4; not applied). Both were found by reading the pass and asking a structural question (which block borders which; what is one block now and was two then), not by widening the sweep. So 'exhausted' above means exhausted for devices in front of statements. If a sweep is run again, add the positions it lacked (an `else` arm on every `if` without one, the end of every body, each `if/else` with two or more statements per arm split into consecutive `if/else`), but trace the pass first: a structural probe pays where a blind sweep does not.



## Limits

- **A diff reduction found by search is not evidence of the original source's shape.** The tool minimises a
  line count. One port went 74 -> 6 through three accepted steps, and the result evaluates its bounds
  tests in an order the image does not (the swapped `&&` gave the image's registers and layout with the
  wrong test first); the form that DID give the image's test order was found by hand afterwards
  (`byte-matching.md`, 'Exits, tests and loop variables', nested `if`). Record such results as closer
  ports, never as recovered source, and expect to undo them when the real structure is found (section 1
  there).
- **Know when a port is outside the search's reach.** A sweep that returns ONE code for every variant is a
  result: the varied property does not decide the residue. After the dials, the signedness of each sibling
  variable and a matched sibling's listing have all said so, stop and record the residue class
  (`byte-matching.md`, section 12, 'Residues that no source dial moved'). The alternative was measured:
  hundreds of further spellings, the same code.
- **A lower figure can be a store moved to the wrong place.** Two gains of a later beam search (14 -> 10,
  19 -> 17) had carried a store across the point where the image has it, and were rejected. The acceptance rule
  sees only the count, so add a check of the order of stores against calls and compares, or make that comparison
  by hand for every hit (`byte-matching.md`, 'Method: jump targets, literals and when to stop').
- **Deduplicate a beam by the EMITTED CODE, not by the text.** Most spellings fold to a few codes; keyed on the
  object bytes, a beam over adjacent exchanges, tails put into both arms, brace blocks, inverted early returns,
  identity inlines, casts and named loop bounds ran at 10 to 25 trials a second. It closed no port by itself. (The tail copies as a
  sweep of their own, with more kinds of tail, closed one later: 'Statement exchange and move sweeps'.)
- **Near misses do not yield to it.** The residues of a few lines are register roles, frame cells and x87
  schedules; no single or paired statement-level rewrite of this catalogue touched them. Spend the search on
  the middle of the list and hand work on the short end.
- **A converged greedy search is not worth re-running without new rules.** After the full pass, pair mode
  over the near ones found nothing, and neither did its first stage, every single mutation measured again
  on those 110 targets. Of the full pass's 31 kept steps 20 came from the rules added for it. Add a rule,
  then run.
- **Blind automatic edits are close to exhausted.** Yields of the latest sweeps over the parked list (about 90 to 110
  ports, those earlier rounds could not close), 40 to 200 seconds a port:

  | sweep | ports | matches |
  |---|---|---|
  | beam that expands every distinct code | 37 | 0 (one port 8 -> 4) |
  | exit forms (result variable, `return`, `goto`) | 106 | 0 beyond the two that suggested it |
  | inserted dead reads | 90 | 1 |
  | repeated constant stores | the whole list | 0 beyond the one that suggested it |
  | wrappers and rewrites from up to five structural starts each | 87 of 94 finished | 0 |
  | address-taken dial on each local and parameter | all | 1 (one more 8 -> 2) |
  | blocks around declarations | 97, 24 of them cut by the time limit | 0 |
  | mixed climb with all the new forms | 19 | 0 |
  | dummy declarations in front of the function | 25 smallest | 0, one code each |
  | selects on a pointer already in use, mixed with other moves | 43 | 1 (the function the next row's lever closes) |
  | the same with dead reads and rewrites, one climb | part of 77 | 0 beyond the two that suggested it |
  | N empty loops at six places (the count of late temporaries) | 64 | 0 beyond the one that suggested it |
  | every pure test written twice | 90 | 0 (three lower figures, one with the count further off) |
  | negated null selects (`!p ? 0 : x`) | 88 | 1 beyond the one that suggested it |
  | a second variable at each use point; two variables merged | the parked list | 0 directly (one lower figure, read the other way round, led to a match) |
  | each inline parameter by value, reference, copy or as `this`; local, alias or expression per use | the parked list | 0 |
  | 0 to 46 unused declarations in front of the function | 87 | 0, one code each |
  | 0 to 39 dead initialised locals at the top | about 95 | 0 (15 react to the count at all) |
  | code copied into both arms of an `if`, depth 2 | 74 | 1, and the first half of another |
  | one statement in both arms of an added test, climbed with other moves (75 s each) | 42 small | 0 beyond those found by the single sweep and by hand |
  | `__restrict` on pointer locals | 66, and 12 best texts | 2 beyond the one that suggested it |
  | the same, wider, and climbed with other moves | about 50, and 28 small | 0 |
  | one statement moved up to four places, then the address device on each local | 57 | 0 beyond the one that suggested it |
  | negated null selects on every readable prefix and `int` local, singly, in pairs and triples, from up to three texts each | 45 | 1, and the first half of another |
  | every device in front of every statement, the pair form and declaration dials (about 24,000 texts), and the cross product of natural spellings of one block (25,200) | 6 | 0; compensations only |
  | cast, factor-order and term-order spellings of one projection (35), dead-local dial on its best text (40), predicted from the sort key | 1 | 0, as predicted; parentheses predicted from the key 84 -> 66 |
  | two locals joined, or one split at a full assignment (60 s each) | 112 | 0 beyond the one that suggested it |
  | a statement moved, paired with a both-arms test; a local alias replaced by its source, then both arms | 43 | 0 beyond those that suggested them |
  | an `&&` condition without `else` as nested `if`s, and back (macro bodies not covered) | 98 | 0 |
  | every parameter order of the static helpers called | about 40 | 0 beyond the one that suggested it |
  | a call or member read (`int`, `float` results) in both arms of `if (this)` | 19 | 0 beyond the one that suggested it |
  | selects inside the file's own inline helpers | 4 | 0 |
  | code-free uses on whole right-hand values (90 s a text) | 15 | 0 |
  | direct stores to x/y and width/height fields through a pair reference | the parked list | 0 |
  | statements moved across the neighbouring brace (changes the meaning) | 41 | 0 beyond the one that suggested it |
  | n chained tests of one variable round each statement, then pairs (170 s a port) | about 20 | 0 beyond the one that suggested it |
  | a statement in both arms of `E - 1 && x` | about 35 | 0 beyond the one that suggested it |
  | runs of one to five statements in both arms of a two-term test (130 s a port) | about 25 | 0 beyond the one that suggested it |
  | tails moved into the arms that fall through; early `return` against `else` | the parked list | 0 beyond the one that suggested it |
  | the self copy through a second pointer | 36 | 0 (two lower figures) |
  | the real bodies of same-file callees in front of the caller, singly and in sets | 13 | 2 (8 inert, 3 worse) |
  | annealed whole-function templates of natural spellings | about 12 | 2 |
  | pairs, then triples, of both-arms sites (worse singles kept) | 2, others cut short | 0 beyond the one that suggested it |
  | every `extern` a function uses made `static`, in subsets | 5 | 0 (the one match came from reading the references) |
  | literal types, casts, mirrored float comparisons, swapped operands | 6 | 0 |
  | linkage of the file's inline helpers | 10 | 0 |
  | 38 compiler option sets; debug information | 10 | 0 |
  | a precompiled header | 3 | 0 |
  | a self copy at each place, address-taken locals, dead zero stores (732 texts) | 1 | 0 |
  | each member store and read through a local pointer or reference, singles and pairs | 5 | 0 beyond the one that suggested it (one 32 -> 24) |
  | trivial bodies for every callee, singles, pairs, all | 9 | 0 |
  | types, linkage, `const` and attributes of every declaration a function names, one at a time | 1 recorded | 1 (`noalias` on one callee) |
  | 36 value-preserving wrappers (64-bit round trips, rotations, byte swaps, unions, `x - x`) on every read | 2 recorded | 0, a probe only |
  | 0..39 dead locals at the top | 4 more | 0 (one code each on three, bands on one) |
  | the positional dial: 1..32 dead locals in front of every statement, then a 32 x 32 grid of two positions | 7 | 1 (a one-cell hit where two band edges meet; it rests on dead locals); 0 on six, about 11,500 builds |
  | the port rewritten through the unreferenced out-of-line copies in front of it | 12 scanned, 6 rewritten | 0 (the same code, or worse) |
  | orders of six member statements of one block (760 texts) | 1 | the block exact, the port closer |
  | spellings of one statement scored by a per-site signature (about 230) | 1 | 0: the matched sibling already had the text |
  | one statement in both arms of a test against a constant new to the function, every statement by every identifier | 8 | 0 beyond the one that suggested it (two diagnostics) |
  | `noalias` on each callee declaration, singly | 12 | 0 (76 of 80 inert, 4 worse) |
  | naming or unnaming the accessor's pointer at each of two lookups, by accessor, check and store forms (about 1,300 texts) | 1 | 0 (one text with every register right and one store moved) |
  | the naming sweep: a codeless named-local probe round every value, and single-use locals substituted; singles, pairs, triples on four | 10 (162 to 1,020 wraps each, 9 to 101 distinct codes) | 0: no variant below any port's own figure |
  | the real body of each near, lower-addressed callee in front of the port | 7 with such a callee, of 13 | 6 inert; 1 active (the one thunkless callee) and worse by count: a port tuned in the wrong context |
  | empty `noinline` bodies for the callees | 13 | invalid: 20 to 500 lines worse with fewer instructions |
  | single changes of a whole-function template (216), then term orders, two-dial grids and an anneal, with a callee's body in view (about 3,500 texts) | 1 | 261 -> 84 by one change (a by-value inline parameter to a `const` reference); three sites never moved |
  | zero stores to an `extern` at each block of a loop, singly and in pairs, with a non-zero control | 1 | a diagnostic: the image's allocation exactly with two; no source |
  | factor flips and casts of the products of one row (96 forms) | 1 | 3 codes, all of them term placements: not a dimension |
  | parameter type masks (pointer or `int`) in a cookie function | 2 | 2: one mask each (32 -> 0; with a second change, 76 -> 0) |
  | subsets of up to three member stores through a pointer | 2 constructors of one class | 2 (2 -> 0, 10 -> 0): one member in every hit |
  | returned expression by loop body by callee body in view (48 texts) | 1 | 37 -> 0; the matched twin lost its device |
  | dead initialisers against a reload pair | 3 | 1 match (10 -> 0), 1 closer (33 -> 31), 1 inert (x87) |
  | exits, copy variables, test spellings and dead locals against an x87 reload list (about 1,300 texts) | 1 | 0: the list never moved |
  | the automated first-reference pass: initialisers and declarations hoisted, sunk, in pairs and triples (about 76,000 texts) | 10 | 0; 3 wholly inert; the control match rediscovered |
  | an inline wrapper returning an address-taken local by value, by callee body in view, by how the record is built (about 420 texts, 250 micros) | 1 | cause of the x87 reload list found: 4 lines of a wrong structure -> 12 of the right one, not applied |
  | product operand order behind that wrapper: dead-local dials, expansion parameters, record and operator forms (about 330 texts, 90 micros) | 1 | 0: rigid across the arena border (explained since by the sort key, `vc8-operand-order.md`: the dial shifts both operands' symbol keys alike); three near texts, each wrong elsewhere |
  | a both-arms test with a branch in each arm, in each handler block, by condition (about 110 texts) | 1 | one block exact with the plain spelling, raw figure worse; not applied |
  | all sites of an inlined accessor listed from the image, forms crossed on a matched sibling (about 125 texts) | 1 (+1 test bed) | 0 lines gained; a one-member lead refuted |
  | one named record copy of two members; orders of six statements; constructor and call spellings (about 560 texts) | 1 | 31 -> 21 raw with the copy (72 texts, one code), register-blind worse; the orders 0 |
  | member-wise, user-`operator=` and block-copy forms of one tail (about 3,900 texts), then block copies with the source or the copy modified, by position | 1 | the first 0 (two half-right regimes); the second a match (31 -> 0): every text with the source zeroed in front of the copy's uses |
  | int, member, unsigned and long views of seven reads (512), then orders of five initialisations (400) | 1 | 116 -> 24: exactly the texts with both reads of one expression through the member view |
  | operand orders and mirrors of four tests, getters, named sums (about 340); then 24 member orders of one record assignment and 28 accessor texts | 1 | the first 0; the member orders located it and a pair view closed it (24 -> 0) |
  | the view sweep, singles and groups (about 2,400 texts) | 8 | 0; the control match rediscovered |
  | dead scratch definitions, 46 conditions by 4 statement ranges; getters, record classes, setters (about 1,500 texts) | 1 | 0: nothing vanishes in that function; the residue located to one scratch value |
  | block copy against member-wise construction of the locals of one frame cell, scored by site signature and cell listing | 1 | match (2 -> 0) with one block re-derived from the matched sibling |
  | structure read from the listing, on functions ported for the first time | 14 | 14 matches, no device kept |
  | two tests of one member round two stores, by member, condition and reader form; pair copies; orders of four statements (about 4,300 texts) | 1, briefly 2 more | 0: the site line for line with one frame cell too many; not applied |
  | 60 spellings of a halving and 58 views of the read beside it on a site bench; both-arms tests by placement on the function (about 250 micros, 330 texts) | 1 | 0: the missing pick located at the division's sign; the sign written out gives the registers, one instruction over |
  | the place of a call's argument-area `sub` in two arms, on a site bench (about 170 micros) | 1 | 0: the rule found (alike arms merge it in front); no asymmetry that leaves no bytes |
  | a two-load pointer chain against the load in front of it: parameter, getter and copy forms (30 texts, micros) | 1 | 0: a late swap, one code |
  | 73 option sets, 50 pragma sets, the earlier compiler build, link-time code generation | 7 | 0 on every port; the image holds no `/GL` object |
  | real bodies of leaf callees in front and behind; automatic inlining off | 7 | 0: one leaf inert, one active and far from the image |
  | the late head merge read from the compiler, a marker forced in under gdb, then the passes behind it read (about 40 micros) | 1 | match (15 -> 0): two consecutive `if/else` on one condition |
  | symbol slots read from the allocation dump with names; by-value against by-reference operands of inline operators (about 60 texts) | 1 | match (4 -> 0), nine of eleven respellings keep it |
  | the global allocator's regions traced; an `else` on a test chain, trailing statements, a 56-text grid on the last block | 1 | 0: 56 -> 25 out of tree with a redundant `else` assignment, not applied; one instruction open |
  | hill climbs over generated natural spellings of one function (four families, 12,400 compiles, 93 local optima) | 1 | 0: none below the hand text |
  | true `/Zi` through the in-process PDB engine, whole tree | all | 0: the identical set and every open port's figure unchanged |
  | the scheduler's selection traced; eight declarations of a global, labels, empty loops and switches (about 40 texts) | 1 | 0: the order cannot come from these instructions |

  A new dial closes the function it was found on and one or two more, then nothing. The dials themselves came from
  reading one function's listing. So run a new dial over the list ONCE, briefly, and spend the rest of the time on
  structure read from the image.
- **What these searches got wrong**, each caught by reading the text: store moves and repeats that change behaviour
  (five low figures on five ports were clues, not texts); a minimiser that dropped an identifier and left `(1 + 1)`
  for `(p + 1)` with a LOWER figure; float selects that emit a compare and still scored better; a raw figure that fell
  while the masked one rose. Require the image's instruction count and an unchanged or lower masked figure, then read.
- **Build candidates outside the source tree.** A killed search left its temporary source beside the real ones, where
  the next full build would have picked it up.
- **A variant runner leaves the last variant's object behind.** The source is restored, the object in the build directory
  is not: rebuild before the full comparison, and do not rely on timestamps to do it.
- **After scripted replacements, look at the first load of each changed variable.** A replace of `p.x` by `x` turned a
  constructor into `x = x`; the compiler then dropped every use without a word and read the cell unset.
- **Re-measure the baseline when a whole log is errors.** A changed shell environment made every compile of one sweep fail;
  such a log says nothing about the forms. Do not suspend a sweep that holds the compiler lock either: every other tool
  then waits.
- **A wrapper that clears the environment drops the sweep's settings.** Limits, seeds and beam widths set outside an `env -i`
  wrapper never arrived, and a series of sweeps ran with the script's defaults. Pass settings as arguments, and print the
  values in use at the head of each log.
- **Clean the generated names.** Flags and wrapped results get placeholder names. Rename them afterwards
  from their condition, with a script that keeps a rename only where the object's code sections and
  relocations stay byte-identical and the identical set is unchanged, and that picks a name not visible in
  the scope (a rename can capture an outer variable).
- **Run the behaviour suite on the result.** The guards are regular expressions over text, not a type
  checker: purity, 'cannot fault', the type of a condition and overload detection are heuristics. Read
  every accepted step (rule 11 of `byte-matching.md`) and run the replay suite from a clean build before the
  batch is pushed (`verifying-a-port.md`).
- **It does not replace the hand methods.** The image scans, the from-the-listing rewrite and the typed
  views found matches in the same population; this found none. It is cheap machine time that lowers the
  figures of ports nobody is working on, and its log tells which constructs a compiler's layout responds to.
