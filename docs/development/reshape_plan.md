# FFOracle reshape plan: 0.44 to 1.0.0

[Documentation home](../README.md) · [Development index](README.md) · [View audit](view_audit_2026-12-22.md)

Started 2026-12-22. Goal: a compact workbench and tool set that is ready to receive the games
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
| Documentation | Short README with screenshots, per-game folders, finished investigations archived, old changelog split |

This replaces the earlier rule to keep every existing tab.

## Target navigation (proposal)

41 views become 14, plus 6 behind Advanced.

| Group | Views | Replaces |
| --- | --- | --- |
| Project | Sources · Export · Save Editor | Files, Extract, Android Export (part) |
| World | Maps · Script Tools | Maps, Map Annotations, Script Tools, Event Scripts |
| Graphics | Gallery · Animation · Effect Player | Tilesets, Backgrounds, Characters, Battle Effects, Monsters; Animation; Effect Player |
| Data | Data Browser · Compare | Data Browser, Items, Abilities, Jobs, Cross-Ref, Job Learn Tables, Comparison |
| Battle | Battle Sandbox | — |
| Text & audio | Text · Music | — |
| Ports | Ports | the nine conversion views |
| Advanced | Character Workshop · Tileset Genealogy · Boot Data · Battle Analysis · Tool Runner · Packaging | BSC Checks and Battle Census; FFSmith Bake and OBB Pack / Extract |

## Milestones

A milestone is done when its check passes. Every milestone also keeps the existing tests and
conformance vectors unchanged, and FFSeraph, FFTrainman and FFArchitect keep importing `ffd`.

| ID | Work | Check | Status |
| --- | --- | --- | --- |
| R0a | New repository with full history | Same commit ids as the old repository | done 2026-12-22 |
| R0b | FFSeraph, FFTrainman, FFArchitect and FFSentinel use `FFOracle/`: explicit setting first, then `../FFOracle`, then `../Python`; workflows check out `sourmelee/FFOracle` | Each project's tests pass against the new checkout | next |
| R0c | Copy local-only data (configuration, `local/`, `baked/`, `manual/`, ignored reports) to the new checkout; archive the old repository | Port sets and reviews open from `FFOracle/`; old repository read-only | after R0b |
| R1 | Repair what stays: audit defects 5 and 6, one shared "current sources" service, a repeatable all-views check in `tools/` | Every view fills from the loaded project with no sibling folders present | in progress (defects 1 to 3 fixed) |
| R2 | New shell: view registry, game and edition picker (FFD Android, FFL Mobile), Advanced switch, themes, `fforacle.py` | Views are declared by the registry; both themes checked on every view | open |
| R3 | Merge the data and graphics views; remove the six approved views | A parity list per removed view, each item found in its replacement | open |
| R4 | One Ports workspace: choose, convert, review, build | Existing port sets give byte-identical output | open |
| R5 | Move logic out of large views: map renderer out of `files_io/extract_tab.py` (Maps keeps a hidden Extract view to draw), `sprites/converter_tab.py` (4,137 lines), `maps/tab.py` | Renderers run without Tk; same images as before | open |
| R6 | Group `tools/` by purpose with forwarding scripts at the old paths | Every old command still runs; Tool Runner lists the groups | open |
| R7 | Documentation layout, archive, README, changelog split | `tools/docs_audit.py` passes; no broken links | open |
| R8 | Release 1.0.0 | All checks above on Windows and Linux; owner approves the version | open |

R5 can run beside R3 and R4. R6 and R7 are independent of the window.

## Where games will plug in

R2 introduces one registry entry per view: label, group, whether it is Advanced, and which
capabilities it needs (for example *maps*, *data tables*, *battle scripts*). The picker offers
editions, and an edition lists the capabilities it provides. In this phase the two FFD / FFL
editions are written directly in code. When the project-format spec is ready, profiles supply the
same information and views need no change. Data tables follow the same idea: Data Browser already
draws from table specifications (`ffd/services/tables.py`), which a profile can provide.

FF5 Android shows why the edition must be explicit: FFD's readers accept its tables and return
wrong rows without an error (FFSentinel, 2026-12-21).

## Open questions for the owner

1. Is the target navigation above accepted, in particular the single Gallery and the Advanced list?
2. README screenshots show game art. Use screenshots with art, or only views without it?
