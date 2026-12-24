"""Directions of field charas on Android: numbers, names, steps and the commands that set them.

One number serves as *move direction* and as *look direction* (facing). The game keeps its
steps in ``FieldClass::s_MoveDirToMoves`` (16 words: dx of directions 0..7, then dy); rows of a
map run from the top of the screen down, so dy -1 is up.

* 0 up, 1 down, 2 left, 3 right, 4 up-left, 5 down-left, 6 up-right, 7 down-right.
* Action commands 0x00..0x07 (op 0x68) walk in direction *command*
  (``CommandToMoveDir``); walking 0..3 faces that way, a diagonal faces up (4, 6) or down
  (5, 7) (``WalkCommandToDirCommand`` returns the face command).
* Action commands 0x10..0x13 face direction *command - 0x10*; ``SetCharaLookDir`` stores the
  direction in chara word +0x60 and the earlier one in +0x64. Event header byte +0x36 is
  copied into the same word (``InitEventDataOfChara``).
* The i-mode version uses the same four numbers (``ffd/mobile/field_chara.py``).

Evidence: HIGH. ``tools/direction_oracle.py`` reads the table from the library and runs the
three routines natively (1.1.9 and 1.2.0); ``tests/fixtures/field_direction_vectors.json``.
Until 2026-12-24 the event docs and the script words named 0 "down" and 1 "up"
(``docs/reverse_engineering/contradictions.md`` #84).
"""
from __future__ import annotations

#: (dx, dy) of move directions 0..7: ``s_MoveDirToMoves`` as the library holds it
STEPS = ((0, -1), (0, 1), (-1, 0), (1, 0), (-1, -1), (-1, 1), (1, -1), (1, 1))
NAMES = ("up", "down", "left", "right", "up-left", "down-left", "up-right", "down-right")
#: the four look directions (facing): chara word +0x60, event header byte +0x36
FACING = {i: NAMES[i] for i in range(4)}
WALK_FIRST, FACE_FIRST = 0x00, 0x10


def step(direction: int) -> tuple:
    """(dx, dy) of one step in ``direction`` (0..7)."""
    return STEPS[direction]


def name(direction: int) -> str:
    return NAMES[direction] if 0 <= direction < len(NAMES) else str(direction)


def walk_direction(command: int) -> int:
    """Move direction of walk command 0x00..0x07 (``CommandToMoveDir``)."""
    if not WALK_FIRST <= command < WALK_FIRST + 8:
        raise ValueError("not a plain walk command")
    return command - WALK_FIRST


def face_direction(command: int) -> int:
    """Look direction of face command 0x10..0x13."""
    if not FACE_FIRST <= command < FACE_FIRST + 4:
        raise ValueError("not a face command")
    return command - FACE_FIRST


def face_command_of_walk(command: int) -> int:
    """The face command a walk command implies (``WalkCommandToDirCommand``): a diagonal looks up or down."""
    direction = walk_direction(command)
    return FACE_FIRST + (direction if direction < 4 else direction & 1)
