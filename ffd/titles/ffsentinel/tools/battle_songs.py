#!/usr/bin/env python3
"""Which song a battle of Final Fantasy VII, VIII or IX (PlayStation) is fought to, from what the games' own files say.

  python3 tools/battle_songs.py --ff7 DISC [DISC...] --ff8 DISC [DISC...] --ff9 DISC [DISC...]      # gathers and prints
  python3 tools/battle_songs.py ... --write                                                         # and puts it into data/battle_songs.json
  python3 tools/battle_songs.py --show ff8 164                                                      # what the kept table says

- VII: command F6 of a field names the song (by its place in the field's own list) for the battles that follow, command 70h begins a battle. A battle is given the song that stands before it in the same script.
- VIII: command 0CB of a field writes the song's number into 800781A3; 80038030 of the main program loads and begins that song when a battle begins, unless the battle's flags say that the music goes on (10h of
  80082C0A). Command 069 begins a battle.
- IX: the list of what a field may want (kind 14h) names each battle together with its song.

What no file names has the usual song: the one most of these orders give. A battle that several places begin to different songs has the one named most often. Read-only on the discs; the table holds numbers only.
"""
import argparse, collections, json, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'battle_songs.json')


def ff7(paths):
    """(songs ordered, {battle: {song: how often}}, {song: a file that holds it})"""
    import ff7_field as A
    orders, battles, held = collections.Counter(), collections.defaultdict(collections.Counter), {}; g = A.Game(*paths)
    for i in range(A.FIELDS):
        f = g.field(i)
        if f is None: continue
        try: b = bytes(f.part('script'))
        except (ValueError, KeyError, IndexError, struct.error): continue
        songs = [struct.unpack_from('<H', b, p + 4)[0] if b[p:p + 4] == b'AKAO' else None for p in f.song_places]
        for s in songs:
            if s is not None: held.setdefault(s, 'FIELD/%s.DAT' % f.name.upper())
        for who in range(len(f.people)):
            for x, y in f.scripts(who).values():
                now = None
                for _at, c, v in f.steps(x, y):
                    if c == 0xF6 and v and v[0] < len(songs): now = songs[v[0]]; orders[now] += 1
                    elif c == 0x70 and now is not None and not v[0]: battles[struct.unpack_from('<H', bytes(v), 1)[0]][now] += 1
    return orders, battles, held


def ff8(paths):
    import ff8_field as F, ff8_psx as X
    orders, battles, seen = collections.Counter(), collections.defaultdict(collections.Counter), set()
    for path in paths:
        for f in F.fields(X.Disc(path)):
            if not f.script or f.name in seen: continue
            seen.add(f.name); s = f.script; starts = sorted(set(s.starts)) + [len(s.words)]
            for a, b in zip(starts, starts[1:]):
                seg = [F.decode(w) for w in s.words[a:b]]; now = None
                for i, (c, _p) in enumerate(seg):
                    if c == 0xCB and i and seg[i - 1][0] == 7: now = seg[i - 1][1]; orders[now] += 1
                    elif c == 0x69 and now is not None and i > 1 and seg[i - 2][0] == 7: battles[seg[i - 2][1]][now] += 1
    return orders, battles, {}


def ff9(paths):
    import ff9_psx as X
    orders, battles, seen = collections.Counter(), collections.defaultdict(collections.Counter), set()
    for path in paths:
        d = X.Disc(path)
        for n in sorted(d.folders[4]):
            if n in seen: continue
            for q in X.needs(d.archive(4, n)):
                if (q.kind, q.with_kind) == (17, 7): seen.add(n); orders[q.with_number] += 1; battles[q.number][q.with_number] += 1
    return orders, battles, {}


def gather(name, paths):
    """{'usual': song, 'battles': {song: [battles]} without the usual one, 'files': {song: file} for VII}"""
    orders, battles, held = {'ff7': ff7, 'ff8': ff8, 'ff9': ff9}[name](paths); usual = orders.most_common(1)[0][0]; out = collections.defaultdict(list)
    for battle, songs in sorted(battles.items()):
        song = max(songs, key=lambda s: (songs[s], s != usual, -s))
        if song != usual: out[song].append(battle)
    got = {'usual': usual, 'orders': orders[usual], 'of': sum(orders.values()), 'battles': {str(s): b for s, b in sorted(out.items())}}
    if held: got['files'] = {str(s): held[s] for s in sorted({usual, *out})}
    return got


def table():
    with open(DATA, encoding='utf-8') as f: return json.load(f)


def song(name, battle):
    """The song of a battle: (its number, the file that holds it or None)."""
    t = table()[name]; n = next((int(s) for s, b in t['battles'].items() if battle in b), t['usual']); return n, t.get('files', {}).get(str(n))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A = ap.add_argument
    for g in ('ff7', 'ff8', 'ff9'): A('--' + g, nargs='+', metavar='DISC')
    A('--write', action='store_true'); A('--show', nargs=2, metavar=('GAME', 'BATTLE')); a = ap.parse_args()
    if a.show: print('battle %s of %s: song %s%s' % (a.show[1], a.show[0], *(lambda n, f: (n, ', in ' + f if f else ''))(*song(a.show[0], int(a.show[1]))))); return
    t = table() if os.path.exists(DATA) else {'about': 'Which song a battle is fought to: tools/battle_songs.py. usual: for every battle that is not listed; orders of of: how many of the orders found name it.'}
    for g in ('ff7', 'ff8', 'ff9'):
        if getattr(a, g):
            t[g] = got = gather(g, getattr(a, g)); print('%s: song %d (%d of %d orders); %s' % (g, got['usual'], got['orders'], got['of'], ', '.join('song %s: %d battles' % (s, len(b)) for s, b in got['battles'].items())))
    if a.write:
        with open(DATA, 'w', encoding='utf-8') as f: f.write(json.dumps(t, indent=1).replace('\n    ', ' ').replace('\n   ]', ']') + '\n')


if __name__ == '__main__': main()
