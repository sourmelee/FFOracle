"""The Sources page: pick a game, see one card per edition and one field per file.

What the fields are and where a file belongs is in ``sources``; this module only shows it.
"""

from __future__ import annotations

from pathlib import Path

from .. import theme
from ..gui_core import editions
from ..gui_core.base import TabBase
from ..gui_core.scroll_frame import ScrollFrame
from ..gui_stub import filedialog, messagebox, ttk
from . import sources

_CARDS_OF = {game: [c for c in sources.CARDS if editions.BY_KEY[c.edition].game == game] for game in editions.games()}
_ALL = ("All files", "*.*")
_NARROW = 560                              # below this width buttons move under the text and chapters into one column
_EMPTY, _FULL = "\u25cb", "\u25cf"         # an outlined and a filled circle


class _Row:
    """One field: name, what it is for or what is loaded, and its buttons."""

    def __init__(self, page, parent, field, line, column=0, small=False):
        self.page, self.field, self.small = page, field, small
        self.mark = ttk.Label(parent, text=_EMPTY, style="CardMuted.TLabel")
        name = ttk.Frame(parent, style="CardRow.TFrame")
        ttk.Label(name, text=field.label, style="Card.TLabel", font=None if small else page.bold).pack(side="left")
        if not small:
            hint = " ".join(field.extensions) + " or folder" * field.folder + ", optional" * field.optional
            ttk.Label(name, text=hint, style="CardMuted.TLabel").pack(side="left", padx=(6, 0))
        self.note = ttk.Label(parent, style="CardMuted.TLabel")
        self.buttons = ttk.Frame(parent, style="CardRow.TFrame")
        button = lambda text, command: ttk.Button(self.buttons, text=text, command=command, style="Small.TButton")
        self.choose = button("Choose…", self._choose)
        self.folder = button("Folder…", self._choose_folder) if field.folder else None
        self.remove = button("Remove", lambda: page.remove(field))
        if small:
            self.mark.grid(row=line, column=column, padx=(10, 6))
            name.grid(row=line, column=column + 1, sticky="w")
            self.note.grid(row=line, column=column + 2, sticky="w", padx=8)
            self.buttons.grid(row=line, column=column + 3, sticky="e", padx=(6, 10), pady=2)
            return
        self.mark.grid(row=line, column=0, sticky="n", padx=(10, 6), pady=(7, 0))
        name.grid(row=line, column=1, sticky="w", pady=(7, 0))
        self.note.grid(row=line + 1, column=1, columnspan=2, sticky="w", pady=(0, 7))
        if page.narrow:
            self.buttons.grid(row=line + 2, column=1, columnspan=3, sticky="w", pady=(0, 8))
        else:
            self.buttons.grid(row=line, column=3, rowspan=2, sticky="e", padx=(6, 10))

    def refresh(self):
        found = sources.state(self.page.data, self.field)
        name = Path(found.path).name if found else ""
        self.mark.configure(text=_FULL if found else _EMPTY, style="CardGood.TLabel" if found else "CardMuted.TLabel")
        if found:
            text = name if self.small or not found.note else f"{name}  ({found.note})"
        else:
            text = self.field.what
        self.note.configure(text=_short(text, 26 if self.small else 78), style="Card.TLabel" if found else "CardMuted.TLabel")
        shown = [self.remove] if found and self.small else [self.choose, self.folder] + [self.remove] * bool(found)
        self.choose.configure(text="Replace…" if found else "Choose…")
        for button in (self.choose, self.folder, self.remove):
            if button is not None:
                button.pack_forget()
        for button in shown:
            if button is not None:
                button.pack(side="left", padx=(0, 4) if self.page.narrow and not self.small else (4, 0))

    def _choose(self):
        field = self.field
        path = filedialog.askopenfilename(
            title=f"Choose: {self.page.name_of(field)}",
            filetypes=[(" ".join(field.extensions), sources.pattern(field.extensions)), _ALL])
        if path:
            self.page.add([path], field)

    def _choose_folder(self):
        path = filedialog.askdirectory(title=f"Choose the folder of extracted files: {self.page.name_of(self.field)}")
        if path:
            self.page.add([path], self.field)


class FilesTab(TabBase):
    LABEL = "Files"
    WANTS_APP = True                       # the page and the game picker of the window follow each other

    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.app = app if hasattr(app, "choose_edition") else None
        self.bold, self.title_font = theme.bold_font(self), theme.bold_font(self, 1.4)
        self.game = self.app.edition.game if self.app else editions.games()[0]
        self._rows, self._more, self.narrow = [], False, False
        self._build()
        self._show_game()

    def _build(self):
        top = ttk.Frame(self, padding=(12, 10, 12, 4))
        top.pack(fill="x")
        ttk.Label(top, text="Game files", font=self.title_font).grid(row=0, column=0, sticky="w")
        ttk.Label(top, text="Add files… finds the right field by itself. Or choose each file in its field.",
                  style="Muted.TLabel").grid(row=1, column=0, sticky="w")
        self.clear_button = ttk.Button(top, text="Remove all", command=self.remove_all)
        self.clear_button.grid(row=0, column=1, rowspan=2, padx=6)
        ttk.Button(top, text="Add files…", command=self.choose_files).grid(row=0, column=2, rowspan=2)
        top.grid_columnconfigure(0, weight=1)
        self.message = ttk.Frame(self, padding=(12, 0, 12, 4))
        self.good, self.bad = (ttk.Label(self.message, style=s, justify="left") for s in ("Good.TLabel", "Bad.TLabel"))

        self.body = ttk.Frame(self)
        self.body.pack(fill="both", expand=True, padx=(12, 6), pady=(4, 8))
        self.games = ttk.Treeview(self.body, columns=("loaded",), selectmode="browse", height=8,
                                  style="Flat.Treeview")
        self.games.heading("#0", text="Game", anchor="w")
        self.games.heading("loaded", text="Files", anchor="e")
        self.games.column("#0", width=246, stretch=False)
        self.games.column("loaded", width=48, anchor="e", stretch=False)
        self.games.tag_configure("some", font=self.bold)
        for number, game in enumerate(editions.games()):
            self.games.insert("", "end", iid=str(number), text=game)
        self.games.pack(side="left", fill="y", padx=(0, 10))
        self.games.bind("<<TreeviewSelect>>", self._game_chosen)
        self.cards = ScrollFrame(self.body, on_width=self._resized)
        self.cards.pack(side="left", fill="both", expand=True)

    # ---- game ----------------------------------------------------------------
    def _game_chosen(self, _event=None):
        chosen = self.games.selection()
        game = editions.games()[int(chosen[0])] if chosen else self.game
        if game == self.game:
            return
        self.game = game
        if self.app is not None and self.app.edition.game != game:
            offered = editions.editions_of(game)
            self.app.choose_edition(next((e for e in offered if e.loaded(self.data)), offered[0]))
        self._show_game()

    def set_platform(self, _platform):
        """The game picker of the window changed."""
        if self.app is not None and self.app.edition.game != self.game:
            self.game = self.app.edition.game
            self._show_game()

    def _resized(self, width):
        if (width < _NARROW) != self.narrow:
            self.narrow = width < _NARROW
            self._show_game()

    def _show_game(self):
        number = str(editions.games().index(self.game))
        if self.games.selection() != (number,):
            self.games.selection_set(number)
            self.games.see(number)
        self.cards.reset()
        self._rows = []
        for card in _CARDS_OF[self.game]:
            self._card(card)
        self.more_button = ttk.Button(self.cards.inner, style="Small.TButton", command=self._toggle_more)
        self.more_button.pack(anchor="w", pady=(2, 4))
        self.more = ttk.Label(self.cards.inner, style="Muted.TLabel", justify="left",
                              wraplength=320 if self.narrow else 640)
        self.on_data_change()

    def _card(self, card):
        edition = editions.BY_KEY[card.edition]
        frame = ttk.Frame(self.cards.inner, style="Card.TFrame", padding=2)
        frame.pack(fill="x", padx=(0, 8), pady=(0, 10))
        ttk.Label(frame, text=edition.label, style="Card.TLabel", font=self.bold).grid(
            row=0, column=0, columnspan=3, sticky="w", padx=10, pady=(6, 0))
        ttk.Separator(frame).grid(row=1, column=0, columnspan=4, sticky="ew", padx=10, pady=(6, 0))
        frame.grid_columnconfigure(2, weight=1)
        line = 2
        if card.chapters:
            line = self._chapters(frame, card, line)
        for field in card.fields:
            self._rows.append(_Row(self, frame, field, line))
            line += 3

    def _chapters(self, frame, card, line):
        """The chapters of a phone game, or the discs of one: a short row for each, in two columns."""
        head = ttk.Frame(frame, style="CardRow.TFrame")
        head.grid(row=line, column=0, columnspan=4, sticky="ew", padx=10, pady=(7, 2))
        extensions = tuple(dict.fromkeys(e for field in card.chapters for e in field.extensions))
        ttk.Button(head, text="Choose several…", style="Small.TButton",
                   command=lambda: self.choose_files(extensions)).pack(side="right")
        ttk.Label(head, text=card.heading, style="Card.TLabel", font=self.bold).pack(side="left")
        ttk.Label(head, text=" ".join(extensions), style="CardMuted.TLabel").pack(side="left", padx=6)
        grid = ttk.Frame(frame, style="CardRow.TFrame")
        grid.grid(row=line + 1, column=0, columnspan=4, sticky="ew")
        half = len(card.chapters) if self.narrow else (len(card.chapters) + 1) // 2
        for number, field in enumerate(card.chapters):
            self._rows.append(_Row(self, grid, field, number % half, 4 * (number // half), small=True))
        for column in range(1 if self.narrow else 2):
            grid.grid_columnconfigure(4 * column + 2, weight=1, uniform="files")
        ttk.Separator(frame).grid(row=line + 2, column=0, columnspan=4, sticky="ew", padx=10, pady=(7, 0))
        return line + 3

    def name_of(self, field) -> str:
        edition = editions.BY_KEY[sources.EDITION_OF[field]]
        return f"{edition.game}, {edition.label}, {field.label}"

    # ---- actions -------------------------------------------------------------
    def choose_files(self, extensions=sources.EXTENSIONS):
        paths = filedialog.askopenfilenames(title="Add game files", filetypes=[
            ("Game files", sources.pattern(extensions)), _ALL])
        if paths:
            self.add(paths)

    def choose_folder(self):
        path = filedialog.askdirectory(title="Add a folder of extracted game files")
        if path:
            self.add([path])

    def add(self, paths, field=None):
        """Load files, into ``field`` when one was chosen, and say what happened."""
        self.say("Loading " + ", ".join(Path(p).name for p in paths[:3]) + ("…" if len(paths) < 4 else " and more…"))
        self.winfo_toplevel().configure(cursor="watch")
        self.update_idletasks()
        try:
            if field is None:
                done, failed = sources.add_all(self.data, paths)
            else:
                try:
                    done, failed = [sources.add(self.data, paths[0], field)], []
                except Exception as exc:                   # parsers raise many kinds of errors
                    done, failed = [], [(paths[0], str(exc) or type(exc).__name__)]
        finally:
            self.winfo_toplevel().configure(cursor="")
        if done and self.app is not None:                  # show what was just added
            self.app.choose_edition(editions.BY_KEY[sources.EDITION_OF[done[0]]])
        good = f"Added {len(done)} files." if len(done) > 1 else f"Added: {self.name_of(done[0])}." if done else ""
        if done and field not in (None, done[0]):
            good += " The file belongs there, not in the field you chose."
        self.say(good, "\n".join(f"Not added: {Path(path).name}. {reason}" for path, reason in failed))
        return done, failed

    def remove(self, field):
        sources.remove(self.data, field)
        self.say(f"Removed: {self.name_of(field)}.")

    def remove_all(self):
        if messagebox.askyesno("Remove all files", "Remove every loaded file from FFOracle?\n\n"
                               "The files on your disk stay as they are."):
            for kind in ("obb", "apk", "jar", "jam", "sp", "titles"):
                self.data.clear(kind)
            self.say("Removed all files.")

    def say(self, good, bad=""):
        """A line or more under the title: what was done, and what did not work."""
        for label, text in ((self.good, good), (self.bad, bad)):
            label.configure(text=text)
            label.pack(anchor="w") if text else label.pack_forget()
        self.message.pack(fill="x", before=self.body)

    def _toggle_more(self):
        self._more = not self._more
        self._show_more()

    def _show_more(self):
        text = "\n\n".join(filter(None, (sources.details(self.data, c.edition) for c in _CARDS_OF[self.game])))
        self.more_button.configure(text="Hide details" if self._more else "Show details")
        self.more_button.state(["!disabled" if text else "disabled"])
        self.more.configure(text=text)
        self.more.pack(anchor="w", pady=(0, 8)) if self._more and text else self.more.pack_forget()

    # ---- refresh -------------------------------------------------------------
    def on_data_change(self):
        for row in self._rows:
            row.refresh()
        total = 0
        for number, game in enumerate(editions.games()):
            count = sum(sources.loaded(self.data, card.edition) for card in _CARDS_OF[game])
            total += count
            self.games.item(str(number), values=(count or "",), tags=("some",) if count else ())
        self.clear_button.state(["!disabled" if total else "disabled"])
        self._show_more()


def _short(text: str, limit: int) -> str:
    """A long file name keeps its start and its end."""
    return text if len(text) <= limit else text[:limit - 13] + "…" + text[-12:]
