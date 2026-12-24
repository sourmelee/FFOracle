"""The game's own rules for changing a character in a save.

A save keeps a character's derived numbers (maximum HP, stats, battle commands, castable spells) next
to what they come from (EXP, job, equipment, abilities).  FFSeraph loads both as they are, so an edit of
the source alone would leave the old numbers behind.  :class:`SaveRules` puts a save into the image
that the ARM-verified models work on and runs the routine that the game runs for the same change:

=================  ==========================================================================
level, EXP         ``SetJobStatus(member, false)`` after writing EXP
job                ``ChangeJob`` (equipment back to the bag) then ``SetJobStatus(member, true)``
equipment          ``MenuClass::IsEquip`` / ``Equip`` / ``UnEquip`` then ``SetMemberEquipStatus``
ability cells      ``SetMemberSlotAbility`` / ``ReleaseMemberSlotAbility`` then ``SetJobStatus``
everything else    the field, then ``SetJobStatus(member, false)``
=================  ==========================================================================

Models: :mod:`ffd.menus.ability`, :mod:`ffd.menus.equip`, :mod:`ffd.battle.derive`,
:mod:`ffd.jobs.passives`.  ``tools/save_rules_check.py`` recomputes every member of real saves and
compares all 0x4c4 bytes with what the engine stored.
"""
from __future__ import annotations

import struct
from functools import cached_property

from ..battle.actor import Item, Magic
from ..formats import android_save as AS
from ..formats.save_edit import SaveEditError
from ..jobs import passives, progression as P
from ..jobs.derive import level_thresholds
from ..menus import ability as A
from ..menus import equip as E
from ..menus import use as U
from ..services.tables import DataContext

LEVEL_MAX = 99
AP_MAX = 9999
STATUS_MASK = 0x20ff


def _section(boot, number):
    start, end = struct.unpack_from('<II', boot, 4 * number)
    return boot[start:end]


def _job_struct(job: P.JobRecord) -> bytes:
    b = bytearray(E.JOB_SIZE)
    b[0x10] = job.side_mask
    b[0x11], b[0x14], b[0x12], b[0x15] = job.gfx
    struct.pack_into('<I', b, 0x18, job.equip_type_mask)
    b[0x1c] = job.equip_class
    b[0x1d:0x24] = bytes(job.growth)
    b[0x24] = job.base_slots
    b[0x25:0x2b] = bytes(job.innate)
    for k, entry in enumerate(job.learn):
        struct.pack_into('<h', b, 0x2c + 2 * k, entry.threshold)
        b[0x54 + k] = entry.kind
        struct.pack_into('<h', b, 0x68 + 2 * k, entry.ident)
    b[0x90], b[0x91] = job.menu_order, job.flags
    return bytes(b)


def _ability_struct(d: P.AbilityDef) -> bytes:
    b = bytearray(E.ABIL_SIZE)
    b[0x10:0x17] = bytes((d.cost, d.stat_mask, d.stat_flat, d.stat_pct, d.category, d.priority, d.command))
    struct.pack_into('<hxxIhh', b, 0x18, d.rank, d.equip_types, d.flags124, d.flags12c)
    b[0x24:0x2b] = bytes((d.flags130, d.mod1[0], d.mod2[0], d.mod1[1], d.mod2[1], d.sort_group, d.sort_flags))
    return bytes(b)


class _Passives:
    """``SetMemberPassiveAbility`` as :func:`ffd.battle.derive.member_equip_status` calls it."""

    def __init__(self, effects):
        self.effects = effects

    def apply(self, member) -> None:
        self.effects.write(member.b)


class SaveWorld(A.AbilityWorld):
    """The models' GameClass image with the retail tables and complete passive abilities."""

    def __init__(self, context: DataContext):
        boot = context.boot
        self.job_records = P.parse_job_records(boot)
        self.ability_defs = P.parse_ability_defs(boot)
        self.command_defs = P.parse_command_defs(boot)
        spells = [bytes(Magic.from_body(row.body).b) for row in context.rows('magic')]
        super().__init__(jobs=b''.join(map(_job_struct, self.job_records)),
                         abilities=b''.join(map(_ability_struct, self.ability_defs)),
                         magic=b''.join(spells), links=_section(boot, 10), levels=_section(boot, 8))
        for row in context.rows('items'):
            if 0 <= row.id < E.ITEM_COUNT:
                at = E.ITEMS + E.ITEM_SIZE * row.id
                self.gc[at:at + E.ITEM_SIZE] = bytes(Item.from_body(row.body).b)
        for offset, count in ((A.JOB_COUNT, len(self.job_records)), (U.ABIL_COUNT, len(self.ability_defs)),
                              (U.MGC_COUNT, len(spells))):
            struct.pack_into('<i', self.gc, offset, count)

    def known_abilities(self, mo):
        return {i for i in range(min(128, len(self.ability_defs))) if self.learned_ability(mo, i)}

    def member_equip_status(self, chara: int) -> None:
        mo, gc = self.m(chara), self.gc
        innate = [struct.unpack_from('<h', gc, mo + A.M_INNATE + 2 * k)[0] for k in range(self.innate_n(mo))]
        cells = [self.cell(mo, k) for k in range(max(0, min(6, self.slots(mo))))]
        items = [self.item_u8(item, 0x19) for part in range(5) if (item := self.slot(chara, part))]
        categories = {self.g8(spell, U.G_CAT) for spell in range(struct.unpack_from('<i', gc, U.MGC_COUNT)[0])
                      if U.is_magic_learn(self, mo, spell)}
        order = passives.candidate_order(innate, cells, items, categories, self.ability_defs, self.command_defs)
        effects = passives.passive_effects(order, self.ability_defs, self.command_defs, self.known_abilities(mo))
        effects.write(gc, mo)           # the stat bonuses are looked up from the selection
        self.passive[chara] = _Passives(effects)
        super().member_equip_status(chara)


class SaveRules:
    """Changes to the characters of one save, on the image of :class:`SaveWorld`.

    The operations below take the image and a member id, raise :class:`SaveEditError` for what the
    game does not allow, and return a list of side effects in words (items that went back to the bag,
    a job that was unlocked).
    """

    def __init__(self, context: DataContext):
        self.context = context
        self._empty = SaveWorld(context)
        self.thresholds = level_thresholds(context.boot)

    # ------------------------------------------------------------ image ---
    def world(self, data) -> SaveWorld:
        """The models' image of a decoded FFSeraph save; :meth:`store` writes it back."""
        w = self.blank()
        gc = w.gc
        for member in data['members']:
            at = w.m(member['id'])
            gc[at:at + E.MEMBER_SIZE] = bytes.fromhex(member['image'])
        bags, pers = data['bags'], data['pers']
        third = data.get('third_bag', {'abilities': '00' * 16, 'magic': '00' * 32})
        for bag in range(3):
            struct.pack_into('<640i', gc, E.BAG_QTY + E.BAG_STRIDE * bag, *bags['counts'][bag])
            struct.pack_into('<640i', gc, E.BAG_LIST + E.BAG_STRIDE * bag, *bags['slots'][bag])
        for bag, (abilities, magic) in enumerate(zip((*pers['shared_abilities'], third['abilities']),
                                                     (*pers['shared_magic'], third['magic']))):
            gc[U.BAG_ABIL + 16 * bag:U.BAG_ABIL + 16 * bag + 16] = bytes.fromhex(abilities)
            gc[U.BAG_MAGIC + 32 * bag:U.BAG_MAGIC + 32 * bag + 32] = bytes.fromhex(magic)
        struct.pack_into('<i', gc, E.BAG_NO, bags['active'])
        gc[A.LEARNED_JOBS:A.LEARNED_JOBS + 3] = (pers['learned_jobs'] & 0xFFFFFF).to_bytes(3, 'little')
        struct.pack_into('<5i', gc, E.RECOLLECT, *pers['recollect'])
        struct.pack_into('<i', gc, E.PARTY_NO, data['party']['active'])
        for side, group in enumerate(data['party']['groups']):
            struct.pack_into('<8i', gc, E.PARTY + 0x20 * side, *group)
        return w

    def android_world(self, record) -> SaveWorld:
        """The image after the original game's own load of an Android slot record.

        ``GetGameData`` / ``ReadMemberData`` (:mod:`ffd.formats.android_save`) with the member setup of
        ``chara_set.dat`` and the ``SetJobStatus`` calls between them.  :meth:`store_android` writes back."""
        w = self.blank()
        gc = w.gc
        for member_id in range(E.MEMBERS):
            mo, template = w.m(member_id), self.templates.get(member_id)
            gc[mo + E.M_INDEX] = member_id
            if template is not None:
                gc[mo + A.M_SIDE], gc[mo + E.M_HAND] = template['f174'] & 255, template['hand'] & 255
            gc[mo + A.M_JOB_ON] = int(member_id < 8)
        record = bytearray(record)
        record[AS.CHECKSUM] = AS.checksum(record)
        size = lambda ability: w.ab8(ability, A.A_COST) if ability < len(w.ability_defs) else 1
        if not AS.get_game_data(gc, record, ability_size=size):
            raise SaveEditError('This slot holds no game')
        for member_id in range(E.MEMBERS):
            at, mo = member_id * AS.MEMBER_REC, w.m(member_id)
            if gc[mo + A.M_JOB] >= len(w.job_records):
                continue
            self.update(w, member_id)                       # the slot count, before the abilities go in
            for k in range(6):
                if ability := record[at + 0x17ab + k]:
                    AS._insert_ability(gc, mo, k, ability, size(ability))
            A.init_member_ability_slot(w, mo, False)
            self.update(w, member_id)
            points = struct.unpack_from('>hh', record, at + 0x1797)
            tops = struct.unpack_from('<2i', gc, mo + A.M_MAXHP)
            struct.pack_into('<2i', gc, mo + A.M_HP, *(min(pair) for pair in zip(points, tops)))
        w.loaded = {i: self.image(w, i) for i in range(E.MEMBERS)}
        return w

    @staticmethod
    def store_android(w: SaveWorld, record: bytearray) -> None:
        """Bytes of the slot record that an edit of the image changed (checksum apart)."""
        for member_id, before in w.loaded.items():
            mo, at = w.m(member_id), member_id * AS.MEMBER_REC
            if w.gc[mo:mo + E.MEMBER_SIZE] == before:
                continue
            new, old = bytearray(record), bytearray(record)
            AS.set_member_data(w.gc, mo, new, at)
            AS.set_member_data(before, 0, old, at)
            for i in range(at + 0x1761, at + 0x1761 + AS.MEMBER_REC):
                if new[i] != old[i]:
                    record[i] = new[i]
        for bag in range(3):
            counts = struct.unpack_from('<640i', w.gc, E.BAG_QTY + E.BAG_STRIDE * bag)
            record[0x21 + 0x780 * bag:0x21 + 0x780 * bag + 640] = bytes(counts)
            struct.pack_into('>640h', record, 0x2a1 + 0x780 * bag,
                             *struct.unpack_from('<640i', w.gc, E.BAG_LIST + E.BAG_STRIDE * bag))
            record[0x16c8 + 32 * bag:0x16e8 + 32 * bag] = w.gc[U.BAG_MAGIC + 32 * bag:U.BAG_MAGIC + 32 * bag + 32]
            record[0x1728 + 16 * bag:0x1738 + 16 * bag] = w.gc[U.BAG_ABIL + 16 * bag:U.BAG_ABIL + 16 * bag + 16]
        record[0x1758:0x175b] = w.gc[A.LEARNED_JOBS:A.LEARNED_JOBS + 3]

    @cached_property
    def templates(self) -> dict:
        from ..characters.parser import parse_chara_set_android
        raw = self.context.assets.get('chara_set.dat')
        return {row['id']: row for row in parse_chara_set_android(raw)} if raw else {}

    def blank(self) -> SaveWorld:
        w = self._empty
        w.loaded = {}
        w.hooks.clear()
        w.passive.clear()
        w.gc[E.MEMBER_BASE:E.MEMBER_BASE + E.MEMBERS * E.MEMBER_SIZE] = bytes(E.MEMBERS * E.MEMBER_SIZE)
        return w

    @staticmethod
    def image(w: SaveWorld, member_id) -> bytes:
        at = w.m(member_id)
        return bytes(w.gc[at:at + E.MEMBER_SIZE])

    @classmethod
    def store(cls, w: SaveWorld, data, member_ids) -> None:
        """Write the members named, the item bags and the learned jobs back into ``data``."""
        for member in data['members']:
            if member['id'] in member_ids:
                member['image'] = cls.image(w, member['id']).hex()
        shared = [(w.gc[U.BAG_ABIL + 16 * bag:U.BAG_ABIL + 16 * bag + 16].hex(),
                   w.gc[U.BAG_MAGIC + 32 * bag:U.BAG_MAGIC + 32 * bag + 32].hex()) for bag in range(3)]
        for bag in (0, 1):
            data['pers']['shared_abilities'][bag], data['pers']['shared_magic'][bag] = shared[bag]
        if 'third_bag' in data:
            data['third_bag']['abilities'], data['third_bag']['magic'] = shared[2]
        for bag in range(3):
            data['bags']['counts'][bag] = list(struct.unpack_from('<640i', w.gc, E.BAG_QTY + E.BAG_STRIDE * bag))
            data['bags']['slots'][bag] = list(struct.unpack_from('<640i', w.gc, E.BAG_LIST + E.BAG_STRIDE * bag))
        data['pers']['learned_jobs'] = int.from_bytes(w.gc[A.LEARNED_JOBS:A.LEARNED_JOBS + 3], 'little')

    def refresh(self, data, member_ids=None) -> None:
        """``SetJobStatus(member, false)``: derived numbers from EXP, job, equipment and abilities."""
        ids = [m['id'] for m in data['members']] if member_ids is None else list(member_ids)
        w = self.world(data)
        for member_id in ids:
            self.update(w, member_id)
        self.store(w, data, ids)

    @staticmethod
    def update(w: SaveWorld, member_id) -> None:
        A.set_job_status(w, w.m(member_id), False)

    # ---------------------------------------------------------- helpers ---
    def item_name(self, item) -> str:
        rows = self.context.rows('items')
        return (rows[item].name if 0 <= item < len(rows) else '') or f'Item {item}'

    def ability_name(self, ability) -> str:
        rows = self.context.rows('abilities')
        return (rows[ability].name if 0 <= ability < len(rows) else '') or f'Ability {ability}'

    def _ability(self, w, ability) -> P.AbilityDef:
        if not 1 <= ability < min(128, len(w.ability_defs)):
            raise SaveEditError(f'Ability {ability} is not in the game data')
        return w.ability_defs[ability]

    def _illegal_to_bag(self, w, member_id) -> list:
        """Equipment that the job and abilities no longer allow goes back to the bag."""
        notes, changed = [], True
        while changed:
            changed = False
            for part in range(5):
                item = w.slot(member_id, part)
                if item <= 0 or w.locked(member_id, part):
                    continue
                w.set_slot(member_id, part, 0)
                fits = E.is_equip(w, item, part, member_id)
                w.set_slot(member_id, part, item)
                if not fits:
                    if not E.unequip(w, part, member_id):
                        raise SaveEditError(f'The bag cannot take another {self.item_name(item)}')
                    notes.append(f'{self.item_name(item)} went back to the bag')
                    self.update(w, member_id)
                    changed = True
        return notes

    def jobs_for(self, w, member_id) -> list:
        """Job ids this member can have: the current one and, with job levels, those of the member's side."""
        mo = w.m(member_id)
        if not w.gc[mo + A.M_JOB_ON] & 1 or member_id > 7:
            return [w.gc[mo + A.M_JOB]]
        side = w.gc[mo + A.M_SIDE]
        return [job.id for job in w.job_records
                if job.id == w.gc[mo + A.M_JOB] or
                1 <= job.id < 20 and job.name and (job.id == 1 or job.ap_enabled) and job.side_mask & side]

    # ------------------------------------------------------- operations ---
    def set_name(self, w, member_id, name) -> list:
        raw = str(name).encode('utf-8')
        if not 0 < len(raw) <= 47 or b'\0' in raw:
            raise SaveEditError('Names must use 1 to 47 UTF-8 bytes')
        w.gc[w.m(member_id):w.m(member_id) + 0x30] = raw.ljust(0x30, b'\0')
        return []

    def set_points(self, w, member_id, field, points) -> list:
        """Current HP or MP; 0 HP is KO, and more than 0 lifts it."""
        mo = w.m(member_id)
        at, top = {'hp': (A.M_HP, A.M_MAXHP), 'mp': (A.M_MP, A.M_MAXMP)}[field]
        struct.pack_into('<i', w.gc, mo + at, integer(points, 0, struct.unpack_from('<i', w.gc, mo + top)[0]))
        if field == 'hp':
            w.gc[mo + 0x120] = w.gc[mo + 0x120] & ~0x80 | (0 if int(points) else 0x80)
        return []

    def set_status(self, w, member_id, status) -> list:
        """The status word; KO and 0 HP go together."""
        mo = w.m(member_id)
        old, hp = struct.unpack_from('<I', w.gc, mo + 0x120)[0], struct.unpack_from('<i', w.gc, mo + A.M_HP)[0]
        status = integer(status, 0, 0xFFFFFFFF)
        if (status ^ old) & ~STATUS_MASK:
            raise SaveEditError('Only statuses that last after a battle can be set')
        struct.pack_into('<I', w.gc, mo + 0x120, status)
        if status & 0x80 and hp:
            struct.pack_into('<i', w.gc, mo + A.M_HP, 0)
            return ['HP is now 0']
        if not status & 0x80 and not hp:
            struct.pack_into('<i', w.gc, mo + A.M_HP, 1)
            return ['HP is now 1']
        return []

    def set_row(self, w, member_id, row) -> list:
        at = w.m(member_id) + A.M_ROW
        w.gc[at] = w.gc[at] & ~1 | integer(row, 0, 1)
        return []

    def set_job_points(self, w, member_id, points) -> list:
        mo = w.m(member_id)
        if not w.gc[mo + A.M_JOB_ON] & 1:
            raise SaveEditError('This character has no job levels')
        w.gc[mo + A.M_JOB_PTS] = integer(points, 0, 255)
        return []

    def restore(self, w, member_id) -> list:
        """Full HP and MP, no status."""
        mo = w.m(member_id)
        struct.pack_into('<2i', w.gc, mo + A.M_HP, *struct.unpack_from('<2i', w.gc, mo + A.M_MAXHP))
        status = struct.unpack_from('<I', w.gc, mo + 0x120)[0]
        struct.pack_into('<I', w.gc, mo + 0x120, status & ~STATUS_MASK)
        return []

    def set_exp(self, w, member_id, exp) -> list:
        struct.pack_into('<i', w.gc, w.m(member_id) + A.M_EXP, integer(exp, 0, self.thresholds[98]))
        self.update(w, member_id)
        return []

    def set_level(self, w, member_id, level) -> list:
        """The level's own EXP threshold, as ``SetLV`` does."""
        return self.set_exp(w, member_id, self.thresholds[integer(level, 1, LEVEL_MAX) - 1])

    def set_job(self, w, member_id, job) -> list:
        mo = w.m(member_id)
        if job not in self.jobs_for(w, member_id):
            raise SaveEditError('This character cannot have that job')
        if job == w.gc[mo + A.M_JOB]:
            return []
        for part in range(5):
            item = w.slot(member_id, part)
            if item > 0 and w.count(item) > 98:
                raise SaveEditError(f'The bag cannot take another {self.item_name(item)}')
        notes = [f'{self.item_name(w.slot(member_id, part))} went back to the bag'
                 for part in range(5) if w.slot(member_id, part) > 0]
        if not A.is_learn_job(w, job):
            w.gc[A.LEARNED_JOBS + (job >> 3)] |= 1 << (job & 7)
            notes.append('The job was unlocked')
        # An empty slot would add one item 0 to the bag, as in the original; the bag stays clean here.
        nothing = w.count(0), [w.bag_slot(k) for k in range(E.BAG_SLOTS)]
        occupied = {w.slot(member_id, part) for part in range(5)} - {0}
        A.change_job(w, mo, job)
        w.set_count(0, nothing[0])
        if not occupied:
            for k, item in enumerate(nothing[1]):
                w.set_bag_slot(k, item)
        return notes

    def set_job_level(self, w, member_id, job, level) -> list:
        """A level brings what the levels up to it teach; the cap follows when it is lower."""
        mo = w.m(member_id)
        level = integer(level, 0, A.JOB_LV_MAX)
        w.gc[mo + A.M_JOB_LV + job] = level
        notes = []
        if w.gc[mo + A.M_JOB_CAP + job] < level:
            w.gc[mo + A.M_JOB_CAP + job] = level
            notes.append(f'The level cap is now {level}')
        self._clip_ap(w, mo, job)
        if level and A.is_learn_job(w, job):
            before = w.known_abilities(mo)
            cells = w.gc[mo + A.M_CELLS:mo + A.M_CELLS + 12]
            A.set_job_status(w, mo, True)
            w.gc[mo + A.M_CELLS:mo + A.M_CELLS + 12] = cells
            count = len(w.known_abilities(mo) - before)
            if count:
                notes.append(f'{count} new abilit{"y" if count == 1 else "ies"} learned')
        self.update(w, member_id)
        return notes + self._fit_cells(w, member_id)

    def set_job_cap(self, w, member_id, job, cap) -> list:
        mo = w.m(member_id)
        level = w.gc[mo + A.M_JOB_LV + job]
        w.gc[mo + A.M_JOB_CAP + job] = integer(cap, level, A.JOB_LV_MAX)
        return []

    def ap_limit(self, w, member_id, job) -> int:
        """AP kept toward the next level: below its price."""
        level = w.gc[w.m(member_id) + A.M_JOB_LV + job]
        return max(0, min(AP_MAX, w.job_records[job].learn[level].threshold - 1)) if level < A.JOB_LV_MAX else 0

    def _clip_ap(self, w, mo, job):
        at = mo + 0xec + 2 * job
        limit = self.ap_limit(w, w.chara_at(mo), job)
        struct.pack_into('<h', w.gc, at, max(0, min(limit, struct.unpack_from('<h', w.gc, at)[0])))

    def set_job_ap(self, w, member_id, job, ap) -> list:
        limit = self.ap_limit(w, member_id, job)
        struct.pack_into('<h', w.gc, w.m(member_id) + 0xec + 2 * job, integer(ap, 0, limit))
        return []

    def set_bonus(self, w, member_id, index, value) -> list:
        """Permanent bonuses: 0 maximum HP, 1 maximum MP, 2..6 the five stats."""
        offsets = (A.M_BONUS_HP, A.M_BONUS_MP, *(A.M_BONUS_STAT + 2 * k for k in range(5)))
        limit = (9999, 999, 255, 255, 255, 255, 255)[index]
        struct.pack_into('<h', w.gc, w.m(member_id) + offsets[index], integer(value, 0, limit))
        self.update(w, member_id)
        return []

    def equippable(self, w, member_id, part) -> list:
        """Item ids that may go in the slot now, in or out of the bag."""
        old = w.slot(member_id, part)
        w.set_slot(member_id, part, 0)
        ids = [item for item in range(1, E.ITEM_COUNT) if w.itype(item) and E.is_equip(w, item, part, member_id)
               and self.context.rows('items')[item].name]
        w.set_slot(member_id, part, old)
        return ids

    def set_equipment(self, w, member_id, part, item) -> list:
        """The old item goes to the bag; the new one comes from it, or is new when the bag has none."""
        old = w.slot(member_id, part)
        if item == old:
            return []
        if w.locked(member_id, part):
            raise SaveEditError('The story locks this slot')
        notes = []
        if old > 0:
            if not E.unequip(w, part, member_id):
                raise SaveEditError(f'The bag cannot take another {self.item_name(old)}')
            notes.append(f'{self.item_name(old)} went back to the bag')
        self.update(w, member_id)
        if item:
            if not E.is_equip(w, item, part, member_id):
                raise SaveEditError(f'{self.item_name(item)} does not fit in this slot')
            other = w.slot(member_id, 1 - part) if part < 2 else 0
            notes.append(f'{self.item_name(item)} came from the bag' if w.count(item) else
                         f'{self.item_name(item)} was added')
            if not w.count(item):
                w.add_item(item, 1)
            if not E.equip(w, item, part, member_id):
                raise SaveEditError(f'{self.item_name(item)} cannot be equipped')
            if other and not w.slot(member_id, 1 - part):
                notes.append(f'{self.item_name(other)} went back to the bag')
        self.update(w, member_id)
        return notes

    def equip_best(self, w, member_id) -> list:
        """*Optimal* of the Equip screen: the best items from the bag."""
        E.set_equip_strong(w, member_id)
        self.update(w, member_id)
        return []

    def set_lock(self, w, member_id, part, locked) -> list:
        at = w.m(member_id) + E.M_LOCK
        w.gc[at] = w.gc[at] | 1 << part if locked else w.gc[at] & ~(1 << part)
        return []

    def equipped_abilities(self, w, member_id) -> list:
        """[(cell, ability id, cells it takes)] of the abilities in place."""
        mo = w.m(member_id)
        return [(k, ability, max(1, w.ab8(ability, A.A_COST))) for k in range(max(0, min(6, w.slots(mo))))
                if (ability := w.cell(mo, k)) > 0]

    def abilities_for(self, w, member_id) -> list:
        """Ability ids the Ability screen offers this member."""
        return P.selectable_abilities(w.ability_defs, w.known_abilities(w.m(member_id)))

    def set_ability(self, w, member_id, cell, ability) -> list:
        """Equip an ability at a cell (0 = remove what is there); it must be learned."""
        mo = w.m(member_id)
        before = {held for _cell, held, _cost in self.equipped_abilities(w, member_id)}
        if not 0 <= cell < w.slots(mo):
            raise SaveEditError('This character has no such ability slot')
        if ability:
            cost = self._ability(w, ability).cost
            if ability not in self.abilities_for(w, member_id):
                raise SaveEditError(f'{self.ability_name(ability)} is not learned, or cannot be equipped')
            if any(other == ability and at != cell for at, other, _cost in self.equipped_abilities(w, member_id)):
                raise SaveEditError('This ability is already equipped')
            target = cell if A.is_set_member_slot_ability(w, mo, cell, ability) else \
                A.is_set_member_slot_ability_to_upper(w, mo, cell, ability)
            if target < 0 or not A.set_member_slot_ability(w, mo, target, ability):
                raise SaveEditError(f'It needs {cost} free slots in a row')
        else:
            A.release_member_slot_ability(w, mo, cell)
        after = {held for _cell, held, _cost in self.equipped_abilities(w, member_id)}
        self.update(w, member_id)
        gone = [f'{self.ability_name(held)} was taken off' for held in sorted(before - after)]
        return (gone if ability else []) + self._illegal_to_bag(w, member_id)

    def _fit_cells(self, w, member_id) -> list:
        """Abilities past the slot count, or no longer learned, are taken off."""
        mo, notes = w.m(member_id), []
        offered = set(self.abilities_for(w, member_id))
        for k in range(6):
            ability = w.cell(mo, k)
            if ability > 0 and (ability not in offered or k + w.ab8(ability, A.A_COST) > w.slots(mo)):
                run = max(1, w.ab8(ability, A.A_COST))
                for i in range(k, min(6, k + run)):
                    if i == k or w.cell(mo, i) < 0:
                        w.set_cell(mo, i, 0)
                notes.append(f'{self.ability_name(ability)} was taken off')
        if notes:
            self.update(w, member_id)
        return notes + self._illegal_to_bag(w, member_id)

    def learn(self, w, member_id, kind, numbers, known) -> list:
        """Personal knowledge: ids of kind ``ability`` (0..127) or ``magic`` (0..255)."""
        base, limit = {'ability': (U.M_ABIL_BITS, 128), 'magic': (U.M_MAGIC_BITS, 256)}[kind]
        for number in numbers:
            self._bit(w, w.m(member_id) + base, integer(number, 0, limit - 1), known)
        self.update(w, member_id)
        return self._fit_cells(w, member_id) if kind == 'ability' and not known else []

    @staticmethod
    def _bit(w, base, number, on):
        at, bit = base + (number >> 3), 1 << (number & 7)
        w.gc[at] = w.gc[at] | bit if on else w.gc[at] & ~bit


def integer(value, low, high):
    try:
        result = int(value)
    except (TypeError, ValueError) as exc:
        raise SaveEditError('Enter a whole number') from exc
    if not low <= result <= high:
        raise SaveEditError(f'Enter a number from {low:,} to {high:,}')
    return result
