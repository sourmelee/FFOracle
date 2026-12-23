"""Data Browser tables of Final Fantasy Dimensions (Android) and Legends (i-mode).

The record tables come from the FFSentinel schemas: every byte has a field, bits and choices have names, numbers of
other records are links. Maps, songs, sounds, tilesets, backgrounds, effects and formations are tables too, named by
:mod:`ffd.services.names`, so a song leads to its maps, a map to its tilesets and an effect to its spells."""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from functools import cached_property
from typing import Dict, List

from ...services.assets import FileMap
from ...services.names import AndroidNames, ImodeNames, _labels, places, unique
from ...services.tables import DataContext, Row, TableSpec
from ..ffsentinel import load_json
from ..schema_tables import SchemaDataContext

LEARN = {1: "abilities", 2: "magic"}
COMPONENT = {1: "commands", 2: "magic"}


class _Files:
    """An asset source (Android) or a chapter (i-mode) as a mapping of plain file names to bytes. The archive reader names
    text files ``.msd``; they are found under their own name ``.dat`` too."""

    def __init__(self, assets):
        self.assets = assets
        names = getattr(assets, "files", None)
        self._names = list(dict.fromkeys(str(n).rsplit("/", 1)[-1] for n in (FileMap(assets) if names is None else names)))

    def __iter__(self):
        return iter(self._names)

    def __getitem__(self, name):
        value = self.get(name)
        if value is None:
            raise KeyError(name)
        return value

    def __contains__(self, name):
        return self.get(name) is not None

    def get(self, name, default=None):
        value = self.assets.get(name)
        if value is None and name.endswith(".dat"):
            value = self.assets.get(name[:-4] + ".msd")
        return default if value is None else value


class _Tables(SchemaDataContext):
    """What both platforms share: labels, columns, learned abilities, fusions and the derived tables."""

    LABELS = {"abilities": "Abilities", "commands": "Commands", "fusions": "Fusions", "levels": "Levels",
              "scenarios": "Scenarios", "magic_links": "Spells that count as known", "weapon_motions": "Weapons per motion",
              "motions": "Field movements"}
    COLUMNS = {
        "items": ["item_type", "price", "primary_stat", "accuracy", "element", "status_mask", "use_magic", "job_mask"],
        "magic": ["school", "level", "mp_cost", "price", "cast_time", "formula", "power", "element", "hit"],
        "abilities": ["cost", "category", "priority", "command", "mod1_type", "mod1_value"],
        "commands": ["wait_percent", "wait_source", "power_percent", "category_mask", "action_script"],
        "jobs": ["side_mask", "hp_pct", "mp_pct", "str_pct", "spd_pct", "vit_pct", "int_pct", "mnd_pct", "innate_1"],
        "monsters": ["level", "max_hp", "exp", "gil", "ap", "elem_weak", "drop_common_item", "steal_item"],
        "fusions": ["magic", "chance", "a_type", "a_id", "b_type", "b_id"],
        "levels": ["hp", "mp", "stat", "exp"],
        "scenarios": ["block", "needs", "after", "party", "flags"],
        "weapon_motions": ["weapons"],
    }
    EXTRA = ()

    def __init__(self, assets, schema, messages=None):
        files = _Files(assets)
        super().__init__(files, load_json(schema), messages)
        self.assets = assets
        self.records = self._records()                   # the older readers: English texts, shops, AP calculator
        self.specs = {**self.specs, **{s.key: s for s in self.EXTRA}}
        self.specs.pop("messages", None)                 # the dialogue is on the Text page

    def _records(self):
        return DataContext(self.assets)

    def sysmsg(self):
        return self.records.sysmsg()

    def _finish(self, key, rows):
        ours = _labels().get("imode_records", {}).get(key)
        if ours:                                         # records without an English name in any version
            for r in rows:
                if r.name == r.jp:
                    r.name = ours.get("".join(r.jp.split()), r.name)
        if key == "jobs":
            for r in rows:
                for level in range(1, 21):
                    table, number = LEARN.get(int(r.fields[f"learn_kind_{level}"])), r.fields[f"learn_{level}"]
                    if table and number > 0:
                        r.links.append((f"level {level} ({r.fields[f'ap_{level}']} AP)", table, number))
        elif key == "fusions":
            for r in rows:
                for part in "ab":
                    table = COMPONENT.get(int(r.fields[f"{part}_type"]))
                    if table:
                        r.links.append(("part", table, r.fields[f"{part}_id"]))
        elif key == "levels":
            for r in rows:
                r.name = f"Level {r.id + 1}"
        elif key == "weapon_motions":
            sheets = defaultdict(list)
            for item in self.rows("items"):
                if 0 < item.fields["item_type"] < 16 and item.name:
                    sheets[item.fields["weapon_sheet"] + 1].append(item.name)
            for r in rows:
                used = [r.fields[f"sheet_{i}"] for i in range(16)]
                r.name = f"Battle motion {r.id}"
                r.fields = {"weapons": unique([sheets[s][0] for s in used if s and sheets.get(s)], 8), **r.fields}
        super()._finish(key, rows)

    def _links_of_formation(self, enemies) -> tuple:
        names = []
        for n in enemies:
            r = self.row("monsters", n)
            names.append(r.name if r and r.name else f"monster {n}")
        counted = ", ".join(n if c == 1 else f"{n} x{c}" for n, c in Counter(names).items())
        return counted, [(f"enemy {k}", "monsters", n) for k, n in enumerate(enemies, 1)]

    def _rows_shops(self) -> List[Row]:
        rows = self.records.rows("shops")
        out = []
        for r in rows:
            table = "magic" if r.fields["kind"] == "magic" else "items"
            where = self._place_of(r.fields["sites"])
            out.append(Row(r.id, f"{r.fields['kind']} shop" + (f", {where}" if where else ""), fields=r.fields,
                           links=[("sells", table, i) for i in r.fields["ids"] if i > 0]))
        return out

    def _place_of(self, sites) -> str:
        return ""


def _word(text):
    return [int(x) for x in re.findall(r"\d+", text)]


class DimensionsTables(_Tables):
    """The tables of an ``.obb``."""

    EXTRA = (
        TableSpec("formations", "Formations (form.bin)", ["scenario", "enemies", "battle_script"]),
        TableSpec("shops", "Shops (event op 0x4f)", ["kind", "count", "sites"], note="reads every map; a few seconds"),
        TableSpec("maps", "Maps", ["group", "map", "size", "song", "battle_song", "encounters", "tilesets"]),
        TableSpec("songs", "Songs", ["japanese", "repeats", "maps"]),
        TableSpec("jingles", "Jingles", ["japanese"]),
        TableSpec("sounds", "Sound effects", ["japanese", "repeats", "used_by"]),
        TableSpec("tilesets", "Tilesets", ["palettes", "maps"]),
        TableSpec("backgrounds", "Battle backgrounds", ["picture", "maps"]),
        TableSpec("effects", "Battle effects", ["bank", "entry", "frames", "sounds", "pictures"]),
    )

    _formations = None

    def __init__(self, assets):
        super().__init__(assets, "schemas/ffd_android_boot_data.json",
                         assets.get("system_message.dat") or assets.get("system_message.msd"))

    @cached_property
    def names(self) -> AndroidNames:
        return AndroidNames(self.files, self.records)

    def _finish(self, key, rows):
        if key == "scenarios":
            for r in rows:
                r.name = self.names.group_name(r.id) or r.name
        super()._finish(key, rows)

    def _place_of(self, sites):
        numbers = re.match(r"g(\d+)/m(\d+)", sites or "")
        return self.names.map_name(int(numbers[1]), int(numbers[2])) if numbers else ""

    # ids of the derived tables: the position in the sorted list
    @cached_property
    def _map_ids(self) -> Dict[tuple, int]:
        return {k: i for i, k in enumerate(sorted(self.names.maps))}

    @cached_property
    def _effect_ids(self) -> Dict[tuple, int]:
        return {k: i for i, k in enumerate(sorted(self.names.effects))}

    @cached_property
    def _background_ids(self) -> Dict[tuple, int]:
        found = {tuple(map(int, m.groups())) for n in self.files if (m := re.fullmatch(r"btlbg(\d+)_(\d+)\.(?:dat|png)", n))}
        return {k: i for i, k in enumerate(sorted(found | set(self.names.backgrounds)))}

    def _rows_maps(self):
        rows, names = [], self.names
        for key, i in self._map_ids.items():
            m = names.maps[key]
            links = [("song", "songs", m.bgm)] if 0 < m.bgm < 255 else []
            links += [("battle song", "songs", m.battle_bgm)] if 0 < m.battle_bgm < 255 else []
            links += [("tileset", "tilesets", mc) for mc, _pal in m.tilesets]
            background = self._background_ids.get((m.battle_bg, m.battle_bg_variant))
            if m.encounter_ratio and background is not None:
                links.append(("battle background", "backgrounds", background))
            rows.append(Row(i, m.name, names.japanese_map_name(m.name_id), fields={
                "group": m.group, "map": m.map_id, "scenario": names.group_name(m.group), "pack": m.pack,
                "size": f"{m.width} x {m.height}", "layers": m.layers, "song": m.bgm, "song_name": names.sound(0, m.bgm),
                "battle_song": m.battle_bgm, "battle_song_name": names.sound(0, m.battle_bgm) if m.battle_bgm else "",
                "encounters": m.encounter_ratio, "background": f"{m.battle_bg}_{m.battle_bg_variant}",
                "water_background": f"{m.water_bg}_{m.water_bg_variant}" if m.water_bg else "",
                "tilesets": ", ".join(f"{mc}_{pal}" for mc, pal in m.tilesets), "name_id": m.name_id}, links=links))
        return rows

    def _sound_rows(self, bank, more) -> List[Row]:
        names, loops, rows = self.names, self.names.loops(bank), []
        numbers = {int(m[1]) for n in self.files if (m := re.fullmatch(rf"snd{bank}_(\d+)\.(?:dat|ogg)", n))}
        for i in sorted(numbers | {i for (b, i), row in names.sound_names.items() if b == bank and row[1] and i}):
            row = names.sound_names.get((bank, i))
            r = Row(i, names.sound(bank, i) or f"sound {i}", row[1] if row else "", fields={
                "japanese": row[1] if row else "", "french": row[2] if row and len(row) > 2 else "",
                "file": f"snd{bank}_{i}.dat" if i in numbers else "", "repeats": "yes" if i in loops else ""})
            more(r)
            rows.append(r)
        return rows

    def _rows_songs(self):
        def more(r):
            r.fields["maps"] = places(self.names.song_places.get(r.id, Counter()), 4)
        return self._sound_rows(0, more)

    def _rows_jingles(self):
        return self._sound_rows(1, lambda r: None)

    def _rows_sounds(self):
        by_sound = defaultdict(list)
        for key, part in self.names.effects.items():
            for e in part["sounds"]:
                if key not in by_sound[e.sound]:
                    by_sound[e.sound].append(key)

        def more(r):
            r.fields["used_by"] = unique(self.names.sound_users.get(r.id, ()), 4)
            r.links = [("played by", "effects", self._effect_ids[k]) for k in by_sound.get(r.id, ())]
        return self._sound_rows(2, more)

    def _rows_tilesets(self):
        found = defaultdict(set)
        for n in self.files:
            m = re.fullmatch(r"mc(\d+)_(\d+)\.(?:dat|png)", n)
            if m:
                found[int(m[1])].add(int(m[2]))
        return [Row(i, places(self.names.tilesets.get((i, -1), Counter()), 3), fields={
            "palettes": len(found[i]), "files": ", ".join(f"mc{i}_{p}" for p in sorted(found[i])),
            "maps": sum(self.names.tilesets.get((i, -1), Counter()).values())}) for i in sorted(found)]

    def _rows_backgrounds(self):
        return [Row(i, places(self.names.backgrounds.get(k, Counter()), 3), fields={
            "picture": f"btlbg{k[0]}_{k[1]}", "maps": sum(self.names.backgrounds.get(k, Counter()).values())})
            for k, i in self._background_ids.items()]

    def _rows_effects(self):
        rows, names = [], self.names
        target = {r.name: ("magic", r.id) for r in reversed(self.rows("magic")) if r.name}
        items = {r.name: ("items", r.id) for r in reversed(self.rows("items")) if r.name}
        monsters = {r.name: ("monsters", r.id) for r in reversed(self.rows("monsters")) if r.name}
        for key, i in self._effect_ids.items():
            part, links = names.effects[key], []
            for user in names.effect_users.get(key, ())[:40]:
                plain = re.sub(r" \((casting|thrown)\)$", "", user)
                found = target.get(plain) or items.get(plain) or monsters.get(plain)
                if found:
                    links.append(("used by", *found))
            links += [("sound", "sounds", s) for s in dict.fromkeys(e.sound for e in part["sounds"]) if s > 0]
            links += [("contains", "effects", self._effect_ids[k]) for k in dict.fromkeys(part["effects"]) if k in self._effect_ids]
            rows.append(Row(i, names.effect_name(*key), fields={
                "bank": key[0], "entry": key[1], "frames": part["duration"],
                "sounds": ", ".join(f"{e.frame}: {names.sound(2, e.sound)}" for e in part["sounds"]),
                "pictures": ", ".join(f"efcimg{a}_{b}" for a, b in part["pictures"]),
                "nested": ", ".join(f"{a}/{b}" for a, b in part["effects"]), "background_flash": part["background"]}, links=links))
        return rows

    def formation_row(self, scenario, number):
        """A formation by its number in the bank of a scenario."""
        if self._formations is None:
            try:
                self._formations = {(r.fields["bank"], r.fields["formation"]): r for r in self.rows("formations")}
            except (FileNotFoundError, ValueError):
                self._formations = {}
        return self._formations.get((scenario, number))

    def _rows_formations(self):
        from ...formats.form_bin import parse_form_bin_android
        raw = self.files.get("form.bin")
        if raw is None:
            raise FileNotFoundError("form.bin not found")
        rows = []
        for bank, entries in parse_form_bin_android(raw).items():
            for number, r in entries.items():
                enemies = [e["enemy_id"] for e in r["enemies"]]
                name, links = self._links_of_formation(enemies)
                rows.append(Row(len(rows), name, fields={
                    "scenario": self.names.group_name(bank), "bank": bank, "formation": number, "enemies": enemies,
                    "positions": [(e["x"], e["y"]) for e in r["enemies"]], "enemy_flags": [e["flags"] for e in r["enemies"]],
                    "battle_script": r["battle_script"], "auto_battle_off": bool(r["no_escape"]), "party": r["entries"]}, links=links))
        return rows


class LegendsTables(_Tables):
    """The tables of an i-mode chapter. ``english``: the tables of an ``.obb`` that is loaded too; a record that has the
    same Japanese name there gets its English one."""

    platform = "mobile"
    EXTRA = (
        TableSpec("shops", "Shops (event op 0x4f)", ["kind", "count", "sites"], note="reads every map"),
        TableSpec("maps", "Maps", ["map", "size", "song", "battle_song", "encounters", "tilesets"]),
        TableSpec("songs", "Songs", ["title", "date", "maps"]),
        TableSpec("jingles", "Jingles", ["title", "date"]),
        TableSpec("sounds", "Sound effects", ["title", "date"]),
        TableSpec("tilesets", "Tilesets", ["maps"]),
    )

    def __init__(self, assets, english=None):
        from ...mobile.tables import data_version
        boot = assets.get("boot_data.dat")
        old = boot is not None and data_version(boot) == 6
        super().__init__(assets, "schemas/ffl_imode_boot_data" + ("_v6" if old else "") + ".json")
        self.english = english

    def _records(self):
        from ...services.mobile import MobileDataContext
        return MobileDataContext(self.assets)

    @cached_property
    def names(self) -> ImodeNames:
        return ImodeNames(self.files, self.english.names.english_places if self.english is not None else None)

    def _finish(self, key, rows):
        if key == "scenarios":
            for r in rows:
                r.name = r.jp
        if self.english is not None and key in ("items", "magic", "abilities", "commands", "jobs", "monsters"):
            try:                                           # by the Japanese name: many records have moved since
                other = {(r.id, "".join(r.jp.split())): r for r in self.english.rows(key)}
            except (FileNotFoundError, ValueError, KeyError):
                other = {}
            anywhere = {}
            for (_i, word), r in other.items():
                anywhere.setdefault(word, r)
            for r in rows:
                word = "".join(r.jp.split())
                o = other.get((r.id, word)) or anywhere.get(word)
                if o and word:
                    r.name, r.desc = o.name, r.desc or o.desc
        super()._finish(key, rows)

    def _place_of(self, sites):
        numbers = _word(sites or "")
        info = self.names.maps.get(numbers[0]) if numbers else None
        return self.names.where(numbers[0]) if info else ""

    @cached_property
    def _map_ids(self):
        return {k: i for i, k in enumerate(sorted(self.names.maps))}

    def _rows_maps(self):
        rows = []
        for number, i in self._map_ids.items():
            m = self.names.maps[number]
            links = [("song", "songs", m["bgm"])] if 0 < m["bgm"] < 255 else []
            links += [("battle song", "songs", m["battle_bgm"])] if 0 < m["battle_bgm"] < 255 else []
            links += [("tileset", "tilesets", t) for t in m["tilesets"] if t >= 0]
            rows.append(Row(i, self.names.where(number) if m["name"] else "", m["name"], fields={
                "map": number, "size": f"{m['width']} x {m['height']}", "song": m["bgm"], "song_name": self.names.sound(0, m["bgm"]),
                "battle_song": m["battle_bgm"], "encounters": m["encounters"], "flags": m["flags"],
                "tilesets": ", ".join(f"{t}_{p}" for t, p in zip(m["tilesets"], m["palettes"]) if t >= 0)}, links=links))
        return rows

    def _sound_rows(self, bank):
        rows = []
        for (b, i), (title, date) in sorted(self.names.sounds.items()):
            if b == bank:
                rows.append(Row(i, self.names.sound(b, i) or f"sound {i}", title, fields={"title": title, "date": date}))
                if bank == 0:
                    rows[-1].fields["maps"] = places(self.names.song_places.get(i, Counter()), 4)
        return rows

    def _rows_songs(self):
        return self._sound_rows(0)

    def _rows_jingles(self):
        return self._sound_rows(1)

    def _rows_sounds(self):
        return self._sound_rows(2)

    def _rows_tilesets(self):
        return [Row(t, places(c, 3), fields={"maps": sum(c.values())}) for t, c in sorted(self.names.tilesets.items())]


# ------------------------------------------------------------------ one set of tables for every page
_OPEN: List[tuple] = []


def _shared(source, make):
    """``make()`` once per loaded source; the last few are kept."""
    for i, (known, tables) in enumerate(_OPEN):
        if len(known) == len(source) and all(a is b or isinstance(a, str) and a == b for a, b in zip(known, source)):
            _OPEN.append(_OPEN.pop(i))
            return tables
    _OPEN.append((source, make()))
    del _OPEN[:-8]
    return _OPEN[-1][1]


def dimensions_tables(data, raw_dir=None) -> DimensionsTables:
    """The tables of the ``.obb`` in ``data`` (or of a folder with its files), shared by the pages."""
    from ...services.assets import AssetSource
    return _shared((getattr(data, "obb_files", None), raw_dir or ""), lambda: DimensionsTables(AssetSource(data, raw_dir)))


def legends_tables(assets, english=None) -> LegendsTables:
    """The tables of an i-mode chapter, shared by the pages."""
    english = english if english is not None and english.available() else None
    return _shared((assets.files, english), lambda: LegendsTables(assets, english))
