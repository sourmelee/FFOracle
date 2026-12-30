# Graphics browsing and exports

[Documentation home](../README.md) · [User guides](README.md) · [Graphics formats](../formats/README.md#graphics-and-animation)

## Find an asset

The shared gallery is used by the five pages of
**Graphics → Gallery**: Characters, Monsters, Tilesets, Backgrounds and Battle effects. Existing
navigation entries remain separate. Load sources in **Files**, then choose **Mobile + retained OBB art** or
**Android** using the gallery's own platform controls. Other views may use their
own selectors or follow the workbench platform.

Search using multiple terms and filter by source chapter. Rows retain their
source, pack/entry or filename and palette identity; equal IDs in different
chapters are not collapsed. Android's retained Mobile-format material appears as
a separate source where supported. Backgrounds can include composed frame-zero
previews as well as raw sheets.

Thumbnails fill incrementally in **40-item pages**. Use previous/next controls or
Ctrl+PageUp / Ctrl+PageDown to page through results. Selecting an asset loads its
preview and available metadata without decoding every catalog image first.

Character and job labels help interpretation, but a stored palette does not
establish campaign availability. Monster records show the actual model/palette
relationship and decoded fields available for that source. Check the source and
record metadata before combining results across platforms.

## Inspect and compare

The preview supports integer nearest-neighbor zoom, **1:1**, **Fit**, background
choices, local mouse-wheel scrolling and middle-button panning. Hover to inspect
the source pixel's coordinates and RGBA value; use the copy control to retain it.
Only the visible image region is drawn at large zoom levels.

Pin a preview to keep a snapshot while selecting another asset or switching
platform. Comparison reports exact RGBA equality for equally sized images. It
does not infer palette correspondence, compensate for scaling or prove that two
images serve the same gameplay role.

## Save research output

- Save the selected full image as PNG from the preview controls.
- Export the filtered catalog as CSV to preserve asset identities and available
  metadata without decoding every image.
- Export a contact sheet for the **current filtered page**. This is deliberately
  bounded rather than rendering the entire catalog at once.

Use a separate output folder and review metadata for local source paths before
sharing it. See [resources and sharing](resources_and_paths.md).

## Animations and effects

**Graphics → Animation** offers searchable sheet selection and known native
Mobile field-member and standard job battle sequences. Where ownership is known,
the view shows recorded key durations and native loop/terminal behavior. Unknown
NPC or arbitrary-sheet ownership remains exploratory; manual cell grids are a
viewing aid rather than proof of an original sequence.

Export a frame PNG or a bounded animation strip. A strip is a sequence of images,
not a replacement for the animation's timing/loop metadata. Refer to
[animations](../formats/animations.md) and
[Mobile graphics](../formats/mobile_graphics.md) for the underlying structures.

**Graphics → Effect Player** provides effect playback, layers and inspection using
the existing effect services. Playback and background prebuffering stop when the
view is hidden. Its cached frames are bounded; large effects may not fit entirely
in the prebuffer. **colours** lists the colourings that an effect has, by the spells or
weapons that use each; **weapon** puts one into the hand where an effect swings one.
This page is there for Final Fantasy Dimensions and for Final Fantasy V on Android. Read [effects](../formats/effects.md) and
[Mobile effects](../formats/mobile_effects.md) before interpreting a render as a
native-engine result.

For **Final Fantasy IV, V and VI on SNES** the page is another one: the battle program of your own cartridge plays each spell, summon, weapon, item or command. Choose a kind at the top left, filter by name or number, and pick a show.
**Done by**, **Against** and **Background** set the battle; the first show after a change takes a second longer. **Layers** leaves out backgrounds or figures. *What happens when* lists the steps of the animation script and the sound effects by
frame; a double click goes there. **Save animation...** writes an animated PNG or a GIF, every second frame. The PlayStation editions, and V and VI on Advance, show the cartridge's version when that is loaded too.

For the **Pixel Remasters** the page plays all effects of abilities, weapons, items, conditions, scenes and maps from the game's own files. **Target**, **Done by** and **Ground** choose who stands there and where; with
*nobody* as the one who acts, an effect stands in the middle. The first time round it is painted while you watch, a crowded one slower than it plays; after that it runs at its pace. *What happens when* tells what the effect
does to figures, ground and screen. Chance is ours, so a spark flies elsewhere than in the game, as it does there from one time to the next.

For **Final Fantasy VII**, **Final Fantasy VIII** and **Final Fantasy IX** the disc's own battle program shows each spell, summon, limit, item and attack, with its figures and its camera. What reels, dice, buttons or chance would decide in a limit is chosen in the list (each finishing blow of Renzokuken, each blow of Duel). **Done by** chooses who acts (a limit is always its owner's), **Aimed at** whom
it reaches (*as usual* follows the game's data), **Battle** the opponents and the place; the group *Opponents' attacks* follows the battle. The first show in a battle takes some seconds to begin; the battle is then kept
(`data/cache/stages`, about 1.4 MB each, may be deleted), and later shows begin at once. On a slow computer the player waits for pictures; once a show is complete it plays at the game's pace.
Tick **Names, HP and numbers** to see the windows of the battle in the picture. *What happens when* lists HP and MP lost and won, files read and sounds asked for.
**Sound** plays the show's sounds once it is complete, at 100 % speed (on Linux one of `pw-play`, `paplay`, `aplay` or `ffplay` must be there); tick **Music** too to hear the battle's own song under them, from its beginning; *Save sound* writes what is heard as WAV. *Save animation* writes every picture, without sound. The disc
itself is needed (`.chd`), not a folder with its files. Super Nova in *Final Fantasy VII* is only on disc 3; its 2,078 pictures take several minutes to make.

For **Final Fantasy Record Keeper**, **Graphics → Animation** is a player. Choose a kind at the top left (heroes, bosses, abilities, theatre, maps, menus),
filter by name or number, and pick a move or part of the scene above the picture. *What happens when* lists sounds, blows and figures by frame; a double click goes there.
**every 2nd frame** draws half of the pictures and keeps heavy scenes at full speed. **Save animation...** writes the chosen part as an animated PNG at the chosen size, with a clear ground.
To take all of its characters and monsters along as sheets in the layout of Final Fantasy Dimensions, sorted by game and character, use **Ports → Everything by game**; characters need `main.obb` loaded as well.
Its dungeon maps become tilesets for that game in **Ports → Tilesets for Dimensions**: open a game, look at a sheet or at a map put together from it, and write what you select. In FFArchitect, **Tools → Tilesets... → New tileset...** takes such a sheet.

## Maps and the story

**World → Maps** shows a map as the files list it: with everybody who ever stands there. Where a game has the list **Story**, choose a point of the story to see the map as it is then: who is there, what a person or a square leads to, and in Final Fantasy VII, VIII and IX what the picture itself shows.
Final Fantasy VII, VIII and IX count their story in a number. Final Fantasy IV (Super Famicom, SNES, PlayStation) and V (Super Famicom, PlayStation, Advance) set a mark for each thing that has happened, so their points have names ("Mist has burnt", "Cid and the airship"); a point at which nothing on the map is new says "looks as before". The chosen
point stays when you open another map. **Saved game...** opens a battery file (`.srm`, `.sav`) or memory card (`.mcr`) of your own and adds its games to the list; the file is only read.
Tick **People as figures** to have them drawn in place.

## Palettes, editing and responsiveness

For editable character palettes and layout conversion, use
**Ports → Recolor (experimental)** and its
[step-by-step guide](../development/character_lab.md). For tile conversion and
manual mapping, use **Ports → Manual mapping** and the
[tileset review guide](../development/tileset_review.md).

The galleries use bounded memory and optional disk caches. Toggle **Disk cache**
or use **Clear caches** in a gallery if needed. Clearing derived caches retains
loaded sources and reviewed annotations. See the
[performance audit](../development/graphics_workbench_performance.md) for measured
changes, cache bounds, tested views and limitations. It also lists potential tab
mergers for future review; none are applied by this update.

## Character Creator

Open **Advanced → Character Workshop → Character Creator**. Five blank bodies
and 27 items from four original Workshop wardrobes are available on launch.
Choose a body type and skin palette. Select an outfit preset or click
individual inventory rows to equip them. Filter by category, wardrobe or
name. Click an equipped item to recolor, rename, adjust its fit, mark it as a
favorite or remove it. Favorites persist in FFOracle's local settings. Recent
lists the items used in this window. Robes and long coats occupy both
clothing slots.

Switch between **Field** and **Battle** and use the pose list, **Play** or
**Full sheet** to inspect your character. The preview counts poses with
missing art and names the missing items for the current cell. Use **Edit
pose…** to paint or erase pixels on the selected item in that cell. **Reset
pose** restores the generated art for that palette and offset.

**Save** stores an editable `.ffchar`. **Export PNG…** renders the selected
field or battle sheet at its authoring resolution. Both default to
`local/character_workshop/characters/`. Use **Open…** to start with an
existing `.ffbody` and carry over its custom layers. The original file stays
available in the [Custom body editor](../development/character_body_editor.md).
See the [Creator implementation and coverage](../development/character_creator.md)
for file formats and supported poses.

### Source reference review

Open **Source references…** from the Character Creator. The window uses the
Workshop's open native census. Choose **Open native census…** to select a
different one. Filter by platform, binding type or decision. Search can
find a party member, model, map or event. Select an appearance, then a frame
and mask to see the outline over the source frame.

Enter a reviewer and rationale and choose a decision before saving. The
decision records your assessment of that source mask. Android map actors
include object events and have their own filter. The clothing inventory
and sprite-sheet exports use custom artwork.
