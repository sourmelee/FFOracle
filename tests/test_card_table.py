"""The Card Table. The first tests play a made-up game and need no file; the others use your own discs (``FF8_PSX_DISC``, ``FF9_PSX_DISC``)."""
import gc
import os
import random
import unittest

from PIL import Image

from ffd.data.ffdata import FFData
from ffd.files_io import sources
from ffd.titles import card_table

FF8, FF9 = os.environ.get("FF8_PSX_DISC"), os.environ.get("FF9_PSX_DISC")


class Highest(card_table.CardGame):
    """Two by two squares; a card turns lower ones beside it."""
    name, wide, high, size, step = "Highest", 2, 2, (40, 40), 20
    rules, trades = (("open", "Open", True),), ("None", "One")

    def players(self):
        return ["first", "second"]

    def cards(self):
        return [f"card {i}" for i in range(20)]

    def some_hand(self, player, dice):
        return dice.sample(range(20), 5)

    def begin(self, player, mine, rules, trade, seed):
        self.hands, self.table, self.open, self.turn = [list(mine), [19, 18, 17, 16, 15]], {}, "open" in rules, seed & 1

    def held(self, side):
        return self.hands[side]

    def cell(self, x, y):
        return "block" if (x, y) == (1, 1) else self.table.get((x, y))

    def picture(self, card, side, open_=True):
        return card_table.paper(self.size, side) if open_ else card_table.back(self.size, side)

    def words(self, card):
        return f"card {card}"

    def score(self):
        return tuple(sum(c is not None for c in h) + sum(side == s for _c, side in self.table.values()) for s, h in enumerate(self.hands))

    def lay(self, slot, x, y):
        card, self.hands[self.turn][slot] = self.hands[self.turn][slot], None
        self.table[x, y] = card, self.turn
        self.turn = None if len(self.table) == 3 else self.turn ^ 1
        return ["laid"]

    def think(self):
        slot = next(i for i, c in enumerate(self.hands[1]) if c is not None)
        return (slot, *next((x, y) for y in (0, 1) for x in (0, 1) if self.cell(x, y) is None))


def window(case, tab, data=None):
    """A page of its own, or a skipped test where there is no screen."""
    import tkinter as tk
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        case.skipTest(str(exc))
    root.withdraw()
    errors = []
    root.report_callback_exception = lambda *e: errors.append(e[1])
    page = tab(root, data)
    page.pack()
    return root, page, errors


def shut(root) -> None:
    root.destroy()
    gc.collect()


class MadeUpGameTests(unittest.TestCase):
    def test_a_whole_game_on_the_page(self):
        class Tab(card_table.CardTableTab):
            PAUSE = 1

            def source(self, data):
                return data

            def make(self, data):
                return Highest()
        root, page, errors = window(self, Tab, data=FFData())
        try:
            self.assertEqual(page.players.size(), 2)
            self.assertEqual(len({v.get() for v in page.mine}), 5)
            page.new(seed=0)
            self.assertEqual(page.head.cget("text"), "Your turn: you 5, the opponent 5")
            wide, _tall, left, top = page._places()
            click = lambda x, y: page._clicked(type("Event", (), {"x": x, "y": y}))
            click(left + 5, top + 5)                                       # a square before a card: nothing
            self.assertEqual(page.game.turn, 0)
            click(wide - 20, 8 + 4 * 20 + 25)                              # the lowest card, which lies on top
            self.assertEqual(page._chosen, 4)
            click(left + 45, top + 45)                                     # the block
            self.assertEqual(page.game.turn, 0)
            click(left + 5, top + 5)
            for _ in range(400):
                if page.game.turn == 0:
                    break
                root.update()
                root.after(5)
            self.assertEqual((page.game.turn, len(page.game.table)), (0, 2))
            page.lay(0, 0, 1)
            self.assertIsNone(page.game.turn)
            self.assertIn("The game is over", page.head.cget("text"))
            self.assertIn("The opponent lays card 19.", page.told.get("1.0", "end"))
            self.assertEqual(errors, [])
        finally:
            shut(root)

    def test_places_with_rules_of_their_own(self):
        class Far(Highest):
            places = "Here", "There"

            def __init__(self):
                self.left = 0

            def place_of(self, player):
                return player

            def rules_of(self, place):
                return ({"open"} if place else set()), place

            def asked(self, place):
                return {"open"}, 1, [f"asked in {place}"]

            def played(self, place):
                self.left += 1
                return [f"played in {place}"]

        class Tab(card_table.CardTableTab):
            PAUSE = 1

            def source(self, data):
                return data

            def make(self, data):
                return Far()
        root, page, errors = window(self, Tab, data=FFData())
        try:
            self.assertEqual((page.place.get(), page.rules["open"].get(), page.trade.get()), ("Here", False, "None"))
            page.players.selection_clear(0)
            page.players.selection_set(1)
            page._his_place()
            self.assertEqual((page.place.get(), page.rules["open"].get(), page.trade.get()), ("There", True, "One"))
            self.assertEqual(str(page._rows[0].cget("state")), "disabled")
            page.new(seed=0)
            self.assertTrue(page.game.open)
            while page.game.turn is not None:
                slot = next(i for i, c in enumerate(page.game.held(page.game.turn)) if c is not None)
                page.lay(slot, *next((x, y) for y in (0, 1) for x in (0, 1) if page.game.cell(x, y) is None))
            told = page.told.get("1.0", "end")
            self.assertIn("asked in 1", told)
            self.assertIn("played in 1", told)
            page.place.set(page.MINE)
            page._place_rules()
            self.assertEqual((page.here(), str(page._rows[0].cget("state"))), (None, "normal"))
            page.new(seed=0)
            self.assertNotIn("asked", page.told.get("1.0", "end"))
            self.assertEqual((page.game.left, errors), (1, []))
        finally:
            shut(root)

    def test_pictures_of_our_own(self):
        self.assertNotEqual(card_table.paper((30, 40), 0).tobytes(), card_table.paper((30, 40), 1).tobytes())
        image = card_table.back((30, 40))
        self.assertEqual((image.size, image.mode), ((30, 40), "RGBA"))
        before = image.copy()
        card_table.write(image, (15, 20), "A")
        self.assertNotEqual(before.tobytes(), image.tobytes())


class TradeTests(unittest.TestCase):
    def test_who_takes_what(self):
        from ffd.titles.ffsentinel import tool
        r = tool("ff8_cards")
        cards = [(1, 1, 1, 1, 0, worth, 0, 0) for worth in range(20)]
        board = r.Board(cards)
        began = [0, 1, 2, 3, 4], [3, 6, 7, 8, 9]
        for k, (card, side) in enumerate(((0, 0), (6, 0), (1, 0), (7, 0), (2, 0), (8, 1), (3, 0), (9, 1), (4, 1))):
            board.cell[k // 3][k % 3] = [card, side]
        hands = [None] * 5, [3, None, None, None, None]
        self.assertEqual(r.takes(0, cards, began, board, hands), (0, []))
        self.assertEqual(r.takes(1, cards, began, board, hands), (0, [(9, 1, 0)]))
        self.assertEqual(r.takes(2, cards, began, board, hands), (0, [(9, 1, 0), (8, 1, 0)]))
        self.assertEqual(r.takes(3, cards, began, board, hands), (0, [(6, 1, 0), (7, 1, 0), (4, 0, 1)]))
        self.assertEqual(len(r.takes(4, cards, began, board, hands)[1]), 5)


class WithDiscs:
    """What both games must do, played by chance against the opponent's own thinking."""
    disc, make, squares = None, None, 9

    @classmethod
    def setUpClass(cls):
        cls.data = FFData()
        sources.add(cls.data, cls.disc)
        cls.game = cls.make(cls.data)

    def play(self, player, rules, seed, trade=0):
        g, dice = self.game, random.Random(seed)
        g.begin(player, g.some_hand(player, dice), rules, trade, seed)
        laid = 0
        while g.turn is not None:
            if g.turn == 1:
                move = g.think()
                self.assertIsNotNone(g.held(1)[move[0]])
            else:
                move = (next(i for i, c in enumerate(g.held(0)) if c is not None), *dice.choice([(x, y) for x in range(g.wide) for y in range(g.high) if g.cell(x, y) is None]))
            self.assertIsNone(g.cell(*move[1:]))
            self.assertEqual(sum(g.score()), 10)
            g.lay(*move)
            laid += 1
        return laid, g.end()

    def test_pictures(self):
        g = self.game
        g.begin(0, [0, 1, 2, 3, 4], set(), 0, 1)
        card = g.held(0)[0]
        mine, his, hidden = g.picture(card, 0), g.picture(card, 1), g.picture(card, 1, False)
        self.assertEqual({i.size for i in (mine, his, hidden)}, {g.size})
        self.assertEqual(len({i.convert("RGB").tobytes() for i in (mine, his, hidden)}), 3)
        self.assertIsInstance(mine, Image.Image)
        self.assertTrue(g.words(card))


@unittest.skipUnless(FF8, "set FF8_PSX_DISC to the first disc of your Final Fantasy VIII (.chd, USA)")
class TripleTriadTests(WithDiscs, unittest.TestCase):
    disc = FF8

    @staticmethod
    def make(data):
        from ffd.titles.ff8psx.card_game import TripleTriad
        from ffd.titles.ff8psx.data import KEY, game_of
        return TripleTriad(game_of(data, KEY))

    def test_games(self):
        self.assertEqual(len(self.game.cards()), 110)
        self.assertGreater(len(self.game.players()), 100)
        for seed, rules in enumerate((set(), {"open"}, {"same", "plus"}, {"same", "wall", "elemental"}, {"random"})):
            laid, end = self.play(seed * 7, rules, seed, trade=seed % 5)
            self.assertEqual(laid, 9)
            self.assertRegex(end[0], "win|even")

    def test_the_regions_and_their_rules(self):
        g = self.game
        g.as_at_first()
        self.assertEqual([g.rules_of(k)[0] for k in (0, 1, 4)], [{"open"}, {"same"}, {"random", "elemental"}])
        self.assertEqual(g.rules_of(6), (set(g.keys(255)), 0))
        self.assertGreater(sum(g.place_of(n) is not None for n in range(len(g.games))), .9 * len(g.games))
        self.assertTrue(any("Quistis by 30 in 100" in words for words in g.players()))
        dice = random.Random(3)
        g.chance_of_scripts = lambda: dice.randrange(256)
        said = []
        for n in range(200):                                               # ten games here, ten there: rules spread
            place = n // 10 % 2
            rules, _trade, _said = g.asked(place)
            self.assertLessEqual(g.rules_of(place)[0], rules)
            said += g.played(place)
        self.assertIn("Same has spread to Balamb.", said)
        g.as_at_first()
        self.assertEqual(g.rules_of(0), ({"open"}, 0))

    def test_an_even_game_goes_on_with_sudden_death(self):
        g, r = self.game, self.game.reader
        g.begin(0, [0, 1, 2, 3, 4], {"death"}, 0, 3)
        first = g.first
        cards = g.hands[0] + g.hands[1]
        for k in range(9):
            g.board.cell[k // 3][k % 3] = [cards[k], k & 1]
        g.hands, g.turn = [[None] * 5, [None] * 4 + [cards[9]]], None
        self.assertEqual(g.score(), (5, 5))
        self.assertIn("Sudden Death", g.end()[-1])
        self.assertEqual((g.turn, g.score(), sum(c is not None for h in g.hands for c in h)), (first ^ 1, (5, 5), 10))
        self.assertIsInstance(g.board, r.Board)


@unittest.skipUnless(FF9, "set FF9_PSX_DISC to the first disc of your Final Fantasy IX (.chd, USA)")
class TetraMasterTests(WithDiscs, unittest.TestCase):
    disc = FF9

    @staticmethod
    def make(data):
        from ffd.titles.ff9psx.card_game import TetraMaster
        from ffd.titles.ff9psx.data import KEY, game_of
        return TetraMaster(game_of(data, KEY))

    def test_games(self):
        self.assertEqual((len(self.game.cards()), len(self.game.players())), (100, 128))
        for seed, rules in enumerate((set(), {"blocks"}, {"blocks", "open"}, {"blocks"})):
            laid, end = self.play(seed * 9, rules, seed)
            self.assertEqual(laid, 10)
            self.assertRegex(end[0], "win|even")


if __name__ == "__main__":
    unittest.main()
