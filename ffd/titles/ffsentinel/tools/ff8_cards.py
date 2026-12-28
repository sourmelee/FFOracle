#!/usr/bin/env python3
"""Final Fantasy VIII, PlayStation: the game of cards (`root/23`, packed, loaded at 80098000): the 110 cards, the rules of a turn, how an opponent is dealt his hand, and the games the fields offer.

  python3 -B tools/ff8_cards.py DISC --check
  python3 -B tools/ff8_cards.py DISC --cards            # numbers, element, worth
  python3 -B tools/ff8_cards.py DISC --games            # who plays where: the seven values of command 13A
  python3 -B tools/ff8_cards.py DISC --bench [--cases 3000]     # turns beside the game's own routines on tools/r3000.py

`Board` is the game as rules that run: a card is laid (8009C890), then the turn is worked out (80099C78): Same (8009CB10), Plus (8009CD38) and the plain comparison (8009C9D4) once; when Same or Plus took hold, every card that was
turned in this turn compares again by the plain rule, as long as something turns (Combo).
"""
import argparse
import collections
import os
import random
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff8_field as F
import ff8_psx as X

BASE, CARDS, STEPS, DEPTHS, MINDS = 0x80098000, 0x801827E4, 0x80182D44, 0x80182D63, 0x80182DAC
RULES = {1: 'Open', 2: 'Same', 4: 'Plus', 8: 'Random', 16: 'Sudden Death', 64: 'Same Wall', 128: 'Elemental'}
UP, DOWN, LEFT, RIGHT = range(4)                                                     # the order of a card's numbers and of the steps from a square: across, down
WAYS = ((0, -1), (0, 1), (-1, 0), (1, 0)); A = 10                                    # 10 is shown as A
FIRST_RARE, NEVER = 77, 47                                                           # cards 77 on are single; 47 is never dealt to an opponent (8009F5F0)
ELEMENTS = {1: 'fire', 2: 'ice', 4: 'thunder', 8: 'earth', 16: 'poison', 32: 'wind', 64: 'water', 128: 'holy'}       # by the cards that have them: Ifrit 1, Shiva 2, Quezacotl 4 ...
GAME = 0x13A


def program(disc): return disc.unpacked('root/23')


def cards(disc):
    """[(up, down, left, right, element as a bit, worth, two zeros)] of the 110 cards; `root/16` (the menu of cards) holds the same table."""
    b = program(disc); return [tuple(b[CARDS - BASE + 8 * i:CARDS - BASE + 8 * i + 8]) for i in range(110)]


class Board:
    """Nine squares: `cell[y][x]` is None or [card, owner]; `ground[y][x]` the element of a square (a bit, 0 none)."""
    def __init__(self, cards, rules=0, ground=None): self.cards = cards; self.rules = rules; self.cell = [[None] * 3 for _ in range(3)]; self.ground = ground or [[0] * 3 for _ in range(3)]

    def more(self, x, y):
        """What the square adds to its card's numbers, with Elemental: 1 on its own element, -1 on another."""
        g = self.ground[y][x]; c = self.cell[y][x]; return 0 if not g or not c or not self.rules & 128 else 1 if self.cards[c[0]][4] & g else -1

    def around(self, x, y):
        for way, (dx, dy) in enumerate(WAYS):
            if 0 <= x + dx < 3 and 0 <= y + dy < 3: yield way, x + dx, y + dy, self.cell[y + dy][x + dx]

    def _plain(self, laid):
        """A neighbour of the other side turns when its number, with what its square adds, is lower. Order: squares row by row, each upward, downward, left, right."""
        turned = []
        for x, y in laid:
            card, owner = self.cell[y][x]
            for way, u, v, other in self.around(x, y):
                if other and other[1] != owner and self.cards[other[0]][way ^ 1] + self.more(u, v) < self.cards[card][way] + self.more(x, y): other[1] = owner; turned.append((u, v))
        return turned

    def _same(self, laid):
        """Two or more neighbours, of either side, with the number they touch (a wall counts as A with Same Wall): every neighbour of the other side whose number is not higher turns. The elements do not count."""
        turned = []
        for x, y in laid:
            card, owner = self.cell[y][x]; mine = self.cards[card]; there = {way: (u, v, c) for way, u, v, c in self.around(x, y)}
            if sum((there[way][2] is not None and self.cards[there[way][2][0]][way ^ 1] == mine[way]) if way in there else bool(self.rules & 64) and mine[way] == A for way in range(4)) < 2: continue
            for way, (u, v, other) in there.items():
                if other and other[1] != owner and self.cards[other[0]][way ^ 1] <= mine[way]: other[1] = owner; turned.append((u, v))
        return turned

    def _plus(self, laid):
        """Two or more neighbours whose number and the one it touches make the same sum: those turn. Of two sums as frequent the first counts; the elements and walls do not."""
        turned = []
        for x, y in laid:
            card, owner = self.cell[y][x]; sums = [(self.cards[card][way] + self.cards[c[0]][way ^ 1], u, v, c) for way, u, v, c in self.around(x, y) if c]; seen = collections.Counter(); best = 0; most = 0
            for s, *_r in sums:
                seen[s] += 1
                if seen[s] > most: most = seen[s]; best = s
            if most < 2: continue
            for s, u, v, other in sums:
                if s == best and other[1] != owner: other[1] = owner; turned.append((u, v))
        return turned

    def lay(self, card, owner, x, y):
        """Lays a card and works out the turn. Returns the rounds: [(what took hold, squares turned)]."""
        self.cell[y][x] = [card, owner]; laid = [(x, y)]; same = self._same(laid) if self.rules & 2 else []; plus = self._plus(laid) if self.rules & 4 else []; rounds = [(' and '.join(w for w, t in (('Same', same), ('Plus', plus)) if t) or 'plain', same + plus + self._plain(laid))]
        if not same and not plus: return rounds
        while rounds[-1][1]:
            laid = sorted(set(rounds[-1][1]), key=lambda p: (p[1], p[0])); turned = self._plain(laid)
            if not turned: break
            rounds.append(('Combo', turned))
        return rounds

    def count(self, hands=(0, 0)):
        """Cards of each side, with those still in the hands."""
        out = list(hands)
        for row in self.cell:
            for c in row:
                if c: out[c[1]] += 1
        return out


def deal(chance, opponent, where, rare=0, levels=0):
    """An opponent's five cards (8009F5F0). `where`: for each of the 33 rare cards the number of who has it; one of his own is taken when a chance of 0 to 99 is under `rare`, after the first under its half. The rest come from the levels whose
    bits are set (eleven cards each, 1 to 7; none set: level 1), no card twice and never card 47. `chance`: the program's generator, one number of 0 to 32,767 a call."""
    hand = []; share = rare
    if opponent:
        for k, who in enumerate(where):
            if who == opponent and chance() % 100 < share:
                hand.append(FIRST_RARE + k); share = rare >> 1
                if len(hand) == 5: return hand
    open_ = [11 * k for k in range(7) if (levels or 1) >> k & 1]
    while len(hand) < 5:
        a = chance(); card = open_[a % len(open_)] + chance() % 11
        if card != NEVER and card not in hand: hand.append(card)
    return hand


def games(disc):
    """[(field, {'opponent', 'rules', 'trade', 'rare', 'mind', 'depth', 'levels'})] of command 13A; None where the script gives no fixed number (the rules come from the kept numbers of a region)."""
    out = []
    for f in F.fields(disc):
        if f.empty or f.script is None: continue
        w = [F.decode(x) for x in f.script.words]
        for i in range(7, len(w)):
            if w[i][0] != GAME: continue
            put = [n if c == 7 else None for c, n in w[i - 7:i]]; out.append((f.number, dict(zip(('opponent', 'rules', 'trade', 'rare', 'depth', 'mind', 'levels'), put))))
    return out


# -- beside the game's own program ------------------------------------------------------------------------------------
class Bench:
    PLACE = 0x801F0000

    def __init__(self, disc):
        import r3000
        self.m = m = r3000.Machine(stack=0x801FF000); m.load(0x80010000, disc.program()); m.load(BASE, program(disc)); m.r[28] = 0x8005EC24

    def set(self, rules, ground):
        """A board of five by five: walls round the nine squares (mark 1), eight bytes a square: marks, card, its number in the hands, owner, element, what that adds."""
        b = bytearray(5 * 5 * 8)
        for y in range(5):
            for x in range(5):
                wall = x in (0, 4) or y in (0, 4); struct.pack_into('<H', b, 40 * y + 8 * x, 1 if wall else 0)
                if not wall: b[40 * y + 8 * x + 5] = ground[y - 1][x - 1]
        self.m.write(self.PLACE, bytes(b)); self.m.write(0x801A2C54, struct.pack('<I', rules))

    def lay(self, card, owner, x, y):
        m = self.m; m.call(0x8009C890, self.PLACE, card, owner, x, y); m.hooks[0x8009C0A0] = lambda _m: 0; r = m.call(0x8009CF5C, self.PLACE, 1); m.call(0x8009D058, self.PLACE); rounds = 0
        while r: r = m.call(0x8009CF5C, self.PLACE, r); m.call(0x8009D058, self.PLACE); rounds += 1
        return rounds

    def cells(self):
        b = self.m.bytes(self.PLACE, 200); return [[[b[40 * y + 8 * x + 2], b[40 * y + 8 * x + 4]] if b[40 * y + 8 * x] & 2 else None for x in (1, 2, 3)] for y in (1, 2, 3)]


def bench(disc, cases=3000, seed=8):
    """(games, turns, turns that differ, what took hold): whole games of nine cards by chance, with chance rules, each turn beside the routines."""
    B = Bench(disc); table = cards(disc); rng = random.Random(seed); c = collections.Counter(); bad = 0; turns = 0
    for _ in range(cases):
        rules = rng.choice((0, 2, 4, 6, 0x42, 0x46, 0x80, 0xC6, 0xC7, 0x82, 0x84)); ground = [[rng.choice((0, 0, 1 << rng.randrange(8))) for _x in range(3)] for _y in range(3)]; pool = rng.choice((range(110), range(11 * rng.randrange(1, 9)))); board = Board(table, rules, ground); B.set(rules, ground)
        places = [(x, y) for x in range(3) for y in range(3)]; rng.shuffle(places)
        for k, (x, y) in enumerate(places):
            card = rng.choice(pool); rounds = board.lay(card, k & 1, x, y); B.lay(card, k & 1, x, y); turns += 1; bad += board.cell != B.cells(); c.update(w for w, t in rounds if t)
            if bad and board.cell != B.cells(): return cases, turns, bad, dict(c), (rules, ground, board.cell, B.cells(), (card, k & 1, x, y))
    return cases, turns, bad, dict(c), None


def check(disc):
    c = collections.Counter(); bad = []; t = cards(disc); b = disc.read('root/16'); c['cards'] = len(t)
    if not all(all(1 <= v <= 10 for v in row[:4]) and row[6:] == (0, 0) for row in t): bad.append('a card has numbers outside 1 to 10')
    if bytes(v for row in t for v in row) not in b: bad.append('the menu of cards has another table')
    c['cards with an element'] = sum(bool(row[4]) for row in t); c['elements that are one bit'] = sum(bin(row[4]).count('1') == 1 for row in t if row[4])
    means = [sum(sum(row[:4]) for row in t[11 * k:11 * k + 11]) for k in range(10)]; c['levels whose numbers add up to more than the one before'] = sum(x < y for x, y in zip(means, means[1:])); g = games(disc); c['games in the fields'] = len(g); c['fields with a game'] = len({n for n, _v in g}); c['opponents'] = len({v['opponent'] for _n, v in g if v['opponent']})
    return c, bad


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('disc')
    for o in ('check', 'cards', 'games', 'bench'): ap.add_argument('--' + o, action='store_true')
    ap.add_argument('--cases', type=int, default=3000); a = ap.parse_args(); disc = X.Disc(a.disc)
    if a.check: c, bad = check(disc); print('ok' if not bad else 'NOT ok', dict(c)); [print('  ' + x) for x in bad]; sys.exit(bool(bad))
    if a.cards:
        import ff8_menu
        for i, (row, (name, *_r)) in enumerate(zip(cards(disc), ff8_menu.Menus(disc).cards())): print('%3d %-20s up %2d down %2d left %2d right %2d  %-8s worth %3d' % (i, name, *row[:4], ELEMENTS.get(row[4], '-' if not row[4] else row[4]), row[5]))
    if a.games:
        names = {f.number: f.name for f in F.fields(disc)}
        for n, v in games(disc): print('%-10s %s' % (names[n], ', '.join('%s %s' % (k, '?' if x is None else x) for k, x in v.items())))
    if a.bench: n, turns, bad, c, first = bench(disc, a.cases); print('%s %d games, %d turns, %d differ; %s' % ('BAD' if bad else 'ok', n, turns, bad, c)); first and print(first)


if __name__ == '__main__':
    try: main()
    except BrokenPipeError: os._exit(0)
