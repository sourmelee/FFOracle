#!/usr/bin/env python3
"""chara_command_oracle.py — what the 68 action commands of op 0x68 do, asked of the ORIGINAL engines.

Android (the user's own ``libjniproxy.so`` under Unicorn): the command table is read from the
library; ``FieldClass::SetCharaCommand`` runs with ``SetCharaAction``, the ``CommandTo...`` routines and
``CalcCharaAnimeSpeed`` native on a synthetic chara and a synthetic ``field_constant`` table, then
``FieldClass::MoveCharaAction`` for every frame of a rise or sink, and ``MoveCharaAuto`` once per frequency on
a wandering chara (is a wait put between two moves?). Current and default speed /
frequency always differ, so "back to the default" and "as it is" cannot be confused.

i-mode (``--imode``; the user's own jar and a scratchpad under the JVM oracle): the table
``class_10.field_322``, then ``method_244`` (start) and, for rise and sink, ``method_230`` (one frame).

Compared with ``ffd/field/chara_commands.py``. No game data is stored.

    python tools/chara_command_oracle.py diff [--so PATH] [--n 20] [--seed 1] [--imode]
    python tools/chara_command_oracle.py export-vectors [--so PATH]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from arm_harness import DEFAULT_SO, ArmHarness  # noqa: E402
from ffd.field import chara_commands as C  # noqa: E402

FN = '_ZN10FieldClass'
SET, MOVE = FN + '15SetCharaCommandEPiib', FN + '15MoveCharaActionEPi'
AUTO = FN + '13MoveCharaAutoEPi'
NATIVE = (SET, MOVE, FN + '14SetCharaActionE', FN + '9CommandTo', FN + '13CommandTo', FN + '14CommandTo', FN + '15CommandTo',
          FN + '16CommandTo', FN + '18CommandTo', FN + '19CalcCharaAnimeSpeedEi', 'MATH_MAX', 'MATH_MIN')
FLAG_TABLE_SIZE = 7
WORDS = {'height': 0x14, 'speed': 0x30, 'frequency': 0x40, 'flags': 0x48, 'frames': 0x68, 'alpha': 0x6c, 'action': 0x78,
         'pose': 0x80, 'speed_default': 0xa4, 'frequency_default': 0xa8}
STATE = ('speed', 'speed_default', 'frequency', 'frequency_default', 'alpha', 'flags', 'height')
RESULT = ('action', 'pose', 'frequency', 'speed', 'alpha', 'flags', 'frames')
SCHEMA = 'fforacle.field.chara-commands/1'
CONST_LEN = 0x140
#: i-mode: word index of each name in a chara row (class_10.field_327)
IMODE_WORDS = {'height': 5, 'speed': 12, 'frequency': 16, 'flags': 18, 'frames': 26, 'alpha': 27, 'action': 30, 'pose': 32,
               'speed_default': 41, 'frequency_default': 42}


def case(r):
    const = [r.randrange(1, 90) for _ in range(CONST_LEN)]
    const[C.SPEED_MIN], const[C.SPEED_END] = r.randrange(0, 2), r.randrange(6, 9)
    const[C.SPEED_INDEX_END] = r.randrange(5, 9)
    const[C.FREQ_MIN], const[C.FREQ_END] = r.randrange(0, 2), r.randrange(4, 7)
    const[C.ALPHA_MIN], const[C.ALPHA_MAX] = r.randrange(0, 2), r.randrange(5, 9)
    speed, frequency = r.randrange(const[C.SPEED_MIN], const[C.SPEED_END]), r.randrange(const[C.FREQ_MIN], const[C.FREQ_END])
    chara = {'speed': speed, 'speed_default': (speed + r.randrange(1, 4)) % const[C.SPEED_END],
             'frequency': frequency, 'frequency_default': (frequency + r.randrange(1, 3)) % const[C.FREQ_END],
             'alpha': r.randrange(const[C.ALPHA_MIN], const[C.ALPHA_MAX] + 1),
             'flags': r.getrandbits(12), 'height': r.choice((0, 16, 32, 64, 100))}
    return const, chara


def model(command, const, chara, tile=C.TILE):
    started = C.start(command, chara, const)
    out = {k: started[k] for k in RESULT}
    if started['action'] in (C.RISE, C.SINK):
        out['heights'] = [C.height_after(started, i, tile) for i in range(1, started['frames'] + 2)]
        out['alpha_after'] = started['alpha']
    return out


class Android:
    def __init__(self, so):
        o = self.o = ArmHarness(so, native=NATIVE)
        self.this, self.game, self.const = o.alloc(0x20000), o.alloc(0x60000), o.alloc(0x200)
        self.chara, self.player, self.anim = o.alloc(0x100), o.alloc(0x100), o.alloc(0x400)
        o.set_applet(self.game)
        o.w64(self.game + 0x44c90, self.const)
        o.w64(self.this + 0xfbc0, self.const)
        o.w64(self.this + 0xfbc8, self.anim)
        o.w64(self.this + 0x9a68, self.player)

    def table(self):
        """(command, word) rows and the flag masks, found by their first rows (no exported symbol)."""
        o = self.o
        image = o.read(0, next(end + 1 for begin, end, _ in o.uc.mem_regions() if begin == 0))
        first = struct.pack('<4I', 0, C.TABLE[0], 1, C.TABLE[1])
        at = image.find(first)
        if at < 0 or image.find(first, at + 1) >= 0:
            raise RuntimeError('command table not found exactly once')
        w = struct.unpack_from('<%dI' % (2 * len(C.TABLE)), image, at)
        return ([list(w[i:i + 2]) for i in range(0, len(w), 2)],
                list(struct.unpack_from('<%dI' % FLAG_TABLE_SIZE, image, at + 4 * len(w))))

    def run(self, command, const, chara):
        o = self.o
        o.write(self.const, bytes(const))
        o.write(self.chara, bytes(0x100))
        for k in STATE:
            o.w32(self.chara + WORDS[k], chara[k])
        o.call(SET, self.this, self.chara, command, 0)
        get = lambda k: o.r32(self.chara + WORDS[k], signed=True)  # noqa: E731
        out = {k: get(k) for k in RESULT}
        if out['action'] in (C.RISE, C.SINK):
            out['heights'] = []
            for _ in range(out['frames'] + 1):
                o.call(MOVE, self.this, self.chara)
                out['heights'].append(get('height'))
            out['alpha_after'] = get('alpha')
        return out


def imode_const(const):
    """The i-mode field_constant: the same groups, some bytes earlier."""
    raw = [1] * 256
    for android, imode, count in ((C.SPEED_MIN, 49, 2), (C.STEP_FRAMES, 54, 8), (C.FREQ_MIN, 62, 2), (C.WAIT_FRAMES, 65, 7),
                                  (C.ALPHA_MIN, 86, 2)):
        raw[imode:imode + count] = const[android:android + count]
    return raw


def diff_imode(jar, sp, seed, n):
    """(runs, mismatches) of the i-mode routines, on a live chara of a chapter with synthetic motion words."""
    import mobile_oracle as M
    from ffd.containers.sp import parse_sp
    from ffd.mobile import jvm as J
    from ffd.mobile import tables as T
    sp = J.default_sp(sp or 'Chapter3')
    r, bad, count = random.Random(seed), [], 0
    with J.MobileJVM(jar) as jvm:
        jvm.boot(sp, seed=1)
        jvm.step(M.TABLES_READY)
        found = [v for v in jvm.statics('i', depth=3).values() if isinstance(v, list) and len(v) == len(C.TABLE)
                 and all(isinstance(x, list) and len(x) == 2 for x in v)]
        if [[c, w & 0xFFFFFFFF] for c, w in (found[0] if len(found) == 1 else ())] != [[c, w] for c, w in C.TABLE.items()]:
            bad.append('the i-mode command table differs or was not found')
        jvm.call(*M.SLOT_LOAD, 0)
        row = None
        for number in sorted(T.parse_pack_directory(parse_sp(sp)['boot_data.dat'])):
            try:
                if jvm.call(*M.MAP_LOAD, [number, -1, 0, 0, 0, 0])['ret']:
                    row = next((x for x in jvm.get(M.FC_CHARAS, depth=2) if isinstance(x, list) and x[0] != -1), None)
            except J.OracleError:
                continue
            if row:
                break
        if row is None:
            raise RuntimeError('no map with a chara could be loaded')
        W = IMODE_WORDS
        for command in C.TABLE:
            for _ in range(n):
                const, chara = case(r)
                const[C.SPEED_INDEX_END] = 8                    # the jar has no such bound
                jvm.set(M.FC_CONST, [v - 256 if v > 127 else v for v in imode_const(const)])
                ch = list(row)
                for k in STATE:
                    ch[W[k]] = chara[k]
                out = jvm.call(*M.FC_START, ch, command, args_out=True, depth=2)['args'][0]
                native = {k: out[W[k]] for k in RESULT}
                if native['action'] in (C.RISE, C.SINK):
                    native['heights'] = []
                    for _frame in range(native['frames'] + 1):
                        out = jvm.call(*M.FC_STEP, out, args_out=True, depth=2)['args'][0]
                        native['heights'].append(out[W['height']])
                    native['alpha_after'] = out[W['alpha']]
                expected = model(command, const, chara, tile=16)
                count += 1
                if native != expected:
                    bad.append(f'{command:#04x} {chara}: jar {native} / model {expected}')
    return count, bad


def android_cases(seed, n):
    r = random.Random(seed)
    for command in C.TABLE:
        for _ in range(n):
            yield (command, *case(r))


def wander(engine, const, frequency):
    """(next action, frames) after ``MoveCharaAuto`` on a wandering chara whose walk has just ended."""
    o = engine.o
    o.retval[next(s for s in o.syms if s.startswith(FN + '12GetPassFlagsEPiiiii'))] = 0xf     # every way is free
    o.write(engine.const, bytes(const))
    o.write(engine.chara, bytes(0x100))
    for offset, value in ((0x0c, 5), (0x10, 5), (0x30, 2), (0x3c, 2), (0x40, frequency), (0x44, 10), (0x68, 10),
                          (0x78, C.WALK), (0xa4, 1), (0xa8, 1)):
        o.w32(engine.chara + offset, value)
    o.native = NATIVE
    o.call(AUTO, engine.this, engine.chara)
    return o.r32(engine.chara + 0x78), o.r32(engine.chara + 0x68)


def diff_android(so, seed, n, out=None):
    engine, bad, count = Android(so), [], 0
    rows, masks = engine.table()
    if rows != [[c, w] for c, w in C.TABLE.items()] or masks != list(C.FLAGS):
        bad.append('the command table or the flag masks differ')
    for command, const, chara in android_cases(seed, n):
        native, expected = engine.run(command, const, chara), model(command, const, chara)
        count += 1
        if native != expected:
            bad.append(f'{command:#04x} {chara}: library {native} / model {expected}')
        if out is not None:
            used = {str(i): const[i] for i in (*range(0x32, 0x49), 0x57, 0x58)}
            out.append({'command': command, 'const': used, 'chara': chara, 'result': native})
    const, _ = case(random.Random(seed))
    for frequency in range(const[C.FREQ_MIN], const[C.FREQ_END]):
        action, frames = wander(engine, const, frequency)
        highest = frequency == const[C.FREQ_END] - 1
        count += 1
        if action != (C.WALK if highest else C.PAUSE) or not highest and frames != const[C.WAIT_FRAMES + frequency]:
            bad.append(f'wandering at frequency {frequency}: action {action}, {frames} frames')
    return count, bad


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('cmd', choices=('diff', 'export-vectors'))
    ap.add_argument('--so', default=DEFAULT_SO)
    ap.add_argument('--n', type=int, default=20, help='random states per command')
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--imode', action='store_true', help='also run the i-mode jar')
    ap.add_argument('--jar')
    ap.add_argument('--sp')
    ap.add_argument('--out', default=os.path.join(os.path.dirname(HERE), 'tests', 'fixtures',
                                                  'field_chara_command_vectors.json'))
    a = ap.parse_args(argv)
    vectors = [] if a.cmd == 'export-vectors' else None
    count, bad = diff_android(a.so, a.seed, a.n, vectors)
    print(f"Android {os.path.basename(a.so)}: {count} runs, {len(bad)} mismatches")
    if a.imode:
        n, more = diff_imode(a.jar, a.sp, a.seed, a.n)
        print(f'i-mode: {n} runs, {len(more)} mismatches')
        bad += more
    for line in bad[:12]:
        print('MISMATCH', line)
    if vectors is not None and not bad:
        with open(a.so, 'rb') as fh:
            sha = hashlib.sha256(fh.read()).hexdigest()
        with open(a.out, 'w', encoding='utf-8', newline='\n') as fh:
            fh.write('{"schema": "%s", "seed": %d, "so_sha256": "%s", "vectors": [\n' % (SCHEMA, a.seed, sha))
            fh.write(',\n'.join(json.dumps(v, separators=(',', ':')) for v in vectors) + '\n]}\n')
        print('wrote', a.out)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
