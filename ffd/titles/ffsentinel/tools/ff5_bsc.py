#!/usr/bin/env python3
"""Read and disassemble the FF5 Android battle scripts (bsc.dat).

Evidence (libff5lib.so.c): InitBattleScript 125017, StartBattleScript 125098, BattleScriptExec 125174.
Container (HIGH, the same as FFD's; FFOracle docs/formats/battle_scripts.md section 2):
  u32 LE bank count, bank offsets (LE), end offset (= file size).
  Bank: u32 BE record offsets (first value = table length in bytes), relative to the bank start.
  Record: s16 BE hook[4] (relative to each hook word; negative = absent), main body at record + 8.
  An empty slot (offset[i] == offset[i+1]) runs the next non-empty record.
Operand lengths come from FF5's own interpreter, not from FFD's table: 0x65 entries have five bytes
(target, weight, type, id), ATTACK sub-ops 1/2 are empty, and 0x39, 0x73, 0x74, 0x82-0x86, 0xeb are FF5's.

Usage:
  python3 -B tools/ff5_bsc.py bsc.dat --check              # container + every record decodes to its end
  python3 -B tools/ff5_bsc.py bsc.dat --disasm BANK ID     # one record (local output only)
  python3 -B tools/ff5_bsc.py bsc.dat --census             # opcode counts per bank
"""
import argparse
import collections
import json
import struct
import sys

# op: (name, operands); b = u8, h = s16 BE, i = s32 BE, r = s16 relative to its own address
OPS = {
    0x00: ('END', ''), 0x01: ('JMP', 'r'), 0x02: ('WAIT', 'b'), 0x03: ('BGM', 'b'), 0x04: ('BGM_0', ''),
    0x05: ('SE2', 'b'), 0x06: ('SE2_0', ''), 0x07: ('FLAG', 'bhb'), 0x08: ('CALC', 'bibbi'), 0x0a: ('TARGET', 'b'),
    0x0b: ('SELECT', 'bbh'), 0x0c: ('MSG', 'hb'), 0x0d: ('MSG_CLOSE', ''), 0x0e: ('MSG_WAIT', ''),
    0x0f: ('BOTTOM_MSG', 'h'), 0x10: ('BOTTOM_MSG_END', ''), 0x11: ('BOTTOM_MSG_WAIT', ''),
    0x15: ('ANIM', 'bb'), 0x16: ('PAL_FX', 'bbb'), 0x17: ('PAL_RESET', 'b'), 0x18: ('FADE', 'bbbbbb'),
    0x19: ('FADE_CLEAR', 'b'), 0x1a: ('FADE_WAIT', 'b'), 0x1b: ('EFFECT', 'bbbhbb'), 0x1c: ('EFFECT_WAIT', ''),
    0x1d: ('WAIT_EFFECT', 'bhb'), 0x1e: ('SET_ROLE', 'bbbh'), 0x32: ('SHAKE', 'bbb'), 0x33: ('SHAKE_STOP', ''),
    0x34: ('LOAD_BG', 'bb'), 0x35: ('ENEMY_MODEL', 'hbb'), 0x36: ('BG_EFFECT', 'bbbhb'), 0x37: ('STATUS_BITS', 'bib'),
    0x38: ('PLAYER_MODEL', 'hbb'), 0x39: ('ENEMY_CHANGE', 'hb'), 0x3c: ('PLAY_ACTION_79', ''), 0x3d: ('JOIN_PARTY', 'b'),
    0x47: ('TARGET_SAVE', 'b'), 0x48: ('TARGET_LOAD', 'b'), 0x50: ('MOVE', 'bhhb'), 0x51: ('NOP3', 'bbb'),
    0x52: ('MOVE_WAIT', ''), 0x53: ('SET_POS', 'bhh'), 0x64: ('ACTION', 'bh'), 0x66: ('ATTACK_EFFECT', 'bhb'),
    0x67: ('ATTACK_EFFECT_CLEAR', ''), 0x68: ('COMMAND', 'b'), 0x69: ('CLEAR_COMMAND', ''), 0x6f: ('POWER', 'bh'),
    0x70: ('POWER_RESET', ''), 0x71: ('ATTACK_MODS', 'bbh'), 0x72: ('ATTACK_MODS_CLEAR', ''), 0x73: ('HIT_POWER', 'bh'),
    0x74: ('HIT_POWER_RESET', ''), 0x82: ('SE', 'b'), 0x83: ('SE_0', ''), 0x84: ('ACTOR_SHAKE', ''),
    0x85: ('ACTOR_SHAKE_STOP', ''), 0x86: ('WAIT_EFFECT_CLEAR', ''), 0xd2: ('PAL_FADE', 'bbbbb'),
    0xdc: ('SHOW', 'b'), 0xdd: ('HIDE', 'b'), 0xe6: ('ACTOR_ORDER', 'b'), 0xeb: ('SPECIAL', 'bh'),
    0xf0: ('BATTLE_END', ''), 0xf1: ('SCENE_4', ''), 0xf2: ('BATTLE_PHASE_5', ''), 0xf3: ('AUTO_OFF', ''),
    0xf5: ('DAMAGE_PHASE', ''), 0xf6: ('APPLY', ''), 0xf7: ('RESERVE_DAMAGE', ''), 0xfa: ('EVENT_START_ON', 'b'),
    0xfb: ('EVENT_START_REVIVE', 'b'), 0xfc: ('EVENT_START_OFF', 'b'), 0xfd: ('OPEN_MENU', ''), 0xfe: ('END_TURN', ''),
    0xff: ('END_ACTION', ''),
}
IF_SUB = {0: ('IF_FLAG', 'bhbbr'), 1: ('IF_CMP', 'bibbir'), 2: ('IF_STATUS', 'bibbr'), 3: ('IF_HIT_BY', 'bhr'),
          4: ('IF_EXISTS', 'bbhr'), 5: ('IF_LEARNED', 'bhr')}
ATTACK_SUB = {0: ('ATK_PHYSICAL', 'bbh'), 1: ('ATK_STUB1', ''), 2: ('ATK_STUB2', ''), 3: ('ATK_CAST', 'h'),
              4: ('ATK_FORMULA', 'bccbi'), 5: ('ATK_STEAL', 'h')}
STOP = {0x00, 0x01, 0xfe, 0xff}
SIZE = {'b': 1, 'c': 1, 'h': 2, 'r': 2, 'i': 4}


def _operands(b, p, fmt):
    out = []
    for f in fmt:
        if f == 'r':
            out.append(('->', p + struct.unpack_from('>h', b, p)[0]))
        else:
            out.append(struct.unpack_from({'b': '>B', 'c': '>b', 'h': '>h', 'i': '>i'}[f], b, p)[0])
        p += SIZE[f]
    return out, p


def decode(b, p):
    """Decode one instruction at absolute offset p. Returns (op, name, operands, next)."""
    op = b[p]
    if op == 0x09:
        name, fmt = IF_SUB.get(b[p + 1], ('IF_FALSE_%d' % b[p + 1], 'r'))
        args, q = _operands(b, p + 2, fmt)
    elif op == 0x65:
        n, q, args, name = b[p + 1], p + 2, [], 'ACTION_RANDOM'
        for _ in range(n):
            a, q = _operands(b, q, 'bbbh')
            args.append(dict(zip(('target', 'weight', 'type', 'id'), a)))
    elif op == 0x6e:
        name, fmt = ATTACK_SUB.get(b[p + 1], ('ATK_%d' % b[p + 1], ''))
        head, q = _operands(b, p + 2, 'bbbh')
        rest, q = _operands(b, q, fmt)
        args = head + rest
    elif op in OPS:
        name, fmt = OPS[op]
        args, q = _operands(b, p + 1, fmt)
    else:
        return op, 'END_UNKNOWN_%02x' % op, [], p + 1
    return op, name, args, q


def file_bytes(source):
    """The bytes of a path, or ``source`` itself when it already is bytes."""
    if isinstance(source, (bytes, bytearray, memoryview)):
        return bytes(source)
    with open(source, 'rb') as f:
        return f.read()


def read(path):
    b = file_bytes(path)
    n = struct.unpack_from('<I', b, 0)[0]
    offs = struct.unpack_from('<%dI' % (n + 1), b, 4)
    banks = []
    for i in range(n):
        st, en = offs[i], offs[i + 1]
        slots = struct.unpack_from('>I', b, st)[0] // 4
        tab = list(struct.unpack_from('>%dI' % slots, b, st))
        starts = sorted(set(o for o in tab if o < en - st))
        recs = []
        for k, o in enumerate(starts):
            r0, r1 = st + o, (st + starts[k + 1]) if k + 1 < len(starts) else en
            hooks = struct.unpack_from('>4h', b, r0)
            entry = {'hook%d' % j: r0 + 2 * j + h for j, h in enumerate(hooks) if h >= 0}
            ins, p, err = {}, r0 + 8, None
            while p < r1:
                try:
                    op, name, args, q = decode(b, p)
                except (struct.error, IndexError):
                    err = 'runs off the file at %d' % p
                    break
                if name.startswith('END_UNKNOWN'):
                    err = 'unknown opcode %02x at record + %d' % (op, p - r0)
                    break
                if q > r1:
                    err = 'crosses the record end at record + %d' % (p - r0)
                    break
                ins[p] = (op, name, args, q)
                p = q
            targets = [a[1] for v in ins.values() for a in v[2] if isinstance(a, tuple)]
            bad_t = [t for t in targets + list(entry.values()) if t not in ins and t != r1]
            recs.append({'slot': tab.index(o), 'start': r0, 'end': r1, 'entry': entry, 'ins': ins, 'error': err,
                         'bad_targets': bad_t})
        inside = sum(1 for o in tab if o < en - st)
        banks.append({'bank': i, 'slots': slots, 'monotonic': tab == sorted(tab), 'inside': inside,
                      'distinct': len(starts), 'past_end': slots - inside, 'bytes': en - st, 'records': recs, 'table': tab})
    return {'banks': banks, 'size_ok': offs[-1] == len(b)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('file')
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--census', action='store_true')
    ap.add_argument('--disasm', nargs=2, type=int, metavar=('BANK', 'ID'))
    a = ap.parse_args()
    r = read(a.file)
    bad = not r['size_ok']
    if a.disasm:
        bk = r['banks'][a.disasm[0]]
        off = bk['table'][a.disasm[1]]
        rec = [x for x in bk['records'] if x['start'] - bk['records'][0]['start'] + bk['table'][0] == off]
        if not rec:
            print('slot past the end of the bank')
            return 1
        rec = rec[0]
        marks = collections.defaultdict(list)
        for k, v in rec['entry'].items():
            marks[v].append(k)
        marks[rec['start'] + 8].append('main')
        for p, (op, name, args, q) in rec['ins'].items():
            for m in marks.get(p, []):
                print('%s:' % m)
            txt = ' '.join('->%04x' % (x[1] - rec['start']) if isinstance(x, tuple) else
                           json.dumps(x) if isinstance(x, dict) else str(x) for x in args)
            print('  %04x  %02x %-20s %s' % (p - rec['start'], op, name, txt))
        return 0
    for bk in r['banks']:
        errs = [x for x in bk['records'] if x['error']]
        bt = [x for x in bk['records'] if x['bad_targets']]
        total = sum(len(x['ins']) for x in bk['records'])
        print({k: v for k, v in bk.items() if k not in ('records', 'table')}, 'instructions', total,
              'records with errors', len(errs), 'with branch/hook targets off an instruction', len(bt))
        for x in errs[:8]:
            print('   slot', x['slot'], x['error'])
        for x in bt[:5]:
            print('   slot', x['slot'], 'targets', [t - x['start'] for t in x['bad_targets']])
        bad += len(errs) + len(bt) + (not bk['monotonic'])
        if a.census:
            c = collections.Counter(v[1] for x in bk['records'] for v in x['ins'].values())
            print('   ', dict(c.most_common()))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
