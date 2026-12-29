"""The saved games of a Pixel Remaster (``.sav``), read by FFSentinel's ``pr_save.py`` (evidence: its ``docs/games/pr-save.md``). They are only read. No Tk.

The files are locked with two words that stand in the game's own program, so the Steam folder must be loaded beside them; nothing of the lock is kept here.
The six games share the lock and the names of the files: which game a save belongs to is told by the folder it lies in, or by the field the user chose."""
from __future__ import annotations

import os
import re
import zlib
from pathlib import Path
from typing import List, Optional

from ..ffsentinel import tool
from ..saved_games import SavedGame, clock, members, part

NOTE = ("No saved game is loaded. Add one (.sav), or the folder that holds them, in the Saved games field of this game in Project > Sources; "
        "under Windows they usually lie in Documents, My Games, in a folder with the game's name.")
FOLDER = re.compile(r"FINAL FANTASY(?: (II|III|IV|V|VI))?(?: PR)?$", re.I)
ROMAN = ("", "I", "II", "III", "IV", "V", "VI")
LARGEST = 64 << 20


def looks_saved(path: Path) -> bool:
    """Whether a file has the form of such a save: letters of base64 behind a mark, for whole blocks of 32 bytes."""
    try:
        size = path.stat().st_size
        with open(path, "rb") as fh:
            head = fh.read(4096)
    except OSError:
        return False
    body = head.removeprefix(b"\xef\xbb\xbf")
    return 44 <= size <= LARGEST and re.fullmatch(rb"[A-Za-z0-9+/]+={0,2}\s*", body) is not None and (size > 4096 or len(body.strip()) * 3 // 4 // 32 > 0)


def files(path) -> List[Path]:
    """The saves behind a path: a file alone, or those of a folder in the order of their slots."""
    path = Path(path)
    if path.is_file():
        return [path] if looks_saved(path) else []
    known = list(tool("pr_save").file_names())
    with os.scandir(path) as entries:
        there = {e.name: Path(e.path) for e in entries if e.is_file()}
    return [there[n] for n in known if n in there and looks_saved(there[n])]


def number_of(path) -> Optional[int]:
    """Which of the six games a save lies under, by the names of the folders above it; ``None`` when none tells."""
    for name in (Path(path).name, *(p.name for p in Path(path).parents)):
        found = FOLDER.match(name)
        if found:
            return ROMAN.index((found.group(1) or "I").upper())
    return None


# ------------------------------------------------------------------ what is in them
def saves(game) -> List[SavedGame]:
    if not game.saved:
        return []
    S, out = tool("pr_save"), []
    names = S.file_names()
    for path in files(game.saved):
        name = names.get(path.name, path.name)
        try:
            save = S.Save(path.read_bytes(), game.files.names)
        except (ValueError, KeyError, OSError, zlib.error) as exc:       # the lock of another program, a file cut short
            out.append(SavedGame(name, f"cannot be opened: {exc}", ()))
            continue
        out.append(READ[save.kind](game, S, name, save.data))
    return out


class _Words:
    """Numbers of a save in words."""

    def __init__(self, game, S):
        self.game, self.G, self.S, self.plain = game, game.files, S, game.reader.plain

    def of(self, table, number) -> str:
        return self.plain(self.G.title(table, number) or "").split(">")[-1] if number else ""

    def thing(self, content) -> str:
        return self.of("content", content) or (f"content {content}" if content else "")

    def text(self, key) -> str:
        return self.plain(self.G.text(key) or "") or str(key or "")

    def every(self, data, kind) -> list:
        """All fields, one below the other, with what each is; what the list of fields does not know stands last."""
        lines = [(line,) for line in self.S.lines(self.G, data, kind) if not line.startswith("pictureData")]
        return lines + [(f"not in the list of fields: {x}",) for x in self.S.strange(data, kind, self.G.number)]


def _bits(numbers) -> list:
    """The flags that are set: flag n is bit n % 32 of number n / 32."""
    return [32 * i + b for i, v in enumerate(numbers or ()) for b in range(32) if v >> b & 1]


def _member(w: _Words, c: dict, places: dict) -> dict:
    p, G = c["parameter"], w.G
    worn = {f"worn, slot {slot}": w.thing(i["contentId"]) for slot, i in (c.get("equipmentList") or {}).items() if i and i["contentId"]}
    added = {k.replace("addtional", "added ").replace("addional", "added ").lower(): v for k, v in p.items() if k.startswith("add") and isinstance(v, (int, float)) and v}
    skills = {f"experience, {str(G.enum('Last.Defaine.SkillLevelTarget').get(int(k), k)).lower()}": v for k, v in (c.get("skillLevelTargets") or {}).items() if v}
    casts = p.get("currentMpCountList") or {}
    return {"name": c["name"] or w.of("character_status", c["characterStatusId"]), "who": w.of("character_status", c["characterStatusId"]),
            "in the party": f"place {places[c['id']]}" if c["id"] in places else "no", "job": w.of("job", c["jobId"]), "experience": c["currentExp"], "HP": p["currentHP"], "MP": p["currentMP"],
            **({"magic left, by level": ", ".join(str(v) for v in casts.values())} if any(casts.values()) else {}),
            "conditions": ", ".join(w.of("condition", x) or str(x) for x in p.get("currentConditionList") or ()) or "none", **worn,
            "commands": ", ".join(filter(None, (w.of("command", x) for x in c.get("commandList") or ()))), **added, **skills,
            "abilities": ", ".join(dict.fromkeys(filter(None, (w.of("ability", a["abilityId"]) or w.thing(a["contentId"]) for a in c.get("abilityList") or ())))),
            "jobs": ", ".join(f"{w.of('job', j['id']) or j['id']} {j['level']}" for j in c.get("jobList") or () if j["level"]),
            **({"magicite": w.thing(c["magicStoneId"])} if c.get("magicStoneId") else {}), "fights": c.get("numberOfButtles", "")}


def _slot(game, S, name, d) -> SavedGame:
    w, u, m = _Words(game, S), d["userData"], d["mapData"]
    places = {x["characterId"]: x["id"] for x in u["corpsList"] if x["characterId"]}
    where = ", ".join(dict.fromkeys(x for x in (w.text(u["currentArea"]), w.text(u["currentLocation"])) if x))
    items = [(label, w.thing(i["contentId"]), i["contentId"], i["count"]) for label, key in (("", "normalOwnedItemList"), ("key item", "importantOwendItemList"), ("in store", "warehouseItemList"))
              for i in u.get(key) or ()]
    counts = [(f["is"], u[k]) for k, f in S.CLASSES["user"]["fields"].items() if k in u and "holds" not in f and isinstance(u[k], (int, bool)) and k not in ("owendGil", "playTime")
              and game.number in f.get("games", (game.number,))]
    flags = d["dataStorage"]
    return SavedGame(name, ", ".join(filter(None, (where, f"{u['owendGil']:,} gil", clock(int(d["playTime"])), "after the end" if d["clearFlag"] else ""))), (
        members([_member(w, c, places) for c in sorted(u["ownedCharacterList"], key=lambda c: (places.get(c["id"], 99), c["id"]))]),
        part("Items", ("where", "item", "number", "how many"), items),
        part("The game", ("what", "value"), [("saved", d["timeStamp"]), ("time", clock(int(d["playTime"]))), ("place", where), ("map", f"{m['mapId']} {game.place(m['mapId'])}"), ("gil", u["owendGil"]),
                                             *(("words learned" if k == "ownedKeyWaordList" else "magicite owned", ", ".join(w.thing(x) for x in u[k])) for k in ("ownedKeyWaordList", "ownedMagicStoneList") if u.get(k)),
                                             *counts]),
        part("Vehicles", ("which", "number", "map", "there", "position"), [(w.of("transportation", t["id"]), t["id"], f"{t['mapId']} {game.place(t['mapId'])}" if t["mapId"] else "", "yes" if t["enable"] else "no",
                                                                                  str(t["position"])) for t in u.get("ownedTransportationList") or ()]),
        part("Flags", ("bank", "flag"), [(bank, f) for bank in ("scenario", "treasure", "transportation") for f in _bits(flags.get(bank))]),
        part("Variables", ("bank", "number", "value"), [(bank, i, v) for bank in ("global", "area", "map", "selected", "itemSelected") for i, v in enumerate(flags.get(bank) or ()) if v]),
        part("Every field", ("field = value (what it is)",), w.every(d, "slot"))))


def _book(game, S, name, d) -> SavedGame:
    w = _Words(game, S)
    beaten = [(w.of("monster", int(k)), int(k), v) for k, v in d["monsterDefeats"].items()]
    return SavedGame(name, f"{d['totalSubjugationCount']:,} monsters defeated, {sum(1 for x in beaten if x[2])} kinds", (
        part("Monsters", ("monster", "number", "defeated"), beaten), part("Every field", ("field = value (what it is)",), w.every(d, "book"))))


def _system(game, S, name, d) -> SavedGame:
    return SavedGame(name, "language, screen, sound, keys", (part("Every field", ("field = value (what it is)",), _Words(game, S).every(d, "system")),))


def _slots(_game, _S, name, d) -> SavedGame:
    return SavedGame(name, f"{sum(bool(v) for v in d.values())} in use", (part("Slots", ("slot", "in use"), [(k, "yes" if v else "no") for k, v in d.items()]),))


READ = {"slot": _slot, "book": _book, "system": _system, "slots": _slots}
