"""Data Browser — every decoded game table in one dense view: rows with chosen columns, a
filter language (``level>60 element=4 name~dragon``), an inspector with every field, its meaning and
the body bytes it reads, links between tables in both directions, JSON / CSV export and the AP
calculator for jobs.  The tables come from ``ffd.titles.dimensions.tables`` (FFSentinel schemas and
the names of ``ffd.services.names``).  The platform switch shows an i-mode chapter; its records get
their English names from the Android version when that is loaded too."""
from __future__ import annotations

import threading

from ..gui_stub import tk, ttk, filedialog, messagebox
from ..gui_core.base import TabBase
from ..services.assets import default_raw_dir
from ..services import tables as T

MONO = ('Consolas', 9)


def _fmt(v, limit=60):
    if isinstance(v, (bytes, bytearray)):
        s = bytes(v).hex(' ')
    elif isinstance(v, float):
        s = f'{v:g}'
    elif isinstance(v, int) and not isinstance(v, bool) and v > 255:
        s = f'{v} (0x{v:x})'
    else:
        s = str(v)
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
        self._sort = (None, False)
        self._build()
        self.on_data_change()

    # ------------------------------------------------------------------ UI
    def _build(self):
        top = ttk.Frame(self)
        top.pack(fill='x', padx=6, pady=(6, 2))
        self._build_source(top)
        self.table_var = tk.StringVar()
        self.table_cb = ttk.Combobox(top, textvariable=self.table_var, state='readonly', width=28,
                                     values=[s.label for s in self._specs().values()])
        self.table_cb.pack(side='left')
        self.table_cb.bind('<<ComboboxSelected>>', lambda _e: self._select_table(
            [k for k, s in self._specs().items() if s.label == self.table_var.get()][0]))
        ttk.Label(top, text='filter').pack(side='left', padx=(10, 2))
        self.filter_var = tk.StringVar()
        fe = ttk.Entry(top, textvariable=self.filter_var, width=40)
        fe.pack(side='left')
        fe.bind('<Return>', lambda _e: self._fill_rows())
        fe.bind('<KeyRelease>', lambda _e: self.after_idle(self._fill_rows))
        ttk.Label(top, text='columns').pack(side='left', padx=(10, 2))
        self.cols_var = tk.StringVar()
        ce = ttk.Entry(top, textvariable=self.cols_var, width=40)
        ce.pack(side='left', fill='x', expand=True)
        ce.bind('<Return>', lambda _e: self._fill_rows(rebuild=True))
        ttk.Button(top, text='◀ back', command=self._back).pack(side='left', padx=4)
        ttk.Button(top, text='JSON…', command=lambda: self._export('json')).pack(side='left')
        ttk.Button(top, text='CSV…', command=lambda: self._export('csv')).pack(side='left', padx=2)
        if self.HAS_RAW_FOLDER:
            ttk.Button(top, text='Raw folder…', command=self._choose_dir).pack(side='left', padx=2)
        self.note = ttk.Label(self, text='', foreground='#666')
        self.note.pack(fill='x', padx=6)

        body = ttk.Panedwindow(self, orient='horizontal')
        body.pack(fill='both', expand=True, padx=6, pady=4)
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

        right = ttk.Notebook(body)
        ff = ttk.Frame(right)
        self.ftree = ttk.Treeview(ff, columns=('value', 'bytes', 'hex'), show='tree headings', selectmode='browse')
        self.ftree.heading('#0', text='field')
        self.ftree.column('#0', width=150)
        for c, w in (('value', 170), ('bytes', 60), ('hex', 80)):
            self.ftree.heading(c, text=c)
            self.ftree.column(c, width=w, stretch=c == 'value')
        self.ftree.pack(fill='both', expand=True)
        self.ftree.bind('<<TreeviewSelect>>', lambda _e: self._highlight())
        self.ftree.bind('<Double-1>', lambda _e: self._add_column())
        self.meaning = ttk.Label(ff, text='', wraplength=460, justify='left')
        self.meaning.pack(anchor='w', fill='x')
        ttk.Label(ff, text='double-click a field to add it as a column', foreground='#777').pack(anchor='w')
        right.add(ff, text='Fields')
        ef = ttk.Frame(right)
        self.etree = ttk.Treeview(ef, columns=('name', 'value', 'body'), show='tree headings', selectmode='browse')
        self.etree.heading('#0', text='struct +')
        self.etree.column('#0', width=70, stretch=False)
        for c, w in (('name', 150), ('value', 150), ('body', 100)):
            self.etree.heading(c, text=c)
            self.etree.column(c, width=w, stretch=c == 'value')
        self.etree.pack(fill='both', expand=True)
        ttk.Label(ef, text=self.ENGINE_NOTE,
                  foreground='#777', wraplength=420, justify='left').pack(anchor='w')
        if self.HAS_STRUCT:
            right.add(ef, text='Engine struct')
        self.raw = tk.Text(right, font=MONO, wrap='none', height=20, width=54)
        self.raw.tag_configure('sel_field', background='#ffd966')
        self.raw.tag_configure('unread', foreground='#c00')
        right.add(self.raw, text='Bytes')
        lf = ttk.Frame(right)
        self.links = ttk.Treeview(lf, columns=('target',), show='tree headings', selectmode='browse')
        self.links.heading('#0', text='link')
        self.links.heading('target', text='target')
        self.links.column('#0', width=140)
        self.links.pack(fill='both', expand=True)
        self.links.bind('<Double-1>', lambda _e: self._follow())
        ttk.Label(lf, text='double-click to jump; incoming links listed too', foreground='#777').pack(anchor='w')
        right.add(lf, text='Links')
        self.text = tk.Text(right, wrap='word', height=12, width=54)
        right.add(self.text, text='Text')
        if self.HAS_CALC:
            cf = ttk.Frame(right)
            self._build_calc(cf)
            right.add(cf, text='AP calc')
        self.right = right
        body.add(right, weight=2)

    def _build_source(self, top):
        """The controls that choose where the tables come from."""
        from ..gui_core.mobile_source import MobileSourceBox
        self.platform = tk.StringVar(value='Android')
        pcb = ttk.Combobox(top, textvariable=self.platform, values=('Android', 'Mobile'), width=8, state='readonly')
        pcb.pack(side='left')
        pcb.bind('<<ComboboxSelected>>', lambda _e: self.on_data_change())
        self.sp_box = MobileSourceBox(
            top, self.data, lambda: self.platform.get() == 'Mobile' and self.on_data_change())
        self.sp_box.pack(side='left', padx=(2, 8))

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
        self._select_table(self.key, keep_history=True)

    def _choose_dir(self):
        d = filedialog.askdirectory(title='Folder with boot_data.dat / system_message / map packs')
        if d:
            self.raw_dir = d
            self.on_data_change()

    def _select_table(self, key, keep_history=False, then=None):
        key = key if key in self._specs() else next(iter(self._specs()))      # the other platform may lack a table
        self.key = key
        spec = self._specs()[key]
        self.table_var.set(spec.label)
        self.cols_var.set(', '.join(spec.columns))
        if self.ctx is None or (key != 'shops' and not self.ctx.available()):
            self.tree.delete(*self.tree.get_children())    # rows of the previous source
            self.note.config(text=self._missing())
            return
        if key in self.ctx._rows:
            self._fill_rows(rebuild=True)
            if then:
                then()
            return
        self.note.config(text=f'loading {spec.label}… {spec.note}')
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
                self.tree.heading(c, text=c, command=lambda c=c: self._sort_by(c))
                self.tree.column(c, width=48 if c == 'id' else (180 if c == 'name' else 90),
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
            self.tree.insert('', 'end', iid=str(r.id), values=[_cell(r.get(c, '')) for c in cols])
        unread = self.ctx.unread_bytes(self.key)
        body_len = len(next((r.body for r in rows if r.body), b''))
        self.note.config(text=f'{self._specs()[self.key].label}: {len(rows)} / {len(self.ctx.rows(self.key))} rows'
                              + (f'  |  body {body_len} B, bytes without a known use: {unread or "none"}' if body_len else ''))
        if sel and self.tree.exists(sel[0]):
            self.tree.selection_set(sel[0])
            self.tree.see(sel[0])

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
        if r is None:
            return
        bm = self.ctx.byte_map(self.key)
        for k, v in r.fields.items():
            offs = bm.get(k, [])
            hx = ' '.join(f'{r.body[o]:02x}' for o in offs[:8] if o < len(r.body))
            iid = self.ftree.insert('', 'end', text=k, values=(_fmt(v, 200), _ranges(offs), hx))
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
        # links, outgoing then incoming
        for label, tab, i in r.links:
            t = self.ctx.row(tab, i)
            self.links.insert('', 'end', text=f'→ {label}', values=(f'{tab} {i}: {t.name if t else "?"}',),
                              tags=(f'{tab}:{i}',))
        for k2, rows in list(self.ctx._rows.items()):
            for r2 in rows:
                for label, tab, i in r2.links:
                    if tab == self.key and i == r.id:
                        self.links.insert('', 'end', text=f'← {label}', values=(f'{k2} {r2.id}: {r2.name}',),
                                          tags=(f'{k2}:{r2.id}',))
        self.text.insert('end', f'#{r.id}  {r.name}\n{r.jp}\n\n{r.desc}\n')
        if self.HAS_CALC and self.key == 'jobs':
            self.calc_job.set(r.id)

    def _highlight(self):
        self.raw.tag_remove('sel_field', '1.0', 'end')
        sel = self.ftree.selection()
        if not sel:
            return
        name = self.ftree.item(sel[0], 'text')
        self.meaning.config(text=self.ctx.meaning(self.key, name))
        for o in self.ctx.byte_map(self.key).get(name, []):
            line, col = o // 16 + 1, 7 + 3 * (o % 16)
            self.raw.tag_add('sel_field', f'{line}.{col}', f'{line}.{col + 2}')

    def _add_column(self):
        sel = self.ftree.selection()
        if not sel or self.ftree.parent(sel[0]):
            return
        name = self.ftree.item(sel[0], 'text')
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


def _cell(v):
    if isinstance(v, (bytes, bytearray)):
        return bytes(v).hex()
    s = str(v)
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
