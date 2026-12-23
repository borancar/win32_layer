# Verifying a port: side by side, a Lua control socket, the Win32 boundary

Referenced from `SKILL.md`, later stages.

Learned from the Commandos port goal (2026-11-10). The test of a port is not a
recording of the original; it is **the original (hybrid) and the port running
side by side, live, on the same input**, compared as they go.

- **Side by side, not recorded.** Do not build oracle files of the original's
  traces or frames to diff later. Start the hybrid (the original over the layer)
  and the port together and compare them every step; the first difference is the
  lead, and both programs are still alive and inspectable on it. The layer
  already provides the lockstep: `W32L_LOCKSTEP=1` (deterministic clocks, a fixed
  step per pump) and `W32L_STEP=<unix socket>` (each program waits for a
  coordinator before every pump and reports `pump N`, each presented frame's
  hash and the host events it applied; the coordinator answers with replay
  actions and `step`). `W32L_FRAMELOG` (a hash per frame) is the cheap check,
  `last FILE` / `W32L_FRAMEDUMP_*` writes the frames that differ. A coordinator
  of this shape is `Popcorn/sidebyside.py` (emulator vs port) -- the same flow.
- **Lua scripting over a control socket instead of command-line scripted input.**
  Drive and inspect the game with Lua lines sent over the control/step socket,
  executed on the game thread at a pump boundary (`w32l_host_lua`, the `lua`
  verb), so an injection lands on the same pump in both programs and they stay
  frame-exact. The environment worth exposing: peek/poke guest memory at image
  addresses, key/click/move injection, frame hash and dump, the pump number.
  (A `W32L_REPLAY` file or a command-line script is only good for hover and
  screenshots; scripted clicks did not register in Commandos, real events and the
  socket do.) A loader sets `w32l_host_lua`; the retail layer has none, so a game
  that needs it brings a (32-bit) Lua in its loader.
- **Send input as Win32 messages from Lua, not as X/SDL host events.** Do not
  synthesize X events or SDL events to drive the game (an xdotool-style script or
  a fake host pointer is another source of divergence, and a headless run has no
  real window to receive them). Have Lua post the window messages and set the
  input state the game reads, at the pump boundary, through the same entry points
  the layer's host event handlers use: `PostMessage`-style `WM_MOUSEMOVE`,
  `WM_LBUTTONDOWN`/`UP`, `WM_KEYDOWN`/`UP`, `WM_CHAR`, `WM_MOUSEWHEEL` (client
  coordinates, with the wParam/lParam the real message carries), plus the
  DirectInput keyboard/mouse state and `GetCursorPos`/`GetKeyState` answers for a
  game that polls instead of using the queue. Both programs get the identical
  message on the identical pump, so a click lands the same way in the hybrid and
  in the port; Lua can also read back the queue and the cursor to confirm it was
  delivered. (Commandos: the layer posts `WM_MOUSEMOVE` and the button messages;
  a scripted click from the replay file did not register where a real one did,
  which is the reason to send the whole sequence, move then button down and up
  on later pumps, from Lua.)
- **The Win32 boundary is ours: use it from both Lua and gdb.** Every call the
  game makes to the platform goes through the layer, so it is the one place to
  stop, inspect and inject without touching the game's code: log or break at the
  import thunks (`CMD_TRACE`-style thunks in the loader, with the return
  address), read the arguments and the stack there, and take a **backtrace** by
  scanning the stack for return addresses (an optimised image has no frame
  pointer chain: keep words that point into `.text` just after a `call`). From
  Lua, the same points are hooks (`on_call(name, args)`); from gdb, break on the
  thunk (`break *thunk`, `commands`, `x/32wx $esp`) on either program, the
  hybrid or the port, at the same pump. The boundary tells which functions the
  game uses on a path (callers of the calls it makes), what a port must call in
  the same order, and where the two programs first diverge.
- **Hot patch functions in the hybrid with the reconstructed versions.** The
  hybrid keeps the original image mapped; write a `jmp` at an original function's
  entry to the reconstructed one and compare frames side by side with the
  untouched hybrid. The memory must match between the two: every global,
  vtable and string the reconstruction owns has to sit at the ORIGINAL address
  (a linker script, or absolute symbols generated from `symbols.tsv`), and
  externs to the original's data are plain absolute addresses into the
  still-mapped image. Watch the ABI when the reconstruction is built with a
  host compiler: member functions are `thiscall` (this in ecx) and need the
  attribute; MSVC vtable/destructor layout differs from Itanium, so a class with
  virtuals must store the original vtable address itself. Start with non-virtual,
  non-constructor functions and widen from there.
- **The proven shape (ArmyMen2, `https://github.com/borancar/ArmyMen2`): no Wine, the hybrid is the host.**
  Replace functions piecewise and check each against real gameplay; keep the
  reconstruction's code high (`-Wl,-Ttext=0x00700000`) and carry the game's DATA at
  its own original addresses with a generated linker script (`place.ld`,
  `origchunks.S`, `origgap.S`), so patched and unpatched code and Lua `peek`/`poke`
  see the same memory; drive and inspect through the control socket and a Lua
  console (`peek8/16/32`, `poke8/16/32`, `peekstr`, `call(addr, ...)`, `sym(name)`;
  `docs/lua.md`, `src/inject/luaconsole.c`); compare with `tools/sidebyside.py` +
  `docs/lockstep.md`; audit conventions with `tools/checkabi.py` (ecx read plus
  `ret N` is thiscall) and never reorder a vtable the original indexes. Any
  injection harness that needed Wine there is, with the hybrid, a patch module the
  loader applies.
- **The loader and DLL approach, no Wine.** The reconstruction is built as a hook DLL
  with the ORIGINAL compiler and linker (hosted natively on Linux, `vc8host`/`vc8link`
  style), so its code has the original's ABI, vtable layout and calling conventions by
  construction. Our own loader maps the original EXE (the hybrid), then maps the hook
  DLL into the same process: apply its base relocations, bind its imports (the layer
  for Win32, and the loader for a few host entry points), run its `DllMain`/install,
  which writes a `jmp` at each replaced original function's entry. This is what
  ArmyMen2's `am2hook.dll` did under Wine; with the hybrid there is nothing to
  install Wine for. The DLL reaches the original's data by absolute address (the EXE
  stays mapped), owns no duplicate of it, and its constructors store the ORIGINAL
  vtable addresses for classes the unpatched code also uses. A host (gcc) port comes
  later from the same sources; the DLL proves function by function that the sources
  and the data map are right, with frames compared side by side against the untouched
  hybrid.
- **A port must not lean on the original executable.** It carries its own
  structures and globals; assets are data. Port existing reconstructed
  functions only (no invented functions); keep the byte-match baseline
  (`make match`) from falling while porting.

## When the replay suite starts failing

A lockstep replay suite (the port against the hybrid, frame hashes per scenario) is the only gate that
compares behaviour. The byte match, both links, the identical set and the whole-image link
(`translation-units.md`) are static: each of the following passed all of them.

| change | what broke | seen as |
|---|---|---|
| a byte match bound a named reference to a temporary through a reference-returning helper | the reference dangles in the port's compiler; a later test read dead stack | extra message pumps from the first gameplay frame, in most scenarios |
| call arguments reordered to reproduce right-to-left evaluation | two values landed in each other's parameter slots | a mismatch after about 12,000 frames in two long scenarios only |
| a stand-in function became the real one | a dummy object was smaller than what its destructor reads | an abort at exit: frames all equal, exit status non-zero |

The source rules are in `byte-matching.md`, section 13, 'Matches that break the second build'.

- **Keep long scenarios, and check the exit status.** Short scenarios did not reach the second case; a
  frame comparison alone does not see the third.
- **When the suite fails with no source change you can point to, bisect before blaming the environment.**
  1. Run ONE short failing scenario on the per-revision binaries kept from earlier runs. Each takes
     seconds, and the result separates 'the environment changed' (old binaries that passed now fail)
     from 'the code changed' (they still pass).
  2. If the code changed: `git bisect run` with a script that builds the revision and runs that one
     scenario. About a minute per step found the commit among 570.
  3. Inside the commit, bisect by FILE with new commits that restore one file at a time. Do not reset.
  4. On a crash or an abort, run the smallest failing scenario under a debugger and read the backtrace
     before reasoning from the change.
- **A clean build that disagrees with the incremental tree is a finding.** Here the suite kept passing in
  a long-lived incremental build tree for days after the breaking commit, while clean builds of the same
  revisions came up a frame short in a few scenarios; that difference was first recorded as a quirk of
  the clean mode, and the incremental mode was declared authoritative. How the incremental tree hid the
  regression, and whether the frame-short clean runs were the same defect, was not established. Rule: every revision that is pushed or used as a reference passes from a
  CLEAN build, and a disagreement between the two modes is bisected, not explained.
- **Know which mode a control run used.** A fresh worktree has no incremental tree and behaves as a clean
  build whatever flag is passed. A control at the unchanged HEAD that fails the same way as the working
  tree points at the mode or the base, not at the change under test.
- **Keep the binary of every revision the suite has run**, by revision. They make step 1 possible.

## Auditing the unmatched ports against the image in an emulator

A matched function needs no test of its meaning. A functional port that never matched has only the replay suite, which sees
the paths a scenario reaches, and the reader's eye. The check that covers the rest: run the image's function and the port's
object, both built for the original ABI, in a CPU emulator on the same random memory, and compare what each does to the world.

- **What is compared**: the sequence of calls (target, receiver, arguments, and the records the arguments point to), the
  writes outside the stack at every call boundary and at the end, the stack pointer on return, and the return value
  masked to its type (floats with a tolerance). Registers and frame layout are not: they differ in every unmatched port.
- **Callees are stubs.** Each call is recorded, popped by its known argument size and answered with a value drawn from
  the seed, the same on both sides, also through output pointers. Small library helpers (float to int, 64-bit arithmetic,
  string and memory functions) are run or modelled. An indirect call's argument size is solved from the stack depth.
- **Memory is made on demand from the seed**: a page is filled when first touched, mostly with small integers, constants the
  function compares with, plain floats and pointers into the same heap. Uniform random words reach almost nothing.
- **Coverage guides it.** Keep the inputs that reach new blocks and mutate the words they read. For a block still unreached,
  take the operands of the compare in front of it, find the word that supplied one, and set it to the other, one more and
  one less; for a `switch` try every case. One to two minutes a function covered every block of 51 of 59 ports; list the uncovered
  blocks, they are what is left to read by hand.
- **Resolve the names first.** Addresses for the port's globals, function-local statics and guards come from the aligned
  instructions of the two listings. A name that would need two addresses, or another one than the symbol table has, is a
  finding before anything runs.
- **Most reports are the harness's own.** Read each against the listing before touching the port. Seen: reads of unset stack
  words; more argument words than the callee takes; a virtual call's argument size guessed wrong; an output the stub did
  not write; a jump through a garbage pointer; two bodies the linker folded to one address.
- **Run the second build's object the same way**, with the names the image calls out of line stubbed and the rest run
  through. Two limits: a float outside the integer range converts differently (the original's helper keeps the low
  word, the SSE conversion gives 0x80000000), so skip those runs; and register-argument callees are not modelled.

**What it found**: 59 unmatched ports, one real difference. A port called two worker functions directly where the image
calls their null-checking wrappers, so a null entry was passed on where the image skips it. The instruction
diff hides this: call targets are masked. **held** as a method *(one project, one defect)*. The low yield is a
result too: it says the parked ports carry no other difference that these inputs reach, and it is the evidence for calling
an unmatched port functionally right. It does not replace the replay suite: callees are stubs, so an error in how two functions
work together is invisible here.

- **Cheaper checks to run first**, one compile each: jump targets and masked operands against the image (`byte-matching.md`,
  'Method: jump targets, literals and when to stop'). In the same period the first of them found another behaviour bug, a store on the wrong
  side of a brace.
- **Check the harness by breaking a port**: change a compare or drop a store and see it reported before trusting a clean list
  (`armymen2-lessons.md`: a harness that fed periodic data passed for a long time).
- **After a fix, confirm that the identical set is unchanged**: an unmatched function can share a file with matched ones.

## Checking a batch of matching rewrites

A matching rewrite changes source that the second (host-compiler) build also compiles, and it can add
undefined or simply wrong behaviour there that nothing reports: the match measures the original compiler's
bytes, the second build only has to compile, and the replay suite passes whenever no scenario reaches the
changed path or the wrong value happens not to show in a frame. Three checks per batch, each seeing what the
others cannot. Run them before the batch is pushed or used as a reference.

**(a) The match, from clean.** Do not take the batch's own figures. Remove the objects, rebuild, and for
each function the batch claims compare its object bytes with the image, masking ONLY the relocated fields
(four bytes at each relocation offset; every other byte equal, every relocation target checked by name).
Then run the whole-image link (`translation-units.md`): a function identical in its object can still lose
to another copy in the link, and the link is what checks the targets by address. A count that rose by the
number of claimed functions with nothing lost is necessary, not sufficient.

**(b) A sanitizer build over every replay scenario, compared between the previous and the new commit.**
Build the second build with the undefined-behaviour sanitizer in its recoverable mode (a small runtime that
prints each site once and continues, so the frames can still be compared), run all scenarios for both
commits, and compare the SETS of reported sites. A project that matches an old binary has hundreds of
sites that are benign by construction (misaligned objects at the image's addresses, shifts and overflows
the image performs too), so the useful output is the difference, not the list.

- **Key a site by (kind, file, the TEXT of the source line), not by line number.** A whitelist of
  `kind file:line:column` goes stale with every edit above a site and wholesale when functions are regrouped
  into other files: every old entry then reads as fixed and every site as new. Resolve each reported
  location to its line's text (whitespace normalised) in the tree of the commit that produced it, and
  compare those keys. A moved function then changes only the file part, which is easy to read off; an
  edited line shows as one site gone and one new, which is the line to look at.
- A site that is new in the new commit is examined before the batch goes in; a site that vanished is worth a
  glance too (a path no longer reached is a behaviour change).

**(c) A reviewer with a fresh context.** The sanitizer sees only code a scenario executes, and it has no
check for reading an uninitialised or stale value. Give a reviewer that did not write the batch the diff and
the disassembly, not the author's notes, and ask per changed function: what does each path now compute
that it did not before; is every local read on every path assigned for the second build, and to the value
the image has there; was an assignment, a default or an `else` removed, and where does the image get that
value. The first review of this kind found two real defects (one in the batch, one in a match of the batch
before), both of that kind, and in neither does the second build read an indeterminate value (the value is
defined, and wrong), so no sanitizer check is aimed at them:

| rewrite | what the image does | what the second build did |
|---|---|---|
| a local set only inside a loop left unset, zeroed for the second build by the unset-slot macro | the local shares its cell with another local; with a count that skips the loop the image divides by that other local | divided by zero |
| an `else` that assigned the function's argument to two locals removed (the image has no code for it), both zeroed by the macro | the two slots hold the argument on that path | used zero for both where the port had used the argument |

The rule they give is in `byte-matching.md`, section 13, 'A slot the image reads unset': before zeroing an
apparently unset slot for the second build, find in the disassembly whether it holds an earlier value on
that path, and keep two macros, one for a truly unset slot (zero) and one that assigns the value the slot
holds. Have the reviewer list every use of the zero macro the batch adds and state for each which of the two
it is.

- **Fix forward in the second build only.** Both fixes changed what the macro expands to for the second
  compiler; the original compiler's code, and the match count, did not move. Check that it did not.
- **Counting.** When a commit hook regenerates the status table, do not also regenerate it by hand before
  committing: the batch was counted twice that way and the table had to be corrected in the next commit.
  One writer per derived file.
- **A slot whose residue is the same on every run may be filled, for the second build only, with that
  fixed non-zero value.** One matched function passes a text buffer to a callee before anything is written
  to it; in the image the first bytes found there are, by the record, those of a constant address left by
  earlier code, the same on every run, and the port had passed them as a string literal (which kept it from matching).
  The match leaves the buffer unset for the original compiler and, through the second macro, writes those
  bytes and a terminator for the second compiler: its behaviour is the old port's. This is acceptable only
  when the residue is a constant (a link-time address, an immediate), never a run-time value such as a heap
  pointer, a handle or a stack address. The reviewer checks which earlier store leaves it and that no path
  reaches the read with other contents. A slot nothing wrote keeps the zero macro (four loop extremes read
  unset when the count is zero were zeroed that way in the same batch).
- **A redundant store-back kept as a compiler lever** (`f->x = x;` right after `x = f->x`, which the
  original compiler deletes and which only changes how it optimises the loop; `byte-matching.md`,
  section 13, 'Loops: what keeps a variable in memory') is real code for the second compiler, which may
  keep or drop it. The reviewer checks that the pointer is valid on every path that reaches it, that
  nothing writes the field between the read and the store, and that the object is ordinary memory: then
  it is a defined self-assignment with no effect. Its comment in the source states the constraint only
  (that it emits nothing and what it keeps the compiler from doing), not how it was found. If the same
  rewrite reads a member once into a local where the port read it each pass, check that nothing in the
  loop changes that member.
