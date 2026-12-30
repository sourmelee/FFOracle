#!/usr/bin/env python3
"""Final Fantasy Dimensions (Android) and Final Fantasy Legends (i-mode): files, names and map headers.

  python3 -B tools/dimensions.py --obb main.obb [--sp Chapter1.sp ...] --check        the checks of docs/games/ffd.md
  python3 -B tools/dimensions.py --obb main.obb --files                               every file with its reader
  python3 -B tools/dimensions.py --obb main.obb --sounds                              names of music, jingles, sound effects
  python3 -B tools/dimensions.py --obb main.obb --maps [--group 0]                    names and headers of the maps
  python3 -B tools/dimensions.py --obb main.obb --messages 0                          dialogue of a scenario
  python3 -B tools/dimensions.py --sp Chapter1.sp --files | --sounds | --maps | --messages

Read-only, standard library only. Prints names and numbers from your own files; keep the output out of the
repository (clean-room rule). The English labels of `data/ffd_names.json` are ours.

Scratchpad (.sp, i-mode): 64 bytes of the dump, then 800,000 bytes of the phone. At 0x41A4 the directory: u32 size, u32
size unpacked, u8 packed (a zip), the directory; then the files. Directory: u16 count, then per file u32 name offset, u32
place, u32 size unpacked, u8 packed. All big-endian.
"""
import argparse, collections, io, json, os, re, struct, sys, zipfile, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import onepack  # noqa: E402

DIRECTORY = 16804
#: which scenario (map group of the Android version) a chapter is
SCENARIO = {'Chapter1': 0, 'Chapter3': 3, 'Chapter4': 4, 'Chapter5': 5, 'ChapterGladiatorHall': 15}
BANKS = ('music', 'jingles', 'sound_effects')


def labels():
    with open(os.path.join(HERE, '..', 'data', 'ffd_names.json'), encoding='utf-8') as fh:
        return json.load(fh)


def _unzip(b):
    z = zipfile.ZipFile(io.BytesIO(b))
    return z.read(z.namelist()[0])


def scratchpad(raw):
    """({file name: bytes}, report) of a dumped scratchpad."""
    d = raw[64:]
    size, full = struct.unpack_from('>II', d, DIRECTORY)
    p = DIRECTORY + 9
    head = d[p:p + size]
    if d[DIRECTORY + 8] & 1:
        head = _unzip(head)
    if len(head) != full:
        raise ValueError('directory is %d bytes, %d expected' % (len(head), full))
    n = struct.unpack_from('>H', head, 0)[0]
    rows = [struct.unpack_from('>IIIB', head, 2 + 13 * i) for i in range(n)]
    base = p + size
    files, end, damaged = {}, 0, []
    for i, (name, at, length, packed) in enumerate(rows):
        stop = rows[i + 1][0] if i + 1 < n else len(head)
        key = head[name:stop].decode('ascii').rstrip('\0')
        b = d[base + at:base + rows[i + 1][1]] if i + 1 < n else d[base + at:]
        if packed & 1:
            end = rows[i + 1][1] if i + 1 < n else at
            try:
                b = _unzip(b)
            except zipfile.BadZipFile:                    # ChapterOnline.sp: the dump ends in zeros inside snd.dat
                damaged.append(key)
                continue
        else:
            b = b[:length]
            end = at + length
        if len(b) != length:
            raise ValueError('%s is %d bytes, %d expected' % (key, len(b), length))
        files[key] = b
    rest = d[base + end:]
    return files, {'files': n, 'behind': len(rest), 'behind_used': sum(1 for x in rest if x), 'rest': rest, 'damaged': damaged}


class Android:
    """The files of a main.obb (``files``: a mapping of names to bytes that is already unpacked)."""

    def __init__(self, path=None, files=None):
        if files is not None:
            self.files = files
            return
        _head, entries, data = onepack.read(path)
        self.files = {e['name']: bytes(data[e['start']:e['start'] + e['size']]) for e in entries}

    # ---- names
    def sounds(self):
        """{(bank, number): [names]} from dbgmes.dat: count u16, then 15 texts (u8 length, UTF-8) per record;
        the second is Japanese. 50 songs, 7 jingles, then sound effects, each list starting with "stop"."""
        b = self.files['dbgmes.dat']
        n, p, rows = struct.unpack_from('>H', b, 0)[0], 2, []
        for _ in range(n):
            row = []
            for _ in range(15):
                row.append(b[p + 1:p + 1 + b[p]].decode('utf-8'))
                p += 1 + b[p]
            rows.append(row)
        if p != len(b):
            raise ValueError('dbgmes.dat: %d bytes left' % (len(b) - p))
        out, start = {}, 0
        for bank, name in enumerate(BANKS):
            size = len(labels()[name])
            for i in range(size):
                out[bank, i] = rows[start + i]
            start += size
        return out

    def flags(self, name):
        """bgm_loop.dat and se_setting.dat: count u16, then a byte per song or sound: 1 = it repeats."""
        b = self.files[name]
        n = struct.unpack_from('>H', b, 0)[0]
        return [bool(x) for x in b[2:2 + n]]

    def names(self, section, per=1):
        """Texts of a section of system_message.dat: per record 6 languages x ``per`` texts (u16 length, UTF-8, 0)."""
        b = self.files['system_message.dat']
        at, end = struct.unpack_from('<2I', b, 4 * section)
        n, p, rows = struct.unpack_from('>H', b, at)[0], at + 2, []
        for _ in range(n):
            row = []
            for _ in range(6 * per):
                ln = struct.unpack_from('>H', b, p)[0]
                row.append(b[p + 2:p + 2 + ln].decode('utf-8'))
                p += 3 + ln
            rows.append(row)
        return rows, end - p

    def messages(self, scenario):
        """[12 texts] per message of msg{scenario}.dat: text and speaker in 6 languages (u16 length, UTF-8, 0)."""
        b = self.files['msg%d.dat' % scenario]
        n, p, rows = struct.unpack_from('>H', b, 0)[0], 2, []
        for _ in range(n):
            row = []
            for _ in range(12):
                ln = struct.unpack_from('>H', b, p)[0]
                row.append(b[p + 2:p + 2 + ln].decode('utf-8'))
                p += 3 + ln
            rows.append(row)
        return rows

    def old_messages(self, scenario):
        """(messages, rest) of a section of message.dat: the i-mode texts of all 16 scenarios, which the program does not load."""
        b = self.files['message.dat']
        n = struct.unpack_from('<I', b, 0)[0]
        places = struct.unpack_from('<%dI' % n, b, 4) + (len(b),)
        return message_table(b[places[scenario]:places[scenario + 1]])

    # ---- maps
    def map_records(self):
        """(group, map, pack, record) of every map."""
        for name in self.files:
            m = re.fullmatch(r'mpkh(\d+)\.dat', name)
            if m:
                g = int(m[1])
                for pack, entries in enumerate(map_directory(self.files[name])):
                    blob = self.files.get('mpk%d_%d.dat' % (g, pack), b'')
                    for number, at, size in entries:
                        if size > 0 and at + size <= len(blob):
                            yield g, number, pack, blob[at:at + size]

    def maps(self):
        """{(group, map): header dict}."""
        return {(g, number): dict(android_map(b), pack=pack, size=len(b)) for g, number, pack, b in self.map_records()}

    def scripts(self):
        """(group, map, event, line, bytes) of every line of every map's scripts."""
        for g, number, _pack, b in self.map_records():
            for event, line, code in android_scripts(b):
                yield g, number, event, line, code


def message_table(b):
    """([(text, speaker)], rest) of an i-mode text table: u16 count, then two texts (u8 length, Shift-JIS) per message.
    The rest is what an earlier, longer table left behind."""
    n, p, rows = struct.unpack_from('>H', b, 0)[0], 2, []
    for _ in range(n):
        row = []
        for _ in range(2):
            row.append(b[p + 1:p + 1 + b[p]].decode('cp932', 'replace'))
            p += 1 + b[p]
        rows.append(tuple(row))
    if p > len(b):
        raise ValueError('text table ends at %d of %d' % (p, len(b)))
    return rows, b[p:]


def map_directory(b):
    """[[(map, place, size)] per pack]: 4 bytes, then the widths of count, number and size and the count of packs; per pack
    the count and per map number and size. mpkh{group}.dat on Android, boot_data section 9 on i-mode."""
    wc, wi, ws, packs = b[4:8]
    num = lambda o, k: int.from_bytes(b[o:o + k], 'big')
    p, out = 8, []
    for _ in range(packs):
        n = num(p, wc)
        p += wc
        at, rows = 0, []
        for _ in range(n):
            size = num(p + wi, ws)
            rows.append((num(p, wi), at, size))
            p += wi + ws
            at += size
        out.append(rows)
    return out


def android_map(b):
    """Header of an Android map record (LoadMapInfo). Big-endian."""
    events = struct.unpack_from('>i', b, 0)[0]
    h = dict(zip(('version', 'shows_name', 'name', 'width', 'height', 'flags', 'colour', 'bgm', 'battle_bgm', 'battle_bg', 'battle_bg_water',
                  'battle_bg_variant', 'battle_bg_water_variant', 'encounters', 'layers'), struct.unpack_from('>BBhhhhI8B', b, 4)))
    p = 4 + struct.calcsize('>BBhhhhI8B')
    cells, planes = h['width'] * h['height'], 0
    for i in range(h['layers']):
        tiles, attributes, second = b[p + 7 * i:p + 7 * i + 3]
        if tiles:
            planes += cells * (2 + bool(attributes) + bool(second))
    p += 7 * h['layers'] + planes
    h['entry'] = struct.unpack_from('>BhhB', b, p)
    p += 6
    h['tilesets'] = [struct.unpack_from('>bB', b, p), struct.unpack_from('>bB', b, p + 2)]
    p += 4
    h['far'] = (b[p + 1], b[p + 2]) if b[p] else None
    p += 3
    h['layer_animation'] = struct.unpack_from('>BBhh', b, p + 1) if b[p] else None
    p += 7 + 4
    n = b[p]
    h['areas'] = [struct.unpack_from('>h5B', b, p + 1 + 7 * i) for i in range(n)]
    p += 1 + 7 * n
    h['left'] = events + 4 - p
    return h


def android_scripts(b):
    """(event, line, bytes) of an Android map record's scripts: behind the map u8 count; per event 63 bytes, s16 count and lines
    with a u8 length (the i-mode records have 60 bytes there). They must end with the record."""
    p = struct.unpack_from('>i', b, 0)[0] + 4
    n, p = b[p], p + 1
    for _ in range(n):
        event = struct.unpack_from('>H', b, p)[0]
        k, p = struct.unpack_from('>h', b, p + 63)[0], p + 65
        for line in range(k):
            yield event, line, b[p + 1:p + 1 + b[p]]
            p += 1 + b[p]
    if p != len(b):
        raise ValueError('map record: scripts end at %d of %d' % (p, len(b)))


def imode_map(b):
    """Header of an i-mode map record (method_190). Big-endian. bytes 11 to 23 were named by comparing with Android."""
    return {'events': struct.unpack_from('>i', b, 0)[0] + 4, 'shows_name': b[4], 'tilesets': [struct.unpack_from('>b', b, 5)[0], struct.unpack_from('>b', b, 6)[0]],
            'palettes': (b[7], b[8]), 'width': b[9], 'height': b[10], 'flags': struct.unpack_from('>h', b, 11)[0], 'colour': struct.unpack_from('>I', b, 13)[0],
            'bgm': b[17], 'battle_bgm': b[18], 'battle_bg': b[19], 'battle_bg_water': b[20], 'battle_bg_variant': b[21], 'battle_bg_water_variant': b[22], 'encounters': b[23], 'entry': tuple(b[24:28]), 'far': (b[28], b[29]),
            'layer_flags': struct.unpack_from('>I', b, 30)[0], 'name': b[35:35 + b[34]].decode('cp932')}


class Chapter:
    """The files of an i-mode chapter: a scratchpad, or ``files`` that are already unpacked."""

    def __init__(self, path='', files=None):
        self.files, self.report = files, {'files': len(files or ()), 'behind': 0, 'behind_used': 0, 'rest': b'', 'damaged': []}
        if files is None:
            with open(path, 'rb') as fh:
                self.files, self.report = scratchpad(fh.read())
        self.name = os.path.basename(path).rsplit('.', 1)[0]

    def section(self, i):
        b = self.files['boot_data.dat']
        a, e = struct.unpack_from('>2I', b, 4 * i)
        return b[a:e]

    def messages(self):
        """[(text, speaker)] of the dialogue: section 14 of boot_data.dat."""
        return message_table(self.section(14))[0]

    def maps(self):
        out = {}
        for pack, rows in enumerate(map_directory(self.section(9))):
            for number, at, size in rows:
                b = self.files.get('mpk%d.dat' % pack, b'')[at:at + size]
                if len(b) == size > 35:
                    out[number] = imode_map(b)
        return out

    def left_over(self):
        """[(place, bytes)]: whole files of an earlier download that a shorter chapter did not overwrite. They have no names."""
        rest, out = self.report['rest'], []
        for m in re.finditer(b'PK\x03\x04', rest):
            n, x = struct.unpack_from('<2H', rest, m.start() + 26)
            stream = zlib.decompressobj(-15)
            try:
                b = stream.decompress(rest[m.start() + 30 + n + x:])
            except zlib.error:
                continue
            tail = stream.unused_data
            if stream.eof and tail[:4] == b'PK\x01\x02' and struct.unpack_from('<I', tail, 16)[0] == zlib.crc32(b):
                out.append((m.start(), b))
        return out

    def sounds(self):
        """{(bank, number): (title, date)}"""
        b = self.files.get('snd.dat')
        return {k: (chunk(v, b'titl').decode('cp932', 'replace'), chunk(v, b'date').decode('ascii', 'replace')) for k, v in songs(b).items()} if b else {}


def map_pack(b):
    """[(place, size, header)] of an i-mode map pack without its directory: each record ends behind its events (u8 count; per
    event 60 bytes, s16 count and scripts with a u8 length)."""
    p, out = 0, []
    while p < len(b):
        h = imode_map(b[p:])
        q = p + h['events']
        n, q = b[q], q + 1
        for _ in range(n):
            q += 60
            k, q = struct.unpack_from('>h', b, q)[0], q + 2
            for _ in range(k):
                q += 1 + b[q]
        out.append((p, q - p, h))
        p = q
    if p != len(b):
        raise ValueError('map pack: record ends at %d of %d' % (p, len(b)))
    return out


def songs(b):
    """{(bank, number): MFi song}: snd.dat holds 3 banks (u32 places) of u16 count, count + 1 u32 places, songs."""
    out = {}
    for bank in range(3):
        base = struct.unpack_from('>I', b, 4 * bank)[0]
        n = struct.unpack_from('>H', b, base)[0]
        at = struct.unpack_from('>%dI' % (n + 1), b, base + 2)
        out.update({(bank, i): b[base + at[i]:base + at[i + 1]] for i in range(n) if at[i + 1] > at[i]})
    return out


def chunk(song, tag):
    """A header chunk of an MFi song: 'melo', u32 size, u16 header size, then chunks of tag, u16 size, bytes."""
    p, end = 13, 10 + struct.unpack_from('>H', song, 8)[0]
    while p + 6 <= end:
        n = struct.unpack_from('>H', song, p + 4)[0]
        if song[p:p + 4] == tag:
            return song[p + 6:p + 6 + n]
        p += 6 + n
    return b''


# ------------------------------------------------------------------ effects of battles
def effect_index(b):
    n = struct.unpack_from('<i', b, 0)[0]
    return [struct.unpack_from('<i', b, struct.unpack_from('<i', b, 4 + 4 * k)[0])[0] for k in range(n)]


def effect_sounds(b, bank, entry):
    """[(frame, sound effect)] of a record of btlefc_sp.dat: layers of type 1 hold events; their second track names sounds
    (section 22), the fourth the colour of the background (MtxEfcData::SetViewParam, BattleClass::BattleMain)."""
    base = struct.unpack_from('<i', b, 4 + 4 * bank)[0]
    p = base + struct.unpack_from('<i', b, base + 4 + 4 * entry)[0]
    sec = struct.unpack_from('<24i', b, p)
    out = []
    for k in range(struct.unpack_from('<i', b, p + sec[0] + 4)[0]):
        kind, _sort, _a, _b, tracks, first = struct.unpack_from('<6h', b, p + sec[1] + 16 * k)
        if kind == 1 and tracks > 1:
            _ch, keys, key = struct.unpack_from('<3h', b, p + sec[2] + 10 * (first + 1))
            for j in range(keys):
                frame, _mode, value = struct.unpack_from('<3h', b, p + sec[3] + 6 * (key + j))
                out.append((frame, struct.unpack_from('<h', b, p + sec[22] + 2 * value)[0]))
    return sorted(out)


# ------------------------------------------------------------------ files
KINDS = [(r'efcimg\d+_\d+_\d+\.dat', 'pictures of effects and weapons'), (r'mon\d+_\d+\.dat', 'pictures of monsters'), (r'fldchr\d+_\d+(_1)?\.dat', 'field sprites'),
         (r'snd\d_\d+\.dat', 'music and sounds'), (r'sndc\d_\d+\.dat', 'music as chiptunes'), (r'mc\d+_\d+\.dat', 'tile sheets'), (r'mpk\d+_\d+\.dat', 'maps'),
         (r'mpkh\d+\.dat', 'map directories'), (r'btlbg\d+_\d+\.dat', 'battle backgrounds'), (r'msg\d+\.dat', 'story texts'), (r'feimg\d+_\d+\.dat|sys_?\w*img\d+_\d+\.dat', 'interface pictures'),
         (r'(bem|bg|bganm|bip|feimg|snd)\.dat|res\.bin|(sysmes|message)\.dat', 'left over from the i-mode version'), (r'(dbgmes|boot_data|system_message)\.dat', 'names and tables'),
         (r'(capk|chara_set|form|bsc|layout|field_constant|field_anm|btlanm_sp|btlefc_sp|sysanm|feanm|feefc)\.(dat|bin)', 'data of maps, battles and screens'),
         (r'(bgm_loop|se_setting)\.dat', 'which sounds repeat'), (r'\w+\.png|\w+\.anmb2', 'title, shop and Java screens'), (r'ver\w*\.txt|url\.txt|e3_param\.dat', 'version and test files')]


def kind(name):
    for pattern, what in KINDS:
        if re.fullmatch(pattern, name):
            return what
    return ''


def squeeze(text):
    return ''.join(text.split())


def checks(obb, chapters):
    """Yield (claim, ok, detail)."""
    names = labels()
    if obb:
        rest = [n for n in obb.files if not kind(n)]
        yield 'every file of the .obb has a known kind', not rest, '%d files %s' % (len(obb.files), rest[:4])
        maps = obb.maps()
        yield 'every map header ends where the events begin', maps and all(m['left'] == 0 for m in maps.values()), '%d maps' % len(maps)
        rows, left = obb.names(11)
        yield 'every name number of a map is in the list of map names', left == 0 and all(0 <= m['name'] < len(rows) for m in maps.values()), '%d names' % len(rows)
        sounds, loops = obb.sounds(), obb.flags('se_setting.dat')
        said = {i for (bank, i), row in sounds.items() if bank == 2 and '(loop)' in row[1]}
        yield 'sounds that the developers call "(loop)" repeat', said and all(loops[i] for i in said), '%d sounds' % len(said)
        present = {int(m[1]) for m in (re.fullmatch(r'snd0_(\d+)\.dat', n) for n in obb.files) if m}
        used = {m['bgm'] for m in maps.values()} - {0, 255}
        yield 'every song that a map names exists', used <= present, '%d songs, %d used by maps' % (len(present), len(used))
        efc = obb.files['btlefc_sp.dat']
        events = [s for b, n in enumerate(effect_index(efc)) for e in range(n) for _f, s in effect_sounds(efc, b, e)]
        yield 'every sound of the battle effects exists', all('snd2_%d.dat' % s in obb.files for s in events if s >= 0), '%d sounds in the records' % len(events)
    for c in chapters:
        yield c.name + ': the scratchpad unpacks to the sizes of its directory', True, '%d files, %d bytes behind them (%d not 0)%s' % (
            c.report['files'], c.report['behind'], c.report['behind_used'], ', damaged: ' + ', '.join(c.report['damaged']) if c.report['damaged'] else '')
        titles = c.sounds()
        got = sum(1 for (bank, i), _t in titles.items() if i < len(names[BANKS[bank]]) and names[BANKS[bank]][i])
        yield c.name + ': every song and sound has a name in the list of the Android version', got == len(titles), '%d of %d' % (got, len(titles))
        for at, b in c.left_over():
            if b[8:12] != b'melo' and struct.unpack_from('>I', b, 0)[0] == 16:
                yield '%s: whole sound file of an earlier download behind it' % c.name, len(songs(b)) > 0, '%d bytes, %d songs and sounds' % (len(b), len(songs(b)))
            else:
                rows = map_pack(b)
                known = {(m['width'], m['height'], m['shows_name']): n for (g, n), m in maps.items() if g == 11} if obb else {}
                yield '%s: whole map pack of an earlier download behind it' % c.name, len(rows) > 0, '%d bytes, %d maps, %d of a size that Finale 1 has on Android' % (
                    len(b), len(rows), sum((h['width'], h['height'], h['shows_name']) in known for _p, _s, h in rows))
        if obb and c.name in SCENARIO:
            ours, theirs = c.messages(), obb.messages(SCENARIO[c.name])
            both = [(squeeze(a[0]), squeeze(b[0])) for a, b in zip(ours, theirs) if a[0] or b[0]]
            same = sum(a == b for a, b in both)
            yield '%s: dialogue as in the Japanese texts of Android' % c.name, same >= 0.95 * len(both), '%d of %d messages, %d numbers' % (same, len(both), len(ours))
            pairs = [(m, maps[SCENARIO[c.name], n]) for n, m in c.maps().items() if (SCENARIO[c.name], n) in maps]
            for key in ('bgm', 'battle_bgm', 'battle_bg', 'battle_bg_water', 'encounters', 'flags', 'shows_name'):
                same = sum(a[key] == b[key] for a, b in pairs)
                yield '%s: %s as in the Android map' % (c.name, key), same >= 0.8 * len(pairs), '%d of %d' % (same, len(pairs))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--obb')
    ap.add_argument('--sp', nargs='*', default=[])
    ap.add_argument('--group', type=int)
    ap.add_argument('--messages', type=int, nargs='?', const=0)
    for flag in ('check', 'files', 'sounds', 'maps'):
        ap.add_argument('--' + flag, action='store_true')
    o = ap.parse_args()
    obb = Android(o.obb) if o.obb else None
    chapters = [Chapter(p) for p in o.sp]
    names = labels()
    if o.check:
        bad = 0
        for claim, ok, detail in checks(obb, chapters):
            bad += not ok
            print('%-4s %s (%s)' % ('ok' if ok else 'BAD', claim, detail))
        sys.exit(bool(bad))
    for source in ([obb] if obb else []) + chapters:
        title = getattr(source, 'name', 'Android')
        if o.files:
            table = collections.defaultdict(list)
            for n, b in source.files.items():
                table[kind(n)].append(len(b))
            for what, sizes in sorted(table.items(), key=lambda x: -sum(x[1])):
                print('%-10s %5d files %11d bytes  %s' % (title, len(sizes), sum(sizes), what or '?'))
        if o.sounds:
            for (bank, i), row in sorted(source.sounds().items()):
                label = names[BANKS[bank]][i] if i < len(names[BANKS[bank]]) else ''
                if source is obb and bank == 2:
                    label = names['android_sound_effects'].get(str(i), label)
                print('%-10s snd%d_%-4d %-34s %s' % (title, bank, i, label, row[1] if source is obb else row[0]))
        if o.messages is not None:
            for i, row in enumerate(source.messages(o.messages) if source is obb else source.messages()):
                if row[0]:
                    print('%-10s %5d %-14s %s' % (title, i, row[3] if source is obb else row[1], (row[2] or row[0] if source is obb else row[0]).replace('\n', ' / ')))
        if o.maps:
            rows = obb.names(11)[0] if source is obb else None
            for key, m in sorted(source.maps().items()):
                if source is obb:
                    if o.group is not None and key[0] != o.group:
                        continue
                    name = rows[m['name']][1] or names['maps'].get(rows[m['name']][0], '')
                else:
                    name = m['name']
                print('%-10s %-12s %-34s %3d x %-3d song %-3d (%s) battle %d' % (title, key, name, m['width'], m['height'], m['bgm'],
                      names['music'][m['bgm']] if m['bgm'] < 50 else '-', m['battle_bgm']))


if __name__ == '__main__':
    main()
