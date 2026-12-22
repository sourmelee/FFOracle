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

1. Open **Project → Sources**. The **File** menu also provides the loading commands.
2. Load an Android `.obb`, or choose **Load folder as Android assets
   (.obb-equivalent)** for a folder containing extracted assets. Select the folder
   containing files such as `boot_data.dat`, rather than its parent directory.
3. For Mobile research, load each `.sp` into its matching chapter slot. Chapters
   can carry different versions of an asset with the same numeric ID.
4. Open **Graphics → Gallery**,
   **World → Maps**, or **Data → Data Browser**, and choose the view's
   platform/source controls. A source that lacks
   the needed file can produce an empty view without indicating a broken install.
5. For **Final Fantasy V**, use its rows in Sources: the Android `.obb`, a SNES `.sfc` (Japan, or with
   the RPGe translation), Advance `.gba` (USA) or the PlayStation Anthology disc as `.chd`. The window
   switches to the game when nothing else is loaded; otherwise choose the game and edition at the top.
   All of them can be loaded together. A disc in `.bin`/`.cue` form has to be converted to `.chd` first
   (`chdman createcd`).
6. For **Final Fantasy VI**, load a SNES `.sfc` or `.smc`: Japan, or USA (sold as Final Fantasy III). One of them at a time.
7. Save a `.ffdproj` using the **File** menu to reopen the same sources later.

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
