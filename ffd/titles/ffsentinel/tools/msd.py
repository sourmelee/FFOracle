#!/usr/bin/env python3
"""Read FF5 Android message files: system_message.dat, msg0.dat, msg_tv0.dat.

Record format (HIGH; GameClass::LoadMessageData_UTF8_Original, libff5lib.so.c):
  u16 BE record count, then for each record, for each of 12 languages, PER strings,
  each u16 BE length + UTF-8 bytes + 0x00. The engine keeps only the current language.
system_message.dat: u32 LE section count (20), then count + 1 u32 LE offsets (the last is the
file size); each section is one record table, or a u16 table (sections 13 and 18).
msg0.dat / msg_tv0.dat: one record table at offset 0, PER = 2 (text, speaker).

Every table is checked for exact consumption: it must end where the next one starts.

Usage:
  python3 -B tools/msd.py FILE --check                 # layout report, exit 1 on any leftover
  python3 -B tools/msd.py FILE --dump SECTION [--lang en] [--limit N]
  (SECTION is a number for system_message.dat, 0 for msg files)
"""
import argparse
import json
import struct
import sys

LANGS = ['ja', 'en', 'fr', 'zh-Hans', 'zh-Hant', 'de', 'it', 'es', 'ko', 'ru', 'pt', 'th']

# Strings per language for each system_message section. 'u16' = a u16 BE count n, then 2n u16 BE values.
# Loader evidence: GameClass::LoadMessageData 178375 (per = its 6th argument). Sections 1, 14, 17 are not
# loaded there; their PER is found by exact consumption (see probe()).
SYSTEM_SECTIONS = {
    0: (1, 'system messages', 'GameClass+0x4cfe8 (GetSystemMessage)'),
    1: (None, 'not loaded by LoadMessageData', None),
    2: (1, 'device text, phone/tablet build', 'GameClass+0x4d000 when not Android TV'),
    3: (1, 'loaded to applet+0x40df8', 'applet+0x40df8'),
    4: (1, 'loaded to GameClass+0x1d610', 'GameClass+0x1d610'),
    5: (2, 'command names + descriptions', 'GameClass+0x2e248'),
    6: (2, 'item names + descriptions', 'GameClass+0x2e180'),
    7: (2, 'job names + descriptions', 'GameClass+0x4cfd0'),
    8: (2, 'magic names + descriptions', 'GameClass+0x2e1c8'),
    9: (2, 'ability names + descriptions', 'GameClass+0x2e270'),
    10: (1, 'loaded to GameClass+0x195e8', 'GameClass+0x195e8'),
    11: (1, 'scenario names', 'GameClass+0x195d0'),
    12: (1, 'monster names', 'GameClass+0x2e1a0'),
    13: ('u16', 'u16 pair table, phone/tablet build', 'GameClass+0x4d018/0x4d020 when not Android TV'),
    14: (None, 'not loaded by LoadMessageData', None),
    15: (1, 'music player titles', 'GameClass+0x78900'),
    16: (1, 'loaded to GameClass+0x19600', 'GameClass+0x19600'),
    17: (None, 'not loaded by LoadMessageData', None),
    18: ('u16', 'u16 pair table, Android TV build', 'GameClass+0x4d018/0x4d020 on Android TV'),
    19: (1, 'device text, Android TV build', 'GameClass+0x4d000 on Android TV'),
}


def read_table(b, at, per, nlang=12):
    """Read one record table. Returns (records, end offset). records[i][lang] = [str, ...]."""
    n = struct.unpack_from('>H', b, at)[0]
    p = at + 2
    recs = []
    for _ in range(n):
        rec = []
        for _l in range(nlang):
            ss = []
            for _s in range(per):
                ln = struct.unpack_from('>H', b, p)[0]
                raw = b[p + 2:p + 2 + ln]
                if b[p + 2 + ln] != 0:
                    raise ValueError('string at %d not terminated' % p)
                ss.append(raw.decode('utf-8'))
                p += ln + 3
            rec.append(ss)
        recs.append(rec)
    return recs, p


def read_u16_table(b, at):
    n = struct.unpack_from('>H', b, at)[0]
    vals = list(struct.unpack_from('>%dH' % (2 * n), b, at + 2))
    return [vals[i:i + 2] for i in range(0, 2 * n, 2)], at + 2 + 4 * n


def probe(b, at, end):
    """Find the strings-per-language value that lands exactly on `end`."""
    for per in (1, 2, 3, 4):
        try:
            _, e = read_table(b, at, per)
            if e == end:
                return per
        except (ValueError, UnicodeDecodeError, IndexError, struct.error):
            pass
    try:
        _, e = read_u16_table(b, at)
        if e == end:
            return 'u16'
    except struct.error:
        pass
    return None


def sections(b):
    n = struct.unpack_from('<I', b, 0)[0]
    offs = struct.unpack_from('<%dI' % (n + 1), b, 4)
    return n, offs


def file_bytes(source):
    """The bytes of a path, or ``source`` itself when it already is bytes."""
    if isinstance(source, (bytes, bytearray, memoryview)):
        return bytes(source)
    with open(source, 'rb') as f:
        return f.read()


def load(path):
    """Return a list of section dicts with layout, data and leftover bytes."""
    b = file_bytes(path)
    out = []
    if b[:4] == struct.pack('<I', 20):
        n, offs = sections(b)
        if offs[-1] != len(b):
            raise ValueError('last offset %d != size %d' % (offs[-1], len(b)))
        for i in range(n):
            at, end = offs[i], offs[i + 1]
            per, what, where = SYSTEM_SECTIONS.get(i, (None, '?', None))
            found = per or probe(b, at, end)
            if found == 'u16':
                data, e = read_u16_table(b, at)
            elif found:
                data, e = read_table(b, at, found)
            else:
                data, e = None, at
            out.append({'section': i, 'at': at, 'size': end - at, 'per': found, 'per_from': 'loader' if per else 'probe',
                        'what': what, 'runtime': where, 'count': len(data) if data is not None else None,
                        'left': end - e, 'data': data})
    else:
        data, e = read_table(b, 0, 2)
        out.append({'section': 0, 'at': 0, 'size': len(b), 'per': 2, 'per_from': 'loader',
                    'what': 'story messages (text, speaker)', 'runtime': 'GameClass+0x1e430 (ReadStoryMessageData)',
                    'count': len(data), 'left': len(b) - e, 'data': data})
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('file')
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--dump', type=int, metavar='SECTION')
    ap.add_argument('--lang', default='en')
    ap.add_argument('--limit', type=int, default=0)
    a = ap.parse_args()
    secs = load(a.file)
    bad = 0
    if a.check or a.dump is None:
        for s in secs:
            bad += s['left'] != 0
            print('%2d @%8d %8d B  per=%-4s (%s)  count=%-5s left=%d  %s' % (
                s['section'], s['at'], s['size'], s['per'], s['per_from'], s['count'], s['left'], s['what']))
    if a.dump is not None:
        s = secs[a.dump]
        li = LANGS.index(a.lang)
        for i, r in enumerate(s['data'] or []):
            if a.limit and i >= a.limit:
                break
            print(json.dumps({'index': i, a.lang: r if s['per'] == 'u16' else r[li]}, ensure_ascii=False))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
