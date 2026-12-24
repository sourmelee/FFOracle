"""Final Fantasy IV and The After Years for Japanese phones: the loaded dumps of an edition, apart or joined.

The readers are FFSentinel's; formats and evidence are in its ``docs/games/ff4-phone.md``. A phone kept one chapter and one
scenario at a time, so a dump holds a part of the game; the S!-appli version has the maps of all 41 scenarios in one
file. Joined, a record comes from the latest chapter that fills it, equal maps and pictures are shown once, and every
piece says which dump it is from. The dialogue of the chapters 1 and 2 of Final Fantasy IV was never dumped: with the Japanese
cartridge loaded, its lines stand in, marked as such. The American cartridge gives the English names. Nothing here needs Tk.
"""
from __future__ import annotations

import hashlib
from collections import defaultdict
from dataclasses import dataclass, field, replace
from functools import cached_property
from pathlib import Path
from typing import Dict, List, Optional

from PIL import Image

from ..ffsentinel import load_json, tool
from .psp import BORROWED, disc_of, sha, sketch
from .psp import pictures as disc_pictures

LABELS = {"ff4-phone": "Phones", "ff4ay-phone": "The After Years, phones", "ff4ay-psp": "The After Years, PSP"}
TITLES = {"ff4-phone": "Final Fantasy IV for phones", "ff4ay-phone": "The After Years for phones", "ff4ay-psp": "The After Years on the PSP"}
PSP = "ff4ay-psp"
JOINED = "All dumps joined"
#: the two cartridges beside the phone version: field -> (edition, version) of the file that belongs there
JAPAN, USA = "ff4-lines", "ff4-names"
CARTRIDGES = {JAPAN: ("ff4-snes", "Japan"), USA: ("ff4-snes", "USA")}
COMPLETE = "S"                             # the slot of the S!-appli file; the others are numbers of chapters
VARIANT = 10_000                           # maps with one number and other content: number + VARIANT * k
WORLD = 1_000_000                          # the worlds have no numbers of their own
WORLDS = {"earth": "Overworld", "under": "Underworld", "luna": "Moon"}
PERSON, AREA, TILES, CHEST, DOOR, START = range(6)
SHOP, GO, FIGHT = 79, 65, 80
LOST = -1                                  # "command" of a line that stands in for a lost text
NOTHING = 0xFFFF
TESTS = 9000                               # maps from here on are the developers' own
UNNAMED = "名称未設定"                    # what the editor calls a map without a name


@dataclass(frozen=True)
class Part:
    """One archive of a dump: a chapter, or a scenario on top of its chapter."""
    dump: str                              # label of the dump
    name: str                              # "000", "101", "chapter", "scenario"
    label: str
    phone: object = field(repr=False)      # everything it can use
    own: object = field(repr=False)        # what it brings
    messages: Optional[list] = field(repr=False, default=None)         # None: its text was not dumped
    disc: object = field(repr=False, default=None, compare=False)      # the PSP disc, for a tale read from it (``psp.Disc``)
    tale: str = ""
    borrowed: bool = False                 # a tale of the disc that stands in for a chapter nobody dumped


@dataclass(frozen=True)
class Dump:
    slot: str
    label: str
    path: str
    chapter: int                           # -1: the complete S!-appli file
    title: str
    sha: str
    after_years: bool = False
    disc: object = field(repr=False, default=None, compare=False)
    tale: str = ""
    borrowed: bool = False


def chapter_label(edition: str, chapter: int) -> str:
    return f"Chapter {chapter}" if edition == "ff4-phone" else CHAPTERS[chapter] if chapter < len(CHAPTERS) else f"Chapter {chapter}"


#: The After Years: number in ``start.dat`` -> tale. 0, 2, 8 and 11 are in dumps (HIGH), the others follow from the order of release (MEDIUM)
CHAPTERS = ("0 Ceodore (with the prologue)", "1 Rydia", "2 Yang", "3 Palom", "4 Edge", "5 Porom", "6 Edward", "7 Kain", "8 The Lunarians", "Chapter 9", "Chapter 10", "11 Finale")


def identify(path) -> Optional[Dump]:
    """What a file is, when it is a dump of one of the two games. ``ValueError``: it is one, but empty."""
    P, path = tool("ff4_phone"), Path(path)
    with open(path, "rb") as fh:
        head = fh.read(80)
    if head[:2] == b"PK":
        if path.suffix.lower() != ".jar":
            return None
        import zipfile
        with zipfile.ZipFile(path) as jar:
            if "d000SB5" not in jar.namelist():
                return None
    elif head[4:16] != b"\xff" * 12:
        return None
    try:
        archives = P.open_file(str(path))
    except (ValueError, KeyError, OSError):
        return None
    if not archives:
        if path.stat().st_size == 64 + 778_240 and not any(path.read_bytes()[64:]):
            raise ValueError("This dump is blank: it holds no chapter.")
        return None
    files = archives[0][1]
    if "start.dat" not in files or "fld/level.dat" not in files:
        return None
    raw, later = files["start.dat"], P.after_years(files)
    whole = head[:2] == b"PK"
    title = raw[2:2 + raw[1]].decode("cp932", "replace")
    edition = "ff4ay-phone" if later else "ff4-phone"
    slot = COMPLETE if whole else str(raw[0])
    label = "S!-appli, complete" if whole else chapter_label(edition, raw[0]).removeprefix("Chapter ") if later else f"i-mode, chapter {raw[0]}"
    return Dump(slot, label, str(path), -1 if whole else raw[0], title, hashlib.sha256(path.read_bytes()).hexdigest(), later)


def open_dump(dump: Dump, chapters: Dict[int, str]) -> List[Part]:
    """The archives of a dump. ``chapters``: dumps of whole chapters, for scenarios whose chapter the S!-appli file lacks."""
    M = tool("ff4_phone_media")
    out = []
    if dump.disc is not None:
        phone = M.Phone(dump.disc.files(dump.tale))
        return [Part(dump.label, "chapter", dump.label, phone, phone, dump.disc.messages(dump.tale, dump.borrowed), dump.disc, dump.tale, dump.borrowed)]
    for name, phone in M.phones(dump.path, chapters.get(3) if dump.slot == COMPLETE else None):
        own = M.Phone(phone.archives[-1])
        known = getattr(phone, "own_text", True)
        label = dump.label if name == "chapter" else f"{dump.label}, " + ("chapter 0" if name == "000" else "downloaded scenario" if name == "scenario" else f"scenario {name}")
        out.append(Part(dump.label, name, label, phone, own, M.messages(phone) if known else None))
    return out


def clean(text: str) -> str:
    """A name of a map or a help text: ``;`` starts a new line on the phone."""
    return " ".join(text.replace(";", " ").replace("~", "").split())


class PhoneGame:
    """The chosen dumps of one edition. Parsed parts are kept."""
    kept = 24                              # map pictures in memory
    worlds = 0
    samples = ()

    def __init__(self, key: str, dumps: List[Dump], view: str = JOINED, japan=None, usa=None):
        self.key, self.all_dumps, self.japan, self.usa = key, dumps, japan, usa
        self.view = view if view in self.views else JOINED
        self.dumps = [d for d in dumps if self.view in (JOINED, d.label)]
        self.version = self.view if len(dumps) > 1 else dumps[0].label
        self.fingerprint = hashlib.sha256("".join(d.sha for d in self.dumps).encode()).hexdigest()
        self.fields = load_json("data/ff4_phone_fields.json")
        self.later = dumps[0].after_years
        self.disc = next((d.disc for d in dumps if d.disc is not None), None)
        self.members = self.fields["members"]["after_years" if self.later else "ff4"]
        self._images: Dict[int, tuple] = {}
        self._objects: Dict[int, dict] = {}

    @property
    def views(self) -> List[str]:
        return [JOINED] + [d.label for d in self.all_dumps]

    @cached_property
    def parts(self) -> List[Part]:
        chapters = {d.chapter: d.path for d in self.all_dumps}
        return [p for d in self.dumps for p in open_dump(d, chapters)]

    @cached_property
    def bases(self) -> List[Part]:
        """The parts with tables, the latest chapter first: where a record is taken from when dumps are joined."""
        order = {d.label: (not d.borrowed, d.chapter, i) for i, d in enumerate(self.dumps)}    # what is borrowed fills only what no dump has
        return sorted((p for p in self.parts if p.name in ("000", "chapter")), key=lambda p: order[p.dump], reverse=True)

    @cached_property
    def tables(self):
        from .tables import PhoneTables
        return PhoneTables(self)

    # ------------------------------------------------------------- maps
    @cached_property
    def _maps(self) -> Dict[int, tuple]:
        """Id -> (part, number, record, parts with the same record)."""
        seen, count, out = {}, defaultdict(int), {}
        for part in self.parts:
            for number, raw in part.own.map_files().items():
                if (number, raw) in seen:
                    out[seen[number, raw]][3].append(part)
                    continue
                key = seen[number, raw] = number + VARIANT * count[number]
                count[number] += 1
                out[key] = (part, number, raw, [part])
        self._variants = count
        return dict(sorted(out.items(), key=lambda x: (x[0] % VARIANT, x[0])))

    @cached_property
    def _worlds(self) -> Dict[int, tuple]:
        """Id -> (part, number of the world in its files, world, parts with the same)."""
        M, seen, out = tool("ff4_phone_media"), {}, {}
        for part in self.parts:
            for k, world in M.worlds(part.own).items():
                same = seen.setdefault((world["name"], bytes(world["tiles"])), WORLD + len(seen))
                if same in out:
                    out[same][3].append(part)
                else:
                    out[same] = (part, k, world, [part])
        return out

    @property
    def world_numbers(self):
        return tuple(self._worlds)

    @cached_property
    def map_numbers(self) -> tuple:
        return (*self._worlds, *self._maps)

    def source(self, number: int) -> Part:
        return (self._worlds if number in self._worlds else self._maps)[number][0]

    def own_number(self, number: int) -> int:
        return self._maps[number][1]

    def sources(self, number: int) -> List[str]:
        return [p.label for p in (self._worlds if number in self._worlds else self._maps)[number][3]]

    def header(self, number: int) -> dict:
        return self._parsed(number)

    def _parsed(self, number):
        cache = self.__dict__.setdefault("_records", {})
        if number not in cache:
            cache[number] = tool("ff4_phone_media").field_map(self._maps[number][2])
        return cache[number]

    def there(self, part: Part, number: int) -> Optional[int]:
        """Id of the map that a door or command of ``part`` means."""
        same = [i for i in range(number, number + VARIANT * max(self._variants.get(number, 1), 1), VARIANT) if i in self._maps]
        return next((i for i in same if part in self._maps[i][3]), next((i for i in same if self._maps[i][0].name[:1] == part.name[:1]), same[0] if same else None))

    def map_label(self, number: int) -> str:
        """Number and name, for a list; maps that share a number say where they are from."""
        if number in self._worlds:
            return self.place(number)
        part, own, _raw, _parts = self._maps[number]
        return f"{own}  {self.place(number)}" + (f"   [{part.label.split(', ')[-1]}]" if self._variants[own] > 1 else "")

    def place(self, number: int) -> str:
        """The name in the file, and the American one of the same map of the cartridge."""
        if number in self._worlds:
            name = WORLDS[self._worlds[number][2]["name"]]
            many = sum(w[2]["name"] == self._worlds[number][2]["name"] for w in self._worlds.values()) > 1
            return name + (f" ({self._worlds[number][0].label})" if many else "")
        own, english = clean(self._maps[number][2][:32].split(b"\0")[0].decode("cp932", "replace")), self._english_place(self._maps[number][1])
        own = "" if own == UNNAMED else own
        if not english and own and self.disc is not None:
            english = self.disc.english(own)
        return f"{own}  ({english})" if own and english else own or english

    def _english_place(self, number: int) -> str:
        partner = None if self.later or self.usa is None or number >= TESTS else tool("ff4_phone_snes").partner(number)
        if partner is None:
            return ""
        name = self.usa.place(partner)
        return "" if name == "D" else name

    def map_image(self, number: int):
        """(image, pixels per tile). The worlds are drawn at half size."""
        if number not in self._images:
            M = tool("ff4_phone_media")
            if number in self._worlds:
                part, k, _world, _parts = self._worlds[number]
                w, h, rows = M.world_picture(part.phone, k)
                result = Image.frombytes("RGB", (w, h), b"".join(rows)).resize((w // 2, h // 2), Image.Resampling.BOX), 8
            elif self.source(number).disc is not None:
                scene = self.scene(number)
                result = (self.disc.draw(*scene), 32) if scene else (sketch(self._parsed(number)), 16)
            else:
                w, h, rows = M.map_picture(self.source(number).phone, self._parsed(number))
                result = Image.frombytes("RGB", (w, h), b"".join(bytes(r) for r in rows)), 16
            if len(self._images) >= self.kept:
                self._images.pop(next(iter(self._images)))
            self._images[number] = result
        return self._images[number]

    def scene(self, number: int) -> Optional[tuple]:
        """(file, layout) of the PSP's picture of a map read from the disc."""
        part = self.source(number)
        return part.disc.scene_of(part.tale, self._maps[number][1]) if part.disc is not None else None

    def objects(self, number: int) -> dict:
        """People, points that start something, doors and chests of a map or world."""
        if number in self._objects:
            return self._objects[number]
        M, part, found = tool("ff4_phone_media"), self.source(number), {"exits": [], "triggers": [], "people": [], "chests": []}
        if number in self._worlds:
            table = M.world_table(part.phone)
            for door in table["doors"][self._worlds[number][1]] if table else ():
                to = self.there(part, door["map"])
                found["exits"].append({"x": door["x"], "y": door["y"], "wide": max(door["width"], 1), "high": max(door["height"], 1), "to": door["map"], **({"map": to} if to is not None else {})})
        else:
            for index, (e, script) in enumerate(self._parsed(number)["events"]):
                item = {"x": e[1], "y": e[2], "wide": max(e[3], 1), "high": max(e[4], 1), "id": e[0], "index": index, "raw": e, "commands": len(script)}
                if e[5] == PERSON:
                    found["people"].append({**item, "wide": 1, "high": 1, "picture": M.s16(e, 18) - 1})
                elif e[5] == CHEST:
                    found["chests"].append({**item, "number": VARIANT * number + index})
                elif e[5] == DOOR:
                    to = M.s16(e, 22)
                    to = number if to == -1 else self.there(part, to)
                    found["exits"].append({**item, "to": M.s16(e, 22), "to_x": e[25], "to_y": e[26], **({"map": to} if to is not None else {})})
                elif e[5] != TILES or script:
                    found["triggers"].append(item)
        self._objects[number] = found
        return found

    def line(self, kind: str, item: dict) -> str:
        """One line about a person, point, door or chest."""
        M = tool("ff4_phone_media")
        if kind == "exits":
            if "map" not in item:
                return f"to map {item['to']}, which is not in the loaded dumps"
            return f"to {self.map_label(item['map'])}" + (f" at {item['to_x']},{item['to_y']}" if "to_x" in item else "")
        if kind == "chests":
            return self.tables.chest_text(item)
        when = f", if {M.condition(item['raw'][7], item['raw'][8:18])}" if item["raw"][6] else ""
        look = f", picture {item['picture']}" if kind == "people" else ""
        what = M.KINDS[item["raw"][5]] if item["raw"][5] < len(M.KINDS) else str(item["raw"][5])
        return f"{what} {item['id']}{look}, {item['commands']} commands{when}"

    @staticmethod
    def starts(item: dict, summary: str) -> bool:
        return summary.startswith(f"{item['id']} ")

    def encounters(self, number: int) -> List[tuple]:
        """[(share, phase of the moon or 0, formation)] of a map."""
        return [] if number in self._worlds else self._parsed(number)["encounters"]

    def notes(self, number: int) -> List[str]:
        """What the Maps page writes beside a map."""
        where = self.sources(number)
        lines = ["from " + "; ".join(where[:4]) + (f" and {len(where) - 4} more" if len(where) > 4 else "")]
        if number in self._worlds:
            return lines + ["", "Encounters depend on the place:", "Data Browser, Encounters of the worlds."]
        h = self._parsed(number)
        if self.source(number).disc is not None:
            scene, borrowed = self.scene(number), self.source(number).borrowed
            lines += ["This chapter was never dumped from a phone: map, words and picture are " + BORROWED + "."] if borrowed else []
            lines += [f"picture: {'/'.join(scene)} of the disc, in the art of the PSP",
                      f"found by its shape: {self.disc.alike(scene, h['ground']):.0%} of the squares do the same"] if scene else ["no picture of the disc has this shape: the squares are shown by what they do"]
        lines += [f"{h['width']} x {h['height']} tiles, " + " and ".join(f"tileset {t}, palette {p}" for t, p in zip(h["tilesets"], h["palettes"]) if t != 255),
                  f"music {self.song_title(h['song'])}", f"music of battles {self.song_title(h['battle_song'])}", f"battle background {h['background']}, on water {h['water_background']}"]
        if h["encounters"]:
            lines += ["", f"encounter rate {h['encounter_rate']}"]
            lines += [f"  {share}: {self.tables.name('formations', n)}" + (f" (moon phase {moon - 1})" if moon else "") for share, moon, n in h["encounters"]]
        partner = None if self.later or self._maps[number][1] >= TESTS else tool("ff4_phone_snes").partner(self._maps[number][1])
        if partner is not None:
            lines += ["", f"Super Famicom: map {partner}" + (f", {self.japan.place(partner)}" if self.japan else "")]
        if self.source(number).messages is None:
            lines += ["", "The text of this chapter was never dumped." + (" The scripts show the lines of the cartridge." if self.japan else
                      " Load the Japanese cartridge in Project > Sources to see its lines in the scripts.")]
        return lines

    # ----------------------------------------------------------- events
    def script(self, number: int, index: int) -> List[tuple]:
        """[(command, operands)] of a point of a map."""
        return self._parsed(number)["events"][index][1]

    def lost_lines(self, number: int, index: int) -> tuple:
        """(what, [text]) of the cartridge for a point whose text is lost; see ``tools/ff4_phone_snes.py``."""
        part = self.source(number)
        if part.messages is not None or self.japan is None or self.later:
            return None, []
        e = self._parsed(number)["events"][index][0]
        return tool("ff4_phone_snes").lost_lines(self.japan, part.name, self._maps[number][1], e[0], e[5] == PERSON)

    # ------------------------------------------------------------- text
    def texts(self) -> Dict[str, object]:
        """Label -> function that returns the lines."""
        out, told = {}, {}
        for part in self.parts:
            if part.messages and part.name in ("000", "chapter"):
                told.setdefault(repr(part.messages), part)
        for part in told.values():
            out["Dialogue" if len(told) == 1 else f"Dialogue: {part.dump}"] = lambda p=part: [f"{who}: {text}" if who else text for who, text in p.messages]
        for key, label in (("monsters", "monsters"), ("items", "items"), ("spells", "spells"), ("commands", "commands")):
            out[f"Names: {label}"] = lambda k=key: self._column(k, "jp")
        for key in ("items", "spells", "commands"):
            out[f"Help: {key}"] = lambda k=key: self._column(k, "desc")
        out["Names: maps"] = lambda: [self.place(n) for n in self._maps]
        return out

    def _column(self, table, name):
        rows = {row.id: getattr(row, name) for row in self.tables.rows(table)}
        return [rows.get(i, "") for i in range(max(rows, default=-1) + 1)]

    # --------------------------------------------------------- pictures
    def pictures(self, kind: str):
        from .pictures import pictures
        if self.key == PSP:
            return disc_pictures(self, kind)
        return pictures(self, kind)

    def picture_of(self, table: str, row) -> Optional[tuple]:
        """(gallery page, key) of the picture of a record, for the Data Browser."""
        if table == "monsters" and self.key == PSP:
            return "monsters", f"monster{row.id:03d}_0"
        if table == "monsters":
            return "monsters", f"monster{int(row.fields['picture']):03d}_{int(row.fields['palette'])}"
        if table == "characters":
            return "characters", f"figure{int(row.fields['figure']):03d}_{int(row.fields['figure_palette'])}"
        return None

    # ------------------------------------------------------------ music
    @cached_property
    def _tracks(self) -> List[dict]:
        """Songs, then jingles and sounds, once for each content."""
        mfi, seen, out = tool("mfi"), {}, []
        for dump in reversed(self.dumps):
            if dump.slot == COMPLETE or dump.disc is not None:
                continue
            for name, raw in mfi.archive(dump.path).items():
                _archive, kind, number = name.rsplit("_", 2)
                if raw in seen:
                    seen[raw]["from"].append(dump.label)
                    continue
                entry = {"kind": kind, "number": int(number), "title": mfi.Song(raw).parts.get("titl", b"").decode("cp932", "replace").strip("\0 \u3000"), "raw": raw, "from": [dump.label]}
                seen[raw] = entry
                out.append(entry)
        return sorted(out, key=lambda t: (t["kind"] != "song", t["number"]))

    def song_title(self, number: int) -> str:
        title = next((t["title"] for t in self._tracks if t["kind"] == "song" and t["number"] == number), "")
        return "none" if number < 0 else f"{number} {title}".rstrip()

    @cached_property
    def song_uses(self) -> Dict[int, List[str]]:
        where = defaultdict(list)
        for number in self._maps:
            h, place = self._parsed(number), self.place(number)
            for song, text in ((h["song"], place), (h["battle_song"], f"battles: {place}")):
                if song >= 0 and place and text not in where[song]:
                    where[song].append(text)
        return where

    @cached_property
    def songs(self) -> List[dict]:
        """``{number, name, title, where, make}``; ``make()`` returns a MIDI file. The S!-appli version has the same songs in a format that is not read."""
        names, out = set(), []
        if self.key == PSP:
            return [{"number": i, "name": f"song{i:03d}", "title": title, "where": [], "ext": ".at3", "make": lambda p=path: self.disc.archive.raw(p)} for i, (path, title) in enumerate(self.disc.songs())]
        for t in self._tracks:
            name = f"{t['kind']}{t['number']:03d}"
            while name in names:
                name += "b"
            names.add(name)
            out.append({"number": t["number"], "name": name, "title": t["title"], "where": self.song_uses.get(t["number"], []) if t["kind"] == "song" else ["effects and menus"],
                        "make": lambda raw=t["raw"]: tool("mfi").Song(raw).midi()})
        return out


# ------------------------------------------------------------------ what is loaded
def fields_of(key: str) -> str:
    return key + ":"


def dumps_of(data, key: str) -> List[Dump]:
    """The loaded dumps of an edition: the complete file, then by chapter. Dumps with one label get a number."""
    disc = disc_of(data) if key in (PSP, "ff4ay-phone") else None
    if key == PSP:
        return [Dump(tale, disc.title(tale), disc.path, i, disc.title(tale), sha(disc, tale), True, disc, tale) for i, tale in enumerate(disc.tales)] if disc else []
    found = [files.dump for name, files in data.titles.items() if name.startswith(fields_of(key))]
    if disc and found:                                      # the tales that no loaded dump has
        have = {d.chapter for d in found}
        found += [Dump(tale, f"{disc.title(tale)} ({BORROWED})", disc.path, i, disc.title(tale), sha(disc, tale), True, disc, tale, True) for i, tale in enumerate(disc.tales) if i not in have]
    out, labels = [], set()
    for dump in sorted(found, key=lambda d: d.chapter):
        label, n = dump.label, 2
        while label in labels:
            label, n = f"{dump.label} ({n})", n + 1
        labels.add(label)
        out.append(dump if label == dump.label else replace(dump, label=label))
    return out


def cartridge(data, field_key: str):
    """The Japanese or American cartridge beside the phone version: from its own field, else the one loaded as an edition."""
    edition, version = CARTRIDGES[field_key]
    files = data.titles.get(field_key) or data.titles.get(edition)
    if files is None or not files.version.startswith(version) or "Easy" in files.version:
        return None
    if getattr(files, "reader", None) is None:
        files.reader = tool("ff4_snes_media").Media(files.path)
    return files.reader


def chosen_view(data, key: str) -> str:
    return getattr(data, "phone_views", {}).get(key, JOINED)


def choose_view(data, key: str, view: str) -> None:
    """Show one dump, or all joined, on every page of the edition."""
    if not hasattr(data, "phone_views"):
        data.phone_views = {}
    if data.phone_views.get(key, JOINED) != view:
        data.phone_views[key] = view
        data._notify()


def game_of(data, key: str, view: Optional[str] = None) -> Optional[PhoneGame]:
    """The loaded dumps of an edition as a game, shared by every page, or ``None``. ``view``: else the chosen one."""
    dumps = dumps_of(data, key)
    if not dumps:
        return None
    japan, usa = (cartridge(data, k) for k in (JAPAN, USA))
    view = view or chosen_view(data, key)
    wanted = (tuple((d.label, d.path, d.sha) for d in dumps), id(japan), id(usa), key, view)
    games = data.__dict__.setdefault("_phone_games", {})
    if wanted not in games:
        for old in [k for k in games if k[3] == key and k[:3] != wanted[:3]]:
            del games[old]
        games[wanted] = PhoneGame(key, dumps, view, japan, usa)
    return games[wanted]
