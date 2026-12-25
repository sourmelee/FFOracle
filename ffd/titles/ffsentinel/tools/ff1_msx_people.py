#!/usr/bin/env python3
"""Final Fantasy, MSX2 (1989): what each person says and does, read from the routines of the owner's game disk.

  python3 -B tools/ff1_msx_people.py GAME.dsk --check                # what is read whole
  python3 -B tools/ff1_msx_people.py GAME.dsk --kind 01              # one kind in words
  python3 -B tools/ff1_msx_people.py GAME.dsk --all
  python3 -B tools/ff1_msx_people.py GAME.dsk --against FAMICOM.nes  # which kinds do something else there

The Famicom has 42 routines and four bytes a person. Here each of the 208 kinds has a routine of its own (SMAP.COM, list at 88F5) made
of a dozen different commands. They are walked, never run: the ways through one become rules in the form of tools/ff1_nes_people.py, so
that both can be asked the same. Evidence: docs/games/ff1-msx.md."""
import argparse, itertools, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff1_msx, ff1_nes, ff1_nes_media, ff1_nes_people
from ff1_msx import BOOK, at

K = BOOK['talk']; COUNT = ff1_nes_people.COUNT
#: byte of C200 to C2FF -> (what, number) as on the Famicom: H a byte of 6000, P whether a person is there, M whether their own matter is done
FLAGS = {at(a) + i: (what, at(n) + i) for a, count, what, n in K['flags'] for i in range(count)}
MAY = {at(a): v for a, v in K['values'].items()}                 # what a byte may hold besides 0 and 1
ROOM = 'room'                                                    # a free place for a weapon, asked like a byte
TURNED = {at(v) for v in K['turned']}                           # 0 and 1 the other way round: C2F2 is 1 when the canal is dug, 600C is 1 until then
BATTLE, MAP = at(K['battle']), at(K['map'])


def flag(byte, value):
    """A byte of the story in words, for a save."""
    what, n = FLAGS[byte]
    if what == 'M': return "person %02X's own matter is done" % n
    if what == 'P': return 'person %02X is %s' % (n, 'there' if value else 'away')
    if byte in TURNED: return 'the canal is dug'
    return ff1_nes_people.BYTES.get(n) or 'thing %d%s' % (n - 0x20, ', used' if byte == 0xC206 and value == 2 else '')


class People(ff1_nes_people.People):
    def __init__(self, rom): self.rom = rom; self.b = rom.disk.files[K['list'][0]]; self.base = at(BOOK['programs'][K['list'][0]]); self._rules = {}

    def routine(self, k): p = at(K['list'][1]) + 2 * k; return self.b[p] | self.b[p + 1] << 8

    def ways(self, k):
        """Every way through the routine of kind ``k``: ({byte: the values it has there}, line or None, [(what, number)])."""
        out = []; waiting = [(self.routine(k), {}, None, None, None, [])]; b = self.b
        while waiting:
            p, known, a, held, line, done = waiting.pop(); done = list(done); said = None
            while True:
                q = p - self.base; op = b[q]; n = b[q + 1]; word = n | b[q + 2] << 8
                if op == 0xC9: out.append((known, line, done)); break                                   # RET
                if op == 0x3A: held = word; p += 3                                                      # LD A,(word)
                elif op == 0x3E: a = n; held = None; p += 2                                             # LD A,n
                elif op == 0x06: said = n; p += 2                                                       # LD B,n
                elif op == 0x32: done.append((word, a)); p += 3                                         # LD (word),A
                elif op == 0xFE:                                                                        # CP n, and a jump or RET for "not the same"
                    then = b[q + 2]; may = known.get(held, MAY.get(held, [0, 1])); others = [v for v in may if v != n]
                    size = {0xC2: 5, 0x20: 4, 0xC0: 3}[then]; away = {0xC2: b[q + 3] | b[q + 4] << 8, 0x20: p + 4 + (b[q + 3] ^ 128) - 128, 0xC0: None}[then]
                    if others and away is None: out.append(({**known, held: others}, line, list(done)))
                    elif others: waiting.append((away, {**known, held: others}, a, held, line, list(done)))
                    if n not in may: break
                    known = {**known, held: [n]}; p += size
                elif op == 0xCD and word == at(K['says']): line = said; p += 3
                elif op == 0xCD: done += [(what, 0) for what in K['calls']['%04X' % word]]; p += 3
                elif op == 0x21 and word == at(K['weapon']['begins']):                                  # looks for a free place among the weapons of the four members
                    waiting.append((at(K['weapon']['none']), {**known, ROOM: [0]}, a, None, line, list(done))); p = at(K['weapon']['found'])
                    known = {**known, ROOM: [1]}; done.append(('weapon', b[p - self.base + 2] - 0x1B)); p += 3
                elif op == 0x21 and word == at(K['classes']['begins']): done.append(('classes', 0)); p = at(K['classes']['behind']); q = p - self.base; out.append((known, line, done)); break
                else: raise ValueError('%04X: %02X' % (p, op))
        return out

    @staticmethod
    def _condition(byte, values):
        if byte == ROOM: return 'room', 0, bool(values[0])
        what, n = FLAGS.get(byte, ('B', byte))
        if byte in MAY and 0 not in values and len(values) == 1: return ('M', 0x09, True) if values == [2] else ('H', 0x27, True)
        return what, n, (values != [0]) != (byte in TURNED)

    @staticmethod
    def _effects(done):
        out = []; way = False
        for what, n in done:
            if type(what) is str: out.append((what, n)); continue
            if what == BATTLE: out.append(('battle', n)); continue
            if what >> 8 != 0xC2 or MAP < what < MAP + 5: continue                                      # the picture is drawn anew; the place on the other map belongs to it
            if what == MAP: out.append(('map', n - 1)); continue
            kind, m = FLAGS.get(what, ('B', what))
            if what == 0xC206: out.append(('mark', 0x09) if n == 2 else ('+', 0x27))
            elif kind == 'H': out.append(('zero', m) if m == 0x0C else ('+' if n else '-', m))
            elif kind == 'M': out.append(('mark', m))
            else: out.append(('come' if n else 'leave', m) if kind == 'P' else ('byte', what))
        return out

    def own(self, k):
        """The ways as rules of the form of tools/ff1_nes_people.py, [(conditions, line, effects)]: those that end alike become one, the last, without conditions."""
        ends = {}
        for known, line, done in self.ways(k): ends.setdefault((line, tuple(self._effects(done))), []).append([self._condition(b, v) for b, v in known.items()])
        many = [e for e in ends if len(ends[e]) > 1]; order = [e for e in ends if e not in many[:1]] + many[:1]
        return [(c if e is not order[-1] else [], e[0], list(e[1])) for e in order for c in (ends[e] if e is not order[-1] else ends[e][:1])]

    def rules(self, k):
        """The rules of kind ``k``: in the shape of the Famicom routine that does the same in every state of the story, if one of the 42 does, else its own."""
        if k not in self._rules: found = self.like(k); self._rules[k] = found[2] if found else self.own(k)
        return self._rules[k]

    def like(self, k):
        """(routine of the Famicom, its row of four bytes, rules) that do what kind ``k`` does here, or None."""
        ways = self.ways(k); own = self.own(k); lines = {line for _c, line, _e in own if line is not None}; done = {w for *_x, e in own for w, _n in e}
        marks = {n - 0x20 if w == 'H' else n for c, _l, e in own for w, n, *_ in c + e if w in ('H', 'P', 'M', 'leave')} | {0}; others = {n for *_x, e in own for w, n in e if w in ('come', 'battle')}
        for routine, rules in sorted(ff1_nes_people.RULES.items(), key=lambda x: len(x[1])):          # the shortest that will do
            tests = ' '.join(c for c, *_x in rules); deeds = ' '.join(e for *_x, e in rules).replace('0C=0', 'zero'); refs = sorted({line for _c, line, _e in rules if type(line) is int})
            if not all({'map': 'way', '+': '+', '-': '-'}.get(w, w) in deeds for w in done) or not lines <= {at(line[5:]) for _c, line, _e in rules if type(line) is str} and not refs: continue
            for said in itertools.product(sorted(lines), repeat=len(refs)):
                for mark in sorted(m for m in marks if 0 <= m < 256) if '=' in tests + deeds else [0]:
                    for other in sorted(others) if 'come3' in deeds.split() or 'battle3' in deeds.split() else [None]:
                        row = [mark, 0, 0, 0]
                        for ref, line in zip(refs, said): row[ref] = line
                        if other is not None and 3 not in refs: row[3] = other
                        guess = Row(self.rom, routine, bytes(row)).rules(k)
                        for rules_ in (guess, [(c, line, [x for x in e if x[0] != 'jingle']) for c, line, e in guess]):       # four people give without a jingle
                            if not unlike(k, ways, rules_, self._effects, None): return routine, bytes(row), rules_
        return None


class Row(ff1_nes_people.People):
    """The Famicom's rules for one routine and one row."""
    def __init__(self, rom, routine, row): self.rom = rom; self._routine = routine; self._row = row

    def routine(self, k): return self._routine

    def row(self, k): return self._row


BACK = {v: k for k, v in FLAGS.items()}


def unlike(k, ours, theirs, effects, way):
    """The states of the story in which the ways ``ours`` of kind ``k`` and the rules ``theirs`` of the Famicom end in another way: [(bytes, there, here)]. ``way`` gives the map behind one of its
    ways; without it a way into any map is as good. States in which nobody of this kind is there to be asked are left out."""
    byte = lambda w, n: ROOM if w == 'room' else 0xC206 if (w, n) in (('H', 0x27), ('M', 0x09)) else BACK.get((w, n), (w, n)); out = []
    asked = sorted({b for known, _l, _d in ours for b in known} | {byte(w, n) for c, _l, _e in theirs for w, n, _want in c}, key=str)
    told = lambda e: ('map', way(e[1]) if way else 0) if e[0] == 'way' else ('map', e[1] if way else 0) if e[0] == 'map' else e
    for values in itertools.product(*(MAY.get(b, [0, 1]) for b in asked)):
        now = dict(zip(asked, values))
        if now.get(BACK.get(('P', k))) == 0 or k == 0x08 and now.get(0xC2F2): continue              # he of the canal leaves when it is dug
        def holds(c):
            w, n, want = c; b = byte(w, n)
            if b == 0xC206: return want == (now[b] == (1 if w == 'H' else 2))
            return want == (bool(now[b]) != (b in TURNED))
        line, done = next((l, d) for known, l, d in ours if all(now[b] in v for b, v in known.items())); _c, said, there = next(x for x in theirs if all(map(holds, x[0])))
        a = said, sorted(told(e) for e in there if e != ('-', 0x27)); b = line, sorted(told(e) for e in effects(done))      # the smith's metal: C206 becomes 2 in place of 0
        if a != b: out.append((dict(zip([('%04X' % x if type(x) is int else x) for x in asked], values)), a, b))
    return out


def against(r, o):
    """[(kind, [(bytes, there, here)])] beside the cartridge: every kind is asked with every state of the bytes that either looks at."""
    here, there = People(r), ff1_nes_people.People(o); ways = ff1_nes_media.Maps(o); found = ((k, unlike(k, here.ways(k), there.rules(k), here._effects, lambda n: ways.way(n)[0])) for k in range(COUNT))
    return [(k, d) for k, d in found if d]


def checks(g):
    out = [('kinds of people whose routine is walked to its end', 0, COUNT)]; good = 0; lines = set()
    for k in range(COUNT):
        try: w = g.ways(k); good += 1; lines |= {x[1] for x in w}
        except (KeyError, ValueError, IndexError): pass
    out[0] = (out[0][0], good, COUNT); out.append(("kinds that do in every state what one of the Famicom's 42 routines does, with other numbers: all but the smith", sum(g.like(k) is not None for k in range(COUNT)), COUNT - 1)); placed = {q['kind']: q['shown_by'] for m in g.rom.rows for q in m if q['shown_by']}
    out.append(('people who can be hidden, by a byte that the routines know as theirs', sum(FLAGS.get(0xC2D8 + n) == ('P', k) for k, n in placed.items()), 23)); return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); add = p.add_argument; add('disk'); add('--check', action='store_true'); add('--kind', type=lambda v: int(v, 16)); add('--all', action='store_true'); add('--against', metavar='FAMICOM'); a = p.parse_args()
    g = People(ff1_msx.Rom(a.disk)); bad = 0
    if a.check:
        for what, good, of in checks(g): bad += good != of; print('%s  %s of %s  %s' % ('ok  ' if good == of else 'open', good, of, what))
    for k in range(COUNT) if a.all else [] if a.kind is None else [a.kind]: print('%02X' % k, *g.words(k), sep='\n   ')
    if a.against:
        for k, d in against(g.rom, ff1_nes.Rom(a.against)): print('%02X' % k, *d[:4], '... %d' % len(d) if len(d) > 4 else '', sep='\n   ')
    return 1 if bad else 0


if __name__ == '__main__': sys.exit(main())
