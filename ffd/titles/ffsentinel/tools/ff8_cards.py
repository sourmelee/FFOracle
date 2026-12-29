#!/usr/bin/env python3
"""Final Fantasy VIII, PlayStation: the game of cards (`root/23`, packed, loaded at 80098000): the 110 cards, the rules of a turn, how an opponent is dealt his hand, and the games the fields offer.

  python3 -B tools/ff8_cards.py DISC --check
  python3 -B tools/ff8_cards.py DISC --cards            # numbers, element, worth
  python3 -B tools/ff8_cards.py DISC --games            # who plays where: the seven values of command 13A
  python3 -B tools/ff8_cards.py DISC --bench [--cases 3000]     # turns beside the game's own routines on tools/r3000.py
  python3 -B tools/ff8_cards.py DISC --bench-minds [--cases 40]  # the opponent's moves beside the program
  python3 -B tools/ff8_cards.py DISC --play 200 [--depth 5 --mind 0 --against 0]     # games of two minds: who wins how often

`Board` is the game as rules that run: a card is laid (8009C890), then the turn is worked out (80099C78): Same (8009CB10), Plus (8009CD38) and the plain comparison (8009C9D4) once; when Same or Plus took hold, every card that was
turned in this turn compares again by the plain rule, as long as something turns (Combo). `Mind` is how an opponent looks for his move, `takes` which cards change hands.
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


TRADES = 'none', 'One', 'Diff', 'Direct', 'All'


def takes(trade, cards, began, board, hands=((), ())):
    """Which cards change hands after a game (800A18D0, 800A0F0C, 800A1080): (winner 0, 1 or None, [(card, from side, to side)]). `began`: both hands as they were dealt; `hands`: what is still held. Who wins with One takes one card, with Diff as
    many as he has more than the other, with All five; the program takes for an opponent each time the card that is worth most, the first of several (a player chooses). Direct: everybody keeps the cards that lie there in his colour, whoever won."""
    own = board.count([sum(c is not None for c in h) for h in hands]); winner = None if own[0] == own[1] else int(own[1] > own[0])
    if trade == 3:
        left = [list(h) for h in began]; out = []
        for c, s in [(c, s) for s in (0, 1) for c in hands[s] if c is not None] + [tuple(q) for row in board.cell for q in row if q]:
            if c in left[s]: left[s].remove(c)
            else: out.append((c, s ^ 1, s))
        return winner, out
    if winner is None or not trade: return winner, []
    many = {1: 1, 2: 2 * own[winner] - 10, 4: 5}[trade]; there = list(began[winner ^ 1]); out = []
    for _ in range(min(5, many)): c = max(there, key=lambda c: cards[c][5]); there.remove(c); out.append((c, winner ^ 1, winner))
    return winner, out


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


# -- the opponent's thinking --------------------------------------------------------------------------------------------
NEAR = [[(way, x + dx + 3 * (y + dy) if 0 <= x + dx < 3 and 0 <= y + dy < 3 else None) for way, (dx, dy) in enumerate(WAYS)] for y in range(3) for x in range(3)]
KNOWS = 16                                                                           # in the value for the depth: he knows the other hand without Open, too


def depths(disc): b = program(disc); return [tuple(b[DEPTHS - BASE + 9 * i + 1:][:9]) for i in range(8)]     # by the squares still free, 1 to 9: how many turns he looks ahead
def minds(disc): b = program(disc); return [struct.unpack_from('<5i', b, MINDS - BASE + 20 * i) for i in range(8)]      # what counts, 4096 for one: a card on the table, its worth, chance, a turn of his own with Same or Plus, a card in his hand


def guess(chance, hand):
    """What he takes the other hand for when he does not see it (8009DECC): five cards, always, each of a level from the first up to that of his own card in the same place."""
    out = []
    for c in hand: a, b = chance(), chance(); out.append((a % (c // 11 + 1) * 11 + b % 11) & 255)
    return out


class Mind:
    """The search of 8009D72C: every card on every free square, turn about, `depth` turns deep. Two values come back from each line: what it is worth to him (8009D154), and the same times `mind[3]` for each turn of his own on the way with
    which Same or Plus took hold. He takes the best of the second, and thinks the other side takes the worst of the first for him. **He does not foresee a Combo**: the routine that hands the turned cards on (8009D058) is not called here.
    A line is left as soon as it is better for the side to move than what the line *before* it came to, not the best one, and that number is kept from one card to the next (`last`), so he can miss the best move."""
    def __init__(self, cards, rules, ground, mind, chance):
        self.numbers = [c[:4] for c in cards]; self.element = [c[4] for c in cards]; self.rules = rules; self.ground = [g for row in ground for g in row]; self.mind = mind; self.chance = chance; self.looked = 0
        self.worth = [int(c[5] * mind[1] / 200) >> 12 for c in cards]

    def lay(self, card, owner, turn, place, side):
        """`card`, `owner`, `turn` (what the square adds): three rows of nine, changed in place. True when Same or Plus turned a card."""
        N = self.numbers; card[place], owner[place] = turn; me = owner[place]; mine = N[card[place]]; there = [(way, k) for way, k in NEAR[place] if k is not None and card[k] >= 0]; g = self.ground[place]; more = side
        if g and self.rules & 128: more[place] = 1 if self.element[card[place]] & g else -1
        took = False
        if self.rules & 2 and sum((card[k] >= 0 and N[card[k]][way ^ 1] == mine[way]) if k is not None else bool(self.rules & 64) and mine[way] == A for way, k in NEAR[place]) > 1:
            for way, k in there:
                if owner[k] != me and N[card[k]][way ^ 1] <= mine[way]: owner[k] = me; took = True
        if self.rules & 4:
            seen = {}; best = most = 0
            for way, k in there:
                q = mine[way] + N[card[k]][way ^ 1]; seen[q] = seen.get(q, 0) + 1
                if seen[q] > most: most = seen[q]; best = q
            if most > 1:
                for way, k in there:
                    if owner[k] != me and mine[way] + N[card[k]][way ^ 1] == best: owner[k] = me; took = True
        m = more[place]
        for way, k in there:
            if owner[k] != me and N[card[k]][way ^ 1] + more[k] < mine[way] + m: owner[k] = me
        return took

    def value(self, card, owner):
        """8009D154: his cards on the table less the others, with their worth; the cards in his hand; chance."""
        table, _w, chance, _s, held = self.mind; me = self.me; v = 0
        for k in range(9):
            if card[k] >= 0: q = table + self.worth[card[k]]; v += q if owner[k] == me else -q
        for c in self.hands[me]:
            if c is not None: v += self.worth[c] * held >> 12
        return v + (self.chance() % (chance + 1) if chance else 0)

    def look(self, card, owner, more, side, depth, level=0):
        """The best of a level goes to `self.best[level]`: [worth with the factor, worth, x, y, place in the hand]."""
        me = side == self.me; hand = self.hands[side]; first = True; last = self.last[level]; stop = False
        for slot in range(5):
            c = hand[slot]
            if c is None: continue
            for k in range(9):
                if card[k] >= 0: continue
                self.looked += 1; a, b, d = card[:], owner[:], more[:]; took = self.lay(a, b, (c, side), k, d); times = self.mind[3] if took and me else 4096; hand[slot] = None
                if depth > 1: self.look(a, b, d, side ^ 1, depth - 1, level + 1); high, low = self.best[level + 1][:2]
                hand[slot] = c                                                                                   # back in the hand before the position is judged: the last card laid counts there as well
                if depth < 2: high = low = self.value(a, b)
                high = high * times >> 12; q = self.best[level]
                if first or (high > q[0] if me else low < q[1]): self.best[level] = [high, low, k % 3, k // 3, slot]; first = False
                if last is not None and (last < low if me else high < last): stop = True; break
            if stop: break
        self.last[level] = self.best[level][1] if me else self.best[level][0]

    def move(self, board, hands, side, depth):
        """(place in the hand, x, y) of the card he lays. `hands`: five places a side, None where a card is gone; `board` a `Board`."""
        self.me = side; self.hands = [list(h) for h in hands]; self.best = [[0, 0, 0, 0, 0] for _ in range(10)]; self.last = [None] * 10; cells = [c for row in board.cell for c in row]
        more = [board.more(k % 3, k // 3) for k in range(9)]; self.look([c[0] if c else -1 for c in cells], [c[1] if c else 0 for c in cells], more, side, depth); q = self.best[0]; return q[4], q[2], q[3]


def think(cards, tables, board, hands, side, value13a_depth, value13a_mind, chance, own):
    """An opponent's move by the values of command 13A. `tables`: (`depths`, `minds`); `own`: the five cards he began with."""
    free = sum(c is None for row in board.cell for c in row); depth = tables[0][value13a_depth & 7][free - 1]; hands = [list(h) for h in hands]
    if not board.rules & 1 and not value13a_depth & KNOWS: hands[side ^ 1] = guess(chance, own)
    return Mind(cards, board.rules, board.ground, tables[1][value13a_mind & 7], chance).move(board, hands, side, depth)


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

    def think(self, board, hands, side, depth, mind, numbers, elements=True):
        """The search itself: 8009D72C, called again until a whole look is done. `numbers`: what `chance` gives, one after the other."""
        m = self.m; TABLE, HANDS, LEVELS = 0x801D3398, 0x801D3570, 0x801D3460; self.set(board.rules, board.ground); at = bytearray(m.bytes(self.PLACE, 200)); w = lambda a, v: m.write(a, struct.pack('<I', v & 0xFFFFFFFF))
        for y in range(3):
            for x in range(3):
                c = board.cell[y][x]; o = 40 * (y + 1) + 8 * (x + 1)
                if c: at[o] |= 2; at[o + 2] = c[0]; at[o + 4] = c[1]; at[o + 6] = board.more(x, y) & 255
        m.write(TABLE, bytes(at)); m.write(HANDS, b''.join(struct.pack('<Bxxxi', 255 if c is None else c, 0) for h in hands for c in h)); w(0x801D35C0, side); w(0x801C2FD8, 0x801E0000)
        for a, v in zip((0x801D35C8, 0x801D35CC, 0x801D35D0, 0x801D35D4, 0x801D35D8), mind): w(a, v)
        for i, c in enumerate(cards_of(self)): w(0x801D35E0 + 4 * i, int(c[5] * mind[1] / 200) >> 12)
        for i in range(9): m.write(LEVELS + 24 * i, bytes((0, 0, 0, 1, 0, 0, 0, 0)) + bytes(16))
        m.hooks[0x80023D04] = lambda _m: numbers(); r = 3; n = 0
        while r in (2, 3):
            w(0x801D3538, 100); r = m.call(0x8009D72C, TABLE, side, LEVELS, depth); n += 1
            if n > 100000: raise ValueError('no end')
        x, y, slot = m.bytes(LEVELS + 4, 3); return slot, x, y

    def cells(self):
        b = self.m.bytes(self.PLACE, 200); return [[[b[40 * y + 8 * x + 2], b[40 * y + 8 * x + 4]] if b[40 * y + 8 * x] & 2 else None for x in (1, 2, 3)] for y in (1, 2, 3)]


def cards_of(b): return [tuple(b.m.bytes(CARDS + 8 * i, 8)) for i in range(110)]


def bench_minds(disc, cases=200, seed=5):
    """Whole games in which every card is laid by the search, chance rules and minds, beside the program: (moves, what differs)."""
    B = Bench(disc); table = cards(disc); rng = random.Random(seed); ds, ms = depths(disc), minds(disc); moves = 0; c = collections.Counter()
    for _ in range(cases):
        rules = rng.choice((0, 2, 4, 6, 0x42, 0x46, 0x80, 0xC6, 0xC7, 0x82, 0x84)); ground = [[rng.choice((0, 0, 1 << rng.randrange(8))) for _x in range(3)] for _y in range(3)]; board = Board(table, rules, ground); top = rng.choice((22, 55, 110))
        hands = [rng.sample(range(top), 5) for _ in (0, 1)]; row, mind = rng.randrange(8), rng.randrange(6); side = rng.randrange(2)
        for free in range(9, 0, -1):
            depth = ds[row][free - 1]
            if depth > 2 and rng.random() < .7: depth = 2                                                        # the deep looks take long here
            seed_ = rng.randrange(1 << 30); one, two = (random.Random(seed_) for _ in (0, 1)); mine = Mind(table, rules, ground, ms[mind], lambda: one.randrange(32768)).move(board, hands, side, depth)
            real = B.think(board, hands, side, depth, ms[mind], lambda: two.randrange(32768)); moves += 1; c['depth %d' % depth] += 1
            if mine != real: return moves, dict(c), (rules, ground, board.cell, hands, side, depth, mind, mine, real)
            slot, x, y = mine; board.lay(hands[side][slot], side, x, y); hands[side][slot] = None; side ^= 1
    return moves, dict(c), None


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
    ap.add_argument('--play', type=int); ap.add_argument('--depth', type=int, default=0); ap.add_argument('--mind', type=int, default=0); ap.add_argument('--against', type=int, default=0); ap.add_argument('--rules', type=lambda t: int(t, 0), default=1)
    for o in ('check', 'cards', 'games', 'bench', 'bench-minds'): ap.add_argument('--' + o, action='store_true')
    ap.add_argument('--cases', type=int, default=3000); a = ap.parse_args(); disc = X.Disc(a.disc)
    if a.check: c, bad = check(disc); print('ok' if not bad else 'NOT ok', dict(c)); [print('  ' + x) for x in bad]; sys.exit(bool(bad))
    if a.cards:
        import ff8_menu
        for i, (row, (name, *_r)) in enumerate(zip(cards(disc), ff8_menu.Menus(disc).cards())): print('%3d %-20s up %2d down %2d left %2d right %2d  %-8s worth %3d' % (i, name, *row[:4], ELEMENTS.get(row[4], '-' if not row[4] else row[4]), row[5]))
    if a.games:
        names = {f.number: f.name for f in F.fields(disc)}
        for n, v in games(disc): print('%-10s %s' % (names[n], ', '.join('%s %s' % (k, '?' if x is None else x) for k, x in v.items())))
    if a.bench_minds: n, c, first = bench_minds(disc, min(a.cases, 400)); print('%s %d moves %s' % ('BAD' if first else 'ok', n, c)); first and print(first)
    if a.play:
        r = random.Random(1); t = cards(disc); tables = depths(disc), minds(disc); won = collections.Counter()
        for n in range(a.play):
            hands = [r.sample(range(77), 5) for _ in (0, 1)]; own = [list(h) for h in hands]; b = Board(t, a.rules); side = n & 1
            for _ in range(9): slot, x, y = think(t, tables, b, hands, side, a.depth if side else a.against, a.mind, lambda: r.randrange(32768), own[side]); b.lay(hands[side][slot], side, x, y); hands[side][slot] = None; side ^= 1
            n = b.count([sum(c is not None for c in h) for h in hands]); won['depth row %d' % a.depth if n[1] > n[0] else 'depth row %d (the other)' % a.against if n[0] > n[1] else 'even'] += 1
        print(dict(won))
    if a.bench: n, turns, bad, c, first = bench(disc, a.cases); print('%s %d games, %d turns, %d differ; %s' % ('BAD' if bad else 'ok', n, turns, bad, c)); first and print(first)


if __name__ == '__main__':
    try: main()
    except BrokenPipeError: os._exit(0)
