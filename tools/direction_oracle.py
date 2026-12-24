#!/usr/bin/env python3
"""direction_oracle.py — which number is which direction, asked of the ORIGINAL FFD engine.

Runs in the user's own ``libjniproxy.so`` under Unicorn and compares with ``ffd/field/directions.py``:

* the table ``FieldClass::s_MoveDirToMoves`` as the library holds it (dx of directions 0..7, then dy);
* ``FieldClass::CommandToMoveDir(chara, command)`` for the walk commands 0x00..0x07;
* ``FieldClass::WalkCommandToDirCommand(chara, command)`` for the same (the face command a walk implies);
* ``FieldClass::CommandToMoveDirOfLook(chara, command)`` for the face commands 0x10..0x13;
* ``FieldClass::SetCharaLookDir(chara, direction)`` for 0..3: the chara words it writes.

No game data: the chara record is a blank block at (5, 5).

    python tools/direction_oracle.py diff [--so PATH]
    python tools/direction_oracle.py export-vectors [--so PATH] [--out tests/fixtures/field_direction_vectors.json]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from arm_harness import DEFAULT_SO, ArmHarness  # noqa: E402
from ffd.field import directions as D  # noqa: E402

FN = '_ZN10FieldClass'
TABLE = FN + '16s_MoveDirToMovesE'
TO_MOVE, TO_LOOK, TO_FACE, SET_LOOK = (FN + n for n in (
    '16CommandToMoveDirEPii', '22CommandToMoveDirOfLookEPii', '23WalkCommandToDirCommandEPii', '15SetCharaLookDirEPii'))
NATIVE = (TO_MOVE, TO_LOOK, TO_FACE, SET_LOOK, FN + '16CommandToMoveDirEiiii', FN + '15SetCharaLookDirEPiib')
CH_X, CH_Y, CH_DIR, CH_OLD, CH_SIZE = 0xc, 0x10, 0x60, 0x64, 0x400
SCHEMA = 'fforacle.field.directions/1'


def arm(so: str) -> dict:
    """What the library says: the table and the results of the four routines."""
    o = ArmHarness(so, native=NATIVE)
    words = struct.unpack('<16i', o.read(o.syms[TABLE], 64))
    this, chara = o.alloc(0x20000), o.alloc(CH_SIZE)

    def fresh(direction):
        o.write(chara, bytes(CH_SIZE))
        o.w32(chara + CH_X, 5)
        o.w32(chara + CH_Y, 5)
        o.w32(chara + CH_DIR, direction)

    def ask(symbol, command):
        fresh(1)
        return o.s32(o.call(symbol, this, chara, command))
    looks = []
    for direction in range(4):
        before = (direction + 1) % 4
        fresh(before)
        o.call(SET_LOOK, this, chara, direction)
        looks.append({'direction': direction, 'before': before, 'dir': o.r32(chara + CH_DIR, signed=True),
                      'old': o.r32(chara + CH_OLD, signed=True)})
    return {'steps': [[words[i], words[8 + i]] for i in range(8)],
            'walk': [{'command': c, 'move_dir': ask(TO_MOVE, c), 'face_command': ask(TO_FACE, c)} for c in range(8)],
            'face': [{'command': c, 'look_dir': ask(TO_LOOK, c)} for c in range(0x10, 0x14)],
            'look': looks}


def model() -> dict:
    """The same shape from ``ffd/field/directions.py``."""
    return {'steps': [list(D.step(i)) for i in range(8)],
            'walk': [{'command': c, 'move_dir': D.walk_direction(c), 'face_command': D.face_command_of_walk(c)}
                     for c in range(8)],
            'face': [{'command': c, 'look_dir': D.face_direction(c)} for c in range(0x10, 0x14)],
            'look': [{'direction': d, 'before': (d + 1) % 4, 'dir': d, 'old': (d + 1) % 4} for d in range(4)]}


def differences(native: dict, expected: dict) -> list:
    return [f"{key}[{i}]: library {a} / model {b}" for key in expected
            for i, (a, b) in enumerate(zip(native[key], expected[key])) if a != b]


def _sha256(path):
    with open(path, 'rb') as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('cmd', choices=('diff', 'export-vectors'))
    ap.add_argument('--so', default=DEFAULT_SO)
    ap.add_argument('--out', default=os.path.join(os.path.dirname(HERE), 'tests', 'fixtures',
                                                  'field_direction_vectors.json'))
    a = ap.parse_args(argv)
    native = arm(a.so)
    bad = differences(native, model())
    for i, (dx, dy) in enumerate(native['steps']):
        print(f"direction {i}: step ({dx:+d}, {dy:+d})  {D.name(i)}")
    for line in bad:
        print('MISMATCH', line)
    print(f"{'FAIL' if bad else 'OK'}: {len(bad)} mismatches in "
          f"{sum(len(native[k]) for k in native)} native results ({os.path.basename(a.so)})")
    if a.cmd == 'export-vectors' and not bad:
        with open(a.out, 'w', encoding='utf-8', newline='\n') as fh:
            json.dump({'schema': SCHEMA, 'so_sha256': _sha256(a.so), 'native': native}, fh, indent=1)
            fh.write('\n')
        print('wrote', a.out)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
