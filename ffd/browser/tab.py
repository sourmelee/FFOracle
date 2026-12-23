"""Data Browser — every decoded table of a game: the tables at the left, their records with chosen
columns, a filter language (``level>60 element=4 name~dragon``), and for the chosen record its picture, name and
description, every field with its meaning and the bytes it reads, links between tables in both directions,
JSON / CSV export and the AP calculator for jobs.

All games use this page. For Dimensions / Legends the tables come from ``ffd.titles.dimensions.tables`` (FFSentinel
schemas and the names of ``ffd.services.names``); the i-mode edition adds a choice of chapter, and its records get
their English names from the Android version when that is loaded too."""
from __future__ import annotations

import re
import threading

from PIL import Image, ImageTk

from ..gui_stub import tk, ttk, filedialog, messagebox
from ..gui_core.base import TabBase
from ..services.assets import default_raw_dir
from ..services import tables as T

MONO = ('Consolas', 9)


def _words(v, short=False):
    """A value as text, lists without brackets; ``short``: of a number in a list that has a reading, the reading alone."""
    if not isinstance(v, (list, tuple)):
        return str(v)
    return ', '.join(f'({_words(x, short)})' if isinstance(x, (list, tuple)) else short and getattr(x, 'text', '') or str(x) for x in v)


def _fmt(v, limit=60):
    if isinstance(v, (bytes, bytearray)):
        s = bytes(v).hex(' ')
    elif isinstance(v, float):
        s = f'{v:g}'
    else:
        s = _words(v)
    return s if len(s) <= limit else s[:limit - 1] + '…'


class DataBrowserTab(TabBase):
    LABEL = "Data Browser"
    WANTS_APP = True
    PLATFORM_CHOICE = ("platform", "Android", "Mobile")
    HAS_CALC = True                                        # the AP calculator uses FFD's job model
    HAS_RAW_FOLDER = True
    HAS_STRUCT = True                                      # the engine's in-memory record is known
    ENGINE_NOTE = 'record in memory of the Android program (schema of FFSentinel); body = bytes that feed it'
    UNREAD_NOTE = 'red = no reader of this byte was found'

    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.raw_dir = default_raw_dir()
        self.ctx = None
        self.key = 'items'
        self.history = []
        self._pictures, self._photo, self._reading = {}, None, None
        self._sort = (None, False)
        self._build()
        self.on_data_change()

    # ------------------------------------------------------------------ UI
    def _build(self):
        top = ttk.Frame(self)
        top.pack(fill='x', padx=6, pady=(6, 2))
        self._build_source(top)
        ttk.Label(top, text='Filter').pack(side='left', padx=(0, 4))
        self.filter_var = tk.StringVar()
        fe = ttk.Entry(top, textvariable=self.filter_var, width=34)
        fe.pack(side='left', fill='x', expand=True)
        fe.bind('<Return>', lambda _e: self._fill_rows())
        fe.bind('<KeyRelease>', lambda _e: self.after_idle(self._fill_rows))
        ttk.Button(top, text='Clear', width=6, command=lambda: (self.filter_var.set(''), self._fill_rows())).pack(side='left', padx=(2, 10))
        ttk.Button(top, text='◀ Back', width=8, command=self._back).pack(side='left')
        ttk.Button(top, text='Save JSON…', command=lambda: self._export('json')).pack(side='left', padx=(10, 2))
        ttk.Button(top, text='Save CSV…', command=lambda: self._export('csv')).pack(side='left')
        second = ttk.Frame(self)
        second.pack(fill='x', padx=6)
        self.note = ttk.Label(second, text='', style='Muted.TLabel')
        self.note.pack(side='left')
        if self.HAS_RAW_FOLDER:
            ttk.Button(second, text='Raw folder…', command=self._choose_dir).pack(side='right', padx=(4, 0))
        self.cols_var = tk.StringVar()
        ce = ttk.Entry(second, textvariable=self.cols_var, width=52)
        ce.pack(side='right')
        ce.bind('<Return>', lambda _e: self._fill_rows(rebuild=True))
        ttk.Label(second, text='Columns').pack(side='right', padx=(10, 4))

        body = ttk.Panedwindow(self, orient='horizontal')
        body.pack(fill='both', expand=True, padx=6, pady=4)
        self.tables = ttk.Treeview(body, show='tree', selectmode='browse')
        self.tables.column('#0', width=200, minwidth=90)
        self.tables.bind('<<TreeviewSelect>>', lambda _e: self._pick_table())
        body.add(self.tables, weight=0)
        body.bind('<Configure>', self._first_layout)
        self.body = body

        left = ttk.Frame(body)
        self.tree = ttk.Treeview(left, show='headings', selectmode='browse')
        ys = ttk.Scrollbar(left, orient='vertical', command=self.tree.yview)
        xs = ttk.Scrollbar(left, orient='horizontal', command=self.tree.xview)
        self.tree.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        self.tree.grid(row=0, column=0, sticky='nsew')
        ys.grid(row=0, column=1, sticky='ns')
        xs.grid(row=1, column=0, sticky='ew')
        left.rowconfigure(0, weight=1)
        left.columnconfigure(0, weight=1)
        self.tree.bind('<<TreeviewSelect>>', lambda _e: self._inspect())
        body.add(left, weight=3)

        side = ttk.Frame(body)
        head = ttk.Frame(side)                             # who or what the record is
        head.pack(fill='x', pady=(0, 4))
        self.picture = ttk.Label(head)
        self.picture.pack(side='left', padx=(0, 8))
        words = ttk.Frame(head)
        words.pack(side='left', fill='both', expand=True)
        self.title = ttk.Label(words, text='', font=('TkDefaultFont', 13, 'bold'), wraplength=360, justify='left')
        self.title.pack(anchor='w')
        self.subtitle = ttk.Label(words, text='', wraplength=360, justify='left')
        self.subtitle.pack(anchor='w', fill='x')
        side.bind('<Configure>', lambda e: [w.config(wraplength=max(120, e.width - 150)) for w in (self.title, self.subtitle)])
        right = ttk.Notebook(side)
        right.pack(fill='both', expand=True)
        ff = ttk.Frame(right)
        self.meaning = ttk.Label(ff, text='', wraplength=460, justify='left')
        self.meaning.pack(side='bottom', anchor='w', fill='x')
        ff.bind('<Configure>', lambda e: self.meaning.config(wraplength=max(120, e.width - 8)))
        self.ftree = ttk.Treeview(ff, columns=('value', 'bytes', 'hex'), show='tree headings', selectmode='browse')
        self.ftree.heading('#0', text='Field')
        self.ftree.column('#0', width=140)
        for c, t, w in (('value', 'Value', 140), ('bytes', 'Bytes', 52), ('hex', 'Hex', 74)):
            self.ftree.heading(c, text=t)
            self.ftree.column(c, width=w, stretch=c == 'value')
        self.ftree.pack(fill='both', expand=True)
        self.ftree.bind('<<TreeviewSelect>>', lambda _e: self._highlight())
        self.ftree.bind('<Double-1>', lambda _e: self._add_column())
        right.add(ff, text='Fields')
        lf = ttk.Frame(right)
        self.links = ttk.Treeview(lf, columns=('target',), show='tree headings', selectmode='browse')
        self.links.heading('#0', text='Link')
        self.links.heading('target', text='Record')
        self.links.column('#0', width=140)
        ttk.Label(lf, text='Double-click to jump. ← are records that name this one.', style='Muted.TLabel').pack(side='bottom', anchor='w')
        self.links.pack(fill='both', expand=True)
        self.links.bind('<Double-1>', lambda _e: self._follow())
        right.add(lf, text='Links')
        self.text = tk.Text(right, wrap='word', height=12, width=54)
        right.add(self.text, text='Text')
        self.raw = tk.Text(right, font=MONO, wrap='none', height=20, width=54)
        self.raw.tag_configure('sel_field', background='#ffd966', foreground='#000')
        self.raw.tag_configure('unread', foreground='#d33')
        right.add(self.raw, text='Bytes')
        ef = ttk.Frame(right)
        self.etree = ttk.Treeview(ef, columns=('name', 'value', 'body'), show='tree headings', selectmode='browse')
        self.etree.heading('#0', text='At')
        self.etree.column('#0', width=70, stretch=False)
        for c, t, w in (('name', 'Name', 150), ('value', 'Value', 150), ('body', 'From bytes', 100)):
            self.etree.heading(c, text=t)
            self.etree.column(c, width=w, stretch=c == 'value')
        ttk.Label(ef, text=self.ENGINE_NOTE, style='Muted.TLabel', wraplength=420, justify='left').pack(side='bottom', anchor='w')
        self.etree.pack(fill='both', expand=True)
        if self.HAS_STRUCT:
            right.add(ef, text='In memory')
        if self.HAS_CALC:
            self.calc = ttk.Frame(right)
            self._build_calc(self.calc)
            right.add(self.calc, text='AP calculator')
        self.right = right
        body.add(side, weight=2)

    def _first_layout(self, event):
        """Once, when the page has its size: the records get the larger part."""
        if event.width > 400:
            self.body.unbind('<Configure>')
            self.after_idle(lambda: (self.body.sashpos(0, 204), self.body.sashpos(1, 204 + int((event.width - 204) * 0.58))))

    def _build_source(self, top):
        """The controls that choose where the tables come from: the chapter, in the i-mode edition."""
        from ..gui_core.mobile_source import MobileSourceBox
        self.platform = tk.StringVar(value='Android')      # follows the edition at the top of the window
        self.source_row = ttk.Frame(top)
        self.source_row.pack(side='left')
        ttk.Label(self.source_row, text='Chapter').pack(side='left', padx=(0, 4))
        self.sp_box = MobileSourceBox(self.source_row, self.data, self.on_data_change)
        self.sp_box.pack(side='left', padx=(0, 10))

    def _show_chapters(self):
        if self.PLATFORM_CHOICE:
            if self.platform.get() == 'Mobile':
                self.source_row.pack(side='left', before=self.source_row.master.winfo_children()[1])
            else:
                self.source_row.pack_forget()

    def _build_calc(self, f):
        row = ttk.Frame(f)
        row.pack(fill='x', pady=4)
        ttk.Label(row, text='job id').pack(side='left')
        self.calc_job = tk.IntVar(value=1)
        ttk.Spinbox(row, from_=0, to=32, textvariable=self.calc_job, width=4).pack(side='left')
        ttk.Label(row, text='AP').pack(side='left', padx=(8, 0))
        self.calc_ap = tk.IntVar(value=500)
        ttk.Entry(row, textvariable=self.calc_ap, width=8).pack(side='left')
        ttk.Label(row, text='cap').pack(side='left', padx=(8, 0))
        self.calc_cap = tk.IntVar(value=20)
        ttk.Spinbox(row, from_=0, to=20, textvariable=self.calc_cap, width=4).pack(side='left')
        ttk.Button(row, text='run', command=self._calc).pack(side='left', padx=6)
        self.calc_out = tk.Text(f, font=MONO, wrap='word', width=54)
        self.calc_out.pack(fill='both', expand=True)
        ttk.Label(f, text='progression.add_ap from level 0 (ARM-verified model)', foreground='#777').pack(anchor='w')

    # --------------------------------------------------------------- data
    def _specs(self):
        return self.ctx.specs if self.ctx is not None else T.SPECS

    def _make_context(self):
        """The tables to show, or ``None`` when nothing is loaded."""
        from ..titles.dimensions.tables import dimensions_tables, legends_tables
        self.sp_box.refresh(self.data)
        android = dimensions_tables(self.data, self.raw_dir)
        if self.platform.get() == 'Mobile':
            return legends_tables(self.sp_box.assets(), android)
        return android

    def _missing(self):
        """What to say when the tables cannot be read."""
        if self.platform.get() == 'Mobile':
            return 'no Mobile chapter — load an .sp in Project > Sources'
        return 'boot_data.dat not found — load an .obb (Project > Sources) or choose the raw folder'

    def on_data_change(self):
        self.ctx = self._make_context()
        self._pictures.clear()
        self._show_chapters()
        self.tables.delete(*self.tables.get_children())
        for key, spec in self._specs().items():
            self.tables.insert('', 'end', iid=key, text=_table_name(spec.label))
        self._select_table(self.key, keep_history=True)

    def _pick_table(self):
        chosen = self.tables.selection()
        if chosen and chosen[0] != self.key:
            self._select_table(chosen[0])

    def _choose_dir(self):
        d = filedialog.askdirectory(title='Folder with boot_data.dat / system_message / map packs')
        if d:
            self.raw_dir = d
            self.on_data_change()

    def _select_table(self, key, keep_history=False, then=None):
        key = key if key in self._specs() else next(iter(self._specs()))      # the other platform may lack a table
        self.key = key
        spec = self._specs()[key]
        if self.tables.exists(key) and self.tables.selection() != (key,):
            self.tables.selection_set(key)
            self.tables.see(key)
        self.cols_var.set(', '.join(spec.columns))
        if self.ctx is None or (key != 'shops' and not self.ctx.available()):
            self.tree.delete(*self.tree.get_children())    # rows of the previous source
            self.note.config(text=self._missing())
            self._inspect()
            return
        if key in self.ctx._rows:
            self._fill_rows(rebuild=True)
            if then:
                then()
            return
        self.note.config(text=f'Reading {_table_name(spec.label)}… {spec.note}')
        self.tree.delete(*self.tree.get_children())
        box = {}
        ctx = self.ctx

        def work():
            try:
                ctx.rows(key)
                ctx.byte_map(key)
            except Exception as e:
                box['err'] = e

        th = threading.Thread(target=work, daemon=True)
        th.start()

        def poll():
            if th.is_alive():
                self.after(100, poll)
                return
            if ctx is not self.ctx:                        # the source changed meanwhile
                return
            if 'err' in box:
                self.note.config(text=f'{spec.label}: {type(box["err"]).__name__}: {box["err"]}')
                return
            if self.key == key:
                self._fill_rows(rebuild=True)
                if then:
                    then()
        poll()

    def _columns(self):
        return ['id', 'name'] + [c.strip() for c in self.cols_var.get().split(',') if c.strip()]

    def _fill_rows(self, rebuild=False):
        if self.ctx is None or self.key not in self.ctx._rows:
            return
        cols = self._columns()
        if rebuild or list(self.tree['columns']) != cols:
            self.tree['columns'] = cols
            for c in cols:
                self.tree.heading(c, text=_title(c), command=lambda c=c: self._sort_by(c))
                self.tree.column(c, width=48 if c == 'id' else (180 if c == 'name' else max(80, 24 + 7 * len(_title(c)))),
                                 minwidth=40, stretch=False)
        rows = self.ctx.rows(self.key)
        q = self.filter_var.get().strip()
        if q:
            try:
                rows = [r for r in rows if T.match(r, q)]
            except Exception:
                pass
        k, rev = self._sort
        if k:
            rows = sorted(rows, key=lambda r: _sortkey(r.get(k)), reverse=rev)
        sel = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for r in rows:
            self.tree.insert('', 'end', iid=str(r.id), values=[_name(r) if c == 'name' else _cell(r.get(c, '')) for c in cols])
        unread = self.ctx.unread_bytes(self.key)
        body_len = len(next((r.body for r in rows if r.body), b''))
        count, whole = len(rows), len(self.ctx.rows(self.key))
        self.note.config(text=f'{self._specs()[self.key].label}: {count} record{"" if count == 1 else "s"}'
                              + (f' of {whole}' if count != whole else '')
                              + (f'  ·  {body_len} bytes each, without a known use: {unread or "none"}' if body_len else ''))
        shown = self.tree.get_children()
        keep = sel[0] if sel and self.tree.exists(sel[0]) else next((i for i in shown if self.ctx.row(self.key, int(i)).name not in ('', '-')), None)
        if keep is not None:
            self.tree.selection_set(keep)
            if sel:
                self.tree.see(keep)
        else:
            self._inspect()
        self._read_the_rest()

    def _read_the_rest(self):
        """The other tables, in the background, so that the links show every record that names this one."""
        ctx = self.ctx
        if self._reading is ctx:
            return
        self._reading = ctx
        waiting = [k for k in self._specs() if k not in ctx._rows]
        if not waiting:
            return

        def work():
            for key in waiting:
                try:
                    ctx.rows(key)
                except Exception:                          # the table says so when it is chosen
                    pass
        thread = threading.Thread(target=work, daemon=True)
        thread.start()

        def poll():
            if thread.is_alive():
                self.after(300, poll)
            elif ctx is self.ctx:
                self._fill_links()
        self.after(300, poll)

    def _sort_by(self, c):
        k, rev = self._sort
        self._sort = (c, not rev if k == c else False)
        self._fill_rows()

    # ----------------------------------------------------------- inspector
    def _cur(self):
        sel = self.tree.selection()
        return self.ctx.row(self.key, int(sel[0])) if sel and self.ctx else None

    def _inspect(self):
        r = self._cur()
        self.ftree.delete(*self.ftree.get_children())
        self.links.delete(*self.links.get_children())
        self.raw.delete('1.0', 'end')
        self.text.delete('1.0', 'end')
        self.meaning.config(text='Choose a field to read what it means; double-click it to make it a column.' if r else '')
        self._show_head(r)
        if r is None:
            return
        bm = self.ctx.byte_map(self.key)
        for k, v in r.fields.items():
            offs = bm.get(k, [])
            hx = ' '.join(f'{r.body[o]:02x}' for o in offs[:8] if o < len(r.body))
            iid = self.ftree.insert('', 'end', iid=f'f:{k}', text=_title(k), values=(_fmt(v, 200), _ranges(offs), hx))
            if isinstance(v, (list, tuple)) and v and len(v) <= 40 and not isinstance(v, (bytes, bytearray)):
                for i, x in enumerate(v):
                    self.ftree.insert(iid, 'end', text=f'[{i}]', values=(_fmt(x, 200), '', ''))
        # engine struct
        self.etree.delete(*self.etree.get_children())
        try:
            ev = self.ctx.engine_view(self.key, r)
        except Exception as e:
            ev = [(0, f'error: {e}', '', [])]
        for off, name, val, feeds in ev:
            self.etree.insert('', 'end', text=f'+0x{off:02x}', values=(name, _fmt(val, 80), _ranges(feeds)),
                              tags=('unnamed',) if name.startswith('(') else ())
        self.etree.tag_configure('unnamed', foreground='#c00')
        # bytes
        unread = set(self.ctx.unread_bytes(self.key))
        b = r.body
        for i in range(0, len(b), 16):
            self.raw.insert('end', f'+0x{i:02x}  ')
            for j in range(i, min(i + 16, len(b))):
                self.raw.insert('end', f'{b[j]:02x}', ('unread',) if j in unread else ())
                self.raw.insert('end', ' ')
            self.raw.insert('end', '\n')
        if b:
            self.raw.insert('end', '\n' + self.UNREAD_NOTE + '\n')
            try:
                eng = set(o for _off, _n, _v, f in self.ctx.engine_view(self.key, r) for o in f)
            except Exception:
                eng = set()
            if eng:
                gap = sorted(set(unread) & eng)
                if gap:
                    self.raw.insert('end', f'read by the engine loader but not by the toolkit decoder: {gap}\n')
        self._fill_links()
        self.text.insert('end', '\n\n'.join(dict.fromkeys(filter(None, (r.name, r.jp, r.desc)))) + '\n')
        if self.HAS_CALC:
            self.right.tab(self.calc, state='normal' if self.key == 'jobs' else 'hidden')
            if self.key == 'jobs':
                self.calc_job.set(r.id)

    def _show_head(self, r):
        """Name, what the game says about it, and its picture where the edition has one."""
        self.title.config(text=f'{_name(r)}' if r else '')
        self.subtitle.config(text='' if r is None else '  ·  '.join(filter(None, (
            f'{_table_name(self._specs()[self.key].label)} {r.id}', r.jp if r.jp != r.name else '', ' '.join(r.desc.split())))))
        image = None
        if r is not None:
            key = self.key, r.id
            if key not in self._pictures:
                try:
                    self._pictures[key] = thumbnail(self.record_picture(self.key, r))
                except Exception:                          # a picture is a help, never a reason to fail
                    self._pictures[key] = None
                if len(self._pictures) > 200:
                    self._pictures.pop(next(iter(self._pictures)))
            image = self._pictures[key]
        self._photo = ImageTk.PhotoImage(image, master=self) if image is not None else None
        self.picture.config(image=self._photo or '')

    def record_picture(self, table, row):
        """The picture (PIL) that shows a record, or ``None``."""
        from .pictures import dimensions, legends
        if self.platform.get() == 'Mobile':
            return legends(self.sp_box.assets(), table, row)
        return dimensions(self.ctx.files, table, row)

    def _fill_links(self):
        """Links of the record, outgoing then incoming."""
        r = self._cur()
        self.links.delete(*self.links.get_children())
        if r is None:
            return
        for label, tab, i in r.links:
            t = self.ctx.row(tab, i)
            self.links.insert('', 'end', text=f'→ {label}', values=(f'{self._table_label(tab)} {i}: {_name(t) if t else "?"}',),
                              tags=(f'{tab}:{i}',))
        for k2, rows in list(self.ctx._rows.items()):
            for r2 in rows:
                for label, tab, i in r2.links:
                    if tab == self.key and i == r.id:
                        self.links.insert('', 'end', text=f'← {label}', values=(f'{self._table_label(k2)} {r2.id}: {_name(r2)}',),
                                          tags=(f'{k2}:{r2.id}',))

    def _table_label(self, key):
        spec = self._specs().get(key)
        return _table_name(spec.label) if spec else key

    def _field(self, iid):
        """The key of a line of the field list; a part of a list belongs to its field."""
        return (self.ftree.parent(iid) or iid)[2:]

    def _highlight(self):
        self.raw.tag_remove('sel_field', '1.0', 'end')
        sel = self.ftree.selection()
        if not sel:
            return
        name = self._field(sel[0])
        self.meaning.config(text=self.ctx.meaning(self.key, name) or 'No note about this field.')
        for o in self.ctx.byte_map(self.key).get(name, []):
            line, col = o // 16 + 1, 7 + 3 * (o % 16)
            self.raw.tag_add('sel_field', f'{line}.{col}', f'{line}.{col + 2}')

    def _add_column(self):
        sel = self.ftree.selection()
        if not sel or self.ftree.parent(sel[0]):
            return
        name = self._field(sel[0])
        cols = [c.strip() for c in self.cols_var.get().split(',') if c.strip()]
        if name not in cols:
            cols.append(name)
            self.cols_var.set(', '.join(cols))
            self._fill_rows(rebuild=True)

    def _follow(self):
        sel = self.links.selection()
        if not sel:
            return
        tag = self.links.item(sel[0], 'tags')[0]
        tab, i = tag.split(':')
        self.goto(tab, int(i))

    def goto(self, key, rid, push=True):
        if push and self._cur() is not None:
            self.history.append((self.key, self._cur().id))
        self.filter_var.set('')

        def sel():
            if self.tree.exists(str(rid)):
                self.tree.selection_set(str(rid))
                self.tree.see(str(rid))
        if key == self.key:
            self._fill_rows()
            sel()
        else:
            self._select_table(key, then=sel)

    def _back(self):
        if self.history:
            k, i = self.history.pop()
            self.goto(k, i, push=False)

    # ------------------------------------------------------------- extras
    def _calc(self):
        self.calc_out.delete('1.0', 'end')
        try:
            res = T.ap_calculator(self.ctx.records, self.calc_job.get(), self.calc_ap.get(), self.calc_cap.get())
        except Exception as e:
            self.calc_out.insert('end', f'{type(e).__name__}: {e}')
            return
        names = {1: 'abilities', 2: 'magic'}
        lines = [f"job {res['job']}: level {res['level']}" + ('' if res['ap_enabled'] else '  (job earns no AP)'),
                 f"AP carried {res['ap_carried']}, next level costs {res['next_threshold']} (need {res['to_next']})",
                 '', 'learned:']
        for kind, ident in res['learned']:
            t = self.ctx.row(names[kind], ident) if kind in names else None
            lines.append(f'  {("ability", "magic", "special")[kind - 1] if 1 <= kind <= 3 else kind} {ident}'
                         + (f' {t.name}' if t else (' (ability slot +1)' if kind == 3 else '')))
        lines += ['', 'cumulative AP per level: ' + ', '.join(map(str, res['cumulative']))]
        self.calc_out.insert('end', '\n'.join(lines))

    def _export(self, fmt):
        if self.ctx is None or self.key not in self.ctx._rows:
            return
        p = filedialog.asksaveasfilename(defaultextension='.' + fmt, initialfile=f'{self.key}.{fmt}')
        if not p:
            return
        try:
            with open(p, 'w', encoding='utf-8', newline='') as fh:
                fh.write(self.ctx.export(self.key, fmt))
        except Exception as e:
            messagebox.showerror('Export failed', str(e))


#: words of field keys that are written in capitals
CAPITALS = {'id': 'ID', 'hp': 'HP', 'mp': 'MP', 'ap': 'AP', 'abp': 'ABP', 'exp': 'EXP', 'ai': 'AI', 'ko': 'KO', 'sfx': 'SFX', 'xp': 'XP'}
#: short words of field keys in full
IN_FULL = {'elem': 'element', 'str': 'strength', 'spd': 'speed', 'vit': 'vitality', 'int': 'intellect', 'mnd': 'mind', 'atk': 'attack', 'def': 'defence',
           'mdef': 'magic defence', 'mevade': 'magic evasion', 'mdefense': 'magic defense', 'mblock': 'magic block', 'pct': '%', 'phys': 'physical', 'mag': 'magic', 'mod': 'modifier', 'mod1': 'modifier 1',
           'mod2': 'modifier 2'}


def _title(key):
    """``magic_defence`` -> "Magic defence"."""
    words = [CAPITALS.get(w) or IN_FULL.get(w, w) for w in str(key).split('_')]
    return ' '.join([words[0][:1].upper() + words[0][1:], *words[1:]])


def _table_name(label):
    """"Items (section 5)" -> "Items"; where a table stands in the file is in the line above the rows."""
    return re.sub(r' \((?:section|form\.bin|event op).*\)$', '', label)


def _name(row):
    """The name of a record; the games mark removed records with a word or a dash."""
    return {'削除': '(removed)', '-': '(empty)', '': '(no name)'}.get(row.name.strip(), row.name)


def thumbnail(image, side=112):
    """The picture without its empty edges, enlarged by whole numbers up to ``side``."""
    if image is None:
        return None
    image = image.convert('RGBA')
    box = image.getchannel('A').getbbox()
    if box is None:
        return None
    image = image.crop(box)
    n = side // max(image.size)
    if n > 1:
        return image.resize((image.width * n, image.height * n), Image.Resampling.NEAREST)
    if n < 1:
        image.thumbnail((side, side), Image.Resampling.LANCZOS)
    return image


def _cell(v):
    if isinstance(v, (bytes, bytearray)):
        return bytes(v).hex()
    s = _words(v, short=True)
    return s if len(s) <= 40 else s[:39] + '…'


def _sortkey(v):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return (0, v, '')
    return (1, 0, str(v))


def _ranges(offs):
    if not offs:
        return ''
    out, start, prev = [], offs[0], offs[0]
    for o in offs[1:] + [None]:
        if o is not None and o == prev + 1:
            prev = o
            continue
        out.append(f'{start}' if start == prev else f'{start}–{prev}')
        if o is not None:
            start = prev = o
    return ','.join(out)
