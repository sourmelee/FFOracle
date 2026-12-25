"""Compound save edits backed by the game data and checked on a working copy."""
from dataclasses import dataclass

from ..formats import ffseraph_save as FS
from ..formats.save_edit import SaveEditError
from ..jobs.progression import JOB_LEVEL_MAX, member_progress_from_bytes, raise_job_cap, write_member_progress
from .rules import integer

DIRECTIONS = ('North', 'South', 'West', 'East', 'Northwest', 'Southwest', 'Northeast', 'Southeast')
EQUIPMENT = ('Right hand', 'Left hand', 'Head', 'Body', 'Accessory')
FACING = (0, 1, 2, 3, 0, 1, 0, 1)
STORY_BANKS = {
    'flags': ((1, 6, 512), (2, 0, 96), (3, 6, 512), (4, 6, 32), (5, 0, 32)),
    'vars': ((1, 6, 80), (3, 0, 24), (4, 6, 8)),
}
CONFIG_BOUNDS = FS.CONFIG_BOUNDS
NO_BOOSTS, BOOST_RATES = FS.NO_BOOSTS, FS.BOOST_RATES
PARTY_SIZE = 5


def bits(value):
    if isinstance(value, dict):
        value = value['hex']
    if isinstance(value, str):
        value = int.from_bytes(bytes.fromhex(value), 'little')
    return {i for i in range(value.bit_length()) if value & (1 << i)}


def member_name(member_id, members):
    if member_id == -1:
        return 'Empty'
    name = members.get(member_id, {}).get('name')
    return f'{name}  [#{member_id}]' if isinstance(name, str) and name else f'Character #{member_id}'


def members(data, native):
    if native:
        return {m['id']: m['fields'] for m in data['members']}
    return dict(enumerate(data['members']))


def get_value(data, path):
    for part in path:
        data = data[part]
    return data


def put_value(data, path, value):
    get_value(data, path[:-1])[path[-1]] = value


@dataclass(frozen=True)
class Control:
    label: str
    value: object
    choices: tuple = ()  # (value, display label)
    bounds: tuple | None = None

    def read(self, text):
        if self.choices:
            for value, label in self.choices:
                if label == text:
                    return value
            raise SaveEditError(f'Select {self.label.lower()} from the list')
        return integer(text, *self.bounds) if self.bounds is not None else text


def update_leader(data):
    party = data['party']
    idx = next((i for i in party['groups'][party['active']] if i >= 0), -1)
    data['meta']['leader'] = data['names'][idx] if 0 <= idx < len(data['names']) else ''


def assign_member(group, index, member_id):
    if member_id >= 0 and member_id in group:
        other = group.index(member_id)
        group[other] = group[index]
    group[index] = member_id


def transfer_member(party, source, destination, member_id):
    source = integer(source, 0, 2)
    destination = integer(destination, 0, 2)
    group, target = party['groups'][source], party['groups'][destination]
    if source == destination or member_id < 0 or member_id not in group:
        raise SaveEditError('Select a member and a different party')
    if member_id in target:
        raise SaveEditError('That member is already in the destination party')
    if sum(member >= 0 for member in target) >= 5:
        raise SaveEditError('The destination party already has five members')
    if source == party['active'] and sum(member >= 0 for member in group) == 1:
        raise SaveEditError('Keep at least one member in the active party')
    group[group.index(member_id)] = -1
    target[target.index(-1)] = member_id


def cap_raise_limit(job, member, learned_jobs):
    if (job is None or not member.job_system or not job.ap_enabled or
            not (job.side_mask & member.side_mask) or not (learned_jobs & (1 << job.id)) or
            not 0 <= member.job_levels[job.id] <= member.job_caps[job.id] <= JOB_LEVEL_MAX or
            not 0 <= member.jp <= 255):
        return 0
    return min(member.jp, JOB_LEVEL_MAX - member.job_caps[job.id])


def set_quantity(counts, slots, item_id, count, catalog):
    """One item of a bag, as 640 quantities by item ID and 640 slots; 0 removes it."""
    count = integer(count, 0, 99)
    if count and not counts[item_id]:
        record = catalog.records('items').get(item_id)
        if not record or not record.name or record.get('item_type') in (None, 25) or item_id == 0:
            raise SaveEditError('Select an item that can be carried in the bag')
        if item_id not in slots:
            free = next((k for k, held in enumerate(slots) if held <= 0), None)
            if free is None:
                raise SaveEditError('This bag has no free item slot')
            slots[free] = item_id
    elif not count and item_id != 0:
        slots[:] = [0 if item == item_id else item for item in slots]
    counts[item_id] = count


def set_inventory(data, bag, item_id, count, catalog):
    set_quantity(data['bags']['counts'][bag], data['bags']['slots'][bag], item_id, count, catalog)


def move_item(slots, item_id, step):
    """Swap an item with the next one up (-1) or down (1) in the bag's order."""
    filled = [k for k, item in enumerate(slots) if item > 0]
    at = next((n for n, k in enumerate(filled) if slots[k] == item_id), None)
    if at is None or not 0 <= at + step < len(filled):
        return
    a, b = filled[at], filled[at + step]
    slots[a], slots[b] = slots[b], slots[a]


def sort_items(slots):
    held = sorted(item for item in slots if item > 0)
    slots[:] = held + [0] * (len(slots) - len(held))


def check_place(catalog, bank, values):
    """The map record of a possible place: ``values`` = map, layer, x, y, direction."""
    map_id, layer, x, y, direction = (int(value) for value in values)
    record = catalog.map_record(map_id, bank) if bank else catalog.map_record(map_id)
    if not record or not record.retail_range:
        raise SaveEditError('Select a map in the game data')
    integer(layer, 0, min(record.layers, 16) - 1)
    integer(x, 0, min(record.width, 1024) - 1)
    integer(y, 0, min(record.height, 1024) - 1)
    integer(direction, 0, len(FACING) - 1)
    return record


def relocate(data, values, catalog, story=None):
    """Move the party, also to a map of another chapter (``story``).

    A chapter change does what the game does then (FFSeraph ``loadStoryData``): the chapter's
    dialogue bank and event page, and flag 0 of every page of bank 1 cleared.  The transition
    that a recovery save waits for belongs to the old place and is dropped."""
    bank, meta = data['bank'], data['meta']
    story = bank['story'] if story is None else story
    record = check_place(catalog, story, values)
    if story != bank['story'] or meta['map'] != values[0]:
        meta['map_name_id'] = record.name_id
    if story != bank['story']:
        if story not in catalog.scenarios:
            raise SaveEditError('Select a chapter in the game data')
        bank['story'] = bank['message_bank'] = story
        bank['base_page'] = bank['page'] = catalog.scenarios[story]['bytes'][0]
        for flags in bank['flags1']:
            flags[0] &= ~1
    data.pop('map_entry', None)
    meta.update(zip(FS.POSITION_FIELDS, (*values, FACING[values[4]])))


def story_path(kind, bank, page):
    key = f'{kind}{bank}'
    return (key, page) if any(number == bank and pages for number, pages, _ in STORY_BANKS[kind]) else (key,)


def story_entries(book, kind, bank, page):
    values = get_value(book, story_path(kind, bank, page))
    if kind == 'vars':
        return values
    words = values if isinstance(values, list) else (values,)
    return [int(bool(word & (1 << i))) for word in words for i in range(32)]


def story_edit(data, kind, bank, page, index, value):
    book = data['bank']
    path = story_path(kind, bank, page)
    if kind == 'flags':
        if isinstance(get_value(book, path), list):
            path += (index // 32,)
        bit = 1 << (index % 32)
        word = get_value(book, path)
        put_value(book, path, (word | bit) if value else (word & ~bit))
    else:
        put_value(book, (*path, index), value)


def edit_native(file, action, *args):
    """Apply one named command and publish only after format validation."""
    data = FS.decode(file.data)
    if 'session' in data:
        raise SaveEditError('Suspended sessions are read-only; changing the anchor invalidates their verified continuation')
    if action == 'party':
        group, index, selected = args
        if selected >= 0 and not any(m['id'] == selected for m in data['members']):
            raise SaveEditError('The character is missing from this save')
        roster = data['party']['groups'][group]
        if selected >= 0 and selected not in roster and roster[index] < 0 and sum(m >= 0 for m in roster) >= 5:
            raise SaveEditError('A party can have at most five members')
        assign_member(roster, index, selected)
        if group == data['party']['active'] and all(m < 0 for m in roster):
            raise SaveEditError('Keep at least one character in the active party')
        update_leader(data)
    elif action == 'transfer_party_member':
        source, destination, member_id = args
        if not any(member['id'] == member_id for member in data['members']):
            raise SaveEditError('The character is missing from this save')
        transfer_member(data['party'], source, destination, member_id)
        update_leader(data)
    elif action == 'active_party':
        selected, = args
        if all(m < 0 for m in data['party']['groups'][selected]):
            raise SaveEditError('Select a party with at least one character')
        data['party']['active'] = selected
        update_leader(data)
    elif action == 'character':
        member_id, field, value = args
        record = next(m for m in data['members'] if m['id'] == member_id)
        fields = FS.member_fields(record)
        image = bytearray.fromhex(record['image'])
        if field == 'name':
            raw = value.encode('utf-8')
            if not 0 < len(raw) <= FS.NAME_MAX or b'\0' in raw:
                raise SaveEditError('Names must use 1 to 47 UTF-8 bytes')
            image[:0x30] = raw.ljust(0x30, b'\0')
            data['names'][member_id] = value
            update_leader(data)
        elif field == 'row':
            image[0x134] = (image[0x134] & ~1) | integer(value, 0, 1)
        elif field in ('hp', 'mp'):
            points = integer(value, 0, fields['max_' + field])
            FS.set_member_points(image, field, points)
        elif field == 'jp' and fields['job_system']:
            image[0xc0] = integer(value, 0, 255)
        elif field == 'status':
            hp = fields['hp']
            FS.set_member_points(image, 'hp', 0 if value & 0x80 else hp or 1)
            status = image[0x120] | image[0x121] << 8
            image[0x120:0x122] = (status & ~FS.STATUS_MASK | integer(value, 0, 0xffff) & FS.STATUS_MASK).to_bytes(2, 'little')
        else:
            raise SaveEditError('That character field is read-only')
        record['image'] = image.hex()
    elif action == 'learn_job':
        job_id, known = (*args, True)[:2]
        bit = 1 << integer(job_id, 0, 19)
        if not known and any(FS.member_fields(m)['job'] == job_id for m in data['members']):
            raise SaveEditError('A character has this job now')
        data['pers']['learned_jobs'] = data['pers']['learned_jobs'] | bit if known else data['pers']['learned_jobs'] & ~bit
    elif action == 'raise_job_cap':
        member_id, job_id, steps, catalog = args
        job = catalog.job_progression.get(integer(job_id, 1, 19))
        record = next((m for m in data['members'] if m['id'] == member_id), None)
        if record is None:
            raise SaveEditError('The character is missing from this save')
        image = bytearray.fromhex(record['image'])
        member = member_progress_from_bytes(image)
        limit = cap_raise_limit(job, member, data['pers']['learned_jobs'])
        if not limit:
            raise SaveEditError('This character cannot raise that job cap')
        steps = integer(steps, 1, limit)
        for _ in range(steps):
            raise_job_cap(job, member, job_id)
        write_member_progress(image, member)
        record['image'] = image.hex()
    elif action == 'item':
        set_inventory(data, *args)
    elif action == 'move_item':
        bag, item_id, step = args
        move_item(data['bags']['slots'][bag], item_id, step)
    elif action == 'sort_items':
        sort_items(data['bags']['slots'][args[0]])
    elif action == 'bag_in_use':
        # The game's bag selector picks the items, the gil and the shared knowledge together.
        bag = integer(args[0], 0, 2)
        if bag == 2:
            third_bag(data)
        data['bags']['active'] = data['gil']['side'] = data['pers']['bag_side'] = bag
    elif action == 'position':
        relocate(data, *args)
    elif action == 'story':
        story_edit(data, *args)
    elif action == 'config':
        key, value = args
        data['pers']['config'][key] = integer(value, *CONFIG_BOUNDS[key])
    elif action in ('gil', 'rate'):
        index, amount = args
        if action == 'gil':
            amount = integer(amount, 0, 99999999)
            if index == 2:
                third_bag(data)['wallet'] = amount
            else:
                data['gil']['wallets'][index] = amount
        else:
            data['pers']['rates'][index] = integer(amount, 0, 100000)
    elif action == 'recollect':
        index, amount = args
        data['pers']['recollect'][index] = integer(amount, 10, 255)
    elif action == 'page':
        data['bank']['page'] = integer(args[0], 0, 5)
    elif action == 'language':
        data['bank']['language'] = integer(args[0], 0, 5)
    elif action == 'assist':
        data['assists'][args[0]] = integer(args[1], 0, 2)
    elif action == 'boost':
        key, value = args
        boosts = {**NO_BOOSTS, **data.get('boosts', {}), key: integer(value, 0, 10000 if key in BOOST_RATES else 1)}
        data.pop('boosts', None)
        if boosts != NO_BOOSTS:         # FFSeraph writes them only while one is set
            data['boosts'] = boosts
    elif action == 'play_time':
        data['meta']['frames'] = integer(args[0], 0, 0x7fffffff)
    elif action == 'saved_at':
        data['meta']['saved_at'] = integer(args[0], 0, 2 ** 40)
    elif action == 'dungeon':
        set_dungeon(data, *args)
    else:
        raise ValueError(f'Unknown save edit {action}')
    return publish(file, data)


def third_bag(data):
    return data.setdefault('third_bag', {'wallet': 0, 'abilities': '00' * 16, 'magic': '00' * 32})


def set_dungeon(data, values, catalog):
    """Where leaving a dungeon by spell or item leads: (map, x, y, layer), or None."""
    if values is not None:
        map_id, x, y, layer = (int(value) for value in values)
        check_place(catalog, data['bank']['story'], (map_id, layer, x, y, 0))
        values = [map_id, x, y, layer]
    data['world']['dungeon'] = data['world']['dungeon_raw'] = values or [-1, 0, 0, 0]


def publish(file, data):
    """Check an edited save and make it the file's content; returns side effects in words."""
    FS.check_state(data)
    old = FS.decode(file.data)
    notes = []
    if 'map_entry' in old and 'map_entry' not in data:
        notes.append('This is now an ordinary save at the new place')
    if FS.release_resume(data, old):
        notes.append('People on the map start at their usual places')
    data['_order'] = [chunk for chunk in data['_order'] if chunk != 'MOVE' or 'map_entry' in data]
    file.data = FS.encode(data)
    return notes


def to_ordinary(file):
    """Keep the ordinary save inside a suspended session, a recovery save or a Quick Save."""
    data = FS.decode(file.data)
    for key, chunk in (('session', 'SUSP'), ('map_entry', 'MOVE'), ('field_resume', 'ACTR')):
        if data.pop(key, None) is not None:
            data['_order'].remove(chunk)
    file.data = FS.encode(data)
