# Getting started

[Documentation home](../README.md) · [User guides](README.md) · [Files and paths](resources_and_paths.md)

## Install and launch

Python **3.11 and 3.12** were used for the current checks. The full workbench
requires **Tkinter**, **Pillow** (including `PIL.ImageTk`) and **NumPy**. Headless
parsers can be imported without opening a Tk window; individual tools may need
additional packages or original game files.

Open a terminal in the repository root, the folder containing `fforacle.py`.
Older documents call this folder `Python/`; a standalone checkout can have any
name and location.

```sh
python -m venv .venv
```

Activate the environment with `.venv\Scripts\Activate.ps1` in PowerShell, or
`source .venv/bin/activate` in a POSIX shell. Then:

```sh
python -m pip install Pillow numpy
python fforacle.py
```

If you prefer to skip activation, run `.venv\Scripts\python.exe` on Windows or
`.venv/bin/python` elsewhere in place of `python` in these commands.

The old command `python ffd_toolkit.py` still works.

## The window

- **Game** and **Edition** at the top choose what you are looking at. The sidebar lists only the views
  that edition supports, and views with a platform choice follow it. When you load files, the window
  switches to an edition that has data.
- **Advanced** adds the research, analysis and packaging views.
- The button at the right switches between light and dark. All three choices are remembered.

## Load the first source

1. Open **Project → Sources**. The list on the left shows every game and how many of its files are loaded;
   beside it is a card for each edition, with a field for each file. A filled green circle marks a loaded file.
2. Choose **Add files…** and select one or more files of any game. Each goes to its own field; the page says
   what was added and, for a file it cannot use, why. You can also choose a file in its field: **Choose…** for a
   file, **Folder…** for a folder of its extracted files. For Android assets select the folder containing files
   such as `boot_data.dat`, rather than its parent directory.
3. For Mobile research, add the `.sp` chapters. A name such as `Chapter3.sp` tells the chapter; for other names
   use the field of the chapter. Chapters can carry different versions of an asset with the same numeric ID.
4. Open **Graphics → Gallery**,
   **World → Maps**, or **Data → Data Browser**. The edition at the top of the
   window decides what they show; the i-mode edition also asks for a chapter. A source that lacks
   the needed file can produce an empty view without indicating a broken install.
5. For **Final Fantasy V**, add the Android `.obb`, a SNES `.sfc` (Japan, or with
   the RPGe translation), Advance `.gba` (USA) or the Final Fantasy V disc of Anthology (PlayStation) as `.chd`. The window
   switches to the game when nothing else is loaded; otherwise choose the game and edition at the top.
   All of them can be loaded together. A disc in `.bin`/`.cue` form has to be converted to `.chd` first
   (`chdman createcd`).
6. For **Final Fantasy VI**, add a SNES `.sfc` or `.smc`: Japan, or USA (sold as Final Fantasy III), one of them at a time;
   the Advance `.gba` (USA); the Final Fantasy VI disc of Anthology as `.chd`; and for Android both the `.obb` and
   `libFF6.so` (or the `.apk`, which holds it): its pages stay empty until both are loaded.
   For **Final Fantasy VII**, add any of the three PlayStation discs as `.chd` (USA); each has a field of its own. Each holds the whole game but for the films. Only disc 3 has Super Nova, for the Effect Player.
   For **Final Fantasy VIII** and **Final Fantasy IX**, add any of the four discs as `.chd` (USA), better all four: each has a field of its own, and every
   disc holds fields that the others do not.
7. For **Final Fantasy IV**, add a SNES `.sfc` or `.smc`: Japan, Easy Type or USA (sold as Final Fantasy II), one of them at a time. The
   Advance version is a `.gba` (USA) and an edition of its own, and so is the PlayStation disc of *Final Fantasy Chronicles* (`.chd`, USA). To see two
   versions side by side, open the second one with **Open another file…** in **Data → Compare**.
   For the **phone versions** add the `.jar` of the S!-appli version and any i-mode scratchpads (`.sp`) of the game or of *The After Years*; each finds its chapter by itself.
   **Show** above every page chooses one dump, or all joined. Two optional fields take cartridges: the Japanese one lends its lines to the
   chapters whose dialogue was never dumped, the American one gives English names.
   The PSP disc of *The Complete Collection* (`.chd`, USA; a folder with its `PAC0.BIN` and `PAC1.BIN` works too) fills two entries at once:
   **PSP (Complete Collection)** is Final Fantasy IV with the Interlude, **The After Years, PSP** has all 13 tales. With it loaded, the phone
   edition of The After Years shows the chapters nobody dumped as well, marked *borrowed from the PSP version*.
   The **WonderSwan Color** version is a `.wsc` (Japan) and an edition of its own.
8. For **Final Fantasy III**, add the Famicom cartridge as a `.nes` (Japan). To read it in English, choose a translation patch in the **Patch**
   field under it (see the next point): the English then stands beside the Japanese, as `カズス (Kazus)`.
9. For **Final Fantasy**, add a `.nes`: Japan (Famicom) or USA (NES). Add both to read the English beside the Japanese, as `ゴブリン (IMP)`; the American one then goes to
   the **American version** field by itself. The Japanese cartridge *Final Fantasy I, II* fills Final Fantasy and Final Fantasy II at once.
10. For **Final Fantasy II**, add the Famicom cartridge as a `.nes` (Japan). To read it in English, add the unreleased American version in the
   **American prototype** field: its words then stand beside the Japanese, as `ホーネット (Hornet)`.
11. For the **WonderSwan Color** versions of **Final Fantasy** and **Final Fantasy II**, add the `.wsc` (Japan). They have no English of their own. With the American cartridge of
    the Famicom version (Final Fantasy) or the unreleased American version (Final Fantasy II) added as well, its words stand beside the Japanese and are marked as borrowed:
    `ゴブリン [NES: IMP]`, `ホーネット [prototype: Hornet]`. Texts that are new in these versions stay Japanese. Add the Japanese Famicom cartridge too, and **Data → Compare**
    shows what the later version changed.
12. For the **PlayStation** versions of **Final Fantasy** and **Final Fantasy II**, add the disc of *Final Fantasy Origins* (`.chd`, USA) once: it fills both entries. With a
    `.wsc` of point 11 loaded too, the disc's English stands beside that version's Japanese, line by line and marked: `ゴブリン [Origins: Goblin]`. It goes before the words of the American
    Famicom versions, which are used when the disc is not there.
13. For the **Game Boy Advance** versions of **Final Fantasy** and **Final Fantasy II**, add *Final Fantasy I & II: Dawn of Souls* (`.gba`, USA) once: it fills both entries, *Soul of Chaos* and
    *Soul of Rebirth* included.
14. For the later versions of **Final Fantasy** add the PSP disc (`.chd`, 20th Anniversary Edition, Europe), the 3DS version (Japan, as a **decrypted** `.cci`, `.cxi` or `.cia`; an encrypted one is not recognised) and the
    old Android app (`.apk`). Each fills its own entry, and they lend to each other: the PSP's numbers sit in an encrypted program, so without one of the other two its entry has names, texts, maps and pictures only; the app
    has numbers and scripts only and takes the rest from the PSP or the 3DS version. What is borrowed says so.
15. For the later versions of **Final Fantasy II** add the PSP disc (`.chd`, 20th Anniversary Edition, Europe) and the old Android app (`.apk`, version 6.2) with its expansion file (`main.204...obb`, or the `.zip` that holds
    it). The disc shows texts, scripts, maps and pictures by itself; its names and numbers sit in an encrypted program, and the app lends them, marked as borrowed.
16. For **Final Fantasy** and **Final Fantasy II** on **i-mode phones** add the scratchpads (`.sp`); each finds its game and phone by itself. Keep the `.jar` of the same phone in the same folder: a few lists are in it. With several
    dumps, **Show** at the top of a page chooses between all of them joined and one alone. The *Origins* disc lends English for most lines, marked.
17. For **Final Fantasy** on **MSX2** add the game disk (`.dsk`, disk 1 of 2). The disk with the English translation, its patch, or the American cartridge puts English beside the Japanese. Disk 2, the user disk, shows its saved game on the page **Saves**, as the scratchpads of the i-mode versions do with theirs.
18. For **Final Fantasy Record Keeper** choose the folder `com.dena.west.FFRK` from `Android/data` of a phone that had the game (global version). Its 197,000 small files are slow to copy; an archive of them works too
    (`python ffd/titles/ffsentinel/tools/ffrk_cache.py FOLDER --pack FILE.zip`). Cookies and sign-in files in the folder are never opened. The Japanese app (`.apk`, version 11.9.0) adds 13 songs and 60 sounds.
19. For a **Pixel Remaster** (Final Fantasy to Final Fantasy VI) choose **Folder…** in its field and pick the folder Steam installed the game in, such as `steamapps/common/FINAL FANTASY IV PR`; the game's `.exe` in that
    folder works too. Each game stands under its own title, as the edition *Pixel Remaster (Steam)* beside the older versions. Nothing in the folder is changed, and the game need not run. The second field takes an unpacked
    package of the Android version (the folder with `AndroidManifest.xml` and `assets`): it has no pages of its own and stands beside the Steam version in **Data → Compare**. The third field takes a saved
    game (`.sav`) or the folder that holds them, for the page **Saves**; under Windows they usually lie in *Documents*, *My Games*, in a folder with the game's name. Where a row, a map, a song or a line of the story has a counterpart in the
    first version of the game, its number there stands beside it (`first_version` in the Data Browser). Battle effects are shown as pictures; how they move is not read yet.
19. **Patches.** Every cartridge has an optional **Patch** field: an `.ips`, `.bps` or `.ups` file, or a `.zip` that holds one. Load the cartridge
   first, then the patch. FFOracle lays the patch over a copy in memory and reads that copy until you remove the patch; your cartridge file and the
   patch are never changed. A BPS or UPS patch made for another release is refused with a message that says so. A hack that moves the game's tables
   may show wrong rows or an error: the readers look where the release they know keeps them. Discs and phone dumps take no patches.
20. The **File** menu has **Add Files…**, **Add Folder of Extracted Files…** and **Remove All Files…** too.
20. Save a `.ffdproj` using the **File** menu to reopen the same sources later.

An `.apk` supplies APK resources, not the complete OBB asset collection. A Mobile
`.jar` and `.jam` supply application resources and metadata; most chapter data
comes from `.sp` scratchpads. See the [input table](resources_and_paths.md#which-files-do-i-need).

## Configure optional analysis tools

Open **Advanced → Tool Runner → Your files** to set the native library, extracted
OBB folder, Mobile JAR and Java executable where needed. Loading an archive into
Files and configuring a command-line tool's input are separate operations.

ARM oracles need `unicorn` and `pyelftools`, plus a compatible **ARM64**
`libjniproxy.so`. Mobile JVM oracles need a **JDK 11+**, including `javac`, and the
original Mobile JAR. These are optional for ordinary asset browsing. Follow the
[ARM](../development/arm_oracle.md) or [JVM](../development/jvm_oracle.md) guide
before interpreting oracle results.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| `python` is unavailable | Use the installed interpreter's command, such as `py` or `python3`, consistently for both installation and launch. |
| `No module named PIL` or `numpy` | Install dependencies with the same interpreter used to launch FFOracle. |
| Tkinter or ImageTk is unavailable | Run `python -m tkinter`; install your distribution's Tk/ImageTk support if this fails. |
| A view is missing from the sidebar | Check the edition at the top, and turn on **Advanced** for analysis and packaging views. |
| A view is empty | Check the edition and platform selection, loaded source type, chapter slot and whether that source contains the required file. |
| An analyzer cannot find game data | Configure **Your files**, pass the tool's explicit input options, or use its documented environment variables. |
| A reopened project has missing sources | Restore the relative folder layout or reload the moved inputs; consult [project portability](resources_and_paths.md#projects-and-sharing). |
| Browsing appears stale after changing a source | Reload that source. For graphics, use **Clear caches** and select the asset again. |
| A live-oracle test skips | Check its optional packages, file paths and opt-in variables in the [testing guide](../development/testing_strategy.md). |

To report a problem, include the FFOracle version, Python/OS versions, the view or
command, platform, source hash or source description, record ID and full error.
Review logs and screenshots for local paths before publishing them.
