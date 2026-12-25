"""Final Fantasy of the PSP line: 20th Anniversary Edition (PSP), the 3DS version and the old Android version (5.4).

    python3 tools/ff1_psp.py FILE --files [PART]                  the archive: names and sizes
    python3 tools/ff1_psp.py FILE --cat PACK [NAME OUT]           what a pack holds; one file of it
    python3 tools/ff1_psp.py FILE --messages PACK [--language ja] texts of a pack
    python3 tools/ff1_psp.py FILE [--program OTHER] --check       what the page claims, counted
    python3 tools/ff1_psp.py FILE [--program OTHER] --table monsters --rows 0 3 | --map 58 | --script 5011
    python3 tools/ff1_psp.py 3DS_IMAGE --against ANDROID_OR_GBA   every difference of the tables

FILE: the PSP disc (.chd, .iso), a decrypted 3DS image (.cci, .cxi) or the Android package (.apk), also a bare ff1psp.dpk or ff1psp.bin. All three hold the same
game: maps, pictures and texts in one archive, tables and event scripts in the program. The PSP program is encrypted and stays closed; ``--program`` lends that
of the 3DS or the Android version. Places are in data/ff1_psp.json. Read-only; standard library only."""
import argparse, collections, json, os, re, struct, sys, unicodedata, zipfile, zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chd, ctr, dex, ff1_gba, ff1_wsc

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'ff1_psp.json'), encoding='utf-8') as f: BOOK = json.load(f)
LABYRINTH = BOOK['labyrinth']['first_map']; SPOKEN = {1: '\n', 3: '\n\n', 2: '', 87: '', 34: '\n'}


def number_ranges(text): return [n for part in text.split() for a, _, b in [part.partition('-')] for n in range(int(a), int(b or a) + 1)]


def wp16(b):
    """A file packed as 16-bit words: u32 of flags, then for each a word as it is (1) or a copy (0): 11 bits how far back, 5 bits how many less two.
    Before the first word there are zeros."""
    size, = struct.unpack_from('<I', b, 4); out = bytearray(); p = 8; more = struct.unpack_from
    while len(out) < size:
        flags, = more('<I', b, p); p += 4
        if flags == 0xFFFFFFFF: out += b[p:p + 64]; p += 64; continue
        for i in range(32):
            if flags >> i & 1: out += b[p:p + 2]; p += 2
            else:
                v = b[p] | b[p + 1] << 8; p += 2; far, n = (v >> 5) * 2, ((v & 31) + 2) * 2; at = len(out) - far
                if at < 0: k = min(-at, n); out += bytes(k); n -= k; at = 0
                if not n: pass
                elif far >= n or not far: out += out[at:at + n] if far else bytes(n)
                else: out += (out[at:] * (n // far + 1))[:n]
            if len(out) >= size: break
    return bytes(out[:size])


def unpacked(b):
    if b[:4] != b'Wp16': return b
    size, = struct.unpack_from('<I', b, 4)
    if b[8:9] == b'\x78' and (b[8] << 8 | b[9]) % 31 == 0:
        try: out = zlib.decompress(b[8:])
        except zlib.error: out = b''
        if len(out) == size: return out
    out = wp16(b)
    if len(out) != size: raise ValueError('a packed file ends early')
    return out


def table_of(b):
    """[(name, place, size here, whole size)] of an archive or a pack. Rows of 0x24 bytes; on the 3DS of 0x80, with empty ones between them."""
    n, _size = struct.unpack_from('<II', b, 0); wide = not any(b[16:22]) and len(b) >= 0x100; out = []
    for i in range(n):
        o = 0x80 + 0x80 * i if wide else 0x10 + 0x24 * i; name = b[o:o + 22].split(b'\0')[0].decode('latin1').upper()
        if not name and wide: continue
        check, at, here, whole = struct.unpack_from('<HIII', b, o + 22)
        if check != sum(name.encode('latin1')) & 0xFFFF: raise ValueError('row %d of a pack is not a name' % i)
        out.append((name, at, here, whole))
    return out


class Archive:
    """The files of a version. ``kind``: psp, 3ds or android. ``program``: (bytes, book, scripts) where it can be read."""
    def __init__(self, path):
        self.path = path; self.close = lambda: None; self._program = None
        with open(path, 'rb') as f: head = f.read(0x200); f.seek(0x8000); volume = f.read(8)
        if head[:8] == b'MComprHD' or volume[1:6] == b'CD001':
            self.kind = 'psp'; name = BOOK['archives']['psp']['file']
            if head[:8] == b'MComprHD':
                c = chd.Chd(path); at, _size = next(((l, s) for p, l, s in chd.iso(c)[1] if p == name), (None, 0)); self.close = c.close
                def read(o, n): first = o // 2048; b = c.read(at + first, n + o % 2048); return b[o % 2048:o % 2048 + n]
            else:
                f = open(path, 'rb'); lock = ctr.threading.Lock(); self.close = f.close
                class Plain:
                    def user(self, i): return self.read(i, 2048)
                    def read(self, i, n):
                        with lock: f.seek(2048 * i); return f.read(n)
                at, _size = next(((l, s) for p, l, s in chd.iso(Plain())[1] if p == name), (None, 0))
                def read(o, n): return Plain().read(at + o // 2048, n + o % 2048)[o % 2048:]
            if at is None: raise ValueError('not Final Fantasy, 20th Anniversary Edition (PSP)')
        elif head[:4] == b'PK\x03\x04':
            self.kind = 'android'; z = self.zip = zipfile.ZipFile(path); names = z.namelist(); self.close = z.close; found = next((n for n in names if n.endswith('ff1psp.bin')), None)
            if 'classes.dex' in names and 'assets/logicData.bin' in names:
                loose = {n[7:].upper(): n for n in names if n.startswith('assets/')}; self.rows = {n: (0, z.getinfo(m).file_size, 0) for n, m in loose.items()}
                self._loose = lambda name: z.read(loose[name]); return
            if not found or z.getinfo(found).file_size < 1 << 20: raise ValueError('not the old Android version of Final Fantasy')
            data = z.read(found); read = lambda o, n: data[o:o + n]
        elif b'NCCH' == head[0x100:0x104] or b'NCSD' == head[0x100:0x104] or head[:4] == b'\x20\x20\0\0':
            self.kind = '3ds'; c = self.image = ctr.Ctr(path); self.close = c.close
            if BOOK['archives']['3ds']['file'] not in c.files: raise ValueError('not Final Fantasy for 3DS')
            at = c.files[BOOK['archives']['3ds']['file']][0]; read = lambda o, n: c.read(at + o, n)
        else:
            f = open(path, 'rb'); lock = ctr.threading.Lock(); self.close = f.close
            def read(o, n):
                with lock: f.seek(o); return f.read(n)
            n = struct.unpack_from('<I', head)[0]; self.kind = next((k for k, v in BOOK['archives'].items() if v['files'] == n), None)
            if not self.kind: raise ValueError('not an archive of this game')
        self.read = read; n, size = struct.unpack('<II', read(0, 8)); self.size = size; self._loose = None
        self.rows = {name: (at, here, whole) for name, at, here, whole in table_of(read(0, 0x80 + 0x80 * n))}

    def raw(self, name): name = name.upper(); return self._loose(name) if self._loose else self.read(*self.rows[name][:2])

    def __contains__(self, name): return name.upper() in self.rows

    def __getitem__(self, name): return unpacked(self.raw(name))

    def pack(self, name):
        """{name: bytes} of the files in a pack."""
        b = self[name]; return {n: b[at:at + here] for n, at, here, _w in table_of(b)}

    @property
    def program(self):
        if self._program is None: self._program = of_3ds(self) if self.kind == '3ds' else of_android(self) if self.kind == 'android' and self._loose else False
        return self._program or None


# ---- the program: tables and scripts
def here(kind, n):
    """The number of a thing, monster or spell of *Dawn of Souls* in these versions."""
    for new in BOOK['new_here'].get(kind, ()): n += n >= new
    return n


def there(kind, n):
    """The number that *Dawn of Souls* has for it, None for what is new."""
    new = BOOK['new_here'].get(kind, ()); return None if n in new else n - sum(x < n for x in new)


def book_of(tables, places):
    """A book as that of ``ff1_gba`` for a program with ``places``."""
    P = places; G = ff1_gba.BOOK; older = {**G['from_wsc'], 'armour': {k: here('armour', n) for k, n in G['from_wsc']['armour'].items()}}
    return {**G, 'from_wsc': older, 'commands': {**G['commands'], **BOOK['commands']}, 'tables': tables, 'maps': {**P['maps'], 'elements': P['elements']}, 'ways': {'at': P['ways'], 'size': P['way_size']}, 'rates': P['rates'], 'fixed_battles': {**P['fixed'], 'size': 4}, 'story_things': P['story_things'],
            'shops': {**G['shops'], **P['shops']}, 'chaos': {**G['chaos'], **P['chaos']}, 'world_battles': P['world'], 'lines': P['lines'], 'item_spells': P['item_spells'], 'name_index': P['name_index'],
            'scripts': {'enter': P['enter'], 'groups': [[first, many, at, name] for first, at, many, name in P['groups']], 'counts': {name: many for _f, _a, many, name in P['groups']}}}


def of_3ds(archive):
    P = BOOK['program']; b = archive.image.code()
    if len(b) != P['size']: raise ValueError('another version of the 3DS program')
    at = int(P['logic']['at'], 16); return b, book_of(BOOK['tables'], P), b[at:at + P['logic']['size']]


#: values of a row of the Android program -> fields of a table; a + b: one number of 16 bits over two fields
SPREAD = {
    'monsters': 'experience gil hp morale acts evade absorb hits accuracy damage agility intelligence critical touch_element+open_17 touch kinds magic_defence weak+weak_more resists+resists_more drop_kind drop drop_chance quick',
    'weapons': 'order classes damage hit evade casts elements strong_against strength stamina agility intelligence critical hp_percent mp_percent open_18+open_19 price sells_for',
    'armour': 'order classes absorb weight evades casts resists strength stamina agility intelligence hp_percent mp_percent open_16 price sells_for',
    'items': 'order picture whom where number power price sells_for', 'spells': 'where whom power+open_3 elements+open_5 kind number chance level cost price',
    'formations': 'open_0 no_running surprise ' + ' '.join('%s_%d' % (w, k) for k in range(4) for w in ('monster', 'fewest', 'most')),
    'acts': 'spell_chance act_chance ' + ' '.join('spell_%d' % k for k in range(8)) + ' end_1 act_0 act_1 act_2 act_3 end_2'}


def flat(v): return [y for x in v for y in flat(x)] if isinstance(v, list) else [v]


def of_android(archive):
    """The tables of the Java program, laid out like those of the 3DS version, so that one reader serves both."""
    sys.setrecursionlimit(max(sys.getrecursionlimit(), 10000)); d = dex.Dex(data=archive.zip.read('classes.dex')); have = {}
    def of(name):
        cls, _, field = name.rpartition('.')
        if cls not in have: have[cls] = d.statics(d.find(cls))
        return have[cls][field]
    base = 0x100000; out = bytearray(16); T = {}
    def put(b, step=4): out.extend(bytes(-len(out) % step)); at = len(out); out.extend(b); return at
    places = {n: put(archive.zip.read('assets/' + f)) for n, f in (('squares', 'worldBnm.bin'),)}
    for name, t in BOOK['tables'].items():
        rows = None; low = lambda x, k: x & (1 << 8 * ff1_gba.SIZES.get(k, 4)) - 1
        if 'app' in t: rows = [flat(r) for r in of(t['app'])]
        elif name == 'spells_learnt': rows = [[x] for x in of('Status.FF1_magic.Magic_Equipmeint')[1:]]
        elif name == 'experience': rows = [[x] for x in of('Status.FF1_CHARACTER_H.NextExpEasy')[1:]]
        elif name == 'growth': rows = [[x] for c in of('FF1_Camp.CFF1_CAMPLVUP.FF1_LvUpStsTbl') for x in (c + [0])[:99]]
        elif name in ('hit_gain', 'defence_gain'): rows = [[x] for x in of('FF1_Camp.CFF1_CAMPLVUP.' + ('user_hit' if name == 'hit_gain' else 'user_m_evade'))]
        elif name == 'start': rows = [[r[k] for k in ('hp', 'mp', 'mlv', 'str', 'dex', 'iq', 'vit', 'luck', 'hit', 'evade', 'm_evade', 'wepon', 'armor')] + [0] for r in of('NewGame.FF1_NEWGAMEDATA.New_Status')]
        if rows is None: continue
        b = bytearray(); kinds = dict(t['fields'])
        for r in rows:
            got = {}
            if name == 'chests': b += (r[0] & 0xFFFFFFFF).to_bytes(4, 'little'); continue
            for part, v in zip(SPREAD[name].split() if name in SPREAD else list(kinds), r):
                for k, f in enumerate(part.split('+')): got[f] = v >> 8 * k
            for f, k in t['fields']: b += low(got.get(f, 0), k).to_bytes(ff1_gba.SIZES.get(k, 4), 'little')
        T[name] = {**t, 'at': '%X' % put(b), 'count': len(rows)}
    word = lambda s: base + put(s.encode() + b'\0', 1) if isinstance(s, str) else 0; M = of('Map.FF1MAPDATA_CPP.FF1Map'); rows = b''; F = of('Field.FF1FieldData.FF1FieldMapData'); E = of('Event.FF1Mev.pFF1MevTable'); n = len(E)
    for m in M:
        doors = m['DoorList'] or {'p': [], 'c': 0}
        rows += struct.pack('<IBBBBIIIIhhIII', word(m['pAMD'].lower()), m['ChipNo'], m['Type'], m['NameMsg'], 0, base + put(b''.join(struct.pack('<3B', p['x'], p['y'], p['n']) for p in doors['p'])), doors['c'],
                            *(word(x) for x in m['pEvm']), m['nameIdx'], m['extEff'], m['bExtBg'], word(m['extName'] and m['extName'].lower()), word(m['extGim'] and m['extGim'].lower()))
    maps = put(rows); lists = [base + put(struct.pack('<%dH' % len(e), *(x & 0xFFFF for x in e))) for e in E]; elements = put(struct.pack('<%dI' % n, *lists)); ways = b''
    for m in F:
        w = put(b''.join(struct.pack('<HHHHHh', x['pp']['MapNo'], x['pp']['MapMode'], x['pp']['p']['v']['x'], x['pp']['p']['v']['y'], x['pp']['p']['dir'], x['Index']) for x in m['pMapJump']))
        ways += struct.pack('<IHBB', base + w, m['BgmNo'] & 0xFFFF, m['EncountNo'] & 0xFF, 0)
    rate = lambda L: put(struct.pack('<%dI' % len(L), *[base + put(struct.pack('<16H', *(x & 0xFFFF for x in r))) for r in L])); shops = of('FF1_Shop.FF1_SHOPDATA.ShopData')
    goods = b''.join(struct.pack('<II', s['s_type_num'], base + put(bytes(x & 0xFF for x in s['goods']))) for s in shops); ids = of('Event.FF1Msg.msgIdTbl'); areas = of('Event.FF1Msg.areaMsgInfo')
    area = b''.join(struct.pack('<II', base + put(b''.join(struct.pack('<II', word(a['area']), a['msg_no']) for a in L)), len(L)) for L in areas); fld = lambda n: of('Field.FF1FieldData.' + n)
    kinds = put(b''.join(struct.pack('<BB', x['BgNo'], x['MnsTblNo']) if isinstance(x, dict) else bytes(2) for x in fld('chip_type_tbl'))); drawn = put(bytes(fld('encount_aves_tbl')))
    zones = put(bytes(flat(fld('encount_tbl_other')))); river = put(bytes(flat(fld('encount_tbl_river')) + flat(fld('encount_tbl_ocean')))); put(bytes(flat(fld('encount_tbl_desert')) + flat(fld('encount_tbl_bog'))), 1)
    index = dict(zip(('keys', 'items', 'weapons', 'armour'), of('Status.FF1_item.Item_Str_List')))
    uses = of('Src.FF1cBattleCommonData.BtItemData')
    P = {**BOOK['program'], 'item_spells': {'at': '%X' % put(struct.pack('<%dH' % len(uses), *uses)), 'count': len(uses)}, 'name_index': {k: ['%X' % put(struct.pack('<%dH' % (2 * len(v)), *flat(v))), len(v)] for k, v in index.items()}, 'maps': {'at': '%X' % maps, 'size': 40, 'count': n, 'rows': len(M)}, 'elements': '%X' % elements, 'ways': '%X' % put(ways), 'lines': {**BOOK['program']['lines'], 'at': '%X' % put(bytes(x & 0xFF for x in ids)), 'areas': '%X' % put(area)},
         'rates': {'maps': '%X' % rate(fld('MapEncountRateTable')), 'world': '%X' % rate(fld('WorldMapEncountRateTable'))}, 'shops': {'at': '%X' % put(goods), 'count': len(shops)}, 'chaos': {'sets': {}, 'own': {}},
         'fixed': {'at': '%X' % put(b''.join(struct.pack('<HBB', x['MnsNo'], x['BgNo'], 0) for x in fld('event_btl_tbl'))), 'count': len(fld('event_btl_tbl'))}, 'story_things': {'at': '%X' % put(bytes(flat(fld('LogicItemNo2SystemItemNo')))), 'count': 47},
         'world': {'kind_size': 2, **{k: '%X' % v for k, v in dict(squares=places['squares'], kinds=kinds, drawn=drawn, zones=zones, river=river).items()}}}
    return bytes(out), book_of(T, P), archive.zip.read('assets/logicData.bin')


# ---- the game
def order(name):
    """Where a layer stands in the list of maps, by its name: the areas of the game, the worlds of Soul of Chaos, its other floors, Labyrinth of Time. None for another name."""
    s = name.lower().replace('_amd.bin', ''); m = re.fullmatch(r'ex_map(\d+)', s)
    if m: return 5, int(m[1]), 0, 0
    s = s.replace('map_', '', 1); m = re.fullmatch(r'ex(\d\d)_(ent|[frs])[rxh]?(\d\d)?', s)
    if not m: p = [int(x, 16) for x in s.split('_')] if re.fullmatch('[0-9a-f_]+', s) else None; return p and (0, *(p + [0, 0, 0])[:3])
    d, kind, n = int(m[1]), m[2][0], int(m[3] or 0)
    if kind == 'e': return 1, d, 0, 0
    if kind == 's': return 2, d, n, 0
    return (4, n, 0, 0) if (d, kind, n) in ((1, 'r', 14), (1, 'r', 15)) else (3, d, 'fr'.index(kind), n)


UNUSED = frozenset(('map_05_00_99', 'map_1a_00_01', 'map_1a_00_02', 'map_1a_00_03', 'map_1a_00_04', 'ex_map004_2', 'ex_map004_3', 'ex_map004_4', 'ex_map006_2', 'ex_map006_3'))


class Game(ff1_gba.Rom):
    """The game of one version, with the methods of ``ff1_gba.Rom``. ``files``: maps, pictures and texts; ``program``: tables and scripts, of the same
    version or lent by another; ``self.b`` is None when there is none."""
    BASE = 0x100000; SCRIPTS = 0x8000F88, 0x8000F88 + 0x1C678; long = {0: 5, 1: 4, 2: 8, 3: 4, 4: 4, 5: 4}

    def __init__(self, path, program=None, files=None, language='en'):
        own = Archive(path); self.kind = own.kind; self.own = own; self.language = language; lent = Archive(program) if program else None; self.lent = None
        source = own if own.program else lent
        self.files = own if 'MAP_00.PCK' in own or 'MAP_00_T.PCK' in own else Archive(files) if files else None; self.files_lent = self.files is not own
        self.b, self.book, self.logic = source.program if source and source.program else (None, book_of(BOOK['tables'], BOOK['program']), None)
        if source is not own and self.b is not None: self.lent = source.kind
        if self.b is not None: self.SCRIPTS = 0x8000F88, 0x8000F88 + len(self.logic)
        self._messages, self._packs, self._names, self._spoken = {}, {}, None, None

    # ---- texts
    def messages(self, pack, name=None, language=None):
        """The texts of a pack of the archive: [text]; codes that stand for something stay as <n>, counted from the first that is no letter."""
        language = language or self.language; key = pack.upper(), name and name.upper(), language
        if key not in self._messages:
            f = (self.files if key[0] in self.files else self.own).pack(key[0]); msg = next(n for n in f if n.endswith('.MSG') and (not name or n == key[1] + '.MSG'))
            self._messages[key] = texts(f[msg], next(c for n, c in f.items() if n.endswith('.FIF')), self.letters(f) if language != 'en' else None)
        return self._messages[key]

    @staticmethod
    def letters(f): return None

    def named_list(self, name, told=False):
        if self.files is None: return []
        pack, msg = BOOK['texts']['told' if told else 'names'][name]; found = [pack % BOOK['texts']['languages'][self.language] + '.pck', pack.replace('18', '12') % BOOK['texts']['languages'][self.language] + '.pck']
        return self.messages(next((p for p in found if p in self.files or p in self.own), found[0]), msg)

    @property
    def names(self):
        """List of names -> number -> name."""
        if self._names is None:
            sign = lambda t: re.sub(r'^(<\d+>)+', '', t).strip(); get = lambda n, first: {i + first: sign(t) for i, t in enumerate(self.named_list(n))}
            self._names = {'items': get('items', 1), 'weapons': get('weapons', 1), 'armour': get('armour', 1), 'keys': get('keys', 1), 'spells': get('spells', 1), 'monsters': get('monsters', 0), 'classes': get('classes', 0), 'places': get('places', 0), 'acts': get('acts', 0)}
        return self._names

    def indexed(self, kind, i):
        """(number in the list of names, in that of descriptions) of a thing, counted from 1: the archive sorts them as the shops do."""
        if self.b is None or kind not in self.book['name_index']: return i, i
        at, n = self.book['name_index'][kind]
        if not 0 < i < n: return 0, 0
        a, b = struct.unpack_from('<2H', self.b, int(at, 16) + 4 * i); return a + 1, b + 1

    def text(self, name, i): return self.line(i) if name == 'lines' else self.thing(name, i)

    def spell(self, i): return self.names['spells'].get(i, '') if i < 65 else self.names['acts'].get(i - 65, '') or 'act %d' % (i - 65)

    def thing(self, kind, i): return self.names[kind].get(self.indexed(kind, i)[0], '')

    def told(self, i): return self._told('spells', i)

    def told_of(self, n): return self._told(*self.split(n))

    def _told(self, kind, i): L = self.named_list(kind, True); i = self.indexed(kind, i)[1]; return re.sub(r'<\d+>', '', L[i - 1]) if 0 < i <= len(L) else ''

    def packs_of(self, m):
        """The packs of texts of a map: what its people say is in the last of them."""
        if self.b is None: return []
        p = self.map_row(m); return [t for t in (self.string(self.u4(p + 16)), self.string(self.u4(p + 20))) if t]

    def line_at(self, i, m):
        """(pack, number in it) of line ``i`` as said on map ``m``; None for a line that nobody has."""
        L = self.book['lines']
        if not 0 < i < L['count']: return None
        v = self.b[int(L['at'], 16) + i]; packs = self.packs_of(m)
        if v == 0xFF: return None
        if v & 0x80:
            p = int(L['areas'], 16) + 8 * (v & 0x7F); q, n = self.link(p), self.u4(p + 4); found = {self.string(self.u4(q + 8 * k)): self.u4(q + 8 * k + 4) for k in range(n)}
            v = next((found[t] for t in packs if t in found), None)
            if v is None: return None
        if i in self.common: return 'evmcmn', v
        return (packs[-1], v) if packs else None

    @property
    def common(self): return frozenset(number_ranges(self.book['lines']['common']))

    def said(self, pack, n):
        """Text ``n`` of a pack of a map, as '02' or 'ex00f00'."""
        name = pack if pack.startswith('evm') else 'evm' + pack
        if self.files is None: return ''
        try: return self.messages(BOOK['texts']['languages'][self.language] + name + '.pck')[n]
        except (KeyError, IndexError, StopIteration): return ''

    def line(self, i, m=None):
        """Line ``i``; without a map as the first map has it that says it."""
        at = self.line_at(i, m) if m is not None else self.spoken.get(i, (None,))[0]
        return self.said(*at) if at else ''

    def where(self, start, m):
        """{place of a command: map} of a script that begins on map ``m``: what is said after the party went to another map comes from that map's texts."""
        out = {}; todo = [(start, m)]
        while todo:
            p, here = todo.pop()
            while p not in out:
                try: op, v, jumps, q = self.command(p)
                except (ValueError, IndexError): break
                out[p] = here; here = v[1] if op == 0x03 and v[0] else here; todo += [(j, here) for j in jumps]
                if op == 0: break
                p = q
        return out

    @property
    def spoken(self):
        """{line: ((pack, number), [maps])} of every line that a script of a map says."""
        if self._spoken is None:
            out = {}
            for m in range(self.maps_count):
                places = {self.script_at(m, 'enter')}
                for x in self.elements(m)[0]:
                    try: places.add(self.script_at(x[1]))
                    except IndexError: pass
                for p in places - {None}:
                    for q, there in self.where(p, m).items():
                        op, v, *_ = self.command(q)
                        if op not in (0x05, 0x29): continue
                        i = v[0] | v[1] << 8; at = self.line_at(i, there)
                        if at and there not in out.setdefault(i, (at, []))[1]: out[i][1].append(there)
            self._spoken = out
        return self._spoken

    def place(self, m):
        """Its name in the archive; which one it is stands in the program, and without one in the book, taken from the 3DS version."""
        i = self.place_name(m) if self.b is None else self.b[self.map_row(m) + 6]; return self.names['places'].get(i, '').replace('\n', ' ') if i else ''

    @staticmethod
    def place_name(m):
        """From the book's list ``first-last:name``, with a ``+`` where each map has the name after that of the map before it."""
        return next(int(n) + (m - int(a) if step else 0) for a, b, n, step in re.findall(r'(\d+)-(\d+):(\d+)(\+?)', BOOK['maps']['named']) if int(a) <= m <= int(b))

    # ---- maps
    @property
    def maps_count(self): return self.book['maps']['count'] if self.b is not None else 260

    def string(self, p): return self.b[p - self.BASE:self.b.index(0, p - self.BASE)].decode('latin1') if p else ''

    def map_row(self, m): return int(self.book['maps']['at'], 16) + 40 * m

    @property
    def layers(self):
        """Number of a map -> name of its layer in the archive, by the order of the names alone; the program has the same list."""
        if 'layers' not in self._packs:
            if self.files.kind == '3ds': L = [self.string(self.u4(self.map_row(m)))[:-8].lower() for m in range(260)]
            else:
                names = {x[:-8].lower() for n in BOOK['maps']['packs'] for x in self.files.pack('map_%s.pck' % n) if x.endswith('_AMD.BIN')} - UNUSED; there = BOOK['maps']['elsewhere']
                rest = iter(sorted(names - set(there), key=order)); back = {i: n for n, i in there.items()}; L = [back.get(i) or next(rest) for i in range(len(names))]; L += L[-5:]        # the last five floors come twice
            self._packs['layers'] = dict(enumerate(L))
        return self._packs['layers']

    def tiles_of(self, m):
        """Name of the pack of tiles of a map, such as 'map_01_00'."""
        if '_tiles' not in self.__dict__: self._tiles = {i: 'map_' + n for n, t in BOOK['maps']['packs'].items() for i in number_ranges(t)}
        return self._tiles[m]

    def header(self, m):
        if not 0 <= m < self.maps_count: raise IndexError('map %d' % m)
        if self.b is None: return dict(layer=None, tileset=list(BOOK['maps']['packs']).index(self.tiles_of(m)[4:]), kind=None, name=None, name_2=None, name_3=None)
        p = self.map_row(m); return dict(layer=self.string(self.u4(p))[:-8], tileset=self.b[p + 4], kind=self.b[p + 5], name=self.b[p + 6], name_2=None, name_3=None, doors=[tuple(self.b[self.link(p + 8) + 3 * i:][:3]) for i in range(self.u4(p + 12))], texts=self.packs_of(m), effect=struct.unpack_from('<h', self.b, p + 26)[0])

    def way(self, m, n):
        to, looks, x, y, kind, _ = struct.unpack_from('<5Hh', self.b, self.link(int(self.book['ways']['at'], 16) + 8 * m) + 12 * (n - 1)); return to, looks, x >> 4, y >> 4, kind

    def floor(self, m):
        if not 0 <= m - self.book['chaos']['first'] < (self.count('floors') if 'floors' in self.book['tables'] else 0): return dict(kind=None, ways=[], chests=[])
        r = self.row('floors', m - self.book['chaos']['first']); p, q = (r[k] - self.BASE for k in ('ways', 'chests'))
        ways = [struct.unpack_from('<4H', self.b, p + 8 * i) for i in range(r['ways_in'])] if p > 0 else []
        return dict(kind=r['line_up'], ways=[(x >> 4, y >> 4) for _, x, y, _ in ways], chests=[(*self.b[q + 3 * i:q + 3 * i + 2], bool(self.b[q + 3 * i + 2])) for i in range(r['most'])] if q > 0 else [])

    def dungeon(self, m): return super().dungeon(m) if 'dungeons' in self.book['tables'] and m < LABYRINTH else None

    def battles(self, m):
        """As ``ff1_gba``; for Labyrinth of Time one row for each span of time."""
        L = BOOK['labyrinth']; return [[L['formations'] + 8 * t + k for k in range(8)] for t in range(len(L['frames']) + 1)] if self.meets(m) else super().battles(m) if m < LABYRINTH else []

    def meets(self, m): return LABYRINTH <= m < BOOK['labyrinth']['last_map'] + 1

    def layer_bytes(self, m):
        if self.files is None: raise ValueError('maps need the archive of the PSP or the 3DS version')
        name = self.layer_name(m); file = (name + '_AMD.BIN').upper()
        if self.files.kind == '3ds' and name + '.pck' in self.files and m:
            f = self.files.pack(name + '.pck')
            if file in f: return f[file]
        f = self.tile_pack(self.tiles_of(m)); return f[file if file in f else next(n for n in f if n.endswith('_AMD.BIN') and order(n) == order(name))]

    def layer_name(self, m):
        """The name of a layer, by the program where there is one; the 3DS version spells some otherwise than the other two."""
        return self.string(self.u4(self.map_row(m)))[:-8].lower() if self.b is not None else self.layers[m]

    def tile_pack(self, name):
        """The files of a pack of tiles; the last four stay in memory."""
        kept = self._packs.setdefault('tiles', collections.OrderedDict())
        if name not in kept:
            kept[name] = self.files.pack(name + ('_t' if self.files.kind == '3ds' else '') + '.pck')
            while len(kept) > 4: kept.popitem(last=False)
        return kept[name]

    def layer(self, m): b = self.layer_bytes(m); _, w, h = struct.unpack_from('<I2H', b, 0); v = struct.unpack_from('<%dH' % (w * h), b, 8); return [v[w * y:w * y + w] for y in range(h)]

    # ---- event scripts: places are those of the cartridge, whose addresses this block of scripts kept
    def script_at(self, number, group=None):
        S = self.book['scripts']; u4 = lambda p: struct.unpack_from('<I', self.logic, p - 0xF88)[0]
        if group == 'enter': return self._script(u4(self.table_at('enter') + 4 * number))
        for first, many, at, name in reversed(S['groups']):
            if first <= number < first + many: return self._script(u4(self.table_at(name) + 4 * (number - first)))
        raise IndexError('script %d' % number)

    def table_at(self, name): i = {'more': 0, 'enter': 1, 'squares': 2, 'people': 3, 'common': 4}[name]; return struct.unpack_from('<I', self.logic, 4 * i)[0] - 0x8000000

    def _script(self, v): return v - 0x8000000 if self.SCRIPTS[0] <= v < self.SCRIPTS[1] else None

    def starts(self):
        out = {('enter', m): self.script_at(m, 'enter') for m in range(self.maps_count)}
        for first, many, _at, name in self.book['scripts']['groups']: out.update({(name, first + i): p for i in range(many) for p in [self.script_at(first + i)] if p is not None})
        return out

    def command(self, p):
        q = p - 0xF88; op, n = self.logic[q], self.logic[q + 1]
        if op and (n < 4 or n & 3 or n > 64): raise ValueError('length %d at %X' % (n, p))
        return op, self.logic[q + 2:q + n], self.named_in(self.logic[q + 4:q + n], 0), p + n


def texts(msg, font, letters=None):
    """[text] of a file of messages: bytes that count the letters of its own font, whose FIF names their codes."""
    if msg[4:8] != b'TEXT': raise ValueError('not a file of messages')
    count, = struct.unpack_from('<I', msg, 8); count >>= 8; ends = [*struct.unpack_from('<%dI' % count, msg, 16), len(msg)]; n, = struct.unpack_from('<H', font, 2); codes = struct.unpack_from('<%dH' % ((len(font) - 4 - 6 * n) // 2), font, 4); shown = {}
    for code, k in enumerate(codes):
        if k != 0xFFFF: shown.setdefault(k, chr(code) if 32 <= code < 127 else {0x81: '\u00e9'}.get(code, '<%02X>' % code) if code else '')
    left = [k for k in range(n) if k not in shown]
    if len(left) == 1 and max(map(ord, ''.join(shown.values())), default=0) in range(65, 256): shown[left[0]] = '\u2014'        # the English fonts have one letter without a code, the long dash
    if letters: shown.update({k: v for k, v in enumerate(letters) if k not in shown and v})
    say = lambda x: shown.get(x, '<?>') if x < n else SPOKEN.get(x - n, '<%d>' % (x - n)); return [''.join(map(say, msg[a:b])) for a, b in zip(ends, ends[1:])]


def text_packs(a): return [n for n in a.rows if re.match(r'(US|J2)?(EVM|FM_|FONT|F_)', n) and n.endswith('.PCK')]


def checks(g):
    """[(what, how many, of how many)]: what the page of this game claims."""
    out = []; a = g.files
    if a:
        said = {}; bad = 0
        for n in a.rows:
            if not re.match(r'(US|J2)?EVM', n): continue
            f = a.pack(n); msg = [b for k, b in f.items() if k.endswith('.MSG')]; fif = next((b for k, b in f.items() if k.endswith('.FIF')), None)
            if msg and fif: said[n] = [t for b in msg for t in texts(b, fif)]; bad += n.startswith('US') and sum('<?>' in t for t in said[n])
        out.append(('texts of maps in English whose letters are all known', sum(len(v) for k, v in said.items() if k.startswith('US')) - bad, sum(len(v) for k, v in said.items() if k.startswith('US'))))
        out.append(('packs of dialogue that count alike in English and in both ways of Japanese', sum(len(said[k]) == len(said.get('US' + k, ())) == len(said.get('J2' + k, ())) for k in said if k.startswith('EVM')), sum(k.startswith('EVM') for k in said)))
        size = lambda b: struct.unpack_from('<I2H', b, 0); layers = [g.layer_bytes(m) for m in range(g.maps_count)]
        out.append(('maps whose layer fills its size', sum(len(b) - 8 - 2 * w * h in (0, 2) for b in layers for _, w, h in [size(b)]), len(layers)))
    if g.b is None: return out
    M = g.maps_count; ends = [g.elements(m)[0] for m in range(M)]; S = g.starts(); known = {n for k, n in S if k != 'enter'}; who = [x for v in ends for x in v if x[0] in (2, 4) and x[1] not in (0, 16)]
    if a and a.kind == 'psp': out.append(('names of layers put in order by themselves that stand where the program has them', sum(order(g.string(g.u4(g.map_row(m)))) == order(g.layers[m]) for m in range(M)), M))
    out.append(('people and squares with a number whose script is there', sum(x[1] in known for x in who), len(who))); seen, bad = g.walk(S.values()); out.append(('commands of %d scripts that can be read' % len(S), len(seen), len(seen) + len(bad)))
    at = {i: x[0] for i, x in g.spoken.items()} if a else {}
    if a: out.append(('lines said on a map that have a text', sum(bool(g.said(*x)) for x in at.values()), len(at)))
    ways = [g.way(m, x[1]) for m, v in enumerate(ends) for x in v if x[0] == 1 and 0 < x[1] < 500]
    if a: out.append(('ways that lead onto a map, inside of it', sum(t[0] < M and t[2] < size(layers[t[0]])[1] and t[3] < size(layers[t[0]])[2] for t in ways), len(ways)))
    out.append(('maps whose name is the one that the book has', sum(g.b[g.map_row(m) + 6] == g.place_name(m) for m in range(M)), M)); out.append(('formations of monsters that are there', sum(all(m < g.count('monsters') for m, _, _ in g.formation(i)) for i in range(g.count('formations'))), g.count('formations')))
    if a: out.append(('goods of the shops that have a name', sum(bool(n) for i in range(g.book['shops']['count']) for n in g.goods(i)), sum(len(g.goods(i)) for i in range(g.book['shops']['count']))))
    rows = [f for m in range(M) for x in g.battles(m) for f in x]; out.append(('formations met on maps that are there', sum(0 <= f < g.count('formations') for f in rows), len(rows))); return out


def against(g, o):
    """[(table, number, name, field, here, there)] of every row that differs from another game with the same methods: another version, or *Dawn of Souls*."""
    out = []; gba = not isinstance(o, Game)
    things = {k: {o.thing(k, i).replace('\u2019', "'"): i for i in range(o.count(k)) if o.thing(k, i)} for k in ('weapons', 'armour')} if gba else {}
    for t in g.book['tables']:
        if t not in o.book['tables'] or t in ('floors', 'dungeons'): continue
        for i in range(g.count(t)):
            name = g.thing(t, i) if t in things else ''; j = things[t].get({'Power Sash': 'Power Vest'}.get(name, name), 0 if not i else None) if gba and t in things else i
            if j is None or j >= o.count(t) + (t == 'spells'): continue
            a, b = g.row(t, i), o.row(t, min(j, o.count(t) - 1))
            if gba and t == 'spells' and i > 101: a, b = {k: v for k, v in a.items() if k != 'number'}, o.row(t, i - 1) if i > 102 else {}        # one was put in at 102
            if gba and t == 'monsters': a, b = ({**r, 'drop': (r['drop_kind'], r['drop'] and g.name(g.number(ff1_gba.THERE[r['drop_kind']], r['drop'])).replace('\u2019', "'"))} for g, r in ((g, a), (o, b)))
            if t == 'chests': a, b = ({'holds': (k, g.name(g.number(THERE[k], v)).replace('\u2019', "'") if k in THERE else v)} for g, (k, v) in ((g, g.chest(i)), (o, o.chest(i))))
            out += [(t, i, g.named(t, i), k, a[k], b[k]) for k in a if k in b and a[k] != b[k] and not (gba and k == 'order')]
    for m in range(min(g.maps_count, o.book['maps']['count'])):
        a, b = g.elements(m)[0], o.elements(m)[0]
        if a != b: out.append(('things on maps', m, g.place(m), 'more here, less here', [x for x in a if x not in b], [x for x in b if x not in a]))
        for n in sorted({x[1] for x in a if x[0] == 1 and 0 < x[1] < 500} & {x[1] for x in b if x[0] == 1}):
            if g.way(m, n) != o.way(m, n): out.append(('ways', (m, n), g.place(m), 'to', g.way(m, n), o.way(m, n)))
        if m and g.rates(m) != o.rates(m): out.append(('rates', m, g.place(m), 'of 1024 by steps', g.rates(m), o.rates(m)))
        if g.battles(m) != o.battles(m): out.append(('battles', m, g.place(m), 'formations', g.battles(m), o.battles(m)))
        if g.files is not None and (gba or o.files is not None):
            a, b = [list(x) for x in g.layer(m)], [list(x) for x in o.layer(m)]
            if a != b: out.append(('layers', m, g.place(m), 'squares', len(a[0]) * len(a), sum(x != y for r, s in zip(a, b) for x, y in zip(r, s))))
    return out


THERE = {'key': 'keys', 'thing': 'items', 'weapon': 'weapons', 'armour': 'armour'}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('file'); p.add_argument('--program', help='a file that lends its tables and scripts')
    p.add_argument('--files', nargs='?', const='', metavar='PART'); p.add_argument('--cat', nargs='+', metavar='NAME'); p.add_argument('--messages', metavar='PACK'); p.add_argument('--language', choices=sorted(BOOK['texts']['languages']), default='en')
    p.add_argument('--check', action='store_true'); p.add_argument('--table', choices=sorted(BOOK['tables'])); p.add_argument('--rows', nargs=2, type=int); p.add_argument('--formations', action='store_true')
    p.add_argument('--map', type=int); p.add_argument('--script', type=int); p.add_argument('--against', metavar='OTHER'); a = p.parse_args(); g = Game(a.file, a.program, language=a.language); f = g.own
    if a.files is not None:
        for n, (_at, here, whole) in sorted(f.rows.items()):
            if a.files.upper() in n: print('%-24s %9d %9d' % (n, here, whole))
    if a.cat:
        if len(a.cat) == 3:
            with open(a.cat[2], 'wb') as w: w.write(f.pack(a.cat[0])[a.cat[1].upper()])
        else:
            for n, b in f.pack(a.cat[0]).items(): print('%-24s %9d  %s' % (n, len(b), b[:16].hex(' ')))
    if a.messages:
        for i, t in enumerate(g.messages(a.messages)): print(i, t.replace('\n', ' / '))
    if a.check:
        for what, x, y in checks(g): print('%-90s %d of %d' % (what, x, y))
    if (a.table or a.formations or a.script is not None) and g.b is None: sys.exit('the program of this version is encrypted; lend one with --program')
    if a.table:
        lo, hi = a.rows or (0, g.count(a.table) - 1)
        for i in range(lo, hi + 1): print(i, g.named(a.table, i), g.row(a.table, i))
    if a.formations:
        for i in range(g.count('formations')): print(i, ', '.join('%s %d to %d' % (g.monster(m), x, y) for m, x, y in g.formation(i)))
    if a.map is not None:
        if g.files: L = g.layer(a.map); print(a.map, g.layer_name(a.map), '%d by %d squares' % (len(L[0]), len(L)))
        if g.b is not None:
            print(g.place(a.map), g.header(a.map))
            for x in g.elements(a.map)[0]: print('  ', *x)
            at = g.script_at(a.map, 'enter')
            for q, (op, v, _) in sorted(g.walk([at])[0].items()) if at else (): print('%05X  %s' % (q, g.say(op, v)))
    if a.script is not None:
        for q, (op, v, _) in sorted(g.walk([g.script_at(a.script)])[0].items()): print('%05X  %s' % (q, g.say(op, v)))
    if a.against:
        with open(a.against, 'rb') as x: cartridge = x.read(0xB3)[0xA0:0xAC]
        found = against(g, ff1_gba.Rom(a.against) if cartridge.startswith(b'FF') else Game(a.against, files=None if g.files is None else a.file))
        for x in found: print(*x)
        print(len(found), 'differences', dict(collections.Counter(x[0] for x in found)))


if __name__ == '__main__': main()
