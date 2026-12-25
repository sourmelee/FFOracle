"""Save Editor: opens an original ``save.bin`` or an FFSeraph ``.ffsave`` and edits a copy in memory.

Left the parts of the save, right the page of the chosen part (:mod:`ffd.saves_view.pages`).  Pages change
the save only through :meth:`SaveEditorTab.run`; nothing reaches the disk before *Save* or *Save as*.

A save of a game made with FFArchitect needs that game's ``.ffgame`` over the original's files, for its names, records and
maps. The editor takes the one in Sources, the one beside the save in FFSeraph's library, or asks for it; it never shows
such a save with the original's names. A save of Final Fantasy Dimensions keeps the original's files whatever is loaded."""
from __future__ import annotations

import json
import os
from functools import cached_property
from queue import Empty, SimpleQueue
from threading import Thread

from ..containers.ffgame import GameAssets, GameFile, beside
from ..formats import android_save as AS
from ..formats import ffseraph_save as FS
from ..formats import save_edit as E
from ..gui_core.base import TabBase
from ..gui_stub import filedialog, messagebox, tk, ttk
from ..services.assets import AssetSource, default_raw_dir
from . import pages as P
from .book import SaveBook
from .catalog import SaveCatalog
from .widgets import pick

UNDO_STEPS = 200
KIND_TEXT = {
    'session': 'A suspended battle or event. It can be looked at, not changed: the game replays it from its start.',
    'recovery': 'A recovery save, made while the party changed maps. Moving the party makes it an ordinary save.',
    'quick': 'A Quick Save: it keeps where people stand on the map. Changes to place, story, party or items '
             'send them to their usual places.'}


class SaveEditorTab(TabBase):
    LABEL = 'Save Editor'

    def __init__(self, parent, data):
        super().__init__(parent, data)
        self.file = self.path = self.slot = self.book = self.page = self.node = None
        self.dirty, self._baseline = False, None
        self._undo, self._redo = [], []
        self.character_tab = 0
        self._checking_data, self._data_check_job = False, None
        self._filling = False
        self.games = {}                         # id -> GameFile chosen here
        self.game = None                        # the one over the original's files for the open save
        self.game_problem = ''
        self._build()
        self._show_page()
        self._sync()

    def _save_game(self):
        """What the open save says about its game; None for Final Fantasy Dimensions."""
        return FS.decode(self.file.data).get('game') if self._native() else None

    @cached_property
    def save_catalog(self):
        """The names, records and maps of the game that the open save belongs to."""
        self.game, self.game_problem = None, ''
        wanted, loaded = self._save_game(), getattr(self.data, 'game', None)
        if wanted is not None and loaded is not None and loaded.id == wanted['id']:
            self.game = loaded
            return SaveCatalog(AssetSource(self.data))
        original = AssetSource(self.data if loaded is None else self.data.retail, default_raw_dir())
        if wanted is None:
            return SaveCatalog(original)
        title = f'“{wanted["title"]}”'
        try:
            game = self.games.get(wanted['id'])
            if game is None and (path := beside(self.path)) and (found := GameFile(path)).id == wanted['id']:
                game = found
            if original.get('boot_data.dat') is None:
                self.game_problem = (f'This is a save of {title}, a game made with FFArchitect. Load the Android game data in Project, '
                                     'Sources, then its game file (.ffgame).')
            elif game is None:
                self.game_problem = (f'This is a save of {title}, a game made with FFArchitect. Open its game file (.ffgame) to see its '
                                     'names and maps and to change everything.')
            else:
                catalog = SaveCatalog(GameAssets(original, game))
                self.game = game
                return catalog
        except (OSError, ValueError) as exc:
            self.game_problem = str(exc)
        return SaveCatalog(AssetSource())       # never the original's names for another game

    def open_game(self, path=None):
        """The game file of the open save."""
        path = path or filedialog.askopenfilename(title='Open the game file', parent=self,
                                                  filetypes=[('Games made with FFArchitect', '*.ffgame'), ('All files', '*.*')])
        if not path or not self.leave():
            return
        try:
            game, wanted = GameFile(path), self._save_game()
            if wanted is None or game.id != wanted['id']:
                raise ValueError(f'This save belongs to “{wanted["title"]}”, not to “{game.title}”.' if wanted else
                                 'This save belongs to Final Fantasy Dimensions.')
        except (OSError, ValueError) as exc:
            messagebox.showerror('Open failed', str(exc), parent=self)
            return
        self.games[game.id] = game
        self.__dict__.pop('save_catalog', None)
        self._open_slot(self.slot)
        self.tell(self.game_problem or f'{game} is over the original game data for this save.', problem=bool(self.game_problem))

    def on_data_change(self):
        self.__dict__.pop('save_catalog', None)
        if self.file is not None:
            self._open_slot(self.slot)

    # ------------------------------------------------------------------ UI ---
    def _build(self):
        bar = ttk.Frame(self)
        bar.pack(fill='x', padx=6, pady=(6, 4))
        self.buttons = {}
        for key, text, command in (('open', 'Open...', self.open_file), ('save', 'Save', self.save_in_place),
                                   ('save_as', 'Save as...', self.save_as), (None, None, None),
                                   ('undo', 'Undo', self.undo), ('redo', 'Redo', self.redo), ('revert', 'Revert all', self.revert)):
            if key is None:
                ttk.Separator(bar, orient='vertical').pack(side='left', fill='y', padx=6)
                continue
            self.buttons[key] = ttk.Button(bar, text=text, command=command)
            self.buttons[key].pack(side='left', padx=(0, 4))
        self.more = tk.Menu(self, tearoff=False)
        for key, text, command in (('copy', 'Copy slot to...', self.copy_slot), ('clear', 'Mark slot empty', self.clear_slot),
                                   (None, None, None), ('export', 'Export JSON...', self.export_json),
                                   ('import', 'Import JSON...', self.import_json), (None, None, None),
                                   ('check', 'Check game data folder...', self.check_game_data)):
            self.more.add_separator() if key is None else self.more.add_command(label=text, command=command)
        self.more_items = {'copy': 0, 'clear': 1, 'export': 3, 'import': 4, 'check': 6}
        self.buttons['more'] = ttk.Menubutton(bar, text='More', menu=self.more)
        self.buttons['more'].pack(side='left')
        self.path_var = tk.StringVar(self)
        ttk.Label(self, textvariable=self.path_var, style='Muted.TLabel').pack(fill='x', padx=8)

        self.slot_bar = ttk.Frame(self)
        ttk.Label(self.slot_bar, text='Slot').pack(side='left')
        self.slot_var = tk.StringVar(self)
        self.slot_box = ttk.Combobox(self.slot_bar, textvariable=self.slot_var, state='readonly', width=90)
        self.slot_box.pack(side='left', padx=6)
        self.slot_box.bind('<<ComboboxSelected>>', lambda _event: self.choose_slot(self.slot_box.current()))

        self.banner = ttk.Frame(self)
        self.banner_var = tk.StringVar(self)
        self.banner_label = ttk.Label(self.banner, textvariable=self.banner_var, justify='left')
        self.banner_label.pack(side='left', fill='x', expand=True)
        self.banner.bind('<Configure>', lambda event: self.banner_label.configure(wraplength=max(200, event.width - 230)))
        self.ordinary = ttk.Button(self.banner, text='Make it an ordinary save', command=self.make_ordinary)
        self.game_button = ttk.Button(self.banner, text='Open game file...', command=self.open_game)

        self.panes = ttk.Panedwindow(self, orient='horizontal')
        self.panes.pack(fill='both', expand=True, padx=6, pady=(4, 4))
        left = ttk.Frame(self.panes)
        self.nav = ttk.Treeview(left, show='tree', selectmode='browse')
        self.nav.column('#0', width=210)
        scroll = ttk.Scrollbar(left, orient='vertical', command=self.nav.yview)
        self.nav.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        self.nav.pack(side='left', fill='both', expand=True)
        self.nav.bind('<<TreeviewSelect>>', lambda _event: self._nav_selected())
        self.panes.add(left, weight=0)
        self.holder = ttk.Frame(self.panes)
        self.panes.add(self.holder, weight=1)
        self.status = tk.StringVar(self, value='Open a save.bin (the original game) or an .ffsave (FFSeraph).')
        self.status_label = ttk.Label(self, textvariable=self.status, anchor='w')
        self.status_label.pack(side='bottom', fill='x', padx=8, pady=(0, 4), before=self.panes)
        for keys, command in (('<Control-z>', self.undo), ('<Control-y>', self.redo)):
            self.bind_class(self._shortcuts, keys, lambda _event, run=command: run())

    @property
    def _shortcuts(self) -> str:
        return f'SaveEditor{self}'

    def _tag(self, widget):
        """Undo and redo keys work in every part of the editor but text that is being typed."""
        for child in widget.winfo_children():
            if self._shortcuts not in child.bindtags() and child.winfo_class() not in ('Text', 'TEntry', 'TCombobox', 'TSpinbox'):
                child.bindtags((*child.bindtags(), self._shortcuts))
            self._tag(child)

    def tell(self, text, problem=False):
        self.status.set(text)
        self.status_label.configure(style='Bad.TLabel' if problem else 'TLabel')

    # --------------------------------------------------------------- state ---
    def _native(self) -> bool:
        return isinstance(self.file, FS.NativeSaveFile)

    def _sync(self):
        """Buttons, path line and banner."""
        opened, readable = self.file is not None, self.book is not None
        self.dirty = opened and bytes(self.file.data) != self._baseline
        draft = self.page is not None and self.page.dirty()
        state = lambda on: 'normal' if on else 'disabled'
        for key, on in (('save', self.dirty or draft), ('save_as', opened), ('undo', self._undo), ('redo', self._redo),
                        ('revert', self.dirty), ('more', opened)):
            self.buttons[key].configure(state=state(on))
        self.path_var.set((('* ' if self.dirty else '') + self.path) + (f'   ({self.game})' if self.game else '') if opened else 'No file open')
        for key, on in (('copy', readable and not self._native()), ('clear', readable and not self._native()),
                        ('export', readable), ('import', readable and not self.book.locked),
                        ('check', readable and self._native() and not self._checking_data)):
            self.more.entryconfigure(self.more_items[key], state=state(on))
        lines = []
        if readable and self.book.kind in KIND_TEXT:
            lines.append(KIND_TEXT[self.book.kind])
        if readable and self.game_problem:
            lines.append(self.game_problem)
        elif readable and self.game is not None and self.game.saves != self._save_game()['saves']:
            lines.append(f'The game file has another save number ({self.game.saves}) than this save ({self._save_game()["saves"]}): its maker '
                         'said that such saves cannot go on, so the game will not load it.')
        elif readable and self.book.rules is None:
            lines.append('Without the Android game data there are no names, and most values of a character stay as they '
                         'are. Load it in Project, Sources.')
        self.banner_var.set('\n'.join(lines))
        if lines:
            self.banner.pack(fill='x', padx=8, pady=(4, 0), before=self.panes)
        else:
            self.banner.pack_forget()
        if readable and self.book.kind in KIND_TEXT:
            self.ordinary.pack(side='right')
        else:
            self.ordinary.pack_forget()
        if readable and self.game_problem:
            self.game_button.pack(side='right', padx=(0, 4))
        else:
            self.game_button.pack_forget()

    def draft_changed(self):
        if self.page is not None:
            self.buttons['save'].configure(state='normal' if self.dirty or self.page.dirty() else 'disabled')

    def leave(self) -> bool:
        """Settle what was typed but not applied; False to stay."""
        if self.page is None or not self.page.dirty():
            return True
        answer = messagebox.askyesnocancel('Changes not applied', 'Apply what you changed on this page?', parent=self)
        if answer is None:
            return False
        if answer:
            return self.page.apply()
        self.page.revert()
        return True

    # --------------------------------------------------------------- edits ---
    def _restore(self, content):
        self.file.data = type(self.file.data)(content)
        if self.book is not None:
            self.book.reload()

    def run(self, label, *steps) -> bool:
        """Run ``step(book)`` one after another as one change.  A refusal undoes all of them and is raised."""
        before, notes = bytes(self.file.data), []
        try:
            for step in steps:
                notes += step(self.book) or []
        except BaseException:
            self._restore(before)
            raise
        if bytes(self.file.data) != before:
            self._undo.append((label, before, self.slot))
            del self._undo[:-UNDO_STEPS]
            self._redo.clear()
            self._refresh('. '.join([label, *dict.fromkeys(notes)]) + '.')
        else:
            self._refresh(f'{label}: nothing to change.')
        return True

    def _refresh(self, text):
        self._fill_slots()
        self._fill_nav()
        if self.page is not None:
            self.page.refresh()
            self._tag(self.page)
        self._sync()
        self.tell(text)

    def _step(self, source, target, word):
        if not source or not self.leave() or not source:        # applying a draft clears the redo list
            return
        label, content, slot = source.pop()
        target.append((label, bytes(self.file.data), slot))
        self.file.data = type(self.file.data)(content)
        self._open_slot(slot)
        self.tell(f'{word}: {label}.')

    def undo(self):
        self._step(self._undo, self._redo, 'Undone')

    def redo(self):
        self._step(self._redo, self._undo, 'Redone')

    def make_ordinary(self):
        if self.leave():
            self.run('Made an ordinary save', lambda book: book.make_ordinary())
            self._open_slot(self.slot)

    # ----------------------------------------------------------- navigation ---
    def _nodes(self):
        """[(key, parent key or '', text)] of the navigation tree."""
        book = self.book
        rows = [('party', '', 'Party'), ('characters', '', 'Characters')]
        names = {i: book.member_name(i) for i in book.member_ids()}
        rows += [(f'member:{i}', 'characters', name + (f'  [{i}]' if list(names.values()).count(name) > 1 else ''))
                 for i, name in names.items()]
        rows += [('items', '', 'Items')]
        rows += [(f'bag:{bag}', 'items', f'Bag {bag + 1}' + (' (in use)' if bag == book.bag_in_use else '')) for bag in range(3)]
        rows += [('place', '', 'Place'), ('switches', '', 'Switches'), ('variables', '', 'Variables'), ('settings', '', 'Settings'),
                 ('advanced', '', 'Advanced'), ('fields', 'advanced', 'All fields'), ('json', 'advanced', 'JSON')]
        return rows

    def _fill_nav(self):
        """Update the texts, or build the tree when its parts changed."""
        rows = self._nodes() if self.book is not None else []
        self._filling = True
        if [key for key, _parent, _text in rows] == getattr(self, '_nav_keys', None):
            for key, _parent, text in rows:
                self.nav.item(key, text=text)
        else:
            self.nav.delete(*self.nav.get_children())
            for key, parent, text in rows:
                self.nav.insert(parent, 'end', iid=key, text=text, open=key != 'advanced')
            self._nav_keys = [key for key, _parent, _text in rows]
        self._filling = False

    def _nav_selected(self):
        selection = self.nav.selection()
        if self._filling or not selection:
            return
        key = selection[0]
        if key in ('characters', 'items', 'advanced'):          # a heading opens its first page
            children = self.nav.get_children(key)
            key = f'bag:{self.book.bag_in_use}' if key == 'items' else children[0] if children else self.node
        if key != self.node:
            if not self.leave():
                key = self.node
            else:
                self.node = key
                self._show_page()
        if key != selection[0]:
            self._select(key)

    def _select(self, key):
        """Mark a node without another page change."""
        self.nav.see(key)
        self.nav.selection_set(key)
        self.nav.focus(key)

    def go(self, key) -> bool:
        """Open the page of a node, e.g. ``member:0``; False when the reader stays."""
        if key == self.node:
            return True
        if not self.leave():
            return False
        self.node = key
        self._show_page()
        self._select(key)
        return True

    def _show_page(self):
        if self.page is not None:
            self.page.destroy()
            self.page = None
        for child in self.holder.winfo_children():
            child.destroy()
        if self.book is None:
            text = ('Open a save to see what is in it. The file itself changes only when you save, and the previous '
                    'version is kept as a backup.') if self.file is None else f'This slot has no game: {self.file.state(self.slot)}.'
            P.note(self.holder, text).pack_configure(padx=16, pady=16)
            return
        kind, _, number = self.node.partition(':')
        page, *args = {'party': (P.PartyPage,), 'member': (P.CharacterPage, number), 'bag': (P.BagPage, number),
                       'place': (P.PlacePage,), 'switches': (P.StoryPage, 'flags'), 'variables': (P.StoryPage, 'vars'),
                       'settings': (P.SettingsPage,), 'fields': (P.FieldsPage,), 'json': (P.JsonPage,)}[kind]
        self.page = page(self.holder, self, *(int(arg) if arg.isdigit() else arg for arg in args))
        self.page.pack(fill='both', expand=True)
        self._tag(self.page)

    # --------------------------------------------------------------- slots ---
    def _slot_text(self, slot):
        return f'{slot}{" (suspend)" if slot == AS.SUSPEND_SLOT else ""}:  {self.file.summary(slot)}'

    def _fill_slots(self):
        if self._native():
            self.slot_bar.pack_forget()
            return
        texts = [self._slot_text(slot) for slot in range(E.FILE_SLOTS)]
        self.slot_box.configure(values=texts)
        self.slot_var.set(texts[self.slot])
        if not self.slot_bar.winfo_manager():
            self.slot_bar.pack(fill='x', padx=8, pady=(4, 0), before=self.panes)

    def _open_slot(self, slot):
        """Show a slot; the page stays when the slot has it."""
        self.slot = slot
        readable = self.file.state(slot) in ('ok', 'bad checksum')
        self.book = SaveBook(self.file, slot, self.save_catalog) if readable else None
        self._fill_slots()
        self._fill_nav()
        if self.book is not None and self.node not in self._nav_keys:
            self.node = 'party'
        self._show_page()
        if self.book is not None:
            self._select(self.node)
        self._sync()

    def choose_slot(self, slot):
        if slot == self.slot:
            return
        if self.leave():
            self._open_slot(slot)
            self.tell(self.file.summary(slot))
        else:
            self.slot_var.set(self._slot_text(self.slot))

    def copy_slot(self):
        if not self.leave():
            return
        slot = pick(self, 'Copy slot', [(s, f'Slot {s}', self.file.summary(s)) for s in range(E.FILE_SLOTS)
                                        if s not in (self.slot, AS.SUSPEND_SLOT)],
                    prompt=f'Copy slot {self.slot} over which slot?')
        if slot is None:
            return
        try:
            self.run(f'Slot {self.slot} copied to slot {slot}', lambda book: book.file.copy_slot(book.slot, slot))
        except E.SaveEditError as exc:
            self.tell(str(exc), problem=True)

    def clear_slot(self):
        if self.leave():
            slot, before = self.slot, bytes(self.file.data)
            self.file.clear_slot(slot)
            self._undo.append((f'Slot {slot} marked empty', before, slot))
            self._redo.clear()
            self._open_slot(slot)
            self.tell(f'Slot {slot} marked empty.')

    # ---------------------------------------------------------------- file ---
    def open_file(self, path=None):
        path = path or filedialog.askopenfilename(
            title='Open a save', parent=self, filetypes=[('Supported saves', ('*.ffsave', '*.bin')), ('FFSeraph save', '*.ffsave'),
                                                         ('Original save.bin', '*.bin'), ('All files', '*.*')])
        if not path or not self.leave():
            return
        if self.dirty and not messagebox.askyesno('Unsaved changes', 'Open another file and discard the unsaved changes?', parent=self):
            return
        try:
            with open(path, 'rb') as stream:
                raw = stream.read()
            if raw.startswith(b'FFSERAPH_CHECKPOINT'):
                raise E.SaveEditError('This is an FFSeraph replay state. Open an .ffsave from the game instead.')
            native = raw.startswith(FS.MAGIC) or str(path).lower().endswith('.ffsave')
            opened = (FS.NativeSaveFile if native else E.SaveFile)(raw)
        except (OSError, E.SaveEditError) as exc:
            messagebox.showerror('Open failed', str(exc), parent=self)
            return
        game = self._save_game()
        self.file, self.path, self._baseline = opened, os.path.abspath(path), raw
        self._undo, self._redo = [], []
        if game or self._save_game():
            self.__dict__.pop('save_catalog', None)
        slots = range(FS.NativeSaveFile.SLOTS if native else E.FILE_SLOTS)
        last = opened.header()['last_slot']
        first = last if last in slots and opened.state(last) == 'ok' else next(
            (slot for slot in slots if opened.state(slot) in ('ok', 'bad checksum')), 0)
        self._open_slot(first)
        self.tell(opened.summary(first))

    def _write(self, path, *, in_place=False):
        backup = E.write_edited_file(path, self.file.data, original=self._baseline if in_place else None)
        self.path, self._baseline = os.path.abspath(path), bytes(self.file.data)
        self._sync()
        self.tell(f'Saved. The previous version is {backup}.' if backup else
                  'The file is already up to date.' if in_place else f'Saved to {path}.')

    def save_as(self):
        if self.file is None or not self.leave():
            return
        extension = '.ffsave' if self._native() else '.bin'
        path = filedialog.asksaveasfilename(title='Save as', defaultextension=extension, parent=self,
                                            initialfile=os.path.basename(self.path or 'save' + extension))
        if path:
            try:
                if E.same_file(path, self.path):
                    return self.save_in_place()
                self._write(path)
            except (OSError, E.SaveEditError) as exc:
                messagebox.showerror('Save failed', str(exc), parent=self)

    def save_in_place(self):
        """Write over the opened file; its previous version gets a new backup beside it."""
        if self.file is None or not self.leave():
            return
        if self.dirty and not messagebox.askyesno('Save', f'Overwrite {self.path}?\nThe previous version is kept as a backup.', parent=self):
            return
        try:
            self._write(self.path, in_place=True)
        except (OSError, E.SaveEditError) as exc:
            messagebox.showerror('Save failed', str(exc), parent=self)

    def revert(self):
        """Back to the file on disk; Undo brings the changes back."""
        if self.dirty and messagebox.askyesno('Revert all', 'Discard all changes since the file was opened or saved?', parent=self):
            if self.page is not None:
                self.page.revert()
            self._undo.append(('Revert all', bytes(self.file.data), self.slot))
            self._redo.clear()
            self.file.data = type(self.file.data)(self._baseline)
            self._open_slot(self.slot)
            self.tell('All changes were reverted.')

    def export_json(self):
        if self.book is None or not self.leave():
            return
        path = filedialog.asksaveasfilename(defaultextension='.json', initialfile=f'slot{self.slot}.json', parent=self)
        if path:
            try:
                if E.same_file(path, self.path):
                    raise E.SaveEditError('Choose a different path for the JSON export.')
                E.write_edited_file(path, json.dumps(self.book.data, ensure_ascii=True, indent=1).encode('utf-8'))
                self.tell(f'Exported JSON to {path}.')
            except (OSError, E.SaveEditError) as exc:
                messagebox.showerror('Export failed', str(exc), parent=self)

    def import_json(self):
        if self.book is None or self.book.locked or not self.leave():
            return
        path = filedialog.askopenfilename(filetypes=[('JSON', '*.json')], parent=self)
        if not path:
            return
        try:
            with open(path, encoding='utf-8') as stream:
                data = json.load(stream)
            self.run('JSON imported', lambda book: book.replace(data))
        except (OSError, ValueError, E.SaveEditError) as exc:
            messagebox.showerror('Import failed', str(exc), parent=self)

    # ----------------------------------------------------------- game data ---
    def check_game_data(self):
        """Compare the game data fingerprint of an FFSeraph save with an extracted folder."""
        if not self._native() or self._checking_data:
            return
        folder = filedialog.askdirectory(title='Select the extracted FFSeraph game data folder', parent=self)
        if not folder:
            return
        opened, expected, result = self.file, self.book.data['meta']['game_data'], SimpleQueue()

        def scan():
            try:
                result.put(FS.replay_data_fingerprint(folder))
            except (OSError, E.SaveEditError) as exc:
                result.put(exc)

        def poll():
            self._data_check_job = None
            try:
                actual = result.get_nowait()
            except Empty:
                self._data_check_job = self.after(100, poll)
                return
            self._checking_data = False
            self._sync()
            if self.file is not opened:
                return
            if isinstance(actual, Exception):
                self.tell('Could not check game data.', problem=True)
                messagebox.showerror('Game data check failed', str(actual), parent=self)
                return
            matched = actual == expected
            self.tell('Game data matches this save.' if matched else 'Game data differs from this save.', problem=not matched)
            details = f'The save expects {expected:016x}\nThe folder has {actual:016x}\n\n{folder}'
            if not matched:
                details += '\n\nTry the extracted folder used when this save was created.'
            messagebox.showinfo(self.status.get(), details, parent=self)

        self._checking_data = True
        self._sync()
        self.tell('Checking game data...')
        Thread(target=scan, daemon=True).start()
        self._data_check_job = self.after(100, poll)

    def may_close(self) -> bool:
        return self.leave() and (not self.dirty or messagebox.askyesno(
            'Unsaved changes', f'Close without saving the changes to {os.path.basename(self.path)}?', parent=self))

    def destroy(self):
        if self._data_check_job is not None:
            self.after_cancel(self._data_check_job)
            self._data_check_job = None
        super().destroy()
