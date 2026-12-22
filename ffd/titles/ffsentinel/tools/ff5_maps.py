#!/usr/bin/env python3
"""Read FF5 Android map packs: mpkh{bank}.dat (index) and mpk{bank}_{pack}.dat (map chunks).

Evidence (libff5lib.so.c): GameClass::InitMapDataInfo (mpkh), ReadBuffPackAndHeaderMap (pack lookup),
FieldClass2::LoadMap 135186 (chunk offsets), LoadMapInfo 149114 (header stream), LoadEncountData 149293.

mpkh: bytes 0-3 unread; byte 4 = width of each pack's entry count, byte 5 = width of map ids,
byte 6 = width of sizes (1, 2 or 4 bytes, big-endian, signed for 1 and 2); byte 7 = pack count (s8).
Per pack: count, then count x (map id, size). Entries are laid end to end in mpk{bank}_{pack}.dat.
Chunk: four u32 BE offsets [map info, events, encounter areas, end]. Events: u8 count, then per event a
70-byte record, u16 command count and commands (u8 length + bytes; byte 0 = opcode).

Usage:
  python3 -B tools/ff5_maps.py DIR --check            # every bank: index, packs, chunks, exact consumption
  python3 -B tools/ff5_maps.py DIR --map ID [--bank B] # one map header as JSON
  python3 -B tools/ff5_maps.py DIR --map ID --script EVENT # one event's conditions and commands
"""
import argparse
import glob
import json
import os
import struct
import sys


class Stream:
    """Big-endian reader that tracks its position, like GameClass::RomRead*."""

    def __init__(self, b, p=0):
        self.b, self.p = b, p

    def take(self, fmt):
        v = struct.unpack_from('>' + fmt, self.b, self.p)
        self.p += struct.calcsize('>' + fmt)
        return v[0] if len(v) == 1 else v

    def raw(self, n):
        v = self.b[self.p:self.p + n]
        if len(v) != n:
            raise ValueError('read past end at %d' % self.p)
        self.p += n
        return v


def _int(s, width):
    return {1: lambda: s.take('b'), 2: lambda: s.take('h'), 4: lambda: s.take('i')}.get(width, lambda: 0)()


def file_bytes(source):
    """The bytes of a path, or ``source`` itself when it already is bytes."""
    if isinstance(source, (bytes, bytearray, memoryview)):
        return bytes(source)
    with open(source, 'rb') as f:
        return f.read()


def read_mpkh(path):
    b = file_bytes(path)
    s = Stream(b, 4)
    wc, wid, wsz, npk = s.take('B'), s.take('B'), s.take('B'), s.take('b')
    packs = []
    for pk in range(npk):
        n = _int(s, wc)
        off, ents = 0, []
        for _ in range(n):
            mid, size = _int(s, wid), _int(s, wsz)
            ents.append({'pack': pk, 'map': mid, 'size': size, 'offset': off})
            off += size
        packs.append(ents)
    return {'widths': (wc, wid, wsz), 'packs': packs, 'left': len(b) - s.p, 'head': b[:4].hex()}


def read_map_info(b, at):
    """FieldClass2::LoadMapInfo stream. Returns (dict, end offset)."""
    s = Stream(b, at)
    h = {}
    h['first_byte'] = s.take('B')                       # read and dropped
    h['show_name'] = s.take('?')
    h['place_name'] = s.take('h')
    h['width'] = s.take('h')
    h['height'] = s.take('h')
    h['clear_chip'] = s.take('h')
    h['far_fill_colour'] = s.take('I')
    h['shadow_planes'] = s.take('?')                    # +0xfb98: gates each layer's shadow plane
    h['shadow_sheet'] = s.take('B')
    h['music'] = s.take('B')                            # +0xfb5c -> +0xf330 (map data 14)
    n = s.take('B')                                     # +0xfb78 layer count
    layers = []
    for _ in range(n):
        lay = {'tiles': s.take('?'), 'floor': s.take('?'), 'shadow': s.take('?'),
               'scroll_x16': s.take('B'), 'scroll_y16': s.take('B'), 'wrap_x': s.take('?'), 'wrap_y': s.take('?')}
        layers.append(lay)
    w, hh = h['width'], h['height']
    for lay in layers:
        for plane, size in (('tile', w * hh * 2 if lay['tiles'] else 0),
                            ('shadow', w * hh if h['shadow_planes'] and lay['shadow'] else 0),
                            ('floor', w * hh if lay['floor'] else 0)):
            lay[plane + '_at'] = s.p if size else None   # offset in the chunk
            lay[plane + '_bytes'] = len(s.raw(size))
    h['layers'] = layers
    h['spawn'] = {'layer': s.take('B'), 'x': s.take('h'), 'y': s.take('h'), 'dx': s.take('h'),
                  'dy': s.take('h'), 'dir': s.take('B')}
    h['chip_slots'] = [{'mc': s.take('b'), 'variant': s.take('B')}, None]
    h['chip_slots'][1] = {'mc': s.take('b'), 'variant': s.take('B')}
    h['far'] = {'on': s.take('?'), 'a': s.take('B'), 'b': s.take('B')}
    h['bg_anime'] = {'on': s.take('?'), 'a': s.take('B'), 'b': s.take('B'), 'x': s.take('h'), 'y': s.take('h')}
    h['front_layer'] = s.take('B')
    h['map_data_11_10_edge_stop'] = [s.take('?'), s.take('?'), s.take('?')]
    return h, s.p


def read_encounters(b, at):
    """FieldClass2::LoadEncountData: 11 s16 values (the third is dropped), then a count and 6 x s16 per area."""
    s = Stream(b, at)
    head = [s.take('h') for _ in range(11)]  # +0xc08, +0xc30, (dropped), +0xc0c..+0xc28
    n = s.take('h')
    areas = [dict(zip(('terrain', 'group', 'x', 'y', 'w', 'h'), [s.take('h') for _ in range(6)])) for _ in range(n)]
    return {'head': head, 'areas': areas}, s.p


def read_events(b, at, end):
    """Event block (FieldClass2::LoadEventData 149711): u8 count; per event a 70-byte record, u16 BE command
    count, then commands, each u8 length + bytes (byte 0 = opcode). Returns (events, end offset)."""
    n = b[at]
    p = at + 1
    evs = []
    for _ in range(n):
        rec = b[p:p + 0x46]
        cnt = struct.unpack_from('>H', b, p + 0x46)[0]
        p += 0x48
        cmds = []
        for _c in range(cnt):
            ln = b[p]
            cmds.append(b[p + 1:p + 1 + ln])
            p += 1 + ln
        evs.append({'id': struct.unpack_from('>H', rec, 0)[0], 'record': rec, 'commands': cmds})
    return evs, p


def read_chunk(b):
    o = struct.unpack_from('>4I', b, 0)
    info, e_info = read_map_info(b, o[0])
    enc, e_enc = read_encounters(b, o[2])
    evs, e_ev = read_events(b, o[1], o[2])
    return {'offsets': o, 'info': info, 'info_left': o[1] - e_info, 'enc': enc, 'enc_left': o[3] - e_enc,
            'events': evs, 'events_left': o[2] - e_ev, 'events_bytes': o[2] - o[1], 'size_ok': o[3] == len(b)}


CONDITIONS = [('flag', 4), ('flag', 4), ('variable', 8), ('item', 2), ('member', 2), ('timer', 5)]
BOOT = ['call_only', 'select', 'active_hit', 'passive_hit', 'auto', 'parallel', 'range_in_trigger', 'range_in_always',
        'range_in_select', 'vehicle']


def appear(rec):
    """Appearance conditions of an event record (CheckEventAppear 168498), bytes 0x0b..0x29. All must hold."""
    out, p = [], 0x0b
    for kind, size in CONDITIONS:
        if rec[p]:
            q = rec[p + 1:p + 1 + size]
            if kind == 'flag':
                out.append({'flag_bank': q[0], 'index': struct.unpack_from('>H', q, 1)[0], 'set': q[3] != 0})
            elif kind == 'variable':
                out.append({'variable_bank': q[0], 'index': struct.unpack_from('>H', q, 1)[0],
                            'compare': q[7], 'value': struct.unpack_from('>i', q, 3)[0]})
            elif kind == 'timer':
                out.append({'timer': struct.unpack_from('>i', q, 0)[0], 'compare': q[4]})
            else:
                out.append({kind: struct.unpack_from('>H', q, 0)[0]})
        p += 1 + size
    return out


def opcode_table():
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, '..', 'data', 'ff5_event_opcodes.json'), encoding='utf-8') as f:
        return {x['op']: x for x in json.load(f)}


def decode_command(c, table):
    """(name, {operand: value}) of one command; raises if the layout does not consume it exactly."""
    t = table[c[0]]
    s, out = Stream(c, 1), {}
    fmt = {'b': 'B', 'h': 'h', 'i': 'i', 'f': 'f'}
    for field in t['operands']:
        name, kind = field.split(':')
        if kind.endswith('*'):
            out[name] = []
            while s.p < len(c):
                v = [s.take(fmt[k]) for k in kind[:-1]]
                out[name].append(v[0] if len(v) == 1 else v)
        else:
            v = s.take(fmt[kind])
            if name != '_':
                out[name] = v
    if s.p != len(c):
        raise ValueError('opcode %#x leaves %d bytes' % (c[0], len(c) - s.p))
    return t['engine_name'] or t['name'], out


def banks(d):
    return sorted(int(os.path.basename(p)[4:-4]) for p in glob.glob(os.path.join(d, 'mpkh*.dat')))


def all_chunks(d, bank):
    idx = read_mpkh(os.path.join(d, 'mpkh%d.dat' % bank))
    out = []
    for pk, ents in enumerate(idx['packs']):
        path = os.path.join(d, 'mpk%d_%d.dat' % (bank, pk))
        data = open(path, 'rb').read() if os.path.exists(path) else b''
        used = sum(e['size'] for e in ents)
        out.append({'pack': pk, 'file_size': len(data), 'index_bytes': used, 'entries': ents, 'data': data})
    return idx, out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('dir')
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--map', type=int)
    ap.add_argument('--bank', type=int)
    ap.add_argument('--script', type=int, metavar='EVENT', help='with --map: list one event (id) as commands')
    a = ap.parse_args()
    bad = 0
    for bank in banks(a.dir):
        if a.bank is not None and bank != a.bank:
            continue
        idx, packs = all_chunks(a.dir, bank)
        nmaps = sum(len(p['entries']) for p in packs)
        if a.check:
            print('bank %d: index head %s widths %s, %d packs, %d maps, index leftover %d' % (
                bank, idx['head'], idx['widths'], len(packs), nmaps, idx['left']))
            bad += idx['left'] != 0
        stats = {'info_left': 0, 'enc_left': 0, 'events_left': 0, 'bad_size': 0, 'pack_mismatch': 0, 'areas': 0,
                 'events': 0, 'commands': 0}
        for p in packs:
            if p['file_size'] != p['index_bytes']:
                stats['pack_mismatch'] += 1
            for e in p['entries']:
                c = p['data'][e['offset']:e['offset'] + e['size']]
                if not c:
                    continue
                r = read_chunk(c)
                stats['info_left'] += r['info_left'] != 0
                stats['enc_left'] += r['enc_left'] != 0
                stats['bad_size'] += not r['size_ok']
                stats['areas'] += len(r['enc']['areas'])
                stats['events_left'] += r['events_left'] != 0
                stats['events'] += len(r['events'])
                stats['commands'] += sum(len(ev['commands']) for ev in r['events'])
                if a.map is not None and e['map'] == a.map and a.script is not None:
                    table = opcode_table()
                    for ev in r['events']:
                        if ev['id'] == a.script:
                            print('bank', bank, 'map', a.map, 'event', ev['id'], 'boot', BOOT[ev['record'][10]],
                                  'appears if', appear(ev['record']))
                            for i, c in enumerate(ev['commands']):
                                print('%4d  %-24s %s' % ((i,) + decode_command(c, table)))
                elif a.map is not None and e['map'] == a.map:
                    r.pop('enc') if False else None
                    print(json.dumps({'bank': bank, 'pack': p['pack'], 'map': e['map'], 'offsets': r['offsets'],
                                      'info': r['info'], 'info_left': r['info_left'], 'encounters': r['enc'],
                                      'events': [{'id': ev['id'], 'record': ev['record'].hex(),
                                                  'commands': [c.hex() for c in ev['commands']]} for ev in r['events']]},
                                     indent=1))
        if a.check:
            print('   ', stats)
            bad += stats['info_left'] + stats['enc_left'] + stats['events_left'] + stats['bad_size'] + stats['pack_mismatch']
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
