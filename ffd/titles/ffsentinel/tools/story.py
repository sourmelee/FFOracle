#!/usr/bin/env python3
"""The points of a story in games that keep it in many marks: a list of named checkpoints, each one the scripts that have run by then, and what the marks are after them.

  python3 -B tools/story.py ff4 ROM --check            # every script of the list begins where its game lets it begin, with the marks the ones before it left
  python3 -B tools/story.py ff4 ROM --list             # the checkpoints: what each changes
  python3 -B tools/story.py ff4 ROM --map 36           # who stands on a map at which point
  python3 -B tools/story.py ff4 ROM --left             # scripts that change marks and are in no checkpoint (side paths, or a hole in the list)
  python3 -B tools/story.py ff4 ROM --save GAME.srm [--map 36]     # the marks of a saved game: how far it is, or who stands on a map there

The lists stand in data/story/GAME.json: a name of ours and numbers of scripts, in the order of the story; the order was written by hand, and `--check` is what holds it to the game. The marks come from running the scripts, nothing
is copied. A game is a class that says how its marks begin (`new`), what a script does to them (`run`), where a script begins (`places`) and who stands on a map (`stands`). Read-only; holds no word of a game.
"""
import argparse, copy, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)


class Story:
    """``points``: [(key, name)]; ``state(key)``: the marks at that point, `None` for the start."""
    GAME = ''; LIST = None

    def __init__(self, game):
        self.game = game; self._kept = {}
        with open(os.path.join(HERE, '..', 'data', 'story', (self.LIST or self.GAME) + '.json'), encoding='utf-8') as f: self.book = json.load(f)
        self.rows = self.book['points']; self.points = [(r['key'], r['name']) for r in self.rows]

    def state(self, key=None):
        if not self._kept:
            s = self.new()
            for r in self.rows:
                for script in r['run']: s = self.run(copy.deepcopy(s), script)
                self._kept[r['key']] = s
        return self._kept[key if key is not None else self.rows[0]['key']]

    def walk(self):
        """(checkpoint, script, the marks before it) of every script of the list."""
        s = self.new()
        for r in self.rows:
            for script in r['run']: yield r, script, s; s = self.run(copy.deepcopy(s), script)

    def check(self):
        """[(checkpoint, script, why it cannot begin there)]"""
        out = []; free = set(self.book.get('called', ()))
        for r, script, s in self.walk():
            if script in free: continue
            found = self.places(script); why = [self.stopped(s, p) for p in found]
            if not found: out.append((r['key'], script, 'nothing on a map begins it'))
            elif all(why): out.append((r['key'], script, '; '.join(sorted(set(why)))[:200]))
        return out

    def saves(self, b):
        """[(name, marks)] of the saved games in a battery's memory."""
        return []

    def nearest(self, s):
        """The checkpoint whose marks are most like those of a saved game: how far its story is."""
        def far(key): now = self.state(key); return sum(len(now[k] ^ s[k]) for k in now if isinstance(now[k], set))
        return min((key for key, _name in self.points), key=far)

    def left(self):
        done = {x for r in self.rows for x in r['run']}; return [n for n in self.scripts() if n not in done and self.touches(n)]


def on_card(b, name, size):
    """The files with this name (or its beginning) on a PlayStation memory card, whatever stands before the card in the file; a single file (header `SC`) is taken as it is."""
    if b[:2] == b'SC' and len(b) >= size: return [b[:size]]
    card = next((k for k in range(0, min(len(b), 0x2000), 0x40) if b[k:k + 2] == b'MC' and b[k + 0x80:k + 0x81] in (b'Q', b'\xa0')), None); out = []
    if card is None: return out
    for n in range(1, 16):
        at = card + 0x80 * n; next_, blocks = n, []
        if b[at] != 0x51 or not b[at + 10:at + 31].startswith(name): continue
        while next_ < 16 and len(blocks) < 15: blocks.append(next_); follow = int.from_bytes(b[card + 0x80 * next_ + 8:][:2], 'little'); next_ = follow + 1 if follow != 0xFFFF else 99      # the directory names the next block, counted from 0
        q = b''.join(b[card + 0x2000 * k:card + 0x2000 * k + 0x2000] for k in blocks)
        if len(q) >= size: out.append(q[:size])
    return out


class FF4(Story):
    """Final Fantasy IV, SNES: 256 flags (1280, begun from 12/F240) and 512 marks who is there (12E0, from 12/F200)."""
    GAME = 'ff4'

    def new(self):
        r = self.game; bits = lambda name, n: {i for i in range(n) if r.b[r.table(name)[0] + (i >> 3)] >> (i & 7) & 1}
        return {'flags': bits('event_flags', 256), 'people': bits('npc_flags', 512)}

    def steps(self, script):
        """The commands, with those of a repeated block as often as they count (once): a flag is on or off."""
        r = self.game
        def flat(raw):
            if raw[0] != 0xEB: yield raw; return
            q = 3
            while q < len(raw): n = r.command_length(raw, q); yield from flat(raw[q:q + n]); q += n
        for _p, raw in r.script_bytes(r.script_at(script))[0]: yield from flat(raw)

    def run(self, s, script):
        where = next((p[0] for p in self.places(script) if not self.stopped(s, p)), 0)
        for raw in self.steps(script):
            if raw[0] in (0xF2, 0xF3): (s['flags'].add if raw[0] == 0xF2 else s['flags'].discard)(raw[1])
            elif raw[0] == 0xFE: where = 0xFA - raw[1] if raw[1] >= 0xFB else raw[1] | (raw[4] & 0x80) << 1
            elif raw[0] in (0xF4, 0xF5): (s['people'].add if raw[0] == 0xF4 else s['people'].discard)(raw[1] + self.upper(where))
        return s
    def upper(self, m):
        """People count from 256 below the ground, on the Moon and on the maps whose header says so (00/F41C: byte 0FE5 or the number of the world). ``m``: a map, or -1, -2, -3 for the worlds."""
        return 256 if m > 255 or m < -1 or m >= 0 and self.game.map_info(m)['other_people'] else 0
    def touches(self, script): return any(raw[0] in (0xF2, 0xF3, 0xF4, 0xF5) for raw in self.steps(script))
    def scripts(self): return range(256)

    def holds(self, s, on, off): return all(f in s['flags'] for f in on) and not any(f in s['flags'] for f in off)

    def row(self, s, rows):
        """The script a list of conditions leads to with these marks: the first row that holds; the last one is taken in any case (00/F2A6)."""
        return next((script for on, off, script in rows if self.holds(s, on, off)), rows[-1][2] if rows else None)

    def places(self, script):
        """[(map, 'person' or 'point', its number, its rows)] from which a script can begin."""
        if not hasattr(self, '_places'):
            r = self.game; self._places = {}
            def put(m, kind, n, rows):
                for _on, _off, x in rows: self._places.setdefault(x, []).append((m, kind, n, rows))
            for w in range(3):
                for p in r.world_points(w):
                    if p['kind'] == 'event': put(-1 - w, 'point', p['event'], r.point(p['event']))
            for m in range(384):
                for p in r.points(m):
                    if p['kind'] == 'event': put(m, 'point', p['event'], r.point(p['event']))
                for p in r.people(m): put(m, 'person', p['person'], r.talk(p['person'])[0])
            for x, found in self._places.items(): self._places[x] = [p for k, p in enumerate(found) if p[:3] not in [q[:3] for q in found[:k]]]
        return self._places.get(script, [])

    def stopped(self, s, place, script=None):
        m, kind, n, rows = place
        if kind == 'person' and n not in s['people']: return 'person %d is not there' % n
        return ''

    def check(self):
        out = super().check(); free = set(self.book.get('called', ()))
        for r, script, s in self.walk():
            if script in free: continue
            found = [p for p in self.places(script) if not self.stopped(s, p)]
            if found and script not in [self.row(s, p[3]) for p in found]: out.append((r['key'], script, 'the marks lead to script %s instead' % sorted({self.row(s, p[3]) for p in found})))
        return out

    def stands(self, s, m): return [p['person'] in s['people'] for p in self.game.people(m)]

    def saves(self, b):
        """Four games of 800h bytes, a copy of 7E/1000 to 17FF; 7FE holds 1BE4 in one that is used, 7FC the sum of the words at 0, 1, 2 ... 7F9 with their carries (01/CC5F).
        A file of the PlayStation version on a memory card holds the same from 200h on; whether it keeps the sum is not read, so the mark alone counts there [MEDIUM]."""
        cards = [q[0x200:0x2200] for q in on_card(b, b'BASLUS-01360FF4', 0x4000)]
        if cards: return [(('' if len(cards) == 1 else 'file %d, ' % (i + 1)) + n, s) for i, q in enumerate(cards) for n, s in self._four(q, False)]
        return self._four(b, True)

    def _four(self, b, summed):
        out = []; bits = lambda q, at, n: {i for i in range(n) if q[at + (i >> 3)] >> (i & 7) & 1}
        for k in range(min(4, len(b) // 0x800)):
            q = b[0x800 * k:0x800 * k + 0x800]; a = c = 0
            if q[0x7FE:] != b'\xe4\x1b': continue
            for i in range(0x7FA): a += (q[i] | q[i + 1] << 8) + c; c = a >> 16; a &= 0xFFFF
            if summed and a != q[0x7FC] | q[0x7FD] << 8: continue
            m = q[0x702] + 256 * (q[0x701] > 0); t = int.from_bytes(q[0x6A4:0x6A7], 'little')
            out.append(('game %d, %d:%02d' % (k + 1, t // 3600, t // 60 % 60), {'flags': bits(q, 0x280, 256), 'people': bits(q, 0x2E0, 512), 'chests': bits(q, 0x2A0, 512), 'map': m}))
        return out


GAMES = {'ff4': FF4}


def open_game(name, path):
    if name == 'ff4': import ff4_rom; return FF4(ff4_rom.Rom(path))
    raise SystemExit('no story for ' + name)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A = ap.add_argument
    A('game', choices=tuple(GAMES)); A('rom'); A('--check', action='store_true'); A('--list', action='store_true'); A('--left', action='store_true'); A('--map', type=int); A('--save'); a = ap.parse_args(); t = open_game(a.game, a.rom)
    if a.check:
        bad = t.check(); print('%d checkpoints, %d scripts; %s' % (len(t.rows), sum(len(r['run']) for r in t.rows), 'each begins where the game lets it' if not bad else '%d do not begin:' % len(bad)))
        for b in bad: print('  %s: script %s: %s' % b)
    if a.left: print(*t.left())
    if a.save:
        with open(a.save, 'rb') as f: found = t.saves(f.read())
        for name, s in found: print(name + ': as far as "%s"' % dict(t.points)[t.nearest(s)] + ('; ' + ', '.join('%d %s' % (i, 'there' if x else '-') for i, x in enumerate(t.stands(s, a.map))) if a.map is not None else ''))
        if not found: print('no saved game in it')
        return
    before = None
    if a.list or a.map is not None:
        for key, name in t.points:
            s = t.state(key); d = lambda k: ' '.join(['+%d' % x for x in sorted(s[k] - before[k])] + ['-%d' % x for x in sorted(before[k] - s[k])]) if before else '%d on' % len(s[k])
            print('%-14s %-50s %s' % (key, name, ', '.join('%d %s' % (i, 'there' if x else '-') for i, x in enumerate(t.stands(s, a.map))) if a.map is not None else 'flags %s; people %s' % (d('flags') or '-', d('people') or '-'))); before = s


if __name__ == '__main__': main()
