"""Building blocks of the Save Editor's pages: forms with a draft, a searchable list, a map picker."""
from __future__ import annotations

from ..formats.save_edit import SaveEditError
from ..gui_core.helpers import pil_to_photo
from ..gui_stub import tk, ttk
from .rules import integer


class Field:
    """One labelled value of a :class:`Form`.

    ``choices`` = ((value, label), ...) makes a list to choose from (typing filters a long one),
    ``bounds`` = (low, high) a number, ``check`` a tick box; otherwise text."""

    def __init__(self, key, label, *, choices=None, bounds=None, check=False, help='', width=28, enabled=True):
        self.key, self.label, self.choices, self.bounds, self.check = key, label, choices, bounds, check
        self.help, self.width, self.enabled = help, width, enabled

    def show(self, value) -> str:
        if self.choices is not None:
            return next((label for known, label in self.choices if known == value), '' if value is None else str(value))
        return '' if value is None else str(value)

    def read(self, text):
        if self.choices is not None:
            for value, label in self.choices:
                if label == text:
                    return value
            raise SaveEditError(f'{self.label}: choose an entry of the list')
        if self.bounds is not None:
            try:
                return integer(str(text).replace(',', '').strip(), *self.bounds)
            except SaveEditError as exc:
                raise SaveEditError(f'{self.label}: {str(exc)[0].lower()}{str(exc)[1:]}') from exc
        return text


class Form(ttk.Frame):
    """Labelled fields in groups with a draft.  ``apply(changes)`` gets {key: new value}; ``inline``: buttons beside them."""

    def __init__(self, parent, apply, on_draft=None, inline=False):
        super().__init__(parent)
        self._apply, self._on_draft = apply, on_draft or (lambda: None)
        self.fields, self.variables, self.widgets, self.saved = {}, {}, {}, None
        self.body = ttk.Frame(self)
        self.body.pack(side='left' if inline else 'top', fill='none' if inline else 'x')
        self.note, self.applying = tk.StringVar(self), False
        bar = ttk.Frame(self)
        bar.pack(side='left' if inline else 'top', fill='none' if inline else 'x', padx=(8 if inline else 0, 0), pady=(8, 0))
        self.apply_button = ttk.Button(bar, text='Apply', command=self.apply, state='disabled')
        self.apply_button.pack(side='left')
        self.revert_button = ttk.Button(bar, text='Revert', command=self.revert, state='disabled')
        self.revert_button.pack(side='left', padx=6)
        ttk.Label(bar, textvariable=self.note, style='Bad.TLabel').pack(side='left', padx=6)

    def group(self, title, fields, columns=1):
        box = ttk.LabelFrame(self.body, text=title, padding=8)
        box.pack(fill='x', pady=(0, 8))
        for index, field in enumerate(fields):
            row, column = index // columns, 2 * (index % columns)
            variable = tk.BooleanVar(self) if field.check else tk.StringVar(self)
            self.fields[field.key], self.variables[field.key] = field, variable
            if field.check:
                widget = ttk.Checkbutton(box, text=field.label, variable=variable)
                widget.grid(row=row, column=column, columnspan=2, sticky='w', padx=(0, 12), pady=2)
            else:
                ttk.Label(box, text=field.label).grid(row=row, column=column, sticky='w', padx=(0, 8), pady=2)
                widget = self._entry(box, field, variable)
                widget.grid(row=row, column=column + 1, sticky='w', padx=(0, 16), pady=2)
                if field.help and columns == 1:
                    ttk.Label(box, text=field.help, style='Muted.TLabel').grid(row=row, column=column + 2, sticky='w')
                widget.bind('<Return>', lambda _event: self.apply())
            self.widgets[field.key] = widget
            if not field.enabled:
                widget.configure(state='disabled')
            variable.trace_add('write', lambda *_: self._changed())
        return box

    @staticmethod
    def _entry(box, field, variable):
        if field.choices is not None:
            labels = tuple(label for _value, label in field.choices)
            widget = ttk.Combobox(box, textvariable=variable, values=labels, width=field.width,
                                  state='readonly' if len(labels) <= 25 else 'normal')
            if len(labels) > 25:
                def narrow(event):
                    if event.keysym not in ('Down', 'Up', 'Return', 'Escape', 'Tab'):
                        words = variable.get().casefold().split()
                        widget.configure(values=[text for text in labels if all(word in text.casefold() for word in words)])
                widget.bind('<KeyRelease>', narrow)
                widget.configure(postcommand=lambda: widget.configure(values=labels) if variable.get() in labels else None)
            return widget
        if field.bounds is not None:
            return ttk.Spinbox(box, textvariable=variable, from_=field.bounds[0], to=field.bounds[1], width=min(field.width, 14))
        return ttk.Entry(box, textvariable=variable, width=field.width)

    # ------------------------------------------------------------- draft ---
    def load(self, values, keep=False):
        """Show ``values``; ``keep`` leaves what was typed but not applied, unless this form is applying it."""
        drafts = {key: self.variables[key].get() for key in self.fields if self.variables[key].get() != self.saved[key]} \
            if keep and self.saved and not self.applying else {}
        self.saved = None
        for key, field in self.fields.items():
            self.variables[key].set(bool(values[key]) if field.check else field.show(values[key]))
        self.saved = {key: self.variables[key].get() for key in self.fields}
        for key, value in drafts.items():
            self.variables[key].set(value)
        self.note.set('')
        self._changed()

    def dirty(self) -> bool:
        return self.saved is not None and any(self.variables[key].get() != self.saved[key] for key in self.fields)

    def _changed(self):
        if self.saved is None:
            return
        state = 'normal' if self.dirty() else 'disabled'
        self.apply_button.configure(state=state)
        self.revert_button.configure(state=state)
        self._on_draft()

    def changes(self) -> dict:
        return {key: (self.variables[key].get() if field.check else field.read(self.variables[key].get()))
                for key, field in self.fields.items() if self.variables[key].get() != self.saved[key]}

    def revert(self):
        for key, value in self.saved.items():
            self.variables[key].set(value)
        self.note.set('')

    def apply(self) -> bool:
        """False when a value was refused; the draft stays."""
        if not self.dirty():
            return True
        self.applying = True
        try:
            self._apply(self.changes())
        except SaveEditError as exc:
            self.note.set(str(exc))
            return False
        finally:
            self.applying = False
        return True


def modal(parent, title, build):
    """A small window over ``parent``; ``build(top, finish)`` fills it, ``finish(value)`` answers."""
    top = tk.Toplevel(parent)
    top.title(title)
    top.transient(parent.winfo_toplevel())
    answer = []

    def finish(value):
        answer.append(value)
        top.destroy()
    focus = build(top, finish)
    top.bind('<Escape>', lambda _event: top.destroy())
    top.grab_set()
    if focus is not None:
        focus.focus_set()
    parent.wait_window(top)
    return answer[0] if answer else None


def ask_text(parent, title, prompt, initial=''):
    """One line of text, or None."""
    def build(top, finish):
        text = tk.StringVar(top, value=initial)
        ttk.Label(top, text=prompt).pack(anchor='w', padx=8, pady=(8, 2))
        entry = ttk.Entry(top, textvariable=text, width=80)
        entry.pack(fill='x', padx=8)
        entry.select_range(0, 'end')
        buttons = ttk.Frame(top)
        buttons.pack(fill='x', padx=8, pady=8)
        ttk.Button(buttons, text='Cancel', command=top.destroy).pack(side='right')
        ttk.Button(buttons, text='OK', command=lambda: finish(text.get())).pack(side='right', padx=6)
        top.bind('<Return>', lambda _event: finish(text.get()))
        return entry
    return modal(parent, title, build)


def pick(parent, title, rows, current=None, prompt=''):
    """Choose one of ``rows`` = [(value, label, detail)] from a list with a search field, or None."""
    def build(top, finish):
        top.geometry('640x520')
        outer = ttk.Frame(top, padding=8)
        outer.pack(fill='both', expand=True)
        if prompt:
            ttk.Label(outer, text=prompt, wraplength=600).pack(anchor='w', pady=(0, 6))
        query = tk.StringVar(top)
        entry = ttk.Entry(outer, textvariable=query)
        entry.pack(fill='x')
        buttons = ttk.Frame(outer)
        buttons.pack(side='bottom', fill='x', pady=(8, 0))
        frame = ttk.Frame(outer)
        frame.pack(fill='both', expand=True, pady=(6, 0))
        tree = ttk.Treeview(frame, columns=('detail',), show='tree headings', selectmode='browse')
        tree.heading('#0', text='Name', anchor='w')
        tree.heading('detail', text='Details', anchor='w')
        tree.column('#0', width=230)
        tree.column('detail', width=360)
        bar = ttk.Scrollbar(frame, orient='vertical', command=tree.yview)
        tree.configure(yscrollcommand=bar.set)
        bar.pack(side='right', fill='y')
        tree.pack(side='left', fill='both', expand=True)
        shown = {}

        def fill(*_):
            words = query.get().casefold().split()
            tree.delete(*tree.get_children())
            shown.clear()
            for value, label, detail in rows:
                if all(word in f'{label} {detail}'.casefold() for word in words):
                    shown[tree.insert('', 'end', text=label, values=(detail,))] = value
            first = next((item for item, value in shown.items() if value == current), next(iter(shown), None))
            if first is not None:
                tree.selection_set(first)
                tree.focus(first)
                tree.see(first)

        def accept(_event=None):
            if selection := tree.selection():
                finish(shown[selection[0]])
        query.trace_add('write', fill)
        ttk.Button(buttons, text='Cancel', command=top.destroy).pack(side='right')
        ttk.Button(buttons, text='Choose', command=accept).pack(side='right', padx=6)
        tree.bind('<Double-1>', accept)
        top.bind('<Return>', accept)
        entry.bind('<Down>', lambda _event: tree.focus_set())
        fill()
        return entry
    return modal(parent, title, build)


class MapPicker(ttk.Frame):
    """A map (:class:`~ffd.saves_view.catalog.MapView`) at its own size with one tile marked; ``point`` is (x, y) or None."""

    def __init__(self, parent, view, start=None, on_point=None):
        super().__init__(parent)
        self.view, self.tile, self.on_point = view, view.tile, on_point or (lambda: None)
        tile = view.tile
        self.point = start
        self.canvas = tk.Canvas(self, width=640, height=440, highlightthickness=0, background='#202020',
                                scrollregion=(0, 0, view.width, view.height))
        across = ttk.Scrollbar(self, orient='horizontal', command=self.canvas.xview)
        down = ttk.Scrollbar(self, orient='vertical', command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=lambda *a: (across.set(*a), self._later()),
                              yscrollcommand=lambda *a: (down.set(*a), self._later()))
        self.canvas.grid(row=0, column=0, sticky='nsew')
        down.grid(row=0, column=1, sticky='ns')
        across.grid(row=1, column=0, sticky='ew')
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        self.photo = self.job = None
        self.canvas.bind('<Configure>', lambda _event: self._later())
        self.canvas.bind('<Button-1>', self._click)
        self.canvas.bind('<Button-2>', lambda event: self.canvas.scan_mark(event.x, event.y))
        self.canvas.bind('<B2-Motion>', lambda event: self.canvas.scan_dragto(event.x, event.y, gain=1))
        if start is not None:
            for size, at, move in ((view.width, start[0], self.canvas.xview_moveto), (view.height, start[1], self.canvas.yview_moveto)):
                move(max(0, at * tile - 300) / size)

    def _later(self):
        if self.job is None:
            self.job = self.after_idle(self._draw)

    def _draw(self):
        """Only the visible part is drawn: a world map is 8,192 pixels wide."""
        self.job = None
        left, top = int(self.canvas.canvasx(0)), int(self.canvas.canvasy(0))
        left, top = max(0, left), max(0, top)
        right = min(self.view.width, left + self.canvas.winfo_width() + 1)
        bottom = min(self.view.height, top + self.canvas.winfo_height() + 1)
        self.canvas.delete('all')
        if right > left and bottom > top:
            self.photo = pil_to_photo(self.view.crop(left, top, right, bottom))
            self.canvas.create_image(left, top, anchor='nw', image=self.photo)
        if self.point is not None:
            x, y = (value * self.tile for value in self.point)
            for inset, colour in ((0, '#000000'), (1, '#ffe060'), (2, '#ffe060')):
                self.canvas.create_rectangle(x + inset, y + inset, x + self.tile - 1 - inset, y + self.tile - 1 - inset,
                                             outline=colour)

    def _click(self, event):
        x, y = int(self.canvas.canvasx(event.x)) // self.tile, int(self.canvas.canvasy(event.y)) // self.tile
        if 0 <= x < self.view.width // self.tile and 0 <= y < self.view.height // self.tile:
            self.point = x, y
            self._later()
            self.on_point()

    def destroy(self):
        if self.job is not None:
            self.after_cancel(self.job)
            self.job = None
        super().destroy()


def pick_tile(parent, title, view, start=None):
    """Click a tile of a map: (x, y) or None."""
    def build(top, finish):
        top.geometry('760x600')
        outer = ttk.Frame(top, padding=8)
        outer.pack(fill='both', expand=True)
        note = tk.StringVar(top, value='Click a tile. Drag with the middle button to move the map.')
        buttons = ttk.Frame(outer)
        buttons.pack(side='bottom', fill='x', pady=(8, 0))
        picker = MapPicker(outer, view, start, lambda: note.set(f'Tile {picker.point[0]}, {picker.point[1]}'))
        picker.pack(fill='both', expand=True)
        accept = lambda _event=None: finish(picker.point) if picker.point is not None else None
        ttk.Label(buttons, textvariable=note).pack(side='left')
        ttk.Button(buttons, text='Cancel', command=top.destroy).pack(side='right')
        ttk.Button(buttons, text='Choose', command=accept).pack(side='right', padx=6)
        picker.canvas.bind('<Double-1>', accept, add='+')
        top.bind('<Return>', accept)
        return picker.canvas
    return modal(parent, title, build)


class Table(ttk.Frame):
    """A Treeview with columns, a scrollbar and one key per row."""

    def __init__(self, parent, columns, on_select=None, on_open=None, height=12):
        """``columns`` = ((heading, width), ...); the first one is the tree column."""
        super().__init__(parent)
        names = [f'c{i}' for i in range(1, len(columns))]
        self.tree = ttk.Treeview(self, columns=names, show='tree headings', selectmode='browse', height=height)
        for name, (heading, width) in zip(['#0', *names], columns):
            self.tree.heading(name, text=heading, anchor='w')
            self.tree.column(name, width=width, minwidth=40, stretch=name == '#0' or (heading, width) == columns[-1])
        bar = ttk.Scrollbar(self, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        bar.pack(side='right', fill='y')
        self.tree.pack(side='left', fill='both', expand=True)
        self.rows = {}
        if on_select is not None:
            self.tree.bind('<<TreeviewSelect>>', lambda _event: on_select())
        if on_open is not None:
            self.tree.bind('<Double-1>', lambda event: on_open() if self.tree.identify_row(event.y) in self.rows else None)
            self.tree.bind('<Return>', lambda _event: on_open())
            self.tree.bind('<space>', lambda _event: on_open())

    def fill(self, rows):
        """``rows`` = [(key, group title or '', (text, value, ...))]; selection and scroll stay."""
        kept, top = self.selected(), self.tree.yview()[0]
        self.tree.delete(*self.tree.get_children())
        self.rows, groups = {}, {}
        for key, group, (text, *values) in rows:
            if group and group not in groups:
                groups[group] = self.tree.insert('', 'end', text=group, open=True)
            self.rows[self.tree.insert(groups.get(group, ''), 'end', text=text, values=values)] = key
        self.select(kept)
        self.tree.yview_moveto(top)

    def selected(self):
        selection = self.tree.selection()
        return self.rows.get(selection[0]) if selection else None

    def select(self, key) -> bool:
        item = next((item for item, row in self.rows.items() if row == key), None)
        if key is None or item is None:
            return False
        self.tree.selection_set(item)
        self.tree.focus(item)
        self.tree.see(item)
        return True
