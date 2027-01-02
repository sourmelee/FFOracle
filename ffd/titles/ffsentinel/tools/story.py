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


def bits(q, at, n):
    """The numbers of the bits that are set among the n from byte `at` on, the lowest bit of a byte first."""
    return {i for i in range(n) if q[at + (i >> 3)] >> (i & 7) & 1}


def words_sum(q, step=2, last=None):
    """The sum of the words at 0, `step`, ... of a copy of work RAM, each carry added to the next, as the cartridges check their battery."""
    a = c = 0
    for i in range(0, len(q) - 1 if last is None else last, step): a += (q[i] | q[i + 1] << 8) + c; c = a >> 16; a &= 0xFFFF
    return a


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
        r = self.game; return {'flags': bits(r.b, r.table('event_flags')[0], 256), 'people': bits(r.b, r.table('npc_flags')[0], 512)}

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
        out = []
        for k in range(min(4, len(b) // 0x800)):
            q = b[0x800 * k:0x800 * k + 0x800]
            if q[0x7FE:] != b'\xe4\x1b' or summed and words_sum(q, 1, 0x7FA) != q[0x7FC] | q[0x7FD] << 8: continue
            m = q[0x702] + 256 * (q[0x701] > 0); t = int.from_bytes(q[0x6A4:0x6A7], 'little')
            out.append(('game %d, %d:%02d' % (k + 1, t // 3600, t // 60 % 60), {'flags': bits(q, 0x280, 256), 'people': bits(q, 0x2E0, 512), 'chests': bits(q, 0x2A0, 512), 'map': m}))
        return out


class FF5(Story):
    """Final Fantasy V, Super Famicom, PlayStation and Advance: 512 flags (0A14, 0A34; none is set at the start) and a bit for each list of the people (0A54, begun from D8/E000): who has it stands there (C0/3FBF).
    Scripts are counted as in the cartridge; Advance has a table that gives its own numbers. ``game``: a `ff5_script.Script`."""
    GAME = 'ff5'; MOMENT = {*range(0x100, 0x110), *range(0x1F8, 0x200)}        # flags of the moment: what one has done on this map, that a scene plays; a list of checkpoints does not follow them
    BITS = {False: (0x18E000, 128), True: (0x141898, 144)}      # Advance: the same 128 bytes, found by them

    def new(self):
        at, n = self.BITS[self.game.r.gba]; return {'flags': set(), 'people': bits(self.game.r.b, at, 8 * n)}

    def steps(self, script, seen=()):
        """[(code of the cartridge, operands)], those of the scripts it calls (CD) or starts after a while (D1; a scene goes on in them) too. A question is answered with yes; Advance has the answer in a script of its own (72, 73), and what follows a battle that may be lost (A5)."""
        g = self.game; gba = g.r.gba
        for _p, c, _text, _links in g.event(g.own_event(script) if not seen else script):
            code, more = c[0], c[1:]
            if gba:
                o = g.ops.get(code); code = int(o['snes'], 16) if o and o.get('snes') and len(o['snes']) == 4 else None
                if c[0] in (0x44, 0x45, 0x46, 0x47): more = bytes([0xFE + (c[0] >> 1 & 1)])
            word = lambda k: more[k] | more[k + 1] << 8
            goes = [word(0)] if code == 0xCD else [word(1)] if code == 0xD1 else []
            if gba and c[0] in (0x72, 0x73, 0xA5): goes = [word(2)]
            if goes:
                for n in goes:
                    if n not in seen and len(seen) < 8: yield from self.steps(n, seen + (n,))
            elif code is not None: yield code, more

    def run(self, s, script):
        for code, more in self.steps(script):
            if code in (0xA2, 0xA3, 0xA4, 0xA5): (s['flags'].discard if code & 1 else s['flags'].add)(more[0] + 256 * (code > 0xA3))
            elif code in (0xCA, 0xCB): (s['people'].discard if code & 1 else s['people'].add)(more[0] | more[1] << 8)
        s['flags'] -= self.MOMENT; return s
    def touches(self, script): return any(code in (0xCA, 0xCB) or code in (0xA2, 0xA3, 0xA4, 0xA5) and more[0] + 256 * (code > 0xA3) not in self.MOMENT for code, more in self.steps(script))
    def scripts(self): return sorted(self._starts())

    def holds(self, s, conditions, loose=False):
        """Whether a row of a list holds; ``loose``: flags of the moment may be as they like. The way one looks and the button are taken as the row wants them; what asks for a number in memory is not known here and does not hold."""
        for c in conditions:
            if c[0] in (0xFE, 0xFD, 0xFC, 0xFB):
                if not (loose and c[1] + 256 * (c[0] < 0xFD) in self.MOMENT) and (c[1] + 256 * (c[0] < 0xFD) in s['flags']) != (c[0] in (0xFE, 0xFC)): return False
            elif c[0] not in (0xF7, 0xF6) and c[1:3] != b'\xda\x05': return False
        return True

    def row(self, s, rows): return next((e for c, e in rows if self.holds(s, c)), None)

    def _starts(self):
        if not hasattr(self, '_places'):
            g = self.game; self._places = {}; back = {g.own_event(i): i for i in range(1939, -1, -1)} if g.r.gba else None
            for m in range(g.maps - 1):
                o = g.objects(m)
                for kind in ('triggers', 'people'):
                    for q in o[kind]:
                        rows = [(c, back.get(e, -1) if back else e) for c, e in g.lists_of(q)[0]]
                        for _c, e in rows: self._places.setdefault(e, []).append((m, 'person' if kind == 'people' else 'square', q['list'], rows))
        return self._places
    def places(self, script): return self._starts().get(script, [])

    def stopped(self, s, place):
        m, kind, n, rows = place
        return 'person of list %d is not there' % n if kind == 'person' and n not in s['people'] else ''

    def check(self):
        out = super().check(); free = set(self.book.get('called', ()))
        for r, script, s in self.walk():
            if script in free: continue
            found = [p for p in self.places(script) if not self.stopped(s, p)]
            if found and not any(self.holds(s, c, True) for p in found for c, e in p[3] if e == script): out.append((r['key'], script, 'its row does not hold: ' + ' or '.join(sorted({', '.join(map(self.game.condition, c)) for p in found for c, e in p[3] if e == script}))[:160]))
        return out

    def stands(self, s, m): return [q['list'] in s['people'] for q in self.game.objects(m)['people']]

    def saves(self, b):
        """Super Famicom: four games of 700h bytes, the first 600h a copy of work RAM 0500 to 0AFF; 1FF8 + 2n holds E41B when game n is in use, 1FF0 + 2n the sum of its words (C2/F588). PlayStation: a file of the memory card holds the same from
        300h on [MEDIUM]. Advance: 60h + AB0h n: the sum of the u32 behind it, `GM`, the state in an order of its own (docs/games/ff5-gba.md) [MEDIUM: no real save seen]."""
        out = []; word = lambda q, at: q[at] | q[at + 1] << 8
        ram = lambda q: {'flags': bits(q, 0x514, 512), 'people': bits(q, 0x554, 1024), 'chests': bits(q, 0x4D4, 512), 'map': word(q, 0x5D6)}
        for i, q in enumerate(on_card(b, b'BASLUS-00879', 0x2000)): out.append(('file %d' % (i + 1), ram(q[0x300:0x900])))
        if out: return out
        if self.game.r.gba:
            for k in range(4):
                q = b[0x60 + 0xAB0 * k:0x60 + 0xAB0 * k + 0xA90]
                if len(q) < 0xA90 or q[4:6] not in (b'GM', b'MG') or sum(int.from_bytes(q[i:i + 4], 'little') for i in range(4, 0xA90, 4)) & 0xFFFFFFFF != int.from_bytes(q[:4], 'little'): continue
                s = q[8:]; out.append(('game %d' % (k + 1), {'flags': bits(s, 0x5AE, 512), 'people': bits(s, 0x5EE, 1152), 'chests': bits(s, 0x56E, 512), 'map': word(s, 0x688)}))
            return out
        for k in range(4 if len(b) >= 0x2000 else 0):
            q = b[0x700 * k:0x700 * k + 0x600]
            if b[0x1FF8 + 2 * k:0x1FFA + 2 * k] == b'\x1b\xe4' and words_sum(q) == word(b, 0x1FF0 + 2 * k): out.append(('game %d' % (k + 1), ram(q)))
        return out


def ff6(game):
    import ff6_story
    return ff6_story.FF6(game)


GAMES = {'ff4': FF4, 'ff5': FF5, 'ff6': ff6}


def open_game(name, path):
    if name == 'ff4': import ff4_rom; return FF4(ff4_rom.Rom(path))
    if name == 'ff5': import ff5_script; return FF5(ff5_script.Script(ff5_script.open_rom(path)))
    if name == 'ff6': import ff6_story; return ff6(ff6_story.open_script(path))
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
