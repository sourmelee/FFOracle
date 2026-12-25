"""The workbench pages of Final Fantasy V, Android. Table, script, gallery and music pages reuse the
FFD / FFL views on FF5 data; maps, text, export and boot data are FF5's own."""
from __future__ import annotations

from ...browser.tab import MONO, DataBrowserTab
from ...effects.tab import EffectPlayerTab
from ...gui_core.asset_gallery import AssetGalleryTab
from ...gui_core.base import TabBase
from ...gui_core.image_panel import ImagePanel
from ...gui_stub import tk, ttk
from ...music.tab import MusicTab
from ...scripts_view.tab import ScriptToolsTab
from ..ffsentinel.tools import boot_schema, msd
from ..pages import TitleExportTab, TitleTextTab
from . import maps as M
from .data import WORLDS, Ff5Android, Ff5BscService, Ff5DataContext, Ff5EventService, game_of, tracks
from .effects import BANKS, EffectNames, Ff5Assets
from .pictures import Ff5Pictures

MISSING = "Load the Android .obb of Final Fantasy V in Project > Sources."


# ----------------------------------------------------------- shared views
class Ff5DataBrowserTab(DataBrowserTab):
    PLATFORM_CHOICE = None
    HAS_CALC = HAS_RAW_FOLDER = False
    ENGINE_NOTE = Ff5DataContext.ENGINE_NOTE
    UNREAD_NOTE = "red = bytes of fields that are unread or not understood yet"

    def _build_source(self, top):
        self.ctx = self._make_context()

    def _make_context(self):
        game = game_of(self.data)
        return game.tables if game else Ff5DataContext(Ff5Android({}))

    def _missing(self):
        return MISSING

    def record_picture(self, table, row):
        from ...browser.pictures import ff5_android
        game = game_of(self.data)
        return ff5_android(game.files, table, row) if game else None


class Ff5EffectPlayerTab(EffectPlayerTab):
    RAW_FOLDER = False

    def _assets(self):
        game = game_of(self.data)
        return Ff5Assets(game) if game else None

    def _missing(self, _error):
        return MISSING

    def _names(self):
        game = game_of(self.data)
        if game is not None and not hasattr(game, "effect_names"):
            game.effect_names = EffectNames(game)
        return game.effect_names if game else None

    def _bank_name(self, bank):
        return BANKS.get(bank, "")


class Ff5ScriptToolsTab(ScriptToolsTab):
    PLATFORM_CHOICE = None
    HAS_STEPPER = False
    USAGE_KINDS = Ff5EventService.USAGE
    USAGE_HINT = "(a record id; op: hexadecimal, such as 4f)"
    BROWSER = "titles.ff5.views:Ff5DataBrowserTab"

    def _build_platform(self):
        """One edition, so there is nothing to choose."""

    def _make_services(self):
        game = game_of(self.data)
        if game is None:
            self.ctx, self.bsc, self.ev = Ff5DataContext(Ff5Android({})), None, _NoEvents()
            return MISSING
        self.ctx, self.bsc, self.ev = game.tables, Ff5BscService(game), Ff5EventService(game)
        return "listing only: no reference interpreter for FF5 yet"

    def open_event(self, bank, number, index):
        """Show one event of a map, for jumps from the Maps view."""
        self.nb.select(1)
        iid = f"{bank}/{number}"

        def ready():
            if not self.e_maps.exists(iid):                # the map list loads in the background
                self.after(100, ready)
                return
            self.e_maps.item(f"g{bank}", open=True)
            self.e_maps.see(iid)
            if self.e_maps.selection() == (iid,):
                self._load_map(hit=(index, 0))
            else:
                self._pending_hit = (index, 0)
                self.e_maps.selection_set(iid)
        if self.bsc is not None:
            ready()


class _NoEvents:
    def maps(self):
        return []

    def usage_index(self):
        return {}


class _Gallery(AssetGalleryTab):
    PLATFORM_CHOICE = None
    CATALOG = Ff5Pictures


class Ff5CharacterTab(_Gallery):
    LABEL, KIND = "Characters", "characters"
    FIRST = "fldchr1_0.dat"                                # number 0 is an empty picture


class Ff5MonsterTab(_Gallery):
    LABEL, KIND = "Monsters", "monsters"


class Ff5TilesetTab(_Gallery):
    LABEL, KIND = "Tilesets", "tilesets"


class Ff5BackgroundTab(_Gallery):
    LABEL, KIND = "Backgrounds", "backgrounds"


class Ff5BattleEffectTab(_Gallery):
    LABEL, KIND = "Battle effects", "effects"
    FIRST = "efcimg0_1_1.dat"


class Ff5InterfaceTab(_Gallery):
    LABEL, KIND = "Interface", "interface"


class Ff5MusicTab(MusicTab):
    PLATFORM_CHOICE = None
    HAS_MIDI = False

    def _build_source(self, top):
        self.src_var = tk.StringVar(value="Android")            # the only list; no choice shown
        ttk.Label(top, text="Ogg Vorbis files without the game's loop header; loop points are listed. "
                            "Titles come from the music player.").pack(side="left")

    def _load_mobile(self):
        return [], ""

    def _load_android(self):
        game = game_of(self.data)
        if game is None:
            return [], MISSING
        out = []
        for t in tracks(game):
            info = f"{t['title'] or 'No title: not in the music player'}\nFile: {t['file']} (bank {t['bank']}, id {t['id']})\n"
            if t["loop"]:
                total, start, end = t["loop"]
                info += f"Samples: {total}\nLoop: {start} to {end}\n"
            title = "".join(c for c in t["title"] if c.isalnum() or c in " -_'").strip()
            out.append({"name": f"{t['file'][:-4]}   {t['title']}".rstrip(), "data": t["data"], "ext": ".ogg",
                        "fname": f"{t['file'][:-4]}{' ' + title if title else ''}.ogg",
                        "info": info + f"Size: {len(t['data'])} bytes\n"})
        return out, ""


# ------------------------------------------------------------------- maps
class Ff5MapTab(TabBase):
    LABEL = "Maps"
    WANTS_APP = True
    REFRESH_ON_OPEN = True

    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.app = app if hasattr(app, "open_view") else None
        self.game = None
        self.current = None
        self._refs = []
        self._build()

    def _build(self):
        bar = ttk.Frame(self)
        bar.pack(fill="x", padx=8, pady=(6, 2))
        ttk.Label(bar, text="Layers").pack(side="left")
        self.layer_vars = [tk.BooleanVar(value=True) for _ in range(4)]
        for i, var in enumerate(self.layer_vars):
            ttk.Checkbutton(bar, text=str(i), variable=var, command=self._draw).pack(side="left")
        self.water, self.shadows = tk.BooleanVar(value=True), tk.BooleanVar(value=True)
        self.events, self.areas = tk.BooleanVar(), tk.BooleanVar()
        for text, var in (("Water", self.water), ("Shadows and light", self.shadows), ("Events", self.events),
                          ("Encounter areas", self.areas)):
            ttk.Checkbutton(bar, text=text, variable=var, command=self._draw).pack(side="left", padx=(8, 0))
        ttk.Label(bar, text="Floor of layer").pack(side="left", padx=(12, 2))
        self.floor = tk.StringVar(value="off")
        self.floor_box = ttk.Combobox(bar, textvariable=self.floor, values=("off", "0", "1", "2", "3"), width=4,
                                      state="readonly")
        self.floor_box.pack(side="left")
        self.floor_box.bind("<<ComboboxSelected>>", lambda _e: self._draw())
        self.note = ttk.Label(bar, text="")
        self.note.pack(side="left", padx=10)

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
        ev = ttk.Frame(right)
        self.event_list = ttk.Treeview(ev, columns=("what",), show="tree headings", selectmode="browse")
        self.event_list.heading("#0", text="event")
        self.event_list.heading("what", text="start and conditions")
        self.event_list.column("#0", width=60, stretch=False)
        self.event_list.column("what", width=260)
        self.event_list.pack(fill="both", expand=True)
        self.event_list.bind("<Double-1>", lambda _e: self._open_event())
        ttk.Label(ev, text="Double-click to read the event in Script Tools").pack(anchor="w")
        right.add(ev, text="Events")
        en = ttk.Frame(right)
        self.encounters = ttk.Treeview(en, columns=("what",), show="tree headings", selectmode="browse")
        self.encounters.heading("#0", text="area")
        self.encounters.heading("what", text="encounter group")
        self.encounters.column("#0", width=130, stretch=False)
        self.encounters.column("what", width=260)
        self.encounters.pack(fill="both", expand=True)
        self.encounters.bind("<Double-1>", lambda _e: self._open_group())
        ttk.Label(en, text="Double-click to open the group in the Data Browser").pack(anchor="w")
        right.add(en, text="Encounters")
        body.add(right, weight=2)

    def on_data_change(self):
        self.game = game_of(self.data)
        self.current = None
        self.panel.show(None)
        for widget in (self.event_list, self.encounters):
            widget.delete(*widget.get_children())
        self.info.delete("1.0", "end")
        try:
            self._refs = [] if self.game is None else [
                (key, self.game.map_name(*key)) for key in self.game.map_refs]
        except (KeyError, ValueError) as exc:
            self._refs = []
            self.note.config(text=f"{type(exc).__name__}: {exc}")
        else:
            self.note.config(text=f"{len(self._refs)} maps" if self.game else MISSING)
        self._fill()

    def _fill(self):
        query, chosen = self.query.get().strip().lower(), self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for bank, world in enumerate(WORLDS):
            rows = [(key, name) for key, name in self._refs
                    if key[0] == bank and (not query or query in name.lower() or query in str(key[1]))]
            if rows:
                self.tree.insert("", "end", iid=f"w{bank}", text=f"{world} ({len(rows)})", open=bool(query))
            for (b, number), name in rows:
                self.tree.insert(f"w{bank}", "end", iid=f"{b}/{number}", text=f"{number}  {name}".rstrip())
        if chosen and self.tree.exists(chosen[0]):
            self.tree.selection_set(chosen)

    def goto(self, bank, number):
        """Open a map, for jumps from other views."""
        iid = f"{bank}/{number}"
        if self.tree.exists(iid):
            self.tree.item(f"w{bank}", open=True)
            self.tree.see(iid)
            self.tree.selection_set(iid)

    def _open(self):
        selected = self.tree.selection()
        if not selected or "/" not in selected[0] or self.game is None:
            return
        key = tuple(map(int, selected[0].split("/")))
        if key == self.current:
            return
        self.current = key
        game_map = self.game.map(*key)
        self._describe(game_map)
        self._draw()
        self.panel.fit()

    def _describe(self, game_map):
        info, ref = game_map.info, game_map.ref
        lines = [self.game.map_name(*ref.key) or "(no name)", self.game.map_name(*ref.key, "ja"),
                 "", f"{WORLDS[ref.bank]}, map {ref.map}, pack {ref.pack}",
                 f"file mpk{ref.bank}_{ref.pack}.dat +0x{ref.offset:x}, {ref.size} bytes", "",
                 f"size {info['width']} x {info['height']} chips",
                 f"name shown on entry: {'yes' if info['show_name'] else 'no'}", f"music {info['music']}",
                 "chip sheets " + ", ".join(f"mc{s['mc']}_{s['variant']}" for s in info["chip_slots"] if s["mc"] >= 0),
                 f"start {info['spawn']['x']},{info['spawn']['y']} on layer {info['spawn']['layer']}",
                 f"far layer {'on' if info['far']['on'] else 'off'}, moving background "
                 f"{'on' if info['bg_anime']['on'] else 'off'} (not drawn)", "", "layers"]
        for i, layer in enumerate(info["layers"]):
            has = [name for name, there in (("chips", layer["tiles"]), ("floor", layer["floor"]),
                                            ("shadows", layer["shadow_bytes"])) if there]
            lines.append(f"  {i}: {', '.join(has) or 'empty'}; scroll {layer['scroll_x16']}/{layer['scroll_y16']} of 16"
                         + ("; wraps" if layer["wrap_x"] or layer["wrap_y"] else ""))
        self.info.delete("1.0", "end")
        self.info.insert("1.0", "\n".join(lines))
        service = Ff5EventService(self.game)
        self.event_list.delete(*self.event_list.get_children())
        for i, ev in enumerate(game_map.events):
            self.event_list.insert("", "end", iid=str(i), text=str(ev["id"]),
                                   values=(service.summary(ev["record"], len(ev["commands"])),))
        self.encounters.delete(*self.encounters.get_children())
        for i, area in enumerate(game_map.encounters["areas"]):
            whole = area["w"] <= 0 or area["h"] <= 0
            place = "whole map" if whole else f"{area['x']},{area['y']} {area['w']}x{area['h']}"
            row = self.game.tables.row("encounter_groups", area["group"])
            self.encounters.insert("", "end", iid=str(i), text=place, tags=(str(area["group"]),),
                                   values=(f"{area['group']} {row.name if row else ''}",))
        for i, var in enumerate(self.layer_vars):
            var.set(True)

    def _draw(self):
        if self.current is None:
            return
        game_map = self.game.map(*self.current)
        layers = [i for i, var in enumerate(self.layer_vars) if var.get() and i < len(game_map.info["layers"])]
        try:
            image, step = M.render(self.game, game_map, layers, self.water.get(), self.shadows.get())
        except ValueError as exc:
            self.note.config(text=str(exc))
            return
        floor = None if self.floor.get() == "off" else int(self.floor.get())
        text = "" if step == 1 else f"drawn at 1:{step}"
        if floor is not None and floor < len(game_map.info["layers"]):
            plane = M.floor_plane(game_map, floor)
            kinds = [] if plane is None else sorted({M.FLOORS[v][0] for v in set(plane.flat) if v in M.FLOORS})
            text += f"  layer {floor} floor: " + (", ".join(kinds) if kinds else "no floor data")
        if floor is not None or self.events.get() or self.areas.get():
            image = M.draw_overlays(image, game_map, step, floor, self.events.get(), self.areas.get())
        self.note.config(text=text.strip())
        self.panel.show(image, f"{self.game.map_name(*self.current)}  {image.width} x {image.height}")

    def _open_event(self):
        selected = self.event_list.selection()
        if selected and self.app is not None and self.current:
            view = self.app.open_view(Ff5ScriptToolsTab)
            if view is not None:
                view.open_event(*self.current, int(selected[0]))

    def _open_group(self):
        selected = self.encounters.selection()
        if selected and self.app is not None:
            view = self.app.open_view(Ff5DataBrowserTab)
            if view is not None:
                view.goto("encounter_groups", int(self.encounters.item(selected[0], "tags")[0]))


# ------------------------------------------------------------------- text


class Ff5TextTab(TitleTextTab):
    LANGS, MISSING, FILE = msd.LANGS, MISSING, "ff5_text.csv"

    def _sources(self):
        game = game_of(self.data)
        if game is None:
            return {}
        return game.texts()

    def _write(self, path, records):
        from .export import write_text
        write_text(path, records)


# -------------------------------------------------------------- boot data
class Ff5BootDataTab(TabBase):
    LABEL = "Boot Data"
    REFRESH_ON_OPEN = True
    COLUMNS = (("name", 190), ("kind", 70), ("start", 80), ("bytes", 70), ("records", 70), ("size", 60),
               ("left", 50), ("loader", 260))

    def __init__(self, parent, data):
        super().__init__(parent, data)
        self.note = ttk.Label(self, text="")
        self.note.pack(anchor="w", padx=8, pady=6)
        self.tree = ttk.Treeview(self, columns=[c for c, _w in self.COLUMNS], show="tree headings", selectmode="browse")
        self.tree.heading("#0", text="section")
        self.tree.column("#0", width=70, stretch=False)
        for name, width in self.COLUMNS:
            self.tree.heading(name, text=name)
            self.tree.column(name, width=width, stretch=name == "loader")
        self.tree.pack(fill="both", expand=True, padx=8)
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._show())
        self.hex = tk.Text(self, height=16, font=MONO, wrap="none")
        self.hex.pack(fill="both", expand=True, padx=8, pady=6)
        self._ranges = {}

    def on_data_change(self):
        self.tree.delete(*self.tree.get_children())
        self.hex.delete("1.0", "end")
        game = game_of(self.data)
        if game is None:
            self.note.config(text=MISSING)
            return
        ctx = game.tables
        starts, report = boot_schema.walk(ctx.boot, ctx.schema)
        sections = {s["id"]: s for s in ctx.schema["sections"]}
        for r in report:
            sec = sections.get(r["id"], {})
            start = starts[r["id"]]
            self._ranges[str(r["id"])] = (start, r["bytes"])
            self.tree.insert("", "end", iid=str(r["id"]), text=str(r["id"]), values=(
                r["name"], sec.get("kind", ""), f"0x{start:x}", r["bytes"], r.get("count", ""), sec.get("body", ""),
                r.get("tail", ""), f"{sec.get('loader') or ''} {sec.get('line') or ''}".strip()))
        errors = [f"{r['name']}: {e}" for r in report for e in r["errors"]]
        self.note.config(text=f"{ctx.schema['file']}, {len(ctx.boot)} bytes. " + (
            "; ".join(errors) if errors else "left = bytes after the last record; raw sections are not split into records."))

    def _show(self):
        start, size = self._ranges[self.tree.selection()[0]] if self.tree.selection() else (0, 0)
        blob = game_of(self.data).tables.boot[start:start + min(size, 4096)]
        self.hex.delete("1.0", "end")
        for i in range(0, len(blob), 16):
            row = blob[i:i + 16]
            self.hex.insert("end", f"{start + i:06x}  {row.hex(' '):<48}  "
                                   + "".join(chr(c) if 32 <= c < 127 else "." for c in row) + "\n")
        if size > len(blob):
            self.hex.insert("end", f"... {size - len(blob)} more bytes\n")


# ----------------------------------------------------------------- export
class Ff5ExportTab(TitleExportTab):
    MISSING = MISSING

    def _module(self):
        from . import export
        return export

    def _game(self):
        return game_of(self.data)
