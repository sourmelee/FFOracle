# FFOracle reshape plan: 0.44 to 1.0.0

[Documentation home](../README.md) · [Development index](README.md) · [View audit](view_audit_2026-12-22.md)

Started 2026-12-22, revised the same day after the owner accepted the sidebar. Goal: a compact workbench and tool set that is ready to receive the games
decoded in FFSentinel. The game-profile layer itself waits for FFSentinel's project-format spec
(its roadmap items F1 and O1); this phase prepares the place where profiles plug in.

## Accepted decisions (owner, 2026-12-22)

| Topic | Decision |
| --- | --- |
| Repository | New repository `sourmelee/FFOracle` with the full history. `ffl-ffd-analysis` is archived after the sibling projects point here |
| Local checkout | `FFOracle/` beside the old `Python/`, which stays as the frozen old version |
| Scope | Clean up and prepare for profiles; no profile layer yet |
| Version | 1.0.0 when the reshape is complete; patch versions until then |
| Names | Package stays `ffd`. New launcher `fforacle.py`; `ffd_toolkit.py` forwards to it |
| Interface | Tkinter stays. Dark and light themes, switchable |
| Audience | The owner's research first, with a simple default; raw bytes, offsets and oracles behind an Advanced switch |
| Games | A picker for game and edition; the sidebar shows what that edition supports |
| Removals | Items, Abilities, Jobs, Event Scripts, Cross-Ref, Map Annotations, after their unique features have moved |
| Ports | The nine conversion views become one workspace |
| Tools | `tools/` is grouped into subfolders; the old paths keep working |
| Local-only data | Nothing is copied or moved from `Python/`. FFOracle runs without it; see below |
| Images | Repository images and README screenshots show only the interface, never game graphics or logos. The same rule holds for every sibling repository |
| Documentation | Short README with screenshots, per-game folders, finished investigations archived, old changelog split |

This replaces the earlier rule to keep every existing tab.

## Target navigation (accepted 2026-12-22)

40 views (Map Annotations is already gone) become 14, plus 6 behind Advanced.

| Group | Views | Replaces |
| --- | --- | --- |
| Project | Sources · Export · Save Editor | Files, Extract, Android Export (part) |
| World | Maps · Script Tools | Maps, Script Tools, Event Scripts |
| Graphics | Gallery · Animation · Effect Player | Tilesets, Backgrounds, Characters, Battle Effects, Monsters; Animation; Effect Player |
| Data | Data Browser · Compare | Data Browser, Items, Abilities, Jobs, Cross-Ref, Job Learn Tables, Comparison |
| Battle | Battle Sandbox | unchanged |
| Text & audio | Text · Music | unchanged |
| Ports | Ports | the nine conversion views |
| Advanced | Character Workshop · Tileset Genealogy · Boot Data · Battle Analysis · Tool Runner · Packaging | BSC Checks and Battle Census; FFSmith Bake and OBB Pack / Extract |

## How the work is done

The first version of this plan rebuilt area by area and split the large files as its own step.
The revised order changes four things:

1. **Shell first, old views inside it.** The new window with registry, picker and themes hosts the
   existing views unchanged. The sidebar is finished early, and every later step replaces one view
   in a program that keeps working.
2. **Ports becomes one workspace in two steps.** First the nine views share one page and one port
   set. Their code is rebuilt only where the shared page shows a real problem.
3. **No separate "split the big files" milestone.** Code leaves a view when a second user needs it.
   The one exception comes early: map drawing without a window, because other games' maps, the
   exporter and command-line tools all need it.
4. **Output is compared, not assumed.** Before a view is replaced, its results are recorded as
   hashes from the owner's files (rendered maps, exported tables, a built port set) under ignored
   `local/`. Afterwards they must match. No game content enters Git.

## Milestones

Each milestone ends in a usable program. Every one keeps the tests and conformance vectors
unchanged, `tools/view_check.py` clean, and `import ffd` working for FFSeraph, FFTrainman and
FFArchitect.

| ID | Work | Check | Status |
| --- | --- | --- | --- |
| R0a | New repository with full history | Same commit ids as the old repository | done 2026-12-22 |
| R0b | Sibling projects use `../FFOracle`: explicit setting first, then `../FFOracle`, then `../Python` | FFTrainman, FFArchitect and FFSeraph pass their data-free tests with the new checkout | done 2026-12-22 |
| R0c | Archive `ffl-ffd-analysis` | Read-only, with a pointer to this repository | owner |
| R1 | Repair what stays; views read the loaded project; `tools/view_check.py`; Map Annotations removed | Every view that needs no chosen file fills with no `Mobile/` or `Android/` folder beside the repository | done 2026-12-22 |
| R2 | Shell: view registry, game and edition picker (FFD Android, FFL Mobile), Advanced switch, dark and light themes, `fforacle.py`; old views hosted in the new groups | Both themes checked on every view; a view declares what it needs from an edition | done 2026-12-22 |
| R2b | Final Fantasy V, Android as the first other game (`docs/architecture/other_games.md`) | FFD views unchanged; every FF5 page fills from the retail archive | done 2026-12-22; animation, effects, saves and battle open |
| R2c | Final Fantasy V for SNES, Advance and PlayStation (`ffd/titles/ff5rom/`) | Every page fills from the retail files; every table link resolves; FFD and Android pages unchanged | done 2026-12-22; saves and battle open |
| R2d | Final Fantasy VI for SNES, Japan and USA (`ffd/titles/ff6rom/`); pages shared with FF5 (`rom_pages.py`) | Every page fills from both cartridges; every table link resolves; FF5 pages unchanged | done 2026-12-23; saves and battle open |
| R2f | Final Fantasy VI for PlayStation; recordings as WAV in Music | Every page fills from the disc; pictures equal those of the cartridge | done 2026-12-23; saves and battle open |
| R2h | Final Fantasy VI for Android, from two files; Interface page, 12 languages | Every page fills; every table link resolves; every file of the archive that has a name can be seen or heard, except the building models | done 2026-12-23; saves and battle open |
| R2g | Final Fantasy VI for Game Boy Advance | Every page fills from the cartridge; every table link resolves; SNES and PlayStation pages unchanged | done 2026-12-23; saves and battle open |
| R2i | Final Fantasy Dimensions / Legends: names for everything, tables by schema, scripts in words, all texts, named export, the recovered chapter ([names](../formats/names.md)) | Every table link resolves; every command of both versions has a layout; counts in `tests/test_dimensions.py` | done 2026-12-23 |
| R2j | A Compare page for every game with more than one edition | Tables, texts, scripts, pictures and maps of two editions side by side ([Compare](../user_guide/compare.md)); the older byte view of FFD / FFL records is Advanced → Raw Records | done 2026-12-23 |
| R2k | Final Fantasy IV for SNES: Japan, Easy Type and USA (`ffd/titles/ff4rom/`) | Every page fills from the four cartridges; every table link resolves; two of them compare by number; FF5 and FF6 pages unchanged | done 2026-12-23; saves and battle open |
| R2l | Final Fantasy IV and The After Years for phones (`ffd/titles/ff4phone/`), dumps apart or joined | Every page fills from the known dumps; every table link resolves; two dumps of one chapter compare as equal | done 2026-12-23; effects, Bands and saves open |
| R2m | Final Fantasy IV Advance (`ffd/titles/ff4gba/`), compared with the cartridge by number, place and partner maps | Every page fills; every table link resolves; levels, learnt spells and world encounters equal the cartridge's | Done 2026-12-23, in 0.52.0 |
| R2n | Final Fantasy IV for PlayStation (`DiscGame` in `ffd/titles/ff4rom/`) | Every page fills; Compare finds only wording beside the Japanese cartridge | Done 2026-12-23, in 0.52.0 |
| R2o | Final Fantasy IV: The Complete Collection for PSP: The After Years as tales of `ffd/titles/ff4phone/` (`psp.py`), Final Fantasy IV with the Interlude in `ffd/titles/ff4psp/`; the phone edition borrows its lost chapters | Every offered page fills from the disc and from a folder with its two files; a record of a phone dump wins over a borrowed one | Done 2026-12-24, in 0.53.0. Tables of Final Fantasy IV are in the locked program; worlds, effects and playing the recordings open |
| R2p | Final Fantasy III for the Famicom (`ffd/titles/ff3nes/`) and Final Fantasy IV for the WonderSwan Color (`ffd/titles/ff4wsc/`); a Patch field for every cartridge (`ffd/titles/patches.py`) | Every page fills; every table link resolves; a patched copy is read and the user's file is unchanged | Done 2026-12-24, in 0.54.0; Compare for the WonderSwan Color open |
| R2q | Final Fantasy II for the Famicom (`ffd/titles/ff2nes/`), with the unreleased American version as a second file for its English | Every page fills; every table link resolves; every field has a meaning; the English comes and goes with its file | Done 2026-12-24, in 0.55.0 |
| R2r | Final Fantasy for the Famicom and the NES (`ffd/titles/ff1nes/`): one edition for four cartridges; the American one lends its English; *I, II* fills two games | Every page fills from each cartridge; every table link resolves; every field has a meaning; both orders of adding give the same | Done 2026-12-24, in 0.56.0 |
| R2s | Final Fantasy and Final Fantasy II for the WonderSwan Color (`ffd/titles/ff1wsc/`, `ff2wsc/`); English borrowed from the American Famicom versions, always marked; Compare beside the Famicom | Every page fills; every table link resolves; every field has a meaning; the differences beside the Famicom are those FFSentinel found | Done 2026-12-24, in 0.57.0 |
| R2t | Final Fantasy and Final Fantasy II of *Final Fantasy Origins* for PlayStation (`ffd/titles/ff1psx/`, `ff2psx/`) as two entries on one disc; its English beside the WonderSwan Color; Compare with scripts | Every page fills; every table link resolves; every field has a meaning; the differences beside the WonderSwan Color are those FFSentinel found | Done 2026-12-24, released as 0.59.0 |
| R2u | Final Fantasy and Final Fantasy II of *Dawn of Souls* for Game Boy Advance (`ffd/titles/ff1gba/`, `ff2gba/`) as two entries on one cartridge; Compare beside every earlier edition | Every page fills; every table link resolves; every field has a meaning; the differences beside the PlayStation are those FFSentinel found | Done 2026-12-25, released as 0.60.0 |
| R2v | Final Fantasy for PSP, 3DS and the old Android version (`ffd/titles/ff1psp/`): three entries that lend each other what a file lacks, always marked; Compare beside every earlier edition | Every page fills with all three; the disc alone and the app alone show what they have and say what is missing; every table link resolves; every field has a meaning; the differences beside *Dawn of Souls* are those FFSentinel found | Done 2026-12-25, released as 0.61.0 |
| R2w | Final Fantasy II for PSP and the old Android version (`ffd/titles/ff2psp/`): two entries that lend each other what a file lacks, always marked; the rules of the Arcane Labyrinth; Compare beside every earlier edition | Every page fills with all files; the disc alone and the app alone show what they have and say what is missing; every table link resolves; every field has a meaning; the differences beside *Dawn of Souls* are those FFSentinel found | Done 2026-12-25, released as 0.62.0 |
| R2x | Final Fantasy and II for i-mode phones (`ffd/titles/imode.py`, `ff1imode/`, `ff2imode/`): dumps apart and joined; Compare among dumps and beside the older editions | As R2w; the songs of every phone side by side | Done 2026-12-25, released as 0.63.0 |
| R2y | Final Fantasy for MSX2 (`ffd/titles/ff1msx/`): the Famicom's tables read from the disk, its own pictures, people's rules and songs; English from the translated disk, a patch or the cartridge | As R2w; beside the Famicom only the differences that FFSentinel found | Done 2026-12-25, released as 0.63.0 |
| R2z | Final Fantasy Record Keeper for Android (`ffd/titles/ffrk/`): the app's data folder or an archive of it; a player, a calculator, heroes as character sheets for Dimensions | Every offered page fills; every table link resolves; no file with sign-in data is opened; no picture or text of the game in the repository, names only | Done 2026-12-25, released as 0.64.0 |
| R2aa | Final Fantasy VII for PlayStation (`ffd/titles/ff7psx/`, `psx3d.py`): the first disc; painted fields and worlds of polygons as maps, figures as solid bodies, an Animation page for their motions | Every offered page fills; every table link resolves; every field has a picture; exporting all pictures stays under 400 MB of memory | Done 2026-12-27, released as 0.64.0; the shows of spells are open |
| R2e | Sources: a card per edition, a field per file, files recognised by content | Every edition has a card; a file in the wrong field goes to its own | done 2026-12-23 |
| R3 | Output hashes; map drawing without Tk (today Maps keeps a hidden Extract view to draw) | Same map images from Maps, Export and the command line | open |
| R4 | Data: Data Browser absorbs Items, Abilities, Jobs, Cross-Ref and Job Learn Tables; Script Tools absorbs Event Scripts; the old views go | A parity list per removed view, each item found in its replacement | open |
| R5 | Graphics: one Gallery; Export replaces Extract and the export half of Android Export | Same files and hashes from Export | open |
| R6 | Ports workspace, both steps | A stored port set builds byte-identical output | open |
| R7 | `tools/` in purpose folders with forwarding scripts at the old paths | Every old command still runs; Tool Runner shows the groups | open, independent |
| R8 | Documentation: README with interface screenshots, `docs/games/ffd/`, archive, split changelog. Moved pages leave a short pointer, because FFSeraph and FFTrainman cite the current paths | `tools/docs_audit.py` passes; paths cited by sibling projects resolve | open |
| R9 | Release 1.0.0 | All checks on Windows and Linux; owner approves the version | open |

## Where games will plug in

R2 introduces one registry entry per view: label, group, whether it is Advanced, and which
capabilities it needs (for example *maps*, *data tables*, *battle scripts*). The picker offers
editions, and an edition lists the capabilities it provides. In this phase the two FFD / FFL
editions are written directly in code. When the project-format spec is ready, profiles supply the
same information and views need no change.

Proposal for FFSentinel's data tables: let FFOracle read FFSentinel's JSON schemas (such as
`ff5_android_boot_data_ad.json`) instead of a hand-written Python parser per game. Data Browser
already draws from table specifications (`ffd/services/tables.py`), so a schema with field names,
types and citations is enough for a first view of a new edition. To be settled with the format spec.

FF5 Android shows why the edition must be explicit: FFD's readers accept its tables and return
wrong rows without an error (FFSentinel, 2026-12-21).

## Local-only data

The old checkout holds about 4.5 GB that Git ignores. None of it is needed to run, test or build
FFOracle: settings and caches are recreated, and reports can be generated again. The exception is
unfinished graphics work: saved review verdicts (`local/asset_review/feedback`) and recreation
drafts (`local/recreation`). Nothing is copied. If that work resumes, those two small folders can
be copied then, or the tools given their paths.
