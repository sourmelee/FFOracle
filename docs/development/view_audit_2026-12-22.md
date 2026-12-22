# Workbench view audit (2026-12-22)

[Documentation home](../README.md) · [Development index](README.md) · [Reshape plan](reshape_plan.md)

Scope: all 41 sidebar views of FFOracle 0.44.0 (`4bf77d7`). Method: Linux, Python 3.12, Tk 9.0
under a virtual display, with the six Mobile scratchpads, the Mobile JAR and the Android OBB
loaded. Each view was opened with and without data, its first records were selected, and its
buttons were pressed with file dialogs stubbed. The decoders each view uses were then read.

After the repairs, `tools/view_check.py` repeats the check: all 40 remaining views open without an
error and none that should fill is blank, with no `Mobile/` or `Android/` folder beside the repository.

Limits: this checks that controls run, not that every result is correct. The Android library, the
APK and Windows were not part of the run. Steps that need a chosen input file (a save, a census,
an existing port set) were only opened.

## Defects found

| # | Finding | Evidence | State |
| --- | --- | --- | --- |
| 1 | Items, Abilities, Jobs, Event Scripts and Cross-Ref stay blank when opened after loading a project; no message is shown | They load only on a data-change event. A forced refresh gives 640 items, 91 abilities, 31 jobs, 686 maps and 71 enemies | Fixed |
| 2 | Extract and Android Export stopped the interpreter | Worker threads wrote to Tk widgets. Reproduced every time on Linux with Tk 9.0; Windows not tested | Fixed (`ffd/gui_core/thread_log.py`) |
| 3 | Extract with its default options always ended in an error at the Android bestiary | `KeyError: 'sprite_id'`: the export used field names from before `decode_monster_body` | Fixed; writes 640 of 645 slots with the decoded fields |
| 4 | Map Annotations never lists anything and takes about 7 s to open | It reads the map index as dictionaries, but `parse_mpkh_index` returns tuples | Removed; it had no working feature to move |
| 5 | Data Browser, Script Tools and the Battle Sandbox's Mobile panel ignore the loaded `.sp` files | They list `Mobile/Scratchpads` beside the repository or `$FFL_MOBILE_SP` only. Choosing Mobile without that folder leaves the Android rows on screen and raises an error on selection | Fixed: loaded chapters are listed first (`ffd/gui_core/mobile_source.py`) |
| 6 | Boot Data TOC, Job Learn Tables, BSC Checks and Battle Census start by asking for file paths although a project is loaded | Opened with the OBB loaded | Fixed: empty path fields mean the loaded project |
| 7 | Android Export writes every chapter to the same file names | Mass convert reports 1,665 conversions but leaves 450 files; later chapters replace earlier ones | Fixed: one subfolder per chapter |
| 8 | Files offers "Folder…" for the `.jam` manifest, which is a single file | Error dialog on use | Fixed: button removed |
| 9 | File → Load .sp into slot… cannot load a scratchpad | It calls the ZIP loader | Fixed: the slot comes from the file name, otherwise Files opens |

## Verdict per view

"Current" means the view uses the present decoders or models. "Old" means it shows less than, or
something different from, what the project now knows.

| Group | View | Works | Knowledge | Destination |
| --- | --- | --- | --- | --- |
| Project | Files | yes | current | Sources, with the game picker |
| Project | Extract | after fixes 2, 3 | partly old: no Android story text or localized names | Export |
| Project | Save Editor | opens; needs a save | current | keep |
| Ports | Port Builder | yes | current | Ports workspace: choose, convert |
| Ports | Effect / Weapon / UI / Party Ports | yes | current | Ports workspace: asset kinds |
| Ports | Character Lab | yes | current, experimental | Ports workspace: recolor |
| Ports | Port Output | yes | current | Ports workspace: build |
| Ports | Sprite Converter | yes | current for tilesets; characters overlap Port Builder | Ports workspace: manual mapping, tileset builds and palettes kept |
| Ports | Android Export | after fix 2 | old: ignores the reviewed recipes for characters (defect 7) | Encode PNG → `.dat` moves to Ports; the rest is replaced by Port Output and Export |
| World | Maps | yes | current: tileset ids come from the engine-derived header reader | keep; renderer leaves the Extract view |
| World | Map Annotations | **no** | obsolete: none of its 1,737 entries is user-confirmed | **remove** |
| World | Script Tools | yes, except Mobile sources (5) | current | keep; absorbs Event Scripts |
| World | Event Scripts | after fix 1 | older presentation of the same data | **remove** after moving hex, strings and "save script bytes" |
| World | Tilesets, Backgrounds | yes | current | one Gallery |
| Graphics | Characters, Battle Effects | yes | current | one Gallery |
| Graphics | Character Workshop | opens; needs a census | current | keep, Advanced |
| Graphics | Animation | yes | current | keep |
| Graphics | Effect Player | yes; approximate sine table without the library | current | keep |
| Game data | Data Browser | yes, except Mobile sources (5) | current: 8 tables, English names, links | keep; absorbs the table views |
| Game data | Items | after fix 1 | old: 3 of 10 columns (magic, flags, status) name fields that no longer exist | **remove** |
| Game data | Abilities | after fix 1 | old: `bem.dat` names only; 6 of 8 columns are always empty | **remove** |
| Game data | Jobs | after fix 1 | subset of Data Browser | **remove** |
| Game data | Monsters | yes | current | one Gallery, linked to Data Browser |
| Battle | Battle Sandbox | yes, except Mobile sources (5) | current | keep |
| Text & audio | Text, Music | yes | current | keep |
| Analysis | Cross-Ref | after fix 1 | old: Mobile only, first chapter only (71 enemies; Android has 645 slots) | **remove** after moving formations and sprite to Data Browser links |
| Analysis | Comparison | yes | current | keep as Compare |
| Analysis | Tileset Genealogy | yes | current | keep, Advanced |
| Analysis | Boot Data TOC | asks for files (6) | current | Advanced |
| Analysis | Job Learn Tables | asks for files (6) | current | Data Browser, job record |
| Analysis | BSC Checks, Battle Census | ask for files (6) | current | one Battle Analysis view, Advanced |
| Tools | Tool Runner | yes | current | keep, Advanced |
| Tools | FFSmith Bake, OBB Pack / Extract | open; need chosen paths | current | one Packaging view, Advanced |

The owner approved the removals and the whole target sidebar on 2026-12-22. The order of the work is
in the [reshape plan](reshape_plan.md).
