"""The workbench pages of Final Fantasy V for SNES, Advance and PlayStation.

Tables, scripts, pictures and music reuse the FFD / FFL views. Every edition gets its own set of page
classes (``SnesMapTab``, ``GbaMapTab``, ...), made at the end of this module from the shared ones.
"""
from __future__ import annotations

from ...browser.tab import MONO, DataBrowserTab
from ...gui_core.asset_gallery import AssetGalleryTab
from ...gui_core.base import TabBase
from ...gui_core.image_panel import ImagePanel
from ...gui_stub import tk, ttk
from ...music.tab import MusicTab
from ...scripts_view.tab import ScriptToolsTab
from ..pages import TitleExportTab, TitleTextTab
from . import export, maps
from .data import LABELS, WORLDS, game_of
from .pictures import RomPictures
from .scripts import RomAiService, RomEventService
from .tables import RomTables

WHAT = {"ff5-snes": "a Final Fantasy V cartridge file (.sfc)", "ff5-gba": "a Final Fantasy V Advance file (.gba, USA)",
        "ff5-psx": "the Final Fantasy V disc of Anthology (.chd, USA)"}


class _Rom:
    """What every page needs to know about its edition."""
    EDITION = ""
    PREFIX = ""

    @property
    def MISSING(self):
        return f"Load {WHAT[self.EDITION]} in Project > Sources."

    def _game(self):
        return game_of(self.data, self.EDITION)

    def _page(self, name):
        """The page class of this edition with the shared name ``name``."""
        return globals()[self.PREFIX + name]


class BrowserTab(_Rom, DataBrowserTab):
    PLATFORM_CHOICE = None
    HAS_CALC = HAS_RAW_FOLDER = HAS_STRUCT = False
    ENGINE_NOTE = RomTables.ENGINE_NOTE
    UNREAD_NOTE = "red = bytes without a field"

    def _build_source(self, top):
        self.key = "monsters"
        self.ctx = self._make_context()

    def _make_context(self):
        game = self._game()
        return game.tables if game else RomTables()

    def _missing(self):
        return self.MISSING


class ScriptTab(_Rom, ScriptToolsTab):
    PLATFORM_CHOICE = None
    HAS_STEPPER = False
    USAGE_KINDS = RomEventService.USAGE
    USAGE_HINT = "(a number; op: hexadecimal, such as c8)"
    BATTLE_TAB = "Monster scripts"
    EVENT_ID = "d"
    BANKS = ("monsters",)

    def _build_platform(self):
        """One edition, so there is nothing to choose."""

    def _make_services(self):
        game = self._game()
        if game is None:
            self.ctx, self.bsc, self.ev = RomTables(), None, _NoEvents()
            return self.MISSING
        self.ctx, self.bsc, self.ev = game.tables, RomAiService(game), RomEventService(game)
        return "a turn part and a reaction part; each line under a condition runs when it holds"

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
        catalog.EDITION = self.EDITION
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
        note = " Recorded streams of the disc are not listed." if self.EDITION == "ff5-psx" else ""
        ttk.Label(top, text="Songs as MIDI, instruments and sounds as WAV. The game stores no titles; "
                            "the places come from the map headers." + note).pack(side="left")

    def _load_mobile(self):
        return [], ""

    def _load_android(self):
        game = self._game()
        if game is None:
            return [], self.MISSING
        out = []
        for song in game.songs:
            where = ", ".join(song["where"][:12]) or "no map names it"
            out.append(_Lazy(name=f"{song['name']}   {', '.join(song['where'][:2])}".rstrip(), make=song["make"], ext=".mid",
                             fname=f"{song['name']}.mid", info=f"Song {song['number']} as MIDI, two passes of its loop.\nHeard in: {where}\n"))
        for sample in game.samples:
            out.append(_Lazy(name=sample["name"], make=sample["make"], ext=".wav", fname=f"{sample['name']}.wav",
                             info="One sample as WAV; a loop is stored in the file.\n"))
        return out, ""


class TextTab(_Rom, TitleTextTab):
    @property
    def FILE(self):
        return f"{self.EDITION}_text.csv"

    def _sources(self):
        game = self._game()
        if game is None:
            return {}
        out = {"All text" if game.gba else "Dialogue": lambda: [[[game.dialogue(i)]] for i in range(game.dialogues)]}
        for kind in export.NAMES:
            if export.names(game, kind):
                out[f"Names: {kind}"] = lambda k=kind: [[[text]] for text in export.names(game, k)]
        return out


class ExtractTab(_Rom, TitleExportTab):
    def _module(self):
        return export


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
        for kind, (label, _colour) in maps.KINDS.items():
            self.marks[kind] = tk.BooleanVar()
            ttk.Checkbutton(bar, text=label, variable=self.marks[kind], command=self._draw).pack(side="left", padx=(8, 0))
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
        self.game, self.current = self._game(), None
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
        for group, label, wanted in (("w", "Worlds", lambda n: n < WORLDS), ("m", "Places", lambda n: n >= WORLDS)):
            rows = [(n, name) for n, name in self._names.items() if wanted(n) and (not query or query in name.lower() or query in str(n))]
            if rows:
                self.tree.insert("", "end", iid=group, text=f"{label} ({len(rows)})", open=True)
            for n, name in rows:
                self.tree.insert(group, "end", iid=str(n), text=f"{n}  {name}".rstrip())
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
        self._describe()
        self._draw()
        self.panel.fit()

    def _describe(self):
        game, number = self.game, self.current
        lines = [game.place(number) or "(the game shows no name)", "", f"map {number}"]
        if number >= WORLDS:
            head = game.header(number)
            layers = head["tilemaps"]
            lines += [f"tileset {head['tileset'] & 63}, properties {head['properties']}, palette {head['palette']}",
                      "layouts of layers 1-3: " + ", ".join(str((layers >> 10 * i & 1023) - 1) if layers >> 10 * i & 1023 else "none" for i in range(3)),
                      f"battle background {head['background']}", f"music {head['music']}"]
            found = game.encounters(number)
            if found and found[0]:
                row = game.tables.row("encounter_groups", found[0])
                lines += ["", f"encounter group {found[0]}, rate {found[1]} of 3", *(f"  {game.script.formation(f)}" for _l, _t, f in row.links)]
        else:
            lines += ["", "Encounters depend on the area and the terrain:", "Data Browser, World encounters."] if number < 3 else []
        self.info.delete("1.0", "end")
        self.info.insert("1.0", "\n".join(lines))
        objects, script = game.objects(number), game.script
        texts = {"exits": lambda o: f"to {o['map']} {game.place(o['map'])} at {o['to_x']},{o['to_y']}",
                 "people": lambda o: f"list {o['list']}, picture {o['sprite']:02X}{self._says(o['list'])}",
                 "triggers": lambda o: f"list {o['list']}{self._says(o['list'])}",
                 "chests": lambda o: self._holds(o, script)}
        for kind, tree in self.lists.items():
            tree.delete(*tree.get_children())
            for i, item in enumerate(objects[kind]):
                tree.insert("", "end", iid=str(i), text=f"{i}  {item['x']},{item['y']}", values=(texts[kind](item),))

    def _says(self, number):
        rows, talk, _left = self.game.script.event_list(number)
        return f": {self.game.script.said(talk[0], 60)}" if talk else f": event {rows[0][1]}" if rows else ""

    def _holds(self, chest, script):
        row = self.game.tables.row("chests", chest["number"])
        return row.name + (f", after a fight: {script.battle(chest['battle'])}" if "battle" in chest else "")

    def _draw(self):
        if self.current is None:
            return
        image, tile = self.game.map_image(self.current)
        kinds = [kind for kind, var in self.marks.items() if var.get()]
        if kinds:
            image = maps.draw_objects(image, self.game.objects(self.current), tile, kinds)
        half = ", drawn at half size" if self.current < WORLDS else ""
        self.panel.show(image, f"{self.current} {self.game.place(self.current)}{half}")

    # ------------------------------------------------------------- jumps
    def _chosen(self, kind):
        selected = self.lists[kind].selection()
        return self.game.objects(self.current)[kind][int(selected[0])] if selected and self.game else None

    def _open_exit(self, item):
        if item:
            self.goto(item["map"])

    def _open_scripts(self, item):
        if item is None or self.app is None:
            return
        view = self.app.open_view(self._page("ScriptTab"))
        if view is not None:
            events = view.ev.events(0, self.current)["events"]
            index = next((i for i, e in enumerate(events) if f"at {item['x']},{item['y']}," in e["summary"]
                          or f"list {item['list']}:" in e["summary"]), 0)
            view.open_event(0, self.current, index)

    def _open_chest(self, item):
        view = self.app.open_view(self._page("BrowserTab")) if item and self.app is not None else None
        if view is not None:
            view.goto("chests", item["number"])


for _prefix, _key in (("Snes", "ff5-snes"), ("Gba", "ff5-gba"), ("Psx", "ff5-psx")):
    for _base in (BrowserTab, ScriptTab, CharacterTab, MonsterTab, TilesetTab, BackgroundTab, EffectTab, SoundTab, TextTab,
                  ExtractTab, MapTab):
        _name = _prefix + _base.__name__
        globals()[_name] = type(_name, (_base,), {"EDITION": _key, "PREFIX": _prefix, "__module__": __name__,
                                                  "__doc__": f"{_base.LABEL} of Final Fantasy V, {LABELS[_key]}."})
