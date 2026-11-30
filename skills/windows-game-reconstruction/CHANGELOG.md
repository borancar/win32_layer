# Changelog: windows-game-reconstruction skill

One line per change to the skill, oldest first. Matching idioms go in
`docs/byte-matching.md`, not here.

- 2026-11-04: created. Stage 1 specified from the ArmyMen2 loader.
  Commandos triage so far: `comandos.exe` is PE32 i386, base `0x400000`,
  no relocations, `SizeOfImage 0x3E9000`, imports DDRAW, WINMM, mss32,
  WSOCK32, SHLWAPI, KERNEL32, USER32, GDI32, ADVAPI32, SHELL32, ole32.
  `comandos_w10.exe` is byte-identical to it. Image collides with the
  `0x700000` ELF placement ArmyMen2 uses; the ELF must move.
- 2026-11-04: standing rule from the user: loaders may be per game; the
  platform implementation (`win32_layer`) must be common and shared.
- 2026-11-04: Commandos loader started: `https://github.com/retro-foundry-games/CommandosBEL/blob/master/src/loader.cpp`
  (per-game), `Makefile` (ELF linked at `0x10000000`), `tools/peimports.py`.
  `CMD_DRYRUN=1` maps and binds without running. 271 imports: 114 bound by the
  layer, 59 more by `src/stubs.cpp` (41 mss32, 18 wsock32), 98 missing
  (KERNEL32 44, USER32 37, GDI32 5, SHELL32 5, ADVAPI32 3, SHLWAPI 2, ole32 1,
  WINMM 1). First real run: CRT startup reached, then stopped at
  `KERNEL32!GetSystemTimeAsFileTime` (named by its stub). Next: grow the layer
  with the missing KERNEL32/USER32 imports, rerun, repeat.
- 2026-11-04: license decision: Commandos GPLv3; win32_layer GPL v2 or later (README only, no extra text file).
- 2026-11-04: layer grown for Commandos: `stubs.cpp` (mss32, wsock32),
  `kernel32ext.cpp` (TLS, locale en-US, lstr*, ids, version, console, file
  copy, time text), `user32ext.cpp` (window, pointer and key state, dialogs and
  menus that fail), 8 already-implemented functions exported. Result: 255 of
  271 imports bound; the 16 left are SHLWAPI 2, GDI32 5, ADVAPI32 3, SHELL32 5,
  ole32 1. `GetProcAddress` now NULL for missing names. ELF moved to
  `0x30000000`. The original's CRT now runs until `ADVAPI32!RegOpenKeyExA`.
  Scaffolding rules (CLAUDE.md, STATUS.md, docs/, reconstruct/, src/win32)
  added to this skill.
- 2026-11-04: Commandos reaches the intro and the main menu. Layer gained:
  16-bit DirectDraw (`w32l_display_bpp`), clipper, display modes, window
  extra bytes, per-user folders, `SetFilePointer` negative-seek error,
  DirectShow multimedia streaming (`amstream.cpp`, `cinepak.cpp`) and a real
  TOML-backed registry (`registry.cpp`, `third_party/tomlc99`). Skill notes
  above ("From imports bound to the first menu").
- 2026-11-04: mouse and keyboard window messages in the layer; confirmed by hand on the Commandos menu.
- 2026-11-04: Commandos in-game sound through OpenMiles: calls succeed (samples, music stream started), audibility not yet confirmed by ear. Layer: `w32l_stdcall_adapter`, `w32l_handle_fd`, host PCM output.
- 2026-11-05: the VC8 `cl.exe` (14.00.50727.42) compiles C and C++ on Linux through the layer (`kernel32w.cpp`, `w32l_host_environment`, `w32l_os_version`); Commandos `tools/vc8host.cpp`.
- 2026-11-05: `link.exe` 8.00.50727.42 runs via `vc8host` (mapped-view write bit fix); byte-match loop written down (Rich header, Kuna export, original compiler, screen).
- 2026-11-05: first class byte-matched with the VC8 compiler (Commandos ClassAUAgacharse, 10 functions); lessons in 'The byte-match loop'.
- 2026-11-05: mass byte-matching with generators (Commandos, 2877 functions); the lessons are in `docs/byte-matching.md`.
- 2026-11-11: byte-matching ideas moved to a catalogue with compiler tags and survival status, `docs/byte-matching.md`; first batch is ArmyMen2's VC6 history (399 -> 1,639 of 1,646), with the reversals listed first.
- 2026-11-11: Commandos' VC8 history added to `docs/byte-matching.md` as `[vc8]` (SP1 14.00.50727.762, `/O2 /Gy /GR /EHsc`), reversals first: the RTM-for-SP1 compiler, asm copies of compiler output, library code counted, "unwritable" conventions; idioms here that were reverted or superseded are now pointers to it.
- 2026-11-11: the changelog moved out of `SKILL.md` into this file; every VC8 byte-matching idiom and the register-allocation tricks moved from `SKILL.md` into `docs/byte-matching.md` and `docs/vc8-regalloc.md`, tagged `[vc8]` or `[vc8 rtm]`.
- 2026-11-11: the known pitfalls (ArmyMen2, and booting Commandos) moved from `SKILL.md` into `docs/pitfalls.md`.
- 2026-11-11: `SKILL.md` trimmed to the stage 1 method, scaffolding and the byte-match loop; pitfalls, middleware, verifying a port, the ArmyMen2 lessons and the original-compiler host are files under `docs/`, referenced from it.
- 2026-11-11: home-relative paths replaced by https GitHub origin links throughout the skill.
- 2026-11-11: `docs/byte-matching.md` compacted: a read-this-first header (rules, symptom index); the raw VC8 record folded into the themed sections with duplicates merged and names dropped; tags may combine (`[vc6, vc8]`); no dates.
- 2026-11-11: `CONTRIBUTING.md` added (pull requests against borancar/win32_layer); `SKILL.md` and the `CLAUDE.md` template call it out.
- 2026-11-14: `docs/pitfalls.md`: dialogs and resources (the layer runs a game's RT_DIALOG templates; `w32l_pe_image`, surveying templates, dumps and replay verbs for editors).
- 2026-11-21: `docs/byte-matching.md`: rounds 225-241 of the Commandos matching loop (eleven Kimi and six Sonnet rounds, then rounds 242-262: unrotated search exits, count guards, the switch in image block order, volatile on the re-read use, pointer locals against strength reduction, three integer words for a float point, named pointers to embedded records, owner accessors with by-value inlines, double intermediates for x87 rounding stores, bounds spellings, /GS cookies of short arrays, the yield figures). `docs/typing-structs.md` added: typing raw-offset accesses into members without losing a match (the commit rule, the layout guards, base sizes from the compiler, the pitfalls, field naming).
- 2026-11-24: `docs/byte-matching.md`: rounds B28-F3 (the expression-node counter that decides the x87 operand order, the double rounding as a product by 1.0 and the inline float parameter pair, frame slot and reload order, same-file callees, wrong shared declarations, loop unrolling rules, the negative results, the tool bug that inflated the surveys).
- 2026-11-24: `docs/byte-matching.md`: rounds F4-F10 and K1-K2 (rules 7-20: the element first-occurrence rule, literals against extern constants, variable identity, the frame cell allocator model with its lifetime rules, the method lessons).
- 2026-11-30: `docs/translation-units.md` added: the whole-image link with the original linker as a check (pick-any winners, the object order key, matched-but-different cures) and regrouping sources into the original translation units (home-block and sandwich rules, six gates, blocked moves, mover pitfalls). `docs/byte-matching.md`: rounds K43-K44 and Q49-Q53 (full-expression lifetimes of reader temporaries, the float-to-integer form table, the aligned-frame corrections, a dangling named reference and swapped argument slots that every static gate passed). `docs/verifying-a-port.md`: bisecting a replay suite that starts failing (per-revision binaries, `git bisect run` on one scenario, clean against incremental builds). `docs/vc8-regalloc.md`, `docs/pitfalls.md`, `SKILL.md`: pointers and four register notes.
- 2026-11-30: `docs/byte-matching.md`: rounds O1-O5 (parked ports damaged by a regroup: lost inline callee bodies, a callee that must be a real earlier definition, a dropped `throw()` setting, the one-measurement sweep; register copies that are inline members, nested inline lookups, a member assigned from a constructed temporary, member arrays of real views, separate local arrays; a view named by scanning the image for a matched member's idiom; the walls; a measuring script that deletes the object first). `docs/translation-units.md`: the parked-port sweep beside the gates, one blocked-move row, one pitfall. `docs/vc8-regalloc.md`: five register notes.
- 2026-11-30: `docs/byte-matching.md`: rounds O6-O7 merged into the O1-O5 subsection (the systematic class-naming scan: matched functions as candidates, register and stack-slot masking, 3-token shingles, IDF-weighted windowed alignment with half credit for memory-masked tokens, the same score on our object, leads by image coverage against ours; reading every hit on a port about to be rewritten; siblings of a solved function; local objects that are source structure: kept dead zeros from a struct local whose other member escapes, a union for one reused slot, one float variable reassigned, stores through a sub-object pointer, by-value points per call, a record for a width/height pair, named against temporary record and the reused zero; a count by address against a count that excludes ranges). `docs/vc8-regalloc.md`: four notes. `SKILL.md`: the excluded-range check on the status line.
- 2026-11-30: `docs/byte-matching.md`: rounds O8-O10 merged into the O1-O7 subsection, now O1-O10 (the reverse scan: windows of a parked port searched inside matched functions, with its build and thresholds, and two more candidate sets for the forward scan; repetitive `switch` cases generated from the disassembly and checked against the old port as a set of effects; a projection written into a function-static record; constructor-form against named-local returns, inner-block temporaries, field assignment order; single exit, `||` chains, a named operand in a nested test, a float-returning inline compared with a literal, the function-scope zeroed loop variable; the micro-test research on the base/index order of an indexed address, with what it established and what it did not; an original range check one wider than its table and port bugs found by matching, to be flagged to the owner; a diff cut at our last `ret` and masked jump targets hiding blocks and tail merges). The typed-pointer operand-order entry qualified. `docs/vc8-regalloc.md`: six notes.
- 2026-11-30: `docs/byte-matching.md`: rounds O11-O13 merged into the O1-O10 subsection, now O1-O13 (x87 operand order: the written order of a commutative pair is inert, association, subtree weight and the later-assigned leaf decide, the copy-and-multiply form and a local+memory `fadd` order are numbering residue; four older entries that read as written-order levers qualified in place; a by-value record argument with a by-value return as the callee's signature; a projection inline taking a constructor-built vector by value, constructor-built endpoint vectors; exit, preset, flag and per-site call forms; measures: an image cut at its first `ret`, the diff library's junk heuristic, figures from different measures; when unifying copies of a view pays). `docs/vc8-regalloc.md`: one note refined, five added.
- 2026-11-30: `docs/byte-matching.md`: rounds O14-O15 merged into the O1-O13 subsection, now O1-O15 (an `||` chain in the `if` against a named flag or a one-function helper: where the then-block is placed and which test is inverted; separate identical-bodied statements cross-jumping to another arm's tail against one `||` statement keeping its own epilogue; what did not move either, and how far they reach: two matches and one small gain over 61 sites; triage: re-count that every unmatched function has been tried, and check whether a new match is at an address a stand-in already matched). `docs/vc8-regalloc.md`: 'Cross-jump hosting' corrected from a wall to a residue with a partial lever.
