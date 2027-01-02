"""Final Fantasy VI for Android: the data of the Japanese Advance cartridge, corrected as the program does it at
the start, with redrawn maps and pictures, recorded sound and texts in 12 languages.

Reader: FFSentinel's ``ff6_android.py``; formats and evidence are in its ``docs/games/ff6-android.md``.
"""
from __future__ import annotations

import io
import re
from functools import cached_property
from typing import Dict, Iterator, List

from PIL import Image

from ..ffsentinel import picture_names, tool
from ..rom_common import Picture
from .data import WORLDS, AdvanceGame
from .films import Film

#: place of the language in the texts -> code; the third place is empty
LANGUAGES = {1: "en", 0: "ja", 3: "de", 4: "fr", 5: "it", 6: "es", 7: "zh-Hans", 8: "zh-Hant", 9: "ko", 10: "th", 11: "ru", 12: "pt"}
GROUND = {0: ("world/ground/world00_ground%02d%02d.png", 16, "world/ground/world00_water.pkm"),
          1: ("world/ground/world10_ground%02d%02d.png", 16, "world/ground/world10_water.pkm"),
          2: ("snake/ground/snake_ground%d%d.png", 8, None)}
#: word in the file name -> (group, table of the number, first letters of the key, which the other editions share)
FILMS = {"magic": ("Attacks: frames in order", "magic", "attack"), "summon": ("Summons: frames in order", "espers", "summon"),
         "weapon": ("Weapons: frames in order", "items", "weapon")}
FOLDERS = {"Event album": "Graphic/Ui/EventAlbum/", "Bestiary, large": "Graphic/Ui/Monster_L/", "Bestiary, medium": "Graphic/Ui/Monster_M/", "Bestiary, small": "Graphic/Ui/Monster_S/",
           "Bestiary, backgrounds": "Graphic/Ui/Monster_BG/", "Bestiary, more parts": "Graphic/Ui/Monster_Extension/", "Espers": "Graphic/Ui/Genju/", "Portraits, medium": "Graphic/Ui/Face_M/",
           "Portraits, small": "Graphic/Ui/Face_S/", "Party in the menu": "Graphic/Ui/SdChara/", "Party from the side": "Graphic/Ui/SdChara_Side/", "Party in battle": "Graphic/Ui/SdBattle/",
           "Icons": "Graphic/Ui/ICON/", "Status icons": "Graphic/Ui/Ico_Status/", "Opening": "Graphic/Opening/", "Ending": "Graphic/Ending/", "Events": "Graphic/Event/", "Other pictures": "Graphic/Ui/"}


class AndroidGame(AdvanceGame):
    # Android draws the map through its own reader. The Maps page still shows
    # the story-filtered people and triggers in its lists and markers.
    map_layers = {}
    version = "Android, 12 languages"
    kept = 6                               # maps in memory; one takes up to 25 MB
    world_scale = "a quarter of its"
    languages = tuple(LANGUAGES.values())

    def _open(self):
        return tool("ff6_android").Android(*self.path)

    def _script(self):
        return tool("ff6_android").AndroidScript(self.rom)

    def place(self, number: int) -> str:
        return WORLDS[number] if number < self.worlds else self.rom.names("maps")[number] if number in self.map_numbers else ""

    # ------------------------------------------------------------- maps
    def _make_map(self, number: int):
        if number < self.worlds:
            return self._world(number), 8
        w, h, rows = self.rom.map_image(number)
        return Image.frombytes("RGB", (w, h), b"".join(bytes(r) for r in rows)), 32

    def _world(self, number: int):
        """The ground pictures at a quarter of their size, above the picture of the water."""
        pattern, cells, water = GROUND[number]
        out = Image.new("RGB", (cells * 128, cells * 128))
        if water:
            w, h, rows = tool("ff6_android").pkm(self.rom.obb.read(water))
            tile = Image.frombytes("RGB", (w, h), b"".join(rows)).resize((w // 4, h // 4), Image.Resampling.BOX)
            for y in range(0, out.height, tile.height):
                for x in range(0, out.width, tile.width):
                    out.paste(tile, (x, y))
        for row in range(cells):
            for column in range(cells):
                if self.rom.obb.has(pattern % (row, column)):
                    image = self._png(pattern % (row, column)).resize((128, 128), Image.Resampling.BOX)
                    out.paste(image, (column * 128, row * 128), image)
        return out

    def notes(self, number: int) -> List[str]:
        lines = super().notes(number)
        found = self.rom.map_file(number) if number >= self.worlds else None
        if found is not None:
            new = [sum(map(bool, layer)) for layer in found.get("replaced", ())]
            whole = sorted(layer + 1 for layer in self.rom.map_pictures(number))
            lines += ["", "redrawn at twice the size" + (f"; new tiles: {new[0]} on layer 1, {new[1]} on layer 2" if any(new) else "")]
            lines += ["painted as a whole: layer " + ", ".join(map(str, whole))] if whole else []
        return lines

    # ------------------------------------------------------------- text
    def texts(self) -> Dict[str, object]:
        """Label -> function that returns, for each number, the text in every language."""
        rom = self.rom

        def make(numbers):
            return [[rom.said(i, place) for place in LANGUAGES] for i in numbers]
        out = {"Dialogue": lambda: make(range(rom.DIALOGUES))}
        for kind in rom.d["lists"]:
            out[kind.replace("_", " ").capitalize()] = lambda k=kind: make(rom._range(k))
        for kind in rom.d["names"]:
            out[f"Names: {kind.replace('_', ' ')}"] = lambda k=kind: make(rom._range(k))
        return out

    # ------------------------------------------------------------ sound
    @cached_property
    def songs(self) -> List[dict]:
        """Songs keep the numbers of the SNES; from 100 on the files are its sound effects."""
        reader, titles, where, out = tool("ff6_android"), self.rom.names("songs"), self.song_places(), []

        def make(name):
            s = reader.sound(self.rom.obb.read(name))
            return s["data"] if s["kind"] == 5 else reader.wav(reader.adpcm(s), s["channels"], s["rate"])
        for name in sorted(self.rom.files):
            found = re.fullmatch(r"sound/s(\d+)\.akb", name)
            if found or name.startswith("sound/"):
                i = int(found[1]) if found else -1
                kind = reader.sound(self.rom.obb.read(name))["kind"]
                out.append({"number": i, "name": f"song{i:02d}" if 0 <= i < 100 else f"effect{i - 100:03d}" if found else name[6:-4].lower(),
                            "title": titles[i] if 0 <= i < len(titles) else "", "where": where.get(i, []), "ext": ".ogg" if kind == 5 else ".wav", "make": lambda n=name: make(n)})
        return out

    samples = ()                           # every sound is a recording

    # --------------------------------------------------------- pictures
    def _png(self, name):
        return Image.open(io.BytesIO(self.rom.obb.read(name))).convert("RGBA")

    def _drawn(self, name):
        """A .bmp or .tga file; its first colour is the empty one."""
        w, h, rows, palette = self.rom.picture(name)
        data = b"".join(bytes(r) for r in rows)
        if palette is None:
            return Image.frombytes("RGBA", (w, h), data)
        image = Image.frombytes("P", (w, h), data)
        image.putpalette([v for i, c in enumerate(palette[:256]) for v in (*c, 0 if i == 0 or c == (255, 0, 255) else 255)], "RGBA")
        return image.convert("RGBA")

    def _file(self, name):
        if name.endswith(".flb.gz"):
            return Film(self.rom.obb.read(name)).sheet()
        return self._png(name) if name.endswith(".png") else self._drawn(name)

    def _picture(self, name, label, group, key=None):
        """``key``: the one another edition gives the same picture, else the name of the file."""
        return Picture(key or re.sub(r"\.\w+(\.gz)?$", "", name).replace("/", "_").lower(), label, group, lambda: self._file(name))

    def pictures(self, kind: str) -> Iterator[Picture]:
        return {"characters": self._characters, "monsters": self._monsters, "tilesets": self._tilesets, "backgrounds": self._backgrounds,
                "effects": self._effects, "interface": self._interface}[kind]()

    def _named(self, kind, number):
        names = self.rom.names(kind)
        return names[number] if 0 <= number < len(names) else ""

    def _characters(self):
        seen = picture_names("ff6")
        for name in sorted(self.rom.files):
            found = re.fullmatch(r"character/char([0-9a-f]{2})(\w*)\.bmp\.gz", name)
            if found:
                i = int(found[1], 16)
                yield self._picture(name, self._named("characters", i) if i < 14 else seen["field_sprites"].get(str(i)) or seen["android_field_sprites"].get(str(i), ""), "Party and people: other colours" if found[2] else
                                    "Party and people: poses" if i < 22 else "People and objects", f"sprite{i:03d}" + (f"_{found[2].strip('_')}" if found[2] else ""))
        for i in range(23):
            yield self._picture(f"Graphic/Ui/Face_L/F_{i:02x}000.png", self._named("characters", i) if i < 14 else seen["android_portraits"].get(str(i), ""), "Portraits", f"portrait{i:02d}")

    def _monster_label(self, i):
        from .pictures import figure_name
        added = i - 36 if i >= 420 else -1
        name = self._named("monsters", i if i < 384 else added) or figure_name(self.rom.names("espers"), i, True)
        return name, "Monsters" if i < 384 or added > 0 else "Espers and scene figures"

    def _monsters(self):
        for name in sorted(self.rom.files):
            found = re.fullmatch(r"battle/monster/mon([0-9a-f]{3})(\w*)\.tga\.gz", name)
            if found:
                i = int(found[1], 16)
                label, group = self._monster_label(i)

                def make(n=name):
                    image = self._drawn(n)
                    return image.crop(image.getbbox() or (0, 0, 8, 8))
                yield Picture(f"monster{i:03d}" + (f"_{found[2]}" if found[2] else ""), label, group, make)

    def _tilesets(self):
        """For each map its characters, then the new tiles of layers 1 and 2."""
        def make(number):
            f = self.rom.map_file(number)
            parts = [(f["characters"], f["palette"])] + [(rows, f["new palette"]) for rows, used in zip(f.get("new tiles", ()), f.get("replaced", ())) if any(used)]
            out = Image.new("RGBA", (512 * len(parts), 512))
            for i, (rows, palette) in enumerate(parts):
                image = Image.frombytes("P", (512, 512), b"".join(rows))
                image.putpalette([v for n, c in enumerate(palette) for v in (*c, 255 if n & 15 else 0)], "RGBA")
                out.paste(image.convert("RGBA"), (512 * i, 0))
            return out
        for number in range(self.worlds, len(self.map_numbers)):
            if self.rom.obb.has("field/map/map%03d.bin.gz" % number):
                yield Picture(f"tiles{number:03d}", self.place(number), self.place(number) or "Without a name", lambda n=number: make(n))

    def _backgrounds(self):
        for name in sorted(self.rom.files):
            if name.startswith("battle/bg/"):
                yield self._picture(name, picture_names("ff6")["backgrounds"].get(int(name[14:17]), ""), "Battle backgrounds", f"background{int(name[14:17]):02d}" + name[17:].split(".")[0])
            elif name.startswith("field/screen/"):
                yield self._picture(name, self.place(int(name[22:25])), "Painted map layers")
            elif name.startswith("field/bg/"):
                yield self._picture(name, "", "Clouds and other third layers")
            elif name.startswith("field/anime/map") and name.endswith(".bmp.gz"):
                yield self._picture(name, "", "Moving tiles")
            elif re.fullmatch(r"(Sky/sky\d|world/ground/world\d\d_water)\.pkm(\.gz)?", name):
                def make(n=name):
                    w, h, rows = tool("ff6_android").pkm(self.rom.obb.read(n))
                    return Image.frombytes("RGB", (w, h), b"".join(rows)).convert("RGBA")
                yield Picture(name.split("/")[-1].split(".")[0].lower(), "", "Sky and water of the world maps", make)

    def _effects(self):
        """The films of the attacks; ``obj``, ``bg1`` and ``bg3`` are played at the same time."""
        rest = []
        for name in sorted(self.rom.files):
            found = re.fullmatch(r"Flb/Effect/([a-z]+)_([0-9a-f]{3})_(\w+)\.flb\.gz", name)
            if found and found[1] in FILMS:
                group, kind, key = FILMS[found[1]]
                i = int(found[2], 16)
                yield self._picture(name, self._named(kind, i), group, f"{key}{i:03d}_{found[3]}")
            elif name.startswith("Flb/Effect/"):
                rest.append(self._picture(name, "", "Other effects: frames in order"))
        yield from rest

    def _interface(self):
        done = set()
        for group, folder in FOLDERS.items():
            for name in sorted(self.rom.files):
                if name.startswith(folder) and name not in done and "Face_L" not in name:
                    done.add(name)
                    monster = re.search(r"mon([0-9a-f]{3})", name)
                    album = re.search(r"SS_(\d+)", name)
                    yield self._picture(name, self._monster_label(int(monster[1], 16))[0] if monster else " ".join(self.rom.text("event_titles", int(album[1])).split()) if album else "", group)
        for name in sorted(self.rom.files):
            if name.startswith("Flb/") and not name.startswith("Flb/Effect/"):
                yield self._picture(name, "", "Menus: " + name.split("/")[2] if name.startswith("Flb/Ui/") else "Films")
