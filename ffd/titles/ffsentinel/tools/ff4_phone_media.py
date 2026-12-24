#!/usr/bin/env python3
"""Final Fantasy IV and The After Years for Japanese phones: maps, events and pictures.

  python3 -B tools/ff4_phone_media.py FILE --maps                    every map with its header, points and encounters
  python3 -B tools/ff4_phone_media.py FILE --map 12 [--png OUT.png]  one map: people, points and scripts; or its picture
  python3 -B tools/ff4_phone_media.py FILE --pictures                every picture file with its size and palettes
  python3 -B tools/ff4_phone_media.py FILE --all DIR                 maps and pictures as PNG (keep them out of the repository)
  python3 -B tools/ff4_phone_media.py FILE --check                   every map record must end where its file ends, and so on

FILE as in ff4_phone.py. Layouts from Field.LoadFieldMap, EventDataInit, ScriptFunc, ConditionCheck and PaletteCtrl.ReadPackImage of
the S!-appli program, which kept its names (docs/games/ff4-phone.md). All numbers of maps and pictures are big-endian.
Read-only, standard library only. Prints your own files; keep the output out of the repository (clean-room rule).
"""
import argparse, collections, json, os, struct, sys, zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff4_phone as P

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'ff4_phone_event_commands.json')
u16 = lambda b, p: b[p] << 8 | b[p + 1]
s16 = lambda b, p: struct.unpack_from('>h', b, p)[0]


# -- pictures ------------------------------------------------------------------------------------------------------------------------
class Picture:
    """Colour numbers of ``w`` x ``h`` dots, the palette as (r, g, b) and the number that is transparent, or None."""

    def __init__(self, w, h, dots, palette, clear): self.w, self.h, self.dots, self.palette, self.clear = w, h, dots, palette, clear

    def png(self, palette=None):
        p = palette or self.palette; part = lambda k, d: struct.pack('>I', len(d)) + k + d + struct.pack('>I', zlib.crc32(k + d))
        rows = b''.join(b'\0' + self.dots[y * self.w:(y + 1) * self.w] for y in range(self.h)); p = (list(p) + [(0, 0, 0)] * 256)[:256]
        clear = part(b'tRNS', bytes(0 if i == self.clear else 255 for i in range(256))) if self.clear is not None else b''
        return b'\x89PNG\r\n\x1a\n' + part(b'IHDR', struct.pack('>2I5B', self.w, self.h, 8, 3, 0, 0, 0)) + part(b'PLTE', b''.join(map(bytes, p))) + clear + part(b'IDAT', zlib.compress(rows, 6)) + part(b'IEND', b'')


def triples(b): return [tuple(b[k:k + 3]) for k in range(0, len(b) - 2, 3)]


def _lzw(b, bits, size):
    """The dots of a GIF."""
    clear, stop = 1 << bits, (1 << bits) + 1; table = [bytes((i,)) for i in range(clear)] + [b'', b'']; width = bits + 1; have = value = 0; last = None; out = bytearray()
    for c in b:
        value |= c << have; have += 8
        while have >= width:
            k = value & (1 << width) - 1; value >>= width; have -= width
            if k == clear: table = table[:clear + 2]; width = bits + 1; last = None; continue
            if k == stop: return bytes(out)
            if k < len(table): word = table[k]
            elif k == len(table) and last: word = last + last[:1]
            else: raise ValueError('GIF: code %d' % k)
            out += word
            if last is not None and len(table) < 4096:
                table.append(last + word[:1])
                if len(table) == 1 << width and width < 12: width += 1
            last = word
            if len(out) >= size: return bytes(out)
    return bytes(out)


def _gif(b):
    flags = b[10]; p = 13; palette, clear, out = [], None, None
    if flags & 128: n = 3 << (flags & 7) + 1; palette = triples(b[p:p + n]); p += n
    w, h = struct.unpack_from('<2H', b, 6)
    while b[p] != 0x3B:
        if b[p] == 0x21:
            if b[p + 1] == 0xF9 and b[p + 3] & 1: clear = b[p + 6]
            p += 2
            while b[p]: p += b[p] + 1
            p += 1
        elif b[p] == 0x2C:
            x, y, iw, ih, f = struct.unpack_from('<4HB', b, p + 1); p += 10
            if f & 128: n = 3 << (f & 7) + 1; palette = triples(b[p:p + n]); p += n
            bits = b[p]; p += 1; data = bytearray()
            while b[p]: data += b[p + 1:p + 1 + b[p]]; p += b[p] + 1
            p += 1; dots = _lzw(data, bits, iw * ih)
            if len(dots) != iw * ih: raise ValueError('GIF: %d of %d dots' % (len(dots), iw * ih))
            if f & 64:
                order = [*range(0, ih, 8), *range(4, ih, 8), *range(2, ih, 4), *range(1, ih, 2)]; lines = [None] * ih
                for k, to in enumerate(order): lines[to] = dots[k * iw:(k + 1) * iw]
                dots = b''.join(lines)
            if (x, y, iw, ih) != (0, 0, w, h):
                full = bytearray([clear or 0]) * (w * h)
                for k in range(ih): full[(y + k) * w + x:(y + k) * w + x + iw] = dots[k * iw:(k + 1) * iw]
                dots = bytes(full)
            out = out or Picture(w, h, dots, palette, clear)
        else: raise ValueError('GIF: block %02X' % b[p])
    return out


def _png(b):
    p, data, palette, clear = 8, b'', [], None
    while p < len(b):
        n = struct.unpack_from('>I', b, p)[0]; kind, d = b[p + 4:p + 8], b[p + 8:p + 8 + n]; p += 12 + n
        if kind == b'IHDR': w, h, depth, colour, _c, _f, laced = struct.unpack('>2I5B', d)
        elif kind == b'PLTE': palette = triples(d)
        elif kind == b'tRNS': clear = d.find(0) if 0 in d else None
        elif kind == b'IDAT': data += d
        elif kind == b'IEND': break
    if colour != 3 or laced: raise ValueError('PNG: kind %d' % colour)
    raw = zlib.decompress(data); z = (w * depth + 7) // 8; line = bytearray(z); out = bytearray()
    for y in range(h):
        how, q = raw[y * (z + 1)], bytearray(raw[y * (z + 1) + 1:(y + 1) * (z + 1)])
        for x in range(z):
            a, up, c = (q[x - 1], line[x], line[x - 1]) if x else (0, line[x], 0)
            if how == 1: q[x] = q[x] + a & 255
            elif how == 2: q[x] = q[x] + up & 255
            elif how == 3: q[x] = q[x] + (a + up >> 1) & 255
            elif how == 4: e = a + up - c; q[x] = q[x] + min((abs(e - a), 0, a), (abs(e - up), 1, up), (abs(e - c), 2, c))[2] & 255
        line = q; dots = bytes(v >> s & (1 << depth) - 1 for v in q for s in range(8 - depth, -1, -depth)) if depth < 8 else bytes(q); out += dots[:w]
    return Picture(w, h, bytes(out), palette, clear)


def _bmp(b):
    at, size, w, h, _planes, bits = struct.unpack_from('<2I2i2H', b, 10); n = struct.unpack_from('<I', b, 46)[0] or 1 << bits
    if bits not in (1, 4, 8) or struct.unpack_from('<I', b, 30)[0]: raise ValueError('BMP: %d bit' % bits)
    palette = [(b[k + 2], b[k + 1], b[k]) for k in range(14 + size, min(14 + size + 4 * n, at), 4)]; z = (w * bits + 31 >> 5) * 4
    rows = [b[at + z * y:at + z * (y + 1)] for y in range(abs(h))][::1 if h < 0 else -1]
    if bits < 8: rows = [bytes(v >> s & (1 << bits) - 1 for v in r for s in range(8 - bits, -1, -bits)) for r in rows]
    return Picture(w, abs(h), b''.join(r[:w] for r in rows), palette, None)


def image(b):
    if b[:3] == b'GIF': return _gif(b)
    if b[:4] == b'\x89PNG': return _png(b)
    if b[:2] == b'BM': return _bmp(b)
    raise ValueError('no picture: ' + b[:8].hex(' '))


def with_palettes(b):
    """i-mode: u16 places, then the picture and its other palettes. -> [bytes]"""
    n = u16(b, 0) // 2; at = [u16(b, 2 * k) for k in range(n)]
    if at[-1] != len(b): raise ValueError('picture ends at %d of %d' % (at[-1], len(b)))
    return [b[p:q] for p, q in zip(at, at[1:])]


PACKS = {'fcp/cpk.dat': 'tileset', 'fchp/chpk.dat': 'figure', 'fap/fpk.dat': 'face'}
LISTS = {'ene/ene': 'monster', 'btl/bg/bg': 'background'}


def _long_places(b, at):
    """u24 places, the first of them says how many there are; the last is the end."""
    n = (int.from_bytes(b[at:at + 3], 'big') - at) // 3; p = [int.from_bytes(b[at + 3 * k:at + 3 * k + 3], 'big') for k in range(n)]
    if p[-1] != len(b): raise ValueError('list ends at %d of %d' % (p[-1], len(b)))
    return [b[x:y] for x, y in zip(p, p[1:])]


class Phone:
    """One archive on top of others: ``files`` of a scenario, then of its chapter."""

    def __init__(self, *archives):
        self.files = {}
        for a in archives: self.files.update(a)
        self.archives = archives; self._pictures = {}

    # -- maps
    def map_files(self):
        """{number: record}; a later archive goes before an earlier one."""
        out = {}
        for a in self.archives:
            b = a.get('fmp/mpidx.dat')
            if b is None: continue
            n = struct.unpack_from('<H', b)[0]; numbers = struct.unpack_from('<%dH' % n, b, 2)
            if len(b) != 2 + 2 * n: raise ValueError('mpidx.dat')
            parts = P.packed(a['fmp/mpk.dat'], True)[0] if 'fmp/mpk.dat' in a else [a.get('fmp/mpk.dat_0_%d' % k) for k in range(n)]
            out.update({k: b for k, b in zip(numbers, parts) if b})
        return out

    # -- pictures
    def pictures(self):
        """{(kind, number): [picture, palette, ...] as bytes}"""
        if self._pictures: return self._pictures
        out = {}
        for a in self.archives:
            loose = collections.defaultdict(dict)
            for name, b in a.items():
                stem, _, tail = name.partition('.dat_') if '.dat_' in name else (name, '', '')
                if stem + '.dat' in PACKS and tail:
                    group, number, part = map(int, tail.split('_')); loose[PACKS[stem + '.dat'], number][part] = b
                elif name in PACKS:
                    for number, q in enumerate(P.packed(b, True)[0]):
                        if len(q) > 12: out[PACKS[name], number] = with_palettes(q)
                elif name in LISTS:
                    for number, q in enumerate(_long_places(b, 2 if name == 'ene/ene' else 0)):
                        if q: out[LISTS[name], number] = with_palettes(q)
                else:
                    for base, kind in LISTS.items():
                        if name.startswith(base + '_'): number, part = map(int, name[len(base) + 1:].split('_')); loose[kind, number][part] = b
                    if b[:3] == b'GIF' or b[:4] == b'\x89PNG' or b[:2] == b'BM': out['file', name] = [b]
            for key, parts in loose.items(): out[key] = [parts.get(k, b'') for k in range(max(parts) + 1)]
        self._pictures = out
        return out

    def picture(self, kind, number, palette=0):
        """(Picture, palette in use)"""
        parts = self.pictures().get((kind, number)) or getattr(self, 'others', {}).get((kind, number))
        if not parts or not parts[0]: return None
        im = image(parts[0]); p = list(im.palette)
        if palette and palette < len(parts):
            new = triples(parts[palette]); p[:len(new)] = new[:len(p)] if len(p) < len(new) else new
        return im, p


# -- maps ----------------------------------------------------------------------------------------------------------------------------
KINDS = 'person', 'area', 'tiles', 'chest', 'door', 'start', 'battle', '7', 'timer'


def field_map(b):
    m = {'name': b[:32].split(b'\0')[0].decode('cp932'), 'shows_name': b[32], 'tilesets': (b[33], b[34]), 'palettes': (b[35], b[36]), 'width': b[37], 'height': b[38], 'outside': s16(b, 39),
         'song': struct.unpack_from('b', b, 41)[0], 'battle_song': b[42], 'background': b[43], 'water_background': b[44], 'encounter_rate': b[45], 'alarm': b[46], 'start': tuple(b[47:51]), 'flags': u16(b, 51)}
    n = m['width'] * m['height']; f = m['flags']; p = 54; events = b[53]; layers = [[0] * n, [0] * n]
    if m['tilesets'][0] == 255 or m['tilesets'][1] == 255:                      # one tileset: a byte a tile
        for i in range(n):
            for k in (0, 1):
                if f >> k & 1: layers[k][i] = b[p]; p += 1
    elif f & 3 == 3:
        for i in range(n): v = int.from_bytes(b[p:p + 3], 'big'); layers[0][i], layers[1][i] = v & 0x3FF, v >> 12 & 0x3FF; p += 3
    else:
        for i in range(n): layers[0 if f & 1 else 1][i] = u16(b, p) & 0x3FF; p += 2
    m['layers'] = layers; m['ground'] = []
    for _ in range(2 if f & 8 else 1): m['ground'].append(b[p:p + n]); p += n
    count = b[p]; p += 1; m['encounters'] = [(b[p + 4 * k], b[p + 4 * k + 1], u16(b, p + 4 * k + 2)) for k in range(count)]; p += 4 * count; m['events'] = []
    for _ in range(events):
        e, lines = b[p:p + 34], u16(b, p + 34); p += 36; script = []
        for _ in range(lines): script.append((b[p], b[p + 2:p + 2 + b[p + 1]])); p += 2 + b[p + 1]
        m['events'].append((e, script))
    m['end'] = p
    return m


def maps(phone):
    return {k: field_map(b) for k, b in sorted(phone.map_files().items())}


def map_picture(phone, m):
    """(w, h, RGB rows): both layers with their tilesets, 16 x 16 dots a tile, tiles numbered in rows of 16; first frame of moving tiles."""
    sets = []
    for number, palette in zip(m['tilesets'], m['palettes']):
        got = phone.picture('tileset', number, palette) if number != 255 else None
        if got:
            im, p = got; p = [bytes(c) for c in p] + [b'\0\0\0'] * (256 - len(p)); sets.append((im, p, im.clear if im.clear is not None else 0))
        else: sets.append(None)
    w, h = m['width'], m['height']; rows = [bytearray(48 * w) for _ in range(16 * h)]; cache = {}
    for layer in m['layers']:
        for i, t in enumerate(layer):
            if t not in cache:
                s = sets[t >> 8] if t >> 8 < 2 else None; cache[t] = None
                if s and (t & 255) < s[0].w // 16 * (s[0].h // 16):
                    im, p, clear = s; per = im.w // 16; x, y = (t & 255) % per * 16, (t & 255) // per * 16; lines = [im.dots[(y + k) * im.w + x:(y + k) * im.w + x + 16] for k in range(16)]
                    cache[t] = [(b''.join(p[c] for c in q), None if clear not in q else [k for k, c in enumerate(q) if c != clear]) for q in lines]
            tile = cache[t]
            if tile is None: continue
            x, y = i % w * 48, i // w * 16
            for k, (line, some) in enumerate(tile):
                if some is None: rows[y + k][x:x + 48] = line
                else:
                    r = rows[y + k]
                    for c in some: r[x + 3 * c:x + 3 * c + 3] = line[3 * c:3 * c + 3]
    return 16 * w, 16 * h, rows


def rgb_png(w, h, rows):
    part = lambda k, d: struct.pack('>I', len(d)) + k + d + struct.pack('>I', zlib.crc32(k + d))
    return b'\x89PNG\r\n\x1a\n' + part(b'IHDR', struct.pack('>2I5B', w, h, 8, 2, 0, 0, 0)) + part(b'IDAT', zlib.compress(b''.join(b'\0' + bytes(r) for r in rows), 6)) + part(b'IEND', b'')


# -- animation ------------------------------------------------------------------------------------------------------------------------
def animation(b, p=0):
    """AnmCtrl.Load: {'pictures': [number], 'cuts': [(x, y, w, h, picture)], 'moves': [{'loop': (from, times), 'frames': [(time, [part])]}], 'end'}.
    part = (cut, x, y, flips, strength) or ('box', x, y, w, h, colour). flips: 1 across, 2 down, 4 turned."""
    def three(q): return b[q] << 16 | b[q + 1] << 8 | b[q + 2]
    def signed(v, bits): return -(v & (1 << bits) - 1) if v >> bits & 1 else v & (1 << bits) - 1
    n, listed = b[p], b[p + 1]; p += 2; pictures = [u16(b, p + 2 * k) for k in range(n)] if listed else list(range(n)); p += 2 * n if listed else 0; cuts = []; moves = []; count = b[p]; p += 1
    for _ in range(count): v = three(p); cuts.append((signed(v, 9), signed(v >> 10, 9), b[p + 3], b[p + 4], v >> 20)); p += 5
    count = b[p]; p += 1
    for _ in range(count):
        frames, loop = b[p], (0, 0); p += 1; m = []
        if frames & 128: loop = b[p], b[p + 1]; p += 2
        for _ in range(frames & 127):
            time, parts = b[p], b[p + 1]; p += 2; f = []
            for _ in range(parts):
                cut, v = b[p], three(p + 1); p += 4
                if cut == 255: f.append(('box', signed(v, 11), signed(v >> 12, 11), b[p], b[p + 1], three(p + 2))); p += 5
                else:
                    strength = 255
                    if v >> 23: strength = b[p]; p += 1
                    f.append((cut, signed(v, 9), signed(v >> 10, 9), v >> 20 & 7, strength))
            m.append((time, f))
        moves.append({'loop': loop, 'frames': m})
    return {'pictures': pictures, 'cuts': cuts, 'moves': moves, 'end': p}


def draw_frame(anim, move, frame, sheets, size, origin=(0, 0)):
    """RGBA bytes of one frame. sheets: [(Picture, palette) or None] in the order of anim['pictures']."""
    w, h = size; out = bytearray(4 * w * h)
    def dot(x, y, c, a):
        if 0 <= x < w and 0 <= y < h:
            q = 4 * (y * w + x)
            if a == 255 or not out[q + 3]: out[q:q + 4] = bytes((*c, a))
            else: out[q:q + 3] = bytes((o * (255 - a) + n * a) // 255 for o, n in zip(out[q:q + 3], c))
    for part in anim['moves'][move]['frames'][frame][1]:
        if part[0] == 'box':
            _b, x, y, bw, bh, c = part
            for j in range(bh):
                for i in range(bw): dot(origin[0] + x + i, origin[1] + y + j, (c >> 16, c >> 8 & 255, c & 255), 255)
            continue
        cut, x, y, flips, strength = part
        if cut >= len(anim['cuts']): continue
        cx, cy, cw, ch, k = anim['cuts'][cut]; got = sheets[k] if k < len(sheets) else None
        if not got: continue
        im, pal = got; clear = im.clear
        for j in range(ch):
            for i in range(cw):
                sx, sy = cx + (cw - 1 - i if flips & 1 else i), cy + (ch - 1 - j if flips & 2 else j)
                if 0 <= sx < im.w and 0 <= sy < im.h:
                    c = im.dots[sy * im.w + sx]
                    if c != clear: dot(origin[0] + x + (j if flips & 4 else i), origin[1] + y + (i if flips & 4 else j), pal[c] if c < len(pal) else (0, 0, 0), strength)
    return bytes(out)


def backgrounds(phone):
    """[(number, animation, palette)] of the battle backgrounds (Battle.LoadBtlBg); the picture file has the numbers that the animation names."""
    t, b = phone.files.get('btl/bg/bgtbl.bin'), phone.files.get('btl/bg/bganm')
    if not t or not b: return []
    return [(i, t[2 + 2 * i], t[3 + 2 * i]) for i in range(u16(t, 0))]


def background(phone, number):
    """RGBA, 240 x 152"""
    _i, move, palette = backgrounds(phone)[number]; b = phone.files['btl/bg/bganm']; anim = animation(b, u16(b, 2 * move))
    return draw_frame(anim, 0, 0, [phone.picture('background', k, palette) for k in anim['pictures']], (240, 152)) if anim['moves'] else None


# -- worlds --------------------------------------------------------------------------------------------------------------------------
WORLDS = 'earth', 'luna', 'under'


def worlds(phone):
    """{index: {'width', 'height', 'tiles', ...}} of World.Set_WorldMap: earth, moon, underworld; tiles of 16 x 16 in a sheet of 16 a row."""
    out = {}
    for k, name in enumerate(WORLDS):
        b = phone.files.get('wld/map/%s.bin' % name)
        if b: w, h = u16(b, 0), u16(b, 2); out[k] = {'name': name, 'width': w, 'height': h, 'tiles': b[4:4 + w * h], 'rest': len(b) - 4 - w * h}
    return out


def world_table(phone):
    """wld/data/WorldData_List.bin (World.Load_W_MapChange_BBG): the doors of each world and more. The After Years has shorter rows."""
    b = phone.files.get('wld/data/WorldData_List.bin')
    if not b: return None
    later = P.after_years(phone.files); p, out = 8 if later else 10, {'backgrounds': list(struct.unpack_from('8b', b)), 'doors': []}
    for _ in range(3):
        n = b[p]; p += 1; rows = []
        for _ in range(n):
            row = dict(x=b[p], y=b[p + 1], width=b[p + 2], height=b[p + 3])
            if later: row['map'] = u16(b, p + 5); p += 7
            else: row.update(map=u16(b, p + 7), flag=u16(b, p + 9), back=(b[p + 11], b[p + 12])); p += 13        # flag 1000: always there
            rows.append(row)
        out['doors'].append(rows)
    out['sky'], out['fog'] = list(b[p:p + 6]), [b[p + 6 + 3 * k:p + 9 + 3 * k].hex() for k in range(3)]; p += 15; out['songs'] = list(struct.unpack_from('3b', b, p)); p += 3
    if not later:
        out['links'] = [struct.unpack_from('>4B3H', b, p + 10 * k) for k in range(4)]; p += 40; out['flags'] = struct.unpack_from('>3H', b, p); p += 6
        n = b[p]; p += 1; out['events'] = [struct.unpack_from('>6BH', b, p + 8 * k) for k in range(n)]; p += 8 * n
    out['end'] = p; return out


def world_encounters(phone):
    """81 squares (0 to 63 earth, 64 to 79 underworld, 80 moon) with the number of a group and a rate; {group: [(weight, formation, moon phase or 4 for any)]}.
    The After Years has one rate for all squares."""
    b = phone.files.get('wld/data/W_Encount.ewb')
    if not b: return None
    p = 81; later = P.after_years(phone.files); rates = [b[81]] * 81 if later else list(b[81:162]); p = 82 if later else 162; n, p, groups = b[p], p + 1, {}
    for _ in range(n):
        number, _usual, count = b[p:p + 3]; p += 3; rows = []
        for _ in range(count): _k, _x, weight, moon, form = struct.unpack_from('<4BH', b, p); p += 6; rows.append((weight, form, moon))
        groups[number] = rows
    return {'squares': list(b[:81]), 'rates': rates, 'groups': groups, 'end': p}


def world_picture(phone, k):
    """(w, h, RGB rows); luna has a sheet of its own"""
    m = worlds(phone)[k]; b = phone.files.get('wld/bmp/%s_M.bmp' % m['name'])
    if b is None: return None
    im = image(b); pal = [bytes(c) for c in im.palette]; pal += [b'\0\0\0'] * (256 - len(pal)); per = im.w // 16; tile = {}
    for t in set(m['tiles']):
        x, y = t % per * 16, t // per * 16; tile[t] = [b''.join(pal[c] for c in im.dots[(y + r) * im.w + x:(y + r) * im.w + x + 16]) for r in range(16)] if y + 16 <= im.h else [b'\0' * 48] * 16
    return 16 * m['width'], 16 * m['height'], [b''.join(tile[t][r] for t in m['tiles'][y * m['width']:(y + 1) * m['width']]) for y in range(m['height']) for r in range(16)]


# -- events --------------------------------------------------------------------------------------------------------------------------
with open(DATA, encoding='utf-8') as _f: BOOK = json.load(_f)
COMMANDS = {int(k): v for k, v in BOOK['commands'].items()}
SIZE = {'B': 1, 'b': 1, 'W': 2, 'w': 2, 'l': 4}


def operands(op, d):
    """{name: number, list or bytes}; raises ValueError when the command does not end where its data ends."""
    out, p = {}, 0
    for field in COMMANDS[op]['operands'].split():
        kind, name = field.split(':')
        if kind[-1] == '?':
            if p == len(d): out[name] = 0; continue
            kind = kind[:-1]
        n, letter = int(kind[:-1] or 1), kind[-1]
        if letter == '*': out[name] = d[p:]; p = len(d); continue
        v = struct.unpack_from('>%d%s' % (n, letter.replace('W', 'H').replace('w', 'h')), d, p); p += n * SIZE[letter]; out[name] = v[0] if n == 1 else list(v)
    if p != len(d): raise ValueError('command %d: %d of %d bytes' % (op, p, len(d)))
    return out


def condition(about, d):
    names = BOOK['conditions']
    if about == 0:
        bank, number, how, var, other = struct.unpack_from('>BhBBb', d); value = struct.unpack_from('>i', d, 6)[0]
        return 'number %d of bank %d %s %s' % (number, bank, BOOK['compare'][how], 'number %d of bank %d' % (value, other) if var == 1 else value)
    what, more = s16(d, 0), d[2]
    if about == 1: return 'flag %d (%s) is %s' % (what, BOOK['flag_banks'][min(more & 127, 4)], 'on' if more & 128 else 'off')
    return '%s %d, %d' % (names[about] if about < len(names) else 'test %d' % about, what, more)


def messages(phone):
    """[(speaker, text)] of the chapter. Final Fantasy IV: 150 names of speakers, then text with a speaker; The After Years: text alone."""
    b = phone.files.get('fld/message.dat')
    if not b: return []
    def read(p, head):
        n = struct.unpack_from('<h', b, p)[0]; q = p + 2 + head; return b[p + 2] if head else 0, b[q:q + max(n, 0)].decode('cp932', 'replace').replace('\r', ''), q + max(n, 0)
    if P.after_years(phone.files):
        p, out = 0, []
        while p < len(b): _s, t, p = read(p, 0); out.append(('', t))
    else:
        p, names, out = 0, [], []
        for _ in range(150): _s, t, p = read(p, 0); names.append(t)
        while p < len(b): s, t, p = read(p, 1); out.append((names[s] if s else '', t))
    if p != len(b): raise ValueError('messages end at %d of %d' % (p, len(b)))
    return out


def words(op, d, said=()):
    if op not in COMMANDS: return 'command %d: %s' % (op, d.hex(' '))
    try: v = operands(op, d)
    except (ValueError, struct.error): return '%s, with other data than on the phones: %s' % (COMMANDS[op]['name'], d.hex(' '))      # the PSP gave a few commands other operands
    if op == 61: v['test'] = condition(v['about'], v['test']); v['about'] = ''
    if 'message' in v and 0 <= v['message'] < len(said): who, t = said[v['message']]; v['message'] = '%d %s"%s"' % (v['message'], who + ': ' if who else '', t.replace('\n', ' / '))
    return COMMANDS[op]['words'].format(**{k: x.hex(' ') if isinstance(x, bytes) else x for k, x in v.items()}).replace('  ', ' ')


def chest(e, later=False):
    """{'flag', 'kind' (0 item, 1 gil, 2 nothing), 'what', 'battle' or None}. ``later``: The After Years, which has one byte for the flag."""
    p = 23 if later else 24; fight = s16(e, p + 6)
    return {'flag': e[22] if later else s16(e, 22), 'kind': e[p], 'what': s16(e, p + 1), 'battle': fight if fight != -1 else None}


def point(e, later=False):
    """One line about a point of a map: what it is, where, and when it is there."""
    kind = KINDS[e[5]] if e[5] < len(KINDS) else str(e[5]); s = '%s %d at %d,%d' % (kind, e[0], e[1], e[2])
    if e[5] == 0: s += ' picture %d/%d' % (s16(e, 18) - 1, e[20])
    if e[5] == 3: c = chest(e, later); s += ', flag %d: %s %d%s' % (c['flag'], ('item', 'gil', 'nothing')[min(c['kind'], 2)], c['what'], ', battle %d' % c['battle'] if c['battle'] is not None else '')
    if e[5] == 4: s += ' to %s at %d,%d' % ('this map' if s16(e, 22) == -1 else 'map %d' % s16(e, 22), e[25], e[26])
    return s + (' if ' + condition(e[7], e[8:18]) if e[6] else '')


# -- files ---------------------------------------------------------------------------------------------------------------------------
def phones(path, below=None):
    """[(name, Phone)]: each archive of a file. A scenario lies on its chapter; ``below`` is a file that holds the chapter when this one does not.

    The S!-appli dump has the base files of chapter 0 only; chapter 3 is in the i-mode dump of 2011. Pictures that neither has are taken from
    the other scenarios of the file, then from ``below``: the numbers mean the same picture, but its drawing may be of another chapter."""
    a = P.open_file(path); d = dict(a); base = dict(P.open_file(below)).get('chapter') if below else None
    if 'chapter' in d: return [('chapter', Phone(d['chapter']))] + ([('scenario', Phone(d['chapter'], d['scenario']))] if 'scenario' in d else [])
    out = []
    for n, f in a:
        chapter = [base] if base and n[0] == '3' else [d['000']] if '000' in d and n != '000' else []
        q = Phone(*chapter, f); q.others = {}; q.own_text = n[0] == '0' or bool(base and n[0] == '3'); out.append((n, q))
    pool = {}
    for _n, q in out:
        for key, parts in Phone(q.archives[-1]).pictures().items(): pool.setdefault(key, parts)
    if base:
        for key, parts in Phone(base).pictures().items(): pool.setdefault(key, parts)
    for _n, q in out: q.others = pool
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('file'); ap.add_argument('--with', dest='below', help='i-mode dump of 2011: the chapter of the scenarios 301 to 324, and five tilesets'); ap.add_argument('--archive', help='only this archive, such as 101 or scenario')
    ap.add_argument('--maps', action='store_true'); ap.add_argument('--map', type=int); ap.add_argument('--png'); ap.add_argument('--pictures', action='store_true'); ap.add_argument('--all'); ap.add_argument('--check', action='store_true')
    q = ap.parse_args(); bad = 0; count = collections.Counter()
    for name, phone in phones(q.file, q.below):
        if q.archive not in (None, name): continue
        own = Phone(phone.archives[-1]).map_files(); said = messages(phone) if getattr(phone, 'own_text', True) else []
        if q.maps:
            for k, m in maps(phone).items():
                if k in own: print('%s %5d %-24s %3d x %-3d tilesets %s song %d, %d points, %d scripts, encounters %s' % (name, k, m['name'], m['width'], m['height'], m['tilesets'], m['song'], len(m['events']), sum(bool(s) for _e, s in m['events']), m['encounters']))
        if q.map in own:
            m = field_map(own[q.map])
            if q.png:
                with open(q.png, 'wb') as f: f.write(rgb_png(*map_picture(phone, m)))
                continue
            print(name, q.map, {k: v for k, v in m.items() if k not in ('layers', 'ground', 'events', 'end')})
            for e, s in m['events']:
                print('\n' + point(e, P.after_years(phone.files))); [print('  %3d %s' % (i, words(op, d, said))) for i, (op, d) in enumerate(s)]
        if q.pictures:
            for (kind, number), parts in Phone(phone.archives[-1]).pictures().items():
                if parts and parts[0]: im = image(parts[0]); print('%s %-10s %-24s %d x %d, %d palettes' % (name, kind, number, im.w, im.h, len(parts)))
        if q.all:
            for k, b in own.items():
                os.makedirs(os.path.join(q.all, name, 'maps'), exist_ok=True)
                with open(os.path.join(q.all, name, 'maps', '%04d.png' % k), 'wb') as f: f.write(rgb_png(*map_picture(phone, field_map(b))))
            for (kind, number), parts in Phone(phone.archives[-1]).pictures().items():
                if not parts or not parts[0]: continue
                os.makedirs(os.path.join(q.all, name, kind), exist_ok=True)
                for k in range(len(parts)):
                    if k and not parts[k]: continue
                    im, p = phone.picture(kind, number, k)
                    with open(os.path.join(q.all, name, kind, '%s_%d.png' % (str(number).replace('/', '_'), k)), 'wb') as f: f.write(im.png(p))
        if q.check:
            for k, b in own.items():
                try:
                    m = field_map(b); count['maps'] += 1; count['points'] += len(m['events'])
                    if m['end'] != len(b): raise ValueError('ends at %d of %d' % (m['end'], len(b)))
                    for e, s in m['events']:
                        for op, d in s: operands(op, d); words(op, d, said); count['commands'] += 1
                        point(e)
                except (ValueError, struct.error, IndexError, KeyError) as x: bad += 1; print('FAIL %s map %d: %r' % (name, k, x))
            for key, parts in Phone(phone.archives[-1]).pictures().items():
                if parts and parts[0]:
                    try: image(parts[0]); count['pictures'] += 1
                    except (ValueError, IndexError) as x: bad += 1; print('FAIL %s %s: %r' % (name, key, x))
            count['messages'] += len(said)
    if q.check: print('%s %s' % ('FAIL' if bad else 'ok  ', ', '.join('%d %s' % (v, k) for k, v in count.items())))
    return bad


if __name__ == '__main__':
    try: sys.exit(1 if main() else 0)
    except BrokenPipeError: sys.exit(0)
