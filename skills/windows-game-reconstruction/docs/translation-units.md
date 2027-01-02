# The whole-image link, and regrouping sources into the original translation units

Referenced from `SKILL.md`, later stages. Measured with the VC8 linker (8.00.50727) on a reconstruction of
about 12,700 matched functions whose sources had grown as one file per matching session, not per original
translation unit (TU).

Per-object byte matching compiles every source alone and counts a function identical when ANY object's copy
is. A linker keeps ONE copy. The whole-image link shows which one, and is the gate that makes moving
functions between files safe.

## The whole-image link as a check

Link every object of the matching build with the original linker and compare the result with the original
image function by function (relocated fields masked, every relocation target checked by address). The aim is
a check that runs in seconds after each round, not an address-identical image.

**Two links.**

- **Forced**, for the inventory: `/FORCE:MULTIPLE /FORCE:UNRESOLVED /OPT:NOREF /OPT:NOICF /NODEFAULTLIB`.
  Report the duplicate definitions (compare their bodies), the pick-any COMDATs whose copies differ, and the
  unresolved externals by kind.
- **Clean**, for the comparison. In scratch copies of the objects: every unresolved external becomes an
  absolute symbol at its original address (one generated COFF object; import names take the original's IAT
  slots), known duplicates become pick-any, uniquely named statics are made public (an incremental map lists
  public symbols only), and the objects are ordered as below. The linked code then calls and addresses the
  original's addresses, so each function compares exactly.

**Linker facts.**

- `/INCREMENTAL` is ignored under `/FORCE` and under `/ORDER` (LNK4075). If the original was linked
  incrementally (a jump-thunk table at the head of `.text`, padding after every function), a comparable
  layout needs a link with neither; with it most matched functions took exactly the original's slot, padding
  included.
- For an absolute symbol the linker adds the image base on a REL32 fixup and not on a DIR32 one. Give a
  called symbol `address - ImageBase`; a symbol both called and addressed then comes out one image base
  apart in one of the two uses, which the comparer must accept.
- An incremental link lays objects out in command-line order and functions in the compiler's order.
- A second link of the same directory can give other bytes than the first. Compare only a fresh
  prepare-and-link.

**What it finds that per-object matching cannot.**

| finding | meaning |
|---|---|
| duplicate definitions with different bodies | two files define one name differently (a plain link stops with LNK2005); `make match` accepted whichever was right |
| pick-any COMDATs whose copies differ | no linker message at all: inline constructors and destructors, `??_G`, RTTI of partial class views |
| matched, but different in the linked image | the kept copy is not the matched one |
| identical bytes, wrong relocation target | the kept copy calls another function (a `??_G` calling the base's destructor) |
| a matched function missing from the link | a move stranded it: a static duplicated into a second file, a constructor left in the wrong object |

Track the five counts and treat any rise as an error. Keep a short list of the entries left on purpose, each
with its reason. For ports that are not matched yet, compare the SET of callees with the original's: a
callee only the port has is an inlined call in the original or a wrong binding.

The same wrong copy can win in the second (host-compiler) link, where it is a behaviour bug: a destructor
that skips the class's own, a constructor that leaves members uninitialised, a base constructor without its
registration call. A host-side check of duplicate symbols overlaps this one only partly (functions that are
`static` under one compiler and external under the other; deleting destructors and RTTI are emitted
differently): run both.

## Which copy the linker keeps

- **A pick-any COMDAT: the first object in link order.**
- **`??_G` (the scalar deleting destructor) is emitted by every object that emits the class's vtable.** Only
  a copy made where the destructor is defined or visible inline has it inlined; a copy made from a view that
  declares no destructor calls the BASE's. Declare `virtual ~T();` in every view (byte-neutral for a
  constructor), and keep constructor and destructor in one file: one TU per class.
- **Order the objects by the first function each object ALONE defines**, not by its lowest function
  address. Pick-any copies of a widely inlined constructor pull unrelated objects to the front and change
  the winners; this one key cured three of six matched-but-different entries.

**Cures for a wrong winner**, in the order to try:

| cause | cure |
|---|---|
| the constructor's file makes `??_G` and the destructor lives elsewhere | merge the two files (the TU table usually says they were one), or define the destructor `inline` beside the constructor |
| a stand-in class with an implicit constructor; a derived constructor inlines it and skips the real one's work | declare the constructor in the stand-in |
| two types under one name with different constructor bodies (empty against zeroing) | distinct type names; a type derived from the shared one still emits a second copy of the base's constructor |
| a function with function-local statics is `inline` in one file and ordinary in another (the guards differ) | make both ordinary definitions when both TUs need the body in view |
| the copies differ only in store order or in an equivalent callee | leave it, on the list of known entries |

A cure that costs a match elsewhere (the inline order is the one a neighbouring constructor needs) is not
applied; the entry stays on the list.

## Regrouping into the original translation units

An address-exact `.text` needs one object per original TU with its functions in the original order. Session
files, generated grab-bags (accessors, trivial functions, destructors) and partial-view copies must dissolve
into TU files. Pause the byte matcher first: the regroup moves most functions between files.

**Measure**: the objects whose functions form one contiguous run of the image against those that interleave
with another object, and the count of functions still in grab-bag files.

**Tools.**

- A span report: per object, its functions by original address and whether the run is contiguous.
- A mover: one function with what it needs (types, declarations, static helpers) into a target file, placed
  by address. It compiles source and target and restores every file it touched when the identical count of
  the two objects falls.
- A chunker for runs of grab-bag functions with no foreign function between them: one new file per run,
  named by its first address.
- One check script that runs every gate below.

**Where a function goes.**

- **Home block**: an object's largest run of consecutive functions in image order is its home and stays. A
  listed grab-bag has no home and dissolves entirely.
- **Sandwich**: any other block goes to the file whose functions surround it in the image; failing that to
  the neighbour of the same class; failing that to a new file named by address and class.
- A constructor or destructor already at the head of its own file is excluded from re-planning.
- Matched pick-any instances (template members, inline destructors) that only a grab-bag object emits need a
  new home that instantiates them before the grab-bag is deleted.

**Gates, after every batch.** All of them; the first alone passed three moves that dropped a function out of
the link.

1. The match count, with zero different.
2. The identical SET by address, diffed against the set before the batch.
3. The whole-image link counts: identical in the image, matched-but-different, wrong targets, duplicates
   with different bodies.
4. The layout check: one size and one set of offsets per class name across all views.
5. The second (native) build builds.
6. The native run: the replay suite, and the EXIT STATUS of each scenario.

**The gates see matched functions only; parked ports need their own sweep.** A near miss that moves can lose
the inline body of a callee, a real definition it needs earlier in the same file, or a file-local declaration
setting (a `throw()` macro), and grow by hundreds of diff lines with every gate green. Measure every parked
port before and after the regroup with ONE measuring script (the pre-regroup revision compiled in a temporary
worktree), compare the two tables and restore each port that grew: `byte-matching.md`, section 13, 'Parked
ports after a regroup'. In one sweep of about 330 parked ports two had grown, and the comparison exposed a
third, older loss of the same kind.

**Deleting a file and diffing the identical set is the authoritative test of what the file still carried.**
A listing of its remaining functions misses the pick-any instances it alone emits.

**Moves that are blocked, and what unblocks them.**

| blocked because | sign | do |
|---|---|---|
| a neighbour in the old file INLINES the function: in the new TU the neighbour's (or the stand-in's) bytes change | the match falls by 1 to 6 on a move that compiled | move the function TOGETHER with the neighbour that inlines it |
| a caller in the NEW file needs the function's body: the image inlines it there, or the original had both in one unit | the caller (often a parked port, so no gate moves) now calls where the image has no call | an identical `inline` copy above the caller, or the real definition moved in front of it with an `inline` copy left for the old file's users; some callers accept only the real definition |
| the winning pick-any copy must see the constructor or destructor | gate 3 rises, gate 1 holds | move it with the object that holds the constructor, into an object that sorts ahead of the competing copies |
| a `static` helper is shared by callers now in two or three files | each file has its own copy; with a non-unique name it cannot be made public and the comparer loses the function | move the callers into one file first |
| the spans of several objects overlap | one unmoved object keeps the others interleaving | resolve the group in one batch |
| the function is written against a partial view with invented members or other bases | it does not compile in the file that has the real class | rewrite it against the real class by hand |

About one move in ten of a large pass was reverted for the first reason. In the same pass about four in ten
were skipped on compile errors (undeclared names, a type defined twice), which a fixer for missing
declarations reduces.

**Pitfalls.**

- **A header the mover injects into the target can flip bytes in ANOTHER function of that TU.** Give the
  moved function a local partial view instead.
- **A different preprocessor environment changes code** (`#pragma intrinsic`, defines). A macro that selects
  an out-of-line destructor must precede the FIRST include of its header.
- **Copied global variable definitions** in new files are LNK2005 in the image link. Copy declarations only.
- **Copied host-compiler-only declaration blocks** can redefine a header's template and break the native
  build while the matching build passes.
- **A partial view copied into three or more files** (one with an anonymous union here) trips the layout
  check: make it a shared view header.
- **A member that is virtual in one view and plain in another has two decorated names.** Moving it between
  such views loses its symbol row; carry the declaration of the target's view. (Reported by the regroup
  passes; not measured separately.)
- **An address comment can now sit in two files** (the moved function and a copy or view left behind). Tools
  that find a function's object by its comment pick the wrong one: map names to objects by symbol.
- **Two different types with one name are not merged by a move.** Rename one on the move.
- **A stand-in turning into the real function exposes what leaned on the stand-in.** A dummy global defined
  only so that its destructor runs at exit was smaller than the bytes its destructor chain reads; harmless
  while a link of that chain was an empty stand-in, an invalid `free` at exit in most scenarios once the
  move made it real. Give such an object its real size, and read the exit status (gate 6).
- **New files start as partial TUs**, so the interleaving count can rise during the first passes. Judge the
  work by the grab-bag count until the grab-bags are gone.

## Estimating the units and joining whole files

Measured on a second pass over the same image (2,694 files to 934). The layout is not reproduced yet, so no
rule here rests on a finished image.

- **How many files the original had.** The Rich header's object count and the number of non-overlapping RTTI
  class spans estimate it independently.
- **A call that proves one file.** In an incremental link, a direct call that skips the thunk table means a
  `static` callee, so caller and callee are one file. This held only below one address in the image measured;
  check the boundary.
- **Order inside a file.** VC8 emits functions in source order, and in-class members at the class definition.
- **Join whole files, not functions.** Sort, split and join complete files and keep a trial only when both
  compilers accept it and no match is lost. 1,273 fragments were joined this way in under three minutes, far
  faster than moving one function at a time. It stalls on conflicting views of one class, one global under two
  types and hand-stored vtables, which need hand edits.
- **What a move carries silently.** A `#define` hook must stay in front of its include. An address recorded only
  in a comment beside a declaration is lost with the declaration.
- **Baseline from a clean build.** Stale objects of deleted sources add identical names that no source has (19
  in one baseline). Build the baseline set only from objects that still have a source.
- **Tools that key on file names.** A sanitiser whitelist keyed by file reports every moved site as new. Rematch
  by check kind, column and source text before reading the list; two identical lines of one file can end up in
  two files and need a second entry.
- **Joined files merge identical `static` variables.** Only a run of the second build shows whether they were
  one variable.

## Helpers the image does not have

A third pass on the same image. Neither `/OPT:REF` nor function-level linking explained the extra functions: the
image kept thousands of functions nothing refers to, so its objects never held ours. They go from the sources.

- **An extra function may be an image function under an invented name.** Well over half were: same bytes and
  targets as a function in the image. Name it from bytes, targets and neighbours. An extra function between two
  placed neighbours usually identifies itself; where its bytes were also unique both methods agreed (109 cases).
- **One shared class per small vector, colour or rectangle type** removes hundreds of copies. Keep separate
  variants with and without a copy constructor, and with an empty or a clearing default constructor: the callers'
  code depends on both.
- **Templates are instantiated where used.** A table initialiser with `new T<X>` reproduced the image's order;
  explicit instantiations and specialisations did not. "Specialisations" differing only in constants were default
  constructor arguments.
- **Run the clean link after every batch.** Per-object matching masks relocated words, so a wrong field offset
  into a global still counts as identical; only the whole-image comparison caught one.

## What a layout pass breaks in the second build

Byte matching and the clean link stayed green through each of these.

- **Run a replay after every round that deletes or renames symbols.** A tool that binds addresses from source
  comments as well as from the symbol table gave a wrapper its callee's address once the stand-in that had hidden
  the claim was deleted; the wrapper then called itself. Only a scenario reaching the code showed it. Let the
  symbol table win over a comment.
- **Macros select header forms.** A tool that moves includes in front of everything changes which form a header
  takes. Compare the macros each header sees, and build the second compiler for every batch.
- **Count functions without a body.** A helper the second compiler never emits leaves its address unbound.
- **An incremental test tree must drop renamed files**, not only deleted ones (`git diff --no-renames`), or it
  compiles sources that no longer exist and reports the current revision as broken.
- **Two ordering exceptions in VC8.** The first function needing an implicit one (destructor, array constructor
  helper, deleting destructor), and any function using a template instance, go to the end of the unit. An unused
  inline in front that needs the same helper prevents the deferral.

## Getting helpers out of the link

A fourth pass removed about 450 more extra functions from the same image.

- **VC8 emits a copy of every inline function it inlines**, `static` and `__forceinline` included. A helper
  leaves the link only when its text is written at the place of use. This costs readability in matched functions.
- **`??_G` follows the constructor and destructor only** if the destructor's body is in the class, or is `inline`
  in front of the constructor. An implicit destructor needs a never-called inline that destroys the class.
- **Some order is not reachable from source.** Adjustor thunks came out in a different order from run to run on
  identical input, and were involved in about 217 of 2,800 out-of-order steps.
- **clang drops an unused `inline` destructor another file needs.** A macro forcing the VC8 form has to be empty
  there.
- **Text-rewriting tools need a time limit and a growth limit.** One input hung a run and another grew a file by
  several kilobytes.
- **The limit on joining is conflicting class views.** Planned joins were nearly all refused on redefinitions;
  unify the views by hand first.

## Unifying class views so files can be joined

A first pass took the same project from 814 to 727 source files.

- **Let the compilers' messages drive the merge:** add the missing member, rename by offset, drop the duplicate.
  Keep a trial only if every matched address still matches and no member the source names has moved.
- **The number of declarations in front of a function can change its register loads.** Removing an unused
  declaration or moving an include brings the match back.
- **A constructor declared out of line in a header changes every subclass's constructor.** Define it in the class
  body.
- **Compare matches by address:** making a member virtual changes its decorated name.
- **A removed view takes its address comment with it.** A tool that binds from comments then needs a symbol row.
- **Put the new include in front of the view it replaces,** not behind the file's last include.
- **Splitting a raw byte array into fields breaks old indexing into it.** The bytes written are the same and
  matching passes; only an array-bounds sanitizer run reports the access. Search for the array name after a split.

From a second pass (727 to 690 files):

- **A join that loses a deleting destructor** usually means the destructor was inline in the original file.
  Marking it inline recovered most of them.
- **A join tool must not count a difference an input already had** as a new loss.
- **A macro that adds members to a shared class blocks joins.** Free helpers taking the object usually compile
  to the same code.
- **A function that loses its body in the second build can be the only sign of a bug there.** A tool had moved a
  loop in front of a macro that only the second compiler expands, which zeroed a count just after it was read.
  Matching could not see it; read the caller before treating it as bookkeeping.
- **Text tools must treat a macro without a semicolon as its own statement.**
- **A static array-bounds warning pass** catches indexing into split arrays, at constant offsets only.

From a third pass (class names declared several ways, 664 to 124):

- **A header generator can drop statements from inline bodies**, and no byte-match check, second-compiler check
  or replay noticed two such losses. After any tool merges class views, compare every inline body with its text
  at the start revision.
- **`#pragma pack` is part of a declaration;** an unpopped push leaks into every later header.
- **`__declspec(noalias)` can differ between callers of one method.** Give the exception a derived struct in its
  own source.
- **A typedef or local struct can hide a second class behind a header's name.** Rename it before unifying.
- **Unifying stops paying before joining is done.** Most remaining refusals were lost matches, not duplicate
  declarations.
- **Do not merge unrelated placeholder views into one class.** Stand-ins that only carry a method or two share a
  name, not a class. Merged into one with fields, they become a class the original never had, and an object-size
  sanitizer reports calls through it on smaller objects.

From a fourth pass (catch-all classes taken apart):

- **Symbol rows do not prove ownership.** About a thousand named a class that never declares the member; they
  were old generator guesses. Count declared members only.
- **Move a placeholder member to a real class only on evidence:** a caller, a vtable slot, another declared name
  at the same address, or both neighbouring functions (the weakest). The rest get small views with no data.
- **When one source has a member's body and another only declares it,** declare it in the shared class and define
  it `inline` behind the class in the source that had the body.
- **A view with no data has size 1.** When it gets real fields, the filler after it must shrink.
- **Rerun refused joins after unifying,** because the clashing views may be gone.

From the last pass (one declaration per class):

- **Several placeholder views are often one RTTI class.** Check vtable slots, field offsets and address
  neighbourhood.
- **A function that returns `this` is a constructor;** `throw()` on its declaration removes the exception frame
  around `new`.
- **Take `class` or `struct` from the RTTI type name.** A wrong key shows only in the vtable check.
- **A constructor in an element type changes `new T[n]`.** Keep the element plain and put the constructor in a
  derived struct.
- **`template <> K<T>::~K();`** declares a member instantiated elsewhere, and VC8 then assumes it may throw.
- **VC8 emits `??_G` for a class with a non-virtual destructor and clang does not.**
- **Random include orders** recover functions that depend on the number of declarations, not losses caused by
  sharing a file.

## Matching a join that loses functions

Thirty of 32 refused pairs were settled.

- **Find the culprit by deletion.** Remove each body of the joined text in turn, then each declaration; the one
  whose absence restores the lost function is the cause. It parallelises well.
- **A small function the image calls but the joined file inlines usually means the cut is wrong.** Re-cut before
  adding `noinline`. In this image the original order was one file per class, alphabetical.
- **A function at an odd address may be a header inline** that sits in the first file using it. With its real
  body in the header, callers match.
- **An 8-aligned local or struct anywhere in a file changes the registers** VC8 gives that file's statics.
- **Two copies of one constructor can differ in store order.** Look for the order that serves both.
- **Macros that shape a header count only at its first include,** so they go at the top of the joined file.
- **Text tools that split declarations must handle a function heading over two lines.**

## Order inside a file, and helpers, after the joins

A further pass removed about 400 out-of-order steps and 450 extra functions.

- **VC8 emits a function only after every function of the same file that it calls.** A call to a higher address
  therefore proves a file boundary; 22 were found this way.
- **Compiler-made functions and templates come at the end of the file, and so does everything that calls them.**
  A codeless device can pull them forward; often the function has to move in the same step.
- **Many invented helpers are library overloads** (the `math.h` float forms) or typed list iterators.
- **After naming identical-byte functions, check the vtable slots;** byte matching accepts a swapped pair.
  Classes without a vtable have no such check.
- **Exclude unmatched functions from automatic rewrites;** byte checks cannot protect them.
- **An explicit empty virtual destructor stores the vtable and an implicit one does not,** so the bytes show which
  the original had.

From a further joining pass:

- **Accessors found inside other classes' files are header inlines of the base class.** Sharing them removes many
  private copies at once.
- **Refused joins often come from our own duplicated blocks,** not from the compiler. Read "already has a body".
- **For interleaved files, joining improves the order far more than sorting or moving functions afterwards.**
- **Adding a constructor to a shared class can make calls like `(0,0,0)` ambiguous;** only building all users
  shows it.
- **Mangled names refer to nested classes by back reference,** so renames by pattern miss those symbol rows.
- **A wrapper that clears the environment also clears the test script's options.** Count the scenarios that ran,
  not only the pass line.

## Writing a helper out can change the second build

Found by an independent review; byte matching and replays passed.

- **A float parameter is a conversion.** Replacing a helper that takes `float` with the library call lets a
  compiler that evaluates in double pick the double overload and skip rounding the argument. Cast explicitly.
- **A helper's temporary dies at the semicolon once written out.** A pointer bound to `a + b` to keep the old
  codegen reads a dead object in the second build. Name the object there.
- **Review match batches independently.** Read what the second compiler emits for rewritten functions, not only
  the match count.

From matching the cuts and joins that lost functions:

- **One extra 4-byte stack slot after a cut can be scoping;** put the array in its own block, like a temporary.
- **A macro that shapes a header must stand before the first include of it** in a joined file.
- **A member that is only a `jmp` to the base destructor may be the compiler's implicit destructor** under a
  wrong name; a symbol row can name the link thunk instead of the function.
- **An uncalled inline doing `new T[n]` and `delete[]` makes VC8 emit `??_E` at that place;** `delete[]` alone
  did not.
- **Splitting a file can copy a global's definition into every part.** Matching stays clean but the whole-image
  link fails, and a check script that only filters output then just omits its lines. Check the lines are there.

From a further layout pass:

- **Files that alternate and lose matches when joined are often one text with the boundary at another address.**
  Try every address as the limit, and name the definition that costs the match.
- **Register knowledge shows boundaries.** VC8 knows which registers a function of the same unit leaves alone; a
  caller that does not use that knowledge was in another unit.
- **The image calls it but the join inlines it:** `__declspec(noinline)` on the callee if no caller inlines it,
  otherwise `#pragma inline_depth(0)` around that caller. Check the cut first.
- **Macro definitions affect registers** in sensitive functions just as declared names do.
- **Strays in the link map may be template or inline members** the linker took from the first object holding them.

From a further pass on helpers and order:

- **VC8 emits an inline member where its body stands, not where it is used.** Moving bodies out of the class to
  their address frees moves that moving functions could not.
- **`if (0) { p->f(); }` makes VC8 emit `f` without adding code,** and places it only if its class is not already
  defined further up the file.
- **Identical bytes do not show which file emitted a function.** Assign stand-in addresses only when helpers and
  order steps fall together.
- **A symbol row for a function that is only declared is dangerous:** a binding tool silently used another
  overload and the native build crashed, with every static check green.
- **Adjustor thunks were ordered by the compiler's heap addresses.** Run the compiler with address randomisation
  off (`setarch -R`) so measurements repeat.
- **Cuts and moves leave repeated declaration blocks behind;** scan for them after each.

From a pass that reached the object count:

- **Count objects that hold code, not sources.** Empty sources inflate the figure; take the library share of the
  Rich header from your own link.
- **A call to a higher address within one file proves a limit,** except recursion and adjustor thunks. A call
  that skips the thunk table proves one file.
- **A join that compiles without loss is not evidence.** Eleven such joins contradicted class spans or a proven
  limit and were taken back.
- **An ordinary inline lands in place only if the function that names it is emitted there.** A never-called
  inline host brings out compiler-made functions only.
- **Naming a shared inline to fix order can pull it into an earlier object.** Compare the between-file order by
  address afterwards.

From a pass that looked for missing cuts:

- **What a caller knows about a callee proves or disproves a limit.** If a join makes VC8 use the callee's free
  registers, drop exception states or inline it, and the image does not, the two were compiled apart.
- **A run of small header accessors begins a file,** so a run between two classes belongs to the second.
- **Two identical copies of a static or inline helper mean two files.**
- **A non-inline full specialisation is emitted where written; an explicit instantiation goes to the end of the
  unit.** Works only for members defined outside the class body.
- **An unused `static` is emitted if a function of the file names it in dead code.**

From a pass on value types and invented templates:

- **To test whether several value types were one class,** replace them across a copy of the tree, rebuild and
  list the functions that change.
- **A `noalias` device usually means the body belongs in the header.** An out pointer is often a return value; a
  constant stored before a loop is often a temporary built inside it.
- **Invented templates are emitted at the end of the unit and drag their callers along;** write them as plain
  types.
- **Including `<math.h>` in a shared header switches calls to the `float` overloads;** the `double` calls then
  need a `(double)` argument.
- **A type rename must skip string literals** and cover the hand-maintained binding tables.

From a pass where the order tools stopped gaining:

- **Variables used by one stretch only, and direct calls, decide a cut.** `.rdata` constants do not; they follow
  the functions across files.
- **A type passed by value bitwise had no user copy constructor;** adding one changes the callers.
- **Check order moves against the whole image.** A move that improves one object can push the bad step to a file
  boundary.
- **Tools that move functions must carry their address comments.**

## The order VC8 emits a unit in

Measured with small experiments on cl 14.00; this explains why sorting and moving functions stops gaining.

- **cl goes over the unit's functions in repeated passes, in the order the front end wrote them,** and emits one
  once every function of the unit that it calls, or takes the address of, is out. References count even when the
  call is inlined. The model was exact on 120 random call graphs without recursion, and only partly right with
  recursion.
- **Missing references are therefore the usual cause of wrong order:** a vtable store written out by hand where
  the original called a static function, or a call through a view class or second name that VC8 sees as external.
- **The original source order is not the address order:** a constructor often stood first and is emitted late.
  Do not address-sort files reordered by the model.
- **Adjustor thunk order is not reachable from source;** one unused declaration reorders all of a class's thunks.

From applying the emission-order rule:

- **A static function that stores the vtable marks the end of the first pass:** functions before it mostly refer
  to nothing in the unit, those after it mostly do.
- **A plain member with its body in the class is emitted only when an emitted function names it.** That places
  `??_G` relative to the destructor and the members it takes in.
- **Teach the order model about your own codeless devices,** or its exact predictions fall.
- **The second compiler can drop a member that only a device names.** Check native coverage by table, not by
  whether the build succeeds.

From a pass that turned stand-ins into members:

- **A vtable slot is the best proof that a function is a member;** so is a member calling it with its own `this`.
  Second-compiler record layouts map a stand-in's fields onto the class by offset.
- **Virtual members of a class template defined in the class are emitted instance by instance;** defined behind
  the template, all constructors come first. For non-virtual members this can make callers inline them.
- **VC8 numbers overloaded virtuals backwards:** slots swapped against address order suggest one overloaded name.
- **`&K::virtual` compiles to a vcall thunk;** to reference the function, use a qualified direct call.
- **A new member can override a base virtual by name.** Only a vtable check catches it.
- **Mark order-only codeless references apart from the ones the image proves,** so the guesses stay countable.

From a pass on vtable slots and duplicated types:

- **An extra helper byte-equal to an image function usually means a duplicated type.** Compare across all
  objects, not only within one.
- **A virtual belongs to the topmost base whose vtable holds the same function in that slot.**
- **A scan that removes unused address comments must never delete the only record of an address.**
- **A binding table may list a name twice on purpose;** removing duplicates can break matches.
- **A test heap that rejects a bad free and carries on hides the bug;** make the test fail on its message, and
  check weak-symbol differences (scalar against array deleting destructor) after type merges.

From a pass on duplicated value types:

- **If the image has an implicit base constructor,** the derived constructor's source stood just before the
  function that follows it, and the derived destructor goes right behind that constructor.
- **An implicit or in-class function comes out behind its first caller;** to place it, move its body out of the
  class to that spot.
- **Pass fixed-size text by value as words, not `char[]`,** or VC8 adds the /GS cookie.
- **After restoring sources, rebuild the objects before comparing;** stale objects hide lost matches.
- **After type merges, re-run the check for name-count sensitive functions;** several lose their registers each
  time.

From a pass that moved bodies from invented classes to real ones:

- **A stand-in beside an emitted real member means the original unit saw the real class,** so it belongs in a
  header.
- **A function that names an inline waits a pass itself;** try several hosts.
- **Matching bytes do not prove identity;** check what the callers target.
- **Small functions at a fixed spacing, repeated across units, are one template.**
- **Compare order between builds only over the addresses both have.**
- **A /GS cookie tells a character array from a word array** in otherwise identical types.
- **A member named only by a codeless device needs `__attribute__((used))`** under a second compiler.

From a pass that brought functions back to their own file:

- **A run of small inline class members in the middle of a file marks the start of another unit,** because VC8
  writes header bodies first.
- **The addresses of in-class bodies give the original declaration order of the members.**
- **An uncalled inline in the image belongs to the first unit that names it;** look for its type among that
  unit's own extra helpers.
- **An implicit constructor lands where the struct and the reference to it stand;** a body written in the class
  lands at the front of the file.
- **Dropping a second name from a binding table can break the second build** even when the match passes.

From a pass on deleting destructors:

- **One jump to a base destructor, beside a deleting destructor that calls the same, means the class declares
  none.** A written `~K() {}` stores the vtable first.
- **For the order destructor, members, deleting destructor, constructor:** put those bodies in the class in image
  order, and name the destructor and the non-virtual ones, never a virtual one (that creates a thunk).
- **If a caller's registers change when a function moves into the class,** it was not inline in the original.
- **A trial script must count a vanished address as a loss;** "0 different" alone does not.

From a pass that gave classes their real bases:

- **RTTI base attribute 77 means a protected or private base, 64 a public one;** getting it right fixes the
  class's type records.
- **A free `__stdcall` function in a vtable is an override that ignores `this`;** a naked `jmp [vtable+n]` is a
  virtual function calling another with its own arguments.
- **A virtual lying in the range of a unit that only uses the class has its body in the class.**
- **Functions behind an implicit deleting destructor at the end of a file usually belong to the next unit.**
- **Without virtual functions, VC8 emits a deleting destructor only where a unit deletes an object;** a second
  compiler never does, so define it for the second build under VC8's name.

From a pass on vtables that differed:

- **Check the checker first:** most "shorter" and "not emitted" vtables came from padding counted as slots and
  from binding rows of classes no source has any more.
- **The compiler knows the registers of a function defined earlier in the unit.** If a match needs the callee to
  be invisible, there is a unit limit between the two.
- **A class with its real virtuals, written as constructor, destructor, then the rest, usually gives the
  original order without any device.**
- **A helper that stores a vtable address into `*this` and returns `this` is a constructor;** one it calls first
  is its base class. A base field stored before the own vtable means the base constructor was inlined.
- **Try real types before tuning the count of declared names.**

From the pass that left no object interleaving:

- **VC8 uses the registers of a plain function defined earlier in the unit, not those of an inline one.** If a
  caller breaks when its callee moves in, try the callee as an inline member before calling it a unit limit.
- **If a caller matches only with a plain callee in front of it, both are in one unit.**
- **A register hack on a declaration suggests the callee is defined earlier in the same unit.**
- **A relocation the matcher only "learns" can hide a wrong class or wrong field order;** report names that
  resolve to several addresses.
- **A checker driven by a symbol list must also report what is emitted but not listed.**
- **A second compiler can see a trivial destructor where the header hides the real one;** make the build reject
  a deleting destructor of a trivially destructible class.

From a pass on the order between objects:

- **Order devices go stale as the source improves;** prune after each structural pass. An idle one can pull
  another unit's function to the top of an object.
- **A `static inline` helper copied into many objects does not show in the map but shifts distances;** look for
  one real member behind it.
- **Place objects in a link by their longest own run, not their first own function.**
- **An order device that names a constructor with `new` adds an unwind funclet.**
- **A destructor whose only definition is force-inlined gets no code from a second compiler;** only a coverage
  table shows it.

From a pass on helpers and misplaced inlines:

- **When an extra helper has a twin in the image and the twin's object also emits the extra,** the extra is
  usually the real function and the address belongs to an invented stand-in. Check those first.
- **VC8 emits an inline where its body stands.** For a header inline found in the middle of a file, the body
  belongs at that place in its home file; try that before any order device.
- **A device idle in its own object can matter in the linked image;** check pruning against the link.
- **A script that moves definitions can cross a preprocessor conditional;** compare the second build whole.

From a pass on value types:

- **If a default constructor writes constants and the image has no function for it,** try another constructor
  called with those constants.
- **If a helper has an empty constructor, try the clearing class first;** the optimiser removes the dead stores.
- **The order of adjustor thunks follows the length of cl.exe's working directory.** Count order steps without
  them, and compare only builds from the same directory.
- **A small value passed by value to an inline helper costs a stack slot once its class has a copy
  constructor;** passing by `const &` avoids it.

From a pass on generated destructors:

- **An empty written constructor and an implicit one give the same code but a different emission order.** Try
  the implicit one on the base when the derived deleting destructors land at the end of the object.
- **A free function that repeats a member's body may be a function template instance.** Put new templates in
  their own header; in a widely included one they changed register allocation.
- **Judge order by the linked image;** a per-file count can call a file equal that is worse in the link.
- **Test a form hypothesis over all sources in one run before converting files by hand.**

From a pass on inline copies and empty constructors:

- **VC8 emits every inline function it has inlined,** so units linked before a helper's home must not use it;
  plain member access, with a local reference for `this` and reference parameters where needed, keeps the code.
- **An unused inline constructor counts as a vtable user** and moves the deleting destructor.
- **The same masked constructor body once per element type proves a class template,** not a base constructor.
- **When registers depend on the number of declarations, removing one unused include can restore a match.**
- **Renaming a binding row hides a lost match from a per-file comparison;** only the full match shows it.

From a pass that wrote out helpers and counted what is left:

- **Binding arguments to local references reproduces what inlining binds,** so a written-out helper can still
  match. Check written-out code for pointers to temporaries: it matches but is undefined for a second compiler.
- **Marking a function `= delete` makes the second compiler list every use of an operator or overload.**
- **Static objects each bring several helper functions;** check that the image has them.
- **VC8 names deleting-destructor thunks `??_E...@@W`,** where clang uses `??_G`; hand-written thunk rows may
  duplicate them.
- **When a constructor cannot be written out, the loss is usually in the class holding the member:** the
  member's real type is probably another class with the same constructor.
- **After a while, count what is left by cause** (known source form, not reachable, unexplained) before
  spending more rounds.

From a pass on constructor twins:

- **When no body gives a constructor's store order, try base or member constructors in the initialiser list;**
  a box may derive from a point and a size.
- **Stand-ins with neighbouring addresses can be one class cut across two files;** join the files first.
- **Judge order by the whole link, not by one object's steps.**
- **A second build can succeed while a function has no code;** read the coverage table before each commit.

From a pass on type joins:

- **Equal bytes do not prove a type join.** Require field names that fit, and check the order between objects
  after each batch: a wrong join shows as constructors linked from units where the image has none.
- **When an inline body must sit at a given place, declare it only and define it there;** a body inside the class
  lands too early.
- **A class argument written `f(x)` is built in place; `f(T(x))` makes a local and copies it.**
- **A `noinline` body visible in the same source changes the caller's registers.**
- **A class size is proven by any allocation in the image,** not only the first.

From a pass on small value classes and list walks:

- **Try constants as constructor arguments, or default-construct a member and assign it in the body,** before
  refusing a type join.
- **Inline copies of a member are usually unnecessary:** VC8 inlines a plain member defined in the same unit.
- **When only registers differ in an inlined helper, count its named locals.**
- **A masked search of an extra's bytes in the image finds its real home.**
- **Integer arguments are computed after an inlined `if`; a class passed by value is computed before it.**
- **A function template used as a helper sends its caller to the end of the unit.**

From a pass that joined private list classes:

- **A list constructor with two bodies may be one:** with a growth step of 0 the inlined constructor stores
  `capacity / 10` last; an explicit step is stored before the counters.
- **Call targets name a list's element type:** follow add, insert, clear and the destructor through the thunks.
- **A `template <>` member without `inline` changes its callers' registers.**
- **A second compiler needs `extern template` in the header for a list destructor with an incomplete element.**
- **A trial script that rebuilds the baseline hides lost matches;** the matcher also counts any object that
  matches while the link may take another copy.

From a pass that named list element types:

- **A vector deleting destructor names the element type:** it pushes the element size and its destructor. An
  extra one with the same pair as one in the image is a second class of that record.
- **`p->~T()` emits the deleting destructor in VC8; `p->T::~T()` does not.**
- **A destructor defined in a shared header is emitted too early;** declare it in the class and define it
  `inline` at its own place in each source.
- **Order devices go idle after a type join;** try each file's devices again.

From a pass that joined a library class:

- **A port that binds overloads by class and name must fail on ambiguity:** two overloads bound to one address
  corrupt the stack on a path tests may never take.
- **An inline member the unit calls is emitted where the class stands,** even if every call is inlined; a new
  convenience member is therefore an extra function.
- **A function calling a template member the unit has not named moves to the end of the unit.**
- **A specialisation of a member whose body is in the class is not emitted without a call;** keep the explicit
  instantiation.
- **A rename map shared by several stand-ins must be checked against each one's addresses.**

From a pass that merged many stand-ins:

- **Inline functions are emitted in the order their bodies stand in the text,** not of use: the address order
  shows the original header order of that unit, and include order fixes such steps.
- **A run of tiny functions at the front of a unit is the set of inline members it uses;** it shows the file
  cut and the class's accessors. Check thin "view" stand-ins there first.
- **List every class layout of one size to find all stand-ins of a class at once.**
- **A field's signedness shows in the jump after a compare.**
- **`throw()` on a constructor changes its callers' exception frames,** so its macro must precede the first
  include of that header.
- **Automated renames must skip string literals,** except those holding mangled names.

From a flaky replay gate:

- **A frame-locked replay must not wait on a real-time thread:** an audio library that plays on its own thread
  makes "is this sound done" depend on machine load. Under lockstep, report a started sound as playing until
  the game ends it. Test a replay gate with every core busy.

From a pass on inline placement:

- **A header inline's body can be placed per unit** (declaration in the header, body in the source), which
  gives the image's order without moving includes.
- **The second compiler's vector deleting destructor may ignore the array flag;** a hand-written one for a
  class whose arrays are deleted must stay. Equal frames do not prove safety: check the heap's bad-free report.

From a pass that found precompiled headers:

- **Constructors and deleting destructors emitted late, behind a block of inlines, point to a precompiled
  header;** `/Yc` with `#pragma hdrstop` reproduces it in one compile. Delete the old `.pch` first.
- **Hand-expanded inline calls change function order even when the bytes match.**
- **Before pruning symbol rows, compare the whole trampoline table (address and target).** Equal frames do not
  show a wrong binding; the heap report does.

From a pass on the shared precompiled header:

- **Where the image puts a library header's inlines shows what the precompiled header held:** inlines in front
  of a unit's functions were outside it, inlines behind the functions that need none were inside.
- **`/Yu` and `/Yc` give nearly the same order,** so objects do not tell them apart.
- **The compiler defers precompiled inlines reliably only with enough in front of them in the header;** test
  with realistic library includes first.
- **A template instance waits like a precompiled inline, and an implicit function makes the first function
  naming it wait:** a late constructor alone does not prove a header.

From a pass that restored accessors:

- **Count field readers before and after each unit's first template instance** to see which fields had inline
  accessors in the shared header, without any source.
- **A byte match does not check a field offset on a global object** (it is in the relocation), and the same
  offset in an unrelated class also matches: read the receivers and check the linked image's targets.
- **After turning a read into a call, place the accessor's body in the unit before judging the order.**

From a pass that read unit cuts from inline members:

- **The linker keeps the first copy of an inline, so its address names the first unit that used it:** units
  before it that should not call it, and later ones that should, show as a list to check.
- **Every inline a unit uses is written out, even if all calls are expanded:** a helper without an address was
  never in the original, and a field with no reader in the image was read directly.
- **Accessor bodies in a class come out in the order written;** move neighbouring accessors together.

From a pass of joins on inline evidence:

- **If joining two files changes a caller's code, the callee was inline:** a plain function compiled in front of
  its caller changes the caller's registers.
- **An inline with no call in the image was expanded in the unit where it stands;** look there for its body by
  hand. A misplaced inline usually belongs to the unit whose inlines follow it.
- **A destructor written in the source file puts it at that place and the deleting destructor behind the
  constructor;** an empty one in the class puts both behind the constructor.

From a pass on global initialisers:

- **A dynamic initialiser names its unit by the global it constructs,** when only one unit uses that global.
- **A forced template instantiation, or two neighbouring files emitting the same class helpers, suggests they
  are one unit.**
- **Before regenerating a table, look for its generator:** a table made from your own files can overwrite one
  holding evidence from the image.

From a pass that moved initialisers into their units:

- **An initialiser shows a class's real constructor and destructor,** which turns stand-ins into real classes.
  A dynamic initialiser that only registers a destructor is a constant constructor folded into the data.
- **A function lost by a join can mean a wrong type, not a wrong join:** with a constructor in view the compiler
  knows more (that an object does not escape, for one).
- **Signs against a join:** the compiler expands a call the image makes, or callers gain exception frames for
  constructors now in view.
- **Re-run the reordering tool after a round of type changes,** and check each file in the linked image, not
  only in its object.

From a pass that joined views and checked cuts:

- **Whether the compiler expands a call depends on how deep it stands in conditions,** even conditions it later
  removes: a kept call does not prove the body was out of view.
- **A function with no caller in the image is often an inline member expanded everywhere;** find its text
  written out by hand.
- **A direct call to a higher address across a proposed cut refutes the join.**
- **A function that only sets the vtable is usually a plain destructor,** and explains the exception frames of
  its users.

From a pass that removed forced no-inlines:

- **Try deleting `noinline` first; most are unnecessary.** Where one is needed, look at conditions the compiler
  proves and drops, and at a callee too big because its own callees were inlined.
- **In an image linked without dropping functions, a helper whose bytes equal an uncalled function of the same
  unit is probably that function under another name.**
- **An assignment operator may need its body in view even where it stays a call.**

## Where the compiler puts a deleting destructor

- **It has no place of its own:** it follows the first function that uses the vtable, and waits for the
  destructor. Destructor written first gives destructor, then deleting destructor. Constructor first pushes it
  to the start of the second pass, behind the functions that need nothing and ahead of those that wait.
- **A class in the precompiled header with an inline constructor** (the implicit copy constructor counts) puts
  it at that class's place among the precompiled inlines, behind the unit's own functions.
- **A misplaced deleting destructor usually means missing calls:** functions that waited for an inline member
  come out early when its text is written out, though the bytes match. Restore the calls; searches over
  switches and order devices find nothing without them.

From a pass that applied the deleting-destructor rule:

- **If restoring a small inline call loses a match, look for a larger enclosing member with a constant
  argument.**
- **A function that calls nothing right behind a class's last deleting destructor suggests a new unit;** confirm
  it in the link, since a cut can lose no match and still worsen the order.
- **A cut that loses a match because the compiler no longer sees another body is evidence for one unit.**

From a pass on where inline members stand:

- **An inline member stands once in the image, in the first unit that calls it, and members of one class stand
  there in declaration order.** This shows which restored calls are wrong although the bytes match, and which
  small leftover units are really header inlines.
- **A `volatile` flag plus a returned pointer in a small function means it returns an object by value.**
- **A test on a stash revision leaves out untracked files,** and a failed build can leave old logs that look
  like a pass.

From a pass on look-alike containers:

- **Several near-identical container classes with invented element types are probably one template;** write its
  members with calls to its own accessors and iterator. Hand-placed specialisations hide this: search for
  functions with a known member's bytes under another name.
- **A specialisation of an in-class member is inline and vanishes when nothing calls it;** a lost address then
  points to a caller under a wrong name.
- **Fix a conversion's dropped line before running an order search,** which otherwise rearranges around the gap.
- **After merging types, compare the calls of each weak copy:** a unit seeing the element type incomplete would
  delete it without its destructor.

From a pass on container walks:

- **A class's destructor calls name the element types of its containers;** a wrong type shows at once as a set
  of new helper functions, and a byte match alone does not prove the type.
- **The compiler keeps registers across a call to a plain function it has already compiled in the same unit;**
  if an inline member stops matching, check whether its callee should be inline too.
- **A specialisation declared in a header with a body only one compiler sees silently drops the function in
  the other build.**

From a pass that gave globals their real classes:

- **A name with two symbol rows (jump thunk and function) needs both** when two tools read them: one takes the
  first row and one the last.
- **A match run can carry on when one object fails to compile;** check every count line, not only the total.
- **For a class without a virtual destructor clang makes no deleting destructor,** so a native build needs a
  stand-in for it.
- **clang emits the array form of the deleting destructor only in units that `new[]` the class,** so link order
  picks the copy unless that one is made strong; a scalar copy winning leaks and frees the wrong address.

From a pass that replaced view classes:

- **A view class can hide a dependency as well as invent one:** a call on a view names a function the object
  does not define, so nothing waits for it. When a function comes out too early, look for calls on views first.
- **An in-class inline enters the order behind its first user, in class order,** so the image's order gives the
  order of the declarations.
- **Class template members come last, in declaration order, one type after the other.** A destructor with its
  body in the class puts `~T` before the deleting destructor; with the body outside, the deleting one is first.
- **Map view members by offset from the compiler's record layouts,** after giving each view's members unique
  names.

From a pass that removed casts:

- **The compiler uses what a function of its own unit leaves unchanged.** A caller that matches only when that
  body is unknown marks a unit boundary between the two.
- **A constructor may need `throw()`,** or its callers get an exception frame.
- **Which header comes first can move an inline function;** compare order counts without adjustor thunks,
  whose order changes with any declaration.

From a pass that replaced hundreds of views:

- **Replacing a size-1 view with a real class turns `this + N` into scaled arithmetic.** Byte matching cannot
  see it in code only the other compiler sees: audit the syntax tree for pointer arithmetic on `this`.
- **A function that moves although its source did not change points at its unit,** or at an include or
  in-class body added to a shared header.
- **Replacing views does not by itself reduce casts;** type the real class's fields next.

From a pass that typed fields:

- **Type the field before removing the view;** where the class has `void *` or filler, removing the view only
  moves the cast.
- **A cast that converts implicitly is not always redundant:** it can slice, select an overload or change the
  size read. A cast in a macro body goes only if it says nothing in all uses.
- **Compare calls and pointer-arithmetic units per function before and after retyping;** the byte match cannot
  see stride changes in code only the other compiler sees.
- **A renamed field can be captured by a local or parameter;** check the reverse rename finds as many places.
- **Splitting filler can leave old accesses past the shortened array;** run a bounds check.

From a pass that named fields:

- **The format strings and keys used by an object's save, load and debug functions name its fields;** search
  them before guessing.
- **A renamed field can be taken over by a local, a script value or a derived class's field** of the same
  name; build with the shadow warnings on, for each compiler branch.
- **An include that brings an inline member in front of the precompiled-header stop moves functions;** use a
  forward declaration with the same class-key, which is part of the mangled name.
- **Merging a view into its class can make a member visible and inlined.**

From a pass that merged views into classes:

- **Check the vtables after merging a view into its class:** a changed parameter type silently turns an
  override into a new virtual, and the byte match does not notice.
- **Symbol names inside `__asm__` labels are missed by renames;** only the native link finds them.
- **Without COMDAT folding in the image, two classes that share a function address are the same class,** the
  best source of merge candidates.
- **Unused inline classes can still hold the function order;** measure before deleting them.

From a pass on forwarders and merged families:

- **The old compiler tail-calls with stack arguments when they pass through unchanged,** so an argument-less
  stand-in is never needed; a "stdcall" function that hands on the this register is a member.
- **A view without a destructor replaced by a class with one, under a hand-written `delete this`, releases
  twice;** check for it in code only one compiler sees.
- **A member with a copy constructor can make a device emit the vector copy iterator in the wrong unit.**
- **Allow-lists that hold mangled names must follow a class rename.**
- **Order counts that include adjustor thunks can depend on the build directory's name;** compare without
  them.
- **A freestanding memset written as a loop can be optimised into a call to itself.**

From a pass that followed shared addresses:

- **Classes sharing a function address are the best merge clue,** but a kept view pair proves only the call
  address, not the class: check pairs whose view is just a forwarder's argument.
- **A free function that jumps to a member with a stack argument is `__stdcall`;** `__cdecl` pushes the
  argument again.
- **A two-int class by value and two ints give the same callee bytes;** only the caller's jump tells them apart.
- **A twin line in an order census often means a function stands under a wrong name.**
- **A build step that edits sources runs before staging,** or the commit differs from the tested tree.

From a pass on a program's main window classes:

- **A container's constructor names the real class of each pointer it stores,** often where a refused merge
  had the wrong target class.
- **A constructor written as stores through offsets is often an initialiser list with member constructors;**
  restoring it can put helper functions back in place.
- **A forwarder that calls right after entry without loading the this register is an ordinary member call.**
- **The compiler lays out stack slots differently once it has seen the callee's body;** a declared-only second
  name reproduces that.
- **A one-byte difference can come from far away in the same function:** swap halves of old and new text to
  find it.

From a large sweep of view joins:

- **Names that share an original address belong to one class,** and so does a global declared with many
  pointer types; a shared address does not settle a small general type.
- **A function taking and returning its first pointer argument, with a dead volatile zero, returns a class by
  value.**
- **A block of stores in a member's field order is that member's own constructor.**
- **When a join costs order steps, look for a small header that began to include a big one;** split out light
  headers.
- **A join tool that skips a source directory needs that directory checked by hand** after header changes.

From a pass that corrected wrong joins:

- **A call through a cast of `x + offset` to a large class means the function belongs to the member at that
  offset,** not to that class.
- **Unexplained zero stores at the start of a constructor are the members' own constructors.**
- **When only the order of one floating sum differs, try adding through a reference.**
- **Before a round of joins, give placeholder virtual slots their real signature** and remove macros that hide
  constructors; both block many joins.
- **A join can worsen the target class** (a return type decays to int): read the diff of the class.
- **A symbol row for an overload with no definition passes the byte match;** only the second build's link
  catches it.

From a pass that gave virtual slots one name:

- **Joining views can change the real class's virtual** (a parameter or return type) with the byte match still
  clean; only a vtable check sees it.
- **Joins made in parallel copies chain;** after merging, follow each name to its end, constructors and
  destructors included.
- **A body moved into its class can pass for every object and still change which object supplies it in the
  linked image.**
- **Check the revision a smoke run prints:** an intent-to-add entry can make a stash revision come out empty
  and the run test the last commit.

From a pass that unified globals:

- **Find the real object behind a global and type its interface slots first;** the views then disappear in
  groups and still match.
- **A small function that is called where the compiler would inline it marks a file boundary.**
- **A constructor in a header is emitted where the unit first needs it;** if the image has it among one file's
  functions, define it there.
- **When two symbol rows share a name the last one gives the address,** so a thunk's row goes before the body's.

From a later pass over the same order:

- **Run the ordering tool again after many type joins;** they make better orders possible.
- **When a widely included class gets new members, try each declaration alone;** removing an unused
  declaration can pay for a new one.
- **A destructor that frees fields of the list object itself shows the list head derives from the node.**
- **A temporary marker in a scripted replacement must not occur in mangled names.**
- **For a field named from a key, trust the string-table key over the guessed name.**

Things that pass the byte match and every gate but are still wrong source:

- **A raw image address written as a number** points nowhere in a rebuilt image. Search the sources for values
  between the code base and the end of data, in decimal too.
- **A function that stores a vtable constant is a constructor or destructor in disguise;** write it as one.
- **A block that copies a pointer to a temporary to read one field is an inlined accessor.**
- **Changing a return type from int to pointer scales `F() + n`;** check the callers.
- **Try string and float literals before named constants;** most match.

- **VC8 predeclares only the single forms of operator new and delete:** a unit that sees no array declaration
  calls them for arrays too. The byte match does not see which one is called when one jumps to the other;
  compare each call target with the image's.
- **A function that stores a constant 0 or -1 through `this` is a constructor,** and its neighbours are usually
  the same class's members.
- **A result that is only what is left in eax means the function returns `void`.**
- **Score order by the unit's own functions,** ends included.

Header inlines and unit boundaries:

- **The small accessors at the start of an original unit are the header inlines it uses, in `#include` order.**
  Make them inline members of the real class, call them at their uses, and split big headers so the classes can
  be ordered.
- **A second such block inside a file marks another original unit;** one at the end belongs to the next unit.
- **A member that only an order device names needs its body in the class,** or another compiler emits no code.
- **A forward declaration costs no order; an added include can.**

- **The compiler emits a unit's front block in the order the classes are defined,** not used, so the block
  gives the original header order.
- **Pairs of identical functions side by side in the image are one class template with two arguments.**
- **A new template member can drag its callers to the end of the unit;** an explicit specialisation in the
  header takes them back. With the body inside the class a later specialisation is inline, so define it outside.
- **Judge a mismatched copy of a shared function by the copy the linker keeps.**

- **A class defined in the .cpp puts its inline members at that place;** a class in a header puts them in the
  front block, in class order. A front block in the middle of a file starts the next unit.
- **Many order devices naming one function of the same file suggest a wrong unit boundary.**
- **A leaf that writes a constant and returns `this` is a constructor;** let its callers build the object to
  prove it.
- **A virtual with its body in the class is emitted at the vtable's first use,** with the deleting destructor
  right behind it.
- **Read a source-rewriting tool before running it;** several here rewrite every source when given no arguments.

How cl.exe orders a unit:

- **The compiler goes over a unit's functions repeatedly and emits each once everything it refers to is out,**
  so the image shows the passes as ascending runs.
- **Recipe:** order the source class by class: constructor, then the later-pass functions, then the first-pass
  ones. A function the image emits a pass later than yours has an inline member written out by hand; one you
  emit too late uses an inline of the precompiled part.
- **A function can wait a pass for a call that is later optimised away,** so empty leaves next to a class are
  candidates.
- **If a layout count moves without a reason, rebuild the unchanged revision first.**

Applying the pass recipe:

- **If the image's second pass is one long run, put that block, in image order, before the first-pass block;**
  what it calls then stands behind it and waits a pass by itself. Small classes with implicit functions in
  between can defeat this.
- **A function emitted a pass early often has a member call written out by hand,** or a second name for a
  function hides the reference.
- **Interface and small derived classes without a declared constructor give the grouping.**
- **Keep standard headers the original did not precompile out of your precompiled part.**
- **A tool that shows each unit's functions, image against build, makes the passes visible.**

Thunk order and test gaps:

- **The compiler orders a class's adjustor thunks by heap address,** which the environment, the length of the
  directory name and address randomisation change. Run it with a fixed environment and directory name (a mount
  namespace does it) to get one object in every tree.
- **The deleting destructor stands right behind its class's first constructor;** an implicit function right
  behind its first caller. Macros that add copy or delete members push it to the end of the unit.
- **A first-pass function cannot stand behind later-pass ones,** so that pattern marks a wrong file boundary.
- **Check that some test actually writes each file format;** calling the save functions from a script is not
  saving a game.

- **A function emitted a pass early often has an inline call written out by hand:** a serialiser's
  save-or-load branch, or a field read whose accessor exists in the image.
- **An inline virtual with its body in the class stands between the constructor and the deleting destructor.**
- **A wrapper that renames the compiler's directory breaks `../` paths;** skip it for those, and pass its
  debugging variables through.

- **An inline function that is out of place on its own:** let the header only declare it (a macro the source
  defines) and define it `inline` at the image's place; this also places implicit destructors of plain classes.
- **Leave adjustor thunks out of any order metric:** their order changes with any declared name.
- **Know when to stop:** once a step costs one order device each, or depends on where the compiler places
  library inlines, record the reason and close it.

- **Closing table:** end the ordering work with a table of unit, steps and reason, so the open cases can be
  picked up without repeating the search.

Towards the whole image:

- **A range of functions without incremental-link thunks is a static library;** link it as one before measuring
  addresses.
- **Measure "functions at their original address" and fix from the front;** each fix extends the exact prefix.
  The thunk table's size decides where the code begins.
- **Members defined in a class are emitted at the class's place in the text;** the deleting destructor follows
  them when the destructor is in the class and something besides the vtable refers to it.
- **Data: commit placeholders with the original's type, size and section;** put the values, from the user's own
  binary, into the linked copy of an object, so matching is the same with and without them.

- **In its first pass cl.exe orders functions by the offset of their intermediate code;** the precompiled part
  and the source's own part each count from 0 and are merged. To place library inlines, put the standard header
  first in the precompiled part and move headers with inline bodies behind `#pragma hdrstop`.
- **For a helper the image lacks,** write its text out; if operands then come out swapped, copy the pointer into
  a new variable. Check first whether it is an image function under another name.
- **Position moves in jumps:** one size error holds back everything behind it.

Helpers the image does not have:

- **The compiler writes out every inline, static or member helper even when all calls are expanded,** so a
  helper with no address in the image is wrong source. Look first for an image function with the same body.
- **To remove one and keep the match, reproduce what the call left behind:** a by-value class is a
  copy-constructed variable; a reference is a pointer variable; scalars are named locals, last argument first;
  temporaries as arguments need one comma expression to stay alive.
- **A class holding a `char` array brings the stack cookie;** the same bytes as `int` do not.
- **Thunks that match nothing may be library templates instantiated in one of your own objects;** use the real
  library classes there.

- **Use the real library classes where the image has library code;** keep the library's names in their own table,
  compared but counted apart from the game's functions.
- **cl.exe keeps the body of a `static` function even when every call is expanded** (also `static inline` and
  `__forceinline`). It has no thunk, so lists made from thunks miss it.
- **Compare each helper's bytes with every image function:** many are a real function under another name.

- **Never hand-write CRT or C++ library code,** in the sources or in the host port: use the toolchain's headers
  for matching and the host's standard library natively. When the object layouts differ, give the program a handle
  whose members call a real host object, and put the Windows behaviour in through the library's own hooks
  (a `codecvt` facet for CR LF, a `filebuf` override for Ctrl-Z, a `ctype` table).

- **x87 operand order of inlined code** follows the total number of named locals (period 32), a named sum inside
  the inlined function, and parentheses; the order of operands in the text does not matter. Compile 32 copies of a
  function in one source to search them in one run.

- **Fix every environment variable the compiler sees,** `TMP` and `TEMP` included: their length changed the
  function order.
- **A file-`static` function gets a register convention from VC8 without `/GL`.**
- **When one unmatched function holds the front,** add a diagnostic link that leaves its extra bodies out, to
  work on the size errors behind it; never report its count as the state.

Data sections:

- **Order data from the front of each section** and count pieces at their place in the section; addresses are only
  right once the code in front has the right size.
- **The linker pads a data contribution by a fifth of its size,** so the gaps give array sizes. Check every shrunk
  bound against its accesses: the original may read past its table.
- **VC8 lays out globals that have constructors by a hash of their names;** only the name can order them.
- **A placeholder's bytes are zero,** so the matcher must check its address against the source's line, never
  accept any address.
- **One shared precompiled header with its own object** may be the original's; it moves data into place.
- **A virtual declared under another name than the matched function** passes a per-function match and a vtable
  check, and the link then puts 0 or a wrong address in the slot. Have the link report list names no object
  defines, and keep the list empty.

The class hierarchy:

- **Mirror the image's RTTI and check it by tool:** compare every declared class's bases with the image, and fail
  on a new member call through a cast to another class (a dereferenced cast and a cast-initialised variable too).
- **Byte matching does not prove a type.** Any class with the member at that offset matches. Type a pointer as the
  most derived class that every object reaching it has: read the allocation sizes and constructors, and check
  the run-time vtables under a debugger in a few levels.
- **A view of part of a class hides the real member types;** declaring the member with its class removes many
  casts at once.
