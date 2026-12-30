"""What stands on the maps of Final Fantasy Dimensions, for its game module (``tools/ffd_module.py``): ways, people and what they say, chests.

A map's events are read as a new game of their chapter finds them. The rules are the game's own, from FFOracle's reference models:

  who is there      ``CheckEventAppear`` (``ffd.field.scheduler``): the conditions in an event's head, with every flag and variable 0
  what happens      an event's commands, run one after the other (:class:`Script`): ``ScriptIf``, jumps, calls of other events of the map and of the
                    common events (map 10000), variables and flags as ``ffd.field.vm_vars`` has them. The party stands where it would have to: on the
                    event's squares, or beside whoever is spoken to; a script that asks for more is answered from every side in turn
  a way             the common event 0x104: bank 2 holds map, layer, x, y and direction (0 to 4)
  a chest           the common event 0x103: item 8, count 9, gil 10; 12 is the flag of bank 3 that says it is open; 14 = 1: the battle of 0 jumps out
  what is said      ``SetMessage`` and the question of ``YesNoDialog``, up to the first command that begins a scene

A way whose script plays a scene first (somebody speaks, a battle) leads where it leads once the scene has been: the script is run again with one
condition after the other turned round until it reaches the call without a scene. What a chapter's story changes is not here.

Pictures of people and things and the sheet of chests are laid by FFSentinel's ``ff5_android_people``: V for Android is the sibling of this engine
and shows its things by the same records. Read-only on the inputs.
"""
from __future__ import annotations

import re
import struct
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / "ffd" / "titles" / "ffsentinel" / "tools"))

import ff5_android_people as V                                  # noqa: E402
import module_people                                            # noqa: E402
import module_pictures                                          # noqa: E402

COMMON = 10000                                                  # the map of the common events
MOVE_MAP, SPAWN, BATTLE, REST = 0x104, 0x103, 0x101, 0x108      # the common events a script calls for a way, a chest, a battle, a night at an inn
NIGHT = 360                                                     # what the last one asks (of the game's own words)
PLAYER = 0x7D                                                   # the party among the events
STEPS = ((0, -1), (0, 1), (-1, 0), (1, 0))                      # up, down, left, right
ASKED, STEPPED, STANDS, ASKED_THERE = 1, 6, 7, 8                # how an event begins (its head, byte 8)
BLOCK = 512                                                     # flags of bank 3 of a block of chapters
ONLY_PARTY = 0x200                                              # flag of a square: closed to everybody but the party
COUNTER, OVER_1, OVER_2 = 0x20, 0x80, 0x1000                    # flags of a square: one speaks across; who stands there lies over layer 1, over layer 2
LIFTS = ((0x4, 0), (0x8, 1), (0x800, 2))                        # flags of a square: who stands there is on this layer (GetLayerOfPosition, in this order)
FOOT = 32                                                       # the point a picture is laid from: the middle of the square's lower edge


def _word(b, at):
    return struct.unpack_from(">h", b, at)[0]


def as_v(h: bytes) -> bytes:
    """An event's head of 63 bytes in the places of V's 70 (docs/games/ff5-android-events.md of FFSentinel): the same fields, V has seven more."""
    r = bytearray(70)
    r[0:6], r[8:0x0B] = h[0:6], h[6:9]
    r[0x0B:0x2A] = h[9:0x28]
    r[0x2A:0x30] = h[0x28:0x2E]
    r[0x30:0x32] = h[0x2E:0x30]
    r[0x38:0x42] = h[0x33:0x3D]
    return bytes(r)


class Scene(Exception):
    """A command that belongs to a scene."""


class Script:
    """Runs an event's commands in a new game of its chapter. ``trace``: what it did, as (what, ...)."""

    def __init__(self, land, event, stand=(0, 0, 0, 0), turned=(), limit=700):
        from ffd.field import vm_vars as VM
        self.vm, self.land, self.stand = VM, land, stand
        self.m, self.trace, self.asked, self.sides = VM.FieldMem(), [], [], False
        self.m.w32(0xE464, land.key[0])
        self.m.gc[VM.GC_BANK] = land.key[0]
        self.turned, self.own = set(turned), set()
        stack = [[event, 0]]
        for _ in range(limit):
            if not stack:
                break
            commands, at = stack[-1][0]["scripts"], stack[-1][1]
            if not 0 <= at < len(commands):
                stack.pop()
                continue
            s = commands[at]
            stack[-1][1], code = at + 1, s[0]
            if code == 0x57:
                stack.pop()
            elif code == 0x3F:
                stack[-1][1] = _word(s, 1)
            elif code == 0x3D:
                to = self.condition(s)
                if to is not None:
                    stack[-1][1] = to
            elif code == 0x03:
                self.set(s)
            elif code == 0x04:
                bank, flag, how = (self.through(s[1] >> j & 1, _word(s, 2 + 2 * j)) for j in range(3))
                self.own.add((bank, flag))
                VM.set_reference_flag(self.m, bank, flag, how)
            elif code == 0x6B:
                for k in range(s[2]):
                    n, v = struct.unpack_from(">hi", s, 3 + 6 * k)
                    VM.set_variable(self.m, struct.unpack_from("b", s, 1)[0], n, v)
            elif code == 0x66:
                number, line = self.through(s[2] & 1, _word(s, 3)), self.through(s[2] >> 1 & 1, _word(s, 5))
                if number in (MOVE_MAP, SPAWN, BATTLE, REST):
                    self.trace.append((number, tuple(self.bank2(k) for k in range(16))))
                    if number == MOVE_MAP:
                        break
                    continue
                called = land.here.get(number) or land.common.get(number)
                if called is None or len(stack) >= 10:
                    self.trace.append(("unknown call", number))
                else:
                    stack.append([called, line])
            elif code == 0x00:
                self.trace.append(("says", _word(s, 1), not s[6] & 16))
            elif code == 0x3B:                                   # yes goes on
                self.trace.append(("asks", _word(s, 1), not s[3] & 1))
            else:
                self.trace.append((code, s))
        else:
            self.trace.append(("too long",))

    def bank2(self, k):
        return self.vm._s32(self.vm.get_variable(self.m, 2, k))

    def through(self, indirect, v):
        return self.bank2(v) if indirect else v

    def of(self, target, p2, k, i):
        """``GetReference`` in a new game: flags, variables and numbers, where the party stands, who the event is. What is not known here is 0."""
        x, y, layer, facing = self.stand
        if target == 5:
            if k == 0:
                return p2
            if k == 1 and 0 <= i < 6:
                self.sides = self.sides or i < 5
                return (x | y << 8 | layer << 20, x, y, layer, facing, self.land.key[1])[i]
            if k == 2:
                line = self.land.party
                return line[i] if 0 <= i < 5 and i < len(line) else line[0] if i == 5 else len(line) if i == 6 else -1
            return 0
        if target == 6:
            event = self.land.here.get(p2)
            if k == 0:
                return p2 if i == 0 else int(p2 == PLAYER or bool(event and self.land.appears(event))) if i == 4 else 0
            if k == 1:
                if p2 != PLAYER:
                    if event is None:
                        return 0
                    h = event["header"]
                    x, y, layer, facing = (h[2] + h[0x39], h[3] + h[0x3A], h[0x2E], h[0x36] & 3) if not h[7] else (h[2], h[3], h[0x2E], 0)
                else:
                    self.sides = True
                pack = lambda a, b: a | b << 8 | layer << 20       # noqa: E731
                if i <= 4:
                    return (pack(x, y), x, y, layer, facing)[i]
                if 9 <= i <= 0xC:
                    return pack(x + STEPS[i - 9][0], y + STEPS[i - 9][1])
                if 0xD <= i <= 0x10:
                    return x + STEPS[i - 0xD][0]
                if 0x11 <= i <= 0x14:
                    return y + STEPS[i - 0x11][1]
                return int(layer == 0) if i == 0x15 else facing ^ 1 if i == 0x16 else 0
            return event["header"][7] if k == 2 and event else 0
        if target == 7:
            return p2 if (k, i) == (0, 0) else 0
        if target == 4:
            return self.land.jobs.get(p2, 0) if (k, i) == (1, 1) else 0
        if target in (1, 2, 3, 9, 10, 0xF, 0x10):
            return self.vm.get_reference(self.m, target, p2, k, i, rand=lambda n: 0)
        return 0

    def six(self, mask, target, s, at):
        return target, *(self.through(mask >> j & 1, v) for j, v in enumerate((_word(s, at), _word(s, at + 2), struct.unpack_from(">i", s, at + 4)[0])))

    def condition(self, s):
        """``ScriptIf``: the line to go on with, or None. A condition in ``turned`` (counted in the order they are met) is taken the other way."""
        left, right = self.of(*self.six(s[1], s[3], s, 4)), self.of(*self.six(s[1] >> 3, s[0xD], s, 0xE))
        holds = self.vm.check_condition(self.m, left, self.through(s[1] >> 6 & 1, _word(s, 0x16)), right)
        # what may be another day: a flag or a variable that this script has not set itself, and what somebody of the party can do
        story = [(t, k, i) for t, _p2, k, i in (self.six(s[1], s[3], s, 4), self.six(s[1] >> 3, s[0xD], s, 0xE)) if t == 4 or (t == 1 or t == 3 and k != 2) and (k, i) not in self.own]
        if len(self.asked) in self.turned:
            holds = not holds
        self.asked.append(bool(story))
        return None if holds else _word(s, 0x18)

    def set(self, s):
        """``SetReferenceVariable``: b1 target, b2 which of the six come from bank 2, then bank, index, how, p2, k, i."""
        v = [_word(s, 3 + 2 * j) for j in range(5)] + [0]
        v[3:6] = _word(s, 9), _word(s, 11), struct.unpack_from(">i", s, 13)[0] if len(s) >= 17 else _word(s, 13) if len(s) >= 15 else 0
        bank, index, how, p2, k, i = (self.through(s[2] >> j & 1, x) for j, x in enumerate(v))
        self.own.add((bank, index))
        self.vm.set_variable(self.m, bank, index, self.vm.calculate(self.m, self.vm.get_variable(self.m, bank, index), how, self.of(s[1], p2, k, i)))


class Land:
    """A map with its events, and the layers one can stand on: ``levels`` are their numbers, the one the map begins on first."""

    def __init__(self, story, key, chunk):
        from ffd.events.android import parse_android_event_pack
        self.key, self.story, self.party, self.jobs = key, story, story.party, story.jobs
        self.info, self.world = story.game.world(chunk)
        words = self.info["words"]
        self.walked, self.over = words[0xDC48], words[0xDC2C]
        self.events = parse_android_event_pack(chunk)["events"]
        self.here = {e["event_id"]: e for e in self.events}
        self.common = story.common(key[0])
        self.levels, self.walls, self._of = [self.walked], {}, {}

    def drawn(self, layer):
        return 0 <= layer < len(self.world.layers) and self.world.layers[layer].tiles

    def of(self, layer):
        """(the flags, the walls' signs) of every square of a layer. The flags: the plane's where the layer has one and it says something, else the
        chip's. The sign, by the game's rule of passing (``CheckMovePass``): flag 2 comes before flag 1; else the chip's four sides that are open."""
        if layer not in self._of:
            w = self.world
            known, plane, flags, signs = {}, w.layers[layer].flags_plane if w.layers[layer].plane else bytes(w.w * w.h), [], []
            for tile, number in zip(w.layers[layer].tile, plane):
                if (tile, number) not in known:
                    record = w.rec(tile)
                    f, sides = (w.effects[number] if number < len(w.effects) else 0) or record[2], record[1] & 15
                    known[tile, number] = f, "+" if f & 2 else "#" if f & 1 else "." if sides == 15 else "%x" % sides
                f, sign = known[tile, number]
                flags.append(f)
                signs.append(sign)
            self._of[layer] = flags, signs
        return self._of[layer]

    def flags(self, layer, x, y):
        return self.of(layer)[0][y * self.world.w + x]

    def reach(self, arrivals):
        """Which layers one comes to stand on: the one the map begins on, those a way arrives on, those a square of these lifts to."""
        found, todo = [], [self.walked, *sorted(arrivals)]
        while todo:
            layer = todo.pop(0)
            if layer in found or not self.drawn(layer):
                continue
            found.append(layer)
            flags = set(self.of(layer)[0])
            todo += [n for bit, n in LIFTS if n not in found and any(f & bit and (f & 2 or not f & 1) for f in flags)]
        self.levels = [self.walked, *sorted(n for n in found if n != self.walked)]
        wide = self.world.w
        self.walls = {n: ["".join(self.of(n)[1][y * wide:(y + 1) * wide]) for y in range(self.world.h)] for n in self.levels if self.drawn(n)}

    def lift(self, layer, x, y):
        """The layer whoever comes to stand on this square is on then, or None where it is the same (or none can stand there)."""
        f = self.flags(layer, x, y)
        if f & 1 and not f & 2:
            return None
        to = next((n for bit, n in LIFTS if f & bit), layer)
        return to if to != layer and self.drawn(to) else None

    def level(self, layer):
        return self.levels.index(layer) if layer in self.levels else None

    def inside(self, x, y):
        return 0 <= x < self.world.w and 0 <= y < self.world.h

    def open(self, layer, x, y):
        return layer in self.walls and self.inside(x, y) and self.walls[layer][y][x] != "#"

    def appears(self, event):
        from ffd.field import scheduler, vm_vars
        return scheduler.Scheduler(vm_vars.FieldMem(), [], 0, None).check_appear(event["header"])

    # ---- what an event does
    def runs(self, event, places, turned=()):
        """The event's script run from the first of ``places`` (x, y, layer, facing); a second run follows only where it asks where the party stands."""
        for n, place in enumerate(places):
            run = Script(self, event, place, turned)
            yield run
            if n == 0 and not run.sides:
                return

    def beside(self, event):
        """Where the party may stand who speaks to an event: beside it and looking at it, from below first; else on it."""
        h = event["header"]
        x, y = (h[2] + h[0x39], h[3] + h[0x3A]) if not h[7] else (h[2], h[3])
        near = [(x - STEPS[d][0], y - STEPS[d][1], h[0x2E], d) for d in (0, 1, 3, 2)]
        return [p for p in near if self.open(h[0x2E], *p[:2])] + [p for p in near if not self.open(h[0x2E], *p[:2])] + [(x, y, h[0x2E], d) for d in range(4)]

    def otherwise(self, event, places, right):
        """The first run ``right`` holds for when up to three of the conditions another day decides are turned round, the fewest first; or None."""
        run = next(iter(self.runs(event, places)))
        tries, seen = [(n,) for n, story in enumerate(run.asked) if story], 0
        while tries and seen < 80:
            turned, seen = tries.pop(0), seen + 1
            run = next(iter(self.runs(event, places, turned)))
            if run.trace and right(run.trace):
                return run
            if len(turned) < 3:
                tries += [(*turned, n) for n, story in enumerate(run.asked) if story and n > turned[-1]]
        return None

    def way(self, event, places):
        """(where the event leads, whether a scene comes first) or None: (map, layer, x, y, direction, sound, no fade)."""
        first = None
        for run in self.runs(event, places):
            if run.trace and run.trace[-1][0] == MOVE_MAP:
                first = first or run
                if not scene(run.trace):
                    return run.trace[-1][1][:9], False
        run = self.otherwise(event, places, lambda t: t[-1][0] == MOVE_MAP and not scene(t))
        if run:                                                   # what is behind the scene, or the other side of a door that is shut
            return run.trace[-1][1][:9], True
        return (first.trace[-1][1][:9], None) if first else None


def scene(trace) -> bool:
    """Whether something happens in it that is more than walking through a door: somebody speaks or asks, a battle, a gift."""
    return any(x[0] in ("says", "asks", BATTLE, SPAWN, REST, 0x50, 0x08, 0x18, 0x17, 0x01, 0x77) for x in trace)


class Story:
    """What the maps' events share: the common events, the words, who is in the party."""

    def __init__(self, game, party=(0,)):
        from ffd.characters.parser import parse_chara_set_android
        from ffd.constants import CHARA_TABLE
        self.game, self.party, self._common = game, list(party), {}
        self.jobs = {r["id"]: r["job"] for r in parse_chara_set_android(game.need("chara_set.dat"))}
        self.people = {number: re.sub(r" \(\d\)$", "", name) for number, _ja, name, *_ in CHARA_TABLE}
        self.blocks = [r["block"] for r in game.records("scenarios")["rows"]]
        self.said_not = Counter()

    def common(self, group):
        from ffd.events.android import parse_android_event_pack
        if group not in self._common:
            chunk = self.game.names.map_records.get((group, COMMON))
            self._common[group] = {e["event_id"]: e for e in parse_android_event_pack(chunk)["events"]} if chunk else {}
        return self._common[group]

    def line(self, group, number, system, filled=None):
        """[(speaker, text)] of a message in English, or nothing where the game has no English for it or its words depend on what happened before."""
        if system:
            rows = self.game.tables.sysmsg().get("SystemText") or []
            speaker, text = "", (rows[number].get("en") or "") if 0 <= number < len(rows) else ""
        else:
            rows = self.game.names.messages(group)
            text, speaker = rows[number][2:4] if 0 <= number < len(rows) else ("", "")
        speaker, text = (re.sub(r"<cha(\d+)>", lambda m: self.people.get(int(m[1]), m[0]), t) for t in (speaker, text))
        for tag, value in (filled or {}).items():
            text = text.replace(tag, value)
        text = " ".join(text.split())
        if text.strip(": ") == "" or "<" in text or "<" in speaker:
            self.said_not["with words that are filled in later" if "<" in text + speaker else "without English words"] += 1
            return []
        return [(" ".join(speaker.split()), text)]


class Pictures(V.Pictures):
    """The animations of field_anm.dat over the sheets fldchr*; laid from the middle of a square's lower edge."""

    def __init__(self, game):
        import ff5_anm
        self.game, self.sheets, self.known = game, {}, {}
        self.records = [e[0][0] if e else {} for e in ff5_anm.load(game.need("field_anm.dat"), "field_anm.dat")["entries"]]

    def sheet(self, n, v):
        if (n, v) not in self.sheets:
            picture = self.game.picture(f"fldchr{n}_{v}")
            self.sheets[n, v] = (picture.convert("RGBA").tobytes(), *picture.size) if picture is not None else None
        return self.sheets[n, v]

    def drawn(self, sheet, parts, dx, dy):
        return super().drawn(sheet, parts, dx, dy + FOOT - 16)


class _Shown:
    """What the shared code asks of a game: the sheet of somebody who walks."""

    def __init__(self, pictures):
        self.pictures = pictures

    def person(self, name):
        """The game's own sheet as it is where it is laid like a character's; one that is lower, with nothing below."""
        n, v = map(int, re.fullmatch(r"fldchr(\d+)_(\d+)\.dat", name).groups())
        rgba, w, h = self.pictures.sheet(n, v)
        if w != module_pictures.WIDE or h > module_pictures.HIGH:
            return None
        rgba += bytes(4 * w * (module_pictures.HIGH - h))
        cells = {k: self.cell(rgba, *module_pictures.CELLS[k]) for k in ("down", "up", "left")}
        if module_pictures.empty(cells["down"]):
            return None
        if any(module_pictures.empty(c) for c in cells.values()):   # one who only ever looks at us: the other ways show the same
            out, line, pitch = bytearray(rgba), 4 * w, module_pictures.PITCH
            for row, way in ((1, "up"), (2, "left")):
                if module_pictures.empty(cells[way]):
                    for y in range(pitch):
                        out[(row * pitch + y) * line:(row * pitch + y) * line + 4 * 3 * pitch] = rgba[y * line:y * line + 4 * 3 * pitch]
            rgba = bytes(out)
        return rgba

    @staticmethod
    def cell(rgba, row, column):
        m = module_pictures
        return m.cut((m.WIDE, m.HIGH, rgba), m.FIRST + m.PITCH * column, m.FIRST + m.PITCH * row, m.CELL, m.CELL)


class Dwellers(V.Dwellers):
    """Fills the tables people, talk, chests and figures from the events of the maps."""

    def __init__(self, game, story, figures, known):
        """``figures``: the rows of the table so far; ``known``: {(sheet, variant): row} of the sheets that are there already."""
        self.game, self.story, self.figures = game, story, figures
        self.pictures = Pictures(game)
        self.a = _Shown(self.pictures)
        self.rows, self.make, self.whole, self.parted, self.chests = {}, {}, {}, set(), []
        self.talk = module_people.Talk()
        for (sheet, variant), row in known.items():
            name = figures[row]["name"]
            self.rows[name] = row
            self.whole["unnamed-%d-%d" % (sheet, variant)] = (name, lambda file="fldchr%d_%d.dat" % (sheet, variant): self.a.person(file))
        self.constant = game.need("field_constant.dat")[1:]     # V's reads and pauses stand one place lower
        boot = game.need("boot_data.dat")
        at = struct.unpack_from("<I", boot, 4 * 14)[0]
        self.ways = [boot[at + 2 + 9 * k:at + 11 + 9 * k] for k in range(struct.unpack_from(">H", boot, at)[0])]
        self.counted = Counter()

    def large(self, sheet, variant):
        """The double sheet of somebody who walks and does not fit a character's sheet."""
        poses = {}
        for name, ident, key in (("up", 1, 0), ("down", 2, 0), ("left", 3, 0), ("up step", 5, 0), ("up other step", 5, 2), ("down step", 6, 0), ("down other step", 6, 2),
                                 ("left step", 7, 0), ("left other step", 7, 2)):
            q = V.cell(self.pictures.drawn((sheet, variant), self.pictures.shown(V.PEOPLE_RECORD, ident)[key][1], 0, 0), -32, -64, 96)
            if not module_pictures.empty(q):
                poses[name] = q
        one = poses.get("down") or next(iter(poses.values()), None)
        return module_pictures.sheet({**{way: one for way in ("up", "down", "left")}, **poses}, battle=False, times=2) if one else None

    def closed(self, r, gone=False):
        """The number from 1 of the picture of a closed chest (``gone``: an open one), when it is one picture of 32 x 32 dots that lies on its square; else 0."""
        keys = self.pictures.shown(r[0x2A], self.animation(r, gone))
        parts = keys[0][1] if len(keys) == 1 else ()
        if len(parts) != 1 or parts[0][0][2:] != (32, 32) or parts[0][1:4] != (-16, -32, 0) or not self.pictures.sheet(V.word(r, 0x2D), r[0x2F]):
            return 0
        key = V.word(r, 0x2D), r[0x2F], parts[0][0]
        if key not in self.chests:
            self.chests.append(key)
        return self.chests.index(key) + 1

    # ---- what they say
    def said(self, land, event):
        """(the pages an event says in a new game, what else it does): up to the first command that begins a scene. Asked from every side where its script asks for that."""
        best = [], Counter()
        for run in land.runs(event, land.beside(event)):
            out, does = [], Counter()
            for x in run.trace:
                if x[0] == "says":
                    out += self.story.line(land.key[0], *x[1:])
                elif x[0] == "asks":
                    out += self.story.line(land.key[0], *x[1:])
                    does["asks"] += 1
                    break
                elif x[0] == REST:                                # the common event asks before it takes the money
                    does["inn"] = x[1][0]
                    out += self.story.line(land.key[0], NIGHT, True, {"<tmp0>": "%d gil" % x[1][0]})
                    break
                elif x[0] in SCENES or x[0] == 0x68 and x[1][1] != PLAYER and any(c in WALKS for c in x[1][5:5 + x[1][4]]):
                    does["scene"] += 1
                    break
            told = [x[0] for x in run.trace]
            does["heals"] = int(0x13 in told and not {"asks", REST, BATTLE} & set(told[:told.index(0x13)]))
            if out or does and not best[1]:
                best = out, does
            if out:
                break
        return best

    def holds(self, land, event):
        """What a chest holds, or None for another event. ``locked``: it opens only for whoever can open it (a Thief in the party), or on another day."""
        if not any(c[0] == 0x66 and not c[2] & 1 and _word(c, 3) == SPAWN for c in event["scripts"]):
            return None
        given = lambda trace: next((x[1] for x in trace if x[0] == SPAWN), None)      # noqa: E731
        places, locked = land.beside(event), 0
        v = next((given(run.trace) for run in land.runs(event, places) if given(run.trace)), None)
        if v is None:
            run, locked = land.otherwise(event, places, lambda t: given(t) is not None), 1
            if run is None:
                return None
            v = given(run.trace)
        return {"holds": v[8], "count": v[9], "gil": v[10], "battle": v[0] if v[14] == 1 else -1, "flag": v[12], "locked": locked}

    # ---- the rows
    def rows_on(self, m, land):
        """(people, chests) of a map, ``m`` being its row in the table maps."""
        people, chests = [], []
        for e in land.events:
            head = e["header"]
            r, layer = as_v(head), head[0x2E]
            level = land.level(layer)
            sheet = 0 if head[7] else V.word(r, 0x2D)
            there = land.appears(e)
            x, y = (head[2], head[3]) if head[7] else (head[2] + head[0x39], head[3] + head[0x3A])
            gone = bool(sheet and not there and head[0x37] & 4)
            counter = lambda i, j: land.inside(i, j) and land.drawn(layer) and bool(land.flags(layer, i, j) & COUNTER)      # noqa: E731
            beside = lambda i, j: int(any(counter(i + s, j + t) and land.open(layer, i + 2 * s, j + 2 * t) for s, t in STEPS))   # noqa: E731
            chest = self.holds(land, e) if head[8] in (ASKED, ASKED_THERE) and e["scripts"] else None
            if chest:
                closed = self.closed(r) if sheet else 0
                opened = self.closed(r, True) if closed and head[0x37] & 4 else 0
                fits = chest["gil"] or 0 < chest["holds"] < 65536
                if not fits:
                    self.counted["chests that hold nothing"] += 1
                chests.append({"map": m, "x": x, "y": y, "mark": self.story.blocks[land.key[0]] * BLOCK + chest["flag"], "number": -1 if chest["gil"] or not fits else chest["holds"],
                               "count": max(1, chest["count"]), "gil": chest["gil"], "solid": head[6] & 1, "closed": closed, "opened": opened, "level": level or 0,
                               "there": int(there and level is not None and bool(fits) and not chest["locked"]), "event": e["event_id"], "battle": chest["battle"], "locked": chest["locked"]})
                if not sheet or closed and not (there and chest["locked"]):
                    continue                                      # a locked one stands there like anything else and says so
            says, does = self.said(land, e) if head[8] in (ASKED, ASKED_THERE) and not (chest and not chest["locked"]) and not gone else ([], Counter())
            more = {"level": level or 0, "heals": 7 if does["heals"] and not does["asks"] else 0, "inn": does["inn"]}
            there = int(there)
            if level is None and (sheet or says):                 # seen, but nobody can walk against them or speak to them
                self.counted["people on a layer nobody comes to"] += 1
                says, more["heals"], more["level"] = [], 0, -1
            if not sheet:                                         # a place that answers, or is closed as long as the event is there
                wide, high = max(1, head[4]), max(1, head[5])
                stops = lambda i, j: int(bool(head[7] and head[6] & 1 and land.open(layer, i, j)))      # noqa: E731
                if wide * high > 64:
                    self.counted["places too large to answer square by square"] += 1
                    continue
                for i in range(x, x + wide):
                    for j in range(y, y + high):
                        if land.inside(i, j) and (says or more["heals"] or stops(i, j)):
                            people.append(self.row(m, i, j, None, there, says, {"id": e["event_id"]}, r, turns=0, solid=stops(i, j), over=beside(i, j), **more))
                continue
            if self.parked(land, e, x, y):
                self.counted["people who wait for a scene"] += 1
                there = 0
            figures, facing, treads, turns = self.seen(r, gone)
            there |= int(gone)
            moves, area, keeps = int(2 <= head[0x35] <= 3 and level is not None and land.open(layer, x, y) and not gone), {}, []
            if moves and head[0x35] == 2:
                area = {"area_x": head[2], "area_y": head[3], "area_wide": max(1, head[4]), "area_high": max(1, head[5])}
            if moves:
                keeps = self.kept(land, layer, x, y, area)
            solid, c = head[6] & 1 if level is not None else 0, self.constant
            here = next((f for f in figures if f[1:] == (0, 0)), None)
            for figure, right, down in figures:                   # what is drawn from another square than the one it stands on stops nobody and does not answer there
                if (figure, right, down) != here:
                    people.append(self.row(m, x + right, y + down, figure, there, [], {"id": e["event_id"]}, r, turns=0, solid=0, treads=treads, level=more["level"]))
            if here or solid or says:
                people.append(self.row(m, x, y, here and here[0], there, says, {"id": e["event_id"]}, r, facing=facing, treads=treads, turns=int(turns and head[0x37] & 1), solid=solid,
                                       moves=moves, pause=max(1, c[0x41 + min(head[0x3B], 4)]), pace=max(1, c[0x36 + min(head[0x38], 7)]), keeps=keeps, over=beside(x, y), **more, **area))
        return people, chests

    def row(self, m, x, y, figure, there, says, e, r, **more):
        inn = more.pop("inn", 0)
        return {**super().row(m, x, y, figure, there, says, e, r, **more), "inn": inn}

    @staticmethod
    def kept(land, layer, x, y, area):
        """The squares somebody walks on, y * width + x, where some they could come to are closed to everybody but the party (flag 0x200); else nothing."""
        w, h, around = land.world.w, land.world.h, land.world.layers[layer]
        within = lambda i, j: not area or area["area_x"] <= i < area["area_x"] + area["area_wide"] and area["area_y"] <= j < area["area_y"] + area["area_high"]    # noqa: E731
        found, todo, closed = {(x, y)}, [(x, y)], False
        while todo:
            a, b = todo.pop()
            for s, t in STEPS:
                i, j = (a + s) % w if around.wrap_x else a + s, (b + t) % h if around.wrap_y else b + t
                if not land.open(layer, i, j) or (i, j) in found or not within(i, j):
                    continue
                if land.flags(layer, i, j) & ONLY_PARTY:
                    closed = True
                    continue
                found.add((i, j))
                todo.append((i, j))
        return sorted(j * w + i for i, j in found) if closed else []

    @staticmethod
    def parked(land, event, x, y):
        """Whether somebody without a script waits out of sight for a scene: outside the map, or in its upper left corner where it shows only what the corner shows."""
        if not land.inside(x, y):
            return True
        if event["scripts"] or x >= 16 or y >= 8:
            return False
        shows = lambda tile: tile if tile & 255 else 0              # noqa: E731  chip 0 of a sheet shows nothing
        return all(shows(layer.tile[y * land.world.w + x]) == shows(layer.tile[0]) for layer in land.world.layers if layer.tiles)


#: commands that begin a scene: who is spoken to does more than speak (0x68, an action, only when somebody walks)
SCENES = {BATTLE, MOVE_MAP, 0x50, 0x4F, 0x41, 0x55, 0x2A, 0x20, 0x21, 0x5A, 0x08, 0x07, 0x18, 0x17, 0x14, 0x16, 0x2F, 0x54, 0x6C, 0x09, 0x0B, 0x0D, 0x0E, 0x6D, 0x3C, 0x01, 0xAA, 0x51, 0x76}
WALKS = set(range(0x0B))


def ways_on(m, land, rows, counted):
    """The rows of the table exits that lead away from a map: ``rows`` finds the row of a map by its number in the chapter."""
    out = []
    for e in land.events:
        h = e["header"]
        if h[8] not in (ASKED, 2, STEPPED, STANDS, ASKED_THERE) or not e["scripts"]:
            continue
        x, y = (h[2] + h[0x39], h[3] + h[0x3A]) if not h[7] else (h[2], h[3])
        wide, high = (max(1, h[4]), max(1, h[5])) if h[7] else (1, 1)
        layer, asked = h[0x2E], int(h[8] in (ASKED, ASKED_THERE))
        places = land.beside(e) if h[8] in (ASKED, 2) else [(x, y, layer, d) for d in range(4)]
        found = land.way(e, places)
        if found is None:
            continue
        parts = [((x, y, wide, high), found)]
        if h[8] in (STEPPED, STANDS, ASKED_THERE) and 1 < wide * high <= 256 and next(iter(land.runs(e, places))).sides:   # it may ask on which of its squares one stands
            each = {(i, j): land.way(e, [(i, j, layer, d) for d in range(4)]) for j in range(y, y + high) for i in range(x, x + wide)}
            if len(set(each.values())) > 1:
                parts = [((i, j, 1, 1), to) for (i, j), to in each.items() if to is not None]
                counted["ways that lead elsewhere from each of their squares"] += 1
        level = land.level(layer)
        for (i, j, w, t), ((to, to_layer, to_x, to_y, facing, sound, _six, still, _eight), after) in parts:
            row = rows.get(to, -1)
            counted["ways"] += 1
            counted["ways to a map that is not there"] += row < 0
            counted["ways behind a scene" if after else "ways only a scene goes" if after is None else "ways at once"] += 1
            out.append({"map": m, "event": e["event_id"], "x": i, "y": j, "wide": w, "high": t, "layer": layer, "start": h[8], "to_number": land.key[0] * 100000 + max(to, 0), "to_map": row,
                        "to_layer": max(0, to_layer), "to_x": to_x, "to_y": to_y, "way": 0, "facing_to": facing if 0 <= facing < 4 else 4, "sound": sound, "dark": int(still != 1),
                        "scene": 1 if after else 2 if after is None else 0, "level": 0 if level is None else level, "to_level": 0,
                        "there": int(land.appears(e) and level is not None and after is not None and row >= 0), "asked": asked})
    return out
