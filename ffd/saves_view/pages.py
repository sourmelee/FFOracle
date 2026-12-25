"""The Save Editor's pages.  Each one shows a :class:`~ffd.saves_view.book.SaveBook` and changes it
through ``editor.run(label, *steps)``: checked together, undone together, and reported in one line.

A page with a form keeps a draft: ``leave()`` is False while it holds a refused value."""
from __future__ import annotations

import copy
import json
from datetime import datetime

from ..battle.actor import STATUS_BITS
from ..formats.save_edit import SaveEditError
from ..gui_core.helpers import pil_to_photo
from ..gui_core.scroll_frame import ScrollFrame
from ..gui_stub import ScrolledText, tk, ttk
from ..text.system_message import LANGUAGES
from ..theme import bold_font
from .book import BAG_SIZE, GIL_MAX
from .model import BOOST_RATES, NO_BOOSTS, get_value, put_value
from .widgets import Field, Form, Table, ask_text, pick, pick_tile

DIRECTIONS = ('Up', 'Down', 'Left', 'Right', 'Up-left', 'Down-left', 'Up-right', 'Down-right')
PARTS = ('Right hand', 'Left hand', 'Head', 'Body', 'Accessory')
STATS = ('Strength', 'Speed', 'Vitality', 'Intellect', 'Mind')
ROWS = ((0, 'Front'), (1, 'Back'))
SWITCH = ((0, 'Off'), (1, 'On'))
LASTING = (0, 1, 2, 3, 4, 5, 6, 7, 13)              # status bits that stay after a battle
SPELL_KINDS = {1: 'White magic', 2: 'Black magic', 3: 'Summons', 4: 'Ninjutsu', 5: 'Battle arts', 6: 'Holy blade',
               7: 'Dark blade', 8: 'Dragon arts', 9: 'Martial arts', 10: 'Bardsong', 11: 'Dances'}
LANGUAGE_NAMES = {'ja': 'Japanese', 'en': 'English', 'fr': 'French', 'zh_cn': 'Chinese (simplified)',
                  'zh_tw': 'Chinese (traditional)', 'ko': 'Korean'}
CONFIG = (('active', 'Battle mode', {'choices': ((0, 'Wait'), (1, 'Active'))}),
          ('battle_speed', 'Battle speed', {'choices': tuple((v, str(v + 1)) for v in range(6))}),
          ('message_speed', 'Message speed', {'choices': tuple((v, str(v + 1)) for v in range(6))}),
          ('command_memory', 'Remember commands', {'choices': SWITCH}),
          ('bgm_volume', 'Music volume (%)', {'bounds': (0, 100)}),
          ('se_volume', 'Sound volume (%)', {'bounds': (0, 100)}),
          ('movement', 'Movement', {'bounds': (0, 2)}), ('cursor', 'Cursor position', {'bounds': (0, 1)}),
          ('fixed_screen', 'Fixed screen', {'choices': SWITCH}),
          ('soundtrack', 'Soundtrack', {'choices': ((-1, 'Default'), (0, 'Original'), (1, 'Chiptune'))}))
NOTES = {
    'bonus_hp': "ignored on load for members 1 to 23 (every member takes member 0's)",
    'bonus_mp': "ignored on load for members 1 to 23 (every member takes member 0's)",
    'map_name_id': 'only the load menu reads this; GetGameData reads 0x2afb', 'status': 'bit 1 loads as status bit 13',
    'play_ticks_k': 'play time in seconds', 'story_bank': 'the chapter; LoadData picks its maps and texts',
    'bag_in_use': 'selects gil, bag and learned tables in use', 'checksum_ok': 'recalculated when saved'}
NEED_DATA = 'Load the Android game data (Project → Sources) to see names and to edit this.'


def status_name(bit) -> str:
    return 'KO' if bit == 7 else STATUS_BITS.get(bit, f'status {bit}').capitalize()


def said(form, changes) -> str:
    """The changed fields in words, without the units."""
    return ', '.join(form.fields[key].label.split(' (')[0] for key in changes)


def note(parent, text):
    """A wrapped line of explanation."""
    label = ttk.Label(parent, text=text, justify='left', style='Muted.TLabel')
    label.bind('<Configure>', lambda event: label.configure(wraplength=max(200, event.width - 4)))
    label.pack(fill='x', pady=(0, 6))
    return label


class Page(ttk.Frame):
    def __init__(self, parent, editor, *args):
        super().__init__(parent, padding=(8, 6))
        self.editor, self.book, self.catalog = editor, editor.book, editor.save_catalog
        self.forms = []
        self.build(*args)
        self.refresh()

    def build(self):
        """Create the widgets once."""

    def refresh(self):
        """Show the book's current values; also after undo."""

    def form(self, parent, apply, **options):
        form = Form(parent, apply, self.editor.draft_changed, **options)
        self.forms.append(form)
        return form

    def dirty(self) -> bool:
        return any(form.dirty() for form in self.forms)

    def apply(self) -> bool:
        return all([form.apply() for form in self.forms if form.dirty()])

    def revert(self):
        for form in self.forms:
            form.revert()

    def run(self, label, *steps) -> bool:
        return self.editor.run(label, *steps)

    def step(self, label, *steps) -> bool:
        """A button's action: a refusal goes to the status line."""
        try:
            return self.run(label, *steps)
        except SaveEditError as exc:
            self.editor.tell(str(exc), problem=True)
            return False


# ====================================================================== party ===
class PartyPage(Page):
    def build(self):
        note(self, 'Choose who stands in each position. Someone who is already in that party swaps places. A party '
                   'holds up to five characters, and the active party needs at least one.')
        columns = ttk.Frame(self)
        columns.pack(fill='x')
        self.boxes = []
        for side in range(3):
            frame = ttk.LabelFrame(columns, padding=8)
            frame.grid(row=0, column=side, sticky='n', padx=(0, 10))
            frame.columnconfigure(1, weight=1)
            rows = []
            for index in range(8):
                variable = tk.StringVar(self)
                ttk.Label(frame, text=str(index + 1)).grid(row=index, column=0, sticky='w', padx=(0, 6), pady=2)
                box = ttk.Combobox(frame, textvariable=variable, width=20, state='readonly')
                box.grid(row=index, column=1, pady=2)
                box.bind('<<ComboboxSelected>>', lambda _event, s=side, i=index: self.choose(s, i))
                rows.append((variable, box))
            buttons = ttk.Frame(frame)
            buttons.grid(row=8, column=0, columnspan=2, sticky='w', pady=(8, 0))
            active = ttk.Button(buttons, text='Make active', command=lambda s=side: self.step(
                f'Party {s + 1} active', lambda book: book.change('active_party', s)))
            active.pack(side='left')
            ttk.Button(buttons, text='Restore HP and MP', command=lambda s=side: self.restore(s)).pack(side='left', padx=6)
            self.boxes.append((frame, rows, active))

    def refresh(self):
        book = self.book
        self.ids = [-1, *book.member_ids()]
        self.labels = ['Empty', *(f'{book.member_name(i)}  [{i}]' for i in self.ids[1:])]
        for side, (frame, rows, active) in enumerate(self.boxes):
            frame.configure(text=f'Party {side + 1}' + (' (active)' if side == book.active_party else ''))
            active.configure(state='disabled' if side == book.active_party or all(i < 0 for i in book.groups()[side])
                             else 'normal')
            for index, (variable, box) in enumerate(rows):
                member = book.groups()[side][index]
                box.configure(values=self.labels)
                variable.set(self.labels[self.ids.index(member)] if member in self.ids else f'Character {member}')

    def choose(self, side, index):
        member = self.ids[self.labels.index(self.boxes[side][1][index][0].get())]
        if not self.step('Party', lambda book: book.change('party', side, index, member)):
            self.refresh()

    def restore(self, side):
        held = [i for i in self.book.groups()[side] if i in self.ids and i >= 0]
        if self.book.rules is None:
            self.editor.tell(NEED_DATA, problem=True)
        else:
            self.step('Restore HP and MP', *[lambda book, i=i: book.change_member('restore', i) for i in held])


# ================================================================= characters ===
class CharacterPage(Page):
    def build(self, member_id):
        self.member_id = member_id
        head = ttk.Frame(self)
        head.pack(fill='x', pady=(0, 6))
        self.picture = ttk.Label(head)
        self.picture.pack(side='left', padx=(0, 10))
        self.title = tk.StringVar(self)
        self.line = tk.StringVar(self)
        words = ttk.Frame(head)
        words.pack(side='left', anchor='w')
        self.font = bold_font(self, 1.3)
        ttk.Label(words, textvariable=self.title, font=self.font).pack(anchor='w')
        ttk.Label(words, textvariable=self.line, justify='left').pack(anchor='w')
        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill='both', expand=True)
        self.has_rules = self.book.rules is not None
        if self.has_rules:
            ttk.Button(head, text='Restore HP and MP', command=lambda: self.edit('Restore HP and MP', 'restore')).pack(side='right')
        self.build_status()
        if self.has_rules:
            self.build_equipment()
            self.build_abilities()
            self.build_spells()
            if self.book.member(member_id)['job_system']:
                self.build_jobs()
        self.tabs.select(min(self.editor.character_tab, self.tabs.index('end') - 1))
        self.tabs.bind('<<NotebookTabChanged>>', self.tab_changed)

    def tab_changed(self, _event):
        self.editor.character_tab = self.tabs.index('current')

    def tab(self, title):
        frame = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(frame, text=title)
        return frame

    def edit(self, label, operation, *args):
        return self.step(label, lambda book: book.change_member(operation, self.member_id, *args))

    # ------------------------------------------------------------ status ---
    def build_status(self):
        scroll = ScrollFrame(self.tabs)
        self.tabs.add(scroll, text='Status')
        frame = ttk.Frame(scroll.inner, padding=8)
        frame.pack(fill='both', expand=True)
        member, android = self.book.member(self.member_id), not self.book.native
        self.status_form = form = self.form(frame, self.apply_status)
        form.pack(fill='x')
        fields = [Field('name', 'Name')]
        if self.has_rules:
            jobs = self.book.ask(lambda rules, w: rules.jobs_for(w, self.member_id))
            fields += [Field('job', 'Job', choices=[(j, self.catalog.records('jobs')[j].name) for j in jobs],
                             enabled=len(jobs) > 1, help='Equipment goes back to the bag, as in the game.'),
                       Field('level', 'Level', bounds=(1, 99)),
                       Field('exp', 'Experience', bounds=(0, self.book.rules.thresholds[98]),
                             help='Level and experience follow each other.')]
        fields += [Field('hp', 'HP', bounds=(0, 9999)),
                   Field('mp', 'MP', bounds=(0, 999)), Field('row', 'Row', choices=ROWS)]
        if member['job_system']:
            fields.append(Field('jp', 'Job points', bounds=(0, 255), help='Spent to raise level caps.'))
        form.group('Character', fields)
        form.group('Status', [Field(f'status{bit}', status_name(bit), check=True) for bit in LASTING
                              if not (android and bit == 1)], columns=5)
        if self.has_rules:
            shared = android and self.member_id != 0
            names = ('Maximum HP', 'Maximum MP') + (() if android else STATS)
            form.group('Permanent bonuses' + (" (the game gives everybody the first character's)" if android else ''), [
                Field(f'bonus{k}', name, bounds=(0, (9999, 999, 255, 255, 255, 255, 255)[k]), enabled=not shared)
                for k, name in enumerate(names)], columns=3)
        else:
            note(frame, 'Without the Android game data only values that stand alone can change. ' + NEED_DATA)

    def apply_status(self, changes):
        steps, member = [], self.member_id
        do = lambda operation, *args: steps.append(lambda book: book.change_member(operation, member, *args))
        for key, operation in (('name', 'set_name'), ('job', 'set_job'), ('level', 'set_level'), ('exp', 'set_exp'),
                               ('jp', 'set_job_points'), ('row', 'set_row')):
            if key in changes:
                do(operation, changes[key])
        for k in range(7):
            if f'bonus{k}' in changes:
                do('set_bonus', k, changes[f'bonus{k}'])
        for key in ('hp', 'mp'):
            if key in changes:
                do('set_points', key, changes[key])
        bits = {int(key[6:]): on for key, on in changes.items() if key.startswith('status')}
        if bits:
            def set_status(book):
                status = book.member(member)['status']
                for bit, on in bits.items():
                    status = status | 1 << bit if on else status & ~(1 << bit)
                return book.change_member('set_status', member, status)
            steps.append(set_status)
        self.run(f"{self.book.member_name(member)}: {said(self.status_form, changes)}", *steps)

    # --------------------------------------------------------- equipment ---
    def build_equipment(self):
        frame = self.tab('Equipment')
        note(frame, 'Only what the job and abilities allow can be worn. An item comes from the bag when it is there; '
                    'otherwise a new one is made. What was worn goes back to the bag.')
        self.gear = Table(frame, (('Slot', 120), ('Item', 200), ('Details', 380)), self.gear_selected, self.choose_item, 5)
        self.gear.pack(fill='x')
        bar = ttk.Frame(frame)
        bar.pack(fill='x', pady=8)
        self.gear_buttons = [ttk.Button(bar, text='Choose item...', command=self.choose_item),
                             ttk.Button(bar, text='Take off', command=self.take_off)]
        for button in self.gear_buttons:
            button.pack(side='left', padx=(0, 6))
        ttk.Button(bar, text='Wear the best from the bag', command=lambda: self.edit(
            'Best equipment', 'equip_best')).pack(side='left', padx=(12, 6))
        self.lock_button = ttk.Button(bar, text='Lock slot', command=self.toggle_lock)
        self.lock_button.pack(side='left', padx=(12, 0))
        self.numbers = tk.StringVar(self)
        ttk.Label(frame, textvariable=self.numbers, justify='left').pack(anchor='w')

    def gear_selected(self):
        part = self.gear.selected()
        locked = part in self.member['locked_slots']
        for button in self.gear_buttons:
            button.configure(state='disabled' if part is None or locked else 'normal')
        self.lock_button.configure(state='disabled' if part is None else 'normal',
                                   text='Unlock slot' if locked else 'Lock slot')

    def choose_item(self):
        part = self.gear.selected()
        if part is None or part in self.member['locked_slots']:
            return
        held = dict(self.book.items(self.book.bag_in_use))
        records = self.catalog.records('items')
        ids = self.book.ask(lambda rules, w: rules.equippable(w, self.member_id, part))
        rows = [(item, records[item].name, (f'{held[item]} in the bag. ' if item in held else 'New. ')
                 + records[item].desc.replace('\n', ' ')) for item in sorted(ids, key=lambda item: (item not in held, item))]
        item = pick(self, f'{PARTS[part]} for {self.member["name"]}', rows, self.member['equipment'][part])
        if item is not None:
            self.edit(f'Equip {records[item].name}', 'set_equipment', part, item)

    def take_off(self):
        part = self.gear.selected()
        if part is not None and self.member['equipment'][part]:
            self.edit(f'Take off {PARTS[part].lower()}', 'set_equipment', part, 0)

    def toggle_lock(self):
        part = self.gear.selected()
        if part is not None:
            self.edit('Slot lock', 'set_lock', part, part not in self.member['locked_slots'])

    # --------------------------------------------------------- abilities ---
    def build_abilities(self):
        frame = self.tab('Abilities')
        self.cells = Table(frame, (('Slot', 120), ('Ability', 200), ('Details', 380)), None, self.choose_ability, 6)
        self.cells.pack(fill='x')
        bar = ttk.Frame(frame)
        bar.pack(fill='x', pady=8)
        ttk.Button(bar, text='Choose ability...', command=self.choose_ability).pack(side='left', padx=(0, 6))
        ttk.Button(bar, text='Take off', command=lambda: self.cells.selected() is not None and self.edit(
            'Take off ability', 'set_ability', self.cells.selected(), 0)).pack(side='left')
        self.innate = tk.StringVar(self)
        ttk.Label(bar, textvariable=self.innate).pack(side='left', padx=12)
        self.known_abilities = KnowledgeList(frame, self, 'ability', self.teach('ability'))
        self.known_abilities.pack(fill='both', expand=True)

    def choose_ability(self):
        cell = self.cells.selected()
        if cell is None:
            return
        records = self.catalog.records('abilities')
        offered = self.book.ask(lambda rules, w: [(a, w.ability_defs[a].cost) for a in rules.abilities_for(w, self.member_id)])
        rows = [(a, records[a].name, f'{cost} slot{"s" * (cost != 1)}. ' + records[a].desc.replace('\n', ' '))
                for a, cost in offered]
        ability = pick(self, f'Ability for {self.member["name"]}', rows, self.member['ability_slots'][cell],
                       'Learned abilities. More can be learned in the list below the slots.')
        if ability is not None:
            self.edit(f'Set {records[ability].name}', 'set_ability', cell, ability)

    def build_spells(self):
        frame = self.tab('Spells')
        self.known_spells = KnowledgeList(frame, self, 'magic', self.teach('magic'))
        self.known_spells.pack(fill='both', expand=True)

    def teach(self, kind):
        def change(numbers, known):
            word = ('ability', 'abilities') if kind == 'ability' else ('spell', 'spells')
            self.step(f'{"Learn" if known else "Forget"} {len(numbers)} {word[len(numbers) != 1]}',
                      lambda book: book.change_member('learn', self.member_id, kind, numbers, known))
        return change

    # -------------------------------------------------------------- jobs ---
    def build_jobs(self):
        frame = self.tab('Jobs')
        note(frame, 'A job level brings what the levels up to it teach, and adds to the stats of that job.')
        self.jobs = Table(frame, (('Job', 170), ('State', 110), ('Level', 70), ('Cap', 70), ('AP', 160)), self.job_selected, None, 14)
        self.jobs.pack(fill='both', expand=True)
        self.job_form = self.form(frame, self.apply_job, inline=True)
        self.job_form.pack(fill='x', pady=(8, 0))
        self.job_form.group('Selected job', [
            Field('known', 'Unlocked (for everybody)', check=True), Field('level', 'Level', bounds=(0, 20), width=6),
            Field('cap', 'Level cap', bounds=(0, 20), width=6), Field('ap', 'AP', bounds=(0, 9999), width=8)],
            columns=4)
        self.job = None

    def job_values(self, job):
        m = self.member
        return {'known': job in self.book.learned_jobs(), 'level': m['job_levels'][job], 'cap': m['job_caps'][job], 'ap': m['ap'][job]}

    def job_selected(self):
        job = self.jobs.selected()
        if job is None or job == self.job:
            return
        if self.job_form.dirty() and not self.job_form.apply():
            self.jobs.select(self.job)
            return
        self.job = job
        self.job_form.load(self.job_values(job))

    def apply_job(self, changes):
        job, member, steps = self.job, self.member_id, []
        if 'known' in changes:
            steps.append(lambda book: book.change('learn_job', job, changes['known']))
        for key, operation in (('level', 'set_job_level'), ('cap', 'set_job_cap'), ('ap', 'set_job_ap')):
            if key in changes:
                steps.append(lambda book, o=operation, k=key: book.change_member(o, member, job, changes[k]))
        self.run(self.catalog.records('jobs')[job].name, *steps)

    # ----------------------------------------------------------- refresh ---
    def refresh(self):
        self.member = m = self.book.member(self.member_id)
        self.title.set(m['name'] or f'Character {self.member_id}')
        jobs = self.catalog.records('jobs')
        job = jobs[m['job']].name if m['job'] in jobs else f"job {m['job']}"
        self.line.set((f"Level {m['level']} {job}" if m['level'] else job.capitalize())
                      + (f"   HP {m['hp']} / {m['max_hp']}   MP {m['mp']} / {m['max_mp']}" if m['max_hp'] else ''))
        figure = self.book.figure(self.member_id)
        self.photo = pil_to_photo(figure) if figure is not None else ''
        self.picture.configure(image=self.photo)
        values = {'name': m['name'], 'job': m['job'], 'level': m['level'], 'exp': m['exp'], 'hp': m['hp'], 'mp': m['mp'],
                  'row': m['row'], 'jp': m.get('jp', 0), **{f'status{bit}': m['status'] >> bit & 1 for bit in LASTING},
                  **{f'bonus{k}': value for k, value in enumerate(m.get('bonus', ()))}}
        for key, top in (('hp', m['max_hp'] or 9999), ('mp', m['max_mp'] or 999)):
            self.status_form.fields[key].bounds = (0, top)
            self.status_form.widgets[key].configure(to=top)
        self.status_form.load({key: values[key] for key in self.status_form.fields}, keep=True)
        if not self.has_rules:
            return
        items = self.catalog.records('items')
        describe = lambda item: items[item].desc.replace('\n', ' ') if item in items else ''
        self.gear.fill([(part, '', (PARTS[part], items[item].name if item in items and item else 'Empty',
                                    ('Locked by the story. ' if part in m['locked_slots'] else '') + (describe(item) if item else '')))
                        for part, item in enumerate(m['equipment'])])
        self.gear_selected()
        self.numbers.set('     '.join(f'{name} {value}' for name, value in zip(STATS, m['stats'])))
        abilities = self.catalog.records('abilities')
        rows = []
        for cell in range(max(0, min(6, m['ability_cells']))):
            value = m['ability_slots'][cell]
            head = cell + value if value < 0 else cell
            ability = m['ability_slots'][head] if 0 <= head < 6 else 0
            rows.append((cell, '', (f'Slot {cell + 1}', 'Empty' if ability <= 0 else
                                    abilities[ability].name + (' (continued)' if value < 0 else ''),
                                    abilities[ability].desc.replace('\n', ' ') if ability > 0 else '')))
        self.cells.fill(rows)
        self.innate.set('Always active: ' + ', '.join(abilities[a].name for a in m['innate_abilities'] if a in abilities)
                        if m['innate_abilities'] else '')
        self.known_abilities.refresh()
        self.known_spells.refresh()
        if hasattr(self, 'jobs'):
            able = self.book.ask(lambda rules, w: {j: rules.ap_limit(w, self.member_id, j) + 1 for j in rules.jobs_for(w, self.member_id)})
            learned = self.book.learned_jobs()
            self.jobs.fill([(j, '', (jobs[j].name + (' (now)' if j == m['job'] else ''), 'Unlocked' if j in learned else 'Locked',
                                     m['job_levels'][j], m['job_caps'][j],
                                     f"{m['ap'][j]} of {price}" if m['job_levels'][j] < 20 and price > 1 else ''))
                            for j, price in able.items() if j != 1 or m['job'] == 1 or 1 in learned])
            if self.job is not None:
                self.job_form.load(self.job_values(self.job))
            else:
                self.jobs.select(m['job'] if m['job'] in able else next(iter(able)))
                self.job_selected()


class KnowledgeList(ttk.Frame):
    """Abilities or spells with what a character (or, without one, a bag's shared table) knows."""

    def __init__(self, parent, page, kind, change, bag=None):
        super().__init__(parent)
        self.page, self.kind, self.change, self.bag = page, kind, change, bag
        self.query, self.only = tk.StringVar(self), tk.StringVar(self, value='All')
        bar = ttk.Frame(self)
        bar.pack(fill='x', pady=(0, 4))
        ttk.Label(bar, text='Search').pack(side='left')
        ttk.Entry(bar, textvariable=self.query, width=22).pack(side='left', padx=6)
        box = ttk.Combobox(bar, textvariable=self.only, values=('All', 'Learned', 'Not learned'), state='readonly', width=12)
        box.pack(side='left')
        ttk.Button(bar, text='Learn / forget', command=self.toggle).pack(side='left', padx=(12, 6))
        ttk.Button(bar, text='Learn all shown', command=lambda: self.many(True)).pack(side='left')
        ttk.Button(bar, text='Forget all shown', command=lambda: self.many(False)).pack(side='left', padx=6)
        self.table = Table(self, (('Name', 210), ('Learned', 160), ('Details', 380)), None, self.toggle, 9)
        self.table.pack(fill='both', expand=True)
        self.query.trace_add('write', lambda *_: self.refresh())
        self.only.trace_add('write', lambda *_: self.refresh())

    def known(self) -> set:
        if self.bag is not None:
            return self.page.book.shared(self.bag, self.kind)
        raw = self.page.book.member(self.page.member_id)[self.kind + '_learned']
        return {i for i in range(256) if int.from_bytes(bytes.fromhex(raw), 'little') >> i & 1}

    def refresh(self):
        records = self.page.catalog.records('abilities' if self.kind == 'ability' else 'magic')
        known = self.known()
        shared = set() if self.bag is not None else self.page.book.shared(self.page.book.bag_in_use, self.kind)
        words, only, rows = self.query.get().casefold().split(), self.only.get(), []
        for number, record in records.items():
            low, limit = (3, 128) if self.kind == 'ability' else (1, 256)     # Attack and Item (1, 2) belong to everybody
            if not record.name or not low <= number < limit:
                continue
            group = '' if self.kind == 'ability' else SPELL_KINDS.get(record.body[0] if record.body else 0, 'Other')
            detail = record.desc.replace('\n', ' ')
            if (only == 'All' or (number in known or number in shared) == (only == 'Learned')) and all(
                    word in f'{record.name} {group} {detail} {number}'.casefold() for word in words):
                state = 'Learned' if number in known else 'Known by everybody' if number in shared else ''
                rows.append((number, group, (f'{record.name}  [{number}]', state, detail)))
        self.table.fill(sorted(rows, key=lambda row: (row[1] == 'Other', row[1] and list(SPELL_KINDS.values()).index(row[1])
                                                      if row[1] in SPELL_KINDS.values() else 99, row[0])))

    def toggle(self):
        number = self.table.selected()
        if number is not None:
            self.change([number], number not in self.known())

    def many(self, on):
        known = self.known()
        numbers = [number for number in self.table.rows.values() if (number in known) != on]
        if numbers:
            self.change(numbers, on)


# ======================================================================= bags ===
class BagPage(Page):
    def build(self, bag):
        self.bag = bag
        top = ttk.Frame(self)
        top.pack(fill='x')
        self.gil = self.form(top, self.apply_gil, inline=True)
        self.gil.pack(side='left')
        self.gil.group(f'Bag {bag + 1}', [Field('gil', 'Gil', bounds=(0, GIL_MAX), width=14)])
        self.use = ttk.Button(top, text='Use this bag', command=lambda: self.step(
            f'Use bag {bag + 1}', lambda book: book.change('bag_in_use', bag)))
        self.use.pack(side='left', padx=12)
        self.used = tk.StringVar(self)
        ttk.Label(top, textvariable=self.used).pack(side='left')
        tabs = ttk.Notebook(self)
        tabs.pack(fill='both', expand=True)
        frame = ttk.Frame(tabs, padding=8)
        tabs.add(frame, text='Items')
        bar = ttk.Frame(frame)
        bar.pack(fill='x', pady=(0, 4))
        self.query = tk.StringVar(self)
        ttk.Label(bar, text='Search').pack(side='left')
        ttk.Entry(bar, textvariable=self.query, width=22).pack(side='left', padx=6)
        self.query.trace_add('write', lambda *_: self.fill())
        for text, command in (('Add item...', self.add), ('Remove', self.remove), ('Up', lambda: self.move(-1)),
                              ('Down', lambda: self.move(1)), ('Sort by number', self.sort)):
            ttk.Button(bar, text=text, command=command).pack(side='left', padx=(0, 6))
        self.quantity = self.form(frame, self.apply_quantity, inline=True)
        self.quantity.pack(side='bottom', fill='x', pady=(8, 0))
        self.quantity.group('Selected item', [Field('count', 'Quantity', bounds=(0, 99), width=6)])
        self.table = Table(frame, (('Item', 220), ('Quantity', 80), ('Details', 420)), self.selected, self.focus_quantity, 14)
        self.table.pack(fill='both', expand=True)
        self.item = None
        self.shared = []
        if self.book.rules is not None:
            for kind, title in (('ability', 'Abilities for everybody'), ('magic', 'Spells for everybody')):
                page = ttk.Frame(tabs, padding=8)
                tabs.add(page, text=title)
                note(page, 'Everybody knows these while this bag is in use, for example spells bought in a shop.')
                known = KnowledgeList(page, self, kind, self.teach(kind), bag)
                known.pack(fill='both', expand=True)
                self.shared.append(known)

    def teach(self, kind):
        return lambda numbers, known: self.step(f'{"Learn" if known else "Forget"} {len(numbers)} for everybody',
                                                lambda book: book.share(self.bag, kind, numbers, known))

    def name(self, item):
        records = self.catalog.records('items')
        return records[item].name if item in records and records[item].name else f'Item {item}'

    def refresh(self):
        self.gil.load({'gil': self.book.wallets()[self.bag]}, keep=True)
        used = self.bag == self.book.bag_in_use
        self.use.configure(state='disabled' if used else 'normal')
        self.used.set('In use now' if used else '')
        self.held = dict(self.book.items(self.bag))
        self.fill()
        self.selected(force=True)
        for known in self.shared:
            known.refresh()

    def fill(self):
        records, words, rows = self.catalog.records('items'), self.query.get().casefold().split(), []
        for item, count in self.held.items():
            detail = records[item].desc.replace('\n', ' ') if item in records else ''
            if all(word in f'{self.name(item)} {detail} {item}'.casefold() for word in words):
                rows.append((item, '', (f'{self.name(item)}  [{item}]', count, detail)))
        self.table.fill(rows)

    def selected(self, force=False):
        item = self.table.selected()
        if item == self.item and not force:
            return
        if item != self.item and self.quantity.dirty() and not self.quantity.apply():
            self.table.select(self.item)
            return
        self.item = item
        self.quantity.load({'count': self.held.get(item, 0)})

    def focus_quantity(self):
        self.quantity.widgets['count'].focus_set()

    def apply_gil(self, changes):
        self.run(f"{changes['gil']:,} gil", lambda book: book.change('gil', self.bag, changes['gil']))

    def apply_quantity(self, changes):
        if self.item is None:
            raise SaveEditError('Select an item first')
        item, count = self.item, changes['count']
        self.run(f'{count} {self.name(item)}', lambda book: book.change('item', self.bag, item, count, self.catalog))

    def add(self):
        records = self.catalog.records('items')
        if not records:
            self.editor.tell(NEED_DATA, problem=True)
            return
        item = pick(self, 'Add item', [(i, f'{r.name}  [{i}]', r.desc.replace('\n', ' ')) for i, r in records.items()
                                       if 0 < i < BAG_SIZE and i not in self.held and r.name and r.get('item_type') not in (None, 25)])
        if item is not None and self.step(f'Add {self.name(item)}', lambda book: book.change('item', self.bag, item, 1, self.catalog)):
            self.table.select(item)
            self.focus_quantity()

    def remove(self):
        if self.item is not None:
            item = self.item
            self.step(f'Remove {self.name(item)}', lambda book: book.change('item', self.bag, item, 0, self.catalog))

    def move(self, step):
        if self.item is not None:
            item = self.item
            self.step('Move item', lambda book: book.change('move_item', self.bag, item, step))

    def sort(self):
        self.step('Sort items', lambda book: book.change('sort_items', self.bag))


# ====================================================================== story ===
class PlacePage(Page):
    def build(self):
        self.ready = bool(self.catalog.indices(self.book.place()['story']))
        if not self.ready:
            note(self, 'Load the full Android game data to choose and check a place.')
        note(self, 'The save starts here. Story progress stays as it is, so events on another map can expect something else. '
                   'Moving to another chapter also changes the chapter, as the game does it.')
        self.place = self.form(self, self.apply_place)
        self.place.pack(fill='x')
        box = self.place.group('Place', [
            Field('story', 'Chapter', choices=list(self.catalog.chapters.items()) or [(0, '')], width=46, enabled=self.ready),
            Field('map', 'Map', choices=self.maps(self.book.place()['story']), width=46, enabled=self.ready),
            Field('x', 'X', bounds=(0, 1023), width=6, enabled=self.ready), Field('y', 'Y', bounds=(0, 1023), width=6, enabled=self.ready),
            Field('layer', 'Layer', choices=((0, 'Lower'), (1, 'Upper'), (2, 'Layer 2')), width=10, enabled=self.ready),
            Field('direction', 'Facing', choices=tuple(enumerate(DIRECTIONS)), width=12, enabled=self.ready)])
        self.place.widgets['story'].bind('<<ComboboxSelected>>', lambda _event: self.chapter_chosen())
        self.place.widgets['map'].bind('<<ComboboxSelected>>', lambda _event: self.map_chosen())
        ttk.Button(box, text='Choose on map...', command=self.choose, state='normal' if self.ready else 'disabled').grid(
            row=6, column=1, sticky='w', pady=(6, 0))
        self.exit = self.form(self, self.apply_exit)
        self.exit.pack(fill='x', pady=(12, 0))
        self.exit.group('Way out of a dungeon', [
            Field('set', 'Leaving by spell or item leads to:', check=True),
            Field('map', 'Map', choices=self.maps(self.book.place()['story']), width=46, enabled=self.ready),
            Field('x', 'X', bounds=(0, 255), width=6), Field('y', 'Y', bounds=(0, 255), width=6),
            Field('layer', 'Layer', bounds=(0, 15), width=6)])

    def maps(self, story):
        return list(self.catalog.choices(story)) or [(self.book.place()['map'], self.catalog.map_label(self.book.place()['map']))]

    def set_maps(self, form, story):
        field = form.fields['map']
        field.choices = self.maps(story)
        labels = tuple(label for _value, label in field.choices)
        form.widgets['map'].configure(values=labels, postcommand=lambda: form.widgets['map'].configure(values=labels))

    def refresh(self):
        place = self.book.place()
        for form in self.forms:
            if form.applying or not form.dirty():
                self.set_maps(form, place['story'])
        self.place.load({key: place[key] for key in self.place.fields}, keep=True)
        way = self.book.dungeon()
        self.exit.load({'set': way is not None, **dict(zip(('map', 'x', 'y', 'layer'), way or (1, 0, 0, 0)))}, keep=True)

    def _draft(self, key):
        return self.place.fields[key].read(self.place.variables[key].get())

    def chapter_chosen(self):
        story = self._draft('story')
        self.set_maps(self.place, story)
        choices = self.place.fields['map'].choices
        kept = self.place.variables['map'].get()
        self.place.variables['map'].set(kept if kept in [label for _v, label in choices] else choices[0][1])
        self.map_chosen()

    def map_chosen(self):
        """The map's own entry point, until something else is chosen."""
        record = self.catalog.map_record(self._draft('map'), self._draft('story'))
        if record is not None:
            layer, x, y, direction = record.spawn
            for key, value in (('layer', max(0, layer)), ('x', max(0, x)), ('y', max(0, y)), ('direction', direction if 0 <= direction < 8 else 1)):
                self.place.variables[key].set(self.place.fields[key].show(value))

    def choose(self):
        try:
            map_id, story = self._draft('map'), self._draft('story')
        except SaveEditError as exc:
            self.place.note.set(str(exc))
            return
        view = self.catalog.map_view(map_id, story)
        if view is None:
            self.place.note.set('This map is not in the game data')
            return
        try:
            start = self._draft('x'), self._draft('y')
        except SaveEditError:
            start = None
        point = pick_tile(self, self.catalog.map_label(map_id, bank=story), view, start)
        if point is not None:
            for key, value in zip(('x', 'y'), point):
                self.place.variables[key].set(str(value))

    def apply_place(self, _changes):
        values = {key: self._draft(key) for key in self.place.fields}
        self.run(f"Place: {self.catalog.map_label(values['map'], bank=values['story'])} at {values['x']}, {values['y']}", lambda book: book.change(
            'position', tuple(values[key] for key in ('map', 'layer', 'x', 'y', 'direction')), self.catalog, values['story']))

    def apply_exit(self, _changes):
        values = {key: field.read(self.exit.variables[key].get()) if not field.check else self.exit.variables[key].get()
                  for key, field in self.exit.fields.items()}
        way = (values['map'], values['x'], values['y'], values['layer']) if values['set'] else None
        self.run('Way out of a dungeon', lambda book: book.change('dungeon', way, self.catalog))


class StoryPage(Page):
    """Switches or variables, one bank and page at a time."""

    def build(self, kind):
        self.kind = kind
        self.word = 'switch' if kind == 'flags' else 'variable'
        note(self, f'The numbers are those of the event commands and of FFArchitect: {self.word} 1:82 is number 82 of bank 1. '
                   'Banks with pages keep one set for each chapter group; the save uses its own page. '
                   + ('Double-click a switch to turn it on or off.' if kind == 'flags' else 'Select a variable to change it.'))
        bar = ttk.Frame(self)
        bar.pack(fill='x', pady=(0, 6))
        self.places = [(bank, page) for bank, pages, _size in self.book.banks(kind) for page in range(pages or 1)]
        self.labels = [f'Bank {bank}' + (f', page {page}' if dict((b, p) for b, p, _s in self.book.banks(kind))[bank] else '')
                       for bank, page in self.places]
        page = self.book.data['bank']['page'] if self.book.native else 0
        self.bank = tk.StringVar(self, value=self.labels[self.places.index((1, page))])
        box = ttk.Combobox(bar, textvariable=self.bank, values=self.labels, state='readonly', width=18)
        box.pack(side='left')
        box.bind('<<ComboboxSelected>>', lambda _event: self.fill())
        ttk.Label(bar, text='Number').pack(side='left', padx=(12, 4))
        self.query = tk.StringVar(self)
        ttk.Entry(bar, textvariable=self.query, width=8).pack(side='left')
        self.query.trace_add('write', lambda *_: self.fill())
        self.only = tk.BooleanVar(self, value=True)
        ttk.Checkbutton(bar, text='Only those that are on' if kind == 'flags' else 'Only those that are not 0', variable=self.only,
                        command=self.fill).pack(side='left', padx=12)
        self.count = tk.StringVar(self)
        ttk.Label(bar, textvariable=self.count).pack(side='left')
        if kind == 'flags':
            ttk.Button(self, text='Turn on / off', command=self.toggle).pack(side='bottom', anchor='w', pady=(8, 0))
        else:
            self.value = self.form(self, self.apply_value, inline=True)
            self.value.pack(side='bottom', fill='x', pady=(8, 0))
            self.value.group('Selected variable', [Field('value', 'Value', bounds=(-2 ** 31, 2 ** 31 - 1), width=14)])
        self.table = Table(self, ((self.word.capitalize(), 200), ('Value', 160)), self.selected,
                           self.toggle if kind == 'flags' else self.focus_value, 18)
        self.table.pack(fill='both', expand=True)
        self.index = None

    @property
    def spot(self):
        return self.places[self.labels.index(self.bank.get())]

    def refresh(self):
        self.fill()
        self.selected(force=True)

    def fill(self):
        bank, page = self.spot
        values, query = self.book.story(self.kind, bank, page), self.query.get().strip()
        rows = [(i, '', (f'{bank}:{i}', ('On' if value else 'Off') if self.kind == 'flags' else value))
                for i, value in enumerate(values) if (str(i) == query if query else value or not self.only.get())]
        self.table.fill(rows)
        self.count.set(f'{sum(map(bool, values))} of {len(values)}')

    def selected(self, force=False):
        index = self.table.selected()
        if self.kind == 'vars' and (index != self.index or force):
            if not force and self.value.dirty() and not self.value.apply():
                self.table.select(self.index)
                return
            self.index = index
            self.value.load({'value': self.book.story('vars', *self.spot)[index] if index is not None else 0})

    def focus_value(self):
        self.value.widgets['value'].focus_set()

    def toggle(self):
        index = self.table.selected()
        if index is not None:
            bank, page = self.spot
            on = not self.book.story('flags', bank, page)[index]
            self.step(f'Switch {bank}:{index} {"on" if on else "off"}', lambda book: book.change('story', 'flags', bank, page, index, int(on)))

    def apply_value(self, changes):
        if self.index is None:
            raise SaveEditError('Select a variable first')
        (bank, page), index = self.spot, self.index
        self.run(f"Variable {bank}:{index} is {changes['value']}", lambda book: book.change('story', 'vars', bank, page, index, changes['value']))


# =================================================================== settings ===
# The words of FFSeraph's Boosts menu.
BOOSTS = (('experience', 'EXP (%)'), ('ability', 'AP (%)'), ('gil', 'Gil (%)'), ('no_damage', 'Party takes no damage'),
          ('free_magic', 'Magic costs no MP'), ('full_gauge', 'ATB always full'), ('one_hit', 'One-hit kills'),
          ('heal_after', 'Full heal after battle'), ('save_anywhere', 'Save anywhere'), ('reserve_share', 'Reserves gain EXP and AP'))


class SettingsPage(Page):
    def build(self):
        scroll = ScrollFrame(self)
        scroll.pack(fill='both', expand=True)
        native, config = self.book.native, self.book.config()
        self.main = form = self.form(scroll.inner, self.apply_settings)
        form.pack(fill='x')
        form.group('Save', [Field('time', 'Play time (hours:minutes:seconds)', width=12),
                            Field('saved', 'Saved at (year-month-day hours:minutes)', width=18)]
                   + ([Field('language', 'Language', choices=[(i, LANGUAGE_NAMES[k]) for i, k in enumerate(LANGUAGES)]),
                       Field('page', 'Event page in use', bounds=(0, 5), width=6, help='Normally the one of the chapter.')] if native else []))
        form.group('Options', [Field(key, label, **options) for key, label, options in CONFIG if key in config], columns=2)
        if native:
            form.group('Rewards (%)', [Field('rate_' + key, label, bounds=(0, 100000), width=8) for key, label in
                                       (('experience', 'Experience'), ('gil', 'Gil'), ('ap', 'AP'))], columns=3)
        form.group('Recollect (the stats Memorandom uses)', [Field(f'recollect{k}', name, bounds=(10, 255), width=6)
                                                              for k, name in enumerate(STATS)], columns=5)
        if 'assists' in self.book.data:
            form.group('Gameplay assists of this save', [
                Field('assist_encounters', 'Encounters', choices=((0, 'Normal'), (1, 'Half'), (2, 'Off'))),
                Field('assist_text_speed', 'Text', choices=((0, 'Normal'), (1, 'Fast'), (2, 'Instant')))], columns=2)
            form.group('Boosts of this save', [Field('boost_' + key, label, bounds=(0, 10000), width=8) if key in BOOST_RATES else
                                               Field('boost_' + key, label, check=True) for key, label in BOOSTS], columns=3)
            note(scroll.inner, 'The save stays marked as one that used assists.')

    def refresh(self):
        book = self.book
        seconds, saved, config = book.play_seconds(), book.saved_at(), book.config()
        values = {'time': f'{seconds // 3600}:{seconds // 60 % 60:02}:{seconds % 60:02}',
                  'saved': datetime.fromtimestamp(saved).strftime('%Y-%m-%d %H:%M') if saved else '', **config,
                  **{f'recollect{k}': value for k, value in enumerate(book.recollect())}}
        if book.native:
            values.update(language=book.data['bank']['language'], page=book.data['bank']['page'],
                          **{'rate_' + key: value for key, value in book.data['pers']['rates'].items()},
                          **{'assist_' + key: value for key, value in book.data.get('assists', {}).items()},
                          **({'boost_' + key: value if key in BOOST_RATES else bool(value) for key, value in {**NO_BOOSTS, **book.data.get('boosts', {})}.items()}
                             if 'assists' in book.data else {}))
        self.main.load({key: values[key] for key in self.main.fields}, keep=True)

    @staticmethod
    def seconds(text):
        try:
            hours, minutes, seconds = (int(part) for part in text.split(':'))
        except ValueError:
            raise SaveEditError('Play time: write it as hours:minutes:seconds') from None
        if not (0 <= hours <= 999 and 0 <= minutes < 60 and 0 <= seconds < 60):
            raise SaveEditError('Play time: up to 999:59:59')
        return hours * 3600 + minutes * 60 + seconds

    @staticmethod
    def moment(text):
        try:
            return int(datetime.strptime(text.strip(), '%Y-%m-%d %H:%M').timestamp())
        except (ValueError, OverflowError, OSError):
            raise SaveEditError('Saved at: write it as 2026-12-24 18:30') from None

    def apply_settings(self, changes):
        steps = []
        do = lambda action, *args: steps.append(lambda book: book.change(action, *args))
        for key, value in changes.items():
            if key == 'time':
                steps.append(lambda book, s=self.seconds(value): book.set_play_seconds(s))
            elif key == 'saved':
                do('saved_at', self.moment(value))
            elif key in ('language', 'page'):
                do(key, value)
            elif key.startswith('rate_'):
                do('rate', key[5:], value)
            elif key.startswith('assist_'):
                do('assist', key[7:], value)
            elif key.startswith('boost_'):
                do('boost', key[6:], int(value))
            elif key.startswith('recollect'):
                steps.append(lambda book, k=int(key[9:]), v=value: book.set_recollect(k, v))
            else:
                do('config', key, value)
        self.run(said(self.main, changes), *steps)


# =================================================================== advanced ===
class FieldsPage(Page):
    """Every value that the format keeps, under its technical name."""

    def build(self):
        note(self, 'Double-click a value to change it. The file is checked, but numbers that depend on each other are not '
                   'recalculated here: the other pages do that.')
        frame = ttk.Frame(self)
        frame.pack(fill='both', expand=True)
        self.tree = ttk.Treeview(frame, columns=('value', 'note'), show='tree headings')
        for name, text, width in (('#0', 'Field', 260), ('value', 'Value', 320), ('note', 'Note', 320)):
            self.tree.heading(name, text=text, anchor='w')
            self.tree.column(name, width=width)
        bar = ttk.Scrollbar(frame, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        bar.pack(side='right', fill='y')
        self.tree.pack(side='left', fill='both', expand=True)
        self.tree.bind('<<TreeviewOpen>>', lambda _event: self.expand(self.tree.focus()))
        self.tree.bind('<Double-1>', lambda event: self.edit(self.tree.identify_row(event.y)))

    def refresh(self):
        """Fill the top level and open again what was open."""
        opened = {self.paths[item] for item in getattr(self, 'paths', {}) if self.tree.item(item, 'open')}
        top = self.tree.yview()[0]
        self.tree.delete(*self.tree.get_children())
        self.paths = {}
        self.insert('', (), opened)
        self.tree.yview_moveto(top)

    def insert(self, parent, path, opened=()):
        node = get_value(self.book.data, path)
        for key, value in node.items() if isinstance(node, dict) else enumerate(node):
            at, label = (*path, key), str(key)
            nested = isinstance(value, (dict, list)) and not (isinstance(value, dict) and set(value) == {'hex'})
            if nested and path == ('members',) and isinstance(value, dict):
                name = value.get('name', value.get('fields', {}).get('name'))
                label = f"{key}  {name if isinstance(name, str) else ''}"
            hint = '' if self.book.native else NOTES.get(str(key), '')
            item = self.tree.insert(parent, 'end', text=label, values=(
                self.brief(value) if nested else json.dumps(value, ensure_ascii=False), hint))
            self.paths[item] = at
            if nested:
                self.tree.insert(item, 'end', text='...')
                if at in opened:
                    self.expand(item, opened)
                    self.tree.item(item, open=True)

    @staticmethod
    def brief(value):
        if isinstance(value, dict):
            return f'{len(value)} fields'
        if len(value) <= 12 and all(not isinstance(x, (dict, list)) for x in value):
            return json.dumps(value, ensure_ascii=False)
        return f'{len(value)} entries'

    def expand(self, item, opened=()):
        rows = self.tree.get_children(item)
        if len(rows) == 1 and rows[0] not in self.paths:
            self.tree.delete(rows[0])
            self.insert(item, self.paths[item], opened)

    def edit(self, item):
        path = self.paths.get(item)
        if path is None or path == ('checksum_ok',):
            return
        value = get_value(self.book.data, path)
        if isinstance(value, dict) and set(value) != {'hex'} or isinstance(value, list) and len(value) > 12:
            return
        title = '.'.join(map(str, path))
        text = ask_text(self, 'Change value', title, json.dumps(value, ensure_ascii=False))
        if text is None:
            return
        try:
            new = json.loads(text)
        except json.JSONDecodeError:
            new = text

        def change(book):
            data = copy.deepcopy(book.data)
            put_value(data, path, new)
            return book.replace(data)
        self.step(title, change)


class JsonPage(Page):
    def build(self):
        note(self, 'The whole save as text. Apply checks it as one change.')
        bar = ttk.Frame(self)
        bar.pack(fill='x', pady=(0, 6))
        ttk.Button(bar, text='Apply', command=self.apply).pack(side='left')
        ttk.Button(bar, text='Revert', command=self.revert).pack(side='left', padx=6)
        self.text = ScrolledText(self, font=('Consolas', 9), wrap='none')
        self.text.pack(fill='both', expand=True)
        self.shown = ''

    def refresh(self):
        self.shown = json.dumps(self.book.data, ensure_ascii=False, indent=1)
        self.revert()

    def dirty(self):
        return self.text.get('1.0', 'end-1c') != self.shown

    def revert(self):
        self.text.delete('1.0', 'end')
        self.text.insert('1.0', self.shown)

    def apply(self):
        try:
            data = json.loads(self.text.get('1.0', 'end'))
        except json.JSONDecodeError as exc:
            self.editor.tell(f'This is not valid JSON: {exc}', problem=True)
            return False
        return self.step('JSON', lambda book: book.replace(data))
