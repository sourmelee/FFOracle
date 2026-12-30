# FFOracle

[![version](https://img.shields.io/badge/version-0.71.0-blue.svg)](CHANGELOG.md)

**FFOracle** is a research toolkit and documentation archive for **Final Fantasy
Legends** (DoCoMo FOMA Mobile) and **Final Fantasy Dimensions** (Android). Browse
and extract assets, compare versions, inspect game data and scripts, convert
Mobile graphics, and test recovered engine behavior against executable reference
models. The same parsers support the desktop workbench and Python scripts. It also reads
**Final Fantasy** (Famicom, NES, MSX2, WonderSwan Color, PlayStation, Game Boy Advance, PSP, Nintendo 3DS, i-mode phones, old Android version), **II** (Famicom, WonderSwan Color, PlayStation, Game Boy Advance, PSP, i-mode phones, old Android version) and **III** (Famicom; Nintendo DS and PSP: everything but the models), **Final Fantasy IV** (SNES, Game Boy Advance, WonderSwan Color, PlayStation, PSP, phones; Nintendo DS: everything but the models), its sequel **The After Years** (phones, PSP), **Final Fantasy V** (Android, SNES, Game Boy Advance, PlayStation), **Final Fantasy VI** (Android, SNES, Game Boy Advance,
PlayStation), **Final Fantasy VII** (PlayStation, all three discs), **Final Fantasy VIII** and **Final Fantasy IX** (PlayStation, all four discs each), the six **Pixel Remasters** of Final Fantasy to Final Fantasy VI (Steam, with the Android versions to compare) and **Final Fantasy Record Keeper** (Android), the first of
[more games](docs/architecture/other_games.md).

**[Documentation home](docs/README.md)** · **[Getting started](docs/user_guide/getting_started.md)** · **[Research workflows](docs/user_guide/research_workflows.md)** · **[Format reference](docs/formats/README.md)** · **[Changelog](CHANGELOG.md)**

## Start the workbench

Use **Python 3.11 or 3.12** with Tk support (the checked interpreter versions). From the repository root (the folder
containing `fforacle.py`):

```sh
python -m pip install Pillow numpy
python fforacle.py
```

The workbench needs Tkinter and Pillow's ImageTk support. Some Linux distributions
package Tk separately. [Setup and troubleshooting](docs/user_guide/getting_started.md)
cover environment checks and optional oracle dependencies.

Open **Project → Sources** and choose **Add files…**: FFOracle finds the game, the edition and the field of
each file by itself. The page also has a field for every file, grouped by game and edition. Pick the game and
edition at the top of the window, then a view. Game files are supplied separately; you can read all documentation and inspect synthetic test fixtures
without them. The sidebar shows the views that the game and edition chosen at the top support;
**Advanced** adds the research and packaging views, and the button beside it switches between light
and dark. No particular drive, username or sibling checkout is required.

Save a `.ffdproj` project to reopen your sources. See
[resources, paths and sharing](docs/user_guide/resources_and_paths.md) for what
projects contain and how to keep research portable.

## Choose a research task

| I want to… | Start in FFOracle | Read next |
| --- | --- | --- |
| Census character sources and inspect component masks | `tools/character_workshop.py census`, then Advanced → Character Workshop | [Character Workshop](docs/development/character_workshop.md) |
| Review and rank unmatched Mobile sheets | Advanced → Character Workshop → Mobile targets / Android donors | [Mobile reconstruction evidence](docs/development/character_workshop.md#rank-mobile-reconstruction-candidates) |
| Find and label semantic components | Advanced → Character Workshop → Component library | [Semantic component library](docs/development/character_components.md) |
| Align and review unresolved party poses | Advanced → Character Workshop → Party poses | [Party pose alignment](docs/development/character_party_poses.md) |
| Create a character from a custom wardrobe | Advanced → Character Workshop → Character Creator | [Character Creator](docs/user_guide/graphics.md#character-creator) |
| Mix retail Mobile body, hair and outfit layers with palette swaps (local export only) | `tools/character_retail_wardrobe.py`, then Character Creator | [Retail reference wardrobe](docs/development/character_creator.md#retail-reference-wardrobe) |
| Rebuild the nine lost phone chapters from your own Android `.obb` and `.sp` dumps | Ports → Lost chapters, or `tools/bridge.py rebuild` | [The bridge](docs/development/bridge.md) |
| Make the English texts for the phone game in FFTrainman | Ports → Lost chapters → English texts only, or `tools/bridge.py texts` | [The bridge](docs/development/bridge.md#the-texts-in-english) |
| Convert chapters and saves between the phone and Android, or build single chapters | `tools/bridge.py check`, `build`, `to-android`, `save`, `songs` | [The bridge](docs/development/bridge.md) |
| Turn a retail layer mix into a Ports recipe | `tools/recreation.py compose`, then `gallery` | [Recreation kit](docs/development/recreation_kit.md#m4-status-2026-12-15) |
| Review external Mobile character sheets, recovered donors grouped by target, and the `fldchr154_1` palette and pose draft | `python tools/recreation.py remaster --view` | [External references and protection](docs/development/recreation_kit.md#external-character-references) |
| Preview the 15 individual corrections and 10 donor groups | `python tools/ports.py preview` with disabled drafts included | [Field correction drafts](docs/development/field_corrections.md) |
| Apply saved review verdicts to recreation drafts (accept, fix queue, keep Android) | `tools/recreation.py review [--promote]` | [Recreation kit](docs/development/recreation_kit.md#m5-status-2026-12-15) |
| Correlate every Mobile asset with Android and measure confidence | `tools/correlation.py` | [Correlation atlas](docs/development/correlation.md) |
| Draft Mobile-look recreations for assets with no Mobile source | `tools/recreation.py derive`, then `gallery` | [Recreation kit](docs/development/recreation_kit.md#m2-status-2026-12-14) |
| Label palette-index roles of Mobile party sprites and cut them into layers | `tools/recreation.py layers-page`, then `layers-export` | [Recreation kit](docs/development/recreation_kit.md#m3-status-2026-12-14) |
| Review source character and NPC references | Character Creator → Source references | [Source reference review](docs/user_guide/graphics.md#source-reference-review) |
| Add hair, clothing and accessories to a custom body | Advanced → Character Workshop → Custom bodies | [Custom body editor](docs/development/character_body_editor.md) |
| Browse images, palettes and monster records | Graphics → Gallery | [Graphics browsing and exports](docs/user_guide/graphics.md) |
| Inspect animation keys or effects | Graphics → Animation / Effect Player | [Animation and playback](docs/user_guide/graphics.md#animations-and-effects) |
| Recolor a character or try another character's palette | Ports → Recolor (experimental) | [Character Lab](docs/development/character_lab.md) |
| Confirm a conversion or propose a palette or shape fix | Unified graphics review → Awaiting decision | [Permanent gallery and keyboard controls](docs/development/asset_review.md) |
| Investigate Mobile art retained in Android | Load both source types; compare the galleries | [Mobile leftover investigation](docs/reverse_engineering/mobile_leftovers_2026-11-21.md) |
| Browse Final Fantasy (Famicom, NES, MSX2, WonderSwan Color, PlayStation, Advance, PSP, 3DS, i-mode phones, Android), II (Famicom, WonderSwan Color, PlayStation, Advance, PSP, i-mode phones, Android) or III (Famicom, Nintendo DS, PSP), IV (SNES, Advance, WonderSwan Color, PlayStation, PSP, Nintendo DS, phones), V or VI (Android, SNES, Advance, PlayStation), VII (PlayStation) | Load its `.obb`, `.nes`, `.nds`, `.dsk`, `.sfc`, `.gba`, `.wsc`, `.chd`, `.cci`, `.apk`, `.jar` or `.sp`, then pick the game and edition at the top; **Saves** shows the saved games of I and II on i-mode phones and MSX2 and of III and IV on Nintendo DS | [Other games](docs/architecture/other_games.md) |
| Browse a Pixel Remaster (Final Fantasy to Final Fantasy VI) beside the older versions of the same game, or reckon its battles | Project → Sources: choose the game's Steam folder; it stands under its own title as *Pixel Remaster (Steam)*, and every row, map, song and line that has one names its number in the first version. Battle → Battle Calculator reckons an attack or a spell for a character, gear and a monster chosen by name. A third field takes saved games. An unpacked Android package beside it shows on Data → Compare what the Steam version changed | [Pixel Remasters](docs/architecture/other_games.md#the-six-pixel-remasters-what-is-there) |
| Play Triple Triad or Tetra Master against the game's own opponents | Load a disc of Final Fantasy VIII or IX for PlayStation; Battle → Card Table | [Other games](docs/architecture/other_games.md#final-fantasy-ix-on-playstation-what-is-there) |
| Browse Final Fantasy Record Keeper, watch its battles' shows and theatre, reckon damage, or bring its heroes and tilesets into Final Fantasy Dimensions | Load the app's data folder in Project → Sources; Graphics → Animation; Battle → Battle Calculator; Ports → Heroes for Dimensions, Everything by game, or Tilesets for Dimensions | [What is there](docs/architecture/other_games.md#final-fantasy-record-keeper-what-is-there) |
| Read a translation or another romhack of a cartridge | Project → Sources: load the cartridge, then choose the `.ips`, `.bps` or `.ups` (or a `.zip` with one) in its **Patch** field. Your files stay as they are | [Patches](docs/architecture/other_games.md#patches-for-cartridges) |
| See what differs between two editions of a game: tables, texts, scripts, pictures, maps | Data → Compare, or `tools/compare_editions.py` | [Compare two editions](docs/user_guide/compare.md) |
| Study maps, events and tile relationships | World → Maps / Script Tools; Advanced → Tileset Genealogy | [Map research workflow](docs/user_guide/research_workflows.md#maps-events-and-tilesets) |
| Compare or bake Mobile tileset replacements | Ports → Choose and convert / Build | [Tileset conversion, review and build](docs/development/tileset_conversion_audit.md) |
| Review pending tilesets with animated seams and Android fallback marks | `tools/tileset_review_queue.py` | [Visual tileset review queue](docs/development/tileset_review_queue.md) |
| Research items, jobs, abilities and battle rules | Data → Data Browser; Battle → Battle Sandbox | [Data and battle workflow](docs/user_guide/research_workflows.md#game-data-and-battle-behavior) |
| See a game made with FFArchitect, and edit its saves | Project → Sources: load the Android game data, then choose the `.ffgame` in **FFArchitect game** | [FFArchitect games](docs/formats/ffgame.md) |
| Read text; edit characters, items, place and story of a save | Text & audio → Text · Project → Save Editor | [Text](docs/formats/text.md) · [Save Editor](docs/formats/saves.md#save-editor-project--save-editor) |
| Extract Mobile melodies and convert them to MIDI | Text & audio → Music → Extract all .mld + MIDI | [MLD and MIDI export](docs/formats/audio.md#export-mld-and-midi) |
| Extract, convert or package assets | Project → Export; Ports → Choose and convert / Build | [Conversion and packaging](docs/development/ports.md) |
| Run analysis or reproduce a native-engine result | Advanced → Tool Runner | [ARM oracle](docs/development/arm_oracle.md) · [Mobile JVM oracle](docs/development/jvm_oracle.md) · [Pixel Remaster rules oracle](docs/development/pixel_rules_oracle.md) |
| Tell a number of one version of Final Fantasy I to VI in another, or build their game modules, Final Fantasy VII's, VIII's, IX's, Final Fantasy Dimensions' or a Pixel Remaster's own. The fields fill themselves from the Sources page; set the *Modules folder* under *Your files* once | Advanced → Tool Runner, group *Versions and modules* | [Other games: Final Fantasy IV, its versions matched](docs/architecture/other_games.md#final-fantasy-iv-its-versions-matched-and-its-game-module) |
| Implement an engine using recovered behavior | Read specifications and conformance vectors | [Engine contracts](docs/development/README.md#engine-contracts-and-conformance) |

## Browse the documentation

- **[User guides](docs/user_guide/README.md):** setup, input files, graphics controls,
  practical research workflows, portable projects and troubleshooting.
- **[Formats and behavior](docs/formats/README.md):** grouped specifications for
  archives, graphics, maps, scripts, battle, menus, saves, text and audio.
- **[Research evidence](docs/reverse_engineering/README.md):** discoveries, open
  questions, confidence ratings, assumptions and dated investigations.
- **[Development and engine integration](docs/development/README.md):** native
  oracles, conformance vectors, engine contracts and conversion research.
- **[Toolkit reference](docs/reference/toolkit_reference.md):** detailed view,
  package and command-line reference, including FFSmith bundle export.
- **[Project architecture](docs/architecture/README.md):** project roles,
  capability history and baked-bundle specifications. The FFSmith export now
  emits FMN3 monster AP rewards, FABJ v2 ability modifiers, FUSE v2 shop prices,
  and FMS2 message and optional speaker-name banks with text tokens preserved. Rebuild FFSmith before
  baking FMS2; current readers retain compatibility with older bundle records.

Documentation distinguishes **confirmed**, **partial**, **inferred** and
**unverified** behavior. A dated audit describes its inspected corpus, rather than
proving that every release or missing chapter behaves identically. Follow a
specification's function citations and vector references to assess its evidence.
[How to evaluate a finding](docs/user_guide/research_workflows.md#following-evidence).

## Current capabilities and limits

The graphics galleries use searchable source catalogs, paged thumbnails and
bounded memory/disk caches. You can inspect source metadata and pixels, pin an
image for comparison, export catalog CSVs and save contact sheets. Animation
exposes known native Mobile field/job sequences and frame exports. The
[performance audit](docs/development/graphics_workbench_performance.md) records
measurements, coverage and remaining limitations.

Character Lab supports native indexed palettes, editable donor recolors and
Android-layout sheet export. Recolors are experimental: review colors and poses;
exporting a sheet does not unlock a job or prove runtime compatibility.

Six Mobile scratchpads are available in the documented research corpus, out of
14 chapter slots. One of them still holds 28 maps and the music of a chapter that
was never dumped; the [Sources page](docs/formats/names.md) says when a scratchpad has such a rest, so
other dumps are worth a look. Android retains some additional Mobile-format material, but
that does not reconstruct every missing chapter. Availability and identity of a
source, a successful decode, visual similarity and correct game behavior are
separate claims.

## Validation and contribution

From the repository root:

```sh
python tools/docs_audit.py
python -m unittest discover -s tests
```

The tests include synthetic fixtures and recorded vectors. Retail-data, live ARM,
JVM and GUI tiers have additional requirements; skips do not establish coverage
for missing inputs. See the [testing guide](docs/development/testing_strategy.md).
For a research correction, record the platform, source identity/hash, entry or
record ID, expected/observed result and reproducible steps. Keep source archives,
local configuration and generated game assets out of changes intended for sharing.
For continuation work, follow the [handoff include/omit rules](docs/development/handoff.md)
and [Git hygiene assessment](docs/development/git_hygiene.md).

## Project identity and credits

FFOracle was previously called the **FFL / FFD Toolkit**. The package remains
`ffd`, the old launcher `ffd_toolkit.py` still works, and older documents and releases may
use the former name. Until 2026-12-22 the repository was `ffl-ffd-analysis`. FFOracle supplies research and validation used by FFSeraph
and FFSmith; see [project roles](docs/architecture/repository_relationships.md).

Mobile extraction and format research build on work by **GuyPerfect** and
**PowerPanda**. Android extraction references **Colmines92's FFDimensionsTool**.
See [credits and research sources](docs/reference/credits.md) for attribution and
the project's AI-assisted development acknowledgement.

## License and disclaimer

Original code is licensed under [GPL-3.0-or-later](LICENSE). This independent project is unaffiliated with Square Enix. The license excludes game content and separately licensed components. See [credits, third-party terms and usage notes](NOTICE.md).
