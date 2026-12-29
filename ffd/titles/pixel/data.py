"""A Pixel Remaster as one game object for the pages: maps, things on them, texts, pictures, tables and scripts.

The readers are FFSentinel's (``pr_game``, ``pr_media``; formats and evidence in its ``docs/games/pr-*.md``). A map here is a floor: its number is
its row in the game's own table ``map``; the few floors without a row get numbers behind the last one. No Tk.
"""
from __future__ import annotations

import hashlib
import math
import os
from collections import Counter
from functools import cached_property
from itertools import count
from typing import Dict, List, Optional

from PIL import Image

from ..ffsentinel import tool
from . import ANDROID, NUMBER_OF, SAVED, STEAM, TITLES
from .fast import install
from .older import SURE

LABELS = {**dict.fromkeys(STEAM.values(), "Pixel Remaster (Steam)"), **dict.fromkeys(ANDROID.values(), "Pixel Remaster (Android)")}
#: lists of texts in the order of the Text page; other lists follow under their own names
LISTS = {"story_mes": "Story: what is said", "system": "System: names, menus, battle", "etc_text": "Other texts"}
EXITS, CHESTS, PEOPLE = ("GotoMap",), ("TreasureBox",), ("NPC", "ShopNPC")
#: things that only shape the picture or the way; they are counted in the notes of a map
SILENT = ("TileAnimation", "ToLayer", "MoveArea", "MinimapIcon", "Polyline", "ChangeOffset", "CollisionEntity", "IgnoreRoute", "AnimEntity", "EffectEntity", "ScreenEffect")


def rgba(picture) -> Image.Image:
    """A picture of the reader (rows of dots, uppermost first) as an image."""
    return Image.frombytes("RGBA", (picture.width, picture.height), picture.rgba())


class PixelGame:
    world_scale = "full"
    chest_table = "content"
    kept = 6                               # map pictures in memory
    saved: str = ""                        # a saved game, or a folder of them, that stands beside the game

    def __init__(self, folder, key: str, files=None):
        """``files``: a game of the reader that is made already, for tests; else ``folder`` is read."""
        self.reader, self.media = tool("pr_game"), tool("pr_media")
        install()
        self.key, self.path, self.files = key, str(folder), files or self.reader.Game(str(folder))
        self.number, self.title, self.platform = self.files.number, TITLES[self.files.number], self.files.platform
        self.languages = self.reader.LANGS
        self._images, self._objects, self._floors_read, self._living = {}, {}, {}, {}

    # ----------------------------------------------------------- the build
    @cached_property
    def catalogue(self) -> str:
        with open(os.path.join(self.files.aa, "catalog.json"), "rb") as fh:
            return hashlib.sha256(fh.read()).hexdigest()

    @cached_property
    def known(self) -> bool:
        """Whether this is the build that FFSentinel's page was written from."""
        return self.reader.BOOK["builds"].get(f"{self.number} {self.platform}", {}).get("catalogue") == self.catalogue

    @property
    def version(self) -> str:
        return f"Pixel Remaster, {self.platform}" + ("" if self.known else ", another build than the one FFSentinel read")

    @property
    def fingerprint(self) -> str:
        return f"pixel-1:{self.catalogue[:16]}"

    @cached_property
    def tables(self):
        from .tables import PixelTables
        return PixelTables(self)

    @cached_property
    def older(self):
        """The numbers of the first version of this game; ``None`` for a game that has no pairs."""
        from .older import Older
        try:
            return Older(self)
        except KeyError:
            return None

    # -------------------------------------------------- sound, saves, rules
    @cached_property
    def battle(self):
        from .battle import Rules
        return Rules(self)

    @cached_property
    def sounds(self):
        from .sound import Sounds
        return Sounds(self)

    @property
    def songs(self) -> List[dict]:
        return self.sounds.songs

    @property
    def samples(self) -> List[dict]:
        return self.sounds.samples

    @property
    def saves(self) -> list:
        from .saves import saves
        return saves(self)

    @property
    def saves_note(self) -> str:
        from .saves import NOTE
        return NOTE

    # -------------------------------------------------------------- maps
    @cached_property
    def floors(self) -> Dict[int, tuple]:
        """Number -> (package, floor)."""
        G = self.files
        rows = {r["map_name"]: r["id"] for r in reversed(G.table("map").rows)} if "map" in G.tables else {}
        found = [(package, floor) for package in G.maps for floor in G.floors(package)]
        spare = max(rows.values(), default=0) + 1
        out = {}
        for package, floor in found:
            if floor in rows and rows[floor] not in out:
                out[rows[floor]] = (package, floor)
            else:
                out[spare] = (package, floor)
                spare += 1
        return dict(sorted(out.items()))

    @cached_property
    def number_of(self) -> Dict[str, int]:
        return {floor: n for n, (_package, floor) in self.floors.items()}

    @cached_property
    def map_numbers(self) -> tuple:
        return tuple(self.floors)

    def row(self, number: int) -> dict:
        """The row of a floor in the table ``map``; empty for a floor that has none."""
        row = self.files.rows("map").get(number, {}) if number in self.floors else {}
        return row if row and row.get("map_name") == self.floors[number][1] else {}

    @cached_property
    def world_numbers(self) -> tuple:
        """Floors of an area that the game calls a world."""
        areas, kinds = self.files.rows("area"), self.files.enum("MapConstants/AreaType")
        def world(n):
            kind = areas.get(self.row(n).get("area_id"), {}).get("map_type")
            return "world" in kinds.get(kind, "").lower() if kinds else kind == 0
        return tuple(n for n in self.floors if self.row(n) and world(n))

    @property
    def worlds(self) -> int:
        return len(self.world_numbers)

    def place(self, number: int, lang: str = "en") -> str:
        """The title the game shows, or that of its area, and the name of the floor."""
        G, row = self.files, self.row(number)
        area, title = G.text(G.rows("area").get(row.get("area_id"), {}).get("area_name"), lang), G.text(row.get("map_title"), lang)
        title = f"{area}: {title}" if area and title and area != title else title or area
        return f"{title} ({self.floors[number][1]})".strip() if number in self.floors else ""

    def map_label(self, number: int) -> str:
        return f"{number}  {self.place(number)}"

    def floor(self, number: int):
        """The floor as the reader gives it; the last few are kept."""
        if number not in self._floors_read:
            if len(self._floors_read) >= 8:
                self._floors_read.pop(next(iter(self._floors_read)))
            self._floors_read[number] = self.files.floor(*self.floors[number])
        return self._floors_read[number]

    def scripts_of(self, number: int) -> List[tuple]:
        """(name, path) of the scripts that a floor names and that are there, without reading the floor."""
        package, floor = self.floors[number]
        spec = next(m for m in self.files.package(package)["map"] if m["tilemap"] and m["name"] == floor)
        at = f"{self.reader.MAPS}{package}/"
        return [(s["name"], at + s["asset"] + ".json") for s in spec.get("script", ()) if self.files.has(at + s["asset"] + ".json")]

    def objects(self, number: int) -> dict:
        if number not in self._objects:
            G, F = self.files, self.floor(number)
            kinds, found = G.enum("MapConstants/ObjectType"), {"exits": [], "triggers": [], "people": [], "chests": []}
            for t in F.objects:
                v, kind = t.values, kinds.get(t.values.get("object_type"), "")
                if kind in SILENT:
                    continue
                words = " ".join(G.seen(t, F.tile).split(None, 2)[1:]) if kind else G.seen(t, F.tile).split(None, 2)[-1]
                item = {"x": int(t.x // F.tile), "y": int(t.y // F.tile), "wide": max(1, math.ceil(t.width / F.tile)), "high": max(1, math.ceil(t.height / F.tile)),
                        "kind": kind, "name": t.name, "what": words}
                script = G.rows("script").get(v.get("script_id"), {}).get("script_name")
                if script:
                    item["script"] = str(script)
                if kind in EXITS:
                    item.update(to=v.get("map_id"), point=v.get("point_id"), **({"map": v["map_id"]} if self.row(v.get("map_id")) else {}))
                    found["exits"].append(item)
                elif kind in CHESTS:
                    found["chests"].append({**item, "number": v.get("content_id", 0), "what": f"{self.reader.plain(G.title('content', v.get('content_id')))} x{v.get('content_num', 1)}"
                                                                                               + (f", flag {v['flag_id']}" if v.get("flag_id") else "")})
                else:
                    found["people" if kind in PEOPLE else "triggers"].append(item)
            self._objects[number] = found
        return self._objects[number]

    def map_image(self, number: int):
        """(image, dots a square): a floor as the game shows it on entering, a dot of the game a dot here: squares, water, the sea of a world, far and near grounds, over the
        colour behind everything. Without the game's file of picture programs, which hold numbers of the water, the squares alone."""
        if number not in self._images:
            F, living = self.floor(number), self.living(number)
            if living is not None and living.width * living.height > self.whole * 256:
                from .moving import View
                return View(living, 0.0, {}), F.tile                           # a world takes seconds to paint: only what is looked at
            if living is not None:
                self._keep(number, (Image.fromarray(living.paint(0.0)), F.tile))
                return self._images[number]
            sheet, size = self.media.Sheet(self.files, self.floors[number][0], F.sheets), F.tile
            image, tiles = Image.new("RGBA", (F.width * size, F.height * size)), {}
            for layer in F.layers:
                if layer.name not in self.media.LAYERS or not any(layer.squares):
                    continue
                drawn = Image.new("RGBA", image.size)
                for i, g in enumerate(layer.squares):
                    if not g:
                        continue
                    if g not in tiles:
                        try:
                            tiles[g] = Image.frombytes("RGBA", (size, size), b"".join(sheet.square(g)))
                        except (StopIteration, IndexError, ValueError):       # a square that no sheet of the floor holds
                            tiles[g] = None
                    if tiles[g] is not None:
                        drawn.paste(tiles[g], (i % F.width * size, i // F.width * size))
                if layer.opacity != 1:
                    drawn.putalpha(drawn.getchannel("A").point(lambda a, o=layer.opacity: round(a * o)))
                image = Image.alpha_composite(image, drawn)
            self._keep(number, (image, size))
        return self._images[number]

    def _keep(self, number, found):
        if len(self._images) >= self.kept:
            self._images.pop(next(iter(self._images)))
        self._images[number] = found

    # ------------------------------------------------- maps that move
    map_rate = 15                          # pictures a second of a map at play
    whole = 8192                           # squares up to which every picture of a floor at play is made whole; of larger ones, only what is looked at
    memory = 300_000_000                   # bytes that such pictures may take

    def living(self, number: int):
        """A floor that can be painted at any moment, or ``None`` where the game's files do not suffice."""
        if number not in self._living:
            from .moving import LivingFloor
            try:
                found = LivingFloor(tool("pr_moving").Moving(self.files, *self.floors[number]))
            except (FileNotFoundError, KeyError, StopIteration, ValueError):
                found = None
            if len(self._living) >= 3:
                self._living.pop(next(iter(self._living)))
            self._living[number] = found
        return self._living[number]

    def map_moves(self, number: int) -> str:
        """What moves on a floor without a script, in words."""
        living = self.living(number)
        if living is None:
            return ""
        found = living.living.moves()
        found["the sea"] = found.pop("sea of a world", 0)
        words = [f"{found[k]} {label}" for k, label in (("squares that change", "squares that change"), ("squares with colours that run", "with colours that run"), ("squares of water", "squares of water"),
                                                        ("grounds that run", "far or near ground(s)")) if found.get(k)] + ["the sea"] * found["the sea"]
        return "moves: " + ", ".join(words) if words else ""

    def map_motion(self, number: int, layers=(), state=None):
        """The pictures of a floor, one after the other. A large one is painted only where the page looks at it."""
        from .moving import View
        living, marks = self.living(number), {}
        dots = living.width * living.height
        if dots > self.whole * 256:
            for k in count():
                yield View(living, k / self.map_rate, marks)
        for k in range(max(2, min(100, self.memory // (3 * dots)))):
            yield Image.fromarray(living.paint(k / self.map_rate))

    def notes(self, number: int) -> List[str]:
        G, F, row = self.files, self.floor(number), self.row(number)
        out = [f"package {self.floors[number][0]}", f"{F.width} x {F.height} squares of {F.tile} dots, layers " + ", ".join(l.name.split("/")[-1] for l in F.layers)]
        out += self.older.map_notes(self.floors[number][1]) if self.older else []
        if not row:
            return out + ["The table map has no row for this floor."]
        song = G.rows("bgm_asset").get(row.get("bgm_id"), {}).get("asset_name")
        script = G.rows("map_script").get(row.get("script_id"), {}).get("script_name") or G.rows("script").get(row.get("script_id"), {}).get("script_name")
        out += [f"song {row.get('bgm_id')}" + (f" ({song})" if song else ""), f"script of the floor: {script or row.get('script_id') or 'none'}"]
        scripts = self.scripts_of(number)
        out.append(f"{len(scripts)} scripts" + (f", {len(F.scripts) - len(scripts)} more named with no file behind them" if len(F.scripts) > len(scripts) else ""))
        other = Counter(G.enum("MapConstants/ObjectType").get(t.values.get("object_type"), "no kind") for t in F.objects)
        left = [f"{n} {kind}" for kind, n in other.items() if kind in SILENT]
        if left:
            out.append("not marked: " + ", ".join(left))
        if F.missing:
            out.append("named but not there: " + ", ".join(F.missing))
        battles = G.rows("monster_set").get(row.get("monster_set_id"))
        if battles:
            out += ["", f"Battles (set {row['monster_set_id']}), after {row.get('required_steps_min')} to {row.get('required_steps_max')} steps:"]
            for k in range(1, 33):
                party, rate = battles.get(f"monster_set{k}"), battles.get(f"monster_set{k}_rate")
                if party:
                    out.append(f"  {rate if rate is not None else '':>3}  {party} {self.reader.plain(G.who(party))}")
        elif row.get("encount_area_grid_id"):
            out += ["", f"Battles by the square: grid {row['encount_area_grid_id']} of the table encount_area_grid."]
        return out

    @staticmethod
    def line(_kind: str, item: dict) -> str:
        return item["what"]

    @staticmethod
    def starts(item: dict, summary: str) -> bool:
        """Whether the event with this title belongs to a thing of a map, for the jump to Script Tools."""
        return "script" in item and summary.lower().startswith(item["script"].lower() + ":")

    @cached_property
    def script_paths(self) -> Dict[str, str]:
        """Name of a script in small letters -> its path."""
        return {os.path.basename(p)[:-5].lower(): p for p in reversed(self.files.scripts())}

    # ------------------------------------------------------------- texts
    def texts(self) -> Dict[str, object]:
        """Label -> maker of records; a record holds its text once for each of the twelve languages, behind its key."""
        G, names = self.files, list(self.files.lists("ja"))
        order = [n for n in LISTS if n in names] + sorted(n for n in names if n not in LISTS and n != "story_cha")

        def make(name):
            lists = [G.lists(lang) for lang in self.languages]
            keys = list(dict.fromkeys(k for found in lists for k in found.get(name, ())))
            who = [found.get("story_cha", {}) if name == "story_mes" else {} for found in lists]
            said = self.older.lines if name == "story_mes" and self.older else {}
            mark = {k: f", old message {said[k][0]}" + ("" if said[k][1] == "H" else f", {SURE[said[k][1]]}") for k in keys if k in said}
            return [[f"[{k}{mark.get(k, '')}] " + (f"{w[k]}: " if w.get(k) else "") + found.get(name, {}).get(k, "") if found.get(name, {}).get(k) else "" for found, w in zip(lists, who)] for k in keys]
        return {LISTS.get(name, name): (lambda n=name: make(n)) for name in order}

    # ---------------------------------------------------------- pictures
    def pictures(self, kind: str):
        from .pictures import pictures
        return pictures(self, kind)

    def picture_of(self, table: str, row) -> Optional[tuple]:
        """(gallery page, key) of the picture of a record, for the Data Browser."""
        G = self.files
        if table == "monster":
            asset = G.rows("monster_asset").get(row.fields.get("monster_asset_id"))
            return ("monsters", f"{asset['group_name']}_{asset['asset_name']}".lower()) if asset else None
        if table == "monster_asset":
            return "monsters", f"{row.fields.get('group_name')}_{row.fields.get('asset_name')}".lower()
        if table in ("character_asset", "field_character_asset", "mapobject", "battle_background_asset"):
            name = str(row.fields.get("asset_name") or "").lower()
            return ("backgrounds" if table == "battle_background_asset" else "characters", name) if name else None
        return None


def game_of(data, key: str) -> Optional[PixelGame]:
    """The loaded game of an edition (or of the Android field beside it), shared by every view, or ``None``."""
    files = data.titles.get(key)
    if files is None or key not in NUMBER_OF:
        return None
    if getattr(files, "game", None) is None:
        files.game = PixelGame(files.path, key)
    beside = data.titles.get(SAVED[NUMBER_OF[key]]) if key == STEAM[NUMBER_OF[key]] else None
    files.game.saved = str(beside.path) if beside else ""
    return files.game
