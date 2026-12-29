# Compare two editions

[User guides](README.md) · [Toolkit README](../../README.md)

Snapshot: **2026-12-29**. **Data → Compare** puts two editions of a game next to each other: every table, text, event script,
battle script, picture and map, from an overview down to one field, one line or one pixel. It works for every game with
more than one edition here: Final Fantasy Dimensions / Legends (the archive and each i-mode chapter), Final Fantasy I and II (Famicom,
WonderSwan Color, PlayStation, Advance, PSP, Android, i-mode phones; I on MSX2 and 3DS too), III (Famicom, Nintendo DS, PSP), IV (SNES, Advance, PlayStation, phones, Nintendo DS), V and VI,
and the six Pixel Remasters.

## Use it

1. Load two editions in **Project → Sources**. The page takes the edition chosen at the top as **A** and another one as **B**;
   change either, or swap them with ⇄.
2. **Open another file…** reads a file for this page alone. Use it for two versions that share a field, such as the Japanese and
   the American cartridge, Final Fantasy IV and its Easy Type, or two dumps of one i-mode chapter.
   The phone versions of Final Fantasy IV and The After Years offer every loaded dump by itself and all of them joined, and so does The After Years of the PSP disc with its 13 tales.
3. The **overview** on the left counts, for each list, how many entries both editions have, how many differ, how many only have
   another name, and what one edition alone has. Tables, texts and scripts are compared as soon as the page opens. Pictures and
   maps take longer: open their list and press **Compare all**, or select one to compare it alone.
4. Pick a list, filter it (*What differs*, *Only in A* …) or search it, and select an entry:
   - a **record** shows its fields; without *only what differs*, also the equal ones and those that one edition alone has;
   - a **text** shows both versions with the changed words marked; choose the language where an edition has several;
   - a **script** shows both side by side, line against line;
   - a **picture** or **map** shows both and their difference: pixels that differ are magenta.
5. Select an entry that only A has and, with Ctrl, one that only B has: they are shown as a pair.
6. **Save differences…** writes the overview and everything that differs as CSV and text files. They hold texts of the game, so keep
   them to yourself. `python tools/compare_editions.py --a FILE --b FILE --out FOLDER` does the same without a window.

## What the states mean

| State | Meaning |
| --- | --- |
| same | Nothing differs. Addresses and positions in a script do not count, because they move whenever something is added. |
| other name | The record is the same and only its name differs. Names in two languages are not compared. |
| other words | The content is the same in another language, a text has other line breaks, or a script line names a renamed record. |
| other colours | The picture has the same drawing in another palette. Maps, tilesets and backgrounds have a palette for each tile, so their colours are matched tile by tile. The number counts pixels that no change of colours explains. |
| other size | The pictures have different sizes. Whole-number scales are compared pixel for pixel; others are only shown. |
| different | Something else differs; the number counts fields, lines or pixels. |

## How entries are matched

- **By what both know** for Final Fantasy IV Advance and the cartridge: monsters, items, spells, formations, members, levels and encounters of the worlds by number, chests by
  their place, maps by a list of partners that follows doors, chests and pictures. Values stand in the units of the cartridge. Commands, shops and encounters of maps go by name or by what they hold.
- **By what both know** for *Dawn of Souls* too: its things, weapons and armour are put in the numbers of the other edition, and what is new stands after them. The event scripts of the first game are compared by
  what they do to the story (flags, things, people, battles, ways), because this version staged its scenes anew; how people walk and wait there is not compared.
- **By what both know** for Final Fantasy on PSP, 3DS and Android: the same, by way of the numbers of *Dawn of Souls*. Tables that one of them borrowed are compared as if they were its own; the label of the entry says where they come from.
- **By what both know** for Final Fantasy II on PSP and Android: the same, with things, spells, lines and scripts moved back to the numbers of *Dawn of Souls* first. This version puts a name before most lines that were said without one; such a line counts as different.
- **By what both know** for Final Fantasy and II on i-mode phones: things, chests, shops, lines and maps under the numbers of the older editions. The same line stands side by side even where one says it in kanji. Event scripts are compared among the dumps alone, since these phones have a script language of their own.
- **By number** for Final Fantasy on MSX2, which kept the Famicom's numbers. Songs have the number of the Famicom's song with the same tune. The rules of a person are written in one shape for both, so that only what they do differently stands out.
- **By a table of counterparts** for Final Fantasy IV on phones and on the cartridge: maps, monsters, their scripts and pictures. The rest of these two is matched by name.
- **By number** where the editions number their records alike. Two editions of Final Fantasy V need a translation for this: the
  Advance moved the bosses, the two last jobs, the dialogue and all event scripts. The page knows it, and shows both numbers.
- **By what both know** for Final Fantasy III on the Famicom against its 3D remake (Nintendo DS, PSP): tables only. Monsters, things, spells and jobs stand under the numbers of the remake; what the remake does not have
  keeps its own number with a minus. Three lists go by place: chests and hidden things, what shops sell, monsters met by chance. A row there is a kind of thing in a place, so *only in A* means that the other game has none of it there.
- **By what both know** for Final Fantasy IV on the Super Famicom, PlayStation and Advance against its 3D remake (Nintendo DS): tables only, in the same way. Monsters, weapons, armour, things, spells and what members learn
  stand under the numbers of the remake; a negative number has no partner there. With the first two also members by level, and chests, shops and chance battles place by place.
- **By name** where the numbers have nothing in common (Final Fantasy V for Android against the cartridges). Names are compared in
  every language that both have. Formations, encounter groups and shops have no names and are matched by what they hold.
- **By content** for dialogue without common numbers and for the scripts of Final Fantasy VI, which are numbered by address: equal ones are found
  first, and those between two equal ones are paired in order.
- An i-mode chapter finds the maps of its scenario when the Android archive is loaded, by [its map numbers and names](../formats/names.md).

A field that holds the number of another record is compared by that record, not by the number.

## Limits

- Scripts are compared where the editions share a script language. The Advance version of Final Fantasy V has the commands of the SNES
  under other codes with other operands, so lines are matched by command and by the records they name; its other operands are shown, not
  compared. Final Fantasy V for Android has a language of its own: its scripts stand beside the others without marks.
- The i-mode version counts half as many frames a second as Android, on a screen with half the pixels across. Waits, fades and shifts are doubled
  before they are compared. Android made small maps larger; positions on them are compared after that move.
- Fields that exist in one edition only are listed as such. Where two editions use one name for different things, the Android field of Final
  Fantasy V has `_remake` in its name.
- Songs are compared as records (titles, places), not as sound.

## In code

`ffd/comparison/editions.py` turns every loaded edition into a `Side` with the same five things (tables, texts, scripts, pictures, maps)
and compares two of them in `Comparison`; `matching.py` holds the rules above without any game; `page.py` shows the result. A new edition
needs a `Side` there. A comparison is also a test of the readers: when two editions differ in a place where the games cannot,
one of the readers is wrong. That is how the events and the water of Final Fantasy V Advance and the spells of the i-mode Prologue were
[corrected](../reverse_engineering/contradictions.md).
