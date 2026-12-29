#!/usr/bin/env python3
"""Final Fantasy IX, PlayStation: what a chocobo digs up on the world map: the 24 chocographs with their places and contents, the cracks in the mountains, the bubbles in the sea.

  python3 -B tools/ff9_chocobo.py DISC                            all of them
  python3 -B tools/ff9_chocobo.py DISC --check                    the five scripts of the world that hold them say the same
  python3 -B tools/ff9_chocobo.py DISC --map OUT.png              the places on the world from above

Nothing of this is a table: it stands in the scripts of the world as rows of assignments, which are read here from their commands; names and the ability a chocograph asks for come from its menu (folder 0, file 50).
Evidence: docs/games/ff9-psx-chocobo.md. Read-only.
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff9_field as F
import ff9_psx as X
import ff9_script as S
import ff9_tables as Q
import ff9_text as T
import ff9_world as W

SCRIPTS = 9000, 9003, 9005, 9007, 9008                                                                # the scripts of the world in which one can walk about
MENU, BASE, NEEDS = 50, 0x801EDF00, 0x801F96F4                                                        # the menu of the chocographs, where it is loaded, its row of abilities asked for
ABILITIES = 'none', 'shallow water', 'mountains', 'the sea', 'flying'
CHOSEN, CARD = 0xC6, 0x200                                                                            # the value of the world that says which one is looked for; things from here on are cards
SETS = re.compile(r'^(\S+ \S+ \S+) = (-?\d+)$')


def _choices(s):
    """Every command "choose by number": (entry, function, the words before it, {number: the words from there to the next jump away})."""
    for e, f, a, b in s.functions():
        row = list(s.function(a, b)); at = {c.at: i for i, c in enumerate(row)}
        for i, c in enumerate(row):
            if c.op in (6, 0x0B, 0x0D):
                out = {}
                for n, to in c.args[0]:
                    words = []
                    for d in row[at[to]:]:
                        if d.op in (1, 4): break
                        words.append(s.words(d))
                    out[n] = words
                yield e, f, s.words(row[i - 1]) if i else '', out


def _set(words): return {m.group(1): int(m.group(2)) for m in map(SETS.match, words) if m}


def _found(q):
    """Three things and a last one that may be a card, each with how many: four own bytes, four more behind them."""
    first = min((int(k.split()[2], 16) for k in q if k.startswith('own u8')), default=None)
    if first is None or 'own s16 %X' % (first + 3) not in q: return []
    return [(q['own u8 %X' % (first + i)] if i < 3 else q['own s16 %X' % (first + 3)], q['own u8 %X' % (first + 5 + i)]) for i in range(4)]


def dug(disc, script=9005):
    """({number: (x, z, how near for a call, how near to dig, things)}, {crack or bubble: things}) of a script of the world; things: [(number, how many)], none where the bird learns something or a field begins."""
    s = S.of(disc, S.WORLD, script); places, holds, more = {}, {}, {}
    for _e, _f, before, ways in _choices(s):
        if before == '<%s>' % S.S['system'][str(CHOSEN)] and len(ways) == 24:
            q = {n: _set(w) for n, w in ways.items()}
            if all(len([k for k in v if k.startswith('own s24')]) == 2 for v in q.values()):
                for n, v in q.items(): (x, z), (far, near) = [[v[k] for k in sorted(v) if k.startswith(kind)] for kind in ('own s24', 'own s16')]; places[n] = x, z, far, near
            else: holds = {n: _found(v) for n, v in q.items()}
        elif before == 'field u8 24' and any(_found(_set(w)) for w in ways.values()): more.update({n: _found(_set(w)) for n, w in ways.items() if any('saved bit' in t for t in w)})
    return {n: (*places[n], holds[n]) for n in sorted(places)}, dict(sorted(more.items()))


def spots(disc, script=9005):
    """{crack or bubble: marked tiles (x, y, mark)}: the functions of the world that name it, see `ff9_world.py`."""
    s = S.of(disc, S.WORLD, script); out = {}
    for e, f, a, b in s.functions():
        if f & 0x8000:
            for c in s.function(a, b):
                q = _set([s.words(c)]) if c.op == 5 else {}
                if 'field u8 24' in q: out.setdefault(q['field u8 24'], []).append((f >> 2 & 63, f >> 8 & 63, f & 3))
    return out


def names(disc):
    """The 24 names of the menu, and which ability each asks for."""
    b = disc.read(0, MENU); texts = next(t for n, _w, t in T.in_programs(disc) if n == MENU)
    return [' '.join(texts.plain(10 + i).split()) for i in range(24)], list(b[NEEDS - BASE:][:24])


def draw(disc, out, places):
    """The world from above, 16 dots a tile, with a square around the place of each chocograph."""
    w = W.World(disc); wide, high, b = W.paint(w, 16); b = bytearray(b)
    for n, (x, z, *_r) in places.items():
        cx, cy = x * 16 // 8192, -z * 16 // 8192
        for i in range(-4, 5):
            for j in range(-4, 5):
                if max(abs(i), abs(j)) >= 3 and 0 <= cx + i < wide and 0 <= cy + j < high: k = 4 * ((cy + j) * wide + cx + i); b[k:k + 3] = b'\xFF\x00\x00' if max(abs(i), abs(j)) == 3 else b'\xFF\xFF\xFF'
    F.png(out, wide, high, bytes(b))


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('disc'); A.add_argument('--check', action='store_true'); A.add_argument('--map'); a = A.parse_args(); d = X.Disc(a.disc)
    if a.check: all_ = [dug(d, n) for n in SCRIPTS]; print([(len(p), len(m), p == all_[0][0], m == all_[0][1]) for p, m in all_]); return
    t = Q.Tables(d); thing = lambda n: t.thing(n) if n < CARD else 'card: ' + CARDS[n - CARD]; CARDS = [' '.join(q.split()) for q in T.cards(d)]
    said = lambda row: ', '.join('%d %s' % (k, thing(n)) for n, k in row) or 'no things: the chocobo learns, or a field begins'
    p, m = dug(d); w = names(d); where = spots(d)
    for n, (x, z, far, near, row) in p.items(): print('%2d %-20s asks for %-14s at %7d, %7d (within %d; seen within %d): %s' % (n, w[0][n - 1], ABILITIES[w[1][n - 1]], x, z, near, far, said(row)))
    for n, row in m.items(): print('%s %d, tiles %s: %s' % ('crack ' if n < 6 else 'bubble', n, ' '.join('(%d, %d; mark %d)' % q for q in where.get(n, ())), said(row)))
    if a.map: draw(d, a.map, p)


if __name__ == '__main__': sys.exit(main())
