"""Card Table: a page to play the card game of a title against one of its opponents.

A title gives a ``CardGame``: who plays, which rules can be chosen, how a card looks, what a laid card does and what the opponent
lays. Rules and the opponent's thinking come from FFSentinel's readers, which were checked beside the game's own program. Nothing is
saved: no card is won or lost for good.
"""
from __future__ import annotations

import queue
import random
import threading
from typing import List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont, ImageTk

from ..gui_core.base import TabBase
from ..gui_stub import tk, ttk

COLOURS = ((52, 92, 168), (176, 58, 62))   # the ground of a card: one's own, the other's
FELT = "#1f3b2d"
YOU, OTHER = 0, 1


class CardGame:
    """What a title's game of cards offers. Sides are 0 (you) and 1 (the opponent). No Tk."""

    name = "Cards"
    wide = high = 3
    size = 128, 128                        # dots of a card as drawn
    step = 96                              # dots from one card of a hand to the next
    note = ""
    #: (key, label, on at first)
    rules: Tuple[tuple, ...] = ()
    #: labels of the ways to take cards; the first is chosen at first
    trades: Tuple[str, ...] = ()
    #: names of the places that keep rules of their own; none where a title has no such thing
    places: Tuple[str, ...] = ()

    def place_of(self, player: int) -> Optional[int]:
        """The place an opponent plays by, None if it is not known."""
        return None

    def rules_of(self, place: int):
        """(keys of the rules, trade) a place has now."""
        raise NotImplementedError

    def asked(self, place: int):
        """An opponent there is asked for a game: (keys of its rules, trade, what is said). It may change what a place keeps."""
        return (*self.rules_of(place), [])

    def played(self, place: int) -> List[str]:
        """A game there is over: what became of the rules."""
        return []

    def as_at_first(self) -> None:
        """Every place gets back the rules a new game gives it."""

    def players(self) -> List[str]:
        raise NotImplementedError

    def cards(self) -> List[str]:
        """Names of all cards, by number."""
        raise NotImplementedError

    def some_hand(self, player: int, dice: random.Random) -> List[int]:
        """Five cards for you that fit the opponent."""
        raise NotImplementedError

    def begin(self, player: int, mine: List[int], rules, trade: int, seed: int) -> None:
        raise NotImplementedError

    # -- a game under way: ``turn`` is the side to move, None when it is over
    turn: Optional[int] = None

    def held(self, side: int) -> list:
        """Five places: a card or None."""
        raise NotImplementedError

    def cell(self, x: int, y: int):
        """None (free), "block", or (card, side)."""
        raise NotImplementedError

    def picture(self, card, side: int, open_: bool = True) -> Image.Image:
        raise NotImplementedError

    def shown(self, side: int) -> bool:
        """Whether the hand of a side is seen."""
        return side == YOU

    def words(self, card) -> str:
        raise NotImplementedError

    def ground(self, x: int, y: int) -> str:
        return ""

    def score(self) -> Tuple[int, int]:
        raise NotImplementedError

    def lay(self, slot: int, x: int, y: int) -> List[str]:
        raise NotImplementedError

    def think(self) -> Tuple[int, int, int]:
        """(slot, x, y) of the opponent's move."""
        raise NotImplementedError

    def end(self) -> List[str]:
        """What is said when the game is over."""
        mine, his = self.score()
        return [f"You win, {mine} to {his}." if mine > his else f"The opponent wins, {his} to {mine}." if his > mine else f"An even game, {mine} to {his}."]


def letters(size: int):
    try:
        return ImageFont.load_default(size)
    except TypeError:                      # Pillow before 10.1 has one size only
        return ImageFont.load_default()


def write(image: Image.Image, at, text: str, size: int = 15, anchor: str = "mm", fill=(255, 255, 255)) -> None:
    """Letters with a dark edge."""
    draw, font = ImageDraw.Draw(image), letters(size)
    try:
        draw.text(at, text, font=font, anchor=anchor, fill=fill, stroke_width=2, stroke_fill=(16, 16, 24))
    except (ValueError, TypeError):
        draw.text((at[0] - 3 * len(text), at[1] - 5), text, font=font, fill=fill)


def paper(size, side: int) -> Image.Image:
    """The ground of a card in the colour of a side, darker below."""
    image = Image.new("RGBA", size)
    draw, colour = ImageDraw.Draw(image), COLOURS[side]
    for y in range(size[1]):
        draw.line((0, y, size[0], y), fill=tuple(int(c * (1.15 - .5 * y / size[1])) for c in colour) + (255,))
    draw.rectangle((0, 0, size[0] - 1, size[1] - 1), outline=(230, 230, 230, 255))
    return image


def back(size, side: int = OTHER) -> Image.Image:
    """The back of a card: our own drawing."""
    image = paper(size, side)
    draw = ImageDraw.Draw(image)
    for i in range(-size[1], size[0], 12):
        draw.line((i, 0, i + size[1], size[1]), fill=(255, 255, 255, 60))
        draw.line((i + size[1], 0, i, size[1]), fill=(255, 255, 255, 60))
    draw.rectangle((0, 0, size[0] - 1, size[1] - 1), outline=(230, 230, 230, 255))
    return image


class CardTableTab(TabBase):
    LABEL = "Card Table"
    PAUSE = 450                            # milliseconds before the opponent lays
    MINE = "what I tick"

    def __init__(self, parent, data):
        super().__init__(parent, data)
        self.game: Optional[CardGame] = None
        self._of, self._kept, self._chosen, self._job, self._thought, self._number, self.begun, self._played = None, {}, None, None, queue.Queue(), 0, False, None
        body = ttk.Panedwindow(self, orient="horizontal")
        body.pack(fill="both", expand=True, padx=8, pady=8)
        left = ttk.Frame(body)
        ttk.Label(left, text="Opponent").pack(anchor="w")
        frame = ttk.Frame(left)
        frame.pack(fill="both", expand=True)
        self.players = tk.Listbox(frame, exportselection=False, width=44, height=10)
        bar = ttk.Scrollbar(frame, command=self.players.yview)
        self.players.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.players.pack(side="left", fill="both", expand=True)
        self.options = ttk.LabelFrame(left, text="Rules")
        self.options.pack(fill="x", pady=(8, 0))
        self.rules, self.trade, self.place, self._rows = {}, tk.StringVar(), tk.StringVar(), []
        self.players.bind("<<ListboxSelect>>", lambda _e: self._his_place())
        mine = ttk.LabelFrame(left, text="Your cards")
        mine.pack(fill="x", pady=(8, 0))
        self.mine = [tk.StringVar() for _ in range(5)]
        self.boxes = [ttk.Combobox(mine, textvariable=v, state="readonly", width=30) for v in self.mine]
        for box in self.boxes:
            box.pack(fill="x", padx=6, pady=1)
        ttk.Button(mine, text="Five others", command=self.some).pack(anchor="w", padx=6, pady=4)
        ttk.Button(left, text="New game", command=self.new).pack(anchor="w", pady=8)
        body.add(left, weight=1)
        right = ttk.Frame(body)
        self.head = ttk.Label(right, text="", font=("TkDefaultFont", 13, "bold"))
        self.head.pack(anchor="w")
        self.canvas = tk.Canvas(right, highlightthickness=0, bg=FELT)
        self.canvas.pack(anchor="nw", pady=4)
        self.canvas.bind("<Button-1>", self._clicked)
        self.canvas.bind("<Motion>", self._over)
        self.hint = ttk.Label(right, text="", style="Muted.TLabel", wraplength=720, justify="left")
        self.hint.pack(anchor="w")
        self.told = tk.Text(right, height=9, wrap="word", state="disabled")
        self.told.pack(fill="both", expand=True, pady=(4, 0))
        body.add(right, weight=3)
        self.bind("<Destroy>", self._gone, add="+")
        self.on_data_change()

    # -- what a title fills in
    def make(self, data) -> Optional[CardGame]:
        """The game of the loaded files, or None."""
        raise NotImplementedError

    def empty(self) -> str:
        return "Load the game's files on the Sources page."

    # -- choosing
    def on_data_change(self) -> None:
        of = self.source(self.data)
        if of is self._of and self.game:
            return
        self._stop()
        self._of, self.game, self._kept, self._chosen = of, self.make(self.data) if of else None, {}, None
        self.begun = False
        self.canvas.delete("all")
        self.players.delete(0, "end")
        for child in self.options.winfo_children():
            child.destroy()
        if not self.game:
            self.head.configure(text="")
            self.hint.configure(text=self.empty())
            return
        g = self.game
        self.players.insert("end", *g.players())
        self.players.selection_set(0)
        self.rules, self._rows, top = {}, [], 0
        self.place.set(self.MINE)
        if g.places:
            ttk.Label(self.options, text="Rules of").grid(row=0, column=0, sticky="w", padx=6)
            box = ttk.Combobox(self.options, textvariable=self.place, values=(self.MINE, *g.places), state="readonly", width=20)
            box.grid(row=0, column=1, sticky="w", padx=6, pady=2)
            box.bind("<<ComboboxSelected>>", lambda _e: self._place_rules())
            top = 1
        for i, (key, label, on) in enumerate(g.rules):
            self.rules[key] = tk.BooleanVar(value=on)
            self._rows.append(ttk.Checkbutton(self.options, text=label, variable=self.rules[key]))
            self._rows[-1].grid(row=top + i // 2, column=i % 2, sticky="w", padx=6)
        if g.trades:
            row = top + (len(g.rules) + 1) // 2
            ttk.Label(self.options, text="Who takes cards").grid(row=row, column=0, sticky="w", padx=6)
            self.trade.set(g.trades[0])
            self._rows.append(ttk.Combobox(self.options, textvariable=self.trade, values=g.trades, state="readonly", width=16))
            self._rows[-1].grid(row=row, column=1, sticky="w", padx=6, pady=2)
        if g.places:
            ttk.Button(self.options, text="All places as at the beginning", command=self._at_first).grid(row=99, column=0, columnspan=2, sticky="w", padx=6, pady=(2, 4))
            self.place.set(g.places[0])
            self._his_place()
        names = [f"{i:3d}  {name}" for i, name in enumerate(g.cards())]
        for box in self.boxes:
            box.configure(values=names)
        self.some()
        self.head.configure(text=g.name)
        self.hint.configure(text=g.note + " Choose an opponent and press New game.")
        self._paint()

    def source(self, data):
        """The loaded game (``make`` is called again when it changes)."""
        raise NotImplementedError

    def player(self) -> int:
        chosen = self.players.curselection()
        return chosen[0] if chosen else 0

    # -- places with rules of their own
    def here(self) -> Optional[int]:
        """The place whose rules are played by, None when the rules are the ticks."""
        return self.game.places.index(self.place.get()) if self.game and self.place.get() in self.game.places else None

    def _his_place(self) -> None:
        """Another opponent: his place, unless the rules are one's own."""
        if self.here() is not None:
            there = self.game.place_of(self.player())
            if there is not None:
                self.place.set(self.game.places[there])
            self._place_rules()

    def _place_rules(self) -> None:
        here = self.here()
        if here is not None:
            self._tick(*self.game.rules_of(here))
        for widget in self._rows:
            widget.configure(state="disabled" if here is not None else "readonly" if isinstance(widget, ttk.Combobox) else "normal")

    def _tick(self, rules, trade: int) -> None:
        for key, var in self.rules.items():
            var.set(key in rules)
        if self.game.trades:
            self.trade.set(self.game.trades[trade])

    def _at_first(self) -> None:
        self.game.as_at_first()
        self._place_rules()

    def some(self) -> None:
        if self.game:
            for var, n, box in zip(self.mine, self.game.some_hand(self.player(), random.Random()), self.boxes):
                var.set(box.cget("values")[n])

    def new(self, seed: Optional[int] = None) -> None:
        """A game with what is chosen."""
        if not self.game:
            return
        self._stop()
        g = self.game
        mine, here, said = [int(v.get().split()[0]) for v in self.mine], self.here(), []
        if here is not None:
            rules, trade, said = g.asked(here)
            self._tick(rules, trade)
        self._played = here
        g.begin(self.player(), mine, {k for k, v in self.rules.items() if v.get()}, g.trades.index(self.trade.get()) if g.trades else 0, random.randrange(1 << 30) if seed is None else seed)
        self._chosen, self.begun = None, True
        self.told.configure(state="normal")
        self.told.delete("1.0", "end")
        self.told.configure(state="disabled")
        self._say([*said, "You begin." if g.turn == YOU else "The opponent begins."])
        self._paint()
        self._go_on()

    # -- playing
    def lay(self, slot: int, x: int, y: int) -> None:
        """A card is laid for the side whose turn it is."""
        g = self.game
        who = "You lay" if g.turn == YOU else "The opponent lays"
        name = g.words(g.held(g.turn)[slot])
        self._say([f"{who} {name}."] + ["    " + line for line in g.lay(slot, x, y)])
        self._chosen = None
        if g.turn is None:
            self._say(g.end())
            if g.turn is None and self._played is not None:              # Sudden Death goes on
                self._say(g.played(self._played))
                self._place_rules()
        self._paint()

    def _go_on(self) -> None:
        if self.game and self.game.turn == OTHER:
            self._number += 1
            number, game = self._number, self.game

            def look():
                try:
                    self._thought.put((number, game.think()))
                except Exception as exc:  # noqa: BLE001 - told on the page, not in the thread
                    self._thought.put((number, exc))
            threading.Thread(target=look, daemon=True).start()
            self._job = self.after(self.PAUSE, self._wait)

    def _wait(self) -> None:
        self._job = None
        try:
            number, move = self._thought.get_nowait()
        except queue.Empty:
            self._job = self.after(60, self._wait)
            return
        if number != self._number:
            self._job = self.after(1, self._wait)
            return
        if isinstance(move, Exception):
            self._say([f"The opponent could not move: {move}"])
            return
        self.lay(*move)
        self._go_on()

    def _stop(self) -> None:
        self._number += 1
        if self._job:
            self.after_cancel(self._job)
            self._job = None

    def _gone(self, event) -> None:
        if event.widget is self:
            self._stop()

    def _say(self, lines) -> None:
        self.told.configure(state="normal")
        self.told.insert("end", "\n".join(lines) + "\n")
        self.told.see("end")
        self.told.configure(state="disabled")

    # -- the table
    def _places(self):
        """(width, height, left and top of the squares) of the table, in dots."""
        g = self.game
        w, h = g.size
        tall = max(g.high * h, 4 * g.step + h)
        return w * (g.wide + 2) + 64, tall + 16, w + 32, 8 + (tall - g.high * h) // 2

    def _paint(self) -> None:
        g, c = self.game, self.canvas
        c.delete("all")
        w, h = g.size
        wide, tall, left, top = self._places()
        c.configure(width=wide, height=tall)
        for y in range(g.high):
            for x in range(g.wide):
                at = left + x * w, top + y * h
                c.create_rectangle(*at, at[0] + w, at[1] + h, outline="#88a898")
                there = g.cell(x, y) if self.begun else None
                if there == "block":
                    c.create_rectangle(at[0] + 4, at[1] + 4, at[0] + w - 4, at[1] + h - 4, fill="#56605a", outline="")
                elif there:
                    self._image(at, there[0], there[1], True)
                elif self.begun and g.ground(x, y):
                    c.create_text(at[0] + w // 2, at[1] + h // 2, text=g.ground(x, y), fill="#d8e8d8")
        if not self.begun:
            return
        for side in (YOU, OTHER):
            x = wide - w - 8 if side == YOU else 8
            for slot, card in enumerate(g.held(side)):
                if card is not None:
                    out = -14 if side == YOU and slot == self._chosen else 0
                    self._image((x + out, 8 + slot * g.step), card, side, g.shown(side))
        mine, his = g.score()
        state = "The game is over" if g.turn is None else "Your turn" if g.turn == YOU else "The opponent thinks"
        self.head.configure(text=f"{state}: you {mine}, the opponent {his}")

    def _image(self, at, card, side, open_) -> None:
        key = (id(card) if not isinstance(card, int) else card, side, open_, self.game.words(card))
        if key not in self._kept:
            if len(self._kept) > 400:
                self._kept.clear()
            self._kept[key] = ImageTk.PhotoImage(self.game.picture(card, side, open_), master=self)
        self.canvas.create_image(*at, image=self._kept[key], anchor="nw")

    def _where(self, event):
        """("hand", slot), ("table", x, y) or None under the mouse."""
        g = self.game
        if not g:
            return None
        w, h = g.size
        wide, _tall, left, top = self._places()
        if event.x >= wide - w - 22:
            for slot in range(4, -1, -1):
                y = 8 + slot * g.step
                if y <= event.y < y + h and g.turn is not None and g.held(YOU)[slot] is not None:
                    return "hand", slot
            return None
        x, y = (event.x - left) // w, (event.y - top) // h
        return ("table", x, y) if 0 <= x < g.wide and 0 <= y < g.high and event.x >= left and event.y >= top else None

    def _over(self, event) -> None:
        there = self._where(event)
        if there and self.begun:
            card = self.game.held(YOU)[there[1]] if there[0] == "hand" else self.game.cell(*there[1:])
            if there[0] == "table":
                card = card[0] if card and card != "block" else None
            self.hint.configure(text=self.game.words(card) if card is not None else self.game.note)

    def _clicked(self, event) -> None:
        there = self._where(event)
        if not there or not self.begun or self.game.turn != YOU:
            return
        if there[0] == "hand":
            self._chosen = None if self._chosen == there[1] else there[1]
            self._paint()
        elif self._chosen is not None and self.game.cell(*there[1:]) is None:
            self.lay(self._chosen, *there[1:])
            self._go_on()
