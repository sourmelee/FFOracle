"""Tetra Master on the Card Table: the rules and the opponents of FFSentinel's ``ff9_cards.py``, which play as the game's program does."""
from __future__ import annotations

import copy

from PIL import Image, ImageDraw

from ..card_table import OTHER, YOU, CardGame, CardTableTab, back, paper, write
from ..ffsentinel import tool
from .data import KEY, game_of


class TetraMaster(CardGame):
    name = "Tetra Master"
    wide = high = 4
    size, step = (84, 102), 82
    note = "Take a card of yours (right), then a free square. An arrow that points at a card which points back begins a battle."
    rules = (("blocks", "Blocks on the table", True), ("open", "The opponent's cards are open", False))

    def __init__(self, game):
        self.of, self.reader = game, tool("ff9_cards")
        self.rows = game.tables.rows("card_players")
        self.faces, self.table, self.open, self.slots = {}, None, False, [[None] * 5, [None] * 5]

    # -- choosing
    def players(self):
        return [f"{row.id}: thinks {('seldom', 'often', 'nearly always', 'always')[row.fields['skill']]}; {self._where(row)}" for row in self.rows]

    def _where(self, row):
        places = [self.of.fields[i] for _label, table, i in row.links if table == "fields" and i in self.of.fields]
        return ", ".join(dict.fromkeys(places)) or "in no loaded field"

    def cards(self):
        return self.of.card_names

    def some_hand(self, player, dice):
        chances = self.of.cards.chances(self.rows[player].id)
        return dice.choices(list(chances), list(chances.values()), k=5)

    def begin(self, player, mine, rules, trade, seed):
        r, data = self.reader, self.of.cards
        self.dice, self.who = r.Dice(seed), self.rows[player].id
        cards = [data.make(n, self.dice) for n in mine]
        self.table = r.Game(cards, data.hand(self.who, self.dice), self.dice, blocks="blocks" in rules)
        self.open = "open" in rules
        self.slots = [list(self.table.cards[:5]), list(self.table.cards[5:])]
        self.turn = YOU if self.dice() & 1 else OTHER

    # -- playing
    def held(self, side):
        return self.slots[side]

    def cell(self, x, y):
        c = self.table.cells[x, y]
        return None if c is self.reader.FREE else "block" if c is self.reader.BLOCK else (c, c.owner)

    def shown(self, side):
        return side == YOU or self.open

    def words(self, card):
        kind = ("physical", "magic", "flexible", "assault")[card.kind]
        return f"{self.of.card_names[card.number]}: attack {card.attack} ({kind}), against physical {card.guard}, against magic {card.ward}"

    def picture(self, card, side, open_=True):
        if not open_:
            return back(self.size, side)
        if card.number not in self.faces:
            made = Image.frombytes("RGBA", *(lambda q: (q[:2], q[2]))(self.reader.picture(self.of.cards, card.number)))
            self.faces[card.number] = made.resize((made.width * 2, made.height * 2), Image.NEAREST)
        image = paper(self.size, side)
        image.alpha_composite(self.faces[card.number].crop((0, 0, *self.size)))
        w, h = self.size
        draw = ImageDraw.Draw(image)
        for i, (dx, dy) in enumerate(self.reader.WAYS):
            if card.arrows >> i & 1:
                x, y = (w - 1) * (dx + 1) // 2, (h - 1) * (dy + 1) // 2
                if dx and dy:
                    points = [(x, y), (x - 14 * dx, y), (x, y - 14 * dy)]
                elif dx:
                    points = [(x, y), (x - 9 * dx, y - 9), (x - 9 * dx, y + 9)]
                else:
                    points = [(x, y), (x - 9, y - 9 * dy), (x + 9, y - 9 * dy)]
                draw.polygon(points, fill=(255, 214, 64, 255), outline=(60, 40, 0, 255))
        write(image, (w // 2, h - 32), f"{card.attack >> 4:X}{self.reader.KINDS[card.kind]}{card.guard >> 4:X}{card.ward >> 4:X}", 15)
        return image

    def score(self):
        return self.table.count(YOU), self.table.count(OTHER)

    def lay(self, slot, x, y):
        side, card = self.turn, self.slots[self.turn][slot]
        self.slots[side][slot] = None
        name, out = (lambda c: self.of.card_names[c.number]), []
        for what, other, *throws in self.table.lay(card, x, y):
            if what in ("won", "lost"):
                out.append(f"Battle with {name(other)}, {throws[0]} against {throws[1]}: {'won' if what == 'won' else 'lost'}")
            else:
                out.append(f"{'Turned' if what == 'turned' else 'Goes with it'}: {name(other)}")
        self.turn = next((s for s in (side ^ 1, side) if any(c is not None for c in self.slots[s])), None)
        return out

    def end(self):
        out, (mine, his) = super().end(), self.score()
        if mine != his:
            out.append(("You" if mine > his else "The opponent") + " may take " + ("all five cards." if 10 in (mine, his) else "one card."))
        return out

    def think(self):
        """By the program's own way, on a copy: the page may be left while he thinks."""
        table = copy.deepcopy(self.table)
        for (x, y), c in self.table.cells.items():               # the two words for squares are told apart by identity
            if isinstance(c, str):
                table.cells[x, y] = c
        i, x, y = table.think(self.of.cards.opponents[self.who][1])
        self.dice.x, self.dice.thrown = table.dice.x, table.dice.thrown
        held = [k for k, c in enumerate(self.slots[OTHER]) if c is not None]
        return held[i], x, y


class CardTab(CardTableTab):
    def source(self, data):
        return game_of(data, KEY)

    def make(self, data):
        return TetraMaster(self.source(data))

    def empty(self):
        return "Load a disc of Final Fantasy IX for PlayStation (.chd, USA) on the Sources page."
