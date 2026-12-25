"""Battle Calculator of Record Keeper: damage, turn times and gauge from the rules that were checked beside the game's program."""
from __future__ import annotations

from ...gui_core.base import TabBase
from ...gui_stub import tk, ttk
from .battle import HASTE, KINDS, ROWS, STATS, Attack, curve, percents, reckon

HINT = ("Factor: percent of one hit; the game never shows it, and it is in no table here, since the server sent it with the fight. Boosts and breaks: percents apart, such as "
        "\"30 50\" and \"-50 -40\"; they multiply, and are bent beyond the game's limits. Element: 100 normal, more for a weakness, 0 none, below 0 absorbed.")


class CalculatorTab(TabBase):
    LABEL = "Battle Calculator"

    def __init__(self, parent, data):
        super().__init__(parent, data)
        self.vars = {}
        body = ttk.Panedwindow(self, orient="horizontal")
        body.pack(fill="both", expand=True, padx=8, pady=8)
        left = ttk.Frame(body)
        self._group(left, "Attack", (("kind", "Kind", list(KINDS.values()), "Physical"), ("stat", "Attacker's ATK", None, "600"), ("factor", "Factor of a hit, %", None, "200"),
                                     ("boosts", "Boosts, %", None, ""), ("critical", "Critical hit, %", None, "150"), ("targets", "Targets", None, "1"), ("rows", "Rows", list(ROWS), "front to front"),
                                     ("ranged", "Ranged", bool, False), ("levels", "Limit raised, levels", [str(i) for i in range(10)], "0")))
        self._group(left, "Target", (("foe", "Is an enemy", bool, True), ("guard", "DEF", None, "5000"), ("breaks", "Breaks and boosts, %", None, ""), ("element", "Takes of the element, %", None, "100"),
                                     ("defending", "Defends", bool, False), ("eva", "EVA", None, "0")))
        self._group(left, "Element and chain", (("equip", "Equipment adds, %", None, "0"), ("attach", "Attached element adds, %", None, "0"), ("chain", "Chain, hit number", None, "0"), ("chain_field", "Chain's field adds, %", None, "0")))
        self._group(left, "Time and gauge", (("speed", "SPD", None, "160"), ("haste", "Haste", list(HASTE), "none"), ("points", "Soul Break points of the ability", None, "0"), ("weakness", "Found a weakness", bool, False),
                                             ("acc", "ACC", None, "100")))
        body.add(left, weight=1)
        right = ttk.Frame(body)
        self.big = ttk.Label(right, text="", font=("TkDefaultFont", 18, "bold"))
        self.big.pack(anchor="w")
        self.small = ttk.Label(right, text="")
        self.small.pack(anchor="w", pady=(0, 8))
        self.table = ttk.Treeview(right, columns=("value",), show="tree headings", height=9, selectmode="none")
        self.table.heading("#0", text="What")
        self.table.heading("value", text="Value")
        self.table.column("#0", width=230, stretch=False)
        self.table.column("value", width=380)
        self.table.pack(fill="x")
        ttk.Label(right, text="Least damage when the attacker's stat grows").pack(anchor="w", pady=(10, 2))
        self.plot = tk.Canvas(right, height=220, highlightthickness=0, bg="#20232a")
        self.plot.pack(fill="both", expand=True)
        self.plot.bind("<Configure>", lambda _e: self._reckon())
        ttk.Label(right, text=HINT, wraplength=640, justify="left", style="Muted.TLabel").pack(anchor="w", pady=(8, 0))
        body.add(right, weight=2)
        self._reckon()

    def _group(self, parent, title, rows):
        frame = ttk.LabelFrame(parent, text=title)
        frame.pack(fill="x", pady=(0, 6))
        for i, (key, label, values, start) in enumerate(rows):
            if values is bool:
                self.vars[key] = tk.BooleanVar(value=start)
                ttk.Checkbutton(frame, text=label, variable=self.vars[key], command=self._reckon).grid(row=i, column=0, columnspan=2, sticky="w", padx=6, pady=1)
                continue
            name = ttk.Label(frame, text=label)
            name.grid(row=i, column=0, sticky="w", padx=6, pady=1)
            if key in ("stat", "guard"):
                setattr(self, key + "_label", name)
            self.vars[key] = tk.StringVar(value=start)
            box = ttk.Combobox(frame, textvariable=self.vars[key], values=values, state="readonly", width=15) if values else ttk.Entry(frame, textvariable=self.vars[key], width=17)
            box.grid(row=i, column=1, sticky="e", padx=6, pady=1)
            self.vars[key].trace_add("write", lambda *_a: self._reckon())
        frame.columnconfigure(1, weight=1)

    def attack(self) -> Attack:
        """What the fields say; ``ValueError`` names the field that is no number."""
        given = {}
        for key, var in self.vars.items():
            value = var.get()
            if key == "kind":
                given[key] = next(k for k, label in KINDS.items() if label == value)
            elif key in ("boosts", "breaks"):
                given[key] = self._read(key, value, percents)
            elif isinstance(value, bool) or key in ("rows", "haste"):
                given[key] = value
            else:
                given[key] = self._read(key, value, float)
        if given["stat"] <= 0 or given["guard"] <= 0 or given["speed"] <= 0:
            raise ValueError("The stats must be above 0.")
        return Attack(**{**given, "targets": max(1, int(given["targets"])), "chain": max(0, int(given["chain"])), "levels": int(given["levels"])})

    @staticmethod
    def _read(key, text, how):
        try:
            return how(text or "0") if how is float else how(text)
        except ValueError:
            raise ValueError(f"\"{text}\" is not a number ({key.replace('_', ' ')}).") from None

    def _reckon(self):
        if not hasattr(self, "plot"):
            return
        try:
            a = self.attack()
            result = reckon(a)
        except (ValueError, OverflowError, ZeroDivisionError) as exc:
            self.big.config(text="-")
            self.small.config(text=str(exc))
            return
        self.stat_label.config(text=f"Attacker's {STATS[a.kind][0]}")
        self.guard_label.config(text=STATS[a.kind][1])
        low, high = result.normal
        word = "damage" if high > 0 else "healed: absorbed" if high < 0 else "damage"
        span = lambda pair: f"{abs(pair[0]):,}" if pair[0] == pair[1] else f"{min(map(abs, pair)):,} to {max(map(abs, pair)):,}"
        self.big.config(text=f"{span((low, high))} {word}")
        self.small.config(text=f"critical hit: {span(result.critical)}" if a.kind == "physical" else "magic has no critical hits by itself, and never misses by chance")
        self.table.delete(*self.table.get_children())
        for what, value in result.lines:
            self.table.insert("", "end", text=what, values=(value,))
        self._curve(a)

    def _curve(self, a):
        canvas = self.plot
        canvas.delete("all")
        wide, high = canvas.winfo_width(), canvas.winfo_height()
        if wide < 120 or high < 80:
            return
        top = max(1000, a.stat * 2)
        points = curve(a, "stat", [top * i / 60 for i in range(1, 61)])
        most = max(max(abs(v) for v in points.values()), 1)
        x, y = lambda v: 60 + (wide - 80) * v / top, lambda v: high - 24 - (high - 44) * abs(v) / most
        for part in (0, .5, 1):
            canvas.create_line(60, y(most * part), wide - 20, y(most * part), fill="#3a3f4a")
            canvas.create_text(54, y(most * part), text=f"{most * part:,.0f}", anchor="e", fill="#aab")
            canvas.create_text(x(top * part), high - 10, text=f"{top * part:,.0f}", fill="#aab")
        canvas.create_line(*[c for stat, value in points.items() for c in (x(stat), y(value))], fill="#7fb4ff", width=2)
        here = curve(a, "stat", [a.stat])[a.stat]
        canvas.create_oval(x(a.stat) - 4, y(here) - 4, x(a.stat) + 4, y(here) + 4, fill="#ffd166", outline="")
