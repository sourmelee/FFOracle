"""Battle Sandbox of Final Fantasy III for Nintendo DS: a battle played turn by turn by the rules that were run beside the cartridge (``sandbox.py``)."""
from __future__ import annotations

from ...gui_core.base import TabBase
from ...gui_stub import tk, ttk
from .battle import NONE
from .data import KEY, game_of
from .calculator import MISSING
from .sandbox import HEROES, LINE, RUN, Battle, Fighter, Order, Plan, encounter, outfit
from .tables import JOBS

EMPTY = "(empty)"
START = (2, 5, 4, 9)                        # a Warrior, a Black Mage, a White Mage and a Thief
STOCK = {5001: 20, 5002: 10}
GEAR = (("right", "Right hand", 0), ("left", "Left hand", 1), ("head", "Head", 2), ("body", "Body", 3), ("arms", "Arms", 4))
HINT = ("Every step is a rule that left the same bytes as the cartridge's own routine on a bench; the order of the steps in a turn is read from the program. The same seed and the same "
        "orders give the same battle. Not the same as at the console: the game's pictures draw from the same chance. A member's HP are grown level by level in the one job.")
NO_ORDER = "takes no order"


class SandboxTab(TabBase):
    LABEL = "Battle Sandbox"
    REFRESH_ON_OPEN = True

    def __init__(self, parent, data):
        super().__init__(parent, data)
        self.rules = self.battle = None
        self.members, self.orders, self.listed = [], [], {}
        body = ttk.Panedwindow(self, orient="horizontal")
        body.pack(fill="both", expand=True, padx=8, pady=8)
        body.add(self._build_setup(body), weight=1)
        body.add(self._build_battle(body), weight=3)

    # ------------------------------------------------------------- setup
    def _build_setup(self, parent):
        left = ttk.Frame(parent)
        book = ttk.Notebook(left)
        book.pack(fill="x")
        for i, job in enumerate(START):
            page = ttk.Frame(book)
            book.add(page, text=HEROES[i])
            kept = {"on": tk.BooleanVar(value=True), "job": tk.StringVar(value=f"{job} {JOBS[job]}"), "level": tk.StringVar(value="20"), "job_level": tk.StringVar(value="20"),
                    "back": tk.BooleanVar(value=job in (4, 5)), "boxes": {}, **{k: tk.StringVar(value=NONE) for k, _l, _p in GEAR}}
            ttk.Checkbutton(page, text="in the party", variable=kept["on"]).grid(row=0, column=0, sticky="w", padx=6)
            ttk.Checkbutton(page, text="back row", variable=kept["back"]).grid(row=0, column=1, sticky="w")
            self._row(page, 1, "Job", ttk.Combobox(page, textvariable=kept["job"], values=[f"{n} {name}" for n, name in enumerate(JOBS)], state="readonly", width=28))
            self._row(page, 2, "Level", ttk.Entry(page, textvariable=kept["level"], width=30))
            self._row(page, 3, "Job level", ttk.Entry(page, textvariable=kept["job_level"], width=30))
            for k, (slot, label, _place) in enumerate(GEAR):
                kept["boxes"][slot] = ttk.Combobox(page, textvariable=kept[slot], values=[NONE], state="readonly", width=28)
                self._row(page, 4 + k, label, kept["boxes"][slot])
            ttk.Button(page, text="Dress from shops", command=lambda i=i: self._dress(i)).grid(row=9, column=1, sticky="e", padx=6, pady=3)
            kept["job"].trace_add("write", lambda *_a, i=i: self._gear(i))
            page.columnconfigure(1, weight=1)
            self.members.append(kept)
        frame = ttk.LabelFrame(left, text="Against")
        frame.pack(fill="x", pady=6)
        self.vars = {"table": tk.StringVar(value="met by chance"), "battle": tk.StringVar(), "ground": tk.StringVar(value="1"), "guest": tk.StringVar(value=NONE),
                     "guns": tk.BooleanVar(), "seed": tk.StringVar(value="1")}
        box = ttk.Combobox(frame, textvariable=self.vars["table"], values=["met by chance", "of an event"], state="readonly", width=28)
        box.bind("<<ComboboxSelected>>", lambda _e: self._battles())
        self._row(frame, 0, "Battles", box)
        self.battles = ttk.Combobox(frame, textvariable=self.vars["battle"], width=28)
        self.battles.bind("<KeyRelease>", lambda _e: self._battles(self.vars["battle"].get()))
        self._row(frame, 1, "Battle", self.battles)
        self.grounds = ttk.Combobox(frame, textvariable=self.vars["ground"], state="readonly", width=28)
        self._row(frame, 2, "Ground", self.grounds)
        self.guests = ttk.Combobox(frame, textvariable=self.vars["guest"], state="readonly", width=28)
        self._row(frame, 3, "Guest", self.guests)
        self._row(frame, 4, "Seed of chance", ttk.Entry(frame, textvariable=self.vars["seed"], width=30))
        ttk.Checkbutton(frame, text="aboard the Invincible (her guns fire every turn)", variable=self.vars["guns"]).grid(row=5, column=0, columnspan=2, sticky="w", padx=6)
        frame.columnconfigure(1, weight=1)
        row = ttk.Frame(left)
        row.pack(fill="x")
        ttk.Button(row, text="Start the battle", command=self.start).pack(side="left")
        ttk.Button(row, text="Again, other chance", command=self._reseed).pack(side="left", padx=6)
        self.note = ttk.Label(left, text="", wraplength=360, justify="left")
        self.note.pack(anchor="w", pady=4)
        ttk.Label(left, text=HINT, wraplength=360, justify="left", style="Muted.TLabel").pack(anchor="w")
        return left

    @staticmethod
    def _row(parent, row, label, widget):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", padx=6, pady=1)
        widget.grid(row=row, column=1, sticky="ew", padx=6, pady=1)

    def _build_battle(self, parent):
        right = ttk.Frame(parent)
        self.state = ttk.Treeview(right, columns=("hp", "states"), show="tree headings", height=10, selectmode="none")
        for column, text, width in (("#0", "who", 200), ("hp", "HP", 140), ("states", "states", 360)):
            self.state.heading(column, text=text)
            self.state.column(column, width=width, stretch=column == "states")
        self.state.tag_configure("down", foreground="#888")
        self.state.pack(fill="x")
        frame = ttk.LabelFrame(right, text="Orders for the turn")
        frame.pack(fill="x", pady=6)
        for i in range(4):
            kept = {"name": ttk.Label(frame, text=HEROES[i], width=10), **{k: tk.StringVar() for k in ("kind", "what", "target")}, "boxes": {}, "listed": {}}
            kept["name"].grid(row=i, column=0, sticky="w", padx=6)
            for column, (key, width) in enumerate((("kind", 16), ("what", 32), ("target", 22)), 1):
                box = kept["boxes"][key] = ttk.Combobox(frame, textvariable=kept[key], state="disabled", width=width)
                box.grid(row=i, column=column, sticky="ew", padx=3, pady=1)
            kept["boxes"]["kind"].bind("<<ComboboxSelected>>", lambda _e, i=i: self._ordered(i))
            self.orders.append(kept)
        frame.columnconfigure(2, weight=1)
        row = ttk.Frame(right)
        row.pack(fill="x")
        self.play_button = ttk.Button(row, text="Play the turn", command=self.play)
        self.play_button.pack(side="left")
        self.end_button = ttk.Button(row, text="Play to the end with these orders", command=self.play_out)
        self.end_button.pack(side="left", padx=6)
        holder = ttk.Frame(right)
        holder.pack(fill="both", expand=True, pady=6)
        self.story = tk.Text(holder, wrap="word", height=16, state="disabled")
        scroll = ttk.Scrollbar(holder, orient="vertical", command=self.story.yview)
        self.story.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.story.pack(side="left", fill="both", expand=True)
        for tag, options in (("turn", {"font": ("TkDefaultFont", 10, "bold"), "spacing1": 6}), ("end", {"font": ("TkDefaultFont", 10, "bold")}), ("note", {"lmargin1": 24, "lmargin2": 24}),
                             ("act", {"lmargin1": 12, "lmargin2": 24})):
            self.story.tag_configure(tag, **options)
        return right

    # -------------------------------------------------------------- lists
    def on_data_change(self):
        game = game_of(self.data, KEY)
        rules = game.rules if game else None
        if rules is self.rules and rules is not None:
            return
        self.rules, self.battle = rules, None
        self.note.config(text="" if rules else MISSING)
        if rules is not None:
            self.game = game
            for i in range(4):
                self._gear(i)
                self._dress(i)
            self._battles()
            self.vars["battle"].set(self.battles.cget("values")[0])
            self.guests.configure(values=[NONE] + [f"{n} {self._guest(n)}" for n in sorted(rules.T.guests)])
            self.grounds.configure(values=[f"{row.id} {row.name}".strip() for row in game.tables.rows("geography")])
            self.vars["ground"].set(self.grounds.cget("values")[1])
        self._show()

    def _guest(self, number):
        from ..ffsentinel import tool
        return tool("ff3_nds_maps").GUESTS.get(number, "")

    def _battles(self, query=""):
        """The battles of the chosen table; what is typed narrows the list."""
        if self.rules is None:
            return
        event = self.vars["table"].get() == "of an event"
        if event not in self.listed:
            reader = self.game.plans.reader
            table = "event_monster_party_table" if event else "monster_party_table"
            named = ((row.id, reader.battle(row.id, event)) for row in self.game.tables.rows(table))
            self.listed[event] = [f"{number} {foes}" for number, foes in named if foes]            # some rows hold no monster
        rows = [r for r in self.listed[event] if query.lower() in r.lower()]
        self.battles.configure(values=rows)
        if not query and rows:
            self.vars["battle"].set(rows[0])

    def _gear(self, i):
        """What the chosen job may hold and wear."""
        if self.rules is None:
            return
        kept, R, T = self.members[i], self.rules.R, self.rules.T
        job = self.rules.number(kept["job"].get())
        for slot, _label, place in GEAR:
            values = [c for c in self.rules.choices(slot) if c == NONE or R.may_wear(T, job, place, self.rules.number(c))]
            kept["boxes"][slot].configure(values=values)
            if kept[slot].get() not in values:
                kept[slot].set(NONE)

    def _dress(self, i):
        if self.rules is None:
            return
        kept = self.members[i]
        try:
            things = outfit(self.rules, self.rules.number(kept["job"].get()), int(kept["level"].get()))
        except ValueError:
            self.note.config(text="A level is a number from 1 to 99.")
            return
        for slot, number in things.items():
            kept[slot].set(next((c for c in kept["boxes"][slot].cget("values") if self.rules.number(c) == number and number), NONE))

    # ------------------------------------------------------------- battle
    def plan(self) -> Plan:
        """What the fields say; ``ValueError`` says which of them is wrong."""
        party, number = [], self.rules.number
        for i, kept in enumerate(self.members):
            if not kept["on"].get():
                party.append(None)
                continue
            try:
                level, job_level = int(kept["level"].get()), int(kept["job_level"].get())
            except ValueError:
                raise ValueError(f"{HEROES[i]}: level and job level are numbers.") from None
            if not 1 <= level <= 99 or not 1 <= job_level <= 99:
                raise ValueError(f"{HEROES[i]}: level and job level are 1 to 99.")
            things = {slot: number(kept[slot].get()) for slot, _l, _p in GEAR}
            if not self.rules.R.hands_agree(self.rules.T, things["right"], things["left"]):
                raise ValueError(f"{HEROES[i]}: a harp needs both hands, a bow only arrows beside it, arrows a bow.")
            party.append(Fighter(HEROES[i], number(kept["job"].get()), level, job_level, back=kept["back"].get(), **things))
        try:
            seed = int(self.vars["seed"].get())
        except ValueError:
            raise ValueError("The seed is a number.") from None
        event = self.vars["table"].get() == "of an event"
        guest = self.vars["guest"].get()
        return Plan(party, encounter(self.rules, number(self.vars["battle"].get()), event, seed), number(self.vars["ground"].get()), None if guest == NONE else number(guest),
                    self.vars["guns"].get(), event, dict(STOCK), seed)

    def start(self):
        if self.rules is None:
            return
        try:
            self.battle = Battle(self.rules, self.plan())
            self.note.config(text="")
        except ValueError as exc:
            self.battle = None
            self.note.config(text=str(exc))
        self._show(fresh=True)

    def _reseed(self):
        try:
            self.vars["seed"].set(str(int(self.vars["seed"].get()) + 1))
        except ValueError:
            self.vars["seed"].set("1")
        self.start()

    def _show(self, fresh=False):
        """The state of everybody, the orders that can be given, and the story so far."""
        battle = self.battle
        self.state.delete(*self.state.get_children())
        for place, name, hp, states in battle.rows() if battle else ():
            down = place in battle.down()
            self.state.insert("", "end", iid=str(place), text=name, values=("" if down and place > 3 else hp, "fallen" if down and place > 3 else states), tags=("down",) if down else ())
        for i in range(4):
            self._offer(i, fresh)
        going = battle is not None and not battle.result
        for button in (self.play_button, self.end_button):
            button.configure(state="normal" if going else "disabled")
        self.story.configure(state="normal")
        self.story.delete("1.0", "end")
        for kind, text in battle.lines if battle else ():
            self.story.insert("end", text + "\n", kind)
        self.story.configure(state="disabled")
        self.story.see("end")

    def _offer(self, i, fresh=False):
        kept, battle = self.orders[i], self.battle
        can = battle is not None and not battle.result and battle.can_be_told(i)
        kept["boxes"]["kind"].configure(state="readonly" if can else "disabled")
        if not can:
            present = battle is not None and i in battle.fight.battlers and not battle.result
            for key in ("kind", "what", "target"):
                kept[key].set(NO_ORDER if present and key == "kind" else "")
                kept["boxes"][key].configure(state="disabled")
            return
        kept["listed"]["kind"] = {name: kind for kind, name in battle.commands(i)}
        names = list(kept["listed"]["kind"])
        kept["boxes"]["kind"].configure(values=names)
        if fresh or kept["kind"].get() not in names or kept["listed"]["kind"][kept["kind"].get()] == LINE:
            kept["kind"].set(names[0])
        self._ordered(i)

    def _ordered(self, i):
        """Offer what goes with the chosen command."""
        kept, battle = self.orders[i], self.battle
        kind = kept["listed"]["kind"].get(kept["kind"].get(), 1)
        what = kept["listed"]["what"] = {name: number for number, name in battle.choices(i, kind)}
        targets = battle.targets(i, kind)
        for key, values in (("what", list(what)), ("target", targets)):
            chosen = kept[key].get()
            if key == "what" and chosen:                   # the count behind a name changes from turn to turn
                chosen = next((v for v in values if v.split(" (")[0].split(" x")[0] == chosen.split(" (")[0].split(" x")[0]), chosen)
            kept["boxes"][key].configure(values=values, state="readonly" if values else "disabled")
            kept[key].set(chosen if chosen in values else values[0] if values else "")

    def told(self) -> dict:
        out = {}
        for i, kept in enumerate(self.orders):
            if self.battle.can_be_told(i):
                kind = kept["listed"]["kind"].get(kept["kind"].get(), 1)
                out[i] = Order(kind, kept["listed"]["what"].get(kept["what"].get(), 0), kept["target"].get())
        return out

    def play(self):
        if self.battle is None or self.battle.result:
            return
        self.battle.play(self.told())
        self._show()

    def play_out(self):
        """The same orders turn after turn; a target that fell gives way to the first that stands, and nobody changes row or runs more than once."""
        while self.battle is not None and not self.battle.result:
            self.battle.play({i: Order(1, 0, o.target) if o.kind in (LINE, RUN) and self.battle.turns else o for i, o in self.told().items()})
            for i in range(4):
                self._offer(i)
        self._show()
