# Names of everything, and what the files still hold of other chapters

[Documentation home](../README.md) · [Section index](README.md)

*Audit 2026-12-23 (second analysis of Dimensions / Legends, with the method used for FF5 and FF6). Code: `ffd/services/names.py`,
`ffd/titles/dimensions/`, `ffd/mobile/recovered.py`; formats and proofs: FFSentinel `docs/games/ffd.md`.*

The files number everything. FFOracle shows a name wherever it shows a number: Maps, Script Tools, Gallery, Animation, Effect Player,
Data Browser, Music, Text and Export use the same service.

## Where the names come from — HIGH unless noted

| Thing | Name | Source |
|---|---|---|
| map | text of the map header's name id, in the language of the game | header word +0x5b4, `system_message` §11; a name that only exists in Japanese has an English label of ours |
| map group | the scenario's title | `system_message` §12: number, title, short title per language |
| song, jingle, sound | the developers' name | `dbgmes.dat`: 50 songs, 7 jingles, 137 sounds, 15 columns (Japanese, French, Chinese, Korean; the English one says "Hello", so the English labels are ours). Proof of the numbering: the i-mode songs carry the same titles (`titl` chunk), all sounds called "(loop)" repeat in `se_setting.dat` |
| Android sound 12–22, 137 and up | what plays it | the recordings were redone and moved; the list kept the old numbers |
| tile set, battle background | the maps that use it, most first | map headers |
| field sprite | the character or job, else the maps where it stands | `chara_set`, event headers |
| battle effect | the spells, items and scripts that play it, the record that contains it, or the scenes that show it | spell body 37–46, item body 45–49, `bsc.dat` ops 0x1b / 0x1d / 0x66, event op 0x25 |
| `efcimg` picture | the weapon or effect that shows it | item body 43–44, the pictures of an effect's layers and animations |
| formation | its monsters | `form.bin` |
| common event | what it does | reading its commands; `common_events` in `ffsentinel/data/ffd_names.json` |

`tests/test_dimensions.py` holds the counts: 1,583 of 1,679 maps, 544 of 692 effects, every song and sound.

## Event scripts in words — HIGH

`ffd/titles/dimensions/scripts.py` prints a command from its byte-exact layout (`ffd/events/layouts.py`). Three common events carry most of the game's
content as constants that the calling script writes into bank 2 first (`BulkSetVars`), so the constants are followed:

| Common event | Calls | Constants |
|---|---|---|
| 260 change of map | 4,571 | 0 map, 1 layer, 2 x, 3 y, 4 facing |
| 259 treasure | 1,207 | 8 item, 9 number, 10 gil, 11 sound, 12 flag (bank 3), 14 guarded by the battle in 0–7 |
| 264 inn | 24 | 0 price, 1–3 place of the bed, 5 jingle |

The commands of the phone have the same operands; 13 of them are narrower. Widened to the Android form, every command of the five chapters (44,167) fits an Android layout.

## The text table of an i-mode chapter — HIGH

Section 14 of `boot_data.dat` is the **dialogue** (`method_933`): u16 count, then text and speaker per message (u8 length, Shift-JIS). It was
called "location name pairs" (contradictions #71). Message numbers are those of Android's `msg{n}.dat`; 1,936 of 1,954 messages are the same as its Japanese texts.
`message.dat` in the `.obb`, which the program does not load, holds the i-mode dialogue of all 16 scenarios in the same form.

## What earlier files left behind

* **A lost chapter — HIGH.** The phone kept one chapter at a time in the same 800,000 bytes. Behind the last file of Gladiators' Hall lies the end of "Finale: Part 1"
  (scenario 11), which nobody has dumped: its last map pack (15 maps) and its sound file whole, and the second half of the pack before them as a cut zip (13 more maps, whose open cells follow from the
  Android maps). FFOracle shows them as the chapter "Finale 1 (recovered)" on Maps and Music. The Sources page says when a scratchpad holds such an end; any dump of a short chapter may.
- **Two figures of Legends in the archive of Final Fantasy V for Android** (HIGH as found): Cocytus (166) and the woman with blue hair (207) stand in no dumped chapter. `ffd/mobile/recovered.py` reads them when that
  archive is loaded; the gallery shows them under "Recovered from FF5 Android", also with the two lost rows of dots as proposed (MEDIUM for the shape, LOW for the colours). Evidence: FFSentinel, `docs/games/ffd.md`.
* **An earlier "Finale: Part 2" — HIGH.** The developers' tool wrote the text table of Gladiators' Hall over that of scenario 12: messages 314 to 1320 of an earlier
  dialogue follow behind its own. 144 of the 534 with text differ from today's. On the Text page, next to today's words.
* **Final Fantasy V — HIGH that it is there, MEDIUM which version.** Behind the last message of section 14 of `message.dat` lie 87 messages of FFV (Lenna, Galuf, Faris; the Beginner's Hall with console buttons):
  the text system was tried out with it.
* Section 8 of the Android `boot_data.dat` ends in 396 bytes of an older level table with 13 bytes a row; the item table of the Prologue in 34 test items.
