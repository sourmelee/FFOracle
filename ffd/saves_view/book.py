"""One save slot as the Save Editor shows and changes it, the same for both save formats.

:class:`SaveBook` reads and edits an FFSeraph ``.ffsave`` or a slot of the original ``save.bin``.
Reading gives plain values; every edit is one checked step that either becomes the file's new content
or raises :class:`SaveEditError` and changes nothing.  Edits return what else they did, in words.

Character changes run through :class:`ffd.saves_view.rules.SaveRules` when the Android game data is
loaded.  Without it only the values that stand alone (name, HP, MP, row, status, job points) can change.
"""
from __future__ import annotations

import calendar
import struct
import time

from ..formats import android_save as AS
from ..formats import ffseraph_save as FS
from ..formats import save_edit as E
from ..formats.save_edit import SaveEditError
from . import model
from .rules import integer

BAG_SIZE = 640
GIL_MAX = 99999999
FLAG_BANKS = {'native': 32, 'android': 16}          # how many flags of bank 5 the format keeps
STANDALONE = {'set_name', 'set_points', 'set_status', 'set_row', 'set_job_points'}
# Settings bytes of save.bin 0x3adb.. that have a known meaning (saves.md).
ANDROID_CONFIG = {'bgm_volume': 'bgm_volume', 'se_volume': 'se_volume', 'fixed_screen': 'fix_screen'}


class SaveBook:
    def __init__(self, file, slot, catalog):
        self.file, self.slot, self.catalog = file, slot, catalog
        self.native = isinstance(file, FS.NativeSaveFile)
        self.reload()

    def reload(self):
        """Read the file again, after its content was exchanged."""
        self.data = self.file.decode(self.slot)
        self._images = None

    # --------------------------------------------------------------- state ---
    @property
    def locked(self) -> bool:
        """A suspended session: only the engine can replay it."""
        return self.native and 'session' in self.data

    @property
    def kind(self) -> str:
        """``session``, ``recovery``, ``quick`` (stored actors), ``ordinary`` or ``android``."""
        if not self.native:
            return 'android'
        return next((kind for kind, key in (('session', 'session'), ('recovery', 'map_entry'), ('quick', 'field_resume'))
                     if key in self.data), 'ordinary')

    @property
    def rules(self):
        return self.catalog.rules

    # ------------------------------------------------------------- members ---
    def _world(self):
        if self.native:
            return self.rules.world(FS.decode(self.file.data))
        return self.rules.android_world(self.file.raw_slot(self.slot)[:AS.SAVE_SIZE])

    def _member_images(self):
        if self._images is None:
            if self.native:
                self._images = {m['id']: bytes.fromhex(m['image']) for m in self.data['members']}
            elif self.rules is not None:
                w = self._world()
                known = self.rules.templates or range(24)
                self._images = {i: self.rules.image(w, i) for i in sorted(known)}
            else:
                self._images = {}
        return self._images

    def member_ids(self) -> list:
        if not self.native and self.rules is None:
            return [i for i, m in enumerate(self.data['members']) if m['name']]
        return list(self._member_images())

    def member(self, member_id) -> dict:
        """Named values of a character; without game data an Android save has only the stored ones."""
        image = self._member_images().get(member_id)
        if image is None:
            row = self.data['members'][member_id]
            return dict(row, name=self._text(row['name']), row=row['party_value'] & 1, ability_slots=row['abilities'],
                        job_caps=row.get('job_level_caps', []), ap=row.get('job_ap', []), job_system='jp' in row,
                        max_hp=None, max_mp=None, level=None)
        fields = FS.member_fields({'image': image.hex()})
        fields['bonus'] = [fields['bonus_hp'], fields['bonus_mp'], *struct.unpack_from('<5h', image, 0x44)]
        fields['locked_slots'] = [part for part in range(5) if image[0x58] >> part & 1]
        fields['side'] = image[0x32]
        return fields

    def figure(self, member_id):
        """The picture that the game's menus show: the job's sheet in the character's colours, else the character's own."""
        image = self._member_images().get(member_id)
        if image is None:
            return None
        jobs = self.catalog.job_progression
        model = jobs[image[0x34]].gfx[0] if image[0x34] in jobs else 0
        own, colours, job_colours = image[0xb6], image[0xb8], image[0xbb]
        if not own and (setup := self.rules.templates.get(member_id) if self.rules else None):      # save.bin does not keep them
            own, colours, job_colours = setup['f186'], setup['f187'], setup['f190']
        sheet = self.catalog.assets.image(f'fldchr{model}_{job_colours}_1' if model else f'fldchr{own}_{colours}_1')
        return sheet.crop((0, 0, 48, 48)) if sheet is not None and min(sheet.size) >= 48 else None

    @staticmethod
    def _text(name) -> str:
        return name if isinstance(name, str) else bytes.fromhex(name['hex']).decode('utf-8', 'replace')

    def member_name(self, member_id) -> str:
        if member_id < 0:
            return 'Empty'
        try:
            name = self.member(member_id)['name']
        except (KeyError, IndexError):
            name = ''
        return name or f'Character {member_id}'

    def ask(self, function):
        """``function(rules, world)`` on a scratch image; nothing is stored."""
        return function(self.rules, self._world())

    def change_member(self, operation, member_id, *args) -> list:
        """Run one operation of :class:`SaveRules` for a character."""
        if self.locked:
            raise SaveEditError('A suspended session cannot be edited. Make it an ordinary save first.')
        if self.rules is None:
            return self._standalone(operation, member_id, *args)
        w = self._world()
        if not self.native:
            notes = getattr(self.rules, operation)(w, member_id, *args)
            record = self.file.raw_slot(self.slot)[:AS.SAVE_SIZE]
            self.rules.store_android(w, record)
            self._publish(E.decode_record(record), record)
            return notes or []
        data = FS.decode(self.file.data)
        notes = getattr(self.rules, operation)(w, member_id, *args)
        self.rules.store(w, data, [member_id])
        if operation == 'set_name':
            data['names'][member_id] = str(args[0])
            model.update_leader(data)
        notes = (notes or []) + model.publish(self.file, data)
        self.reload()
        return notes

    def _standalone(self, operation, member_id, *args) -> list:
        if operation not in STANDALONE:
            raise SaveEditError('Load the Android game data to change this: the game keeps other numbers with it')
        field = {'set_name': 'name', 'set_status': 'status', 'set_row': 'row', 'set_job_points': 'jp'}.get(
            operation) or args[0]
        value = args[-1]
        if self.native:
            return self.change('character', member_id, field, value)
        data = self.file.decode(self.slot)
        row = data['members'][member_id]
        if field == 'row':
            row['party_value'] = row['party_value'] & ~1 | integer(value, 0, 1)
        elif field == 'status':
            row['status'] = value & 0xfd | (2 if value & 0x2000 else 0)
        elif field == 'name':
            row['name'] = str(value)
        else:
            row[field] = integer(value, 0, 255 if field == 'jp' else 32767)
        self._publish(data)
        return []

    # --------------------------------------------------------------- party ---
    def groups(self) -> list:
        return self.data['party']['groups'] if self.native else self.data['parties']

    @property
    def active_party(self) -> int:
        side = self.data['party']['active'] if self.native else self.data['party_side']
        return side if 0 <= side < 3 else 0

    # ---------------------------------------------------------------- bags ---
    @property
    def bag_in_use(self) -> int:
        bag = self.data['bags']['active'] if self.native else self.data['bag_in_use']
        return bag if 0 <= bag < 3 else 0

    @staticmethod
    def _android_bag(data, bag):
        """(quantities, slots) as 640-long lists, like an FFSeraph bag."""
        source = data['bags'][bag]
        counts = [source['quantities'].get(str(i), 0) for i in range(BAG_SIZE)]
        return counts, source['order'] + [0] * (BAG_SIZE - len(source['order']))

    @staticmethod
    def _store_android_bag(data, bag, counts, slots):
        while slots and slots[-1] == 0:
            slots.pop()
        data['bags'][bag].update(quantities={str(i): n for i, n in enumerate(counts) if n}, order=slots)

    def items(self, bag) -> list:
        """[(item id, quantity)] in the bag's order; quantities without a slot follow."""
        counts, slots = ((self.data['bags']['counts'][bag], self.data['bags']['slots'][bag]) if self.native
                         else self._android_bag(self.data, bag))
        listed = [item for item in slots if item > 0 and counts[item]]
        return [(item, counts[item]) for item in listed] + [
            (item, count) for item, count in enumerate(counts) if count and item and item not in set(listed)]

    def wallets(self) -> list:
        if self.native:
            return self.data['gil']['wallets'] + [self.data.get('third_bag', {'wallet': 0})['wallet']]
        return self.data['gil']

    # ----------------------------------------------------------- knowledge ---
    def learned_jobs(self) -> set:
        value = self.data['pers']['learned_jobs'] if self.native else self.data['learned_jobs']
        return model.bits(value)

    def shared(self, bag, kind) -> set:
        """Abilities or spells (``ability`` / ``magic``) that everybody knows while a bag is in use."""
        if not self.native:
            return model.bits(self.data['bags'][bag][kind + '_learned'])
        if bag == 2:
            third = self.data.get('third_bag')
            return model.bits(third['abilities' if kind == 'ability' else 'magic']) if third else set()
        return model.bits(self.data['pers']['shared_abilities' if kind == 'ability' else 'shared_magic'][bag])

    def recollect(self) -> list:
        return self.data['pers']['recollect'] if self.native else self.data['memory']

    # --------------------------------------------------------------- story ---
    def banks(self, kind) -> list:
        """[(bank, pages or 0, entries)] of ``flags`` or ``vars``."""
        return [(bank, pages, FLAG_BANKS['native' if self.native else 'android'] if (kind, bank) == ('flags', 5) else size)
                for bank, pages, size in model.STORY_BANKS[kind]]

    def _android_words(self, data, kind, bank, page):
        rows = data['event_vm'][kind][str(bank)]
        return rows[page] if isinstance(rows[0], list) else rows

    def story(self, kind, bank, page=0) -> list:
        """The values of a bank's page: 0 / 1 for flags, numbers for variables."""
        if self.native:
            return model.story_entries(self.data['bank'], kind, bank, page)
        if (kind, bank) == ('flags', 5):
            return [self.data['flag_bank5'] >> i & 1 for i in range(16)]
        words = self._android_words(self.data, kind, bank, page)
        return list(words) if kind == 'vars' else [word >> i & 1 for word in words for i in range(32)]

    # --------------------------------------------------------------- place ---
    def place(self) -> dict:
        """map, layer, x, y, direction (0..7), story (the chapter's bank) and name_id."""
        if self.native:
            meta = self.data['meta']
            return {**{k: meta[k] for k in ('map', 'layer', 'x', 'y', 'direction')},
                    'story': self.data['bank']['story'], 'name_id': meta.get('map_name_id')}
        layer, x, y, direction = self.data['field_bytes']
        return {'map': self.data['map_id'], 'layer': layer, 'x': x, 'y': y, 'direction': direction & 7,
                'story': self.data['story_bank'], 'name_id': self.data['map_name_id']}

    def dungeon(self):
        """(map, x, y, layer) that leaving a dungeon leads to, or None."""
        values = self.data['world']['dungeon'] if self.native else self.data['dungeon_reset']
        return None if values is None or values[0] < 0 else tuple(values)

    # ------------------------------------------------------------ settings ---
    def play_seconds(self) -> int:
        return self.data['meta']['frames'] // 30 if self.native else self.data['play_ticks_k']

    def saved_at(self):
        """Unix time, or None when the file has none."""
        if self.native:
            return self.data['meta']['saved_at'] or None
        year, month, *rest = self.data['saved_at']
        return calendar.timegm((1900 + year, month + 1, *rest, 0, 0, 0)) if any(self.data['saved_at']) else None

    def config(self) -> dict:
        """Settings with a known meaning, under the FFSeraph names."""
        if self.native:
            return dict(self.data['pers']['config'])
        return {name: int(bool(self.data['config'][key])) if name == 'fixed_screen' else self.data['config'][key]
                for name, key in ANDROID_CONFIG.items()}

    # --------------------------------------------------------------- edits ---
    def change(self, action, *args) -> list:
        """One named edit outside the characters; see :func:`model.edit_native` for the names."""
        if self.locked:
            raise SaveEditError('A suspended session cannot be edited. Make it an ordinary save first.')
        if self.native:
            notes = model.edit_native(self.file, action, *args)
            self.reload()
            return notes or []
        data = self.file.decode(self.slot)
        getattr(self, '_android_' + action)(data, *args)
        self._publish(data)
        return []

    def share(self, bag, kind, numbers, known) -> list:
        """Teach or remove abilities or spells in the shared table of a bag."""
        if self.locked:
            raise SaveEditError('A suspended session cannot be edited. Make it an ordinary save first.')
        data = FS.decode(self.file.data) if self.native else self.file.decode(self.slot)
        if self.native:
            table = model.third_bag(data) if bag == 2 else data['pers']
            key = {'ability': 'abilities', 'magic': 'magic'}[kind] if bag == 2 else {
                'ability': 'shared_abilities', 'magic': 'shared_magic'}[kind]
            holder, at = (table, key) if bag == 2 else (table[key], bag)
        else:
            holder, at = data['bags'][bag], kind + '_learned'
        raw = bytearray.fromhex(holder[at])
        for number in numbers:
            integer(number, 0, 8 * len(raw) - 1)
            raw[number >> 3] = raw[number >> 3] | 1 << (number & 7) if known else raw[number >> 3] & ~(1 << (number & 7))
        holder[at] = raw.hex()
        notes = model.publish(self.file, data) if self.native else self._publish(data)
        if self.native:
            self.reload()
        return (notes or []) + self._refresh_all(bag)

    def _refresh_all(self, bag) -> list:
        """What everybody knows changes the commands and castable spells of every party member."""
        if not self.native or self.rules is None or bag != self.bag_in_use:
            return []
        data = FS.decode(self.file.data)
        held = {m['id'] for m in data['members']}
        self.rules.refresh(data, [i for i in dict.fromkeys(data['party']['groups'][data['party']['active']]) if i in held])
        notes = model.publish(self.file, data)
        self.reload()
        return notes

    def set_recollect(self, index, value) -> list:
        notes = self.change('recollect', index, value)
        return notes + self._refresh_all(self.bag_in_use)

    def replace(self, data) -> list:
        """Store a whole edited :attr:`data`, checked by the format."""
        if self.locked:
            raise SaveEditError('A suspended session cannot be edited. Make it an ordinary save first.')
        self.file.encode(self.slot, data)
        self.reload()
        return []

    def make_ordinary(self) -> None:
        model.to_ordinary(self.file)
        self.reload()

    def _publish(self, data, base=None):
        """Store an Android slot; ``base`` replaces the record that the view is written over."""
        if base is not None:
            raw = self.file.raw_slot(self.slot)
            raw[:AS.SAVE_SIZE] = base
            at = AS.slot_offset(self.slot)
            keep = bytes(self.file.data)
            self.file.data[at:at + len(raw)] = raw
            try:
                self.file.encode(self.slot, data)
            except SaveEditError:
                self.file.data[:] = keep
                raise
        else:
            self.file.encode(self.slot, data)
        self.reload()

    # ------------------------------------------------- the original save.bin ---
    def _android_party(self, data, group, index, selected):
        roster = data['parties'][group]
        if selected >= 0 and selected not in roster and roster[index] < 0 and sum(m >= 0 for m in roster) >= model.PARTY_SIZE:
            raise SaveEditError('A party can have at most five members')
        model.assign_member(roster, index, selected)
        if group == data['party_side'] and all(m < 0 for m in roster):
            raise SaveEditError('Keep at least one character in the active party')

    def _android_active_party(self, data, selected):
        if all(m < 0 for m in data['parties'][selected]):
            raise SaveEditError('Select a party with at least one character')
        data['party_side'] = selected

    def _android_transfer_party_member(self, data, source, destination, member_id):
        model.transfer_member({'groups': data['parties'], 'active': data['party_side']}, source, destination, member_id)

    def _android_item(self, data, bag, item_id, count, catalog):
        counts, slots = self._android_bag(data, bag)
        model.set_quantity(counts, slots, item_id, count, catalog)
        self._store_android_bag(data, bag, counts, slots)

    def _android_move_item(self, data, bag, item_id, step):
        counts, slots = self._android_bag(data, bag)
        model.move_item(slots, item_id, step)
        self._store_android_bag(data, bag, counts, slots)

    def _android_sort_items(self, data, bag):
        counts, slots = self._android_bag(data, bag)
        model.sort_items(slots)
        self._store_android_bag(data, bag, counts, slots)

    def _android_bag_in_use(self, data, bag):
        data['bag_in_use'] = integer(bag, 0, 2)

    def _android_gil(self, data, index, amount):
        data['gil'][index] = integer(amount, 0, GIL_MAX)

    def _android_learn_job(self, data, job_id, known=True):
        if not known and any(m['job'] == job_id for m in data['members']):
            raise SaveEditError('A character has this job now')
        value = int.from_bytes(bytes.fromhex(data['learned_jobs']), 'little')
        bit = 1 << integer(job_id, 0, 19)
        data['learned_jobs'] = (value | bit if known else value & ~bit).to_bytes(3, 'little').hex()

    def _android_position(self, data, values, catalog, story=None):
        story = data['story_bank'] if story is None else story
        record = model.check_place(catalog, story, values)
        map_id, layer, x, y, direction = values
        integer(x, 0, 255), integer(y, 0, 255)
        data.update(map_id=map_id, map_name_id=record.name_id, field_bytes=[layer, x, y, direction],
                    story_bank=story, story_bank_max=max(story, data['story_bank_max']))

    def _android_story(self, data, kind, bank, page, index, value):
        if (kind, bank) == ('flags', 5):
            data['flag_bank5'] = data['flag_bank5'] & ~(1 << index) | (int(bool(value)) << index)
            return
        words = self._android_words(data, kind, bank, page)
        if kind == 'vars':
            words[index] = integer(value, -2 ** 31, 2 ** 31 - 1)
        else:
            words[index // 32] = words[index // 32] & ~(1 << index % 32) | (int(bool(value)) << index % 32)

    def _android_recollect(self, data, index, value):
        data['memory'][index] = integer(value, 10, 255)

    def _android_play_time(self, data, seconds):
        data['play_ticks_k'] = integer(seconds, 0, 999 * 3600 + 59 * 60)

    def _android_saved_at(self, data, moment):
        t = time.gmtime(integer(moment, 0, 2 ** 33))
        data['saved_at'] = [t.tm_year - 1900 & 255, t.tm_mon - 1, t.tm_mday, t.tm_hour, t.tm_min, t.tm_sec]

    def _android_dungeon(self, data, values, catalog):
        if values is not None:
            map_id, x, y, layer = values
            model.check_place(catalog, data['story_bank'], (map_id, layer, x, y, 0))
        data['dungeon_reset'] = list(values or (-1, 0, 0, 0))

    def _android_config(self, data, key, value):
        data['config'][ANDROID_CONFIG[key]] = integer(value, *FS.CONFIG_BOUNDS[key])
        data['config']['present'] = 1

    def set_play_seconds(self, seconds) -> list:
        seconds = integer(seconds, 0, 999 * 3600 + 59 * 60 + 59)
        return self.change('play_time', seconds * 30 if self.native else seconds)
