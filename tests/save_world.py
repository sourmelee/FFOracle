"""A tiny invented game table for the Save Editor tests: no retail data."""
import struct
from types import SimpleNamespace

from ffd.formats import ffseraph_save as F
from ffd.saves_view.catalog import MapRecord, SaveCatalog

SWORD, HELM, POTION, HEAVY, KEY = 1, 2, 3, 4, 5
ATTACK, STRONG, MAGIC = 1, 3, 4
FIRE, CURE = 1, 2
FREE, FIGHTER, MAGE = 1, 2, 3


def _records(rows, size):
    out = struct.pack('>H', len(rows))
    for name, body in rows:
        out += bytes([len(name)]) + name.encode() + b'\0' + bytes(body).ljust(size, b'\0')
    return out


def _item(kind, power=0):
    body = bytearray(54)
    body[0], body[32] = kind, power
    return body


def _ability(cost, category=0, command=0, stat=0, percent=0):
    body = bytearray(24)
    body[0], body[1], body[3], body[4], body[5], body[6] = cost, stat, percent, category, 1, command
    return body


def _job(types, innate=0, learn=(), slots=2, flags=1):
    body = bytearray(126)
    body[0] = 3
    struct.pack_into('>I', body, 5, sum(1 << kind - 1 for kind in types))
    body[9:16] = bytes([100] * 7)
    body[17], body[18], body[125] = slots, innate, flags
    for level in range(20):
        kind, number = learn[level] if level < len(learn) else (0, 0)
        struct.pack_into('>hBh', body, 24 + 5 * level, 10 * (level + 1), kind, number)
    return body


def boot() -> bytes:
    levels = struct.pack('>H', 99) + b''.join(struct.pack('>HHBi', 20 * (k + 1), 5 * (k + 1), k // 4, 10 * k * k) for k in range(99))
    sections = {
        2: _records([('None', b''), ('Fire', [2, 1]), ('Cure', [1, 1])], 54),
        3: _records([('None', b''), ('Attack', _ability(1, command=1)), ('Item', _ability(1, command=1)),
                     ('Strong', _ability(1, stat=1, percent=50)), ('Black Magic', _ability(2, 2, 2))], 24),
        4: _records([('None', b''), ('Attack', b''), ('Black Magic', b'')], 25),
        5: _records([('None', b''), ('Sword', _item(1, 10)), ('Helm', _item(17, 3)), ('Potion', _item(24)),
                     ('Heavy Axe', _item(3, 30)), ('Old Key', _item(25))], 54),
        6: _records([('Debug', b''), ('Free', _job((1, 17), slots=3, flags=0)),
                     ('Fighter', _job((1, 3, 17), ATTACK, [(1, STRONG), (3, 1)])),
                     ('Mage', _job((17,), ATTACK, [(1, MAGIC), (2, FIRE)]))], 126),
        8: levels, 10: b'\0\0'}
    toc, body = [], b''
    for number in range(18):
        toc.append(18 * 4 + len(body))
        body += sections.get(number, b'')
    return struct.pack('<18I', *toc) + body


class Assets:
    """The files of an :class:`~ffd.services.assets.AssetSource`."""
    data = None

    def __init__(self, files=None):
        self.files = {'boot_data.dat': boot(), **(files or {})}

    def get(self, name):
        return self.files.get(name)

    def image(self, _stem):
        return None


class Catalog(SaveCatalog):
    """Two chapters with one map each, without map files."""
    MAPS = {0: {1: MapRecord(1, 5, 100, 90, 2, (0, 6, 7, 1), True)}, 4: {30: MapRecord(30, 6, 20, 10, 1, (0, 3, 4, 0), True)}}
    chapters = {0: 'Prologue', 4: 'Chapter 4'}
    scenarios = {0: {'bytes': (0,)}, 4: {'bytes': (3,)}}

    def __init__(self):
        super().__init__(Assets())

    def map_record(self, map_id, bank=0):
        return self.MAPS.get(bank, {}).get(map_id)

    def indices(self, bank):
        return self.MAPS.get(bank, {})

    def choices(self, bank):
        return tuple((map_id, f'Map #{map_id}') for map_id in self.MAPS.get(bank, {}))

    def map_label(self, map_id, name_id=None, bank=0):
        return f'Map #{map_id}'


def no_data() -> SaveCatalog:
    return SaveCatalog(SimpleNamespace(get=lambda _name: None, data=None, image=lambda _stem: None))


def save(kind='ordinary') -> bytes:
    """An FFSeraph save with two characters that have job levels, worked out by the rules."""
    from tests.test_ffseraph_save import recovery, synthetic
    data = recovery() if kind == 'recovery' else F.decode(synthetic())
    for member in data['members']:
        image = bytearray.fromhex(member['image'])
        image[0x31], image[0x32], image[0xbc] = member['id'], 1, 1
        image[0xd8:0xd8 + 20] = bytes([3] * 20)
        member['image'] = image.hex()
    data['pers']['learned_jobs'] = 0b0110
    Catalog().rules.refresh(data)
    if kind == 'session':
        data['session'] = F.decode_session('FFSERAPH_SESSION 1 0.1.263 10 25 9002 1 -1 0 1\n0 2 35651584 0 0 ""\n')
    return F.encode(data)
