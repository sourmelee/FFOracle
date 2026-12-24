"""The After Years on the PSP disc (Final Fantasy IV: The Complete Collection), read as dumps of its 13 tales.

The disc keeps this game in the files of the phone version, so each tale is a ``Dump`` like an i-mode chapter. Three things
are its own: the texts (one file for the disc, in English, French and Japanese), the items (rows without names) and the maps,
which are drawn from its own art; which picture belongs to which map is found by the squares one can walk on. Formats and
evidence: FFSentinel's ``docs/games/ff4-psp.md``. Nothing here needs Tk.
"""
from __future__ import annotations

import hashlib
import re
from collections import Counter, defaultdict
from functools import cached_property
from typing import Dict, Iterator, List, Optional

from PIL import Image

from ..ffsentinel import tool
from ..rom_common import Picture

DISC = "ff4-psp"                           # the key of the disc in ``FFData.titles``
BORROWED = "borrowed from the PSP version"
LANGUAGES = ("en", "fr", "jp")
MOST = 2001                                # messages of a tale at most
ACROSS = 4                                 # sheets in a row of a scene's picture
SHEETS = "Tile sheets of a scene, side by side"
SQUARE = 32                                # dots of a square in this version's art
_WIDE = str.maketrans({chr(0xFF01 + i): chr(0x21 + i) for i in range(94)})


def plain(text: str) -> str:
    """A text without the marks for who speaks and where a line is set in; numbers the game fills in stay as <n3>."""
    return re.sub(r"<who \d+>|<f\d>", "", text).replace("<n3>", " ").replace(" / ", "\n").replace(" | ", "\n\n").strip() if "<" in text or "/" in text or "|" in text else text.strip()


def _bare(text: str) -> str:
    """What two spellings of a Japanese name have in common."""
    return re.sub(r"<[^>]*>|[\s\u3000/;|~]", "", text.translate(_WIDE))


class Disc:
    """The opened disc, shared by both of its games and by the phone edition that borrows from it."""

    def __init__(self, path):
        P = tool("ff4_psp")
        self.path, self.book = str(path), P.BOOK
        self.archive = P.Archive(self.path)
        self.texts = P.Texts(self.archive)
        self.tales = list(self.book["tales"])
        self._files: Dict[str, dict] = {}
        self._sheets: Dict[tuple, list] = {}

    @cached_property
    def scenes(self):
        return tool("ff4_psp_media").Scenes(self.archive)

    def title(self, tale: str) -> str:
        return self.book["tales"][tale]["name"]

    def files(self, tale: str) -> dict:
        """The files of a tale under the names of the phone version."""
        if tale not in self._files:
            self._files[tale] = tool("ff4_psp").tale(self.archive, tale, self.texts)
        return self._files[tale]

    def said(self, tale: str, language: str = "en") -> List[str]:
        """The messages of a tale by the numbers its maps use."""
        base = self.book["tales"][tale]["texts"]
        later = [v["texts"] for v in self.book["tales"].values() if v["texts"] > base]
        count = min(MOST, min(later, default=base + MOST) - base, len(self.texts.raw(language)) - base)
        return [plain(self.texts.text(base + i, language)) for i in range(count)]

    def messages(self, tale: str, beside: bool = False) -> list:
        """[(speaker, text)] as the phone readers keep them; ``beside``: Japanese with the English line after it."""
        if not beside:
            return [("", t) for t in self.said(tale)]
        return [("", f"{j}\n[{e}]" if j and e else j or e) for j, e in zip(self.said(tale, "jp"), self.said(tale))]

    @cached_property
    def _english(self) -> Dict[str, str]:
        found = defaultdict(Counter)
        for i in range(len(self.texts.raw("jp"))):
            japanese, english = _bare(self.texts.text(i, "jp")), self.name_at(i)
            if japanese and english and re.search("[A-Za-z]", english):
                found[japanese][english] += 1
        return {k: v.most_common(1)[0][0] for k, v in found.items()}

    def name_at(self, i: int, language: str = "en") -> str:
        return " ".join(re.sub(r"<f3><n\d>", ", ", self.texts.text(i, language)).replace(" / ", " ").split()).replace(" ,", ",").replace(";", "")

    def english(self, japanese: str, kind: str = "", number: int = -1) -> str:
        """The English text of the disc for a Japanese name: the one at the place of the record when its Japanese is this name, else any with it."""
        bare = _bare(japanese)
        base = self.book["texts"].get(kind)
        if base is not None and 0 <= number and _bare(self.texts.text(base + number, "jp")) == bare:
            return self.name_at(base + number)
        return self._english.get(bare, "")

    # ------------------------------------------------------------- maps
    def scene_of(self, tale: str, number: int) -> Optional[tuple]:
        """(file, layout) of the picture of a map, or ``None``."""
        found = self.book["scenes_of_a_tale"].get(f"{tale} {number}") or self.book["scenes_later"].get(str(number))
        return tuple(found.split("/")) if found else None

    def alike(self, scene: tuple, ground: List[bytes]) -> float:
        """Share of the squares of a map that do the same in the layout."""
        levels = self.scenes.layout(*scene)[3]
        return max((sum(a == b for a, b in zip(x, g)) / len(g) for x in levels for g in ground if len(x) == len(g) and any(g)), default=0.0)

    def _sheet(self, file: str, group: str) -> list:
        key = file, group
        if key not in self._sheets:
            M, inside, out = tool("ff4_psp_media"), self.scenes.inside(file), []
            for part in ("base", "var", "anm"):
                raw = inside.get(f"{group}_{part}.tm2")
                p = M.tim2(raw) if raw else None
                out.append(Image.frombytes("RGBA", (p.w, p.h), p.rgba()) if p else None)
            if len(self._sheets) >= 6:
                self._sheets.pop(next(iter(self._sheets)))
            self._sheets[key] = out
        return self._sheets[key]

    def draw(self, file: str, name: str) -> Image.Image:
        """A layout with its tiles, 32 dots a square; moving tiles in their first picture."""
        w, h, layers, _levels = self.scenes.layout(file, name)
        group = self.scenes.sets(file)[name]
        out = Image.new("RGBA", (SQUARE * w, SQUARE * h), (0, 0, 0, 255))
        sheets = self._sheet(file, group) if group else [None] * 3
        for k, layer in enumerate(layers):
            for i, t in enumerate(layer):
                sheet = sheets[t >> 8] if t < 768 and (t or not k) else None
                if sheet is None:
                    continue
                x, y = (t & 15) * SQUARE, (t >> 4 & 15) * SQUARE
                if x < sheet.width and y < sheet.height:
                    out.alpha_composite(sheet.crop((x, y, x + SQUARE, y + SQUARE)), (i % w * SQUARE, i // w * SQUARE))
        return out.convert("RGB")

    # --------------------------------------------------------- pictures
    def sheets(self, file: str) -> Image.Image:
        """Every sheet of a scene file side by side: 256 tiles of 32 dots each, the fixed ones, their variants and the moving ones."""
        sheets = [self.picture(raw) for name, raw in sorted(self.scenes.inside(file).items()) if re.fullmatch(r".*_(base|var|anm)\.tm2", name)]
        wide, high = max(s.width for s in sheets), max(s.height for s in sheets)
        out = Image.new("RGBA", (wide * min(ACROSS, len(sheets)), high * -(-len(sheets) // ACROSS)))
        for i, sheet in enumerate(sheets):
            out.paste(sheet, (i % ACROSS * wide, i // ACROSS * high))
        return out

    def picture(self, raw) -> Image.Image:
        p = tool("ff4_psp_media").tim2(raw)
        return Image.frombytes("RGBA", (p.w, p.h), p.rgba())

    def inside(self, path: str) -> dict:
        return self.archive.inside(path)

    def songs(self) -> List[tuple]:
        """(path, name) of the recordings, the new arrangement before the one of the Super Famicom."""
        def title(p):
            name = p.rsplit("/", 1)[-1][:-4]
            kind = "" if name.startswith("BGM_") else "sound of a summoned monster, " if name.startswith("SE_") else "sound, "
            return ("Super Famicom arrangement, " if "/SFC/" in p else "") + kind + name.removeprefix("BGM_").removeprefix("SE_").replace("_", " ").title()
        return [(p, title(p)) for p in sorted(self.archive.files, key=lambda p: ("/SFC/" in p, not p.rsplit("/", 1)[-1].startswith("BGM_"), p)) if p.endswith(".at3")]


def disc_of(data) -> Optional[Disc]:
    """The loaded disc, opened once."""
    files = data.titles.get(DISC)
    if files is None:
        return None
    if getattr(files, "disc", None) is None:
        files.disc = Disc(files.path)
    return files.disc


def sha(disc: Disc, tale: str) -> str:
    return hashlib.sha256(f"{disc.path}:{disc.archive.size}:{tale}".encode()).hexdigest()


def sketch(record: dict) -> Image.Image:
    """A map without a picture: its squares by what they do, 16 dots each."""
    w, h = record["width"], record["height"]
    ground = record["ground"][0]
    shades = {0: (36, 36, 44), 1: (150, 150, 140)}
    image = Image.new("RGB", (w, h))
    image.putdata([shades.get(v, (90 + v * 37 % 120, 110, 160 - v * 53 % 90)) for v in ground[:w * h]])
    return image.resize((16 * w, 16 * h), Image.Resampling.NEAREST)


# ------------------------------------------------------------------ gallery
def pictures(game, kind: str) -> Iterator[Picture]:
    """The pictures of the tales of a game that come from the disc."""
    parts = [p for p in game.parts if p.disc is not None and not p.borrowed]
    if not parts:
        return iter(())
    return {"characters": _characters, "monsters": _monsters, "backgrounds": _backgrounds, "tilesets": _tilesets}.get(kind, lambda *_a: iter(()))(game, parts)


def _tilesets(game, parts):
    """The sheets of the scenes that a map of these tales is drawn from."""
    disc, used = parts[0].disc, defaultdict(list)
    for number in game.map_numbers:
        scene = game.scene(number)
        if scene:
            used[scene[0]].append(game.place(number).rpartition("(")[2].rstrip(")").split(",")[0])
    for file in sorted(used):
        yield Picture(f"sheets_{file[3:]}", ", ".join(dict.fromkeys(used[file]))[:70], SHEETS, lambda f=file: disc.sheets(f))


def _characters(game, parts):
    disc, seen = parts[0].disc, {}
    P = tool("ff4_phone")
    members = {}
    for part in parts:
        for i, m in enumerate(P.members(part.phone.files)[0]):
            members.setdefault((m["figure"], m["figure_palette"]), game.members[i] if i < len(game.members) else m["name"])
    for part in parts:
        for name, raw in part.phone.files.items():
            found = re.fullmatch(r"TA_fChara_(\d+)_(\d+)\.tm2", name)
            if not found:
                continue
            number, palette = map(int, found.groups())
            content = hashlib.md5(raw).digest()
            if content in seen.setdefault((number, palette), {}):
                continue
            key = f"figure{number:03d}_{palette}" + ("" if not seen[number, palette] else f"_{part.tale}")
            seen[number, palette][content] = key
            yield Picture(key, members.get((number, palette), ""), "Figures of the maps: poses", lambda r=raw: disc.picture(r), (32, 32))
    for path, group, pattern in (("data/menu/menu_common_ta.lzs", "Portraits", r"face"), ("data/btl_char00.lzs", "Party in battle: poses", r"TA")):
        for name, raw in disc.inside(path).items():
            if name.startswith(pattern) and name.endswith(".tm2"):
                yield Picture(re.sub(r"\W", "_", name[:-4]), name[:-4] if group != "Portraits" else "", group, lambda r=raw: disc.picture(r), (48, 48) if group != "Portraits" else None)


def _monsters(game, parts):
    disc, seen, names = parts[0].disc, set(), {}
    for row in game.tables.rows("monsters"):                # the disc names a picture by its monster
        names[row.id] = row.name
    files = sorted(p for p in disc.archive.files if re.fullmatch(r"data/battle/\d+ta_mon\.lzs", p))
    wanted = {f"{disc.tales.index(p.tale):02d}" for p in parts}
    for path in files:
        if path.rsplit("/", 1)[-1][:2] not in wanted:
            continue
        for name, raw in disc.inside(path).items():
            found = re.fullmatch(r"ms_(\d+)([a-z]?)\.(?:lzs|tm2)", name)
            if not found or name in seen:
                continue
            seen.add(name)
            number, palette = int(found[1]), ord(found[2]) - 96 if found[2] else 0
            yield Picture(f"monster{number:03d}_{palette}", names.get(number, ""), "Monsters", lambda r=raw: disc.picture(r))


def _backgrounds(game, parts):
    disc = parts[0].disc
    for path in sorted(p for p in disc.archive.files if p.startswith("data/battle/bg/")):
        key = path.rsplit("/", 1)[-1][:-4]
        yield Picture(f"background{key[3:]}", "", "Battle backgrounds", lambda p=path: disc.picture(next(iter(disc.inside(p).values()))))
