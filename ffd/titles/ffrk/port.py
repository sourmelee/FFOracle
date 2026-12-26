"""Heroes of Record Keeper as character sheets of Final Fantasy Dimensions (Android), through Ports.

A hero of Record Keeper is 16 x 24 dots, looks to the left and is drawn in the manner of the sixth game: the very cell of the phone version's sheets.
So the poses are laid out like a sheet of the phone (``chpk``), only with cells 24 dots wide, because arms and hair reach further, and then go the
way of every other character port: twice the size, onto the places the Android animation reads (``ffd/sprites/mappings``).

* ``battle``: the sheet of a job, ``fldchr{job}_{member}``, with its menu sheet ``_1``. Every one of the 311 heroes and outfits has the poses.
* ``field``: a member's own sheet with the walk in four directions, ``fldchr13_0`` to ``fldchr20_0``. It needs the hero's theatre figure, which turns
  its face and its back; most heroes have one, those of *Dimensions II* do not.

A port item keeps numbers and the place of the user's files, never a picture.
"""
from __future__ import annotations

import copy
from typing import Dict, List, NamedTuple, Optional, Tuple

from PIL import Image

from .data import FfrkGame, open_files
from .drawing import M, layers_picture

SLOT, PACK = "Record Keeper", "figure"
CELL = (24, 24)
#: sheet -> cell (column, row) -> (move, frame) in the order of preference. The names of the cells are those of the mapping specs.
BATTLE = {
    (0, 0): (("idle", 0),), (1, 0): (("ready", 0), ("defense", 0)), (2, 0): (("attack", 0),), (3, 0): (("attack", 1), ("attack", 0)),
    (4, 0): (("attack_2", 0), ("chant_end", 0)), (5, 0): (("attack_2", 1), ("attack", 1)), (6, 0): (("fatal", 0), ("squat", 0)),
    (0, 1): (("damage", 0),), (1, 1): (("chant_wait", 0),), (2, 1): (("chant_wait", 1), ("chant_wait", 0)), (3, 1): (("hands_up", 1), ("chant_end", 0)),
    (4, 1): (("walk", 1), ("walk", 0)), (5, 1): (("walk", 0),), (6, 1): (("walk", 1), ("walk", 0)),
    (7, 0): (("dead", 0),),                                 # a place of our own: the phone turns a standing pose, we have one that lies
}
FIELD = {
    (0, 0): (("front", 0),), (1, 0): (("front_walk", 0),), (2, 0): (("front_walk", 2), ("front_walk", 1)), (3, 0): (("squat", 0),), (4, 0): (("front_hands_up", 1), ("front", 0)),
    (0, 1): (("back", 0),), (1, 1): (("back_walk", 0),), (2, 1): (("back_walk", 2), ("back_walk", 1)), (3, 1): (("front_hands_up", 0), ("front", 0)),
    (0, 2): (("stop", 0), ("idle", 0)), (1, 2): (("walk", 1), ("walk", 0)), (2, 2): (("walk", 1), ("walk", 0)), (3, 2): (("sad", 0), ("front", 0)),
    (0, 3): (("idle", 0),), (1, 3): (("ready", 0), ("idle", 0)), (2, 3): (("attack", 0), ("idle", 0)), (3, 3): (("attack", 1), ("idle", 0)), (4, 3): (("fatal", 0), ("squat", 0), ("idle", 0)),
    (0, 4): (("damage", 0), ("idle", 0)), (1, 4): (("chant_wait", 0), ("idle", 0)), (2, 4): (("chant_wait", 1), ("chant_wait", 0), ("idle", 0)), (3, 4): (("attack_2", 0), ("chant_end", 0), ("idle", 0)),
    (4, 4): (("hands_up", 1), ("hands_up", 0), ("idle", 0)), (0, 5): (("dead", 0), ("squat", 0)), (2, 5): (("attack_2", 1), ("attack", 1), ("idle", 0)),
}
SHEETS: Dict[str, Tuple[dict, int, int, str]] = {"battle": (BATTLE, 8, 2, "character_battle.json"), "field": (FIELD, 5, 6, "character_main.json")}
LABELS = {"battle": "Battle sheet of a job", "field": "Own sheet: walks in four directions"}


class Source(NamedTuple):
    """Where the poses of a hero come from."""
    number: int
    figure: str                            # file of the figure in battle
    theatre: Optional[str]                 # and of the figure of the theatre, that also turns


def sources(game: FfrkGame) -> Dict[int, Source]:
    """Every hero and outfit, with the theatre figure of the same number where that one can turn round."""
    turning = game.shows("Theatre figures")
    out = {}
    for number, files in game.shows("Heroes").items():
        base = next((s for s in files if s.part == "base"), None)
        if base is None:
            continue
        same = [s for s in turning.get(number, ()) if s.part == str(number)]
        theatre = next((s for s in same if _turns(game, s.file)), same[0] if same else None)
        out[number] = Source(number, base.file, theatre.file if theatre else None)
    return out


def turns(game: FfrkGame, source: Source) -> bool:
    """Whether the hero can walk in four directions."""
    return source.theatre is not None and _turns(game, source.theatre)


def _turns(game, file) -> bool:
    moves = M.figure(game.store, file).moves
    return all(name in moves and moves[name]["frames"] for name in ("front", "front_walk", "back", "back_walk"))


def _pose(game, figures, wanted) -> Tuple[Optional[Image.Image], int, str]:
    """(picture without its clear border, left edge in the cell, what it is) of the first wanted pose that one of the figures has."""
    for name, index in wanted:
        for file in figures:
            frames = M.figure(game.store, file).moves.get(name, {}).get("frames") or ()
            if index < len(frames) and frames[index][1]:
                image = layers_picture(game.store, frames[index][1]).image()
                box = image.getchannel("A").getbbox()
                if box:
                    left = box[0] + (CELL[0] - image.width) // 2        # the figure's own middle stays in the middle of the cell ...
                    spare = CELL[0] - (box[2] - box[0])
                    left = max(0, min(left, spare)) if spare >= 0 else spare // 2       # ... unless it would lose dots there
                    return image.crop(box), left, f"{name} {index}"
    return None, 0, ""


def _any(game, figures) -> tuple:
    """Whatever pose a figure has, for the few of the theatre that never stand still."""
    return tuple((name, 0) for file in figures for name, move in M.figure(game.store, file).moves.items() if move["frames"])


def sheet(game: FfrkGame, number: int, kind: str) -> Tuple[Image.Image, List[str]]:
    """The poses of a hero laid out like a sheet of the phone, one dot for one, and what there is to say about it."""
    source = sources(game).get(int(number))
    if source is None:
        raise LookupError(f"Record Keeper has no hero {number}")
    if kind == "field" and not turns(game, source):
        raise LookupError(f"hero {number} has no figure that turns round, so there is no walk in four directions")
    return layout(game, [f for f in ((source.theatre, source.figure) if kind == "field" else (source.figure,)) if f], kind)


def layout(game: FfrkGame, figures: List[str], kind: str) -> Tuple[Image.Image, List[str]]:
    """The same for files of figures: the first one that has a pose gives it."""
    cells, columns, rows, _spec = SHEETS[kind]
    out, notes, cut, lost = Image.new("RGBA", (columns * CELL[0], rows * CELL[1])), [], [], 0
    last = _any(game, figures)
    for (column, row), wanted in cells.items():
        image, across, used = _pose(game, figures, (*wanted, ("idle", 0), *last))
        if image is None:
            notes.append(f"no pose for cell {column},{row}")
            continue
        if used != f"{wanted[0][0]} {wanted[0][1]}":
            notes.append(f"{wanted[0][0]} is not there: {used} stands in")
        down = CELL[1] - image.height
        if image.width > CELL[0] or down < 0:
            cut.append(used)
            lost = max(lost, image.width - CELL[0], -down)
        place = Image.new("RGBA", CELL)
        place.paste(image, (across, down))
        out.paste(place, (column * CELL[0], row * CELL[1]))
    if cut:
        notes.append(f"larger than the 24 x 24 dots there is room for, up to {lost} {'dot' if lost == 1 else 'dots'} cut at the edge: " + ", ".join(dict.fromkeys(cut)))
    return out, notes


def adapt(spec: dict, kind: str) -> dict:
    """A mapping spec of the phone's sheets for cells of 24 x 24 dots."""
    spec = copy.deepcopy(spec)
    _cells, columns, rows, _name = SHEETS[kind]
    spec.setdefault("mobile_source", {}).update(cell_w=CELL[0], cell_h=CELL[1], cols=columns, rows=rows)
    for entry in [*spec.get("frame_map", {}).values(), *(spec.get("extra_frames") or ())]:
        if entry.get("mobile_cells_w", 1) > 1:              # the phone's lying figure is two cells wide, ours fits into one
            entry.update(mobile_cells_w=1, x_offset=0)
        entry.pop("mobile_rect", None)
        entry.pop("alternatives", None)
        if kind == "battle" and entry.get("transform"):     # its fallen member in the menus is a standing pose, turned
            entry.update(mobile_col=7, mobile_row=0, x_offset=0)
            entry.pop("transform")
    return spec


def item_source(game: FfrkGame, number: int, kind: str) -> dict:
    """The source of a port item."""
    return {"slot": SLOT, "pack": PACK, "entry": int(number), "palette": 0, "sheet": kind, "path": str(game.title.path)}


_games: Dict[str, FfrkGame] = {}


def remember(game: Optional[FfrkGame]) -> None:
    """The loaded game serves port items without reading the files again."""
    if game is not None:
        _games[str(game.title.path)] = game


def game_for(source: dict) -> FfrkGame:
    """The game a port item was made from: a loaded one, else the files at the place it names."""
    path = source.get("path") or ""
    if path in _games:
        return _games[path]
    if len(_games) == 1:
        return next(iter(_games.values()))
    title = open_files(path) if path else None
    if title is None or title.key != "ffrk-android":
        raise LookupError("Load the data folder of Record Keeper in Project > Sources: this item takes its poses from it")
    _games[path] = FfrkGame(title)
    return _games[path]


def convert(source: dict, options: dict) -> Tuple[Image.Image, str, str, List[str]]:
    """For ``ports.convert``: (sheet, name of its mapping spec, kind, notes)."""
    kind = source.get("sheet", "battle")
    game = game_for(source)
    image, notes = layout(game, source["files"], kind) if source.get("files") else sheet(game, int(source["entry"]), kind)
    name = options.get("spec", "auto")
    return image, SHEETS[kind][3] if name in (None, "auto") else name, kind, notes


# ------------------------------------------------------------- what can be replaced
class Target(NamedTuple):
    stem: str
    model: int
    variant: int
    label: str


def _english(base) -> Tuple[Dict[int, str], Dict[int, str]]:
    """English names of the members by their colour, and of the jobs where the game's text is there."""
    from ...constants import CHARA_TABLE
    raw, jobs = base.file("system_message.dat") or base.file("system_message.msd"), {}
    if raw:
        from ...text.system_message import parse_system_message_msd
        jobs = {i: row.get("en", "") for i, row in enumerate(parse_system_message_msd(raw).get("Job") or []) if row.get("en") not in (None, "", "???")}
    return {r[4]: r[2] for r in CHARA_TABLE[:8]}, jobs


def targets(base, kind: str) -> List[Target]:
    """The sheets of the Android game a hero can stand on: those of the jobs for each member, or the members' own."""
    from ...characters.parser import parse_chara_set_android
    boot, members = base.file("boot_data.dat"), base.file("chara_set.dat")
    if boot is None or members is None:
        return []
    stems, records = base.stems() or None, [r for r in parse_chara_set_android(members) if r]
    english, jobs = _english(base)
    out: Dict[str, Target] = {}
    if kind == "field":
        for r in records:
            model = r.get("f186")
            if model and r.get("job") == 1:
                stem = f"fldchr{model}_0"
                if stems is None or stem in stems:
                    out.setdefault(stem, Target(stem, int(model), 0, f"{english.get(r.get('f190')) or r.get('name', '')}: own sheet"))
        return list(out.values())
    from ...jobs.parser import parse_jobs_android
    from ...sprites.battle_spec import palette_members
    who = palette_members(members)
    for job in parse_jobs_android(boot):
        body, title = job.get("body", b""), jobs.get(job.get("id")) or job.get("name", "")
        if len(body) < 5 or not body[1]:
            continue
        for palette, (name, women) in sorted(who.items()):
            model = body[1 + 2 * min(women, 1)]
            stem = f"fldchr{model}_{palette}"
            if model and (stems is None or stem in stems):
                out.setdefault(stem, Target(stem, model, palette, f"{title}, {english.get(palette) or name}"))
    return list(out.values())
