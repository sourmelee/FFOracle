"""Games and editions other than Final Fantasy Dimensions / Legends on Android and i-mode.

Their files are kept apart from ``FFData.obb_files`` on purpose: FFD's readers accept the tables
of the related Android games and return wrong rows without an error. A loaded archive is
recognised by its file names and stored in ``FFData.titles`` under its edition key.
"""
from __future__ import annotations

import os
import struct
import zipfile
from pathlib import Path
from typing import Dict, Iterable, Optional

#: edition key -> file names that together identify it, in an archive, folder or disc
MARKERS = {"ff1-psp": ("PSP_GAME/USRDIR/data/ff1psp.dpk",), "ff2-psp": ("PSP_GAME/USRDIR/data/ff2_data.bin",),
           "ff1-psx": ("SLUS_015.41", "FF1/START.UP", "FF2/START.UP", "FF2/DATA.BIN"),       # both games of Origins
           "ff3-psp": ("PSP_GAME/USRDIR/FILES/BBD/monster_parameter.bbd", "PSP_GAME/USRDIR/FILES_E/RESOUCE/msd_resource.chain.mgz"),
           "ff4-psp": ("PSP_GAME/USRDIR/PAC0.BIN", "PSP_GAME/USRDIR/PAC1.BIN", "PSP_GAME/SYSDIR/EBOOT.BIN"),
           "ff4-psx": ("ENGBIN/FF4.BIN", "BATTLE.BIN", "SOUND/SPUBGM0.STM"),
           "ff5-android": ("boot_data_ad.dat", "capk2.dat", "mpkh2.dat"),
           "ff5-psx": ("NAR/FF5_BINX.BIN", "BTL/FF5_BTL.BIN", "MNU/MEN_BIN.ENG"),
           "ff6-psx": ("NAR/NARITA.PAC", "BTL/FF6_BTL.BIN", "HAR/MENUMENU.BIN"),
           "ff7-psx": ("SCUS_941.63", "FIELD/FIELD.BIN", "BATTLE/SCENE.BIN", "MENU/SHOPMENU.MNU"), "ff7-psx:2": ("SCUS_941.64", "FIELD/FIELD.BIN", "BATTLE/SCENE.BIN", "MENU/SHOPMENU.MNU"),
           "ff7-psx:3": ("SCUS_941.65", "FIELD/FIELD.BIN", "BATTLE/SCENE.BIN", "MENU/SHOPMENU.MNU"),
           "ff8-psx": ("SLUS_008.92", "FF8DISC1.IMG"), "ff8-psx:2": ("SLUS_009.08", "FF8DISC2.IMG"),
           "ff8-psx:3": ("SLUS_009.09", "FF8DISC3.IMG"), "ff8-psx:4": ("SLUS_009.10", "FF8DISC4.IMG"),
           "ff9-psx": ("SLUS_012.51", "FF9.IMG"), "ff9-psx:2": ("SLUS_012.95", "FF9.IMG"), "ff9-psx:3": ("SLUS_012.96", "FF9.IMG"), "ff9-psx:4": ("SLUS_012.97", "FF9.IMG")}


#: editions whose file is that of another: the disc of Origins and the cartridge Dawn of Souls hold both games
SAME_FILE = {"ff2-psx": "ff1-psx", "ff2-gba": "ff1-gba"}

#: name inside a cartridge of Final Fantasy IV -> its version
FF4_VERSIONS = {b"FINAL FANTASY 4": "Japan", b"FINAL FANTASY 4 EASY": "Japan, Easy Type", b"FINAL FANTASY II": "USA 1.0", b"FINAL FANTASY 2": "USA, revision 1"}

#: Famicom cartridges: 16 bytes of a header, then the program: Final Fantasy I and II; Final Fantasy III and the cartridge with I and II
NES_SMALL, NES_LARGE = 16 + 0x40000, 16 + 0x80000

#: cartridges for the WonderSwan Color are of one size, and known by their check sums
MSX_DISK = 737_280
WSC_SIZE = 0x400000
WSC_SUMS = {0xB7243E88: "ff1-wsc", 0xF09E752F: "ff2-wsc", 0xF699D6D1: "ff4-wsc"}

#: the archive of Final Fantasy IV: The Complete Collection, in a folder
PSP_FILES = ("PAC0.BIN", "PAC1.BIN")

#: the second file of Final Fantasy VI for Android, kept beside the archive
LIBRARY = "ff6-android-library"


class TitleFiles(dict):
    """File name -> raw bytes of one game edition, as stored in its archive."""

    def __init__(self, key: str, path, files):
        super().__init__(files)
        self.key, self.path = key, str(path)
        self._images: Dict[str, object] = {}

    def image(self, stem: str):
        """Picture ``stem`` (without extension) as RGBA, or ``None``. A few are kept decoded."""
        if stem not in self._images:
            from ..services.assets import decode_image_bytes
            raw = self.get(stem + ".dat") or self.get(stem + ".png")
            if len(self._images) >= 48:
                self._images.pop(next(iter(self._images)))
            self._images[stem] = decode_image_bytes(raw) if raw else None
        return self._images[stem]


class TitleImage(dict):
    """A cartridge or disc image: name of a file inside -> its size. Its game reads ``path`` itself."""

    base = None                            # of a patched copy: the image of the user's own file
    patch = ""                             # and the patch laid over it
    also = ()                              # further editions the same file may be loaded for

    def __init__(self, key: str, path, files, version: str = ""):
        super().__init__(files)
        self.key, self.path, self.version = key, str(path), version     # version: for the user, such as "Japan"


def identify(names: Iterable[str]) -> Optional[str]:
    names = set(names)
    return next((key for key, marks in MARKERS.items() if names.issuperset(marks)), None)


def archive_names(path) -> list:
    """File names in a folder or an Android OnePack OBB, without reading the contents. Other files
    give an empty list."""
    path = Path(path)
    if path.is_dir():
        return [n for n in os.listdir(path) if (path / n).is_file()]
    plain = bytes(x ^ 0x14 for x in range(256))
    try:
        with open(path, "rb") as fh:
            fh.seek(8)
            count, table = struct.unpack("<2I", fh.read(8).translate(plain))
            if not 0 < count < 1 << 16:
                return []
            fh.seek(table)
            magic, _version, info, strings, _files = struct.unpack("<4s4I", fh.read(20).translate(plain))
            if magic != b"FFDL" or not 20 <= info <= strings < 1 << 24:
                return []
            fh.seek(table + info)
            blob, names, p = fh.read(strings - info).translate(plain), [], 0
    except (OSError, struct.error):
        return []
    while p < len(blob):
        end = p + 1 + blob[p]
        names.append(blob[p + 1:end].decode("ascii", "replace"))
        p = end + 1
    return names


def _ff6_android(path, size, head) -> Optional[TitleImage]:
    """The two files of Final Fantasy VI for Android: the archive, and the program library (or the app that holds it)."""
    if head[:4] == b"XBB\x01":
        from .ffsentinel import tool
        try:
            archive = tool("ff6_android").Obb(str(path))
        except Exception:
            return None
        with archive.f:
            return TitleImage("ff6-android", path, enumerate(e[1] for e in archive.e)) if archive.has("misc/rom.bin.gz") else None
    known = False
    if head[:5] == b"\x7fELF\x01":
        with open(path, "rb") as fh:
            known = b"_binary_sp_all_mes_msg_bin" in fh.read()
    elif head[:2] == b"PK" and path.suffix.lower() == ".apk":
        try:
            with zipfile.ZipFile(path) as app:
                known = any(n.endswith("/libFF6.so") and "arm" in n and "64" not in n for n in app.namelist())
        except (OSError, zipfile.BadZipFile):
            pass
    return TitleImage(LIBRARY, path, {path.name: size}) if known else None


def _ff1_program(path, size, head) -> Optional[TitleImage]:
    """Final Fantasy for 3DS (a decrypted image) and the app of its old Android version."""
    from .ffsentinel import tool
    if head[:2] == b"PK":
        try:
            with zipfile.ZipFile(path) as app:
                known = {"classes.dex", "assets/logicData.bin", "assets/worldBnm.bin"} <= set(app.namelist())
        except (OSError, zipfile.BadZipFile):
            return None
        return TitleImage("ff1-android", path, {path.name: size}, "version 5") if known else None
    reader = tool("ff1_psp")
    try:
        archive = reader.Archive(str(path))
    except Exception:                                       # encrypted, or another game
        return None
    try:
        return TitleImage("ff1-3ds", path, {name: row[1] for name, row in archive.rows.items()}, "Japan") if archive.kind == "3ds" else None
    finally:
        archive.close()


def _ff2_android(path, size, head) -> Optional[TitleImage]:
    """The old Android version of Final Fantasy II: its app, or its expansion file (.obb, or the archive that holds it)."""
    from .ffsentinel import tool
    reader, data = tool("ff2_psp"), "ff2-android-data"
    try:
        if head[:2] == b"PK":
            with zipfile.ZipFile(path) as app:
                names = app.namelist()
            if reader.BOOK["program"]["file"] in names:
                reader.Program(str(path))                   # another version keeps its tables elsewhere
                return TitleImage("ff2-android", path, {path.name: size}, "version 6.2")
            if not any(name.endswith(".obb") and "finalfantasy2" in name for name in names):
                return None
        elif reader.clear(head[:4], reader.BOOK["archives"]["android"]["key"]) != b"ARC1":
            return None
        archive = reader.Archive(str(path))
        archive.close()
        return TitleImage(data, path, {path.name: size}, "version 6.2") if archive.kind == "android" else None
    except (OSError, ValueError, KeyError, zipfile.BadZipFile):
        return None


def _ff4_phone(path, size) -> Optional[TitleImage]:
    """A dump of Final Fantasy IV or The After Years for phones. Its key names the edition and the chapter."""
    from .ff4phone.data import identify as identify_dump
    dump = identify_dump(path)
    if dump is None:
        return None
    title = TitleImage(f"{'ff4ay-phone' if dump.after_years else 'ff4-phone'}:{dump.slot}", path, {path.name: size}, "all 41 scenarios" if dump.chapter < 0 else dump.title)
    title.dump = dump
    return title


def _imode(path, size) -> Optional[TitleImage]:
    """A dump of Final Fantasy or Final Fantasy II for i-mode phones. Its key names the edition and the phone."""
    from .imode import identify as identify_dump
    dump = identify_dump(path)
    if dump is None:
        return None
    title = TitleImage(f"{dump.edition}:{dump.slot}", path, {path.name: size}, f"{dump.label}, {dump.version}")
    title.dump = dump
    return title


def fits(key: str, title) -> bool:
    """Whether a loaded file may stand in the field ``key``: phone dumps in any field of their edition, cartridges beside them by version."""
    from .ff4phone.data import CARTRIDGES
    if key in CARTRIDGES:
        edition, version = CARTRIDGES[key]
        return title.key == edition and title.version.startswith(version) and "Easy" not in title.version
    if key == "ff1-names":                                  # the American cartridge, whose English stands beside a Japanese one
        return title.key == "ff1-nes" and title.version == "USA"
    if key == "ff1-msx-english":                            # the translated disk, whose English stands beside the Japanese one
        return title.key == "ff1-msx" and title.version.startswith("English")
    if key in getattr(title, "also", ()):
        return True
    if key.endswith("-pr-save"):                            # the six Pixel Remasters write the same kind of file
        return title.key.endswith("-pr-save")
    if key.startswith(("ff7-psx", "ff8-psx", "ff9-psx")):              # several discs, each with its own field
        return title.key == key
    return title.key == key or ":" in key and title.key.split(":")[0] == key.split(":")[0]


def _ff4_psp(path) -> bool:
    """Whether the archive of a PSP disc, or of a folder with its two files, is that of Final Fantasy IV: The Complete Collection."""
    from .ffsentinel import tool
    try:
        archive = tool("ff4_psp").Archive(str(path))
    except Exception:
        return False
    try:
        return all(name in archive.files for name in ("data/event.lzs", "data/message/message_en.lzs", "data/tadat/tadat.lzs"))
    finally:
        if hasattr(archive, "f"):
            archive.f.close()


def open_image(path) -> Optional[TitleImage]:
    """A known cartridge dump or CHD disc, or a file of an edition that reads its own, else ``None``."""
    path = Path(path)
    try:
        size = path.stat().st_size
        with open(path, "rb") as fh:
            head = fh.read(0x101E0)
    except OSError:
        return None
    if path.suffix.lower() == ".jar" or head[4:16] == b"\xff" * 12:
        found = _imode(path, size) or _ff4_phone(path, size)
        if found is not None or path.suffix.lower() == ".jar":
            return found
    if head[:4] == b"XBB\x01" or head[:4] == b"\x7fELF" or head[:2] == b"PK":
        return _ff6_android(path, size, head) or (_ff1_program(path, size, head) or _ff2_android(path, size, head) if head[:2] == b"PK" else None)
    if head[0x100:0x104] in (b"NCSD", b"NCCH") or head[:4] == b"\x20\x20\0\0":
        return _ff1_program(path, size, head)
    if head[0x0C:0x10] == b"AFFE" and head[:4] == b"FF3\0" and size >= 0x4000000:
        return TitleImage("ff3-nds", path, {path.name: size}, "USA")                             # Final Fantasy III for Nintendo DS
    if head[0x0C:0x10] == b"YF4E" and head[:4] == b"FF4\0" and size >= 0x4000000:
        return TitleImage("ff4-nds", path, {path.name: size}, "USA")                             # Final Fantasy IV for Nintendo DS
    if 0x10000 <= size < 0x11000 and _saved_nds(path):
        return TitleImage(_saved_nds(path), path, {path.name: size}, "saved game")              # the chip of one of the two, alone or with an emulator's bytes behind
    if head[0xAC:0xB0] == b"BFFE" and size >= 0x1000000:
        return TitleImage("ff1-gba", path, {path.name: size}, "USA")                             # both games of Dawn of Souls
    if head[0xAC:0xB0] == b"BZ4E" and size >= 0x800000:
        return TitleImage("ff4-gba", path, {path.name: size}, "USA")
    if head[0xAC:0xB0] == b"BZ5E" and size >= 0x800000:
        return TitleImage("ff5-gba", path, {path.name: size}, "USA")
    if head[0xAC:0xB0] == b"BZ6E" and size >= 0x800000:
        return TitleImage("ff6-gba", path, {path.name: size}, "USA")
    if head[:4] == b"NES\x1a" and size in (NES_SMALL, NES_LARGE):
        return _nes(path, size)
    if size == MSX_DISK and path.suffix.lower() == ".dsk":
        return _msx(path, size)
    if size == WSC_SIZE and path.suffix.lower() in (".wsc", ".ws"):
        import zlib
        key = WSC_SUMS.get(zlib.crc32(path.read_bytes()))
        return TitleImage(key, path, {path.name: size}, "Japan") if key else None
    copier = size % 0x8000                                  # some dumps start with 512 bytes of a copier
    if copier in (0, 0x200) and size - copier == 0x100000:
        version = FF4_VERSIONS.get(head[copier + 0x7FC0:][:21].rstrip())
        return TitleImage("ff4-snes", path, {path.name: size}, version) if version else None
    if copier in (0, 0x200) and size - copier in (0x200000, 0x280000) and head[copier + 0xFFC0:][:15] == b"FINAL FANTASY 5":
        return TitleImage("ff5-snes", path, {path.name: size},
                          "Japan" if size - copier == 0x200000 else "RPGe translation")
    if copier in (0, 0x200) and size - copier == 0x300000 and head[copier + 0xFFC0:][:15] in (b"FINAL FANTASY 6", b"FINAL FANTASY 3"):
        return TitleImage("ff6-snes", path, {path.name: size}, "USA" if head[copier + 0xFFD9] else "Japan")
    if head[:8] == b"MComprHD":
        from .ffsentinel import tool
        chd = tool("chd")
        try:
            disc = chd.Chd(str(path))
        except Exception:                                   # a disc this reader cannot open is not a known one
            return None
        try:
            files = {name: length for name, _sector, length in chd.iso(disc)[1]}
        except Exception:
            return None
        finally:
            disc.close()
        key = identify(files)
        if key == "ff4-psp" and not _ff4_psp(path):         # other PSP games name their archives so too
            return None
        return TitleImage(key, path, files, "Europe" if key in ("ff1-psp", "ff2-psp") else "USA") if key else None
    return _ff2_android(path, size, head) if path.suffix.lower() == ".obb" else None


def _nes(path, size) -> Optional[TitleImage]:
    """A Famicom cartridge, known by the check sum of its program: Final Fantasy (Japan, USA), II (Japan, or the unreleased American version that lends it
    names), the cartridge with both (``also`` names the second edition that may read it), and III with the translations FFSentinel names."""
    import zlib
    from .ffsentinel import tool
    crc = "%08x" % zlib.crc32(Path(path).read_bytes()[16:])
    one, two, three = (tool(f"ff{n}_nes").BOOK for n in (1, 2, 3))
    found = lambda key, version: TitleImage(key, path, {path.name: size}, version)
    if crc in one["versions"]:
        return found("ff1-nes", one["versions"][crc]["name"].replace(" (1990)", ""))
    if crc == one["collection"]["prg_crc32"]:
        title = found("ff1-nes", "Japan, Final Fantasy I, II")
        title.also = ("ff2-nes",)
        return title
    if crc == two["prg_crc32"]:
        return found("ff2-nes", "Japan")
    if crc == two["prototype"]["prg_crc32"]:
        return found("ff2-names", "USA, unreleased")
    if crc == three["prg_crc32"]:
        return found("ff3-nes", "Japan")
    if crc in three["translations"]:
        return found("ff3-nes", "Japan, translated: " + three["translations"][crc]["name"].split(" (")[0])
    return None


def _saved_nds(path) -> Optional[str]:
    """Whose saved games a chip of 64 KB holds, by the word in the head of a game."""
    data = Path(path).read_bytes()
    data = data[500:] if data[:4] == b"ARDS" else data
    return next((key for key, word, places in (("ff3-nds-save", b"EUReKa\0", (0, 0x3B10, 0x7620, 0xB130)), ("ff4-nds-save", b"BABil", (0, 0x3DC0, 0x7B80, 0xB940, 0xF730)))
                 if any(data[at + 7:at + 7 + len(word)] == word for at in places)), None)


def _msx(path, size) -> Optional[TitleImage]:
    """A disk of Final Fantasy for MSX2: the game, in Japanese or with the English translation, or the user disk with the saved game."""
    from .ffsentinel import tool
    reader = tool("ff1_msx")
    try:
        rom = reader.Rom(str(path))
    except (ValueError, KeyError, IndexError):
        return TitleImage("ff1-msx-user", path, {path.name: size}, "user disk") if reader.user(reader.Disk(str(path))) else None
    known = rom.known["name"] if rom.known else "English, unknown version" if rom.latin else "Japan, unknown version"
    return TitleImage("ff1-msx", path, {path.name: size}, known)


_PATCHED = None                            # folder of the patched copies of this run


def patched(title: TitleImage, patch_path) -> TitleImage:
    """``title`` with a patch laid over its file (``titles.patches``): an image of the same edition whose ``path`` is the
    patched copy, with ``base`` (the image of the user's file) and ``patch``. The copy is written to a folder that is
    removed when the program ends; the user's file is never changed. Raises ``ValueError`` when the patch does not fit."""
    import atexit
    import shutil
    import tempfile
    from . import patches
    global _PATCHED
    base = title.base or title
    if not isinstance(base, TitleImage) or not Path(base.path).is_file():
        raise ValueError("a patch is laid over a cartridge file")
    _name, blob = patches.read(patch_path)
    data = patches.apply(Path(base.path).read_bytes(), blob)
    if _PATCHED is None:
        _PATCHED = tempfile.mkdtemp(prefix="fforacle-patched-")
        atexit.register(shutil.rmtree, _PATCHED, True)
    out = Path(tempfile.mkdtemp(dir=_PATCHED)) / Path(base.path).name
    out.write_bytes(data)
    result = TitleImage(base.key, out, {out.name: len(data)}, base.version)
    result.base, result.patch = base, str(patch_path)
    return result


def noted(data, key: str, game):
    """``game``, which says in its ``version`` when it is read from a patched copy: ``patched`` is what it adds. A game whose
    ``version`` is worked out each time adds it there itself; one that words the patch in its own way has a ``patch_note``."""
    patch = getattr(data.titles.get(SAME_FILE.get(key, key)), "patch", "")
    if game is not None and patch and not getattr(game, "patched", ""):
        game.patched = f", patched with {Path(patch).name}"
        if not isinstance(getattr(type(game), "version", None), property) and not getattr(game, "patch_note", ""):
            game.version += game.patched
    return game


def open_title(path):
    """The files of a folder or OBB, or a cartridge or disc image, when it is a known title, else ``None``."""
    from .ffrk.data import open_files
    from .pixel import open_folder, open_saved
    remaster = open_folder(path) or open_saved(path)                            # a Pixel Remaster: its Steam folder, or an unpacked Android package
    if remaster is not None:
        return remaster
    kept = open_files(path)                                 # Record Keeper: a folder or archive of 98,580 files, or its app
    if kept is not None:
        return kept
    image = None if Path(path).is_dir() else open_image(path)
    if image is not None:
        return image
    if all((Path(path) / n).is_file() for n in PSP_FILES) and _ff4_psp(path):                # the two files of that disc, copied out of it
        return TitleImage("ff4-psp", path, {n: (Path(path) / n).stat().st_size for n in PSP_FILES}, "USA, files of the disc")
    key = identify(archive_names(path))
    if key is None:
        return None
    path = Path(path)
    if path.is_dir():
        return TitleFiles(key, path, {p.name: p.read_bytes() for p in sorted(path.iterdir()) if p.is_file()})
    from .ffsentinel.tools import onepack
    _head, entries, data = onepack.read(path)
    return TitleFiles(key, path, {e["name"]: data[e["start"]:e["start"] + e["size"]] for e in entries})
