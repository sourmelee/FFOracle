# FFOracle handoff and update rules

[Documentation home](../README.md) · [Development index](README.md) · [Research workflows](../user_guide/research_workflows.md)

Snapshot: **2026-12-30**. This is the portable continuation entry point for
FFOracle, both a research toolkit and an end-user documentation archive. Update
this file's snapshot and current-state sections as work changes. The rules below
apply to every handoff update; they are not an invitation to repeat old session
transcripts or to copy machine configuration into public documentation.

## Read first

1. [Toolkit README](../../README.md) and [documentation home](../README.md).
2. The specification relevant to the task in the [format index](../formats/README.md).
3. [Project roles](../architecture/repository_relationships.md): FFOracle supplies
   recovered behavior and validation; FFSeraph is the production engine and
   FFSmith the reference/prototype engine. Do not infer either engine's current
   campaign progress from FFOracle's tests.
4. [Testing guide](testing_strategy.md), [conformance vectors](conformance_vectors.md)
   and the current [research evidence](../reverse_engineering/README.md).
5. Inspect `git status` and recent history before editing. A handoff snapshot is
   context, not a substitute for checking the current working tree.

## Include in every update

| Include | Required detail |
| --- | --- |
| Snapshot and scope | Absolute date, affected project, current objective and what was actually inspected. Clearly separate completed, in-progress, blocked and proposed work. |
| Accepted decisions | Preserve decisions already made; record newly resolved choices and still-open questions. Do not ask again for unchanged preferences. |
| Implementation summary | Concrete behavior changes, relevant repository-relative files and links to current guides/specifications. Distinguish a new capability from a refactor. |
| Evidence and confidence | Platform, source/chapter/record/palette identities, source hashes where relevant, native-function or vector citations, corpus limits and confidence. |
| Validation | Exact useful commands, pass/fail/skip totals, missing inputs and runtime/visual coverage. Separate construction smoke checks from functional and full-campaign validation. |
| End-user documentation | Update setup, dependencies, input/configuration instructions, feature controls and troubleshooting when affected. Maintain the README, topic indexes and return navigation. |
| Research archive | Link the current specification and dated evidence; preserve meaningful negative results, limitations and third-party attribution. Keep detailed internals in the reference pages. |
| Performance and QoL | Record measured conditions, cache bounds, cancellation behavior and remaining slow paths. Retain source provenance; image similarity or equal IDs do not prove identity. |
| Outputs and Git hygiene | Distinguish authored recipes/annotations, synthetic fixtures and reviewed reports from caches, game assets, local projects and safety copies. Check staged content and ignore rules. |
| Continuation | A short prioritized next step with required inputs and a completion criterion. Name genuine blockers without inventing environment or approval restrictions. |
| Repository/release state | Observed branch/base or committed checkpoint when useful; unresolved changes and applicable release rules. Do not guess a future commit hash or claim a push occurred without checking. |

## Omit from every public update

- Personal names/usernames used as instructions, profile details, private
  conversation history, home directories, drive-specific workspace paths,
  interpreter paths and other machine-specific defaults. Use relative paths,
  environment variables and clearly marked placeholders. Keep necessary machine
  notes in ignored `local/` or `HANDOFF.local.md` instead.
- Original APK/OBB/SP/JAR files, extracted commercial assets, original saves,
  bundled projects, full decompilation dumps, raw source-embedding logs and
  generated deployment folders. Keep only evidence appropriate for the repository.
- Caches, routine timing reruns, build products, rotating `.bak` / `.corrupt`
  copies, temporary files and unreviewed reports. Reviewed dated measurement
  summaries may be committed after checking their contents.
- Duplicated specifications, obsolete task prompts and historical numbers
  presented as current capabilities. Link dated evidence rather than silently
  overwriting its original corpus or carrying resolved gaps forward.
- Claims of complete test, animation, reconstruction or campaign coverage based
  on a narrower check. A decoder round-trip does not establish runtime readiness;
  skipped tests and unavailable chapters remain explicit limitations.
- Repeated confirmation requests for accepted routine choices, or new approval
  rules inferred from an old session's restrictions. Follow the current user
  instruction and applicable repository rules.

Do **not** remove legitimate research/tool credits or alter pinned conformance
fixtures to satisfy a text cleanup. Personal configuration and third-party
attribution are different kinds of information.

## Current scope and accepted decisions

- The workbench is being reshaped toward 1.0.0. Follow the [reshape plan](reshape_plan.md)
  and [view audit](view_audit_2026-12-22.md): six views are approved for removal once their
  unique features have moved. This replaces the earlier rule to keep every tab.
- Images in the repository show only the interface, never game graphics or logos.
- `sourmelee/FFOracle` is the canonical repository from 2026-12-22. Do not commit to
  `ffl-ffd-analysis`; it is archived once the sibling projects point here.
- Balance source information, names/IDs/palettes, animation detail, inspection,
  editing, comparison, search and exports.
- Use bounded memory and disk caches; provide user controls to clear derived
  data without touching sources or reviewed sidecars.
- Keep the README and documentation approachable for an end user researching
  the games. Technical depth remains accessible through linked references.
- Keep public handoffs portable. Machine-specific notes remain private/local.
- The graphics performance, documentation and Git cleanup landed together in
  `6b9984b`. Commit each completed, verified development batch with a message
  describing the behavior change. Follow any narrower commit instructions for
  the current task.
- Keep tileset recipes, implementation, tests and documented audit findings in
  Git. Regenerate detailed reports under `local/`.
- Stop tracking the three generated safety copies listed in the
  [Git hygiene assessment](git_hygiene.md), while preserving them locally and in
  existing Git history. Canonical annotation JSONs remain tracked.

## Implementation and evidence snapshot

### Repository move and view audit (2026-12-22, unreleased)

Full history moved to `sourmelee/FFOracle`. All 41 views were driven with Mobile and Android data.
Fixed: five views that stayed blank after a project load, two views whose worker threads
stopped the interpreter (seen on Linux with Tk 9.0; Windows not tested), and the Android
bestiary export. Validation on Linux without the Android library: 1,562 tests, 141 skipped,
1 failure and 3 errors, all in the unchanged baseline too: `test_battle.py::TestInitBtl::test_vectors`
needs the Android library, two `test_mobile.py` tests need `raw_obb` or a scratchpad path, and
`test_event_layouts.py` needs `pytest`.

Later the same day (milestone R1): Data Browser, Script Tools and the Mobile sandbox panel list the
loaded chapters; the analysis views read the loaded OBB; Map Annotations was removed;
`python tools/view_check.py --sp-dir … --obb …` opens every view with local files and reports failures
and blanks. FFSeraph, FFTrainman, FFArchitect and FFSentinel now look for `../FFOracle`.

Milestone R2, the new window: `ffd/gui_core/registry.py` describes 20 views (6 Advanced) holding the 40
former tabs, `editions.py` the editions, `ffd/theme.py` the light and dark themes, and `fforacle.py`
starts it. Widgets must come from `ffd.gui_stub`, not `tkinter`, or they miss the theme. Validation on
Linux with Tk 9.0: 1,579 tests, 138 skipped, 1 failure (the Android library again); `view_check.py` 40 of
40 with Android data. Every page was viewed in both themes. Windows is not tested. Tk objects must be
freed on the main thread: tests that build an app call `gc.collect()` after destroying it.

**Final Fantasy V, Android** (owner decision 2026-12-22, before R3): read
[other games](../architecture/other_games.md) first. Validation on Linux with Tk 9.0 and the retail
archive: 1,598 tests, 138 skipped, 1 failure (the Android library again); `view_check.py` 53 of 53 pages
with both games loaded; all 582 maps draw and all scripts list. Set `FF5_ANDROID_OBB` to run
`tests/test_ff5_android.py` on the real file. Map drawing follows `SetMapChipsPrimitive`; it was compared
with the decompile, not with a running game. Next for FF5: animation (same layout as FFD's), effects, then
saves once a real save file is available.

**Final Fantasy V on SNES, Advance and PlayStation** (0.45.0, 2026-12-22): `ffd/titles/ff5rom/` holds one
implementation for the three. Set `FF5_SNES_ROM`, `FF5_GBA_ROM` and `FF5_PSX_CHD` to run the retail part of
`tests/test_ff5_roms.py` (under two minutes); `tools/view_check.py --title FILE` opens the pages, 13 of 13 fine
for each edition. Readers and schema come from FFSentinel and are changed there first. Open: saves (real files
needed), an interpreter for scripts, animated tiles.
Validation on Linux with Tk 9.0 and no Android library: 1,623 tests, 156 skipped, 1 failure and 3 errors, the
same four as before this change (they need the Android library, a scratchpad path or `pytest`). The retail
tests of the three editions pass. Windows is not tested.

**Final Fantasy VI on SNES** (0.46.0, 2026-12-23): `ffd/titles/ff6rom/` for the Japanese and the American
cartridge. What cartridge and disc editions share moved out of `ff5rom/` to `ffd/titles/rom_pages.py`, `rom_common.py`
and `rom_export.py`. Set `FF6_SNES_ROM` and `FF6_SNES_USA_ROM` to run the retail part of `tests/test_ff6_roms.py`
(half a minute); `view_check.py --title FILE` opens 13 of 13 pages for both. Validation on Linux
with Tk 9.0 and no Android library: 1,646 tests, 144 skipped, and the same 1 failure and 3 errors as before.

**Final Fantasy VI on PlayStation** (0.47.0, 2026-12-23): `DiscGame` in `ffd/titles/ff6rom/data.py`. FFSentinel's `ff6_psx.py` rebuilds
the cartridge from the disc, so every other file is shared; only texts, songs and samples differ. Set `FF6_PSX_CHD` for the
retail tests. A song or sample whose `ext` is `.wav` is a recording; Final Fantasy V on PlayStation uses that too.
Validation on Linux with Tk 9.0 and no Android library: every sprite, monster, background and attack picture equals the Japanese cartridge's, and
408 of 412 maps do (the other four are explained in FFSentinel's `ff6-psx.md`); `view_check.py --title` finds every page fine; 1,653 tests,
144 skipped, and the same 1 failure and 3 errors as before. Not tested on Windows.

**Final Fantasy VI on Game Boy Advance** (0.48.0, 2026-12-23): `AdvanceGame` in
`ffd/titles/ff6rom/data.py`. FFSentinel's `ff6_gba.py` gives the SNES readers the new addresses (`data/ff6_gba.json`), more rows and
turned tiles, so the pages are shared; numbers that depend on the edition come from the reader (`MAPS`, `PICTURES`, `ATTACKS`, `DIALOGUES`,
`table()`). Set `FF6_GBA_ROM` for the retail tests. Validation on Linux with Tk 9.0 and no Android library: 13 of 13 views fine, 1,661 tests,
144 skipped, and the same 1 failure and 3 errors as before. Not tested on Windows.
The Data Browser of the SNES and PlayStation editions lost 32 rows of Commands and 8 of Characters with a script that belong to other data.

**Final Fantasy VI on Android** (0.49.0, 2026-12-23): `ffd/titles/ff6rom/android.py`. The first edition with two files: `titles.open_image` knows both, the card in
`sources.py` has two fields, and `game_of` waits for both. A `Game` record can now name languages and the line above the songs for an edition; `registry.WITH_INTERFACE`
adds the Interface page. Set `FF6_ANDROID_OBB` and `FF6_ANDROID_LIB` for the retail tests. Validation on Linux with Tk 9.0 and no Android library: 14 of 14 views fine, 1,671 tests,
144 skipped, and the same 1 failure and 3 errors as before. Not tested on Windows.

**Final Fantasy Dimensions / Legends to the newer standard** (0.49.0, 2026-12-23): the files of both versions were analysed again in FFSentinel
(`docs/games/ffd.md`), then every page got names. `services/names.py` is the one place that gives a map, song, sound, tile sheet, background, sprite,
effect or formation its name ([names](../formats/names.md)); `titles/dimensions/` holds the tables (read by FFSentinel's schemas), the scripts in words,
the texts and the named export of both versions; `mobile/recovered.py` rebuilds the lost chapter. The older readers (`services.tables`, `services.scripts`,
`boot/`) stay as they are: the oracles and the engine baker use them. `maps/render.py` draws a map without a window. Set `FFD_RAW_OBB` (a folder of raw
archive files) for the retail tests in `tests/test_dimensions.py`. Validation on Linux with Tk 9.0: 1,691 tests, 79 skipped, 1 error (needs `pytest`);
41 of 41 views fine with the archive and six chapters; every one of 44,167 i-mode and 166,863 Android script lines reads in words. Windows is not tested.
Left open: names of a few script operands (character flags, palette change, screen filter, map flags) and of the records of `field_anm.dat`.

**Compare for every game** (0.49.0, 2026-12-23): `ffd/comparison/{editions,matching,page}.py`, `tools/compare_editions.py`, guide in `docs/user_guide/compare.md`.
The page is shared by all editions (`registry._for_all`), follows the edition at the top through `set_edition`, and compares tables, texts and scripts in a thread as
soon as it opens. Its first runs found four reader errors ([contradictions](../reverse_engineering/contradictions.md) 77 to 80). Retail tests in `tests/test_compare_editions.py`
use `FF5_SNES_ROM` with `FF5_GBA_ROM`, and `FF6_SNES_ROM` with `FF6_SNES_USA_ROM`. What the editions changed is
written down in FFSentinel's game pages.
Checked: full suite with retail files 1,711 tests, 38 skipped, no failure but the module that needs `pytest`; `view_check.py` 42 of 42 (Dimensions / Legends) and 69 of 69 (Final Fantasy V and VI)
views; `docs_audit.py` one known missing target. Not run on Windows.

**Whole poses, names for pictures, one Data Browser** (0.49.0, 2026-12-23, after the owner's screenshots): the figures of FF5 and FF6 are put together with the games' own pose
tables (`Figures` in FFSentinel's `ff5_snes_media.py`, `POSES_OF` in `ff6_snes_media.py`; [contradictions](../reverse_engineering/contradictions.md) 81 to 83). Names that no table has stand in FFSentinel's
`data/picture_names.json` (given by sight and by the maps that use a picture, MEDIUM), those of dropped i-mode records in `data/ffd_names.json` under `imode_records`.
`browser/tab.py` is the page of every game; an edition gives it tables, and `record_picture` the picture of a record (`browser/pictures.py`). Tests: `tests/test_records_and_figures.py`.
The Gallery opens a picture as large as it fits (`ImagePanel(auto=True)`) and the list shows the first figure of a sheet (`first_figure`, `Picture.cell`).
Validation: full suite 1,722 tests, 38 skipped, one module not run (`pytest` missing); every page of all editions opened with `tools/view_check.py`.
Open: the arrangement of Hiryuu (FF5 sprites 0x67, 0x68) and of the vehicles (FF6 sprite 164); names of the effect pictures of FF5 Android that only scenes use, and of FF5 Advance actions from 256 on.

**Final Fantasy IV on SNES** (0.50.0, 2026-12-23): `ffd/titles/ff4rom/`, one edition for the Japanese cartridge, Easy Type and both American versions.
Readers and schema come from FFSentinel (`ff4_rom.py`, `ff4_snes_media.py`, `ff4_snes.json`). The worlds are maps 1000 to 1002 inside. `RomGame.regions` finds the town or cave of a room
through the doors; `song_uses` lists what plays a song. `browser/tab.py` now writes lists with the names of their entries in every game. Set `FF4_SNES_ROM`, `FF4_SNES_EASY_ROM` and
`FF4_SNES_USA_ROM` for the retail part of `tests/test_ff4_roms.py`. Validation on Linux with Tk 9.0: 1,748 tests, 38 skipped, one module not run (`pytest` missing);
`view_check.py --title` finds every page fine for three cartridges (Compare waits for a second file). Not run on Windows.
Tests that open a window now collect Tk objects as their last clean-up: freed later, on a worker thread of another test, they aborted Python.
Open: saves, battle, sound effects of the driver.

**Final Fantasy IV: The Complete Collection for PSP** (0.53.0, 2026-12-24): one disc (`ff4-psp` in `FFData.titles`), two editions. `ffd/titles/ff4phone/psp.py` holds the opened `Disc`
(archive, texts, scenes, drawing, English names) and gives The After Years to `PhoneGame` as 13 dumps (`ff4ay-psp`); `dumps_of("ff4ay-phone")` adds the tales that no phone dump has as `borrowed`.
`ffd/titles/ff4psp/` is Final Fantasy IV with the Interlude (`ff4-psp`, no `tables` or `compare` capability: those tables lie in the locked program). Retail tests: `FF4_PSP_DISC` (a `.chd`, or a
folder with `PAC0.BIN` and `PAC1.BIN`) in `tests/test_ff4_psp.py` and `PspTests` of `tests/test_ff4_phone.py`. Open: worlds of both entries, effects, Bands, playing ATRAC3plus, 112 maps of The
After Years without a picture.

**0.54.0, 2026-12-24: Final Fantasy III (Famicom), Final Fantasy IV (WonderSwan Color), patches for cartridges.** `ffd/titles/ff3nes/` and `ffd/titles/ff4wsc/` follow `ff4gba/`
(data, tables, scripts, pictures, export, views; families `ff3nes` and `ff4wsc` in `registry.ROMS`; neither has the `compare` capability). `ffd/titles/patches.py` applies IPS, BPS and UPS
to a copy; `titles.patched` and `FFData.set_patch` / `clear_patch` put the patched copy in `titles[key]` with `base` and `patch`; `sources._cartridge` gives each cartridge card its
Patch field; projects store `patches`. Final Fantasy III reads a known translation as English beside the Japanese (`Ff3Game.pair`). Details: `docs/architecture/other_games.md`.
Retail tests: `FF3_NES_ROM`, `FF3_NES_PATCH` (`tests/test_ff3_nes.py`), `FF4_WSC_ROM` (`tests/test_ff4_wsc.py`); `tests/test_patches.py` needs no file.
Validation on Linux with Tk 9.0: 1,862 tests, 49 skipped, one module not run (`pytest` missing); not run on Windows.
`view_check.py --title` finds every page fine for both cartridges. A patched copy was read for all eight cartridge editions with a one-byte IPS; no real BPS or UPS hack was at hand.
Open: a `Side` for the WonderSwan Color in Compare, bit names for its tables, what `ff3-nes.md` leaves open, Final Fantasy II and I next.

**0.54.1, 2026-12-24:** the copy of Final Fantasy III's rules corrected in four places that a run of the cartridge's own routines showed (see the changelog), and
`mos6502.py`, the bench that does such runs, added to the copied files. Nothing on screen changes; `tests.test_ff3_nes` as before.

**0.55.0, 2026-12-24: Final Fantasy II (Famicom).** `ffd/titles/ff2nes/` follows `ff3nes/` (family `ff2nes`, no `compare`). New in the frame: `sources._cartridge` takes further fields, used for
the American prototype (`ff2-names`). Eight FFSentinel tools and `ff2_nes.json` are among the copied files; `ff2_nes_rules.py`, `ff2_nes_menu.py` and `ff2_nes_save.py` are carried for later use and
no page shows them yet. Retail tests: `FF2_NES_ROM`, `FF2_NES_USA_ROM` (`tests/test_ff2_nes.py`). Open: what `ff2-nes.md` leaves open, a page for saves, Final Fantasy I next.
Validation on Linux with Tk 9.0: 1,878 tests, 49 skipped, one module not run (`pytest` missing); `view_check.py --title` finds 13 of 13 pages fine; a one-byte IPS and a saved project with
cartridge, patch and American version read back. Not run on Windows.

**0.61.0, 2026-12-25: Final Fantasy (PSP, 3DS, old Android version).** `ffd/titles/ff1psp/` builds on `ff1gba/`. Accepted decisions: three entries, each with its own file; a file that lacks something borrows it from
another, always marked (`source`, "(borrowed)"), and shows what it has when nothing is there to borrow from. The PSP's program is encrypted and is left so. `sources` has two new kinds of file: a decrypted 3DS image and an
`.apk` (`_n3ds`, `_android`), with lenders as optional fields. FFSentinel's readers came along: `ctr`, `ctr_sound`, `dex`, `ff1_psp`, `ff1_psp_media`; `textures.py` replaces the slow texture reader with one in numpy and is tested against it.
Compare has `PspLineSide`: numbers by way of *Dawn of Souls*. The errors of 0.60.0 in *Dawn of Souls* that this work showed are listed in the changelog. Retail tests: `FF1_PSP_DISC`, `FF1_3DS_IMAGE`, `FF1_ANDROID_APP`, with `DAWN_ROM` for
Compare (`tests/test_ff1_psp_line.py`). Open: what FFSentinel's page leaves open (fifty commands of the added dungeons, the 3DS's models), shields and spells in battle, songs of the disc (ATRAC3), a page for saves. Next: Final Fantasy II for PSP and Android.
Validation of 0.61.0 on Linux with Tk 9.0: 2,041 tests, 49 skipped, one module not run (`pytest` missing); `view_check.py --title` finds 36 of 36 pages fine with the three files; the disc and the app alone were opened too. Exports are part of the retail tests (tables, texts, scripts). Not run on Windows.

**Part of 0.64.0, 2026-12-26** (owner: every character and monster of Record Keeper in the style and layout of Dimensions, without replacing anybody, in folders by game and then by character): `ffd/titles/ffrk/sheets.py`, page **Ports → Everything by game**, `tools/ffrk_sheets.py`.
Details in [ports.md](ports.md#everything-by-game-ffdtitlesffrksheetspy). FFSentinel's name list got a part `games`. Corrected on the way: bosses 70xxx are Record Keeper's own (they were labelled *Kingdom Hearts*), 27xxx is *VII*, 51xxx *Tactics*.
Validation on Linux with the owner's files: 2,498 pictures in 3 to 5 minutes, 1,674 of 655 characters (311 heroes and outfits, 397 people of the theatre) and 824 of 668 monsters; all monsters looked at on contact sheets; every dot is 2 x 2; `tests/test_ffrk.py` and the tests of window, sources, titles and ports pass.
Open: 219 ordinary enemies and about 220 bosses have no names; the pictures of the user's cartridges could name those of the 2D games. Not run on Windows.

**Part of 0.64.0, 2026-12-25** (owner: "Yes, of course"): **Final Fantasy Record Keeper (Android)**, `ffd/titles/ffrk/`. Accepted decisions: an edition of its own; the names of figures may lie in the repository, nothing else of the game; a player for everything that moves,
a battle calculator, and heroes converted for Final Fantasy Dimensions; no release for it alone, the next one takes it along. FFSentinel's readers came along: `js_lite`, `ffrk_cache`, `ffrk_program`, `ffrk_tables`, `ffrk_db`, `ffrk_rules`, `ffrk_media`, copied with
`ffsentinel_sync.py --only ffrk js_lite` because another session had readers of its own half done (`later` in `SOURCE.json`; the next full copy clears it). Shared files were changed by a few lines only: `sources.py`, `editions.py`, `registry.py`, `titles/__init__.py`,
`ports/convert.py`. Tests: `tests/test_ffrk.py`, with the owner's files `FFRK_DATA` and `FFRK_APP`.
Validation on Linux: 2,176 tests, 419 skipped, 1 failure and 2 errors that the commit before has too, because the Dimensions files are not beside that clone; `view_check.py --title` with both files fills every page the edition offers;
the unpacked folder of 197,000 files opens as well (Python 3.10, without windows).
Open: Compare has nothing to put beside it; sounds of a show are named, not played; poses for a port are chosen by a fixed list (`port.BATTLE`, `port.FIELD`), not by hand; not run on Windows.

**Part of 0.64.0, 2026-12-25** (owner: "Sure thing!"): the **Saves** page (`saved-games`, Project) for *Final Fantasy* and *Final Fantasy II* on i-mode phones and *Final Fantasy* for MSX2. `ffd/titles/saved_games.py` holds the common form
(`SavedGame`, `Part`), `saves.py` of each game fills it, `SavesTab` in `rom_pages.py` shows it; a game joins by having `saves` in its package, the capability `saved-games` in `editions.py` and its family in `WITH_SAVES` (`registry.py`).
Accepted decisions: read only, one card a saved game, flags beside the events that use them; players' names stay in the owner's files. The MSX2 keeps saves on a second disk, so Sources has a field "User disk". Tests: `tests/test_saved_games.py`
(synthetic, and with the owner's files `FF1_IMODE`, `FF2_IMODE`, `FF1_MSX_USER`). Open: the other games, once there are saves of them.
Then the first of the **spell animations** (order of the owner: Final Fantasy V Android, VI and V on SNES with PlayStation and Advance, IV): the Effect Player opens Final Fantasy V (Android). `ffd/titles/ff5/effects.py` gives the page the files and
the names; `EffectPlayerTab` asks for both through `_assets`, `_names`, `_bank_name`, so another game with such a file needs only these. `EffectSession` draws nested effects and colourings (`keyframe.DrawCtrl(full=True)`; without it `draw_ops` is what
the oracle checks, to the byte). Tests: `tests/test_effect_player.py` (`TestNestedEffects`), `tests/test_ff5_android.py` with `FF5_ANDROID_OBB`. Open: the figures of caster and target are frames, sounds of event layers are not played; records of
bank 4 from 360 on that nothing names look like the summon before them seen from the other side.

Then **Final Fantasy IV, V and VI on SNES**, with the PlayStation editions and V and VI on Advance borrowing: the Effect Player runs the battle program of the loaded cartridge ([how](../architecture/other_games.md#spells-played-by-the-cartridge)).
Accepted decision (owner's order, agent's way): run the program instead of copying some 200 routines by hand. `Shows` and `Reel` in `ffd/effects/shows.py`, the picture chip in `snes_screen.py`, the page in `show_tab.py`; a stage for another SNES game
goes into `STAGES`. Tests: `tests/test_battle_shows.py` (made-up picture memory and bench; with `FF4_SNES_ROM`, `FF5_SNES_ROM`, `FF6_SNES_ROM`, `FF6_GBA_ROM` real shows). The chip was compared with a slower first version on 2,400 frames of the three
games: equal to the last dot. Open: sound effects are listed, not played; damage figures are not shown; two attacks of V have no end by themselves and stop after 1,200 frames; the programs of the PlayStation and the Advance are not run.

**Unreleased, 2026-12-29: the Pixel Remasters, second merge** (owner: match them to the older versions of each game; add to FFOracle at every milestone). From FFSentinel at 7e8c33a: `pr_sound`, `pr_save`, `pr_textures`, `pr_concord` with
their data, and the page `docs/games/pr-rules.md` (the first document that is copied: the page Rules of Battle shows its sections). In `ffd/titles/pixel/`: `older.py` (numbers of the first versions, a column `first_version` that is
ours, not the game's), `sound.py`, `saves.py`, `fast.py` (Pillow unpacks DXT and BC7 in place of `pr_textures.rgba`; a test holds both against each other), `rules.py` and `rules_tab.py`; effects and interface in `pictures.py`. New
titles `ff1-pr-save` to `ff6-pr-save`: a file does not say which game it is, so `open_saved` marks a title `sure` only when a folder above it names the game, and `sources._place` asks for the field otherwise. New capabilities of these
editions: `audio`, `battle`, `saved-games`. Checked on Linux (Python 3.12, Tk 8.6 under a virtual screen) with the Steam files of all six games, not all bundles of them: `tests.test_pixel_remasters` 37 of 37 (`FFPR_STEAM`, `FFPR_ANDROID`),
`tests.test_pixel_rules`; the whole suite but for what needs files that were not there. Not run: Windows; no player's save was at hand, only ones made by the tests. The Battle Calculator (`battle.py`,
`calculator.py`, on the page of `ff3nds`) followed from FFSentinel 20f630c: it takes the tables of the loaded game and `pr_calc.py`. Next for this entry: how effects move (done, see below).

**After 0.69.0, 2026-12-29: the rules of battle of the Pixel Remasters, FINAL FANTASY VI** (FFSentinel `3432d12`): fifteen rules in two files (`pr_rules_ff6.py`, `pr_rules_ff6_words.py`, both now in the
list of `tools/ffsentinel_sync.py`), with their kept cases; the routines that work out an answer are done in all six games. Then (FFSentinel `8234433`) what a word does besides its answer in the older games (`pr_rules_words.py`): fifty-six rules in all. Then (FFSentinel `2386f48`) the numbers that go into a rule (`pr_rules_numbers.py`) and who acts when (`pr_rules_turns.py`): ninety-three rules. Then (FFSentinel `594f845`) how a member grows (`pr_rules_growth.py`): ninety-nine rules. The bench now walks through dictionaries, puts numbers into arrays by
the runtime's helpers and gives the row of a condition another number than its kind; all rules of the first five games were run again and hold. Validation: `tests/test_pixel_rules.py` with the six games.
Then (FFSentinel `0fead29`) what an act asks and what is made of the answer (`pr_rules_between.py`): 105 rules in all, step 4 is done. Next: sound, saves and packed pictures of the Pixel Remasters, then the second merge (a page for
the rules, the sounds in Music). Then (FFSentinel `93dc1ec`) what a fight brings (`pr_rules_spoils.py`) and what is learned after it (`pr_rules_learning.py`): 121 rules; and `data/pr_special.json`, the words for the lists that the
programs keep outside their tables, shown as the table `special_cases` of the Data Browser. Then (FFSentinel `b913acc`) the **Effect Player** of the Pixel Remasters: `ffd/titles/pixel/effects.py` (`Painter`, the numpy twin of the
player's own `Canvas`; `PixelShows`, `PixelReel`) and `effects_tab.py` on the shared page `effects/show_tab.py`; new capability `effects` of these editions. Checked on Linux (Python 3.12, Tk 8.6 under a virtual screen) with the Steam files of all six games:
`tests.test_pixel_effects` 7 of 7 (`FFPR_STEAM`), looked at as a picture of the window. Not run: Windows. An effect with many solids is painted slower than it plays (some 10 pictures a second); the second time round it runs at its pace. Then (FFSentinel `3a32d70`) the **maps that move**: `ffd/titles/pixel/moving.py` (`LivingFloor`, the numpy twin of `pr_moving.Moving.picture`; `View`, a picture painted only where `ImagePanel` looks,
through the new question `seen(box, step)`), `PixelGame.living`, `map_moves`, `map_motion`; `draw_objects` lays its boxes over a `View` once. `tests.test_pixel_moving` 6 of 6 (`FFPR_STEAM`): both painters alike on made-up floors and on five of the games. All 2,462 floors were painted once without an error.
Then the **Pixel Remasters as game modules**: `pr_module.py` in the Tool Runner (group *Versions and modules*); with `FFPR_STEAM`, `tests.test_pixel_remasters` builds and judges two of the six.

**Unreleased, 2026-12-29: Final Fantasy IV (Nintendo DS)** (owner, 2026-12-28: "Keep going all the way ... add to FFOracle when possible"; the title after Final Fantasy III for PSP). New: `ffd/titles/ff4nds/`, edition
`ff4-nds`, family `ff4nds`, the title `ff4-nds-save` with an optional field on the card, `_saved_nds` in `ffd/titles/__init__.py` (whose save a chip of 64 KB is). Copied from FFSentinel at 5699de8: six `ff4_nds` files, and
`ff3_nds_maps.py`, `ff3_nds_effects.py`, `nds_2d.py`, `nds_textures.py`, which read both cartridges now. Checked on Linux (Python 3.12, Tk 8.6 under a virtual screen) with the cartridge: `tests.test_ff4_nds` 15 of 15 (set
`FF4_NDS_CARTRIDGE`), the entries of Final Fantasy III as before; the Maps page looked at as a picture of the window. Not run: Windows; no real save was at hand. Then the **Battle Calculator** and what every monster
does (`battle.py`, `calculator.py`; the page of `ff3nds` lets another game change its fields now), from FFSentinel at e69f4dc: `ff4_nds_rules.py` and `ff4_nds_minds.py` are copied too. The table once shown as
"what each can use" was read wrongly: its rows are plans, not monsters. Checked the same way: `tests.test_ff4_nds` 17 of 17, `tests.test_ff3_nds` 22 of 22, both pages looked at. Then **Compare** with the older
game: `Ff4RemakeSide`, `Ff4In3dNumbers` and `Side.beside` in `ffd/comparison/editions.py`, from FFSentinel at dc901b9 (`ff4_editions.py`, `ff4_editions.json`; `ff4_rom.py` reads the spells known from the start, which the
pages of the SNES and PlayStation versions show now). Checked the same way with three cartridges (Japan, Easy Type, USA rev 1), the disc and the Advance version: `tests.test_ff4_nds` 20 of 20, `tests.test_ff4_roms` 34 of 34,
`tests.test_ff4_gba` 13 of 13, those of Final Fantasy III and of Compare; the page looked at. Then **the scenes inside battles** in Script Tools
(`SCENES` in `scripts.py`, `Ff4NdsGame.scenes`), from FFSentinel at e177aa6 (`ff4_nds_scenes.py`, `ff4_nds_scenes.json`): `tests.test_ff4_nds` 21 of 21. Then things, commands and time
(`_thing`, `commands`, `time` in `battle.py`; 32 more tables), from FFSentinel at 80f92a7 (`ff4_nds_deeds.py`): `tests.test_ff4_nds` 21 of 21. Next for this entry: the models, which the owner wants last.

**Part of 0.70.0, 2026-12-29: Final Fantasy IX for PlayStation** (owner: start it now, before what is left of Final Fantasy VIII). New: `ffd/titles/ff9psx/`, edition `ff9-psx`, four fields for its discs. `Ff9Game` opens one path or
several with FFSentinel's `ff9_psx.Game`; `scene(number, state)` keeps the last fields that were run, `objects` and `map_image` take from it. Fifteen readers, two schemas and `ff9_fields.json` (numbers only: which list of texts, which songs and
which battles a field has, gathered from the four discs so that no page has to) are copied from FFSentinel at c28d9ef. Checked on Linux (Python 3.12, Tk 8.6 under a virtual screen): `tests/test_ff9_psx.py`, 18 of 18 with the four discs (set `FF9_PSX_DISC`);
no link of any table leads nowhere; every page opened in the real window with four discs and looked at. Not run: Windows; no real save was at hand. Next for this entry: a table to play cards on, if the owner wants one; the shows of battle when
their turn comes. It reached `main` a few minutes before another session released 0.70.0 and is part of it.
Unreleased since: the **Card Table** (`ffd/titles/card_table.py`; a game joins by a `CardGame` in its package, `places` for regions with rules of their own, the capability `cards` in `editions.py` and its family in the view `cards` of `registry.py`; `tests/test_card_table.py`, 8 tests, plays whole games
of both); *items* and *characters* in place of *things* and *members* in VII, VIII and IX (owner's one naming style; table keys changed with it, see the changelog); a chocobo's finds on the world (`Ff9Game.buried`, from FFSentinel's `ff9_chocobo.py`) as marks and as the table `buried`; `tests/test_ff9_psx.py` 18 of 18.

**Unreleased, 2026-12-29: the Effect Player of Final Fantasy VII, VIII and IX** (owner: spell animations and battle cameras of VII, VIII and IX once all three are in). The disc's battle program runs on a bench of the PlayStation in a process of
its own ([how](../architecture/other_games.md#battles-played-by-a-disc)); new `ffd/effects/stage_page.py`, `ffd/titles/ff7psx/shows_tab.py`, five readers from FFSentinel; `ShowPage` got attributes for what differs. Checked on Linux:
`tests/test_stage_page.py` 7 of 7 (three run a disc), looked at in the window: a limit, magic, a summon, an opponent's attack. Final Fantasy VIII the same day (`ffd/titles/ff8psx/shows_tab.py`): magic, a Guardian Force and an opponent's turn looked at. Final Fantasy IX followed
(`ffd/titles/ff9psx/shows_tab.py`, `ff9_stage.py`): Fire, Shiva, a blow and a monster's knife looked at; battles whose ground is on a disc that is not loaded are not offered. VII got the limits with reels, slots, dice and
shapes, and single commands. Not run: Windows. VIII's limits stand in a group of their own since the same day (`ff8_stage.LIMITS`, the outcome chosen in the list); the particles of VIII fly on the Maps page since the same day (`ffd/titles/moving_map.py`, `Ff8Game.map_motion`, `tests/test_moving_map.py`). Slow part: a picture takes 0.2 to 0.4 seconds; painting in a second process beside the running program would nearly halve that.

**Unreleased, 2026-12-29: the three discs of Final Fantasy VII** (owner: "add the extra disks to FFVII too"). `ff7-psx`, `ff7-psx:2` and `ff7-psx:3` each have a field; `Ff7Game` reads one disc and knows which are loaded, `game_of` takes the
last image. The discs differ in their films, `tunnel_6` (broken on disc 1) and `SNOVA/` (disc 3): Super Nova stands behind the lists of `ff7_shows.Shows` (`files`, `more`, `missing`) and was run to its end on the bench. `StagedShows.lacks(query)`
says what a loaded disc has not got before the bench is asked. Validated with the three retail discs on Linux without a window (`ThreeDiscsTests`, two of `RetailTests`), the pages with made-up data; not tried on Windows. Open: the films.

**Unreleased, 2026-12-29: Final Fantasy IX as a game module** (owner: "in the same spirit as the FFVII and FFVIII module"). `tools/ff9_module.py`, in the Tool Runner beside the two others, builds through `tools/ff7_module.py` with FFSentinel's `ff9_module_tables.py` and recipe: eleven places of the
Evil Forest, the Ice Cavern and Dali's underground (the chapter chosen 2026-12-30; five places on the first day), joined by the ways the game's own fields have, twelve figures, 30 tables, two looks and five sounds. Shops and synthesis since 2026-12-30: the recipe names the 38 shops (`shop_names`). A recipe's figure may now come from the dump's theatre alone. Check: `tests/test_ffrk.py` (a made-up module; the whole one with `FFRK_DATA` and `FF9_PSX_DISC`, run through the test 2026-12-30
on Linux). Not in it: battles, Trance. With it two faults of FFSentinel's schema of IX were put right: the names of an item's element fields, and the help lines of the actions.

**Unreleased, 2026-12-29: Final Fantasy VIII as a game module** (owner: "in the same spirit as the FFVII module"). `tools/ff8_module.py`, in the Tool Runner beside VII's, builds through `tools/ff7_module.py` with FFSentinel's `ff8_module_tables.py` and recipe: four places of Dollet, joined
by the ways the game's own fields have (tables `maps` and `exits`), eleven figures, 39 tables, look and sounds. From FFSentinel `a95e662` also what the menus make and trade: refining, cards, shops, the junk shop, magazines (`ff8_trade.py`, copied unchanged). Check: `tests/test_ffrk.py` (a made-up module; the whole one with `FFRK_DATA` and `FF8_PSX_DISC`). Not in it: monsters, battles, the card game, texts.

**0.72.0: faster battle shows, names, HP and numbers, and sounds** (owner: "Do what works best for now", "Yes"). FFSentinel `1e3344b` (`docs/platforms/psx-bench.md` says how the bench works and what was
compared: 27 shows, every picture the same as before in memory, registers and picture memory). `stage_page.py`: `--shelf` (`shelf()`), the tick box (`_extras` in `show_tab.py`, `StagedShows.WINDOWS`). Then the sounds ("add their sounds"): `psx_voice.py`, `spu.py` with the echo, `ffd/services/sound_out.py`, the tick
*Sound* and *Save sound...*. Tests: `test_stage_page` (the kept battle goes on the same, sounds too; with a disc), `test_sound_out`. **Not run on Windows, and nobody has listened yet**: play a show of each game there. The sweeps left over are done: every item, command and eidolon of IX, every item and command of VIII.

**Unreleased, 2026-12-30: the list *Story* for the games of the cartridge age** (owner: "Story selector sounds nice"; both ways, named points and saved games, chosen on 28 December). `ffd/titles/named_story.py` (`NamedStory`) gives a game `map_states`, `story_marks` and `add_saved`; the game says
what a map shows with given marks (`story_rows`) and takes `state` in `objects` and `map_image`. The points and their order are FFSentinel's `tools/story.py` with `data/story/GAME.json` (`docs/games/story.md` there: how a list is checked against the game). In `rom_pages.py`: the chosen point stays between maps
(`story_stays`), *Saved game...* (`add_saved`). Done: `ff4rom` and `ff5rom`, with *People as figures*. On the way the conditions of FF4's events turned out to be named the wrong way round; mended in FFSentinel `9ea53ca`. Next: VI, III, II, I. Tests: `test_ff4_roms`, `test_ff5_roms`.

**Unreleased, 2026-12-30: the worlds in the modules of III (Famicom) and VI (Advance)** (owner: "Yes please"). From FFSentinel `6816da4`: `ff3_module.py` writes the four worlds as maps 512 to 515, `ff6_module.py` the World of Balance and the World of Ruin as maps 0 and 1,
with walls by the programs' own rules [HIGH], ways that a scene or a script leads, and VI's slanted stairs walked round the corner. Tests: `TestModuleOfIII` (`FF3_NES_ROM`), `TestModuleOfVI` (`FF6_GBA_ROM`). Open: vehicles, maps that go round (FFSentinel's lane of `ffd` has them), VI's levels.

**Unreleased, 2026-12-30: the battle's music in the shows of VII, VIII and IX** (owner: "Of course"; an option, off by itself). `"music": true` in what the page asks of the bench, the tick *Music* in `stage_page.py` (it needs *Sound* and makes the show again), FFSentinel's `psx_voice.py` and
`battle_songs.py` with `data/battle_songs.json` (which song each battle has, from the fields of the three games). Tests: `test_stage_page`, with a disc of VIII too. Nobody has listened yet, as for the sounds.

**Unreleased, 2026-12-30: the bombing mission in the module `ff7`.** From FFSentinel `f5d2a0f`: the recipe has five maps with `front`, `ways`, `people`, `chests`, `fights`, `encounters` and the songs of battles; `chest_sheet` in `tools/ff7_module.py` takes chests from files of their own and draws a ball of
light for Materia. Rounds of VII's songs mended (`ff7_sound.py`, `psx_songs.py`). Built and tested with `FFRK_DATA` and `FF7_PSX_DISC` (44 tables, 5,055 rows), walked in FFSeraph on Linux. Next: the scenes of the mission and the way back.

**Unreleased, 2026-12-30: songs of game modules.** From FFSentinel `2625592`: `module_songs_play.py` plays the songs of a console game into a module that is built (Tool Runner `ffsentinel:module-songs-play`); the recipes of VII and VIII name `songs` as IX's does. `tools/ff7_module.py`
has `song_options` and `add_songs` for the three builders: `--songs maps|all|none`, `--songs-from OLD`. A build of VIII with its songs takes some four minutes, since song 3 comes round only after eleven; `--songs-from` avoids it. Tests: `test_module_songs`. Next: a player for the sampled
music of Advance (`mp2000.py`), so that IV, V and VI are heard too.

**Unreleased, 2026-12-30: all maps of Final Fantasy Dimensions as a game module, with doors, people, chests and songs.** `tools/ffd_module.py --maps all` (24 seconds, 200 MB with the songs; `--no-music`) and the new `tools/ffd_module_events.py`; how: `docs/architecture/other_games.md`; numbers, checks and what is simpler than in the game: FFSentinel `docs/modules/ffd.md`,
"The maps". With FFSentinel `39ff24e` the copies of `module_check`, `module_people`, `module_ways` and `module_save` know maps one walks round, levels, what lies behind and tiles that move, and `module_scenes.py` comes along because the checker asks it. Tests: `tests/test_ffd_module.py` (made-up events and maps; with `FFD_RAW_OBB` the first map of the owner's game).
Next for this module: the maps' events as scenes and the shops, then the battle.

**Unreleased, 2026-12-30: people, chests and songs of Final Fantasy IX as a game module.** From FFSentinel `291bb43`: the recipe names `people`, `chests`, `chest_pictures` and `songs`; `tools/ff7_module.py`, which builds the modules of VII, VIII and IX,
writes the chest's sheet (`chest_sheet`) behind the maps that have one and calls the writer's `songs`. The songs are played by the game's own sound program on the bench (`ff9_sound.Driver`, `spu.py`, `spu_song.py`: the chip with its echo, many times faster than before);
eight take some two minutes. The whole module is built and checked with `FFRK_DATA` and `FF9_PSX_DISC` (disc 1 now; 34 tables, 2,616 rows).

**Unreleased, 2026-12-30: battles of Final Fantasy IX as a game module.** From FFSentinel `67d0137`: `ff9_module_battles.py` (the battles of the disc as tables) and `ff9_encounters.py` (what comes on the way), both used by `ff9_module_tables.py`; `tools/ff7_module.py` takes a monster's picture from a figure
of the party when the recipe says so (`battle_pictures`). 43 tables, 6,657 rows. The rules are FFSeraph's (branch `modules`); there they fight whole battles the way the disc's own program does.

**Unreleased, 2026-12-30: people and chests in game modules.** From FFSentinel `d0f2870`: `module_people.py` (Tool Runner `ffsentinel:module-people`) is the reference rule for who stands, walks and answers on a module's maps and what a chest
gives; the tables `people`, `talk` and `chests` have common columns (FFSentinel `docs/modules/format.md`, "People and chests"), which `pr_module.py` writes for the six Pixel Remasters and FFSeraph plays (branch `modules`, `src/neutral/people.*`) [HIGH: 30,000 steps a
module agree person by person]. Since FFSentinel `63a66f3` the builders of I, II and III (Famicom) write them too, with rates read out of the programs; since `aa5d859` and `0a97f46` those of VI (Advance) and V (Android) do as well (`ff5_android_people.py`; a new optional column `keeps`, the squares somebody keeps to). Since `371c4b0` `ff4-advance`, `ff4-psp` and `ff5-advance` have them too (`ff4_people.py`, `ff5_people.py`), with doors, and `ff5-advance` has walls out of the game's own tile properties: every module of I to VI has the shared columns. [HIGH: 20,000 steps each agree; 339 people of IV stand in the Super Famicom game as well, none only there: FFSentinel `tools/verify.py --only "who stands on the maps"`.] Still missing in these three: the worlds, the second level of maps. `module_songs.py` came with it, because the checker asks it. Not in it: what a story changes, scenes, choices, shops behind a counter.

**Unreleased, 2026-12-29: saved games of modules.** From FFSentinel `9e50b88`: `module_save.py` (Tool Runner `ffsentinel:module-save`) prints what a `*.ffmsave` of FFSeraph's
module program holds; layout in FFSeraph `src/neutral/save.h`, rules in its `docs/MODULES.md`, rule 6 [HIGH: FFSentinel `tools/verify.py` reads six kept files to the last byte]. For the module
builders here: new rows go at the end of their tables, or `saves` in the recipe is raised. Tests: `test_tools_view`, `test_ffd_module` 26 passed, 3 skipped (no retail files).

**Unreleased, 2026-12-29: doors in the game modules** (owner: yes). From FFSentinel `f46c10f`: `module_ways.py` (Tool Runner `ffsentinel:module-ways`), the shared columns of `exits` in the builders of I, II, III, V (Android), VI and the Pixel Remasters. Checked: `test_tools_view`, `test_ff4_concord` (58 tests, 11 skipped without the owner's files; `TestModulesOfIAndII` with them).
Open: the modules of IV and of V (Advance) have no exits; the worlds of III and VI; a map's second level of walls.

**Unreleased, 2026-12-29: Final Fantasy and Final Fantasy II as game modules** (owner: yes). From FFSentinel `8af515a`: `ff1_module.py`, `ff2_module.py`, offered in the Tool Runner (`ffsentinel:ff1-module`, `ffsentinel:ff2-module`; fields filled from the
Sources page). Checked: `tests/test_ff4_concord.py` (class `TestModulesOfIAndII`, with `FF_ANALYSIS_ROOT`: every table and map built and checked), `test_tools_view.py`; both modules walked in FFSeraph (branch `modules`, `ffb6e74`) on Linux. Not run on Windows.
Next: scenes and rounding maps once the module format has them.

**Unreleased, 2026-12-29: Final Fantasy and Final Fantasy II, their versions matched** (owner: match 1 and 2). From FFSentinel `2fee2dc`: `ff1_concord.py`, `ff2_concord.py` and their JSON files, offered in the Tool Runner (`ffsentinel:ff1-concord`,
`ffsentinel:ff2-concord`; fields filled from the Sources page). Three mistakes came to light through the pairs and are mended: titles of II's songs on PSP and Android (one too early), chests 208 to 220 of II on the Famicom (gil, not potions;
`Ff2Game.chest_gil`), and 27 scripts of *Origins* that Compare counted as new (`Disc.wsc_rewritten`). Checked: `tests/test_ff4_concord.py` (class `TestTheFirstTwo`, with `FF_ANALYSIS_ROOT` every pair rebuilt), `test_tools_view.py`, and the
tests of both games on Famicom, WonderSwan Color, PlayStation and the PSP line with their files. Not run on Windows. Open: Compare does not read the concordances; both games are modules since (above).

**Unreleased, 2026-12-29: Final Fantasy IV, its versions matched, and a first game module** (owner: start the matching with IV; a migrated game has its
systems, events, pictures and music in a form FFSeraph can turn into a module and FFOracle can show). New: three tools copied from FFSentinel `bad653c`
(`ff4_concord.py`, `ff4_module.py`, `module_check.py`, with `song_match.py`, `data/ff4_concord.json`, `data/module_providers.json`) and offered in
Advanced > Tool Runner, group *Versions and modules* (`ffd/tools_view/catalog.py`); `tests/test_ff4_concord.py` (9 tests; the module's tables with
`FF4_GBA_ROM`). Checked: that file and `tests/test_tools_view.py` pass; the Tool Runner was looked at as a picture of the window on Linux; the tools ran
from the copy against the files of every version but the PSP disc. Not run on Windows. Limits: the Compare view does not read the concordance yet;
events and scenes are not paired; the module has no maps, scenes or texts and FFSeraph reads no module so far. Next: pair the event scripts, the remake's
maps one by one and its boss battles in FFSentinel, then let Compare use the pairs and show a built module in the Data Browser.
Later the same day (owner: both looks, as two modules; both sets of PSP songs; the PSP tales later; the Pixel Remasters as modules once they are
completely decoded): the copy is at FFSentinel `f72e546`, the builder has `--look psp` and the first module is named `ff4-advance`. Checked: the ten
tests of `tests/test_ff4_concord.py` with `FF4_GBA_ROM` and `FF4_PSP_FOLDER` (the folder with the disc's `PAC0.BIN` and `PAC1.BIN`); the PSP module was
built once on Linux with `ffmpeg` (149 MB) and passes the format's checker. Not built for the PSP look: figures, faces, grounds of battle, maps.
Then (owner: events first, then the PSP look; the DS remake left alone): the copy is at FFSentinel `f6422c3` with `ff4_events.py`; the concordance pairs
messages and events, and both modules have a table `texts`. Eleven tests in `tests/test_ff4_concord.py` pass.
Then (owner: finish IV's scenes, then V): the copy is at FFSentinel `5c1c964`; IV has 177 of 235 scenes and shops by their wares; **Final Fantasy V has
its concordance** (`ff5_concord.py`, a fourth entry in the Tool Runner's group). **Android is in V's concordance for all ten kinds** (FFSentinel `f9d845b`): monsters, battles, jobs and maps [HIGH], items, magic, messages, events, shops and songs [MEDIUM]; 133 of its maps, the wordless events and 43 songs are open. **V is built as game modules** (FFSentinel `e4afa47`, `ff5_module.py` and `ff5_android_module.py`, the Tool Runner's *Final Fantasy V: build a game module*): **`ff5-android` first, from Android alone, with walls** (Android walks on quarters of a square), with the people, exits and chests of its maps as tables; `ff5-advance` beside it, with Android's walls on the maps both have. Twenty tests in that file pass with the game files named (`FF5_GBA_ROM`, `FF5_ANDROID_FOLDER`). **VI has its concordance** (FFSentinel `d60af2f`, `ff6_concord.py`): American cartridge, PlayStation, Advance and Android keep the Japanese cartridge's numbers (Android needs the ROM out of its archive at `Analysis/ff6/android/rom.bin`, with `libFF6.so` beside it). The people, triggers, exits and chests of its maps are in the same file, for every version (FFSentinel `dcb1ccd`). **III is built as a game module** (FFSentinel `c977108`, `ff3_module.py`); the builders of IV, V, VI and III write FFSeraph's card and 32-dot maps and were walked in FFSeraph on Linux; the Tool Runner fills fields from the Sources page (`Tool.sources`). **III is matched across its versions** (FFSentinel `fffa472`, `ff3_concord.py`): Famicom, fan translation, DS, PSP; messages and the scenes that only speak are open. **VI is built as a game module** (FFSentinel `1520a94`, `ff6_module.py`): `ff6-advance`, with walls. Next for V: scenes from Android's events (they wait for the module's scene form); squares closed in part; walls of Advance's own; then VI.

**0.72.0, 2026-12-30** (owner: "Yes please"): what several sessions had put on `main` since 0.71.0. The battle shows of Final Fantasy VII, VIII and IX two to four times as fast, with their sounds, and with names, HP and numbers if
ticked; *Items* and *Throw* of IX, which showed nothing in 0.71.0; and the game modules' people, chests, songs, shops, synthesis, parties and magic. Checked before the number was set, on commit 6819779 (Linux, Python 3.12), every test file
in a process of its own: 154 files, 2,518 tests, 146 skipped for a missing file, none failed. The one commit that came after (people of V and VI) was tested by the files it touches. **Nothing was run on Windows, and nobody has compared the
sounds with the console by ear.**

**0.71.0, 2026-12-30** (owner: "Of course"): what several sessions had put on `main` since 0.70.0. The battle shows of Final Fantasy VII, VIII and IX in the Effect Player, by each disc's own battle program; the
Card Table for VIII (by the rules of each region) and IX; particles that fly on VIII's Maps page; VIII's settings of battle, limits, cards and their sources in the Data Browser; the Effect Player, songs, saves, moving
maps, Rules of Battle and Battle Calculator of the Pixel Remasters; versions of I to VI matched; and builders of game modules for FFSeraph in the Tool Runner. Checked before the number was set, on commit 962c071 (Linux, Python
3.12), every test file in a process of its own: 152 files, 2,506 tests, 146 skipped for a missing file. One file failed, `test_ff4_concord`, because the builders check one or two things more than its three tests
counted; all of those checks pass, and the tests now ask for at least six. The two commits that came after (modules `ff9` and `ffd`) were tested by the files they touch. Nothing was run on Windows.

**0.70.0, 2026-12-29** (owner: "Release"): Final Fantasy IV for Nintendo DS as an edition (Maps, Script Tools with the scenes inside battles, Battle Calculator with things, commands and time, Data Browser, Text,
Gallery, Music, Saves, Compare with the older versions) and the rules of battle of the Pixel Remasters that were waiting (99 beside the Steam programs). Checked before the number was set, on commit ad9f24e, in one run of
the whole suite with the files this workspace had (the cartridges and discs of Final Fantasy III and IV; not those of Dimensions, I, II, V to VIII or the Pixel Remasters): 2,213 tests, 305 skipped for a missing file.
Twelve did not pass and none of them is about the code: nine files import a neighbour and must be run from `tests/` (run so, they pass; one wants `pytest`, which was not installed), and three tests of Dimensions
need its program or archive. So the entries whose files were missing were not tested again for this version; their code did not change. Nothing was run on Windows. Chrono Trigger is read in FFSentinel and, by the
owner's word, not added here for now.

**0.69.0, 2026-12-29** (owner: "Yes"): the four discs of Final Fantasy VIII and the particles of its fields. Checked on commit 2bb1c55, whose code this version is, with every test file in a process of
its own: 2,340 tests, 111 skipped, no failure (Linux, Python 3.12, Tk 8.6 under a virtual screen; the cartridges, discs and phone files at hand). Nothing was run on Windows. Agreed for later (owner): the
particles move on the Maps page once the spell animations bring a player.

**Part of 0.69.0, 2026-12-29: the four discs of Final Fantasy VIII and the particles of its fields** (owner: discs 2 to 4 before the leftovers of disc 1). `Ff8Game` takes one path or several and opens
them with FFSentinel's `ff8_psx.Game`; `game_of` keeps the joined game on the loaded data under the paths it was made from. `sources.Card` has a `heading` for its list of small files ("Discs" here);
`titles.fits` lets a disc of this game into its own field only. `Ff8Game.particles` and `_sparks` feed the new map layer (`ff8_background.Background.image` mixes a dot with what is behind it when it
has a seventh number). Tests: `tests/test_ff8_psx.py` (`FourDiscsTests` runs when the other discs lie beside the first).

**0.68.0, 2026-12-29** (owner: "Yes please"): Final Fantasy VII's list *Story*, the Animation page for Final Fantasy VIII, its menus, sound and cards, and what the other sessions had put on
`main` (Final Fantasy III for Nintendo DS and PSP, its Famicom version beside them, rules of battle of the Pixel Remasters), each in its own paragraph below. Checked on commit 6f6bb65 with every test
file in a process of its own: 2,316 tests, 102 skipped, no failure (Linux, Python 3.12, Tk 8.6 under a virtual screen; the cartridges, discs and phone files at hand). On top of the three commits
that came after it, the 43 test files that touch titles, sources or Compare ran again. **The whole suite in one process grew to more than 6 GB here and was stopped by the system**: files stay
loaded between test files (one alone, `test_ff1_msx`, takes 1.6 GB). Until that is found, run file by file: `PYTHONPATH=tests python -m unittest tests.test_x`. Nothing was run on Windows.

**Part of 0.68.0, 2026-12-28: Final Fantasy III (Nintendo DS), pictures, menus and sound** (owner: go on, add to FFOracle when possible). New: `ffd/titles/ff3nds/pictures.py`; `songs`, `samples`, `menus`, `archive` and
`picture_of` in `data.py`; capabilities `gallery` and `audio`; `WITHOUT_MONSTERS` in `registry.py`. Copied from FFSentinel at 1624d2f: `nds_2d.py` and `nds_sound.py` (they read any cartridge of the console, so Final Fantasy IV for DS can use them)
and `ff3_nds_menus.py`. Checked on Linux (Python 3.12, Tk 8.6 under a virtual screen) with the cartridge: `tests.test_ff3_nds` 20 of 20; every one of the 440 pictures drawn; the four pages looked at as pictures of the window.
Not run: Windows, the window by hand, and the MIDI files beside the console's sound (notes, lengths and loops are read; the instrument numbers are those of the song's own bank, so a player's own instruments are other ones; the bank's recordings are offered as WAV).

**Part of 0.68.0, 2026-12-28: Final Fantasy III (Nintendo DS), effects, textures, saves and names on the worlds.** New: `ffd/titles/ff3nds/saves.py`, the kinds `effects` and `tilesets` in `pictures.py`, `Plans.spots`, `effect_name` and
`sound_name` in `data.py`; the title `ff3-nds-save` with an optional field on the card; the capability `saved-games`. Copied from FFSentinel at ee966af: `nds_textures.py` (any cartridge of the console), `ff3_nds_effects.py`,
`ff3_nds_save.py`. Checked on Linux (Python 3.12, Tk 8.6 under a virtual screen) with the cartridge: `tests.test_ff3_nds` 22 of 22; the four pages looked at as pictures of the window. Limits: no real save was at hand (the test builds one,
and FFSentinel's check lets the cartridge's program write and load such saves); effects are shown as films, not as they fly. Not run: Windows. Next for this entry: only the models, which the owner wants last, after the other titles.

**Part of 0.68.0, 2026-12-29: Final Fantasy III on the Famicom beside its remake** (owner's order: after the PSP version). New: `Ff3FamicomSide`, `PLACE_TABLES`, `place_rows` and `job_rows` in `ffd/comparison/editions.py`; the capability
`compare` for `ff3-nes`; in `ffd/titles/ff3nes/data.py` `rooms`, `held` and `regions` made anew. Copied from FFSentinel at f64a61e: `ff3_editions.py`, `ff3_editions.json`, `ff3_nes_media.py`. Two faults of the Famicom entry went with it
(chests; maps that share a layout), see the changelog. Checked on Linux (Python 3.12, Tk 8.6 under a virtual screen) with both cartridges, the disc and the translation: `test_ff3_nes`, `test_ff3_psp`, `test_ff3_nds` and `test_compare_editions` 72 tests, 561 more of the shared pages without their games; the page looked at as a picture of the
window. Not run: Windows. Next: Final Fantasy IV for Nintendo DS, then the models.

**Part of 0.68.0, 2026-12-29: Final Fantasy III (PSP) and its comparison with Nintendo DS** (owner's order of 2026-12-28: the PSP version after the cartridge). New: `ffd/titles/ff3psp/` (`Ff3PspGame` on `Ff3NdsGame`), edition `ff3-psp`,
`RemakeSide` and `CountedLine` in `ffd/comparison/editions.py`, the capability `compare` for both, `Ff3NdsGame.map_reader` and `beside` (saves, and titles of the songs from the disc). Copied from FFSentinel at ea55d98: `ff3_psp.py`,
`ff3_psp_media.py`, `ff3_psp.json`. Checked on Linux (Python 3.12, Tk 8.6 under a virtual screen) with disc and cartridge: `tests.test_ff3_psp` 12 of 12, `tests.test_ff3_nds` 22 of 22; the pages looked at as pictures of the window.
Not run: Windows; the `.at3` files in a player on Windows. 

**Part of 0.68.0, 2026-12-29: the menus of Final Fantasy VIII** (owner's order: after the Animation page). `Ff8Game.menus` is FFSentinel's `ff8_menu.Menus` (copied, page `ff8-psx-menu.md` there); ten tables in
`ff8psx/tables.py` (`OWN`, `NOTES` for what their columns mean), `place()` with the name command 133h gives, `pictures.py` `_interface` (portraits, cards, pictures of the menus), six lists of texts. `picture_of`
puts portraits beside members and GFs and a card beside its row of refining. Test: `test_the_menus` (no link of the new tables leads nowhere). The sound followed the same night: `Ff8Game.songs` and `samples` from FFSentinel's `ff8_sound.py`. So did the cards (`cards`, `card_games`; `ff8_cards.py` has the rules of a turn, no page plays them yet). Next here: discs 2 to 4.

**Part of 0.68.0, 2026-12-28: the Animation page for Final Fantasy VIII** (owner's order: after the story list). `ffd/titles/motion_tab.py` is the
page, `ffd/titles/actors.py` its bodies; a game joins with a subclass that names its edition and groups and lists `(key, name, actor)` for a group, the capability `animation` in `editions.py` and a line in
`registry.py`. Final Fantasy VIII's bodies come from FFSentinel's `ff8_actors.py` (copied) through `pictures.Body`, which keeps the last twelve with their picture memory. The gallery uses
the same bodies. Tests: `tests/test_ff8_psx.py` (`test_motions`, `test_the_animation_page`), `tests/test_ff7_psx.py`; 38 passed with both discs on Linux, nothing was run on Windows.

**Part of 0.68.0, 2026-12-28: a field of Final Fantasy VII at any point of the story** (owner: a story list "for every game too").
`Ff7Game.map_states` lists a new game and every number a field's scripts compare the progress (saved word 0) with; `moment(number, state)` follows the scripts that run at once
(FFSentinel's `ff7_scene.Moment`, copied); `objects` and `map_image` take the state as Final Fantasy VIII's do. `rom_common.story_points` words the list for both games and marks the points
that look the same as the one before. Tests: `tests/test_ff7_psx.py`, `tests/test_ff8_psx.py` (36, with both discs). Not followed: what one person's script asks of another's; who else is in the party.

**0.67.0, 2026-12-28** (owner: "yes"): the world map, monsters, party and grounds of battle of Final Fantasy VIII, with what the other sessions had put on `main` (Final Fantasy III for
Nintendo DS: battle, sandbox, maps, scripts, export; rules of battle of the Pixel Remasters). The whole suite passed on commit c315235 (2,297 tests, 93 skipped, Linux, Python 3.12, Tk under Xvfb); the grounds and the party of Final Fantasy
VIII, two commits for Final Fantasy III (DS) and one for the Pixel Remasters came after it and were tested by their own files only (the DS ones without the cartridge, which this
workspace has not; their own session ran them with it). Nothing was run on Windows.

**Part of 0.67.0, 2026-12-28: the world map and the bodies of battle of Final Fantasy VIII** (owner: "add to FFOracle when possible"). `ffd/titles/ff8psx/data.py`: map 1000 is the world, drawn by
FFSentinel's `ff8_world.py` (copied). `map_states` gives the five states of the world as words of switches (`WORLD_STATES`); `_on_world` makes the marks: doorways (part 7 of the world's own
file with the main program's list of ways), draw points by state, and what stands there by progress (part 9; an item's `script` says which script the Maps page opens); `_world_notes` lists what
one meets; `leads_to` sends a field's number below 72 to the world. `scripts.py`: group 1 of the events is the world's four parts of scripts. `pictures.py`: the figures, vehicles and things
of the world and the 143 monsters (`ff8_bodies.py`, copied). `rom_pages.py`: a chest without a number opens nothing. The party, its weapons and the 163 grounds of battle come from
the same reader; the place of the eye in a ground is the reader's choice. Not shown yet: motions, the ways of the camera.

**0.66.0, 2026-12-28** (owner: "Yes"): Final Fantasy VIII for PlayStation in its first version, the list *Story* on the Maps page, and what two other sessions had put on `main`: the rules of battle of the
Pixel Remasters and Final Fantasy III for Nintendo DS, each in its own paragraph below. Checked before the number was set: the whole suite on Linux (Python 3.12, Tk 8.6 under a virtual screen) with the cartridges, discs and phone files at hand: 2,281 tests, 88 skipped, no failure and no error; the Maps page of Final Fantasy VIII opened with the disc and its list *Story* used. Two commits of the other sessions came in during that run (Final Fantasy III for Nintendo DS in the Data Browser, FINAL FANTASY II's rules); on top of them only their own tests and those of Final Fantasy VIII and of the sources were run again. Not run: Windows.

**Part of 0.66.0, 2026-12-28: a map at any point of the story** (owner: "Yes, for every game too"). `ffd/titles/rom_pages.py`: `MapTab` shows the list *Story* when a game has
`map_states(number)` (pairs of value and label, the start first) and hands the choice to `objects(number, state)` and `map_image(number, layers, state)`. Final Fantasy VIII offers the numbers
a field's scripts compare the progress of the story with (`ffd/titles/ff8psx/data.py`; FFSentinel's `ff8_scene.run` does the work). Still to do for every other game: Final Fantasy VII needs
its scripts' conditions followed (its reader takes fixed numbers only); the cartridge games keep their story in many marks, so how a point is chosen there is a question for the owner.

**Part of 0.66.0, 2026-12-28: Final Fantasy VIII for PlayStation, a first version** (owner: "add to FFOracle when possible"; his condition of the same day, fields and scripts decoded, is met).
`ffd/titles/ff8psx/` (edition `ff8-psx`, first disc, USA): `data.py` (the game the shared pages ask for, with `map_layers` as Final Fantasy VII has them), `tables.py` (the kernel's 26 tables
from FFSentinel's schema, monsters, battles, fields), `scripts.py`, `pictures.py`, `export.py`, `views.py`; the marks in `titles/__init__.py`, the card in `sources.py`, the edition in
`editions.py` and `registry.py`; thirteen files of FFSentinel copied (commit dc1bfa5). The pages and their limits: [Other games](../architecture/other_games.md#final-fantasy-viii-on-playstation-what-is-there).
Checked on Linux, Python 3.12, Tk 8.6 under a virtual screen: `tests/test_ff8_psx.py`, 13 tests, of which
6 read the disc (`FF8_PSX_DISC`); every page opened with the disc, and the hall drawn with both boxes and all marks, no error; then the whole suite with the files at hand: 2,277 tests, 87 skipped, no failure and no error. Not run: Windows.
Next: the same pages grow as FFSentinel decodes more (world map, menus, sound, monsters' bodies); a field at another point of the story; an animation page.

**After 0.67.0, 2026-12-29: the rules of battle of the Pixel Remasters, FINAL FANTASY V** (FFSentinel `07ab472`): all its routines, in a file of their own (`pr_rules_ff5.py`, now in the list of
`tools/ffsentinel_sync.py`), with their kept cases. The bench answers questions put to interfaces, reads arrays written out in the source, and writes a yes or no that may be missing in two bytes; all rules
of the first four games were run again and hold. Validation: `tests/test_pixel_rules.py` with the five games. Next: VI, then the numbers that go into a rule.

**After 0.67.0, 2026-12-28: the rules of battle of the Pixel Remasters, FINAL FANTASY IV** (FFSentinel `55e7f89`): all its routines as eight rules, copied with their
kept cases by `ffsentinel_sync.py --only pr_`; no code of FFOracle changed but the test. The bench looks at the line of parents now when a routine asks "is it one of these?",
and all rules of the first three games were run again and hold. Validation: `tests/test_pixel_rules.py` with the four games. Next: V, then VI.

**Part of 0.67.0, 2026-12-28: the rules of battle of the Pixel Remasters, FINAL FANTASY III** (FFSentinel `f4a3306`): all ten routines, copied with their
kept cases. **0.66.0 carries one wrong point, corrected here:** a monster of FINAL FANTASY tries to lay its condition until one blow succeeds, not with every
blow that lands (`ff1_attack`); the test bench did not keep a list's count in memory, so rule and bench agreed on the mistake. After a change of the bench
every game is run again. Validation: `tests/test_pixel_rules.py` with the three games. Next: IV to VI, one game after the other.

**Part of 0.66.0, 2026-12-28: the rules of battle of the Pixel Remasters.** `tools/pixel_rules_oracle.py` runs FFSentinel's rules (`pr_rules.py`, copied with `pr_program.py`, `pr_oracle.py` and `data/pr_rule_vectors.json` by `ffsentinel_sync.py --only pr_`) beside the routines of the Steam programs; guide `docs/development/pixel_rules_oracle.md`. Covered: FINAL FANTASY, all five routines; FINAL FANTASY II, all seven (FFSentinel `a223321`). Accepted decisions: game by game; the numbers that go into the rules after the routines of all six; tools, tests and docs here after each game, a page in the window with the second merge. Validation: `tests/test_pixel_rules.py`, 3 tests without a game (every rule against forty kept cases) and 1 with the games (`FFPR_STEAM`, `unicorn`), all pass under Linux. After a sync, nothing else changes here: a new rule arrives with its kept cases. Next: see above.

**Part of 0.66.0, 2026-12-28: Final Fantasy III (Nintendo DS)** (owner: add it to FFOracle now with Data Browser, Text and a page of battle rules; Maps and Script
Tools when those are decoded; no version bump). `ffd/titles/ff3nds/`, edition `ff3-nds`, family `ff3nds`, capabilities `tables`, `text`, `battle`. The readers and the rules are
FFSentinel's (`nds.py`, `ff3_nds.py`, `ff3_nds_rules.py`, `data/ff3_nds.json`, copied with `ffsentinel_sync.py --only tools/nds.py ff3_nds`); the rules there were each run beside
the cartridge's own routine. Details: `docs/architecture/other_games.md`, "Final Fantasy III on Nintendo DS". Checked on Linux (Python 3.12, Tk 8.6 under a virtual screen) with the
cartridge: `tests.test_ff3_nds` 12 of 12; `view_check.py --title` opens Data Browser, Battle Calculator and Text filled; the three pages looked at as pictures of the window.
Not run: Windows, and the window by hand. Next for this entry: a capability and the game's methods for each thing FFSentinel decodes next (event scripts, maps, pictures), and a
`Side` for Compare when the PSP version is read. Retail test: `FF3_NDS_CARTRIDGE`.

**Part of 0.67.0, 2026-12-28: Final Fantasy III (Nintendo DS), Battle Sandbox** (the owner left the order to this lane: "the path you deem optimal"). `ffd/titles/ff3nds/sandbox.py` (the battle, no Tk) and
`sandbox_tab.py` (the page, first under Battle Sandbox, the calculator second). It plays FFSentinel's `Fight.turn`; new there and copied: each job's commands, `may_wear`, `may_cast`, `hands_agree`, `grown_hp`. Checked on Linux
(Python 3.12, Tk 8.6 under a virtual screen) with the cartridge: `tests.test_ff3_nds` 18 of 18; 250 battles with parties, gear, orders and guests picked by chance played to their end without an error; the page looked at
as a picture of the window. The whole suite before it (Maps and Script Tools): 2,297 tests; one failure and three errors, all from files this workspace has not (Dimensions' data, `pytest`). Limits: the show's own draws of chance are not in it; no change of
equipment in battle; a stock of 20 Potions and 10 Hi-Potions. Next: menus, pictures and sound as FFSentinel reads them.

**Part of 0.67.0, 2026-12-28: Final Fantasy III (Nintendo DS), Maps, Script Tools and Export** (owner: these two pages when they are decoded; no version bump). New in
`ffd/titles/ff3nds/`: `maps.py` (`Plans`), `scripts.py`, `export.py`; `data.py` hands the plans on and writes the notes; `views.py` has no stand-ins any more and opens a box's thing in its own
table. `_NDS` in `editions.py` gained `maps`, `scripts` and `export`. Copied from FFSentinel at de56eaa: `ff3_nds_maps.py`, `data/ff3_nds_script.json`, `ff3_nds_rules.py`. Checked on Linux
(Python 3.12, Tk 8.6 under a virtual screen) with the cartridge: `tests.test_ff3_nds` 16 of 16 (all 356 maps drawn, every exit leads to a map that is there, every link of every script to a
row that is there, the jumps from a box to its script and its thing); Maps and Script Tools looked at as pictures of the window. The plans agree with the game's known geography (coast of the Floating
Continent, the four quarters of Saronia). Not run: Windows, and the window by hand. Limits: plans, not the game's own pictures (its models come last, by the owner's order); floors above each
other are drawn into one.

**Part of 0.67.0, 2026-12-28: Final Fantasy III (Nintendo DS), the rest of battle.** FFSentinel's `ff3_nds_rules.py` (copied, at 96a3547) now holds the battle whole: a whole action from its start, the fallen, the end of a turn, guests, rewards and the points of jobs and hands, each equal to the cartridge's routine on the bench; `Fight.turn` plays a turn in the program's order. The calculator shows *A turn* and *What it leaves* (`Rules.turn`, `Rules.rewards` in `ffd/titles/ff3nds/battle.py`); the Data Browser shows *Guests* (`npc_parameter`, every field named). A sandbox that plays turns is not built. Checked on Linux (Python 3.12, Tk 8.6 under a virtual screen) with the cartridge: `tests.test_ff3_nds` 12 of 12; the calculator looked at as a picture.

**0.65.0, 2026-12-28** (owner: "Yes" to releasing what stood on `main`): the six Pixel Remasters (Steam, with the Android versions on Compare), Script Tools that name the routine behind a
`SysCall`, Ports → Tilesets for Dimensions from Record Keeper's maps, and the scenes of Final Fantasy VII on the Maps page, each described in its own paragraph below. `ffd/__init__.py`,
the badge of the README and the changelog carry the number; the workflow tags the commit. Checked before the number was set: the whole suite on Linux (Python 3.12, Tk 8.6 under a virtual screen) at commit 034e310 with the cartridges, discs and phone files at hand: 2,264 tests, 87 skipped, no failure and no error. Not run: Windows, and the window by hand.

**Part of 0.65.0, 2026-12-28: scenes of Final Fantasy VII on the Maps page** (owner: "Yes" to putting FFSentinel's new scene tool into the entry). `ffd/titles/ff7psx/data.py`: `map_layers` and
`map_image(number, layers)`; `ffd/titles/rom_pages.py`: `MapTab` shows a box for each layer a game offers (no other game offers any yet); the copy of FFSentinel gained `ff7_scene.py`
(commit 0fba8ff) and the `ff7_field.py` that draws dots of figures among the tiles. It went out with the Pixel Remasters and the tilesets as 0.65.0, since together they are more than a patch. Checked on Linux, Python 3.12, Tk 8.6 under a virtual screen: `tests/test_ff7_psx.py`, 19 tests with the disc (two new: a figure's
setting into a field, and the two layers on field `jetin1`); the page opened with the disc and drawn with both boxes, no error. Not run: Windows. Limits: only people with
fixed numbers in their first script are drawn; the party and people placed later are not; no light of the field, no shadows. Next: the same for Final Fantasy VIII when it gets its entry
(FFSentinel has `ff8_scene.py`).

**Part of 0.65.0, 2026-12-28** (owner: tilesets for Dimensions from Record Keeper's maps): `ffd/titles/ffrk/tiles.py`, page **Ports → Tilesets for Dimensions**, `tools/ffrk_tilesets.py`. Details in [ports.md](ports.md#tilesets-from-record-keepers-maps-ffdtitlesffrktilespy).
The owner is mostly interested in *VII* and later, which had no 2D tiles of their own: their maps are shaded with patterns of dots, so squares are compared as the eye does, and `arrange.py` keeps whole things together on a sheet.
Validation on Linux with the owner's files: 344 of 348 maps, 251 tilesets, 376 sheets; every map put together from its sheets and compared with the original (232 equal, the others at most 2.3 of 255 apart on average); sheets of all games from *VII* on looked at.
Open: what the tiles do is not in Record Keeper's files; FFArchitect cannot read the layouts (`maps/*.json`) yet; not tried in the running game; not run on Windows.

**Part of 0.65.0, 2026-12-28: the six Pixel Remasters** (owner: add them as the other games were added, each version under its own title). `ffd/titles/pixel/` (editions `ff1-pr` to `ff6-pr`, family `ff1pr` to `ff6pr`, pages `Pr1…` to `Pr6…` of one `views.py`), each under the title of its game. The file is a folder, a new kind for `sources`:
`pixel.open_folder` knows a Steam folder and an unpacked Android package by names alone and is asked first in `titles.open_title`; `recognise` asks it for a folder with an `AndroidManifest.xml` before it takes that for the app of Dimensions.
Readers and meanings are FFSentinel's `pr_bundle`, `pr_meta`, `pr_game`, `pr_media` and `data/pr_builds.json`, `pr_commands.json`, `pr_columns.json`, synced copies. Accepted decisions: one entry per game with Steam shown and Android as a second,
optional field for Compare (`PixelSide`: same numbers, texts by key); no capability `audio` and no Battle effects page until sound and packed pictures are read; a floor's number is its row in the table `map`.
What each page shows and what is missing: [Other games](../architecture/other_games.md#the-six-pixel-remasters-what-is-there).
Checked on Linux with Tk 8.6: `tests/test_pixel_remasters.py`, 25 tests, of which 4 read the games (`FFPR_STEAM`, `FFPR_ANDROID`): all six Steam builds are those of FFSentinel's page, every script is listed once and put in words, floors, pictures and texts
are read, and Final Fantasy's Steam version stands beside its Android version (16 tables differ, as FFSentinel's page says). `view_check.py --title` finds 12 of 12 pages fine. The copies read for this lacked the bundles of sound, effects and menus, which no page here opens.
With the complete Steam folders and all six unpacked Android packages (Windows folders read from Linux, without a window): tables, scripts, texts, every twentieth floor and every ninth picture of the twelve builds are read without an error
(all pictures of Final Fantasy to IV on Android), and Compare finds 16, 26, 21, 35, 41 and 35 tables that differ, the figures of FFSentinel's page. Full suite: 2,249 tests, 436 skipped, 1 failure and 2 errors, all three in tests that need
the Android library of Dimensions or a scratchpad, which were not there. The window itself was not run on Windows. The same day FFSentinel's list of the routines behind `SysCall` came along (`data/pr_syscalls.json`; `pr_game.py` prints them, so Script Tools and Compare show them without a change here). Open: the rules of battle, sound, saves, packed pictures; Compare beside an older version of the same game was not tried with real files. Next: the rules of battle checked against the program itself.

**0.64.0, 2026-12-28** (owner: "Yes, please"): Final Fantasy VII for PlayStation below, with everything that stood on `main` after 0.63.0: Record Keeper with its player, calculator and sheets for Dimensions, the Saves page, and the Effect Player for
Final Fantasy V (Android) and for IV, V and VI on SNES.
Checked: the whole suite of this commit in a clone of its own on Linux with Tk 9.0, with the Final Fantasy VI cartridges and the Final Fantasy VII disc: 2,231 tests, 141 skipped, 1 failure and 3 errors, the same four as at 0.63.0: `test_event_layouts` needs pytest, which is not
installed there, and the other three look for the Android and Mobile files of Dimensions beside the repository. Not run on Windows.

**Part of 0.64.0, 2026-12-26: Final Fantasy VII for PlayStation.** `ffd/titles/ff7psx/` (edition `ff7-psx`, first disc, USA) and `ffd/titles/psx3d.py`, which paints polygons as the console does. Readers and evidence are FFSentinel's `ff7_*.py`, synced copies in
`ffd/titles/ffsentinel/`. What each page shows and what is missing: [Other games](../architecture/other_games.md#final-fantasy-vii-on-playstation-what-is-there). Accepted decisions: the owner's order is VII, VIII, IX, then III and IV for the DS; films are skipped; saves wait for real ones.
Checked: `tests/test_ff7_psx.py`, 17 tests, of which 9 read a disc (`FF7_PSX_DISC`); every page opened with the disc; every part exported. Found on the way: readers kept each figure's picture memory, about 5 MB, for good; `Game.kept(..., last=n)` now bounds it.
The Animation page (`ffd/titles/motion_tab.py`, one for all such games) plays `ffd/titles/actors.py`'s `Actor`: a body with motions, drawn at a frame, an angle and a tilt.
Next: the shows of spells, which are programs of the console and need a bench for its processor; they wait until VIII and IX are in (owner, 2026-12-27). FFSentinel has such a bench since 2026-12-27 (`r3000.py`, not copied here yet) and the rules of Materia checked on it.

**0.63.0, 2026-12-25** (owner: "Absolutely"): the entries for i-mode phones and MSX2 below, with what other sessions had put on `main`: games made with FFArchitect in Sources and in the Save Editor, and the lost phone chapters rebuilt in one go.
Checked: the whole suite of this commit in a clone of its own, 2,148 tests, 135 skipped (the clone has no game files beside it), 1 failure and 3 errors: `test_event_layouts` needs pytest, which is not installed there, and the other three look for the Android and Mobile files beside the repository; those three pass in the working folder, where the files are. The suite of the commit before it, run with the files, had 49 skips and only the pytest error left.

**Part of 0.63.0: Final Fantasy (MSX2).** `ffd/titles/ff1msx/`, built on `ff1nes/`. FFSentinel's `ff1_msx`, `ff1_msx_media`, `ff1_msx_people`, `ff1_msx_sound` came along. Accepted decision: the translated disk lends its
English beside the Japanese, like the American cartridge on the Famicom's card (`sources.LENDS` holds such pairs now). The routines of the 208 people were run on a Z80 beside our walk through them, outside the repository; the other programs
were read as a listing. Retail tests: `FF1_MSX_DISK`, `FF1_MSX_ENGLISH`, with `FF1_NES_ROM` and `FF1_NES_USA_ROM` (`tests/test_ff1_msx.py`). Open: the show of a battle, a page for saves (FFSentinel reads them, with the flags of the story).
With this every 2D version of the first two games at hand is in FFOracle but the Pixel Remasters. The Pixel Remasters are worked on in another session (owner, 2026-12-25).
Validation on Linux with Tk 9.0: 2,130 tests, 49 skipped, one module not run (`pytest` missing); the full run showed one rule about patch fields that had to name the floppy disk, and it passes since; `view_check.py --title` finds every page but
Compare (it needs a second edition) fine with both disks. Not run on Windows.

**Part of 0.63.0: Final Fantasy and II (i-mode phones).** `ffd/titles/imode.py` with `ff1imode/` and `ff2imode/`, built on the WonderSwan Color editions. Accepted decision: dumps apart and joined, as for Final Fantasy IV
on phones. FFSentinel's readers came along: `ff1_imode`, `ff2_imode`, `jclass` (reads lists out of a `.jar`). Compare has `ImodeSide`. It showed that the line-up of a formation was read one record too early in six editions of the first
game (mended here and in FFSentinel). Retail tests: `FF1_IMODE` and `FF2_IMODE`, folders with the dumps, with `ORIGINS_DISC`, `FF1_WSC_ROM`, `FF2_WSC_ROM` and `DAWN_ROM` (`tests/test_ff1_ff2_imode.py`). Open: courses of the shows in
battle (they are read, not played), a page for saves.
Validation on Linux with Tk 9.0: 2,105 tests, 49 skipped, one module not run (`pytest` missing). Not run on Windows.

**0.62.0, 2026-12-25: Final Fantasy II (PSP, old Android version).** `ffd/titles/ff2psp/` builds on `ff2gba/`, whose tables got hooks for it (`thing_of`, `LAST_BOOK`, `in_chest`, `guard_of`). Accepted decisions: two entries; the expansion file of the
app is a title of its own (`ff2-android-data`) in the second field of its card; a file that lacks something borrows it, always marked. The PSP's program is encrypted and is left so; the Android program is in the clear. The table *Words of the
labyrinth* and the contents of its chests come from rules read in that program (`word`, `change`, `prize`, `labyrinth_chests` in FFSentinel's `ff2_psp`). Compare has `PspLine2Side`: numbers by way of *Dawn of Souls*. A comparison found two errors of
our own reader (rows of members are 126 bytes, two lists of messages start earlier on Android); both are mended in FFSentinel. Retail tests: `FF2_PSP_DISC`, `FF2_ANDROID_APP`, `FF2_ANDROID_CACHE`, with `DAWN_ROM` for Compare (`tests/test_ff2_psp_line.py`).
Open: what FFSentinel's page leaves open (shows of spells `btl_me_*`, the rules of battle in the Android program, ATRAC3), a page for saves. Next: the i-mode versions of Final Fantasy and Final Fantasy II, then Final Fantasy on MSX2.
Validation of 0.62.0 on Linux with Tk 9.0: 2,069 tests, 49 skipped, one module not run (`pytest` missing); the full run showed one expectation of the WonderSwan Color that had counted a record with users and one without as alike, and it passes since; `view_check.py --title` finds 25 of 25 pages fine with the three files; disc and app alone were opened too. Exports are part of the retail tests. Not run on Windows.

**0.60.0, 2026-12-25: Final Fantasy and Final Fantasy II (Game Boy Advance, *Dawn of Souls*).** `ffd/titles/ff1gba/` and `ff2gba/` build on the PlayStation and WonderSwan Color editions; `dawn.py` holds what both
share. Accepted decision: two entries for one cartridge (`titles.SAME_FILE` names editions that read the file of another). Compare has `AdvanceSide`: things in the numbers of the other edition (`from_wsc` of FFSentinel's
`ff1_gba`), and the scripts of the first game by what they do to the story (`by_deeds`), because their scenes were staged anew. The PlayStation's maps are drawn with rooms open now (`squares(m, closed=False)`), and the readers of
discs and of the FF6 Android archive hold a lock while they read, since pages load in threads of their own. Retail tests: `DAWN_ROM`, with `ORIGINS_DISC` for Compare (`tests/test_dawn.py`).
Open: what FFSentinel's two pages leave open (the rows that show a spell, commands from 60 on, rules of battle, a real save), a page of effects, a page for saves. Next: PSP, then phones, then MSX.
Validation of 0.60.0 on Linux with Tk 9.0: 1,999 tests, 49 skipped, one module not run (`pytest` missing); one rule of `test_patches` had to learn that a cartridge may serve two entries, and passes since; a one-byte IPS reaches both games; `view_check.py --title` finds 88 of 88 pages fine with the cartridge, the disc, both WonderSwan Color and both Famicom cartridges; both editions exported in full. Not run on Windows.

**Unreleased, 2026-12-25: the lost chapters in one go.** `ffd/bridge/rebuild.py`, its window `ffd/bridge/window.py` (*Ports → Lost chapters*), `tools/bridge.py rebuild` and `tools/chapter_rebuilder.py`, which
FFTrainman packs. Monster drafts are used before they are reviewed (owner decision). Songs without scipy and ffmpeg, byte for byte the same. `ffd/bridge/language.py` makes FFTrainman's English pack (`english.ftlang`) from Android's texts; our own translations are in `data/phone_texts.json`. Validation: `tests/test_bridge.py`, full runs with six, two and one dump.

**0.61.0, 2026-12-25 (with the entries above): rebuilt chapters that can be played to their ends.** Stand-ins instead of stripes, Android's added tiles and ways, the open world of the Finale with files "with doors" for the
dumped chapters, mended ends (`docs/development/bridge.md`). Validation: `tests/test_bridge.py`; FFTrainman's story probe reaches the end of all nine rebuilt chapters, the last with four routes.
Since then (unreleased): all nine equal the original program frame by frame (179,433 updates, 1,095 battles); events tell where a widened room lies; the pictures monsters change into are there.
`tools/bridge_gallery.py` makes a page of what is left, rebuilt and missing. Useful next step: the owner's review of the stand-ins (the page writes `gallery_choices.json`), then the English texts.

**0.59.0, 2026-12-25 (with the PlayStation editions below):** the ends of rebuilt chapters and the ways between chapters (`ffd/bridge/ends.py`); Dragoon, Memorist, Paladin and the Ending play to their end in FFTrainman. Next: the story steps where its explorer stops in Dancer, Ninja, Dusk and the Finale, and whether the Finale should carry the towns of other chapters.

**0.59.0, 2026-12-25: Final Fantasy and Final Fantasy II (PlayStation, *Final Fantasy Origins*).** `ffd/titles/ff1psx/` and `ff2psx/` inherit from `ff1wsc/` and `ff2wsc/`, whose classes got hooks for what
differs; `origins.py` holds what both share. Accepted decisions: two entries for one disc (both under the title key `ff1-psx`), and its English beside the WonderSwan Color, marked, before the words of the
American Famicom versions (`WscGame.official`). Compare has `PlayStationSide`; WonderSwan and PlayStation lines carry what their command does (`Line.raw` from `WscEventService.does`), so scripts are matched
across moved places, numbers and units. `sources.BY_KEY` now prefers a card that needs a file to one where it is optional. Retail tests: `ORIGINS_DISC`, with `FF1_WSC_ROM` and `FF2_WSC_ROM` for Compare and
the lent words (`tests/test_origins.py`). Open: what FFSentinel's two pages leave open (22 commands, which spell uses which picture, films), a page for saves. Next: *Dawn of Souls* (Advance), then PSP, phones, MSX.
Validation of 0.59.0 on Linux with Tk 9.0: 1,972 tests, 49 skipped, one module not run (`pytest` missing), then 2 more for the ways of the second game; `view_check.py --title` finds 66 of 66 pages fine with the disc, both WonderSwan Color and both Famicom cartridges; both editions exported in full. Not run on Windows.

**0.58.0, 2026-12-24: the bridge between the phone and Android.** `ffd/bridge/` (records, scripts, maps, twins, packs, tables, art, chapter, switch, saves, songs, check, files), `tools/bridge.py`,
[bridge.md](bridge.md). Decisions: every missing chapter first, improved afterwards; only approved pictures, else a visible placeholder; numbers of the phone or of Android as an
option; chapters above 800,000 bytes are allowed and reported; the songs that no phone file has are arranged anew and named so. Validation: `tools/bridge.py check`, the original
jar on all nine chapters, `tests/test_bridge.py`. Useful next steps: size of maps that Android widened (half of the difference to a dump), battle effects of lost chapters,
placeholders by the numbers in `report.json`, an ear for the four songs.

**0.57.0, 2026-12-24: Final Fantasy and Final Fantasy II (WonderSwan Color).** `ffd/titles/ff1wsc/` and `ff2wsc/` over a common `wsc_common.py`; `titles.open_image` tells the three WonderSwan
cartridges apart by check sum. Accepted decision: English comes from the American Famicom versions, always marked as borrowed, and new texts stay Japanese; the fields `ff1-names` and `ff2-names` are shared by
the cards of both editions. Compare has `FamicomSide` and `WonderSwanSide`: they put things, spells and maps in the Famicom's numbers through `of_the_famicom` of each table module, and
`WonderSwanSide.HERE` renames fields that mean something else. `registry._for_all` now asks whether several games share a page, so Compare follows the game at the top. Retail tests: `FF1_WSC_ROM`,
`FF2_WSC_ROM`, with the Famicom variables for borrowed words and Compare (`tests/test_ff1_ff2_wsc.py`). Open: what FFSentinel's two pages leave open (the shows of spells, some flags, three bytes, a real
save), a page of effects, a page for saves. Next: *Final Fantasy Origins* (PlayStation) as two entries, then Advance, PSP, phones, MSX.
Validation on Linux with Tk 9.0: 1,921 tests, 49 skipped, one module not run (`pytest` missing); `view_check.py --title` finds 44 of 44 pages fine with both cartridges, both Famicom ones and both American ones; both editions exported in full. Not run on Windows.

**0.56.0, 2026-12-24: Final Fantasy (Famicom, NES).** `ffd/titles/ff1nes/` follows `ff2nes/` (family `ff1nes`, no `compare`): one edition for four cartridges, `titles._nes` tells all Famicom cartridges
apart by check sum. New in the frame: `TitleImage.also` names a further edition that the same file may be loaded for (*Final Fantasy I, II* fills `ff1-nes` and a free `ff2-nes`), and `sources._make_room`
moves the American cartridge to the field `ff1-names` when a Japanese one comes. Six FFSentinel tools and `ff1_nes.json` are among the copied files; `ff1_nes_rules.py` is carried and `ff1_nes_menu.py`
used only for its list of spells; no page shows battles run or saves yet. Retail tests: `FF1_NES_ROM`, `FF1_NES_USA_ROM`, `FF12_NES_ROM` (`tests/test_ff1_nes.py`). Open: what `ff1-nes.md` leaves
open, a page for saves, Compare between the cartridges; next the later versions of Final Fantasy I and II (WonderSwan Color, PlayStation, Advance, PSP, phones, MSX).
Validation on Linux with Tk 9.0: 1,896 tests, 49 skipped, one module not run (`pytest` missing); `view_check.py --title` finds 13 of 13 pages fine with the Japanese and American cartridges and with *I, II*; a patch over each kind of
cartridge and saved projects read back. Not run on Windows.

**Release tags** (2026-12-24): `.github/workflows/tag-release.yml` tags the pushed commit `vX.Y.Z` when a push to `main` changes `__version__`; a tag that exists is left alone.
A release therefore needs the version bump, the changelog section and the badge in one push, and nothing more. By hand, if the workflow ever fails:
`git pull && git tag -a vX.Y.Z -m "FFOracle X.Y.Z" && git push origin vX.Y.Z`.

**Final Fantasy IV and The After Years for phones** (0.51.0, 2026-12-23): `ffd/titles/ff4phone/`, described in [other games](../architecture/other_games.md). One dump alone or all joined (`PhoneGame.views`,
`_Viewed` in `rom_pages.py` puts the choice above each page). `titles.fits` says which file may stand in which field; `sources._place` finds a spare field for a second dump of a chapter. The pairs with
the cartridge are numbers only (`ff4_phone_snes.json`, made and checked by FFSentinel's `ff4_phone_snes.py`), the words come from the user's own cartridge. Retail tests: `FF4_PHONE` and `FF4AY_PHONE`
(folders with the dumps) for `tests/test_ff4_phone.py`. Validation on Linux with Tk 9.0: 1,764 tests, 38 skipped, one module
not run (`pytest` missing); `view_check.py --title` finds all 25 pages of both editions fine. Not run on Windows. Open: `btl/btlefc` effects, `band.bin`, SMAF songs; 23 monsters of Final Fantasy IV (bosses such as Milon and Rubicant, most Lunar monsters) have no picture in any dump.
Noted for later, not now (owner, 2026-12-23): raw tile sheets as a second Gallery group beside the whole poses, and a label for each pose (walking, casting …).

**Final Fantasy IV Advance** (0.52.0, 2026-12-24): `ffd/titles/ff4gba/`, described in [other games](../architecture/other_games.md). Readers and schema come from FFSentinel
(`ff4_gba.py`, `ff4_gba_media.py`, `ff4_gba_snes.py`, `mp2000.py`). Compare got `Side.lasting` and `Side.shared_key`: editions with other numbers can still match a table by a number or place that both know;
`Ff4AdvanceSide.fields` turns a record into the units of the cartridge. That comparison showed a mistake in the SNES edition, now fixed: first equipment goes by the id of a member. Retail tests:
`FF4_GBA_ROM` for `tests/test_ff4_gba.py`. Validation on Linux with Tk 9.0: 1,777 tests, 38 skipped, one module
not run (`pytest` missing); `view_check.py --title` with this file and the cartridge finds all 25 pages fine. Not run on Windows. Open: saves, order of the pictures in an attack, a few unnamed bits.

**Final Fantasy IV for PlayStation** (0.52.0, 2026-12-24): `DiscGame` in `ffd/titles/ff4rom/data.py`, read by FFSentinel's `ff4_psx.py`, which puts the disc's data back in the places of the
cartridge. Retail tests: `FF4_PSX_DISC` for `tests/test_ff4_roms.py`. Validation on Linux with Tk 9.0: 1,785 tests, 38 skipped, one module
not run (`pytest` missing);
`view_check.py --title` with the disc, the cartridge and the Advance file finds all 36 pages fine. Not run on Windows.

**Sources page** (0.46.0, 2026-12-23): `ffd/files_io/sources.py` lists what can be loaded and finds the field of a
file by its contents; `files_tab.py` shows it. A new edition needs a `Card` there. `tests/test_sources.py` covers
both. The page was viewed in both themes and at 900 x 600.

### Battle launcher, story text and 1.2.0 deltas (0.43.2, 2026-12-08)

Corrections proposed by FFArchitect's retail census and approved by the owner:
op 0x50 is 23 bytes in retail with one unread trailing byte (ARM on both the 1.1.9
and 1.2.0 libraries, `python tools/handover_oracle.py trailing --so <libjniproxy.so>`);
`battle_resolution.md` §8.20.1 gains the branch-aware call reading (374 of 421 per-map
launcher calls resolve to constant formations, DATA); `system_message.msd` §1 is the
system-text table (`SystemText`, GameClass+0x4de00), and its record 579 is the only
1.1.9→1.2.0 difference; `parse_msd` now reads story banks with the correct u16 layout
(`parse_story_msd`). Validation: full suite 1,253 passed, 182 skipped, 3 failed — the
same three failures as the unchanged baseline (`test_battle.py::TestInitBtl::test_vectors`
and two Mobile retail tests that need local files).

0.43.3 adds `repack_obb` (owner-approved layout-preserving repack): no-op repacks of the
1.1.9 and 1.2.0 OBBs are byte-identical and size-changing edits round-trip; the 2026-05
claim that `dict_to_obb` repacks byte-identically is corrected in the discoveries log.

Story bank (docs only, 2026-12-08, from FFArchitect): the `form.bin` bank is variable
5:0, which `FieldClass::LoadData` sets from the pending scenario 5:3 on map load
("MoveScenario"), so it follows progression rather than the map; corpus fit and the
dormant-area rule are in `formats/battles.md` § Formations. No code change.

0.43.20 (2026-12-10): monster action census (`ffd.bsc.census.action_census`, `bsc_disasm.py
--actions`, synthetic test in `tests/test_bsc.py`); open question 8c (0xD2 with no selected actor).
FFSeraph 0.1.315 consumed it (enemy-spell lab target modes, formation sweep).

0.43.19 (2026-12-09): owner Windows run (Python 3.11.9): 1,450 passed, 4 failed, 12 skipped;
ARM `worldmap_oracle diff --n 3000` and `event_oracle diff --family end --n 400` 0 mismatches. The four
failures are fixed (Tools-view UTF-8 child output; FABJ / FUSE v2 test readers; genealogy listener).
`formats/saves.md` lists the 11 retail save-scene sites. pytest's faulthandler prints handled
"Windows fatal exception: access violation" tracebacks from unicorn `mem_map`; they are not failures.

0.43.18 (2026-12-09): World Map arithmetic ARM-verified (`tools/worldmap_oracle.py diff`;
the centring is two fused multiply-adds) and the field end (`event_oracle.py diff --family end`).
Clear save (`SaveSceneExec`) is still decompile-only.

0.43.17 (2026-12-09): magic body[37–53] and monster body[33–45] / [60–63] documented; only
monster body[1] stays open. Docs only.

0.43.16 (2026-12-09): battle-script ops 0x1D, 0x66 / 0x67, F3 and F7 named from their native
consumers; only 0xE6's model +0x160 stays open. Stale unresolved entries closed.

0.43.15 (2026-12-09): the last event-VM menu owners, documented with FFSeraph 0.1.309.
`ffd/menus/world_map.py` models op 0xaa's World Map from the decompile (records, list order,
centring, easing); `formats/world_map.md`. Ops renamed: 0x16 OpenFormation, 0x54 EndField
(field end → TitleScene), 0xaa OpenWorldMap. `formats/saves.md` "Clear save" (op 0x55's
`StartSaveScene(5)`); `formats/events.md` field end and the six unused ops. Next: an ARM run of
`ExecWorldMap` (unresolved 8b).

0.43.14 (2026-12-08): advisory fmts agree with the layouts (test).

0.43.13 (2026-12-08): `tools/layout_oracle.py` — ARM check of every layout variant (98/98 on 1.1.9
and 1.2.0): `python tools/layout_oracle.py --all --so <libjniproxy.so> --n 30`. Role `ignored` added.

0.43.12 (2026-12-08): layouts for every remaining retail opcode — all 166,863 retail packets of
1.2.0 match a layout.

0.43.11 (2026-12-08): layouts for 0x25, 0x01, 0x96, 0x2c, 0x4f — every retail opcode FFArchitect
did not already edit has a layout. Next (FFArchitect step E): layouts for the opcodes
FFArchitect edits with its own schemas (0x00, 0x03, 0x3d, 0x68 commands, ...).

0.43.10 (2026-12-08): layouts for 0x28, 0x2e, 0x61, 0x72, 0x79. Left without a layout: 0x25, 0x01,
0x96, 0x2c, 0x4f (plus FFArchitect's existing schemas, step E).

0.43.9 (2026-12-08): fifteen dialog/menu/flow/state layouts from existing ARM models.

0.43.8 (2026-12-08): layouts for 0x02, 0x2f, 0x27, 0x43, 0x64. Open: ARM checks that 0x2f byte 3
is unread and that 0x27's last byte reaches SetPaletteChange.

0.43.7 (2026-12-08): `Optional` operand bytes and tier D actor layouts (0x20, 0x5a, 0x7a).

0.43.6 (2026-12-08): tier C layouts (0x3f Jump, 0x40 RandomJump) and the branch-range
semantics FFArchitect validates against.

0.43.5 (2026-12-08): layouts gain repeated items and tier B (0x04, 0x07, 0x08, 0x35,
0x36, 0x75, 0x66, 0x68 with indirect forms). Open: ARM mutation check that 0x66 byte 1
and the unread mask bits are never read.

0.43.4 (2026-12-08): `ffd/events/layouts.py`, the byte-exact event operand layout spec
(owner decision: FFOracle hosts it; FFArchitect consumes it). Tier A of FFArchitect's
event-coverage plan (operand-less commands) is in; later tiers add variants with mode/indirect/
block/unread roles. Validation: `tests/test_event_layouts.py`; full suite failure set unchanged
versus the previous commit under xvfb (26 environment-dependent GUI/tool failures in this
container).

### FFSmith opening and message banks (2026-12-02)

The current objective is to replace FFSmith approximations per system with
FFOracle's decoded Android behavior, preserving useful prototype modes. The
user authorized relevant tests, compatible bundle changes and local commits.
Opening changes in FFSmith `1ba6aad` remove the fabricated New Game intro,
reset script state, route basic script audio and honor control-actor visibility.
The current batch preserves message tokens in **FMS2** banks, resolves simple
character names from baked defaults and pauses explicit sentence waits. FFSmith
still accepts legacy FMSG banks; rebuild it before baking FMS2. See the
[asset pipeline](../architecture/asset_pipeline.md) and FFSmith's
`docs/systems/dialogue.md`.

**HIGH:** FMS2 retains the original tokens. **MEDIUM:** default-name resolution
covers only part of the original behavior. FFSmith now decodes sentence packets
and uses independently timed fade-in, hold and fade-out slots, rendering their
rectangles, alignment and colors; it defaults to the Android 30 Hz frame cap.
Font metrics, wrapping, scheduler ordering, `sentence_end` trigger dispatch and
the fixed-timestep catch-up remain approximations. The invented blue narration
backdrop and prompt have been removed; palette effects and the original font
remain incomplete. The opening and maps have not been compared visually with
Android. New Game now clears FFSmith's inventory and wallets; field opcodes
`0x07` / `0x08` apply money and item changes with signed wrapping via the shop
rules. **MEDIUM:** party initialization, independent three-bag selection,
other event operations, scheduling, image effects and field rendering remain
incomplete (`ffd/field/party_ops.py`, `ffd/shops/model.py`). Message wait flag
`0x40` and ordinary opcode `0x78` now pause and resume nested events after
dismissal; **MEDIUM:** kept-open state, scene-pause variant and trigger
scheduling remain incomplete (`ffd/field/dialog_ops.py`). FFSmith now defaults
to instant, three-line dialogue pages and a 12-tick page turn; its bitmap-font
wrapping and other message flags/styles still approximate the original
(`ffd/field/message.py`, `docs/formats/events.md`).
**MEDIUM:** FFSmith now honors the FFM7 camera-clamp flag, exposing wrapped or
clear chips outside unclamped maps; its easing, movement wrapping and 3D
world-map rendering remain incomplete (`docs/formats/maps.md`, FFSmith
`docs/systems/camera.md`).
**HIGH:** FFSmith's screen-fade state replays 212 Android vectors from
`tests/fixtures/field_screen_vectors.json`. **MEDIUM:** opcode `0x2a` uses its
decoded direction, style, color and duration; field scheduling, band-wipe
rendering and warp recovery remain approximate (`ffd/field/screen.py`,
`docs/formats/maps.md`, FFSmith `docs/systems/rendering.md`).
**HIGH:** optional `text/names{N}.bin` FMS2 banks preserve English speaker
slots and tokens. **MEDIUM:** FFSmith draws resolved speaker names in a
separate window; font metrics, name-window flags and dynamic names remain
incomplete (`ffd/text/field_text.py`, FFSmith `docs/systems/dialogue.md`).
Older bundles continue without names; truncated banks are rejected.

Focused validation: `python -B -m unittest tests.test_ffsmith_use_bake` (3 tests);
FFSmith `ffsmith_unit` (75 unit groups / 980 checks and 26 integration
groups / 363 checks), and the retail `opening` filter
(two groups / 16 checks against a separately supplied bundle); the earlier
`baked_message_character_names` filter passed four checks, and
`story_message` passed five. Local opening-frame
captures, a named dialogue and a map-edge camera capture were inspected but not compared against the original. These checks do
not establish campaign or visual fidelity. The local playable build uses the rebuilt engine and FMS2 banks;
generated assets and saves stay local. Other existing FFOracle edits outside
this batch must be preserved.

Next, reconcile scenario party and independent bag initialization with the
event mutations that follow, then implement the original field scheduler and
palette effects. Compare opening timing and presentation against the original
before declaring it faithful.

The earlier character/palette work was committed at `238575e`; the subsequent
acknowledgement edit at `9caf262` is preserved in the
[credits](../reference/credits.md). The present batch adds:

- Shared metadata-first graphics galleries, paged thumbnails, bounded decoded
  image/frame/disk caches, pixel inspection, pinned comparisons and exports.
- Deferred/coalesced hidden-view refreshes and stopped hidden playback;
  native known Mobile field/job animation sequences and bounded strip exports.
- Chapter-local monster model/palette provenance and decoded fields; retained
  Mobile-format OBB sources remain distinct from scratchpad sources.
- Task-based documentation, grouped indexes, setup/path/sharing guides,
  personal-reference cleanup and portable boot-data analysis inputs.
- This handoff policy, a reviewed ignore assessment and local-output exclusions.

See the [graphics audit](graphics_workbench_performance.md) for timings, controls,
cache limits and consolidation proposals. See [Character Lab](character_lab.md)
for recolor/conversion behavior, and the
[Mobile leftover investigation](../reverse_engineering/mobile_leftovers_2026-11-21.md)
for retained-art versus reconstruction evidence. No new engine/game-data schema
or release-version bump is part of this batch.

## Validation snapshot and remaining limits

- Graphics validation: 14 views profiled, all 40 registered views constructed;
  five targeted suites recorded **55 passes and one live-JVM skip**. This is the
  recorded batch, not a fresh claim that the entire repository suite passed.
- Documentation/tool integration: **22 Tool Runner tests passed**; local links,
  heading targets and workstation paths were audited with `tools/docs_audit.py`.
  The final audit output is the source for its document/file count.
- Focused checks exercised the documentation auditor's positive/negative cases
  and boot-data input/default precedence, plus compile and whitespace checks.
- Runtime recolor suitability, special NPC animation ownership, exhaustive UI
  interaction and sustained expensive-effect rendering remain limited or manual.
  Six surviving Mobile scratchpads do not establish recovery of missing chapters.
- Frozen research fixtures are unchanged. Detailed evidence and test commands
  remain in the linked audit/testing documents.

## Save Editor maintenance

2026-12-24: the editor was rewritten. Layers, from the file up: `ffd/formats/ffseraph_save.py` / `save_edit.py` (bytes and
ranges), `ffd/saves_view/model.py` (party, bags, place, story), `rules.py` (characters, on the ARM-verified models), `book.py`
(one API for both formats), `widgets.py` / `pages.py` / `tab.py` (window). A page changes the save only through
`SaveEditorTab.run(label, *steps)`: all steps or none, one undo. Add a value to the book first, then to a page, and to
[the tables in saves.md](../formats/saves.md#save-editor-project--save-editor). `ASST` is read and written, so saves of FFSeraph 0.3.x that used
assists open. Run `tests.test_save_editor`, `tests.test_ffseraph_save` and, with real files, `tools/save_rules_check.py`.

2026-12-25: saves of games made with FFArchitect (owner request). `ffd/containers/ffgame.py` reads `.ffgame` files over the
original's; `FFData.set_game` / `clear_game` / `retail` put the game under every page; `SaveEditorTab.save_catalog` chooses the
game by the save's `GAME` chunk. The dump of 204 save files equals FFSeraph `tools/ffsave_dump` (17 with a game, 12 sessions); the
24 files that FFOracle refuses are refused by the engine too. A Quick Save of a test game, raised to level 30 and moved to
another of the game's maps here, was continued in FFSeraph on Linux. Run `tests.test_ffgame`. Suite on Linux: 1,961 tests, 280 skipped; not passing are the same as
before the change (three need the Android library, one needs `pytest`). The save and source tests also pass in a Windows Python under Wine;
not run on Windows itself.

2026-12-24 suite on Linux: 1,804 tests, 233 skipped (no retail files in place), 6 not passing for the same reasons as before the change
(`pytest`, retail paths or the Android library missing). Not run on Windows. An edited `save.bin` was not run in the original game.

FFOracle 0.43.21 adds party transfers and JP-paid job cap increases for
ordinary FFSeraph saves. The cap operation calls the existing progression
model and checks the job's learned bit and side. The Windows UI smoke
exercised both dialogs. A copied campaign file transferred one member
and raised cap 3 to 4 at the cost of 1 JP, then reloaded and rendered in
FFSeraph 0.1.323. The original source file matched byte for byte.

FFOracle 0.42.0 adds a read-only game data check, party HP/MP restoration and
draft revert. In-place writes keep numbered backups. `SUSP` accepts field dash
input and its anchor stays read-only. See the [save format and editor guide](../formats/saves.md).

FFSeraph 0.1.263 (`64ec8ef158bf60cd05893087a7d3b22f19776ee6`) is the reference
for the input mask and `storyReplayDataFingerprint`. The comparison covered 22
copied native files and one engine-written dash session. All matched the C++ dump
and round-tripped byte for byte. The engine restored a healed copy and the dash
session headlessly and drew both restored fields. The save test modules passed
37 tests with the native corpus, alongside a Tk workflow smoke test. Retail
Android `save.bin` keeps its own separate codec.

## Current continuation: Graphics review

Refresh **Unified graphics review → Review comparisons.html** for all
graphics review batches. The December pass adds seven native monster palette
drafts searchable by `dec02-mon`. Compare silhouettes with the sheet opacity
slider and check the lower edge of each monster before recording a decision.

The gallery opens on candidates by default. Use
candidate-scoped decisions, source and target pins, and JSON feedback for
the next recipe pass. The November 22 refresh includes 15 new disabled
battle-effect recipes. On November 28 the same page gained 197 exact effect
textures and 114 review candidates. Only exact full-canvas visible RGB and
alpha matches may activate automatically. Review the 90 monster and 24 effect
texture proposals through the filtered queue and export the candidate-specific
decisions. FFSeraph consumes the same pinned recipe files. Generated images,
feedback and detailed audit output remain local.
[Gallery and feedback workflow](asset_review.md)

### Mobile tilesets

The unified-review pass covered 171 Android targets. The approved catalog now
has 84 recipes, with 83 additional disabled candidates. Preserve native palettes
where present, fit explicit target variants where needed and keep missing Mobile
art visible. Use the shared tall-grass rule for declared compatible layouts.
Preserve zero-alpha destination cells from the exact Android variant. In
`mc0_0` through `mc0_3` and `mc76_1`, copy Mobile 59 and 60 to 220 and 221
and retain the two distinct Android settlements. Preserve the Android
settlement at 28 and 29 for `mc1_2` and the three other CPK1 drafts. For
`mc19_0`, three paired maps confirm Mobile CPK19 cell 32 at Android cell 142.
The `mc6_0` layered draft leaves Android 59 empty and composites 60+59 and
62+63 in their occupied destinations. Check the alternate ground at maps 1015
and 1021 and resolve the divergent placements of cell 119 before adopting
that draft.
[Conversion audit and source evidence](tileset_conversion_audit.md)

The strict all-Mobile selection has 57 sheets. All 84 approved recipes passed
texture round-trips. The indexed map census covered 1,679 Android records.
None of the 113 unfilled cells in approved recipes is reached by those maps
or geometric frame runs. The November 22 batch adds 17 partial drafts across
shoreline, world, cave, and riverbank atlas families. Seven reuse exact Android
aliases. Use the new review gallery to confirm regions and palettes before
promoting layouts. Live Android and FFSeraph gameplay checks remain open.

## Before completing a handoff update

1. Inspect changes and refresh current guides/specifications; add a changelog
   entry for logical code changes. A release-version change requires matching
   changelog and README versions; follow applicable version-approval rules.
2. Run the checks appropriate to the change. For documentation:
   `python tools/docs_audit.py`; for whitespace: `git diff --check`.
3. Review `git status`, `git diff` and staged content. Confirm private/generated
   output is ignored while authored research remains visible. Ignore rules do
   not untrack an existing file by themselves.
4. Record genuine failures and skips, then commit the verified development
   batch within the task's scope. Record a push separately when requested and
   completed.
