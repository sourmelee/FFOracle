# Games other than FFD / FFL

[Documentation home](../README.md) · [Architecture index](README.md)

Snapshot: **2026-12-22**. Final Fantasy V is the first one, in four editions: Android, SNES, Advance and
PlayStation.

## Rules

- **The edition is always explicit.** FFD's readers accept FF5's tables and return wrong rows without an
  error, because both games use related formats. Files of another game live in `FFData.titles[edition key]`
  and never in `FFData.obb_files`.
- **FFSentinel owns the research.** `ffd/titles/ffsentinel/` is an unmodified copy of its readers and
  schemas; `SOURCE.json` holds the commit and hashes, and a test compares them. To change one, commit the
  change in FFSentinel, then run `python tools/ffsentinel_sync.py`. `--check` reports edits and staleness.
- **Tables come from a schema**, not from a parser per game. Names, links between tables, bit names, byte
  positions, engine offsets, meanings, confidence and citations are read from the JSON.

## Parts

| File | What it does |
| --- | --- |
| `ffd/titles/__init__.py` | Recognises an archive, folder, cartridge or disc by its contents (`open_title`) |
| `ffd/titles/schema_tables.py` | `SchemaDataContext`: Data Browser tables from any schema |
| `ffd/titles/pages.py`, `parts.py` | Text and export pages and the export loop, shared by the games |
| `ffd/titles/ff5/data.py` | `Ff5Android`: text, maps, formations, shops, event and battle script services, tracks |
| `ffd/titles/ff5/maps.py` | Map drawing in the engine's order, without Tk |
| `ffd/titles/ff5/pictures.py` | Gallery catalogue with names from the tables that use a picture |
| `ffd/titles/ff5/export.py` | Export to a folder, without Tk |
| `ffd/titles/ff5/views.py` | The pages. Tables, scripts, gallery and music reuse the FFD views |
| `ffd/titles/ff5rom/data.py` | `RomGame`: one SNES, Advance or PlayStation edition behind one interface |
| `ffd/titles/ff5rom/tables.py` | `RomTables`: 21 tables from `ff5_snes_gba.json`; byte positions follow the edition |
| `ffd/titles/ff5rom/scripts.py` | Events by map and by number, monster scripts, usage index |
| `ffd/titles/ff5rom/pictures.py`, `maps.py`, `export.py` | Pictures, map overlays, export; without Tk |
| `ffd/titles/ff5rom/views.py` | Shared page classes; one set for each edition (`SnesMapTab`, `GbaMapTab`, `PsxMapTab`) |

FFSentinel readers that import each other by plain name are loaded with `ffsentinel.tool("ff5_psx")`.

## Add an edition

1. Its markers in `titles.MARKERS` (or `open_image` for a cartridge or disc), and an `Edition` with a
   `family` and capabilities in `gui_core/editions.py`.
2. Its pages in `gui_core/registry.py`, for example `ff5=[...]` beside the FFD pages. A view with no
   capability in the edition stays out of the sidebar.
3. A row in `files_io/files_tab.py` (`TITLES`, `PATTERNS`).

## Final Fantasy V, Android: what is there

| View | State |
| --- | --- |
| Data Browser | 21 record tables of `boot_data_ad.dat`, plus formations and shops |
| Maps | All 582 maps: chips, water, shadow and light planes, floor data, events, encounter areas. Still pictures: no animated chips, far layer or moving background |
| Script Tools | All field events and both battle-script banks, with links and Find usage. No interpreter |
| Gallery | 1,861 pictures. Member numbers of the menu figures: MEDIUM |
| Text | Every message table in 12 languages |
| Music | 264 files; 68 with titles, loop points listed |
| Export | Tables, text, scripts, pictures, maps, music, raw files |
| Not yet | Animation, Effect Player, Save Editor, Battle Sandbox, Compare, Ports |

## Final Fantasy V on SNES, Advance and PlayStation: what is there

| View | State |
| --- | --- |
| Data Browser | Monsters with steals, drops and Control actions, formations, encounters by map and world area, set battles, items and equipment, spells, jobs with what they learn, shops, chests, levels, map headers |
| Maps | 512 maps (Advance 547) with layers, priorities and colour arithmetic of the original; five world maps at half size. Exits, triggers, people and chests can be marked, and lead to maps, events and tables. First frame of animated tiles only |
| Script Tools | Every event script in words with its texts and names, by map (with the conditions of people and triggers) and by number; every monster script. No interpreter |
| Gallery | Party in all jobs, field sprites, monsters, tilesets as maps use them, battle backgrounds, frames of battle animations; portraits on Advance |
| Text | Dialogue and all name lists; on Advance the whole text container |
| Music | Songs as MIDI, samples as WAV with loop points. Titles are not stored in the games; the places that play a song are listed |
| Export | Tables, text, scripts, pictures, maps with their objects, music, samples |
| Not yet | Save Editor (needs real saves), battle, recorded streams of the PlayStation disc, films (out of scope) |

Differences between the editions that matter here:

- **SNES** with the RPGe translation keeps every table and script; names and dialogue are the translation's.
- **Advance** stores the same fields in another order and drops some bytes. Boss ids are 512 + n, elsewhere 256 + n.
- **PlayStation** keeps the cartridge's data banks in six files. `ff5_psx.Anthology` puts them back in place, so the
  SNES readers work on the disc's own bytes, its corrections and its English names included.

Format evidence is in FFSentinel's `docs/games/ff5-*.md`.
