# The bridge: phone ↔ Android

[Documentation home](../README.md) · [Section index](README.md)

*Written 2026-12-24, revised 2026-12-25 (0.58.0 and later). Code: `ffd/bridge/`; command line: `tools/bridge.py`; tests on invented records: `tests/test_bridge.py`.*

Final Fantasy Legends (i-mode phone, 2010–2011) and Final Fantasy Dimensions (Android) are one game in two formats. The bridge converts maps, events, texts,
tables, formations, battle scripts, animations and saves from one to the other, and builds the **nine phone chapters of which no dump is known** from Android's data.
Everything it writes holds game data: keep it local.

```text
python tools/bridge.py check      --sp-dir DUMPS --obb main.obb                     # how well does it work
python tools/bridge.py build lost --sp-dir DUMPS --obb main.obb --out rebuilt/      # 2, 6, 7, 8, 9, 10, 11, 12, 14 as .sp
python tools/bridge.py to-android 3 --sp-dir DUMPS --obb main.obb --out android3/ --originals 3.originals
python tools/bridge.py save android --phone Chapter4.sp --android save.bin --android-slot 3 --sp-dir DUMPS --obb main.obb
python tools/bridge.py songs      --obb main.obb --out songs/                       # drafts of four songs that no phone file has
```

**All at once:** *Ports → Lost chapters* in the window, `tools/bridge.py rebuild --obb main.obb --dumps DUMPS --out rebuilt/`, or `tools/chapter_rebuilder.py` (its own small window; `--run` without one).
`ffd/bridge/rebuild.py` arranges the songs, builds the nine lost chapters and the dumped ones "with doors", and writes `report.json` and `README.txt`. Dumps are known by bytes 8 and 9 of their header and
by their size of 800,064 bytes, not by their name. One dump of Chapter 3, 4, 5 or the Gladiators' Hall is enough; what others would have given comes from Android (checked with one dump of Chapter 4, with the
Hall alone, and with Chapter 1 and the Hall). The same files always give the same result.
Sheets accepted in this installation's Character review (`local/recreation/remaster`) are used where there are any. Recipes that could not be made are named at the end of the log.

`build` also takes `--values phone|android` (whose numbers fill the tables), `--songs DIR`, `--overlay DIR` (Android files in place of the archive's), `--originals FILE` and
`--effort N` (zopfli; with it the packed chapters are about 8 % smaller than with zlib). A `report.json` beside the chapters lists every placeholder, every approved
picture used and everything a conversion could not carry over.

## What is the same, what differs

| Part | Finding | Confidence |
|---|---|---|
| Tile and sheet numbers | **the same**. Android stores a cell little-endian (slot << 8 \| tile) in a record that is big-endian elsewhere | HIGH: 98 % of the cells of 522 shared maps, `check` |
| Tiles | Android's artists drew 472 more tiles into empty places of the sheets that the dumps have. Maps of both versions tell what stood there before (cave tile 157 was 18) | HIGH where a map shows it, else the tile that looks most alike (MEDIUM) |
| Map size | 159 of 522 maps are wider on Android, mostly by drawn columns at both sides; places in scripts moved with them. An arrival in the corner that the phone lacks stays in the corner | HIGH |
| Map numbers | belong to a chapter. The same number in another chapter is another place | HIGH |
| Event commands | one language. Android writes some operands wider and counts twice the frames and dots; 5 commands exist only on Android, 4 only on the phone | HIGH: 28,055 of 28,708 commands equal over events of equal length |
| **Page register** (variable 5:2) | which chapter's flags banks 1, 3 and 4 show: **0 Dawn, 1 the chapters of light, 2 of darkness, 3 Dusk, 4 the Finale and what follows**. The default is the byte behind the scenario's flags in the scenario table (`LoadStoryGameData` → FieldClass+0xe470). A phone has only its own chapter's | HIGH (decompile, data) |
| Tables of `boot_data.dat` | the same records, byte for byte, in sections with other numbers | HIGH |
| Monsters | Android doubled the usual drop rate (5 → 10 on 219 of 233) and added a picture number at bytes 60–61 | HIGH |
| Formations | the same monsters; places set anew by hand: x = 0.48 x − 8, y = 0.47 y + 39 within some pixels | MEDIUM for a single place |
| Battle scripts | the same but for one operand byte of effect `0x1B` and command `0xF3` | HIGH |
| Field animations | half the dots, half the frames, the same sprites and poses | HIGH on 34 records |
| Guest who comes back | member 19 with job 19 on the phone, member 19 / 20 with job 32 / 31 on Android | HIGH |
| Scratchpad directory | rows sorted by name (the program searches by halves), behind the last row the ends of names and data, names without a zero | HIGH: the original program loads what the bridge writes |
| Dialogue | `message.dat` of the Android archive holds the phone's Japanese for every scenario | HIGH |

Scenario 1 is an unused draft of the Dragoon chapter and 13 has no maps, so nine chapters are lost: 2 Dragoon, 6 Memorist, 7 Dancer, 8 Paladin, 9 Ninja, 10 Dusk, 11 and 12
Finale, 14 Ending.

## Switching without loss

`Originals` (`--originals`) remembers the record that each converted record came from. A record that nobody changed comes back byte for byte; an edited one is converted by
the rules. Without the ledger 503 of 522 phone maps still come back identical; the rest differ in single flags and in places of texts that were set by hand.
Saves come back identical but for experience, which may differ by one point where the two level tables differ.

## How a lost chapter is built

Best first: what the phone itself left (tables, common events, pictures, effects and songs of the five dumps; 15 maps and all sounds of Finale 1 from the unused end of the
Gladiators' Hall dump; the dialogue), then Android's record converted, then pictures that were approved, then the **monster drafts** of `data/palette_shape_candidates.json` (13 pictures; `--no-drafts`), then a **stand-in**: Android's picture in the phone's big pixels and few colours
(`docs/development/ports.md`). Stand-ins are listed apart in `report.json` ("stand-ins, not approved") and wait for a review. What not even that can give (characters whose
cells no file cuts, pictures that Android lost) gets a **placeholder that is meant to be seen**: magenta stripes and the number of the missing picture; `--missing placeholder` builds
all of them so.

Tiles that only Android's sheets have are drawn into the same empty places of the phone's sheets, and the ways of all tiles (`capk.dat`) are Android's: a dump holds the ways
of its own time, with default rows for sheets that its chapter does not use. With them a closed way stood where a door is, and Dusk stopped at its 16th map (HIGH: map 307, 14/10).

**Effects.** An effect that no dump has would be null in the phone's program and stop it, so `ffd/bridge/effects.py` writes Android's down again: it plays the record with the ARM-checked model
(`formats/effects.md`), looks at every second tick, and turns what each layer shows into a phone layer (picture, animation or box; place relative to figure, target or screen; alpha; sounds). Nested effects are
laid flat. A phone cannot scale, tint, turn freely or add light: sizes become pictures (a quarter, a half, whole, double), tints pictures in these colours, angles quarter turns, added light half
transparency, circles dotted discs. At most 40 layers, 255 frames of movement (the eight 60-second picture scrolls of the credits stop with their first picture in the middle), 256 different states.
The animation numbers of `btlanm` do not carry over: of 105 records that both editions have, 81 hold other animations or another order, so converted effects always bring Android's own (HIGH, census). Files grow by about
0.5 MB; `--plain-hits` leaves the 93 battle effects as a plain hit.

**Titles.** Bank 7 is numbered alike only for 0–3, 11 and 43–45. Rebuilt openings follow the openings of dumped chapters 4 (light) and 5 (dark): logo, part, chapter name. Other numbers below 71 move up by 160.

**What stops the phone's program and Android passes over** (HIGH, each seen as an exception of the jar): a missing effect (`class_10.method_331`), an event of kind 0 without a figure because the map has more than
31 (`method_447`), a command for a missing figure (0x20, 0x25, 0x5a, 0x68), party or bag number 2 (0x71; the phone has two), a way with parameter 6 = 1 on an event without a figure (common event 260 opens the door's picture), and
the ships' common event 267 on a world map without events 1 to 5, a name in `<` `>` in a battle text (`class_20.method_1053` takes it for a tag), and battle op 0x35 (another picture) on a monster that still fades. The builder mends all of them.

A map of a recovered record that is narrower than Android's gets its place from the doors that both editions share where its tiles do not tell it (map 2700 of the Finale: 13 columns).

Approved pictures come from `data/approved_ports.json` (at half size) and, with `--accepted … --accepted-pictures …`, from character sheets accepted in the Character
review (`local/recreation/remaster`), which are drawn in the phone's size.

| Chapter | Maps | Size, KB | Characters | Monster pictures | Tile sheets + palettes | Effects | Stripes |
|---|---|---|---|---|---|---|---|
| 2 Dragoon | 92 | 1,277 | 0 | 5 | 0 + 2 | 97 | none |
| 6 Memorist | 128 | 1,402 | 0 | 18 | 2 + 3 | 94 | none |
| 7 Dancer | 128 | 1,445 | 7 | 14 | 2 + 3 | 101 | none |
| 8 Paladin | 130 | 1,392 | 2 | 14 | 0 + 4 | 100 | none |
| 9 Ninja | 118 | 1,357 | 2 | 19 | 1 + 2 | 100 | none |
| 10 Dusk | 137 | 1,396 | 2 | 32 | 1 + 1 | 103 | none |
| 11 Finale 1 | 106 | 1,759 | 18 | 30 | 12 + 3 | 96 | 1 |
| 12 Finale 2 | 116 | 1,421 | 1 | 56 | 4 + 2 | 103 | none |
| 14 Ending | 65 | 1,449 | 7 | 0 | 2 + 0 | 114 | none |

(FFOracle `46ca2e4`, 2026-12-25, with both sources of approved pictures, `--effort 5`. The columns count **stand-ins**: Android's pictures in the phone's big pixels and few colours, not approved by anybody.
The phone took 800,000 bytes, so every file runs in FFTrainman only. The single striped picture stands on a test map (9998) that nothing leads to. The files "with doors" of Chapters 1, 3, 4 and 5
have 1,345 to 1,425 KB.)

## The texts in English

`ffd/bridge/language.py` makes a language pack for FFTrainman (`tools/bridge.py texts`, or with every rebuild). Android's tables hold the phone's Japanese beside each translation (HIGH):

| Text | Android | Match on five dumps |
|---|---|---|
| Story, speakers | `msg{chapter}.dat`, 6 languages × (text, speaker) | same number in 3,806 of 3,824 lines, by text or number all |
| System messages | `system_message.dat` §1 | 428 of 439 at the same number |
| Battle texts | §4 | 818 of 847, the rest debug texts |
| Places, characters | §11, §5 (guests only among the speakers) | all |
| Spells, abilities, commands, items, jobs, monsters | §9, §10, §6, §7, §8, §13 | 5,042 of 5,222, the rest debug entries |

The key is a hash (FNV-1a, 64 bits) of the Japanese text without white space, so the phone's other line breaks do not matter. Equal Japanese lines with several translations also stand by their number. Descriptions that Android worded or
numbered anew are filled into a pattern (`by_pattern`) or put together from parts (`Parts`: "攻撃" is ATK, "属性" lines, foes), all learned from Android's own pairs, and shortened to the phone's two lines of 36 letters (`fit`).
Android exchanged two English words (§1: 武器 "Armor", 防具 "Weapons"); `data/phone_texts.json` sets them right.
`data/phone_texts.json` holds our own translations by key: texts that only the phone has, texts too long for its screens, and the help book, because Android's explains a touch screen. The format of the file stands at the top of the module.

## Where a room lies

`twins.place` compares the pictures of both versions; where Android drew a room anew (tiles of other numbers), the events that both records have decide, and where one door moved
and another did not, each cell goes by its nearest known event (`maps.Place.at`). A small room without any evidence is taken as widened by the same on both sides, as nearly all are.
Android left arrivals of scenes, whose player is not seen, at the phone's cell although it widened the room; those stay the dump's (`twins.keep_arrivals`). HIGH for rooms with two or more events,
MEDIUM for the rest. Rooms that Android built more than twice as large keep Android's size (four, all in Chapters 1 and 3).

## Checks

* `tools/bridge.py check`: all 522 phone and 1,679 Android maps are read and written back identically; a chapter goes to Android and back identically; the 980 maps of lost
  chapters go to the phone and back identically; 839 of 840 battle scripts too (in one, a wait that would hold the phone for ever is mended).
* **Dumped chapters rebuilt as if their dump were lost** (Ranger / Bard / Dark Knight): map cells 97.7 / 98.1 / 98.3 % right, commands 95.8 / 94.9 / 98.1 % equal and at least
  99.2 % of the same kind, monsters of every formation right, names 98 / 90 / 89 %, but the size of only 50 / 78 / 74 % of the maps: where Android widened a room, the
  rebuilt one stays wide.
* **Against the recovered maps of Finale 1**: 12 of 14 maps agree in 99 % of their cells; Android remade map 2630 with another tile sheet, 9998 is a test map.
* **The original program** (`tools/mobile_oracle.py tables|maps|images|fieldchr --sp FILE`, the jar in a Java VM) reads all nine chapters: 1,018 maps loaded, 0 mismatches in tables, pictures
  and animations. It starts Dragoon's title screen and offers the new game.
* **Played through**: FFTrainman's explorer reaches the end of all nine, in four orders each, without an error (FFTrainman, `docs/trainman/LATER_CHAPTERS.md`).
* **Against the original program, frame by frame**: every map of all nine for 180 updates (179,433 updates together), the maps of the four files "with doors" for 60, 1,095 battles fought to their end:
  no difference in the state and no exception. This says that the files are sound, not that the lost chapters looked like this.

## The gallery

`python tools/bridge_gallery.py --sp-dir … --obb … --jar … --accepted … --accepted-pictures … --songs … --rebuilt FOLDER --out FOLDER` writes `index.html` and `data/*.js`. It counts by Android's textures (2,120), because
Android redrew the phone's pictures one by one. State on 2026-12-25:

| Kind | All | The phone's own | Approved drawing | Draft from phone art | Stand-in | Missing |
|---|---|---|---|---|---|---|
| Characters | 641 | 538 | 76 | | 27 | |
| Monsters | 607 | 292 | | 97 | 217 | 1 |
| Tile sheets with their colours | 171 | 84 | | | 87 | |
| Battle backgrounds | 47 | 45 | | | 2 | |
| Weapons | 193 | 193 | | | | |
| Battle and effect pictures | 329 | 197 | | 24 | 108 | |
| Field effects | 11 | | | | 11 | |

Titles are counted apart: Android has 121 pictures in five languages, the dumps hold the phone's own. Judgements come back as `gallery_choices.json`; nothing reads them automatically yet. **Output never goes into Git.**

## The open world of the Finale

On Android a script that writes another scenario to variable 5:3 and then jumps means a map of that scenario (HIGH: `FieldClass::LoadData`). The Finale reuses the earlier chapters
that way: 147 doors lead from the first part into maps of the scenarios 0 and 2 to 10, three from the second part into Ranger's Alfheim, and 150 scripts behind flag 5:10 lead back. Rusalka's crane
passes through a warehouse of Bard (map 209), so the story itself needs one of them.

* A rebuilt file keeps these ways with their lines as Android has them (`ends.doors`), the page register 5:2 included, and with the cells of the phone's maps (`Sources.place`). A phone's
  program ignores both variables and never sees flag 5:10 in a chapter before the Finale, so nothing changes for it. **FFTrainman** opens the other chapter's file there. `--closed` leaves the ways out.
* The four dumped chapters lack those scripts, and 37 of the places. `build 0,3,4,5` writes files "with doors": the dump's tables, pictures and cells, Android's scripts throughout, because
  Android mended what a second visit would start again (map 1015 of Bard asks flag 1:65, the phone 1:66). They serve visits from the Finale; the dumps stay what one plays.
* Teleport in a borrowed place leads to the Finale's world (Android's common event 265, lines 104 to 108; `ends.teleport_home`).
* How the phone's own Finale had them is unknown. Its first part ended with the gate `0x61`, chapter 12 (map 2760, recovered; HIGH).

## Limits

* Effects that only lost chapters used: a few field effects do not show; 89 battle effects show the plain hit instead, because an action without its effect stops the
  phone's program. Android's screen filter (`0x96`) has no counterpart.
* The phone has places for 31 figures on a map besides the player (HIGH: `class_10.field_327`, 32 rows). Five maps of Dancer and Finale 2 have more on Android (340, 360, 395;
  1698, 1699): 38 figures without a script are left out there and listed in the report.
* A few jumps to maps that no chapter has remain on test maps. The crystals from one cleared chapter to the next but one are left out.
* Where Dragoon and the second part of the Finale go on after their save is estimated (LOW); the other places are the original's.
* Shops show 16 goods on the phone; six shops of Finale 1 have more and lose the rest.
* **The songs are new work**, drafts heard by a program from Android's chiptunes: 9, 10, 14 and 20. Song 15 has a name and no music on either platform; 43 and 45 are reserved numbers.
* Text of Android's staff roll that the phone's file lacks (174 lines) is taken from Android; its places on the narrow screen are estimated.
