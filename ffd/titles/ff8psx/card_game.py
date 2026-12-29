"""Triple Triad on the Card Table: the rules and the opponent of FFSentinel's ``ff8_cards.py``, which play as the game's program does."""
from __future__ import annotations

import random

from PIL import Image

from ..card_table import CardGame, CardTableTab, back, paper, write
from ..ffsentinel import tool
from .data import KEY, game_of

RULES = (("open", "Open", True), ("same", "Same", False), ("plus", "Plus", False), ("wall", "Same Wall", False), ("elemental", "Elemental", False), ("death", "Sudden Death", False), ("random", "Random", False))
BITS = {"open": 1, "same": 2, "plus": 4, "random": 8, "death": 16, "wall": 64, "elemental": 128}
SIGNS = {1: "fire", 2: "ice", 4: "thunder", 8: "earth", 16: "poison", 32: "wind", 64: "water", 128: "holy"}


def number(n: int) -> str:
    return "A" if n == 10 else str(n)


class TripleTriad(CardGame):
    name = "Triple Triad"
    note = "Take a card of yours (right), then a free square."
    rules, trades = RULES, ("One", "Diff", "Direct", "All", "None")
    places = tuple(tool("ff8_card_rules").REGIONS)

    def __init__(self, game):
        self.of, self.reader, self.world = game, tool("ff8_cards"), tool("ff8_card_rules")
        self.as_at_first()
        self.table = self.reader.cards(game.disc)
        self.tables = self.reader.depths(game.disc), self.reader.minds(game.disc)
        self.named = [" ".join(c[0].split()) for c in game.menus.cards()]
        self.games = sorted(((n, g) for n, g in self.world.games(game.disc) if n in game.fields), key=lambda q: game.fields[q[0]].name.startswith("test"))      # the makers' test rooms last
        self.faces = {}
        self.board = self.reader.Board(self.table)
        self.hands, self.turn = [[None] * 5, [None] * 5], None

    # -- choosing
    def players(self):
        out = []
        for n, g in self.games:
            ahead = self.tables[0][(g["depth"] or 0) & 7]
            levels = [k + 1 for k in range(7) if (g["levels"] or 1) >> k & 1]
            out.append(f"{self.of.place(n)}: {self.rare(g)}levels {', '.join(map(str, levels))}; looks {min(ahead)} to {max(ahead)} turns ahead{', knows your hand' if (g['depth'] or 0) & self.reader.KNOWS else ''}")
        return out

    def rare(self, g):
        """His rare card when a new game begins: card 77 + n is with player 200 + n."""
        n = (g["opponent"] or 0) - self.world.PLACE
        return f"{self.named[self.reader.FIRST_RARE + n]} by {g['rare']} in 100, " if 0 <= n < 33 and g["rare"] else ""

    # -- the rules of the regions, which spread from one to the next (22 scripts of the fields; ``ff8_card_rules.Rules`` equals them)
    def as_at_first(self):
        self.spread = self.world.Rules()

    def chance_of_scripts(self):
        return random.randrange(256)

    def place_of(self, player):
        region = self.games[player][1]["region"]
        return None if region is None else region - 1

    def keys(self, word):
        return {k for k, bit in BITS.items() if word & bit}

    def rules_of(self, place):
        return self.keys(self.spread.rules[place]), (self.spread.trade[place] - 1) % 5

    def asked(self, place):
        was = self.spread.trade[place]
        word, trade, offer = self.spread.before(place + 1, self.chance_of_scripts)
        names = lambda w: ", ".join(label for key, label, _on in RULES if w & BITS[key]) or "no special rules"
        said = [f"Rules of {self.places[place]}: {names(self.spread.rules[place])}."]
        if offer:
            said.append(f"The opponent mixes in the rules of {self.places[offer - 1]}, where you played before: {names(word)}. (Press New game again if you would rather not.)")
        if trade != was:
            said.append(f"The Queen of Cards is here and brings her own way to take cards: {self.trades[trade - 1]}.")
        return self.keys(word), (trade - 1) % 5, said

    def played(self, place):
        said = self.spread.after(place + 1, self.chance_of_scripts)
        if not said:
            return []
        label = next(label for key, label, _on in RULES if BITS[key] == said[1])
        return [f"{label} has spread to {self.places[place]}." if said[0] == "spread" else f"{label} is abolished in {self.places[place]}."]

    def cards(self):
        return self.named

    def some_hand(self, player, dice):
        levels = self.games[player][1]["levels"] or 1
        open_ = [11 * k + i for k in range(7) if levels >> k & 1 for i in range(11)]
        return dice.sample(open_, 5)

    def begin(self, player, mine, rules, trade, seed):
        self.dice = random.Random(seed)
        self.who = self.games[player][1]
        self.trade = (trade + 1) % 5                             # the program's order: none, One, Diff, Direct, All
        word = sum(BITS[r] for r in rules)
        if "random" in rules:
            mine = self.dice.sample(range(77), 5)
        his = self.reader.deal(self.chance, self.who["opponent"] or 0, range(self.world.PLACE, self.world.PLACE + 33), self.who["rare"] or 0, self.who["levels"] or 1)
        self.hands = [list(mine), his]
        self.began = [list(mine), list(his)]
        ground = [[self.dice.choice((0, 0, 0, 1 << self.dice.randrange(8))) if word & 128 else 0 for _x in range(3)] for _y in range(3)]
        self.board = self.reader.Board(self.table, word, ground)
        self.first = self.turn = self.dice.randrange(2)

    def chance(self):
        return self.dice.randrange(32768)

    # -- playing
    def held(self, side):
        return self.hands[side]

    def cell(self, x, y):
        c = self.board.cell[y][x]
        return (c[0], c[1]) if c else None

    def shown(self, side):
        return side == 0 or bool(self.board.rules & 1)

    def ground(self, x, y):
        return SIGNS.get(self.board.ground[y][x], "")

    def words(self, card):
        up, down, left, right, sign, _worth, *_ = self.table[card]
        return f"{self.named[card]}: up {number(up)}, down {number(down)}, left {number(left)}, right {number(right)}{', ' + SIGNS[sign] if sign in SIGNS else ''}"

    def picture(self, card, side, open_=True):
        if not open_:
            return back(self.size, side)
        if card not in self.faces:
            made = next(p for p in self.of.pictures("interface") if p.key == f"card{card:03d}").make().convert("RGBA")
            self.faces[card] = made.resize((made.width * 2, made.height * 2), Image.NEAREST)
        ground = paper(self.size, side)                          # the pictures fill the whole card: the side's colour goes over them and round them
        image = Image.blend(ground, self.faces[card].crop((0, 0, *self.size)), .72)
        image.paste(ground.crop((0, 0, self.size[0], 6)), (0, 0))
        for box in ((0, self.size[1] - 6, self.size[0], self.size[1]), (0, 0, 6, self.size[1]), (self.size[0] - 6, 0, self.size[0], self.size[1])):
            image.paste(ground.crop(box), box[:2])
        up, down, left, right, sign, *_ = self.table[card]
        for at, n in (((28, 14), up), ((28, 46), down), ((14, 30), left), ((42, 30), right)):
            write(image, at, number(n), 17)
        if sign in SIGNS:
            write(image, (120, 14), SIGNS[sign], 12, "rm")
        return image

    def score(self):
        return tuple(self.board.count([sum(c is not None for c in h) for h in self.hands]))

    def lay(self, slot, x, y):
        side, card = self.turn, self.hands[self.turn][slot]
        self.hands[side][slot] = None
        out = []
        for what, turned in self.board.lay(card, side, x, y):
            if turned:
                names = ", ".join(dict.fromkeys(self.named[self.board.cell[v][u][0]] for u, v in turned))
                out.append(f"{what[0].upper()}{what[1:]}: {names}" if what and what != "plain" else f"Turned: {names}")
        self.turn = None if all(c for row in self.board.cell for c in row) else side ^ 1
        return out

    def end(self):
        winner, moves = self.reader.takes(self.trade, self.table, self.began, self.board, self.hands)
        out = super().end()
        if winner is None and self.board.rules & 16:
            owned = [[c for c in h if c is not None] for h in self.hands]
            for row in self.board.cell:
                for card, side in row:
                    owned[side].append(card)
            self.hands, self.began = [list(h) for h in owned], [list(h) for h in owned]
            self.board = self.reader.Board(self.table, self.board.rules, self.board.ground)
            self.first = self.turn = self.first ^ 1
            return out + ["Sudden Death: everybody goes on with the cards that are theirs now."]
        for card, _from, to in moves:
            out.append(f"{'You take' if to == 0 else 'The opponent takes'} {self.named[card]}.")
        return out

    def think(self):
        """By the program's search: ``FFSentinel/tools/ff8_cards.py``, ``Mind``."""
        g = self.who
        return self.reader.think(self.table, self.tables, self.board, self.hands, 1, g["depth"] or 0, g["mind"] or 0, self.chance, self.began[1])


class CardTab(CardTableTab):
    def source(self, data):
        return game_of(data, KEY)

    def make(self, data):
        return TripleTriad(self.source(data))

    def empty(self):
        return "Load a disc of Final Fantasy VIII for PlayStation (.chd, USA) on the Sources page."
