# Games other than FFD / FFL

[Documentation home](../README.md) · [Architecture index](README.md)

Snapshot: **2026-12-26**. Final Fantasy on the Famicom, the NES, the WonderSwan Color and PlayStation, II on the Famicom, the WonderSwan Color and PlayStation, III on the Famicom; Final Fantasy IV on SNES, Game Boy Advance, WonderSwan Color, PlayStation, PSP and phones, The After Years on phones and PSP;
Final Fantasy V and Final Fantasy VI in four editions each (Android, SNES, Advance, PlayStation); Final Fantasy VII on PlayStation; Final Fantasy VIII and Final Fantasy IX on PlayStation (one to four discs each); Final Fantasy Record Keeper on Android. A patch can be laid over every cartridge.

## Rules

- **The edition is always explicit.** FFD's readers accept FF5's tables and return wrong rows without an
  error, because both games use related formats. Files of another game live in `FFData.titles[edition key]`
  and never in `FFData.obb_files`.
- **FFSentinel owns the research.** `ffd/titles/ffsentinel/` is an unmodified copy of its readers and
  schemas; `SOURCE.json` holds the commit and hashes, and a test compares them. To change one, commit the
  change in FFSentinel, then run `python tools/ffsentinel_sync.py`. `--check` reports edits and staleness.
  `--only TEXT` copies single files while others are still being worked on; `later` in `SOURCE.json` then holds their commit until the next full copy.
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
| `ffd/titles/ff8psx/` | The same files for Final Fantasy VIII. Its readers paint with the standard library alone (FFSentinel's `ff8_figures.py`, `ff8_background.py`, `ff8_scene.py`); `registry.WITHOUT_TILESETS` leaves the Tilesets page out |
| `ffd/titles/ff9psx/` | The same files for Final Fantasy IX. Its readers paint fields and the world with the standard library alone (FFSentinel's `ff9_scene.py`, `ff9_world.py`); figures and grounds of battle go through `psx3d.py` |
| `ffd/titles/ff7psx/`, `psx3d.py` | The same files for Final Fantasy VII, the first game of solid bodies: `psx3d.py` paints their polygons as the console does, with numpy; `registry.WITHOUT_TILESETS` leaves the Tilesets page out |
| `ffd/titles/ff4rom/` | The same files for Final Fantasy IV on SNES: one edition for the four cartridges |
| `ffd/titles/ff4gba/` | The same files for Final Fantasy IV Advance, a program of its own with one script language for events and battles |
| `ffd/titles/ff4wsc/` | The same files for Final Fantasy IV on the WonderSwan Color; maps named by the cartridge's list of places |
| `ffd/titles/ff1nes/` | The same files for Final Fantasy on the Famicom and the NES: one edition for four cartridges; the American one beside a Japanese one gives English beside the Japanese |
| `ffd/titles/ff2nes/` | The same files for Final Fantasy II on the Famicom; the unreleased American version beside it gives English beside the Japanese |
| `ffd/titles/wsc_common.py` | What the WonderSwan Color versions of Final Fantasy I and II share: borrowed English and its marks, maps with their people, tables from the schema, the event service |
| `ffd/titles/saved_games.py` | Saved games to read: `SavedGame` with its tables. A game that can have some gives `saves`; `saves.py` beside its `data.py` puts names to what FFSentinel's reader finds; `rom_pages.SavesTab` shows them |
| `ffd/titles/ff1msx/` | Final Fantasy for MSX2, built on `ff1nes/`: the reader puts the disk's bytes back to where the cartridge has them, so that tables, texts and squares are read by the same code; pictures, people's rules and songs are the disk's own |
| `ffd/titles/ff1wsc/`, `ff2wsc/` | The same files for these two; *Final Fantasy Origins*, or else the Famicom's American versions, lend them English |
| `ffd/titles/origins.py` | What both games of *Final Fantasy Origins* for PlayStation share: one loaded disc for two editions, names of areas, codes in texts told in words |
| `ffd/titles/ff1psx/`, `ff2psx/` | The same files for these two, built on `ff1wsc/` and `ff2wsc/`: the disc's programs are ports of that version |
| `ffd/titles/dawn.py` | What both games of *Dawn of Souls* for Game Boy Advance share: one loaded cartridge for two editions, its pictures, songs and waves |
| `ffd/titles/ff1gba/`, `ff2gba/` | The same files for these two, built on `ff1psx/` or `ff1wsc/` and `ff2psx/`; the numbers of what is new or moved come from FFSentinel's `ff1_gba` and `ff2_gba` |
| `ffd/titles/ff1psp/` | Final Fantasy for PSP, 3DS and the old Android version, built on `ff1gba/`: `game_of` joins the edition's own file with those that lend it a program or an archive; `textures.py` reads the 3DS's textures with numpy |
| `ffd/titles/ff2psp/` | Final Fantasy II for PSP and the old Android version, built on `ff2gba/`; `game_of` joins an archive (disc or expansion file) with the app's program; maps are drawn with numpy |
| `ffd/titles/imode.py`, `ff1imode/`, `ff2imode/` | Final Fantasy and II for i-mode phones, built on `ff1wsc/` and `ff2wsc/`; `imode.py` has what both share: dumps apart or joined, maps, songs of every dump, scripts of the stack machine |
| `ffd/titles/ff3nes/` | The same files for Final Fantasy III on the Famicom; a translation laid over it gives English beside the Japanese |
| `ffd/titles/ff3nds/` | Final Fantasy III for Nintendo DS, so far without its models: `data.py` (`Ff3NdsGame`), `maps.py` (`Plans`: plans of the walking ground), `scripts.py`, `export.py`, `pictures.py` (2D files and menus), `tables.py` (tables from FFSentinel's own list of fields), `battle.py` and `calculator.py` (the Battle Calculator), `sandbox.py` and `sandbox_tab.py` (the Battle Sandbox) |
| `ffd/titles/ff3psp/` | Final Fantasy III for PSP: the data of the Nintendo DS game on a disc, so it builds on `ff3nds/`; its own are texts in three languages, pictures, songs, effects |
| `ffd/titles/ff4nds/` | Final Fantasy IV for Nintendo DS, one version of the same program on, so it builds on `ff3nds/`; its own are the drawn maps (`maps.py`), tables, links of scripts, pictures and saves |
| `ffd/titles/patches.py` | IPS, BPS and UPS patches, applied to a copy in memory (`apply`); `titles.patched` gives the image of the patched copy |
| `ffd/titles/ff4phone/` | Final Fantasy IV and The After Years for phones: `PhoneGame` reads one dump or joins several; the cartridges beside it lend names and lines |
| `ffd/titles/ffrk/` | Final Fantasy Record Keeper: `data.py` opens the dump (`FfrkGame`), `drawing.py` draws the reader's scenes with numpy, `playback.py` and `player.py` play them, `battle.py` and `calculator.py` reckon, `port.py` and `port_tab.py` make character sheets for Dimensions, `sheets.py` and `sheets_tab.py` write all figures by game, `tiles.py` and `tiles_tab.py` make tilesets of the maps |
| `ffd/titles/rom_pages.py` | The page classes of all cartridge and disc editions; `make_pages` makes a set for an edition |
| `ffd/titles/rom_common.py`, `rom_export.py` | Pictures, map marks, named numbers, export parts they share; without Tk |
| `ffd/titles/named_story.py` | `NamedStory`: the list *Story* of the Maps page for games that keep their story in many marks, with named points and saved games (FFSentinel's `tools/story.py`) |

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
A cartridge gets its card from `_cartridge` in `files_io/sources.py`, which gives it the Patch field.

## Spells played by the cartridge

The animation scripts of Final Fantasy IV, V and VI call hundreds of small routines of the program, and summons are program alone. So the Effect Player of these games does not copy them: it runs the battle program of the loaded cartridge.

- `ffsentinel/tools/snes_bench.py` turns the program into Python, block by block; `snes_stage.py` and the three `ff?_snes_stage.py` set up a battle and ask the program for one show after another. Evidence and limits:
  FFSentinel's `docs/platforms/snes-bench.md`.
- `ffd/effects/shows.py`: `Shows` gives the shows their names and holds the bench; a `Reel` runs one show in a thread, some hundred frames a second, and keeps for each frame the registers of its 224 lines, the picture memory and the objects.
  What did not change is kept once, so ten seconds take 5 to 20 MB.
- `ffd/effects/snes_screen.py` draws a frame from that when it is shown, in 4 to 9 ms.
- `ffd/effects/show_tab.py` is the page. `STAGES` and `LENDERS` in `shows.py` say which edition plays and which borrows.

HIGH for what happens (it is the game's own program), MEDIUM for its exact length in frames: the bench counts the processor's time only roughly, and the original drops frames in heavy scenes.

## Battles played by a disc

The shows of the PlayStation games are programs too, and they lean on the whole battle: figures, camera, light. So the Effect Player of **Final Fantasy VII, VIII and IX** runs the disc's battle program itself, from the first picture of a
battle on, and gives it an order.

- `ffsentinel/tools/r3000.py` (processor), `gte.py` (geometry unit), `psx_gpu.py` (picture chip) and `psx_console.py` (the console's own routines, the makers' library) are the bench, standard library only;
  `ff7_stage.py`, `ff8_stage.py` and `ff9_stage.py` set up a battle and carry out orders. Evidence and addresses: FFSentinel's `docs/games/ff7-psx-shows.md`, `ff8-psx-shows.md` and `ff9-psx-shows.md`.
- `ffd/effects/stage_page.py` is the page and what games share: `Bench` runs `<stage>.py DISC --serve` in a process of its own (JSON lines in, `psx_console.RECORD`s out), so the window stays quick and leaving the page or
  loading another disc ends it; a new order ends the show before it. `StagedReel` keeps the pictures packed (about 40 kB each).
- That process runs the program and has others paint (`psx_paint.py`, as many as the computer has cores but one, four at most); each picture is the one a single process would paint. A battle that has begun is kept in
  `data/cache/stages` (`shelf()`; `FFORACLE_GUI_CACHE` moves it), about 1.4 MB each and the last 40. These files hold memory of your own game: Git leaves the folder out, and it may be deleted at any time.
- **Sounds** (`"sound"` in the order): what the battle asks of its sound program is asked of the same program a second time, beside a sound chip in Python (`psx_voice.py`, `spu.py`), in a process of its own. The bench hands the whole sound over before the end
  of a show (`b"W"`); `StagedReel.sound` keeps it, and `ffd/services/sound_out.py` plays it through what the system brings (`winsound`, `afplay`, `aplay` ...). The page's clock leads: `_set_clock` begins the sound where the picture stands, so sliding,
  looping and pausing need nothing more. At other speeds it is silent. The echo follows the public description of the chip [MEDIUM: not compared with a console]; the battle's own song joins them when *Music* is ticked (`"music"` in the order; `battle_songs.py` knows which song a battle has).
- Names, HP, MP and bars are lists of their own in all three games, in Final Fantasy VIII the numbers of damage too. They are left out unless *Names, HP and numbers* is ticked (`StagedShows.WINDOWS`, `"windows"` in the order).
- A game joins with a class of `StagedShows` (who can act, the battles, what each can do and at whom), a small `StagePage`, the capability `effects` in `editions.py` and its family in `WITH_STAGE` of `registry.py`.
  See `ffd/titles/ff7psx/shows_tab.py`, `ff8psx/shows_tab.py` and `ff9psx/shows_tab.py`; the last hands all loaded discs to the bench (`discs`), because battles and their grounds are spread over them.
- Everybody gets 9,999 HP and 999 MP and opponents 500,000 HP (30,000 in Final Fantasy IX, whose HP are two bytes), so that no show ends the battle; the bars stand still, so that nobody else acts.

HIGH for what is seen: it is the game's own program, and the HP lost are those of its rules. The order of mixing and the edges of polygons follow the public description of the chip; its dithering is left out. On two
slow cores a picture takes 0.05 to 0.07 seconds, about as long as the game shows it. The first show in a battle begins after 6 to 7 seconds, any later one after less than one.

## Patches for cartridges

Every cartridge edition has an optional **Patch** field on Project → Sources (`Field` of kind `patch` with the key of its cartridge). `FFData.set_patch(key, path)` replaces
`titles[key]` by `titles.patched(title, path)`: a `TitleImage` of the same edition whose `path` is the patched copy, with `base` (the image of the user's file) and `patch`.
`clear_patch` puts `base` back. So every reader sees an ordinary file and no edition needs to know about patches.

- **Forms** (`ffd/titles/patches.py`, no Tk): IPS with repeats and the cut-off addition, BPS, UPS; a `.zip` that holds exactly one of them. BPS and UPS carry the check sums of
  the file they were made for, of the result and of themselves, and all three are checked; an IPS carries none and fits any file. HIGH for IPS (the 1999 translation of Final
  Fantasy III is one and gives the bytes FFSentinel knows) and for BPS (a patch made by the package `python-bps` with all four kinds of action gives the same result);
  MEDIUM for UPS, which was written from the description of the format and tested only against patches made by the tests.
- **Copier headers**: a BPS or UPS made for a Super Famicom file without the 512 bytes of a copier is tried on a dump that has them, and the result keeps them.
- **Nothing of the user's is changed.** The copy is written to a folder of the system's temporary directory (`fforacle-patched-*`) that is removed when the program ends.
  A project file keeps the path of the cartridge and of the patch (`patches`), never the patched copy.
- **What a patch may break.** A reader finds its tables at the places of the release it knows. A translation leaves them there; a hack that moves or grows tables is read
  wrong or not at all, and the page says what the reader said. Final Fantasy IV for the WonderSwan Color is known by its check sum, so `ff4wsc.data.reader` opens a patched
  copy without that check.
- **A game that says it its own way** sets `patch_note` (Final Fantasy III does); the others get ", patched with NAME" behind their version from `titles.noted`.
- Discs and phone dumps have no Patch field: their hacks are not passed round as these patches.

## Final Fantasy on the Famicom and the NES: what is there

`ffd/titles/ff1nes/`, edition `ff1-nes`, four cartridges known by the check sum of their program: Japan Rev 0A and Rev B, USA, and *Final Fantasy I, II* (Japan). Formats and evidence:
FFSentinel's `ff1-nes.md`. One reader serves all; a place that is elsewhere in the American cartridge is in the schema under `fixed`. A patched cartridge is read as the version it is built on.
The American cartridge can also stand in a second field of the card (`ff1-names`): then the game is read from the Japanese one and `rom.other` gives the English. `sources.add` places it there
when a Japanese one is loaded, before or after it. *I, II* has `also = ("ff2-nes",)` in its image: the file fills both editions, and may be chosen in either field.

| View | State |
| --- | --- |
| Maps | The world (256 here) and 61 maps. Places: `PLACES` names the entrances of the world as the people of the American version call them; `WITHIN` names three places that lie behind others. Shops are doors, listed with the triggers. 20 maps have a rate of battles but no square that asks for one (`Ff1Game.wild`) |
| Data Browser | 13 tables. `spells` holds the 64 spells, two potions and 26 acts of monsters; `levels` is six classes of 49 levels; `critical_in_fact`, `elements` and `strong_against` of `weapons` say what the program makes of them |
| Script Tools | Persons by map and by number, and the squares of maps. The rules are FFSentinel's `ff1_nes_people.py`, checked there beside the program |
| Gallery | Twelve classes in six poses and their raw tiles, 40 weapons, 29 looks of people, 128 monsters, 16 grounds, eight sets of squares and the world, 59 spells |
| Text | 871 texts in eight lists |
| Music | 24 songs as MIDI, three sounds of battle as WAV |

## Final Fantasy and Final Fantasy II on the WonderSwan Color: what is there

`ffd/titles/ff1wsc/` and `ff2wsc/`, editions `ff1-wsc` and `ff2-wsc`, one cartridge each (Japan), known by the check sum of the file. Formats and evidence: FFSentinel's `ff1-wsc.md` and `ff2-wsc.md`.
Both are new programs with new pictures and a script language for their events, over tables that mostly keep the Famicom's numbers.

**Borrowed English.** No English version was made for it, but *Final Fantasy Origins* for PlayStation (`ff1-psx`) translates it line by line. With that disc loaded, `game_of` makes the game with
`official=True` and every list that has a partner there shows its words: `ゴブリン [Origins: Goblin]`. The numbers of the lists that moved are in `ff1wsc.data.OFFICIAL` and in `from_wsc` of FFSentinel's
`ff2_psx.json`; words of the menu, settings and saving have no partner, and what the disc itself left in Japanese is not lent. Without the disc: with the American cartridge of the Famicom version (`ff1-names`) or the unreleased American one (`ff2-names`) loaded, the words that both have stand
beside the Japanese in brackets that name the lender: `ゴブリン [NES: IMP]`, `ホーネット [prototype: Hornet]`. The slots are those of the Famicom editions, so one file serves both cards; an American cartridge
that is loaded as the Famicom edition itself serves too. `WscGame.there` says which text of the Famicom a text here stands for. What has no partner stays Japanese: what the menu says about a thing, new
scenes, and four lines of the first game that say something else now (`REWRITTEN`). Names of places in round brackets are FFOracle's own. `texts(borrowed=False)` gives the cartridge's words alone;
exports and Compare use the same rule.

| View | State |
| --- | --- |
| Maps | 120 and 344, with the world as map 0; four numbers of the first game are scenes without a map. People are drawn as they stand in a new game; the notes name the map of the Famicom, where there is one |
| Data Browser | 15 and 14 tables; every byte is named or listed as open (`open_byte`, `open_bytes`: three bytes of the second game) |
| Script Tools | 993 and 1,205 events, by map and by list; for each monster the Famicom's rule with this cartridge's numbers (HIGH for the first game, MEDIUM for the second, whose routine is not read in full) |
| Gallery | 92 and 86 looks of people and members, 128 monsters each, 48 and 354 sheets of tiles, 31 and 48 grounds. What is shown for spells is not read, so there is no page of effects |
| Text | 1,387 and 1,835 texts |
| Music | 574 songs and sounds and 24 waves; 27 songs and 15 waves. MIDI and WAV |
| Compare | Beside the Famicom, in the Famicom's numbers: `FamicomSide` and `WonderSwanSide`. Fields that mean something else in the two versions have other names (`WonderSwanSide.HERE`) and count as fields of one edition. Beside the Famicom events are listed, not matched: it has no scripts. Beside *Origins* they are matched (`PlayStationSide`) |

## Final Fantasy Origins on PlayStation: what is there

`ffd/titles/ff1psx/` and `ff2psx/`, editions `ff1-psx` and `ff2-psx`, one disc (`.chd`, USA) under the title key `ff1-psx`. Formats and evidence: FFSentinel's `ff1-psx.md` and `ff2-psx.md`. Both programs
are carried over from the WonderSwan Color, so tables, maps and scripts keep its numbers; pictures and sound are new, and the text is the disc's own English.

| View | State |
| --- | --- |
| Maps | 118 and 332, with the world as map 0. People are drawn as they stand in a new game |
| Data Browser | 16 and 14 tables. The first game has a second set of prices and levels for its easy game |
| Script Tools | 990 and 1,207 events. The second game has 22 commands that the WonderSwan Color lacks; what they do is open |
| Gallery | 100 and 124 looks of members and people, 128 monsters each, squares of the maps, grounds and drawings; weapons and spells of the second game by the numbers of their files, since which spell uses which is not read |
| Text | 1,900 and 2,714 texts |
| Music | Songs, then sounds, as MIDI from the disc's `AKAO` data; waves as WAV. A set of sounds of the second game shows its first eight |
| Compare | Beside the WonderSwan Color, the scripts included, and beside the Famicom. `WscEventService.does` tells what a command does without its places and in the numbers of the WonderSwan Color (FFSentinel's `alike`): 357 of 449 and 514 of 706 scripts do the same |

## Dawn of Souls on Game Boy Advance: what is there

`ffd/titles/ff1gba/` and `ff2gba/`, editions `ff1-gba` and `ff2-gba`, one cartridge (`.gba`, USA) under the title key `ff1-gba` (`titles.SAME_FILE`). Formats and evidence: FFSentinel's `ff1-gba.md` and
`ff2-gba.md`. Both are ports in the line of the WonderSwan Color and the PlayStation: tables, maps and scripts keep most numbers, and the new parts stand behind them.

| View | State |
| --- | --- |
| Maps | 212 and 393. Maps 120 to 211 of the first game are *Soul of Chaos*; which floors a map serves, what is met and what its chests hold by depth stand in its notes. Rooms are drawn open |
| Data Browser | 17 and 14 tables. The first game has `dungeons` and `hoards` for *Soul of Chaos*. Things, weapons and armour have one numbering there (`FIRST` in FFSentinel's `ff1_gba`); bytes without a known use are named `open_…` |
| Script Tools | 1,821 and 1,309 events. The commands from 60 on are new in this version; those that are not read stand as numbers |
| Gallery | 212 and 109 looks of members and people, 195 and 169 monsters, 84 and 340 sheets of tiles, 39 and 58 grounds, 65 and 67 weapons as they are swung, the bare hand among them. How a spell looks is not read; the rows that tell it are found |
| Text | 3,187 and 2,240 texts; those of the menus and of *Soul of Rebirth* among them |
| Music | 634 songs and sounds and 354 waves, the same list in both entries |
| Compare | `AdvanceSide`, in the numbers of the other edition. For the first game a script is compared by its deeds (`by_deeds`: flags, things, people, battles, ways): beside *Origins* 353 of the 429 scripts that both have do the same. The second game's are compared line by line: 797 of 890 do the same |

## Final Fantasy for PSP, 3DS and Android: what is there

`ffd/titles/ff1psp/`, editions `ff1-psp`, `ff1-3ds` and `ff1-android`, each a title of its own. Formats and evidence: FFSentinel's `ff1-psp.md`. All three hold the 20th Anniversary Edition; monsters, things, spells, maps, lines and
scripts keep the numbers of *Dawn of Souls* with a few new ones between them (`here` and `there` in FFSentinel's `ff1_psp`).

| File | Has | Lacks |
| --- | --- | --- |
| PSP disc (`.chd`, Europe) | maps, pictures, texts, songs as ATRAC3 | tables and scripts: its program is encrypted |
| 3DS image, decrypted (`.cci`, `.cxi`, `.cia`; Japan) | everything, the English texts too | nothing; its models of maps are not read |
| Android app (`.apk`, version 5) | tables and scripts | texts, maps, pictures and songs, which it fetched from the publisher |

`game_of` picks what lends: the program of the 3DS version, or else of the app, for the PSP; the archive of the PSP, or else of the 3DS version, for the app. `Ff1PspGame.open` is false for a disc without a lender: then `tables` has the
lists whose names the archive holds, and `CLOSED` says why the numbers are missing. A borrowed record has the field `source`, a borrowed table "(borrowed)" in its label.

| View | State |
| --- | --- |
| Maps | 260, on Android 120. Maps from 212 on are *Labyrinth of Time*; its monsters depend on the minutes since one came in. The 3DS builds models on its squares; here they lie flat |
| Data Browser | 17 tables, on Android 15 |
| Script Tools | 2,959 events, on Android 1,746. A line comes from the texts of the map one is on when it is said, so a script is read for a map (`where` in FFSentinel's `ff1_psp`) |
| Gallery | 239 looks, 203 monsters, 84 sheets of tiles, 238 grounds (117 from the 3DS), 67 weapons as they are swung. Shields and spells are not read into pictures yet |
| Text | 3,469 texts, on Android 3,329 |
| Music | 39 songs and 275 sounds of the 3DS version as WAV; ATRAC3 is not decoded |
| Compare | `PspLineSide`. Beside *Dawn of Souls*: 194 of 195 monsters, all shops and inns alike, things too but for the chests that hold them; more experience from level 11 on, 22 maps with rarer battles, eight scripts that do something else |

## Final Fantasy II for PSP and Android: what is there

`ffd/titles/ff2psp/`, editions `ff2-psp` and `ff2-android`; the expansion file of the app is a title of its own, `ff2-android-data`. Formats and evidence: FFSentinel's `ff2-psp.md`. Things, spells, uses, scripts and lines keep
the numbers of *Dawn of Souls* with a few new ones between them (`here` and `there` in FFSentinel's `ff2_psp`), all other rows are the same.

| File | Has | Lacks |
| --- | --- | --- |
| PSP disc (`.chd`, Europe) | texts, scripts, maps, pictures, sounds, its gallery | names of things and monsters, tables, people and ways: its program is encrypted; songs are ATRAC3 |
| Android app (`.apk`, version 6.2) | names, tables, people and ways | all else |
| Its expansion file (`.obb`, or a `.zip` with it) | texts, scripts, maps, pictures, songs, sounds | the gallery |

`Ff2PspGame.open` is false for a disc without the app: then `CLOSED` stands where names and numbers would. `has_files` is false for an app alone. A chest of the labyrinth has the number of its flag, 288 more than the one its
map names, since `rom.chest` has other chests under those.

| View | State |
| --- | --- |
| Maps | 459, drawn from their tiles at two pixels for one of *Dawn of Souls*. Maps from 393 on are the Arcane Labyrinth; a map whose layout is lent by an older one is cut where its tiles end |
| Data Browser | 15 tables; *Words of the labyrinth* is new: points for the nine weapons, groups, partners |
| Script Tools | 2,236 events (2,240 on Android), all commands read; the disc alone lists its 1,270 scripts by number |
| Gallery | 122 looks, 85 faces, members in battle, 177 monsters, 777 sheets of tiles, 58 grounds, 76 weapons; on the disc 95 pictures of its gallery. Shows of spells are not read yet |
| Text | 2,978 texts, on Android 2,992 |
| Music | Android: 27 songs and 376 sounds, Ogg Vorbis as they are. Disc: 699 sounds as WAV |
| Compare | `PspLine2Side`. Beside *Dawn of Souls* every row of every table is alike but the size of the Emperor, the strength of two uses, one use of the Holy Lance, two chances that a state passes and rarer battles on 119 maps |

## Final Fantasy for MSX2: what is there

Edition `ff1-msx`, one disk image (`.dsk`, 737,280 bytes), known by the files in it: Japanese, or with the English translation of 2023. The user disk with the saved game is a title of its own (`ff1-msx-user`). The translated disk may stand in a second field
(`ff1-msx-english`), where its English is put beside the Japanese; a patch or the American cartridge (`ff1-names`) does the same. `sources.LENDS` moves a file to the field beside when both languages are loaded, whichever comes first.
Formats and evidence: FFSentinel's `ff1-msx.md`.

`Ff1MsxGame` is a `Ff1Game` whose `rom` is `ff1_msx.Rom`. `grounds()` gives FFSentinel's readers of maps the pictures of the disk. Songs carry the number of the cartridge's song with the same tune, so that maps can be compared.

| View | Content |
| --- | --- |
| Maps | The world and 61 maps, people in the look and place of a new game |
| Data Browser | The 13 tables of the Famicom without *critical in fact*: the value of the list counts here. A field's meaning names the file of the disk, or says that the place is the cartridge's |
| Script Tools | 208 people, each with a routine of its own, in rules of the Famicom's shape; squares of maps; the rule of monsters |
| Gallery | Members in battle and on maps, 40 weapons, 30 looks, 27 figures of the world; 128 monsters; 9 sets of squares and their sheets; 16 grounds; 59 spells; 10 screens |
| Text | 871 |
| Music | 21 songs and 18 sounds as MIDI |
| Compare | `FamicomSide`, the same as for the cartridge |

## Final Fantasy and II for i-mode phones: what is there

Editions `ff1-imode` and `ff2-imode`. A dump is a scratchpad (`.sp`, 409,600 bytes, or 64 more with a head); its `.jar` holds a few lists (sums in chests, what classes begin with), so without it those are missing and the entry
says so. A title's key names edition and phone (`ff1-imode:P900i`). Formats and evidence: FFSentinel's `ff1-imode.md` and `ff2-imode.md`.

`Rom` in each `data.py` answers like the reader of the WonderSwan Color cartridge, so that its tables work with few changes. `ImodeGame` chooses the view: `JOINED`, or one dump. Tables, texts, maps and pictures come from the
latest dump (`imode.ORDER`), because the dumps differ in songs and sounds alone; the first of all, `P900i`, writes the kind of a thing before its name.

| View | Final Fantasy | Final Fantasy II |
| --- | --- | --- |
| Maps | 68: shops, inns and churches have no rooms here | 306 on 152 layouts; maps that share a layout share its scripts, and `reached` follows them for the map in question |
| Data Browser | 14 tables | 14 tables |
| Script Tools | 546 events, 32 commands | 1,156 events, 40 commands |
| Gallery | 75 characters, 128 monsters, 37 sets of squares, 14 grounds, 45 effects, 4 of the interface | 86, 128, 30, 30, 19, 3 |
| Text | 852 | 1,738 |
| Music | 218 (four dumps) as MIDI | 139 (two dumps) |
| Compare | `ImodeSide`. The scripts are another language than everywhere else, so they are compared among the dumps alone | the same |

## Final Fantasy II on the Famicom: what is there

`ffd/titles/ff2nes/`, edition `ff2-nes`, one cartridge (Japan) or the second half of *Final Fantasy I, II*, known by the check sum of its program. Formats and evidence: FFSentinel's `ff2-nes.md`.
The unreleased American version is a title of its own, `ff2-names`, in a second field of the card: the game is read from the cartridge and `rom.other` in the reader gives the English
(`Ff2Game.pair(list, i)`). `game_of` reads the game again when that file comes or goes. A patch makes the patched copy what is read. Persons and scenes are written in hexadecimal, as in
`ff2-nes.md`; a person's number is also the flag that says whether they are there.

| View | State |
| --- | --- |
| Maps | The world (256 here) and 256 maps. The people who are there in a new game stand on a map. Squares at the edge that lead out are joined to strips. Places: `PLACES` names eleven entrances after what people say there; other maps are "behind entrance N", and 0, 1 and a few more are reached by no way |
| Data Browser | 14 tables from the 21 of the schema. `uses` is what a thing, a weapon or an act of a monster does; `acts` row 27 is no monster's but the chances that a passing state ends |
| Script Tools | Persons by map and by number, scenes. `People` in `scripts.py` puts the trees of FFSentinel's `ff2_nes_people.py` into lines with links; what follows an answer comes from the two lists of pairs at 0E:9251 and 0E:93CD |
| Gallery | Nine members in eight poses and their raw tiles, 54 weapons, 46 looks of people and things, 128 monsters, 16 grounds, 32 sets of squares and the world, tiles of 57 spells and acts. Look 19 has no dot and is left out |
| Text | All 1,241 texts in eight lists |
| Music | 31 songs as MIDI, 29 sounds of a battle as WAV |

## Final Fantasy III on the Famicom: what is there

`ffd/titles/ff3nes/`, edition `ff3-nes`, one cartridge (Japan), known by the check sum of its program. Formats and evidence: FFSentinel's `ff3-nes.md`.
With a translation in the Patch field that FFSentinel knows (1999, complete; 1997, partial) the game is read from the cartridge and only the words come from the patched copy:
`rom.other` in the reader, `Ff3Game.pair(i)` here. Any other patch makes the patched copy what is read.

| View | State |
| --- | --- |
| Maps | Four worlds (512 to 515 here) and 452 of the 512 map numbers (60 hold the same empty map). Doors, locked doors, ways on, chests, hidden things and event squares are numbered as the program does on loading a map; a world's squares lead into a map or start an event. A map without a name of its own, or with that of a floor, is named by the place one reaches it from (`regions`: FFSentinel's `Maps.found`, then its lists of maps by place). Many maps share a layout and are its rooms: `rooms` tells on which map one gets to a square on foot, and what belongs to another says so. Chests hold gil on maps with a flag, and start a battle by their number |
| Data Browser | 14 tables joined from the 36 of the schema: monsters (with experience, gil, points, specials, what they leave), formations, encounters (with the maps and parts of the worlds that use each row), items and spells by name, what spells, monsters and things do, jobs (numbers, battle numbers, four commands), levels, what a level adds, shops and inns, chests, map headers, sets, lists of specials, what monsters leave |
| Script Tools | People and squares by map with their choices by flags and the scenes in words; every scene and event by number; Find usage for things, flags, texts, scenes and commands. Monsters have no scripts: their page gives the program's rule (31:A732) with the numbers of the monster |
| Gallery | 24 figures of the party on the maps, 22 jobs in battle with nine poses, 88 weapons, 96 figures of people and things, 231 monsters, 24 grounds, 42 sets of squares, four worlds |
| Text | All 1,712 texts and the lists of names |
| Music | 65 songs as MIDI (two passes of the loop), 97 sound effects as WAV, both played as the cartridge's sound routine steps |
| Export | Tables, text, scripts, pictures, maps, music, sounds |
| Not yet | What FFSentinel leaves open: how spells look, the moment of each battle pose, a few scene commands, two flags of a map header, saves |
| Compare | With Nintendo DS and PSP: tables only (`Ff3FamicomSide`), under the numbers of the remake. The pairs are FFSentinel's `data/ff3_editions.json`; its page `ff3-editions.md` says how sure they are and what was found |

## Final Fantasy III on Nintendo DS: what is there

`ffd/titles/ff3nds/`, edition `ff3-nds`, the American cartridge, known by the code `AFFE` and the name `FF3` in its header. Formats and evidence: FFSentinel's
`ff3-nds.md` (files, texts, tables), `ff3-nds-rules.md` (the rules of battle), `ff3-nds-maps.md` (scripts, figures, parameters, walking ground), `ff3-nds-media.md` (2D files, menus, sound), `ff3-nds-effects.md` (effects, textures) and `ff3-nds-save.md`. The first game here on a
DS cartridge and the first whose entry began before its maps were read (owner, 2026-12-28); the edition's capabilities (`_NDS` in `editions.py`) say which pages the sidebar shows.

| View | State |
| --- | --- |
| Data Browser | The 30 tables of FFSentinel's `data/ff3_nds.json` under the makers' names, the main ones first under plain names, and `shops` from the 20 shop files. `Ff3NdsTables` reads places, names, how sure and why from that file: nothing about a field is written here. Links: a monster's drop table and special attacks, a thing's spell, a harp's song, the things of drops and shops, the monsters of battles, the attacks of a ground. Elements and states are shown by the names of their bits (`BITS`). Bytes without a field, and fields still called unknown, are the marked ones |
| Text | The seven files that stay loaded first, then *Still in Japanese* (1,197 messages, each with its file), then the 203 files of the maps. A message is a `Line` with the number the game knows it by; `NdsTextTab` shows that number and searches by it |
| Battle Calculator | `battle.py` (no Tk) asks FFSentinel's `ff3_nds_rules`: `make_member`, `try_blows`, `try_spell`, `chances`, `state_chance`. `Rules.sheet`, `blow`, `spell` and `chances` give the lines of the page; `calculator.py` is the page. Draws come from a fixed seed, so the same choices show the same numbers |
| Maps | `maps.py`, `Plans`, no Tk. A map's number is that of its script file (two files share 998 and get 9,000 and up); the worlds are the maps `f01_01` to `f04_01`. The plan is painted from the walking ground: `Ground.says` gives the meaning of a face's 64 bits; squares of a world lie where `Maps.middle` puts them. Units: 8 of the game's a square on a map (3 dots each, 2 on very long ones), 16 on a world (1 dot each). `_dimmed` fills from where one comes in and darkens the rest; floors above each other are one floor to it. An exit stands where the ground names it, else where one comes in by it. *Triggers* are the boxes scripts ask about (`jump_if_inside` and its kin) and figures nobody sees. *names of places* (`Plans.spots`) writes the places of the ten parchment maps on the worlds: `SHEETS` says which maps show which world, a place's name is that of the map whose script sets its flag |
| Script Tools | `scripts.py`. An event is one script of a map with all that its three stages reach in the file, in FFSentinel's words (`Maps.said`, names sure for 64 % of the instructions, likely for 33 %); the 18 routines of `global.script` are a group of their own. Links and Find usage: things, battles of events, maps, flags (bank x 10,000 + number), messages, instructions. Monsters have no scripts; `Ff3NdsAiService` writes out the rule at 020D3A70 with the numbers of each |
| Gallery | `pictures.py`. *Characters*: the 92 heads. *Backgrounds*: every tile map that has its tiles and colours, 93, cut to the 192 lines the console shows; `d01_03` to `d01_05` are named by nothing in the game (searched in all scripts, tables and the program). *Interface*: `Menus.draw` lays a menu's tile maps, words and frames over each other; what the program fills has a dotted outline, and a screen with nothing else shows the places of the hand. Then the cells of the `NCER` files. *Battle effects*: the films of the particles (`ff3_nds_effects.cells`), one picture a part, those of spells and things first; the paths, sizes and colours over time are read but not played. *Tilesets*: every texture of the models once (`nds_textures`), flat; a monster's skin is `fMMM_NNN` (model, monster) or, for the first of its kind, `fMMM` (`monster_parameter.model`, HIGH). No page for monsters: `WITHOUT_MONSTERS` in `registry.py` |
| Saves | `saves.py`, read-only, from the image of the 64 KB chip (`.sav`, or `.dsv` with an emulator's bytes behind; a title of its own, `ff3-nds-save`, known by the word `EUReKa` in a head). Empty places are left out, a game that the program would refuse is named with the reason. Not shown: Mognet's letters |
| Music | `Ff3NdsGame.songs` and `samples` from `nds_sound.Archive`. Where a song plays comes from the parameters of the maps and, marked "(a scene)", from the scripts (`Maps.songs`) |
| Export | Tables, texts, scripts, plans, pictures, music, recordings (`export.py`) |
| Battle Sandbox | `sandbox.py` (no Tk) and `sandbox_tab.py`. `Battle` lays out the battlers (`make_member`, HP from `grown_hp`, monsters from `formation`), takes an `Order` for each member and calls `Fight.turn`; `_fight` makes a `Fight` that tells after each action what changed. Commands come from the job's row (`Tables.commands`), spells from `may_cast`, gear from `may_wear` and `hands_agree`; `outfit` dresses a job from shops (ours, no rule of the game). Draws come from a seed; the game's own pictures draw from the same chance, so no battle here can repeat one at the console |
| The rest of battle | FFSentinel's rules now hold battle whole (a whole action, the fallen, the end of a turn, guests, rewards; `Fight.turn` plays a turn). The pages use: in the Data Browser a monster's two special attacks, *Monsters' special attacks* with the spells of a list, and *Guests* (`npc_parameter`, every field named; `_read` names a row by what the guest does); in the calculator `Rules.turn` (`order_number`, the monster's actions, poison, the guns) and `Rules.rewards` (`drop_chances`, `points_per_action`). |
| Compare | With the PSP version (`RemakeSide` in `ffd/comparison/editions.py`): records and texts by number, maps by the names of their files. With that disc on the card the songs borrow its titles (`Ff3NdsGame.beside`) |
| Not yet | Models (not decoded), effects as they play. The bench that proved the rules (`arm9.py`) stays in FFSentinel; the rules run without it |

`views.py` makes the page classes with `rom_pages.make_pages`. Its page for monsters exists as a class, so taking the family out of `WITHOUT_MONSTERS` in
`registry.py` is what shows it once `pictures.py` fills that kind.

## Final Fantasy III on PSP: what is there

`ffd/titles/ff3psp/`, edition `ff3-psp`, the American disc, known by two of its files. Formats and evidence: FFSentinel's `ff3-psp.md`. The disc holds the data of the Nintendo DS game under the makers'
names, so `Ff3PspGame` is an `Ff3NdsGame` with another reader (`ff3_psp.Game`, whose `Disc` hands the files out under the cartridge's names) and the pages, tables, scripts and plans are that entry's.

| View | State |
| --- | --- |
| Data Browser, Maps, Script Tools | As on Nintendo DS. Six instructions are the disc's own (298 to 303, most of them without a name); the shared scripts have 20 routines, not 18 |
| Text | The disc's nine lists in English, French and Spanish. The texts of all maps are one list. A number that stands twice in the English menus is shown twice: which one the game takes is not known |
| Gallery | `pictures.py`. *Characters*: the 92 heads and one of nobody. *Backgrounds*: the disc's gallery (100 drawings with titles, two more that it does not name), parchment maps, the certificates with their words laid on, names of the makers. *Interface*: signs and windows, and the pieces of the menus put together (`Rssa.compose`). *Battle effects* and *Tilesets*: as on Nintendo DS, the pictures are the disc's own |
| Music | `def`, the songs of the 3D game, and `bit`, those of the Famicom, with titles; ATRAC3plus as it stands, not decoded. 401 short sounds as WAV |
| Compare | With the Nintendo DS version, see there |
| Export | Tables, texts by language, scripts, plans, pictures, songs, sounds |
| Not there | The Battle Sandbox and the Battle Calculator: the program is encrypted, and the rules are proved for the cartridge only. Its numbers are the same, so that entry's pages answer for it (MEDIUM). Saves: none was at hand. Models, the opening film: not decoded |

## Final Fantasy IV on Nintendo DS: what is there

`ffd/titles/ff4nds/`, edition `ff4-nds`, the American cartridge, known by the code `YF4E` and the name `FF4` in its header. Formats and evidence: FFSentinel's `ff4-nds.md` (files, texts, tables),
`ff4-nds-maps.md` (scripts, ways, walking ground), `ff4-nds-media.md` (pictures, drawn maps, menus, sound, effects), `ff4-nds-rules.md` (battle, what monsters do) and `ff4-nds-save.md`. `Ff4NdsGame` is an `Ff3NdsGame` with other readers.

| View | State |
| --- | --- |
| Maps | `maps.py`, `Plans` on that of `ff3nds`. `Frame` says how a map's units become dots. A map with a drawing (`NAVIMAP`, 248) shows it four times as large, a world eight times: the drawing lies in the game's own units (`DrawnMaps.marks`: size, and by how much the marks are moved), so everything stands on it by one sum. The rest are plans of the walking ground. Exits are the ways that scripts lay down as boxes; those that no code comes to are left out. Layers: walking ground (edges that stop), battle zones, squares to walk. Drawings show floors at a slant, the ground is seen from above, so edges reach a little higher (seen, not measured) |
| Script Tools | `scripts.py`: the service of `ff3nds` with other links: ways, scenes (`play_event`, `event_follows`), abilities a script teaches. The monsters' page tells what each does: its plan, the plans that take its place while something is so, its answers to what was just done (`ff4_nds_minds`: four tables, HIGH; 50 of 59 questions equal to the program). Deeds 3000 to 3038 are tricks of one boss each, in FFSentinel's words. A third group, `SCENES`, holds the 76 scripts of `battle_ai.bbd` that run while nobody acts, before or after a deed (`ff4_nds_scenes`: its own 111 instructions, each scene played beside the program with the same outcome, HIGH); in Find usage their instructions count from 1,000 |
| Battle Calculator | `battle.py` (no Tk) asks FFSentinel's `ff4_nds_rules` (`member_at`, `monster_at`, `strike`, `cast`, `mend`, `tried`), whose rules gave the program's own numbers for the same draws, and `ff4_nds_deeds` for commands and time (`commands`, `time`). The box *Spell or thing* offers every thing with the bit for battle: one that casts goes the way of its spell, the others go through `used`. `calculator.py` is the page of `ff3nds` with fields of its own (`MEMBER`, `TARGET`, `_worn`, `_groups`). Levels above 70 also gain by the commands a member has set, which is not counted |
| Data Browser | The 100 tables of FFSentinel's `data/ff4_nds.json`, the main ones first under plain names, then growth and learning by member. Elements, kinds of monster, conditions (two fields of 32 bits) and who may use a thing are shown by the names of their bits, what a thing gives and a keepsake teaches in words. 29 tables `battle_…` are the parts of `battle_parameter.chain`, most of them about looks |
| Text | English first, then French and Spanish; the lists of the main menu are the party's thoughts, by member. `text_files` names each file, its language and its folder for Export. A few maps have a second, older file |
| Gallery | `pictures.py`. *Characters*: the names of the members as they appear. *Backgrounds*: the drawn maps, then every screen that has its tiles; a file without colours takes those of a neighbour in its folder. *Interface*: `Menus.draw`, words and a dotted line round what the program fills, and the cells. *Tilesets*: the textures of the models; a monster's skin is `model` and `skin` of its row |
| Music | Two archives: songs with the titles of the game's music player, sounds. Where a song plays comes from scripts and battles only |
| Saves | `saves.py`, read-only, title `ff4-nds-save`, known by the word `BABil`. A line *shared by all* has Whyt's battles and the best results of the small games. Not shown: Whyt's face |
| Compare | `Ff4RemakeSide`. The cartridge, the PlayStation disc and the Advance version are laid beside it by `Ff4In3dNumbers`, which says their tables under the numbers and field names of the remake (`Side.beside` puts it in their place when the other side is the remake). The pairs are FFSentinel's `data/ff4_editions.json`; its page `ff4-editions.md` says how sure they are and what was found. Chests, shops, chance battles and members by level come from the cartridge's own maps and growth, so the Advance version has no such rows (its chests and shops stand in other tables). Not laid side by side: the numbers of a blow, the power of a spell, what monsters leave |
| Not yet | Models, spoken lines (`.ahx`), two films (`.vx`) |

## Final Fantasy IV: its versions matched, and its game module

Not an edition: three tools of FFSentinel, copied unchanged into `ffd/titles/ffsentinel/tools/` and offered in Advanced > Tool Runner under
**Versions and modules** (`ffd/tools_view/catalog.py`). Evidence: FFSentinel's `ff4-concord.md` and `ff4-module.md`. Snapshot: 2026-12-29.

- **`ff4_concord.py`** with `data/ff4_concord.json`: monsters, items, spells, characters, battles, maps and songs of every version as numbers
  of the Japanese cartridge. `Concord().to(kind, number, version)`, `.back(...)` and `.across(...)` read the stored pairs without any game
  file [HIGH: rebuilt from the files in FFSentinel, 50 pairs]. Songs are paired by `song_match.py` (steps between the notes of a track;
  49 of 51 for Advance, 47 for the remake) [HIGH]. The characters of Advance come out as `Ff4AdvanceSide.MEMBERS`, the list this
  repository carried by hand [HIGH, `tests/test_ff4_concord.py`]. **The Compare view does not use the concordance yet**: its sides keep
  their own pairs; songs, battles and the remake's maps one by one would come from here.
- **`tools/ffd_module.py`** (this repository's own, because Final Fantasy Dimensions is this repository's game): builds the module `ffd`
  from the owner's Android files, beside FFSeraph's sealed rules of the game (owner, 2026-12-29; FFSentinel `docs/modules/ffd.md`). The
  record tables come through `ffd.titles.dimensions.tables` (FFSentinel's schema, a field a column), the maps through
  `ffd.field.map_header.load_map_info`, their walls through `ffd.field.chips` by the rule of `CheckMovePass` (flag 2 before flag 1, else the
  chip's four pass bits) [HIGH: FFSeraph's field answers 1,524,860 steps of the 1,192 maps written alike for the game's map and the module's, its tool
  `seraph_neutral_walls`], the members' sheets as the game has them (walk by `field_anm.dat` entry 1) and 101 more of a member in a job, the game's descriptions through `ffd.text.system_message` (column `help`), the menu's
  hand from the interface sheet (`icons/hand.png`). Its ruleset is named `dimensions`; `ffd` on a card stays
  FFSeraph's own core.
  The table `outfits` says which of the 101 sheets a member wears in a job; a member's seven own numbers are the bytes `ReadStartData` puts at
  +0x3c to +0x4c (`docs/formats/job_progression.md`, 8) [HIGH: FFSeraph's new-game values equal the sealed core's for all 21 characters].
  The table `parties` is what nine named scripts of the first chapter make of the two parties (`LINE_UPS`), run through `ffd.field.party_ops`; the builder stops when one of those scripts is not there.
  **Since 2026-12-30 all maps with what stands on them.** `tools/ffd_module_events.py` runs each event of a map as a new game of its chapter finds it: `ffd.field`'s reference models answer its conditions and commands (common events 0x103 chest, 0x104 another map, 0x101 battle, 0x108 a night at an inn, with their numbers in bank 2), and the run ends at the
  first command that begins a scene. Out of that come `exits`, `people`, `talk` and `chests` in the columns every module shares; what only a scene or a condition of the story reaches has `there` 0. `songs` are the game's Ogg files with the samples that come round out of their own headers. A map's layers that wrap, its levels with their lifts (square flags 0x4, 0x8, 0x800),
  who stands before which layer (0x80, 0x1000), the picture or colour behind, moving chips and layers with a pace go into the map as the format has them since FFSentinel `39ff24e` [HIGH: FFSeraph's `seraph_neutral_walls` answers 3,752,968 steps on every level of 1,647 maps, 1,437 lifts among them, alike for the game and the module; FFSentinel's own reader of the scripts finds the same
  1,180 chests and 4,180 events that lead to another map, claim in its `tools/verify.py`]. Not in it: scenes, shops, what changes with the story; squares that hurt, hide or let one wade; the sky in the distance of 28 maps.
- **`tools/ffd_module_vectors.py`**: `--program OUT` writes `tests/fixtures/job_oracle_vectors.json` and, of `menu_ability_vectors.json`, `menu_equip_vectors.json`, `battle_oracle_vectors.json`, `menu_use_vectors.json`, `field_party_vectors.json`, `field_side_vectors.json` and `field_pdata_vectors.json`, what is about the cells, what is worn, magic, what is used and the parties with their bags
  (the original program's answers) as lines of numbers for FFSeraph's `seraph_neutral_ffd_tests`; `MODULE --out OUT` asks `ffd.jobs.progression`, `ffd.jobs.passives`, `ffd.menus.ability`, `ffd.menus.equip`, `ffd.menus.use`, `ffd.field.party_ops` and `ffd.field.party_data_ops` about a module's own tables; `--example FOLDER --like MODULE` writes a
  small module with made-up tables and names (its map and pictures lent by FFSentinel's example).
- **`tools/ff7_module.py`** (this repository's own, because it draws with the Record Keeper reader): builds the module `ff7` from the
  owner's Record Keeper dump by FFSentinel's recipe `data/ff7_module_recipe.json` (copied unchanged): the maps the recipe names with their
  sheets of tiles and hand-written walls, the nine heroes' sheets (through `ffd/titles/ffrk/port.py`, which makes Dimensions' own layout; a hero who cannot turn round gets the battle figure for the walk), the tables `figures` and
  `characters`, then checked and packed by `module_check.py` [HIGH: the first map and both figures built on the dump 2026-12-29 and
  walked in FFSeraph's branch `modules`; `tests/test_ffrk.py` builds a made-up one]. From `--disc` come the game's own tables, which the
  module's rules read (FFSentinel's `data/module_providers.json` lists the columns; `module_check.py` refuses a module without them),
  each a table of the kernel or of the main program under the name and with the columns of FFSentinel's schema (`ff7_module_tables.py`,
  copied unchanged), and two tables of characters' records, each of the nine as they join (the disc's menu of names) and the nine places of a
  new game (the kernel), the rest of what a new game begins with, the bag as a table of its own, and the game's own look of the menus (the table `look`; the window's frame and the hand in `icons/`) and its menu's sounds (the table `menu_sounds`; `sounds/`, played by the game's own sound program through `ff7_sound.py` and `spu.py`): 22 tables with 805 rows, read alike by FFSentinel's and FFSeraph's readers [HIGH: built on the owner's disc 2026-12-29; test with `FFRK_DATA` and
  `FF7_PSX_DISC`]. Since 2026-12-29 also what lies outside the kernel: the limit breaks, the 80 shops with the
  place whose script opens each, prices, 344 named monsters, their 696 attacks, the 1,024 battles and all battle scripts [HIGH: every copy a scene holds equals the row].
  **What a battle shows** (2026-12-30): the recipe's `monsters` (a picture of the dump for every monster of a name) and `backdrops` (a ground of battle for each
  place battles are fought at) become `monsters/`, `backdrops/` and the tables `monster_pictures` and `backdrops`; `battle_pictures` does so for any recipe that has them.
  **The bombing mission** (2026-12-30): five maps of the dump with walls, `front` (who stands before what is painted over them) and ways set by hand beside the fields of the disc [MEDIUM for the squares, HIGH that the fields are joined so], three people with their lines,
  four finds, four waiting fights, the battles by chance of each field (`encounters`, by `ff7_encounters.py`) and four songs: 44 tables with 5,055 rows [HIGH: built on the owner's files, walked from the platform to the Guard Scorpion in FFSeraph's branch `modules`].
  A chest of the dump lies in one picture with others or in files of its own (`loose`), is 32 or 16 dots wide (16: every dot four times); what is no chest is drawn here (`more`, a ball of light for Materia).
- **`tools/ff8_module.py`**: the same for Final Fantasy VIII, by FFSentinel's recipe `data/ff8_module_recipe.json`; it calls `tools/ff7_module.py`'s `build` with the reader of its own disc and
  `ff8_module_tables.py` (copied unchanged). Four maps, eleven figures (Laguna, Kiros and Ward never turn round in Record Keeper: their sheets show the side), 39 tables with 1,696 rows (among them `maps` and `exits`: the ways between the four places, as the game's fields have them; `refining`, `cards`, `shops`, `remodel`, `magazines`: what its menus make and trade), `icons/` with frame, hand and
  the ground of the windows, five sounds [HIGH: built on the owner's dump and disc 2026-12-29, walked in FFSeraph's branch `modules`; `tests/test_ffrk.py` builds a made-up one, and the whole one with `FFRK_DATA`
  and `FF8_PSX_DISC`]. That the four maps are the fields they are named after was found by eye, side by side with the game's own [MEDIUM].
- **`tools/ff9_module.py`**: the same for Final Fantasy IX, by FFSentinel's recipe `data/ff9_module_recipe.json` and `ff9_module_tables.py` (copied unchanged). Eleven maps: the Evil Forest (fields 250, 251, 253, 256, 257), the
  Ice Cavern (301, 302, 304) and Dali's underground (403, 404, 405), each laid beside the game's own picture with its walking ground and the regions of its script [HIGH]; where the dump has no picture of the fields between, one way leads on, and the recipe's `over` names them; of Dali above ground it has nothing), twelve figures (Quina, Eiko and Amarant never turn round in Record Keeper; Cinna and Blank are no
  heroes there and come from its theatre, told by eye [MEDIUM]; Mog of VI stands in for the moogle of the spring, from the side only: his face and back are black shapes in the dump), 34 tables with 2,616 rows (since 2026-12-30 shops and synthesis, `shop_names` from the recipe; `people`, `talk` and `chests` from the scripts of the fields on disc 1; `songs`: eight, played by the game's own sound program, FFSentinel's `spu.py` and `spu_song.py`, some two minutes; Ogg where `ffmpeg` is on the machine, else WAV), a sheet with a closed and an opened chest behind the maps that have one (`chest_sheet` in `tools/ff7_module.py`: 32 x 32 dots of the dump, taken dot for dot), two looks with a pattern in the windows, five sounds [HIGH: built on the owner's dump and disc 2026-12-30, walked in FFSeraph's branch
  `modules`; `tests/test_ffrk.py` builds a made-up one, and the whole one with `FFRK_DATA` and `FF9_PSX_DISC`].
  Since 30 December also battles: `ff9_module_battles.py` reads those of the disc with monsters, attacks, scripts and lines, `ff9_encounters.py` what the scripts of the fields let come; the recipe names the fights that wait, the pictures of monsters (one of them may be a figure of the party, turned round) and the grounds.
- **`module_pictures.py`** (copied unchanged): the one layout of a character's sheet that every builder writes (Dimensions': 256 x 512, cells of 48; twice that for who does not fit), and the layers of a Super Famicom or Advance map in the order the
  picture chip lays them [HIGH: FFSentinel `docs/modules/format.md`].
- **`ff4_module.py`**: the recipe of the module `ff4` (`--plan`) and its builder: 11 tables with 3,364 rows, 362 monster pictures, faces,
  figures, 22 grounds of battle and 69 songs as MIDI from Final Fantasy IV Advance, checked by `module_check.py` [HIGH, with
  `FF4_GBA_ROM`]. Maps, scenes and texts wait for their forms in the module format; nothing of FFSeraph reads the module yet [open].
  **`--look psp`** builds the second module the owner chose, `ff4-psp`: the same tables, 348 pictures of monsters and 153 songs (both sets)
  from the PSP disc, whose own tables lie in an encrypted program and are not read [HIGH, with `FF4_PSP_FOLDER`; Ogg needs `ffmpeg`].
  Both looks build their **maps** in the module's map form (495 and 423), with walking figures of the members [HIGH: drawn again dot for
  dot; `ff4_module.py --check` has six lines for Advance now].
- **`ff4_events.py`** adds the kinds `messages` and `events` to the concordance: the cartridge's messages in WonderSwan Color by their
  letters (1,292 of 1,340), in Advance through the scripts (1,141) and on the PSP disc (1,118; `between` holds all 1,192 pairs of scripts
  and 2,653 of texts of Advance and PSP) [HIGH]; 177 of 235 scenes in Advance's scripts, a script playing several (`groups`) [MEDIUM];
  31 shops by their wares. Both modules carry `texts`. (FFSentinel `5c3f220`; the numbers of this bullet were 1,141, 1,118 and 93 before.)
- **`module_check.py`** with `data/module_providers.json`: the format `module/1` (FFSentinel `docs/modules/format.md`).

The built module is the user's game and stays out of every repository: the builder refuses a folder inside one.

**Final Fantasy V** has the same kind of concordance (`ff5_concord.py`, `data/ff5_concord.json`, FFSentinel's `ff5-concord.md`): ten kinds of
numbers of the RPGe cartridge, the PlayStation disc and Advance as numbers of the Japanese cartridge; events by the program's own table
[HIGH]. Android is in it for monsters (all 384, by their values; bosses 33 higher) [HIGH], battles (all 512 one higher, holding the same monsters) [HIGH],
jobs [HIGH], items (215 of 256) and magic (202 of 256), both by Japanese name [MEDIUM], and messages (1,633 of 2,038, through Advance's English
words) [MEDIUM]; its maps lie on the cartridge's by the tile numbers Android keeps as chip numbers (449 of 582, an offset each; 176 of 177 chests on the same square
hold the partner item) [HIGH]; 590 of 1,928 events, 56 of 64 shops and 29 of 72 songs follow from the paired maps [MEDIUM].

**Songs of the game modules** (2026-12-30; `module_songs.py`, `module_songs_play.py`, `psx_songs.py`, FFSentinel's `docs/modules/format.md`, "Songs on the maps"; Tool Runner `ffsentinel:module-songs`, `ffsentinel:module-songs-play`): a map says which song plays, the
table `songs` which file it is and from which sample to which it comes round. The songs of VII (93), VIII (98) and IX (57 on disc 1) are played by the game's own sound program on the bench into a model of the chip with its echo; a song goes round where all its tracks
stand as they stood once before [HIGH for the program and the round; the chip is a model]. A few songs of VIII have tracks whose lengths do not fit each other: they close where most of them meet [MEDIUM]. I, II and III for the Famicom play by their routines as written again, Dimensions
by its own files. The modules of IV, V and VI for Advance have notes and no sound so far.

**People and chests of the game modules** (2026-12-30; `module_people.py`, FFSentinel's `docs/modules/format.md`, "People and chests"; Tool Runner `ffsentinel:module-people`): who stands on each map in a new game, whether they stand in the way, walk about
and how fast, what they say, over how many closed squares they are heard (a counter), and what the chests hold. The six Pixel Remasters have them out of their entity files, scripts and program [HIGH; how those stand who do not walk about: MEDIUM]; I to III (Famicom), V (Android)
and VI (Advance) out of theirs as well [HIGH; in V, who is left out because they wait in a corner for a scene: MEDIUM]; what a story changes is
not in them.

**Saved games of the game modules** (2026-12-29; `module_save.py`, FFSentinel's `docs/modules/format.md`, "Saved games"; Tool Runner `ffsentinel:module-save`):
a second reader of the files FFSeraph's module program writes, beside FFSeraph's own [HIGH: six kept files read to the last byte, damaged ones refused].

**Doors of the game modules** (2026-12-29; `module_ways.py`, FFSentinel's `docs/modules/format.md`, "Ways between maps"; Tool Runner, *Where the doors of a game module lead*): the table `exits` of a module says in the same columns for every game which square leads where, what leads back and what is not there in a new game. Written by the builders of I, II, III (Famicom), V (Android), VI (Advance) and the Pixel Remasters; the modules of IV and of V (Advance) have no exits yet [HIGH: FFSeraph stands where the reference stands on routes of up to 20,000 steps in all eleven].

**Final Fantasy and Final Fantasy II as game modules** (`ff1_module.py`, `ff2_module.py`, FFSentinel's `ff1-module.md` and `ff2-module.md`): `ff1-famicom` and `ff2-famicom`, built from the Famicom cartridges, a column `later` with the number of the
later versions [HIGH: built, the format's checker passes, maps redrawn dot for dot, both walked in FFSeraph on Linux; not run on Windows]. Both have their world as a map. Walls by what a square does; witnesses not used for them: 681 of 682 and 1,209 of 1,211
exits, 241 of 241 and 234 of 235 chests can be reached. Fields filled from the Sources page: the Japanese and the American cartridge and *Dawn of Souls*. Tests: `TestModulesOfIAndII` (with `FF_ANALYSIS_ROOT`). `ff1-pixel` and `ff2-pixel` are the same games from
the Pixel Remasters. Open: scenes, a map that goes round, sound, FFSeraph's providers for both rulesets.

**Final Fantasy III as a game module** (`ff3_module.py`, FFSentinel's `ff3-module.md`): `ff3-famicom`, built from the Famicom cartridge, the remake's numbers in a column beside [HIGH: built, checker
passes, walked in FFSeraph on Linux with its six provider names added]. Walls by the program's rule of a step [HIGH for the rule; the two heights of a map are left out]. Since 2026-12-30 with the four worlds as maps 512 to 515, who may cross a square as
the program says it [HIGH: 4,096 cases equal on the bench], and ways that a scene leads. Test: `TestModuleOfIII`
(needs `FF3_NES_ROM`). **The builders of IV, V, VI and III write the card FFSeraph reads and maps with squares of 32 dots**; the Tool Runner fills their fields from the Sources page
(`Tool.sources`, `forms.source_value`) and from the Modules folder of *Your files*.

**Final Fantasy and Final Fantasy II: their versions matched** (`ff1_concord.py`, `ff2_concord.py` with a JSON each, FFSentinel's `ff1-concord.md` and `ff2-concord.md`): the leads are the Japanese Famicom cartridges (the first game's Rev 0A).
Of the first, the other cartridges and MSX2 keep every number and everything from the WonderSwan Color on keeps the WonderSwan Color's [HIGH]: maps, shops and chests by what they hold, 178 of 182 persons by what they say and do, songs by melody. Of the
second, monsters, things, spells, battles, shops and chests keep the Famicom's number to the end but for two tomes put in on Android and PSP [HIGH]; maps, scripts, later lines and songs were counted anew: 255 of 257 maps, 206 of 215 persons, 22 of 26 scenes, 25 of 30
songs. PSP's closed programs are lent the tables of the 3DS (I) and Android (II) versions [MEDIUM]. A later version is rebuilt only together with the WonderSwan Color, through which it is told; `--check` names what it rebuilt. Test: `TestTheFirstTwo` (needs no game file;
with `FF_ANALYSIS_ROOT` it rebuilds every pair). So I to VI each have one concordance; Compare does not read them yet.

**Final Fantasy III: its versions matched** (`ff3_concord.py`, `ff3_concord.json`, FFSentinel's `ff3-concord.md`): the lead is the Japanese Famicom cartridge. The fan translation keeps every number [HIGH:
compared row for row]. The 3D remake (DS, PSP) is another game on the same story: battles by the kinds of monsters, shops by place and goods [HIGH], maps by what they hold and by their doors
[MEDIUM; songs and monsters agree as outside witnesses], chests, songs by melody, scenes by their deeds [MEDIUM]. Messages are not paired. Test: `TestFinalFantasyIII` (needs no game file).

**Final Fantasy VI: its versions matched** (`ff6_concord.py`, `ff6_concord.json`, FFSentinel's `ff6-concord.md`): every version keeps the Japanese cartridge's numbers [HIGH: every row
compared]; an event is told by its place in the script area, which the PlayStation disc and Advance keep and the American cartridge moves by ten bytes after the 58th start. Android
is read from the ROM inside its archive (taken out beside it) as its program corrects it at the start: Advance but for 49 script commands, four battles and one monster [HIGH].
What stands on the maps (people, triggers, exits, chests) is four more kinds: the same on the American cartridge and the disc; Advance keeps every person and chest, changes 116
triggers and adds its own [HIGH: every record compared]. Tests: `TestFinalFantasyVI`.

**Final Fantasy VI as a game module** (`ff6_module.py`, FFSentinel's `ff6-module.md`): `ff6-advance`, built from Advance alone [HIGH: built, checker passes]. Walls from the tile
properties [MEDIUM: three witnesses; height and bridges are read and not in the module yet]. Since 2026-12-30 with the World of Balance and the World of Ruin as maps 0 and 1 [HIGH: walls by the bit the program asks on foot],
ways that a script leads and slanted stairs one can walk. Android's look, scenes, battle grounds, chocobos and the airship are open. Test: `TestModuleOfVI` (needs
`FF6_GBA_ROM`).

**Final Fantasy V as a game module** (`ff5_module.py`, `ff5_android_module.py`; FFSentinel's `ff5-module.md`). The module of Android comes first (owner, 2026-12-29): `ff5-android` is
built from Android alone, under Android's numbers, with its maps as they are (they are maps of a module already), its pictures, Ogg songs and twelve languages [HIGH: built, checker
passes]. **Its walls are read**: Android walks on quarters of a square, each chip with four (directions open, kind) pairs; kind 1 is closed [HIGH where, `IsPassMoveEnable`; MEDIUM
meaning: 1,063 of 1,166 people one talks to stand on squares the rule leaves free]. `ff5-advance` is the same game from Advance, with walls out of the game's own tile
properties on all 541 maps [HIGH: the program's rule for a step, C0/1658], people, chests and doors (`ff5_people.py`); `ff4-advance` and `ff4-psp` have theirs from `ff4_people.py`. The module of Android also carries the people, exits, chests and fights of its maps as tables, a monster's picture and a song's title
[HIGH: read from the library and looked at]. Scenes are converted in neither [open]. Tests: `TestModuleOfV` (needs `FF5_GBA_ROM`) and `TestModuleOfAndroidV` (needs `FF5_ANDROID_FOLDER`).

## Final Fantasy IV on the WonderSwan Color: what is there

`ffd/titles/ff4wsc/`, edition `ff4-wsc`, one cartridge (Japan), known by its check sum. Formats and evidence: FFSentinel's `ff4-wsc.md`.

| View | State |
| --- | --- |
| Maps | 347 maps under the numbers of the cartridge's table and three worlds (1000 to 1002 here), with doors, chests, people and the script that runs with the map. Names come from the cartridge's list of 122 places, as doors and entrances give them; a floor or room gets the place it lies in before it |
| Data Browser | Monsters (five tables of the schema joined), formations, encounters of maps and worlds, items with what they do as equipment, spells, members at the start, levels, spells known and learnt, shops, chests, map headers. Fields keep the names of the schema; bits are not named yet |
| Script Tools | Every script of a map and every monster's script and answer, in the words of the schema, each with all parts it can go on to; Find usage for things, flags, texts and commands |
| Gallery | 151 figures under the developers' names, 17 party sheets, 50 portraits, 224 monsters, 21 battle backgrounds, tiles of 27 looks, three worlds, 64 sheets of tiles of attacks |
| Text | 1,541 texts, 251 battle messages, names of monsters, items, spells and places |
| Music | 207 songs and sounds as MIDI, 106 waves as WAV |
| Export | Tables, text, scripts, pictures, maps, music, waves |
| Not yet | Compare (the reader can already set it beside Advance; no `Side` yet), names of members, bits by name, effects as they play, saves |

## Final Fantasy IV on SNES: what is there

One edition for the Japanese cartridge, Easy Type and both American versions; the Maps page names the one that is loaded. They number everything alike,
so Compare pairs them by number. Which tables moved, and everything that differs, is in FFSentinel's `ff4-snes-editions.md`.

| View | State |
| --- | --- |
| Data Browser | Monsters with drops, script sets and what they answer, 512 formations with places, song and reward, encounters by map and by square of a world, items, spells and other actions with their effect in words, commands, members with equipment, spells learned, levels, shops and inns with their places, chests, who may use what, elements and statuses, map headers |
| Maps | 384 maps with both layers and the colour arithmetic of the original, the three worlds (numbers 1000 to 1002 inside, no number on the page). Exits, triggers, people and chests can be marked, and lead to maps, scripts and tables. First frame of animated tiles, no scrolling background |
| Script Tools | All 256 event scripts, by map with the flags that people and points ask for and the messages they say, and by number; every monster script with its conditions and messages, those of the last maps on the Moon from their own bank. No interpreter |
| Gallery | Members and people in whole poses, the party in battle with Pig, Mini, Frog, Golbez and Anna, portraits, vehicles; monsters and the other pictures their scripts change to; tilesets with each palette in use; battle backgrounds; frames of spells and attacks, summoned figures, weapons |
| Effect Player | 306 spells, summons, attacks, weapons, items and commands, played by the cartridge's own battle program (below) against the monsters and on the background you choose |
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
| Effect Player | The shows of the SNES cartridge under the names of the disc, when the cartridge is loaded too |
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
| Effect Player | 620 effects of battle and field (`btlefc_sp.dat`), named by what plays them, with the colours of variants and the weapon of choice |
| Not yet | Animation, Save Editor, Battle Sandbox, Ports |

## Final Fantasy V on SNES, Advance and PlayStation: what is there

| View | State |
| --- | --- |
| Data Browser | Monsters with steals, drops and Control actions, formations, encounters by map and world area, set battles, items and equipment, spells, jobs with what they learn, shops, chests, levels, map headers |
| Maps | 512 maps (Advance 547) with layers, priorities and colour arithmetic of the original; five world maps at half size. Exits, triggers, people and chests can be marked, and lead to maps, events and tables. First frame of animated tiles only |
| Script Tools | Every event script in words with its texts and names, by map (with the conditions of people and triggers) and by number; every monster script. No interpreter |
| Gallery | Party in all jobs, as Mini and as Frog, in whole poses, field sprites with names, monsters, tilesets as maps use them, battle backgrounds, frames of battle animations; portraits on Advance |
| Effect Player | 504 spells, summons, attacks, weapons, items and commands, played by the cartridge's own battle program (below) against the monsters and on the background you choose. PlayStation and Advance borrow them from the cartridge |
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
| Effect Player | 390 spells, summons, attacks, weapons, items and commands, played by the cartridge's own battle program (below) against the monsters and on the background you choose. PlayStation and Advance borrow them from the cartridge; Android's are films, in the Gallery |
| Text | Dialogue, battle texts, descriptions, names. Codes the game replaces are shown as `<13>` |
| Music | SNES: 85 songs and an unused one as MIDI, 63 samples as WAV. Advance: 93 songs and 271 sound effects as MIDI, 250 samples as WAV. PlayStation: 80 songs as MIDI, 3 recordings, 87 samples and 72 recorded sound effects as WAV |
| Export | Tables, text, scripts, pictures, maps with their objects, music, samples |
| Not yet | Save Editor (needs real saves), battle |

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

## Final Fantasy VII on PlayStation: what is there

`ffd/titles/ff7psx/`, edition `ff7-psx`, one to three discs (`.chd`, USA), each known by its program (`SCUS_941.63`, `.64`, `.65`) and with a field of its own on the Sources page (`ff7-psx`, `ff7-psx:2`, `ff7-psx:3`). The discs hold the same files in the same
places but for their films, a picture that is broken on disc 1, and Super Nova, which is only on disc 3 (HIGH, compared by hash). So any disc opens the game, and of several `game_of` reads the last one. Places are painted pictures
with a floor of triangles under them, figures and worlds are polygons; the shared pages show both, with these differences:

| View | State |
| --- | --- |
| Maps | 703 fields and three worlds (land, under water, snow). A field's marks are its doors, people, finds and triggers, put on the picture through the field's own camera; a find whose giver stands nowhere is listed as "no place". Two boxes draw into the picture itself: *People as figures* (each person where the script that runs at once puts them, as a figure in its first frame, turned to its facing, behind the nearer parts of the picture; those hidden at first are left out) and *Floor* (the edges of its triangles); medium sure, see FFSentinel's `ff7-psx-field.md`, "A scene". The file of field 778's picture (`tunnel_6`) has a hole on disc 1; it is shown from `tunnel_4`, the same file on discs 2 and 3. The worlds are drawn from above at a quarter of their size; their marks are pieces of land that start a script The list *Story* shows a field at any point of the story: a new game and every number of the progress its scripts compare; people and the pieces of the picture are what the scripts that run at once make of it then (Cloud alone in the party, other saved numbers zero) |
| Script Tools | All field, world and battle scripts in words. Usage finds every script that gives an item, begins a battle, opens a shop or leads to a field. Listing only: there is no stepper |
| Data Browser | 21 tables with links: monsters, battles, attacks, limits, items, Materia, shops and who opens them, finds, levels, fields, what one meets on the world map, shows and who uses them, prizes of the chocobo races. Names of unused test monsters are Japanese bytes in the American letters and look odd |
| Characters, Monsters | Every figure standing (motion 0, first frame), 256 × 256: 5,465 of the fields, 39 of the world map, 20 of battle, each of the 128 weapons in the hands of its owner, 370 monsters |
| Animation | Every motion of every figure plays, turned to any side with the mouse; size, speed, single frames, save as picture or animated PNG with a clear ground. 15 frames a second for fighters and 30 for the fields are taken from how it looks (MEDIUM). What the scripts of a fight do around a motion (steps, jumps, cameras) is seen in the Effect Player |
| Backgrounds | 87 grounds of battle; three more are bare |
| Battle effects | The picture sheets of 278 shows; with disc 3 the 11 of Super Nova too |
| Effect Player | Magic, summons, enemy skills, limits, items, the plain attack and the opponents' attacks of every battle, [shown by the disc's own battle program](#battles-played-by-a-disc) with its figures and its camera. Super Nova (battles 924 and 926) needs disc 3; without it the page says so (`StagedShows.lacks`) |
| Interface | Portraits, letters, window, pictures of the small games |
| Text | Dialogue of all fields, names and help, battle texts, world, menus |
| Music | 93 songs and 721 sounds as MIDI, 99 instruments as WAV |
| Not yet | Compare (one edition only), Saves, films |

`Game.kept(key, make, last=n)` of the reader bounds what stays in memory: a console's picture memory takes about 5 MB in Python, and there is one for each of the 5,900 figures. Exporting all
pictures takes some minutes and stays under 400 MB. Retail tests: `FF7_PSX_DISC` (`tests/test_ff7_psx.py`; the other discs are found beside it by their names). Formats and evidence: FFSentinel's `ff7-psx*.md`.

## Final Fantasy VIII on PlayStation: what is there

`ffd/titles/ff8psx/`, edition `ff8-psx`, one to four discs (`.chd`, USA), each known by its program and its `FF8DISCn.IMG` and with a field of its own on the Sources page (`ff8-psx`, `ff8-psx:2` to `:4`).
Programs, menus, battles, the world, sounds and cards are the same on all four, so any disc opens the game; the fields of all loaded discs stand in one list (875 with the four; a field that
several discs hold is the same on each), those of the lowest disc first. The discs have no folders: their own lists name every file by a number. Places are painted pictures with a walking ground of triangles under them; figures are polygons with bones. What FFSentinel has decoded
by 2026-12-29 (fields, their scripts, pictures and figures; the kernel; monsters and battles), with these pages:

| View | State |
| --- | --- |
| Maps | The world from above (1,024 × 768: its land with every polygon in its own picture, as the world map's program paints it), in each of the five states of the world (the list *Story*; other segments stand in, by the program's lists). Its marks: 53 doorways into fields, each with its span of progress and field, the draw points that count in the state with their spells, and the figures, vehicles and objects that stand there with their spans of progress; its notes: what one meets in each region on each kind of ground. Then 875 fields (303 of them on disc 1), with the discs each stands on; the layer *Particles* draws flames, smoke and sparkles two seconds after the field is first shown: the sources that burn on entering, or, where none does, those a later script lights (141 fields have some); *Play* lets them fly (`map_motion`: `ff8_particles.Show` round by round, painted over the finished picture by `ff8_background.Background.touched`); a way out to a number below 72 leads to the world. Marks of a field: the ways out of part 0 (with the field they lead to) and the figures that the scripts place in a new game. Two boxes draw into the picture: *People as figures* (each figure where its first two scripts put it with the story's progress at 0, in the first frame of its standing motion, turned to its facing, behind the nearer tiles, and the first character of the cast at the first way in) and *Floor* (the edges of the walking ground through the field's first view). A list *Story* above the map chooses the point of the story: a new game, or any number the field's scripts compare the progress of the story with (the 16 bits at 256 of the saved numbers); people, marks and the drawn figures follow it. Medium sure for who is there and for depth; see FFSentinel's `ff8-psx-field.md`, "A scene" |
| Script Tools | The world map's four parts of scripts (154, conditions and commands line by line), linked to fields and battles. Every script of every entity of a field in words (336 of the 376 commands have a name; the others show their number), linked to the fields they lead to; Usage finds every script that leads to a field. What each monster does in battle, five scripts each. Listing only: there is no stepper |
| Data Browser | From the menus: shops, prices and uses of the items, parts of weapons, refining, places, the 110 cards and who plays where, SeeD tests with answers, Information, Angelo's tricks, a new game. The 30 tables of the kernel as FFSentinel's schema names them (367 of 389 fields named; bits in words, lists as bytes), 143 monsters (their numbers at levels 1 and 100, what can be drawn at the first stage) linked to the battles they stand in, the battles with their marks, and the fields with the numbers of the story's progress they ask about and set |
| Characters | The 71 shared bodies of the cast and each named figure of the fields once, painted from their polygons in their first frame, 256 × 256, 52 of the shared bodies with the name of the character whose part the scripts give them; the party in battle (17 bodies in their costumes, then with each of 27 weapons in hand; the weapons alone too); the seven figures that walk the world and its 33 vehicles and items |
| Monsters | 143 monsters, painted from their polygons in the first frame of their first motion; the same picture stands beside the record in the Data Browser |
| Animation | Every motion plays: the party in battle with or without a weapon (15 frames a second, by how it looks), monsters, the world's figures, and each figure of a field with the motions it has there (30 a second, read from the program). Turn and tilt with the mouse; the rest as for Final Fantasy VII, whose page it shares. What scripts do around a motion (steps, pace, parts of a motion) is not played |
| Effect Player | Magic, Guardian Forces, limits (Renzokuken and its four finishing blows, Duel, Shot, Slot's own spells, Combine, the guests': what chance and the player's buttons decide is chosen in the list), items, blue magic, commands, the plain attack and the opponents' attacks of every battle, [shown by the disc's own battle program](#battles-played-by-a-disc), with names, HP and numbers of damage if you tick them |
| Text | The menus' texts, Information, the SeeD tests, tutorials and magazines, refining, places; the dialogue of the fields, the world map's 151 texts and the names and help lines of the kernel's tables, monsters' names |
| Music | 98 songs as MIDI, with where scripts load them by number; 6,044 waves as WAV; the game's 146 sounds as MIDI. The fields' own sounds are read in FFSentinel, not listed here |
| Extract | Tables, text, scripts, pictures, maps |
| Card Table | Triple Triad against any of the opponents of the loaded fields, with his depth, mind and levels from the script (command 13Ah). `titles/card_table.py` is the page, `card_game.py` of each game its rules; the opponent's search is FFSentinel's `ff8_cards.Mind`, equal to the program move for move. **His region's rules** are taken from FFSentinel's `ff8_card_rules.Rules` (22 scripts that 169 fields share; equal on 3,000 random cases): they mix with those of the region played in before, spread or are abolished after a game, for as long as the page is open. He may hold the rare cards that are his when a new game begins. Not there: the Queen's moves from region to region, cards kept from game to game |
| Backgrounds | The 163 grounds of battle, painted from their polygons with their sky, 480 × 336; the place of the eye is FFSentinel's choice (the ways of the game's camera are not read). A battle's ground stands beside its record in the Data Browser |
| Interface | Portraits of the characters, their companions and the sixteen GFs, the 110 cards and their back, and the 38 pictures of the menus' file |

Not there yet: the windows of the menus as the game draws them, the shows of battle, saved games, the films and the ending; other saved numbers than the progress of the story (single events, who is in the party) are taken as in a new game. Retail tests: `FF8_PSX_DISC` (`tests/test_ff8_psx.py`; the other discs are found beside it by their names). Formats and evidence:
FFSentinel's `docs/games/ff8-psx*.md`.

## Final Fantasy IX on PlayStation: what is there

`ffd/titles/ff9psx/`, edition `ff9-psx`, one to four discs (`.chd`, USA), each known by its program (`SLUS_012.51`, `.95`, `.96`, `.97`) and `FF9.IMG` and with a field of its own on the Sources page (`ff9-psx`, `ff9-psx:2` to `:4`).
Programs, tables, menus and cards are the same on all four; fields, battles, songs and figures differ, so what the loaded discs hold stands in one list (222 fields on disc 1, 818 with the four). Discs 1 to 3 hold one world map, disc 4 another.
Files have no names; fields do, 388 different ones, and the pages use them. FFSentinel's `ff9_psx.Slow` reads only the sectors a page needs, which is why all four discs open in half a second.

| View | State |
| --- | --- |
| Maps | The world from above (960 × 800; every face in its own picture) at 13 points of the story: the land takes its second form in places, the mist goes and comes back, another script begins, the last disc's map counts. Marks: the places that lead into fields, by the script of that point; what a chocobo digs up (24 chocographs, five cracks, four bubbles) as chests; notes: whom one meets, by zone, ground and mist, with the chances. 818 fields with their picture in layers, marks for ways out (with the entrance), regions that do something, people (who they are when a character's body is worn) and what is handed out; layers *People as figures* and *Walking ground*. *Story* has the points a field's scripts ask about. People stand where thirty rounds of the scripts put them |
| Script Tools | Fields, the world's scripts (9000 to 9012) and the script of every battle, command by command, with links to maps, battles, items, key items, cards and card players. Usage goes through every script once (some 16 seconds with four discs). There is no stepper |
| Data Browser | The 22 tables of the programs as FFSentinel's schema names them, and ten made from other files: monsters (what they leave, what can be stolen, their card, weak points) linked to their battles, battles with each group's chance, fields with songs and discs, the cards, their players and hands, the titles of a collector, battles on the world map, a chocobo's finds there, ways of travel |
| Characters | The ten bodies of the characters, each other body of the fields once with the first field it stands in, the party in battle (33 sets), the weapons, the 17 figures of the world, 256 × 256 |
| Monsters | 182 bodies with the names of those who wear them; the same picture stands beside the record in the Data Browser |
| Backgrounds | The 178 grounds of battle and the 562 battles as they begin, 640 × 448; the place of the eye is FFSentinel's choice |
| Interface | The hundred cards and the pictures of the menus |
| Animation | Every motion plays, 15 frames a second in battle, 20 on the world, 30 in fields: that is how often each program goes round (`800A8D10`, `800A8B50`, `800A81D4`) |
| Text | Dialogue of the fields by list, texts of battles, menus and small games, names and help lines |
| Music | 113 songs and 1,060 sounds as MIDI, 470 sets of waves and 107 long waves as WAV; each song with the fields that name it |
| Extract | Tables, text, scripts, pictures, maps |
| Card Table | Tetra Master against any of the 128 opponents, by FFSentinel's `ff9_cards.py`: his hand by its chances, blocks, battles, and his way to choose a square |

Not there yet: the shows of battle, the windows of the menus, the smaller games (blackjack, chocographs), saved games, the films. Retail tests: `FF9_PSX_DISC` (`tests/test_ff9_psx.py`; the other discs
are found beside it by their names). Formats and evidence: FFSentinel's `docs/games/ff9-psx*.md`.

## The six Pixel Remasters: what is there

`ffd/titles/pixel/`, editions `ff1-pr` to `ff6-pr`, each under the title of its game beside the older versions. One package serves all six: they share one engine (Unity, IL2CPP), the same 91 tables and one
script language. The file is a **folder**: the one Steam installed (`FINAL FANTASY IV PR`, known by its `..._Data/StreamingAssets/aa/catalog.json`; the `.exe` in it works too). A second, optional field
(`ff1-pr-android` to `ff6-pr-android`) takes an unpacked package of the Android version, known by its manifest; it has no pages and is the other side on the Compare page. Accepted decisions (owner, 2026-12-25): one entry per
game, Steam is the reference, Android the launch version; all six are taken forward together.

The readers are FFSentinel's `pr_bundle`, `pr_meta`, `pr_game`, `pr_media`, `pr_textures`, `pr_sound`, `pr_save` and `pr_concord` (standard library), copied by `tools/ffsentinel_sync.py`; the meanings come from its `data/pr_commands.json` (232 script commands),
`data/pr_syscalls.json` (the 1,020 routines behind `SysCall`) and `data/pr_columns.json` (943 columns, 78 functions of battle). FFOracle adds no reading of its own. HIGH unless a row says otherwise; evidence: FFSentinel's `docs/games/pr-engine.md`, `pr-scripts.md`, `pr-tables.md`.

| View | State |
| --- | --- |
| Maps | Every floor (128, 347, 354, 358, 641, 634), under its number in the game's table `map`; a floor without a row gets a number behind the last. Drawn dot for dot from its layers of squares; worlds at full size. Marks: ways to other floors, people, chests, and what starts something (events, doors, save points, arrival points). Things that only shape the picture or the way are counted in the notes. Water, the sea of a world, far and near grounds and the colour behind everything are drawn as the game does (`moving.py`, the numpy twin of FFSentinel's `pr_moving.py`; HIGH for the formulas, MEDIUM for where a far ground lies, since that depends on the camera), and *Play* moves them, 15 pictures a second at most. Floors above 8,192 squares are painted only where the page looks (`View`). **Not drawn:** near grounds that are effects (mist, light), and what only a script moves |
| Script Tools | Every script in words, a line a command: those of each floor, those of no floor (shared ones, and the few that lie in a map's folder with no floor naming them), the scenes of battles, and what monsters do. Links lead to floors, rows of tables and other scripts; usage finds every script that names a row or a floor. What the command list does not explain stays at the end of the line as it is (`?i4=1`). A `SysCall` shows the routine of the program it names and what that does (1,020 routines; 465 of them known by their names alone, and marked so) |
| Data Browser | The game's own tables under the makers' names (91, 92 in V, 96 in VI), a number beside what it leads to: a row, a group, a named value of the program, a text. One table is ours to name, `special_cases`: the lists that the programs keep outside their tables, with what each is for (MEDIUM) and which routines ask for it. Each column says what it means and how sure that is: HIGH, known by its name only (LOW), or open. There are no bytes to show: the tables are text |
| Characters | Figures of maps by the makers' letter (party, people, vehicles; B and E are theirs, not explained), of battle, faces, weapons, shields: a sheet of all poses each, cut as the game cuts them |
| Monsters | Every picture with the names of the monsters that use it |
| Tilesets | The sheets of squares that floors name. Other pictures in a map's folder are shown as stored and say so (MEDIUM: which way up they belong is not checked) |
| Backgrounds | Grounds of battle, and the far and near grounds of maps |
| Battle effects | The 1,010 to 1,078 pictures that effects are put together from; the Effect Player plays the effects |
| Effect Player | 182 to 801 effects a game (`effects.py`, `effects_tab.py`; FFSentinel's `pr_effects.py` reads them, `pr_effect_play.py` moves them, `effects.py` paints with numpy). Settings, clips, pictures and the picture programs are the game's (HIGH), the engine's handling of particles follows its description (MEDIUM), chance is ours. Painted at 1.25 dots a unit, as the game does. Not shown: an effect's own cameras, how a figure goes home, numbers of damage, sounds. Evidence: FFSentinel's `docs/games/pr-effects.md` |
| Interface | Every other picture, under the folder it lies in: windows, icons, buttons in twelve languages, small maps, skies, the gallery of paintings (734 to 1,506). Together the pages show every picture file once |
| Text | Four lists (what is said with who says it, system, other) in twelve languages, each line behind its key; behind the key of a line of the story the number of the old message it was |
| Music | 54 to 180 songs and more than a thousand sounds (`.mab`, `.sab`, HCA inside) as WAV with the place where they start again; titles from the game's sound player, places from maps and fights. The two tables that reading HCA needs come from the game's own sound library. Four to eight seconds a minute of music |
| Saves | A `.sav` or a folder of them (`ff1-pr-save` to `ff6-pr-save`, optional): slots, the library, settings. The six games share the lock, whose two words are read from the Steam program each time, and the names of the files, so a folder above the file names the game, or the field that was chosen. Tried with files of our own making only (MEDIUM for what a real one holds beyond the program's own list of fields) |
| The first versions | `older.py`: what a number was on the Famicom or Super Famicom, for ten kinds of rows, 2,041 floors, 10,155 lines and 1,066 scenes, by FFSentinel's `data/pr_concord.json` (numbers only; its `docs/games/pr-concord.md` tells how each kind was matched and how surely) |
| Compare | Steam beside Android: rows by number, texts by key, scripts line by line (a line's place in its script and the places it jumps to do not count), pictures and floors dot by dot. Beside an older version of the same game, records are matched by name, as between any two unlike editions; the tables have other names there, so mostly texts and pictures meet (not tried with real files) |
| Rules of Battle | The 121 rules, 15 to 27 a game: each in words and to try on the forty cases that the Steam program answered too, or on cases of your own. Needs no game file. See [the rules oracle](../development/pixel_rules_oracle.md) |
| Battle Calculator | Character, level, gear, monster and spell by name (`battle.py`, `calculator.py`; FFSentinel's `pr_calc.py`). Not reckoned: who leads the party, relics and abilities that change a blow, conditions, weapons and spells with a word of their own (V's words are, but for their effects) |
| Not yet | Mist and light over the maps; the ripples, the whirlpool and the ring in the sea; a stepper for scripts |

**As game modules** (`pr_module.py`, FFSentinel's `pr-module.md`; Tool Runner, *Versions and modules*): one builder makes `ff1-pixel` to `ff6-pixel` [HIGH: built, checker passes, read and walked by FFSeraph's neutral core on Linux]. Every table of the game is in it value for value; walls are the makers' own layer [MEDIUM for the sides of half and three-cornered squares]. Open: scenes, battles, floors of several levels.

Synthetic tests make a tiny game in memory and hand it to the reader (`tests/test_pixel_remasters.py`). Retail tests: `FFPR_STEAM` (the folder that holds the Steam folders) and `FFPR_ANDROID` (a folder of unpacked packages).
A game is read on demand and a bundle is opened when first needed; the reader keeps twelve open. Reading every table of VI takes about two seconds, the index of uses about ten.

**Rules of battle (after 0.65.0, 2026-12-29):** the rules are written out and tested against the Steam programs; the routines that work out an answer are done in all six games (six, nine, ten, nine, seven and fifteen rules, with what a word does besides its answer; the fifth game has 50 formulas and 38 effects, the sixth 29 words of its own). They are in the window as **Battle > Rules of Battle**: see [the rules oracle](../development/pixel_rules_oracle.md).

## Final Fantasy Record Keeper: what is there

`ffd/titles/ffrk/`, edition `ffrk-android`: the global version's data as the app had it when its servers closed in September 2022. The folder is `com.dena.west.FFRK` of a phone's `Android/data`, or an archive made from it with
FFSentinel's `ffrk_cache.py --pack`. The Japanese app (`ffrk-app`, `.apk` 11.9.0) is an optional second file with songs and sounds. Formats, rules and evidence: FFSentinel's `ffrk.md`, `ffrk-media.md` and `ffrk-battle.md`.

- **What is never opened**: cookies, preferences, databases and sign-in files of the app. The reader lists only `cache/ddb_cache` and the answers kept by the app's browser part, and takes names of players and tokens out of those. A test watches which files are opened.
- **No program runs.** The tables of the battle program come from `ffrk_program.py`, which reads its JavaScript with a small interpreter of its own (`js_lite.py`, without access to files or the network). They equal those of Node.js value for value. HIGH.
  They take about seven seconds once and are then kept in the graphics cache.
- **What the server sent is not there**: the enemies' stats and the numbers of abilities. The tables of heroes, Soul Breaks and equipment are what the server had told one account.
- **Names of figures** are a list in FFSentinel (`data/ffrk_names.json`), since the files number them only. A figure without a name shows its game in brackets.

| View | Content |
| --- | --- |
| Maps | 348 dungeon maps, whole; *What moves* lists light, water and figures. A double click plays the map. People, chests and ways came from the server |
| Script Tools | Field events: what happens at which frame of 557 scenes of the theatre, 3,032 abilities, 541 bosses and 667 menus. Monster scripts: 284, with states, conditions and the pieces of program in them |
| Gallery | 1,338 sheets of poses, 1,007 bosses, enemies and beasts, 770 pictures of maps, 290 grounds, 18,433 shows, 13,854 icons |
| Animation | `PlayerTab`: all of these moving. Frames are drawn ahead in a thread; a hero takes 2 ms a frame, an ability about 13, the theatre about 120 |
| Data Browser | 23 tables: 15 of the server's answers, 5 of the program (3,924 statuses, 242 actions, 96 kinds of effects), 3 of the files |
| Battle Calculator | FFSentinel's `ffrk_rules`, which was checked beside the game's program |
| Text | 15 tables |
| Music | 13 songs and 60 sounds of the Japanese app (Ogg Vorbis). The other songs were streamed; *Songs: loops* lists all 537 |
| Ports | [Heroes for Dimensions](../development/ports.md#heroes-of-record-keeper-ffdtitlesffrkportpy), [everything by game](../development/ports.md#everything-by-game-ffdtitlesffrksheetspy) and [tilesets](../development/ports.md#tilesets-from-record-keepers-maps-ffdtitlesffrktilespy) |
| Compare | Not offered: no other edition is read |

`drawing.Canvas` gives the reader's picture (`ffrk_media.Canvas`) 7 to 20 times faster; a test compares them. Tests: `tests/test_ffrk.py`, with your files `FFRK_DATA` and `FFRK_APP`.
