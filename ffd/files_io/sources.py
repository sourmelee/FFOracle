"""What can be loaded, field by field, and where a file belongs. No window code.

The Sources page shows ``CARDS``: one per edition, grouped by game. A card has one field per file.
A new edition of ``ffd.titles`` needs a line in ``CARDS``; ``tests/test_sources.py`` checks that
every edition has one.
"""

from __future__ import annotations

import re
import struct
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple, Optional, Tuple

from ..constants import KNOWN_DAT_FILES, SP_SLOTS
from ..titles import patches
from ..titles.ff4phone.data import CHAPTERS as AFTER_YEARS


@dataclass(frozen=True)
class Field:
    kind: str                              # "archive", "title", "sp", "patch": laid over the title of the same key, or
                                           # "game": laid over the archive "obb"
    key: str                               # archive kind, edition key or chapter
    label: str
    extensions: Tuple[str, ...]
    what: str = ""                         # one line: what it gives, shown while nothing is loaded
    folder: bool = False                   # a folder of its extracted files works too
    optional: bool = False


@dataclass(frozen=True)
class Card:
    edition: str                           # edition key (``gui_core.editions``)
    fields: Tuple[Field, ...]
    chapters: Tuple[Field, ...] = ()       # many small files of one kind, shown as a list
    heading: str = "Chapters"              # over that list


class State(NamedTuple):
    path: str
    note: str                              # what was found, in a few words


def _title(key, label, extensions, what, folder=False):
    return Card(key, (Field("title", key, label, extensions, what, folder),))


def _origins(note, optional=False):
    """The disc with Final Fantasy I and II; beside the WonderSwan Color it lends its English."""
    return Field("title", "ff1-psx", "Origins disc" if optional else "Disc", (".chd",), note, optional=optional)


#: what a patch may be: the three forms romhacks are passed round in, or a .zip that holds one
PATCHES = (".ips", ".bps", ".ups", ".zip")


def _cartridge(key, extensions, what, *more):
    """A cartridge with the patch that may be laid over it. The floppy disk of the MSX takes one too; compact discs and phone
    dumps take none: their hacks are not passed round as these patches."""
    return Card(key, (Field("title", key, "Cartridge", extensions, what),
                      Field("patch", key, "Patch", PATCHES, "A translation or another romhack (IPS, BPS, UPS, or a .zip with one), laid over the cartridge in memory. "
                                                            "Your file is not changed.", optional=True), *more))


def _n3ds(note, optional=False):
    """Final Fantasy for 3DS, an edition of its own that lends its tables to the PSP version."""
    return Field("title", "ff1-3ds", "3DS image", (".cci", ".3ds", ".cxi", ".cia"), note, optional=optional)


def _android(note, optional=False):
    """The old Android version of Final Fantasy: the same tables, in Java."""
    return Field("title", "ff1-android", "Old Android app" if optional else "App", (".apk",), note, optional=optional)


def _remaster(n):
    """A Pixel Remaster: the folder Steam installed, and beside it an unpacked package of the Android version to compare with."""
    return Card(f"ff{n}-pr", (
        Field("title", f"ff{n}-pr", "Steam folder", (".exe",), "The folder Steam installed the game in (steamapps/common), or the .exe in it: tables, texts in twelve languages, maps, "
                                                               "scripts and pictures. Nothing in it is changed.", folder=True),
        Field("title", f"ff{n}-pr-android", "Android package", (".xml",), "An unpacked package of the Android version (the folder with AndroidManifest.xml and assets, or that file): "
                                                                          "stands beside the Steam version on the Compare page.", folder=True, optional=True),
        Field("title", f"ff{n}-pr-save", "Saved games", (".sav",), "A saved game, or the folder that holds them, for the Saves page. They are only read.", folder=True, optional=True)))


def _dawn(edition, what):
    """The cartridge with Final Fantasy I and II, and the patch that may be laid over it: both stand on the cards of both games."""
    return Card(edition, _cartridge("ff1-gba", (".gba",), what).fields)


def _phone(key, chapters, more, fields=()):
    """A phone edition: a field for each chapter, spare ones for other dumps of a chapter that is loaded, then ``fields``."""
    spare = tuple((f"more{i}", f"Another dump{f' {i}' if more > 1 else ''}") for i in range(1, more + 1))
    return Card(key, fields, tuple(Field("title", f"{key}:{slot}", label, (".sp",) if slot != "S" else (".jar",)) for slot, label in (*chapters, *spare)))


def _imode(key, phones, what, *fields):
    """An i-mode edition: a field for each phone whose dump is known, and one for another."""
    slots = (*((phone, phone) for phone in phones), ("other", "Another phone"))
    return Card(key, fields, tuple(Field("title", f"{key}:{slot}", label, (".sp",), what if i == 0 else "") for i, (slot, label) in enumerate(slots)))


CARDS = (
    Card("ffd-android", (
        Field("archive", "obb", "Game data", (".obb",), "Maps, battles, text, graphics and music.", folder=True),
        Field("archive", "apk", "App", (".apk",), "Text, when the game data lacks it.",
              folder=True, optional=True),
        Field("game", "ffgame", "FFArchitect game", (".ffgame",), "A game made with FFArchitect, laid over the game data in memory. Your files are "
                                                                  "not changed.", optional=True))),
    Card("ffl-mobile", (
        Field("archive", "jar", "Program", (".jar",), "Battle interface pictures for Ports.", folder=True, optional=True),
        Field("archive", "jam", "Manifest", (".jam",), "The phone's description of the game.", optional=True)),
        tuple(Field("sp", slot, slot, (".sp",)) for slot in SP_SLOTS)),
    _cartridge("ff1-nes", (".nes",), "Japanese (Famicom, Rev 0A or B), American (NES), or Final Fantasy I, II (Famicom).",
               Field("title", "ff1-names", "American version", (".nes",), "Beside a Japanese cartridge: its English stands beside the Japanese.", optional=True)),
    Card("ff1-msx", (Field("title", "ff1-msx", "Game disk", (".dsk",), "Disk 1 of 2 for MSX2, Japanese or with the English translation."),
                     Field("title", "ff1-msx-user", "User disk", (".dsk",), "Disk 2 of 2: its saved game, for the Saves page.", optional=True),
                     Field("patch", "ff1-msx", "Patch", PATCHES, "The English translation as a patch: its English stands beside the Japanese. Your file is not changed.", optional=True),
                     Field("title", "ff1-msx-english", "English disk", (".dsk",), "The disk with the translation already in it: its English stands, marked, beside the Japanese.", optional=True),
                     Field("title", "ff1-names", "American Famicom version", (".nes",), "Without either, its English words stand, marked, beside the Japanese.", optional=True))),
    _cartridge("ff1-wsc", (".wsc",), "Japanese release for the WonderSwan Color.",
               _origins("Its Final Fantasy says the same line by line: that English stands, marked, beside the Japanese.", True),
               Field("title", "ff1-names", "American Famicom version", (".nes",), "Without the disc, its English words stand, marked, beside the Japanese.", optional=True)),
    Card("ff1-psx", (_origins("Final Fantasy Origins, American release. One disc for Final Fantasy and Final Fantasy II."),)),
    _dawn("ff1-gba", "Final Fantasy I & II: Dawn of Souls, American release. One cartridge for both games."),
    Card("ff1-psp", (Field("title", "ff1-psp", "Disc", (".chd",), "Final Fantasy, 20th Anniversary Edition. Maps, pictures and texts are open; the program with all numbers is encrypted."),
                     _n3ds("Lends the numbers that the disc hides: monsters, things, shops, chests, people and scripts, marked as borrowed. All 260 maps.", True),
                     _android("The same without a 3DS image, for the 120 maps of the older game.", True))),
    Card("ff1-3ds", (_n3ds("Japanese release, sold online, as a decrypted image. An encrypted one cannot be read."),)),
    Card("ff1-android", (_android("Version 5 of the app from before the Pixel Remaster: tables and scripts. It fetched maps, pictures and texts from the publisher."),
                         Field("title", "ff1-psp", "PSP disc", (".chd",), "Lends texts, maps and pictures, marked as borrowed.", optional=True), _n3ds("Lends the same without a PSP disc, and the songs.", True))),
    _imode("ff1-imode", ("P900i", "P900iV", "N900iS", "N905i"), "The scratchpad; keep its .jar in the same folder. One dump shows the whole game, several their songs side by side.",
           _origins("Its Final Fantasy says most lines in the same words: that English stands, marked, beside the Japanese.", True)),
    _remaster(1),
    _cartridge("ff2-nes", (".nes",), "Japanese (Famicom), or Final Fantasy I, II (Famicom).",
               Field("title", "ff2-names", "American prototype", (".nes",), "The unreleased American version: its English stands beside the Japanese.", optional=True)),
    _cartridge("ff2-wsc", (".wsc",), "Japanese release for the WonderSwan Color.",
               _origins("Its Final Fantasy II says the same line by line: that English stands, marked, beside the Japanese.", True),
               Field("title", "ff2-names", "American prototype", (".nes",), "Without the disc, the English words of the unreleased version stand, marked, beside the Japanese.", optional=True)),
    Card("ff2-psx", (_origins("Final Fantasy Origins, American release: the same disc as for Final Fantasy."),)),
    _dawn("ff2-gba", "Final Fantasy I & II: Dawn of Souls, American release: the same cartridge as for Final Fantasy."),
    Card("ff2-psp", (Field("title", "ff2-psp", "Disc", (".chd",), "Final Fantasy II, 20th Anniversary Edition. Texts, scripts, maps and pictures are open; the program with all numbers is encrypted."),
                     Field("title", "ff2-android", "Old Android app", (".apk",), "Lends what the disc hides: names, monsters, things, shops, chests, people and ways, marked as borrowed.", optional=True))),
    Card("ff2-android", (Field("title", "ff2-android", "App", (".apk",), "Version 6.2, from before the Pixel Remaster: its program has all names and numbers."),
                         Field("title", "ff2-android-data", "Expansion file", (".obb", ".zip"), "main.204...finalfantasy2.obb, or the .zip that holds it: texts, scripts, maps, pictures, songs."),
                         Field("title", "ff2-psp", "PSP disc", (".chd",), "Without the expansion file, lends its texts, scripts, maps and pictures, marked as borrowed.", optional=True))),
    _imode("ff2-imode", ("P900iV", "P901iS"), "The scratchpad; keep its .jar in the same folder. One dump shows the whole game, two their songs side by side.",
           _origins("Its Final Fantasy II has the partners of most lines: that English stands, marked, beside the Japanese.", True)),
    _remaster(2),
    _cartridge("ff3-nes", (".nes",), "Japanese (Famicom). With a translation in the Patch field, its English stands beside the Japanese."),
    _cartridge("ff3-nds", (".nds",), "The American release (code AFFE). Its models are not read yet: maps are plans of the walking ground. "
                                     "With a hack in the Patch field (BPS or UPS; an IPS reaches only the first 16 MB) the patched copy is what is read.",
               Field("title", "ff3-nds-save", "Saved games", (".sav", ".dsv"), "The save of the cartridge or of an emulator, for the Saves page. It is only read.", optional=True),
               Field("title", "ff3-psp", "PSP disc", (".chd",), "Lends the songs their titles, marked as borrowed.", optional=True)),
    _title("ff3-psp", "Disc", (".chd",), "The American release, English, French and Spanish. The data is that of the Nintendo DS game; the program is encrypted, so the pages of battle are with that entry."),
    _remaster(3),
    _cartridge("ff4-snes", (".sfc", ".smc"), "Japanese, Easy Type, or American (sold as Final Fantasy II)."),
    _cartridge("ff4-gba", (".gba",), "American release."),
    _cartridge("ff4-wsc", (".wsc",), "Japanese release for the WonderSwan Color."),
    _title("ff4-psx", "Disc", (".chd",), "Final Fantasy IV disc of Final Fantasy Chronicles, American release."),
    _title("ff4-psp", "Disc", (".chd",), "Final Fantasy IV: The Complete Collection, American release. One disc for both of its entries; a folder with its PAC0.BIN and PAC1.BIN works too.", True),
    _cartridge("ff4-nds", (".nds",), "The American release (code YF4E). Its models are not read yet: the maps are those of the touch screen, and plans where there is none. "
                                     "With a hack in the Patch field (BPS or UPS; an IPS reaches only the first 16 MB) the patched copy is what is read.",
               Field("title", "ff4-nds-save", "Saved games", (".sav", ".dsv"), "The save of the cartridge or of an emulator, for the Saves page. It is only read.", optional=True)),
    _phone("ff4-phone", (("S", "S!-appli, complete"), *((str(i), f"i-mode, chapter {i}") for i in range(4))), 3, (
        Field("title", "ff4-lines", "Japanese cartridge", (".sfc", ".smc"), "Its lines stand in for the dialogue of chapters 1 and 2, which nobody dumped.", optional=True),
        Field("title", "ff4-names", "American cartridge", (".sfc", ".smc"), "English names beside the Japanese ones, also for The After Years.", optional=True))),
    _phone("ff4ay-phone", tuple((str(i), label) for i, label in enumerate(AFTER_YEARS)), 4, (
        Field("title", "ff4-psp", "PSP disc", (".chd",), "Stands in for the chapters nobody dumped: their maps, words and records, marked as borrowed.", True, optional=True),)),
    Card("ff4ay-psp", (Field("title", "ff4-psp", "Disc, the same as for Final Fantasy IV on PSP", (".chd",), "Final Fantasy IV: The Complete Collection, American release: all 13 tales.", True),)),
    _remaster(4),
    _title("ff5-android", "Game data", (".obb",), "Maps, battles, text, graphics and music.", folder=True),
    _cartridge("ff5-snes", (".sfc", ".smc"), "Japanese, or with the RPGe translation."),
    _cartridge("ff5-gba", (".gba",), "American release."),
    _title("ff5-psx", "Disc", (".chd",), "Final Fantasy V disc of Anthology, American release."),
    _remaster(5),
    Card("ff6-android", (
        Field("title", "ff6-android", "Game data", (".obb",), "Maps, pictures, music and the data tables."),
        Field("title", "ff6-android-library", "Program", (".so", ".apk"), "libFF6.so, or the app: every text, in 12 languages."))),
    _cartridge("ff6-snes", (".sfc", ".smc"), "Japanese, or American (sold as Final Fantasy III)."),
    _cartridge("ff6-gba", (".gba",), "American release."),
    _title("ff6-psx", "Disc", (".chd",), "Final Fantasy VI disc of Anthology, American release."),
    _remaster(6),
    Card("ff7-psx", (), tuple(Field("title", key, f"Disc {n}", (".chd",), what) for n, (key, what) in enumerate((
        ("ff7-psx", "The first of the three discs, American release. Any one of them opens the whole game: fields, battles, menus, the world and the songs are the same on all."),
        ("ff7-psx:2", "The same data with other films, which are not shown yet."),
        ("ff7-psx:3", "Also Super Nova of the last battle, for the Effect Player. Its films are not shown yet.")), 1)), "Discs"),
    Card("ff8-psx", (), tuple(Field("title", key, f"Disc {n}", (".chd",), what) for n, (key, what) in enumerate((
        ("ff8-psx", "The first of the four discs, American release. Any one of them opens the game: programs, menus, battles and the world are the same on all."),
        ("ff8-psx:2", "More fields: the four discs together have all 875."), ("ff8-psx:3", ""), ("ff8-psx:4", "")), 1)), "Discs"),
    Card("ff9-psx", (), tuple(Field("title", key, f"Disc {n}", (".chd",), what) for n, (key, what) in enumerate((
        ("ff9-psx", "The first of the four discs, American release. Any one of them opens the game: programs, menus, tables, cards and weapons are the same on all."),
        ("ff9-psx:2", "More places, battles and songs: the four discs together have all 818 fields and 562 battles."), ("ff9-psx:3", ""), ("ff9-psx:4", "The world map as it is at the end.")), 1)), "Discs"),
    Card("ffrk-android", (Field("title", "ffrk-android", "App data", (".zip",), "The folder com.dena.west.FFRK from Android/data of a phone, or an archive of it made by ffrk_cache.py. Cookies and sign-in files in it are never opened.", folder=True),
                          Field("title", "ffrk-app", "Japanese app", (".apk",), "Version 11.9.0 holds 13 songs and 60 sounds.", optional=True))),
)
FIELDS = tuple(f for card in CARDS for f in card.fields + card.chapters)
#: a file that several cards take belongs to the first that needs it
BY_KEY = {(f.kind, f.key): f for f in sorted(reversed(FIELDS), key=lambda f: not f.optional)}
EDITION_OF = {f: card.edition for card in CARDS for f in card.fields + card.chapters}
#: every extension the page can place by itself
EXTENSIONS = tuple(dict.fromkeys(e for f in FIELDS for e in f.extensions))


#: editions whose English version stands beside the Japanese one: field -> (the field beside it, how the version of an English file begins)
LENDS = {"ff1-nes": ("ff1-names", "USA"), "ff1-msx": ("ff1-msx-english", "English")}


def pattern(extensions) -> str:
    """For a file dialog; both letter cases, since some systems tell them apart."""
    return " ".join(f"*{e} *{e.upper()}" for e in extensions)


def state(data, field: Field) -> Optional[State]:
    """What is loaded in a field, or ``None``."""
    if field.kind == "sp":
        files, path = data.sp_slots.get(field.key), data.sp_paths.get(field.key)
    elif field.kind == "title":
        files = data.titles.get(field.key)
        files = getattr(files, "base", None) or files       # of a patched copy: the user's own file
        path = files.path if files is not None else None
    elif field.kind == "patch":
        patch = getattr(data.titles.get(field.key), "patch", "")
        if not patch:
            return None
        try:
            name, blob = patches.read(patch)
            note = patches.describe(blob) + ("" if Path(patch).name == name else f": {name}")
        except (OSError, ValueError):
            note = "cannot be read any more"
        return State(patch, note)
    elif field.kind == "game":
        game = data.game
        return None if game is None else State(game.path, f"{game}, {len(game):,} files changed or new")
    else:
        files, path = getattr(data, field.key + "_files"), getattr(data, field.key + "_path")
    if files is None:
        return None
    note = getattr(files, "version", "")
    if len(files) > 1:
        note = f"{note}, {len(files):,} files" if note else f"{len(files):,} files"
    return State(str(path or ""), note)


def loaded(data, edition: str) -> int:
    """How many fields of an edition hold a file."""
    return sum(state(data, f) is not None for f, e in EDITION_OF.items() if e == edition)


def _app_of_another_game(path: Path) -> bool:
    """Whether an app names a Square Enix package that is not Dimensions (``ffl_gp``)."""
    try:
        if path.is_dir():
            manifest = (path / "AndroidManifest.xml").read_bytes()
        else:
            with zipfile.ZipFile(path) as archive:
                manifest = archive.read("AndroidManifest.xml")
    except (OSError, KeyError, zipfile.BadZipFile):
        return False
    text = manifest.replace(b"\0", b"").lower()             # the packed form stores two bytes a letter
    names = set(re.findall(rb"com\.square_enix\.android_googleplay\.(\w+)", text))
    return bool(names) and b"ffl_gp" not in names


def recognise(path) -> Field:
    """The field a file or folder belongs to, from its contents where they tell, else from its
    name. ``ValueError`` says why when none fits."""
    from ..ports.session import slot_label
    from ..titles import archive_names, open_title
    path = Path(path)
    folder, extension = path.is_dir(), path.suffix.lower()
    if not path.exists():
        raise ValueError("The file is not there any more.")
    if not folder and patches.is_patch(path):
        raise ValueError("This is a patch. Choose it in the Patch field of the cartridge it was made for.")
    if extension == ".apk" or folder and (path / "AndroidManifest.xml").is_file():
        from ..titles.pixel import open_folder
        title = open_folder(path) if folder else open_title(path)          # an unpacked package of a Pixel Remaster is known by its folder
        if title is not None:
            return BY_KEY["title", title.key]
        if _app_of_another_game(path):
            raise ValueError("This is the app of another game. FFOracle uses the apps of Final Fantasy Dimensions and Final Fantasy VI, the old ones of Final Fantasy and Final Fantasy II, and unpacked packages of the Pixel Remasters.")
        return BY_KEY["archive", "apk"]
    if not folder and extension in (".jar", ".sp"):         # a phone version of Final Fantasy IV; Legends has neither of its marks
        title = open_title(path)
        if title is not None:
            return BY_KEY["title", title.key]
    if not folder and extension == ".ffgame":
        return BY_KEY["game", "ffgame"]
    if not folder and extension == ".ffarchitect":
        raise ValueError("This is a project of FFArchitect. Make a game file from it there (Game, Make a game file) and add that.")
    if not folder and extension in (".jar", ".jam"):
        return BY_KEY["archive", extension[1:]]
    if not folder and extension == ".sp":
        slot = slot_label(path.stem)
        if slot not in SP_SLOTS:
            raise ValueError("The name does not say which chapter this is. Use the field of its chapter.")
        return BY_KEY["sp", slot]
    title = open_title(path)
    if title is not None:
        return BY_KEY["title", title.key]
    names = set(archive_names(path))
    if "boot_data.dat" in names or (not folder and extension == ".obb" and zipfile.is_zipfile(path)):
        return BY_KEY["archive", "obb"]
    if folder:
        if any(n.endswith(".class") for n in names) or (path / "META-INF" / "MANIFEST.MF").is_file():
            return BY_KEY["archive", "jar"]
        raise ValueError("The folder does not look like the extracted files of a known game.")
    if extension not in EXTENSIONS:
        raise ValueError("FFOracle does not use this kind of file.")
    raise ValueError("This is not a game and edition that FFOracle knows, or the file is damaged.")


def add(data, path, field: Optional[Field] = None) -> Field:
    """Load ``path`` and return the field it went to. ``field`` is the one the user chose: a
    chapter, app, program or manifest goes there; game data that belongs elsewhere goes where it
    belongs."""
    chosen_by_user = field is not None
    if field is not None and field.kind == "patch" or not Path(path).is_dir() and patches.is_patch(path):
        field = _patch_field(data, path, field)
        data.set_patch(field.key, path)
        return field
    if field is None or field.kind in ("title", "game") or field.key in ("obb", "apk"):
        chosen = field
        try:
            field = recognise(path)
        except ValueError:                                 # a folder with only some of the files
            if field is None or field.kind == "title" or not Path(path).is_dir() or _app_of_another_game(Path(path)):
                raise
        field = _place(data, path, field, chosen)
    if field.kind == "sp":
        data.set_sp(field.key, path)
    elif field.kind == "game":
        data.set_game(path)
    elif field.kind == "title":
        _make_room(data, path, field, chosen_by_user)
        data.set_title(field.key, path)
        if not chosen_by_user:                             # one file for two games fills the free field of the other too
            for key in getattr(data.titles[field.key], "also", ()):
                if key not in data.titles:
                    data.set_title(key, path)
    else:
        data.set_archive(field.key, path)
    return field


def _place(data, path, field: Field, chosen: Optional[Field]) -> Field:
    """The field for a file that ``field`` would take: the one the user chose when the file may stand there, or a spare one of
    its card when another dump of the same chapter is loaded."""
    from ..titles import fits, open_title
    if field.kind != "title":
        return field
    if chosen is not None and chosen.kind == "title" and chosen != field and fits(chosen.key, open_title(path)):
        return chosen
    if field.key.endswith("-pr-save") and not open_title(path).sure and (chosen is None or chosen.kind != "title"):
        with_it = [k for k in data.titles if ("title", f"{k}-save") in BY_KEY and k.endswith("-pr")]
        if len(with_it) != 1:
            raise ValueError("This is a saved game of a Pixel Remaster, but not of which one: no folder above it names the game. Choose it in the Saved games field of its game.")
        return BY_KEY["title", f"{with_it[0]}-save"]
    there = data.titles.get(field.key)
    if chosen is None and field.key in LENDS and there is not None:
        beside, english = LENDS[field.key]
        if not there.version.startswith(english) and open_title(path).version.startswith(english):
            return BY_KEY["title", beside]                 # the American cartridge beside a Japanese one lends its English
    if chosen is None and ":" in field.key and there is not None and there.path != str(path):
        card = next(c for c in CARDS if c.edition == EDITION_OF[field])
        same = next((f for f in card.chapters if (t := data.titles.get(f.key)) is not None and t.path == str(path)), None)
        return same or next((f for f in card.chapters if ":more" in f.key and f.key not in data.titles), field)
    return field


def _make_room(data, path, field: Field, chosen: bool) -> None:
    """A Japanese Final Fantasy added while the American one is loaded, or a Japanese disk while the translated one is: that one moves to the
    field beside it, whichever came first."""
    from ..titles import open_title
    there = data.titles.get(field.key)
    beside, english = LENDS.get(field.key, ("", ""))
    if chosen or not beside or there is None or not there.version.startswith(english) or getattr(there, "base", None) or beside in data.titles:
        return
    if not open_title(path).version.startswith(english):
        data.set_title(beside, there.path)


def _patch_field(data, path, chosen: Optional[Field]) -> Field:
    """The Patch field for a patch: the chosen one, or that of the one loaded cartridge it can be laid over. BPS and UPS name
    the file they were made for, so they find it among several; an IPS does not."""
    from ..titles import patched
    if chosen is not None and chosen.kind in ("patch", "title") and ("patch", chosen.key) in BY_KEY:
        return BY_KEY["patch", chosen.key]
    if not patches.is_patch(path):
        raise ValueError("This is not an IPS, BPS or UPS patch.")
    loaded_ones = [f for f in BY_KEY.values() if f.kind == "patch" and f.key in data.titles]
    if not loaded_ones:
        raise ValueError("This is a patch. Load the cartridge it was made for first, then choose the patch in its Patch field.")
    if patches.kind(patches.read(path)[1]) != "IPS":
        fitting = []
        for f in loaded_ones:
            try:
                patched(data.titles[f.key], path)
                fitting.append(f)
            except ValueError:
                pass
        if len(fitting) == 1:
            return fitting[0]
        if not fitting:
            raise ValueError("This patch was made for a file that is not among the loaded cartridges.")
    elif len(loaded_ones) == 1:
        return loaded_ones[0]
    raise ValueError("Several cartridges are loaded. Choose the patch in the Patch field of the one it was made for.")


def add_all(data, paths) -> Tuple[list, list]:
    """Load several files; one that fails does not stop the others. Returns the fields filled and
    the ``(path, reason)`` of those left out. Patches and FFArchitect games are laid on last, when what they lie on is there."""
    done, failed = [], []
    paths = sorted(paths, key=lambda p: not Path(p).is_dir() and (patches.is_patch(p) or Path(p).suffix.lower() == ".ffgame"))
    for path in paths:
        try:
            done.append(add(data, path))
        except Exception as exc:                           # parsers raise many kinds of errors
            failed.append((str(path), str(exc) or type(exc).__name__))
    return done, failed


def remove(data, field: Field) -> None:
    if field.kind == "game":
        return data.clear_game()
    {"sp": data.clear_sp, "title": data.clear_title, "archive": data.clear_archive, "patch": data.clear_patch}[field.kind](field.key)


def lost_chapters(data) -> list:
    """Scratchpads that still hold the end of an earlier, longer chapter: the phone kept one at a time in the same place."""
    from ..titles.ffsentinel import tool
    out = []
    for slot, path in data.sp_paths.items():
        if not (path and data.sp_slots.get(slot)):
            continue
        try:
            found = tool("dimensions").Chapter(str(path)).left_over()
        except (OSError, ValueError, IndexError, KeyError, struct.error):
            continue
        if found:
            out.append(f"{Path(path).name} also holds the end of an earlier chapter: {len(found)} whole files "
                       f"({sum(len(b) for _at, b in found):,} bytes). What FFOracle can use of it is on the pages Maps and Music.")
    return out


def details(data, edition: str) -> str:
    """Longer account of the loaded files of an edition; empty when there is nothing to add."""
    lines = []
    if edition == "ffl-mobile":
        present = {name for files in data.sp_slots.values() if files for name in files}
        shown = [n for n in KNOWN_DAT_FILES if n in present]
        shown += sorted(n for n in present if n.startswith(("cpk", "mpk")))
        if shown:
            lines.append("Data files in the loaded chapters: " + ", ".join(shown))
        lines += lost_chapters(data)
    elif edition == "ffd-android" and data.obb_files:
        names = [Path(k).name for k in data.obb_files]
        count = lambda start, but="\0": sum(n.startswith(start) and but not in n for n in names)
        lines.append(f"Game data: {count('mc')} tileset pictures, {count('fldchr')} field sprite sheets, "
                     f"{count('mon')} monster pictures, {count('mpkh')} map indexes, {count('mpk', 'mpkh')} map packs")
    for field, owner in EDITION_OF.items():
        found = state(data, field) if owner == edition else None
        if found:
            lines.append(f"{field.label}: {found.path}")
    return "\n".join(lines)
