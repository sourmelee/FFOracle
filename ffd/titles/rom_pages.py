"""The workbench pages of games read from a cartridge or disc.

Tables, scripts, pictures and music reuse the FFD / FFL views. ``make_pages`` gives every edition its own
set of page classes (``SnesMapTab``, ``GbaMapTab``, ...) from the shared ones here. What differs between
games comes from a ``Game`` record and from the loaded game object: ``worlds`` (or
``world_numbers``), ``map_numbers``, ``place``, ``objects``, ``map_image``, ``notes``, ``line``, ``starts``, ``texts``, ``pictures``, ``songs``
and ``samples``; ``saves`` where files with saved games can be loaded.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Callable, Mapping, Optional

from ..browser.tab import MONO, DataBrowserTab
from ..effects.show_tab import ShowPage
from ..gui_core.asset_gallery import AssetGalleryTab
from ..gui_core.base import TabBase
from ..gui_core.image_panel import ImagePanel
from ..gui_stub import filedialog, tk, ttk
from ..music.tab import MusicTab
from ..scripts_view.tab import ScriptToolsTab
from . import noted
from .moving_map import MovingMap
from .pages import TitleExportTab, TitleTextTab
from .rom_common import KINDS, RomPictures, draw_objects, is_world, map_title
from .saved_games import as_json, of_game


@dataclass(frozen=True)
class Game:
    title: str
    labels: Mapping[str, str]              # edition key -> short name
    what: Mapping[str, str]                # edition key -> the file to load
    find: Callable                         # (data, edition key) -> the loaded game or None
    tables: type                           # DataContext of the game; without arguments an empty one
    events: type                           # the interface of ``services.scripts.EventService``
    ai: type
    export: ModuleType                     # ``PARTS`` and ``export``
    sound_notes: Mapping[str, str] = field(default_factory=dict)       # edition key -> line above the songs, where it differs
    event_id: str = "d"
    usage_hint: str = "(a number; op: hexadecimal, such as c8)"
    languages: Mapping[str, tuple] = field(default_factory=dict)       # edition key -> codes, where a text has several
    choose: Optional[Callable] = None      # (data, edition key, view): editions of several dumps, whose game has ``views`` and a ``view``
    ai_note: str = "a turn part and a reaction part; each line under a condition runs when it holds"


class _Rom:
    """What every page needs to know about its edition."""
    EDITION = ""
    PREFIX = ""
    GAME: Game = None

    @property
    def MISSING(self):
        return f"Load {self.GAME.what[self.EDITION]} in Project > Sources."

    def _game(self):
        return noted(self.data, self.EDITION, self.GAME.find(self.data, self.EDITION))

    def _page(self, name):
        """The page class of this edition with the shared name ``name``."""
        return getattr(sys.modules[type(self).__module__], self.PREFIX + name)


class BrowserTab(_Rom, DataBrowserTab):
    PLATFORM_CHOICE = None
    HAS_CALC = HAS_RAW_FOLDER = HAS_STRUCT = False
    ENGINE_NOTE = ""
    UNREAD_NOTE = "red = bytes without a field"

    def _build_source(self, top):
        self.key = "monsters"
        self.ctx = self._make_context()

    def _make_context(self):
        game = self._game()
        return game.tables if game else self.GAME.tables()

    def _missing(self):
        return self.MISSING

    def record_picture(self, table, row):
        from ..browser.pictures import of_game
        game = self._game()
        return of_game(game, table, row) if game else None


class ScriptTab(_Rom, ScriptToolsTab):
    PLATFORM_CHOICE = None
    HAS_STEPPER = False
    BATTLE_TAB = "Monster scripts"
    BANKS = ("monsters",)

    def _build_platform(self):
        """One edition, so there is nothing to choose."""

    def _make_services(self):
        game = self._game()
        if game is None:
            self.ctx, self.bsc, self.ev = self.GAME.tables(), None, _NoEvents()
            return self.MISSING
        self.ctx, self.bsc, self.ev = game.tables, self.GAME.ai(game), self.GAME.events(game)
        return getattr(self.bsc, "note", "") or self.GAME.ai_note

    def open_event(self, group, number, index, line=0):
        """Show one event, for jumps from the Maps view and from links."""
        self.nb.select(1)
        iid = f"{group}/{number}"

        def ready():
            if not self.e_maps.exists(iid):                # the list loads in the background
                self.after(100, ready)
                return
            self.e_maps.item(f"g{group}", open=True)
            self.e_maps.see(iid)
            if self.e_maps.selection() == (iid,):
                self._load_map(hit=(index, line))
            else:
                self._pending_hit = (index, line)
                self.e_maps.selection_set(iid)
        if self.bsc is not None:
            ready()

    def _follow_link(self):
        selected = self.e_links.selection()
        kind, key = self._link_targets[selected[0]] if selected else (None, None)
        if kind == "event":
            self.open_event(*self.ev.place_of(key))
        elif kind == "map" and self.app is not None:
            view = self.app.open_view(self._page("MapTab"))
            if view is not None:
                view.goto(key)
        elif kind in self.ctx.specs and self.app is not None:
            view = self.app.open_view(self._page("BrowserTab"))
            if view is not None:
                view.goto(kind, key)


class _NoEvents:
    def maps(self):
        return []

    def usage_index(self):
        return {}


class _Gallery(_Rom, AssetGalleryTab):
    PLATFORM_CHOICE = None

    def CATALOG(self, data):
        catalog = RomPictures(data)
        catalog.game = self._game()
        return catalog


class CharacterTab(_Gallery):
    LABEL, KIND = "Characters", "characters"


class MonsterTab(_Gallery):
    LABEL, KIND = "Monsters", "monsters"


class TilesetTab(_Gallery):
    LABEL, KIND = "Tilesets", "tilesets"


class BackgroundTab(_Gallery):
    LABEL, KIND = "Backgrounds", "backgrounds"


class EffectTab(_Gallery):
    LABEL, KIND = "Battle effects", "effects"


class ShowTab(_Rom, ShowPage):
    def _find(self, edition):
        return noted(self.data, edition, self.GAME.find(self.data, edition))


class InterfaceTab(_Gallery):
    LABEL, KIND = "Interface", "interface"


class _Lazy(dict):
    """A track whose file is made when it is first needed."""

    def __missing__(self, key):
        if key != "data":
            raise KeyError(key)
        self["data"] = self["make"]()
        return self["data"]


class SoundTab(_Rom, MusicTab):
    LABEL = "Music"
    PLATFORM_CHOICE = None
    HAS_MIDI = False

    def _build_source(self, top):
        self.src_var = tk.StringVar(value="Android")            # the only list; no choice shown
        ttk.Label(top, text=self.GAME.sound_notes.get(self.EDITION, "Songs as MIDI; recordings, instruments and sounds as WAV. The game stores no "
                            "titles; the places come from the map headers.")).pack(side="left")

    def _load_mobile(self):
        return [], ""

    def _load_android(self):
        game = self._game()
        if game is None:
            return [], self.MISSING
        out = []
        for song in game.songs:
            where = ", ".join(song["where"][:12]) or "no map names it"
            ext = song.get("ext", ".mid")
            what = "as MIDI, two passes of its loop" if ext == ".mid" else f"as {ext[1:].upper()}, a recording of the game"
            title = song.get("title", "")
            out.append(_Lazy(name=f"{song['name']}   {title or ', '.join(song['where'][:2])}".rstrip(), make=song["make"], ext=ext,
                             fname=song["name"] + ext, info=(f"{title}\n" if title else "") + f"Song {song['number']} {what}.\nHeard in: {where}\n" + (f"{song['note']}\n" if song.get("note") else "")))
        for sample in game.samples:
            out.append(_Lazy(name=sample["name"], make=sample["make"], ext=sample.get("ext", ".wav"), fname=sample["name"] + sample.get("ext", ".wav"),
                             info="One sample as WAV; a loop is stored in the file.\n" if sample["name"].startswith("sample") else
                             f"One recording or sample as {sample.get('ext', '.wav')[1:].upper()}.\n"))
        return out, ""


class TextTab(_Rom, TitleTextTab):
    @property
    def FILE(self):
        return f"{self.EDITION}_text.csv"

    def _sources(self):
        game = self._game()
        if game is None:
            return {}
        if len(self.LANGS) > 1:
            return {label: lambda m=make: [[[text] for text in record] for record in m()] for label, make in game.texts().items()}
        return {label: lambda m=make: [[[text]] for text in m()] for label, make in game.texts().items()}


class SavesTab(_Rom, TabBase):
    """The saved games in the loaded files, to read: one on the left, its tables on the right."""
    LABEL = "Saves"
    REFRESH_ON_OPEN = True
    NONE = "There is no saved game in the loaded files."

    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.saves = []
        bar = ttk.Frame(self)
        bar.pack(fill="x", padx=8, pady=(6, 2))
        self.note = ttk.Label(bar, text="")
        self.note.pack(side="left")
        self.save_button = ttk.Button(bar, text="Save as JSON...", command=self._save)
        self.save_button.pack(side="right")
        body = ttk.Panedwindow(self, orient="horizontal")
        body.pack(fill="both", expand=True, padx=8, pady=4)
        self.list = ttk.Treeview(body, columns=("what",), show="tree headings", selectmode="browse")
        for column, text, width in (("#0", "saved game", 150), ("what", "where, gil, time", 300)):
            self.list.heading(column, text=text)
            self.list.column(column, width=width, minwidth=width // 2)
        self.list.bind("<<TreeviewSelect>>", lambda _e: self._show())
        body.add(self.list, weight=1)
        self.book = ttk.Notebook(body)
        body.add(self.book, weight=3)

    def on_data_change(self):
        game = self._game()
        self.saves = of_game(game) if game else []
        self.list.delete(*self.list.get_children())
        for i, saved in enumerate(self.saves):
            self.list.insert("", "end", iid=str(i), text=saved.name, values=(saved.summary,))
        self.note.configure(text=self.MISSING if game is None else getattr(game, "saves_note", "") or self.NONE if not self.saves else f"{len(self.saves)} saved game{'s' if len(self.saves) > 1 else ''}. They are only read here.")
        self.save_button.configure(state="normal" if self.saves else "disabled")
        if self.saves:
            self.list.selection_set("0")
        self._show()

    def _show(self):
        chosen = self.list.selection()
        label = self.book.tab("current", "text") if self.book.tabs() else ""
        for page in self.book.tabs():
            self.nametowidget(page).destroy()
        for part in self.saves[int(chosen[0])].parts if chosen else ():
            page = ttk.Frame(self.book)
            tree = ttk.Treeview(page, columns=tuple(map(str, range(len(part.columns)))), show="headings", selectmode="browse")
            for i, name in enumerate(part.columns):
                tree.heading(str(i), text=name)
                tree.column(str(i), width=max(90, min(420, 8 * max([len(str(row[i])) for row in part.rows] + [len(name)]))), stretch=i == len(part.columns) - 1)
            for row in part.rows:
                tree.insert("", "end", values=tuple(map(str, row)))
            scroll = ttk.Scrollbar(page, orient="vertical", command=tree.yview)
            tree.configure(yscrollcommand=scroll.set)
            tree.pack(side="left", fill="both", expand=True)
            scroll.pack(side="left", fill="y")
            self.book.add(page, text=f"{part.label} ({len(part.rows)})" if part.label not in ("Members", "The game") else part.label)
            if label.partition(" (")[0] == part.label:
                self.book.select(page)

    def _save(self):
        path = filedialog.asksaveasfilename(defaultextension=".json", initialfile=f"{self.EDITION}_saves.json", filetypes=[("JSON", "*.json")])
        if path:
            Path(path).write_text(as_json(self.saves), encoding="utf-8")


class ExtractTab(_Rom, TitleExportTab):
    def _module(self):
        return self.GAME.export


# ------------------------------------------------------------------- maps
class MapTab(_Rom, TabBase):
    LABEL = "Maps"
    WANTS_APP = True
    REFRESH_ON_OPEN = True

    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.app = app if hasattr(app, "open_view") else None
        self.game = self.current = None
        self._names = {}
        self._build()

    def _build(self):
        bar = ttk.Frame(self)
        bar.pack(fill="x", padx=8, pady=(6, 2))
        ttk.Label(bar, text="Mark").pack(side="left")
        self.marks = {}
        for kind, (label, _colour) in KINDS.items():
            self.marks[kind] = tk.BooleanVar()
            ttk.Checkbutton(bar, text=label, variable=self.marks[kind], command=self._draw).pack(side="left", padx=(8, 0))
        self.layer_bar = ttk.Frame(bar)                      # what a game can draw into the picture itself (its ``map_layers``)
        self.layer_bar.pack(side="left", padx=(12, 0))
        self.layers = {}
        self.state_bar = ttk.Frame(bar)                      # the point of the story a map is shown at, for a game with ``map_states``
        self.state_bar.pack(side="left", padx=(12, 0))
        self.state_var, self.states = tk.StringVar(), {}
        ttk.Label(self.state_bar, text="Story").pack(side="left")
        self.state_box = ttk.Combobox(self.state_bar, textvariable=self.state_var, state="readonly", width=22)
        self.state_box.pack(side="left", padx=(6, 0))
        self.state_box.bind("<<ComboboxSelected>>", lambda _e: self._restate())
        self.save_button = ttk.Button(self.state_bar, text="Saved game...", command=self._add_saved)      # a game with ``add_saved``: the marks of a real game
        self.state_bar.pack_forget()
        self.play_button = ttk.Button(bar, text="Play", width=6, command=self._play)     # for a map whose picture moves (``moving_map``)
        self.moving = self._turn = None
        self.bind("<Destroy>", lambda e: self.moving.close() if e.widget is self and self.moving is not None else None)
        self.note = ttk.Label(bar, text="")
        self.note.pack(side="left", padx=12)

        body = ttk.Panedwindow(self, orient="horizontal")
        body.pack(fill="both", expand=True, padx=8, pady=4)
        left = ttk.Frame(body)
        self.query = tk.StringVar()
        entry = ttk.Entry(left, textvariable=self.query)
        entry.pack(fill="x")
        entry.bind("<KeyRelease>", lambda _e: self._fill())
        ttk.Label(left, text="Filter by name or number").pack(anchor="w")
        box = ttk.Frame(left)
        box.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(box, show="tree", selectmode="browse")
        self.tree.column("#0", width=270)
        scroll = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="left", fill="y")
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._open())
        body.add(left, weight=1)
        self.panel = ImagePanel(body, zoom_out=True)
        body.add(self.panel, weight=5)
        right = ttk.Notebook(body)
        self.info = tk.Text(right, wrap="word", width=38, font=MONO)
        right.add(self.info, text="Map")
        self.lists = {}
        for kind, (label, hint, action) in {
                "exits": ("Exits", "Double-click to open the map", self._open_exit),
                "people": ("People", "Double-click to read the events in Script Tools", self._open_scripts),
                "triggers": ("Triggers", "Double-click to read the events in Script Tools", self._open_scripts),
                "chests": ("Chests", "Double-click to open the Data Browser", self._open_chest)}.items():
            page = ttk.Frame(right)
            tree = self.lists[kind] = ttk.Treeview(page, columns=("what",), show="tree headings", selectmode="browse")
            tree.heading("#0", text="number, place")
            tree.heading("what", text="what")
            tree.column("#0", width=110, stretch=False)
            tree.column("what", width=260)
            tree.pack(fill="both", expand=True)
            tree.bind("<Double-1>", lambda _e, a=action, k=kind: a(self._chosen(k)))
            ttk.Label(page, text=hint).pack(anchor="w")
            right.add(page, text=label)
        body.add(right, weight=2)

    def on_data_change(self):
        self._still()
        self.play_button.pack_forget()
        self.game, self.current, self.states = self._game(), None, {}
        for child in self.layer_bar.winfo_children():
            child.destroy()
        self.layers = {}
        offered = getattr(self.game, "map_layers", {}) if self.game else {}
        if offered:
            ttk.Label(self.layer_bar, text="Draw").pack(side="left")
        for name, label in offered.items():
            self.layers[name] = tk.BooleanVar()
            ttk.Checkbutton(self.layer_bar, text=label, variable=self.layers[name], command=self._draw).pack(side="left", padx=(8, 0))
        self.panel.show(None)
        for tree in self.lists.values():
            tree.delete(*tree.get_children())
        self.info.delete("1.0", "end")
        self._names = {n: self.game.place(n) for n in self.game.map_numbers} if self.game else {}
        self.note.config(text=f"{self.game.version}: {len(self._names)} maps" if self.game else self.MISSING)
        self._fill()

    def _fill(self):
        query, chosen = self.query.get().strip().lower(), self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for group, label, wanted in (("w", "Worlds", True), ("m", "Places", False)):
            rows = [(n, name) for n, name in self._names.items() if is_world(self.game, n) == wanted and (not query or query in name.lower() or query in str(n))]
            if rows:
                self.tree.insert("", "end", iid=group, text=f"{label} ({len(rows)})", open=True)
            for n, _name in rows:
                self.tree.insert(group, "end", iid=str(n), text=map_title(self.game, n))
        if chosen and self.tree.exists(chosen[0]):
            self.tree.selection_set(chosen)

    def goto(self, number):
        """Open a map, for jumps from other views."""
        if self.tree.exists(str(number)):
            self.tree.see(str(number))
            self.tree.selection_set(str(number))

    def _open(self):
        selected = self.tree.selection()
        if not selected or not selected[0].isdigit() or self.game is None or int(selected[0]) == self.current:
            return
        self.current = int(selected[0])
        self._offer_states()
        self._offer_motion()
        self._describe()
        self._draw()
        self.panel.fit()

    # ------------------------------------------------------------- motion
    def _offer_motion(self):
        """*Play* stands there for a map in whose picture something moves."""
        moves = self.game.map_moves(self.current) if hasattr(self.game, "map_moves") else ""
        self.play_button.pack_forget()
        if moves:
            self.play_button.pack(side="left", padx=(12, 0), before=self.note)
        self.note.config(text=moves or f"{self.game.version}: {len(self._names)} maps")

    def _play(self):
        if self.moving is not None:
            self._draw()                                      # stops, and shows the still picture again
            return
        game, objects, kinds = self.game, self._objects(), [kind for kind, var in self.marks.items() if var.get()]
        tile = game.map_image(self.current)[1]
        marked = (lambda image: draw_objects(image, objects, tile, kinds)) if kinds else None
        self.moving = MovingMap(game.map_motion(self.current, self._drawn(), self._state()), marked)
        self.play_button.config(text="Stop")
        self._show_next(0)

    def _show_next(self, n):
        self._turn = None
        image = self.moving.at(n)
        if image is not None:
            self.panel.replace(image)
        elif self.moving.over:
            self.note.config(text=self.moving.error or "nothing moves here")
            self._draw()
            return
        pause = max(1000 // getattr(self.game, "map_rate", 30), int(1500 * getattr(image, "took", 0)))      # a picture painted as it is shown must leave time for the window
        self._turn = self.after(pause, self._show_next, n if image is None else n + 1)

    def _still(self):
        if self._turn is not None:
            self.after_cancel(self._turn)
        if self.moving is not None:
            self.moving.close()
        self.moving = self._turn = None
        self.play_button.config(text="Play")

    # ------------------------------------------------------------- story
    def _offer_states(self):
        """The points of the story this map can be shown at: a game with ``map_states(number)`` gives (value, label) pairs, the first being the start."""
        offered = list(self.game.map_states(self.current)) if hasattr(self.game, "map_states") and self.current is not None else []
        kept = self.states.get(self.state_var.get()) if getattr(self.game, "story_stays", False) else None
        self.states = {label: value for value, label in offered}
        if len(offered) > 1:
            self.state_box.config(values=list(self.states), width=min(44, max(22, *(len(label) for _value, label in offered))))
            self.state_var.set(next((label for value, label in offered if value == kept), offered[0][1]))
            if hasattr(self.game, "add_saved"):
                self.save_button.pack(side="left", padx=(6, 0))
            else:
                self.save_button.pack_forget()
            if not self.state_bar.winfo_manager():
                self.state_bar.pack(side="left", padx=(12, 0), before=self.note)
        elif self.state_bar.winfo_manager():
            self.state_bar.pack_forget()

    def _add_saved(self):
        path = filedialog.askopenfilename(parent=self, title="A saved game", filetypes=[("Saved games", "*.srm *.sav *.sa1 *.mcr *.mcd *.mc *.gme"), ("All files", "*.*")])
        if not path:
            return
        try:
            points = self.game.add_saved(path)
        except (OSError, ValueError) as error:
            self.note.config(text=str(error))
            return
        self._offer_states()
        self.state_var.set(next(label for label, value in self.states.items() if value == points[0]))
        self._restate()

    def _state(self):
        """The chosen point of the story, or ``None`` for the start (and for games without such a choice)."""
        value = self.states.get(self.state_var.get()) if len(self.states) > 1 else None
        return None if not self.states or value == next(iter(self.states.values())) else value

    def _objects(self):
        state = self._state()
        return self.game.objects(self.current) if state is None else self.game.objects(self.current, state)

    def _restate(self):
        self._describe()
        self._draw()

    def _describe(self):
        game, number = self.game, self.current
        lines = [game.place(number) or "(the game shows no name)", "", *(() if hasattr(game, "world_numbers") and is_world(game, number) else (f"map {game.own_number(number) if hasattr(game, 'own_number') else number}",)), *game.notes(number)]
        self.info.delete("1.0", "end")
        self.info.insert("1.0", "\n".join(lines))
        objects = self._objects()
        for kind, tree in self.lists.items():
            tree.delete(*tree.get_children())
            for i, item in enumerate(objects[kind]):
                tree.insert("", "end", iid=str(i), text=f"{i}  " + ("no place" if item.get("nowhere") else f"{item['x']},{item['y']}"), values=(game.line(kind, item),))

    def _drawn(self):
        return tuple(name for name, var in self.layers.items() if var.get())

    def _draw(self):
        if self.current is None:
            return
        self._still()
        drawn, state = self._drawn(), self._state()
        image, tile = self.game.map_image(self.current, drawn, state) if state is not None else self.game.map_image(self.current, drawn) if drawn else self.game.map_image(self.current)
        kinds = [kind for kind, var in self.marks.items() if var.get()]
        if kinds:
            image = draw_objects(image, self._objects(), tile, kinds)
        half = f", drawn at {getattr(self.game, 'world_scale', 'half')} size" if is_world(self.game, self.current) else ""
        self.panel.show(image, f"{map_title(self.game, self.current)}{half}")

    # ------------------------------------------------------------- jumps
    def _chosen(self, kind):
        selected = self.lists[kind].selection()
        return self._objects()[kind][int(selected[0])] if selected and self.game else None

    def _open_exit(self, item):
        if item and "map" in item:
            self.goto(item["map"])

    def _open_scripts(self, item):
        if item is None or self.app is None:
            return
        view = self.app.open_view(self._page("ScriptTab"))
        if view is not None and "script" in item:              # the item says which script puts it there: (group, number, event)
            view.open_event(*item["script"])
        elif view is not None:
            events = view.ev.events(0, self.current)["events"]
            index = next((i for i, e in enumerate(events) if self.game.starts(item, e["summary"])), 0)
            view.open_event(0, self.current, index)

    def _open_chest(self, item):
        view = self.app.open_view(self._page("BrowserTab")) if item and "number" in item and self.app is not None else None
        if view is not None:
            view.goto(getattr(self.game, "chest_table", "chests"), item["number"])


class _Viewed:
    """A row above the page of an edition with several dumps: one of them, or all joined. Every page follows the choice."""

    def __init__(self, parent, app):
        super().__init__(parent, app)
        first = self.pack_slaves()[:1]
        bar = ttk.Frame(self)
        bar.pack(fill="x", padx=8, pady=(6, 0), **({"before": first[0]} if first else {}))
        ttk.Label(bar, text="Show").pack(side="left")
        self.view_var = tk.StringVar()
        self.view_box = ttk.Combobox(bar, textvariable=self.view_var, state="readonly", width=34)
        self.view_box.pack(side="left", padx=6)
        self.view_box.bind("<<ComboboxSelected>>", lambda _e: self.GAME.choose(self.data, self.EDITION, self.view_var.get()))
        self.view_note = ttk.Label(bar, text="")
        self.view_note.pack(side="left")
        self._show_views()

    def _show_views(self):
        game = self._game()
        views = game.views if game else []
        self.view_box.configure(values=views)
        self.view_var.set(game.view if game else "")
        self.view_note.configure(text="" if game is None else getattr(game, "view_note", "") or ("a record comes from the latest chapter that fills it; equal maps and pictures are shown once" if game.view == views[0] else "this dump alone"))

    def on_data_change(self):
        super().on_data_change()
        if hasattr(self, "view_box"):
            self._show_views()


PAGES = (SavesTab, BrowserTab, ScriptTab, CharacterTab, MonsterTab, TilesetTab, BackgroundTab, EffectTab, InterfaceTab, ShowTab, SoundTab, TextTab, ExtractTab,
         MapTab)


def make_pages(module: dict, game: Game, editions: Mapping[str, str]) -> None:
    """Add the page classes of each edition to ``module``; ``editions``: class prefix -> edition key."""
    for prefix, key in editions.items():
        for base in PAGES:
            name = prefix + base.__name__
            more = {"USAGE_KINDS": game.events.USAGE, "USAGE_HINT": game.usage_hint, "EVENT_ID": game.event_id} if base is ScriptTab else {}
            if base is TextTab and key in game.languages:
                more["LANGS"] = game.languages[key]
            module[name] = type(name, (_Viewed, base) if game.choose else (base,), {"EDITION": key, "PREFIX": prefix, "GAME": game, "__module__": module["__name__"],
                                                "__doc__": f"{base.LABEL} of {game.title}, {game.labels[key]}.", **more})
