#!/usr/bin/env python3
"""Final Fantasy VI Advance (USA, CRC32 d708f5ab): tables, text, maps and pictures through the readers of the SNES edition.

  python3 -B tools/ff6_gba.py ROM --check
  python3 -B tools/ff6_gba.py ROM --names items              # or monsters, magic, espers ...
  python3 -B tools/ff6_gba.py ROM --dialogue 100             # one string of the script
  python3 -B tools/ff6_gba.py ROM --map 420 [--out DIR]      # what is on a map, and its picture
  python3 -B tools/ff6_gba.py ROM --out DIR --all            # every picture as PNG, songs and effects as MIDI, samples as WAV
  python3 -B tools/ff6_gba.py ROM --compare SNES.sfc         # what differs from a SNES cartridge: table rows, pictures, scripts

The cartridge keeps the SNES tables at new places and adds rows; pictures are the same in the tile form of the GBA. ``Advance`` tells
the SNES readers where things are and turns the tiles. The ROM is only read. Keep DIR out of Git. Evidence: docs/games/ff6-gba.md.
"""
import argparse, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ff5_snes_media import colours, png
from ff6_rom import data
from ff6_script import EVENTS, Script
from ff6_snes_anim import Animation
from ff6_snes_media import Media, export, lz
from mp2000 import Mp2000

ROM = 0x300000                                                               # the image: event scripts at their SNES offsets, then the whole ROM


class Advance(Mp2000, Media):
    """``b`` holds the event scripts where the SNES has them (CA/0000 = 0xA0000) and the ROM from 0x300000 on. ``at`` turns a SNES address
    into a place in ``b``; tables with more rows and the added lists come from data/ff6_gba.json."""
    MAPS, PLACES, PORTRAITS, DIALOGUES, ATTACKS, PICTURES = 431, 75, 23, 3262, 441, 459
    SONGS, NSONGS, BASE, WAVES = ROM + 0x1C6A94, 371, ROM, (ROM + 0x1C7630, ROM + 0x452800)

    def __init__(self, path):
        with open(path, 'rb') as f: rom = f.read()
        if rom[0xAC:0xB0] != b'BZ6E': raise ValueError('not Final Fantasy VI Advance (USA)')
        self.load(rom, data('data/ff6_gba.json'))

    def load(self, rom, d):
        self.d = d; x = lambda s: int(s, 16); a, z = map(x, self.d['events'])
        self.EVENTS_END = EVENTS[0] + z - a; image = bytearray(ROM); image[EVENTS[0]:self.EVENTS_END] = rom[a:z]
        self.places = {x(k): ROM + x(v) for k, v in self.d['at'].items()}; self.sizes = {k: (ROM + x(v[0]), v[1], v[2]) for k, v in self.d['tables'].items()}
        self.open(bytes(image) + rom, 'japan'); self.gba = True; self.rom = rom

    def at(self, p):
        if p >= ROM: return p
        return self.places[p]

    def x(self, name): return ROM + int(self.d['places'][name], 16)

    # -- tables -----------------------------------------------------------------------------------
    def table(self, name): return self.sizes[name]

    def where(self, name): return '0x%06X' % (self.sizes[name][0] - ROM)

    # -- text -------------------------------------------------------------------------------------
    def container(self, name):
        """TEXT container: u32 count << 8 | 1, u32 size, u32 offsets from four bytes before the magic. A string is a row of numbers in UTF-8; the last
        one closes it. String 0 lists the letters in order, so the small numbers go to the frequent letters of each container."""
        if not hasattr(self, '_text'): self._text = {}
        if name not in self._text:
            t = self.d['text'][name]; b = self.rom; p = int(t['at'], 16)
            if b[p:p + 4] != b'TEXT': raise ValueError('no TEXT container')
            n, size = struct.unpack_from('<2I', b, p + 4); n >>= 8; o = struct.unpack_from('<%dI' % n, b, p + 12) + (size,)
            S = [[ord(c) for c in b[p - 4 + a:p - 4 + z].decode('utf-8')] for a, z in zip(o, o[1:])]
            m = {0: ' ', **dict(zip(S[0], self.d['letters'])), **{int(k, 16): v for k, v in t['signs'].items()}}; self._text[name] = S, m, int(t['end'], 16)
        return self._text[name]

    def strings(self, name): return len(self.container(name)[0])

    def said(self, name, i):
        S, m, end = self.container(name); return ''.join(m.get(c) if c in m else '<%x>' % c for c in S[i] if c != end)

    def _range(self, table):
        """[(container, number of the string)]"""
        out = []
        for name, first, n in self.d['names'].get(table) or self.d['lists'][table]: out += [(name, first + i) for i in range(n)]
        return out

    def names(self, kind):
        if not hasattr(self, '_names'): self._names = {}
        if kind not in self._names: self._names[kind] = [' '.join(self.said(*q).replace('<10f>', '').split()) for q in self._range(kind)]
        return self._names[kind]

    def count(self, kind): return len(self._range(kind))

    def text(self, kind, i):
        q = self._range(kind); return self.said(*q[i]).replace('<10f>', '') if i < len(q) else ''

    def dialogue(self, i): return self.said('story', i).replace('<10f>', '')

    # -- pictures ---------------------------------------------------------------------------------
    def tiles(self, b, depth):
        """GBA tiles: 32 bytes, two dots a byte, the left one in the low half."""
        return [[bytes(v for c in b[p + 4 * y:p + 4 * y + 4] for v in (c & 15, c >> 4)) for y in range(8)] for p in range(0, len(b) - 31, 32)]

    @staticmethod
    def tile_size(depth): return 32

    @staticmethod
    def shade3(p): return (p >> 2) * 16                                       # four bits a dot: the low half of the palette number is in the tiles

    def tileset(self, i):
        """As on SNES, but the high bytes have the order of the GBA: priority and palette, turns, tile. Here they are put back."""
        d = lz(self.b, self.pointer(0x1FBA00, 0x1E0000, i))[0]; hi = [h & 3 | (h >> 4 & 7) << 2 | (h >> 7) << 5 | (h >> 2 & 3) << 6 for h in range(256)]
        return [[d[256 * q + t] | hi[d[0x400 + 256 * q + t]] << 8 for q in range(4)] for t in range(256)]

    def world_part(self, k):
        """The length word of part 13, the map of the trench, is wrong in the ROM (0x578D for 0x191A); its first 0x4000 bytes are right."""
        d = lz(self.b, ROM + int(self.d['world'][str(k)], 16))[0]; return d[:0x4000] if k == 13 else d

    def world_tiles(self, g): return [[g[0x400 + 64 * t + 8 * y:0x408 + 64 * t + 8 * y] for y in range(8)] for t in range(256)]     # 8 bits a dot

    def world_palette(self, w): return colours(lz(self.b, self.x('trench palette'))[0][:256] if w == 2 else self.cut(self.at(0x12EC00) + 256 * w, 256))

    def world_changes(self, w):
        b = self.b; base = self.at(0xEB000); a, e = (base + (0, 0x3C, 0x48)[k] for k in (w, w + 1)); out = []
        for p in range(a, e, 4):
            q = base + self.u(p + 2); at, s = self.u(q), b[q + 2]; c, h = s >> 4, s & 15; out.append((self.u(p) & 0x7FFF, at & 255, at >> 8, c, h, b[q + 3:q + 3 + c * h]))
        return out

    sprites_end = ROM + 0x793000

    def sprite_at(self, i): return ROM + (0x400000 | (self.u(self.x('sprites high') + 2 * i) & 0x3F) << 16 | self.u(self.x('sprites low') + 2 * i))

    def monster(self, i):
        """Six bytes: tiles in steps of 16 bytes, palette, shape. Bit 0 of the palette = 16 x 16 tiles, with the shape in u16 rows. All pictures have
        four bits a dot. 423 monsters, then 32 Espers and scene figures and four more."""
        b = self.b; t, p, s = struct.unpack_from('<3H', b, self.x('monster pictures') + 6 * i); n = 16 if p & 1 else 8; q = self.x('monster shapes') + s; mask = b[q:q + n * n // 8]
        if n == 16: mask = bytes(mask[k ^ 1] for k in range(32))
        cells = [(x, y) for y in range(n) for x in range(n) if mask[y * n // 8 + x // 8] << (x & 7) & 0x80]; at = self.x('monster tiles') + 16 * t
        return n, cells, self.tiles(b[at:at + 32 * len(cells)], 4), colours(self.cut(self.x('monster palettes') + (p & 0xFFFE), 32)), (at, 32 * len(cells))

    def background_set(self, k):
        """Bit 23 of the pointer: not packed, a part of the map graphics."""
        p = self.u(self.at(0x271650) + 3 * k, 3); q = self.at(0x1FDB00) + (p & 0x7FFFFF); return self.b[q:q + 0x2000] if p >> 23 else lz(self.b, self.at(0x270000) + p)[0]

    def background_map(self, k):
        """Entries in GBA order: 10 bits of tile (from 0x100 on), two turns, palette (from 8 on); the picture is one row lower."""
        z = self.at(0x270000); m = lz(self.b, z + self.u(self.at(0x271848) + 2 * k))[0]; e = struct.unpack('<1024H', m[:2048]); e = e[32:] + e[:32]
        return [(v & 0x3FF) - 0x100 & 0x3FF | (v >> 12 & 7) << 10 | (v >> 10 & 3) << 14 for v in e]

    NEW_FRAMES = 0xB84

    def frame_cells(self, f):
        """Frames from 0xB84 on have a list of their own (77); one ends where the next in the ROM begins, the last at the list itself."""
        if f < self.NEW_FRAMES: return super().frame_cells(f)
        b = self.b; q = self.x('new frame offsets'); at = self.x('new frames'); o = [self.u(q + 2 * k) for k in range(77)]; s = o[f - self.NEW_FRAMES]; e = min([k for k in o if k > s] + [q - at])
        return [(b[p] >> 4, b[p] & 15, b[p + 1] & 63, b[p + 1] >> 6) for p in range(at + s, at + e, 2) if b[p:p + 2] != b'\xff\xff'], at + e

    def attack_animation(self, i):
        """15 bytes: the 14 of the SNES and one more. 406 attacks, then 35 summons."""
        r = self.cut(self.at(0x107F8F) + 15 * i, 15); e = lambda k: r[k] | r[k + 1] << 8
        return {'sprite': e(0), 'layer_1': e(2), 'layer_3': e(4), 'palettes': tuple(r[6:9]), 'sound': r[9], 'setup': r[10], 'extra': e(11), 'delay': r[13], 'added': r[14]}


class AdvanceScript(Script):
    """Maps in words. The new maps, and changes to old ones, stand in three added lists with the number of the map in every record."""
    CASES = 0xFFFFF

    def __init__(self, rom):
        super().__init__(rom); self.d['field'] = {**self.d['field'], **rom.d['commands']}; z = rom.x; b = rom.b; self.first = {}; self.panels = {}; self.people = {}
        for p in range(z('map starts'), z('map starts end'), 6): m, e = struct.unpack_from('<HI', b, p); self.first.setdefault(m, EVENTS[0] + e)
        for p in range(z('panels'), z('panels end'), 8): m, x, y, e = struct.unpack_from('<HBBI', b, p); self.panels.setdefault(m, []).append({'x': x, 'y': y, 'event': EVENTS[0] + e})
        for p in range(z('people'), z('people end'), 11): self.people.setdefault(b[p + 9] | b[p + 10] << 8, []).append(b[p:p + 9])

    def triggers(self, m):
        """An added trigger takes the place of an old one on the same square (the program asks the added list first)."""
        new = self.panels.get(m, []); on = {(t['x'], t['y']) for t in new}; return [t for t in (super().triggers(m) if m < 415 else []) if (t['x'], t['y']) not in on] + new

    def npcs(self, m): return (super().npcs(m) if m < 415 else []) + [self.person(r) for r in self.people.get(m, [])]

    def start_event(self, m): return self.first.get(m) or super().start_event(m)


class AdvanceAnimation(Animation):
    """Battle animations: 677 scripts in a bank of their own; the 33 battle events and their scripts keep their SNES offsets in another."""
    def __init__(self, rom):
        a = rom.d['animation']; x = lambda s: ROM + int(s, 16); self.open(rom.b, 'japan'); self.gba = True; t = a['scripts']; self.bank = x(t['bank']); self.table = x(t['table']); self.events = x(a['events'])
        self.SCRIPTS = t['count']; self.AREA = tuple(int(v, 16) for v in t['area']); self.lang = {k: {**v, **{int(o['op'], 16): o for o in a.get(k, [])}} for k, v in self.lang.items()}

    def start(self, i): return self.u(self.table + 2 * i)


def checks(r, s):
    """[(claim, hits, of)]"""
    import ff6_script
    b = r.b; out = []
    def chain(name, table, n, size, base):
        P = [r.at(base) + r.u(r.at(table) + size * i, size) for i in range(n)]; E = [lz(b, p)[1] for p in P]
        out.append((name + ' ending at the next', sum(E[i] == P[i + 1] or P[i] == P[i + 1] for i in range(n - 1)), n - 1))
    for name in ('story', 'menu'): S, _m, end = r.container(name); out.append(('strings of the %s container closed by their end sign' % name, sum(c[-1] == end and end not in c[:-1] for c in S), len(S)))
    chain('tilemaps', 0x19CD90, r.table('tilemaps')[2], 3, 0x19D1B0); chain('tilesets', 0x1FBA00, 75, 3, 0x1E0000); chain('tile properties', 0x19CD10, 42, 2, 0x19A800); chain('layer-3 graphics', 0x26CD60, 18, 3, 0x268780)
    M = [r.map_info(m) for m in range(r.MAPS)]
    out.append(('maps whose sets all exist', sum(max(i['graphics']) < 82 and max(i['tilemaps']) < r.table('tilemaps')[2] and max(i['tilesets']) < 75 and i['tile_properties'] < 42 and i['palette'] < 48 for i in M), len(M)))
    out.append(('world maps of the right size', sum(len(r.world(w)[1]) == r.world(w)[0] ** 2 for w in range(3)), 3))
    n = r.effects(); good = tot = 0
    for i in range(n):
        c, first, w, h = struct.unpack('<HHBB', r.cut(r.at(0x14D000) + 6 * i, 6))
        for f in range(first, first + (c & 63)): q = r.frame_cells(f)[0]; tot += len(q); good += sum(x < w and y < h for x, y, _t, _f in q)
    out.append(('animation cells inside their frame (%d effects)' % n, good, tot))
    out += [('bytes of the %d %s named by one command' % (n, k), got, size) for k, n, _c, got, size, twice in AdvanceAnimation(r).check() if not twice]
    H = {r.song(i)[0]: r.song(i) for i in range(r.NSONGS)}; T = sorted((t, r.track(t)[1]) for t in {t for h in H.values() for t in h[4]}); W = r.samples()
    out.append(('song tracks that end before the next begins', sum(e <= n[0] for (_t, e), n in zip(T, T[1:])), len(T) - 1))
    out.append(('song headers right behind their last track', sum(0 <= a - max(r.track(t)[1] for t in h[4]) < 4 for a, h in H.items() if h[4]), sum(bool(h[4]) for h in H.values())))
    out.append(('samples that end where the next begins', sum(0 <= n - (a + 16 + r.u(a + 12, 4)) <= 4 for a, n in zip(W, W[1:] + [r.WAVES[1]])), len(W)))
    span = sorted({r.monster(i)[4] for i in range(459)}); hi = span[0][0]; k = 0
    for a, z in span: k += a <= hi; hi = max(hi, a + z)
    out.append(('battle pictures without a gap', k, len(span)))
    at = [r.ai_at(i) for i in range(423)]; u = sorted(set(at)); out.append(('monster scripts that end at the next', sum(r.ai_bytes(p)[1] == z for p, z in zip(u, u[1:])), len(u) - 1))
    seen, bad = s.walk(); cov = set(); clash = 0
    for p, (k, _m) in seen.items(): clash += any(q in cov for q in range(p, p + k)); cov.update(range(p, p + k))
    out.append(('event commands reached that overlap no other', len(seen) - clash, len(seen))); e = len(s.entries()); out.append(('event scripts without an unknown command', e - len(bad), e))
    out.append(('bytes of the event area reached', len(cov), r.EVENTS_END - EVENTS[0]))
    return out


def compare(r, s):
    """[(what, equal, of, numbers that differ)] against a SNES reader ``s``."""
    from ff6_rom import Rom
    dots = lambda c: b''.join(bytes(q) for q in c.rows); out = []; T = Rom(None, s.b)
    def each(what, n, f): bad = [i for i in range(n) if f(r, i) != f(s, i)]; out.append((what, n - len(bad), n, bad))
    for name, (at, size, n) in r.sizes.items():
        t = T.schema['tables'].get(name)
        if not t or not t['count'] or t['record'] != size: continue
        q = int(t[s.edition], 16); k = min(n, t['count']); bad = [i for i in range(k) if r.b[at + size * i:at + size * i + size] != s.b[q + size * i:q + size * i + size]]; out.append(('table ' + name, k - len(bad), k, bad))
    each('monster scripts', 384, lambda q, i: q.b[q.ai_at(i):q.ai_bytes(q.ai_at(i))[1]])
    each('sprites', 165, lambda q, i: dots(q.sprite(i)[0])); each('battle pictures of monsters', 384, lambda q, i: dots(q.monster_image(i)[0])); each('window patterns', 8, lambda q, i: dots(q.window(i)[0]))
    each('attack effects', 649, lambda q, i: dots(q.effect(i))); each('attack records', 406, lambda q, i: {k: v for k, v in q.attack_animation(i).items() if k != 'added'})
    return out


def save(folder, name, data):
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, name), 'wb') as f: f.write(data)


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('rom'); A.add_argument('--out'); A.add_argument('--check', action='store_true'); A.add_argument('--all', action='store_true')
    A.add_argument('--names'); A.add_argument('--dialogue', type=int); A.add_argument('--map', type=int); A.add_argument('--compare'); a = A.parse_args(); r = Advance(a.rom)
    if a.names:
        for i, n in enumerate(r.names(a.names)): print(i, n)
    if a.dialogue is not None: print(r.dialogue(a.dialogue))
    if a.check:
        for name, n, of in checks(r, AdvanceScript(r)): print('%-62s %d of %d' % (name, n, of))
    if a.compare:
        for what, n, of, bad in compare(r, Media(a.compare)): print('%-36s %4d of %4d equal%s' % (what, n, of, '; not ' + ' '.join(map(str, bad[:60])) if bad else ''))
    if a.map is not None:
        s = AdvanceScript(r); print('map %d %s, header %s; starts CA+%05X' % (a.map, s.place(a.map), s.header(a.map).hex(' '), s.start_event(a.map) - EVENTS[0]))
        for kind in ('triggers', 'npcs', 'exits', 'chests'):
            for t in getattr(s, kind)(a.map): print('  %-8s %s' % (kind, ' '.join('%s=%s' % (k, 'CA+%05X' % (v - EVENTS[0]) if k == 'event' and v else v) for k, v in t.items() if k != 'raw')))
        if a.out: os.makedirs(a.out, exist_ok=True); w, h, rows = r.map_image(a.map); png(os.path.join(a.out, '%03d.png' % a.map), w, h, rows)
    if a.all:
        if not a.out: sys.exit('--out DIR is needed')
        export(r, a.out)
        for i in range(r.NSONGS):
            if r.song(i)[4]: save(os.path.join(a.out, 'songs' if i < 100 else 'effects'), '%03d.mid' % i, r.song_midi(i))
        for i, w in enumerate(r.samples()): save(os.path.join(a.out, 'samples'), '%03d.wav' % i, r.sample_wav(w))
    return 0


if __name__ == '__main__': sys.exit(main())
