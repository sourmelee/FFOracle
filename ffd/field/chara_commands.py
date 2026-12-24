"""The 68 action commands of op 0x68: what each changes on a chara.

``FieldClass::SetCharaCommand`` looks a command up in one table (68 rows of command and
packed word) and hands the unpacked values to ``SetCharaAction``. The word:

    bits 0-3    action     0 none (the next command follows at once), 1 face, 2 walk, 3 pause, 4 jump,
                           5 pose, 6 stand, 7 rise, 8 sink, 9 (command 0x91)
    bits 4-11   direction  (``ffd/field/directions.py``)
    bits 12-15  pose       chara word +0x80; 5 = pose 0
    bits 16-19  frequency  +0x40: 0 up by one, 1 down by one, 2 highest, 3 lowest, 4 back to the default, 5 as it is
    bits 20-23  speed      +0x30: the same codes
    bits 24-27  opacity    +0x6c: 0 up by one, 1 down by one, 2 highest, 3 lowest, 4 as it is
    bits 28-31  flag       +0x48: 0xE leaves the flags, else bit 28 clears / sets flag number bits 29-31

* **Frequency** (0x20..0x24) is how soon a chara moves again: pause, pose and stand (0x0B,
  0x40..0x45) last ``field_constant[0x42 + frequency]`` frames, and at the highest value no
  wait is put between two moves (``SetNextCharaCommand``, ``MoveCharaAuto``).
* **Speed** (0x25..0x29): walk, jump, rise and sink last ``field_constant[0x37 + speed]`` frames.
* **Opacity** (0x2A..0x2D): ``DrawChara`` draws with alpha = +0x6c * 255 / ``field_constant[0x58]``.
* **Rise / sink** (0x0C, 0x0D): the height +0x14 grows / shrinks by 32 (one tile) over the time of a
  step; the chara is drawn that much further up. The opacity stays as it is.

The i-mode table (``class_10.field_322``) is the same, word for word, and its routines
(``method_244`` start, ``method_230`` one frame) do the same with a tile of 16.

Evidence: HIGH. ``tools/chara_command_oracle.py``: the original routines of both Android
libraries and of the i-mode jar; ``tests/fixtures/field_chara_command_vectors.json``. 0x45 is called
"long pause" in the script words, but it lasts exactly as long as 0x0B; only the animation differs.
The names used until 2026-12-24 ("fade", "opacity" for 0x20..0x24, "animation speed") were wrong:
``docs/reverse_engineering/contradictions.md`` #85.
"""
from __future__ import annotations

from ffd.field import directions as _directions

UP, DOWN, HIGHEST, LOWEST, DEFAULT, KEEP = range(6)
NONE, FACE, WALK, PAUSE, JUMP, POSE, STAND, RISE, SINK, ACTION_9 = range(10)
FLAGS = (0x100, 0x40, 0x2, 0x200, 0x400, 0x8, 0x10)
#: field_constant bytes (Android offsets): lowest, highest + 1 (speed, frequency) or highest (opacity)
SPEED_MIN, SPEED_END, SPEED_INDEX_END, STEP_FRAMES = 0x32, 0x33, 0x34, 0x37
FREQ_MIN, FREQ_END, WAIT_FRAMES = 0x3f, 0x40, 0x42
ALPHA_MIN, ALPHA_MAX = 0x57, 0x58
SPECIAL_STEP_FRAMES = 0x11e                   # speeds with bit 7: frames at [0x11e + (speed & 15)]
TILE = 32


def _word(action=NONE, direction=0x12, pose=5, frequency=KEEP, speed=KEEP, alpha=4, flag=0xe):
    return (action | direction << 4 | pose << 12 | frequency << 16 | speed << 20 | alpha << 24 | flag << 28)


def _table():
    t = {c: _word(WALK, c) for c in range(8)}
    t.update({0x08: _word(WALK, 0x10), 0x09: _word(WALK, 0x11), 0x0a: _word(WALK), 0x0b: _word(PAUSE),
              0x0c: _word(RISE), 0x0d: _word(SINK)})
    t.update({0x10 + d: _word(FACE, d) for d in range(4)})
    t.update({c: _word(FACE, 8 + (c & 1)) for c in range(0x14, 0x1a)})
    t.update({0x1a: _word(FACE, 0xe), 0x1b: _word(FACE, 0xf), 0x1c: _word(FACE, 0x10), 0x1d: _word(FACE, 0x11)})
    t.update({0x20 + k: _word(frequency=k) for k in range(5)})
    t.update({0x25 + k: _word(speed=k) for k in range(5)})
    t.update({0x2a + k: _word(alpha=k) for k in range(4)})
    t.update({0x30: _word(JUMP), 0x31: _word(), 0x32: _word(JUMP), 0x33: _word()})
    t.update({0x40 + p: _word(POSE, 0, p) for p in range(5)})
    t[0x45] = _word(STAND)
    t.update({0x80 + k: _word(flag=k) for k in range(14)})
    t.update({0x90: _word(FACE), 0x91: _word(ACTION_9)})
    return t


#: command -> packed word, in the order of the original table
TABLE = _table()


def _change(code, value, low, high, default):
    if code == UP:
        return min(value + 1, high)
    if code == DOWN:
        return max(value - 1, low)
    return {HIGHEST: high, LOWEST: low, DEFAULT: default}.get(code, value)


def frames_of_step(speed, const):
    """``CalcCharaAnimeSpeed`` for speeds other than -1 and -2 (those follow the player's run setting)."""
    if speed & 0x80:
        return const[SPECIAL_STEP_FRAMES + (speed & 15)]
    return const[STEP_FRAMES + min(max(speed, const[SPEED_MIN]), const[SPEED_INDEX_END] - 1)]


def start(command, chara, const):
    """``SetCharaCommand``: the changed words of ``chara`` as a new dict.

    ``chara``: ``speed``, ``speed_default``, ``frequency``, ``frequency_default``, ``alpha``, ``flags``, ``height``."""
    word = TABLE[command]
    out = dict(chara)
    out['action'] = word & 15
    pose = word >> 12 & 15
    out['pose'] = 0 if pose == 5 else pose
    out['frequency'] = _change(word >> 16 & 15, chara['frequency'], const[FREQ_MIN], const[FREQ_END] - 1,
                               chara['frequency_default'])
    out['speed'] = _change(word >> 20 & 15, chara['speed'], const[SPEED_MIN], const[SPEED_END] - 1,
                           chara['speed_default'])
    alpha = word >> 24 & 15
    out['alpha'] = _change(alpha if alpha < 4 else KEEP, chara['alpha'], const[ALPHA_MIN], const[ALPHA_MAX], None)
    flag = word >> 28
    if flag != 0xe:
        bit = FLAGS[flag >> 1]
        out['flags'] = chara['flags'] & ~bit if flag & 1 else chara['flags'] | bit
    if out['action'] in (WALK, JUMP, RISE, SINK):
        out['frames'] = frames_of_step(out['speed'], const)
    elif out['action'] in (PAUSE, POSE, STAND):
        out['frames'] = const[WAIT_FRAMES + out['frequency']]
    else:
        out['frames'] = 0
    return out


def height_after(started, frame, tile=TILE):
    """Height after ``frame`` calls of ``MoveCharaAction`` on a rise or sink.

    One tile when ``frames`` calls are done. The original adds the difference to the frame before, and that
    frame is held at ``frames - 1``: every call past the end adds the last step once more."""
    total = started['frames']
    if not total:
        return started['height']
    last_step = tile - (total - 1) * tile // total
    done = min(frame, total) * tile // total + max(frame - total, 0) * last_step
    return started['height'] + {RISE: done, SINK: -done}.get(started['action'], 0)


_CHANGES = {UP: "{} up", DOWN: "{} down", HIGHEST: "highest {}", LOWEST: "lowest {}", DEFAULT: "default {}"}
_FIXED = {0x08: "walk to the player", 0x09: "walk away from the player", 0x0a: "walk ahead", 0x0b: "pause", 0x0c: "rise one tile",
          0x0d: "sink one tile", 0x1a: "turn at random", 0x1b: "face anywhere", 0x1c: "face the player",
          0x1d: "face away from the player", 0x45: "long pause", 0x90: "keep facing"}


def name(command) -> str:
    """The command in plain words."""
    if command in _FIXED:
        return _FIXED[command]
    if command not in TABLE:
        return f"{command:02x}"
    word = TABLE[command]
    if command < 8:
        return "walk " + _directions.name(command)
    if 0x10 <= command <= 0x13:
        return "face " + _directions.name(command - 0x10)
    if 0x14 <= command <= 0x19:
        return "turn"
    for first, last, shift, what in ((0x20, 0x24, 16, "movement frequency"), (0x25, 0x29, 20, "speed"), (0x2a, 0x2d, 24, "opacity")):
        if first <= command <= last:
            return _CHANGES[word >> shift & 15].format(what)
    if 0x30 <= command <= 0x33:
        return "jump"
    if 0x40 <= command <= 0x44:
        return f"pose {command - 0x40}"
    if 0x80 <= command <= 0x8d:
        return f"flag {command - 0x80}"
    return f"{command:02x}"
