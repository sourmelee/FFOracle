"""Battle Calculator of Final Fantasy III for Nintendo DS: a member's numbers, a blow, a spell, the chances of the commands, who acts
first in a turn, and what a monster leaves, from the rules that were run beside the cartridge's own routines (``battle.py``)."""
from __future__ import annotations

from ...gui_core.base import TabBase
from ...gui_stub import tk, ttk
from .battle import NONE, TRIES, Setup
from .data import KEY, game_of
from .tables import JOBS

MISSING = "Load the cartridge of Final Fantasy III for Nintendo DS (.nds, USA) in Project > Sources."
HINT = ("Every rule here gave the same bytes as the cartridge's own routine on a bench (FFSentinel, docs/games/ff3-nds-rules.md). A rule with chance in it is "
        f"tried {TRIES:,} times with draws from a fixed seed, so the same choices always show the same numbers. The lists of gear offer what the "
        "job may wear; any spell can be tried. Not asked: the skill of a hand beyond the job level given, and what magic or states added before the blow. "
        "The most HP of a member come from the levels it gained one by one and are not shown.")
#: (key, label, what the box offers or None for a number, start)
MEMBER = (("job", "Job", "job", "2 Warrior"), ("level", "Level", None, "20"), ("job_level", "Job level", None, "20"), ("right", "Right hand", "right", NONE),
          ("left", "Left hand", "left", NONE), ("head", "Head", "head", NONE), ("body", "Body", "body", NONE), ("arms", "Arms", "arms", NONE), ("back", "Back row", bool, False))
TARGET = (("monster", "Monster", "monster", "1 Goblin"), ("spell", "Spell", "spell", NONE), ("targets", "Targets of the spell", None, "1"),
          ("failures", "Failed tries to run", None, "0"))


class CalculatorTab(TabBase):
    LABEL = "Battle Calculator"
    REFRESH_ON_OPEN = True
    #: what a page for another game of this program changes
    MISSING, HINT, MEMBER, TARGET, NUMBERS, LEADER = MISSING, HINT, MEMBER, TARGET, ("level", "job_level", "targets", "failures"), "job"

    def __init__(self, parent, data):
        super().__init__(parent, data)
        self.vars, self.boxes, self.rules = {}, {}, None
        body = ttk.Panedwindow(self, orient="horizontal")
        body.pack(fill="both", expand=True, padx=8, pady=8)
        left = ttk.Frame(body)
        self._group(left, "Member", self.MEMBER)
        self._group(left, "Against", self.TARGET)
        body.add(left, weight=1)
        right = ttk.Frame(body)
        self.big = ttk.Label(right, text="", font=("TkDefaultFont", 18, "bold"))
        self.big.pack(anchor="w")
        self.small = ttk.Label(right, text="")
        self.small.pack(anchor="w", pady=(0, 8))
        holder = ttk.Frame(right)
        holder.pack(fill="both", expand=True)
        self.table = ttk.Treeview(holder, columns=("value",), show="tree headings", height=24, selectmode="none")
        scroll = ttk.Scrollbar(holder, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.table.heading("#0", text="What")
        self.table.heading("value", text="Value")
        self.table.column("#0", width=230, stretch=False)
        self.table.column("value", width=460)
        self.table.pack(side="left", fill="both", expand=True)
        ttk.Label(right, text=self.HINT, wraplength=680, justify="left", style="Muted.TLabel").pack(anchor="w", pady=(8, 0))
        body.add(right, weight=2)
        self.vars[self.LEADER].trace_add("write", lambda *_a: self._gear())

    def _group(self, parent, title, rows):
        frame = ttk.LabelFrame(parent, text=title)
        frame.pack(fill="x", pady=(0, 6))
        for i, (key, label, values, start) in enumerate(rows):
            if values is bool:
                self.vars[key] = tk.BooleanVar(value=start)
                ttk.Checkbutton(frame, text=label, variable=self.vars[key], command=self._reckon).grid(row=i, column=0, columnspan=2, sticky="w", padx=6, pady=1)
                continue
            ttk.Label(frame, text=label).grid(row=i, column=0, sticky="w", padx=6, pady=1)
            self.vars[key] = tk.StringVar(value=start)
            if values:
                box = self.boxes[values] = ttk.Combobox(frame, textvariable=self.vars[key], values=[start], state="readonly", width=30)
            else:
                box = ttk.Entry(frame, textvariable=self.vars[key], width=32)
            box.grid(row=i, column=1, sticky="e", padx=6, pady=1)
            self.vars[key].trace_add("write", lambda *_a: self._reckon())
        frame.columnconfigure(1, weight=1)

    def _game(self):
        return game_of(self.data, KEY)

    def on_data_change(self):
        game = self._game()
        self.rules = game.rules if game else None
        if self.rules is not None:
            for what, box in self.boxes.items():
                box.configure(values=self.rules.choices(what))
            self._gear()
        self._reckon()

    def _worn(self, place, slot) -> list:
        """What the chosen job may hold or wear there."""
        job = self.rules.number(self.vars["job"].get())
        return [c for c in self.rules.choices(slot) if c == NONE or self.rules.R.may_wear(self.rules.T, job, place, self.rules.number(c))]

    def _gear(self):
        """Offer what may be held and worn, and put away what may not."""
        if self.rules is None:
            return
        for place, slot in enumerate(("right", "left", "head", "body", "arms")):
            values = self._worn(place, slot)
            self.boxes[slot].configure(values=values)
            if self.vars[slot].get() not in values:
                self.vars[slot].set(NONE)

    def _given(self) -> dict:
        """What the fields say; ``ValueError`` names the field that is no number."""
        given = {}
        for key, var in self.vars.items():
            value = var.get()
            if isinstance(value, bool):
                given[key] = value
            elif key in self.NUMBERS:
                try:
                    given[key] = int(value or "0")
                except ValueError:
                    raise ValueError(f"\"{value}\" is not a number ({key.replace('_', ' ')}).") from None
            else:
                given[key] = self.rules.number(value)
        return given

    def setup(self) -> Setup:
        given = self._given()
        if not 1 <= given["level"] <= 99 or not 1 <= given["job_level"] <= 99:
            raise ValueError("Level and job level are 1 to 99.")
        if not 0 <= given["job"] < len(JOBS) or given["monster"] not in self.rules.monsters:
            raise ValueError("Choose a job and a monster.")
        return Setup(**given)

    def _groups(self, s):
        """The parts of the table below the blow."""
        return [("The member", self.rules.sheet(s)), ("Chances", self.rules.chances(s)), ("A turn", self.rules.turn(s)), ("What it leaves", self.rules.rewards(s))]

    def _reckon(self):
        if not hasattr(self, "table"):
            return
        self.table.delete(*self.table.get_children())
        if self.rules is None:
            self.big.config(text="-")
            self.small.config(text=self.MISSING)
            return
        try:
            s = self.setup()
            head, below, lines = self.rules.blow(s)
            spell = self.rules.spell(s)
            groups = [("A blow", lines), *self._groups(s)]
            if spell is not None:
                groups.insert(1, ("The spell", [("What it shows", spell[0]), *spell[1]]))
        except (ValueError, KeyError, OverflowError, ZeroDivisionError) as exc:
            self.big.config(text="-")
            self.small.config(text=str(exc))
            return
        self.big.config(text=head)
        self.small.config(text=below)
        for title, rows in groups:
            node = self.table.insert("", "end", text=title, open=True)
            for what, value in rows:
                self.table.insert(node, "end", text=what, values=(value,))
