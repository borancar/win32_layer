# VC8: the operand order of commutative operations `[vc8]`

Referenced from `SKILL.md` and from the symptom index of `byte-matching.md`.
Read it when the residue of a port is which operand of an `fmul`, `fadd`,
`add`, `imul`, `and`, `or` or `xor` is loaded first (`fld A; fmul B` against
`fld B; fmul A`, the order of two products in a sum, `add r,[m]` against the
mirrored pair), and before any dead-local dial, cast sweep or permutation of
a sum.

The rule below is not inferred from outside. It was read out of the
compiler's back end with the vendor's public symbols and confirmed by dumping
the keys from the running compiler ('How it was found'). It replaces the
empirical laws collected over many rounds in `byte-matching.md` (the node
counter, the symbol key, the chunks of 32, the periods of 8 and 4, 'the newer
symbol first', the dials); 'What it explains, and what it refutes' maps each
of them. Measured on one build, `c2.dll` 14.00.50727.762 at
`/O2 /Gy /GR /EHsc`; for another build repeat the method, do not assume the
constants.

**Status.** The rule predicted four experiments before they ran and explains
every recorded law. On one port it then took the listing from 66 lines to 0
with every step predicted before its compile ('The numbering of hashed
expressions'), but the last steps needed padding with dead statements, which
the project's owner rejected ('Devices that move numbering without code'):
what was kept is the part without padding (66 -> 28). So the rule is
complete enough to close a port; what it cannot supply is the original's
symbol and expression population, and padding is not a substitute for it.
That port was later MATCHED without padding and without a dead local, by
key arithmetic: the entries between the hashed addresses counted, the
class-1 slots counted, each residue fixed with one predicted compile
('Count the entries between the addresses', below). What had stood in for
the padding was FEWER keys, not more: a pointer copy and product
parentheses the original did not have.
A second port was then closed with NO device (4 lines -> 0), by structure
alone: once symbol keys were understood as reusable slots ('Symbol keys',
below), a by-value operand of an inline operator put the operands' symbols
where the image's order needed them, and nine of eleven natural respellings
of the result kept the match.

## The rule

The back end canonicalises every commutative node in one routine (public
name `OptLeftWeightTree`): the node's operands are sorted with a STABLE merge
sort, DESCENDING by a 32-bit key stored in each operand node. The first
operand after the sort is the one loaded first (`fld A; fmul B`). The written
order survives only a tie. Sorted: add, multiply, and/or/xor, two more
commutative opcodes and the commutative intrinsics; subtraction is not.

```
key = depth << 24 | count << 16 | hash16
```

- **count**: a symbol or memory leaf 1, a constant 0, an operator 1 + the sum
  of its operands' counts.
- **depth**: a leaf 0; an operator starts from its first operand's depth, and
  a later operand of equal depth adds 1 (it reads like a register-need
  number).
- So the HEAVIER subtree goes first, before any hash is looked at; among
  operands of equal depth and count the hash decides.
- **hash of an operator** = (sum over operands i of `hash_i << (i & 7)`) +
  (opcode - a base), 16 bits, the operands taken in their sorted order. In
  practice: a conversion adds 0x1d to its operand's hash, the parenthesis
  node 0x20, `a + b` is `h1 + 2 * h2 + 0x31`, `a * b` is `h1 + 2 * h2 + 0x33`.
  It WRAPS at 16 bits: a sum of large hashes is small, so the order of two
  terms is not monotonic in the keys of their leaves.
- **hash of a constant**: its value.
- **hash of a plain symbol** (parameter, local): its symbol key rotated left
  by 5 in 16 bits, that is `symkey * 32` below key 0x800; key 0x800 wraps
  to 1.
- **hash of an optimizer temporary** (a common subexpression, a hashed
  address): `symkey << 6`.
- **hash of a memory leaf `[base + off]`**: `off + 8 + (hash(base) << 8)`, in
  16 bits. Of the base only a few bits survive: with a plain symbol as base
  the low THREE bits of its key (`(key & 7) << 13`), with an optimizer
  temporary as base the low TWO (`(key & 3) << 14`).
- **A leaf whose symbol or base is a temporary defined by a tree takes that
  tree's key.** Before global optimisation a member read `p->m` at offset
  `off` is `[t]` with `t = add(p, off)`, so its key is that of the `add`:
  count 2, hash `32 * key(p) + 2 * off + 0x31`. A read at offset ZERO has no
  `add`: it is a plain memory leaf, count 1, and so ranks below every read at
  a non-zero offset whatever the symbols.

**Symbol keys.** A symbol's key is `pool number * 32 + slot`. The allocator
keeps separate pools of 32 per symbol class, and hands out pool numbers on
demand from ONE counter, so the classes interleave:

| class | holds |
|---|---|
| 0 | optimizer temporaries and the temporaries of hashed expressions |
| 1 | user variables, parameters, the symbols of inline expansions, the per-field symbols of aggregates |
| 2, 3 | other kinds (not operands in what was measured) |

Class-1 keys are given in this order: the parameters first (the last
parameter gets 1; in a member `this` comes first); then each variable at its FIRST
REFERENCE while the function's statements are read (an initialiser is a
reference; a declaration without one is not); then the symbols of each inline
expansion, in expansion order; then the per-field symbols of aggregates that
were only reached through `this` or references, in one batch after inlining,
in site order (the first field is the aggregate's own symbol, created when
the aggregate was; the others come in this batch). The fields of a local
record get theirs at the first DIRECT reference; they become late symbols
only when every access in front goes through inline members. When a class
fills its pool, its next pool takes the next free pool number, behind
whatever the other classes took meanwhile: one more symbol can move every
later symbol of its class by a whole pool or more.

**Class-1 keys are slots, and a freed slot is given out again.** The key is
the symbol's place in its pool, not a sequence number. Read off the
allocation dump with names (`C2_MODE=alloc C2_NAMES=1`: the same key printed
for several names in turn):

- When an inline is expanded, its symbols are created in the order `this`,
  the parameters from the LAST to the first (the hidden return pointer of a
  member returning a record counts as the first, so it comes behind them),
  then the locals in declaration order.
- A parameter that is SUBSTITUTED by its argument is freed at once. `this`,
  the hidden return pointer and a nested constructor's `this` are freed when
  the expansion is over. A parameter that holds a value (by value, or the
  parameter of a constructor whose arguments are computed) survives.
- The next symbols created take the freed slots (not in ascending order: a
  micro that freed slots 8, 10 and 17 gave them out as 10, 8, 17). So a
  local of a LATER expansion can get a LOWER key than the surviving symbols of an
  earlier one, when that earlier expansion left enough free slots below
  them.

**So 'the newer operand first' means the larger slot key, not the later
creation,** and these move operand order with no code of their own:

- *Symptom:* a product or sum of a caller's value and an inline's local (a
  parameter `t` of a wrapper against the fields of a difference vector)
  stands the other way round at every site, the same instructions
  otherwise, and no dead local moves one operand against the other.
- *Source forms* (each changes how many slots an expansion frees, or the
  order in which surviving symbols are created):
  - a parameter of an inline member BY VALUE against by `const` reference:
    the by-value copy is one more expansion (the copy constructor's), which
    leaves more free slots below the surviving parameters;
  - a member operator against a free one (`this` is one more freed slot);
  - the number of parameters of an inline, and their ORDER when one of them
    survives: the last parameter is created first, so a by-value last
    parameter of a wrapper is created second and can take a freed slot
    below symbols an earlier expansion left;
  - a value as a LOCAL of a wrapper against a parameter of it.
- *Evidence:* one port, 4 lines -> 0. `d = b - a` through `operator-(const
  V &o) const` freed four slots below the constructor's three surviving
  parameters, the wrapper behind needed six, so its local `t` landed ABOVE
  `d` (12 lines). With `t` as the wrapper's by-value last parameter it took
  a freed slot and all three products turned (8 lines). With `operator-(V o)
  const`, the subtrahend by value, the ordinary wrapper with a local `t` got
  a low slot too: 0 lines, and robust (nine of eleven respellings: wrapper
  parameters by reference or value, `V p(d, t)`, `V d(b - a)`, operand
  order of the later sums). Reproduced in a micro: the keys of the three
  freed symbols reappear on the next three symbols made.
- *Confidence:* **held** *(match)*; the slot reuse is read from the dump.
  Which freed slot a given symbol takes is not predicted yet: read it.
- *Where parameter order is INERT:* when every parameter is substituted
  (copy-propagated to the caller's symbols) and no surviving symbol changes
  place. Moving a scalar among the four parameters of a constructor, first
  or last, by reference or value, gave one code in seven texts. Check with
  the dump whether a parameter survives before trying its position.

**What a return convention costs in slots: by value against an out
parameter.** The slot count of an expansion depends on how the inline hands
its result back, with no difference in the code.

- *Symptom:* the operand order at the LATER of several like sites differs
  (the first two corners of a quad right, the last two turned), the per-field
  batch needs to cross a pool edge between two of them, and the symbols
  the earlier expansions made lie too close below that edge. Padding had
  met the condition by pushing the edge up.
- *Measured* (allocation dump with names, one port, an inline that
  projects a vector to a two-member point, expanded at several sites):
  - returning the point BY VALUE through a local and the hidden return
    pointer costs 6 class-1 slots an expansion (the local, four
    equivalents, one for the argument's first field): the first expansion
    pool is full after the first site;
  - writing through an OUT PARAMETER (`void f(const V &v, P &o)`, a pointer
    the same) costs 2: all sites' symbols stay in the first pool;
  - returning a constructed temporary `P(a, b)` costs 4 and changes the
    code;
  - a user copy constructor or default constructor on the point changes
    neither the cost nor the code.
- *Evidence:* the out-parameter text compiles to the same code as the
  by-value text (same figure, same instruction count) and meets one of the
  two slot conditions with no device. Not applied: the figure did not
  fall.
- *Confidence:* the costs are read from the dump; no match rests on them.
- Related costs, same port: a wrapper round a virtual call with three
  reference or pointer parameters costs ONE slot in all (its parameters
  are substituted and reuse freed slots) and no code; a by-value VECTOR
  inline between the sites (`V mid = b.Mid(a);` returning `V((float)((x +
  o.x) * 0.5), ..)`) reproduces the image's per-member code and moves the
  per-field batch in steps of 3 and 6 slots with its signature (parameter
  by reference, by value, free function with one or two by-value
  parameters, a local returned). The image's batch split was reached by
  one signature, at four instructions fewer; the forms with the right
  count sat 3 slots to either side. A candidate for missing structure
  between two sites, not a result.
- **State the requirement on symbols before trying a form.** Written as
  'these two keys in pool range A, those two in B, key(y) > key(x) + 0x200',
  a form can be rejected from its dump alone, and a return convention that
  CANNOT meet it (6 slots a site here) is ruled out without a sweep.

**Class-0 keys are sequential.** `j` more class-0 temporaries in front of
the per-field batch move every hashed-expression key by exactly `+j`. Dead
code makes reader temporaries and no hash entries. `(double)` casts make
neither.

**Which symbol holds a field's value.**

- A field written through an inline constructor is held in the
  constructor's PARAMETER symbol (copy propagation keeps the source): after
  `V d(b.x - a.x, ..)` the values of `d` live in the slots of that
  expansion's parameters, not in per-field symbols of `d`.
- A field first referenced DIRECTLY in the function's own text gets its
  symbol at that point of the reading, before any expansion, in the first
  pools. So when neither of two fields was referenced before, `a.x + p.x`
  against `p.x + a.x` decides which symbol is older, and the sort then loads
  the newer one first whatever the written order. The written order of a
  sum is inert EXCEPT where it is the first reference of its operands.
- A change that removes an early direct reference moves this as a side
  effect: once `d = b - a` goes through an operator, `a.x` and `a.y` are no
  longer referenced at the top, a later `a.x + p.x` becomes their first
  reference, and that sum has to be written with the operand first that
  the image loads LAST.
- An aggregate touched only through inline members in front of a loop
  (`d.Length2()` in place of `d.x * d.x + ..`) keeps its fields without
  direct symbols until then.

**Pools in order of first use** (one large function): the function's own
tuples; the inline expansions (all expansions together took 17 pools of
temporaries there); the per-field batch; the optimizer's rebuild; the
hashed expressions. An inline ACCESSOR costs class-1 symbols, not
temporaries: `const float &M(int) const` or `double M(int)` for twelve
coefficient reads per expansion added 200 class-1 symbols and 39
temporaries; `float M(int) const` three per expansion more.

**A float returned by an inline is STORED when an object with a destructor
is in scope.** `float M(int i) const { return c[i]; }` used in a
projection: in a function with no destructor object every result is
forwarded on the x87 stack; the same body with one `Obj o;` (non-trivial
destructor, so an EH region) in scope stores every result to a compiler
temporary cell first (20 cells for 20 reads in the micro).

- *Symptom:* `fstp [t]; fld [t]` round each accessor read, or 150 to 250
  more instructions than the image, after an accessor was introduced for
  operand order; or the reverse, the image has such copies and ours has
  not.
- *Source form:* in a function with EH state, a float coefficient is read
  directly or through an accessor returning a reference or `double`, not
  `float` by value; in a function without, the `float` accessor is free.
  The same accessor can therefore be right in one caller and wrong in
  another: no contradiction.
- The same rule gives a float CONSTRUCTOR PARAMETER of an inline expanded
  inside an EH region its double store (`fstp [a]; fld [a]; fstp [b]`):
  the parameter is materialised, then copied to the member.
- *Evidence:* a two-function micro that differs in the one declaration.
  *Confidence:* measured on the micro, consistent with two ports; no match.

**A scale through an inline with a by-value `double` moves hash keys
down.** `double Scale(double a) const { return a * k; }` in place of the
written product, on the plain text of the large port: the image's
instruction count and every site of the later half exact with NO
parenthesis device, where the tuned text needs several. On the tuned text
it changed nothing, and it did not combine with the out parameter above
(far worse). A lead for 'fewer hash entries in front', not a result.

**Two passes.** The sort runs twice per statement. Before global optimisation
the operands are still `[t = add(p, off)]`, ordered by base keys and offsets
as above. After it the addresses are hashed-expression temporaries: the
operand `c[k]` is then a memory leaf on a class-0 base, and what is left of
the base is its key modulo 4, that is the number of fresh class-0 allocations
made before the hash entry of `p + off`, modulo 4. That number depends on how
many hash entries the function makes before the expression's first
occurrence (in a micro a float member read through a pointer and widened
made four, an operator one; the `hash` dump shows them one by one). **The second pass decides the
emitted order.**

**What is a node, and what is not.**

- NO node, so no effect on any key: a `(double)` cast on a float operand, the
  written order of two factors, the written order of the terms where it does
  not change which pairs form a node, float against double products. 35
  spellings of one projection gave one tree and one code.
- A PARENTHESIS NODE (count + 1, hash + 0x20, one more pair of hash entries):
  explicit parentheses round a subexpression, the result of an inline
  function (a getter, an identity, a product helper), a cast to float of a
  computed value, a named `double` local that is forwarded. Round a plain
  named float local the node vanishes: `(d) * t`, `(float)d * t` and
  `Id(d) * t` order as `d * t`.
- The parenthesis node acts twice: it adds 1 to the count of its subtree
  (which then goes first against a sibling of the same shape), and its hash
  entries shift the class of every hashed address created behind it.
- Two plain float locals: the one with the larger class-1 key, the one
  referenced later, is loaded first.
- Association is kept. `(a + b) + c` and `a + (b + c)` are different trees;
  only the operands of one node are sorted.

## The numbering of hashed expressions

The second pass compares classes and hashes of the global optimizer's
temporaries, so their KEYS decide, and the keys are sequence numbers. Read
off the `hash` dump of one large function:

**Three stretches plus one.** The temporaries of hashed expressions take
keys from the first free pool behind every other symbol of the function, in
this order:

1. first pass: one entry per expression node of the whole function, in
   program order;
2. one assignment entry per assignment;
3. the compare entries;
4. second pass: program order again, now TWO entries per node (the node, and
   the assignment to its temporary).

The class of a member read `[p + off]` in the emitted order is the key of
its SECOND-pass `add(p, off)` entry, modulo 4. Hence the arithmetic of one
float parenthesis node, which the rule above only called 'two more hash
entries':

| where the parenthesis node stands, in program order | shift of the class of a given member read |
|---|---|
| behind the read | +1 (its first-pass entry only) |
| in front of the read | +3 (first pass, and its second-pass pair) |

Inside the second pass a node shifts only the entries behind it relative to
the ones in front. A node in an inline counts once per expansion site, each
site at its own place: a parenthesised product in a helper expanded at three
sites, two in front of the reads and one behind, moved their classes by 7,
and one more parenthesis behind them brought them back (+8 = 0 mod 4).
Predicted, then measured.

- NO entry: integer parentheses, a named float copy that is forwarded, a
  pointer alias.
- NO second-pass node either (classes unchanged, measured on the port that
  was closed with it): parentheses round a single coefficient or a single
  vector member; reference, pointer or `double` accessors on the
  coefficients (first-pass entries only, +1 per read); parentheses round an
  OUT-OF-LINE call's result; the written order of the terms.

**Count the entries between the addresses.** The class of each member read
is a key modulo 4, and keys are consecutive, so the DIFFERENCE of two
classes is the number of second-pass entries between the two addresses,
modulo 4. That turns a class residue into counting:

1. Dump the hash entries (`C2_MODE=hash`) and list the address entries of
   the coefficients in key order with the gaps between neighbours:
   `tools/c2-hashgaps.py file.hsh <base name>`.
2. From the image's operand order at each site write the class each
   coefficient needs, and from those the needed gap of each neighbouring
   pair, modulo 4.
3. Compare gap by gap. A float parenthesis node is two second-pass
   entries, so an interval that is off by 2 wants ONE node inside it, and
   nothing outside that interval has to change.
4. Pick, per interval, a lever that puts its node there and nowhere else.

- *Symptom:* the coefficients of a row-times-vector expression have the
  wrong class at every expansion site in the same way; single parentheses
  fix one and break another; an additive model of levers failed before.
- *Evidence:* on the port the gaps of a plain text were 22, 34, 9, 11 and
  the image needed differences 2, 0, 3, 1: three intervals off by 2 each.
  One node per interval (a parenthesised product in two of them, the scale
  factor through a one-line inline `double Scale(double a) const { return
  a * k; }` in the third) gave every class at once. A matched out-of-line
  twin of the same arithmetic carries the same asymmetry between its two
  rows, so the original had something on the products of one row that the
  other had not; what it was is not known (two codeless parentheses stand
  for it in the match).
- **A node in a shared inline counts at every expansion.** One parenthesis
  in a helper expanded eight times cost about 0x30 keys: it fixes classes
  and moves every later hashed-expression key, including a wrap (below).
  When only one site needs the node, the helper is the wrong place.
- **An inline that takes over an operation can LOWER the keys** (the scale
  helper: 0x1c fewer in front of the shared terms).
- **The two passes shift differently; use it to move one group and not
  another.** A parenthesis node moves first-pass keys behind it by 1, and
  second-pass keys by 1 if it stands behind the expression in program
  order and by 3 if in front (the table above). A last residue needed one
  group of classes at -1 with another unchanged: dropping one node moved
  the first group by -1 and the second by -3, dropping another moved the
  second by -1 more (-4 = 0 mod 4). Predicted to give 0 lines; it did, in
  one compile. Three other sets
  with the same arithmetic also gave 0.
- *Confidence:* one port matched with it, every step predicted before its
  compile; the match keeps three codeless parentheses.

**Whether a pointer is used directly decides the pass its addresses are
found in.** A member read through a COPY of a pointer (`T *q = p;`, a
`void *` result kept in a second local, a typed local made from a
parameter) gets its hashed address in the second pass, two entries per
node. Read through the pointer itself (the callee's result typed and used
directly, an out parameter typed, a helper taking the parameter) the
addresses are found in the FIRST pass: one entry per node, and every later
hashed-expression key moves DOWN (by 0x34 and 0x5c for the two pointers
measured; the match needed only the first). In the first pass a parenthesis node is +1 on every later
class. A cast at each use (`((T *)p)->`) gives the same keys as the typed
pointer.

- *Symptom:* a residue stated as a key window that needs FEWER keys, and
  untyped or copied pointers in the port's text. Type them first.
- *Evidence:* one pointer typed and used directly put the wrap between two
  shared terms exactly where the image has it, with no padding; that text,
  with the plain form of every helper, had all the image's instructions.
  Not every copy goes: two element pointers cost 0x1c keys when REMOVED
  and stayed. *Confidence:* part of the same match.

**Class-1 slots that cost nothing.** When the residue is 'this record's
field symbol must be the n-th slot of its pool' (the slot question of
'Working a residue', step 5), count what takes a slot:

| statement | class-1 slots | hash entries |
|---|---|---|
| a dead initialised local `int k = 0;` | 1 | none |
| a USED named constant: `float ground = 0.0f;`, `int id = 0x4f7;` passed where the literal was | 1 | none, same code |
| a `double` constant local | 1 | +1 second-pass entry (moves classes) |
| a pointer alias `q = p` | 1 | +1 second-pass entry |
| a named constant that is a constructor's argument | 3 | |

So the natural device-free way to supply one or two slots is to NAME a
constant the function uses. The match above took its two slots that way.

**Scattered against whole records, by how the fields are first reached.**
A local 12-byte point filled by an inline setter for two fields and a
direct store to the third (`p.SetXY(a, b); p.z = h;`) stays a whole local,
and its second field, reached only through the inline, becomes a late
per-field symbol in FRONT of the records declared behind it: their field
keys move by two slots. Built by a constructor, by assignment from a
constructed temporary or by a three-argument setter it is scalarised (the
frame loses the local's bytes); with direct member stores its fields get
early keys. Read which it was off the frame (whole cells 12 apart against
scalar cells) before tuning classes. *(one port, six forms tabulated, part
of the same match)*
- A parenthesis node also comes from extra parentheses round an inline
  call's result (`x = (p->Get(a, b));`), and a rounding store appears when
  that inline returns `float`; returning `double` there has no store.

**Count beats hash.** In `(b * u) + x * a + c` the product under the
parenthesis node has count + 1, so the sort puts it first at every site,
whatever the keys. Use this when the inequalities ask for a class
combination that cannot exist: two operands whose entries are a fixed
distance apart have classes tied to each other, and no shift separates them.
Then stop moving classes and change a count.

**Which operand is hashed first decides a key's parity.** Of the two
operands of a node the one with the larger first-pass key is hashed first,
and a member load is four entries (the address, two for the read, the
conversion), so in a plain text the hashed address of a given member always
gets an even key. An inline's `float` result is a parenthesis node, five
entries, and makes it odd. On a small out-of-line projection that was the
whole requirement: 96 factor and term orders gave three codes, none right
(factor order never matters, term order only as association), and the
plainest text with the coefficients read through `float M(int i) const {
return c[i]; }` matched. Use a small function of the same arithmetic as a
one-bit bench of this kind; but a result there does not carry over to a
large function by itself (the same accessor in the large port copied every
coefficient to a frame cell, 822 instructions for 586).

**Shared subexpressions are leaves hashed by their key.** A common
subexpression made at an earlier statement enters a later sum as a plain
temporary: count 1, hash `(key << 6) & 0xffff`. That hash has a period of
0x400 keys, so of two such temporaries the one with the larger `key &
0x3ff` goes first, and which that is depends on whether a multiple of 0x400
lies between the two keys. The ABSOLUTE key therefore matters, not only
differences and classes: every pool of other symbols allocated in the
function moves all hashed-expression keys by 32, and the order of two shared
terms flips when the wrap passes between them. A sign of this case: a
smaller function of the same shape matches without help, because the wrap
falls elsewhere there, while the large one has two shared terms exchanged at
one or two sites and no class or count lever touches them.

**State such a residue as a window of key shifts, in BOTH directions.** A
wrap can be reached by more keys or by fewer: on the port above the order
of the two shared terms needed all keys moved up by 0x256..0x300 (the
padding's 19 to 24 pools) or DOWN by 0x100..0x1aa. Measured without any
device, the fully plain text of the function (no parentheses, no helper,
the plainest form of each call) was only 74 to 208 keys ABOVE the wrap,
closer than the tuned 28-line text, which had been climbing away from it;
but the plain text lost the frame (six instructions fewer). So the figure
in diff lines is not a distance to the solution: write each residue as its
window, and judge a text by how far its keys are from the window, with the
frame as a separate constraint. **Closed since:** what removed the keys
with the frame kept was a pointer typed and used directly instead of
through a copy ('Whether a pointer is used directly', above), the plain
form of each helper, and one inline that took over the scaling; the plain
text then sat inside the window and the wrap needed no device. The FEWER
direction was the right one, and each product parenthesis the tuned text
had collected (about 0x30 keys each through the shared helper) had been
pushing the port away from it.

## What it explains, and what it refutes

| older law (`byte-matching.md`, section 13) | what it is |
|---|---|
| 'the heavier subtree is evaluated first' | exact: depth, then count, compared before the hash |
| 'a dereference at offset 0 weighs less than any member' | a read at offset zero has no `add` tree: count 1 against 2 |
| the symbol key `16 * idx(p) + off`, larger first | the first-pass key `32 * key(p) + 2 * off + 0x31`; `idx` is the class-1 symbol key |
| 'symbols are allocated in chunks of 32', figures with period 32 in the dead-local count | the pools; the period marks a symbol crossing into its class's next pool |
| 'offset-zero operands compare with period 8' | only the base key's low three bits reach a memory leaf's hash |
| the node counter, 'key `N & 3`', the cost table of fillers | the second pass: the class of a hashed address is the count of class-0 allocations in front, modulo 4; the 'costs' are hash entries per statement |
| 'locals count by first assignment, parameters right to left', 'a dead or unreachable first assignment counts' | class-1 keys are given at first reference while the statements are read; dead code is read too |
| 'the newer symbol is loaded first, across three arenas' | larger hash first: caller symbols, then expansion symbols, then temporaries (`key << 6`) usually have growing hashes. Not a law: the hash wraps, so a symbol past key 0x800 or a temporary past key 0x400 ranks low again; and a class-1 key is a SLOT that is reused, so a symbol created later can have the smaller key ('Symbol keys') |
| 'the dead-local dial', 'the dial has a position', 'a dial without position' | an initialised dead local is one class-1 symbol at its place: it shifts later class-1 keys by one and, across a pool edge, by a pool. Position matters because keys are given at first reference; the period-8 'dial without position' is the low three bits of a base key |
| 'the dial is rigid across an arena border', 'a site no symbol count moves is missing structure' | a dial moves class-1 keys only. It cannot change a count, a depth or the class of a hashed address, and it shifts a caller symbol and a later expansion symbol together |
| 'a named `double` puts its product first', 'a cast to float splits the tree', 'an inline getter changes the order', 'parentheses round the cast count' | one mechanism: the parenthesis node |
| 'a copy of a parameter at the top', 'a pointer local for one side', 'a local inside the inline', 'member against free operator', 'the argument spelled per site' | each gives an operand another class-1 symbol with another key (a local ranks above every parameter; an expansion symbol above the caller's) |
| 'dead reads of the operands' members', 'the same read through an empty inline' | hash entries and per-field symbols created early: they move hashed-address classes and field keys, which a plain dead local cannot |
| 'the form at one site depends on what follows it' | the second pass runs on the optimised statement, where later uses decide what is a shared temporary |

**Refuted or narrowed.**

- 'A `(double)` widening reorders' is not a node: on float operands it
  changed nothing in the key dump or the code. Where it was recorded as
  moving an order, look for the parentheses written with it; re-measure with
  the dump before relying on it.
- 'Dead locals are inert for operand order' (an early micro result) is wrong
  in general: they are inert only where no compared key is a class-1 key
  that they move.
- 'Factor order never reaches the code; term order does' holds as far as it
  goes: neither written order is read. Term order acts only through
  association, that is through which pairs form a node.
- A dial that closes a function is still a device. The rule now says what it
  stands for: that many more class-1 symbols referenced in front of that
  point in the original (named locals, by-value temporaries, expansion
  parameters).

## Working a residue

1. Dump the sort keys of the port's text (`C2_MODE=sort`, opcodes 2a7 and
   2a5 for products and sums) and find the site. Each statement appears
   twice; read the SECOND occurrence. In a function with inline expansions
   a node appears three times (the function before expansion, an
   intermediate pass that still shows the caller's symbols, the final one):
   the LAST occurrence decides.
2. Write the image's order as an inequality between the two keys: depth and
   count first, then the hash, remembering the 16-bit wrap. Do this for every
   wrong site and every right one; the right ones are constraints too.
3. Decide which term has to move, and take the lever that moves that term and
   nothing else:

   | what must change | lever | dump that shows it |
   |---|---|---|
   | a count or depth | a parenthesis node: parentheses, an inline result, a float cast of a computed value; or another association | `sort` |
   | the class (key mod 4) of a hashed address | hash entries in front of its first occurrence: a parenthesis node adds two, a member read several | `hash` |
   | a class-1 key | where the symbol is first referenced; which pool it lands in; whether it is a caller symbol, a parameter or local of an inline expansion, or a late per-field symbol; which freed slot it takes (by-value against by-reference parameters of the inlines in front, 'Symbol keys') | `alloc` with `C2_NAMES=1` |
   | the order of two shared subexpressions (plain temporaries) | their keys modulo 0x400: the number of symbol pools allocated in the function ('The numbering of hashed expressions') | `sort`, `alloc` |

   Take the levers in that order: a count decides before any hash, a class
   before a pool. Write the prediction down before each compile; a step that
   was not predicted is a coincidence and will not survive the next change.

4. Only then spell it. A dial of dead locals moves class-1 keys only.
5. If the inequalities ask for keys that no spelling of the port's statements
   gives, the original had another SYMBOL POPULATION with the same
   statements, and the keys say which: operands that need keys in the first
   expansion pool were parameters or locals of an inline (a value constructed
   through an inline constructor puts its arguments there; a pointer or
   reference constructor, or a maker function returning the record, does
   not); fields that need late keys were only touched through inline members
   until that point. State the residue that way and stop respelling.

Measured examples of the steps, on one port with ten expansions of a
projection:

- Parentheses round each product of the projection (`(c1 * v.y) + (c0 * v.x)
  + (c2 * v.z)`): predicted to add two hash entries per product, moving one
  coefficient's hashed address from class 2 to class 0 and leaving another at
  3, so that every site pairing that coefficient with y turns. All six did
  (84 -> 66 lines).
- 11 to 13 dead ints at the top: predicted from the pool edge that the field
  symbols of four local records had to straddle; the sites turned exactly in
  that window (84 -> 78).
- 35 cast, factor-order and term-order spellings: predicted inert; one tree.
- 0 to 39 dead locals on the parenthesised text: no gain, as the remaining
  inequalities were about pools the dial cannot reach.
- The end points as a pair built by an inline constructor from two floats:
  the operands become the constructor's parameter symbols, in the first
  expansion pool, the range the inequalities asked for (66 -> 52, not
  applied: an invented class, and four instructions missing).

- The same port, continued to zero: a parenthesised product in an inline
  helper (count, 52 -> 28 with the pair above), three dead locals in an
  inline expanded last (the late per-field batch moved by three keys, so two
  records' fields fell in the next pool, -> 11), and 320 dead statements in
  the same inline (20 pools, the wrap of the shared terms, -> 0). The window
  for the last was computed from the dumps before the run (19 to 23 pools)
  and held at every point measured inside it and failed at both points
  below. The two dead-code steps were then rejected, see below.
- And to zero again without them, as three independent residues written
  as arithmetic: (1) the gaps between the coefficient addresses for their
  classes, (2) the slot count in front of one record's field for the
  corner sites, (3) the first-pass/second-pass shift for the last group of
  classes. Each was fixed with one compile. Robustness of the result: term
  orders, the equivalent node sets and two dead ints in place of the two
  named constants all stay at 0.

## Devices that move numbering without code

They exist, they are predictable, and they are NOT a default tool.

- **Dead locals with expression initialisers in the function:** eight
  statements take one pool. Classes do not change (dead code leaves no hash
  entry); class-1 keys behind them and all hashed-expression keys do.
- **Natural spellings alone did not reach it.** Four generated families of
  the large port's text (up to 17 independent natural choices each:
  parentheses per product, eight forms of one call, a named vector, by-value
  against reference helpers, accessor kinds), random-restart hill climbs,
  12,400 compiles, 93 local optima: none below the hand text's 28 lines.
  With the slot rule applied blind (by-value parameters, user copy
  constructors, reference parameters on each helper: 12 texts) nothing
  either, most far worse. The climb's score was diff lines; scoring by the
  key windows above was not tried.
- **Scored by nodes, the same.** Later the padded zero text was used as a
  REFERENCE: the sorted operand order of every commutative node of the
  function is stored from it, and any text gets, in about a second, the
  number of nodes whose order differs, the hash class of each coefficient
  base and the keys at each site. That is the right objective (the tuned
  text is 8 nodes off, at two sites), and an anneal on it (350 steps), all
  one- and two-toggle neighbours of the best candidate (211) and a 400-text
  climb with the out parameter found nothing below the start.
- **Check the objective and the model before the long run.** An additive
  model (each lever's shift of each class, summed) predicted 216 lever sets
  with the target classes. Twelve were compiled: NONE had the predicted
  classes. A parenthesis changes which products are shared between sites,
  so its shift depends on the other levers. Compile a dozen predictions
  before trusting a model or a surrogate score; had this been done first,
  the survey behind the model would not have been run.
- **Test the search space on a matched sibling.** 216 uniform designs of
  the projection (constructor by value, reference or initialiser list;
  parameter by reference, pointer or value; result by local, constructor,
  out reference or out pointer; named temporaries; a local for the base)
  were run on a MATCHED sibling of the port: none gave 0, best 72. The
  sibling's matched text is itself a per-site mix. So 'one class used the
  same way everywhere' is not in reach of either function, and a space
  that cannot re-find a known match will not find the unknown one.
- **When the search is exhausted, say what is missing in symbols, not in
  lines:** here about 0x180 more class-0 keys in front of two temporaries
  and one more class-1 pool in front of the third corner, which the
  padding had supplied. That is a question about what the source had
  between two sites (an inline with locals), and no lever search answers
  it.
- **The same inside an inline that is expanded LAST** (called once, in front
  of the final `return`): its symbols are allocated behind every real
  expansion and in front of the late per-field batch and the hashed
  expressions. So it moves those two and nothing else: each local there
  pushes the per-field batch by one key; statements of the kind `w = w * 3 +
  1` take one pool per 16. This separates what a dial at the top of the
  function moves together.
- One nested expression of that depth overflows the parser's limit (C1026):
  it has to be statements. Use `unsigned` arithmetic: with `int` the dead
  chain overflows, which is undefined behaviour in the second build even
  though no code is emitted in the first.

**The padded port was matched later with none of this.** The search
families above failed because the levers they toggled were not the missing
ones: the text carried a pointer copy and product parentheses that the
original lacked, and no toggle removed the copy. When a search over
natural spellings finds nothing, list what the text has that a plainer
text would not, and measure the plain text's distance to each window.

**Put it to the owner; do not use it by default.** On the port above the
owner REJECTED the padding: hundreds of dead statements that exist only to
advance a counter are not reconstructed source, whatever the byte count
says. Record what the device proved (the residue is absolute numbering: the
original function allocated that many more symbols before its hashed
expressions, most likely real expansions or temporaries the port lacks),
report the figure with and without it, and leave the port at the figure
without. A few dead locals may be covered by a project's standing rule;
padding of this size is a separate decision, asked for each time.

**Re-measure a figure before offering it as a choice.** When a device is
rejected, the fallback offered in its place ('without the padding it is N
lines') must be measured on exactly that text, from a clean build, before it
is offered. On this port an intermediate figure taken from the round's
report did not reproduce once the padding was removed: it had been measured
on a text that still carried part of the device. A sequence of figures in a
report describes cumulative texts; no single one is a property of a subset
of the changes.

## How it was found

The method is worth more than the rule: it works for any residue that is the
compiler's internal bookkeeping (numbering, hashing, sorting, pools), and it
took one round where outside inference had taken dozens.

1. **Fetch the vendor's public symbols for the compiler's own DLL.** A
   Microsoft binary carries a CodeView record with its PDB's name, GUID and
   age, and the public symbol server serves the stripped PDB under
   `<pdb name>/<GUID><age>/<pdb name>`. `tools/pe-pdb-key.py c2.dll` prints
   that path; fetch it from `https://msdl.microsoft.com/download/symbols/`
   with `curl -fL`. The request carries nothing but the DLL's own debug key:
   no project data. For the VC8 back end the PDB has about 9,700 public
   names, 5,000 of them functions, with no types and no locals. Put the
   download in a directory of its own, outside every repository.
2. **Turn the names into a function list**: `tools/pdb-publics.py c2.pdb
   <image base>` (needs `llvm-pdbutil`) prints `0xVMA=name`.
3. **Decompile by name.** Grep the list for the pass (`Opt`, `Hsh`, `Sym`,
   `Tup` prefixes name the optimizer, the expression hash, the symbol table
   and the tuple builder) and decompile single functions with the name list
   as function definitions (`kuna decompile c2.dll 0xADDR --addr
   --define-function @fn.txt`). For this rule the reading list was the sort
   routine and its comparison (`OptLeftWeightTree`, `OptCmpHashVal`), the two
   key halves (`OptNodeComplexity`, `OptHashNode`), the symbol allocator
   (`SymAlloc`, `SymAllocPool`, `SymKeyToSym`) and the hash insertion
   (`HshInsertEntry`). Compute one key by hand from the decompile for a
   two-line micro before going on.
4. **Run the compiler under gdb and dump.** The PE host of
   `original-compiler.md` is an ordinary ELF process and the DLLs load at
   their preferred bases, so `gdb -batch -x script.py --args <host> cl.exe
   ...` works. Start with `starti`: the DLL is not mapped yet, so set a
   HARDWARE breakpoint on the address (a software breakpoint cannot be
   written); for more than four sites stop once on a hardware breakpoint and
   set software ones then. A breakpoint whose `stop` prints and returns
   `False` costs 30 ms to 2 s a file. Check the hand-computed key against the
   dump first.
5. **Predict, then run.** A rule read from a decompile is a hypothesis until
   it has predicted a result on a real port that was not known before.

Nothing of the vendor's goes into a repository or into this skill: not the
DLL, not the PDB, not the name list, not a decompiled listing. What is
recorded is the rule, in our words, and scripts that rebuild the dumps.

## Rebuilding the dumps

`tools/c2-dump.py` is the gdb script, with three modes:

| `C2_MODE` | line | use |
|---|---|---|
| `sort` | `S op ty=T KEY operand \|\| KEY operand` | every commutative node as it enters the sort, operands in the order before it; `C2_OPS=2a7,2a5` filters opcodes (2a5 add, 2a7 multiply, 291 conversion, 294 parenthesis) |
| `alloc` | `A symkey exit caller < outer caller`; with `C2_NAMES=1` the symbol's name behind the key | every symbol allocation: which key, and who asked (user variable, temporary, hashed expression). With names, a key that repeats is a freed slot given out again: filter the class-1 exits of the last function and read the line as the order of creation |
| `hash` | `H symkey op operands` | every hash entry of the global optimizer with its temporary's key; `tools/c2-hashgaps.py file.hsh <base>[,<base>]` lists the address entries of one pointer's members per pass, with class and gap |

```
python3 tools/pe-pdb-key.py   <vc8>/bin/c2.dll            # the symbol-server path
python3 tools/pdb-publics.py  <dir>/c2.pdb 0x10b00000 > <dir>/fn.txt
C2_SYMS=<dir>/fn.txt C2_MODE=sort C2_OPS=2a7,2a5 \
  gdb -q -batch -x tools/c2-dump.py --args <host> <vc8>/bin/cl.exe /nologo /c /O2 ... file.cpp \
  | grep '^S ' > file.sort
python3 tools/c2-sortview.py file.sort                    # the products, compact
```

In an operand, `name#K` is a symbol with key K (hex), `~` marks an optimizer
temporary, `{...}` its defining tree, `[base+off]` a memory leaf, and the
four digits behind an operator or memory leaf are its hash. Check the set-up
on this micro: `void t(A *a, float *m) { use(a->f[1] * m[2]); }` with a
struct of floats must give `add(a#2, 4)` the hash 0x79 (`2 * 32 + 2 * 4 +
0x31`), its conversion 0x96, and the product's first operand the key
0x01030096 against 0x0103007e.

The script's breakpoint offsets, registers and node fields are those of the
SP1 build. For another build of the back end:

- `sort`: the breakpoint is the call of the merge sort inside the sort
  routine; find the register that holds the node there. The node fields used
  are the opcode, the kind, the key, the symbol or first-operand pointer and
  the sibling link; read them off the decompile of the two key functions.
- `alloc`: one breakpoint at each exit of the allocator, the new symbol in
  the return register; the key is a field of the symbol. The exits tell a
  fresh slot from a recycled one (a recycled temporary repeats its key).
- `hash`: a point in the insertion routine where the entry's temporary and
  opcode are in registers; the operand list is a global array the routine
  fills.
- Override with `C2_AT` and `C2_HASHOPS` (the script's header), and pass
  `pdb-publics.py` the base the DLL really loads at.

Wrap the three modes in a project script that compiles a port's text exactly
as the build does (same flags, same include paths) and writes
`<base>.sort`, `.alloc`, `.hsh`. Function-specific probes (which operand is a
coefficient, which a coordinate) are regexes over the `sort` file and stay in
the project.

## Limits and open points

- One build, one flag set. The pools, the opcode numbers and the hash
  constants are the build's.
- Classes 2 and 3 of the symbol pools were not needed and not characterised
  beyond their existence.
- The rule orders the operands; which x87 FORM a site then takes (`fld
  st(n); fmul [m]` against `fld [m]; fmul st(n)`, the copy-and-multiply
  form) is the code generator's, with the sorted first operand loaded first.
- The base/index order of an indexed address and the order of one integer
  `add` among siblings (`byte-matching.md`, 'The base/index order of an
  indexed address'; `vc8-regalloc.md`, 'One commutative operation with its
  operands the other way round') are commutative adds and so candidates for
  the same sort. Neither was re-measured with the dump: do that before
  another device there.
- Of the two ports the rule was first applied to, one is closed (the slot
  rule: a by-value operand of an inline operator, the record touched only
  through inline members in front of the loop). The other is closed too
  ('Count the entries between the addresses'): the corner question was a
  slot count, answered by two named constants and an inline two-field
  setter. Not known there: what the original had on the products of one
  row (two codeless parentheses stand for it).
- The order in which freed slots are reused and the exact set of symbols
  freed at the end of an expansion were read off two functions' dumps, not
  from the allocator's code.
- The slot costs of return conventions and of a by-value vector inline were
  read off one port's dumps. Untried there: further by-value vectors (the
  arrow tips, a 2-D normal), by-value and reference mixes per site.
- On the port taken to zero with padding: answered. Not twenty more pools
  but fewer keys (a pointer used directly, plain helpers), and the slots
  from named constants.
- The entries-per-statement figures of 'Class-1 slots that cost nothing'
  and the pass a pointer's addresses are found in were read off one
  function's dumps, not from the optimizer's code.
- The three stretches of hashed-expression keys were read off one function's
  dump; the compare stretch was not characterised beyond its position.
- Other back-end decisions read the same way (the scratch rotation, the
  instruction scheduler, the late head merge) are in
  `vc8-backend-passes.md`.
