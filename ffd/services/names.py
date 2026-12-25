"""Names for everything in Final Fantasy Dimensions / Legends that the files number: maps, songs,
sounds, tilesets, battle backgrounds, effects and their pictures, field sprites, formations.

A name comes from the game's own text where there is one (map names, spells, items, monsters, jobs),
from the developers' lists (``dbgmes.dat``, the titles inside the i-mode songs), or from where the
thing is used ("Rusalka, Gardenia +3").  Nothing is stored: English labels of the developers' names
are ours (``ffsentinel/data/ffd_names.json``), the rest is read from the user's files."""
from __future__ import annotations

import json
import re
import struct
import unicodedata
from collections import Counter, defaultdict
from functools import cached_property
from pathlib import Path
from typing import Dict, List, NamedTuple, Optional, Tuple

DATA = Path(__file__).resolve().parents[1] / "titles" / "ffsentinel" / "data" / "ffd_names.json"
BANKS = ("music", "jingles", "sound_effects")
LANGUAGES = ("ja", "en", "fr", "zh_cn", "zh_tw", "ko")
#: names of records that hold nothing ("deleted")
EMPTY_SLOTS = {"削除", "-"}
#: what the records of each bank of ``btlefc_sp.dat`` are played by
EFFECT_BANKS = ("damage and misses", "casting and throwing", "throw", "monster actions", "spells and weapons", "summons", "bosses and scenes", "scenes of the story")
SYSTEM_EFFECTS = {0: "Damage numbers", 1: "Miss", 2: "Stun", 3: "Critical"}


def _labels() -> dict:
    return json.loads(DATA.read_text(encoding="utf-8"))


def places(counter, limit=3) -> str:
    """"Rusalka, Gardenia +3" from a Counter of names, most used first, maps without a name of their own last."""
    names = sorted((n for n, _c in Counter(counter).most_common() if n), key=lambda n: n.startswith("map "))
    rest = len(names) - limit
    return ", ".join(names[:limit]) + (f" +{rest}" if rest > 0 else "")


def unique(names, limit=3) -> str:
    """The first different names of a list, with the number of the others."""
    return places(Counter(dict.fromkeys((n for n in names if n and n not in EMPTY_SLOTS), 1)), limit)


class MapInfo(NamedTuple):
    group: int
    pack: int
    map_id: int
    name: str                    # "" when the header has no name
    name_id: int
    width: int
    height: int
    bgm: int
    battle_bgm: int
    battle_bg: int
    battle_bg_variant: int
    water_bg: int
    water_bg_variant: int
    encounter_ratio: int
    tilesets: tuple              # (mc number, palette) of the two sheets
    layers: int


class EffectEvent(NamedTuple):
    frame: int
    sound: int


# ------------------------------------------------------------------ effect archive
def effect_index(raw: bytes) -> List[int]:
    """Entries per bank of ``btlefc_sp.dat`` / ``btlanm_sp.dat``."""
    n = struct.unpack_from("<i", raw, 0)[0]
    return [struct.unpack_from("<i", raw, struct.unpack_from("<i", raw, 4 + 4 * b)[0])[0] for b in range(n)]


def _record(raw, bank, entry) -> int:
    base = struct.unpack_from("<i", raw, 4 + 4 * bank)[0]
    return base + struct.unpack_from("<i", raw, base + 4 + 4 * entry)[0]


def effect_parts(raw: bytes, bank: int, entry: int) -> dict:
    """What a record of ``btlefc_sp.dat`` uses: ``images`` and ``animations`` and nested ``effects``
    as (group, entry), and ``sounds`` as (frame, number).

    Event layers (type 1): track 1 = a sound at a frame (values in section 22), track 3 = the colour
    of the background (``MtxEfcData::SetViewParam``, read by ``BattleClass::BattleMain``)."""
    p = _record(raw, bank, entry)
    sec = struct.unpack_from("<24i", raw, p)
    at = lambda i: p + sec[i]
    duration, count = struct.unpack_from("<2i", raw, at(0))
    out = {"duration": duration, "images": [], "animations": [], "effects": [], "sounds": [], "background": []}
    for k in range(count):
        kind, sort, a, b, tracks, first, _child, _pad = struct.unpack_from("<8h", raw, at(1) + 16 * k)
        if kind == 1:
            for i in range(tracks):
                _ch, keys, key0, _loops, _loop0 = struct.unpack_from("<5h", raw, at(2) + 10 * (first + i))
                for j in range(keys):
                    frame, _mode, value = struct.unpack_from("<3h", raw, at(3) + 6 * (key0 + j))
                    if i == 1:
                        out["sounds"].append(EffectEvent(frame, struct.unpack_from("<h", raw, at(22) + 2 * value)[0]))
                    elif i == 3:
                        out["background"].append(frame)
        elif sort == 1:
            out["images"].append((a, b))
        elif sort in (2, 3):
            out["animations"].append((a, b))
        elif sort == 4:
            out["effects"].append((a, b))
    out["sounds"].sort()
    return out


def animation_images(raw: bytes, bank: int, entry: int) -> List[Tuple[int, int]]:
    """(group, entry) of the ``efcimg`` pictures that an animation of ``btlanm_sp.dat`` binds."""
    p = _record(raw, bank, entry)
    q = p + struct.unpack_from("<i", raw, p)[0]
    n = struct.unpack_from("<h", raw, q + 6)[0]
    return [struct.unpack_from("<2h", raw, q + 8 + 4 * i) for i in range(max(0, min(n, 64)))]


# ------------------------------------------------------------------ Android
class AndroidNames:
    """Names of the numbered things of an ``.obb``."""

    def __init__(self, files, tables, language="en"):
        """``files``: file name -> bytes; ``tables``: the :class:`DataContext` of the same source."""
        self.files, self.tables, self.language = files, tables, language
        self.labels, self._messages = _labels(), {}

    def _get(self, name) -> Optional[bytes]:
        return self.files.get(name)

    def text(self, asset, i, fallback="") -> str:
        rows = self.tables.sysmsg().get(asset) or []
        if not 0 <= i < len(rows):
            return fallback
        name = (rows[i].get(self.language) or "").strip()
        ja = rows[i].get("ja") or ""
        return name or self.labels["maps"].get(ja, ja if asset != "MapName" else "") or fallback

    # ---- dialogue
    def message(self, scenario: int, number: int) -> Tuple[str, str]:
        """(speaker, text) of a message of ``msg{scenario}``; the Japanese one where the language has none."""
        rows = self.messages(scenario)
        if not 0 <= number < len(rows):
            return "", ""
        k = 2 * LANGUAGES.index(self.language)
        row = rows[number]
        return (row[k + 1], row[k]) if row[k] else (row[1], row[0])

    def messages(self, scenario: int) -> List[List[str]]:
        """The records of a scenario: text and speaker in six languages."""
        if scenario not in self._messages:
            from ..text.parser import parse_story_msd
            raw = self._get(f"msg{scenario}.dat")
            self._messages[scenario] = parse_story_msd(raw) if raw else []
        return self._messages[scenario]

    # ---- maps
    @cached_property
    def map_records(self) -> Dict[Tuple[int, int], bytes]:
        """(group, map number) -> its record."""
        from ..maps.mobile import parse_mpkh_index
        out = {}
        for name in sorted(self.files):
            m = re.fullmatch(r"mpkh(\d+)\.dat", name)
            for pack, entries in enumerate(parse_mpkh_index(self._get(name) or b"")) if m else ():
                blob = self._get(f"mpk{m[1]}_{pack}.dat") or b""
                for map_id, off, size in entries:
                    if size > 0 and 0 <= off <= len(blob) - size:
                        out[int(m[1]), map_id] = bytes(blob[off:off + size])
        return out

    @cached_property
    def maps(self) -> Dict[Tuple[int, int], MapInfo]:
        """(group, map number) -> what its header says."""
        from ..field.map_header import load_map_info
        from ..maps.mobile import parse_mpkh_index
        out = {}
        for name in sorted(self.files):
            m = re.fullmatch(r"mpkh(\d+)\.dat", name)
            if not m:
                continue
            group = int(m[1])
            for pack, entries in enumerate(parse_mpkh_index(self._get(name) or b"")):
                blob = self._get(f"mpk{group}_{pack}.dat") or b""
                for map_id, off, size in entries:
                    if size <= 0 or off < 0 or off + size > len(blob):
                        continue
                    h = load_map_info(blob, off + 4)
                    w = h["words"]
                    name_id = w[0x5b4]
                    chips = tuple((mc, pal) for what, _slot, mc, pal in
                                  (x for x in h["hooks"] if x[0].endswith("LoadChipImage")) if mc >= 0)
                    out[group, map_id] = MapInfo(
                        group, pack, map_id, self.text("MapName", name_id) if name_id > 0 else "", name_id,
                        w[0xdc18], w[0xdc1c], w[0xdc5c], w[0xaec], w[0xad8], w[0xadc], w[0xae0], w[0xae4],
                        w[0xad4], chips, w[0xdc38])
        return out

    def group_name(self, group: int) -> str:
        """A map group is a scenario: its title."""
        return self._scenarios.get(group, "")

    @cached_property
    def _scenarios(self) -> Dict[int, str]:
        """Section 12 of ``system_message.dat``: three titles in six languages per scenario."""
        raw = self._get("system_message.dat")
        out = {}
        if raw:
            start = struct.unpack_from("<I", raw, 4 * 12)[0]
            count, p = struct.unpack_from(">H", raw, start)[0], start + 2
            for i in range(count):
                row = []
                for _ in range(18):
                    n = struct.unpack_from(">H", raw, p)[0]
                    row.append(" ".join(raw[p + 2:p + 2 + n].decode("utf-8", "replace").split()))
                    p += 3 + n
                number, title, short = row[3:6]
                out[i] = number if ":" in number or not (title or short) else (
                    f"{number}: {title}" if title and not title.startswith(number) else title or short)
        return out

    def japanese_map_name(self, name_id: int) -> str:
        rows = self.tables.sysmsg().get("MapName") or []
        return rows[name_id]["ja"].strip() if 0 < name_id < len(rows) else ""

    @cached_property
    def english_places(self) -> Dict[str, str]:
        """Japanese map name without spaces -> English name."""
        return {"".join(row["ja"].split()): " ".join(row["en"].split())
                for row in self.tables.sysmsg().get("MapName") or [] if row["ja"].strip() and row["en"].strip()}

    def where(self, key) -> str:
        """A map as a place: its name, or its number and scenario ("map 10, Prologue/Dawn")."""
        return self.maps[key].name or f"map {key[1]}, {self.group_name(key[0])}"

    def map_name(self, group, map_id, default="") -> str:
        info = self.maps.get((group, map_id))
        return (info.name if info else "") or default

    # ---- sounds
    def sound(self, bank: int, number: int) -> str:
        """The label of ``snd{bank}_{number}.dat``: the developers' name in English, else its use."""
        rows = self.labels["android_sound_effects"] if bank == 2 else None
        if rows and str(number) in rows:
            return rows[str(number)]
        rows = self.labels[BANKS[bank]]
        return rows[number] if 0 <= number < len(rows) else ""

    @cached_property
    def sound_names(self) -> Dict[Tuple[int, int], dict]:
        """(bank, number) -> the developers' names per language (``dbgmes.dat``)."""
        raw, out = self._get("dbgmes.dat"), {}
        if not raw:
            return out
        n, p, rows = struct.unpack_from(">H", raw, 0)[0], 2, []
        for _ in range(n):
            row = []
            for _ in range(15):
                row.append(raw[p + 1:p + 1 + raw[p]].decode("utf-8", "replace"))
                p += 1 + raw[p]
            rows.append(row)
        start = 0
        for bank, name in enumerate(BANKS):
            for i in range(len(self.labels[name])):
                if start + i < n:
                    out[bank, i] = rows[start + i]
            start += len(self.labels[name])
        return out

    def loops(self, bank: int) -> set:
        """Numbers of the songs (``bgm_loop.dat``) or sounds (``se_setting.dat``) that repeat."""
        raw = self._get("bgm_loop.dat" if bank == 0 else "se_setting.dat") if bank != 1 else None
        return {i for i in range(raw[0] << 8 | raw[1]) if raw[2 + i]} if raw else set()

    @cached_property
    def song_places(self) -> Dict[int, Counter]:
        out = defaultdict(Counter)
        for key, m in self.maps.items():
            out[m.bgm][self.where(key)] += 1
        return out

    # ---- pictures of the maps
    @cached_property
    def tilesets(self) -> Dict[Tuple[int, int], Counter]:
        """(mc number, palette) -> the maps that use it; palette -1 for all of them."""
        out = defaultdict(Counter)
        for key, m in self.maps.items():
            for mc, pal in m.tilesets:
                out[mc, pal][self.where(key)] += 1
                out[mc, -1][self.where(key)] += 1
        return out

    @cached_property
    def backgrounds(self) -> Dict[Tuple[int, int], Counter]:
        """(background, variant) -> the maps whose battles show it."""
        out = defaultdict(Counter)
        for key, m in self.maps.items():
            if m.encounter_ratio or m.battle_bg:
                out[m.battle_bg, m.battle_bg_variant][self.where(key)] += 1
            if m.water_bg:
                out[m.water_bg, m.water_bg_variant][self.where(key) + " (water)"] += 1
        return out

    @cached_property
    def sprite_places(self) -> Dict[Tuple[int, int], Counter]:
        """(model, palette) of ``fldchr`` -> names of the maps whose events stand there with it."""
        from ..events.android import parse_android_event_pack
        out = defaultdict(Counter)
        for key, raw in self.map_records.items():
            for event in parse_android_event_pack(raw)["events"]:
                out[event["chara_img"], event["chara_var"]][self.where(key)] += 1
        return out

    # ---- pictures by file name
    def picture(self, stem: str) -> str:
        """What a picture file shows, or "" ("mc17_0", "btlbg2_1", "efcimg0_4_1", "fldchr2_0")."""
        m = re.fullmatch(r"(mc|btlbg|efcimg|fldchr)(\d+)_(\d+)(?:_(\d+))?", stem)
        if not m:
            return ""
        a, b = int(m[2]), int(m[3])
        if m[1] == "mc":
            return places(self.tilesets.get((a, b)) or self.tilesets.get((a, -1)) or Counter(), 3)
        if m[1] == "btlbg":
            return places(self.backgrounds.get((a, b)) or Counter(), 3)
        if m[1] == "fldchr":
            found = places(self.sprite_places.get((a, b)) or Counter(), 2)
            return f"seen in {found}" if found else ""
        if a == 0 and m[4] is not None and self.weapon_pictures.get((b, int(m[4]))):
            return unique(self.weapon_pictures[b, int(m[4])], 3)
        return unique(self.pictures.get((a, b), ()), 3)

    # ---- effects
    @cached_property
    def _scripts(self):
        from .scripts import BscService
        try:
            return BscService(_Files(self.files), self.tables)
        except (FileNotFoundError, ValueError):
            return None

    @cached_property
    def _coloured(self) -> List[Tuple[int, int, str]]:
        """[(entry of bank 4, its colour, name)] of spells and of the hits of weapons; colour 0 = as drawn."""
        word = lambda b, o: b[o] << 8 | b[o + 1]
        return ([(word(r.body, o) - 1, r.body[o + 2], r.name) for r in self.tables.rows("magic") for o in (37, 40, 43)]
                + [(word(r.body, 48) - 1, r.body[50], r.name) for r in self.tables.rows("items") if 0 < r.body[0] < 16])

    def colour_names(self, bank, entry) -> Dict[int, str]:
        """Colour of an effect -> what is shown in it."""
        out = defaultdict(list)
        for number, colour, name in self._coloured if bank == 4 else ():
            if number == entry and name:
                out[colour].append(name)
        return {colour: unique(names) for colour, names in out.items()}

    def weapons(self, _bank, _entry) -> List[Tuple[str, int, int]]:
        """[(name, picture, palette)] of what a member can hold in the hand."""
        return [(r.name, r.body[43], r.body[44]) for r in self.tables.rows("items") if 0 < r.body[0] < 16 and r.name]

    @cached_property
    def effect_users(self) -> Dict[Tuple[int, int], List[str]]:
        """(bank, entry) of ``btlefc_sp.dat`` -> names of what plays it."""
        out = defaultdict(list)

        def add(bank, entry, name):
            if entry >= 0 and name and name not in out[bank, entry]:
                out[bank, entry].append(name)

        for entry, _colour, name in self._coloured:
            add(4, entry, name)
        for r in self.tables.rows("magic"):
            add(1, r.body[46] - 1, r.name and r.name + " (casting)")
        for r in self.tables.rows("items"):
            if 0 < r.body[0] < 16:
                add(1, r.body[45] if r.body[45] != 61 else -1, r.name + " (thrown)")
        svc = self._scripts
        for bank in (0, 1) if svc else ():
            for sid, label, empty in svc.scripts(bank):
                if empty:
                    continue
                name = re.sub(r"^(magic|cmd) \d+ ", "", label.split(";")[0]) if bank else label
                for line in svc.listing(bank, sid)[1]:
                    raw = bytes.fromhex(line.raw)
                    if raw[:1] == b"\x1b" and len(raw) >= 6:                 # EFFECT
                        add(raw[3] + 1, struct.unpack_from(">h", raw, 4)[0], name)
                    elif raw[:1] in (b"\x1d", b"\x66") and len(raw) >= 4:    # WAIT_EFFECT, ATTACK_EFFECT
                        add(raw[1] + 1, struct.unpack_from(">h", raw, 2)[0], name)
        for i, name in SYSTEM_EFFECTS.items():
            add(0, i, name)
        return out

    @cached_property
    def effects(self) -> Dict[Tuple[int, int], dict]:
        """Every record with its parts, users and the pictures it reaches."""
        raw, anm = self._get("btlefc_sp.dat"), self._get("btlanm_sp.dat")
        out = {}
        if not raw:
            return out
        counts = effect_index(anm) if anm else []
        for bank, n in enumerate(effect_index(raw)):
            for entry in range(n):
                part = effect_parts(raw, bank, entry)
                pictures = list(part["images"])
                for a, b in part["animations"]:
                    if a in (3, 4) + tuple(range(6, len(counts))) and 0 <= b < counts[a]:
                        pictures += animation_images(anm, a, b)
                part["pictures"] = list(dict.fromkeys(pictures))
                out[bank, entry] = part
        return out

    @cached_property
    def effect_places(self) -> Dict[Tuple[int, int], Counter]:
        """(bank, entry) -> names of the maps whose events show it (command 0x25)."""
        from ..events.android import parse_android_event_pack
        out = defaultdict(Counter)
        for key, raw in self.map_records.items():
            for event in parse_android_event_pack(raw)["events"]:
                for line in event["scripts"]:
                    if len(line) > 2 and line[0] == 0x25:
                        out[line[1], line[2]][self.where(key)] += 1
        return out

    def _users_of(self, bank, entry) -> List[str]:
        """What plays a record, or else the record that contains it, or else the scenes that show it."""
        def own(key):
            return self.effect_users.get(key) or [f"scene in {n}" for n, _c in self.effect_places.get(key, Counter()).most_common()]
        return own((bank, entry)) or [u for parent in self._parents.get((bank, entry), ()) for u in own(parent)]

    def _first_user(self, bank, entry) -> str:
        return next(iter(self._users_of(bank, entry)), "")

    def effect_name(self, bank, entry, limit=3) -> str:
        """"Fire, Fira +2" for a record."""
        return unique(self._users_of(bank, entry), limit)

    @cached_property
    def _parents(self) -> Dict[Tuple[int, int], list]:
        out = defaultdict(list)
        for key, part in self.effects.items():
            for child in part["effects"]:
                if child != key:
                    out[child].append(key)
        return out

    @cached_property
    def pictures(self) -> Dict[Tuple[int, int], List[str]]:
        """(group, entry) of ``efcimg`` -> names of the effects and weapons that show it."""
        out = defaultdict(list)
        for key, part in self.effects.items():
            name = self._first_user(*key)
            for picture in part["pictures"]:
                if name and name not in out[picture]:
                    out[picture].append(name)
        for r in self.tables.rows("items"):
            if 0 < r.body[0] < 16 and r.name:
                users = out[0, r.body[43]]
                if r.name not in users:
                    users.append(r.name)
        return out

    @cached_property
    def weapon_pictures(self) -> Dict[Tuple[int, int], List[str]]:
        """(sheet, palette) of ``efcimg0`` -> the weapons that use it in the hand."""
        out = defaultdict(list)
        for r in self.tables.rows("items"):
            if 0 < r.body[0] < 16 and r.name and r.name not in out[r.body[43], r.body[44]]:
                out[r.body[43], r.body[44]].append(r.name)
        return out

    @cached_property
    def sound_users(self) -> Dict[int, List[str]]:
        """Sound effect -> names of the effects and scripts that play it."""
        out = defaultdict(list)
        for key, part in self.effects.items():
            name = self._first_user(*key)
            for event in part["sounds"]:
                if name and name not in out[event.sound]:
                    out[event.sound].append(name)
        svc = self._scripts
        for bank in (0, 1) if svc else ():
            for sid, label, empty in svc.scripts(bank):
                if empty:
                    continue
                name = re.sub(r"^(magic|cmd) \d+ ", "", label.split(";")[0]) if bank else label
                for line in svc.listing(bank, sid)[1]:
                    raw = bytes.fromhex(line.raw)
                    if raw[:1] == b"\x05" and len(raw) >= 2 and name and name not in out[raw[1]]:
                        out[raw[1]].append(name)
        return out


# ------------------------------------------------------------------ i-mode
class ImodeNames:
    """Names of the numbered things of a chapter (or of what is left of one: ``maps_raw`` and ``sounds_raw``)."""

    def __init__(self, files, english=None):
        """``english``: Japanese map name without spaces -> English name (:func:`places_in_english`)."""
        self.files, self.english, self.labels = files, english or {}, _labels()

    @cached_property
    def _chapter(self):
        from ..titles.ffsentinel import tool
        names = ["boot_data.dat", "snd.dat"] + [f"mpk{i}.dat" for i in range(10)]
        return tool("dimensions").Chapter(files={n: b for n in names if (b := self.files.get(n)) is not None})

    @cached_property
    def maps(self) -> Dict[int, dict]:
        """Map number -> header; its name on one line."""
        if self.files.get("boot_data.dat") is None:
            return {}
        out = self._chapter.maps()
        for m in out.values():
            m["name"] = " ".join(m["name"].split())
        return out

    @cached_property
    def sprite_places(self) -> Dict[Tuple[int, int], Counter]:
        """(model, palette) of ``chpk`` -> names of the maps whose events stand there with it."""
        from ..mobile.maps import all_maps
        out = defaultdict(Counter)
        for number, m in all_maps(self.files).items() if self.maps else ():
            for npc in m["npcs"]:
                record = npc["record"]
                out[record[43] << 8 | record[44], record[45]][self.where(number)] += 1
        return out

    @cached_property
    def messages(self) -> List[Tuple[str, str]]:
        """(text, speaker) of the dialogue of the chapter."""
        return self._chapter.messages() if self.files.get("boot_data.dat") is not None else []

    def where(self, number) -> str:
        """A map as a place: its name or number."""
        name = self.maps[number]["name"] if number in self.maps else ""
        name = self.english.get("".join(name.split()), name)
        return name if name and name != "-" else f"map {number}"

    @cached_property
    def sounds(self) -> Dict[Tuple[int, int], Tuple[str, str]]:
        """(bank, number) -> the title and date that the song itself carries."""
        try:
            found = self._chapter.sounds()
        except (struct.error, IndexError, ValueError):       # a damaged dump
            return {}
        return {k: (unicodedata.normalize("NFKC", t), d) for k, (t, d) in found.items()}

    def sound(self, bank, number) -> str:
        rows = self.labels[BANKS[bank]]
        return rows[number] if 0 <= number < len(rows) else ""

    @cached_property
    def song_places(self) -> Dict[int, Counter]:
        out = defaultdict(Counter)
        for number, m in self.maps.items():
            out[m["bgm"]][self.where(number)] += 1
        return out

    @cached_property
    def backgrounds(self) -> Dict[Tuple[int, int], Counter]:
        out = defaultdict(Counter)
        for number, m in self.maps.items():
            if m["encounters"]:
                out[m["battle_bg"], m["battle_bg_variant"]][self.where(number)] += 1
        return out

    @cached_property
    def tilesets(self) -> Dict[int, Counter]:
        out = defaultdict(Counter)
        for number, m in self.maps.items():
            for t in m["tilesets"]:
                if t >= 0:
                    out[t][self.where(number)] += 1
        return out


class _Files:
    """A file mapping as the asset source the script service expects."""

    def __init__(self, files):
        self._files = files

    def get(self, name):
        return self._files.get(name)


# ------------------------------------------------------------------ the names of what is loaded
def android_names(data) -> AndroidNames:
    """The names for the ``.obb`` in ``data``, built once per archive."""
    from ..titles.dimensions.tables import dimensions_tables
    return dimensions_tables(data).names


_IMODE = {}


def places_in_english(data) -> Dict[str, str]:
    """Japanese map name without spaces -> its English name, from the Android version when that is loaded."""
    return android_names(data).english_places if getattr(data, "obb_files", None) else {}


def imode_names(files, english=None) -> ImodeNames:
    """The names of an i-mode chapter, built once per set of files."""
    key = id(files), bool(english)
    if key not in _IMODE or _IMODE[key].files is not files:
        if len(_IMODE) > 12:
            _IMODE.clear()
        _IMODE[key] = ImodeNames(files, english)
    return _IMODE[key]


def scenario_of(chapter: ImodeNames, android: AndroidNames) -> Optional[int]:
    """The scenario (map group of Android) that an i-mode chapter is: the one whose maps have the same numbers, sizes
    and Japanese names. ``None`` when no group fits."""
    scores = Counter()
    for (group, number), info in android.maps.items():
        m = chapter.maps.get(number)
        if m and "".join(android.japanese_map_name(info.name_id).split()) == "".join(m["name"].split()):
            scores[group] += 1 + ((m["width"], m["height"]) == (info.width, info.height))
    best = scores.most_common(2)
    return best[0][0] if best and best[0][1] >= len(chapter.maps) and (len(best) < 2 or best[0][1] > best[1][1]) else None
