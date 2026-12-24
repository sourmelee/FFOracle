#!/usr/bin/env python3
"""Recover parts of a lost chapter of Final Fantasy Legends (i-mode): "Finale: Part 1" (scenario 11).

  python3 -B tools/dimensions_lost.py --sp ChapterGladiatorHall.sp --obb main.obb [--out local/finale1]

The phone kept one chapter at a time in the same 800,000 bytes. Gladiators' Hall is shorter than the chapter that was
there before, so the end of that chapter is still in the dump: its last map pack and its sound file whole, and the second
half of the map pack before them as a cut zip. This tool
  1. unpacks the two whole files (their CRC is in the zip),
  2. decodes the end of the cut one (tools/inflate_tail.py): bytes that point into the lost half stay open,
  3. fills these with the Android version: its map layers 0 and 1 hold the same cells with other numbers. The
     translation of the numbers is learned from maps that both versions have, and tested on the bytes that are known.
Bytes that stay open (parts of the event records) are written as 0.

A second chapter shows in the dialogue of Gladiators' Hall: its text table was written over an earlier one of "Finale: Part 2"
(scenario 12) in the developers' files, and the rest of that one was shipped with it (``old_messages``). Read-only on its inputs; keep the results out of the repository.
"""
import argparse, collections, os, re, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import dimensions, inflate_tail  # noqa: E402

SCENARIO = 11
SECOND = 12                    # "Finale: Part 2"
#: map numbers of the whole pack, in its order: the Android maps of the same size and song, and between 2642 and 2750 the only
#: three that are left there (2645, 2650, 2700: Android made them wider)
WHOLE = (2504, 2505, 2600, 2610, 2620, 2630, 2640, 2642, 2645, 2650, 2700, 2750, 2760, 9998, 10000)


def imode_layers(b, h):
    """(layer 0, layer 1) of a map record with both layers: 3 bytes a cell, 12 bits each."""
    p, n = 35 + b[34], h['width'] * h['height']
    cells = [int.from_bytes(b[p + 3 * i:p + 3 * i + 3], 'big') for i in range(n)]
    return [c & 4095 for c in cells], [c >> 12 for c in cells]


def android_layers(b):
    """The cells of the first two layers of an Android map record (little-endian, unlike all the rest of it), or None."""
    h = dimensions.android_map(b)
    if h['layers'] < 2:
        return None
    p = 4 + struct.calcsize('>BBhhhhI8B')
    heads, p, n, out = [b[p + 7 * i:p + 7 * i + 3] for i in range(h['layers'])], p + 7 * h['layers'], h['width'] * h['height'], []
    for tiles, attributes, second in heads[:2]:
        if not tiles:
            return None
        out.append(struct.unpack_from('<%dH' % n, b, p))
        p += n * (2 + bool(attributes) + bool(second))
    return out


def old_messages(chapter, obb):
    """({number: (text, speaker)}, older) of the earlier dialogue of "Finale: Part 2" behind the table of Gladiators' Hall.

    The table has no numbers; the Japanese texts of Android give the first one: most messages are the same at one distance.
    ``older``: the last messages of a still older state, which was longer."""
    _own, rest = dimensions.message_table(chapter.section(14))
    today, now = obb.messages(SECOND), {}
    for i, row in enumerate(today):
        if len(row[0]) > 8:
            now.setdefault(dimensions.squeeze(row[0]), i)

    def texts(p):
        out = []
        while p < len(rest) and p + 1 + rest[p] <= len(rest):
            out.append((p, rest[p + 1:p + 1 + rest[p]]))
            p += 1 + rest[p]
        return out, p
    votes = collections.Counter()
    for start in range(256):                                    # the first text is cut: try where the next one begins
        found = texts(start)[0]
        for k, (_p, raw) in enumerate(t for t in found if t[0] < 6000):
            i = now.get(dimensions.squeeze(raw.decode('cp932', 'replace')))
            if i is not None:
                votes[start, k % 2, i - k // 2] += 1
    (start, odd, first), _n = max(votes.items(), key=lambda x: (x[1], -x[0][0]))
    found = [raw for _p, raw in texts(start)[0]][odd:]
    messages = {}
    for k in range(0, len(found) - 1, 2):
        try:
            messages[first + k // 2] = found[k].decode('cp932'), found[k + 1].decode('cp932')
        except UnicodeDecodeError:
            if k > 40:                                          # the end of this state
                break
            messages.clear()                                    # still in the cut texts at the start
    first_good = min(n for n, m in messages.items() if n < len(today) and dimensions.squeeze(m[0]) == dimensions.squeeze(today[n][0]) != '')
    messages = {n: m for n, m in messages.items() if n >= first_good}
    older = next(([raw.decode('cp932', 'replace') for _p, raw in found] for start in range(len(rest) - 2200, len(rest))
                  for found, end in (texts(start),) if end == len(rest) and len(found) > 20), [])
    return messages, older


class Recovery:
    """What a scratchpad holds of the chapter before. Without ``obb`` only the whole files."""

    def __init__(self, chapter, obb=None):
        self.chapter, self.obb = chapter, obb
        whole = chapter.left_over()
        self.pack = next(b for _at, b in whole if struct.unpack_from('>I', b, 0)[0] != 16)
        self.sounds = next(b for _at, b in whole if struct.unpack_from('>I', b, 0)[0] == 16)
        rest = chapter.report['rest']
        self.cut = rest[:rest.index(b'PK\x01\x02')]
        self.cut_size = struct.unpack_from('<I', rest, len(self.cut) + 24)[0]
        self.bit, self.values = inflate_tail.tail(self.cut)
        self.records = {}                                       # Android map records of the scenario
        for name in obb.files if obb else ():
            m = re.fullmatch(r'mpk%d_(\d+)\.dat' % SCENARIO, name)
            if m:
                for number, at, size in dimensions.map_directory(obb.files['mpkh%d.dat' % SCENARIO])[int(m[1])]:
                    self.records[number] = obb.files[name][at:at + size]

    def maps(self):
        """{map number: record} of the whole pack and, when the Android archive was given, of the cut one."""
        out = {n: self.pack[at:at + size] for n, (at, size, _h) in zip(WHOLE, dimensions.map_pack(self.pack))}
        if self.records:
            for start, size, number, _same, _other in self.fill(self.translation()):
                out[number] = self.record(start, size)[0]
        return dict(sorted(out.items()))

    def translation(self, others=()):
        """[{Android cell: i-mode cell} per layer] for tile sets 17 and 23, from the whole pack and ``others``
        [(i-mode record, Android record)]."""
        learned = [collections.defaultdict(collections.Counter) for _ in range(2)]
        pairs = list(others)
        for at, size, h in dimensions.map_pack(self.pack):
            for a in self.records.values():
                k = dimensions.android_map(a)
                if (k['width'], k['height']) == (h['width'], h['height']):
                    pairs.append((self.pack[at:at + size], a))
        for i, a in pairs:
            h = dimensions.imode_map(i)
            if h['tilesets'] != [17, 23] or h['layer_flags'] & 3 != 3:
                continue
            for table, ours, theirs in zip(learned, imode_layers(i, h), android_layers(a) or ((), ())):
                for x, y in zip(theirs, ours):
                    table[x][y] += 1
        return [{x: c.most_common(1)[0][0] for x, c in t.items()} for t in learned]

    def fill(self, translation):
        """Fill the lost bytes; returns [(place, size, Android map, known cells that agree, that differ)]."""
        v = self.values
        name = 'アヴァロン'.encode('cp932')
        known = bytes(x if x >= 0 else 0 for x in v)
        starts = [m.start() - 35 for m in re.finditer(re.escape(name), known)] + [len(v)]
        votes, rows, taken = collections.defaultdict(collections.Counter), [], set()
        for start, end in zip(starts, starts[1:]):
            size = v[start + 9], v[start + 10]
            best = None
            for number, a in self.records.items():
                h = dimensions.android_map(a)
                layers = android_layers(a) if (h['width'], h['height']) == size and number not in taken else None
                if not layers:
                    continue
                p, same, other, open_ = start + 35 + v[start + 34], 0, 0, []
                for x, y in zip(*layers):
                    if x in translation[0] and y in translation[1]:
                        for k, byte in enumerate((translation[0][x] | translation[1][y] << 12).to_bytes(3, 'big')):
                            if v[p + k] >= 0:
                                same, other = same + (v[p + k] == byte), other + (v[p + k] != byte)
                            else:
                                open_.append((v[p + k], byte))
                    p += 3
                if best is None or same - other > best[1] - best[2]:
                    best = number, same, other, open_
            if best and best[2] < 0.1 * best[1]:
                taken.add(best[0])
                rows.append((start, end - start, best[0], best[1], best[2]))
                for lost, byte in best[3]:
                    votes[lost][byte] += 1
        self.solved = {lost: c.most_common(1)[0] + (sum(c.values()),) for lost, c in votes.items()}
        self.filled = [x if x >= 0 else self.solved[x][0] if x in self.solved else None for x in v]
        return rows

    def record(self, start, size):
        """(bytes, open places) of a filled map record; its header fields that stay open are the usual ones (black, both layers)."""
        b = list(self.filled[start:start + size])
        for k, usual in ((14, 0), (15, 0), (16, 0), (20, 0), (30, 0), (31, 0), (32, 0), (33, 3)):
            b[k] = usual if b[k] is None else b[k]
        return bytes(x or 0 for x in b), [k for k, x in enumerate(b) if x is None]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--sp', required=True)
    ap.add_argument('--obb', required=True)
    ap.add_argument('--out')
    o = ap.parse_args()
    r = Recovery(dimensions.Chapter(o.sp), dimensions.Android(o.obb))
    size_of = {n: '%d x %d' % (h['width'], h['height']) for n, h in ((n, dimensions.android_map(a)) for n, a in r.records.items())}
    print('whole map pack: %d bytes' % len(r.pack))
    for number, (at, size, h) in zip(WHOLE, dimensions.map_pack(r.pack)):
        print('  %6d %6d bytes  %3d x %-3d song %-3d tile sets %-9s map %d (%s on Android)  %s' % (at, size, h['width'], h['height'], h['bgm'], h['tilesets'],
              number, size_of[number], h['name'].replace('\n', ' ')))
    print('whole sound file: %d bytes, %d songs and sounds' % (len(r.sounds), len(dimensions.songs(r.sounds))))
    open_before = sum(x < 0 for x in r.values)
    print('cut map pack: the last %d of %d bytes decode; %d are copies of %d lost bytes' % (len(r.values), r.cut_size, open_before, len({x for x in r.values if x < 0})))
    rows = r.fill(r.translation())
    votes = [v for v in r.solved.values()]
    print('  %d lost bytes follow from the Android cells (%d of %d votes agree); %d bytes stay open' % (
        len(votes), sum(v[1] for v in votes), sum(v[2] for v in votes), sum(x is None for x in r.filled)))
    for start, size, number, same, other in rows:
        b, left = r.record(start, size)
        h = dimensions.imode_map(b)
        print('  %6d %6d bytes  %3d x %-3d song %-3d Android map %d: %d known cell bytes agree, %d differ; %d bytes open, all behind the cells: %s' % (
            start, size, h['width'], h['height'], h['bgm'], number, same, other, len(left), not any(35 + b[34] <= k < 35 + b[34] + 3 * h['width'] * h['height'] for k in left)))
    messages, older = old_messages(r.chapter, r.obb)
    now = r.obb.messages(SECOND)
    both = [(dimensions.squeeze(m[0]), dimensions.squeeze(now[n][0])) for n, m in messages.items() if m[0] or now[n][0]]
    print('earlier dialogue of "Finale: Part 2": messages %d to %d; of %d that hold text, %d are as on Android; behind them %d texts of a still older state' % (
        min(messages), max(messages), len(both), sum(a == b for a, b in both), len(older)))
    if o.out:
        os.makedirs(o.out, exist_ok=True)
        with open(os.path.join(o.out, 'finale2_messages.tsv'), 'w', encoding='utf-8') as fh:
            for n, (text, speaker) in sorted(messages.items()):
                fh.write('\t'.join((str(n), speaker, text.replace('\n', ' / '), now[n][0].replace('\n', ' / '))) + '\n')
        for name, b in (('maps_whole.bin', r.pack), ('snd.dat', r.sounds)):
            with open(os.path.join(o.out, name), 'wb') as fh:
                fh.write(b)
        for start, size, number, _same, _other in rows:
            with open(os.path.join(o.out, 'map%d.bin' % number), 'wb') as fh:
                fh.write(r.record(start, size)[0])


if __name__ == '__main__':
    main()
