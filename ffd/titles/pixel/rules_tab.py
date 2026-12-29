"""Rules of Battle of a Pixel Remaster: each rule in words, and a place to try it. The rules are ``rules.py``'s; no game file is needed."""
from __future__ import annotations

from ...gui_core.base import TabBase
from ...gui_stub import messagebox, tk, ttk
from .rules import GROUPS, TRIES, changed, in_short, rows, rules, typed

HINT = (f"A case is made up of plain numbers; forty of each rule were answered by the game's own program too, and the rule gave the same answers with the same chance. Double-click a value to change it. "
        f"Where chance is in it, the rule is asked {TRIES:,} times with chance from fixed seeds, so the same case always shows the same numbers.")
MOST = 14                                  # answers shown


class RulesTab(TabBase):
    LABEL = "Rules of Battle"
    REFRESH_ON_OPEN = True
    NUMBER = 1

    def __init__(self, parent, data):
        super().__init__(parent, data)
        self.rule, self.case, self.number = None, None, 0
        body = ttk.Panedwindow(self, orient="horizontal")
        body.pack(fill="both", expand=True, padx=8, pady=8)
        self.list = ttk.Treeview(body, show="tree", selectmode="browse")
        self.list.column("#0", width=390)
        self.list.bind("<<TreeviewSelect>>", lambda _e: self._choose())
        body.add(self.list, weight=1)
        self.book = ttk.Notebook(body)
        body.add(self.book, weight=3)

        words = ttk.Frame(self.book)
        self.book.add(words, text="In words")
        self.text = tk.Text(words, wrap="word", state="disabled", padx=10, pady=8, relief="flat")
        bar = ttk.Scrollbar(words, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        self.text.tag_configure("head", font=("TkDefaultFont", 12, "bold"))
        self.text.tag_configure("muted", foreground="gray45")

        trying = ttk.Frame(self.book)
        self.book.add(trying, text="Try it")
        top = ttk.Frame(trying)
        top.pack(fill="x", pady=(6, 4))
        for text, step in (("Case before", -1), ("Next case", 1)):
            ttk.Button(top, text=text, command=lambda s=step: self._case(self.number + s)).pack(side="left", padx=(0, 6))
        self.which = ttk.Label(top, text="")
        self.which.pack(side="left", padx=6)
        self.short = ttk.Label(trying, text="", font=("TkDefaultFont", 11, "bold"))
        self.short.pack(anchor="w", pady=(0, 4))
        self.chance = ttk.Label(trying, text="", style="Muted.TLabel")
        panes = ttk.Panedwindow(trying, orient="horizontal")
        panes.pack(fill="both", expand=True)
        self.inputs = self._table(panes, (("value", "Value", 220),), "What goes in", 260)
        self.inputs.bind("<Double-1>", lambda e: self._edit(self.inputs.identify_row(e.y)))
        self.inputs.bind("<Return>", lambda _e: self._edit(self.inputs.focus()))
        self.answers = self._table(panes, (("share", "How often", 90),), "What comes out", 380)
        self.chance.pack(anchor="w", pady=(4, 0))
        ttk.Label(trying, text=HINT, wraplength=860, justify="left", style="Muted.TLabel").pack(anchor="w", pady=(6, 4))

    @staticmethod
    def _table(panes, columns, first, width):
        holder = ttk.Frame(panes)
        tree = ttk.Treeview(holder, columns=[c for c, _t, _w in columns], show="tree headings", selectmode="browse")
        bar = ttk.Scrollbar(holder, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=bar.set)
        tree.heading("#0", text=first)
        tree.column("#0", width=width)
        for c, text, w in columns:
            tree.heading(c, text=text)
            tree.column(c, width=w)
        bar.pack(side="right", fill="y")
        tree.pack(side="left", fill="both", expand=True)
        panes.add(holder, weight=1)
        return tree

    # ------------------------------------------------------------ the list
    def on_data_change(self):
        if self.list.get_children():
            return                                          # the rules do not hang on a file
        for group in GROUPS:
            members = [(i, r) for i, r in enumerate(rules(self.NUMBER)) if r.group == group]
            if members:
                self.list.insert("", "end", iid=group, text=group, open=True)
                for i, r in members:
                    self.list.insert(group, "end", iid=str(i), text=r.title)
        self.list.selection_set("0")

    def _choose(self):
        chosen = self.list.selection()
        if not chosen or not chosen[0].isdigit():
            return
        self.rule = rules(self.NUMBER)[int(chosen[0])]
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("end", self.rule.heading + "\n\n", "head")
        self.text.insert("end", self.rule.words + "\n\n")
        self.text.insert("end", "The rule as a function\n\n", "head")
        self.text.insert("end", self.rule.about + "\n\n")
        self.text.insert("end", "Routines of the program: " + ", ".join(self.rule.routines) + "\n"
                         "From FFSentinel, docs/games/pr-rules.md; the sections it speaks of are there.", "muted")
        self.text.configure(state="disabled")
        self._case(0)

    # ----------------------------------------------------------- a case
    def _case(self, number):
        if self.rule is None:
            return
        self.number = number % len(self.rule.kept)
        self.case = self.rule.case(self.number)
        self._show()

    def _show(self):
        same = self.case == self.rule.case(self.number)
        self.which.configure(text=f"case {self.number + 1} of {len(self.rule.kept)}" + (f"; the program answered {self.rule.as_the_program(self.number)!r}" if same else ", changed"))
        self.inputs.delete(*self.inputs.get_children())
        for i, (name, part) in enumerate(zip(self.rule.inputs, self.case)):
            name = "" if name in ("s", "m") or name.startswith("part ") else name
            lines = rows(part, (i,))
            alone = len(lines) == 1 and lines[0][0] == (i,)
            if not alone:
                self.inputs.insert("", "end", iid=f"part{i}", text=name or "what is given", open=True)
            for path, value in lines:
                label = (name or "what is given") if alone else ", ".join(str(p) if not isinstance(p, int) or isinstance(self._at(path[:-1]), dict) else f"no. {p + 1}" for p in path[1:])
                self.inputs.insert("" if alone else f"part{i}", "end", iid=repr(path), text=label, values=(repr(value) if not isinstance(value, str) else value,))
        self._answer()

    def _at(self, path):
        value = self.case
        for p in path:
            value = value[p]
        return value

    def _answer(self):
        self.answers.delete(*self.answers.get_children())
        self.short.configure(text="")
        self.chance.configure(text="")
        put = lambda text, share="", **k: self.answers.insert("", "end", text=text, values=(share,), **k)
        try:
            found = self.rule.spread(self.case)
        except Exception as exc:                            # a case the user changed may ask for what no game has
            put(f"The rule cannot answer this: {exc}")
            return
        total = sum(found.values())
        self.short.configure(text=in_short(self.rule, found))
        for text, many in found.most_common(MOST):
            put(text, "always" if total == many else f"{100 * many / total:.1f} %")
        if len(found) > MOST:
            put(f"and {len(found) - MOST} other answers", f"{100 * sum(m for _t, m in found.most_common()[MOST:]) / total:.1f} %")
        drawn = self.rule.answer(self.case)[1]
        if drawn:
            self.chance.configure(text="Chance drawn, one time: " + ", ".join(
                f"{fell if isinstance(fell, int) else round(fell, 3)} of {a} to {b - 1 if isinstance(b, int) else b}" for a, b, fell in drawn[:7]) + (f" and {len(drawn) - 7} more" if len(drawn) > 7 else ""))

    def _edit(self, row):
        if not row or row.startswith("part"):
            return
        path = next((p for i in range(len(self.rule.inputs)) for p, _v in rows(self.case[i], (i,)) if repr(p) == row), None)
        if path is None:
            return
        from tkinter import simpledialog
        before = self._at(path)
        text = simpledialog.askstring(self.LABEL, f"{self.inputs.item(row, 'text')}:", initialvalue=before if isinstance(before, str) else repr(before), parent=self)
        if text is None:
            return
        try:
            self.change(path, text)
        except ValueError as exc:
            messagebox.showerror(self.LABEL, str(exc), parent=self)

    def change(self, path, text):
        self.case = changed(self.case, path, typed(text, self._at(path)))
        self._show()


__all__ = ["RulesTab"]
