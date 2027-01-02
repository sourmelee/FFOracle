# Changelog

All notable changes to **FFOracle** are recorded here. Until 2026-09-22 the project was
called the "FFD/FFL Toolkit"; entries up to [0.10.0] keep that historical name.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html):

- **MAJOR** — breaking changes to parsers, the `.ffdproj` schema, or the
  public `from ffd_toolkit import ...` surface.
- **MINOR** — backward-compatible new capability (new tab, new parser,
  new menu entry, new CLI flag).
- **PATCH** — bug fixes and small internal cleanups.

The canonical version string lives in [`ffd/__init__.py`](ffd/__init__.py)
(`__version__`); every consumer imports from there. Bump it in the same
commit as the changelog entry.

## [Unreleased]

### Added

- **Final Fantasy VI on the Maps page.** The Story list shows 118 named points from
  FFSentinel's partial replay. The map lists use each edition's people flags and
  resolve the first dialogue for the selected point. The Android map uses its
  own background renderer. The chart skips some events and the final sequence.
  See FFSentinel's `docs/games/ff6-snes-media.md` for the save comparisons.

- **Final Fantasy IX as a game module: battles.** The module `ff9` now has the 337 battles of the first disc with their monsters, attacks, scripts and lines. On its eleven places they come by chance as the fields' own scripts say, and five wait: the two cages and Plant Brain in the
  Evil Forest, Sealion with the first Black Waltz at the end of the Ice Cavern, and whoever sits in the barrel under Dali. Trance, eidolons, Sword Magic, stealing and learning by eating work; monsters follow their own scripts. The songs of battles and of a victory are played, and
  the dump's pictures of eight monsters and four places are shown; Goblin, Flan and a few others have none there and are plain shapes with their names. 43 tables with 6,657 rows. **Build the module `ff9` again** to get them; it needs a program of FFSeraph's branch `modules` of 30
  December (`5a44fe09`) or later. A recipe may show one of the party's own figures on the other side (`"from": {"figure": ...}`). FFSentinel `67d0137`.
- **All maps of Final Fantasy Dimensions in its game module.** `ffd` (Tool Runner, *Versions and modules*; `tools/ffd_module.py`) had 1,192 maps without anybody on them; now it has all 1,655 that have tiles, with their doors (4,408), people and things (7,913) and what they say, chests (1,180) and
  songs (44, with the chiptune versions). In FFSeraph's module program one leaves the house in Lux, walks through the town onto the world and on, over 85 maps on foot; the other chapters wait for the story's scenes. World maps go round at their edges, bridges are crossed above and below, tiles move, and
  pictures lie behind the airships. What people say is what they say in a new game of their chapter. **Build the module `ffd` again** to get it; it needs a program of FFSeraph's branch `modules` from `65e033b` on. New option `--no-music` leaves the songs out, 124 MB of its 200. FFSentinel `39ff24e`.
- **People, chests and doors in the last three game modules without them: `ff4-advance`, `ff4-psp` and `ff5-advance`.** 1,029, 908 and 1,245 people and things of a new game stand, walk and answer; 536, 500 and 341 chests can be opened; doors lead from map to map. The PSP look
  uses the disc's own figures and words. **`ff5-advance` also has walls of its own on all 541 maps**, by the game's own tile properties; before it borrowed Android's for 356. **Build the three modules again** to get them; their towns do not hang together over a world yet.
  New readers `ff4_people.py` and `ff5_people.py` (who is on a map and what they do); FFSentinel `371c4b0`.
- **The story on the maps of Final Fantasy IV (Super Famicom, SNES, PlayStation) and V (Super Famicom, PlayStation, Advance).** The Maps page has a list *Story* with named points, 45 from the first evening in Baron to the last journey and 43 from the meteorite to the fourth tablet: each shows who stands on the map then and which script a person or a square leads to.
  The chosen point stays when another map is opened. *Saved game...* takes your own battery file (`.srm`) or memory card and shows the maps as they are in it. New tick *People as figures*: everybody drawn in place, in the map's colours, behind what stands before them.
  The points are worked out by running the game's own scripts; FFSentinel `9ea53ca`, `bb710fe`. The other games of the cartridge age follow.
- **The world maps in the game modules of Final Fantasy III (Famicom) and VI (Advance).** `ff3-famicom` has the floating continent, the world below flooded and dry, and the sea floor; `ff6-advance` has the World of Balance and the World of Ruin. One leaves a town onto the
  world and goes on to the next on foot, over land and through forests; walls are the games' own rules for one who walks. New with them: ways that a scene or a script leads (Figaro Castle, Vector, the shops' doors back into the street), and VI's slanted stairs, which shut one in before. On foot one
  gets to 54 maps in III (10 before) and 68 in VI (21 before). Ships, chocobos and the airship are not in yet. **Build the modules `ff3-famicom` and `ff6-advance` again** to get them; any program of FFSeraph's branch `modules` from `9ca52b8` on opens them. FFSentinel `6816da4`.
- **The battle's own music in the shows of Final Fantasy VII, VIII and IX.** Tick *Music* beside *Sound* under the picture in the Effect Player (off by itself): the battle's song begins with the show and the sounds play over it, as in the game. Each battle has the song
  the game gives it: 8, 5 and 0 for most, others for bosses (VII 11, VIII 13, IX 35). *Save sound...* writes what is heard. New reader `battle_songs.py` with its table; field command 0CB of VIII, open until now, is what sets the song. FFSentinel `5895377`.
- **Final Fantasy VII as a game module: the bombing mission, from the platform to the Guard Scorpion.** The module `ff7` has five places of your Record Keeper dump instead of one (platform and street, bridge, reactor, two platforms with their walkways) with the ways the
  disc's own fields have between them, Biggs, Jessie and Wedge with what they say, the four finds of the mission, the two guards beside the train and the Guard Scorpion at the wheel, the battles that come by chance after the game's own tables, and four songs: the
  mission's, the reactor's, the battle's and that of a battle won. 44 tables with 5,055 rows. **Build the module `ff7` again** to get them; they need a program of FFSeraph's branch `modules` from `2da21e6` on. New for every builder: a recipe may name `fights`, `encounters`, `front`
  (who stands before what is painted over them), a stone in a chest, chests from files of their own, and the songs of battles (`battle_song`, `won_song`). FFSentinel `f5d2a0f`.

### Fixed

- `tools/ff7_module.py` can be read by Python 3.11 again (an f-string needed 3.12).
- **Effect Player, Final Fantasy IX:** an order at one target could go at the whole side: the bench handed the program its last value at a wrong place.
- **The songs of the game module `ff4-psp`.** Its recordings said they were a tenth as long as they are, so a loop would have been cut; its 306 maps that the Japanese cartridge also has now name their songs (put that cartridge below `Analysis/ff4/snes`, or give it with `--snes`), jingles are played
  once, and the older style has its own loops. Four songs more have their number, the one of the last dungeon among them. **Build the module again**, with its music. FFSentinel `2541255`.
- **Songs of VII, VIII and IX played into a module** went round up to 17 milliseconds too soon, mostly those that go round from their first note, and song 34 of VII, which ends slower than it begins, came back at the wrong tempo. Every round of the three games was looked at a second time: the notes that
  begin in it begin again in the next one. Songs that a module has already stay as they are; delete their files in `music/` and play them again to get the new ones. FFSentinel `3c6fb85`.
- **The checker of game modules** refuses a loop that ends behind the end of its file.
- **Final Fantasy V Advance: where a map's exits lead, and chests with gil.** The square and direction of arrival were read a byte off, and such chests showed 0 gil. All 1,283 exits now agree with the cartridge's. FFSentinel `371c4b0`.
- **Final Fantasy IV Advance, script words:** the command that adds a person who keeps still said that he does not block the way; he does.
- **Final Fantasy V (Super Famicom, PlayStation, Advance): the events of the squares of a map were other maps' events.** Squares have a table of lists of their own (D8/E080 in the cartridge, 703 lists; 815 in Advance); they were read with the lists of the people. Maps, Script Tools and Compare with Android now
  show what really happens there; 769 events have a partner on Android instead of 590. FFSentinel `54f5130`.
- **Play the songs of a game into its module, `--from`:** a module that has gained maps behind the old ones (`ff3-famicom` with its worlds) takes the songs of the one built before along; it was refused. FFSentinel `aff5172`.
- **Final Fantasy IV (Super Famicom, SNES, PlayStation): conditions of people and event squares were named the wrong way round.** "flags 9 on" was a flag that has to be off, and the other way. Seen in the program itself (00/F263) while the story was worked out.
- **Songs of Final Fantasy VII played into a module** came round too early where they have repeats around repeats (song 8 after 13 seconds instead of 70). All songs that keep one tempo now go round in as many seconds as their notes last. **Build the module again without `--songs-from`** to
- **Songs of Final Fantasy VII played into a module** came round too early where they have repeats around repeats: 8 (after 13 seconds instead of 70), 9, 22, 24, 30, 45, 69 and 71. All songs that keep one tempo now go round in as many seconds as their notes last. **Build the module again without `--songs-from`** to
  get them; a module that has a song already keeps the one it has.

## [0.72.0] - 2026-12-30

### Added

- **People and chests for Final Fantasy V (Android) and VI (Advance) as game modules.** V: 2,218 people, things and places in a new game, with the pictures of their animations (doors, flames, sails, the airship's propellers), what they say, and 348 chests, pots and barrels, closed and opened. VI: 1,250 people
  and things, who walks only on the squares the game marks, 298 chests. Both read out of the games' programs. **Build the modules `ff5-android` and `ff6-advance` again** to get them; they need a program of FFSeraph's branch `modules` from `81dbc97` on. FFSentinel `0a97f46`.
- **Songs for the game modules of VII, VIII, IX, I to III for the Famicom, and Dimensions.** Tool Runner, *Play the songs of a game into its module*: the songs a module's maps name, or every song of the game, as files that come round without a gap. VII, VIII and IX are played by the game's
  own sound program with the console's echo, the Famicom games by their cartridge's routine, Dimensions brings its own files. *What songs a game module has* lists them with their lengths and maps. The builders `ff7_module.py`, `ff8_module.py` and `ff9_module.py` play the songs of their
  places by themselves (`--songs maps`), all with `--songs all`, none with `--songs none`; **`--songs-from OLD` takes them from the module built before**, which is a matter of seconds. The recipes of VII and VIII say which song each place has. FFSentinel `1e3344b`.
- **The battle shows of Final Fantasy VII, VIII and IX have their sounds.** Tick *Sound* under the picture in the Effect Player (on by itself): the disc's own sound program plays them, with the console's echo, in step with the pictures at 100 % speed.
  *Save sound...* writes a WAV file. The song of the battle is left out. Nothing needs to be installed on Windows and macOS; Linux needs one of `pw-play`, `paplay`, `aplay` or `ffplay`.
- **Names, HP and bars in the battle shows of Final Fantasy VII, VIII and IX**, in VIII the numbers of damage too: tick *Names, HP and numbers* under the picture in the Effect Player. Off by itself, as before.
- **Final Fantasy Dimensions as a game module: both parties.** `tools/ffd_module.py` writes a new table `parties` (the Warriors of Light and those of Darkness, who stands where and in which row when the first chapter has ended, followed through the game's
  own scripts), says that five fight and three go along, and names the provider `ffd-parties`: each party has its own bag, its own gil, and what it has learned together. **Build the module `ffd` again** to get them. `tools/ffd_module_vectors.py` also writes the
  original program's answers about line-ups, who comes and goes, which party and bag are in use, and both bags becoming one (`field_party_vectors.json`, `field_side_vectors.json`, `field_pdata_vectors.json`, 356 lines), and asks the reference about whole stories made by chance. FFSentinel `278c520`.
- **Final Fantasy Dimensions as a game module: magic, and items used from the menu.** `tools/ffd_module.py` names the provider `ffd-use` in the module's ruleset; **build the module `ffd` again**, else FFSeraph's page of magic stays closed. `tools/ffd_module_vectors.py` also writes the
  original program's answers about the commands of magic, their lists, which spells can be cast, what a spell and a thing do outside battle (`menu_use_vectors.json`, 122 lines), and asks the reference (`ffd/menus/use.py`) about a module's own tables.
- **Final Fantasy IX as a game module: people, chests and songs.** The eleven places of the module `ff9` have their ten chests, with what the game's own scripts give, drawn closed and opened; the moogle of the spring speaks, and the spring gives HP and MP back; eight songs play
  (forest, nest, cavern, Dali's underground, battle, won, lost, the way out of the forest), each as the game's own sound program plays it, with the console's echo, and coming round where the song does. The songs add some two minutes to a build. **Build the module `ff9` again**, now
  from disc 1. New for every builder: a recipe may name `people`, `chests`, `chest_pictures` and `songs`. FFSentinel `95bd670`.
- **Final Fantasy IX as a game module: shops and synthesis.** The module `ff9` has the game's 38 shops with a name and a place each, after the scripts that open them (30 tables with 2,587 rows, new: `shop_names`), and names the rules that read them: buying, selling, and making a thing
  out of two others. FFSeraph's test program opens every shop from the cheat *Shops*. **Build the module `ff9` again** to get them. FFSentinel `9e08e60`.
- **Final Fantasy VII as a game module brings what a battle shows** (`tools/ff7_module.py`): 29 monsters and eight grounds of battle out of your Record Keeper dump, by their names in the game (`monsters/`, `backdrops/`, the tables
  `monster_pictures` and `backdrops`), every dot of a monster twice as the figures are. FFSeraph's module program fights with them: cheat *Battles*. Other recipes only need the same two entries. The game's own tables of battle
  are read by FFSeraph's new rules (`monsters.silence` was `unread_9a`): **build the module again** for a program newer than 30 December. FFSentinel `d2b77ce`.
- **People and chests in game modules.** The six Pixel Remasters are built with everybody who stands on their maps in a new game (2,541 people), who walks about and where, what they say, and what 1,880 chests hold and how they look opened;
  FFSeraph's test program lets one speak to them and open the chests, and keeps what is opened in a saved game. The columns are the same for every game, so a further module needs no code. Keepers, crystals and others that are drawn from one side only
  are seen now; they were missing. New in Advanced > Tool Runner: *Who stands on the maps of a game module*. **Build a module again** to give it its people. FFSentinel `d0f2870`.
- **People and chests for Final Fantasy I, II and III (Famicom) as game modules**, too: 1,496 people in a new game; how fast they walk and how long they rest is read out of the three programs. FFSentinel `63a66f3`.

### Changed

- **The battle shows of Final Fantasy VII, VIII and IX are made two to four times as fast**, at about the pace of the game on two cores: FFSentinel's bench translates longer pieces of the program, and several processes paint. A battle that has begun once
  is kept in `data/cache/stages`, so a later show in it begins in under a second instead of 6 to 15. FFSentinel `1e3344b`.

### Fixed

- **English of Final Fantasy III (Famicom) as a game module**: the builder takes the complete translation patch before the early partial one, and no longer shows Japanese lines that the partial one left in place as nonsense letters.
- **Final Fantasy IX: *Items* and *Throw* in the Effect Player showed nothing** in 0.71.0: the game passes over an order for something that is not in the bag, and the bench's bag was empty.
- Effect Player: when the game has no show for an entry, the page says so and why (Defend; *Card* on a soldier, who has no card). *Card* now succeeds on whoever has one. FFSentinel `0625ce7`.
- Final Fantasy VIII: shows that paint parts of the picture on a sheet of their own were incomplete, such as the splinters of spell 14.

## [0.71.0] - 2026-12-30

### Added

- **What a saved game of a module holds** (Advanced > Tool Runner): the party, where it stands, gil, the bag and the time played, out of the files FFSeraph's module program now writes (`*.ffmsave`).
  A second reader beside FFSeraph's own, to the last byte of every part; damaged files are refused. FFSentinel `tools/module_save.py`.
- **Game modules have doors.** The module builders of Final Fantasy I, II, III (Famicom), V (Android), VI (Advance) and the six Pixel Remasters write their exits with the columns every module shares, so FFSeraph's test program walks through doors,
  up stairs and out of towns, and says what a place is called. In V and VI Pixel Remaster a town is left by a script that asks which world it is: those ways are read out of the scripts. New in Advanced > Tool Runner: *Where the doors of a game module lead*,
  which says how many maps one reaches. **Build a module again** to give it its doors. FFSentinel `f46c10f`.
- **Final Fantasy Dimensions as a game module: equipment.** `tools/ffd_module_vectors.py` also writes the original program's answers about what may be worn, putting on and taking off, the list and its orders, Optimize, Remove all and the values
  (`menu_equip_vectors.json` and the equipment of `battle_oracle_vectors.json`, 164 lines), and asks the reference about a module's own things. `tools/ffd_module.py` marks the 23 items the game has and never gives (reserved places, things for
  debugging) in a new column `unused`, so that the cheat which fills the bag leaves them out; **build the module `ffd` again** to get it.
- **Final Fantasy Dimensions as a game module: abilities in cells.** `tools/ffd_module_vectors.py` also writes the original program's answers about setting, joining, taking out, listing and sorting abilities (`menu_ability_vectors.json`, 134 lines), and asks the
  reference about a module's own abilities: which are innate, what can be set in which order, what lies where after a choice, which are in use, what they add. The made-up module with jobs has the columns for it. The reader of a module's saved games knows what is set in cells (FFSentinel `bce0cc3`). The module `ffd` is unchanged.
- **Final Fantasy Dimensions as a game module: levels and jobs.** `tools/ffd_module.py` names a character's own seven numbers as they are (HP, MP, strength, speed, vitality, intellect, mind; they were one or two columns off),
  the side a character belongs to and whether they have jobs, writes the table `outfits` (who looks how in which job: 101 rows) and the level a new game lets every job be mastered to (3, `start_job_cap`). New `tools/ffd_module_vectors.py`:
  test cases for FFSeraph's providers `ffd-levels` and `ffd-jobs`, the original program's own answers and the reference's on any module, and a small made-up module with jobs. **Build the module `ffd` again** for test programs from this day on.
- **The module `ff7` has limit breaks, shops, monsters and battles.** `tools/ff7_module.py` writes eleven more tables from the disc: the limit breaks with their words, the 80 shops with what each sells and the place whose script opens it, the prices of
  things and Materia, the monsters with their attacks and scripts, the 1,024 battles with who stands where, the scripts of battles and characters, and the row of random numbers; 33 tables with 4691 rows in all. FFSeraph's test program shows limits and shops;
  the battle's tables wait for its rules. FFSentinel `55789ba`.
- **Game modules: every character has a sheet laid out as Final Fantasy Dimensions' own.** All module builders of Advanced > Tool Runner (Final Fantasy III to VI, the six Pixel Remasters, VII, Dimensions) write `figures/NAME.png` as 256 x 512 dots
  with the walk (down, up, left; standing, a step, the other step) and the battle's poses on one sheet, in Dimensions' places and with its walk of stride, standing, other stride, standing; further poses of a game stand in the rows Dimensions leaves
  empty. Who does not fit a cell (most of Final Fantasy VI's Pixel Remaster) has the same sheet twice as large in both directions. A member in a job has a sheet beside it (Final Fantasy V, its Pixel Remaster and Dimensions: 101 sheets).
  The recipe of Final Fantasy VII has nine figures. New `module_pictures.py` (FFSentinel, copied unchanged). **Modules built before need to be built again:** FFSeraph's test program from this day on says so by name.
- **Final Fantasy and Final Fantasy II as game modules.** Two more builders in Advanced > Tool Runner, group *Versions and modules*: `ff1-famicom` and `ff2-famicom`, from your Famicom cartridges, for FFSeraph's module test program. Tables with the later
  versions' numbers beside the game's, all 61 and 256 maps and both worlds with walls, people, exits, chests and events as tables, the twelve classes and the nine who fight on the map and in battle, monsters, battle grounds, songs as MIDI under their
  titles; English from the American cartridge and the unreleased American version, names of places from *Dawn of Souls*, where these are loaded. Each begins where its cartridge begins: before Cornelia, and in the rebels' hideout. FFSentinel `8af515a`.
- **Final Fantasy and Final Fantasy II: every version matched.** Two more entries in Advanced > Tool Runner, group *Versions and modules*: which monster, item, spell, member, battle, shop, map, chest, person, scene, message and song of
  one version is which of another. Thirteen versions of the first game (four cartridges, MSX2 in two languages, WonderSwan Color, PlayStation, Advance, i-mode, 3DS, Android, PSP) and nine of the second, told as numbers of the Japanese
  Famicom cartridges. With this Final Fantasy I to VI all have their versions matched. The fields for the files fill themselves from the Sources page; looking a number up needs no file. FFSentinel `2fee2dc`.
- **Final Fantasy Dimensions as a game module: the menu's hand and the game's descriptions.** `tools/ffd_module.py` writes `icons/hand.png` (cut from your own interface sheet) and a column `help` for magic, abilities, commands, items
  and jobs, which FFSeraph's module menu shows; item 0, the game's "nothing", has no name any more and no longer lies in a filled bag.
- **Pixel Remasters: build a game module** (Advanced > Tool Runner, *Versions and modules*; FFSentinel's `pr_module.py`): `ff1-pixel` to `ff6-pixel` from your Steam or Android files, one builder for all six: every table of the game
  column for column, 2,462 floors with walls that know open and shut sides, people, exits, chests, events and arrivals as tables, walking figures (standing first, the walk to the right mirrored as the game does it, both feet in VI), monsters, portraits, texts and songs. They pass the format's checker and FFSeraph's
  second core walks their first maps (I and II wait for twelve lines in its list of rules). Scenes and battles are not in a module yet; a floor with several levels has the walls of one.
- **Pixel Remasters: maps that move, and maps as the game shows them.** The Maps page draws water, the sea of a world, far and near grounds and the colour behind everything, which were left out until now, and *Play* moves them:
  squares that change by the clock, colours that run (V, VI), water with its glints and falls, waves and rivers of the worlds, clouds and skies. Both picture programs of the game (water, sea) were written out and held against
  their text in all six Android versions without a difference (FFSentinel `3a32d70`, `pr_moving.py`; a page of its own with the evidence). Doors and chests wait for their script and stand still. Worlds are painted only where you
  look, some five pictures a second; floors under water are made while you watch, slower than the game, and then come again at its pace. A floor is shown as with the camera over its middle, which decides where a far ground lies.
- **Effect Player for the six Pixel Remasters**: 2,317 effects in all, of abilities, weapons, items, conditions, scenes and maps, played from the game's own files: particles, solids, ribbons, sprites and clips, with the game's own picture program (written out from its text in the Android
  version and held against it, FFSentinel's `pr_effects.py`, `pr_effect_play.py`, `pr_shader.py`). A monster, a character and a ground of your choice stand in the picture: they flicker, light up, shake, walk and take their poses as the effect tells them. What happens when is listed
  beside it, an ability names its number in the first version, and a show can be saved as an animated PNG or GIF. How the engine moves a particle follows its description, and chance is ours.
- **Final Fantasy VII: all three discs.** Project > Sources has a field for each. Any one of them opens the whole game, since they differ only in their films and in one show: **Super Nova is on disc 3 alone**. With that disc loaded the
  Effect Player shows it in the last battle (924 or 926; 2,078 pictures, some minutes to make), Battle effects has its 11 sheets of pictures and the Data Browser its show; without it the Effect Player says that disc 3 is needed. The films
  of the discs are not shown yet. FFSentinel `6b07d16`.
- **Pixel Remasters: what a fight brings and what is learned.** Sixteen more rules on *Rules of Battle* (121 in all): what the fallen bring, how it is shared out, and what a character learns after a fight in III (levels of a
  job), IV (spells by level), V (ability points, Blue Magic) and VI (magic points, lores, dances, the Veldt); each run beside the Steam programs, a thousand cases a rule and more, without a difference (FFSentinel `93dc1ec`).
  The Battle Calculator tells what a monster leaves with the chance of each.
- **Pixel Remasters: a table `special_cases`** in the Data Browser: the 79 lists that the programs look up outside their tables (which fights end how, which monsters count as what, the Veldt's groups), each with what it is for
  in our words, its rows with the names their numbers lead to, and the routines that ask for it.
- **Pixel Remasters: Battle Calculator**, for all six games: a character (or class or job), a level, what is worn, a monster and a spell by name; out come the damage of an ordinary attack both ways, what the spell does,
  how often each strikes and what it lays, the numbers of both sides, what the monster leaves and its number in the first version (FFSentinel's `pr_calc.py` over the rules that were run beside the Steam programs). The
  character's own strength and the rest can be typed in, for one who took other levels or espers.
- **Final Fantasy VII, two more tables of the main program** in the Data Browser (FFSentinel's schema): the bit of each element a Materia names, and the six
  orders of the magic menu. The module builder writes them and the places of the magic menu as tables, for the rules of Materia.
- **Maps that move: the particles of Final Fantasy VIII's fields.** *Play* on the Maps page (it stands there for the 141 fields that have flames, smoke, spray, sparkles) lets them fly over the picture, before and behind its tiles
  and the figures, by the game's own rules and clock (30 rounds a second). The first five seconds are drawn while you watch, in a crowded field slower than the game; then they come again at its pace. Other games can offer the
  same with `map_moves` and `map_motion` (`ffd/titles/moving_map.py`).
- **Effect Player for Final Fantasy IX**: black, white and blue magic, the 12 eidolons, everybody's own arts (Skill, Dyne, Dragon, Flair, Elan, Sword Art, Sword Magic, Seiken), single commands, items, Throw, the plain
  attack and the opponents' attacks, shown by the disc's own battle program in the same way as for Final Fantasy VII and VIII, with the lettering above and the numbers. The windows below are left out. A battle is offered
  when one of the loaded discs has both it and its ground: 207 with the first disc alone. FFSentinel's `ff9_stage.py`.
- **Pixel Remasters beside the first versions of their games** (FFSentinel `67a9ebe`, `pr_concord.py` with `data/pr_concord.json`, copied unchanged): what every number of the six games was on the Famicom or the
  Super Famicom. The Data Browser has a column `first_version` for monsters, items, magic, jobs, characters, shops, songs, fights and where they wait; the notes on a map name its old map and how far it moved; a line of the
  story carries the number of the old message behind its key; Script Tools names the old events that say the lines of a scene. The pairs are numbers only and need no cartridge. *Pixel Remasters: numbers of the first versions*
  in Advanced > Tool Runner tells any number of either side.
- **Pixel Remasters: songs and sounds** in Music (FFSentinel's `pr_sound.py`): 54 to 180 songs and more than a thousand sounds a game as WAV, the place where a song starts again kept, with the titles of the game's own
  sound player, where each is heard and its number in the first version.
- **Pixel Remasters: Rules of Battle**, a new page under Battle for each of the six games: its 13 to 24 rules in words (FFSentinel's page, copied unchanged) and a place to try them, on forty cases that the Steam program
  answered too or on numbers of your own, with the damage from least to most and how often it is a hit, a critical blow or a miss. No game file is needed.
- **Pixel Remasters: Saves.** A third field on the card takes a saved game (`.sav`) or the folder that holds them: party, items, vehicles, flags, variables, the library, and every field with what it is (FFSentinel's
  `pr_save.py`). They are only read. The six games write the same kind of file; the folder above it, or the field you choose, says which game it is. Tried with files of our own making, not yet with a player's.
- **Pixel Remasters: Battle effects and Interface** in the Gallery: the thousand pictures the effects are put together from, and every window, icon, small map, sky and painting that no other page shows. Pillow unpacks
  the packed ones; FFSentinel's reader gives the same dots.
- **Effect Player for Final Fantasy VIII**: magic, the 16 Guardian Forces, items, blue magic, commands of abilities, the plain attack and the opponents' attacks of 1,014 battles, shown by the disc's own battle program in
  the same way as for Final Fantasy VII below, its moving camera included. The windows are left out. Its 37 **limits** let you choose
  what chance and the player's buttons decide in the game: Renzokuken and its four finishing blows, the ten blows of Duel, the eight sorts of ammunition, Slot's own spells, Combine, the guests' limits. FFSentinel's `ff8_stage.py`.
- **Final Fantasy Dimensions: build a game module** (Advanced > Tool Runner, *Versions and modules*; `tools/ffd_module.py`): writes the module
  `ffd` for FFSeraph's second core from your Android game (`main.obb` or a folder of its files), beside FFSeraph's own rules of the game, which
  stay as they are. Seventeen tables: the twelve record tables of `boot_data.dat` a field a column under FFSentinel's schema, `characters`
  (`chara_set.dat`: what each of the 21 begins a new game with), `figures`, `maps`, and the bag. The maps are the game's own layers and tiles;
  their **walls are worked out square by square by the game's rule of passing** (`ffd.field.chips`, `ffd.field.map_header`): blocked, open
  whatever the sides say, or the sides of a square that are open, which the format `module/1` can say since FFSentinel `ea337f8`. Walking
  figures are cut as `field_anm.dat` says (four rows of standing and two strides). `--plan` needs no file; `--maps start` (the house of Lux the
  module begins in), `all`, or names. What the format cannot say yet (a second level, counters, squares that hurt or hide; maps that wrap are
  not written) is counted and reported, never guessed. With `--maps all` it writes 1,192 of the game's 1,679 maps in about two minutes, and
  FFSeraph's field answers all 1,524,860 steps of them alike for the game's map and the module's. Tests: `tests/test_ffd_module.py` (the rule of the walls on a made-up map; the whole module
  with the game's files).
- **Final Fantasy IX: build a game module** (Advanced > Tool Runner, *Versions and modules*; `tools/ff9_module.py`): writes the module `ff9` for FFSeraph's second core from
  your Record Keeper dump and any of your four PlayStation discs (USA), by FFSentinel's recipe (`data/ff9_module_recipe.json`, copied unchanged): eleven places of the chapter from the Evil Forest
  (the spring, where it begins; the trails; the nest) through the Ice Cavern into the underground of Dali, with walls written by hand and joined by the ways the game's own fields have (where the dump has no picture
  of a field, one way leads on to the next place there is; it has none of Dali above ground), the walking figures of the twelve characters (Cinna and Blank only
  from the dump's theatre), the game's own tables out of its programs (levels, 256 items with what they teach, weapons, bonuses, abilities, 192 actions, commands), both looks of its menus, grey and
  blue, painted by the game's own routines, and five of its menus' sounds, played by its own sound program. 29 tables with 2,547 rows. FFSeraph's rules of levels, equipment, abilities learned from what
  is worn and set with magic stones, items and spells outside battle read them. Battles, Trance, shops, people and texts are not built yet.
- **Final Fantasy VIII: build a game module** (Advanced > Tool Runner, *Versions and modules*; `tools/ff8_module.py`): writes the module `ff8` for FFSeraph's second core from
  your Record Keeper dump and your PlayStation disc 1 (USA), by FFSentinel's recipe (`data/ff8_module_recipe.json`, copied unchanged): four places of Dollet under the names of
  the game's own fields (the central square, where it begins; the street of the pub; the bridge; the mountain path) with walls written by hand and joined by the ways those fields have, the walking figures of the eleven
  characters, the game's own tables (the whole kernel, the 116 abilities and 199 items each in one row of numbers, what a new game begins with), the look of its menus (frame, hand and the
  ground of the windows), what its menus make and trade (the 377 rows of refining, the cards, the 20 shops, what each weapon is made of, the magazines) and five of its menus' sounds, played by the game's
  own sound program. 39 tables with 1,696 rows. FFSeraph's rules of levels, GFs, Junction, spells held by number, items and spells outside battle, refining, shops and the junk shop read them. Monsters, battles, the card
  game and texts are not built yet. It builds through `tools/ff7_module.py`, whose `build` now takes which game's tables to write.
- **Final Fantasy VII: build a game module** (Advanced > Tool Runner, *Versions and modules*; `tools/ff7_module.py`): writes the module `ff7` for
  FFSeraph's second core from your Record Keeper dump, by FFSentinel's recipe (`data/ff7_module_recipe.json`, copied unchanged): the maps the recipe
  names with their sheets of tiles and the walls written by hand, the walking figures in four directions, the tables `figures` and `characters`, all
  under the game's own names and checked by `module_check.py`. `--plan` prints the recipe without any file. So far the bridge before the No.1 Reactor
  with Cloud and Barret. **`--disc`** (your PlayStation disc, USA) gives the game's own tables, which the rules the module names read (levels and equipment so far; a module is
  refused without them), each a table of the kernel under the name and
  with the columns of FFSentinel's schema (`ff7_module_tables.py`, copied unchanged): characters, curves of growth, commands, attacks, items, weapons,
  armour, accessories, Materia with the order of the magic menu, and the characters' records: each of the nine as they join (from the disc's menu of names) and the nine places
  of a new game (from the kernel, with young Cloud and Sephiroth where Cait Sith and Vincent come later), the rest of what a new game begins with (party, bag, Materia in
  stock, gil), the bag as a table of its own (which tables lie in it under which numbers; what a new game's bag holds), **and the game's own look of the menus**: the table `look` with
  the four colours of a window (from the main program), and in `icons/` the window's frame and the pointing hand, cut from the disc's sheet of the window where FFSentinel's recipe says, **and the menu's sounds**: the table `menu_sounds` and five WAV files in `sounds/` (the hand, refused, back, used, worn),
  played by the game's own sound program on FFSentinel's bench into a sound chip in Python (`spu.py`, copied unchanged; without the chip's echo); 22 tables with 805 rows in all. The module is your game and
  belongs outside every repository.
- **Effect Player for Final Fantasy VII**: all magic, summons, enemy skills, limits (Tifa's reels, Cait Sith's slots and dice and Vincent's shapes included), items, commands such as Steal and Throw, the plain attack and the opponents' attacks of 996 battles, shown by the disc's own battle program: its figures, camera,
  light, windows and numbers, painted as the console paints them. You choose who acts, at whom it is aimed and in which battle; HP lost, files read and sounds asked for are listed with their picture. Shows can be saved as
  animated PNG or GIF. The program runs in a process of its own on FFSentinel's bench of the PlayStation (`r3000.py`, `gte.py`, `psx_gpu.py`, `psx_console.py`, `ff7_stage.py`, copied unchanged). Tests: `tests/test_stage_page.py`.
- **Card Table** (Battle), a new page: play **Triple Triad** (Final Fantasy VIII) and **Tetra Master** (Final Fantasy IX) against the games' own opponents. You choose the opponent, the rules and your five cards; he
  lays what the game's program would lay in his place, slips included: FFSentinel's readers found the same moves as the programs in hundreds of whole games. Each move is told in words. For Triple Triad: Open, Same, Plus,
  Same Wall, Elemental, Random, Sudden Death and the four ways to take cards; for Tetra Master: battles with both throws, and what goes with a beaten card. Nothing is saved.
  Triple Triad goes by **the region's own rules**: each opponent brings his region (Balamb, Galbadia, Trabia, ...), the rules of the region you played in before are mixed in, and they spread or are abolished after a game, as the
  game's scripts do it; *what I tick* leaves the choice to you. An opponent may hold the rare cards that are his when a new game begins, and the list says which.
- **Final Fantasy IV, its versions matched, and its first game module** (FFSentinel `bad653c`, then `f72e546`; `ff4_concord.py`, `song_match.py`, `ff4_module.py`, `module_check.py`,
  copied unchanged). Advanced > Tool Runner has a group **Versions and modules**: *Final Fantasy IV: its versions matched* tells a monster, item, spell,
  character, battle, map or song of one version as a number of every other (Easy Type, USA, PlayStation, WonderSwan Color, Advance, the phones, the DS
  remake; the lead is the Japanese cartridge), songs found by their melodies; *Final Fantasy IV: build a game module* writes tables, pictures and songs of
  your Advance cartridge as a `module/1` folder for FFSeraph's second core, under the game's own names, each row with its number in the lead version;
  *Check a game module* runs the format's checker and packs the tables. The stored pairs are numbers only and need no game file. The module is built on
  your machine from your own file and belongs in no repository. Maps, scenes and texts are not built yet. Tests: `tests/test_ff4_concord.py`.
- **Final Fantasy IV as two modules** (FFSentinel `f72e546`): the builder's `--look psp` writes a second module, `ff4-psp`, on the same numbers: the
  monsters' pictures of your PSP disc under Advance's names and both sets of its songs (the new arrangement and the Super Famicom style) as Ogg, when
  `ffmpeg` is on the PATH. The first module is now named `ff4-advance`. The concordance knows the PSP disc's songs by the makers' names
  (`BGM_BATTLE1` is the cartridge's song 39) and its monsters by number.
- **Final Fantasy IV: messages and events matched** (FFSentinel `5c3f220`, `ff4_events.py`): the concordance has two more kinds. A message of the
  Japanese cartridge is told as its text in WonderSwan Color (found by its letters, 1,292 of 1,340), in Advance (through the scripts, 1,141) and on
  the PSP disc (1,196, the same number in English, French and Japanese); 177 of the cartridge's 235 scenes name the scripts of Advance and PSP that
  play them (by their words, or by the shop they open), and 31 shops are matched by their wares. Both modules now carry a table `texts`; the PSP one
  has the three languages.
- **Final Fantasy III: build a game module** (Advanced > Tool Runner, *Versions and modules*; FFSentinel `c977108`, `ff3_module.py`): `ff3-famicom` from your Famicom cartridge, with the fan
  translation's English beside the Japanese when its file or patch is loaded: 23 tables (10,098 rows; the 3D remake's numbers stand beside the game's), the 402 maps of the 58 places with walls
  by the program's own rule of a step, people, events, exits and chests as tables, 231 monster pictures, the party's walking sheet for each job, 65 songs as MIDI. FFSeraph walks its first
  map once its list of rules has this game's six names; the test program of 2026-12-29 answers "It needs a newer FFSeraph".
- **The Tool Runner fills its fields from what you have loaded.** A tool can name the field of the Sources page that fills each of its options (`catalog.Tool.sources`): the module builders
  and the Final Fantasy III concordance take the cartridge, disc, patch or game data that is loaded, and a field left empty last time is filled again. *Your files* has a new line, **Modules
  folder (beside FFSeraph)**, which is `FFSeraph-modules-test/modules` beside FFOracle when that is there: the builders write each module into its own folder in it (`--modules`), and the
  last lines of their output say how FFSeraph walks it. Final Fantasy V for Android is built from the `.obb` itself; no folder of extracted files is needed.
- **Final Fantasy III, its versions matched** (Advanced > Tool Runner, *Versions and modules*; FFSentinel `fffa472`, `ff3_concord.py`, `ff3_concord.json`): the fan translation, the DS game and
  the PSP disc in the numbers of the Japanese Famicom cartridge. The translation keeps every number. Of the 3D remake: 445 battles, 61 of 65 shops, 309 of 339 maps (told by what they
  hold and by their doors; songs and monsters, which the pairs were not made from, agree on 264 of 268 and 164 of 170 maps), 343 chests, 49 of 65 songs by melody, and the 54 scenes
  that fight, give or lead the same. Messages are not paired: the remake's words were written anew.
- **Final Fantasy VI: build a game module** (Advanced > Tool Runner, *Versions and modules*; FFSentinel `1520a94`, `ff6_module.py`): `ff6-advance`, from your Final Fantasy VI Advance:
  20 tables (11,067 rows; the cartridge's numbers), 410 maps with walls on sheets of their own squares, the people, triggers, exits and chests of every map as tables, 423 monster
  pictures, faces, walking sheets, 85 songs as MIDI. It passes the format's checker. Walls come from the tile properties (bridges and squares one passes under are not right yet).
- **Final Fantasy VI, its versions matched** (Advanced > Tool Runner, *Versions and modules*; FFSentinel `40701c0`, `ff6_concord.py`, `ff6_concord.json`): the American cartridge, the
  PlayStation disc and Advance against the Japanese cartridge. Every version keeps the cartridge's numbers; the tool tells how many rows hold the same values (all of them on the
  disc; 331 of 384 monsters and 375 of 576 battles in Advance, which also adds rows). Events are told by their place in the script area: the disc and Advance hold all 48,581
  reached commands as the same bytes, the American cartridge 0 or 10 bytes further. **Android** (FFSentinel `d60af2f`) is read from the ROM inside its archive, taken out beside it as
  `Analysis/ff6/android/rom.bin`, and corrected as its program corrects it at the start: it is Advance but for 49 script commands, four battles and one monster.
  **What stands on the maps** (FFSentinel `dcb1ccd`): people (2,193), triggers (1,164), exits (1,281) and chests (286) of the cartridge's 415 maps, laid beside every version: all the same
  on the American cartridge and the disc; Advance keeps every person and chest, gives 116 triggers another event and adds 99 people, 211 triggers, 53 exits and 26 chests.
- **Final Fantasy V: build a game module** (Advanced > Tool Runner, *Versions and modules*; FFSentinel `78c02d4`, `ff5_module.py`, `ff5_android_module.py`). **`ff5-android`** (`--look android`)
  is built from your Android game alone, the version whose engine is the closest to Dimensions': 17 tables under Android's own numbers (7,831 rows; names in English and Japanese),
  **578 of its 582 maps as they are with walls**; who and what stands on them as tables (3,766 people, 1,945 exits, 349 chests, 155 fights); 330 monster pictures under the monsters'
  names, faces, all figure sheets, 34 battle grounds, 67 songs under their titles and 197 sounds as Ogg with loop points, texts in twelve languages; a new game begins at the gate of
  Tule. `ff5-advance` is the same game from Advance in the cartridge's pixels (16 tables, 541 maps, MIDI); with the Android game beside it, Android's walls are laid on the 356 maps
  both versions have.
  Every table carries the row's number in the Japanese cartridge where the concordance knows it. Both pass the format's checker.
- **Final Fantasy V on Android: how it walks** (FFSentinel `ff5-android-maps.md`, corrected): movement goes by quarters of a square; each chip has four (directions open, kind) pairs
  for walking and seven further sets for the other ways of travelling (`IsPassMoveEnable`). The floor plane, which this was thought to rest on, exists on 202 of 582 maps only.
  Also read: a monster's picture (the model at +0x94 of its record, `SetBtlEnemyParam`) and the title of a song (the music player's list).
- **Final Fantasy V, its versions matched** (FFSentinel `5c1c964`, `ff5_concord.py`): Advanced > Tool Runner, *Versions and modules*, tells a monster,
  item, spell, job, battle, shop, map, event, message or song of the Japanese cartridge as its number in the RPGe cartridge, on the PlayStation disc and in
  Advance. All 1,940 events have their script of Advance by the program's own table; dialogues stand 87 (later 90) higher there; the bosses 256 higher.
  Android is not in yet.
  **Android** is in since FFSentinel `a4e53ef`: its tables are new records in another order, so rows are found by what they hold: all 384 monsters by level, HP, MP,
  experience and gil (the bosses stand 33 higher there); all 512 battles, one number higher, then hold the same monsters; the 22 jobs; 215 of 256 items and 202 of 256
  spells by their Japanese name (182 cost the same MP); 1,633 of 2,038 messages through Advance's English words.
  **Its maps, events, shops and songs** (FFSentinel `f9d845b`, `ff5_places.py`): Android keeps the cartridge's tile numbers as its chip numbers, which lays 449 of its 582 maps on a
  cartridge map with an offset each (witnesses: the exits of other pairs name the same map for 387; 176 of 177 chests on the same square hold the partner item); 590 of the
  cartridge's 1,928 events, 56 of 64 shops, 29 of 72 songs. Open: 133 maps, the wordless events, 43 songs.
- **Final Fantasy IV modules: maps** (FFSentinel `49577b8`): the builder writes every map in the module's map form (`maps/NAME.json` and `.map`): 495 maps
  from Advance with a sheet of their squares each, 423 from the PSP disc at 32 dots, with the members' walking figures (table `figures`) and a start on
  the town of Baron. A map drawn again from the module's own files is the reader's picture dot for dot. Doors, chests, people and a map's second level
  are not in the map file yet.
- **Final Fantasy IV, the PSP look** (FFSentinel, `ff4_module.py`): `--look psp` also writes the faces, the members in battle, 230 walking figures, the 22
  grounds of battle and 404 sheets of 32-dot tiles of the PSP disc; both modules have a table `maps`.

- **Pixel Remasters, rules of battle**: what an act asks and what is made of the answer, in all six games (`pr_rules_between.py`, copied from FFSentinel `0fead29`): whom an act reaches, which routine it asks, from which column
  each number comes. 105 rules in all, each beside the Steam program without a difference; `tools/pixel_rules_oracle.py replay` runs the kept cases without a game.
- **Final Fantasy IX (PlayStation), Maps and Data Browser**: what a chocobo digs up on the world map: the 24 chocographs at their places, the five cracks in the mountains and the four bubbles in the sea, with
  everything they hold; as marks (*Chests*) and as a table that says what the chocobo must be able to do and how near it has to stand. FFSentinel `4abee33`.
- **Final Fantasy IX (PlayStation), Script Tools**: 32 orders and 12 values of the world map's scripts have names (weather, effects, sounds, the small map, the chocobo's call and so on).

### Changed
- **The modules of Final Fantasy IV, V and VI could not be walked in FFSeraph; now they can** (FFSentinel `ef1d26d`). Three faults, found by running FFSeraph's branch `modules` on them: the builders
  did not write the card FFSeraph reads (`ffseraph-game.txt`), so it found no module; the maps of the 16-dot games had squares of 16 dots, and FFSeraph's field walks 32 (every dot is doubled
  now); and the sheets of Final Fantasy IV Advance were written with every colour see-through, a black map. All five modules now show their first map with the figure on it (run on Linux;
  not run on Windows). **Build them again**: a module built before this has none of it.
- **The modules of Final Fantasy IV, V and VI bring a bag** (FFSentinel `1f2569e`): the format's provider `items` reads the tables `bag` and `starting_bag` since the module of VII got its bag, and the
  builders of IV, V and VI now write them (every item has a place by its own number, 99 of one; what a new game holds is not read yet, so `starting_bag` has no row). All five modules pass the checker again.

- **Final Fantasy VII, VIII and IX**: the names of our own are the same everywhere: *items* and *characters* in tables, columns, scripts, notes and picture groups, where it said *things* and *members* before. Tables renamed: `members` is
  `characters` (VII, VIII), `member_abilities` is `character_abilities` and `new_game_members` is `new_game_characters` (VIII), `things` is `items` and `key_things` is `key_items` (IX). Exported files carry the new names.

### Fixed

- **Final Fantasy IX: two mistakes in its tables.** The help lines of the 192 actions were those of the last items (a flute's words stood beside Cure); they come from their own list now. What an item does to elements
  was named one place off: cancels, absorbs, halves, is weak to and strengthens are right now (FFSentinel `63166e7`).
- **Pixel Remasters, game modules**: the characters of IV and the White and Black Mage of I got somebody else's figure (and IV's portraits with it), and a portrait could be the toad's; each has its own now. IV's module names rules of its own (`ff4-pixel-...`), with levels, equipment and magic at work in FFSeraph's branch `modules`; spells, commands and jobs have their names in every module. A module built before has to be built again.
- **Pixel Remasters, Rules of Battle against the program**: the bench (Unicorn, `pr_rules.py GAME_FOLDER`) stopped at older rules after the newest sixteen were added; all 121 pass again. The rules themselves were not touched.
- **Game modules of the cartridges:** in Final Fantasy III whoever walked up looked down and the other way round; in Final Fantasy VI, and to the side in IV (Advance), a figure stood in the middle of a stride; the maps of Final Fantasy VI and V (Advance)
  were built of two planes only and now have every plane in the game's order, with the third plane, light and see-through colours: equal to the picture the game's own settings give (V all 506 maps, VI 99.998 % of the dots of 410 maps).
- **Final Fantasy II (PSP, old Android): every song had the title of the song before it.** The game's own list of titles begins with its last song, *Prelude*; so `bgm44` is the *Chocobo Theme*, not *The Imperial Army*, and `bgm56`, six seconds
  long, is *Goodnight*. Seen on the Music page and in the Data Browser.
- **Final Fantasy II (Famicom): chests 208 to 220 hold gil (1 to 2,000), not potions**, on the Maps page, in the Data Browser and in Compare, where all 256 chests now equal those of the WonderSwan Color.
- Compare, Final Fantasy II on PlayStation: 27 event scripts that were written anew for the disc now stand beside their Japanese ones instead of counting as new.
- Tool Runner: reading a tool's options leaves the argument parser as it was; the tests that read them no longer break the command-line tests after them.
- **Heroes of Record Keeper as sheets of Dimensions (Ports): the walk to the side showed the same stride in both of its cells.** Record Keeper draws
  one stride to the side for nearly every hero; the two cells now take the strides `port.side_steps` finds: the frames of `walk` that are not the
  standing pose and, while those are fewer than two, the first frame of `attack`, the same stride with the arm drawn back. No two of the three cells
  of that walk are alike for any of the 143 heroes that turn round. Build the hero's sheet again to get it.
- **Final Fantasy VIII, Data Browser**: the table of cards says where each of the 33 single cards is (its first holder and where to play him, scripts that give or move it, the monster that leaves it), the games of cards name the region.
- **Final Fantasy VIII, Data Browser**: the attacks of the kernel say whom the hand is on at first, how often they strike and how the one struck moves; finishing blows show their real powers (48, 38, 44, 100); Duel shows its
  buttons and has a table of what may follow what; Slot has its sixteen sets of spells and the rows that pick them; monsters show what the command Card makes of them and how often Renzokuken strikes; the settings
  of battle (how long each status lasts, the pace of the bars, what helps a limit) are a table; Devour says what it mends or hurts and which value it raises.
- **Final Fantasy VII, Data Browser**: whom an attack, item, weapon or command is aimed at was named one bit off. It says *opponents first*, *several at first*, *several or one*, *one side only*, *only the near row*, *both sides*, *at random* now.
- Final Fantasy IV modules: the later forms of members (the paladin, the grown Rydia, Golbez) were named after the wrong entries of the game's list.
- Final Fantasy IV for DS: `ff4_nds_media.py --midi` wrote no song (it handed the sequence on together with its bank and volume).

## [0.70.0] - 2026-12-29

### Added

- **Final Fantasy IX (PlayStation)**: a new entry, read from your own discs (`.chd`, USA), one to four of them; any disc opens the game, and all four show it whole. FFSentinel `c28d9ef`.
  - *Maps*: the world from above (960 × 800, painted from its own polygons) at every point of the story where the land changes or the mist goes and comes back, with the 22 places that lead into fields and, in the
    notes, whom one meets on each kind of ground; the last disc has a world of its own. Then the 818 fields under their names in the game, each with its painted picture in layers, ways out, regions, people and what
    they hand out; to draw on them: people as figures, the walking ground. The list *Story* has the points a field asks about.
  - *Script Tools*: the scripts of all fields, of the world's 13 parts and of all 562 battles in words, linked to maps, battles, things, cards and card players; Usage finds every script that names one of them.
  - *Data Browser*: 31 tables: things, equipment, abilities and what they cost, support abilities, actions, commands, statuses, shops, synthesis, 226 monsters, 562 battles with the chance of each group, fields, the
    100 cards, the 128 card players with their hands, the titles of a collector, battles on the world map, ways of travel.
  - *Gallery*: 480 figures (members, people and things of the fields, the party in battle with its weapons, the world's figures), 182 bodies of monsters, 178 grounds of battle and the 562 battles as they begin, the
    cards, the pictures of the menus. *Animation*: every motion of 2,728 figures, as fast as the game plays it (15 frames a second in battle, 20 on the world map, 30 in fields).
  - *Text*: 21,129 texts of the fields, 9,993 of battles, 712 of the menus and small games, and the names and help lines. *Music*: 113 songs and 1,060 sounds as MIDI, the waves of every set and 107 long recordings as WAV.
- Pixel Remasters: 6 more rules beside the Steam programs (99 in all, `tools/pixel_rules_oracle.py`): how a member grows, with a level in five games (hit points, magic points, strength and its kind, uses of spells, espers) and by doing in Final Fantasy II (weapons, shield, spells, dodging, guarding, hit points, the rest). FFSentinel `594f845`.
- Pixel Remasters: 37 more rules of battle beside the Steam programs (93 in all, `tools/pixel_rules_oracle.py`): the numbers that go into a rule (attack, blows, chance to hit, evasion and defense from what a
  member is and wears, and where the sums stop) and who acts when (how a fight begins, running, the order of a turn in FINAL FANTASY I to III, the gauge in IV to VI), with 40 kept cases each.
- **Final Fantasy IV (Nintendo DS)**, edition `ff4-nds`, read from the American cartridge (`.nds`, code YF4E), with a Patch field. The game runs on the program of Final Fantasy III for Nintendo DS, one version on.
  - *Maps*: 388 maps, scenes and summons. 248 of them show **the game's own map of the touch screen**, with ways, boxes, figures and areas where they stand in the game; the others are plans of the walking ground.
    To draw on them: the walking ground, the zones of battle, the squares that have to be walked. The notes tell the battles met by chance, the songs, who plays a scene and what comes after it, and what a map gives
    when all of it was walked. Scenes carry the titles of the game's Event Theater.
  - *Script Tools*: 389 files in the words of FFSentinel's 500 instructions, with links to maps, scenes, battles, things, flags and messages; for each monster **what it does**: its plan, the plans that take its place while something is so (confused, at a fifth of its HP, alone), and its answers
    to what was just done to it.
    A third group of the events holds **the 76 scenes that run inside battles** (`battle_ai.bbd`): who speaks when, what sets the stage of a boss, how the battles of the story are led. FFSentinel played each of them
    beside the cartridge's own program, with the same outcome. The page of a monster names the scenes of its battles, and the bosses' own deeds have words now.
  - *Battle Calculator*: a member at a level with gear, an ability, a condition, Focus and row against a monster: the blow both ways, a spell or any thing that can be used in battle, the gauges, how long a condition lies and
    what it does meanwhile (Poison, Sap, Doom), the commands Pray, Darkness, Twincast (with whom, what, for how much) and Recall, Steal and Throw, what is left. The rules gave the same numbers as the cartridge's own routines
    with the same draws (FFSentinel, `ff4-nds-rules.md`).
  - *Data Browser*: 100 tables, among them monsters, things with what they give and cure, what keepsakes teach, spells, conditions, battles, Twincast by pair, who calls whom, the help of the lower screen, shops, and growth and
    learning for each member; a monster shows its skin, a spell its largest film.
  - *Text*: 47,022 messages in English, French and Spanish, the party's thoughts by member, and what is still in Japanese.
  - *Gallery*: 308 screens, 36 menus, signs, 1,326 films of effects, 10,185 textures. *Music*: 56 songs as MIDI with their titles, 1,973 recordings as WAV, 1,218 sounds as MIDI.
  - *Saves*: the save of the cartridge or of an emulator (`.sav`, `.dsv`): members, things, monsters, settings, maps walked, flags, and what all games share. They are only read. No real save was at hand; the form
    was proved by the game's own program.
  - *Compare*: beside the Super Famicom game, the PlayStation disc or the Advance version, all put into the remake's numbers: monsters, weapons, armour, things, magic, what each member learns and when; with the first two also
    the members at levels 10 to 70 and what lies in chests, is sold and is met in each place. Of the cartridge's 224 monsters 211 have a partner, of its 256 things 247.
  - Not there yet: models, spoken lines, the two films. `ffd/titles/ff4nds/`; thirteen FFSentinel files are copied (`ff4_editions.py` and `ff4_editions.json` for Compare, `ff4_nds_deeds.py`, `ff4_nds_scenes.py` and `ff4_nds_scenes.json`, `ff4_nds.py`, `ff4_nds_maps.py`, `ff4_nds_media.py`, `ff4_nds_minds.py`, `ff4_nds_rules.py`,
    `ff4_nds_save.py`, `ff4_nds.json`, `ff4_nds_script.json`).
- **Rules of battle of the Pixel Remasters: FINAL FANTASY VI**, and with it the routines that work out an answer in all six games. Fifteen rules, each run beside the Steam program: one blow, spells, healing,
  elements, Throw, Steal, Tapir, and the 29 abilities and weapons with a word of their own (Mug, Gil Toss, Sketch, Chakra, Golem, Ragnarok, Force Field, Traveler, Barrier Change, Zantetsuken, Super Ball and more).
  In the older games also what a word does besides its answer: Dispel, Swap, Regenerate, Black Hole, the 33 summons of the Magic Lamp, whom Meteor and the like meet.
  `python tools/pixel_rules_oracle.py replay` checks all fifty-six rules without a game ([guide](docs/development/pixel_rules_oracle.md)).

### Changed

- **Final Fantasy IV (SNES, PlayStation), Data Browser**: *Spells learned* and the page of a spell also tell the spells a member knows from the start (level 0, as in the Advance version). They lie in a table of their own,
  0F/C8C0, and are the same in all versions but for the spells that the easier ones left out of FuSoYa's list.

## [0.69.0] - 2026-12-29

### Added

- **Final Fantasy VIII (PlayStation), all four discs.** Each has its own field in Project → Sources; load any of them, or several at once. The fields of all loaded discs stand in one list: 875 with
  the four, 22,513 lines of dialogue, and a map's notes say on which discs it stands. Everything else is the same on every disc, so one is enough for battles, menus, the world and music.
- **Final Fantasy VIII (PlayStation), Maps, layer *Particles***: flames, smoke, sparkles and flashes of 141 fields, drawn where and as the game lets them fly; the notes tell which burn on entering
  and which a script lights later. Reader: FFSentinel's `ff8_particles.py` (copied; its flight is equal to the game's own routine byte for byte).

### Changed

- **Final Fantasy VIII (PlayStation), Script Tools**: 336 of the 376 script commands have a name now (297 before), among them the two parties and the sealed abilities of the last castle.
- **Final Fantasy VIII (PlayStation)**: a scene with its figures is drawn about three times as fast; 13 more shared bodies carry the name of their member (as children, in space suits, in uniform).

## [0.68.0] - 2026-12-29

### Added

- **Pixel Remasters, rules of battle: FINAL FANTASY V** (`tools/pixel_rules_oracle.py`, no window yet): the 50 formulas behind the 112 words of weapons, abilities and things, one action on one target, what
  weapons, conditions, equipment and abilities make of the numbers, the 38 effects of a word and four small questions agree with the user's own Steam program on every case, up to 12,000 for one.
- **Pixel Remasters, rules of battle: FINAL FANTASY IV** (`tools/pixel_rules_oracle.py`, no window yet): eight rules that agree with the user's own Steam program on every case, up to 5,000 for one:
  an attack with weapons, the damage of a spell and healing, whether a spell lays its condition, whether a monster's blow does, Steal, Throw, the moves told by a word and which spell two cast together.
- **Final Fantasy III (Nintendo DS), Gallery**: *Characters*, the heads of the four heroes in all 23 jobs, also beside the jobs in the Data Browser; *Backgrounds*, the ten parchment
  maps, the drawings, what stands behind scenes, title and notices, the makers' names, and three maps of the Altar Cave that nothing in the game shows; *Interface*, the 81 menus put
  together from the game's own files (pictures, words in its letters, and a dotted line round what the program fills or where the hand goes), signs, numbers and windows.
- **Final Fantasy III (Nintendo DS), Music**: 59 songs as MIDI with the places and scenes that play them, 1,288 recordings as WAV and 397 sounds as MIDI.
- **Final Fantasy III (PSP)**, edition `ff3-psp`, read from the American disc (`.chd`): Data Browser, Text in English, French and Spanish, Maps, Script Tools, Gallery (the disc's own gallery with its
  titles, certificates of the jobs, the panels of the menus put together, effects, textures), Music (59 songs of the 3D game and the same 59 of the Famicom with their titles, as `.at3`; 401 short sounds
  as WAV) and Export. The disc holds the data of the Nintendo DS game; its program is encrypted, so the pages of battle are with that entry. `ffd/titles/ff3psp/`; three FFSentinel files are copied
  (`ff3_psp.py`, `ff3_psp_media.py`, `ff3_psp.json`).
- **Compare: Final Fantasy III on Nintendo DS and PSP.** Every table (28 of 30 are the same byte for byte), texts by their numbers, scripts map by map, pictures and plans. A line whose jump marks or shared
  routines only moved counts as the same.
- **Compare: Final Fantasy III on the Famicom beside its 3D remake** (Nintendo DS or PSP). Monsters, weapons, armour, things, key items, magic, experience and the jobs at four levels under the numbers of the
  remake, and three lists by place: what lies in chests, pots and walls, what shops sell, which monsters one meets by chance. The three lists also stand between Nintendo DS and PSP. What is which number is
  FFSentinel's `ff3_editions.json` (copied, with `ff3_editions.py`).
- **Final Fantasy III (Nintendo DS), Music**: with the PSP disc beside the cartridge the songs have titles, marked as borrowed.
- **Final Fantasy III (Nintendo DS), Gallery, two more pages**: *Battle effects*, the film of each of the 835 parts that throw pictures, cell beside cell, under the spell or thing that starts it and the
  makers' own name for it, also beside the spells in the Data Browser; *Tilesets*, 2,101 textures of the models, flat, with the monsters' skins by the monsters' names.
- **Final Fantasy III (Nintendo DS), Saves**: load the save of the cartridge or of an emulator (`.sav`, `.dsv`) in Project → Sources to read its three games and the quicksave: members, jobs, things,
  what the Fat Chocobo keeps, monsters beaten, records, settings and flags. They are only read. No real save was at hand; the form was proved by the game's own program.
- **Final Fantasy III (Nintendo DS), Maps**: *names of places* writes on a world what its parchment maps mark; a map's notes tell where the Legendary Smith may come and by which flag a place is known.
- **Final Fantasy III (Nintendo DS), Data Browser**: the tables of spells' and attacks' effects show the makers' names of effects and sounds and the spell they belong to.
- **Final Fantasy III (Nintendo DS), Export**: pictures, music and sounds are parts of their own.
  Three more FFSentinel files are copied (`nds_2d.py`, `nds_sound.py`, `ff3_nds_menus.py`), then three more (`nds_textures.py`, `ff3_nds_effects.py`, `ff3_nds_save.py`). Models (figures, monsters, maps) are still to come.
- **Final Fantasy VII (PlayStation), Maps**: the list *Story* shows a field at any point of the story: a new game, and every number the field's scripts compare the story's progress with
  (391 of 703 fields, 281 numbers). The scripts that run at once are followed with their conditions, so people come, go and move, and the picture shows the pieces they switch on then.
  Taken as in a new game: Cloud alone in the party, every other saved number zero. Reader: FFSentinel's `ff7_scene.py` (copied).
- **Final Fantasy VIII (PlayStation), Animation**: every figure plays its motions: the party in battle in all costumes and with each weapon in hand (weapons move with their owner, frame by
  frame), 143 monsters, the figures, vehicles and things of the world map, and 2,629 figures of the fields with the motions they have there. Turn, size, speed, single frames, save as picture
  or animated PNG, as for Final Fantasy VII. The pace of the fields (30 frames a second) is read from the program, that of battle (15) is by how it looks. Reader: FFSentinel's
  `ff8_actors.py` (copied).
- **Final Fantasy VIII (PlayStation), the menus**: maps carry the names the game shows for them ("B-Garden- Hall"; 252 of 303 fields name one). New tables in the Data Browser: shops and what
  Familiar adds, prices with Haggle and Sell-High, what every item does in the menu, what weapons are made of, the 377 rows of refining, 251 places, the 300 questions of the SeeD tests with their
  answers, the 425 pages of Information with their links, Angelo's tricks, and what a new game begins with. New page *Interface*: portraits of members and GFs, the 110 cards, 38 pictures of the
  menus. New texts: menus, Information, tests, tutorials and magazines, refining, places. Reader: FFSentinel's `ff8_menu.py` (copied).
- **Final Fantasy VIII (PlayStation), Data Browser**: the 110 cards with their numbers, element, picture and what Card Mod makes of them, and the 146 games of cards the fields offer: opponent, chance of
  his rare cards, levels of the others, how far he looks ahead. Reader: FFSentinel's `ff8_cards.py` (copied; its rules of a turn are equal to the game's).
- **Final Fantasy VIII (PlayStation), Music**: the 98 songs as MIDI with the places whose scripts load them, 6,044 waves as WAV, the game's 146 sounds as MIDI; a map's notes name its songs, and
  *Export* writes them. Reader: FFSentinel's `ff8_sound.py` (copied).
- **Animation** (Final Fantasy VII and VIII): dragging up or down looks at a figure from below or above.
- **Maps, *Story*** (Final Fantasy VII and VIII): a point at which the map looks the same as at the one before it says so.

### Changed

- **Final Fantasy VIII (PlayStation), Characters and Monsters**: pictures are painted by the fast painter, 256 × 256 with a clear ground (521 of them in 36 seconds); weapons carry their names
  from the kernel's table and stand in their owner's hands; 39 shared bodies of the fields say whose they are.
- **Final Fantasy VIII (PlayStation), Data Browser**: GFs carry their own name before that of their attack, things not used in battle count from 33 as the game counts them, two members without a
  name in the kernel have theirs. The empty page *Battle effects* is gone until the shows are decoded.
- The Animation page is one page for all games whose figures are polygons (`ffd/titles/motion_tab.py`, bodies in `ffd/titles/actors.py`); it lists a group of figures when it is first opened.

### Fixed

- **Final Fantasy VIII (PlayStation), the world's list *Story***: a new game begins in state 0 of the world, not in state 1; the Missile Base was missing from its map. Each state now says from
  which progress it counts and what changes: 482 the Missile Base is gone, 570 the two Gardens have left, 1750 Esthar is on the map, 2562 other monsters in the east.
- **Final Fantasy III (Famicom), chests**: a spell in a chest was shown as a battle; it is that spell. Sixteen maps hold gil in their chests, which was shown as the item whose price it is; a battle comes from the
  number of the chest, and names its monsters now. Arrows come by twenty. All of it as the cartridge's own routine does.
- **Final Fantasy III (Famicom), maps that share a layout**: a door, chest or event that belongs to another map of the same layout says so ("in the room of map 144"), and a chest is listed on the map where one can
  stand beside it. 410 maps instead of 285 tell which place they lie in, a floor too ("B2F, Nepto Shrine").
- **Final Fantasy VII (PlayStation), Maps**: a field's picture had the first state of every movable piece painted over it, whether its scripts show it or not (a temple in mid-collapse, one
  field all black). Only the pieces switched on are drawn now.

## [0.67.0] - 2026-12-28

### Added

- **Final Fantasy VIII (PlayStation), Maps**: the world map, drawn from above with every polygon in its own picture as the game's program paints it (1,024 by 768 dots; water, roads
  and rails included). The list *Story* holds the five states of the world (a number of the saved game; a new game is state 1): in each, other segments of the land stand in for parts
  of the map, as the program's own lists say. Marks: the 53 doorways into fields with the span of the story's progress in which each is open, the way one goes and the field (a
  doorway that is not on the map in the chosen state is listed with no place), and the draw points that count in that state with the spell each gives. The notes list what one meets
  in each region on each kind of ground, with each battle's share. Reader: FFSentinel's `ff8_world.py` (copied). The figures, vehicles and things that stand on the world are marked too
  (*People*), each with its span of progress and a jump to the script that puts it there.
- **Final Fantasy VIII (PlayStation), Script Tools and Text**: the world map's four parts of scripts (154: ways into fields, things, a number for four doorways, events) in words, line by
  line, in a group of their own, linked to the fields and battles they lead to and found by Usage; the world's 151 texts and the names of 30 ways into fields.
- **Final Fantasy VIII (PlayStation), Characters, Monsters and Backgrounds**: the party in battle in its costumes with all 27 weapons that have a body, the seven figures that walk the
  world, its 33 vehicles and things, the 143 monsters, and the 163 grounds of battle with their sky, painted from their polygons and pictures. The place from which a ground is seen is
  the reader's choice; the ways of the game's camera are not read yet. A monster's picture and a battle's ground also stand beside their records in the Data Browser. Reader:
  FFSentinel's `ff8_bodies.py` (copied).
- **Final Fantasy III (Nintendo DS), Battle Sandbox**: a battle played turn by turn by the game's own rules. A party of up to four (job, level, job level, gear, row; *Dress from shops*
  picks the strongest things shops sell for the level), any battle of the cartridge, the ground, a guest, and the Invincible's guns. Each member gets an order: the commands of his job,
  his spells with the uses left, things, whom to aim at. The page tells what each action did, who fell, and what the battle left: experience, gil, a thing, levels. The same seed and
  the same orders give the same battle. Every step is one of FFSentinel's rules that left the same bytes as the cartridge's own routine; the order of the steps is read from the program.
- **Final Fantasy III (Nintendo DS)**: who may hold, wear and cast what is read. The Data Browser names the jobs of every weapon, piece of armour and spell, and shows each job's four
  commands and its passive (*Jobs: commands*); the Battle Calculator offers only what the chosen job may wear.
- **Final Fantasy III (Nintendo DS), Maps, Script Tools and Export.**
  - **Maps**: all 352 maps and the four worlds as plans from above, painted from the ground the game walks on (its 3D models are not read yet). The higher a floor, the lighter;
    what cannot be reached from the exits is dark; the colour of an edge says whom it stops: people, the canoe, ships, airships or the camera. The worlds are put together from
    their squares, with the mountains the Invincible can hop over marked in green. Marks: exits with where they lead, the lock and who may pass (some doors open only for a party
    that is small, or for toads), the places scripts ask about, figures, and boxes with what is in them and the battle that guards them. *Draw* colours the zones of battles or the
    kinds of floor. The notes list the songs, the battles of each zone and how often they come, rare battles and floors that hurt. A double-click goes on to the map, the script or the thing.
  - **Script Tools**: all 357 script files in words, map by map: every script of a figure with all it can reach, messages, things and battles by name, places in units and angles in
    degrees. Find usage takes things, battles, maps, flags, messages and instructions. *Monster scripts* shows the rule every monster acts by with its own numbers.
  - **Export**: tables, texts, scripts and plans.
  Two more FFSentinel files are copied (`ff3_nds_maps.py`, `data/ff3_nds_script.json`). Pictures, sound, saves and the 3D models are still to come.
- **Final Fantasy III (Nintendo DS)**: the Battle Calculator has two more parts. *A turn*: who acts first (also with the chosen spell), the monster's actions in a turn, what
  poison and the airship's guns take from it. *What it leaves*: experience, gil, how often it leaves a thing and which, and what an action is worth to the job and to a hand
  (points, and the actions that make a job level). The Data Browser has *Guests who fight beside the party* (`npc_parameter`) with every field named: level, the five values,
  weapons, what each guest does and how often, and the lines it says. FFSentinel's rules now hold the battle whole (a whole action, the fallen, the end of a turn, guests,
  rewards); the pages show what of it is a number to look up. In *Battles* the second number of each kind is now `count_below`: the count of a kind is the larger of its
  least and a draw below that number, which is how the game makes up a battle (FFSentinel's `formation`).

- **Rules of battle of the Pixel Remasters (oracle, tests, guide)**: FINAL FANTASY III is complete with ten rules: an attack with weapons (weapons, bow and arrow, harp, fists, a monster;
  elements, rows, Barrage, Jump, Bladeblitz, Guard), the conditions that weapons add, a number as conditions leave it, healing, the damage of a spell, whether a spell lays its condition,
  Steal, Throw, a monster's added condition, the abilities told by a word. Each agrees with the routine of the Steam program on 600 to 6,000 cases drawn by chance (FFSentinel `f4a3306`);
  forty kept cases of each are checked without a game. Guide: `docs/development/pixel_rules_oracle.md`.

### Fixed

- **Rules of battle of the Pixel Remasters**: a monster of FINAL FANTASY tries to lay its condition until one blow succeeds, not with every blow that lands. The test bench did not keep
  the count of a list in memory, so rule and bench agreed on the mistake; both are repaired and all rules were run again.
- **Final Fantasy VIII (PlayStation), Maps**: a way out of a field to a number below 72 leads to the world map; it was shown as a field that is not on the disc. It opens the world now.

## [0.66.0] - 2026-12-28

### Added

- **Final Fantasy VIII (PlayStation, first disc)**: a new entry, read from your own disc (`.chd`, USA). Maps: the 303 fields with their painted pictures, the ways out, and two boxes
  that draw the figures where their scripts put them in a new game and the edges of the walking ground. Script Tools: every script of every entity in words, linked to the fields
  they lead to, and what each monster does in battle. Data Browser: the 26 tables of the kernel, 143 monsters, the battles, and the fields with the numbers of the story's progress
  they ask about. Characters: the shared bodies of the cast and the figures of the fields, painted. Text and Extract. A list *Story* above a map chooses the point of the
  story it is shown at: a new game, or any number the field's scripts compare the progress of the story with; the people and the marks follow. A first version: the world map, menus, sound, saved games,
  monsters' bodies and the other discs are not decoded yet. Readers: FFSentinel's `ff8_*.py` (copied; `ffsentinel_sync.py` lists them).
- **Maps of any game**: a page shows the list *Story* for a game whose reader offers `map_states(number)`; `objects(number, state)` and `map_image(number, layers, state)` take the
  choice. Final Fantasy VIII is the first; the other games still show a new game.
- **Pixel Remasters, rules of battle** (`tools/pixel_rules_oracle.py`, [guide](docs/development/pixel_rules_oracle.md)): the rules are written out as plain functions and each is run beside the routine of the user's own Steam program
  on cases drawn by chance; both must give the same answer after asking for the same chance in the same order. FINAL FANTASY: all five routines (attack, spell damage, healing, conditions, the spells told by a word). FINAL FANTASY II: all seven (attack,
  the conditions a blow adds, the attack a hand brings, spell damage, healing, a spell that lays a condition, the spells and weapons told by a word). `replay` and `tests/test_pixel_rules.py` check every rule against forty kept cases with no game and no emulator. Rules, bench and kept cases are FFSentinel's (`pr_program.py`, `pr_oracle.py`,
  `pr_rules.py`, `data/pr_rule_vectors.json`); running a routine needs the optional `unicorn`.
- **Final Fantasy III (Nintendo DS)**, edition `ff3-nds`, read from the American cartridge (`.nds`, code AFFE): Project → Sources has a card for it with a Patch field (the patched copy is then what is read), and the game stands under
  *Final Fantasy III* beside the Famicom cartridge and the Pixel Remaster. Three pages so far (owner, 2026-12-28: add the game now, maps and scripts when they are decoded):
  - **Data Browser**: the cartridge's 30 tables and its 20 shop files, a row a record: monsters, things, weapons, armour, magic (with songs, summons, Terrain and the monsters'
    attacks), key items, jobs, commands, battles, drops, grounds, experience. A number that names another row shows its name and links to it; elements and states show the
    names of their bits; every field says what it is, how sure that is and where in the program it was read. Bytes that no field names yet are marked.
    A monster's two special attacks show their percent and the share of HP below which they are used; a special attack that is a list of spells shows the spells.
  - **Text**: all 6,950 messages of the 210 message files under the numbers the game knows them by, and one list of the 1,197 messages the American cartridge still holds
    in Japanese. Search takes words or a number.
  - **Battle Calculator** (under Battle Sandbox): a member of any job and level with what it wears, against any monster: its numbers, a blow (damage, hits that land, misses,
    critical hits), a spell (damage, mending or the chance of its state) and the chances of Provoke, Throw, Run Away, Flee and Steal. The rules are FFSentinel's, each run beside
    the cartridge's own routine until both left the same bytes; a rule with chance in it is tried 1,000 times with draws from a fixed seed.
  Not there yet: maps, event scripts, pictures, sound, saves, Compare and Export. `ffd/titles/ff3nds/`; four FFSentinel files are among the copied ones (`nds.py`, `ff3_nds.py`,
  `ff3_nds_rules.py`, `data/ff3_nds.json`). Tests: `tests/test_ff3_nds.py` (set `FF3_NDS_CARTRIDGE` for those that read the cartridge).

## [0.65.0] - 2026-12-28

### Added

- **Final Fantasy VII (PlayStation), Maps**: two boxes beside the marks, *People as figures* and *Floor*. The first draws every person where the script that runs at once
  puts them, standing as a figure in its first frame, turned to its facing and hidden behind the parts of the picture that lie nearer; people the script hides at first
  are left out. The second draws the edges of the floor's triangles as the field's camera sees them. A page shows such boxes for any game whose reader offers
  `map_layers`; `map_image(number, layers)` takes them. The reader is FFSentinel's new `ff7_scene.py` (copied; `ffsentinel_sync.py` lists it). How sure: the facing from
  804 ways between fields (mean cosine 0.89 against 0.15 for the next reading), size, stance and depth by eye on four fields.

- **The six Pixel Remasters (Steam)**: Final Fantasy to Final Fantasy VI each have a new entry, *Pixel Remaster (Steam)*, under their own title beside the older versions. Choose the folder Steam installed (or the `.exe` in it); nothing in it is changed.
  Every floor drawn dot for dot with its ways, people, chests and events; every script in words, linked to floors, tables and other scripts, with a search for uses; the game's own 91 to 96 tables with each number beside what it leads to
  and each column's meaning and how sure it is; figures, weapons, monsters, sheets of squares and grounds; all texts in twelve languages behind their keys; everything exports. An unpacked package of the Android version in the second field stands beside
  the Steam version on **Compare**: rows, texts by key, scripts line by line, pictures and floors. Sound, saves and battle effects are not read yet. Readers and meanings are FFSentinel's (`pr_*.py`, `data/pr_*.json`).
- **Pixel Remasters, Script Tools**: a `SysCall` names its routine and says what it does (`SysCall PayMoney: takes the gil of register i7 ...`), for all 1,020 routines of the six games, with the variable that scripts test after it. A name for which the
  program has no routine says so.
- **Ports → Tilesets for Dimensions** (Record Keeper edition): takes the dungeon maps of *Final Fantasy Record Keeper* apart into their 16 × 16 squares and lays these out as tilesets of *Final Fantasy Dimensions*: 512 × 512, every dot doubled,
  tile 0 empty, at most 256 colours. Whole things, such as a house or a tree, stay together on the sheet as on sheets made by hand. Squares that differ only in a pattern of shading count as equal. Maps that share squares share a sheet. Every map comes along as a picture, for the editor Tiled and as tile words. As PNG and, if you like, as files of the Android game, named by map or `mc80_0` onwards. Also `tools/ffrk_tilesets.py`.

## [0.64.0] - 2026-12-28

### Added

- **Final Fantasy VII (PlayStation)**: a new entry, read from the first of the three discs (`.chd`, USA). 703 fields with their doors, people and finds, and the three world maps; all 703 field scripts, 207 world scripts and 363 battle scripts in readable form; 21 linked tables
  (monsters, 996 battles, attacks, limits, items, weapons, armour, accessories, materia, shops and who opens them, everything found on the way, levels, races and more); 56,000 lines of dialogue and every menu text; 93 songs and 721 sounds.
  Figures are solid bodies in this game: 5,900 of them (every figure of every field, the world map and battle) are painted standing, with 87 grounds of battle, faces, letters and the picture sheets of spells and moves. Everything exports. **Animation** plays every motion of every figure, fighter and monster, turns it with the mouse and saves it as an animated PNG. Spells do not move yet: their programs are only listed with who uses them.
- **Final Fantasy Record Keeper (Android, global version)**: a new entry, read from the data folder `com.dena.west.FFRK` of a phone or from an archive of it (the servers closed in September 2022). 23 tables, 348 dungeon maps, 35,700 pictures,
  284 scripts of enemies in readable form, texts, and with the Japanese app beside it 13 songs and 60 sounds. Cookies and sign-in files in the folder are never opened. FFOracle brings a list of names for 624 figures, which the files number only; everything else is read from your files.
- **Animation, Record Keeper**: heroes, bosses, enemies, summoned beasts, all 3,032 abilities, 557 theatre scenes, grounds, maps and menus play as in the game, with a list of what happens at which frame. Step, change speed and size, save a picture,
  or save the whole move as an animated PNG with a clear ground.
- **Battle Calculator, Record Keeper** (Battle): damage, critical damage, healing, limits, chains, hit chance, turn times and the Soul Break gauge from the game's own rules, with a curve that shows where more attack stops helping.
- **Ports, Record Keeper heroes for Final Fantasy Dimensions**: a hero of Record Keeper is as large as a figure of the phone game, so all 311 heroes and outfits can become the battle sheet of any job and member, with the small sheet of the menus, and 143 of them
  a member's own sheet with the walk in four directions. The page shows every move beside the original, and *Build* writes a new `main.obb` or a folder for FFSeraph.
- **Ports, everything of Record Keeper by game**: all characters and monsters of Record Keeper as sheets in the layout of Final Fantasy Dimensions, without replacing anybody there: `Characters/Final Fantasy VII/Cloud/...`,
  `Monsters/Final Fantasy V/Iron Claw/...`, with a list `index.csv`. Battle sheets with their menu sheets, sheets that walk in four directions (also for 400 people of the theatre), heroes shrunk and as frogs, and bosses and enemies as still
  pictures. Write everything or only the games and characters you select, as PNG and, if you like, as files of the Android game. Also `tools/ffrk_sheets.py`.
- `tools/ffsentinel_sync.py --only TEXT`: copy single readers from FFSentinel while others are still being worked on.
- **Saves** (Project): the saved games in the scratchpads of *Final Fantasy* and *Final Fantasy II* for i-mode phones and on the user disk of *Final Fantasy* for MSX2, which has a field of its own in Sources. Members side by side with
  everything they wear, magic, things, words learnt, place, gil and time, opened chests with what they held, and the flags of the story with the events that use them. They are only read; *Save as JSON* and the export write them out.
- **Effect Player for Final Fantasy V (Android)**: all 620 effects play, under the names of the spells, weapons, throws, monsters' attacks, scenes and battle backgrounds that show them. A stroke swings the weapon you choose.
- **Effect Player for Final Fantasy IV, V and VI (SNES)**: spells, summons, weapons, items, tools, commands and the attacks of monsters play as in the game, 306, 504 and 390 of them, because the battle program of your own cartridge does it:
  FFOracle runs it on a bench and draws what the picture chip would. Choose who acts, against which monsters and on which background; play, step, change speed, leave out layers. A list says which step of the animation script and which sound
  effect comes at which frame, and a double click goes there. A show can be saved as a picture, an animated PNG or a GIF. Japanese and American cartridges, Easy Type and the RPGe translation work.
- **Effect Player for the PlayStation editions of IV, V and VI and the Advance editions of V and VI**: they have the scripts of the cartridge, whose shows stand in under the names of the edition, marked as borrowed, when the cartridge is loaded too.
- **Effect Player, Final Fantasy Dimensions and Final Fantasy V (Android)**: effects inside effects play (1,252 layers in Final Fantasy Dimensions and 1,982 in Final Fantasy V were left out before), and an effect with colours of its own shows them by name: *Osmose* is *Drain* in blue,
  a hit takes the colour of its element.

### Changed

- **Effect Player**: more room for the names, and the buttons for pictures no longer fall off the edge.
- **Data Browser, Final Fantasy V (Android)**: the four effects of a spell say when each is shown: on every target, on the whole party, on all monsters, or as the blow of a Spellblade.

## [0.63.0] - 2026-12-25

### Added

- **Final Fantasy and Final Fantasy II for i-mode phones** (Japan, 2004 and 2005; `.sp` scratchpads, each with its `.jar` beside it): two entries, with every dump apart and all of them joined, as for Final Fantasy IV on phones.
  Joined, everything stands once and the songs and sounds of every phone stand side by side, under the titles that the songs themselves have. Known are the dumps of `P900i`, `P900iV`, `N900iS` and `N905i` for the first
  game, of `P900iV` and `P901iS` for the second; another phone has a field of its own.
  Final Fantasy: 14 tables, 68 maps, 546 events, 852 texts, 218 songs and sounds (MIDI). Final Fantasy II: 14 tables, 306 maps, 1,156 events, 1,738 texts, 139 songs and sounds. Pictures of both: people, members in battle,
  monsters, sets of squares, grounds, weapons and spells in battle, signs and titles. The *Origins* disc lends its English, marked, wherever the older Japanese version says the same: 312 of 334 and 435 of 725 lines, and names of all kinds.
- **Final Fantasy for MSX2** (Micro Cabin, 1989; the game disk as `.dsk`): the Famicom game byte for byte, with pictures, songs and a program of its own. 13 tables, 62 maps in the MSX's pictures, 753 events, 871 texts, 125 pictures of
  members, weapons and people, 128 monsters, 16 grounds, 59 spells in battle, 21 songs and 18 sounds (MIDI). The disk with the English translation, a patch, or the American cartridge gives the English beside the Japanese; the
  translated disk can be read by itself too.
- **Compare** of the MSX2 and the Famicom shows what the port changed: two bracelets are much cheaper, the changed black belt keeps its magic defence, battles come as often at sea as on land, towns have no battles in their lists, one
  line is mended, twelve people say something else, two songs have changed places and one is on the disk but never played. The Data Browser says where the program follows another rule: a weapon's critical value counts here.
- **Script Tools** writes what the phones' little machine with a stack reckons as one line a statement: `if map is not 252, goes on at 0012`.
- **Compare** for both: among the dumps, and beside every other edition, with things, chests, shops, inns, lines and maps under the older numbers. What it shows: the first game mends the Flame Sword and the Ice Brand (fire and ice again; on
  the WonderSwan Color and in *Origins* they are one bit off) and the sum in one chest; the second has the prices, chests and monsters that everybody knows from *Dawn of Souls*, on the maps of the WonderSwan Color.
- **Games made with FFArchitect.** *Project → Sources* has a field for an `.ffgame` file. It lies over the loaded Android game data in memory, and every page shows the game: maps, texts,
  records, pictures, songs. A `.ffdproj` project keeps it. [Guide](docs/formats/ffgame.md)
- **The Save Editor edits the saves of such games** with their own names, records and maps. It takes the game file from Sources or from FFSeraph's library beside the save, or asks for it;
  it never shows the original's names for another game. `tools/ffsave_edit.py` has `--game FILE`.
- Saves with **boosts** (FFSeraph 0.3.x) open, and the Settings page changes them. Suspended sessions of FFSeraph 0.2 and 0.3 can be looked at.
- **Rebuild the lost phone chapters in one go**, from your own Android `main.obb` and the chapter dumps that are left: *Ports → Lost chapters* in the window,
  `tools/bridge.py rebuild --obb --dumps --out`, or the small stand-alone `tools/chapter_rebuilder.py` (a window of its own, or `--run`). It arranges the four songs, builds the
  nine lost chapters and the dumped ones with the doors of the Finale, and writes a report and a README. About five minutes. Dumps are known by their header, whatever they are called;
  fewer dumps work too, with more of Android's pictures (Chapter 1 alone does not: its magic list is an older one).
- `tools/chapter_rebuilder.py` is what FFTrainman packs into its releases.
- **The phone game in English**: `tools/bridge.py texts` (and *English texts only* on the page, `--texts` in the stand-alone tool; a whole rebuild makes it too) writes `english.ftlang` for FFTrainman from Android's texts.
  Both editions hold the same Japanese text, so 1,946 of 1,946 story lines of the dumps, their speakers and every name find their translation. Equipment that Android changed gets its description from the parts that Android's
  pairs teach. About 200 texts that only the phone has are our own translations (`data/phone_texts.json`, by key, without the Japanese).

### Changed

- Compare puts the names of the twelve classes of Final Fantasy side by side in every edition; the WonderSwan Color and *Origins* keep four unused names between them.
- Songs of Final Fantasy IV and *The After Years* on phones: a fourth form of the phones' music file is read, and no song fails any more.
- Rebuilt chapters use the **monster drafts** of `data/palette_shape_candidates.json` (the phone's shapes in colours found by comparison) before a stand-in from Android's picture:
  13 pictures over the twelve files. The report lists them apart; `--no-drafts` leaves them out.
- The songs of rebuilt chapters no longer need scipy, and ffmpeg only without `soundfile`. The songs are byte for byte the same.

### Fixed

- **Formations of Final Fantasy** (WonderSwan Color, *Origins*, *Dawn of Souls*, PSP, 3DS, Android): the kind of line-up was read from the record before. Beside the Famicom 24 formations differ now instead of 96.
- The rebuilt Dancer chapter shows its name on the title: a dump has the effect for it but not the picture, so the place stayed empty.
- A dumped chapter "with doors" keeps the battle pictures and animations of its own dump, whichever chapter was built before it. The result no longer depends on the order.

## [0.62.0] - 2026-12-25

### Added

- **Final Fantasy II, 20th Anniversary Edition** for **PSP** (`.chd`, Europe) and the old **Android** version (`.apk` with its expansion file, `.obb` or the `.zip` that holds it): two entries, one game.
  The *Arcane Labyrinth* is in it: 66 maps, 30 words to learn, 135 chests, 17 formations, `Deumion` and the seven forms of `Phrekyos`, nine weapons, the spells Destroy and Revive with their tomes. 459 maps, 14 tables,
  2,236 events (2,240 on Android), 122 looks of people, 85 faces, 11 members in battle, as toads and small, 177 monsters, 58 grounds, 76 weapons, 2,978 texts (2,992), 27 songs under the titles of the game's own player
  and 376 sounds (Ogg Vorbis, from Android), 699 sounds of the disc as WAV, and the disc's gallery: 95 drawings for the game and stills of its film.
- **How the Arcane Labyrinth works**, read from the Android program: a new table, *Words of the labyrinth*, says for each of the 45 words which of the nine weapons it gives points for (the last floor gives the one with
  most) and which words belong together. The word before decides how often one meets monsters on a floor and what lies in its chests: a chest names its three contents.
- **They lend to each other what one of them lacks**, and everything borrowed says so. The PSP's program is encrypted, so names of things and monsters, numbers, people and ways come from the Android version; the disc alone
  shows its texts, all 1,270 scripts, maps and pictures. The app without its expansion file can borrow those from the disc. Formats and evidence are in FFSentinel's `ff2-psp.md`.
- **Compare** for both: beside each other, *Dawn of Souls*, *Origins*, the WonderSwan Color and the Famicom.

### Changed

- **Compare** beside *Dawn of Souls*, Final Fantasy II: messages that nobody says, which hold the name a developer gave them, count as empty; the messages that are new since *Origins* are matched by their numbers.
- What a thing is told once wherever the message says it again for narrower windows.

### Fixed

- *Dawn of Souls*, Final Fantasy II: the page Maps named a wrong formation for the guarded chests of *Soul of Rebirth*.

### Fixed in the bridge

- Doors between chapters: a script that names the other chapter once for two doors (a passage with two ends) had only the first arrival moved to the phone's picture; the player stood in a closed room.
  Where Android widened a room and drew it anew, the events that both versions have now tell how far it moved, also when only one side moved (Chapter 1, map 901, was a closed room);
  scenes and vehicles arrive where the dump lets them. Before, exits of some 60 rooms of the dumped chapters stood several cells beside their stairs in the files "with doors".
  Four rooms that Android built anew, more than twice as large, keep Android's size where the Finale visits them.
- `tools/bridge.py check` stopped when the dump that shows a chapter's opening was the one left out.

## [0.61.0] - 2026-12-25

### Added

- **Final Fantasy, 20th Anniversary Edition** for **PSP** (`.chd`, Europe), the **Nintendo 3DS** version (a decrypted `.cci`, `.cxi` or `.cia`, Japan) and the old **Android** version (`.apk`): three entries, one game.
  *Labyrinth of Time* is in it: 48 maps, 247 formations, eight forms of its master, eight weapons and pieces of armour, 13 chests, the monsters by the minutes that one has been inside. 260 maps (120 on Android),
  17 tables, 2,959 events (1,746), 239 looks, 203 monsters, 238 grounds and 67 weapons as they are swung, 3,469 texts, 39 songs under the titles of the game's own player and 275 sounds as WAV (from the 3DS).
- **They lend to each other what one of them lacks**, and every borrowed table, note and song says so. The PSP keeps maps, pictures and words in the open, but its numbers and scripts sit in an encrypted program: with
  the 3DS version or the app beside it they are filled in from there. The app fetched maps, pictures and words from the publisher: the PSP or the 3DS version lends those. Alone, the disc shows names, texts, maps and
  pictures, the app its tables and scripts without names. Formats and evidence are in FFSentinel's `ff1-psp.md`.
- **Compare** for the three: beside each other, *Dawn of Souls*, *Origins*, the WonderSwan Color and the Famicom. What is new since *Dawn of Souls* stands after what both have.
- Data Browser, Final Fantasy: a chance of nothing says "never".

### Changed

- **The rule of each monster** of *Dawn of Souls* is complete: whom it picks, how it draws spells and acts, when it flees, read from the Java of the Android version and checked in the cartridge.

### Fixed

- *Dawn of Souls*, Final Fantasy: it has 212 maps, not 211 (the last, a floor of Hellfire Chasm, was missing and the one before it lacked its dungeon), and 369 formations, not 372 (three rows were text).
- *Dawn of Souls*, Final Fantasy: **what a thing does in battle** was read from the wrong field, so weapons, armour and things named a wrong spell or none. The list that the game uses is read now.
- *Dawn of Souls*, Final Fantasy: chances of a monster's spells are of 200 and those of its acts of 128, not of 129; commands 60 to 7D, AA and AB have names.

### Added by the bridge between the phone and Android

- **Stand-ins in rebuilt chapters.** Missing characters, monsters and tile sheets are Android's pictures in the phone's style instead of magenta stripes; `report.json` lists them apart as not approved.
  `--missing placeholder` keeps the old way.
- **The open world of the Finale** (`ffd/bridge/ends.py`): the 147 doors of its first part into earlier chapters, the three of the second and the 150 ways back stay in the rebuilt files, for FFTrainman, which
  opens the other chapter's file there. `tools/bridge.py build 0,3,4,5` writes the dumped chapters "with doors". `--closed` leaves the ways out.

- **Android's effects for the phone** (`ffd/bridge/effects.py`). 256 effects that no dump has (93 of battles, the lights, rain and magic circles of maps, the pictures of the credits) are played with the
  Android model and written as phone records with their pictures and animations: 15 frames a second, half size, few colours, pictures of their own for tints and sizes. They replace the plain hit.
  `--plain-hits` keeps the plain hit for battle effects (about 0.5 MB less a chapter).
- **A gallery of what is left and what was rebuilt** (`tools/bridge_gallery.py`): every texture, effect, map and song beside Android's, counts by kind, filters, and buttons that note a judgement and save it as
  `gallery_choices.json`. The page is for the owner's disk; it holds pictures of the game.
- **Openings as on the phone.** Rebuilt chapters show logo, part and chapter name the way the openings of the dumps do; Android's titles for other languages go.

### Fixed in the bridge

- Rebuilt chapters, found by running them in the original program: map effects that were missing, a 32nd figure on a map, a third party or bag, doors that open a picture they do not have, commands for events
  without a figure, the confirm key in a flight over a world map, names in angle brackets in battle texts, a monster that changes its picture right after an action, and the wait for a battle message that is to stay (Finale 1, one battle) each stopped it.
- Rebuilt chapters hold the pictures a monster changes into during a fight (the last boss's other forms, and seven more), and monsters drawn as characters (numbers from 512 on) take them from the character
  sheets; those had been counted as missing pictures. Colours that neither edition has are the picture's first ones, not magenta.
- Android numbers the title effects (bank 7) anew; the numbers of converted scripts are translated.
- `bip.dat` of a rebuilt chapter holds the pictures of all dumps, not of one.
- Rebuilt chapters: tiles that only Android's sheets have are drawn into the phone's sheets and keep their numbers, and the ways of tiles come from Android. Closed doors stopped the story of Dusk.
- Rebuilt second part of the Finale: the last battle stopped because a background that only its script names was missing; the card after it stopped because the figure it stands on was missing; in the last hall
  the confirm key could put the player aboard a person for good.
- Rebuilt chapters: battle backgrounds with all palettes that their maps ask for.
- Rebuilt first part of the Finale: ways to a map that the phone had narrower (the last hall) led outside it.
- Phone-style pictures: one new colour for each colour of the phone, from the places where Android's colour is nearest (monsters 98 % right, before 94 %); tile sheets are no longer recoloured.

## [0.60.0] - 2026-12-25

### Added

- **Final Fantasy I & II: Dawn of Souls** for **Game Boy Advance** (`.gba`, USA): one cartridge, two entries, **Final Fantasy** and **Final Fantasy II**. Maps: 211 and 393 with people, ways,
  chests and what is met there, *Soul of Chaos* and *Soul of Rebirth* included. Data Browser: 17 and 14 tables with their links; two of them are the four dungeons of *Soul of Chaos*, floor by
  floor, and what their chests hold by depth. Script Tools: 1,818 and 1,309 events, and the rule of each monster. Gallery: classes and members, people, 195 and 169 monsters, sheets of
  tiles, grounds, and the weapons as they are swung (how spells look is not read yet). Text: 3,186 and 2,240 texts. Music: 634 songs and sounds as MIDI and 354 waves as WAV, one list for both games. Export of all of it, and a
  Patch field. Formats and evidence are in FFSentinel's `ff1-gba.md` and `ff2-gba.md`.
- **Compare** for these two: beside *Origins*, the WonderSwan Color and the Famicom. Things are put in the numbers of the other edition first, since this version gave weapons, armour and things one numbering.
  Of the first game's event scripts it counts what they do to the story (flags, things, people, battles, ways), because its scenes were staged anew; those of the second game are matched line by line.

### Fixed

- Final Fantasy, PlayStation: maps were drawn with their rooms closed, so that chests and people stood on a roof. They are drawn open, as on the other systems, and the Gallery shows both states by name.
- A disc could give an error when several pages read it at the same moment, for example right after starting on Maps. The same holds for the archive of Final Fantasy VI for Android.

## [0.59.0] - 2026-12-25

### Added

- **Final Fantasy Origins** for **PlayStation** (`.chd`, USA): one disc, two entries, **Final Fantasy** and **Final Fantasy II**. Maps: 118 and 332 with people,
  ways, chests and what is met there. Data Browser: 16 and 14 tables with their links, the levels of the easy game of the first among them. Script Tools: 990 and
  1,207 events in the disc's own English, and the rule of each monster. Gallery: classes and members, people, the vehicles of the second game, 128 monsters
  each, squares of the maps, grounds, drawings, and the pictures of weapons and spells of the second game. Text: 1,900 and 2,714 texts. Music: 44 and 27 songs and
  111 and 655 sounds as MIDI, 579 and 2,735 waves as WAV. Export of all of it. Formats and evidence are in FFSentinel's `ff1-psx.md` and `ff2-psx.md`.
- **The official English beside the WonderSwan Color.** *Origins* translates that version line by line. With the disc loaded its words stand beside every Japanese
  line, name and description, marked `[Origins: Goblin]`; without it the words of the American Famicom versions are used as before. What the disc left in Japanese stays so.
- **Compare** for these two: beside the WonderSwan Color and the Famicom. Beside the WonderSwan Color the event scripts are matched too, map by map and script by
  script: a line counts as different only when its command does something else, not when a place, a number of a text or the unit of a pause moved.
- **The end of a rebuilt chapter as on the phone** (`ffd/bridge/ends.py`): the card "To be continued..." on the ground of the chapter's title, then the save for the next chapter. Android's
  files still hold the phone's save maps of Memorist, Dancer, Paladin, Ninja, Dusk and the first part of the Finale; Dragoon and the second part get one after Ranger's.
- **Android pictures in the phone's style** (`ffd/ports/phone_style.py`): stand-ins for the 739 textures of characters, monsters, tile sheets, grounds and effects that no phone file
  holds, so that both styles no longer meet on one screen. Where the phone has the same picture in other colours, its shapes are kept and recoloured (181 textures); the rest is brought
  to the phone's big pixels and number of colours. Used by FFSeraph's launcher. Names of chapters and logos stay as they are.

### Changed

- Compare lists every script of the WonderSwan Color versions by its number, not only those that maps start.
- Data Browser, WonderSwan Color: what a thing or spell does shows the borrowed English as well.

### Fixed

- Rebuilt chapters started again at their first map instead of ending, because Android goes straight on into the next chapter there.
- Crystals and doors that lead into the maps of another chapter are left out; the phone would have looked for the map in its own chapter.
- Branches behind flag 5:10 (the open world of the Finale) are closed in the chapters before it, as in the dumped ones.
- Final Fantasy II, WonderSwan Color: the place that a way leads to had its two numbers changed round.
- The card game of Dancer (map 9999) wrote behind the phone's variables, because of a slip in Android's script that does no harm there.

## [0.58.0] - 2026-12-24

### Added

- **The bridge between the phone and Android** (`ffd/bridge`, `tools/bridge.py`): maps, events, dialogue, tables, formations, battle scripts, field animations and
  pictures of Final Fantasy Legends as those of Final Fantasy Dimensions and back. With a ledger of originals every unchanged record comes back byte for byte (all 522
  phone maps and the 980 Android maps of the lost chapters do). `check` measures it on your own files.
- **The nine lost phone chapters** (`build lost`): Dragoon, Memorist, Dancer, Paladin, Ninja, Dusk, both parts of the Finale and the Ending as `.sp` files, built from Android's
  data, the phone's own leftovers and approved pictures; what nobody has drawn is a placeholder that is easy to see. The original program reads the tables, maps, pictures
  and animations of all nine. `--values` takes the numbers from the phone or from Android. Chapters larger than a phone's memory are written with a warning.
- **Saves both ways** (`save android`, `save phone`): a slot of a phone chapter as a slot of Android's `save.bin`, with a list of what could not be carried over.
- **Drafts of four songs** that no phone file has (`songs`): new arrangements heard from Android's chiptunes, as `.mld` and MIDI. Needs numpy, scipy and ffmpeg.
- [Documentation of the bridge](docs/development/bridge.md) with the findings behind it, among them what the page register of the event banks is.

### Fixed

- MIDI of phone songs: a long rest inside a part (MFi command `DC`) was left out, so that the part came in too early.

## [0.57.0] - 2026-12-24

### Added

- **Final Fantasy** and **Final Fantasy II** for the **WonderSwan Color** (`.wsc`, Japan) as an edition each. Maps: 120 and 344 with the people of a new
  game, ways, chests and what is met there, and the map of the Famicom that each stands for. Data Browser: 15 and 14 tables, linked to each other and to
  their pictures. Script Tools: 993 and 1,205 events in the script language that these versions brought, and the rule of each monster. Gallery:
  characters, 128 monsters, sheets of tiles, grounds. Text: 1,387 and 1,835 texts. Music: 574 and 27 songs and sounds as MIDI, 24 and 15 waves as WAV. Export of
  all of it. Formats and evidence are in FFSentinel's `ff1-wsc.md` and `ff2-wsc.md`.
- **Borrowed English** for these two. They were never sold outside Japan; with the American cartridge of the Famicom version, or the unreleased American
  version of Final Fantasy II, on Project > Sources, its words stand beside the Japanese and are marked: `[NES: IMP]`, `[prototype: Hornet]`. What is new in
  these versions stays Japanese. One file serves the Famicom and the WonderSwan Color card.
- **Compare** for Final Fantasy I and II: the Famicom beside the WonderSwan Color, matched by the numbers of the Famicom, although things, spells and maps of
  the first game are numbered anew. Borrowed words are shown but do not count as the edition's own.

### Changed

- What the healing things of Final Fantasy II (Famicom) act on is told as states that are healed.
- The note above the monsters' rules of Final Fantasy I to III is short enough to be read in full.

### Fixed

- Compare followed the game chosen at the top only until it was first opened: after a change to another game it kept the editions of the first, and a jump to it
  went back to Final Fantasy Dimensions.
- **Save differences…** and `tools/compare_editions.py` stopped with an error at the events of two editions whose scripts are written in different languages; the file
  now says that they are not compared.

## [0.56.0] - 2026-12-24

### Added

- **Final Fantasy** for the Famicom and the NES (`.nes`) as a new game with one edition for four cartridges: Japan Rev 0A and Rev B, USA, and Japan's
  *Final Fantasy I, II*. Maps: the world and all 61 maps with their ways, doors into shops, chests, squares that hold a battle, a line or a crystal, and
  the people who are there in a new game; the notes give the music and what is met there with its chances. Data Browser: monsters, formations with both
  line-ups, encounters, things, weapons and armour with who may wear them, spells and acts of monsters, classes, 294 rows of levels, shops, chests and
  maps, linked to each other and to their pictures; where the program does something else than its table says (weapons lose their elements, their number
  counts as their critical value), the record says so. Script Tools: what each of the 208 kinds of person says and does as conditions, lines and changes,
  and for each monster the program's rule with its own numbers. Gallery: twelve classes in six poses with their raw tiles, 40 weapons, the people of the
  maps, 128 monsters, 16 grounds, eight sets of squares and the world, and what is shown for 59 spells. Text: 871 texts, the end of the game among them.
  Music: 24 songs as MIDI, three sounds of battle as WAV. Export of all of it. Formats and evidence are in FFSentinel's `ff1-nes.md`.
- **American version**, an optional field beside that cartridge on Project > Sources: with the American cartridge there, its English stands beside the
  Japanese on every page. Both can be added at once in any order; the American one alone is an edition in English.
- **Final Fantasy I, II** (Famicom) is one file for two games: it fills Final Fantasy and, when that is free, Final Fantasy II.

## [0.55.0] - 2026-12-24

### Added

- **Final Fantasy II** for the Famicom (`.nes`, Japan) as a new game with one edition. Maps: the world and all 256 maps, with doors, ways on, chests,
  scene squares and the people who are there in a new game standing on them; the notes give the music, the ground behind a battle, whether Dezone and
  Teleport are refused, and what is met there with its chances. The cartridge has no list of places: eleven are named after what their people say, the
  others after their entrance on the world. Data Browser: monsters, formations with both line-ups, encounters by map and by field of the world, things,
  books and words, weapons, armour, spells, what things and monsters do, acts, what monsters leave, the three who begin and six guests, shops and
  services, chests and map headers, linked to each other and to their pictures. Script Tools: what each person says and does as a tree of conditions,
  with what follows an answer about a word or the showing of a thing; the 26 scenes step by step with what starts them; Find usage for things, persons,
  texts, scenes, formations and maps; for each monster the program's rule with its own numbers. Gallery: the nine who fight in eight poses with their raw
  tiles beside, 54 weapons, the people and things of the maps, 128 monsters, 16 grounds, 32 sets of squares and the world, and the tiles of 57 spells and
  acts. Text: all 1,241 texts, with the names they call for put in. Music: the 31 songs as MIDI, the 29 sounds of a battle as WAV. Export of all of it.
  Formats and evidence are in FFSentinel's `ff2-nes.md`; how the look of a spell moves, what a few shows inside scenes put on the screen, and saves are
  open there and here.
- **American prototype**, an optional field beside that cartridge on Project > Sources: with the unreleased American version loaded, its English stands
  beside the Japanese on every page. Its names carry the kind of the thing in brackets, as `Leather [shield]`, where the game shows it as a small picture.

## [0.54.1] - 2026-12-24

### Fixed

- Final Fantasy III (Famicom): the copy of the rules (`ffd/titles/ffsentinel/tools/ff3_nes_rules.py`) had four errors, found by running the
  cartridge's own routines beside them: with bow and arrows the other hand has no hits; the attack of a toad or tiny attacker is set to 1 in its low
  byte only; a member's spell on a member is not lessened by magic defence; the two poison spells do nothing to a target that is poisoned already or
  worse, and nothing in a boss battle. No page of the program shows these numbers, so nothing on screen changes.

### Added

- `ffd/titles/ffsentinel/tools/mos6502.py`: a 6502 in plain Python with a bench for single routines of a Famicom cartridge (MMC3 switch included).
  `ff3_nes_rules.py --bench ROM.nes` uses it to run a member's numbers, the first hand's blow and spells of plain damage beside the rules.
- `.github/workflows/tag-release.yml`: when a push to `main` changes the version in `ffd/__init__.py`, GitHub gives the pushed commit the annotated
  tag `vX.Y.Z`, unless it is there already. The workflow can be started by hand too. It writes nothing else.

## [0.54.0] - 2026-12-24

### Added

- **Final Fantasy III** for the Famicom (`.nes`, Japan) as a new game with one edition. Maps: the four worlds and 452 places, with the doors, chests,
  hidden things, event squares and people of each, numbered as the program numbers them when it loads a map; the notes give the music (also where it
  depends on flags), the ground behind a battle and what is met there with its chances. Data Browser: monsters with experience, gil, points and their
  specials, formations, encounters, items and spells, jobs with their four commands, levels and what each adds, shops and inns, chests, map headers and
  the small tables behind them, with the pictures of monsters, jobs and weapons. Script Tools: every person and square with its choices by flags and the
  scenes they start in words, all scenes and events by number, Find usage; the monsters' page gives the rule the program follows for each. Gallery: the
  party on the maps and in battle, weapons, people and things, all 231 monsters, 24 grounds behind battles, 42 sets of squares and the worlds. Text: all
  1,712 texts. Music: the 65 songs as MIDI, written from the cartridge's own sound program; the 97 sound effects as WAV. Export of all of it. Formats
  and evidence are in FFSentinel's `ff3-nes.md`; what it leaves open (what spells look like, the moment of each battle pose, a few scene commands, saves)
  is open here too.
- **Patch**, a new optional field beside every cartridge on Project > Sources (Final Fantasy III Famicom; IV SNES, Advance and WonderSwan Color; V and
  VI SNES and Advance): an IPS, BPS or UPS patch, or a `.zip` that holds one, is laid over the cartridge in memory and the edition is read from the
  patched copy until the patch is removed. Your files are never changed; the copy lives in a temporary folder that is removed when the program ends.
  BPS and UPS name the file they were made for and are refused with a plain message when it is another one; an IPS carries no such check. A patch for a
  Super Famicom file without the 512 bytes of a copier fits a dump that has them. **Add files...** places a patch by itself when it can tell the
  cartridge; projects keep the patch beside the cartridge. Discs and phone dumps take none.
- **Final Fantasy III with a translation**: when the patch is one of the two English translations FFSentinel knows (the complete one of 1999, or the
  early partial one of 1997), the game is still read from the Japanese cartridge and the English stands beside the Japanese on every page, as
  `カズス (Kazus)`; the Data Browser lists by the English name and keeps the Japanese one. A cartridge file that already carries such a translation is
  recognised too and shows its English alone.
- **Final Fantasy IV for the WonderSwan Color** (`.wsc`, Japan) as an edition: 347 maps and three worlds named by the cartridge's own list of places,
  with doors, chests, people and the script of each map; Data Browser (monsters, formations, encounters, items with what they do as equipment, spells,
  members, levels, spells known and learnt, shops, chests, map headers); Script Tools with every event and monster script in words and Find usage;
  Gallery (151 figures under the developers' names, the party in battle, portraits, 224 monsters, 21 battle backgrounds, tiles of the looks and of
  attacks); Text; Music (207 songs and sounds as MIDI, the 106 waves as WAV); Export. Compare does not take this edition yet.
- **Save Editor**: level, experience, job, equipment, abilities, spells, job levels, level caps, AP, permanent bonuses, statuses and story locks
  of every character can change, in original `save.bin` files and in `.ffsave` files. The game's own routines work out what follows
  (maximum HP, stats, commands, castable spells). Needs the Android game data.
- **Save Editor**: new items, item order, the third bag, shared spells and abilities, chapter, place chosen on a drawn map, way out of a
  dungeon, play time, save time, language, event page, Recollect and assist values can change as well.
- **Save Editor**: undo and redo, search in every list, pictures of the characters, *Make it an ordinary save* for suspended, recovery and Quick Saves.
- `tools/ffsave_edit.py member` and `move`: the same character and place changes from the command line.
- `tools/save_rules_check.py`: works out the characters of real FFSeraph saves again and compares every byte.
- `ffd/jobs/passives.py`: the complete `SetMemberPassiveAbility`.

### Changed

- **Save Editor**: a page for each part of the save (party, characters, items, place, switches, variables, settings) with forms instead of one table
  with dialogs. Values are checked together with **Apply**. The field list and JSON are under *Advanced*.
- `.ffsave` edits as JSON or single fields: item order, new items, learned jobs, shared tables, settings and times are allowed. Recovery and Quick
  Saves can be edited; data that no longer fits the edit is dropped.
- FFOracle asks before it closes with unsaved changes of a save.
- **Script Tools**: movement command 0x45 of op 0x68 reads "stand and wait" instead of "long pause". It waits exactly as long as 0x0B "pause"; only the
  standing animation differs (`tools/chara_command_oracle.py`).
- A game read from a patched copy says so in the note of its pages ("..., patched with NAME").

### Fixed

- **Save Editor**: `.ffsave` files of sessions that used gameplay assists (`ASST`) open and keep their mark.
- **Save Editor**: the play time of a `save.bin` slot is shown in hours and minutes; it was read as another unit.

## [0.53.0] - 2026-12-24

### Added

- **Final Fantasy IV: The Complete Collection** for PSP (`.chd`, USA, or a folder with its `PAC0.BIN` and `PAC1.BIN`) as two entries from one disc.
  **The After Years, PSP** has all 13 tales with every page of the phone edition, because the disc keeps the files of the phone version: Data Browser
  with English names from the disc, 1,166 maps of which 1,054 are drawn in the art of the PSP (found by the squares one can walk on, the likeness is
  shown; the rest as squares by what they do), Script Tools with the English dialogue, Gallery (972 figures and portraits, 494 monsters, 62 backgrounds,
  the tile sheets of each scene), Text, Compare and Export. **PSP (Complete Collection)** is Final Fantasy IV with the Interlude: 424 maps under the
  numbers of Final Fantasy IV Advance with the names of the disc, all 1,422 scripts in words (the language of Advance; 41 commands that are new show
  their bytes), texts in English, French and Japanese, Gallery (618 bestiary pictures of both games with their names, figures, portraits, backgrounds,
  tile sheets). Its tables of monsters, items, shops, people, doors and chests lie in the locked program of the disc, so this entry has no Data Browser
  and no Compare; the notes point to the Advance edition. The 153 recordings are saved as the disc holds them (ATRAC3plus, `.at3`); FFOracle does not
  play them.
- **The After Years, phones**: with the PSP disc loaded (an optional field of its card), the nine chapters that nobody dumped are filled from it and
  marked *borrowed from the PSP version* in **Show**, in the notes of every map and in *Dumps* of every record: maps in the art of the PSP, dialogue in
  Japanese with the English line beside it in square brackets, and records only where no dump has one. English names beside the Japanese ones now come
  from the disc where it has them.

### Changed

- **Sources**: a file that several cards take (the PSP disc) is placed by the first of them and fills all.
- `tools/view_check.py` skips the pages that an edition does not offer.

### Fixed

- **Directions were named the wrong way round** in the event docs and in Script Tools: direction 0 is up and 1 is down (2 left, 3 right; 4 to 7
  up-left, down-left, up-right, down-right). A walk command 0 now reads "walk up", a face command 0x11 "face down", and the four diagonal walks are
  named instead of "diagonally". The numbers come from the library's own step table and three of its routines, run by the new
  `tools/direction_oracle.py` on both libraries (`ffd/field/directions.py`, `tests/fixtures/field_direction_vectors.json`; contradictions #84).
- **Movement commands of op 0x68** were named wrongly in the event docs and in Script Tools (Android and i-mode): 0x20 to 0x24 change how often a
  figure moves ("movement frequency up", not "opacity 0"), 0x2A to 0x2D its opacity (not "animation speed"), and 0x0C / 0x0D lift and lower it by one
  tile (not "fade out / in"). The speed commands say what they do too ("speed up", not "speed 0"). Read from the originals by the new
  `tools/chara_command_oracle.py`: both Android libraries and the i-mode jar (`ffd/field/chara_commands.py`,
  `tests/fixtures/field_chara_command_vectors.json`; contradictions #85).
- **Script Tools** of the phone editions show a command whose bytes do not fit the phone's form with its bytes instead of failing.

## [0.52.0] - 2026-12-24

### Added

- **Final Fantasy IV Advance** (`.gba`, USA) as an edition: Data Browser (14 tables), 495 maps and four worlds with the Cave of Trials and the Lunar Ruins, Script Tools with all 1,241
  scripts and the monsters' own, Gallery, Text, Music (songs with the game's titles, sounds, samples), Export.
- Data Browser of that edition: which maps each floor of the two added dungeons may get.
- **Final Fantasy IV for PlayStation** (`.chd`, the disc of *Final Fantasy Chronicles*, USA) as an edition with every page of the cartridge: its American text, 67 recorded songs with
  loops and 136 tones of sound effects as WAV. Compare shows that its tables, scripts, maps and pictures are those of the Japanese cartridge.
- Compare: Final Fantasy IV Advance beside the Super Famicom version. Monsters, items, spells, formations, levels, learnt spells, encounters, chests and 306 maps are matched by what both
  know, not by name, and shown in the same units.

### Changed

- Compare says when lists of editions with other numbers are matched by numbers or places that both know (`Side.lasting`, `Side.shared_key`).

### Fixed

- Final Fantasy IV on SNES, Data Browser → Members: Cecil the paladin, Cid, Edge, FuSoYa and Golbez showed the first equipment of someone else. The table has a row for each number of a member.

## [0.51.0] - 2026-12-23

### Added

- **Final Fantasy IV for phones** and **The After Years for phones**, two editions. Project → Sources has a field for the `.jar` of the S!-appli version, for each
  i-mode chapter (`.sp`) and spare ones for other dumps of the same chapter. Every page fills: Data Browser (12 tables), Maps with the worlds, Script Tools with events and
  monster scripts, Gallery, Text, Music (songs and sounds as MIDI, with the titles in the files), Export and Compare.
  - **One dump, or all joined:** *Show* above every page. Joined, a record comes from the latest chapter that fills it, equal maps and pictures are listed once, and each entry
    names the dumps that have it. In Compare every dump is a side of its own, and so is the joined view.
  - **The lost dialogue of chapters 1 and 2:** nobody dumped it. With the Japanese cartridge loaded beside the phone version, its lines stand behind such a script, marked as
    borrowed, with what they were matched by.
  - **English names** beside the Japanese ones, from the American cartridge, wherever a number means the same thing in both.
- Gallery of Legends: two figures that no dumped chapter has, Cocytus and the woman with blue hair, as "Recovered from FF5 Android". The archive of Final Fantasy V
  still holds one pose of each; its last two rows of dots are cut off. Each is shown as found and with a proposed repair, marked as such. Load that archive in Project → Sources to see them.

### Changed

- Project files remember the field that a file of another game stands in, so that spare dumps and the cartridges beside the phone version come back where they were.
- Compare can pair two editions by a table of counterparts (`Side.counterpart`), used for the phone version and the cartridge.

### Fixed

- Names given by sight, corrected by comparing pictures: field sprites 116, 120 and 166 of Dimensions / Legends are Vata, Styx and Cocytus; monster pictures
  223 and 301 of Final Fantasy V for Android are the Super Famicom's Undead Husk and Gilgamesh.

## [0.50.0] - 2026-12-23

### Added

- **Final Fantasy IV for SNES**: the Japanese cartridge, Easy Type and both American versions (sold as Final Fantasy II). One field in Project →
  Sources takes any of them; **Compare → Open another file…** puts a second one beside it. Data Browser with 17 tables, Maps, Script Tools, Gallery, Text,
  Music, Export and Compare work as for Final Fantasy V and VI.
- That edition says which town, castle or cave a room or floor belongs to: "Inn (Kaipo)", "B2F (Baron)". The doors of the game tell it, for 202 of 384 maps.
- Its songs say what plays them: maps, worlds, vehicles, battles, events, texts and monsters.
- Its American item names get the word for the picture in front of them where several items share a name: "Iron (shield)", "Iron (helmet)".
- Data Browser, that edition: the picture of a weapon and of a member beside its record.

### Changed

- Data Browser: a list in a record shows the names of what it lists, not only the numbers.

## [0.49.0] - 2026-12-23

### Added

- **Whole poses instead of rows of tiles.** The figures of Final Fantasy V (SNES, PlayStation, Advance) and VI share heads and feet between
  poses; shown tile after tile they looked cut into pieces. The Gallery now puts every pose together as the games do: 12 battle poses with the
  fallen one, 29 poses on the maps, every pose of each of the 165 sprites of Final Fantasy VI. Colours are those worn most on the maps.
- Gallery, Final Fantasy V: every member as Mini and as Frog, Syldra put together from her nine parts, and for the Advance the same 105 field
  sprites as the others in place of three sheets.
- **A name for every figure, portrait, monster picture and battle background** of Final Fantasy V and VI in all editions, and for the people and
  things on the maps of Dimensions / Legends. Where no table has one, it was given by sight together with the maps that use the picture.
  Weapon and spell pictures of Final Fantasy V for Android name the weapons and spells that use them; item effects of Final Fantasy VI name the item.
- **Data Browser, one page for every game, laid out anew:** the tables in a list, the picture, name and description of the chosen record, field
  names in words, its meaning at a click, links in both directions without opening the other tables first. Dimensions / Legends has the same page
  as Final Fantasy V and VI; it follows the edition at the top.
- Gallery: a picture opens as large as it fits, in whole steps, until a zoom is chosen; the list shows the first pose of a figure instead of its
  whole sheet at the size of a stamp.
- i-mode chapters with an `.obb` loaded: English names also for records that moved to another number, for maps, and for records that Android dropped.
- Text: battle messages of the i-mode chapters (`bem.dat`), and those left in the `.obb`.
- **Compare, for every game** (Data → Compare, [guide](docs/user_guide/compare.md)): two editions side by side in tables, texts, event and
  battle scripts, pictures and maps, with an overview that counts what is the same, renamed, different or in one edition only. Changed words,
  lines and pixels are marked. **Open another file…** puts a second version of the same edition beside the loaded one, such as the
  Japanese and the American cartridge. **Save differences…** and `tools/compare_editions.py` write everything that differs.
- **Final Fantasy VI for Android** as an edition. It needs two files, the `.obb` and `libFF6.so` (or the `.apk` that holds it); the
  Sources page has a field for each. Data Browser, Maps, Script Tools, Gallery, Text, Music and Export show the data as the
  program uses it, after the corrections it makes to its own scripts and formations at the start.
- That edition has what the others lack: maps at twice the size, a name for every named map (394 of 431) and song, all texts in
  12 languages side by side with a search over every language, songs as recordings, and an **Interface** page in the Gallery
  with 1,430 pictures of menus, the bestiary, icons and the event album.
- Gallery, Battle effects of that edition: the frames of its 688 effect films.
- **Final Fantasy Dimensions and Legends to the same standard, after a second analysis of their files.** Every page names what it
  shows: maps, songs, jingles, sounds, tile sets, battle backgrounds, field sprites, weapon and effect pictures, effects and
  formations ([names](docs/formats/names.md)).
- Data Browser: tables read by schema, so every byte has a field, numbers have words ("2 (sword)") and every number of another
  record is a link. New tables: scenarios, levels, formations, maps, songs, jingles, sound effects, tile sets, backgrounds, battle
  effects, movements. The i-mode chapters have the same tables, fusions included.
- Script Tools: field events in words. Messages show speaker and text, doors where they lead, chests what is in them, shops what they
  sell, conditions what they test; events say where they are and how they start. The i-mode chapters read the same way.
  *Find usage* takes a name as well as a number, and also finds songs, sounds, maps, jobs and formations.
- Text: the dialogue of every scenario in six languages, system texts, battle messages, help and names, the dialogue of
  the i-mode chapters, the unused i-mode texts in the `.obb`, and an earlier dialogue of "Finale: Part 2" next to today's.
- Export, **With names**: tables, texts, scripts in words, pictures and music with their names in the file names. The older page is **Raw files and maps**.
- **A lost chapter:** 28 maps and the music of "Finale: Part 1", which nobody has dumped, read from what is left of it in the scratchpad
  of Gladiators' Hall (Maps and Music, "Finale 1 (recovered)"). Sources says when a scratchpad holds the end of another chapter.
- Music: the soundtrack of Dimensions as chiptunes, the maps that play a song and what plays a sound.

### Changed

- The old Compare page of FFD / FFL is now Advanced → **Raw Records**.
- Maps of FFD / FFL are drawn by `ffd/maps/render.py`, without a window.
- Extract: "Music" and "Maps" name what they write in every edition; texts in several languages get a column for each.
- Maps: a Mobile map follows the Android map with the same number in the same scenario, so all 714 maps of the chapters are linked.
  A chapter is recognised by its maps, not by its file name.
- Effect Player: records are listed with the spells, items and scenes that play them.
- Keys of `ffd.mobile.maps`: `map_flags`, `background_color`, `bgm`, `battle_bgm`, `battle_bg` and `encounter_ratio` replace
  names that were wrong.

### Removed

- Data Browser of Dimensions / Legends: the older pages Items, Abilities, Jobs and Cross-reference. Browser shows what they did, with links and
  pictures. Job learning moved to Advanced → Boot Data.

### Fixed

- Final Fantasy V for Android: the figures of the menus had wrong names. Figure 11 was called "Bartz, White Mage", but it is Lenna without a job: the
  number in the file name is that of the figure, not of the job.
- Final Fantasy V Advance: sixteen pictures of summons were all called "Goblin", the name of the first record.
- **Final Fantasy V Advance: Maps and Script Tools showed the events of other places.** The event lists of that edition hold the numbers of
  the SNES scripts; the reader now translates them. "Place actor" and "actor beside the player" were swapped, and countdowns name
  the script that they start.
- Final Fantasy V Advance: water, torches and other animated tiles of the maps showed stripes of wrong tiles.
- Final Fantasy VI, SNES (USA) and PlayStation: opening quotation marks, notes and arrows in texts.
- Final Fantasy V: "play music" named the volume byte of the command that starts the earlier song again.
- The spells of the i-mode Prologue lacked cast time and power and had wrong values in the fields after them.
- i-mode events showed the width and height of an event as its sprite, and no start condition.
- The i-mode level table read an older table behind it as further levels.
- Boot Data: names of the Android sections 1, 7, 8 and 10 to 15; section 14 of the chapters is the dialogue.
- `event_warp` read the operands of command 0x41 in a wrong place.
- The last file of a scratchpad no longer includes what lies behind it.

## [0.48.0] - 2026-12-23

### Added

- **Final Fantasy VI for Game Boy Advance** (`.gba`, USA) as an edition: Data Browser, Maps, Script Tools, Gallery, Text,
  Music and Export, with what that release added: 423 monsters, 271 items, 31 Espers, 431 maps, the scripts of the
  Dragons' Den and the Soul Shrine, and the new translation.
- Data Browser of that edition: a Summons table, since its Espers no longer share the list of spells.
- Script Tools: "battle with formation" on the Advance links to the formation and is counted in its usage.

### Fixed

- Final Fantasy VI, Data Browser: Commands ends after 32 rows and Characters with a script after 24; the rows behind
  them belonged to other data.

## [0.47.0] - 2026-12-23

### Added

- **Final Fantasy VI for PlayStation** (the disc of Final Fantasy Anthology, `.chd`, USA) as an edition: Data Browser,
  Maps, Script Tools, Gallery, Text, Music and Export. The disc holds the data of the Japanese cartridge and an edited
  American script; it is read as a cartridge, with its own texts and sound.
- Gallery of that edition: the 118 pictures of the disc's bonus menu, under Battle backgrounds.
- Music: songs that are recordings on the disc, as WAV; three for Final Fantasy VI and 15 for Final Fantasy V on
  PlayStation, where they were missing. The samples of Final Fantasy VI include its 72 recorded sound effects.
- `FF6_PSX_CHD` adds the retail checks of the disc.

### Changed

- `tests/test_ff6_snes.py` is now `tests/test_ff6_roms.py`.

## [0.46.0] - 2026-12-23

### Added

- **Sources is new.** The games are listed on the left with the number of their loaded files. Each edition has a
  card, and each file a field that says what it is for or what is loaded. **Add files…** takes any number of files
  of any game and finds the field of each from its contents; a file that cannot be used is named with the reason.
  The page and the game picker of the window follow each other.
- File menu: Add Files…, Add Folder of Extracted Files… (recognised the same way) and Remove All Files…. They
  replace the eight Load entries and Clear all.
- **Final Fantasy VI for SNES**, the Japanese cartridge and the American one (sold as Final Fantasy III): Data
  Browser (21 tables with links, readings and citations), Maps (412 maps and three world maps, with exits,
  triggers, people, chests and encounters), Script Tools (every event script in words, by map or by address, and
  all monster scripts, with Find usage), Gallery (poses of 165 sprites, portraits, window patterns, 416 battle
  pictures, tilesets, battle backgrounds, frames of 400 attacks), Text, Music (songs as MIDI, one of them unused
  by the game, and 63 samples as WAV) and Export. Load a `.sfc` or `.smc`.
- `tests/test_sources.py`.
- `tests/test_ff6_snes.py`; `FF6_SNES_ROM` and `FF6_SNES_USA_ROM` add the retail checks.

### Changed

- The pages, pictures and export of cartridge and disc editions are shared: `ffd/titles/rom_pages.py`,
  `rom_common.py` and `rom_export.py`. A game adds its tables, scripts and data; the FF5 editions work as before.
- Marks on maps cover the whole length of an exit that is longer than one tile.
- A file chosen in the field of another game or edition goes to its own field, and the page says so. An app of
  another game is refused.
- The status bar counts loaded files by game.
- `ffd/gui_core/scroll_frame.py` is the one scrolling frame; its bar shows only when needed.

## [0.45.0] - 2026-12-22

### Fixed

- Items, Abilities, Jobs, Event Scripts and Cross-Ref fill when they are first opened
  after a project was loaded, instead of staying blank until the data changes again.
- Extract and Android Export report progress through a queue (`ffd/gui_core/thread_log.py`).
  Their worker threads wrote to the window directly, which stopped the program on Linux
  with Tk 9.0.
- Extract's Android bestiary uses the decoded monster fields and no longer ends the
  export with `KeyError: 'sprite_id'`. `monsters.tsv` has new columns.
- Tool Runner reads the options of tools that use `parse_intermixed_args`
  (`tools/ffsave_edit.py`).
- Data Browser, Script Tools and the Battle Sandbox's Mobile page list the chapters
  loaded in the project. They used to look only in a folder beside the repository.
  Switching to a source without data clears the previous rows.
- Script Tools no longer stops with "Item g0 already exists" when its map list is requested twice.
- Boot Data TOC, Job Learn Tables, BSC Checks and Battle Census read the loaded
  project when no path is set; the first two fill when opened.
- File → Load .sp into slot… loads the scratchpad into the chapter named by the file.
- Android Export's character mass convert writes one subfolder per chapter; chapters
  no longer replace each other's sheets.

### Added

- **Final Fantasy V for SNES, Advance and PlayStation.** Three more editions of the game, each with
  Data Browser (21 tables with links, readings and citations), Maps (512 or 547, with exits, triggers,
  people, chests and encounters), Script Tools (every event and monster script in words, by map or by
  number, with Find usage), Gallery, Text, Music (songs as MIDI, samples as WAV) and Export. Load a
  `.sfc` (Japan, or with the RPGe translation), a `.gba` (USA) or the Anthology disc as `.chd`.
  The PlayStation edition is read from the disc's own copy of the cartridge data.
- Links in Script Tools lead to other events and to maps, not only to tables (FF5 console editions).
- `ffd/titles/pages.py` and `parts.py`: text and export pages that games in `ffd/titles/` share.
- `tests/test_ff5_roms.py`; `FF5_SNES_ROM`, `FF5_GBA_ROM` and `FF5_PSX_CHD` add the retail checks.
- **Final Fantasy V, Android.** Load its `.obb` and choose the game at the top: Data Browser (21
  record tables with links, bit names, meanings and citations, plus formations and shops), Maps
  (all 582, drawn in the engine's order), Script Tools, Gallery, Text in 12 languages, Music, Boot
  Data and Export. Its files are recognised by their contents and kept apart from FFD's.
- `ffd/titles/`: support for other games. Tables come from FFSentinel's JSON schemas;
  `tools/ffsentinel_sync.py` updates the copy and a test checks that it is unmodified.
- Projects remember the archives of other games (`titles` in `.ffdproj`).
- Galleries can zoom out in whole steps (1:2, 1:3, …), so Fit shows large pictures completely.
- `tools/view_check.py --title` opens the views of other games.
- A new window. Pick the game and edition at the top; the sidebar lists only the views that
  edition supports, 14 by default and 6 more with **Advanced**. Views with a platform choice
  follow the edition, and loading files switches to an edition that has data.
- Light and dark themes, switched from the header or the View menu. Theme, edition and
  Advanced are remembered.
- `python fforacle.py` starts the workbench. `ffd_toolkit.py` still works, both as a command
  and for imports.
- `ffd/gui_core/registry.py`, `editions.py` and `page_host.py`: one entry describes a view and
  what it needs from an edition.
- `tools/view_check.py` opens every workbench view with your files and reports the
  ones that fail or stay blank.

### Removed

- The Map Annotations view. It listed nothing, and Maps reads tileset ids from the
  map header. `data/mc_overrides.json` stays as a fallback.

### Changed

- The 40 former tabs are pages of 20 sidebar views. Gallery holds the five image browsers, Data
  Browser the record views, and Ports the nine conversion views. No page was removed.
- The command-line code moved from `ffd_toolkit.py` to `ffd/cli.py`.

- Recovered exact Mobile copies can be reviewed once per Android target, with
  separate previews for distinct artwork and a saved target-level decision.

- External character review recognizes approved Mobile sources whose Android
  recipe uses a different target ID or palette.

- External character previews share a 1× to 8× integer zoom with scrollbars.

- External character review recognizes exact sources of approved conversions
  and confirmed drafts, shows saved rationale, and highlights remaining
  candidates and requested changes.

### Added

- Local palette and pose review for the `fldchr154_1` draft, with separate
  visual decisions and integer-zoom comparisons of the existing sheets.

- External character review in Creator and `tools/recreation.py remaster --view`.
  Compare local sheets against native Mobile donors and Android targets, check
  field regions, and optionally link reviewed references for missing FFTrainman slots.
- Separate replacement review for protected outputs in the recreation promotion
  command. Confirming a conflicting draft alone leaves it disabled.

- Recreation M5 review loop (`ffd/recreation/review_loop.py`,
  `tools/recreation.py review`): saved verdicts become accepted recipes
  (`local/recreation/accepted.json`), a fix queue with the reviewer's
  instructions, and Keep-Android rejections that `derive` skips; conflicts and
  unmatched verdicts are reported. `--promote` appends accepted recipes to
  `data/approved_ports.json` after the output protection checks.
- Compositions can be frozen to palette-index overrides
  (`"compose": {"indices": ...}`) that render without local layer state.

- Recreation G3 / M4 (`ffd/recreation/compose.py`): composition recipes recolour
  one Mobile party drawing layer by layer (same-sheet palettes, borrowed member
  or job colours, Android-fitted colours, named custom ramps). Ports character
  sources accept `compose`. `tools/recreation.py ramp` manages
  `local/recreation/ramps.json`; `compose` turns a Creator retail export into a
  disabled Ports recipe for the recreation gallery.
- The retail wardrobe builds from M3 layer roles by default: per battle job
  sheet a body, hair and outfit item with palette variants (all eight member
  schemes, Android fits, custom ramps). Retail items can carry indexed cells
  with a palette per variant.

- Recreation M3 layer decomposition (`ffd/recreation/layers.py`): census-bound
  Mobile party sheets (31 battle job sheets, 20 field sheets) are split into
  body / identity / outfit / prop layers by palette-index role. Roles are
  suggested with confidence labels and reviewed on a new label page
  (`tools/recreation.py layers-page`, folder auto-save of
  `layer_labels.json`); `layers-export` writes per-member layer PNGs and a
  `layer_library.json` manifest listing still-unreviewed indices.

- Recreation generator G4 (`ffd/recreation`, `tools/recreation.py`): Ports
  recipes can take `source.derive = "android"` to render Mobile-look art from
  the Android original (2:1 majority reduction, hard alpha, closest Mobile
  palette or hue-preserving k-means colours, 2x integer expansion). `derive`
  drafts every atlas target without a Mobile source; `gallery` renders draft
  portsets into a resumable review page with Implement / Needs fix decisions.
- Correlation ground truth counts the battle-menu companion sheets written by
  character recipes with `menu_sheet` on.
- Correlation atlas (`ffd/correlation`, `tools/correlation.py`): a ground-truth
  index of every recipe and saved review verdict, and resumable, time-budgeted
  matching of Android monsters, tilesets, pictures and characters against all
  Mobile sources. Each confidence tier is calibrated against approved recipes,
  and strong matches without an approved recipe are listed as opportunities.
- Review pages save decisions automatically: **Save to folder…** (Chrome,
  Edge) writes the page's feedback JSON to a chosen folder after every change,
  remembers the folder and merges an existing file on connect. Downloads are
  named after the page and date. `tools/asset_review.py --retemplate` rebuilds
  an existing page with the current controls, keeping its data.
- Character Creator can browse native party, Mobile NPC and Android map-actor
  references, inspect source-frame mask outlines, and record separate human
  decisions. The Workshop CLI reports source and review coverage.
- Character Creator lists an optional retail reference wardrobe built by
  `tools/character_retail_wardrobe.py` from the semantic component library:
  original Mobile battle-sprite outfit and identity pixels under their pending
  masks, one item per job or party member. Retail items composite on battle
  poses only, and the Creator refuses to save or export a character wearing
  them, so retail pixels stay out of custom projects.

### Changed

- Character Creator exports sheets that wear retail items into the local
  working folder (`Python/local/`) only, with a `.retail.json` sidecar naming
  the items and the composition recipe; saving `.ffchar` projects with retail
  items stays refused. Retail hair items use the Front hair layer.
- Party bindings for recreation layers record each battle sheet's job.

## [0.44.0] - 2026-12-12

- Support current FFSeraph native saves, including party entry flags, direct field resumes, third-bag data and newer session inputs.

## [0.43.23] - 2026-12-11

### Added

- Character Workshop adds a graphical Character Creator with 27 original
  wardrobe items, five bundled blank bodies, equipment slots, palette
  variants, per-pose editing, portable custom projects and field/battle PNG
  export with pose coverage.
- Character Workshop opens the local custom blank-body pack in a layered pixel
  editor with field and battle previews, PNG artwork import, and portable custom
  body projects and sheet exports.
- Character Workshop compares unresolved Mobile party poses with native Android
  keys, ranks alignment offsets, and records pose decisions with per-key pixel
  coverage in a separate local report.

## [0.43.22] - 2026-12-11

### Added

- Character Workshop compares equivalent native battle frames to propose
  identity and outfit details, with a searchable local library and explicit
  review revisions. It also inventories available source containers, ranks
  exploratory Mobile evidence, and replays custom PNG composition recipes.
- Character Workshop adds visual Mobile target and Android donor mask queues,
  saves human decisions as separate records, and reruns composite ranking
  from the review folder.
- Character Workshop opens the local census by default and ranks reconstruction
  evidence for unmatched Mobile sheets from explicitly accepted masks.
- Character Workshop reads native Mobile and Android animation layouts and adds
  a workbench view for source crops, mask overlays, and separate review decisions.
- Character Workshop milestone 1: independent provenance-aware character census,
  palette/shape evidence groups, frame-bound extraction candidates and separate
  human review JSON; read-only CLI preserves original assets and conversion recipes.

## [0.43.21] - 2026-12-11

### Added

- The named Save Editor can transfer members between parties in ordinary
  FFSeraph saves and raise a character's unlocked job cap using their JP.

## [0.43.20] - 2026-12-10

### Added

- `ffd.bsc.census.action_census` / `actions_by_id` and `tools/bsc_disasm.py --actions`: every
  action a monster AI or formation script can choose (ACTION and each ACTION_RANDOM choice),
  with its TARGET mode and weight, as ids only. Retail: 621 scripts, 2,863 actions, 267
  distinct spells, no items.
- `formats/battle_scripts.md` §9 "Monster action census": which of those spells run their
  own action script (75), another's (5) or none (187), and the target-mode counts
  (mode 250 = 0xFA last attacker, 266 actions).
- `unresolved_questions.md` 8c: PAL_FADE (0xD2) selector 0 with no selected actor, found by
  FFSeraph 0.1.315's formation sweep (monster 506, bank 10 formation 176).

## [0.43.19] - 2026-12-09

### Fixed

- Tool runs from the Tools view decode non-ASCII output on Windows: `ffd/tools_view/runner.py`
  starts children with `PYTHONIOENCODING=utf-8` (an explicit value still wins). Before, a Python
  child wrote its pipes in the ANSI code page and text such as "ü" arrived as U+FFFD
  (`test_streams_merged_output`, owner Windows run).
- `test_fabj_layout` / `test_fuse_layout` read FABJ v2 and FUSE v2, the versions the baker has
  written since 2026-12-02 (ability modifier pairs; item and spell prices); v1 is still accepted.
- `test_destroy_stops_running_process_and_removes_listener` checks the listener `TabBase`
  registers (`request_refresh`) instead of the old `on_data_change`.

### Added

- `formats/saves.md` "Scripted save scenes": the 11 retail op `0x51` sites, the seven
  chapter-end events FFSeraph 0.1.311 saves and reloads, and the four still unexplained.

## [0.43.18] - 2026-12-09

### Added

- `tools/worldmap_oracle.py`: `MenuClass::ExecWorldMap` on the original ARM code (list centring, easing, Back, tab buttons) against `ffd.menus.world_map`; 240 vectors in `tests/fixtures/worldmap_vectors.json`, replayed by `tests/test_world_map.py`.
- `tools/event_oracle.py --family end`: the field end (`FieldClass::ModeEnd` through `SceneMain`); model `ffd.field.modes.mode_end`; 200 vectors in `tests/fixtures/field_end_vectors.json`. The frozen `scene` vectors are unchanged (they recorded `ModeEnd` stubbed).

### Fixed

- `ffd.menus.world_map`: centring and cell positions use fused multiply-adds (`fmaf`), as the ARM code does; separate roundings were one ulp off in about 1 case in 10.

## [0.43.17] - 2026-12-09

### Changed

- Docs: the magic record tail (body[37–53] → MGC_DATA +0x46…+0x57) is listed in `battle_resolution.md` §3.2 with its native readers — target effects, the caster waiting effect, status palette, coloured flash and presentation flags. Monster body[33–45] and [60–63] are named in `battles.md` (already modelled in `ffd/battle/actor.py`); only body[1] stays open. BSC 0x1B effect ids map to `btlefc_sp.dat` bank kind + 1. Unresolved questions 6, 6a and the battle-script effect-id question are closed.

## [0.43.16] - 2026-12-09

### Changed

- Battle-script opcode names (`ffd/bsc/opcodes.py`, `docs/formats/battle_scripts.md`): 0x1D `ACTOR_EVENT` → `WAIT_EFFECT` (an actor's waiting effect), 0x66 / 0x67 `EVENT_PARAM` / `_CLEAR` → `ATTACK_EFFECT` / `_CLEAR` (the attack-effect override), 0xF3 `F3` → `AUTO_OFF`, 0xF7 `F7` → `RESERVE_DAMAGE` (`ReservDamageAction`). Consumers traced in the decompile; the modelled state effects are unchanged.

### Fixed

- Stale open entries: the forced-initiative table {1, 2, 4} and the weapon effect fields item +0x58 / +0x5a were already decoded (unresolved questions 1 and 6a).

## [0.43.15] - 2026-12-09

### Added

- `ffd/menus/world_map.py`: op 0xaa's World Map screen from the decompile — `SetWorldMapParam` place records, `CreateWorldMapPlaceList` order (`order << 8 | record`), `ExecWorldMap` centring, `MoveValue` easing (with the vertical-step quirk) and zoom clamp, `DrawWorldMap` cell positions and vehicle icons. Tests in `tests/test_world_map.py`. Docs: `docs/formats/world_map.md`.
- `docs/formats/saves.md` "Clear save": op 0x55's `StartSaveScene(5)` states 0x32 / 1 / 0x34 and messages 0x1a3 / 0x1a4.
- `docs/formats/events.md`: the field end (ModeEnd → 0x101000 → `SetWipe(1)`, TitleScene) and the six MoveScript ops no retail script uses.

### Changed

- Opcode names: 0x16 `OpenPartyMenu` → `OpenFormation` (`MenuInit(7)`), 0x54 `WaitBattle` → `EndField`, 0xaa `OpenSpecialMenu` → `OpenWorldMap`. Descriptions of 0x1a, 0x29, 0x52, 0x53 (`SetConnect(1, −1)`, not a network check) and 0x55 updated. The Mobile table keeps its names.

## [0.43.14] - 2026-12-08

### Fixed

- Opcode table: advisory formats now agree with the operand layouts — 0x16 `B` (was empty), 0x27 `BBBBwBBBBB`, 0x2F `BBBBwwww`, 0x42 empty (was `B*`), 0x55 `Bwwwww` (was `BBBB`), 0x61 `BB`, 0x79 `Bw`; descriptions of 0x27, 0x2F, 0x42, 0x55, 0x61 and 0x79 updated. A test keeps every fmt consistent with its layout's length.

## [0.43.13] - 2026-12-08

### Added

- `tools/layout_oracle.py`: ARM check of every event layout variant against the user's `libjniproxy.so` — `unread` bytes are never loaded by `MoveScript`, `unread`/`ignored` bytes and bits change nothing (FieldClass and GameClass images, script frame, writable segments, stub calls up to each callee's arity), every other named field is loaded, and a control mutation is observable. 98/98 variants pass on 1.1.9 and 1.2.0.
- Layout role `ignored`: bytes the handler loads but that change nothing (0x25's ignored Y word of an actor side, 0x4F's discarded word, 0x6D's byte 1, 0x74's word, which reaches `SetEncountEffect(int, int)` and is ignored there).
- 0x27 mode names from `FieldClass::s_PalatteModes` = (−1, 0, 1, 2, 3, 4, 7) (both libraries) with Mobile's colour meanings.

### Changed

- 0x27's last byte is confirmed (ARM) as `SetPaletteChange`'s bool parameter; 0x66 byte 1, 0x2F byte 3, 0x30/0x3A byte 2, 0x16 byte 1 and the untested mask bits are confirmed never read.

## [0.43.12] - 2026-12-08

### Added

- `ffd/events/layouts.py`: layouts for the remaining 37 opcodes in retail use (0x00, 0x03, 0x06, 0x09, 0x0B, 0x0D, 0x0E, 0x10-0x14, 0x17, 0x18, 0x1B, 0x1F, 0x21-0x24, 0x2A, 0x2B, 0x32, 0x34, 0x3B-0x3D, 0x41, 0x50, 0x55, 0x67, 0x6B, 0x6D, 0x71, 0x73, 0x7B, 0x7C), transcribed from the ARM-verified models. Every retail event packet of Android 1.2.0 (166,863) now matches a layout that names each of its bytes (FFArchitect retail test and decode census).

## [0.43.11] - 2026-12-08

### Added

- `ffd/events/layouts.py`: layouts for 0x25 AddEffect (four variants by actor/coordinate sides), 0x01 ScriptSentence, 0x96 SetScreenFilter, 0x2C ScreenShake (repeated actors) and 0x4F OpenShop. With these, every retail opcode that FFArchitect did not already edit with its own schema has a layout.

### Fixed

- Opcode table: 0x25 has 16 operand bytes (`BBBBBBwwBwwB`; the old fmt listed 17).

## [0.43.10] - 2026-12-08

### Added

- `ffd/events/layouts.py`: layouts for 0x28 UpdatePaletteChange, 0x2E SetTileAnim, 0x61 SetConnect, 0x72 SetMapZoom and 0x79 SetNPCName (decompile + retail census).

## [0.43.9] - 2026-12-08

### Added

- `ffd/events/layouts.py`: layouts for 0x16, 0x26, 0x30, 0x39, 0x3A, 0x5E, 0x6C, 0x6E, 0x70, 0x74, 0x76, 0x77, 0x78, 0xA0 and 0xA1, mostly from the existing ARM models (field_oracle dialog, flow, vmop, pdata).

### Fixed

- Opcode table: 0x30 and 0x3A retail packets are 3 bytes (a trailing byte the handler never reads); 0x16's single operand byte is never read.

## [0.43.8] - 2026-12-08

### Added

- `ffd/events/layouts.py`: layouts for 0x02 ShowMapName (two variants: byte 1 = 0 never reads the ID), 0x2F FillMapRect, 0x27 SetPaletteChange, 0x43 SetOblique and 0x64 SetMapFlags.

## [0.43.7] - 2026-12-08

### Added

- `ffd/events/layouts.py`: optional operand bytes (`Optional`: bytes present in bit order of a selector byte) and tier D actor layouts for 0x20 TeleportNPC, 0x5A ChangeNPCSprite and 0x7A SetCharaFlags (decompile + retail census).

### Changed

- Opcode table: 0x20, 0x5A and 0x7A descriptions give their operand layouts.

## [0.43.6] - 2026-12-08

### Added

- `ffd/events/layouts.py`: 0x3F Jump and 0x40 RandomJump layouts (block role; RandomJump as repeated 2-byte blocks), with the branch-range semantics in their notes: a block at or past the event's block count ends the script, a negative block reads out of bounds, n = 0 reads past the packet.

## [0.43.5] - 2026-12-08

### Added

- `ffd/events/layouts.py`: repeated operand items (`Repeat`, role `count`, `Variant.fields_for`) and layouts for 0x04 SetReferenceFlag, 0x07 AddMoney, 0x08 AddItem, 0x35 PlayBGM, 0x36 PlaySE, 0x75 PlayJingle, 0x66 CallEvent and 0x68 StartEntityAction, including their indirect (bank-2 variable) forms and unread mask bits. `check_variant` now also rejects a lone bit field that leaves bits unnamed.

### Changed

- Opcode table: 0x68 StartEntityAction description gives its operand layout.

## [0.43.4] - 2026-12-08

### Added

- `ffd/events/layouts.py`: machine-readable, byte-exact operand layouts for Android event commands (variants by packet length and mode bytes; field roles value/mode/indirect/block/unread; `check_variant` requires every operand byte to be named). First entries: the ten operand-less commands (0x57, 0x69, 0x31, 0x38, 0x37, 0x42, 0xAA, 0x54, 0x51, 0x6F). Consumed by FFArchitect.

### Fixed

- Opcode table: 0x69 WaitEntityAction has no operands (advisory fmt was 'B'; all retail packets are 1 byte and the handler reads none).

## [0.43.3] - 2026-12-08

### Fixed
- OBB repacking can now preserve the original container: `repack_obb(original, replacements, out)` keeps chunk layout, `FFDL` chunk prefixes, padding, the header end-offset word and the 16 trailing bytes, so a no-op repack of the 1.1.9 or 1.2.0 OBB is byte-identical. `dict_to_obb` remains the one-chunk-per-file writer; the documented claim that it repacked byte-identically was wrong.

## [0.43.2] - 2026-12-08

### Added
- `system_message.msd` section 1 is parsed as `SystemText` (596 records × 6 languages; GameClass+0x4de00).
- `parse_story_msd` strictly parses story dialogue banks (`msg0.msd` .. `msg15.msd`).
- `tools/handover_oracle.py trailing`: ARM check that `ScriptEncount` ignores the trailing byte of the 23-byte retail op 0x50.

### Changed
- Op 0x50 documentation: retail packets are 23 bytes with one unread trailing byte; branch-aware battle-call reading added to `battle_resolution.md` §8.20.1.

### Fixed
- `parse_msd` read story dialogue banks with one-byte length prefixes; it now detects the story layout first and returns the English text slots.
- Preserve English dialogue speaker names in optional FMS2 banks for FFSmith and reject truncated message records instead of baking partial banks.
- Preserve character-name tokens in FFSmith dialogue banks instead of replacing every name with a generic placeholder; the new FMS2 format requires a current FFSmith build.

## [0.43.1] - 2026-12-02

### Added

- Extend FUSE to v2 with item and spell prices, enabling FFSmith's decoded in-game
  shop rules while retaining compatibility with FUSE v1 bundles.

## [0.43.0] - 2026-12-02

### Added

- Extend FFSmith bundle baking with FMN3 monster AP and FABJ v2 ability modifier
  records, enabling the engine's ARM-verified job progression port.
- Expand the approved Mobile tileset catalog from 28 to 84 sheets and add 66
  disabled, source-bound review candidates. Include native palettes, explicit
  fitted variant colors, exact Android atlas aliases and shared forest grass
  placement. Add an audit command and complete-sheet or opt-in hybrid port set
  export for Android and FFSeraph.
- Preserve empty cells from the original Android tileset through previews and
  exports. Align the relocated world-map settlements across four Mobile
  palettes and the exact `mc76_1` alias. Add a map-stack audit and a disabled
  ice-castle draft for reviewing discrepancies on the rendered map.
- Restore the upper stair landing from Mobile in `mc19_0` and retain the two
  Android settlement cells in the CPK1 world-map layouts. Recover eleven
  same-palette terrain cells in the `mc1_1` draft. The strict tileset export
  now includes 57 complete Mobile sheets.
- Add 17 disabled partial tileset candidates for four terrain families, including
  seven exact Android atlas aliases. Keep unsupported animation runs open and
  document what to review in each palette.
- Refresh the unified graphics gallery in place with saved comparisons,
  approved and draft recipes, and 15 new battle-effect candidates. Record review
  decisions and recipe directions with separate source and target pins.

- Portable handoff/update rules covering end-user navigation, evidence, validation
  scope and what to include or omit. Add a Git hygiene assessment distinguishing
  authored research from private state, original archives and generated output.
- Research-oriented documentation hub and task-based README, with setup, graphics,
  evidence workflows and portable-project guides; grouped format/development/report
  indexes and return navigation throughout the specifications. The detailed module
  reference and research credits remain available as separate reference pages.
- `tools/docs_audit.py`: local Markdown link/heading checks and workstation-path
  scanning across versioned and non-ignored text files; no game inputs required.

- Searchable, source-filtered graphics galleries with lazy paged thumbnails,
  bounded memory/disk caches, pixel/RGBA inspection, pinned comparisons, CSV
  catalogs and page contact sheets. Mobile retained OBB art is browsable too.
- Native Mobile field-member and standard job battle sequences in Animation,
  with recorded key durations/loops, sheet search, frame PNG and strip exports.
  Unknown animation ownership remains explicitly exploratory.

- Experimental Ports → Character Lab: native field/battle palette selection,
  editable Mobile/Android donor recolors, sheet previews, source-bound JSON
  recipes, and deployable character/menu replacements through existing writers.
- Reproducible OBB/SP Mobile graphic audit, exact comparison exports, seven
  Android reverse-upscale probes, and native versus inferred character examples.

### Fixed

- Restore the Mobile backing tile at cell 69 in `mc13_3` and `mc58_0`.
  Approved tileset previews expose missing Mobile cells by default. The audit
  reports remaining coverage gaps and their indexed map or animation references.

- Ignore local projects/saves, original archives, private notes, exports, derived
  caches, routine timing output and sidecar safety copies. Stop tracking two
  generated backups and one corrupt snapshot while retaining local files/history
  and all canonical annotation data.
- Removed personal workstation references and owner-specific instructions from
  public documentation and source comments. Boot Data analysis accepts explicit
  paths or environment/repository discovery instead of a fixed drive path.
- Corrected obsolete setup/testing/capability claims and marked historical evidence
  and unavailable generated review artifacts explicitly. Documented absolute paths
  and embedded source content retained by saved project files.

- Avoid eager full-gallery decodes, thousands of thumbnail widgets, global
  mouse-wheel capture and full-image high-zoom Tk allocations. Coalesce data
  refreshes and defer hidden views; stop hidden playback and cancel pre-render
  work. Effect frame/texture caches now have byte limits and inspectors update
  only the visible page without rebuilding layer rows every frame.
- Preserve chapter-specific artwork instead of deduplicating by IDs/dimensions.
  Monster viewers use canonical chapter-local model/palette references and
  decoded stats rather than legacy placeholder aliases. Decode INP nearest
  flags in the shared image service and populate Animation on initial opening.

- Preserve original `ic` pixel indices when rendering indexed images, including
  distinct palette slots with identical RGB. Character recipes survive editing
  in Port Builder. Correct the unsupported claim that Android never reads its
  retained Mobile-format background animation file.

## [0.42.0] - 2026-11-28

### Added

- Check an extracted FFSeraph game data folder against a native save from the
  Save Editor or `ffsave_edit.py check-data`. Restore the active party's HP and
  MP in one action, including revival. Revert unsaved edits from the editor.

### Fixed

- Open and round-trip native suspended sessions that contain field dash input.
  The editor displays the saved anchor and keeps the continuation read-only.
- Preserve a distinct backup for each in-place save, reject edits to a file
  that changed on disk, and protect the opened save from JSON export.
- Keep KO in sync when editing current HP through native save fields or JSON.

## [0.41.0] - 2026-11-22

### Added

- **Music → Extract all .mld + MIDI** exports byte-exact MLD files and matching
  Standard MIDI files from all loaded Mobile chapters and the Android OBB.
  Uses a local MLD Player JAR and Java JDK 11+, keeps raw files if conversion
  fails, and reports affected tracks. Looped tracks use the full MIDI export.

## [0.40.1] - 2026-11-21

### Fixed

- Correct reversed centre/rim labels for the coloured FillCircle call in
  effects.md §3.4. The existing executable model already matches native GL:
  first colour at vertex 0, second at the rim. Original retail controller-to-GL
  checks cover 24 states / 32 fans in effects 6/51, 6/52 and 6/58.
- Add an explicit native-derived vertex-colour regression. No model behavior
  or historical conformance vector is changed.

## [0.40.0] - 2026-11-21

### Added

- Executable `ffd.field.map_flags` camera/map-option projection, checked
  against 256 frozen original ARM profiles in `field_map_camera_arm.txt`.
  Coverage errors for other owners remain explicit, not RE blockers.

### Fixed

- Decode Android field opcode `0x64` SetMapFlags as two unsigned big-endian
  words, not three bytes. Original MoveScript reads offsets 1 and 3. Correct
  the stale Android-size note in the Mobile metadata too.
- Document selector 5's distinct flag `0x100` and camera-clamp mirror at
  `FieldClass+0xdc30`. Native integration checks cover 256 combinations of
  camera and existing map owners without unrelated field writes or RNG.

## [0.39.0] - 2026-11-20

### Added

- Inspect and losslessly round-trip FFSeraph's required `SUSP` continuation
  inside `.ffsave` files. Distinguish the persistent anchor from the bounded
  session endpoint and validate version, input records, quoting and limits.
- Keep suspended sessions read-only in the save editor: editing their anchor
  would invalidate deterministic continuation. Ordinary save editing remains
  supported. Original retail save behavior is unchanged.
- Nineteen save/session tests pass, including canonical comparisons against
  FFSeraph-written Save 1, Save 19 and a suspended battle. Runtime execution
  and endpoint verification remain FFSeraph responsibilities.

## [0.38.2] - 2026-11-19

### Fixed

- Clarified that effect-bound `MtxObjCtrl` objects persist after per-effect removal but are reclaimed by later `ReleaseEffectWork` pool teardown.
- `PLAYER_MODEL` now reports the original null `MEMBER_STATUS` dereference for a selected party actor instead of silently skipping the model update; focused opcode regressions cover native field writes, hook order, model zero and enemy-side gating.
- Nearest-color palette matching handles NumPy versions whose unique-color inverse indices retain an extra dimension.

- Saved tileset builds now respect their Android destination and indexed-palette size. Fixes Prologue cpk9 → mc9 inheriting a Chapter 4 mc79 recipe and producing dark speckling. Existing editor-generated target notes are honored without rewriting sidecars; new saves include an explicit MC id, and loading a recipe restores its destination.
- Tileset matching now honors per-palette statistical records and scoped manual overrides in both directions. Maps, extracted maps and mass tileset export share source selection; native palette identity reaches the shared renderer, and Port Builder retains the matched Android variant. Converter preview/export share palette strategies and secondary-source remaps. Existing mapping files, authored palettes and legacy build sharing remain intact; see `docs/development/tileset_matching.md`.

### Added

- Added reusable regressions for the ARM-derived category-17 magic-use gate and Spell 418's `ATTACK_MODS status=1` sure-hit path. The wrapper bypasses Silence only when Toad is absent; the sure-hit marker skips hit-roll RNG for the two-target status payload.
- Palette-tolerant interior/alpha checks and independent event-pattern labels in seam reviews, plus combined event-support counts. Added a static all-context draft-audit API with clear-neighbor and adjacent-gap checks; broader MC17 validation retains the draft uninstalled after finding new contexts requiring assembly review (`docs/development/reconstruction_method.md`).
- Cross-map reconstruction review in the seam checker: combine exported JSON/JSONL evidence, count distinct layouts rather than duplicate dumps, retain donor alternatives/conflicts and protect authored cell edits. Current map/graphic/port snapshots are validated on import/export. New seam reports distinguish Android-and-port transparency from lost coverage and normalize hidden RGB in crop fingerprints (`docs/development/seam_reconstruction.md`).
- Maps seam checker with equal-dimension/full-map or layer-repetition candidates, explicit pair selection, native Mobile/Android/port edge comparisons, donor-origin and conflict tables, map occurrence navigation and read-only JSON reconstruction suggestions. Existing independent map confirmations, recipes and asset pixels remain unchanged (`docs/development/seam_checker.md`).
- Cell-level coverage review in mixed Maps and Sprite Converter, highlighted by default. Review actual map occurrences or complete sheets, distinguish Android fill and animation candidates, and inspect gaps without modifying exported images.
- Per-recipe source-only, selected-source or legacy sharing, plus opt-in nearest-Android palette blending with strength control. New choices reach previews, Maps, Port Builder and exports; Android fill, alpha and authored palette arrays are preserved. Existing recipes retain legacy inheritance and a save guard prevents silently replacing another MC's recipe.

- Linked Maps tile inspector: click a cell in any presentation to compare the Android original, Mobile source and rendered replacement, with exact converter provenance for remaps, mixed-alpha contributors, forced Android cells, backfill and unverified fallbacks. Highlights follow exact Android identities and only independently reviewed Mobile layer alignments; includes source coordinates, palette/build details, transparency previews and reusable layer selection (`docs/development/tile_inspector.md`).
- Maps now has separate Android, Mobile and Android-with-Mobile-tilesets tabs with linked selection, independent zoom/pan/layers, map search, background event/layout candidates and an explicit counterpart picker. Source-bound navigation choices can be remembered separately from genealogy confirmations; ambiguous or unreviewed matches are never selected automatically. The browser uses verified Android planes, including previously omitted small maps and absent-layer indices (`docs/development/linked_maps.md`).
- Independent event review of Chapter 5 map 2000, with a combined map-2000/2001 manifest for genealogy assessment. Retains the conditional exit, limited plane alignment and analyst authorship; existing tile confidence, manual answers and reconstruction provenance are unchanged (`docs/development/tileset_genealogy_map2000_review.md`).
- `tools/tileset_map_identity.py`: independent event/entrance dossiers for genealogy map review, using the existing native readers and variable models. Retains exact source/packet spans, competing map patterns and scoped connections; generated drafts remain unconfirmed. Includes a written Chapter 5 / map 2001 event review and an optional original-JVM destination check (`docs/development/tileset_genealogy_event_identity.md`). Parser contracts, mapping files and reconstruction grades are unchanged.

## [0.38.1] - 2026-11-09

### Added
- FFSeraph native saves (`*.ffsave`, format 1): independent reader / writer
  `ffd/formats/ffseraph_save.py` (lossless round trip, unknown optional chunks
  kept, damaged / future / out-of-range files refused), the CLI
  `tools/ffsave_edit.py` (info, dump, json, apply, set; non-destructive writes)
  and the Workbench Save Editor opening either the original `save.bin` or an
  `.ffsave`. Edits are validated against the source file: gil, quantities of
  held items, current HP / MP, member names, party groups, flags / variables,
  map and position; engine-derived values stay read-only. `dump_lines` matches
  FFSeraph `tools/ffsave_dump` line for line (`tests/test_ffseraph_save.py`).

## [0.38.0] - 2026-11-09

**The field HUD decoded and verified: Android's touch input for the widgets (`MenuWidget::Update`
and the item touches), the slide pad (`JobsMenuSlidePad`: its touches, direction, frame and
draw down to the GL calls), the field widget `FieldSceneInit` builds, op 0xa0's script buttons,
the system-menu resets and the touch block of `MoveMainProcess` that turns them into keys (ARM);
Mobile's soft keys (JVM).**

### Added

- `ffd/menus/touch.py`: the touch panel (`GetTouchInfo`, `GetPosition`), `MenuItem`'s touch
  methods, `JobsMenuButton::TouchUp` (sound, toggle, result), `MenuWidget::Update` (which item a
  touch goes to, from the last added), `SetActiveItem`, `ResetActiveItem`, `ResetSelectState`,
  `SetResultParam`, `SoundCtrlClass::ReserveSE`.
- `ffd/menus/slide_pad.py`: `JobsMenuSlidePad` — `TouchDown` / `TouchMove` / `TouchUp` /
  `TouchLeave`, `CalcDir` / `CalcSubDir` / `CalcAngle` / `CalcLength` / `CalcMove` /
  `GetPadSize`, `Update` (the four pad types, the fade, the clamp) and `Draw`.
- `ffd/field/hud.py`: `FieldSceneInit`'s widget (the pad, the save and menu buttons), the script
  buttons (`InitScriptButton`, `AddScriptButton`, `RemoveScriptButton`, `ReleaseScriptButton`,
  `SyncScriptButton`, `IsScriptButtonSelectPushEnable`, `GetPushScriptButtonID`),
  `ResetSystemMenuState`, `ResetSystemMenuButtonState`, and `MoveMainProcess`'s touch block
  (`FrameTouch`, `touch_busy` / `touch_main` / `touch_tail`); `ffd/field/frame.py` runs the
  block when a frame carries touch input (without one it stays inert, as before).
- `tools/hud_oracle.py` (families `touch`, `paddraw`, `field` on the menu text's synthetic
  GameClass world; the FieldClass and its objects on the routines' heap, compared as
  pointer-free dumps) and `ffd/menus/hud_vectors.py` (`fforacle.menus.hud/1`;
  `tests/fixtures/hud_vectors.json`, 303 vectors).
- `tools/event_oracle.py` family `ftouch`: whole field frames with the touch block live (the
  App key words, the touch and pad bytes compared after every frame;
  `tests/fixtures/field_ftouch_vectors.json`, 164 vectors).
- Mobile `ffd/mobile/soft_keys.py` (the requests, the latch, the field's labels, the sound label
  and its volume key) and `tools/mobile_screen_oracle.py` part `softkeys` with
  `--softkeys-export` (`tests/fixtures/mobile_softkey_vectors.json`, 460 vectors, label ids only);
  the JVM oracle records `Frame.setSoftLabel` (request `softlabels`).
- `tests/test_hud.py`; `menu_text.md` §7 "Touch" and "The slide pad", `maps.md` "The field HUD",
  `mobile_graphics.md` §9.13 "Soft keys".

### Verification

- ARM: `hud_oracle.py diff --n 150` — touch 151 / 151 (1 edge case: every 5 degrees and both
  sides of each boundary in three pad types), paddraw 150 / 150, field 120 / 120 and 2 edge
  cases (all eight script-button slots; every widget result before `GetPushScriptButtonID`);
  `event_oracle.py diff --family ftouch --n 400` — 359 cases compared, none differing in the
  touch block (1 where the scheduler model's 3000-command guard stops an event loop the ARM run
  finishes, the same with the touch block removed); instruction coverage over 70 programs:
  `MenuWidget::Update` 195 / 197, the pad's touches, `CalcDir`, `CalcSubDir`, `Update`, the
  resets and `SyncScriptButton` whole (but their stack checks), `AddScriptButton` 165 / 213 (the
  slot scans past the fourth outside the random part). Mutation:
  `ffd.menus.touch` 267 / 307, `ffd.menus.slide_pad` 263 / 300, `ffd.field.hud` 460 / 518.
- JVM: 1 300 cases (requests in every mode family and whole frames on Chapter 3's map 100), 0
  mismatches; 460 synthetic vectors. Mutation: `ffd.mobile.soft_keys` 74 / 81.

### Found

- `MenuWidget::Update` walks its items from the last added and gives a new touch to the first it
  lands on; the field's pad catches touches anywhere, so the buttons (added after it) win over it.
- `MenuWidget::RemoveItem` never lowers the item count: a widget that has been emptied writes its
  next item through a NULL tail.
- `CalcDir` and `CalcAngle` round the angle **up**; a direction needs min(w, h)/16 of travel;
  the field takes it past 0.05 of the pad (0.005 on an iPad or with the pad type 1), and the
  diagonal adds the second key.
- A `JobsMenuButton` of kind 2 reports a release only when the previous release was on it too.
- Mobile's left soft key on the field shows and cycles the sound volume (saved 15 frames later);
  the right one opens the menu.
## [0.37.0] - 2026-11-03

**The field text boxes' setup decoded and verified on both platforms: Android's `ScriptSentence`
(op 0x01) with the sentence inits, releases and `IsSentenceActive` — down to the OpenGL ES calls
of the `DrawSentence` that follows (ARM) — and Mobile's `method_322` with the boxes' state
machine in `method_180` (JVM).**

### Added

- `ffd/field/sentence.py` (beside 0.26's `move_sentence`): `get_buff_to_word`,
  `script_sentence` (the op's bytes into the first free slot, the message wrapped at the slot's
  width in the App's font), `init_sentence_info`, `init_sentence`, `release_sentence` /
  `release_sentences`, `is_sentence_active`.
- `tools/text_oracle.py` family `script` (model `ffd.text.vectors` `script`): synthetic
  FieldClass worlds, op 0x01 buffers and messages; `ScriptSentence`, `MoveSentence`,
  `IsSentenceActive`, the releases and inits, then `DrawSentence`, under Unicorn — `GetBuffToWord`,
  `CalcStrLineCount` and `CreateStrParseMessage` native, `GetMessageData` and `AddTrigger`
  injected, the string tables' `_FREE`s compared line by line; `export-vectors --family script --out tests/fixtures/sentence_vectors.json`
  (152 vectors, `fforacle.text/1`).
- Mobile model `ffd/mobile/sentence.py`: `setup` (`class_10.method_322`), `move` (the boxes' part
  of `method_180`, the all-clear `method_320` and its trigger), `model_vector` / `replay`
  (`fforacle.mobile.sentence/1`).
- `tools/mobile_screen_oracle.py` part `sentence` (synthetic records, messages and boxes on a
  chapter map) and `--sentence-export` (→ `tests/fixtures/mobile_sentence_vectors.json`, 400
  vectors).
- `tests/test_sentence.py` (synthetic, vectors, ARM and JVM tiers); `docs/formats/text_layout.md`
  §5 "A new sentence" and §7 "A new text box"; `events.md` "Sentences" points to them.

### Changed

- `ffd/text/field_text.py`: `DrawSentence` takes a freed string table — a crash (a NULL read) for
  alignments 0..2, nothing drawn for the others.
- `ffd/field/sentence.move_sentence` stops at the end of a string table shorter than the slot's
  count (the original reads on into the heap; no retail table is short).
- `text_layout.md` §10: the movers are specified with the field frame (`MoveSentence`,
  `MoveMessage`, `MoveTimer`, `MoveMapName`), not "not covered".

### Verification

- ARM: 200 random programs and 2 edge cases (seventeen setups, the last finding no slot;
  sixteen captions closing at once), 0 mismatches; the 152 fixture vectors; instruction
  coverage of `ScriptSentence`, `IsSentenceActive`, the releases and inits 100 %. Mutation:
  `ffd.field.sentence` 227 / 233 (the 6 survivors equivalent).
- JVM: 500 cases (op 0x01 setups and field frames) on Chapter 3's map 100, 0 mismatches; 400
  synthetic vectors. Mutation: `ffd.mobile.sentence` 183 / 191 (the 8 survivors equivalent).

### Found

- `IsSentenceActive` ANDs the 16 states as compiled: it is true only when every slot is busy.
- `GetBuffToWord` is signed: frames in of 0x8000 or more count as none (state 2 at once, and no
  fade out).
- `ScriptSentence` sets FC+0x5b8 even when no slot is free; it stores a slot's lines under the
  slot's number while `MoveSentence` and `ReleaseSentence` free them under the slot's index word
  (the same unless something rewrites +0).
- Mobile: the record's frames, x and w are single bytes (Android's are words); a box going off
  keeps its lines; the all-clear trigger (10, 0) is dropped when 32 triggers are queued.
## [0.36.0] - 2026-11-03

**The field mini-map decoded and verified on both platforms: Android's `FieldClass` mini-map —
the view, the wrap, the image's four rectangles, the backing and the marks — down to the OpenGL
ES calls (ARM), and Mobile's picture, view and draw (JVM, as draw-queue entries).**

### Added

- Android model `ffd/field/minimap.py` (`MiniMap`, on the menu text's GameClass image and a
  `FieldClass` image): `InitMiniMap`, `GetMiniMapStartX` / `Y`, `GetMiniMapRangeX` / `Y`,
  `MoveMiniMap`, `GetMiniMapDistanceX` / `Y`, `IsValidMiniMapRange`, `IsMiniMapVisible`,
  `GetMiniMapFloorPositions` with `SetMiniMapFloorPositionOutRangeFaceLB` / `RB`,
  `DrawMiniMap`, `DrawMiniMapOfFloor`, `DrawMiniMapOfEvent`, `DrawMiniMapOfPlayer`,
  `DrawMiniMapOfPoint` (the texture itself, `CreateMiniMapImage`, is 0.31's `chips.py`).
- `ffd/field/minimap_vectors.py` (`fforacle.field.minimap/1`) and `tools/minimap_oracle.py`: 5
  families under Unicorn (`range`, `floor`, `point`, `event`, `draw`) on synthetic FieldClass
  worlds; the fills native (`GameClass::FillRect`), the image a recorded `DrawImage`,
  `CheckEventAppear`, `GetEventPosition`, `IsFlagEnabled`, `GetReferenceVariable`,
  `GetCharaOfEventID` and `GetTexture` injected; `export-vectors` writes
  `tests/fixtures/minimap_vectors.json` (210 vectors).
- Mobile model `ffd/mobile/minimap.py`: the picture (`method_498`, palette slot 61), the view
  (`method_180`'s `field_424`), the draw of `method_197` (`method_520`..`530`: the backing, the
  four rectangles across the wrap, the events' and the player's marks); `field_frame.draw_frame`
  now draws it (`minimap=`) instead of raising.
- `tools/mobile_screen_oracle.py` part `minimap` (the picture on random palettes and classes,
  the view on the world map, `method_197` whole with the mini-map on) and `--minimap-export`
  (synthetic pictures, draws and views → `tests/fixtures/mobile_minimap_vectors.json`, 427 vectors,
  `fforacle.mobile.minimap/1`).
- `tests/test_minimap.py` (synthetic, vectors, ARM oracle, Mobile tiers); the "Minimap" section
  of `docs/formats/maps.md`.

### Verification

- ARM: 300 random cases a family (1 500), 0 mismatches; model coverage by the generators 99 %.
  Mutation: `ffd.field.minimap` 410 / 446.
- JVM: 564 cases on the chapter's maps (diff-only) and the 427 synthetic vectors, 0 mismatches;
  model coverage 96 %. Mutation: `ffd.mobile.minimap` 363 / 402.

### Found

- Android draws the view as four rectangles of the texture split at the wrap; the parts past a
  non-looping edge get no size. `GetMiniMapFloorPositions` `_MALLOC`s its array of four pointers
  every frame and nothing frees it (a leak of 32 bytes a frame while the mini-map shows).
- The texture (Android `LoadMiniMap`: map load and view switch only) and the picture (Mobile
  `method_498`: map load) are not rebuilt when a script changes cells: the mini-map keeps the
  map as it was loaded (seen on the jar: a chapter map's picture differs from its cells after
  the first updates).
- Mobile's view (`field_424`) moves only in the 3D branch of `method_180`: on a 2D map it keeps
  what the last world map left. Mobile has no blinking marks (Android's five
  `field_constant` +0x128.. charas) and its backing is at the full opacity (Android 0.7).

### Not covered

- The field's touch pad and the other field HUD sprites; Mobile event appearance / places
  (`method_446` / `method_452`) are inputs from the jar, as Android's are injected.

## [0.35.0] - 2026-11-02

**Battle text decoded and verified on both platforms: every Android `BattleClass` routine that
draws text — the top and bottom messages, the party, enemy, skill-info, victory and result
windows, the battle menus, the status counters and the damage digits (ARM, down to the OpenGL ES
calls) — and the Mobile battle messages and windows with the typewriter (JVM, as display lists).**

### Added

- Android model `ffd/battle/text.py` (`BattleText`, on the `ffd.menus` GameClass image and a
  `BattleClass` image with 13 `BTLACT`s):
  - messages: `StartTopMessage` / `StartTopMessageIcon` (the timer scaled by the battle speed),
    `TopMessageExec` (−1 forever, −2 until a tap, counting up / down), `TopMessageDraw`,
    `StartBottomMessage` / `EndBottomMessage` (the lines by `CalcStrLineCount` /
    `CreateStrParseMessage`), `BottomMsgDraw` (four lines, the blinking arrow);
  - windows: `DrawPlayerParamWindow` (names, HP / MP, the ATB gauges by speed class, the buff
    icons `DrawPlayerMagicStatusIcon`), `DrawPlayerParamWindowTargetMode` (the status icons and
    `DrawPlayerErrorStatus2Msg`), `DrawEnemyParamWindow` (`CheckEnemyPosition`,
    `CalcEnemyGroup`), `DrawSkillInfoWindow`, `BattleMenuDraw` and `DrawBattleMenuMain` / `Skill` /
    `Item` / `EquipChange` (the menu widgets), `DrawMenuActCursor`, `StatusDispDraw`,
    `BattleScaduleWinDraw` (the victory window), `BattleResultDraw`;
  - `PlayDamageEfc` / `PlayMissEfc` (the digits written into the effect's parts:
    `SetImageList`, u / row / size / run offset), `DrawBtlIconAnime` / `DrawBtlStatusAnime`.
- `ffd/battle/text_vectors.py` (`fforacle.battle.text/1`) and `tools/btltext_oracle.py`: 5 families
  under Unicorn (`bmsg`, `bparam`, `bmenu`, `bwin`, `bdamage`); windows, icons, sprites, images,
  animation controllers and `DrawImageEx` recorded calls, `GetUVDataSize`, `GetTouchInfo`,
  `ReserveSE` and `EffectPlay` injected; the bottom message's heap lines compared by text;
  `export-vectors` writes `tests/fixtures/battle_text_vectors.json` (195 vectors: 190 random,
  5 edge cases).
- Mobile model `ffd/mobile/battle_text.py` (`class_16`): `method_592` / `593` (top message, with an
  icon), `method_595` / `596` / `597` (the bottom message's typewriter: `<C n>` colour, `<S n>`
  speed, `<W n>` wait, `<K>` key, `<E>` end), `method_578` / `579` / `580` (the windows),
  `method_699` (the party), `method_698` / `701` (the enemies' overlap and groups), `method_556`
  (the result, then the items into the bag: `class_20.method_888`); `synth_monsters`, `replay`.
- `tools/mobile_btltext_oracle.py`: synthetic cases (menu worlds, monsters, `class_16` statics,
  13 `class_17` actors) written into the jar, every DoJa call and the final state compared (Java
  exceptions included); `--retail` keeps the jar's own tables (diff-only, never exported);
  `--export` writes `tests/fixtures/mobile_btltext_vectors.json` (240 vectors,
  `fforacle.mobile.btltext/1`).
- `tests/test_battle_text.py` (synthetic, vectors, ARM oracle, Mobile tiers);
  `docs/formats/battle_text.md`.

### Verification

- ARM: 150 random cases a family (750) and the edge cases agree with the .so, every program
  drawn again after a font sync so the text's quads (positions, colours) are compared and not
  only the glyph queue; model coverage by the generators 97 %. Mutation: `ffd.battle.text`
  1 449 / 1 641.
- JVM: 700 synthetic cases and 200 on the jar's own tables (`--retail`, diff-only), 0 mismatches;
  model coverage 94 %. Mutation: `ffd.mobile.battle_text` 565 / 631.

### Found

- Both platforms write the reserve enemies' group (id 0xDF = 223) at the index after the last
  used row: with five groups Android writes past the table, Mobile throws
  (`ArrayIndexOutOfBoundsException` on `int[5][2]`). Android `StatusDispDraw` skips an actor by
  +0xb9 bit 2, the ATB mode is the damage word's third byte (+0xbe), and `PlayDamageEfc` /
  `PlayMissEfc` write the effect's flags before any NULL test (a NULL effect crashes there);
  `PlayDamageEfc` gives one part past the digits a "0" (`digits < k`, and ARM's division by zero
  gives 0).
- The Mobile **decompile mislinks fields**: `method_556` reads `field_625` / `field_626` in the
  decompile but `c.s` / `c.t` in the bytecode (the result's items and counts) — found by the
  oracle, confirmed with `javap`; `method_556` adds the items to the bag after drawing them (an id
  of 640 throws in `method_888`).

### Not covered

- The command menu's logic and the target cursor (`battle_menu.md`, 0.22), the sprites' poses and
  effect playback (`battle_presentation.md`, `effects.md`), Mobile's damage numbers (`class_12`
  effects), `method_594` (the Mobile top message's timer); retail strings on Android (the battle
  routines read no `layout.dat`: synthetic strings only); the mini-map (0.36.0).

## [0.34.0] - 2026-11-02

**Menu text decoded and verified on both platforms: every Android menu screen, the touch widgets,
the tag pipeline and the `layout.dat` engine (ARM, down to the OpenGL ES calls), and every Mobile
menu screen with its layout engine (JVM, as display lists).**

### Added

- Android models (`ffd/menus/`, `ffd/text/tokens.py`):
  - `tokens.py`: the tag pipeline — `StrParseMessageOneLine` / `StrParseMessage` /
    `StrParseLine` / `StrParseWords` / `StrParseRegular` (`<tag n>` markers, nested numbers),
    `StrGetRegularName`, `GetUserMemberString` (member fields 0..0x24), `GetSystemMessage`,
    `GetTokenCount` / `SplitString`; every step a `_sprintf("%s%s")` into the 0x200-byte buffer;
  - `mem.py`: the GameClass byte image and its tables at the oracle's addresses (packed regions:
    deflate + base64; reads inside the world but outside every region see zeros, as on the ARM);
  - `draw.py`: `layout.dat` — `GetLayoutDataParam`, `DrawLayoutData` (13 record kinds),
    `DrawLayoutDataList`, the user registers (`SetUserValue` / `Message` / `Member` / `Anime`);
  - `screens.py` → `screens_items.py` → `screens_jobs.py` → `screens_misc.py` →
    `screens_shop.py` → `screens_save.py` (one class chain): `DrawMenu` (the dispatcher and the
    fade) and every screen — main menu, status, item (the item rule, the Memory screen, the
    detail and target windows), magic, equip, ability, job, config, name input, help, world map,
    shop (twelve pieces), save / load, title, dialogs, `DrawCursorSpr`; the shared pieces
    (`DrawLR`, `DrawMemberInfo` ×3, `DrawAbilityData` / `Window`, `check_jobMaster` …);
  - `widgets.py`: `MenuWidget::Draw` and 12 of the 13 item classes (`MenuItem`, `MenuPanel`,
    `MenuButton`, the Jobs-menu button / list / item list / member info / equip list / scroll
    bar / move button / horizontal bar, `PurchaseItemCell`; not `JobsMenuSlidePad`), widgets
    by class tag.
- `ffd/menus/text_vectors.py` (`fforacle.menus.text/1`) and `tools/menutext_oracle.py`: 9 families
  under Unicorn (`token`, `layout`, `screen`, `items`, `widget`, `jobs`, `misc`, `shop`, `save`);
  windows, frames, scroll bars, icons, sprites, images and animation controllers are recorded
  calls, `GetReferenceVariable`, `BSC_GetValue`, the save / teleport permissions, sprite sizes,
  the world map's event charas and the save slots' images injected; the .so's sine table and the
  title's load-error string replaced by synthetic ones; `export-vectors` writes
  `tests/fixtures/menu_text_vectors.json` (380 vectors: 370 random, 10 edge cases).
- Mobile model `ffd/mobile/menu_text.py`: `class_5.method_135` (`o.a(Graphics)`) — screens 0 / 9
  main menu, 1 jobs, 2 abilities, 3 items, 4 magic, 5 equip, 6 status, 7 order, 8 config, 11
  help, 13 shop, 14 party select / status, 15 name entry — and the `class_20` layout engine
  (`method_957` / `958` / `959` / `960`, 13 record kinds, the user registers `field_1076` ..
  `1079`), the member panels (`method_1084` / `1085`), the lists (`method_877` / `879` / `880`),
  the cursors; `synth_world` (a seeded synthetic world at the jar's array sizes), `replay`.
- `tools/mobile_menu_oracle.py`: synthetic worlds and cases written into the jar, every DoJa call
  of `method_135` compared (Java exceptions included); `--retail` keeps the jar's own tables
  (diff-only, never exported); `--export` writes `tests/fixtures/mobile_menu_vectors.json`
  (260 vectors, `fforacle.mobile.menu/1`; worlds by seed, pinned by SHA-256).
- `tests/test_menu_text.py` (synthetic, vectors, ARM oracle, Mobile tiers);
  `docs/formats/menu_text.md`.

### Verification

- ARM: every family's random and edge cases agree with the .so (820 exported, 380 kept); the game's
  own `layout.dat` in place of the synthetic tables (`diff --retail-layout`, diff-only): 183 / 183.
  Mutation: `ffd.menus.widgets` 739 / 869, `ffd.text.tokens` 454 / 526.
- JVM: 3 000 synthetic cases and 300 on the jar's own tables (`--retail`, diff-only), 0
  mismatches. Mutation over the Mobile layout engine, panels and lists: 770 / 875.

### Found

- The Mobile **decompile drops code the bytecode has**: `method_146` (party select) poses each
  sprite and sets `j.a:Z` around the selected member's records (a mastered job then shows its
  level, not system string 105), and screen 14's list cursor moves 6 px down on an empty row — both
  found by the oracle, confirmed with `javap`; the model follows the bytecode.
- Android `DrawItem` writes its help pages into MenuClass +0x6cc..+0x6d4 (80 / 85 / 83); the
  shop's party marks bob by `(frame % 8) / 2`, so a negative frame indexes the three words before
  the table; a string ending in a truncated UTF-8 sequence makes the glyph reader run past its
  NUL (undefined; the generators cut at character boundaries).

### Not covered

- `JobsMenuSlidePad::Draw`, `PurchaseScene::Draw`, `PasswordScene::Draw` (touch pad, in-app
  store, transfer password); battle text (0.35.0), the mini-map (0.36.0).

## [0.33.0] - 2026-10-27

**Text layout decoded and verified on both platforms: the Android font (the glyph cache and
atlas), the string routines and word wrap, and the field's text (ARM, down to the OpenGL ES
calls); the Mobile string routines and field text (JVM, as display lists).**

### Added

- Android models (`ffd/text/`):
  - `font.py`: `MtxFont` — `Create` / `SetSize` (the Java font height, the cell, the 8-entry
    height cache), the 200-glyph LRU cache and its queue, `CreateUniCharGlyph` (Java's bitmap
    into the alpha atlas), `Sync` (the atlas reaches GL only with *upload*), `DrawString` (two
    triangles a glyph, the shadow, **nothing drawn until every glyph is uploaded**),
    `DrawStringR` / `GetStringSizeR` (newlines, words by the language type, the line step);
    the UTF-8 helpers (`GetUTF8Size` / `Char`, `PointerOfIndex_MLS`, `CharAt_MLS`,
    `Length_MLS`, `CalcWordEnd`);
  - `layout.py`: `MtxGraphics3D::DrawString` / `DrawStringR` (alignment, the position turned
    into viewport pixels, the pixel projection), the width / height routines,
    `DrawNumberString`; `GameClass` `DrawString` ×2, `drawString`, `stringWidth`,
    `DrawStringMultiLine` ×2, `DrawValueString`, `DrawFrameString`, `DrawPlayTime`, the colour
    routines, `IsSmallFontUseLanguage`, `CalcStrLineCount`, `CreateStrParseMessage`, `MesCut`,
    `GetMapName`, `MenuClass::GetNumberString`; the `printf` conversions they pass to
    `__vsprintf_chk` (`%d` with a `0` flag and width, `%s`; any other raises);
  - `field_text.py`: `FieldClass` `SetMessage` (a message wrapped into its lines at 0x18C
    design units in the App's font — newlines only for language types 0 and 5 — and a
    continued message's page shift, **in place front to back**, which repeats the first lines of
    a continuation longer than a page), `DrawMessage` / `Name` / `Text` / `Icon` / `Window` /
    `Select`, `GetMessageWindowStartY`, `DrawMapName`, `DrawMoneyWindow`, `DrawTimer`,
    `DrawSentence` (windows and icons as recorded calls).
- `ffd/text/vectors.py` (`fforacle.text/1`: replay; the synthetic Java font `SynthFont`) and
  `tools/text_oracle.py`: 5 families under Unicorn with every `gl*` import and every JNI call
  logged (`utf8`, `font`, `gfx`, `game`, `field`); `export-vectors` writes
  `tests/fixtures/text_vectors.json` (678 vectors: 660 random, 18 edge cases).
- Mobile models (`ffd/mobile/`): `text_layout.py` (`class_20` `method_987` / `988` / `989` /
  `1043` / `1044` / `1045` / `1046`, `class_5.method_150`, the game's `printf` `method_1145`;
  the oracle's stand-in DoJa font as `StandInFont`) and `field_text.py` (the text pieces of
  `method_197`: the play-time box, map name, message and speaker, choice box, the five text
  boxes, the money box; `method_310`, the message cut at its newlines — a text ending in a
  newline counts as one line — with Android's page shift).
- `tools/mobile_screen_oracle.py` parts `text` and `fieldtext`; fixture families `text` and
  `fieldtext` in `tests/fixtures/mobile_screen_vectors.json` (now 2 170 vectors).
- `tests/test_text_layout.py`: hand-worked cases for both platforms, the fixture, the oracle
  tier. The text oracle is in the Tool Runner.
- `docs/formats/text_layout.md`.

### Changed

- `ffd/mobile/draw_queue.py`: the queue replays text (kind 7), multi-line text (kind 12) and
  windows (kind 9) through `text_layout`; `DrawQueue.text_outlined` is **`text_lines`** —
  kind 12 is `method_988`, the multi-line string, not an outline. The `queue` part and its
  vectors replay those kinds (only icons, kind 11, stay queue-only).
- `ffd/mobile/field_frame.py`: `draw_frame` takes the text state (`text=`) and draws the text
  pieces in `method_197`'s order; only the mini-map still raises.
- `ffd/images/graphics3d.py`: `Graphics3D.font` (+0x4b0).
- Docs: `formats/maps.md` ("The frame"), `formats/mobile_graphics.md` §9, the confidence
  matrix, the discoveries log, `conformance_vectors.md`, `arm_oracle.md`, `jvm_oracle.md`,
  `toolkit_status.md`, `docs/README.md`.

### Verification

- ARM: `tools/text_oracle.py diff --n 300` — 300 random cases per family and 18 edge cases
  (`utf8` 1, `font` 4, `game` 3, `field` 10), 0 mismatches; mutation against the fixture —
  `ffd.text.font` 520 mutants, 434 killed; `ffd.text.layout` 253 / 232; `ffd.text.field_text`
  587 / 558 (each run on an earlier cut of the fixture, its survivors re-run on the edge cases
  added since). Every survivor is equivalent or out of reach — constructor defaults; numeric
  paths no font the game creates reaches (saturating conversions, NaN, sizes past 2^30, an atlas
  side already a power of two, a zero font height, divisors 0 and 1); reads past the terminator
  and the undefined 0xF8..0xFB leads; the unused arguments of the measuring calls; loop guards
  the terminator test already ends; both ways of hanging; `printf` forms the game never formats;
  draw-flag bit 0 (unused); language types ≥ 9; `InitMessageInfo` clears that `SetMessage`
  overwrites; the divide-by-5 reciprocals over 0..4 — but one: the exact 0x18C wrap boundary (a
  line 0x18D units wide) is not generated.
- JVM: all 18 parts of `tools/mobile_screen_oracle.py`, 5 251 checks, 0 mismatches (`--export
  --n 400`: 4 085; the map parts at `--n 100`: 1 166); mutation against the fixture —
  `ffd.mobile.text_layout` 296 mutants, 282 killed (the 14 survivors equivalent),
  `ffd.mobile.field_text` 582 / 544 (38 survivors: 15 constructor defaults and table bounds the
  oracle never varies, 21 equivalent, 2 on paths the screen never reaches).

## [0.32.0] - 2026-10-27

**The field's backdrop and full-screen effects decoded and verified on both platforms: the
Android field view, far layers, BG layer animation, fades, wipes, screen filter, encounter and
the whole frame (ARM, down to the OpenGL ES calls); the Mobile field screen (JVM, as display
lists).**

### Added

- Android models (`ffd/field/`):
  - `field_view.py`: the 2D view and `Set3DMode` (`Perspective(45, w / h, 1, 1024)` + `LookAt`
    from the oblique angle and the look chara's height, the far plane moved to the screen's
    lower edge + 64), `camera3D::BuildUpVector`, `Set3DFog` / `InitFog` / `GetFogAlpha` /
    `GetFogLength` / `IsFogPositive`, on FieldClass words (`FieldWords`);
  - `backdrop.py`: `DrawFar` / `DrawFarOfFore` (a 3 × 3 tiling per layer, divisors
    n · const[0x98] / 2^k; the clear-colour fill without a far) / `DrawFarOfBack`,
    `MoveFar` / `MoveFarScroll` (the camera step unwrapped across the map edge) /
    `MoveFarAnime`, `DrawBGLayerAnime` (rows and columns through `UnProject` / `Project`, one
    pixel of overlap per copy) / `MoveBGLayerAnime`;
  - `screen_draw.py`: `DrawFade`, `GameClass::DrawWipe` (the band wipe and the white / black
    fades), `DrawScreenFilter` (side curtains, the vignette circle, the second pass), the flash
    blink, `DrawFlash`, `DrawMapChipBgColor` and the encounter state routines;
  - `field_frame.py`: `DrawMapField`, `DrawMapAll` at GL level, both `DrawEncountEffect`,
    `CreateEncountEffectScreen`, `SceneDraw` in every scene state (the field size from the
    App's screen ratio), `DrawMainProcess` (the damage tint), `DrawModeBattlePause`; the text
    pieces and the menu are hooks.
- `ffd/effects/obj_draw.py`: `FieldClass::DrawEffect` → `ObjCtrlWorkDraw` →
  `MtxObjManager::Draw` → `MtxObjCtrl::Draw` (the effect objects, their trails and alpha
  phases). `ffd/effects/keyframe.py` `draw_ops` / `tag_layers` and
  `ffd/images/graphics3d.py` `apply_efc_ops` draw `MtxEfcCtrl` controllers down to GL;
  `graphics3d.py` adds `Perspective`, `LookAt`, the fog state and `ClearView`'s colour
  (+0x4a8; `tools/gl_oracle.py` writes it from a state's `clear`).
- `ffd/field/view_vectors.py` (`fforacle.field.view/1`: encoding, replay, sha256 digests for
  large expected values) and `tools/fieldview_oracle.py`: 17 families under Unicorn with every
  `gl*` import logged (`mat44`, `upvec`, `view3d`, `fogs`, `far`, `farmove`, `bganim`, `fade`,
  `wipe`, `filter`, `fills`, `encstate`, `efcgl`, `objdraw`, `mapfield`, `encount`, `scene`);
  `export` writes `tests/fixtures/field_view_vectors.json` (1 720 vectors).
- `tools/gl_oracle.py` family `camera` (`Perspective`, `LookAt`, fog; 640 vectors in all).
- Mobile models (`ffd/mobile/`): `draw_queue.py` (`class_0`'s 512-entry priority queue and its
  replay as a display list), `display.py` (the effect pictures, the far backdrop),
  `field_layers.py` (scroll, dirty cells, the ring buffers), `field_charas.py` (order, cull,
  alpha, shadow, priority, wading), `world_map.py` (the 3D view: camera, fog, the curved
  ground, billboards, tilt / zoom), `field_screen.py` (screen ops, fade, flash, shake, the
  damage tint, the encounter transition), `palette_fx.py` (`class_2` palette fades and blends,
  ops 0x27..0x29), `field_frame.py` (`method_197` whole, the encounter capture, the view
  switch, the main loop's mode transitions).
- `ffd/mobile/screen_vectors.py` (`fforacle.mobile.screen/1`) and
  `tools/mobile_screen_oracle.py`: 16 parts on the user's jar under the JVM oracle, compared
  as display lists (the stand-in DoJa `Graphics` records every call through the new
  `fforacle.jvm.GLog`; images by name); `--export` writes
  `tests/fixtures/mobile_screen_vectors.json` (1 770 vectors, the synthetic parts).
- `tests/test_field_view.py` and `tests/test_mobile_screen.py`: hand-worked cases, the
  fixtures, the oracle tiers. Both oracles are in the Tool Runner.

### Changed

- Event op 0x96 is **SetScreenFilter** with a 22-byte block (`ffd/events/opcodes.py`,
  `ffd/field/flow_ops.py`; was "AnimConfig", 11 bytes — contradictions #69); its model and
  `tools/field_oracle.py` (`flow` family) cover it.
- `ffd/mobile/maps.py`: bytes 28 / 29 are the far backdrop (key `far`; `pal_anim` kept),
  flag bit 20 the far backdrop and bit 11 a 3D map (contradictions #70).
- JVM oracle stand-ins: `Graphics` records display lists, `Image` / `Palette` / Graphics3D
  classes complete what the field screen calls (`Primitive`, `Texture`, `Fog`, `FastMath`);
  `Oracle` ops `glog` and `ihash`.
- `tools/mutation_check.py` accepts fixtures keyed by `family`, and replays the corpus on the
  unmutated module first: a failing baseline (a missing sine table, say) used to count every
  mutant as killed.
- `formats/maps.md`: new sections "The field view", "The backdrop", "Over the screen", "The
  frame" (Android) and "The field screen (Mobile)". `formats/effects.md` §3.4 / §3.5 (effect
  controllers and objects drawn down to GL) and §4 (the camera family; `FillCircle` with
  n ≤ −2 writes outside its buffers). `formats/mobile_graphics.md` §9 "The field screen".
  `formats/events.md` points to them.
- Other docs: the confidence matrix (new rows), the discoveries log, contradictions #69 / #70,
  `conformance_vectors.md`, `arm_oracle.md`, `jvm_oracle.md`, `toolkit_status.md`,
  `contract_ffseraph_event_vm.md`, `README.md`, `docs/README.md`.

### Verification

- ARM: every `fieldview_oracle.py` family 150 / 150 (`diff --n 150`), `gl_oracle.py` 640
  vectors; mutation against the fixtures — `field_view` 93 mutants / 86 killed, `backdrop`
  183 / 162, `screen_draw` 214 / 204, `obj_draw` 53 / 48, `field_frame` 242 / 213, the frame's
  `graphics3d` routines 146 / 138, the camera routines 26 / 20: 81 of the 86 survivors
  equivalent, 2 not reached, 3 differ only on a −0 sum.
- JVM: 3 974 checks over 16 parts, 0 mismatches; mutation against the fixture — `palette_fx`
  705 / 668, `field_screen` 821 / 761, `draw_queue` 187 / 161: of the 123 survivors 105
  equivalent, 12 in the oracle tier (map data), 4 fixed-argument defaults, 2 not reached;
  `field_frame` (141 / 26) is checked by the oracle parts.
- Edge cases the export adds found that the Mobile queue holds all 512 entries and that a full
  queue draws its first entry at x = −1.

## [0.31.0] - 2026-10-21

**The FFSmith bundle carries the map chips: FFM7 maps, `data/capk.bin`, every battle background.**
For FFSmith 0.10.0 (its cell flags, draw order and chara-drawing ports of 0.23.0 / 0.26.0 /
0.29.0, and the map header bytes).

**The Help screen and the menu touch layer decoded and ARM-verified** (menus survey #14: the
screen event op 0x76 opens, where FFSeraph's live story route stops at Map 301). *A new model,
oracle and fixture (MINOR); the version bump waits for confirmation.*

### Added

- `ffd/menus/help.py` models the Help screen (MenuClass mode 11) and the touch layer every menu
  screen runs on:
  - the data: `GameClass::LoadHelp` builds the help table from `system_message.msd` section 3
    (the strings, one per language) and section 14 (each column's first / last line): trailing
    empty lines are trimmed and every column gets a one-byte terminator, so a column of 17·k body
    lines counts an extra page; a range two lines short is skipped. The getters (`GetHelp*`:
    17 lines per page, as on Mobile). `parse_help_text` / `help_columns` read the user's file
    without the engine;
  - opening (`SetHelpDialog` both forms, `SetHelp` both forms, `HelpFuncStart`), one frame
    (`HelpFunc`, `HelpFuncColumn`, `HelpFuncPage`: OK or a tap on the selected row opens a
    column; up / down wrap; Cancel / Back leave; a touch selects; column 14 opens the privacy
    policy through JNI `webTo`; OK on the last page leaves), leaving (`InitMenuMode(12)` /
    `InitHelpReturn`: back to Config with its cursor on Help), the `MenuFunc` frame with its
    5-frame fades, and the drawing (`DrawHelpColumn`, `DrawHelpPage`, `DrawMenu`);
  - the touch layer: `MoveWidget` (hit tests in table order, taps, the press lost 4 px from the
    touch's start, the scrolling list in binary32 with ×0.9 inertia, the scroll-bar strip, the
    clamps, the slide lock), `ResetWidget`'s help case, `AddWidget` and
    `GameClass::GetLayoutDataParam`.
- `ffd/menus/help_vectors.py` (`fforacle.menus.help/1` encoding and replay) and
  `ffd/menus/help_engine.py` (`fforacle.menus.help.engine/1`: the vectors on named fields).
- `tools/help_oracle.py` runs 29 original routines in 9 families under Unicorn (keys, sounds,
  the touch panel with float answers, allocations, every draw call with its arguments, the JNI
  calls recorded; `memset` implemented); `MenuFunc` + `DrawMenu` frame after frame, with
  `ResetWidget` recorded in the cases that go back to Config. 300 cases a family and 269 forced
  corners (the 17-line boundary, skipped columns, the privacy column, the 4-px threshold, view and
  row edges, exact clamps, ±1 velocity decay, saturation, ±∞ and 0 / 0 in the scroll-bar
  formula, every `GetLayoutDataParam` field): 0 differences. `export-vectors` writes
  `tests/fixtures/menu_help_vectors.json` (749 vectors); `export-engine` projects them for an
  engine (no ARM needed). Mutation check: 742 mutants, 634 killed; the survivors are 66
  equivalent and 42 in the retail-text helpers. In the Tool Runner as *Help screen oracle*.
- `tests/test_menus_help.py`: hand-worked help tables, pages, the screen's keys, the privacy
  column, Cancel with each return, the fade, taps on a scrolled list, drags, inertia and clamps,
  the slide lock, the drawn rows, a synthetic `system_message.msd`; the fixture; the engine
  projection; the oracle tier.
- `docs/formats/help.md` (the spec) and `docs/development/contract_help.md` (the FFSeraph /
  FFSmith hand-off).

- **Analysis → Tileset Genealogy**: a dedicated GUI for all six existing genealogy analyses, with background execution, cancellation, saved-report filtering and evidence/provenance inspection, linked-record lookup and visual review images. Reuses the read-only CLI; parser, mapping and converter behavior is unchanged. Guide: `docs/development/tileset_genealogy_gui.md`.
- `ffd/android_export/ffsmith_bake.py`: maps are **FFM7** — after the events, a chip block from
  `ffd.field.map_header.load_map_info` (ARM-verified): the clear chip, the spawn layer, header
  bytes +0xdc30 / +0xdc31 / +0xdc32, the four battle-background bytes, every engine layer's flags
  (tiles, attribute plane, second plane, wrap x / y — the per-layer wrap flags are baked at last)
  and the attribute planes, plus the encounter ratio +0xad4 (`_map_info`, `_chip_block`).
  `_bake_ui` writes every battle background `ui/btlbg{bg}_{v}.tex` (the `btlbg%d_%d` images
  ScriptEncount and BSC `LOAD_BG` name; `ui/btlbg.tex` stays for older engines). `data/capk.bin` is `capk.dat` verbatim,
  for the engine's own `LoadChipAttribute`. `chipfloor.bin` / `chipanim.bin` are still written
  for older engines.
- `tools/charadraw_oracle.py export-engine` (no ARM needed): the `chara2d` / `chara3d` vectors
  projected onto the outer `DrawChara` decision (`[x, y, alpha, wading]` or null) for an engine
  with its own renderer (`ffsmith.field.chara_draw/1`; FFSmith `tests/unit/data/`).
- `tests/test_ffsmith_chips.py`: synthetic map chunks through `_map_info` / `_chip_block` /
  `_write_ffmap`, read back with a reader mirroring FFSmith's `load_ffmap`; `capk.bin` verbatim;
  the battle backgrounds.

### Changed

- `docs/architecture/asset_pipeline.md`: FFM7 and `capk.bin` (the "wrap flags never baked" and
  "+0xdc30..32 meaning open" notes are closed).
- `contradictions.md` #64 / #66: the FFSmith pass is recorded.
- The Help screen: **the page index is never drawn on Android** — `DrawHelpPage` draws from the
  list's scroll — so op 0x76's page argument has no visible effect (`events.md` 0x76 row);
  `SetHelpDialog(c, p, 1)` drops the column; seven help routines have no caller. Survey #14 done
  and #12's shared touch layer with it (`menus_ui_survey.md`), the roadmap, the confidence matrix
  (new row), `conformance_vectors.md`, `arm_oracle.md`, `toolkit_status.md`, the discoveries
  log, `docs/README.md`, `README.md`, the `ffd.menus` docstring. `layout.dat`:
  `GetLayoutDataParam` sign-extends every 16-bit field, x included (`ffd/ui/layout.py`, the
  survey).


## [0.30.0] - 2026-10-20

**Mobile field charas decoded and JVM-verified: the chpk field grid is data, the same template as Android's.**

### Added

- `ffd/mobile/field_chara.py` models how the Mobile field animates a chara. Boot_data §19 is a TOC of `class_18` animation records; party members name one with chara_set `field_188`, map NPCs with record byte 40. `chara_picture` is `method_262`: the record, image 0 bound to sheet slot 27 + word 1, the chara's animation, the speed `field_constant[73 + speed class]`. Animation ids come in fours (`direction`, `pose`: `method_210` / `211`, with Java int wrapping). §20 holds the motion sets; `direction_offset`, `action_base` and `action_anim` are `method_245` and the animation choice of `method_244`. Also: the record census helpers, the Android `field_anm` comparison, and a `class_18` record / §19 section writer for synthetic data.
- `tools/mobile_oracle.py fieldchr` has five parts: `ids`, `draw` (synthetic records over synthetic paletted sheets, drawn tick by tick, half of them through `method_262`), `action` (`method_244` on live charas with synthetic motion words), `choose` (every movement command on every chara of sample maps, then six `method_230` frames) and `retail` (every §19 record × animation through `method_262`). Over every bootable chapter: 61 989 checks, 0 mismatches. `--export` writes `tests/fixtures/mobile_field_chara_vectors.json` (`fforacle.mobile.field_chara/1`, 480 vectors); `ffd.mobile.vectors.replay` replays them. Mutation check: 75 mutants, 69 killed; the 6 survivors are 4 range guards, an unreachable branch and an equivalent comparison.
- `tests/test_mobile_field_chara.py`: hand-worked ids, motion sets, animation choices, sections and frames; the fixture; a retail tier (every chapter's §19 / §20, record 1 = the party template); a live tier (`FFL_JVM_TESTS=1`).

### Changed

- `formats/mobile_graphics.md` has a new §8, "Field charas". Record 1 is the party template: 25 sprites on a 5-column × 6-row grid of 16 × 24, the same cell for every sprite as Android `field_anm` entry 1 (50-px pitch), the same sprites in all 53 animations, Android durations doubled. Mobile and Android sheets are not transposed (contradictions #68).
- Corrected the "engine-hardcoded" and "transposed" statements in `animations.md`, `sprites.md`, `toolkit_status.md`, the confidence matrix (row → HIGH), the `mobile_to_android.py` docstring and the comparison registry note. The mapping specs are unchanged.
- `ffd/mobile/tables.py` names boot §19 / §20; `progression.py` labels member `field_188` as the field animation record.
- Other docs: `jvm_oracle.md`, `mobile_runtime.md`, the discoveries log, `README.md`, `docs/README.md`.

## [0.29.0] - 2026-10-20

**How the field draws a chara decoded and ARM-verified, down to the OpenGL ES calls.**

### Added

- `ffd/field/chara_draw.py` models both `FieldClass::DrawChara` routines. The box size comes from `GetAnimeRect` and the screen point is the draw order's. On a layer that wraps in x, a box reaching across the seam on the right is retried one map width to the left. A chara is culled only when its box is more than a screen width or height from the centre. Cell flag 0x40 hides it; flag 0x100 with height < 16 makes it wade. Alpha is the level · 255 / `field_constant[0x58]`, faded by depth in 3D view mode. The shadow (flag 0x8) is drawn at half alpha, and the zoom is undone unless flag 0x20 is set. The texture filter is set every frame. A wading chara is drawn twice under a scissor at the water line: half alpha below, full alpha above.
- `ffd/images/graphics3d.py`: `unproject_ratio1`, `set_scissor` (in viewport pixels through the screen ratio and viewport origin) and `reset_scissor`.
- `tools/charadraw_oracle.py` runs both originals with `GetAnimeRect`, `IsShakeTargetOfChara`, `MtxAnmCtrl::Draw` and every graphics routine they reach under Unicorn, logging every `gl*` call. It covers families `unproj1`, `scissor`, `chara2d` and `chara3d`. `export-vectors` writes `tests/fixtures/chara_draw_vectors.json` (`fforacle.field.chara_draw/1`, 420 vectors; the ones marked `sine` need your sine table). `retail --obb` draws every animation of `field_anm.dat` as a chara (4 550 draws) and a chara on the hidden and wading cells of all 1 679 retail maps (15 934 draws): 0 differences. Mutation check: 189 mutants, 176 killed, 13 equivalent survivors; the new `graphics3d` routines 14 / 14.
- `tests/test_chara_draw.py`: hand-worked screen points, alpha levels, height, hide and wading cells, the cull boundary, the wrap seam, colours, the shadow, the zoom flag, filters, the 3D fade, the wading scissor split, `SetScissor` and `UnProjectRatio1`; the fixture; the oracle tier. The oracle is in the Tool Runner.

### Changed

- `formats/maps.md` has a new section, "Drawing a chara". The "Drawing a layer" section gains how the frame reaches the screen: the scale is min(width / 640, height / 384), not rounded, into a centred letterboxed viewport with no render target. With a nearest filter at an integer scale, the half-texel inset still makes a cell's edge texels narrower and two inner texels wider.
- Other docs: the confidence matrix (new chara-drawing row), `effects.md` §4.2, `conformance_vectors.md`, `arm_oracle.md`, `toolkit_status.md`, the discoveries log, `docs/README.md`.

## [0.28.0] - 2026-10-20

**How the field draws a map layer decoded and ARM-verified, from the chip lookups to the OpenGL ES calls.**

### Added

- `ffd/field/map_draw.py` models `FieldClass::DrawMapChips`. It picks the visible rows (kept when `UnProject` puts them inside the window, one row of margin on each side) and columns (the window edges taken back through `Project`, ± 32 px), wraps layers that wrap, and merges neighbouring chips on one sheet row into one quad. Each quad is 6 vertices with texcoords half a texel inside the run. There is one `GL_TRIANGLES` primitive per sheet slot, slot 0 drawn first. The texture filter is set each frame: `GL_LINEAR` in 2D, and `GL_NEAREST` for flagged sheets only in 3D view mode.
- `ffd/images/graphics3d.py`: `Primitive` (`MtxPrimitive`, entries past the capacity dropped), `draw_primitive` (the arrays by flags; the draw count is the smallest array in use), `set_interpolate_filter`, `unproject`, `unproject_ratio` and `project`.
- `tools/mapdraw_oracle.py` runs the original `DrawMapChips` with the chip routines, the projection helpers, `BindTexture`, `SetInterpolateFilter`, the `MtxPrimitive` routines and `DrawPrimitive` under Unicorn, logging every `gl*` call. It covers families `prim`, `proj`, `chips2d` and `chips3d`. `export-vectors` writes `tests/fixtures/map_draw_vectors.json` (`fforacle.field.map_draw/1`, 350 vectors). `retail --obb` draws every tiled layer of all 1 679 retail maps (2D at three camera positions with two frame counters, plus one 3D camera): 23 408 layer draws, 3 715 728 quads, 0 differences. Mutation check: 188 mutants, 171 killed, 17 equivalent survivors; the new `graphics3d` routines 81 / 81.
- `tests/test_map_draw.py`: a hand-worked 64 × 64 window over a 4 × 2 map (rows, runs, vertices, half-texel texcoords, sheet order, scroll, wrap, filters, a texture without a name, an empty layer, a too-wide view), primitives, the fixture, and the oracle tier. The oracle is in the Tool Runner.

### Changed

- `formats/maps.md` has a new section, "Drawing a layer". It closes the unknown "`DrawMapChips` itself not under the oracle": a layer is drawn whole, with no per-chip ground / overhead split.
- `formats/tilesets.md`: the load-time `GL_NEAREST` is replaced every frame by `DrawMapChips` (linear in 2D).
- Other docs: the confidence matrix (new map-layer drawing row; the chip and OpenGL-stream rows point to it), `effects.md` §4.2, `conformance_vectors.md`, `arm_oracle.md`, `toolkit_status.md`, the discoveries log, `docs/README.md`.

## [0.27.0] - 2026-10-20

**What `MtxGraphics3D` hands to OpenGL ES decoded and ARM-verified, down to the bits of every matrix and vertex.**

### Added

- `ffd/images/graphics3d.py` models the engine's graphics layer at the OpenGL ES 1.1 boundary. The matrices live on the CPU: two current matrices and a push stack of 8 slots that saves both. Every change goes through `matrix44::Mul` (fused binary32) and reloads with `glLoadMatrixf`. `RotateRad` uses the engine's sine table. The model also covers the render-state caches (blend, env mode, alpha test, line width), `BindTexture` with the env colour modes, and the `DrawImageEx` quad with its integer-truncated UVs over the physical texture size. Lines, rectangles, circle outlines and fans, and ellipses are covered too. Each GL call is logged with its matrices, colours and vertex arrays. A fast exact binary32 fused multiply-add keeps replays quick.
- `tools/gl_oracle.py` runs 44 original routines under Unicorn and records every `gl*` call, reading the client arrays at `glDrawArrays` through a GL shadow. It covers families `matrix`, `state`, `image`, `shape` and `anmgl` (`MtxAnmData::Draw` on top). `export-vectors` writes `tests/fixtures/graphics3d_vectors.json` (`fforacle.graphics3d/1`, 540 vectors; the ones marked `sine` need your sine table). `retail --file` draws every retail animation of `btlanm_sp`, `field_anm`, `sysanm` and `feanm` down to GL: 11 792 frames, 386 058 GL calls, 0 differences. Mutation check: 586 mutants, 498 killed, 88 equivalent survivors.
- `tests/test_graphics3d.py`: hand-worked matrix-stack, state, image and shape cases, the fixture, and the oracle tier. The oracle is in the Tool Runner.

### Changed

- `formats/effects.md` §4 is HIGH for the GL calls. §4.2 is rewritten from the oracle and now covers the matrix stack, rotation, UVs, the env colour modes (mode 2 clamps with `max(1, …)`) and the shapes. A retail census found that `FillCircle` steps 22.5° whatever the point count, so circles with n = 32 cover the disc twice and n = 6 draws a wedge (contradictions #67).
- The Effect Player (`ffd/effects/render.py`) fills circles as the original triangle fan.
- `tools/mutation_check.py` passes the sine table to a `--replay` function that takes one.
- Other docs: the confidence matrix (new OpenGL-stream row), `conformance_vectors.md`, `arm_oracle.md`, `toolkit_status.md`, the discoveries log, `docs/README.md`.

## [0.26.1] - 2026-10-20

**Docs: stale confidence-matrix rows refreshed.**

### Changed

- The confidence matrix now reflects work recorded elsewhere: boot conditions 2 / 3 (ARM 2026-09-30), the random-encounter roll (common event 262, decoded 2026-08-07), NPC auto-wander (decoded 2026-07-11; FFSmith `Field::tickWander`), the original `save.bin` (HIGH, ARM 2026-09-30), the battle end phases (ARM, §8.17) and `ClearCommand`'s act mask (ARM `clrcmd`).
- `battle_resolution.md`: the menu-cycle diagram's `ClearCommand` mask is ARM; the §10 residue no longer lists the Memory-screen press rules (ARM since 2026-10-13, `field_use.md` §6). `conformance_vectors.md`: the end phases are no longer listed as a gap.

## [0.26.0] - 2026-10-20

**The field draw order decoded and ARM-verified: effects, layers and charas in one sort, the cell-flag weights, the 3D depth cut.**

### Added

- `ffd/field/draw_order.py` models `FieldClass::SortIndexOfChara`, `GameClass::IndexSort` and the dispatch loop of `DrawMapAll`. Effects (`draw_order << 16`, `| 0xffff` in 2D), tiled layers (`l − n`, + `l · 0x30000` above the overhead threshold) and shown charas (depth + weight · 0x10000) share one 324-slot ascending sort. The chara weight comes from the cell flags (0x1000 → 7, 0x80 → 4, 0x2000 → 1, else 3·layer + 1 in layout mode 1, else 1). The 2D depth is pixel y + 16 + `field_constant[0x52 + prio]`. The 3D depth comes from `MtxGraphics3D::UnProjectRatio` (fused `vector4::Mul`, modelled bit for bit); charas whose z / w is outside [0, 1] are not drawn. Shake applies by byte or by mask. The exchange sort swaps equal keys, and keys past the empty slot are never drawn.
- `tools/draworder_oracle.py` runs the original routines under Unicorn: `indexsort`, `unproject`, `sort2d`, `sort3d` (the sorted keys are read back from the routine's stack frame) and `drawall` (the draw calls logged), with forced edges. `export-vectors` writes `tests/fixtures/draw_order_vectors.json` (`fforacle.field.draw_order/1`, 410 vectors). Mutation check: 223 mutants, 180 killed; the 43 survivors are equivalent.
- `tests/test_draw_order.py`: hand-worked keys, weights, shake, the 3D ratio cut, the sort's tie order, the dispatch and a fused-rounding case, plus the fixture and the oracle tier. The oracle is in the Tool Runner.

### Changed

- `formats/maps.md` gains a "Draw order" section. The cell-flag table now names the readers of 0x80 / 0x1000 / 0x2000 (the draw weights), and that unknown is closed (contradictions #66; unresolved #11 residue resolved).
- `formats/effects.md` §3.2: the effect's sort key is HIGH; §6 no longer lists the sort as open.
- Other docs: the confidence matrix (new "Field draw order" row; the effect row's sort key and the cell-flag row updated), `conformance_vectors.md`, `arm_oracle.md`, `toolkit_status.md`, the discoveries log.

## [0.25.0] - 2026-10-20

**Animation playback and the party-model choice decoded and ARM-verified; every retail animation replays exactly.**

### Added

- `ffd/effects/anime.py` is now the exact model of `MtxAnmData` and `MtxAnmCtrl`. It covers `CalcLoopFrame`, `CalcFrameIndex`, `Draw` (`draw_ops` emits every `MtxGraphics3D` call, floats as f32 bit patterns), `GetAnimeRect` (x, y, w, h), `GetUVDataSize`, `DrawUVData` / `DrawUVDataEx`, and the controller's `SetAnimeData`, `SetAnimeID`, `Exec` and `Draw`. `AnimeData.loop_frame` and `.draw` (the effect player's view) share the same path; `color4b::Mul` rounds down.
- `tools/anm_oracle.py` runs those routines under Unicorn with every graphics call logged, including the float registers. Ten families; `export-vectors` writes `tests/fixtures/anm_playback_vectors.json` (`fforacle.anm.playback/1`, 730 vectors). `retail --file` plays every animation of a retail archive over its whole timeline: btlanm_sp, field_anm, sysanm and feanm give 1 047 animations, 11 690 frames, 13 728 draws and 0 differences. Mutation check: 339 mutants, 290 killed; the 49 survivors are equivalent or sit in helpers the vectors do not replay.
- `ffd/battle/player_model.py` decides which `fldchr` sheet, palette and bank-0 record a member is drawn with: `ReadBtlPlayerModel` (battle), `ReadPlayerJobModel` (menus) and `LoadCharaImage` (the file name and its fallback). `tools/player_model_oracle.py` verifies it (280 vectors, `player_model_vectors.json`, `fforacle.battle.player_model/1`; 146 mutants, 5 equivalent survivors).
- `tests/test_anm_playback.py` covers hand-worked loops, keys, draws, rectangles, controller time and model choices, plus both fixtures and the oracle tier. Both oracles are in the Tool Runner.

### Changed

- `formats/animations.md` gains a "Playback" section (loops, keys, parts, the controller, the texture list), and bank 0's model choice is ARM. The "event / timing streams" open item is closed: records hold no event stream.
- `formats/effects.md` §4.1 is HIGH. `engine_notes_0_16.md` §3 notes the ARM status.
- Other docs: the confidence matrix (btlanm_sp playback and party models HIGH), `conformance_vectors.md`, `arm_oracle.md`, `toolkit_status.md`, the discoveries log.

## [0.24.0] - 2026-10-19

**The engine's ICP / INP texture loading decoded and ARM-verified; the ICP "unknown fields" are closed.**

### Added

- `ffd/images/texture.py` models how the Android engine turns image files into GL textures, from the Java decode (`MainActivity.loadTexture`: `BitmapFactory` → w, h, ARGB ints) on. Covered:
  - `LoadICPDataBuffer`: the first pixel names which pixel byte carries each packed byte; 3 packed bytes per pixel.
  - The ICP upload as `GL_PALETTE8_RGBA8_OES` at the header's physical size from stream + 4 (palette, then indices).
  - `LoadImageBuffer`: INP rows at a power-of-two stride, sized by `calcUpper2Pow`.
  - `LoadTextureFromICPBuffer`: the magic test (INP's byte 2 is not checked), the texture fields, the flag bit.
  - `Release`, `CreateTexture`, `SetImage2D` (clamped to the drawn size, at the physical stride), `ReCreate` (a lost context re-uploads with clamp wrapping) and `CalcImageDrawUV` (pixel rectangles over the physical size).
  - `java_load_texture` is the Java step for PNG bytes.
- `tools/texture_oracle.py`: those routines under Unicorn, with the GL, allocator and JNI calls stubbed (a fake `JNIEnv` table). Nine families; `export-vectors` writes `tests/fixtures/texture_vectors.json` (`fforacle.texture/1`, 540 synthetic vectors). Mutation check: 328 mutants, 270 killed; the 58 survivors are equivalent. In the Tool Runner as *Texture oracle*.
- `tests/test_texture.py`: hand-worked rules, the toolkit's ICP encoder read back through the engine model, the vectors, and the oracle tier.
- Every retail ICP and INP loads through the model. 1 796 ICPs are pixel-identical to `decode_icp`; the other 2 are solid magenta, which `decode_icp` replaces with a transparent placeholder. Every INP's rows equal its PNG.

### Changed

- `formats/sprites.md` "ICP container" gains the load path, the flag semantics, the quirks and a retail census. Every retail file has byte 3 = 0 or 1, alpha 255 in the embedded PNG, the (2, 1, 0) marker, pad byte 3, and a stream long enough for its header. The "variant-prefix tail" was byte 3; nothing is left to pin.
- Other docs: the confidence matrix (ICP row HIGH), unresolved question #13, `arm_oracle.md` (JNI and float-argument gotchas), `conformance_vectors.md`, `toolkit_status.md`, the discoveries log, `docs/README.md` and the Python README notes (map sheets, ICP).

### Fixed

- The ICP byte-3 comments (`ffd/containers/obb.py`, `ffd/android_export/icp.py`) said it picks the upload filter. Uploads are always `GL_LINEAR`; the field draws a flagged texture `GL_NEAREST` in view mode 1 (contradictions #65). `decode_icp` and the encoder docstrings name the logical size.

## [0.23.0] - 2026-10-19

**Map chips decoded and ARM-verified; the damage-floor reading behind FFSmith's `chipfloor.bin` corrected.**

### Added

- `ffd/field/chips.py`: the map chips as the field engine sees them. Covered:
  - the two sheet slots (`LoadChipImage`: the file name, the `_0` fallback, an unused slot, the recycle rule, the GL_NEAREST filter);
  - the chip id (high byte = slot, low byte = chip);
  - the eleven-word chip record of `capk.dat` (`LoadChipAttribute`: pass bits, flags, animation, terrain battle background and variant, minimap class, palette animation, the trailer info);
  - the cell flags (the attribute plane through `s_AttributeEffectToFlags`, else the chip's flags, 1 outside) and the readers of each flag bit;
  - chip animation (loop / ping-pong from the field frame counter and `field_constant` 0x91 + speed), the clear chip, `GetUpdateChipIDOfPosition`, and `GetUpdateChipID` with its pixel offsets and wrapping;
  - the minimap image (`CreateMiniMapImage`);
  - every chip lookup (`GetChipIDOfPosition`, `GetChipAttributeInfo*`, `GetFloorAttributeOfPosition` / `OfChara`, `GetFieldAttributeOfPosition`, `GetLayerOfPosition`, …).
- `ffd/field/chip_vectors.py` and `tools/chip_oracle.py`: the original routines under Unicorn on a synthetic FieldClass. 28 routines in four families (`loadattr`, `loadimg`, `lookup`, `minimap`), plus `edges` (every position routine with exactly one coordinate just outside). `export-vectors` writes `tests/fixtures/field_chips_vectors.json` (`fforacle.field.chips/1`, 1 220 synthetic vectors). `retail --capk` runs every retail chip record through the original loader (80 sections, 20 480 records, 0 differences). Mutation check: 346 mutants, 303 killed; the 43 survivors are equivalent. In the Tool Runner as *Map chip oracle*.
- `tools/mutation_check.py run --replay MODULE`: mutation-checks any model whose package has `replay(vec) -> (ok, got)`, and reads exported fixtures (`{"vectors": […]}`) directly.
- `tests/test_field_chips.py`: hand-worked rules from the spec, the vectors, the oracle tier.
- `docs/formats/maps.md` "Chips" (the spec, with retail censuses of cells, sheets, records and planes).

### Changed

- Android sheet selection is HIGH: a cell's high byte picks one of the header's two slots. Every slot-1 cell is on a map that loads a slot-1 sheet, and every sheet load finds its variant file. The old 27 % "tail" is closed; the only overrides not derived from the engine are the 15 tile-less `m10000` records.
- The map-header bytes are named: +0xadc / +0xae4 are the battle background variants; +0xdc30 enables Teleport; +0xdc31 turns on terrain battle backgrounds and the save-menu rule; +0xdc32 clamps the camera. Common event 262 chooses the background from the map, the water pair under a 0x400 floor, or the layer-0 chip's terrain.
- `field_constant.md`: 0x91 + speed (frames per animation step) and the minimap palette / class bytes are HIGH.
- Docs: `tilesets.md`, the confidence matrix (three map rows), unresolved questions #4 / #5 / #11 / #12 / #16 / #18, the discoveries log, `arm_oracle.md`, `conformance_vectors.md`, `toolkit_status.md`, `docs/README.md`.

### Fixed

- `ffd/maps/capk.py`: `parse_capk_floor` documented `(A >> 18) & 0x3f` as a floor attribute with bit 0x10 = damage floor. It is the terrain battle background. Damage floors come from the cell flags; no retail chip sets 0x10, and the game's 64 damage cells are attribute-plane value 7 on two maps. The function's output is unchanged because FFSmith's `chipfloor.bin` contract reads it; the correction is recorded for the FFSmith pass (contradictions #64).


## [0.22.2] - 2026-10-19

**An intake brief for FFSeraph; the menus survey gains the Help screen, the main menu, Status and the battle HUD.**

### Added

- `docs/development/intake_ffseraph_battle_menu.md`: the battle-menu intake for FFSeraph, ready for when it is scoped — evidence commit `b17a6a6` (0.22.1) with the SHA-256 of every file to freeze and of the unchanged battle-core authority, the answer to FFSeraph's open Memorandom question (`EndBattleMenu` keeps member +0x494 at −1), the 918 vectors sorted into four replay classes (state only 276, list adapter 300, touch frames 304, drawing 38), the synthetic address map, a routine-by-routine map onto FFSeraph's current port, and a suggested order.

### Changed

- `menus_ui_survey.md`: new rows #14 the Help screen (where event op 0x76 leads; FFSeraph's live route stops there), #15 the field main menu, #16 the Status screen, #17 the battle HUD; the recommended order puts #14 and #17 first. `roadmap.md` follows (plus the battle *Equip* command and the audio runtime as the next non-menu gaps); `contract_battle_menu.md` and `docs/README.md` point at the brief.

### Fixed

- `battle_menu.md` and `contract_battle_menu.md` sent the battle equipment change to `equipment.md` §8; it is §9, and decompile-level only (no ARM vectors yet) — now said so.

## [0.22.1] - 2026-10-19

**The Memorandom cursor-memory question answered with dedicated vectors.**

### Added

- `tools/btlmenu_oracle.py`: scenario `endmenu:memo` — `EndBattleMenu(1)` with the cursor memory on (GameClass+0x1a158 = 1) over a stale member record, the act bit30 (Memorandom) set in most cases. The original writes only the reset: member +0x494 = −1, +0x498…+0x49f = 0, +0x4a0 / +0x4ac / +0x4b4 = −1 (8 bytes each); +0x4a8 and +0x4bc keep their bytes; `SetCommand` is still called. 12 vectors appended to `tests/fixtures/battle_menu_vectors.json` (918; the earlier 906 are byte-identical). The 0.13.0 `record_last_command` order (command written before the bit30 test) fails 12 `endmenu` vectors.

## [0.22.0] - 2026-10-19

**The battle command menu and target selection decoded and ARM-verified.**

### Added

- `ffd/battle/menu.py`: the battle menu between "a member's ATB is full" and `SetCommand`, on a synthetic address space shared with the oracle — the target cursor (`StartSelectTarget`: the class → opening mode table and the remembered target; `InitTargetCursor`: the entries, the one-or-all and side buttons; `SelectTargetExec`: one frame of the touch cursor — the stale-list rebuild, Back, the widget events, swipes and the flick gate, list-area lifts, "All" rows covering a tapped sprite, row taps, side switches by sprite; `SetSelectTarget`, `ChangeTargetOne_or_All`; `SelectTargetDraw` / `DrawTargetCursor`, which also writes the cursor actor), the keypad-era routines nothing calls any more (`MovePlayerTargetCursor`, `MoveEnemyTargetCursor`, `GetCursorMove`, `IsTargetModeEnable`, `IsSeleTargetEnable`, the queue helpers, `ResetMenuSelectParam` with its inverted null test, `UpdateMenuCommandScript`), the menu (`StartBattleMenu`, `EndBattleMenu` with the cursor memory record, `BattleMenuExec`: the state machine, Auto-battle hand-off, passing the menu on with key 0x82, the target record — twice with command bit5, a second pick with bit4), the queue (`AddMenuQueue`, `IsMenuQueueSetting`, `ResetMenuQueue`, `GetMenuQueue`, `GetTopMenuQueue`, `IsActActionEnable`, `CheckBattleMenuStop`), the command list (`SetBtlPlayerCommand`, `BattleMenuMain`: row taps and lifts, the member button, swipes, taps on a waiting member's sprite) and the spell / item lists (`StartBattleMenuSkill`: the empty-row compaction and the ((n mod c) + n / c)·c count, the Equip header row, the remembered pick or hand; `CheckBattleMenuSkill`: which spells / items / equipment are enabled, the rows and icons; `BattleMenuSkill`, `BattleMenuItem`, `SelectItem`). The Mobile (FFL) differences are kept in the spec.
- `ffd/battle/menu_vectors.py` and `tools/btlmenu_oracle.py`: those routines under Unicorn — 32 families byte-exact (the BattleClass image with its 13 actors, the GameClass image, the list controls and their items, the widgets, the touch info, the objects created, the return value, every widget / sound / battle call with its arguments); `diff --cases edges` runs 47 forced corner scenarios; `export-vectors` → `tests/fixtures/battle_menu_vectors.json` (`fforacle.battle.menu/1`, 906 synthetic vectors; 129 semantic mutants of the model, all caught but one equivalent); `export-engine` projects them onto named fields (`fforacle.battle.menu.engine/1`). In the Tool Runner as *Battle menu oracle*.
- `tools/arm_harness.py`: stubs can answer with floats (`FRet` → s0 / s1, for the touch panel's `vector2` results), record up to eight argument registers (`arg_count`) and read the stack pointer and s0–s3 inside a stub.
- `docs/formats/battle_menu.md` (spec, incl. the retail target-class census, the Mobile differences and the quirks) and `docs/development/contract_battle_menu.md` (the FFSmith / FFSeraph hand-off, with notes on FFSeraph's partial port).
- `tests/test_battle_menu.py`: hand-worked rules, the vectors, the engine projection, the oracle tier.

### Changed

- `ffd.battle.auto.record_last_command` follows the ARM-verified `EndBattleMenu`: a Memorandom pick leaves the remembered command at −1 (it used to keep the command).
- `tests/test_tools_view.py` lists the battle menu oracle (16 ARM oracles).
- Docs: `menus_ui_survey.md` (item 3 done), `battle_resolution.md` (§10 points at the menu spec), `arm_oracle.md`, `conformance_vectors.md`, the confidence matrix, the discoveries log, the roadmap, `toolkit_status.md`.

### Fixed

- `tools/arm_harness.py` defines `ARG_REGS` without Unicorn too, so the oracles that import it (`effect_oracle.py`, `field_oracle.py`) load for model-only replays — `tests/test_effects.py` no longer errors on a machine without Unicorn.

## [0.21.0] - 2026-10-13

**The Ability, Job and Formation screens decoded and ARM-verified.**

### Added

- `ffd/menus/ability.py`: the ability cells (`SetMemberSlotAbility`, `AddMemberSlotAbility` — which tests only the first cell of a run —, `ReleaseMemberSlotAbility`, `IsSetMemberSlotAbility`, `IsSetMemberSlotAbilityToUpper`), the innate list (`InitMemberAbilitySlot`), the ability list and its three sort orders (`CreateMemberSelectAbilityList`, `SortMemberSelectAbilityList` with the exact `QuickSort`), the set-check bits, `SetJobStatus` and `ChangeJob` on the GameClass image (level from EXP, the cell count, the stats with the job-level bonus, the learn pass), `IsJobAllMaster` / `IsLearnJob`, the Ability screen (`AbilityFunc`: the rows, the list, the sort wait, member switching with Optimal when an equip ability changed, Remove all after a job change), the job list and the Job screen (`CreateJobList`, `JobFunc`: the before / after preview, the cap raise and its dialog, the all-master grant, the four-column cursor), the Formation screen (`FormationFunc`, `FieldClass::SwapPartyMember` / `SetPartyMember`) and the three openers (`InitMenuMode` 1 / 2 / 7, the job change happening as the Ability screen opens). The Mobile (FFL) differences are kept in the spec.
- `tools/ability_oracle.py`: those routines under Unicorn — 23 families byte-exact (every GameClass byte, the return value, sound effects, dialogs, model reloads, widget and field calls, the Formation touch list); `diff --cases edges` runs the forced corner scenarios; `export-vectors` → `tests/fixtures/menu_ability_vectors.json` (`fforacle.menus.ability/1`, 546 synthetic vectors, random plus the corner scenarios found by mutating the model); `export-engine` projects them onto engine-level fields with the `SetMemberEquipStatus` results to apply. In the Tool Runner as *Ability and job oracle*.
- `docs/formats/ability_job.md` (spec, incl. the Mobile differences and the quirks) and `docs/development/contract_ability_job.md` (the FFSmith / FFSeraph hand-off).
- The FFSmith bake writes `data/ability.bin` (**FABJ** v1: the boot §8 level table as the game copies it, every job record's in-memory fields with its English name, every ability record's fields with its English name); spec in `docs/architecture/asset_pipeline.md`.
- `tests/test_menus_ability.py`: hand-worked rules, the vectors, the engine projection, the FABJ layout on retail data, the oracle tier.

### Changed

- `tests/test_tools_view.py` lists the ability oracle (15 ARM oracles).
- Docs: `menus_ui_survey.md` (item 4 done), `job_progression.md` §9 (the job menu, the job change, the cap raise and the all-master grant are ARM now), `arm_oracle.md`, `conformance_vectors.md`, `asset_pipeline.md`, the confidence matrix, the discoveries log, the roadmap, `toolkit_status.md`.

## [0.20.0] - 2026-10-13

**Using items and magic from the field menu decoded and ARM-verified.**

### Added

- `ffd/menus/use.py`: the field Item and Magic screens on the original's rules — HP / MP by party position and the stat-up bonuses (`AddHitPoint` & co.), `IsItemSelect`, the list colour (`DrawMenuItem`), `IsItemDelete`, `UseItem` (event, event-only, target window, Memory screen, equipment), `ItemEffect`, `UseMagic` (restore formulas 0–8, the all-target split, variance, status set / cure, revive, full restore, the MP cost), `IsPotencialMagic`, the bag sort (`SortItem` with `g_NormalItemSortOrderTable`), the field command list (`CreateMemberMenuCommand` with the exact `QuickSort`), the spell list (`MakeList_Mgc` + `MakeListToCommand`, incl. its writes past the count), the Memory screen (`CreateMemoryList`, `SetMemory`, `UpdateMemoryParam`), `SelectMember`, `ItemFunc` (states 0–6, 10, 12, 13) and `MagicFunc` (states 0–3); `SetMemberEquipStatus`'s castable-spell pass (newly recorded). The Mobile (FFL) differences are kept in the spec.
- `tools/use_oracle.py`: those routines under Unicorn — 17 families byte-exact (every GameClass byte, the return value, the RNG draws, sound effects, dialogs, item-event hand-offs, widget calls); `export-vectors` → `tests/fixtures/menu_use_vectors.json` (`fforacle.menus.use/1`, 326 synthetic vectors: random inputs plus forced corner scenarios found by mutating the model); `export-engine` projects them onto engine-level fields with the `SetMemberEquipStatus` results to apply. In the Tool Runner as *Field use oracle*.
- `docs/formats/field_use.md` (spec, incl. the retail census, the Mobile differences and the quirks) and `docs/development/contract_field_use.md` (the FFSmith / FFSeraph hand-off).
- The FFSmith bake writes `data/use.bin` (**FUSE** v1: item use fields, the magic table with English names, the commands with names, ability cost / category / priority / command / level mask / flags, the spell links, each character's starting abilities, spells and ability cells); spec in `docs/architecture/asset_pipeline.md`.
- `ffd.characters.parser.parse_chara_start_learned`: chara_set section 2, the abilities and spells each character knows at a new game.
- `tests/test_menus_use.py`: hand-worked rules, the vectors, the FUSE layout on retail data, the oracle tier.

### Changed

- `tests/test_tools_view.py` lists the equipment and field-use oracles and counts the ARM oracles from that list (14).
- Docs: `menus_ui_survey.md` (items 2 and 9 done), `arm_oracle.md`, `conformance_vectors.md`, `asset_pipeline.md`, `field_use.md` / `contract_field_use.md` cross-reference the ARM-verified `SetMemberPassiveAbility` (`job_progression.md` §6.3), the confidence matrix (the Memory-screen press rules are ARM now), the discoveries log, the roadmap, `toolkit_status.md`.

## [0.19.0] - 2026-10-13

**The menus and UI surveyed; the equipment rules decoded and ARM-verified.**

### Added

- `docs/development/menus_ui_survey.md`: what is decoded and what is not in the Android menus and UI — 13 areas ranked by engine need, with their original routines, data and the Mobile counterparts.
- `ffd/ui/layout.py`: `layout.dat`, the element table of the field menus, save slots and member panels (big-endian `u16 count` + 14-byte records: kind 1–13, parameter, x, y, u, v, w, h, anchor / alignment flags; records past the count are never drawn — retail 467 of 558). `tests/test_ui_layout.py`.
- `ffd/menus/equip.py`: the equipment rules — `is_equip` (slot by type, locks, two-handed / Two-Handed grip / Dual Wield, job masks), `equip` / `unequip` through the bag, *Remove all*, `make_sort` (the equipment list and its three-pass sort, both `.so` flag tables), *Optimal* (`set_equip_strong`, incl. the Dual Wield refinement), the stat preview (`calc_view_atc`, `calc_after_equip_status`), the Equip screen (`equip_func`: states 0 / 1 / 2 / 10 / 11, keys, touch buttons, member switching, dialogs), the equip-ability helpers, the battle Equip list (`battle_equip_list`, decompile-read) and `event_equip_result` (event op 0x09 on the real rules).
- `tools/menu_oracle.py`: the original equipment routines and `EquipFunc` under Unicorn — 18 families byte-exact (every GameClass byte, the return value, sound effects, dialogs, debug prints, widget calls); `export-vectors` → `tests/fixtures/menu_equip_vectors.json` (`fforacle.menus.equip/1`, 248 synthetic vectors); `export-engine` projects them onto engine-level fields. In the Tool Runner as *Equipment oracle*.
- `docs/formats/equipment.md` (spec, incl. the Mobile differences and the retail census) and `docs/development/contract_equipment.md` (the FFSmith / FFSeraph hand-off).
- The FFSmith bake writes `data/equip.bin` (**FEQP** v1: item type / flags / job mask / sort stats / granted ability, job equip masks / classes / innate abilities, character dominant hand / lock mask, ability cost / equip types / flags); spec in `docs/architecture/asset_pipeline.md`.
- `tests/test_menus_equip.py` (30 cases): hand-worked rules, the vectors, the oracle tier.

### Changed

- `ffd.characters.parser`: chara_set records also give `hand` (MEMBER_STATUS +0x33, the dominant hand) and `equip_lock` (+0x58, the equipment lock mask).
- Docs: `events.md` (op 0x09 points at the rules), `jobs.md` (the two chara_set bytes), `arm_oracle.md`, `conformance_vectors.md`, the confidence matrix, the discoveries log, the roadmap.

## [0.18.0] - 2026-10-12

**Every command-line tool in the workbench.**

### Added

- **Tools > Tool Runner** (`ffd/tools_view/tab.py`): the 12 ARM oracles, the Mobile JVM oracle, `mutation_check`, the analyzers (`boot_data_analyze`, `bsc_disasm`, `job_progression`, `battle_census`, `ffd.shops.parser`, `ffd.animation.sheet_anim`) and the packaging commands (`--bake-ffsmith`, `--pack-obb`, the OBB extractor), grouped, each with a form built from the tool's own `argparse` parser (`introspect.py`: read in a child process, Unicorn / pyelftools stood in when missing), so new options and new `tools/*.py` appear without GUI changes (*Other tools*). Live command preview with Copy, background runs on the workbench's Python with streamed output and Stop, the last values remembered per tool, *Open output folder*.
- Requirement checks per tool (and per subcommand): Unicorn, pyelftools and NumPy with a one-click `python -m pip install …` after confirmation (with advice when the Python is externally managed); `libjniproxy.so`, the proper OBB folder, `main.obb`, the Mobile jar and a JDK set once under *Your files* (`.ffd_toolkit_config.json`, key `tool_runner`; never committed) and passed to runs as `FFD_LIBJNIPROXY`, `FFD_PROPER_OBB`, `FFD_BOOT`, `FFD_BSC`, `FFD_FORM`, `FFD_MSD`, `FFD_JAVA`. Analyzer fields are pre-filled from the proper OBB folder; an oracle's optional data inputs are not (they switch it from synthetic to retail runs).
- **Tools > FFSmith Bake** (proper OBB folder or `main.obb`, limit / only, the bundle's `manifest.json` summarised after the run) and **Tools > OBB Pack / Extract** (extract raw or proper, *Use as the proper OBB folder*; pack a folder, read back and compared file by file).
- **Analysis > Boot Data TOC** (section table from a file, the loaded OBB or a loaded scratchpad, verified labels, hex view, CSV export), **Job Learn Tables** (jobs, learn tables with AP totals, who teaches each ability, the 15 checks, JSON export), **BSC Checks** (corpus checks, per-opcode census with owners) and **Battle Census** (section picker).
- `tests/test_tools_view.py` (22 cases): the catalog covers every CLI tool, every tool describes itself without Unicorn, form values parse back through argparse, path pre-fill rules, requirements and environment, streaming and Stop, pack read-back, the extractor CLI; a retail tier.

### Changed

- `tools/job_progression.py`: the `--json` export is `json_data(jobs, names)`, shared with the Job Learn Tables view.
- `FFDApp.show_view` passes the app to any view with `WANTS_APP = True`.

### Fixed

- `ffd_obb_extractor.py main.obb [--mode raw|proper] [--out DIR]` and `ffd.containers.obb.main` work again: `main` had been cut off mid-line (`argparse.Argum`) since a728b60.

## [0.17.0] - 2026-10-12

**Battle presentation: which pose plays when, from the original code** (`docs/formats/battle_presentation.md`).

### Added

- **`ffd/battle/presentation.py`** — executable models of `SetChrWaitAnim` / `SetChrStatusDisp` / `SetChrStatusNoDisp` (the resting pose 0 / 1 / 3 / 9 / 10 / 13, the `+0x638` override and the lock, facing and the mirrored side, the party's run-away pose, the status overlay priority, the looping status effect's start and release), `MovePos` + `MtxObjCtrl::SetMove` / `Exec` / `UpdateParam` (signed dx, `|dx| / 12` frames, jumps, the walk cycle, the end pose one frame after arrival, the drawn copy one frame behind, fused multiply-adds) and **`SetViewParam`'s writes into the objects an effect's layers are bound to** — how swings, casts and hit reactions pose the actors (position from the layer's anchors and parent chain, colour, rotation, scale, animation id / time / facing / draw, the immediate `UpdateParam`).
- **`tools/presentation_oracle.py`** — families `wait`, `move`, `objlayer` run the original routines on synthetic states and compare every byte (600 / 600; mutation-checked: the unsigned-dx, unfused-step, overlay-order and mask mutants are all caught); `export-vectors`; `trace` runs curated whole actions on the user's archives with the presentation layer native in `BattleMain`'s order (attack one hand / unarmed / two hands, enemy attack, KO, Fire, Cure, Potion, Defend, victory, escape, entry; research only).
- **`tests/fixtures/battle_presentation_vectors.json`** (`fforacle.battle.presentation/1`, 600 synthetic vectors, frames delta-packed) and `tests/test_battle_presentation.py` (hand-built model cases, replay, coverage, a live differential).
- **FFSmith bundle:** `--bake-ffsmith` writes `data/btlefc.bin` (`btlefc_sp.dat` verbatim) and `data/btlact.bin` (**FBAC** v1: item `+0x56 / +0x58 / +0x5a`, magic `+0x10 / +0x46 / +0x4e / +0x56`; `docs/architecture/asset_pipeline.md`); `tests/test_ffsmith_btlefc.py`. FFSmith 0.6.0 plays the actor-bound layers from them.
- **`docs/formats/battle_presentation.md`** — the frame order and `IsBtlWait` bits, the actor object, moves and their callers (step forward, back, entry, victory, escape), the resting pose, the bound-layer writes, which effects each action plays (bank / entry rules), the retail timelines and the per-action step lists (DATA).

### Changed

- `docs/formats/effects.md` §3 points to the bound-object writes; `docs/development/engine_notes_0_16.md` §8 summarises the batch for FFSeraph and FFSmith (FFSeraph's `EnemyWaitAppearance` matches the ARM for every case it covers); `arm_oracle.md`, `conformance_vectors.md`, `toolkit_status.md`, `docs/README.md`.

## [0.16.2] - 2026-10-06

### Changed

- Docs: FFSmith's party-sprite release is **0.5.0** (first committed as 0.4.1, re-versioned as a MINOR change; there is no FFSmith 0.4.1 release). `README.md`, `docs/architecture/asset_pipeline.md`, `docs/development/engine_notes_0_16.md` and the 0.16.1 entry below name it.

## [0.16.1] - 2026-10-06

### Added

- **FFSmith bundle: party battle characters.** `--bake-ffsmith` writes `data/btlchr.bin` (**FBCH** v1, `docs/architecture/asset_pipeline.md`): the `btlanm_sp.dat` bank-0 records (sprite rectangles, loops, keys, parts), the job graphics columns (boot §6 body[1..4] = struct `+0x11 / +0x14 / +0x12 / +0x15`), each member's own sheet / palettes / record / variant (chara_set bytes 186 / 187 / 189 / 190 / 173) and the record of the 19 party-style monsters (models ≥ 512, body[59]). The battle sheets those rules can load are baked with it, each only when its PNG exists (palette-0 fallback otherwise): job sheets, own sheets, Toad / Mini models, party-style monster sheets. FFSmith 0.5.0 draws the party and those monsters from it (`docs/development/engine_notes_0_16.md` §3).
- `tests/test_ffsmith_btlchr.py` — the FBCH layout through stand-in parsers, the sheet list, missing inputs; a retail tier over the proper OBB folder.

### Fixed

- Animation tab, *Seed from field_anm*: the seeded frame is no longer transposed (`parse_field_anm` keeps its frame x / y swapped, contradictions #63; the seed swaps them back). Test in `tests/test_party_spec.py`.

### Changed

- Docs: `ReadBtlPlayerModel`'s gating written out — a knocked-out member drops to the own sheet; `+0xba` = chara_set byte 189 is record 0 for the eight members (record 4 only for Edward's model-2 entry); `LoadJobData` writes only the v = 0 / 1 job columns (`engine_notes_0_16.md` §3, `formats/animations.md`, unresolved M11 narrowed, `development/ports.md`).

## [0.16.0] - 2026-10-06

**Release: Mobile battle graphics in the Android game, FFSeraph and FFSmith.**

The battle-graphics batch selected on 2026-10-05, released as one milestone. Every piece carries the Mobile look and keeps Android's timing, layout and code (`docs/development/ports.md`):

- **0.15.0** — the Mobile battle-effect engine, jar-exact (6 176 runs, 128 488 frames); Android effect archives read and written byte for byte; Effect Ports (1 501 / 1 531 effects match Mobile through FFOracle's Android effect model).
- **0.15.1** — weapon art as one port: every weapon picture, the nine swing animations, the swing effects (54 swing / item runs, 0 differing pixels).
- **0.15.2** — the battle UI: digits, hand and act cursor, status icons and overlays, window and gauge frames (overlays 11 × 24 frames, 0 differing pixels).
- **0.15.3** — the party's job sheets posed like Mobile, with their menu sheets; `parse_btl_anm` frame order fixed.

### Added

- **`docs/development/engine_notes_0_16.md`** — what this batch found that matters to FFSeraph and FFSmith, labelled as FFOracle results are (CONTRACT CORRECTION / FIDELITY / PRESERVATION), with the confidence of each item.

### Changed

- Contradictions #63 cites FFSeraph's ARM64-verified sprite reader (`+2` = source X) as a second witness.
- `docs/architecture/toolkit_status.md`: the battle-graphics section; 447 unittest cases.

### Open

- Nothing in this batch has run in the Android game yet (M10). Freelancer battle poses stay as annotated (M11).

## [0.15.3] - 2026-10-06

**The party's job sheets in battle, posed like Mobile.**

The job-sheet battle spec is now derived from the two platforms' party animations instead of drawn by hand, and a new Ports view ports every job sheet of every party member, with the menu sheets (`docs/development/ports.md` "Party battle sprites", `docs/formats/animations.md`).

### Added

- **`ffd/sprites/battle_spec.py`** — party battle sheets:
  - `mobile_record` / `android_record`: `btlanm.dat` / `btlanm_sp.dat` bank-0 records;
  - `derive`: for every Android sprite rectangle, the Mobile region the same animation slot shows, its placement and turn, from coordinate maps of both parts (Mobile at 2×, Android with the part's orientation). Shared and nested rectangles are handled; where Android changed a pose, the region most slots need wins and the rest become `alternatives`;
  - `spec_from` / `default_specs`: `mobile_to_android` specs from a derivation; `convert_sheet`, `compare`, `pose_strip` (Mobile / converted / Android rows, differing keys outlined);
  - `job_ports`, `palette_members`: every Android job file `fldchr{job}_{member}` with the Mobile sheet of the same member (boot §6 b1 / b3 and chara_set bytes 173 / 190: Sarah, Alba and Diana take the job's second Mobile sheet).
- **`character_battle_menu.json`** — the job sheets' `_1` menu sheets (Android record 9, 256 × 64), written alongside the battle sheet by the character port (spec `companions`, item option `menu_sheet`, on by default).
- **Party Ports view** (Workbench → Ports): job → member list with the Mobile source and set marks, Add selected / Add every job / Remove, every animation key Mobile | converted | Android, the converted and original battle / menu sheets, the derivation and *Write specs*.
- **`tools/ports.py`**: `template --kind character --jobs` (every job sheet), `party` (derivation, `--check` every job sheet, `--strips DIR`, `--freelancer`, `--write-specs`).
- `mobile_to_android` spec entries accept `mobile_rect` and `transform`.
- **`tests/test_party_spec.py`**: coordinate maps against the Android renderer (all eight orientations), `fit_source`, a synthetic derivation (ties, turned poses, shared / nested rectangles), spec through the converter, `parse_btl_anm` frame order; retail: committed specs reproduce, job pairing, every job sheet's poses.

### Changed

- **`character_battle.json` regenerated** from Mobile record 1 → Android record 1 (`btl_sub` 1, 7 × 2 Mobile cells). The old file mapped the job sheets against record 0 and left 14 frames TODO; The reviewed pose names are kept in the comments.
- Ports: a character item can write companion files (`Converted.extra`); `family_of` / `raw_name` understand three-number stems (`fldchr30_0_1`).

### Fixed

- **`parse_btl_anm` frame rectangles were transposed**: the record is `tex, u (x), v (y), w, h` (`MtxAnmData::Draw`), not y, x. Battle specs keyed by frame index painted the wrong cells. `parse_field_anm` keeps its order — the field specs and `sprite_grid` were annotated against it by position (contradictions #63).

### Verified

- Every Mobile job sheet of all six dumped chapters (110 sheets × 22 keys), converted and drawn by FFOracle's Android animation model, poses exactly like the jar's drawing at 2× except the KO pose (one rectangle also serves the walk; the KO sits 2 px right and 4 px up) and, on the sheets whose two cells differ, the first walk frame.

## [0.15.2] - 2026-10-06

**The Mobile battle UI, painted into Android's UI sheets.**

One port item brings the Mobile damage / heal numbers, the hand and act cursor, the status icons and overlays, and the window and gauge frames into `sysimg0_0` / `sysimg1_0` / `sysanm.dat`. Android's layout and code stay (`docs/development/ports.md` "Battle UI", `docs/formats/mobile_graphics.md` §7).

### Added

- **`ffd/ports/battle_ui.py`** — the battle UI port:
  - `jar_bitmap`: the jar's paletted BMPs with index 0 transparent;
  - `SysAnm`: `sysanm.dat` read / write (every record round-trips byte for byte);
  - `pieces()`: the map from Android rectangles to Mobile art — 40 digits, the hand (2×, its sprite grown to 32 × 32), the act cursor (1×), 25 status / ailment icons (2×), the gauge frame (1×), the window corners (2×);
  - `edge_strips`: the window edges as `method_989` draws them, on sprites of their own;
  - `status_record`: `sysanm.dat` record 3 rebuilt from Mobile `btlanm.dat` bank 6 entry 0 (sprites packed, offsets and durations 2×, loops kept);
  - previews: `sheet_preview`, `status_frames`, `android_window` (`DrawWindow`'s body + `DrawWindowFrame`), `mobile_window` (`method_989`).
- **Port kind `battle_ui`** (one per set; option `groups`); Port Builder lists it, Port Output writes it, `tools/ports.py list / template / preview` know it (`--jar`).
- **The Mobile jar as a source** of the two UI bitmaps (`MobileSources.jar`, `ffd.ports.sources.jar_files`): the jar the workbench opened, else `$FFL_MOBILE_JAR` or `Mobile/Final_Fantasy_Legends.jar`.
- **UI Ports view** (Workbench → Ports): source, groups, both sheets original | ported, the status overlays frame by frame (Mobile above converted), windows compared.
- **`tests/test_battle_ui.py`**: transparency, `sysanm.dat` round trip, the piece table, the edge strips, a synthetic overlay record against the jar's drawing; retail: record edits, digits, all eleven overlays.

### Verified

- The eleven rebuilt status overlays drawn by FFOracle's Android animation model equal the jar's drawing at 2×: 11 × 24 frames, 0 differing pixels.
- The ported sheets decode back from their containers to the painted pixels (INP `sysimg0_0`, ICP `sysimg1_0`).

### Not ported

- Window body and gauge fill colours (drawn by code), the MISS / STUN popups (one picture per language; Mobile has only Japanese).

## [0.15.1] - 2026-10-06

**Mobile weapon art, ported as a whole.**

One new port item replaces every weapon at once: the pictures, the swing animations and the effects that swing them, with the Mobile look and Android's timing (`docs/development/ports.md` "Weapon art").

### Added

- **`ffd/ports/weapons.py`** — the weapon port:
  - `weapon_textures`: every `efcimg0_{e}_{v}` of the base from Mobile `bip.dat` group 0 at 2× (ICP, nearest neighbour). The eleven pictures Android drew for fourteen items (Excalibur, Ragnarok, …) take the picture the same item shows on Mobile, read from both item tables; a nearest-colour palette is the fallback;
  - `weapon_record`: the nine `btlanm_sp` bank-2 swing animations from Mobile, one static pose per Android animation first (`compat_poses`), then the Mobile animations once per layer flip, baked;
  - `port_weapons` / `port_swings`: the archives and textures, then every Android effect with a weapon layer converted from its Mobile counterpart (36 in retail);
  - previews: `texture_sheet`, `swing_preview`, `sample_items`.
- **Port kind `weapons`** (at most one per set; option `swings`). Port Builder lists it, Port Output writes it with the effects, `tools/ports.py list / template / preview` know it.
- **Weapon Ports view** (Workbench → Ports): source and options; every ported picture under its Android original; any swing effect frame by frame (Mobile / converted / Android) with a chosen held item.
- **`tests/test_weapon_port.py`**: swing-record layout and flip blocks, weapon-layer conversion (synthetic); pictures and 6 swing / item pairs against the Mobile model (retail).

### Changed

- **`convert_effect(weapons=…)`** converts Mobile weapon layers into Android weapon layers (kind 3, source 2) over the ported swing animations and drops the Android ones. With the weapon port in the set, effect items do this too, and their previews in Effect Ports show it.
- **`trace_effect(weapon=item)`**: the acting character holds an item (swing layers show its picture).
- **FFOracle's Android effect model** (`ffd.services.effects.EffectSession`) draws weapon layers when given `weapon = (picture, palette)`: `btlanm_sp` bank 2 over `efcimg0_{picture}_{palette}`, like `ReadWeaponImage`. `texture()` takes a variant.
- **Effect comparisons** move the base and target objects with the traced Mobile actors, so layers that follow a moving actor are compared at the same spot (unchanged results for the effect set: 364 of 372 Gladiator Hall effects within 3 %).

### Verified

- The 35 convertible swing effects of Gladiator Hall, held with an ordinary item and, where one exists, an Android-only one (54 runs): the Android effect model with the item's Android picture equals the Mobile model holding the same item, **0 differing pixels in every frame**.
- Android `EffectPlay` case 2 / `ReadWeaponImage` / `IsWeaponAnimeSetOK` read (decompile, MEDIUM): `efcimg0_*` and `btlanm_sp` bank 2 have no other reader (`docs/formats/mobile_effects.md` §6).

## [0.15.0] - 2026-10-06

**Mobile battle effects, run exactly and ported.**

- **Decoded and jar-exact.** The Mobile battle-effect engine is transcribed from the jar and equals it frame by frame on every effect of every chapter (`docs/formats/mobile_effects.md`).
- **Writable Android archives.** FFOracle can now write the Android effect archives.
- **Ported with Android's timing.** A new **Effect Ports** view converts Mobile effects into Android effect data: the Mobile look, with Android still deciding when an effect plays, on whom, and its sound and hit timing (`docs/development/ports.md` "Battle effects").

### Added

- **`ffd/mobile/effects.py`** — the effect engine of the jar:
  - `class_12` effect records: parse, key tracks with loops, events, palette variants;
  - `class_4` objects: linear / curved moves, wobble, orbit;
  - `class_18` pictures: image / animation / fill, tweens, the animation clock, drawing;
  - `class_16`'s pools, frame loop, image slots, background flash and priority draw list;
  - party / monster actors set up as the battle does, the weapon-picture lookup (boot_data §13);
  - a numpy renderer with the stub's integer blending.
- **`tools/mobile_oracle.py effects`.** Every record of the five bootable chapters, plus random caller sweeps (palette, mirroring, margins, weapon, priority, side, positions), compared by frame MD5 against the jar. 6 176 runs, 128 488 frames, 0 mismatches; the jar's own crashes are reproduced.
- **JVM oracle operations** `pixels` (RGB or MD5), `batch` (many requests per round trip), `renew` (fresh pooled objects) and `clear` (null array ranges); client methods `MobileJVM.pixels`, `batch`, `op_call`, `renew`.
- **`ffd/effects/archive.py`** — `btlefc_sp.dat` / `btlanm_sp.dat` read and write:
  - `Archive`: copy-on-write banks, append and replace; unedited archives write back byte for byte;
  - `EfcRecord` / `AnmRecord`: editable records; every retail record rebuilds byte-identically.
- **`ffd/ports/effects.py`** — Mobile effect → Android record:
  - traced per Mobile frame and laid out as content / anchor / offset / colour keys (two Android ticks per Mobile frame);
  - Mobile animations become new `btlanm_sp` records with the jar's layer flips baked in, shared between effects;
  - Mobile pictures become new `efcimg2_1000+` textures (2× nearest neighbour);
  - the Android record's event, character and weapon layers and its variant colours are kept;
  - `effect_pairs` pairs Android ids with Mobile records + palettes through the spells both games share;
  - previews and `compare` (the Android effect model against the Mobile model at 2×): 1 501 of the 1 531 effects of the five chapters match; the rest are weapon / after-image layers and one frame the jar cannot draw;
  - effects the handset itself cannot play in a chapter (five Chapter 4 bank-1 records) are reported as unavailable.
- **Port kind `effect`** in port sets, the build plan (`Plan.effects`), `tools/ports.py list / template / preview --kind effect` (frame contact sheets).
- **Workbench → Ports → Effect Ports** (`ffd/ports/effect_tab.py`):
  - an effect browser with the Android counterpart of each effect;
  - three-row playback (Mobile / converted / Android original) at 15 fps with a scrubber;
  - options, and adding one effect, a bank, or every shared id.
- `tests/test_battle_effects.py`:
  - synthetic: engine, archives, conversion; every sprite attribute under every layer flip against the Android renderer;
  - retail: archive round trips, conversions matching, the spell pairing;
  - JVM: the `effects` family.
- Docs: `docs/formats/mobile_effects.md`; `development/ports.md` "Battle effects"; `formats/effects.md` §5 (writing archives, the Mobile originals); `development/jvm_oracle.md` (new operations, family, gotchas).

### Changed

- `ffd/mobile/effects.PackImages` and the converter load an *empty* Mobile pack entry the way the handset does: the next entry's picture (`class_2.method_45`); `docs/formats/mobile_graphics.md` §1.
- `mobile_graphics.md` §2: `btlefc.dat` holds effect records, not animations (contradictions #62; unresolved M7 closed, M10 opened for in-game checks of converted effects).
- The Port Builder lists effect items in the port set and sends them to Effect Ports for editing.

## [0.14.0] - 2026-10-05

**The original Mobile game, run, preserved — and ported.** FFOracle now runs the user's own *Final Fantasy
Legends* i-appli jar under a JVM oracle and models the Mobile game from it, bit-exact. The
Android build remains the authority for FFSeraph and FFSmith; the Mobile models preserve the
original and every Mobile ↔ Android difference is recorded as a platform delta
(`docs/formats/mobile_runtime.md`). Mobile pictures, animations and battle backgrounds are
decoded jar-exact, and a new **Ports** pipeline brings chosen Mobile assets into a repacked
Android `main.obb`, an FFSeraph data folder or an FFSmith bundle (`docs/development/ports.md`).
(The work was first labelled 0.13.1; it ships as 0.14.0.)

### Added

- **Ports** (`ffd/ports/`, `tools/ports.py`, `docs/development/ports.md`):
  - port sets (`fforacle-ports` JSON v1) of Mobile monsters, battle backgrounds, any picture,
    characters (mapping specs) and tilesets (saved builds);
  - per item, replace an Android id or add a new one; added monsters rewire chosen boot_data §9
    records;
  - placement options (whole-number scale, canvas, alignment, offset, fill) and container options
    (ICP / INP / PNG, GL filter, logical size);
  - writers for a repacked `main.obb` (verified by read-back), an FFSeraph folder (raw container
    + PNG per image) and an FFSmith bundle (bake over an overlay);
  - Mobile sources include the "Android leftovers": the OBB's unused Mobile packs, with all 20
    battle backgrounds.
- **Workbench section "Ports"**: *Port Builder* (asset browser, options, Mobile | converted |
  Android previews, the port set) and *Port Output* (check / build with a log).
- **`ffd/mobile/images.py`** — every Mobile picture pack as the jar loads it, including the
  Chapter1 / Online GIF palette variants and the `bip` groups; the battle-background composition
  (`bganm` over `bg`, 240 × 184).
- **`ffd/mobile/anim.py`** — the Mobile animation format (`class_18`): parse, frame clock, render,
  the eight transforms.
- `tools/mobile_oracle.py` families **`images`** (4 756 pictures) and **`bganm`** (83 battle
  backgrounds), both pixel-exact against the jar; oracle operations `hold` and `image`; the stub
  Graphics turns regions for DoJa flip modes 4–7.
- Tests `tests/test_ports.py` (synthetic, retail and JVM tiers); docs
  `docs/formats/mobile_graphics.md`, `docs/development/ports.md`.

- **JVM oracle** (`tools/jvm_oracle/`, `ffd/mobile/jvm.py`, `docs/development/jvm_oracle.md`):
  the jar runs unmodified on stub DoJa classes (software `Graphics`, fonts, images, audio,
  scratchpad, jar resources, no network), with a virtual 15 fps clock, scripted keys, a seedable
  draw-counting RNG, and a JSON-lines protocol to get / set / call / instantiate anything.
- **`tools/mobile_oracle.py`** — families `boot`, `rand`, `tables`, `saves`, `symbols`,
  `progression`, `ap`, `battle`, `maps`, `fieldvm`, `text`, `xplat`, `export-vectors`.
  About 20 000 jar-checked cases, 0 mismatches.
- **`ffd/mobile/`** — the Mobile models:
  - `rng`, `tables` (every boot table), `saves` (slots, resume record, header);
  - `progression` (SetJobStatus, equipment totals, innate ability slots, AddAp);
  - `battle` (8 routines incl. SetMagicDamage and the field songs);
  - `maps` (jar-exact map records, `capk.dat`);
  - `events` (the 94-op Mobile event table);
  - `field_vm` (variables, flags, references, conditions, data / flow ops);
  - `shops`, `text` (`sysmes.dat` + tags), `bsc` (Mobile `bsc.dat`);
  - `symbols` (jar ↔ decompile names), `xplat` (Mobile ↔ Android differential), `fuzz`, `vectors`.
- **Workbench platform switch**: Data Browser, Script Tools and Battle Sandbox show a Mobile
  chapter scratchpad (`ffd/services/mobile.py`); the Battle Sandbox gains a *Mobile ↔ Android* page.
- Tests `tests/test_mobile.py` (synthetic, retail and live tiers) and fixtures
  `tests/fixtures/mobile_{rand,battle,fieldvm}_vectors.json` (synthetic inputs, jar outputs).
- Docs: `docs/formats/mobile_runtime.md`, `docs/development/jvm_oracle.md`; Mobile sections in
  `battle_scripts.md`, `battle_resolution.md`, `job_progression.md`, `shops.md`, `saves.md`,
  `text.md`, `maps.md`, `events.md`.

### Changed

- Workbench: *Sprite Converter* and *Android Export* moved from *Project* to the new *Ports* section.
- `ffd.mobile.jvm.MobileJVM.request` takes the operation positionally (calls can pass `self`)
  and closes the JVM's pipes.
- `ffd/boot/sections.py`: the Mobile section labels come from the jar-verified
  `ffd.mobile.tables.SECTION_LABELS` (§0 chapter table, §7 levels, §8 monsters, §11 help pages,
  §14 location names, §18 field constants).
- `ffd.services.tables.ap_calculator` answers from a Mobile context's own job table.

### Fixed

- **ICP encoder** (`ffd/android_export/icp.py`): the first embedded pixel is now the (2, 1, 0)
  channel marker every retail ICP has; the zero pixel written before made FFSeraph reject the
  file and would have mis-permuted channels in the engine. Header bytes 4–7 are documented as
  the logical size (contradictions #60). Re-encode `.dat` files made with earlier versions.
- `ffd/events/opcodes.py` cited `class_16.method_785` (the battle-script VM) as the Mobile event
  dispatcher; the [Mobile] / [Android] tags on 0x05 / 0x07 / 0x08 were wrong (contradictions #56).
- `ffd/events/mobile.py` / `ffd/maps/mobile.py`: the NPC section is read at its stored offset,
  and a map without tile layers has no tile bytes (map 10000 was misparsed; contradictions #58).

## [0.13.0] - 2026-10-01

**The field runtime, handed off and frozen.** The event system is specified end to end and
verified against the original `libjniproxy.so`: the event scheduler (record stacks, the
synchronous chain and its drop rule, waits, the trigger queue, boot conditions, commons),
references 4 / 6 / 0x11, map load / reload and the battle return, map headers, event selection,
the pause modes, engine-called commons, **whole field frames** (`ModeMain` / `MoveMainProcess`,
the suspend autosave), and every trigger producer except the actor mover (hits, fade / flash /
shake, tweens, the message choice, the message box, sentences). Retail runs on the user's own
maps (~99 000 commands per step, ~152 000 frame by frame, every map header) match with 0
differences. FFOracle knows of no event-system blocker on the New Game → ending path; the
FFSeraph hand-off is `docs/development/contract_ffseraph_event_vm.md`, with 15 new vector files
pinned in `conformance_vectors.md`. From this release FFOracle acts as frozen upstream authority
and blocker service for FFSeraph (`docs/development/roadmap.md`).

### Added

- **The field event scheduler** (`ffd/field/scheduler.py`, `ffd/field/scheduler_ops.py`;
  `events.md` "Event scheduler"): `MoveEvent()` / `MoveEvent(i, sync)` / `MoveEventScript` /
  `MoveWait` / `UpdateWait` / `CheckStartEvent` / `CheckEventAppear` / `CheckRangeEvent` /
  `UpdateEventAppear` / `MoveTimer` — record stacks, the script-frame protocol, calls, waits,
  the trigger queue, boot conditions (2 / 3 = active / passive hit), synchronous vs parallel
  events and the engine-run commons. New **whole-event oracle** `tools/event_oracle.py`
  family `sched` (N field frames, every scheduler routine and `MoveScript` native; 800 cases,
  0 mismatches, 13 mutants caught); 217 vectors `tests/fixtures/field_sched_vectors.json`
  (`fforacle.field.sched/1`).
- **Chara, event and map references** (`ffd/field/event_refs.py`; `events.md`): GetReference
  targets 4 (party member records), 6 (events / the player: scheduler lines, states,
  positions with map wrap, image, pass flags) and 0x11 (map header). Family `evref` (1 300
  cases, 16 mutants); 300 vectors `field_evref_vectors.json`.
- **Map load and reload** (`ffd/field/map_load.py`; `events.md` "Map load and reload"):
  `UpdateMode` → `InitInit`, `ModeInit` for the four init modes, `LoadMap` (what a reload keeps,
  the event-system rebuild). Family `reload` (every FieldClass word compared; 11 of 12
  mutants); 140 vectors `field_reload_vectors.json`. Closes step 9 of the battle hand-over.
- **Retail whole-event validation**: `python tools/event_oracle.py retail` runs the user's map
  + common events natively with per-command effect capture; the story corridor Map 0 → … →
  Map 300, the prologue battle and its return, and 48 sampled maps (~99 000 commands) match
  the model with 0 scheduler differences.
- **Map header and event selection** (`ffd/field/map_header.py`, `ffd/field/select.py`):
  `LoadMapInfo` + `LoadEncountData` (layer records with the **wrap flags** pinned, planes,
  default spot, header copies, encounter areas as clamped inclusive rects; clears the no-start
  byte) and `SelectedEvent` (the cell in front, counter tiles, the first appearing map event,
  the chara turning to the player). Families `mapinfo` (whole FieldClass compared; every one
  of the 1 679 retail map headers matches — `event_oracle.py retail-headers`) and `select`;
  200 + 300 vectors `field_mapinfo_vectors.json`, `field_select_vectors.json`.
- **Pause modes** (`ffd/field/modes.py`; `events.md` "Pause modes"): `SceneMain` through the
  menu (7-frame wait, menu / save-scene dispatch, the 0x31000 end: flag, `menu_pause_end`,
  control member), connect and scene pauses (message / BGM wait ≤ 150 frames), `UpdateMode`'s
  family side effects; the pause-end triggers reach the next main frame's `MoveEvent`. Family
  `scene` (0 mismatches, 8 mutants caught); 200 vectors `field_scene_vectors.json`.
- **Engine-called commons** (`Scheduler.run_common` / `is_save_enabled` /
  `is_disease_damage_enabled` / `call_item_event` / `pass_flags_of_control`; `events.md`
  "Commons the engine calls"): `CallCommonEvent` + an immediate `MoveEvent(i, sync)`, result =
  bank-2 var 0; the ids from `field_constant.dat` (word 0x0c | a slot byte);
  every caller in the binary listed. Family `calls` (0 mismatches, 12 mutants caught); 237
  vectors `field_calls_vectors.json`.
- **Whole field frames** (`ffd/field/frame.py`; `events.md` "One field frame"): `ModeMain` →
  `MoveMainProcess` in full — the step-end trigger from last frame's `MoveChara`, the queue
  clear, the bank-5 countdowns, the map-name close on the step counter, the system-menu
  buttons (the save common run every movable frame), **the suspend autosave once per map
  load** (`saves.md`), `MovePlayer` / `MoveMessageSelect`. Family `frame` (`SceneMain` native
  through every main and pause mode; 0 mismatches, 12 mutants caught, 1 equivalent); 231
  vectors `field_frame_vectors.json`. `Scheduler.mirror_triggers` (the queue's memory keeps
  its entries when emptied); the pause modes now queue through the scheduler.
- **Hit triggers and the trigger census** (`ffd/field/hits.py`; `events.md` "Boot conditions",
  "Where triggers come from"): `MoveCharaActiveHit` / `MoveCharaPassiveHit` (boot 2 / 3
  producers) ARM-verified — family `hits` (0 mismatches, 10 mutants caught), 300 vectors
  `field_hits_vectors.json`; every `AddTrigger` site in the binary tabulated with its
  parameter, when it lands and its status (types 3, 0x11, 0x12, 0x16, 0x17 are never produced).
- **Fade, flash and shake timing** (`ffd/field/screen.py`; `events.md` "Fade, flash and shake"):
  `SetFade` / `MoveFade` / `MoveShake` — the one-frame fade delay, when `fade_end` /
  `fade_out_end` / `fade_in_end` / `flash_end` / `shake_end` land, fades that never end, the
  four shake waves (the random one draws `GameClass::Rand` twice per frame). Family `screen`
  (0 mismatches, 14 mutants caught); 300 vectors `field_screen_vectors.json`.
- **Oblique / map-zoom tweens and the message choice** (`screen.py`; `events.md`):
  `MoveOblique`, `MoveMapZoom` (linear tweens, end triggers 0x18 / 0x21, 0-frame tweens never
  end), `MoveMessageSelect` (the chosen index to FC+0x398 and `select_end`; needs ≥ 2 entries).
  Family `producers` (0 mismatches, 7 mutants caught); 300 vectors `field_producers_vectors.json`.
- **Sentences** (`ffd/field/sentence.py`; `events.md` "Sentences"): `MoveSentence` — 16
  caption slots (fade in, shown for a time or until a key, fade out), strings freed on close,
  one `sentence_end` once every slot is idle. Family `sentence` (0 mismatches, 8 mutants
  caught); 300 vectors `field_sentence_vectors.json`.
- **The message box** (`ffd/field/message.py`; `events.md` "The message box"): `MoveMessage` —
  modes (typing, page turn, waiting, kept, auto-close), when `message_end` lands, the flags
  (2 close / keep, 4 wait for a key, 1, 8), the key / tap gate after field_constant 0x6c frames;
  retail uses only the paged style. Family `message` (0 mismatches, 14 mutants caught); 300
  vectors `field_message_vectors.json`; field_constant 0x6c / 0x6d / 0x6e / 0x70 pinned.
- **Retail whole frames**: `event_oracle.py retail --whole` runs the user's maps frame by frame
  through `ModeMain` → `MoveMainProcess` natively (with the user's `field_constant.dat`, read in
  memory only) against `ffd/field/frame.py`: 60 sampled maps + the story corridor with the
  prologue battle and its return, ~152 000 commands, the retail save common and one autosave per map where the
  player gets control — 0 differences. A retail wait-kind scan (all 34 256 distinct commands
  through `MoveScript`) never requests kind 0x10.
- **FFSeraph contracts**: `docs/development/contract_ffseraph_event_vm.md` (the field-runtime
  hand-off) and `docs/development/contract_ffseraph_saves.md` (the save-format note).
  `tests/test_event_vm.py` (10 cases).

- **Dialog and menu ops through `MoveScript`** (`ffd/field/dialog_ops.py`; `events.md` "Dialog
  and menu ops"): 0x00 SetMessage argument decoding, 0x01 ScriptSentence, 0x02 ShowMapName,
  0x30 / 0x31 message modes, 0x3b / 0x3c yes / no and choice setup, the menus 0x16 / 0x51 /
  0xaa / 0x6c / 0x76, 0x54, 0x77 / 0x78 message waits, 0xa0 / 0xa1 script buttons.
  `tools/field_oracle.py` family `dialog` (hooks record register and stack arguments; 400
  cases + all 2 587 distinct retail ops, 0 mismatches; 9 mutants caught); 250 vectors in
  `tests/fixtures/field_dialog_vectors.json`, `TestFieldDialogOps`.

- **Party-data ops through `MoveScript`** (`ffd/field/party_data_ops.py`; `events.md`
  "Party-data ops"): 0x6f MergePartyData (gil, `MargeItem`, `SortItem` with its full sort key,
  learned tables), 0x7b SetPartyMemory (Recollect counters, clamp 10..255), 0xab, 0x74
  SetEncountEffect. `tools/field_oracle.py` family `pdata` (450 cases + the retail ops,
  0 mismatches; 11 mutants caught); 120 vectors in `tests/fixtures/field_pdata_vectors.json`,
  `TestFieldPartyDataOps`.

### Changed

- Event op 0x32 renamed `WaitTrigger` → `WaitFrames` (a frame countdown) and 0x67
  `WaitForEvent` → `WaitKey` (a key wait storing the pressed keys in a variable).
- `contract_battle_handover.md` steps 4 / 9 / 10: no script survives a battle — the reload
  empties the stacks and the trigger queue (`battle_end` included); scripts see variable 0:2 = 3.
- `saves.md`: play time is milliseconds (the record holds seconds).
- Event ops 0x6f, 0x74, 0x7b, 0xab: formats / descriptions from the machine code; 0xab
  renamed `SetCharaParam` → `SetMemberField58` (it writes member +0x58).
- Event ops 0x00–0x02, 0x16, 0x30, 0x31, 0x3b, 0x3c, 0x51, 0x54, 0x6c, 0x76–0x78, 0xa0, 0xa1,
  0xaa: formats / descriptions from the machine code; 0x02 renamed `SetScrollMode` →
  `ShowMapName` (it sets the map-name id, saved at record 0x2af9).

## [0.12.0] - 2026-09-30

Three things arrive together.

- **Workbench:** the overhaul, phases 1–4 (`docs/development/gui_overhaul.md`): a new shell, the Effect Player, Data Browser, Script Tools and Battle Sandbox, plus a **Save Editor**.
- **Battle:** scripts run inside the action layer, ARM-verified op by op, so retail monster AI plays in the sandbox. The battle start and its end phases are specified as well.
- **Field and saves:** the field side of the hand-over, the field hazards, **the event VM's data machine and most of its ops** (variables / flags / references / conditions, party, side / bag, VM data, progression, flow / wait / audio) and **the original `save.bin` format end to end** (slot record, suspend record, slot summaries; a retail file round-trips byte-identically).

Every new model is verified against the original `libjniproxy.so` under emulation, with portable vectors under `tests/fixtures/`.

### Added

- **Whole-op battle-script executor in the action layer** (`ffd/battle/bsc_exec.py`;
  `battle_resolution.md` §8.11): `BattleScriptExec` with every op against
  the BattleClass state — value / flag / status banks (`BSC_GetValue` / `SetValue` /
  `GetParamValue` / `SetParamValue` / `GetFlag` / `SetFlag` / `GetStatus` / `SetStatus` /
  `SearchCharacter` / `Get|SetOtherValue`), TARGET incl. 0xFE, SELECT / SET_ROLE, messages,
  waits, fades, shake, moves, EFFECT, ENEMY_MODEL, TARGET_SAVE / LOAD, ACTION / ACTION_RANDOM,
  ATTACK, COMMAND / CLEAR_COMMAND, EVENT_PARAM, SHOW / HIDE, EVENT_START, DAMAGE_PHASE /
  APPLY, LOAD_BG, BG_EFFECT, JOIN_PARTY (`derive.set_btl_player_param` — SetBtlPlayerParam on
  a live actor, `Battle.roster` / `member_record` / `member_factory`, `game_mode`,
  `obj_pool`), F0–F3, F7, OPEN_MENU, END_TURN / END_ACTION.
- **`tools/action_oracle.py --kind ai`** + `tools/ai_gen.py`: random scripts over the whole op
  set run as a monster's frame by the original `BattleScadule`; installs / reads back the
  battle vars (BC+0x87cc, 128), flags (BC+0x874c), TARGET_SAVE memory, the saved list, the
  screen-flash / shake / event-param scalars (`vectors.BSC_BCX`), a message table at BC+8 and
  a battle-UI chain at BC+0x6e40. A wild-pointer crash of the original (Unicorn `UcError`) is a
  match only when the model refuses too. ≈ 15 000 cases, 0 mismatches on the final model.
  120 vectors: `tests/fixtures/action_oracle_ai_vectors.json` (`TestAIVectors`; replay needs
  `GameClass::_color_tbl` from the user's `libjniproxy.so`).
- **Fusion** (F-Abilities; `battle_resolution.md` §8.12): `ffd/battle/fusion.py` (the boot §7
  table: 50 retail records), `action.check_invoke_fusion` (the full roll), the fired path
  (LearnMagic, command 5, target mode from magic +0x44, message 0x153) and `ChrActionStart`
  steps 500–502; `tools/action_oracle.py --kind fusion` (≈ 8 400 cases, ≈ 450 fired, 0
  mismatches; `IsMagicLearn` / `IsAbilityLearn` / `IsUseMagic` / `LearnMagic` / `GetFusionData` /
  `IsAbilityUse` now run natively), 60 vectors in `tests/fixtures/action_oracle_fusion_vectors.json`
  (`TestFusion`); the Data Browser's *Fusions* table; the Battle Sandbox loads the retail table.
  BSC `IF_LEARNED` now evaluates `IsMagicLearn` / `IsAbilityLearn` (was an external hook).
- **Songs and dances** (`battle_resolution.md` §8.13): `status.calc_battle_field_param` — the
  side tables rebuilt from the singing actors (strongest song wins; the second table stacks; the
  other-side flag; regen timers); now native in every whole-action vector, which reads both
  tables back (`aux.side`); scenarios decorate singers. The three action fixtures were
  re-exported. `TestSongs`.
- `tools/action_oracle.py --kind retail` (diff only): real job commands / spells / monster AI
  from the user's boot_data + bsc.dat through both sides — 3 166 cases, 0 mismatches
  (`battle_resolution.md` §8.14). Steal's `param[275]` traced to modifier slot 25 (item +0x4a /
  passive +0x25/+0x26; retail: only the Debug Sword).
- **Auto-battle** (`battle_resolution.md` §8.15): `auto.set_auto_mode_command` (ARM routine
  family `automode`, 16 new vectors) and `record_last_command` (EndBattleMenu's record,
  decompile); `Battle.auto_on` (BC+0x6e35, in `BCX`); actor-pointer fields may hold a target
  list's pseudo entries (−2 / −4 / −6 / −1: `Btlact.set_slot_ptr`, oracle install / readback);
  the Battle Sandbox gains the player policy `auto`.
- **Chain explosion** (action 0x21; `battle_resolution.md` §8.9.8): `action_chain_explosion`
  models the original exactly — the next exploder is a by-value stack copy, so the chain never
  propagates and a stale pending-table entry **soft-locks the battle** (no retail spell uses
  magic special 11). Verified in the `solo` kind.
- **The end phases** (`battle_resolution.md` §8.17): `ffd/battle/victory.py` —
  `battle_scadule_win` (the victory state machine: pose / BGM, bonus sums, gil → AddMoney, the
  EXP split (≥ 1), the unsplit AP pool, AddExp / LevelUp / AddAp per member with the level-up,
  job-level and learned-entry messages, the fade, BattleMain state 3 / 4),
  `battle_scadule_lose` (Game Over = return mode BC+0x8bb0 1 unless BC+0x7dd4 bit1),
  `battle_scadule_end`, `battle_scadule_telepo`; all four now run natively in every
  whole-action vector (`ACTION_NATIVE`). New oracle kind **`win`** (driver `frames`: a fixed
  number of BattleScadule frames; GameClass LevelUp / AddAp / IsMemberAddApEnable answered in
  call order from `Battle.gc_results`, their calls compared with arguments in `aux.win`) and
  `tests/fixtures/action_oracle_win_vectors.json` (80 vectors, seed 20261002). `Battle`
  gains `encounter_flags` (BC+0x7dd4), `return_mode` (BC+0x8bb0), `result_x3c`,
  `win_learned`, `gc_results`.
- **`docs/development/contract_ffseraph_battle_core.md`** — the FFSeraph battle-core
  implementation hand-off: lifecycle order from StartBattle to ModeChange, source-of-truth
  map (module / spec / vectors / confidence / quirks per subsystem), implement-now vs
  presentation seam vs sandbox-only classification, a dependency-ordered native plan, the
  conformance map with FFSeraph's intake status, and a fresh battle gap analysis.
- **The post-battle lifecycle** (`battle_resolution.md` §8.18): `victory.battle_result`
  (BattleMain state 3, the item window: the drops enter the bag at entry, the window, the
  11-frame close, state 4), `victory.end_battle` (the MEMBER_STATUS writeback, victory-only
  after-battle recovery, Venom → Poison, the 0x20ff persistent-status mask, teardown, return
  mode, `ModeChange`) and `victory.battle_scene` (the BattleScene state switch for states
  3 / 4). New ARM routine families `result`, `endbattle`, `scene` (44 vectors appended at
  seed 20261004) with two optional expectation keys — `expect.scene` (BattleScene / result /
  EndBattle scalars, `A.SCENE`, and the bottom-message table) and `expect.hook_args`
  (`AddItem` / `ModeChange` / `ReserveBGM` with arguments) — both ignored by older readers
  (schema `fforacle.battle.routines/1` unchanged: additive keys).
- **The Battle Sandbox reaches the return boundary**: BattleScene states 3 and 4 run on the
  models until `GameClass::ModeChange` (`Encounter.returned`: 3 field, 1 title / Game Over);
  gil and drops are committed to a session `economy` (`ffd.shops` AddMoney / AddItem, ARM);
  SetJobStatus is composed from its ARM-verified parts (was a stat rebuild); job caps come
  from `MemberSpec.job_cap` (new-game value 3, was 20); `Encounter(gil=, encounter_flags=)`.
- **EXP and level** (`job_progression.md` §8.3): `progression.level_of_exp`, `add_exp`,
  `level_up`, `party_member_index`, `member_progress_from_bytes` / `write_member_progress`;
  `ffd.jobs.derive.level_thresholds` (boot §8). `tools/job_oracle.py` cases `AddExp` / `LevelUp`
  (ARM), 60 vectors appended to `job_oracle_vectors.json` (seed 20261003).
- **The Battle Sandbox plays the end phase**: a retail encounter runs through
  BattleScaduleWin / Lose / End / Telepo to BattleMain state 3 / 4 with the progression models
  plugged in through `Battle.overrides` (EXP, level-ups with the member rebuilt, AP, job levels,
  learned entries, gil in `Encounter.gil_gained`); `Encounter.result` holds the pools at the
  decision, `Encounter.decided` / `over` distinguish "decided" from "left the battle"; the
  sandbox taps result windows (`Battle.touch`, read by `IsBtlWait`: a tap after the counter
  runs out closes the window — decompile, the oracle never taps). All 1 887 formations still
  run without a stop.
- **Screen layers and shakes** (`battle_resolution.md` §8.16): `ffd/battle/screen.py` —
  `shake_exec` (ShakeExec: **draws GameClass::Rand per axis per period**), `screen_effect_exec`
  (flash repeats / fade loops of layers A, C, B), `btl_bg_exec`, `battle_main_screen`,
  `message_timer_exec`; ARM routine families `shake`, `scrfx`, `bgexec` (40 new vectors,
  appended at seed 20261001). The whole-action vectors now also compare every BattleClass
  word BC+0x50..+0x118 (`expect.bcw`; `Battle.bcw` / `set_bcw` / `bc_words`); all three action
  fixtures re-exported. The Battle Sandbox runs the screen tail every frame (shakes consume RNG
  like the original; flashes / fades release `IsBtlWait`).
- `Battle.enemy_data`, `Battle.cur_stale`, `Battle.ui_auto`, `Battle.color` (lazy
  `_color_tbl`), `bsc_exec.UNMODELLED_OPS`; replay messages now name differing actor bytes,
  the first diverging hook and nested aux entries.

- **Battle Sandbox** (sidebar *Battle*): the 1 000 shipped battle conformance vectors (150
  whole actions — commands, spells, scripts, reactions, Backup, stances, Escape, phase 5,
  InitBtlStatus — plus 850 single-routine calls) replayed on the models **step by step**:
  per-step actor table (Δ bytes, chosen BTLACT columns), every BTLACT field with its previous
  value, confidence and evidence (status / state / act bits spelled out), changed bytes the
  catalog does not name (RE leads), the step's call trace and RNG draws, the **verdict against
  the ORIGINAL's recorded outputs**, and a **probe** (hit + damage of a physical swing or a
  spell between any two actors, on a copy). `ffd/services/battle.py`, `ffd/sandbox/`,
  `tests/test_battle_sandbox.py` (every vector matches when stepped).
- **Retail encounters in the Battle Sandbox** (`ffd/services/encounter.py`, page *Retail
  encounter*): any `form.bin` formation (1 887) against a party built from boot data (level
  row × job growth → SetJobStatus, hand items → SetMemberEquipStatus, Attack + the job's innate
  abilities → the battle command list, SetBtlPlayerParam), started with InitBtlStatus /
  SetStartATB and run frame by frame on the verified models through BattleMain state 2 —
  victory / defeat, EXP / gil / AP / drops. Party input automatic (Attack) or manual (command +
  target per turn); monster AI the real bank-0 script (default — every retail script runs;
  all 1 887 formations run through) or a sandbox stand-in (plain
  auto attack). Sandbox seams are explicit: presentation waits resolve at once, the top-message
  timer counts down in the session, seeded RNG. `tests/test_encounter.py`.
- `Battle.overrides` (name → routine, empty by default): a sandbox can substitute a routine
  inside `call()`; oracle runs never set it.

- **Data Browser** (sidebar *Game data*): items, magic, passive abilities, commands, jobs,
  monsters (boot_data) and the op-0x4f shops in one view — English names from
  `system_message`, chosen columns, a filter language (`level>60 element=4 name~dragon`),
  sortable, JSON / CSV export. Inspector: every decoded field with the **body bytes it reads**
  (byte map probed from the decoder itself), the **engine struct** built by the ARM-probed
  loaders (`ffd.battle.actor` Item / Magic / Monster `from_body`, every struct byte with the body
  bytes feeding it — unnamed ones in red), a hex view flagging bytes no toolkit field reads,
  outgoing and incoming cross-references (item → spell, monster → drops / steal / hand items,
  job → learned abilities / spells, ability → command, shop → wares) with back navigation, and
  an **AP calculator** on `progression.add_ap`.
- **Script Tools** (sidebar *World*): **battle scripts** — `bsc.dat` bank 0 (monster AI) and
  bank 1 (labelled with the spells / commands that call them), named disassembly (monsters,
  spells, items, battle messages), and a **stepper** on the reference VM `ffd.bsc.vm` (one
  *Exec* = one `BattleScriptExec`; executed lines highlighted; editable flags / values /
  status / hit-by / learned / actor host state; seeded or forced RNG; frame stack and effect
  log). **Field events** — every Android map's event pack with per-packet semantic links
  (items, magic, abilities, shops, formations, **0x25 effects → Effect Player**) and a
  corpus-wide *Find usage* index (`items 420`, `effect 7/72`, `op 0x4f` …).
- `ffd/services/tables.py`, `ffd/services/scripts.py`; `FFDApp.open_view(cls)` for cross-view
  jumps; `EffectPlayerTab.goto(bank, entry)`; magic `price` (body[2..5]) in the browser's magic
  decoding.
- `tests/test_data_browser.py`, `tests/test_script_tools.py`.

- **Effect Player** (sidebar *Graphics*): plays any `btlefc_sp.dat` effect through the
  executable models — `keyframe.set_view_param` per frame, the exact `keyframe.draw_ops` stream,
  and a software rasteriser of it — with a record browser, step / play / scrub, draggable base /
  target objects, per-layer hide / solo, inspectors (layers per frame, decoded KeyFrameParam +
  raw bytes, annotated draw stream, btlanm animation), PNG / contact-sheet export and a frame
  cache (*Pre-render*). Needs NumPy.
- `ffd/effects/anime.py` — `MtxAnmData` (btlanm records): layout, `CalcLoopFrame`,
  `CalcFrameIndex`, `Draw` → the parts drawn for (animation, time).
- `ffd/effects/render.py` — software `MtxGraphics3D`: matrix stack, `CalcFlipMatrix` tables,
  `DrawImageEx` orientations 0–7 and anchor bits, `SetBlendMode` 0–7 + alpha test, rectangles /
  circles; nearest texel sampling, integer zoom only.
- `ffd/services/` — headless services behind the views: `assets.AssetSource` (loaded archives
  and/or a raw folder; ICP / PNG / `INP\0`+PNG images) and `effects.EffectSession`.
- `tests/test_effect_player.py` (synthetic MtxAnmData / rasteriser tests; retail tier and a GUI
  smoke test that skip without the files / a display).
- `docs/formats/effects.md` §4 — rendering: btlanm layout (parts: two unread i16s, colour stored
  A, B, G, R), `efcimg%d_%d_%d.dat` binding, flip / DrawImageEx / blend semantics (mode 7 is a
  visual no-op), the screen-coordinate mapping.

- **Battle start — `InitBtl`** (`ffd/battle/start.py`; `battle_resolution.md` §8.19):
  `init_btl`, `init_btl_player_param` (incl. the formation party-placement table and
  `FieldClass::SetPartyMember`), `set_btl_enemy_param` (reserve monsters, model 0x42, position
  = formation + half the model box, start statuses), `appear_btl_character` (back-attack row
  flip, home x by game mode, walk-in, start statuses again), the formation battle script's
  first frame, `init_drop_data`, `init_appear_enemy`, the time / message unit tables.
  `tools/action_oracle.py --kind initbtl` (driver `initbtl`, the whole routine native; object
  pool, roster, model boxes, speed settings installed): 530 cases, 0 mismatches; 70 vectors in
  `tests/fixtures/action_oracle_initbtl_vectors.json` (`TestInitBtl`).
- **Field side of the battle hand-over** (`ffd/field/handover.py`; §8.20; contract
  `docs/development/contract_battle_handover.md`): `get_reference_battle` (reference target 8,
  every type), `script_encount` / `load_formation` / `apply_encounter` (event op 0x50 →
  BattleClass, ready for `init_btl`), `mode_battle_pause` (field modes 0x40000..0x41000: the
  encounter effect, `SetWipe(4, 3, 3)`, return mode 3, the wait, the reload of the same map
  with trigger 8). New `tools/handover_oracle.py` (families `getref`, `encount`, `pause`:
  450 / 450; `retail`: `LoadFormation` on every (bank, id) of the user's `form.bin`, 2 893 / 2 893);
  180 vectors in `tests/fixtures/field_handover_vectors.json` (schema
  `fforacle.field.handover/1`), `tests/test_handover.py`.
- **Retail battle-call census** (`ffd/field/census.py`, `handover_oracle.py census`; §8.20.1):
  the game's only op 0x50 is common event 257 (operands = bank-2 vars 0..6); 386 call sites
  (`BulkSetVars` bank 2 + `CallEvent(0x101)`) with their formation / initiative / BGM / flags.
  The `GetReferenceBattle` descriptor is `field_constant.dat` (FieldClass+0xfbc0; retail vars
  10–14 / 60). `TestRetailCensus` (skips without the user's extracted OBB).
- `docs/formats/field_constant.md`: the byte map of `field_constant.dat` from every engine read —
  the common-event ID table (W@0x0c | slot), reserved flag / variable numbers (var 16 = the field
  step counter), character movement / animation bounds, message / timer / fog / zoom / minimap
  constants, field poison and damage-floor divisors, the story-map id range and the
  common-event map id.

- **Field hazards** (`ffd/field/hazards.py`; `formats/field_constant.md` §2.6.1): field poison
  (`IsDamagedPoison` / `DamagedPoison`: every b85 steps, max(1, max HP / b83)), damage floors
  (`IsDamagedFloor` / `DamagedFloor`: max(1, HP / b84)), `SetMemberHp`. New
  `tools/field_oracle.py` (families `poison`, `floor`, `sethp`: 600 / 600); 180 vectors in
  `tests/fixtures/field_hazard_vectors.json` (`fforacle.field.hazards/1`), `TestFieldHazards`.

- **Event VM data machine** (`ffd/field/vm_vars.py`; `events.md` "Variables, flags and
  references"): variable / flag banks 0–5 with the 6-page layout of banks 1 / 3 / 4,
  `SetReferenceFlag`, `GetReference` (targets 1–3, 8–10, 0xf, 0x10, 0x12), `CalculateVariable` /
  `SetReferenceVariable`, `CheckCondition`, `ScriptIf`. `tools/field_oracle.py` families `var`,
  `flag`, `ref`, `calc`, `if` (≈ 1 300 cases, 0 mismatches); 250 vectors in
  `tests/fixtures/field_vm_vectors.json` (`fforacle.field.vm/1`), `TestFieldVM`.

- **Event VM subsystem references** (`ffd/field/references.py`; `events.md` "Subsystem
  references"): `GetReferenceParty` (the player's position, party ids, money, learning, Memory),
  `GetReferenceItem` (item record fields, the count held), `GetReferenceEtc` (field frame and
  play-time clocks — 15 per second — story bank, save / scene / menu state),
  `GetReferenceMapPosition`. `tools/field_oracle.py` family `subref` (≈ 1 100 cases,
  0 mismatches; three model mutants caught); 200 vectors in
  `tests/fixtures/field_subref_vectors.json`, `TestFieldSubrefs`.

- **Party-state event ops** (`ffd/field/party_ops.py`; `events.md` "Party-state ops"): 0x07
  AddMoney, 0x08 AddItem, 0x10 / 0x11 member HP / MP, 0x12 member condition (with the HP
  repair), 0x13 FullHeal. `tools/field_oracle.py` family `op` runs `MoveScript` natively (800
  cases + all 172 distinct retail ops, 0 mismatches; three mutants caught); 200 vectors in
  `tests/fixtures/field_op_vectors.json`, `TestFieldPartyOps`. `hazards.Member` gains MP fields.

- **Party-table event ops** (`ffd/field/party_ops.py` `PartyState` / `run_party_op`; `events.md`
  "Party-table ops"): 0x14 entry list, 0x17 whole lineup, 0x18 join / leave with its slot
  rules, `SetPartyMember`, `PartyMemberAway` (a lineup change revives a downed party).
  `tools/field_oracle.py` family `party` with every party routine native (900 cases + all 127
  distinct retail ops, 0 mismatches; three mutants caught); 200 vectors in
  `tests/fixtures/field_party_vectors.json`, `TestFieldPartyTable`.

- **Event op 0x71, party side / item bag** (`ffd/field/party_ops.py` `SideState` /
  `run_side_op`; `events.md` "Op 0x71"): flags bit 0 → `SetUsePartyNumber` +
  `InitControlMember` (the new side's control slot), bit 1 → `SetUseItemBagNo` (bag number
  and table pointers). `tools/field_oracle.py` family `side` (200 cases + the 8 distinct
  retail ops × 20, 0 mismatches, 6 mutants caught); 150 vectors in
  `tests/fixtures/field_side_vectors.json`, `TestFieldSideSwitch`.

- **VM data ops through `MoveScript`** (`ffd/field/vm_ops.py`; `events.md` "VM data ops"):
  0x03 SetReferenceVariable and 0x04 SetReferenceFlag operand decoding (indirection masks),
  0x06 script timer, 0x3f / 0x40 jumps, 0x5e DungeonReset, 0x6b BulkSetVars, 0x6e fog colour,
  0x70 app flags. `tools/field_oracle.py` family `vmop` (400 cases + all 8 690 distinct
  retail ops of these codes, 0 mismatches; 8 mutants caught, 2 equivalent); 200 vectors in
  `tests/fixtures/field_vmop_vectors.json`, `TestFieldVMOps`.

- **Progression ops through `MoveScript`** (`ffd/field/progression_ops.py`; `events.md`
  "Progression ops"): 0x0d / 0x0e learn / forget abilities and magic (member or bag tables),
  0x6d jobs, 0x73 AddJP, 0x7c SetMemberLevel (`SetLV`), 0x0b ChangeJob, 0x09 EquipItem with
  the hands rule. `tools/field_oracle.py` family `prog` (600 cases + every distinct retail op,
  0 mismatches; 11 mutants caught); 200 vectors in `tests/fixtures/field_prog_vectors.json`,
  `TestFieldProgOps`.

- **Flow, wait and audio ops through `MoveScript`** (`ffd/field/flow_ops.py`; `events.md`
  "Flow, wait and audio ops"): the script frame's jump / call / wait requests (wait kinds
  named), 0x57 ScriptEnd, 0x66 CallEvent, 0x67 / 0x32 waits, 0x2a–0x2c screen ops, 0x34–0x38 /
  0x75 audio, 0x39 / 0x3a map-header bytes. `tools/field_oracle.py` family `flow` (400 cases +
  the 927 distinct retail ops × 2, 0 mismatches; 9 mutants caught); 250 vectors in
  `tests/fixtures/field_flow_vectors.json`, `TestFieldFlowOps`.

- **The original save record** (`ffd/formats/android_save.py`; `docs/formats/saves.md`,
  rewritten, HIGH): the whole 0x3b5c-byte `save.bin` slot record (header fields, three bags,
  party tables, 24 member records, the event VM's saved banks, config, save time, checksum),
  both directions: `SetGameData` / `SetMemberData` / `FieldClass::SaveData` and `GetGameData` /
  `ReadMemberData` (with the equipped-ability re-insertion) / `FieldClass::LoadData`. New
  `tools/save_oracle.py` (families `set` / `get`, whole-record and whole-GameClass comparison,
  800 cases, 0 mismatches, 12 mutants caught; `retail PATH [--arm]` checks the user's own file: a retail `save.bin` loads and re-saves byte-identically through the model and the original);
  12 vectors in `tests/fixtures/save_record_vectors.json` (`fforacle.save.record/1`);
  `tests/test_saves.py` (+ a local-file tier `TestRetailFile`). The original's own writer/reader mismatches are documented:
  every member loads member 0's permanent HP/MP bonus, and the id at GameClass+0x35684 is
  read from an unwritten offset (contradictions #54).
- **The suspend record** (slot 15; `android_save.save_resume_data` / `load_resume_data` /
  `set_suspend_data` / `get_suspend_data`; `saves.md` "Suspend record"): the 64 field charas
  (`s_ResumeSaveInfos` widths and signedness), their command lists, the second checksum.
  `tools/save_oracle.py` families `resume` / `suspend` (the whole `SaveSuspendData` /
  `LoadSuspendData` path natively, file I/O implemented; 500 cases, 0 mismatches, 7 mutants
  caught); `export-vectors --kind suspend` → `tests/fixtures/save_suspend_vectors.json`
  (`fforacle.save.suspend/1`, 8 vectors); `TestSuspend`. The retail suspend record re-saves
  byte-identically (0x5a9d bytes) through the model and the original.
- **Save-slot summaries** (`android_save.load_save_slot_info`; `saves.md` "Slot summaries"):
  `GameClass::LoadSaveSlotInfo` — the load / save menu's summary (the saved bag's gil, the
  chapter scan, play time, the saved side's party and member copies). `tools/save_oracle.py`
  family `slotinfo` (300 cases, 7 mutants caught); `export-vectors --kind slotinfo` →
  `tests/fixtures/save_slotinfo_vectors.json` (`fforacle.save.slotinfo/1`, 10 vectors);
  `TestSlotInfo`. Record fields named from the decompile: gil per item bag, the bag in use,
  per-bag magic / ability learned tables, `DegeonReset` arguments, the mini-map option.

- **Save editor** (`ffd/formats/save_edit.py`, `tools/save_edit.py`, Workbench tab "Save Editor"
  in `ffd/saves_view/`; `saves.md` "Editing"): a structured, JSON-able view of every slot
  field (header, gil per bag, bags, learned tables, parties, 24 members, the event-VM banks,
  config, slot 15's resume block) that encodes back from the original record with both
  checksums recomputed and every value validated. CLI `info` / `dump` / `apply` / `set` /
  `copy-slot` / `clear-slot` (output to `-o`, `--in-place` keeps a `.bak`); `selftest [--arm]`
  (identity and writer-coverage round trips, edits loaded back through the original
  `GetGameData`: 80 cases, 0 failures). `tests/test_save_edit.py` (+ a local-file tier).

### Changed
- Event ops 0x2a–0x2c, 0x32, 0x34–0x3a, 0x57, 0x66, 0x67, 0x75: formats / descriptions from the
  machine code; 0x39 / 0x3a renamed `SetAudioField1/2` → `SetMapData8` / `SetMapData1` (they
  set map-header fields, not audio).
- Event ops 0x09, 0x0b, 0x0d, 0x0e, 0x6d, 0x73, 0x7c: operand formats and descriptions from
  the machine code (`ffd/events/opcodes.py`); member +0x5c / +0x9c named (learned magic /
  abilities): `save_edit` member keys `block_5c` / `block_9c` → `magic_learned` /
  `ability_learned`.
- Event ops renamed / reformatted from the machine code (`ffd/events/opcodes.py`): 0x06
  `SetDarkness` → `ScriptTimer`, 0x6e `SetTimer` → `SetFogColor`; operand formats of 0x03,
  0x04, 0x3f, 0x5e, 0x6b, 0x70 now signed / complete.
- FieldClass +4 / byte 0 are the script timer and its flags (op 0x06), not a field frame
  counter: `save_edit` keys `event_vm.fc_byte0` / `field_frames` → `timer_flags` /
  `timer_ticks`; `events.md`, `saves.md` corrected.
- Event op 0x71 described correctly in `ffd/events/opcodes.py`: `[flags, side, bag]`, bit 0
  switches the party side (`SetUsePartyNumber` + `InitControlMember`), bit 1 the item bag.

- Corrected (contradictions #53): event ops 0x08 / 0x10 / 0x11 / 0x12 operand formats in
  `ffd/events/opcodes.py` (count and masks are 16-bit words; 0x08 = 6 bytes, 0x10–0x12 = 5).
- `ffd/events/opcodes.py`: op 0x17 is 5 (chara, value) pairs (was "8 slot pairs + 2 trailers"); 0x14 / 0x18
  descriptions from the ARM-verified handlers.
- Event 257's vars 10–12 are the player's x, y and layer at battle start (were described as
  generic "party references"): `battle_resolution.md` §8.20, `field_constant.md`, the hand-over
  contract.
- Corrected (contradictions #52): 386 `CallEvent(0x101)` battle call sites, not 11; common
  event 0x101 is the battle launcher, not "chapter change → prologue battle".
- `BTLACT::Init` (`derive.btlact_init`) is a **partial reset** now — only the ARM-extracted
  `INIT_RANGES` are written (the member link, the MtxAnmCtrl blocks and a few bytes are kept);
  its 32-bit defaults no longer spill into +0x507 / +0x633. Fresh actors are unchanged.
- `ReserveBGM` hooks carry their arguments (battle-script BGM ops, the victory fanfare) and
  JOIN_PARTY's `FieldClass::SetPartyMember` its (slot, chara), as the original passes them.
- Battle Sandbox: monsters are built by the ARM-verified `SetBtlEnemyParam` — reserve monsters
  (formation flags bit0, 11 retail formations) now start KO'd instead of fighting, and monsters
  get their start statuses.
- Event op 0x50 (`ffd/events/opcodes.py`, `events.md`): operands are sign-extended words; an
  indirect operand is a bank-2 variable. `battles.md`: `GetReferenceBattle` types 0–2 mapped.
- Action-layer model fixes found by the `ai` oracle: `CALC` op > 8 keeps the destination (was
  `= src`); `ChrActionPlayMagicEffect` / `ChrActionStart` 500 / `EneActionBossDead` write the
  screen-flash (BC+0x54..+0x68) and shake (BC+0xe4..+0xfc) scalars; Berserk / Confuse on an
  actor with a queued command runs `CheckPlayerAutoCommand` natively (was an external hook);
  NULL target-list entries are dereferenced like the original (`SetTargetBuf`, `CopyTarget`,
  the post-tick rebuild, `ATK_STEAL`, `ATK_FORMULA` → `OriginalNullDeref`); TARGET 0xFA / 0xFD
  with no actor → `OriginalNullDeref`; TARGET_SAVE / LOAD reproduce the retail memory layout
  (slot 8 aliases `hooks_off` / `hook0_done`) and the no-clear LOAD (stale entries); battle-var
  indices ≥ 128 reach the TARGET_SAVE memory; `SetBtlEquipParam` with a hand item > 0x27f →
  `OriginalNullDeref`; `SetTargetMagicDamage` / DAMAGE_PHASE dereference NULL targets.
- Corrected (contradictions #51): the return mode is copied from GameClass+0x17608 by
  `BattleSceneInit`, not by `EndBattle`; mode 1 is the title screen.
- Battle Sandbox: a party member's base values now come from the level-table row of its level
  byte (+0x114 = level − 1), as `SetJobStatus` does (was one row too high), and it starts with
  that row's EXP.
- Found by the new `bcw` comparison: a critical hit starts the area flash
  (`StartBtlAreaFlash(−1, 3, 2)` inlined in `ChrActionAttack`: BC+0x6c..+0x78), and a spell
  with magic +0x56 bit9 starts / stops the **actor** shake BC+0x100 as well as the background
  shake. `Battle.member_record` links the records of *every* actor (was slots 0–4), as the
  original's GameClass member array holds them — fixes a rare `automode` mismatch.
- The Battle Sandbox's retail encounters default to script AI.
- **Grouped, lazy navigation**: the 20-tab notebook is replaced by a sidebar (Project / World /
  Graphics / Game data / Text & audio / Analysis); each view is built the first time it is
  opened (`FFDApp.NAV`, `FFDApp.show_view`; `TAB_ORDER` kept as the flat order, `app.tabs` now
  lists the views built so far). Window title and About say FFOracle.

### Fixed

- `android_save.get_game_data` no longer raises on a negative bag index when the
  GameClass address is 0 (the two bag pointers wrap like the original's).

## [0.11.1] - 2026-09-28

Field image effects (event opcode 0x25) specified end to end — FFSeraph's opening blocker.

### Added

- **Field image effects — event opcode 0x25 end to end** (FFSeraph's opening blocker, frame 659).
  New package `ffd/effects/`: `lifecycle.py` (the 13 effect records, the two borrowed battle
  actors per effect, the MtxObjCtrl / MtxEfcCtrl / MtxAnmCtrl pools, `AddEffect` / `SetEffect` /
  `EffectPlay` ownership, `MoveEffects` placement, `MtxEfcManager::Exec` clocks, the record scan,
  the effect-end trigger, wait 15, 0x26 / `RemoveEffect`, `ToScreenX/Y`) and `keyframe.py`
  (`MtxEfcData::SetViewParam`: loops, key search, the eight channels, fused interpolation, polar
  offsets with the engine's sine table, `CalcAnchorPosition`; and `MtxEfcData::Draw` as an ordered
  graphics-call list). Spec: `docs/formats/effects.md` (rewritten); compact FFSeraph contract:
  `docs/development/contract_opcode_0x25.md`.
- **Finding:** wait 15 is released on the frame **after** the effect starts (the first record scan
  sees state 2 and emits trigger 0x10), not when it ends; the script resumes on N+1 and the effect
  lives on until `RemoveEffect`. Effects with duration ≤ 1 (not auto-released) never release the
  wait. For the opening, event 3 resumes at frame 660; the logo (3 animation layers of anm 7/3,
  ids 3/0/1) is drawn at screen (320, 150) with animation frame 0/1 alternating.
- `tools/effect_oracle.py` — the original `MoveEvent` → trigger clear → `MoveEffect` frame loop on
  a synthetic FieldClass / GameClass (`diff`, `export-vectors`), `SetViewParam` + `Draw` with every
  graphics call recorded incl. float arguments (`keyframe`, `draw`, `export-keyframe-vectors`), the
  retail opening trace (`retail`, `retail-trace`) and the inlined trigger-queue clear
  (`trigger-clear`). 1 400+ lifecycle and 900+ keyframe/draw cases in the final sweeps, all match;
  NULL guard on (effects the original crashes on are refused by the model and never exported).
- Vectors `tests/fixtures/effect_lifecycle_vectors.json` (`fforacle.field.effect_lifecycle/1`, 200)
  and `tests/fixtures/effect_keyframe_vectors.json` (`fforacle.effect.keyframe/1`, 150); new
  `tests/test_effects.py` (synthetic, vector, live-oracle and retail tiers — the opening's 6-frame
  trace of lifecycle, every KeyFrameParam byte, object positions and draw calls equals the model).
- `tools/mutation_check.py` learns `--effect-n` / `--keyframe-n` corpora; `ffd.effects.lifecycle`
  86–93 % and `ffd.effects.keyframe` 94–98 % per function group, survivors classified as equivalent
  or out-of-contract (docs/formats/effects.md §4).

## [0.11.0] - 2026-09-28

The **general action layer** is closed: the path from a started action back to the scheduler
(the per-actor action stack, all 22 `ChrActionExec` actions, the command pass loop, attack
swings, the magic chain, monster actions, death / transform / swap / self-destruct), the
**reactions** (Counter, Cover, Reflect, Runic, Backup, the counter stance) and **Escape** are
specified, verified frame by frame against the original `BattleScadule`, and exported as
portable whole-action vectors. Spec: `docs/formats/battle_resolution.md` §8.9 / §8.10.
Still open inside the layer (the model raises instead of guessing): Fusion, chain explosion.

### Added

- **The action layer, the reactions and Escape are specified and ARM-verified.**
  New models `ffd/battle/action.py` (the `ChrAction` / `EneAction` step machines: the action
  stack and `ChrActionExec`'s 22 action ids, `ChrActionStart`'s pass loop, `ChrActionAttack`'s
  swings, the magic chain `ChrActionMagic` → `MagicUse` → `PlayMagicEffect`, `EneActionStart` →
  `ChrActionEnd`, the death / transform / swap / explosion actions, **Backup**, the **counter
  stance**, **Cover** (`CheckProtect` + `ChrActionProtection`), **Reflect** (`CheckRefrec` inside
  `SetMagicHit`), **Runic** (`SetMagicTarget`) and **Counter** (`CheckCounter`)) and
  `ffd/battle/escape.py` (`CheckEscape` / `IsEscapeOK` / `IsChrAction` / `IsBtlWait` /
  `BattleScaduleEscape` and the encounter-initiative roll in `InitBtlStatus`).
  Spec: `docs/formats/battle_resolution.md` §8.9 / §8.10.
- **`tools/action_oracle.py` — a whole-action oracle**: synthetic battle states run through the
  original `BattleScadule` **frame after frame** (every gameplay routine native, only
  presentation stubbed), compared byte for byte including the order of every stubbed call; the
  `escape` / `phase5` / `init` scenarios drive `CheckEscape → IsBtlWait → BattleScadule` with a
  scripted Escape-button pattern. 11 scenario kinds, 500+ differential cases.
- **`tests/fixtures/action_oracle_vectors.json`** (schema `fforacle.battle.action/1`, 150
  vectors) and the `TestActionVectors` tier in `tests/test_battle.py`; every other fixture now
  carries a schema id too, documented in the new **`docs/development/conformance_vectors.md`**
  (the cross-engine acceptance contract).
- **`tools/battle_census.py`** — what the shipped game uses of the reaction / escape engine
  (counter hooks, ability and equipment modifiers, stance-setting scripts, reflectable magic,
  magic specials, item use flags, the escape scripts).
- **`docs/development/migration_notes.md`** — PORT / KEEP / REIMPLEMENT / MERGE / DISCARD /
  STILL-NEEDS-RE classifications for the coming migration audit, including an explicit list of
  FFSmith behaviours now known to be obsolete.
- `tools/mutation_check.py` learns whole-action corpora (`corpus --action-kinds …`); the new
  models score 87.4 % (escape) and 79.8 % / 83.0 % (action, whole module / reaction functions),
  and the widened generators found a real model bug (the Cover count is cleared by the u64 store
  at BC+0x7f74 inside `SetAtkTargetBuf` — contradictions #49).
- The whole-action vectors also compare the **system-message ids** the original asks for
  (`GameClass::GetSystemMessage`), so "Counter" / "Backup" / "Can't escape!" and the status
  texts are part of the contract.

- **NULL-dereference guard for the ARM oracle** (found while stabilising this release):
  the `.so` is mapped at virtual address 0 under Unicorn, so the original going through a NULL
  pointer silently read / wrote the ELF image instead of faulting — "the ARM ran" did not mean
  "the ARM ran on a valid state". `tools/arm_harness.py` gains `null_guard` /
  `enable_null_guard()` (`null_hits`: every data access below `NULL_LIMIT` = 0x10000);
  `tools/action_oracle.py` enables it for every case and classifies the hits (a write or an
  unlisted read = the original would SIGSEGV; `BENIGN_NULL_READS` lists the harness seam of the
  uninstalled battle message table at BattleClass+8). contradictions #50.
- `ffd.battle.actor.OriginalNullDeref` / `deref()`: the model refuses where the original
  dereferences NULL. First instance: a physical swing at a target whose result bit2 (reflected)
  was never cleared by the apply step, after `SetAtkTargetBuf` cleared the alternates —
  reachable only with a latched damage-phase script hold (§8.9.6 "stale bit2"). A NULL case
  now passes the differential only when the model raises at the same point, and
  `export-vectors` never exports one. New `TestOriginalNullDeref` (174 tests).
- Stabilisation sweep for this release: 16 800 fresh whole-action cases (seeds 11, 12, 13 per
  kind, 9001) against the original — all match, one of them a NULL dereference on both sides;
  the 150 shipped vectors re-export **byte-identically** (same seed, same `.so` hash).

### Changed

- **Project renamed FFOracle** (identity only). FFOracle is the authoritative
  reverse-engineering, executable-specification, ARM-oracle validation, conversion and
  future modding layer; README, docs titles, the CHANGELOG intro and the `ffd_toolkit.py`
  version / start banners now say FFOracle. Unchanged for compatibility: the `ffd`
  package and every import, `ffd_toolkit.py` and all CLI flags, `.ffdproj` (still
  records `toolkit_version`), baked-bundle formats and every path FFSmith / FFSeraph
  rely on. `docs/architecture/toolkit_status.md` keeps its filename (retitled).
- **Corrections** (evidence in `docs/reverse_engineering/contradictions.md` #44–#48):
  `form.bin` record byte 0 is the **Auto-battle** toggle reset, **not** a no-escape flag (the
  dict key `no_escape` is kept as a compatibility artifact); event op 0x50's fourth parameter is
  the **forced initiative** (preemptive / sneak / back attack), its flags bit0 **clear** forbids
  escaping and bit1 allows defeat; BSC op `F3` is "Auto-battle off"; the Flee command runs
  bank-1 script **829** (not 830 — command bodies store the script id + 1); and there is **no
  escape chance formula** at all.
- `docs/development/roadmap.md` carries a **fresh gap analysis** (story blocker / major fidelity
  / minor fidelity / preservation / tooling) with the next recommended target.
- `docs/architecture/repository_relationships.md` rewritten for the three-project
  structure (FFOracle / FFSmith / FFSeraph): authority per question type, the
  evidence hierarchy and the discovery → model → oracle → vectors → engines flow.

## [0.10.0] - 2026-09-22

The core FFD battle lifecycle is specified end to end: scheduler, status timing, battle
scripts, commands, action resolution, **KO / death scripts / revival, automatic actions
(Confuse, Berserk) and the transition to the battle result** — every routine ARM-verified.
Spec: `docs/formats/battle_resolution.md` §5, §8.6–§8.8.

### Added
- **KO lifecycle** — new `ffd/battle/death.py`: `damage_action_exec` (the commit step),
  `reflection_damage` (the apply step), `dead_btl_character` (death-hook deferral, no-death
  byte, rewards gating for fled / self-destructed monsters, death actions), `return_btl_character`
  (revival), `check_battle_end` / `get_btl_end_type`, `check_dead_script`, `end_action`
  (END_ACTION / END_TURN incl. the death-script path and the frame pop), `clear_command`,
  `reset_action`, `cls_chr_guard`, `add_enemy_drop_data`, `add_drop_item`.
- **Automatic actions and targeting** — new `ffd/battle/auto.py`: `check_player_auto_command`,
  `check_enemy_auto_action`, `set_command` (charge incl. the Berserk/Confuse ¼-turn minimum),
  `set_atk_target_buf` (all 13 target modes), `create_target_id_list` + `enemy_cursor_key`
  (the target cursor's order, used by Berserk), list-level `set_random_target`.
- **Frame driver** in `ffd/battle/scheduler.py`: `battle_scadule` (one battle frame),
  `check_action_wait` (sequence-number arbitration), `start_battle_script` (entry selection:
  a Confused actor's turn enters hook 2), `set_start_action`; `battle_scadule_main` now runs
  CheckBattleEnd, CheckPlayerAutoCommand, CheckEnemyAutoAction and SetStartAction through
  `ffd.battle.actor.call` (model when the vector runs it natively, hook otherwise).
- `tools/battle_oracle.py`: 24 new cases (`guard`, `clrcmd`, `resetact`, `dropitem`, `dropdata`,
  `dead`, `revive`, `btlend`, `endtype`, `deadscript`, `reflect`, `dmgexec`, `endaction`,
  `actwait`, `scadule`, `startscript`, `startaction`, `autoplayer`, `autoenemy`, `setcmd`,
  `tgtbuf`, `tgtlist`, `schedauto`, and `sched` with CheckBattleEnd native) — 65 routine
  families, callee chains executed natively; synthetic bsc.dat images for hook lookups;
  actor-pointer fields carried as slot handles; command table, menu actor, cursor geometry,
  script-frame sequence numbers in the vector state; `memcpy` implemented.
- `tools/mutation_check.py`: mutation testing of a model module against an ARM-generated
  corpus (survivors = equivalent mutants or generator gaps); boundary-value generators added
  where it found gaps.
- Tests: `TestDeathLifecycle`, `TestAutoActions` (hand-worked); fixture regenerated with the
  new routine vectors (`tests/fixtures/battle_oracle_vectors.json`, synthetic data only).
- BattleClass scalars (`BCX`): phase/timers, living-enemy count, reward totals, pending-action
  count, script stack top, sequence counter, play action, target mask, message timer;
  `Battle.commands`, `menu_actor`, `bsc_offsets`, `frame_seq`; `Btlact.ptr/set_ptr`, `obj_size`;
  `PTR_SLOT` (actor-pointer offsets).

### Changed
- BSC ops renamed: F5 `RESTORE_TARGETS` → **`DAMAGE_PHASE`**, F6 → **`APPLY`** (HIGH).
- `ReflectionDamage` model restores the sequence counter it saves (original quirk).

### Fixed (documentation / names corrected by the machine code — contradictions #36–#43)
- BattleClass +0x7de8 bit1 is **sneak attack** (was "back attack"); bit2 is back attack.
- BTLACT +0x434 / +0x490 "auto-action kinds" are **target modes**.
- Target mode 10 is "random monster", not "random anyone".
- BTLACT +0xa4 is the **boss class** (bit1 mini-boss, bit2 boss), not "airborne flags"; act
  bit13 = fails on boss-class targets; magic target flag bit3 = works on boss-class targets.
- Result bits named: 11 no number, 16 cut down (Zantetsuken), 17 drained, 18 fled, 20 charging
  (both sides), 26 spawned dead, 31 full revival (BSC-only writer).
- `battle_scripts.md`: +0x8130 is lowered to the *highest* live sequence number.
- `battles.md`: Game Over comes only from BattleScaduleLose unless ScriptEncount's
  defeat-allowed bit; scripted exits never reach it.

## [0.9.8] - 2026-09-22

### Added
- **Battle status lifecycle and the ATB scheduler** (spec: `docs/formats/battle_resolution.md`
  §8.5): `ffd/battle/status.py` gained `check_chr_status_interval` (one scheduler pass of every
  periodic status: side HP/MP ticks, auto statuses, poison/venom, sleep and paralysis recovery
  rolls, petrification, battlefield-element expiry), `check_magic_status_interval` (Haste/Slow,
  Stop, Regen, Sap, Atk/Def/MDef factors, Reflect, Doom), `init_atb_wait` (per-turn counters:
  Confuse, Berserk, boosts; ATB threshold), `cls_dead_chr_status` (what KO/Stone wipes);
  new `ffd/battle/scheduler.py` — `battle_scadule_main` (the whole `BattleScaduleMain` pass:
  hold rule, script hooks, counters, battle end, status ticks, command-queue pop, ATB step),
  `set_start_atb`, `init_base_timer`, the menu/command queues.
- `tools/battle_oracle.py`: cases `msint`, `csint`, `atbwait`, `clsdead`, `sched`, `startatb`,
  `basetimer`, `queue` (callees made native per case with `call_with_native`); readback of
  BattleClass/GameClass scalars (`BCX`/`GCX`) and the two queues; `corpus-status --boot` runs
  the ticks and the scheduler on every retail monster. Free-function stubs are demangled.
- Tests: `TestStatusLifecycle` (hand-worked poison/venom, regen, sap, Doom, sleep roll,
  confuse/berserk turns, ATB pass, battle-start gauges, KO wipe). Vectors regenerated: 542
  routine vectors (BattleClass scalar and queue changes stored as diffs).
- BTLACT catalog: timers, recovery accumulators, turn counters, ATB gauge/threshold/charge.

### Changed
- Doc corrections (contradictions #33–#35): result bits 19–21 are the ATB states, +0x238/+0x23c
  are turns left, +0x13c is the next-turn delay %, auto statuses are re-applied every pass.

## [0.9.7] - 2026-09-22

### Added
- **`ffd/battle/script_attack.py` — the battle-script `ATTACK` op (0x6E) end to end**
  (spec: `docs/formats/battle_resolution.md` §7.7, `battle_scripts.md` §6.2):
  `bsc_attack` (sub-ops 0 physical, 1 INT / 2 MND normal magic, 3 cast, 4 formula,
  5 steal, with var indirection and the post-attack register reset),
  `BSC_SetAttackStatus` / `BSC_ClearAttackStatus`, the SetTarget* target-copy prologue
  (reflect alternates, last-attacker stamps), `SetTargetNormalPhysicAttack`,
  `SetTargetNormalMagicAttack`, `SetActionMagicAttack` (original-target quirk), and a
  reference subset of `BSC_GetValue`. `ffd/battle/magic.py` gained
  `calc_normal_magic_attack_dmg` / `set_normal_magic_attack` (`CalcNormalMagicAttackDmg`,
  `SetNormalMagicAttack`).
- **`ffd/bsc/census.py`** + `tools/bsc_disasm.py --census OP [--boot] [--form]` — who uses an
  opcode (per sub-op), attributed to monsters (with form.bin placement), formation scripts,
  spells and command abilities; computed from your files, nothing stored.
- `tools/battle_oracle.py`: cases `atkstat`, `tnphys`, `tnmagic`, `tacast`, `nmdmg`,
  `nmswing` and **`bscatk`** (the op run inside the original `BattleScriptExec`); readback of
  the resolved target list, last-attacker pointers and stolen gil/item;
  `corpus-attack --bsc --boot` replays every distinct retail ATTACK instruction.
- Tests: `TestScriptAttack` (hand-worked: Chocobo 280, Runic Requiem 1 122 / 242, touches,
  register reset, cast-on-original-target, formula caps, steal), retail ATTACK census
  (`test_bsc.TestAttackCensus`), retail corpus replay (oracle tier). Vectors regenerated:
  456 routine vectors (+124).

### Changed
- BSC opcode table: ATTACK sub 2 renamed **`ATK_MAGIC_MND`** (was `ATK_MAGIC_ALL`,
  "single = false"); sub 1/2 operands `ind2, base, element, race, status` (was `magic,
  p10, p11`); `ATK_PHYSICAL` and `ATTACK_MODS` operands `element, race` (were `p7/p8`,
  `p1/p2`); ATK_FORMULA / ATK_STEAL / ATTACK_MODS_CLEAR / POWER docs match the machine code.
- Disassembler: ATTACK `ind`/`ind2` and POWER `indirect` mean "variable" only when == 1
  (the machine code's test), not when non-zero; ATK_FORMULA with a stat other than 0/1 is
  shown as having no effect.
- `battle_oracle.py`: `run_case(..., built=)`; `BattleClass` model gained `alt_targets`,
  `cur_targets`, `monsters`, `stolen_gil`, `stolen_item` (vector state keys are optional,
  older vectors still replay).

## [0.9.6] - 2026-09-22

### Added
- **`ffd/shops/` — shops, money and the bag decoded** (spec: `docs/formats/shops.md`):
  `parser.py` (event op 0x4f blocks, `iter_shops` census — 104 retail shops, run on your own
  data, nothing stored; `python -m ffd.shops.parser`), `model.py` (money per side with the
  99,999,999 cap, AddItem stacks of 99 and slot handling, sell price = price/2 or 1 gil for
  item flags bit4, flags bit3 unsellable, ScriptShop, ShopItemNum, the buy / magic-buy /
  sell screen steps — magic purchases teach the whole side), `vectors.py`.
- **`tools/shop_oracle.py`** — ARM oracle (12 routine families, byte-exact at 1 500 states,
  mutation-tested; keys stubbed as bit masks); `tests/fixtures/shop_oracle_vectors.json`
  (120 synthetic vectors); `tests/test_shops.py`.

### Changed
- Event opcode 0x4f `OpenShop`: real operand layout (`BWWWBB*`, 138-byte blocks).
- `decode_item_body` flags comment: bit3 cannot be sold, bit4 sells for 1 gil.

## [0.9.5] - 2026-09-22

### Added
- **`ffd/battle/commands.py` — battle command menu, Memorandom and Recollect decoded**
  (spec: `docs/formats/battle_resolution.md` §10), byte-exact models of the original
  SetBtlPlayerAbility (normal list + the Memorandom roll), IsAbilityUse,
  CheckBattleMenuCommand, StartSelectCommand, MakeListToCommand (item filters, spell
  placeholders, Memorandom's castable-bitmap bypass), IsMagicLearn (boot §10 Spellblade
  links, `parse_magic_links`), IsAbilityLearn, SetMemory/GetMemory/CheckMemory,
  MenuClass::UpdateMemoryParam and FieldClass::SetPartyMemoryParam; `GameState`,
  `MenuState`, `Ability`, `Command` byte images; `Ability/Command.from_def`.
  **Memorandom is triggered by choosing a command with flags bit10 (retail: command 34)**;
  it offers up to four distinct random learned commands + Defend + Change and can roll
  itself. **Recollect swaps the five base stats for the party-wide Memory pool.**
- **`tools/command_oracle.py`** — ARM oracle for the above (10 families, byte-exact at
  1 500 states each, mutation-tested); `export-vectors` writes
  `tests/fixtures/command_oracle_vectors.json` (154 synthetic vectors).
- `ffd/battle/vectors.py`: `encode_game` / `decode_game` / `replay_game`.
- `tests/test_commands.py` (synthetic, vectors, retail, oracle tiers).
- `decode_item_body`: `field_event` (body[7..8]), `use_flags` (body[13..14]) and the
  derived `memory_points` (Memory items 437–440: 3/5/10/30).
- `BTLACT_CATALOG`: Focus charges, menu count / commands / enabled table, Memorandom picks,
  menu depth; `Item` fields `field_event`, `use_flags`.

### Changed
- Event opcode 0x7b is `SetPartyMemory` with format `BBW` (flags, stat, value) — the Recollect
  Memory pool, not an "inheritance param".

### Fixed
- `docs/formats/job_progression.md`: the command-slot disable mask is member `+0xac` (was
  "+0x22c"); the Memorandom roll is per use, not per battle; the member castable bitmap is
  64 bytes (contradictions #25–#28).

## [0.9.4] - 2026-09-21

### Added
- **`ffd/battle/` — FFD battle action resolution decoded end to end** and expressed as
  byte-exact executable models of the original Android routines (spec:
  `docs/formats/battle_resolution.md`): `actor.py` (BTLACT / MEMBER_STATUS / item /
  magic / monster byte-image structs, `BTLACT_CATALOG` with per-field confidence,
  element / status / timed-status / state / act bit tables, `Battle` context, `Rng`),
  `physical.py` (CalcElementPoint, CalcRacePoint, CalcRevisionDmg, IsAtkRangeBack,
  CheckEquipFlag, IsPhysicAttackHit, CheckClitical, CalcPhysicAttackDmg,
  CalcAttackAddStatus, AddDamageHP/MP, CalcTargetDivDamage, SetNormalPhysicAttack,
  SetTarget, SetRandomTarget), `magic.py` (GetCharacterParam, IsMagicHit,
  SetUseWeaponParam, CalcMagicDmg, CalcMagicHp/MpDamage, CalcAddStatus,
  CalcMagicStatus, SetMagicDamage), `status.py` (SetMagicStatus, SetMagicStatusTime,
  AddStatus, ClsStatus, CalcMyTimer, AddSlowlyStone, ReflectionDamageOne),
  `derive.py` (SetMemberEquipStatus battle part, SetMemberStatus, SetBtlEquipParam,
  SetBtlEnemyParam, BTLACT::Init defaults, SetBtlPlayerParam), `vectors.py`.
- **`tools/arm_harness.py`** — the Unicorn ARM64 harness factored out of the oracles into
  a reusable class (`ArmHarness`: loader, relocations, native/stub split, call log,
  deterministic `GetRand`, memory helpers). `bsc_oracle.py` and `job_oracle.py` are now
  built on it (behaviour unchanged). How-to: `docs/development/arm_oracle.md`.
- **`tools/battle_oracle.py`** — runs 31 original battle routine families against the
  models (`diff`: byte-exact on actors, return value, RNG draw count and out-of-scope
  call order; 3 000 cases each clean, ≥ 99 % model statement coverage),
  `probe-loaders` (every item / magic / monster body byte walked through the original
  loaders) and `export-vectors`.
- `tests/test_battle.py` (34 tests: hand-worked synthetic cases, 332 + 24 + 18 ARM
  vectors, retail corroboration, live oracle) and
  `tests/fixtures/battle_oracle_vectors.json` (synthetic inputs, ARM outputs, no game
  data).
- `docs/formats/battle_resolution.md` (implementation spec for FFSmith / FFSeraph),
  `docs/development/arm_oracle.md`.
- `decode_monster_body`: named combat block (weapon attack, power, hit, DEF, **evade =
  body[19], MDEF = body[20]**, MEVA, taken %, SPD range, INT/MND, flags, race, element
  words, on-hit status, immunities, auto statuses, hand items). `decode_magic_body`:
  `hit`, `effect_kind`, `hp_basis`, `field_mask`, `timed_mask`, `timed_time`, `special`,
  `script`, `status_mode`, `status_mask`, `flags`. `constants.TIMED_STATUSES`.

### Changed
- `decode_item_body` now returns the ARM-probed field map (`use_magic`, `item_power`,
  `target_class`, `item_flags`, element/weakness, resist words, `status_mask`,
  `add_status_rate`, `race`, `auto_status`, `mdef`, `mevade`, signed stat bonuses,
  modifier, 24-bit `job_mask`); the wrong exploratory keys (`weight`, `flags`,
  `element@13`, `status@14`, `hp_bonus`, `mp_bonus`, `use_effect`, `battle_flags`,
  `job_mask@49`) are removed — Items-tab / ComparisonTab columns change accordingly.

### Fixed
- **The "physical hit roll reads MDEF" contradiction**: BTLACT `+0x5c` is evasion and
  monster body[19] is evasion / body[20] MDEF (contradictions #18–#19). The FFSmith
  bake fed them the other way round into FMN2 (`mdef = body[19]`, `eva = body[20]`);
  it now writes `eva = body[19]`, `mdef = body[20]` (record layout unchanged — re-bake).
- Element names: bit 3 = Dark, bit 5 = Wind (`abilities/parser.py _ELEMENT_NAMES` had
  8 = Wind / 32 = Poison; `constants.ELEMENTS` had the wrong order).
- `constants.STATUSES`: the status-word bit names (Poison, Venom, Blind, Silence, Mini,
  Toad, Stone, KO, Petrifying, Berserk, Confuse, Sleep, Paralyze, Float, Curse, bit15).
- Magic parser comment: body[16] values 5–8 are barrier types, not status modes.
- Docs: `battles.md` (monster combat bytes), `items.md` (full body, use-effect amounts
  HIGH, target class is body[12]), `battle_scripts.md` (ATTACK_MODS / BSC_SetAttackStatus
  bits and status-word names resolved), living docs (discoveries, contradictions #18–#24,
  confidence matrix, unresolved, assumptions, testing strategy, roadmap).


## [0.9.3] - 2026-09-21

### Added
- **`ffd/jobs/progression.py` — the Job / AP / ability progression chain decoded
  end to end** and expressed as an executable model: typed job (126 B), ability
  (the 113-entry "passive" table, 24 B) and command (25 B) records; `add_ap`
  (AddAp: per-job s16 AP, s16 per-level thresholds, carry-over, cap/master
  discard, level-20 gate quirk), learn-entry kinds (1 ability / 2 magic /
  3 special id 1 = +1 ability slot), `slot_capacity`, `job_status_values`
  (fixed-point stats incl. the newly found +1 %-per-job-level bonus and the
  per-character flat bonuses), `job_menu`, JP / cap raising, all-master,
  `innate_abilities`, `selectable_abilities`, passive selection + command level
  words, `battle_commands`, `castable_spells`, `battle_rewards`.
  Spec: `docs/formats/job_progression.md`.
- **`tools/job_oracle.py`** — runs ten original ARM64 routines (AddAp,
  IsMemberAddApEnable, SetJobStatus, InitMemberAbilitySlot,
  CreateMemberSelectAbilityList, SetMemberPassiveAbility + AddPassiveAbility,
  SetMemberCommandAbility, SetMemberMgcLearnParam,
  GetPassiveAbilityLearnJobLvFromDivision, IsJobAllMaster) under Unicorn and
  compares them with the model: 480/480 synthetic vectors, 600/600 retail-table
  cases and 170/170 level-0→20 walks agree.
- **`tools/job_progression.py`** — learn-table / ability-source dumps with
  localized names and a 15-check `--validate` (all pass on retail).
- `tests/test_job_progression.py` (26 tests: synthetic hand-computed cases,
  ARM vectors, retail and live-oracle tiers) and
  `tests/fixtures/job_oracle_vectors.json` (synthetic tables only).

### Changed
- `decode_job_body` now decodes every byte: side mask, equip-type mask,
  equip class, base slots, innate abilities, the AP learn table, menu order and
  flags. The legacy `stat_a` / `equip_flags` / `move_type` keys were wrong
  guesses and are kept only as deprecated aliases.
- `ffd.jobs` re-exports the progression API.
- Docs: `jobs.md`, `events.md` (opcodes 0x0b/0x0d/0x0e/0x6d/0x73),
  `battles.md` (AP distribution), `saves.md` (member job fields), discoveries,
  unresolved questions, confidence matrix, assumptions, contradictions #15–#17.

## [0.9.2] - 2026-09-21

### Added
- **`ffd/bsc/` — the Android battle-script VM (`bsc.dat`) decoded.** Container
  (`parse_bsc`: 2 banks × 1025 slots, s16 hooks relative to their own word,
  empty slots alias the next record), the complete opcode table (70 handled
  opcodes + IF/ATTACK sub-ops; every other byte is END), a reachability
  disassembler with readable listings, and `vm.py`, an executable reference of
  `BattleClass::BattleScriptExec`'s frame loop. Bank 0 = per-monster AI keyed
  by monster id (`SetBtlEnemyParam` stores it at `BTLACT+0x18`) plus formation
  event scripts 1000–1004; bank 1 = action choreography for command abilities
  (body[20..21] − 1) and magic (body[28..29]). Spec:
  `docs/formats/battle_scripts.md`.
- **`tools/bsc_disasm.py`** — CLI (`--id`, `--bank`, `--monster`, `--all`,
  `--json`, `--validate`). Retail corpus: 840 distinct records, zero unhandled
  opcodes reachable, every branch on an instruction boundary, all 289 action
  ids inside their tables.
- **`tools/bsc_oracle.py`** — runs the *original* ARM64 `BattleScriptExec`
  from the user's `libjniproxy.so` under Unicorn (optional deps `unicorn`,
  `pyelftools`): 270/270 instruction shapes and 4,008/4,008 reference-VM
  differential cases agree.
- **`tests/`** — first automated test suite (`python -m unittest discover -s
  tests`): synthetic fixtures and **2,137 ARM-derived VM vectors**
  (`tests/fixtures/bsc_vm_vectors.json`, synthetic programs only — regenerate
  with `tools/bsc_oracle.py export-vectors`) always run; retail invariants
  skip without `Android/raw_obb/bsc.dat` / `boot_data.dat`; live-oracle tests
  skip without `unicorn`/`pyelftools`/`libjniproxy.so`.
- **`system_message.msd` §4 = battle message table** — added to
  `SYSTEM_MESSAGE_SECTIONS` as `BattleMessage` (673 records × 6 languages; the
  table behind battle-script `MSG`/`BOTTOM_MSG`). The disassembler prints the
  English text inline.

### Notes
- The oracle caught one decompiler artifact: `CALC` op codes > 8 write the
  destination back unchanged (Ghidra showed an assignment).
- Side discoveries recorded in the docs: item body BE16 [9..10] = use-effect
  magic id; consumable heal amounts = magic `power × factor` for formula 6
  (Potion 2×50 = 100 … Dry Ether 3×50 = 150, all matching the descriptions;
  MEDIUM until the post-switch scaling is traced); command-ability body[19]
  = default play action, body[20..21] = action script + 1.

## [0.9.1] - 2026-08-07

### Added
- **Monster drop / steal / battle-model fields decoded and parsed** —
  `decode_monster_body` now returns `drop_rate` (out of 255), `drop_common_item`
  / `drop_common_weight`, `drop_rare_item` / `drop_rare_weight`, `steal_rate`,
  `steal_item`, `steal_gil` (= `MAX(1, gil>>2)`), and `model_id` /
  `model_variant` / `model_sub`, from the 0x50-byte in-memory struct built by
  `GameClass::LoadMonsterData` (c:151256). This closes the 64-byte body except
  for `body[1, 33, 35, 36, 38, 42, 60, 62]`. Verified across all 645 Android
  records: common+rare weights are 75/25 or 100/0 and sum to exactly 100
  wherever a drop exists.
- **Named reward fields** — `level`, `exp`, `gil`, `ap` are now returned under
  their real names (the old `sprite_id` / `stat_b` / `stat_c` / `field14`
  aliases are retained so existing bakes and tabs keep working).
- **Monsters tab** shows a full drop / steal / model breakdown for Android
  records instead of the raw `stat_b` / `stat_c` dump.

### Fixed
- **`0x50 StartBattle` operand format** — was `WBBB`; the engine
  (`FieldClass::ScriptEncount` c:120374) reads **7 × (u8 indirect flag +
  u16-BE value)**, so the command is 22 bytes. The disassembler now names all
  seven params (formation, bg, bg_water, effect, bgm, bgm_cmp, flags) and marks
  indirect operands. `formats/events.md` already had this right — only the code
  was stale.
- **`0x03 SetReferenceVariable` operand order** — the `BBWWWWWL` reading
  mislabelled every field. Correct layout (`FieldClass::SetReferenceVariable`
  c:134863) is `u8 ref_target · u8 indirection_mask · u16BE var_type · u16BE
  var_idx · u16BE calc_op · u16BE ref_p2 · u16BE ref_k · u32BE ref_i`. The
  disassembler now prints readable statements
  (`var[2][1] = map(0,0,0)`, `var[0][15] += 1`, …), which is what made the
  random-encounter driver legible.
- `GetReference` target `0x12` (encounter areas) added to the `ScriptIf` and
  `SetReferenceVariable` pretty-printers.

### Notes
- **Random-encounter roll decoded** (docs only, no code change): it is not
  engine code but **common event 262, boot condition 4**, byte-identical in all
  15 chapter packs. Base chance `encount_ratio/255` per step, doubling per step
  once past `255/encount_ratio` steps (cap ×256), with a 5-step grace period and
  a rate-weighted pick among the encounter areas containing the player. Full
  listing in `docs/formats/battles.md`.

## [0.9.0] - 2026-07-11

### Added
- **Event NPC-movement fields decoded and parsed** — `parse_android_event_pack`
  now exposes the header's NPC movement block (`FieldClass::InitEventDataOfChara`
  c:119752): `move_type` @+0x35 (1 stand, 2 wander-in-rect, 3 wander-free),
  `facing` @+0x36, `chara_flags` @+0x37, `speed` @+0x38 (0..7), `off_x`/`off_y`
  @+0x39/0x3a (spawn offset from the rect origin — the event rect doubles as the
  type-2 wander bounds, `GetPassFlags` c:117339), `freq` @+0x3b (0..4). Retail
  census: 370 wander NPCs, all type 2.
- **FFM6 bake** — `.ffmap` events gain the 7-byte NPC movement block after the
  appear bytes; `FFMAP_MAGIC` bumped `FFM5` → `FFM6` (rebuild FFSmith before
  re-baking). `data/field_constant.bin` is now baked verbatim from
  `field_constant.dat` (NPC walk-duration table @0x37 by speed, wander-wait
  table @0x42 by frequency; `CalcCharaAnimeSpeed` c:118074).

### Fixed
- `ffsmith_bake.py` module docstring described the long-gone `FFM1` layout
  (contradiction report #1); it now documents FFM6 and points to
  `docs/architecture/asset_pipeline.md` as the authoritative spec.
- **Multi-source tilesets** — one output mc sheet can now pull tiles from more
  than one Mobile cpk. The SpriteConverter gets a "Pick from" secondary-source
  dropdown: switch the Mobile pane to any other cpk, click its cell → click the
  Android destination, and that remap records its source. `cell_map` values gain
  optional `src_chapter`/`src_cpk`/`src_palette`; `_apply_cell_map` +
  `convert_mobile_tileset_to_android` + `render_tileset_variant` +
  `produce_build_tile` take a `source_provider` (built by `make_source_provider(
  sp_slots)`) so every consumer — live preview, PNG export, mass-convert, and the
  Maps "mobile tilesets" render — resolves each cell from its own sheet. The
  primary cpk stays the base; cells without a `src` are unchanged. Verified
  end-to-end (a cpk11 cell composited into a cpk9-based mc sheet via the build
  path).


### Added
- **`nearest` variant strategy** for tileset conversion: recolors the converted
  Mobile base to the NEAREST colour in the target variant's palette
  (`apply_nearest_variant`), instead of the index-LUT `swap` which mis-mapped
  grey marble to orange when variant palettes aren't index-aligned. Verified on
  mc11_1 (orange → correct cool-grey). Available in every strategy dropdown
  (preview + mass-convert).
- **Maps tab "Reload overrides ↻" button**: re-reads override files + custom
  palettes/builds, clears the render + inverse caches, and re-renders the current
  map, so overrides created during the session take effect without a restart.
- **"Load into editor" in Manage overrides**: double-click (or select +) a row to
  load that tileset build's cpk/mc selection, palette, cell-map, force-Android
  cells and fill flag back into the SpriteConverter for editing + re-save.

### Fixed
- Override JSON files are now written **compact** when repaired, dodging the
  workspace short-write that truncated the 328 KB pretty-printed
  `custom_palettes.json`.


### Fixed
- **Recovered corrupted override files + stopped silent data loss.** Both
  `custom_palettes.json` and `cpk_to_mc_overrides.json` had been truncated by a
  short-write (the workspace FS can silently cut a save); the loaders caught the
  parse error and returned EMPTY, so all hand-built palettes/builds/routing
  silently vanished and the export fell back to native palette 0 (the "ruined
  mc9 palette"). Repaired both (salvaged all but the last partial entry; mc9's 2
  custom palettes + 2 builds + routing restored). `load_*` now auto-repairs a
  truncated file, preserves a `.corrupt` copy, and warns loudly instead of
  silently emptying. `save_*` writes via a verified temp file (reads it back,
  confirms byte-identical + parses) and rotates a `.bak` before replacing, so a
  short write can never clobber a good file again.

### Added
- **"Manage overrides..." viewer/editor** in the SpriteConverter tileset bar:
  one table listing every routing override, custom palette, and tileset build
  (`mc_overrides.enumerate_overrides`), with multi-select delete, Save (both
  files, truncation-guarded), and Reload. `repair_custom_palettes`,
  `delete_cpk_to_mc_override`, `delete_override_row` helpers added.


### Changed
- **Android-Export "Mass convert tilesets" now uses the SpriteConverter preview's
  exact rendering path.** Extracted the preview logic into a shared
  `mobile_tile_to_android.render_tileset_variant()`; both `_render_tileset_preview`
  and the batch mass-convert call it, so the exported `mc{id}_{var}.png` are
  pixel-identical to the preview pane (variant 0 convert, variant>0 verbatim +
  palette-swap all unified). Verified byte-identical on mc9 (variant 0, variant 1
  verbatim + swap). Saved builds still take precedence via `produce_build_tile`.


## [0.8.0] - 2026-06-15

### Fixed
- **2-state door sheets (fldchr8/62/63/97) drew their whole sheet.** They are
  closed-front | open-side state pairs (32×64 each) that touch with no gutter, so
  gutter-detection tagged them `static`. Now forced to `grid` 2×1 showing frame 0
  (closed). Added an `anim` flag to the table + an `isObject` tri-state in `FSG2`
  (0 not-object / 1 object-frame-0 / 2 object-loops): door/chest/prop **state**
  sheets hold frame 0, only an explicit ambient-effect allow-list (fire/flames
  85/92/93/94/206) loops — so doors no longer flicker open/closed. Non-looping
  object frames are baked **content-tight** so they stand on their tile (the door
  cell had ~17px of empty padding below the art).
- **Multifile sibling files are PALETTE variants, not animation frames** — cycling
  them flickered the palette (same trap as the monster recolours). Multifile objects
  now show ONE static variant (the placement `var` selects the file); nothing in the
  multifile path animates. fldchr77 (airship) `_0` is a 3×2 grid of 6 vehicle views —
  sliced to show one static front view instead of the whole atlas. fldchr77 is now a **directional vehicle** (`directional` mode): its
  `_0` cells are down(col0)/up(col2)/side(col1) views, so the airship faces its
  movement direction (left = side, right = side flipped) instead of being stuck
  on the down view; each direction has 2 propeller frames that cycle (~5fps).
- **Whole-object anchor restored from the field_anm part offset.** The naive
  centre-bottom anchor mis-placed large objects (the 96×96 tree sat 32px too far
  left). The classifier pairs each multifile sheet to the field_anm entry whose
  frame size + count match and bakes that entry's authored part offset (tree → entry
  9, `(-16,-96)`); the engine draws every object at `(tile-centre+px, tile-bottom+py)`.
  Strict match (size ±2, count ±1), centre-bottom fallback.

### Added
- **Per-sheet field-sprite classification table** (`ffd/animation/sheet_anim.py`
  + `data/sheet_anim.json`): every `fldchrN` sheet (218 total) is classified by
  its own pixels into `char` (256×512 walk atlas → field_anm entry 1), `static`
  (one whole image), `grid` (a single PNG packed with N frames; uniform
  film-strips *and* the two irregular effect atlases 93/94 with explicit boxes),
  `multifile` (frames ship as separate `fldchrN_K.png`), `battlechar` (fldchr30–49,
  the btlanm_sp entry-0 48×48 battle template — excluded from field objects), and
  `special` (number font 178 / palette 225 / debug 203). Deterministic generator,
  Pillow+numpy only; regenerate with `python -m ffd.animation.sheet_anim <proper_obb>`.
- `sprite_grid.seed_geo_from_table()` — the Animation tab now seeds object geometry
  from the per-sheet table (the same source the baker keys off), replacing the old
  per-field_anm-entry seed.

### Changed
- **`_bake_sprite_geo` now keys geometry by sprite img id from `sheet_anim.json`,
  not by field_anm entry index.** There are ~218 sheets but only ~63 field_anm
  entries, so the old entry-indexed seed mis-keyed and mis-aligned every
  non-character object. Output is the new `spritegeo.bin` **`FSG2`** format
  (per sprite: mode, isObject, anchor px/py, frame count, per-frame rects); the
  legacy `sprite_grid.json` overrides still merge on top. Requires an FFSmith
  rebuild + re-bake (engine FSG2 reader added in Engine 0.1.x).


## [0.7.30] - 2026-06-15

### Added

- **Monster battle sprites baked.** `ffsmith_bake.py` bakes one static image per
  `(group, variant)` to `tex/mon{group}_{variant}.tex`, where **group = BE-u16
  `body[56..57]`** and **variant = `body[58]`** (`SetBtlEnemyModel` `mon%d_%d`;
  `LoadMonsterData` packs `body[54..63]` -> in-mem `+0x44..+0x4c`). The `mon{N}_{M}.png`
  files are distinct monsters/recolours (same silhouette, different palette), NOT
  animation frames. `FMN2` record gains `group u16 + variant u8`; `decode_monster_body`
  exposes `sprite_group`/`sprite_variant`. *(`body[0]` is NOT the sprite -- it increments
  per monster; the FMN2 `level`/enemy-A still reads it, a separate latent mislabel.)*

## [0.7.29] - 2026-06-14

### Fixed

- **chara_set default equipment was reading the ability list, not equipment.**
  The 5x BE-u16 block at body offset 12 (previously mislabelled `f181`) is the real
  equipment -- R.Hand / L.Hand / Head / Body / Accessory -- and the 6x BE-u16 block
  at offset 23 is the starting **ability** list. `characters/parser.py` now returns
  the correct `equipment` (and exposes `abilities`). Confirmed against
  `GameClass::ReadStartData` (libjniproxy 151839-151899): e.g. Aigis = Iron Sword /
  Bronze Shield / Bronze Helm / Bronze Armor; Gawain = Galatine / Knight's Shield /
  Helm / Armor / Gauntlet. (Fixes weapons appearing in head/off-hand slots in
  FFSmith.)
- **Restored `items/parser.py`** which was truncated on disk (86 lines, missing
  `decode_item_body`), breaking the `ffd.items` package import and the bake.

## [0.7.28] - 2026-06-14

### Added

- **Per-level base-stat baked into FLVL** (`ffd/android_export/ffsmith_bake.py`).
  boot section 8 level rows carry a base-stat byte at `[L*9+6]`; the FLVL
  `levels.bin` now appends a back-tolerant `u16 n_stat` + n x u16 trailer after
  the HP/MP block. This is the input FFSmith needs to derive the five attributes.
- **`ffd/jobs/derive.py`** -- faithful Toolkit reproduction of
  `GameClass::SetJobStatus` (libjniproxy.so_new.c 152644-152705): each attribute
  `= max(1, base_stat[level] * job_stat% / 100) + equip`, HP/MP via body[9]/[10]%.
  Decoded with the FF5-PC decompile (`SetMemberStatus` `FUN_00468490`) as a
  sanctioned 2nd ground-truth; libjniproxy stays primary. Validated against
  canonical bases (Sol L3 70/23, Aigis L10 199/51) and the archetype job %s.

### Changed

- `jobs/parser.py` docs note that body[11..15] (STR/SPD/VIT/INT/MND %) all scale
  the single section-8 base-stat byte -- there is no separate per-character base
  attribute in the derivation.

## [0.7.27] - 2026-06-13

### Added

- **Magic body (54 B) decoded — real spell table replaces the hardcoded
  11-spell list** (`ffd/abilities/parser.py::decode_magic_body`). Offsets traced
  from `GameClass::LoadMagicData` (libjniproxy.so_new.c @150182) and confirmed
  in the battle consumers: `mp_cost` = body[7] (`GetMagicUseLostValue` @90534),
  `power` = body[19] and `effect_cat` = body[16] (`CalcMagicDmg` @93078,
  `SetMagicStatus` @95336), `formula` = body[18], `element` = body[31]
  (`CalcElementPoint`), `school` = body[0]. Validated against canonical FF
  values across the whole table (Fire/Fira/Firaga = 5/10/32 MP, pow 14/40/90;
  Cure->Curaga heal tiers; correct elements/summons). The FFSmith bake now emits
  **251 real damage/heal spells** (was 11 approximations); status/buff spells
  (effect_cat 5-8) are skipped until the engine has a status system.
- **Per-job HP%/MP%/stat% growth multipliers decoded**
  (`ffd/jobs/parser.py::decode_job_body`). From `GameClass::SetJobStatus`
  (@152572): `maxHP = base_hp[level] * jobBody[9] / 100`, `maxMP` via body[10],
  stats via body[11..15] (STR/SPD/VIT/INT/MND). Validated by archetype
  (Monk 142% HP, Black Mage 143% MP / 71 INT, Summoner 67% HP / 150% MP,
  Warrior 138% HP / 33% MP). Baked to the new `data/jobs.bin` (FJOB).

### Changed

- **Item equip stats now read from the body, not the description text.** The
  FFSmith bake previously regex-scraped "ATK n"/"DEF n" out of the localized
  description; it now uses the verified `body[32]` primary stat (weapon ATK /
  armor DEF, keyed by `item_type`) decoded in
  `ffd/items/parser.py::decode_item_body`. Verified against the descriptions:
  206/209 weapons + 164/167 armor match exactly — the few mismatches are stale
  flavour text, so the body field is *more* accurate than the old regex.
- **`decode_item_body` field map corrected**: `price` is BE `body[1..4]` (the
  old `price@2` was wrong; body[1] is the always-0 high byte previously
  mislabelled `equip_type`); added verified `primary_stat`, `accuracy`,
  `use_category`. `attack`/`defense` are surfaced from `primary_stat` by category.

## [0.7.26] - 2026-06-10

### Added

- **Android battle formations decoded + baked** (`ffd/formats/form_bin.py::
  parse_form_bin_android`, from `BattleClass::LoadFormation` c:103535). Android
  `form.bin` = u32-LE per-story-bank TOC, BE u16 record offsets, records =
  no_escape + battle-script id (bsc.dat) + up to 8 enemy slots of
  **(enemy_id i16, x i16, y i16, flags u8)** + party-entry overrides. Verified:
  16 banks, 1,887 formations, 5,259 enemy refs all within the 645-monster
  table; bank-0 formation 1 = Goblin x2, formation 150 = the no-escape
  prologue boss (enemy 48 "???", bsc 1000). Baked as `data/encounters.bin`
  (`FENC`) by `--bake-ffsmith`.
- **Per-map random-encounter areas decoded + baked** (LoadMapInfo tail ->
  `FieldClass::LoadEncountData` c:119075): after the overhead threshold, 3
  bool bytes then u8 n x 7-byte areas (formation-set id u16-BE, rate u8,
  x/y/w/h rect). `parse_android_map_engine` now returns `encount_areas`;
  the map format bumps to **FFM5** carrying them (901 of 1,679 maps have
  areas; 8,154 total). **Rebuild FFSmith before rebaking.**
- **Real monster combat stats baked** (`GameClass::LoadMonsterData` c:151254 +
  `SetBtlEnemyParam` c:88427): level = body[0], HP = BE u32 @ body[2]
  (enemy MP = HP/8), weapon-attack = body[15], DEF = body[18], MDEF =
  body[19], evade = body[20], magic-evade = body[21], attack-stat range =
  body[24..25]; the enemy's attack STAT is its LEVEL. `monsters.bin` bumps
  to **FMN2** (+5 bytes/record), replacing the old `stat_b`/`stat_c` guesses
  (`stat_b` was in fact body[15]; `stat_c` was NOT the real DEF).

- **Living documentation tree (`docs/`)** from the 2026-06-10 repository audit:
  `architecture/` (toolkit status report, authoritative baked-bundle format
  spec, repository relationships), `formats/` (maps, tilesets, sprites,
  animations, events, text, audio, saves, battles, ai, jobs, items, effects —
  each with HIGH/MEDIUM/LOW confidence labels and decompilation citations),
  `reverse_engineering/` (discoveries log, unresolved questions, assumptions,
  confidence matrix, contradiction report), `development/` (roadmap, technical
  debt, refactoring candidates, testing strategy). A matching tree was added
  under `Engine/docs/` (engine repo, versioned separately).

### Changed

- `0x50 ScriptEncount` operands documented from `FieldClass::ScriptEncount`
  (c:120371): seven (indirect-flag u8, BE u16) pairs = formation, battle-bg
  id+variant, battle-condition 1-3, BGM, BGM-compare, behavior flags. Battle
  results reach scripts via `GetReference` target 8 (`GetReferenceBattle`,
  type 3: 1 = won, 2 = escaped).

### Fixed

- README: GUI tab count corrected 18 → 20 (Android Export and Comparison tabs
  were missing from the list); Monsters-tab description corrected from the
  stale "Mobile §12 (fallback §16)" claim to the real §8 source; added a
  pointer to the new `docs/` tree. Documentation-only — no version bump.

## [0.7.25] - 2026-06-10

### Added

- **FFM4 map format.** The map header now bakes the **default spawn**
  (`FieldClass+0xdc48..54` — used when `SetMapChange` gets layer −1, i.e. the
  New Game path; verified m0→(1,1), m500→(33,33), m501→(6,10)), and each event
  carries its **event id** (u16) and **trigger rect** w/h (header bytes 4/5 —
  `CheckRangeEvent`: boots 6/7/8 fire while the player is inside
  [x,x+w)×[y,y+h)).
- **Common-event pool baked** (`data/common_events.ffmap`). Map 10000 (named by
  `field_constant.dat` @0x8d, `FieldClass::LoadCommonEvent`; byte-identical in
  all 15 groups) holds the 26 shared routines: 0x104 move-map, 0x103 spawn,
  0x101 chapter change → prologue battle, 0x107 system-flag reset, 0x114-0x116
  party management, 0x117 full heal…
- `parse_android_map_engine` now returns `spawn_layer/x/y/dir`.

### Changed

- **`0x66` is `CallEvent(id, start block)`** — not "SetEntityAction". The old
  "action byte 0x04 = warp" empiric worked because id 0x104 *is* the common
  move-map routine. The disassembler now names and decodes it.
- **`0x41 MapChange` operands corrected**: the five BE words are
  map, **layer**, x, y, dir (`SetMapChangeSelect`) — x/y were previously
  off by one slot.
- `0x01 ScriptSentence` (cinematic positioned text) annotated with its msg id —
  the opening narration ("In an age long past…") uses it.

## [0.7.24] - 2026-06-10

### Added

- **Scenario/start table decoded** (`ffd/boot/scenario.py`). `boot_data.dat`
  section 1 = `GameClass::LoadScenarioData`: 16 chapter records (Shift-JIS
  titles 序章/暁の章…) each carrying the chapter's start map id + spawn x/y +
  `BeforeStory` id. Retail New Game = record 0 → map 0 @(0,0); `e3_param.dat`
  turned out to be the E3 trade-show demo start (`g_IsE3Mode`), not retail.
  The baker now writes `data/start.bin` (`FSTR`) so FFSmith's New Game lands
  on the real opening map.
- **FFM3 map format: per-event appear conditions.** `--bake-ffsmith` now
  bakes the 31-byte `CheckEventAppear` block (event header bytes 9..0x27):
  6 slots — flag, flag, variable, item, member, timer. This is how the engine
  decides which NPCs/doors exist for the current story state (verified on
  m501's two stacked doors: global flag5 bit 10 clear → town map 500, set →
  dark-world map 1700). Loader stays backward-compatible with FFM2.

### Changed

- **Event-script disassembler: real branch semantics** (`ffd/events/opcodes.py`),
  RE'd from `FieldClass::MoveScript`/`ScriptIf`/`MoveEventScript`:
  `0x3d ScriptIf` is an *if-NOT-goto* — operands are two GetReference refs
  (flag/var/immediate/…), a comparison op and a target *script-block* index,
  jumping when the condition fails; `0x3f`/`0x40` jump to block indices;
  `0x41 MapChange` takes five BE *words* (map,x,y,dir,sub) with a per-operand
  variable-indirection mask (all 15 real uses are fully indirect);
  `0x3c MultiChoiceDialog` lists (value → target-block) choice pairs;
  `0x03/0x04` descriptions now name the real calc-op/flag-bank semantics.
  Disassembly annotates all of these inline (`ifnot flag(0,5,10) == 1 -> block 4`).

## [0.7.23] - 2026-06-09

### Added

- **Audio baking for FFSmith (M8).** `--bake-ffsmith` now bundles the Android
  game's music + sound effects so the engine isn't silent. `_bake_audio`
  transcodes the OGG banks (bank 0 = BGM, bank 2 = SFX) to **IMA-ADPCM WAV**
  (~2x the OGG, vs ~9x for raw PCM) under `<bundle>/audio/snd{0,2}_{id}.wav` via
  ffmpeg, and writes `data/audio.bin` (`FAUD`: the per-BGM loop-flag table from
  `bgm_loop.dat`). IMA-ADPCM WAV is decoded natively by SDL2's `SDL_LoadWAV`, so
  the engine needs no Ogg decoder and no new dependency. **Requires ffmpeg on
  PATH at bake time**; without it audio is skipped with a warning (the rest of
  the bake still succeeds).
- **Per-map BGM in `.ffmap`.** `parse_android_map_engine` now also returns
  `field_bgm` / `battle_bgm` / `battle_bg` / `encount_ratio` — the 7 u8 map-header
  fields decoded from `FieldClass::LoadMapInfo` (the baker already read past
  them). `field_bgm` + `battle_bgm` are packed into the `.ffmap` reserved u32
  (with the overhead threshold) so the engine plays the right track per map.

## [0.7.22] - 2026-06-09

### Added

- **Animation tab: object-override authoring panel** (Android source). Marks a field_anm sprite as
  an OBJECT so FFSmith draws its real frame rect at a tile-relative anchor instead of the 48x48
  character grid, with a live **tile-aligned preview** (shows exactly where FFSmith lands the frame:
  `dst = tile/2+px, tile+py`). Controls: `isObject` toggle, frame `x/y/w/h`, anchor `px/py`,
  *Seed from field_anm*, *Use selected frame*, *Save*, *Remove*, and a file picker. Writes the
  `sprite_grid.json` the FFSmith baker already merges (`_bake_sprite_geo`) — the manual-annotation
  path for the chest/door/crystal sprites that 0.7.21 stopped auto-classifying.
- **`ffd/animation/sprite_grid.py`** — GUI-free helpers shared by the panel and (mirrored in) the
  baker: `seed_geo_from_fa_entry`, `object_dest_rect`, `default_override_path`,
  `load/save/remove_overrides`, `render_tile_preview`. Unit-tested headlessly (seed parity with the
  baker, FFSmith placement math, JSON round-trip, preview compose).

## [0.7.21] - 2026-06-08

### Fixed

- **spritegeo.bin no longer auto-classifies sprites as objects.** The 0.7.20 heuristics (frame
  size, then walk-cycle presence) misclassified **static NPCs** (villagers/guards who don't walk)
  as objects, so FFSmith drew them with a partial frame (squashed). Now every sprite defaults to
  `isObject=0` (the known-good 48x48 character grid); object marking is purely the manual
  `sprite_grid.json` override. The field_anm frame/anchor is still seeded so an override that sets
  `isObject:1` reuses the decoded geometry.

### Added

- **Bake per-sprite field-anim geometry (`data/spritegeo.bin`).** From `field_anm.dat`: each sprite's
  default frame rect {x,y,w,h} + part offset (anchor) + an isObject flag. Lets FFSmith draw object
  sprites (doors/crystals/chests) with their REAL frame/anchor instead of the hardcoded 48x48
  character grid (each field_anm entry has its own size: chars 48x48/32x48, objects 16x16/20x24/32x16).
  An optional `sprite_grid.json` override (to be authored in the Animation tab) is merged over the seed.

### Added

- **Bake each character's field-sprite (CHPK) id into `data/chars.bin`.** From `chara_set` f186
  (the CHPK entry, e.g. Sol = 13). Lets FFSmith pick the lead character's real field sprite for
  New Game instead of auto-detecting the first map event (which could be a door).

### Added

- **Bake the New Game intro strings (`data/intro.bin`).** The prologue text crawl ("In an age
  long past... the Avalonian Empire...") and the "Prologue" chapter label, extracted by content
  from `msg0.msd` (the per-message slot index drifts, so we match on text rather than offset).
  Feeds FFSmith's New Game intro cinematics.

### Added

- **Bake monster EXP/gil rewards + a level table for FFSmith's battle loop.** `monsters.bin`
  records gain `exp` + `gil` (u32 each), decoded as BE u32 at monster body[6]/body[10] (verified:
  Goblin 10/3, Hornet 9/2 -- the prior "13367" was a wrong offset; AP at body[14] left for later).
  New `data/levels.bin` (`FLVL`): the EXP-threshold curve (`LevelUp` reads BE u32 @ section-8
  `[0x10 + 9*i]` -> 45/97/173/261...) plus per-level HP/MP growth (section-8 `[L*9+2]`/`[+4]`),
  so the engine can map EXP->level and recompute max HP/MP on level-up.

### Added

- **Bake the overhead-layer threshold (`FieldClass+0xdc2c`) into each `.ffmap`.**
  `parse_android_map_engine` now reads the threshold byte (10 bytes after slot1's
  mc/variant: has_far + far params + has_BG + BG params + BG shorts, none of which
  consume the stream), stored in the previously-reserved FFM2 u32. Layers with index
  > threshold are overhead (drawn above characters). FFSmith uses it for exact
  ground/overhead split instead of assuming threshold 0. Distribution across 1679
  maps: 1456 at 0, 220 at 1, 3 at 2.

### Added

- **Bake chip floor-attribute table (`data/chipfloor.bin`).** `ffd/maps/capk.py::parse_capk_floor`
  decodes the 6-bit floor-attribute enum `(A >> 18) & 0x3f` from each chip record; bit `0x10`
  = **damage floor** (`FieldClass::GetFloorAttributeOfChara`/`IsDamagedFloor`). Baked as `FCFL`
  (mc -> [(inner, floor_attr)]). Verified: the damage value 0x12 appears on 47 chips, all in
  tileset mc63. Lets FFSmith hurt the (persistent) party on lava/poison floors.

### Added

- **Bake chip-animation table (`data/chipanim.bin`).** New `ffd/maps/capk.py::parse_capk_anim`
  decodes per-tileset animated chips from `capk.dat` (in the 7-byte record's u32-BE word A:
  bit 8 = animated, bits 9-10 = type [0 loop / 1 ping-pong], bits 11-14 = frame count,
  bits 15-17 = speed). The baker writes `FCAN` (mc -> animated inner chips); FFSmith cycles
  `base..base+frames-1` to animate water/torches. Verified: 1136 animated chips (all 3-frame),
  22,307 animated cells on the overworld.

### Added

- **Bake item category (`item_type`) into `data/items.bin`.** Each item record now carries a
  trailing `u8` item_type (body offset 0): 0 = consumable/key item, 1-15 = weapon classes
  (knife/sword/katana/spear/axe/claw/staff/rod/bow/harp/whip/throwing/shuriken), 16 = shield,
  17-19 = head, 20-22 = body, 23 = hands/accessory. This lets FFSmith match equipment to the
  correct slot by category (shield → off-hand, hat → head, def-less accessories now equippable)
  instead of the prior atk/def heuristic. Note: `equip_type` (body offset 1) is always 0 and is
  NOT the slot discriminator. `data/items.bin` format is now `... atk:u16 def:u16 item_type:u8`.

### Fixed

- **Baker no longer aborts on a truncated source tileset.** `_load_tex_rgba` now tolerates a
  corrupt/incomplete `mc*.png` (loads the partial image and warns, e.g. `mc34_0.png`,
  `mc60_0.png` in the current extraction) instead of raising `OSError` and killing the whole
  `--bake-ffsmith` run.

## [0.7.12] - 2026-06-03

### Added

- **Bake weapon ATK / armor DEF (`data/items.bin`).** Parsed from the item descriptions
  ("ATK 7", "DEF 2") so FFSmith's damage formula has real weapon power (Knife 7, Orichalcum
  23, Graham's Sword 47, Masamune 100) and armor defense. Feeds the exact `CalcPhysicAttackDmg`
  core (W=weapon, A=STR, L=level, D=defense).

## [0.7.11] - 2026-06-03

### Added

- **Bake a castable spell table for FFSmith (`data/spells.bin`).** 11 real spells from the
  `system_message` Magic table — heals (Cure / Cura / Curaja) and damage (Fire / Blizzard /
  Thunder / Fira / Holy / Bio) — with effect type read from the descriptions. MP cost + power
  are tier approximations (boot has no clean magic-body section). Powers FFSmith's battle
  Magic command (INT-scaled damage / MND-scaled heals, gated by MP).

## [0.7.10] - 2026-06-03

### Added

- **Decoded HP/MP growth table + baked real maxHP/maxMP.** Located the level-growth table
  (boot_data §8 -> engine `GameClass+0x213f8`; 9-byte/level entries, HPbase u16-BE @+2,
  MPbase @+4) by tracing `GameClass::SetJobStatus` (maxHP = base[level] x jobHP%/100 + attr).
  `_bake_menu_data` computes per-character `maxHP/maxMP = base[level]` (job% defaulted to 100 -
  the level curve dominates) into `data/chars.bin`. E.g. Sol L3 -> HP 70 / MP 23; Aigis L10 ->
  HP 199 / MP 51.

## [0.7.9] - 2026-06-03

### Added

- **Decoded character base stats (`chara_set.dat`).** Reverse-engineered the per-character
  record layout from the engine's `GameClass::ReadStartData` + `MEMBER_STATUS` (job @+0x34,
  exp @+0x38 -> level via a 98-entry table, attributes @+0x40..): each record stores **JOB,
  LEVEL, and 7 attribute bytes** after the name. The 5 named attributes (labels from
  `system_message` §3) are **STR, SPD, VIT, INT, MND**; archetype correlation confirms the
  mapping (fighters Sol/Glaive STR 20/30 & SPD 0-5; agile Sarah/Alba STR ~0-2 & SPD 14-15).
  `parse_chara_set_*` now exposes `job/level/str/spd/vit/int/mnd` and `_bake_menu_data` writes
  them to `data/chars.bin` for FFSmith's Status page + STR-based battle damage. (HP/MP remain
  engine-computed via `SetJobStatus` — not yet replicated.)

## [0.7.8] - 2026-06-03

### Added

- **Bake battle data for FFSmith.** `_bake_menu_data` now also emits `data/monsters.bin`
  (monster id -> English name + HP / attack / defense / level, from `boot_data` §9
  `parse_monsters_android` + `decode_monster_body`; 571 monsters), and `_bake_ui` bakes
  `ui/btlbg.tex` (battle background from `btlbg0_0.png`). Powers FFSmith's M6 battle.

## [0.7.7] - 2026-06-03

### Added

- **Bake menu data for FFSmith (`_bake_menu_data`).** Emits `data/items.bin` (item id
  -> English name + description, from `system_message.msd` Item section + `boot_data` §5
  `parse_items_android`) and `data/chars.bin` (character id -> English name + 6 equipment
  item-ids, from `chara_set.dat` `parse_chara_set_android`). Item descriptions already
  embed stats ("ATK 7", "Restores 100 HP"). Powers the engine's M5 Item / Equip / Status
  menu pages. Manifest gains `menu_data` counts.

## [0.7.6] - 2026-06-03

### Added

- **Bake UI images for FFSmith (`_bake_ui`).** The baker emits `ui/title.tex` (from
  `TitleLogo.png`) so the engine can render a real title screen for the M4 state
  machine. Manifest gains a `ui` list.

## [0.7.5] - 2026-06-03

### Fixed

- **Correct field-dialogue source — per-area `msg{N}.msd` banks.** 0.7.4 baked text
  from `system_message.msd` section 4, a coincidentally-coherent but **wrong** source.
  Field dialogue is per-area: the engine loads `msg{N}.msd` (`GameClass::ReadStoryMessageData`
  -> `SetMessageList` -> `FieldClass+0x380`), N = the area bank. Maps map 1:1 to the 16
  banks by **group**, so the baker now emits `text/msg{group}.bin` per group and the engine
  picks the bank by map group. msg-file format corrected: `u16-BE count`, then messages x
  6 languages x 2 slots (dialogue text + speaker name), each `u16-BE len + UTF-8 + NUL`;
  **English text = index `msg*12 + 2`**. Verified: m501 NPC msg 170 = "Hey, ..." (was the
  wrong "...Barbara!"); msg 847 (out of §4's range) now resolves. Bank = group is a static
  stand-in for the engine's story-state bank (`GameClass+0x19fe0`); light/dark story-variant
  banks may need the M4 state machine.

## [0.7.4] - 2026-06-03

### Added

- **Field dialogue text + font baking for FFSmith (`android_export/ffsmith_bake.py`).**
  The baker now emits `text/messages.bin` (msg_id -> English string) and a bitmap-font
  atlas (`text/font.tex` + `text/font.meta`). Field scenario text is decoded from
  `system_message.msd` — 6-language-interleaved records, **English = slot 1** — matching
  the engine's `GetMessageData`, which indexes the active language's array directly by
  msg_id. `<chaN>` party-name placeholders normalize to "Hero". Font atlas is
  DejaVuSansMono (ASCII 32-126, 8x14 cells). Section 4 is the scenario bank for the
  early maps (m500/m501); per-chapter bank selection is a follow-up.

## [0.7.3] - 2026-06-03

### Added

- **Event warp extraction (`events/android.py` `event_warp()`).** Decodes a
  field event's door / map-edge warp destination from its scripts: `0x6B`
  BulkSetVars with `sub==2` sets the script-variable bank (var0 = dest map,
  var2 = x, var3 = y, var4 = facing) and `0x66` SetEntityAction with action
  byte `0x04` executes the move-map (action `0x03` = NPC spawn); `0x41`
  MapChange is the direct form used by connection maps. Validated across the
  Android data — 4507/4514 such records resolve to an in-bounds destination
  map. The multi-event disassembler now annotates each warp event with
  `>> WARP -> map M @(x,y) dir d`. (Shared decode with the FFSmith engine.)

### Changed

- **Opcode descriptions** for `0x66` SetEntityAction (action-byte semantics) and
  `0x6b` BulkSetVars (sub-bank + warp idiom) sharpened to match the decode.

## [0.7.2] - 2026-06-02

### Fixed

- **Animation tab — correct field walk cycles.** The walk preview was driven
  by `field_anm`'s decoded `sub_anims`, which do NOT map to the cardinal walk
  directions (they mix part-composition frames). New `field_walk_entries()`
  (`animation/parser.py`) defines the canonical field-character walk — 48×48
  cells, origin (1,1), pitch 50; **rows = facing** (Down/Up/Left), **cols =
  frame** (idle/walkA/walkB), **Right = Left flipped** — confirmed against
  fldchr1. `AnimationTab` now lists Walk Down/Up/Left/Right (+ idles) first and
  honors per-frame `flip_h`. Matches the FFSmith engine's sprite renderer.

## [0.7.1] - 2026-06-02

### Added

- **Field-character sprite baking.** `--bake-ffsmith` now bakes the
  `fldchr{img}_{var}.png` field-character sheets referenced by a map's NPC
  events into `sprites/*.tex` (raw RGBA) -- so FFSmith draws real NPC/player
  sprites instead of markers. `chara_img` maps directly to the `fldchr` id.
  First cut renders the standing (top-left) frame feet-aligned; per-facing +
  walk animation from `field_anm` is the next step.

## [0.7.0] - 2026-06-01

### Added

- **Event data baking (NPCs / triggers / scripts) -- map format FFM2.** The
  `--bake-ffsmith` baker now parses each map chunk's event pack
  (`parse_android_event_pack`) and bakes structured events into the map: per
  event the tile position (header[2]/[3]), type (header[7]), boot condition
  (header[8]), chara sprite id/variant, and the length-split bytecode script
  blocks. This drives FFSmith's event-script VM (talk-to-NPC + dialogue now;
  step-on triggers + warps next). Verified on `g0_p0_m501`: 7 events; the NPC
  at (4,6) yields dialogue messages 170-175.

## [0.6.0] - 2026-06-01

### Added

- **Chip-attribute collision (`capk.dat`) + passability baking.** New
  `ffd/maps/capk.py` (`parse_capk`) decodes `capk.dat`, the per-tileset chip
  attribute file: little-endian u32 TOC where `section(mc_id) = TOC[mc_id+1]`;
  each section is a u16-BE count then 7-byte chip records (u32-BE `A` + u24-BE
  `B`); `A & 0x0F` is the 4-direction passability mask (0 = solid). Decoded
  from `FieldClass::LoadChipAttribute` + `CheckMovePass` in libjniproxy.so.
  The `--bake-ffsmith` baker now emits map format **FFM1** with a per-cell
  pass-nibble grid, giving the FFSmith engine real wall/object collision.
  Verified on `g0_p0_m501`: solid cells overlay exactly on walls, furniture
  and room dividers; floors and rugs stay walkable.

## [0.5.0] - 2026-06-01

### Added

- **FFSmith engine asset baker (`--bake-ffsmith`)**: new
  `ffd/android_export/ffsmith_bake.py` emits an asset bundle consumed directly
  by the companion clean-room C++ engine **FFSmith** (`../Engine`). Output:
  `manifest.json`, `maps/g{G}_p{P}_m{M}.ffmap` (flat little-endian map: dims,
  layer tile-words, engine-resolved mc slot0/slot1, raw event region), and
  `tex/mc{N}_{V}.tex` (raw-RGBA `FTEX` tilesheets). Maps come from
  `parse_android_map_chunk` + `parse_android_map_engine`; tilesheets are
  decoded from the OBB's `mc*.png`. CLI:
  `--bake-ffsmith <out_dir> [--obb PATH | --proper DIR] [--limit N] [--only KEY]`.
- The Toolkit is now the single source of truth for the engine's content
  pipeline: FFSmith's renderer mirrors `ExtractTab._render_android_map`
  (slot dispatch on the tile-word high byte, zero-skip on `0x0000`,
  `TS = 32 if sheet width >= 512 else 16`, PIL `div255` alpha rounding).
  Verified **byte-identical** (100.0% exact pixels, max channel diff 0)
  against the toolkit render on `g0_p0_m101` (1 layer) and `g0_p0_m501`
  (2 layers, dual slot).

## [0.4.1] - 2026-06-01

### Changed

- **Extract tab -- *Audio: MFi/MLD from snd.dat* now covers Android too**:
  the `audio_snd` extractor previously walked only the Mobile chapter
  scratchpads (`find_in_sp_any_chapter`). It now also extracts the Android
  `.obb`'s `snd.dat` -- the identical MFi container -- into an
  `audio/android/` subfolder, using the same bank-aware `role_index.ext`
  naming. The option label becomes "Audio: MFi/MLD from snd.dat
  (Mobile + Android)" and its output subfolder moves from
  `audio/mobile/<chapter>` to `audio/<chapter>` (+ `audio/android`).
  Verified headless: 576 Mobile (5 chapters) + 111 Android melodies, every
  `.mld` byte-exact.

## [0.4.0] - 2026-06-01

### Fixed

- **Mobile/Android audio extraction (`music/parser.py` -- `parse_snd`)**:
  the parser assumed `snd.dat` was a stream of *gzip-wrapped* melodies and
  scanned for the `1f 8b` magic, so on the real (uncompressed) files it
  returned **zero** tracks -- audio extraction silently produced nothing.
  `parse_snd` now decodes the actual container: three big-endian sound
  banks, each a `u16` count followed by a `u32` offset table, yielding one
  entry per non-empty melody. Verified against all five Mobile chapter
  `snd.dat` files (111-118 melodies each) and the Android `proper_obb`
  copy; every blob is MFi (`melo...`) and every raw `.mld` slice
  round-trips byte-exact.

### Added

- **`SndEntry` / `BANK_ROLES` (`music/parser.py`)**: `parse_snd` now returns
  a list of `SndEntry(bank, bank_role, index, fmt, ext, data)` namedtuples.
  Each entry keeps its *original* slot index within the bank (empty slots
  counted) so it matches the engine's sound id, and detects the blob format
  from its magic (MFi `.mld` / SMF `.mid` / SMAF `.mmf`). Re-exported from
  `ffd.music` and `ffd_toolkit`.
- **Music tab -- full melody extraction + batch export**: lists every
  `snd.dat` melody across all loaded Mobile chapters and (for Android) the
  melodies inside the `.obb`'s `snd.dat` *plus* any loose streamed audio
  (`ogg`/`mp3`/...). Adds an **Export all...** button (dumps every listed
  track with a `chapter__role_index.mld` name) alongside per-track
  **Save**/**Open**.
- **Deferred `.mid` hook**: an **Export .mid** button is present but disabled
  -- these melodies are MFi **v5**, whose per-`trac` event stream is not yet
  decoded, so no fake MIDI is emitted. The container/header/`trac` layout is
  documented in `music/parser.py` for the future converter.

### Changed

- **Extract tab audio dump (`files_io/extract_tab.py`)**: the *audio
  (snd.dat)* extractor now names files `role_index.ext` (e.g. `bgm_024.mld`,
  `sfx_012.mld`) per bank instead of a single running `track_NNN.mld`,
  matching the new bank-aware parser.

## [0.3.0] - 2026-05-31

### Added

- **Independent cpk/mc selection (`SpriteConverterTab`, Tilesets mode)**:
  a new **Link auto-match** checkbox (default on) in the tileset action
  bar. While ticked, picking a Mobile cpk auto-selects the matching
  Android mc (and vice-versa) via `cpk_to_mc` as before; unticking it
  guards both `_auto_match_android_tileset` and `_auto_match_mobile_tileset`
  so cpk and mc can be chosen completely independently.
- **Mobile→Android colour picking in the custom-palette editor**: the
  dialog gains a **Pick: Mobile→Android** mode. Click a colour in the
  Mobile pane to select the palette index that produced it, then click the
  Android pane to assign the replacement RGB. Supplements (does not
  replace) the existing swatch grid, **Pick from Android**, colour
  chooser, and reset-to-native controls.
- **Tileset *builds* — manual edits now reach Maps + exports**: a new
  **Save tileset build** button (and an automatic bind on custom-palette
  save) records the current palette (native or custom), `cell_map`
  remaps, force-Android cells, and the fill-from-Android flag as a
  *build* bound to `(cpk_entry, variant)` in `data/custom_palettes.json`
  (under a new `builds` key). Builds are resolved **chapter-agnostically**:
  when several chapters carry a build for the same `(cpk, variant)` the
  highest-numbered chapter wins (treated as most up-to-date). New
  `ffd.maps.mc_overrides` helpers: `set_tileset_build`, `get_tileset_build`,
  `resolve_tileset_build`, `list_tileset_builds`, `bound_variants_for_cpk`,
  `delete_tileset_build`. New shared producer
  `ffd.sprites.mobile_tile_to_android.produce_build_tile` renders a cpk
  through a resolved build (palette + cells), normalising to a uniform
  512×512 (32px-tile) sheet.
- **Maps "Android, mobile tilesets" view honours builds**: all four
  resolver tiers in `_collect_android_with_mobile_tilesets` now route
  through `produce_build_tile`, so manual palette/cell edits appear in the
  live preview — on top of the routing overrides (`cpk_to_mc_overrides.json`)
  that already fed it via `cpk_to_mc_inverse()`. Sheets are normalised to
  512px so the renderer never mixes 16px/32px tiles across a map's two
  slots (verified byte-identical to a plain 2× nearest-neighbour upscale,
  so tile addressing is unchanged).
- **Extracted Mobile-tileset maps + mass-convert honour builds**:
  `ExtractTab._make_mobile_ts_cache_for_extract` (used by *Extract maps,
  mobile tilesets*) routes through the same build-aware producer, and the
  *Mass convert tilesets* sub-tab applies a build for `(cpk, variant)`
  when emitting each variant and additionally emits any user-built
  variant the OBB never shipped (e.g. a hand-authored `mc{id}_3`).

- **Custom Mobile palettes for missing Android variants
  (`SpriteConverterTab`, Tilesets mode)**: a new **Build custom
  palette...** button in the tileset action bar opens a modal where the
  user hand-crafts a Mobile `cpk` palette for Android `mc` variants the
  Mobile build never shipped a palette for (e.g. Chapter 5 cpk7 has 2
  Mobile palettes but the matching `mc` has 4 variants; the RGBA-only
  `mc34_0`/`mc60_0` sheets also break the `swap` path). The editor shows
  one swatch per palette colour; the user clicks **Pick from Android**
  then clicks the Android pane to sample that pixel's RGB into the active
  index (the index stays put until **Next** is pressed), or opens a Tk
  colour chooser for arbitrary colours, or resets to the native palette.
  The Mobile pane re-renders live as colours are assigned. Saved palettes
  persist in `data/custom_palettes.json` keyed per `(chapter, cpk_entry)`
  and **extend the Mobile-palette dropdown** as extra indices
  (`n_native`, `n_native+1`, ...). Selecting a custom index renders the
  cpk through that palette and runs the normal 2x nearest-neighbour
  upscale + `fill_from_android` flow, so the missing variant is authored
  from Mobile pixels (stays integer nearest-neighbour per the pixel-art
  rule; verified 0 non-palette pixels introduced).
- **New sidecar `data/custom_palettes.json`** with helpers in
  `ffd.maps.mc_overrides`: `empty_custom_palettes`,
  `load_custom_palettes`, `save_custom_palettes`, `list_custom_palettes`,
  `get_custom_palette`, `add_custom_palette`, `delete_custom_palette`
  (+ `CUSTOM_PALETTES_FILENAME`). New `FFData` accessors:
  `custom_palettes_path`, `custom_palettes`, `save_custom_palettes`.
- **`ffd.tilesets.parser`**: `cpk_native_palette(cpk_data, off, sz,
  pal_idx)` returns `(nc, [(r,g,b), ...])` for a cpk palette;
  `render_cpk_with_palette(cpk_data, off, sz, palette_rgb)` renders a cpk
  entry through an explicit RGB palette. New `MobileTilesetResolver`
  methods `get_palette(eid, pal_idx)` and `get_with_palette(eid,
  palette_rgb)`.


## [0.2.1] - 2026-05-31

### Changed

- **Manual overrides now propagate to the Maps tab**:
  `FFData.cpk_to_mc_inverse()` overlays `cpk_to_mc_overrides.json`
  entries on the SAD-derived reverse table with `best_sad = 0` so
  they sort first. Both top-level overrides and `by_palette[N]`
  entries contribute reverse candidates. Saving an override via the
  Sprite Converter's "Save override" button also invalidates
  `_cpk_to_mc_inv_cache` so the next Maps render picks it up
  immediately (no restart needed). Effect: a `Chapter 5 cpk1 → mc1_0`
  override now correctly renders Android maps that reference mc1 with
  the Chapter 5 cpk1 tileset in the "Android with Mobile tilesets"
  Maps view, matching the Sprite Converter's auto-match.

## [0.2.0] - 2026-05-30

### Added

- **Mobile palette picker in `SpriteConverterTab` (Tilesets mode)**:
  the action bar exposes a *Mobile palette* combobox populated from
  `count_cpk_palettes(sp_files, entry_id)` for the selected `cpk`
  entry (Chapter 1 cpks have 2–4 palettes each). Switching palettes
  re-renders the Mobile image via `MobileTilesetResolver.get(eid,
  pal_idx)` and live-updates the preview.
- **Per-cell tileset remap (click-click + drag-and-drop)**: click a
  Mobile cell, then click an Android cell, to write
  `cell_map["dst_col,dst_row"] = {mobile_col, mobile_row, flip_h}`.
  Drag from Mobile pane to Android pane has the same effect. Cyan
  outlines on remapped Android cells with the Mobile source label.
- **Per-Android-cell source override**: right-click an Android cell
  → context menu with "Use Mobile (default — clears overrides)",
  "Use Android original (force_android)", and "Clear remap". New
  `android_target.force_android_cells` list (`"col,row"` strings)
  pastes the Android original tile after `cell_map` and before
  `fill_from_android`. force-Android wins over cell_map. Magenta
  outline + "A" label on force-Android cells.
- **Resizable four-pane layout for `SpriteConverterTab`**: the body
  is now a `ttk.PanedWindow(orient="horizontal")` so all four panes
  (Mobile | Android | Preview | Inspector) have draggable sashes
  with equal initial weight.
- **`cpk_to_mc_overrides.json` manual override layer**: takes
  absolute precedence over `cpk_to_mc.json`. Stored at project root.
  Structure `{entries: {ChapterDense: {cpk: {mc_id, variant,
  by_palette?: {N: {mc_id, variant}}}}}}` — supports overall and
  palette-specific overrides. New helpers in
  `ffd.maps.mc_overrides`: `empty_cpk_to_mc_overrides`,
  `load_cpk_to_mc_overrides`, `save_cpk_to_mc_overrides`,
  `set_cpk_to_mc_override`, `lookup_cpk_to_mc_override`. New
  `FFData` accessors: `cpk_to_mc_overrides_path`,
  `cpk_to_mc_overrides`, `save_cpk_to_mc_overrides`. Tileset action
  bar gets a **Save override** button that prompts palette-specific
  vs overall save scope via `askyesnocancel`.
- **Palette-aware SAD matcher** (`Python/tools/regenerate_cpk_to_mc.py`):
  for every (chapter, cpk_entry, palette_idx) computes alpha+luminance
  SAD against every (mc_id, variant) in the OBB, masked to Mobile-
  opaque pixels. Output adds `best_palette` (winning Mobile palette)
  and `by_palette: {N: {mc_id, variant, best_sad, second_*, gap}}`
  per cpk_entry. Loads `mc*.png` from `Android/proper_obb/` (~0.6s)
  instead of re-decrypting the OBB (~41s). Supports `--resume`
  (skips chapters already in the output file), `--only-chapters
  X,Y` for chunked runs, and per-chapter incremental saves so a
  partial run survives a timeout. Requires NumPy.

### Changed

- **OBB XOR de-obfuscation is now a single bulk pass**
  (`ffd.containers.obb`): the 0x14 XOR over the ~209 MB OBB
  payload no longer loops byte-by-byte in Python. New
  `_xor14_inplace` helper does an in-place NumPy XOR on a
  `frombuffer` view when NumPy is importable, falling back to
  `bytes.translate` with a precomputed 256-entry table otherwise —
  both single C-level passes. Shared by decode
  (`_decrypted_obb_bytes` / `load_obb_as_dict`), encode
  (`dict_to_obb` / `folder_to_obb`), and the `is_ffd_obb_path`
  magic sniff. ~4× faster decode on the dependency-free path,
  ~40× with NumPy; output is byte-identical (golden SHA-256
  verified on both paths, plus an encode round-trip).
- **`render_ic` palette→RGBA conversion vectorised**
  (`ffd.images.ic`): the per-pixel `PixelAccess` write loop is
  replaced by a 256-entry RGBA lookup table handed straight to
  `Image.frombytes`. Uses NumPy when present, with a pure-Python
  `bytes`-join fallback. Index 0 and out-of-palette indices stay
  transparent, so every rendered thumbnail / map / sprite is
  byte-identical to the previous renderer (verified on both
  paths). ~3× faster in pure Python, 10×+ with NumPy — speeds
  up effectively every image the toolkit draws. (The now-unused
  `Image.new` scratch allocation it replaced is also gone.)
- **Magic-byte container scans use `bytes.find`** instead of a
  byte-by-byte Python loop. gzip-member discovery in `parse_snd` and
  `parse_resbin` (`ffd.music.parser`, `1f 8b`) and the `ic` image scan
  in `find_ic_offsets` (`ffd.images.ic`) now let the C runtime locate
  each magic. Output is byte-identical — verified function-by-function
  against the prior implementation over every real
  `snd*.dat`/`res.bin`/`cpk*.dat` — at ~8–10× for the audio scans and
  100×+ for the `ic` scan on dense cpks.
- **Sprite-container entry boundaries computed in one O(n) reverse
  pass** (`ffd.sprites.container`): `parse_sprite_container` and
  `iter_dat_entries` replaced a per-entry forward rescan for the next
  populated offset (O(n²)) with a single precomputed `next_off` table.
  Byte-identical output, verified on 2,775 `.dat` files plus a 200,000-
  case equivalence fuzz of the boundary logic.
- **Mobile map heuristic fallback avoids a 256 KB copy per byte**
  (`ffd.maps.mobile`): with no mpk index available,
  `scan_mobile_mpk_chunks` walks every offset; it now slices a
  `memoryview` (O(1)) rather than copying up to 256 KB of
  `data[pos:pos+0x40000]` on each step. ~6.7× faster across the 24 real
  Mobile `mpk*.dat` files (673 chunks, byte-identical output).
- **Unused-import sweep across `ffd/`**: autoflake removed unused
  imports from 31 modules (~1,300 fewer lines); the wildcard
  re-export shims in the package `__init__.py` files were left
  untouched. Import-only change with no behavioural difference —
  trims module import time and the pyflakes baseline.
- **`cpk_to_mc.json` regenerated with the v3 palette-aware matcher**.
  40 of ~125 cpks now have a different `mc_id` vs v2. Backup of the
  pre-regen file saved as `cpk_to_mc_v2_backup.json`. Each record
  gains two new fields: `best_palette` and `by_palette`. Top-level
  `mc_id`/`variant`/`best_sad`/`second_*`/`gap` fields stay for
  back-compat with legacy callers.
- **`lookup_mc_for_cpk` signature**: now accepts `palette=int` and
  `overrides=dict` kwargs. New source-tag values:
  `"override_palette"`, `"override_chapter"`. Chapter-step lookup
  also tries the space-stripped form of the chapter label so the
  GUI's `SP_SLOTS` labels (e.g. `"Chapter 5"`) match the JSON's
  dense keys (`"Chapter5"`).
- **Sidecar JSONs moved to `Python/data/`**: `cpk_to_mc.json`,
  `cpk_to_mc_overrides.json`, and `mc_overrides.json` now live
  inside the toolkit folder so they ship with the code in git.
  `FFData` resolves their paths via `_data_dir()` (computed from
  `__file__`) instead of searching project-root / next-to-archive /
  cwd. Old fallback locations are no longer checked. The folder is
  auto-created so first-time saves on a fresh checkout succeed.
  `tools/seed_mc_overrides_from_engine.py` and
  `tools/regenerate_cpk_to_mc.py` default outputs likewise point at
  `Python/data/`.

### Fixed

- **Slot-label normalisation bug in `lookup_mc_for_cpk`**: the
  per-chapter step previously always missed for `SP_SLOTS` labels
  (because they contain spaces but the JSON keys don't), causing
  the auto-match status bar to show `[aggregate]` instead of
  `[chapter]`. Verified end-to-end: `'Chapter 5'` now finds
  `'Chapter5'` entries.

## [0.1.4] - 2026-05-29

### Added

- **Tileset converter** (`ffd.sprites.mobile_tile_to_android`,
  `SpriteConverterTab` — new "Tilesets" sub-tab): converts Mobile cpk
  tile sheets to Android-format mc PNG sheets via 2× nearest-neighbor
  upscale with optional `fill_from_android` back-fill and two palette
  strategies (`verbatim` / `swap`). `tileset_default.json` mapping
  sidecar ships with the package.
- **Mass tileset conversion** (`AndroidExportTab` — new "Mass Convert
  Tilesets" sub-tab): batch-converts all Mobile cpk tilesheets in a
  loaded project to mc-format PNGs, writing output under a user-chosen
  directory with proper `mc{id}_{variant}.png` naming.

## [0.1.3] - 2026-05-28

### Added

- **Battle-animation parser** (`ffd.animation.parser.parse_btl_anm`):
  decodes `btlanm_sp.dat` — the Android battle-animation container.
  Handles the nested sub-container structure where entry 0 is a
  party-member template and `fldchr30`–`fldchr49` are individual
  character sheets.
- **`character_battle.json` mapping spec**: covers the full
  battle-animation to field-character sprite layout translation.

### Changed

- `SpriteConverterTab` overhauled: now supports `extra_frames` (Android
  positions outside the standard 5-row `field_anm` grid — KO/death
  sprites, unused-grid fillers, composite parts), multi-cell Mobile
  extracts via `mobile_cells_w`/`mobile_cells_h`, and `flip_h` per
  entry.
- `ffd.sprites.mobile_to_android`: fixed doubled-sprite artifact caused
  by dropping an unrepaginated 2×-upscaled Mobile sheet (160×288) into
  the Android slot (256×512); converter now re-paginates cells to match
  the 6 col × 5 row Android layout before compositing.
- `TextTab`: SJIS string scanner (`extract_sjis_strings`) integrated
  directly into the tab for single-click event-script string dumps.

### Fixed

- Several `ConverterTab` layout bugs corrected in follow-up commits
  (036f91f, 5139095).

## [0.1.2] - 2026-05-27

### Added

- **Sprite converter** (`ffd.sprites.mobile_to_android`,
  `ffd.sprites.converter_tab.SpriteConverterTab`): new "Sprite
  Converter" tab — interactive side-by-side viewer for mapping Mobile
  chpk cells onto Android fldchr sheets. Loads a JSON mapping spec
  (`frame_map` + `extra_frames`), renders both sheets at configurable
  zoom with overlay annotations, and writes the converted PNG.
- **Mapping specs** (`ffd/sprites/mappings/`): `sol.json` ships as the
  first hand-annotated character mapping (Sol party-member sheet).
- **Experimental OBB packer** (`ffd.containers.obb.dict_to_obb`,
  `folder_to_obb`): round-trips a `{filename: bytes}` dict back to a
  valid XOR-0x14 OBB archive. Byte-identical to the original for
  content-identical inputs. GUI "Encode" sub-tab added to
  `AndroidExportTab`.

## [0.1.1] - 2026-05-25

### Added

- **Android Export tab** (`ffd.android_export`): new GUI tab with two
  sub-tabs — "Extract" (batch-render Mobile chapter assets to
  Android-layout output folders: monsters, characters, tilesets) and
  "Encode" (pack a folder or dict back into an OBB). All images are
  2× nearest-neighbor upscaled.
- **ICP encoder** (`ffd.android_export.icp`): encodes PIL Images to the
  Android ICP payload format (palette + pixel data), mirroring the
  existing `decode_icp` decoder.
- **Export CLI** (`ffd.android_export.cli`): headless driver wired into
  `ffd_toolkit.py main()` — allows batch export without launching the
  GUI.
- **Comparison tab wired for all-sources + Jobs**: the `Comparison` tab
  now merges data across all loaded SP slots (`ALL_SOURCES_KEY`) and
  has a working Jobs comparison in addition to Items; remaining 6 kinds
  promoted from placeholder stubs to partial implementations.

## [0.1.0] - 2026-05-22

First tagged release. The toolkit was already functional for several
months of reverse-engineering work; 0.1.0 is the line we drew once the
project went up on GitHub.

### Parsers and formats

- `.sp` DoCoMo scratchpad container (Mobile / feature-phone build).
- `.obb` XOR-obfuscated FFD container (Android build), with INP / mtxs /
  ICP payload conversion.

