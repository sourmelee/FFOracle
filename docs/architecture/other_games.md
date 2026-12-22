# Games other than FFD / FFL

[Documentation home](../README.md) · [Architecture index](README.md)

Snapshot: **2026-12-22**. Final Fantasy V, Android is the first one.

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
| `ffd/titles/__init__.py` | Recognises an archive or folder by its file names, reads it, decodes pictures on demand |
| `ffd/titles/schema_tables.py` | `SchemaDataContext`: Data Browser tables from any schema |
| `ffd/titles/ff5/data.py` | `Ff5Android`: text, maps, formations, shops, event and battle script services, tracks |
| `ffd/titles/ff5/maps.py` | Map drawing in the engine's order, without Tk |
| `ffd/titles/ff5/pictures.py` | Gallery catalogue with names from the tables that use a picture |
| `ffd/titles/ff5/export.py` | Export to a folder, without Tk |
| `ffd/titles/ff5/views.py` | The pages. Tables, scripts, gallery and music reuse the FFD views |

## Add an edition

1. Its markers in `titles.MARKERS`, and an `Edition` with a `family` and capabilities in
   `gui_core/editions.py`.
2. Its pages in `gui_core/registry.py`, for example `ff5=[...]` beside the FFD pages. A view with no
   capability in the edition stays out of the sidebar.
3. A row in `files_io/files_tab.py` (`TITLES`).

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

Format evidence is in FFSentinel's `docs/games/ff5-android-*.md`.
