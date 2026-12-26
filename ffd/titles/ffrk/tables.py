"""Data Browser tables of Record Keeper: what the server's answers hold, what the battle program builds, and what the files are."""
from __future__ import annotations

import re
from typing import Dict, List, Optional

from ...services.tables import DataContext, Row, TableSpec
from ..ffsentinel import tool
from ..rom_common import Named

#: key -> (label, columns that are shown at first)
TABLES = {
    "heroes": ("Heroes", ["game", "job", "hp", "atk", "def", "matk", "mdef", "mnd", "spd"]),
    "soul_breaks": ("Soul Breaks", ["hero", "kind", "elements", "gauge", "show"]),
    "abilities": ("Abilities", ["school", "rarity", "elements", "show"]),
    "legend_materia": ("Legend Materia", ["hero", "effect"]),
    "record_materia": ("Record Materia", ["hero", "condition"]),
    "equipment": ("Equipment", ["kind", "game", "rarity", "atk", "def", "matk", "mdef", "mnd", "soul_break", "legend_materia"]),
    "magicite": ("Magicite", ["game", "elements", "skill"]),
    "magicite_passives": ("Magicite: passive skills", ["effect", "amount"]),
    "historia_crystals": ("Historia crystals", ["game", "skill", "super_skill"]),
    "historia_materia": ("Historia materia", ["level"]),
    "soul_break_effects": ("Soul Break mastery", ["level", "kind"]),
    "memory_crystals": ("Memory crystals", ["hero", "game"]),
    "outfits": ("Outfits", ["hero"]),
    "dungeons": ("Dungeons of one chapter", ["game", "song", "bosses"]),
    "bosses": ("Advice on bosses", ["dungeon", "weak", "resists", "nullifies", "absorbs", "immune"]),
    "statuses": ("Statuses", ["ends", "does", "bundles"]),
    "bundles": ("Statuses: bundles", ["statuses"]),
    "effects": ("Statuses: kinds of effects", ["statuses", "used_by"]),
    "actions": ("Actions of abilities", ["class", "arguments"]),
    "scripts": ("Enemy scripts", ["enemy", "states", "functions"]),
    "shows": ("Shows of abilities", ["used_by", "files"]),
    "figures": ("Figures", ["kind", "game", "files"]),
    "songs": ("Songs: loops", ["game", "start", "end", "here"]),
}
ANSWERS = "from the server's answers that the app kept (one account's view) | HIGH"
PROGRAM = "built by the battle program when it starts | HIGH, equal to the program run in Node.js"
FILES = "counted from the files | HIGH"
SOURCE = {**dict.fromkeys(("statuses", "bundles", "effects", "actions", "scripts"), PROGRAM), **dict.fromkeys(("shows", "figures", "songs"), FILES)}
MEANING = {
    ("heroes", "hp"): "as the account had this hero, with level and dives", ("heroes", "abilities"): "schools it may use and the highest rank",
    ("soul_breaks", "gauge"): "points of the Soul Break gauge; 250 are one bar", ("soul_breaks", "show"): "folder below ability/ with its animation; empty when the app had not fetched it",
    ("abilities", "show"): "folder below ability/ with its animation; empty when the app had not fetched it", ("soul_breaks", "mastery"): "experience that masters it",
    ("equipment", "atk"): "at level 1, as all stats here", ("equipment", "elements"): "120 raises an element by 20 %, 80 halves what comes in",
    ("bosses", "breaks"): "how many levels of a stat can be broken", ("bosses", "open_to"): "statuses that work",
    ("statuses", "ends"): "how long it lasts, or what ends it", ("statuses", "does"): "its effects with their values", ("statuses", "names"): "the names the program gives this number",
    ("statuses", "form"): "new: a list of effects and durations; old: fields of its own, read by code for each",
    ("actions", "arguments"): "how many of arg1 to arg30 it reads, and for how many the class says what they are. The arguments of a single ability came with the fight and are not here",
    ("scripts", "functions"): "pieces of program in it; Script Tools shows them", ("shows", "used_by"): "Soul Breaks and abilities; those of enemies and magicite are not named by any answer",
    ("songs", "here"): "whether the Japanese app that is loaded holds the song; most were streamed", ("figures", "files"): "Animation shows them moving",
}
#: kind of what moves -> one of them
ONE = {"Heroes": "hero", "Bosses": "boss", "Enemies": "enemy", "Summons": "summoned beast"}
_STATS = ("hp", "atk", "def", "matk", "mdef", "mnd", "spd", "acc", "eva")


def _number(value):
    """The server writes many numbers as text."""
    if isinstance(value, str) and re.fullmatch(r"-?\d{1,15}", value):
        return int(value)
    return value


class FfrkTables(DataContext):
    ENGINE_NOTE = ""

    def __init__(self, game=None):
        self.game, self._rows, self._maps, self._emaps, self._index = game, {}, {}, {}, {}
        self.specs = {k: TableSpec(k, label, columns) for k, (label, columns) in TABLES.items()}

    def available(self) -> bool:
        return self.game is not None

    def meaning(self, key, name) -> str:
        return " | ".join(x for x in (MEANING.get((key, name), ""), SOURCE.get(key, ANSWERS)) if x)

    def byte_map(self, _key) -> Dict[str, List[int]]:
        return {}

    def unread_bytes(self, _key) -> List[int]:
        return []

    def engine_view(self, _key, _row) -> list:
        return []

    def rows(self, key: str) -> List[Row]:
        if key not in self._rows:
            if self.game is None:
                raise FileNotFoundError("no game loaded")
            make = getattr(self, "_rows_" + key, None)
            rows = make() if make else self._answers(key)
            self._index[key] = {row.id: row for row in rows}
            self._rows[key] = rows
        return self._rows[key]

    def row(self, key, rid) -> Optional[Row]:
        self.rows(key)
        return self._index[key].get(rid)

    # ----------------------------------------------------------- the server's answers
    def _db(self, table) -> dict:
        return self.game.database.rows.get(table, {})

    def _game_of(self, series) -> str:
        return tool("ffrk_db").SERIES.get(int(series or 0), str(series or ""))

    def _hero(self, number):
        number = int(number or 0)
        return Named(number, self._db("heroes")[number]["name"]) if number in self._db("heroes") else number

    def _elements(self, listed) -> str:
        return ", ".join(e["name"] for e in listed or () if isinstance(e, dict) and e.get("name"))

    def _show(self, number):
        """The folder of a show if it is here, else nothing."""
        number = int(number or 0)
        return number if number in self.game.shows("Abilities") else ""

    def _conf(self, table) -> dict:
        """Number -> name of one list of the program's constants."""
        return {v: k.replace("_", " ").lower() for k, v in self.game.program.conf.get(table, {}).items()}

    def _answers(self, key) -> List[Row]:
        made = getattr(self, "_one_" + key)
        out = []
        for i, x in self._db(key).items():
            fields, links = made({k: _number(v) for k, v in x.items()})
            out.append(Row(int(i), x.get("name") or "", "", _text(x.get("description") or ""), b"", {k: v for k, v in fields.items() if v is not None}, links))
        return out

    def _one_heroes(self, x):
        schools = sorted((x.get("ability_category") or {}).values(), key=lambda c: -int(c["rarity"]))
        kinds = (x.get("equipment_category") or {}).values()
        return {"game": self._game_of(x["series_id"]), "job": x.get("job_name") or "", "role": x.get("role_type_name") or "", **{s: x.get(s) for s in _STATS},
                "abilities": ", ".join(f"{c['name']} {c['rarity']}" for c in schools), "equipment": ", ".join(str(c.get("name") or c.get("category_id")) for c in kinds)}, [
                    ("first Soul Break", "soul_breaks", x["default_soul_strike_id"])] if x.get("default_soul_strike_id") in self._db("soul_breaks") else []

    def _one_soul_breaks(self, x):
        kinds, show, hero = self._conf("SOUL_STRIKE_CATEGORY"), self._show(x.get("ability_animation_id")), x.get("allowed_buddy_id") or 0
        return {"hero": self._hero(hero) if hero else "any", "kind": kinds.get(x.get("soul_strike_category_id"), x.get("soul_strike_category_id")), "elements": self._elements(x.get("elements")),
                "gauge": x.get("consume_point"), "mastery": x.get("required_exp"), "show": show,
                "details": "; ".join(d.get("description", "") if isinstance(d, dict) else str(d) for d in x.get("sub_common_descriptions") or ())}, [
                    *([("hero", "heroes", int(hero))] if hero in self._db("heroes") else []), *([("show", "shows", show)] if show else [])]

    def _one_abilities(self, x):
        show = self._show(x.get("animation_id"))
        return {"school": x.get("category_name"), "rarity": x.get("rarity"), "elements": self._elements(x.get("elements")), "targets": x.get("target_range"), "cost": x.get("required_gil"), "show": show,
                "hero": self._hero(x["allowed_buddy_id"]) if x.get("allowed_buddy_id") else "any"}, [("show", "shows", show)] if show else []

    def _materia(self, x, **more):
        hero = int(x.get("buddy_id") or 0)
        return {"hero": self._hero(hero) if hero else "any", "effect": x.get("effect_type"), **more}, [("hero", "heroes", hero)] if hero in self._db("heroes") else []

    def _one_legend_materia(self, x):
        return self._materia(x, mastery=x.get("required_exp"))

    def _one_record_materia(self, x):
        return self._materia(x, condition=_text(x.get("cond_description") or ""))

    def _one_memory_crystals(self, x):
        return self._materia(x, game=self._game_of(x.get("series_id")))

    def _one_outfits(self, x):
        return self._materia(x)

    def _one_equipment(self, x):
        links, soul, legend = [], int(x.get("soul_strike_id") or 0), int(x.get("legend_materia_id") or 0)
        if soul in self._db("soul_breaks"):
            links.append(("Soul Break", "soul_breaks", soul))
        if legend in self._db("legend_materia"):
            links.append(("Legend Materia", "legend_materia", legend))
        elements = {100: "fire", 101: "ice", 102: "lightning", 103: "earth", 104: "wind", 105: "water", 106: "holy", 107: "dark", 108: "poison"}
        return {"kind": x.get("category_name"), "game": self._game_of(x.get("series_id")) if x.get("series_id") else "", "rarity": x.get("base_rarity"), **{s: x.get(s + "_min") for s in _STATS if x.get(s + "_min") is not None},
                "critical": x.get("critical"), "elements": ", ".join(f"{elements.get(int(a['attribute_id']), a['attribute_id'])} {a['arg']}" for a in x.get("attributes") or () if int(a.get("attribute_id") or 0) in elements),
                "soul_break": Named(soul, self._db("soul_breaks")[soul]["name"]) if soul in self._db("soul_breaks") else "", "legend_materia": Named(legend, self._db("legend_materia")[legend]["name"]) if legend in self._db("legend_materia") else ""}, links

    def _one_magicite(self, x):
        skill = x.get("active_skill") or {}
        return {"game": self._game_of(x.get("series_id")), "elements": self._elements(x.get("elements")), "skill": skill.get("name", ""), "skill_does": "" if skill.get("description") == skill.get("name") else _text(skill.get("description") or ""),
                "stays": f"{int(x.get('synchronization_duration') or 0) / 1000:g} s", "growth": x.get("exp_grow_type")}, []

    def _one_magicite_passives(self, x):
        return {"effect": x.get("effect_type"), "amount": x.get("arg1", x.get("effect_value")), "base": x.get("base_id")}, []

    def _one_historia_crystals(self, x):
        skill, great = x.get("historia_skill") or {}, x.get("historia_super_skill") or {}
        return {"game": self._game_of(x.get("series_id")), "skill": skill.get("name", ""), "skill_does": _text(skill.get("description") or ""), "super_skill": great.get("name", ""), "super_skill_does": _text(great.get("description") or "")}, []

    def _one_historia_materia(self, x):
        return {"level": x.get("level")}, []

    def _one_soul_break_effects(self, x):
        return {"level": x.get("level"), "kind": x.get("type"), "base": x.get("base_id")}, []

    def _one_dungeons(self, x):
        met = [b["name"] for b in self._db("bosses").values() if int(b["dungeon"]) == int(x["id"])]
        return {"game": self._game_of(x.get("series_id")) if int(x.get("series_id") or 0) < 300000 else "Record Keeper", "song": x.get("bgm"), "bosses": ", ".join(met), "difficulty": x.get("challenge_level"),
                "before": _text(x.get("prologue") or ""), "after": "" if x.get("epilogue") == "Event" else _text(x.get("epilogue") or "")}, []

    def _rows_bosses(self):
        out, dungeons = [], self._db("dungeons")
        for i, x in self._db("bosses").items():
            by = {how: ", ".join(e for e, h in x["elements"].items() if h == how) for how in ("weak", "resists", "nullifies", "absorbs")}
            dungeon = int(x["dungeon"])
            out.append(Row(int(i), x["name"], "", "", b"", {"dungeon": Named(dungeon, dungeons.get(dungeon, {}).get("name", "")), **by, "breaks": ", ".join(f"{s} {n}" for s, n in x["breaks"].items()),
                                                             "immune": ", ".join(x["immune"]), "open_to": ", ".join(x["open to"]), "enemy": x["enemy_id"]}, [("dungeon", "dungeons", dungeon)] if dungeon in dungeons else []))
        return out

    # ----------------------------------------------------------- the battle program
    def _rows_statuses(self):
        T, member = self.game.program, {}
        for i, b in T.bundles.items():
            for s in b.get("ids") or ():
                member.setdefault(str(s), []).append(int(i))
        kinds, out = T.names["STATUS_AILMENTS_PARAM_EFFECT_TYPE"], []
        for i, s in T.statuses.items():
            words = T.status(i).split("\n")[1:]
            does = [w.strip().partition(": ")[2] for w in words if w.startswith("  does")]
            ends = [w.strip() for w in words if w.startswith(("  lasts", "  ends"))]
            other = [w.strip() for w in words if not w.startswith(("  does", "  lasts", "  ends"))]
            effects = list(dict.fromkeys(int(e["type"]) for e in (s.get("param") or {}).get("effects") or ()))
            out.append(Row(int(i), s["names"][0].replace("_", " ").capitalize(), "", "\n".join(w.strip() for w in words), b"",
                           {"names": s["names"], "form": "new" if s.get("v2") else "old" if s.get("param") else "only a name", "ends": "; ".join(ends), "does": does, "other": other, "bundles": member.get(i, [])},
                           [("effect: " + kinds[e].replace("_", " ").lower(), "effects", e) for e in effects if e in kinds] + [("in the bundle", "bundles", b) for b in member.get(i, ())]))
        return out

    def _rows_bundles(self):
        T = self.game.program
        name = lambda i: (T.statuses.get(str(i)) or {"names": [str(i)]})["names"][0].replace("_", " ").lower()
        return [Row(int(i), b["name"].replace("_", " ").capitalize(), "", "", b"", {"statuses": [Named(s, name(s)) for s in b.get("ids") or ()]}, [("status", "statuses", int(s)) for s in b.get("ids") or () if str(s) in T.statuses])
                for i, b in T.bundles.items()]

    def _rows_effects(self):
        return [Row(int(t), n.replace("_", " ").capitalize(), "", "", b"", {"statuses": len(users), "used_by": [int(i) for i in users[:40]]}, []) for t, n, users in self.game.program.effects()]

    def _rows_actions(self):
        T, out = self.game.program, []
        for a in T.actions:
            args = T.meanings(a)
            named = sum(bool(l) for l in args.values())
            rest = {k: v for k, v in a.items() if k not in ("actionId", "className", "elements", "setSa", "unsetSa") and not k.endswith(("Arg", "Args"))}
            out.append(Row(int(a["actionId"]), re.sub(r"(?<=[a-z])(?=[A-Z])", " ", (a.get("className") or "").removesuffix("Action")), "", T.action(a["actionId"]), b"",
                           {"class": a.get("className"), "arguments": f"{len(args)}, {named} named", **{f"arg{n}": "; ".join(l) or "used, its name is not said" for n, l in args.items()}, "says": T.words(rest)[1:-1]}, []))
        return out

    def _rows_scripts(self):
        out = []
        for i, s in self.game.program.scripts.items():
            text = str(s)
            out.append(Row(int(i), self.script_name(i), "", "", b"", {"enemy": self.script_name(i), "states": len(s.get("states") or ()), "functions": text.count("{'function'"), "holds": ", ".join(k for k in s if k not in ("states", "startStateId"))}, []))
        return out

    def script_name(self, number) -> str:
        """Long numbers of scripts begin with that of the boss."""
        text = str(number)
        if len(text) < 9:
            return ""
        digits = text[:len(text) - 4]
        return self.game.names["bosses"].get(digits) or self.game.series(digits, "Bosses")

    # ----------------------------------------------------------- the files
    def _rows_shows(self):
        users = self.game.database.shows()
        return [Row(n, self.game.show_name("Abilities", n), "", "", b"", {"used_by": self.game.show_name("Abilities", n), "files": ", ".join(s.part for s in files)},
                    [("Soul Break" if t == "soul_breaks" else "ability", t, i) for t, i in users.get(n, ())]) for n, files in self.game.shows("Abilities").items()]

    def _rows_figures(self):
        out, used = [], set()
        for kind in ("Heroes", "Bosses", "Enemies", "Summons"):
            for n, files in self.game.shows(kind).items():
                if n in used:                              # a hero and an enemy may share a number: the hero keeps it, the other gets a place of its own
                    n += 10_000_000
                used.add(n)
                out.append(Row(n, self.game.show_name(kind, files[0].number), "", "", b"", {"kind": ONE[kind], "number": files[0].number, "game": self.game.series(files[0].number, kind), "files": ", ".join(s.part or "figure" for s in files)}, []))
        return out

    def _rows_songs(self):
        here = {s["name"] for s in self.game.songs}
        out = []
        for i, (name, loop) in enumerate(sorted(self.game.loops.items())):
            m = re.match(r"bgm_(\d+)_", name)
            out.append(Row(i, name, "", "", b"", {"game": self.game.series(f"1{m[1]}000") if m else "", "start": loop.get("start"), "end": loop.get("end"), "here": "yes" if name in here else ""}, []))
        return out


def _text(words: str) -> str:
    """The server's texts carry a little HTML."""
    return re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>|\\n", "\n", words)).strip()
