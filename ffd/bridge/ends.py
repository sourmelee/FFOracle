"""How a chapter ends, and the ways between chapters.

On Android all chapters are one game: a script writes the next scenario to variable 5:3 and jumps to a map *of that scenario*
(``FieldClass::LoadData`` loads the story when 5:3 differs). A phone holds one chapter: it shows a card, jumps to a map of 2 x 2
cells that says that the chapter is cleared, sets flag 5:chapter, notes a place to go on (0x55) and saves (0x54). Android's files
still hold those maps for Memorist (1302), Dancer (806), Paladin (1502), Ninja (902), Dusk (1051) and the first part of the
Finale (2770, 2771), though nothing leads there any more; the three dumped chapters have the same script on both sides
(HIGH). Here every last script of a lost chapter leads there again. Dragoon and the second part of the Finale have no such map: they
get one after Ranger's, and the place to go on is estimated (LOW).

The other ways into another chapter (crystals of a cleared chapter, the doors of the open world of the Finale) have no
counterpart in a file of one chapter and are left out.
"""
from __future__ import annotations

import copy
from typing import Dict, List, Mapping, NamedTuple, Optional, Tuple

from .records import AndroidMap, Event, PhoneMap
from .scripts import Report

SCENARIO = b"\0\5\0\3"                                            # bank 5, variable 3
CARD_CHAPTER, CARD_MAP, SAVE_MAP = 3, 1401, 1402                  # Ranger: the card "To be continued..." on a dark ground, and the save
LIGHT_CHAPTER, LIGHT_CARD = 4, 1201                               # Bard: the card on a white ground, as the title of the chapters of light
CARD_PICTURES = (5, 17)                                           # img_etc.dat: the words on the white and on the dark ground
OPEN_WORLD, DUSK = 10, 10                                         # flag 5:10 (Dusk cleared) opens the world of the Finale


class Way(NamedTuple):
    map: int
    event: int
    first: int                                                   # command that begins the change
    scenario: int
    target: int
    jump: int                                                    # the command that goes there


def jump_values(c: bytes) -> Dict[int, int]:
    """0x6b with bank 2: the eight variables of a map change; 0 map, 1 layer, 2 x, 3 y, 4 direction."""
    return {int.from_bytes(c[3 + 6 * k:5 + 6 * k], "big"): int.from_bytes(c[5 + 6 * k:9 + 6 * k], "big", signed=True) for k in range(c[2])}


def _is_jump(c: bytes) -> bool:
    return len(c) > 2 and c[0] == 0x6B and c[1] == 2 and 0 in jump_values(c)


def to_map(c: bytes, number: int) -> bytes:
    for k in range(c[2]):
        if c[3 + 6 * k:5 + 6 * k] == b"\0\0":
            return c[:5 + 6 * k] + number.to_bytes(4, "big") + c[9 + 6 * k:]
    return c


def _closes(m: AndroidMap, e: Event, w: Way) -> bool:
    """The script that runs by itself on a map of 2 x 2 cells and goes to the first map of the next chapter."""
    return m.width == m.height == 2 and e.head[7] == 1 and w.target in (0, 1)


def ways(theirs: Mapping[int, AndroidMap], scenario: int) -> List[Way]:
    out = []
    for n, m in theirs.items():
        for e in m.events:
            first, other = None, None
            for i, c in enumerate(e.commands):
                if len(c) == 17 and c[0] == 3 and c[3:5] == SCENARIO[:2]:
                    first = i if first is None else first
                    if c[3:7] == SCENARIO:
                        other = int.from_bytes(c[13:17], "big", signed=True)
                elif _is_jump(c):
                    if other not in (None, scenario):
                        w = Way(n, e.number, first, other, jump_values(c)[0], i)
                        if not other > DUSK >= scenario or _closes(m, e, w):                          # the others are behind flag 5:10
                            out.append(w)
                    first, other = None, None
    return out


def _save_map(theirs: Mapping[int, AndroidMap]) -> Optional[int]:
    for n, m in theirs.items():
        for e in m.events:
            ops = [c[0] for c in e.commands if c]
            if m.width == m.height == 2 and 0x55 in ops and 0x54 in ops:
                return n
    return None


def _place(theirs: Mapping[int, AndroidMap], found: List[Way]) -> Tuple[int, int, int]:
    """Where a chapter without a save map goes on: the way to the world from the place whose crystal leads to other chapters."""
    first = [w.map for w in found if w.target != 0]
    for n in first + list(theirs):
        for e in theirs[n].events:
            for c in e.commands:
                if _is_jump(c) and jump_values(c)[0] == 1 and n not in (0, 1) and jump_values(c).get(2, 0) > 1:
                    v = jump_values(c)
                    return 1, v[2], v[3]
    return 1, 1, 1


def _cut(e: Event, first: int) -> bool:
    """Keeps the talk in front of a way that is left out, if there is any: up to the first end of the script."""
    stop = next((i for i, c in enumerate(e.commands[:first]) if c and c[0] == 0x57), None)
    if stop is None or not any(c and c[0] == 0 for c in e.commands[:stop]):
        return False
    out = []
    for c in e.commands[:stop + 1]:
        at = {0x3B: 4, 0x3D: 24, 0x3F: 1}.get(c[0]) if c else None
        if at and int.from_bytes(c[at:at + 2], "big") > stop:
            c = c[:at] + stop.to_bytes(2, "big") + c[at + 2:]
        out.append(c)
    e.commands = out
    return True


def leave_out(theirs: Mapping[int, AndroidMap], scenario: int, report: Report) -> Optional[Way]:
    """Takes the ways to other chapters out of the scripts; gives back the one that ends the chapter."""
    found, last = ways(theirs, scenario), None
    for w in found:
        m = theirs[w.map]
        e = next((e for e in m.events if e.number == w.event), None)
        if e is None:
            continue
        if _closes(m, e, w):
            last = w
            continue
        report.lost("a way into another chapter left out", (w.map, w.event, w.scenario, w.target))
        inside = [i for i, c in enumerate(e.commands) if _is_jump(c) and jump_values(c)[0] in theirs]
        if any(i not in {v.jump for v in found if (v.map, v.event) == (w.map, w.event)} for i in inside):
            e.commands[w.first] = b"\x57"                                                        # it also leads somewhere in this chapter: only this branch ends
        elif not _cut(e, w.first):
            m.events.remove(e)
            if any(e.number in c[1:] for f in m.events for c in f.commands if c and c[0] in (0x20, 0x21, 0x22, 0x23, 0x5A, 0x66, 0x68)):
                m.events.append(Event(e.head, []))                                               # another script names it: it stays, and does nothing
    return last


def close(ours: Dict[int, PhoneMap], theirs: Mapping[int, AndroidMap], donor: Mapping[int, PhoneMap], scenario: int,
          last: Optional[Way], found: List[Way], report: Report, light: Optional[PhoneMap] = None) -> Optional[int]:
    """The end of a chapter as on the phone. ``donor``: Ranger's maps; ``light``: Bard's map with the card, for a chapter whose title
    has a white ground. Gives the number of the map that saves."""
    if last is None or not (CARD_MAP in donor and SAVE_MAP in donor):
        return None
    card = (light or donor[CARD_MAP]).events[0].commands
    save = _save_map(theirs)
    event = next(e for e in ours[last.map].events if e.number == last.event)
    if save is None:
        save = next(n for n in (last.map + 1, *range(last.map - 1, 1, -1)) if n not in ours and n not in theirs and n < 9998)              # 9998, 10000: named by the common events
        m = copy.deepcopy(donor[SAVE_MAP])
        world, x, y = _place(theirs, found)
        for i, c in enumerate(m.events[0].commands):
            if c[0] == 4 and c[2:7] == bytes((0, 5, 0, CARD_CHAPTER, 0)):
                m.events[0].commands[i] = c[:5] + bytes([scenario]) + c[6:]
            elif c[0] == 0x3D and c[4:12] == bytes((0, 0, 0, 5, 0, 0, 0, CARD_CHAPTER)):
                m.events[0].commands[i] = c[:11] + bytes([scenario]) + c[12:]
            elif c[0] == 0x55:
                m.events[0].commands[i] = c[:2] + b"".join(v.to_bytes(2, "big") for v in (world, 0, x, y, 1))
        ours[save] = m
        report.lost("the place to go on after the end estimated", (save, world, x, y))
    before = next((n for n, m in theirs.items() if m.width == 2 and n != last.map for e in m.events for c in e.commands
                   if _is_jump(c) and jump_values(c)[0] == save and c[0] == 0x6B), None)
    if before is not None:                                                                       # the Finale keeps a card of its own
        event.commands = [to_map(card[-2], before), card[-1]]
    else:
        event.commands = [to_map(c, save) if _is_jump(c) else c for c in card]
    return save
