#!/usr/bin/env python3
"""Final Fantasy IX, PlayStation: the game of cards (Tetra Master): the hundred cards, what the 128 opponents hold, and the rules, played.

  python3 -B tools/ff9_cards.py DISC                       the cards, the hands of the opponents, where they stand
  python3 -B tools/ff9_cards.py DISC --opponent 93         one of them: his cards with their chances, how well he plays
  python3 -B tools/ff9_cards.py DISC --play 93 [--games 200] [--seed 1]    he plays against another player of his kind; who wins
  python3 -B tools/ff9_cards.py DISC --bench [500]         the rules beside the program: cards made, hands, blocks, powers, what he lays, what follows, points
  python3 -B tools/ff9_cards.py DISC --pictures FOLDER     the pictures of the cards (not for the repository)

Evidence: docs/games/ff9-psx-cards.md. The rules use the console's own dice, `Dice`, so a game can be played again.
"""
import argparse
import collections
import os
import random
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff9_psx as X
import ff9_script as S

FILE = 1, 1100                                                                                          # places and lengths in sectors, eight bytes a part
PICTURES, CARDS, HANDS, OPPONENTS = 0, 1, 2, 3                                                          # parts of it
PLAY = 0xAE                                                                                             # the command that begins a game
KINDS = 'PMXA'                                                                                          # physical, magic, flexible, assault
WAYS = (0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1)                             # an arrow's bit: up, then round with the clock
ARROWS = (1, 8, 25, 31, 18, 9, 5, 2, 1)                                                                 # chances in a hundred of 0 to 8 arrows; 800A8D74, main program 80062830
SHARES = (20, 40, 60, 80, 100, 120, 140, 160, 180, 200, 220, 240, 252, 254, 255)                        # of 256: up to which each of a hand's sixteen cards comes; 800AEBB4
BLOCKS = (3, 4, 5, 5, 10, 70, 3)                                                                        # chances in a hundred of 0 to 6 blocks; 800B0618
SURE = 29, 63, 93, 101                                                                                  # in a hundred: how often an opponent of each skill thinks at all
RANKS = (0, 300, 400, 500, 600, 700, 800, 900, 1000, 1100, 1200, 1250, 1300, 1320, 1330, 1340, 1350, 1360, 1370, 1380, 1390, 1400, 1420, 1470, 1510, 1550, 1600, 1650, 1680, 1690, 1698, 1700)      # points from which each title of a collector counts; menu 0/54, 801F3128
FREE, BLOCK = 'free', 'block'
NONE = -0x7FFF


class Dice:
    """The console's rand()."""
    def __init__(self, seed=0): self.x = seed; self.thrown = 0
    def __call__(self): self.x = self.x * 0x41C64E6D + 0x3039 & 0xFFFFFFFF; self.thrown += 1; return self.x >> 16 & 0x7FFF


class Card:
    """`number`, `arrows` (bits as in `WAYS`), `attack`, `kind`, `guard`, `ward`: the last two against physical and against magic."""
    __slots__ = 'number', 'arrows', 'attack', 'kind', 'guard', 'ward', 'owner', 'at'
    def __init__(self, number=0, arrows=0, attack=0, kind=0, guard=0, ward=0, owner=0): self.number, self.arrows, self.attack, self.kind, self.guard, self.ward, self.owner = number, arrows, attack, kind, guard, ward, owner; self.at = None
    def values(self): return self.number, self.arrows, self.attack, self.kind, self.guard, self.ward
    def __repr__(self): return '%d %X%s%X%X %s' % (self.number, self.attack >> 4, KINDS[self.kind], self.guard >> 4, self.ward >> 4, format(self.arrows, '08b'))


class Data:
    def __init__(self, disc):
        b = disc.read(*FILE); self.b = b; places = []
        for i in range(12): at, size = struct.unpack_from('<II', b, 8 * i); places.append((at * X.SECTOR, size * X.SECTOR))
        self.places = places; q = b[places[CARDS][0]:]; self.cards = [tuple(q[5 * i:5 * i + 5]) for i in range(100)]             # attack at best, kind, guard, ward, points for having it
        q = b[places[HANDS][0]:]; self.hands = [tuple(q[16 * i:16 * i + 16]) for i in range(64)]
        q = b[places[OPPONENTS][0]:]; self.opponents = [tuple(q[2 * i:2 * i + 2]) for i in range(256)]                           # (hand, skill)

    def picture(self, n): at = self.places[PICTURES][0] + 0xA80 * n; return self.b[at:at + 0xA80]

    # -- cards and hands ---------------------------------------------------------------------------------------------------------------------
    def make(self, number, dice):
        """A card as one finds it, 800AF3E8 and 80062830: each value between the half of its best and just below it."""
        best = self.cards[number]; c = Card(number)
        for name, v in zip(('attack', 'guard', 'ward'), (best[0], best[2], best[3])): half = v >> 1; setattr(c, name, half + dice() % half if half else 0)
        k = dice() % 100; many = next(i for i in range(9) if k < sum(ARROWS[:i + 1]))
        while bin(c.arrows).count('1') < many: c.arrows |= 1 << (dice() & 7)
        c.kind = best[1]
        if not dice() & 127: c.kind = 2
        return c

    def hand(self, opponent, dice):
        """The five cards of an opponent, 800AEBB4; before them the program throws which of them would be the one he won last."""
        cards = self.hands[self.opponents[opponent][0]]; dice() % 5; out = []
        for _ in range(5): k = dice() & 255; c = self.make(cards[next((i for i, v in enumerate(SHARES) if k < v), 15)], dice); c.owner = 1; out.append(c)
        return out

    def chances(self, opponent):
        """{card: chance in 256 for each place of the hand}."""
        out = collections.Counter(); low = 0
        for n, high in zip(self.hands[self.opponents[opponent][0]], SHARES + (256,)): out[n] += high - low; low = high
        return dict(out)

    def grown(self, card, dice):
        """What a won game does to each of one's five cards, 800AF388: one of the three values rises by 1 up to the best."""
        name, k = (('attack', 0), ('guard', 2), ('ward', 3))[dice() % 3]
        if getattr(card, name) != self.cards[card.number][k]: setattr(card, name, getattr(card, name) + 1)


# -- the game --------------------------------------------------------------------------------------------------------------------------------
def powers(by, on):
    """(what the attacker throws with, what the defender throws with), 800AC4C8."""
    if by.kind == 0: a, d = by.attack, on.guard
    elif by.kind == 1: a, d = by.attack, on.ward
    elif by.kind == 2: a, d = by.attack, min(on.guard, on.ward)
    else: a, d = max(by.attack, by.guard, by.ward), min(on.attack, on.guard, on.ward)
    return a or 1, d or 1


class Game:
    """The table: `cells[x, y]` a card, `FREE` or `BLOCK`; `cards` one's five, then his five. Player 0 is oneself."""
    def __init__(self, mine, his, dice, blocks=True):
        self.dice = dice; self.cards = list(mine) + list(his); self.cells = {(x, y): FREE for x in range(4) for y in range(4)}
        for i, c in enumerate(self.cards): c.owner = int(i >= 5); c.at = None
        if blocks: self.block()

    def block(self):
        k = self.dice() % 100; many = next(i for i in range(7) if k < sum(BLOCKS[:i + 1]))
        for _ in range(many):
            while True:
                at = self.dice() & 3, self.dice() & 3
                if self.cells[at] is FREE: break
            self.cells[at] = BLOCK; self.dice()                                                         # the last throw picks its picture

    def held(self, who): return [c for c in self.cards if c.owner == who and c.at is None]
    def count(self, who): return sum(c.owner == who for c in self.cards)

    def beside(self, x, y, arrows, who):
        """[(way, card of the other player an arrow points at, whether it points back)]."""
        out = []
        for i, (dx, dy) in enumerate(WAYS):
            c = self.cells.get((x + dx, y + dy)) if arrows >> i & 1 else None
            if isinstance(c, Card) and c.owner != who: out.append((i, c, bool(c.arrows >> (i + 4 & 7) & 1)))
        return out

    def look(self, x, y, card, who):
        """800B0EB8: minus the number of battles, or the number of cards one would turn."""
        q = self.beside(x, y, card.arrows, who); fights = sum(back for _i, _c, back in q); return -fights if fights else len(q)

    def fight(self, by, on):
        """800AC060: each throws below his power; the attacker wins when his number is higher. Then the winner may change his kind."""
        a, d = powers(by, on); a, d = self.dice() % a, self.dice() % d; won = d < a; best = by if won else on
        if best.kind < 2:
            if not self.dice() & 63: best.kind = 2
        elif best.kind == 2 and not self.dice() & 127: best.kind = 3
        return won, a, d

    def lay(self, card, x, y, choose=None):
        """A card is laid; what follows, as a list of words. `choose(cards)` picks whom to fight first when there are several (oneself); without it the program's way for the opponent: the last one round the clock."""
        who = card.owner; card.at = x, y; self.cells[x, y] = card; told = []
        while True:                                                                                     # 800ABEC4
            q = self.beside(x, y, card.arrows, who); fights = [c for _i, c, back in q if back]
            if not fights:
                for _i, c, _b in q: c.owner = who; told.append(('turned', c))
                return told
            on = choose(fights) if choose and len(fights) > 1 else fights[-1]; won, a, d = self.fight(card, on); lost, winner = (on, who) if won else (card, 1 - who); lost.owner = winner; told.append(('won' if won else 'lost', on, a, d))
            for _i, c, _b in self.beside(*lost.at, lost.arrows, winner): c.owner = winner; told.append(('swept', c))      # whatever the beaten card points at goes with it
            if not won: return told

    def think(self, skill, who=1):
        """What an opponent lays, 800B08CC: (which of his cards in the hand, x, y)."""
        mine, others, dice = self.count(who), self.count(1 - who), self.dice; turn, fight = (64, 1) if mine == others else (1, 5) if mine < others else (67, 1)
        if skill < 3 and dice() % 100 >= SURE[skill]: turn = fight = 0
        hand = self.held(who); worth = []; best = NONE; same = 0
        for card in hand:
            for x in range(4):
                for y in range(4):
                    v = NONE
                    if self.cells[x, y] is FREE:
                        n = self.look(x, y, card, who); v = n * turn if n > 0 else 0
                        if n < 0:
                            a, d = powers(card, next(c for _i, c, back in self.beside(x, y, card.arrows, who) if back)); part = 100 * a // (a + d); v = part * fight
                            if skill == 3: fight = 1; v = part - 100 if part < 60 else 145 - part
                    worth.append(v)
                    if v == best: same += 1
                    if v > best: best = v; same = 1
        best = NONE; out = 0, 0, 0
        for i, v in enumerate(worth):
            if v > best or v == best and dice() % 1000 < 1000 // same: best = v; out = i // 16, i // 4 % 4, i % 4
        return out


def points(data, owned):
    """What a collection is worth, 801F2138 of the menu of cards: ten for each different card, nothing, nothing, one or two for the kind of every card, five for each different set of arrows."""
    return sum(data.cards[n][4] for n in {c.number for c in owned}) + sum((0, 0, 1, 2)[c.kind] for c in owned) + 5 * len({c.arrows for c in owned})


def title(n):
    """The number of a collector's title, 801F1C88. With all 1,700 points the program goes one too far: 32, which is no title but the menu's next text."""
    return next((i - 1 for i in range(1, 32) if n < RANKS[i]), 32)


def play(data, mine, opponent, dice, skill=3, begins=None):
    """A game between `mine`, laid by the same way of thinking, and an opponent: (who won or None, his cards, one's cards at the end)."""
    g = Game(mine, data.hand(opponent, dice), dice); who = int(not dice() & 1) if begins is None else begins
    while g.held(0) or g.held(1):
        if g.held(who): i, x, y = g.think(data.opponents[opponent][1] if who else skill, who); g.lay(g.held(who)[i], x, y)
        who = 1 - who
    a, b = g.count(0), g.count(1); return (0 if a > b else 1 if b > a else None), a, g


# -- beside the program ----------------------------------------------------------------------------------------------------------------------
class Bench:
    """The program of the card game (folder 0, file 13) with a table made up. The console's rand() is stood in for by `Dice`."""
    GAME, STACKED = 0x80180000, 0x80103800

    def __init__(self, disc, data):
        from r3000 import Machine
        m = self.m = Machine(); m.load(0x80010000, disc.program()); m.load(0x800A7000, disc.read(0, 13)); m.r[28] = 0x80070514; self.data = data; self.dice = Dice()
        m.hooks[0x80062B3C] = lambda m: self.dice(); m.hooks[0x800B01E8] = lambda m: 0; m.hooks[0x800ABEC4] = lambda m: 0; m.hooks[0x80015C38] = lambda m: 0
        m.write(0x80103800, b''.join(bytes(c) for c in data.cards)); m.write(0x80103C00, b''.join(bytes(h) for h in data.hands)); m.write(0x80104000, b''.join(bytes(q) for q in data.opponents)); self.w = lambda a, v: m._put(a, 4, v & 0xFFFFFFFF)
        self.w(0x800B3CE8, 4); self.empty()                                                              # a place beside the table is no card

    def empty(self):
        self.m.write(self.GAME, bytes(0x800))
        for i, v in enumerate(ARROWS): self.w(self.GAME + 0x4C8 + 4 * i, v)
        for i in range(16): self.w(self.GAME + 0x268 + 8 * i, 1)

    def card(self, i): return tuple(self.m.bytes(self.GAME + 0x10 + 0x3C * i, 6))

    def put(self, game, skill=0):
        self.empty(); self.w(self.GAME + 0x44C, skill)
        for i, c in enumerate(game.cards): a = self.GAME + 0x10 + 0x3C * i; self.m.write(a, bytes(c.values())); self.w(a + 0x14, c.owner); self.w(a + 0x18, c.at is not None)
        for (x, y), c in game.cells.items():
            a = self.GAME + 0x268 + 0x20 * y + 8 * x; self.w(a, 1 if c is FREE else 2 if c is BLOCK else 0); self.w(a + 4, self.GAME + 0x10 + 0x3C * game.cards.index(c) if isinstance(c, Card) else 0)


    def follow(self, who, x, y):
        """What follows a laid card: the program's own steps one frame after the other, until the turn passes on; the frames."""
        m, G = self.m, self.GAME; self.w(G + 0x434, who); self.w(G + 0x438, 1); self.w(G + 0x424, x); self.w(G + 0x428, y); keep = m.hooks.pop(0x800ABEC4)
        for a in (0x80063A74, 0x80050CF8, 0x8002420C): m.hooks[a] = lambda m: 0
        try:
            m.call(0x800ABEC4, G)
            for n in range(2000):
                step = m._get(G, 4)
                if step == 8: return n
                if step == 0x1D: m.call(0x800ACF8C, G)
                elif step in (9, 10): m.call(0x800AC5AC if step == 9 else 0x800AC624, G)
                elif step in (5, 7): m.call(0x800AC708 if step == 5 else 0x800AC060, 0x801A0000, 0x801A8000, G)
                else: raise ValueError('step %d' % step)
                self.w(G + 0x2E8, m._get(G + 0x2E8, 4) + 1)
            raise ValueError('it does not end')
        finally: m.hooks[0x800ABEC4] = keep


def compare(disc, cases, seed=9):
    """({what: first difference}, how many cases ran of each)."""
    data = Data(disc); T = Bench(disc, data); m = T.m; rng = random.Random(seed); bad = {}; done = collections.Counter(); G = T.GAME

    def same(what, a, b, more=None):
        done[what] += 1
        if a != b: bad.setdefault(what, (a, b, more))
    for _ in range(cases):
        s = rng.getrandbits(32); n = rng.randrange(100); T.dice = Dice(s); d = Dice(s); m.call(0x800AF3E8, G, G + 0x10, n, 1); same('a card', T.card(0), data.make(n, d).values(), n); same('a card, throws', T.dice.thrown, d.thrown)
        o = rng.randrange(128); T.empty(); T.w(G + 0x448, data.opponents[o][0]); T.dice = Dice(s); d = Dice(s); m.call(0x800AEBB4, G); same('a hand', [T.card(5 + i) for i in range(5)], [c.values() for c in data.hand(o, d)], o)
        T.empty(); T.dice = Dice(s); d = Dice(s); m.call(0x800B0618, G); g = Game([], [], d); same('blocks', {(x, y) for x in range(4) for y in range(4) if m._get(G + 0x268 + 0x20 * y + 8 * x, 4) == 2}, {q for q, c in g.cells.items() if c is BLOCK})
        g = Game([data.make(rng.randrange(100), rng_dice(rng)) for _ in range(5)], [data.make(rng.randrange(100), rng_dice(rng)) for _ in range(5)], rng_dice(rng))
        for c in g.cards: c.arrows = rng.getrandbits(8) | rng.getrandbits(8) if rng.random() < .7 else c.arrows; c.kind = rng.randrange(4) if rng.random() < .3 else c.kind; setattr(c, rng.choice(('attack', 'guard', 'ward')), rng.randrange(3)) if rng.random() < .1 else None
        laid = rng.choice((rng.randrange(9), 8, 9)); order = [i for q in zip(range(5), range(5, 10)) for i in q] if rng.random() < .5 else [i for q in zip(range(5, 10), range(5)) for i in q]
        for i in order[:laid]: at = rng.choice([q for q, c in g.cells.items() if c is FREE]); g.cards[i].at = at; g.cells[at] = g.cards[i]
        for c in g.cards:
            if c.at and rng.random() < .3: c.owner = 1 - c.owner
        by, on = rng.sample(g.cards, 2); T.put(g); at = lambda c: G + 0x10 + 0x3C * g.cards.index(c); m.call(0x800AC4C8, G, G + 0x700, at(by), at(on)); same('powers', (m._get(G + 0x700, 4), m._get(G + 0x704, 4)), powers(by, on), (by, on))
        x, y = rng.randrange(4), rng.randrange(4); c = rng.choice(g.cards); w = rng.randrange(2); T.put(g); v = m.call(0x800B0EB8, G, w, x, y, at(c)); same('what a card would do', (v ^ 0x80000000) - 0x80000000, g.look(x, y, c, w), (x, y, c, w))
        if g.held(1):
            skill = rng.randrange(4); T.put(g, skill); T.dice = Dice(s); g.dice = Dice(s); m.call(0x800B08CC, G); i, x, y = g.think(skill); got = m._get(G + 0x424, 4), m._get(G + 0x428, 4)
            c = next((k for k in range(10) if m._get(G + 0x10 + 0x3C * k + 0x18, 4) and g.cards[k].at is None), None); same('what he lays', (c,) + got, (g.cards.index(g.held(1)[i]), x, y), skill); same('what he lays, throws', T.dice.thrown, g.dice.thrown)
        free = [q for q, c in g.cells.items() if c is FREE]; hand = [c for c in g.cards if c.at is None]
        if free and hand:
            c = rng.choice(hand); x, y = rng.choice(free); T.put(g); i = g.cards.index(c); a = G + 0x268 + 0x20 * y + 8 * x; T.w(a, 0); T.w(a + 4, at(c)); T.w(at(c) + 0x18, 1); T.dice = Dice(s); g.dice = Dice(s); before = repr(g.cells)
            T.follow(c.owner, x, y); told = g.lay(c, x, y); same('what follows', [(T.card(k), m._get(G + 0x10 + 0x3C * k + 0x14, 4)) for k in range(10)], [(q.values(), q.owner) for q in g.cards], (told, x, y, i, before)); same('what follows, throws', T.dice.thrown, g.dice.thrown); k = sum(t[0] in ('won', 'lost') for t in told); done['of these with a battle'] += k > 0; done['with more than one'] += k > 1; done['with cards swept along'] += any(t[0] == 'swept' for t in told)
    M = Bench(disc, data).m; M.load(0x801EDF00, disc.read(0, 54)); M.hooks[0x8003556C] = lambda m: 0; M.hooks[0x8001D898] = lambda m: (m.write(m.r[4], bytes([m.r[5] & 255]) * m.r[6]), m.r[4])[1]
    for k in range(min(cases, 200)):
        owned = [data.make(rng.randrange(100), rng_dice(rng)) for _ in range(rng.randrange(101))] if k else [Card(i, i, 1, 3, 1, 1) for i in range(100)]
        M.write(0x80083248, bytes(6) + b''.join(bytes(c.values()) for c in owned) + b'\xFF' * 6 * (105 - len(owned))); M.call(0x801F1C88); n = M._get(0x801F4D78, 4); same('points of a collection', n, points(data, owned)); same('title', M._get(0x801F3483, 1), title(n), n)
    return bad, dict(done)


def rng_dice(rng): return Dice(rng.getrandbits(32))


# -- where they are --------------------------------------------------------------------------------------------------------------------------
def tables_of(disc):
    """{opponent: {(field, entry of its script)}} on one disc."""
    out = collections.defaultdict(set)
    for _f, n, s in S.every(disc, (S.FIELDS,)):
        for e, _k, a, b in s.functions():
            for c in s.function(a, b):
                if c.op == PLAY and isinstance(c.args[0], int): out[c.args[0]].add((n, e))
    return dict(out)


def names(disc):
    """The names of the cards, or numbers when the texts are not found."""
    import ff9_text as T
    try: return T.cards(disc)
    except (AttributeError, KeyError, ValueError): return ['card %d' % i for i in range(100)]


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('disc'); a.add_argument('--opponent', type=int); a.add_argument('--play', type=int); a.add_argument('--games', type=int, default=200)
    a.add_argument('--seed', type=int, default=1); a.add_argument('--bench', type=int, nargs='?', const=500); a.add_argument('--pictures'); a = a.parse_args(); disc = X.Disc(a.disc); data = Data(disc)
    if a.bench: bad, done = compare(disc, a.bench); print(done); print('differences', bad or 'none'); return
    if a.pictures:
        import ff9_field as F, psx_3d as P
        os.makedirs(a.pictures, exist_ok=True)
        for n in range(100): F.png(os.path.join(a.pictures, 'card_%02d.png' % n), *picture(data, n))
        return
    title = names(disc)
    if a.opponent is not None:
        hand, skill = data.opponents[a.opponent]; print('opponent %d: hand %d, skill %d' % (a.opponent, hand, skill))
        for n, k in sorted(data.chances(a.opponent).items(), key=lambda q: -q[1]): print('  %5.1f %%  %2d %-20s attack %3d %s, guard %3d, ward %3d' % (k / 2.56, n, title[n], data.cards[n][0], KINDS[data.cards[n][1]], data.cards[n][2], data.cards[n][3]))
        return
    if a.play is not None:
        dice = Dice(a.seed); c = collections.Counter(play(data, [q for q in data.hand(a.play, dice)], a.play, dice)[0] for _ in range(a.games)); print('of %d games the other wins %d, he %d, %d are drawn' % (a.games, c[0], c[1], c[None])); return
    for n, (attack, kind, guard, ward, points) in enumerate(data.cards): print('%2d %-20s attack %3d %s, guard %3d, ward %3d; %d points' % (n, title[n], attack, KINDS[kind], guard, ward, points))
    where = tables_of(disc)
    for o in range(128): print('opponent %3d: hand %2d, skill %d; fields %s' % (o, *data.opponents[o], ' '.join('%d/%d' % q for q in sorted(where.get(o, ()))) or 'of other discs'))


def picture(data, n):
    """(width, height, r g b a) of a card's picture."""
    import ff9_bodies as B
    return B.tim(data.picture(n))


if __name__ == '__main__': main()
