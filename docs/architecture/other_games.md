# Games other than FFD / FFL

[Documentation home](../README.md) · [Architecture index](README.md)

Snapshot: **2026-12-23**. Final Fantasy IV on SNES, Game Boy Advance, PlayStation and phones, The After Years on phones; Final Fantasy V and Final Fantasy VI in four editions each (Android,
SNES, Advance, PlayStation).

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
| `ffd/browser/` | The Data Browser page of every game; `record_picture` gives the picture of a record |
| `ffd/titles/ffsentinel/data/picture_names.json` | Names of pictures that no table names, one group a game |
| `ffd/titles/pages.py`, `parts.py` | Text and export pages and the export loop, shared by the games |
| `ffd/titles/ff5/data.py` | `Ff5Android`: text, maps, formations, shops, event and battle script services, tracks |
| `ffd/titles/ff5/maps.py` | Map drawing in the engine's order, without Tk |
| `ffd/titles/ff5/pictures.py` | Gallery catalogue with names from the tables that use a picture |
| `ffd/titles/ff5/export.py` | Export to a folder, without Tk |
| `ffd/titles/ff5/views.py` | The pages. Tables, scripts, gallery and music reuse the FFD views |
| `ffd/titles/ff5rom/data.py` | `RomGame`: one SNES, Advance or PlayStation edition behind one interface |
| `ffd/titles/ff5rom/tables.py` | `RomTables`: 21 tables from `ff5_snes_gba.json`; byte positions follow the edition |
| `ffd/titles/ff5rom/scripts.py` | Events by map and by number, monster scripts, usage index |
| `ffd/titles/ff5rom/pictures.py`, `export.py`, `views.py` | Pictures, what is exported, and the page classes of each edition (`SnesMapTab`, `GbaMapTab`, `PsxMapTab`) |
| `ffd/titles/ff6rom/` | The same files for Final Fantasy VI; one edition for both cartridges, `DiscGame` for the PlayStation disc, `AdvanceGame` for Game Boy Advance; `android.py` has `AndroidGame`, `films.py` draws its FLB films |
| `ffd/titles/ff4rom/` | The same files for Final Fantasy IV on SNES: one edition for the four cartridges |
| `ffd/titles/ff4gba/` | The same files for Final Fantasy IV Advance, a program of its own with one script language for events and battles |
| `ffd/titles/ff4phone/` | Final Fantasy IV and The After Years for phones: `PhoneGame` reads one dump or joins several; the cartridges beside it lend names and lines |
| `ffd/titles/rom_pages.py` | The page classes of all cartridge and disc editions; `make_pages` makes a set for an edition |
| `ffd/titles/rom_common.py`, `rom_export.py` | Pictures, map marks, named numbers, export parts they share; without Tk |

FFSentinel readers that import each other by plain name are loaded with `ffsentinel.tool("ff5_psx")`.

## Add an edition

1. Its markers in `titles.MARKERS` (or `open_image` for a cartridge or disc), and an `Edition` with a
   `family` and capabilities in `gui_core/editions.py`.
2. Its pages in `gui_core/registry.py`, for example `ff5=[...]` beside the FFD pages. A view with no
   capability in the edition stays out of the sidebar.
3. A card in `files_io/sources.py` (`CARDS`).
4. A `Side` in `comparison/editions.py`, so that Compare can put it beside the others. Compare it with a known edition before
   anything else: a difference where the games cannot differ is an error of the reader.

For a cartridge or disc: a package like `ff6rom/` with a `RomGame` (the names it must offer are listed at the top of
`rom_pages.py`), its tables and its script services, a `views.py` of a few lines, and its family in `registry.ROMS`.

## Final Fantasy IV on SNES: what is there

One edition for the Japanese cartridge, Easy Type and both American versions; the Maps page names the one that is loaded. They number everything alike,
so Compare pairs them by number. Which tables moved, and everything that differs, is in FFSentinel's `ff4-snes-editions.md`.

| View | State |
| --- | --- |
| Data Browser | Monsters with drops, script sets and what they answer, 512 formations with places, song and reward, encounters by map and by square of a world, items, spells and other actions with their effect in words, commands, members with equipment, spells learned, levels, shops and inns with their places, chests, who may use what, elements and statuses, map headers |
| Maps | 384 maps with both layers and the colour arithmetic of the original, the three worlds (numbers 1000 to 1002 inside, no number on the page). Exits, triggers, people and chests can be marked, and lead to maps, scripts and tables. First frame of animated tiles, no scrolling background |
| Script Tools | All 256 event scripts, by map with the flags that people and points ask for and the messages they say, and by number; every monster script with its conditions and messages, those of the last maps on the Moon from their own bank. No interpreter |
| Gallery | Members and people in whole poses, the party in battle with Pig, Mini, Frog, Golbez and Anna, portraits, vehicles; monsters and the other pictures their scripts change to; tilesets with each palette in use; battle backgrounds; frames of spells and attacks, summoned figures, weapons |
| Text | Three lists of messages, the messages of the maps, two of the battle, names |
| Music | 63 songs as MIDI, 22 samples as WAV with loop points; what plays a song is listed |
| Export | Tables, text, scripts, pictures, maps with their objects, music, samples |
| Not yet | Save Editor (needs real saves), battle, sound effects of the driver |

Names in English that the games do not have (people, things and backgrounds of the maps) are given by sight: MEDIUM. The part in brackets behind a place comes from the doors that lead there.

## Final Fantasy IV on PlayStation: what is there

The disc of *Final Fantasy Chronicles* (USA) holds the Japanese cartridge with an American text and recorded music, so it is a `DiscGame` of a few lines in `ff4rom/` and every page above
applies. Compare finds no difference in tables, scripts, maps and pictures; only wording. Its own parts:

| View | State |
| --- | --- |
| Text | The American text, in the lists of the cartridge |
| Music | 67 recordings as WAV (44,100 a second, stereo) with loop points under the cartridge's numbers; eight of them stand in for sound effects. 136 tones as WAV, each file names the effects that play it. The speed of the tones is worked out from their key: MEDIUM. Exporting all songs takes about three minutes and 400 MB |
| Not yet | Films (skipped for now), Save Editor, pictures of the memory-card screens |

Formats and evidence: FFSentinel's `ff4-psx.md`.

## Final Fantasy IV Advance: what is there

The American release. Its program was written anew and its tables look different, but most numbers in them are those of the cartridge. Compare therefore matches monsters,
items, spells, formations, levels and fields of encounters by number, chests by place, and maps through FFSentinel's list of partners (`ff4_gba_snes.json`): `Side.lasting`
names such tables and `Side.shared_key` gives what both editions know. Formats and evidence: FFSentinel's `ff4-gba.md`.

| View | State |
| --- | --- |
| Data Browser | 14 tables: monsters, 751 formations, encounters by map and by field of a world, 325 items with their help, 308 spells and actions, commands, members, spells learned, levels, shops, chests, the floors of the added dungeons with the maps each may get, map headers |
| Maps | 495 maps and four worlds, the added dungeons included, named by dungeon and floor. Exits, triggers, people and chests lead on. The page names the same map of the Super Famicom |
| Script Tools | All 1,241 scripts by number; by map what runs on entering and what each person or square starts, cut to the commands that can be reached; monster scripts for turns and for hits. No interpreter |
| Gallery | 243 figures of the maps, 20 of the party in battle, portraits in 12 states, 283 monsters and 79 further pictures under the developers' names, sets of tiles, 22 backgrounds, 105 pictures of attacks |
| Text | All 6,287 texts, names and help on their own, and names that the developers left in: Japanese places, pictures |
| Music | 69 songs and 151 sounds as MIDI with the game's titles, 171 samples as WAV |
| Export | Tables, text, scripts, pictures, maps with their objects, music, samples |
| Not yet | Save Editor (needs real saves), battle, order of the pictures in an attack; 2,265 signs of unused Japanese texts stay numbers |

Names of figures are given by sight: MEDIUM. A small world that nothing was found to show is among the sets of tiles.

## Final Fantasy IV and The After Years for phones: what is there

A phone kept one chapter and one scenario at a time, so a dump holds part of a game. The keys of `FFData.titles` are `ff4-phone:<chapter>` and `ff4ay-phone:<chapter>` (`S` for the complete
S!-appli file, `more1` … for other dumps of a chapter), and `ff4-lines` / `ff4-names` for the two cartridges. `game_of(data, edition, view)` gives the joined game or one dump; the choice of the
pages is `data.phone_views`. A map is known by its number, plus 10,000 for each other map with that number; the worlds count from 1,000,000. Pictures are told apart by what they show, because
from one chapter to the next a number can be another figure. Formats and evidence: FFSentinel's `ff4-phone.md`.

| View | State |
| --- | --- |
| Data Browser | Monsters, formations, items, spells and attacks, commands, members, levels, shops and inns with their places, chests, map headers, encounters of the worlds. *Dumps* names the chapters whose record is the same |
| Maps | 606 maps of Final Fantasy IV and 327 of The After Years in the dumps known so far, and the worlds; exits, people, triggers and chests lead on. First frame of animated tiles |
| Script Tools | Every point of a map with its commands (105 kinds) and texts, monster scripts for turn and answer. Lost texts: the same person of the cartridge (MEDIUM, 9 of 10 right where it can be checked), or all scenes of the place (LOW as to which) |
| Gallery | Figures in poses, portraits, the party in battle, monsters in each palette, tilesets, battle backgrounds, menus. Named by who and what uses a picture in its own chapter |
| Text | Dialogue of each chapter with its speakers, names, help texts |
| Music | Songs and sounds of the i-mode dumps as MIDI. The SMAF files of the S!-appli version are not read |
| Not yet | Battle effects and animation, Bands of The After Years, saves |

### The After Years on the PSP disc, and what the phones borrow

The disc of *The Complete Collection* (`ff4-psp` in `FFData.titles`, a `.chd` or a folder with `PAC0.BIN` and `PAC1.BIN`) keeps The After Years in the files of the phone version, so
`ff4phone/psp.py` hands each of its 13 tales to `PhoneGame` as a `Dump` with a `disc` and a `tale`; the edition is `ff4ay-psp`. Three things are its own: the texts (one file, English, French,
Japanese; a tale's messages count from its base), the items (rows without names, rebuilt by FFSentinel's `phone_items`) and the maps: 1,054 of 1,166 are drawn from the scenes of the disc at 32
dots a square (`Disc.draw`), found by the squares one can walk on (the notes give the share that agrees), the rest as squares by what they do. English names of every table come from the disc
(`Disc.english`: the text at the record's place when its Japanese is the same, else any text with that Japanese). Recordings are saved as `.at3`. Not yet: the worlds, effects, Bands.

With the disc loaded, `dumps_of("ff4ay-phone")` adds the tales that no loaded dump has as `borrowed` dumps. They come last in `PhoneGame.bases`, so a record of a dump always wins, their label
ends in *(borrowed from the PSP version)*, and their messages are the Japanese line with the English one beside it in square brackets.

## Final Fantasy IV with the Interlude on PSP: what is there

`ffd/titles/ff4psp/` reads the same disc for the edition `ff4-psp`. The tables of monsters, items, shops, people, doors and chests lie in the program of the disc, which is locked and was left so:
the edition has no `tables` and no `compare` capability, and its notes point to Final Fantasy IV Advance, of which this game is the next step. Formats and evidence: FFSentinel's `ff4-psp.md`.

| View | State |
| --- | --- |
| Maps | 424 maps under the numbers of Advance (found by the squares one can walk on, MEDIUM), named by the disc's own list of places, drawn from its scenes. No people, doors or chests |
| Script Tools | All 1,422 scripts by number, in the words of Advance with the texts and names of the disc. 41 commands that Advance does not have show their bytes. Which map starts which script is in the program |
| Gallery | Figures of the maps, the party on maps and in battle, portraits; 618 pictures of the bestiary of both games with their names; 62 backgrounds; the tile sheets of 72 scenes |
| Text | The 3,106 texts the scripts show, the names of places, and all 25,651 texts of the disc, each in English, French and Japanese |
| Music | 153 recordings saved as `.at3` (ATRAC3plus), the new arrangement and the one of the Super Famicom; not played |
| Export | Text, scripts, pictures, maps, recordings |
| Not yet | Everything in the program (tables, objects of the maps, monster scripts told apart), effects, the worlds, saves |

## Final Fantasy V, Android: what is there

| View | State |
| --- | --- |
| Data Browser | 21 record tables of `boot_data_ad.dat`, plus formations and shops |
| Maps | All 582 maps: chips, water, shadow and light planes, floor data, events, encounter areas. Still pictures: no animated chips, far layer or moving background |
| Script Tools | All field events and both battle-script banks, with links and Find usage. No interpreter |
| Gallery | 1,861 pictures, named by the tables that use them or by sight |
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
| Gallery | Party in all jobs, as Mini and as Frog, in whole poses, field sprites with names, monsters, tilesets as maps use them, battle backgrounds, frames of battle animations; portraits on Advance |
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

## Final Fantasy VI on Android, SNES, PlayStation and Game Boy Advance: what is there

One SNES edition for both cartridges; the Maps page names the one that is loaded. Their tables are almost the same, the texts differ.
The PlayStation disc holds the tables, maps, scripts and pictures of the Japanese cartridge byte for byte, so its pages are the same; its texts and its sound are its own.
The Advance cartridge keeps the records of the Japanese one at other addresses and adds rows, maps and scripts. Its reader (`ff6_gba.py`) gives the SNES readers the new addresses and turns the tiles, so the pages are the same again.
Addresses such as `CA+01234` and the engine offsets of the Data Browser are those of the cartridge there too.

| View | State |
| --- | --- |
| Data Browser | Monsters with steals, drops, Control and Sketch, formations with magic points, encounters by map and world square, set battles, items, spells and other actions, commands, characters, Espers, Rages, dances, shops, chests, Colosseum, levels, map headers |
| Maps | 412 maps with layers, priorities and colour arithmetic; Balance, Ruin and the Serpent Trench at half size. Exits, triggers, people and chests can be marked, and lead to maps, scripts and tables. First frame of animated tiles, no waves or scrolling |
| Script Tools | Every script the game can reach, by map, by address (`CA+01234` = distance from CA/0000) and the ones the program starts itself, in the four languages of the game's events; all 384 monster scripts. No interpreter |
| Gallery | Sprites with every pose of theirs, with names, portraits, window patterns, monsters and Espers, tilesets as maps use them, battle backgrounds, frames of attacks. Palettes of people: the one most maps use (MEDIUM) |
| Text | Dialogue, battle texts, descriptions, names. Codes the game replaces are shown as `<13>` |
| Music | SNES: 85 songs and an unused one as MIDI, 63 samples as WAV. Advance: 93 songs and 271 sound effects as MIDI, 250 samples as WAV. PlayStation: 80 songs as MIDI, 3 recordings, 87 samples and 72 recorded sound effects as WAV |
| Export | Tables, text, scripts, pictures, maps with their objects, music, samples |
| Not yet | Save Editor (needs real saves), battle, battle animation as motion (decoded in FFSentinel) |

Advance only: 39 more monsters (423), 69 formations, 15 items, four Espers with a table of their own for all summons, 26 chests, 16 maps (the Dragons' Den and the Soul Shrine), 178 dialogues, and the scripts of the added parts.
Every script is named by its distance from the start of the script area, so the old ones keep their `CA+` numbers.

PlayStation only: the 118 pictures of the bonus menu are in the Gallery, under Battle backgrounds. Not there: films, and the 197 sound effects that are sequences (`ff6_psx.py --effects` in FFSentinel writes them as MIDI).

**Android** reads two files: the `.obb` (`data.titles["ff6-android"]`) and `libFF6.so` or the `.apk` (`titles.LIBRARY`); `game_of` returns nothing until both are there.
The archive holds the Japanese Advance cartridge, so tables, scripts and monster scripts are those pages again. The program corrects 770 bytes of it at the start;
the reader runs those two routines from the owner's library (`thumb.py`) and shows the corrected data. Its own are:

| View | Android |
| --- | --- |
| Maps | 32 dots a tile, from the redrawn characters, replaced tiles and painted layers; worlds from the ground pictures at a quarter of their size, without the 3D buildings. How strong the painted clouds are mixed is MEDIUM |
| Gallery | Sprites with their other colours, monsters, new tiles of every map, battle backgrounds and painted layers, 16 frames of each effect film, and the Interface page. Pictures that another edition also has keep its key (`monster005`, `sprite020`) |
| Text | 31 lists with 12 languages |
| Music | 76 Ogg files and 290 recordings as WAV; titles from the game |
| Not there | The 43 building models and the 215 saves of the developers (`ff6_android.py --file`, `ff6_save.py --states` in FFSentinel) |

Format evidence is in FFSentinel's `docs/games/ff6-snes.md`, `ff6-snes-media.md`, `ff6-psx.md`, `ff6-gba.md` and `ff6-android.md`.
