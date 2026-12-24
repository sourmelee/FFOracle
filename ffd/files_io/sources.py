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
from ..titles.ff4phone.data import CHAPTERS as AFTER_YEARS


@dataclass(frozen=True)
class Field:
    kind: str                              # "archive", "title" or "sp"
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


class State(NamedTuple):
    path: str
    note: str                              # what was found, in a few words


def _title(key, label, extensions, what, folder=False):
    return Card(key, (Field("title", key, label, extensions, what, folder),))


def _phone(key, chapters, more, fields=()):
    """A phone edition: a field for each chapter, spare ones for other dumps of a chapter that is loaded, then ``fields``."""
    spare = tuple((f"more{i}", f"Another dump{f' {i}' if more > 1 else ''}") for i in range(1, more + 1))
    return Card(key, fields, tuple(Field("title", f"{key}:{slot}", label, (".sp",) if slot != "S" else (".jar",)) for slot, label in (*chapters, *spare)))


CARDS = (
    Card("ffd-android", (
        Field("archive", "obb", "Game data", (".obb",), "Maps, battles, text, graphics and music.", folder=True),
        Field("archive", "apk", "App", (".apk",), "Text, when the game data lacks it.",
              folder=True, optional=True))),
    Card("ffl-mobile", (
        Field("archive", "jar", "Program", (".jar",), "Battle interface pictures for Ports.", folder=True, optional=True),
        Field("archive", "jam", "Manifest", (".jam",), "The phone's description of the game.", optional=True)),
        tuple(Field("sp", slot, slot, (".sp",)) for slot in SP_SLOTS)),
    _title("ff4-snes", "Cartridge", (".sfc", ".smc"), "Japanese, Easy Type, or American (sold as Final Fantasy II)."),
    _title("ff4-gba", "Cartridge", (".gba",), "American release."),
    _title("ff4-psx", "Disc", (".chd",), "Final Fantasy IV disc of Final Fantasy Chronicles, American release."),
    _title("ff4-psp", "Disc", (".chd",), "Final Fantasy IV: The Complete Collection, American release. One disc for both of its entries; a folder with its PAC0.BIN and PAC1.BIN works too.", True),
    _phone("ff4-phone", (("S", "S!-appli, complete"), *((str(i), f"i-mode, chapter {i}") for i in range(4))), 3, (
        Field("title", "ff4-lines", "Japanese cartridge", (".sfc", ".smc"), "Its lines stand in for the dialogue of chapters 1 and 2, which nobody dumped.", optional=True),
        Field("title", "ff4-names", "American cartridge", (".sfc", ".smc"), "English names beside the Japanese ones, also for The After Years.", optional=True))),
    _phone("ff4ay-phone", tuple((str(i), label) for i, label in enumerate(AFTER_YEARS)), 4, (
        Field("title", "ff4-psp", "PSP disc", (".chd",), "Stands in for the chapters nobody dumped: their maps, words and records, marked as borrowed.", True, optional=True),)),
    Card("ff4ay-psp", (Field("title", "ff4-psp", "Disc, the same as for Final Fantasy IV on PSP", (".chd",), "Final Fantasy IV: The Complete Collection, American release: all 13 tales.", True),)),
    _title("ff5-android", "Game data", (".obb",), "Maps, battles, text, graphics and music.", folder=True),
    _title("ff5-snes", "Cartridge", (".sfc", ".smc"), "Japanese, or with the RPGe translation."),
    _title("ff5-gba", "Cartridge", (".gba",), "American release."),
    _title("ff5-psx", "Disc", (".chd",), "Final Fantasy V disc of Anthology, American release."),
    Card("ff6-android", (
        Field("title", "ff6-android", "Game data", (".obb",), "Maps, pictures, music and the data tables."),
        Field("title", "ff6-android-library", "Program", (".so", ".apk"), "libFF6.so, or the app: every text, in 12 languages."))),
    _title("ff6-snes", "Cartridge", (".sfc", ".smc"), "Japanese, or American (sold as Final Fantasy III)."),
    _title("ff6-gba", "Cartridge", (".gba",), "American release."),
    _title("ff6-psx", "Disc", (".chd",), "Final Fantasy VI disc of Anthology, American release."),
)
FIELDS = tuple(f for card in CARDS for f in card.fields + card.chapters)
BY_KEY = {(f.kind, f.key): f for f in reversed(FIELDS)}                   # a file that several cards take belongs to the first
EDITION_OF = {f: card.edition for card in CARDS for f in card.fields + card.chapters}
#: every extension the page can place by itself
EXTENSIONS = tuple(dict.fromkeys(e for f in FIELDS for e in f.extensions))


def pattern(extensions) -> str:
    """For a file dialog; both letter cases, since some systems tell them apart."""
    return " ".join(f"*{e} *{e.upper()}" for e in extensions)


def state(data, field: Field) -> Optional[State]:
    """What is loaded in a field, or ``None``."""
    if field.kind == "sp":
        files, path = data.sp_slots.get(field.key), data.sp_paths.get(field.key)
    elif field.kind == "title":
        files = data.titles.get(field.key)
        path = files.path if files is not None else None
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
    if extension == ".apk" or folder and (path / "AndroidManifest.xml").is_file():
        title = None if folder else open_title(path)
        if title is not None:
            return BY_KEY["title", title.key]
        if _app_of_another_game(path):
            raise ValueError("This is the app of another game. FFOracle uses the apps of Final Fantasy Dimensions and Final Fantasy VI.")
        return BY_KEY["archive", "apk"]
    if not folder and extension in (".jar", ".sp"):         # a phone version of Final Fantasy IV; Legends has neither of its marks
        title = open_title(path)
        if title is not None:
            return BY_KEY["title", title.key]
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
    if field is None or field.kind == "title" or field.key in ("obb", "apk"):
        chosen = field
        try:
            field = recognise(path)
        except ValueError:                                 # a folder with only some of the files
            if field is None or field.kind == "title" or not Path(path).is_dir() or _app_of_another_game(Path(path)):
                raise
        field = _place(data, path, field, chosen)
    if field.kind == "sp":
        data.set_sp(field.key, path)
    elif field.kind == "title":
        data.set_title(field.key, path)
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
    there = data.titles.get(field.key)
    if chosen is None and ":" in field.key and there is not None and there.path != str(path):
        card = next(c for c in CARDS if c.edition == EDITION_OF[field])
        same = next((f for f in card.chapters if (t := data.titles.get(f.key)) is not None and t.path == str(path)), None)
        return same or next((f for f in card.chapters if ":more" in f.key and f.key not in data.titles), field)
    return field


def add_all(data, paths) -> Tuple[list, list]:
    """Load several files; one that fails does not stop the others. Returns the fields filled and
    the ``(path, reason)`` of those left out."""
    done, failed = [], []
    for path in paths:
        try:
            done.append(add(data, path))
        except Exception as exc:                           # parsers raise many kinds of errors
            failed.append((str(path), str(exc) or type(exc).__name__))
    return done, failed


def remove(data, field: Field) -> None:
    {"sp": data.clear_sp, "title": data.clear_title, "archive": data.clear_archive}[field.kind](field.key)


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
