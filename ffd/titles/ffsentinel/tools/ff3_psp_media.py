#!/usr/bin/env python3
"""Final Fantasy III for PSP (USA, PSN): 2D pictures, the gallery, textures, sounds and effects.

  python3 tools/ff3_psp_media.py DISC.chd --check              every picture file, texture, bank of sounds and effect to its last byte
  python3 tools/ff3_psp_media.py DISC.chd --list               the 2D files with their pictures and moving parts
  python3 tools/ff3_psp_media.py DISC.chd --gallery            the gallery's pictures and songs with their titles
  python3 tools/ff3_psp_media.py DISC.chd --effect 331         one effect: parts, lives, films, what starts when
  python3 tools/ff3_psp_media.py DISC.chd --draw DIR [WORD]    2D pictures whose name holds WORD, and their pieces put together, as PNG, not for Git
  python3 tools/ff3_psp_media.py DISC.chd --sound DIR [WORD]   short sounds as WAV, songs as they stand (ATRAC3plus in RIFF: .at3), not for Git

Forms (HIGH where --check says so):
  RSSA: 'RSSA', name of 28 bytes, 12 zero bytes, u16 moving pieces, u16 pictures, four places: of the pieces' places, their sizes, the pictures' places, their sizes.
    A picture is Sony's GIM. A piece is 'SSAD' (SpriteStudio): u32 20000h, 0, last frame, 0, parts, frames a second, 1,000 (what stands for one).
    A part begins with PART; then fields of four letters: NAME, AREA (left, top, right, bottom on the picture), ORGX, ORGY, MYID, PAID (whose child, -1 none), CHID,
    PCID, SUCD as u32 bytes and the bytes; the moving ones as u32 bytes, u32, u32 10000 and the bytes: 0 when still, else u32 keys and the keys: 28 bytes (u32 frame,
    i32 value in thousandths, how it goes on), for HIDE, FLPH and FLPV 8 (u32 frame, u32 value).
  gallery_illust.bin: 100 rows of u32 title, u16 picture (2D/g_NNN), u16 wide, high, ...; the two lists of songs: 59 rows of u32 title, u16 song.
  Sounds: an archive of the waves (Sony's ADPCM), PPEF and PPHD; its list PPVA has place, rate and bytes of every wave.
  Effects: the cartridge's EFCT with three classes of its own for what it draws (floats in place of 20.12); a sequence is the cartridge's. A picture is a GIM or a TGA.
Read-only on its input.
"""
import argparse
import collections
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff3_nds as F
import ff3_nds_effects as E
import ff3_psp as P
from ff1_psp_media import gim
from ff2_psp_media import adpcm
from nds_2d import png

STILL = ('NAME', 'AREA', 'ORGX', 'ORGY', 'MYID', 'PAID', 'CHID', 'PCID', 'SUCD')
SWITCHES = ('HIDE', 'FLPH', 'FLPV')
CLASSES = {'cef0080548025945b437c37c51937828': 'particles', '9d930b72bb3cd9498e9f161c51421fa0': 'particles 3', '69ae3fd99eadb648a8d35e313bc3c9d4': 'model',
           'b81a5163853f5641bcc48a918e5a9df3': 'sequence'}
SHARED = ('common_resource.chain.mgz', 'battle_resource.chain.mgz')
SPOKEN = ('RESOUCE/battle_resource.chain.mgz', 'ENDING/ending_resource_2d.mgz')
u32 = lambda d, at: struct.unpack_from('<I', d, at)[0]
text = lambda b: bytes(b).split(b'\0')[0].decode('cp932', 'replace')


# ---------------------------------------------------------------- 2D
def gims(d, start=0):
    """[(place, bytes)] of the GIM pictures that lie in a file."""
    out, at = [], d.find(b'MIG.00.1PSP', start)
    while at >= 0:
        size = 16 + u32(d, at + 20)
        out.append((at, size)); at = d.find(b'MIG.00.1PSP', at + size)
    return out


class Piece:
    """An animation: `last` frame, `speed` (frames a second), `parts` [{field: value}]; a moving field is [(frame, value)], still ones have no keys."""

    def __init__(self, b):
        mark, version, zero, self.last, _w10, count, self.speed, self.one = struct.unpack_from('<4s7I', b, 0)
        if mark != b'SSAD' or version != 0x20000 or zero: raise ValueError('not a piece')
        self.parts, p = [], 0x20
        for _ in range(count):
            if b[p:p + 8] != b'PART\4\0\0\0': raise ValueError('no part at %d' % p)
            part = {'PART': u32(b, p + 8)}; p += 12
            while b[p:p + 4] not in (b'PART', b'\0\0\0\0', b''):
                key, size = b[p:p + 4].decode('ascii'), u32(b, p + 4)
                if key in STILL:
                    v = b[p + 8:p + 8 + size]
                    part[key] = text(v) if key == 'NAME' else struct.unpack('<4i', v) if key == 'AREA' else struct.unpack('<i', v)[0]
                    p += 8 + size
                else:
                    if u32(b, p + 12) != 10000: raise ValueError('%s at %d' % (key, p))
                    v = b[p + 16:p + 16 + size]
                    step, n = 8 if key in SWITCHES else 28, u32(v, 0) if v else 0
                    if size != (4 + step * n if v else 0): raise ValueError('keys of %s at %d' % (key, p))
                    part[key] = [struct.unpack_from('<Ii', v, 4 + step * i) for i in range(n)]
                    p += 16 + size
            self.parts.append(part)
        if any(b[p:]): raise ValueError('bytes behind the parts')


class Rssa:
    def __init__(self, d):
        if d[:4] != b'RSSA' or any(d[0x20:0x2C]): raise ValueError('not RSSA')
        self.name, (pieces, pictures), places = text(d[4:32]), struct.unpack_from('<2H', d, 0x2C), struct.unpack_from('<4I', d, 0x30)
        words = lambda at, n: struct.unpack_from('<%dI' % n, d, at)
        spans = list(zip(words(places[0], pieces), words(places[1], pieces)))
        self.pieces = [Piece(d[a:a + n]) for a, n in spans]
        self.pictures = [d[a:a + n] for a, n in zip(words(places[2], pictures), words(places[3], pictures))]
        spans += zip(words(places[2], pictures), words(places[3], pictures))
        end = 0x40 + 8 * (pieces + pictures)
        for a, n in sorted(spans):
            if a < end or any(d[end:a]): raise ValueError('bytes between the pieces')
            end = a + n
        if any(d[end:]): raise ValueError('bytes behind the pictures')

    def paint(self, i=0): return gim(self.pictures[i])

    def compose(self, piece=0, frame=0, size=(480, 272)):
        """A piece put together at a frame: (width, height, rows of RGBA). Every part is cut out of the first picture; a value holds until the next key."""
        sheet, (wide, high) = self.paint(), size
        rows = [bytearray(4 * wide) for _ in range(high)]
        for part in self.pieces[piece].parts[1:]:
            now = lambda key: ([v for t, v in part[key] if t <= frame] or [part[key][0][1]])[-1]
            left, top, right, bottom = part['AREA']
            w, h = (right - left) * now('SCAX') // 1000, (bottom - top) * now('SCAY') // 1000
            if now('HIDE') or w <= 0 or h <= 0: continue
            x0, y0, seen = now('POSX') // 1000 - part['ORGX'], now('POSY') // 1000 - part['ORGY'], now('TRAN')
            across = [left + (w - 1 - i if now('FLPH') else i) * (right - left) // w for i in range(w)]
            for j in range(h):
                y, v = y0 + j, top + (h - 1 - j if now('FLPV') else j) * (bottom - top) // h
                if not 0 <= y < high or v >= sheet.height: continue
                source, row = sheet.rows[v], rows[y]
                for i, u in enumerate(across):
                    x = x0 + i
                    if not 0 <= x < wide or u >= sheet.width: continue
                    r, g, b, a = source[4 * u:4 * u + 4]; a = a * seen // 1000
                    if a >= 255 or not row[4 * x + 3]: row[4 * x:4 * x + 4] = bytes((r, g, b, a))
                    elif a:
                        p, q, s, t = row[4 * x:4 * x + 4]
                        row[4 * x:4 * x + 4] = bytes(((r * a + p * (255 - a)) // 255, (g * a + q * (255 - a)) // 255, (b * a + s * (255 - a)) // 255, max(a, t)))
        return wide, high, rows


class Media:
    def __init__(self, game):
        self.game = game if isinstance(game, P.Game) else P.Game(game)
        self.rom = self.game.rom

    def flat(self, language=None):
        """{name: Rssa} of the shared 2D files and those of a language (their names begin with E/, F/ or S/); parts of archives have the archive before the name."""
        out, k = {}, language or self.game.language
        for n in sorted(self.rom.ids):
            if n.startswith('2D/') and n.endswith('.rssa'): out[n[3:-5]] = Rssa(self.rom.file(n))
        for n in sorted(self.rom.disc):
            if n.startswith('%sFILES_%s/2D/' % (P.ROOT, k)): out['%s/%s' % (k, n.rpartition('/')[2][:-5])] = Rssa(self.rom.whole(n))
        for archive, parts in [('', F.archive(self.rom.get(n))) for n in SHARED] + [(k + '/', F.archive(self.rom.spoken(k, n))) for n in SPOKEN]:
            for d in parts:
                if d[:4] == b'RSSA':
                    r = Rssa(d); name = archive + r.name
                    while name in out: name += '+'
                    out[name] = r
        return out

    def titles(self, language=None):
        return {n: t for n, _a, _b, t in self.game.lists(language)['gallery'] if n is not None}

    def gallery(self, language=None):
        """[(title, name of the 2D file, wide, high)] in the gallery's order."""
        d, names = self.rom.file('GALLERY/gallery_illust.bin'), self.titles(language)
        rows = [struct.unpack_from('<I3H', d, i) for i in range(0, len(d), 16)]
        return [(names.get(t, ''), 'g_%03d' % n, w, h) for t, n, w, h in rows]

    def songs(self, language=None):
        """[(number, title, {'def': name, 'bit': name})]: the disc's names of the two sets, .at3 files."""
        d, names = self.rom.file('GALLERY/gallery_s_original.bin'), self.titles(language)
        return [(n, names.get(t, ''), {k: 'SOUND/%s/BGM%02d.at3' % (k, n) for k in ('def', 'bit')}) for t, n in (struct.unpack_from('<IH', d, 8 * i) for i in range((len(d) + 2) // 8))]

    def banks(self):
        return sorted(n for n in self.rom.ids if n.startswith('SOUND/SE') and n.endswith('.chain.mgz'))

    def waves(self, name):
        """[(rate, bytes of ADPCM)] of an archive of short sounds."""
        waves, effect, head = F.archive(self.rom.get(name))
        if effect[:4] != b'PPEF' or head[:4] != b'PPHD': raise ValueError(name)
        at = u32(head, 0x18)
        if head[at:at + 4] != b'PPVA': raise ValueError('no list of waves in ' + name)
        out, end = [], 0
        for i in range(u32(head, at + 0x14) + 1):
            place, rate, size, last = struct.unpack_from('<4I', head, at + 0x20 + 16 * i)
            if place == 0xFFFFFFFF: continue
            if last != 0xFFFFFFFF or size % 16 or place + size > len(waves): raise ValueError('wave %d of %s' % (i, name))
            out.append((rate, waves[place:place + size])); end = max(end, place + size)
        if any(waves[end:]): raise ValueError('waves left in ' + name)
        return out

    def textures(self, only=''):
        """(name of the .gmo, number, GIM) of every picture inside a model or a face."""
        for n in sorted(self.rom.ids):
            if n.startswith(only) and n.endswith(('.gmo', '.face')):
                d = self.rom.file(n)
                for i, (at, size) in enumerate(gims(d)): yield n, i, d[at:at + size]


def wav(rate, wave):
    v = adpcm(wave)
    b = struct.pack('<%dh' % len(v), *v)
    return b'RIFF' + struct.pack('<I', 36 + len(b)) + b'WAVEfmt ' + struct.pack('<IHHIIHH', 16, 1, 1, rate, 2 * rate, 2, 16) + b'data' + struct.pack('<I', len(b)) + b


# ---------------------------------------------------------------- effects
class Looks:
    """The cartridge's film of a particle, sizes and colours in floats."""

    def __init__(self, d, at):
        cells, sizes, colours, self.frames, a, b, c, zero = struct.unpack_from('<8I', d, at)
        self.cell, self.sheet = struct.unpack_from('<2h', d, at + a), struct.unpack_from('<2h', d, at + a + 8)
        self.cells = [struct.unpack_from('<hH', d, at + a + 0x20 + 4 * i) for i in range(cells)]
        self.glide = u32(d, at + b) != 0, u32(d, at + c) != 0
        self.sizes = [struct.unpack_from('<I2f', d, at + b + 16 + 16 * i) for i in range(sizes)]
        self.colours = [(u32(d, at + c + 16 + 32 * i), *struct.unpack_from('<4f', d, at + c + 32 + 32 * i)) for i in range(colours)]
        self.good = (a, zero) == (0x20, 0) and b == a + 0x20 + (4 * cells + 15 & ~15) and c == b + 16 + 16 * sizes
        self.end = at + c + 16 + 32 * colours


class Tga:
    """An 8-bit TGA with a table of 32-bit colours."""

    def __init__(self, d, at):
        head = struct.unpack_from('<3B2HB4H2B', d, at)
        if head[:4] != (0, 1, 1, 0) or head[5] != 32 or head[10] != 8: raise ValueError('another TGA')
        n, self.size, turned = head[4], head[8:10], not head[11] & 32
        table, dots = d[at + 18:at + 18 + 4 * n], d[at + 18 + 4 * n:at + 18 + 4 * n + self.size[0] * self.size[1]]
        self.end = at + 18 + 4 * n + self.size[0] * self.size[1]
        w, h = self.size
        rows = [b''.join(bytes((table[4 * v + 2], table[4 * v + 1], table[4 * v], table[4 * v + 3])) for v in dots[w * y:w * y + w]) for y in range(h)]
        self.rows = rows[::-1] if turned else rows


class Part:
    def __init__(self, d, at, end):
        self.at, self.kind = at, CLASSES.get(d[at:at + 16].hex())
        self.number, self.w14, looks, shape = struct.unpack_from('<4I', d, at + 16)
        self.looks = self.rows = self.sequence = None
        self.source, self.spans = '', []
        if self.kind == 'sequence':
            self.sequence = E.Part(d, at, end); self.spans = [(at, self.sequence.used)]
            return
        if self.kind is None: raise ValueError('a class nobody knows at %d' % at)
        self.spans = [(at, end)]
        self.source = '' if self.kind == 'model' else text(d[at + (0x120 if self.kind == 'particles' else 0x100):end])
        self.shape = d[shape:]
        if self.kind == 'model':
            if self.shape[:12] != b'OMG.00.1PSP\0': raise ValueError('no model')
            self.spans.append((shape, shape + 16 + u32(d, shape + 20)))
            return
        self.looks = Looks(d, looks); self.spans.append((looks, self.looks.end))
        if self.shape[:4] == b'MIG.':
            size = 16 + u32(d, shape + 20)
            picture = gim(d[shape:shape + size]); self.size = picture.width, picture.height
            self.rows = [bytes(r) for r in picture.rows]; self.spans.append((shape, shape + size))
        else:
            tga = Tga(d, shape); self.size, self.rows = tga.size, tga.rows; self.spans.append((shape, tga.end))


class File:
    def __init__(self, d):
        mark, count, self.pictures_at, self.w0c, self.number = struct.unpack_from('<4s2I2H', d)
        if mark != b'EFCT': raise ValueError('no effect')
        self.raw, at = d, list(struct.unpack_from('<%dI' % count, d, 16))
        inner = sorted({v for p in at for v in struct.unpack_from('<2I', d, p + 24) if v} | {len(d)})
        self.parts = [Part(d, a, e) for a, e in zip(at, at[1:] + [inner[0]])]
        self.spans = sorted({(0, 16 + 4 * count), *(s for p in self.parts for s in p.spans)})

    def left(self):
        """Bytes that no part claims: how many, and how many of them are neither zero nor CCh; None when parts overlap."""
        free = loud = at = 0
        for a, e in self.spans:
            if a < at: return None
            free += a - at; loud += sum(1 for v in self.raw[at:a] if v not in (0, 0xCC)); at = e
        return free + len(self.raw) - at, loud + sum(1 for v in self.raw[at:] if v not in (0, 0xCC))


class Effects(E.Effects):
    """As the cartridge's: `by_number`, `list`, `names`, `name(number, member)`, `members(number)`."""

    def __init__(self, game):
        self.game = game if isinstance(game, P.Game) else P.Game(game)
        rom = self.rom = self.game.rom
        self.files = {n[7:-4]: File(rom.file(n)) for n in rom.ids if n.startswith('EFFECT/') and n.endswith('.efp')}
        self.by_number = {f.number: n for n, f in self.files.items()}
        self.list = self._list(rom.file('EFFECT/effect.efi'), lambda d, a: a)
        self.names = self._list(rom.file('EFFECT/debug.efi'), lambda d, a: text(d[a:a + 64]))

    def told(self, number):
        f = self.files[self.by_number[number]]
        out = ['%s: file %d, %d parts' % (self.by_number[number], number, len(f.parts))]
        for i, p in self.members(number).items():
            line = '  %2d %-24s %s' % (i, self.name(number, i), p.kind)
            if p.sequence: line += ', %d frames: %s' % (p.sequence.length, '; '.join(' '.join(map(str, o[:3] if o[0] == 'start' else o)) for o in p.sequence.orders))
            elif p.looks: line += ', film of %d cells of %dx%d, sheet %dx%d, %s' % (len(p.looks.cells), *p.looks.cell, *p.size, p.source)
            out.append(line)
        return out


def cells(part):
    """The film of a particle, cell beside cell: (width, height, rows of RGBA)."""
    w, h = part.looks.cell
    across = max(part.size[0] // w, 1) if w else 1
    out = [bytearray() for _ in range(h)]
    for _frames, n in part.looks.cells:
        x, y = n % across * w, n // across * h
        for k in range(h):
            row = part.rows[y + k][4 * x:4 * (x + w)] if y + k < part.size[1] else b''
            out[k] += row.ljust(4 * w, b'\0')
    return w * len(part.looks.cells), h, out


# ---------------------------------------------------------------- checks
def check(game):
    lines, media = [], Media(game)
    ok = lambda what, yes, note='': lines.append((what, bool(yes), note))
    rom = media.rom
    try:
        flat = {k: media.flat(k) for k in P.LANGUAGES}
        shared = [n for n in flat['E'] if n[:2] != 'E/']
        count = sum(len(x) for x in flat.values()) - 2 * len(shared)
        ok('%d files of 2D pictures read to their last byte: %d shared, %s in English, French and Spanish' % (count, len(shared), ', '.join(str(len(x) - len(shared)) for x in flat.values())), True)
        every = [r for k, x in flat.items() for n, r in x.items() if k == 'E' or n[:2] == k + '/']
        parts = [p for r in every for a in r.pieces for p in a.parts]
        ok('%d pieces of %d parts; the first of a piece has no picture, the others stand by themselves, unturned' % (sum(len(r.pieces) for r in every), len(parts)),
           all(a.parts[0]['AREA'] == (0, 0, 0, 0) for r in every for a in r.pieces) and all(p['PAID'] == -1 and all(v == 0 for _t, v in p.get('ANGL', ())) for p in parts))
        sizes = [(r, r.paint(i)) for r in every for i in range(len(r.pictures))]
        ok('%d pictures painted' % len(sizes), all(p.width and p.height for _r, p in sizes))
        shown = media.gallery()
        other = [n for t, n, w, h in shown if (flat['E'][n].paint().width, flat['E'][n].paint().height) != (w, h)]
        ok('the gallery: %d pictures with titles, each of the size its row says but for %s, two lines higher' % (len(shown), ', '.join(other)), all(x[0] for x in shown) and len(shown) == 100 and other == ['g_203'])
        alone = sorted(n for n in shared if n.startswith('g_') and n not in {x[1] for x in shown})
        ok('files g_NNN that the gallery does not name: %s' % (', '.join(alone) or 'none'), alone == ['g_014', 'g_026'])
    except (ValueError, struct.error, KeyError, UnicodeDecodeError) as e:
        ok('2D pictures (%r)' % e, False)
    songs = media.songs()
    ok('%d songs with titles, each there twice, ATRAC3plus' % len(songs), len(songs) == 59 and all(t and all(rom.file(n)[8:12] == b'WAVE' for n in two.values()) for _n, t, two in songs))
    try:
        banks = {n: media.waves(n) for n in media.banks()}
        ok('%d archives of short sounds tile: %d waves' % (len(banks), sum(map(len, banks.values()))), len(banks) == 69)
    except (ValueError, struct.error) as e:
        ok('short sounds (%s)' % e, False)
    found = collections.Counter(n.rpartition('.')[2] for n, _i, d in media.textures() if gim(d).width)
    ok('%d pictures inside models and %d inside faces painted' % (found['gmo'], found['face']), found['gmo'] and found['face'])
    try:
        effects = Effects(media.game)
        kinds = collections.Counter(p.kind for f in effects.files.values() for p in f.parts)
        ok('%d effect files: %s' % (len(effects.files), ', '.join('%d %s' % (v, k) for k, v in kinds.items())), True)
        left = {n: f.left() for n, f in effects.files.items()}
        ok('nothing in them overlaps and only zero bytes and CCh are left', all(v and v[1] == 0 for v in left.values()), str([(n, v) for n, v in left.items() if not v or v[1]][:5]))
        ok('every film lies as its list says, inside its sheet', all(p.looks.good for f in effects.files.values() for p in f.parts if p.looks), '')
        starts = [(n, o[1], o[2]) for n, f in effects.files.items() for p in f.parts if p.sequence for o in p.sequence.orders if o[0] == 'start']
        lost = [s for s in starts if s[1] not in effects.by_number or s[2] not in effects.members(s[1])]
        ok('%d starts of parts by sequences; %d name one that is not there' % (len(starts), len(lost)), len(lost) < 20, str(lost[:5]))
        tables = [(r['number'], r['effect'], r['effect_part']) for t in ('set_player_normal_magic', 'monster_effects_info', 'set_player_normal_attack') for r in media.game.table(t) if r['effect'] > 0]
        lost = [x for x in tables if x[1] not in effects.by_number or x[2] not in effects.members(x[1])]
        ok('%d effects of spells, monsters and blows; %d are not there' % (len(tables), len(lost)), len(lost) < 9, str(lost[:9]))
    except (ValueError, struct.error, KeyError) as e:
        ok('effects (%r)' % e, False)
    return lines


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('disc')
    for name in ('check', 'list', 'gallery'): ap.add_argument('--' + name, action='store_true')
    ap.add_argument('--language', default='E', choices=sorted(P.LANGUAGES))
    ap.add_argument('--effect', type=int)
    ap.add_argument('--draw'); ap.add_argument('--sound')
    ap.add_argument('word', nargs='?', default='')
    a = ap.parse_args()
    media = Media(P.Game(a.disc, a.language))
    if a.list:
        for n, r in media.flat().items(): print('%-28s %s%s' % (n, ' '.join('%dx%d' % (p.width, p.height) for p in map(r.paint, range(len(r.pictures)))), ''.join('; %d frames: %s' % (x.last + 1, ' '.join(q['NAME'] for q in x.parts)) for x in r.pieces if x.last)))
    if a.gallery:
        for t, n, w, h in media.gallery(): print('%s %4dx%-4d %s' % (n, w, h, t))
        for n, t, _two in media.songs(): print('BGM%02d  %s' % (n, t))
    if a.effect is not None: print('\n'.join(Effects(media.game).told(a.effect)))
    if a.draw:
        os.makedirs(a.draw, exist_ok=True)
        for n, r in media.flat().items():
            for i in range(len(r.pictures)) if a.word in n else ():
                p = r.paint(i)
                png(os.path.join(a.draw, '%s%s.png' % (n.replace('/', '_'), '_%d' % i if i else '')), p.width, p.height, b''.join(p.rows))
            for i, piece in enumerate(r.pieces) if a.word in n else ():
                if len(piece.parts) > 3:
                    w, h, rows = r.compose(i); png(os.path.join(a.draw, '%s_piece_%02d.png' % (n.replace('/', '_'), i)), w, h, b''.join(rows))
    if a.sound:
        os.makedirs(a.sound, exist_ok=True)
        for name in media.banks():
            for i, (rate, wave) in enumerate(media.waves(name)) if a.word in name else ():
                with open(os.path.join(a.sound, '%s_%02d.wav' % (name[6:11], i)), 'wb') as f: f.write(wav(rate, wave))
        for n, t, two in media.songs():
            for k, name in two.items():
                if a.word in name:
                    with open(os.path.join(a.sound, '%s_%02d.at3' % (k, n)), 'wb') as f: f.write(media.rom.file(name))
    if a.check:
        lines = check(media.game)
        for what, yes, note in lines: print('%s %s%s' % ('ok ' if yes else 'BAD', what, ' (%s)' % note if note else ''))
        sys.exit(0 if all(y for _w, y, _n in lines) else 1)


if __name__ == '__main__':
    main()
