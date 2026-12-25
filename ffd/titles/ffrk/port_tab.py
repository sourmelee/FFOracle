"""Ports page of Record Keeper: a hero as a character sheet of Final Fantasy Dimensions for Android."""
from __future__ import annotations

from PIL import Image, ImageDraw, ImageTk

from ...gui_core.base import TabBase
from ...gui_stub import filedialog, tk, ttk
from ...ports.tab import PortOutputTab
from . import port
from .data import KEY, game_of
from .player import MISSING

NEEDS = ("Load Final Fantasy Dimensions for Android (main.obb) in Project > Sources as well: the places of the poses are read from it, and the sheets are written for it. "
         "Until then the poses of a hero are shown as they will be laid out.")
GROUND = (64, 64, 96, 255)


class FigurePortTab(TabBase):
    LABEL = "Heroes for Dimensions"
    REFRESH_ON_OPEN = True
    EDITION = KEY

    def __init__(self, parent, data):
        super().__init__(parent, data)
        from ...ports.session import get_session
        self.sess = get_session(self.data)
        self.sess.add_listener(self._mark)
        self.game, self.sources, self.targets, self.item, self.image, self._photos, self._late = None, {}, [], None, None, [], None
        body = ttk.Panedwindow(self, orient="horizontal")
        body.pack(fill="both", expand=True, padx=8, pady=6)
        left = ttk.Frame(body)
        self.sheet = tk.StringVar(value="battle")
        for key, label in port.LABELS.items():
            ttk.Radiobutton(left, text=label, value=key, variable=self.sheet, command=self._fill).pack(anchor="w")
        self.query = tk.StringVar()
        entry = ttk.Entry(left, textvariable=self.query)
        entry.pack(fill="x", pady=(6, 0))
        entry.bind("<KeyRelease>", lambda _e: self._heroes())
        ttk.Label(left, text="Filter by name or number").pack(anchor="w")
        self.heroes = self._list(left, 14)
        ttk.Label(left, text="Takes the place of").pack(anchor="w", pady=(6, 0))
        self.places = self._list(left, 9)
        row = ttk.Frame(left)
        row.pack(fill="x", pady=4)
        ttk.Button(row, text="Add to the port set", command=self.add).pack(side="left")
        ttk.Button(row, text="Remove", command=self.remove).pack(side="left", padx=4)
        ttk.Button(row, text="Save sheet...", command=self.save).pack(side="right")
        self.menu = tk.BooleanVar(value=True)
        self.menu_box = ttk.Checkbutton(left, text="Also the small sheet of the menus", variable=self.menu, command=self._show)
        self.menu_box.pack(anchor="w")
        body.add(left, weight=1)
        right = ttk.Frame(body)
        self.note = ttk.Label(right, text="", wraplength=760, justify="left")
        self.note.pack(anchor="w")
        area = ttk.Frame(right)
        area.pack(fill="both", expand=True, pady=4)
        self.canvas = tk.Canvas(area, bg="#222", highlightthickness=0)
        across, down = ttk.Scrollbar(area, orient="horizontal", command=self.canvas.xview), ttk.Scrollbar(area, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=across.set, yscrollcommand=down.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        down.grid(row=0, column=1, sticky="ns")
        across.grid(row=1, column=0, sticky="ew")
        area.columnconfigure(0, weight=1)
        area.rowconfigure(0, weight=1)
        ttk.Label(right, text="Every dot becomes 2 x 2, as in the Android game. The Build page writes the port set into a copy of main.obb or a folder for FFSeraph.",
                  style="Muted.TLabel", wraplength=760, justify="left").pack(anchor="w", before=area, side="bottom")
        body.add(right, weight=3)

    def _list(self, parent, rows):
        frame = ttk.Frame(parent)
        frame.pack(fill="both", expand=True)
        tree = ttk.Treeview(frame, show="tree", selectmode="browse", height=rows)
        tree.column("#0", width=290)
        scroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="left", fill="y")
        tree.bind("<<TreeviewSelect>>", lambda _e: self._soon())
        return tree

    # ------------------------------------------------------------- lists
    def on_data_change(self):
        self.game = game_of(self.data)
        port.remember(self.game)
        self.sources = port.sources(self.game) if self.game else {}
        self._fill()

    def _fill(self):
        self._heroes()
        self.targets, base = [], None
        try:
            base = self.sess.base()
            self.targets = port.targets(base, self.sheet.get())
        except (KeyError, ValueError, IndexError, OSError) as exc:
            self.note.config(text=f"The Android files cannot be read: {exc}")
        self.places.delete(*self.places.get_children())
        for i, target in enumerate(self.targets):
            self.places.insert("", "end", iid=str(i), text=self._place(target))
        if self.targets:
            self.places.selection_set("0")
        self.menu_box.state(["!disabled" if self.sheet.get() == "battle" else "disabled"])
        self._show()

    def _heroes(self):
        kept, query, field = self.heroes.selection(), self.query.get().strip().lower(), self.sheet.get() == "field"
        self.heroes.delete(*self.heroes.get_children())
        for number, source in self.sources.items():
            label = self.game.label("Heroes", number)
            if (not query or query in label.lower()) and (not field or port.turns(self.game, source)):
                self.heroes.insert("", "end", iid=str(number), text=label)
        if kept and self.heroes.exists(kept[0]):
            self.heroes.selection_set(kept[0])
            self.heroes.see(kept[0])

    def _items(self):
        from ...ports.model import target_stem
        return {target_stem(i): i for i in self.sess.portset.items if i.kind == "character"}

    def _place(self, target, have=None):
        item = (self._items() if have is None else have).get(target.stem)
        if item is None:
            return f"{target.stem}  {target.label}"
        number = item.source.get("entry") if item.source.get("pack") == port.PACK else None
        return f"{target.stem}  {target.label}  ← " + (self.game.show_name("Heroes", number) or str(number) if number and self.game else "in the set")

    def _mark(self):
        if self.winfo_exists():
            have = self._items()
            for i, target in enumerate(self.targets):
                if self.places.exists(str(i)):
                    self.places.item(str(i), text=self._place(target, have))

    # ------------------------------------------------------------- the sheet
    def _made(self):
        """The port item of what is chosen, or ``None``."""
        from ...ports.model import PortItem
        hero, place = self.heroes.selection(), self.places.selection()
        if not hero or not place or self.game is None:
            return None
        target, number = self.targets[int(place[0])], int(hero[0])
        return PortItem("character", port.item_source(self.game, number, self.sheet.get()), {"mode": "replace", "id": target.model, "variant": target.variant},
                        {"spec": "auto", "menu_sheet": bool(self.menu.get())}, note=f"{self.game.show_name('Heroes', number)} / {target.label}")

    def _soon(self):
        if self._late:
            self.after_cancel(self._late)
        self._late = self.after(40, self._show)

    def _show(self):
        self._late, self._photos, self.item, self.image = None, [], None, None
        self.canvas.delete("all")
        hero = self.heroes.selection()
        if self.game is None or not hero:
            self.note.config(text=MISSING if self.game is None else "Choose a hero." if self.targets else NEEDS)
            return
        item, y = self._made(), 4
        try:
            if item is None:
                image, notes = port.sheet(self.game, int(hero[0]), self.sheet.get())
                self.image = image.resize((image.width * 2, image.height * 2), Image.NEAREST)
                self._row(y, (("Poses", self.image),))
                self.note.config(text="\n".join([NEEDS, *notes]))
            else:
                from ...ports.convert import convert_item
                from ...ports.model import target_stem
                base, stem = self.sess.base(), target_stem(item)
                done = convert_item(item, self.sess.sources(), base, self.sess.ctx(), stem=stem, encode_files=False)
                self.item, self.image = item, done.image
                for title, image, original in ((stem, done.image, base.original_image(stem)), *((x.stem, x.image, base.original_image(x.stem)) for x in done.extra)):
                    y = self._row(y, ((f"{title}, converted", self._tight(image, original)), ("of the Android game", self._tight(original, image))))
                if self.sheet.get() == "battle":
                    self._row(y, (("Moves in battle, as the Android game plays them: converted above, its own below", self._moves(base, done.image, base.original_image(stem))),))
                self.note.config(text="\n".join(done.notes[1:] if done.notes else ()) or "Every pose is there.")
        except (LookupError, ValueError, OSError) as exc:
            self.note.config(text=f"This cannot be converted: {exc}")
        self.canvas.configure(scrollregion=self.canvas.bbox("all") or (0, 0, 1, 1))

    @staticmethod
    def _tight(image, other):
        """Without the empty part that both sheets have below and to the right."""
        if image is None:
            return None
        boxes = [b for b in (i.convert("RGBA").getchannel("A").getbbox() for i in (image, other) if i is not None) if b]
        return image.crop((0, 0, min(image.width, max((b[2] for b in boxes), default=1) + 8), min(image.height, max((b[3] for b in boxes), default=1) + 8)))

    def _row(self, y, pictures):
        x, high = 4, 0
        for title, image in pictures:
            if image is None:
                continue
            ground = Image.new("RGBA", image.size, GROUND)
            ground.alpha_composite(image.convert("RGBA"))
            self._photos.append(ImageTk.PhotoImage(ground))
            self.canvas.create_text(x, y, text=title, anchor="nw", fill="#ccc")
            self.canvas.create_image(x, y + 18, image=self._photos[-1], anchor="nw")
            x, high = x + max(image.width, 7 * len(title)) + 14, max(high, image.height)
        return y + high + 30

    @staticmethod
    def _moves(base, *sheets):
        from ...sprites import battle_spec
        record = battle_spec.android_record(base.file("btlanm_sp.dat"), battle_spec.JOB_RECORD)
        keys = [(a, k) for a in range(len(record.anims)) for k in range(record.anims[a][0])]
        cell, columns, rows = 64, 14, [s for s in sheets if s is not None]
        out = Image.new("RGBA", (cell * columns, (len(keys) + columns - 1) // columns * (cell * len(rows) + 16)))
        pen = ImageDraw.Draw(out)
        for i, (a, k) in enumerate(keys):
            x, y = i % columns * cell, i // columns * (cell * len(rows) + 16)
            pen.text((x + 2, y + 2), f"{a}.{k}", fill=(200, 200, 200, 255))
            for j, sheet in enumerate(rows):
                out.paste(battle_spec.android_frame(record, sheet, a, k, (cell, cell)), (x, y + 14 + j * cell))
        return out

    # ------------------------------------------------------------- buttons
    def add(self):
        item = self._made()
        if item is None:
            self.note.config(text=NEEDS if not self.targets else "Choose a hero and the sheet that it replaces.")
            return
        from ...ports.model import target_stem
        old, items = self._items().get(target_stem(item)), self.sess.portset.items
        if old is None:
            items.append(item)
        else:
            item.id, item.enabled = old.id, old.enabled
            items[items.index(old)] = item
        self.sess.changed()
        self.note.config(text=f"{target_stem(item)} is in the port set. The Build page writes it.")

    def remove(self):
        place = self.places.selection()
        old = self._items().get(self.targets[int(place[0])].stem) if place else None
        if old is not None:
            self.sess.portset.items.remove(old)
            self.sess.changed()

    def save(self):
        hero = self.heroes.selection()
        if self.image is None or not hero:
            return
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".png", initialfile=f"hero_{hero[0]}_{self.sheet.get()}.png")
        if path:
            self.image.save(path)
            self.note.config(text=f"Saved {path}")


class BuildTab(PortOutputTab):
    """The Build page of Ports, for this edition too."""
