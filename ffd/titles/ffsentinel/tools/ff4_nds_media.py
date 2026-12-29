#!/usr/bin/env python3
"""Final Fantasy IV for Nintendo DS (USA): pictures, drawn maps, menus, music, sounds, effects.

  python3 tools/ff4_nds_media.py GAME.nds --check               every file of these kinds read to its last byte, every reference followed
  python3 tools/ff4_nds_media.py GAME.nds --songs               the songs: number, the makers' name, title in the game's music player
  python3 tools/ff4_nds_media.py GAME.nds --midi DIR | --wav DIR [--only TEXT]    songs as MIDI, recordings as WAV (keep all of these out of Git)
  python3 tools/ff4_nds_media.py GAME.nds --menu NAME | --menus one menu as text; the menus of the 34 files
  python3 tools/ff4_nds_media.py GAME.nds --rewards             what each dungeon map gives when all of it was walked
  python3 tools/ff4_nds_media.py GAME.nds --effect N | --effects        one file of effects whole; all of them with their parts
  python3 tools/ff4_nds_media.py GAME.nds --draw DIR [--only TEXT]      PNGs: drawn maps with their boxes, screens, cells, menus

Forms (HIGH): pictures, sound archives, menus and effects are those of FF3 for DS (nds_2d.py, nds_sound.py, ff3_nds_menus.py, ff3_nds_effects.py); here a menu is a
`unit` with a name, a frame has x, y, width, height, a behaviour FBText (message, letters, side), FBTextSCC (a line the program fills) or FBSprite.
  drawn map of a dungeon: `MAP.NCGR`, `.NCLR`, `MAP_00.NSCR` the map, `MAP_02.NSCR` the
    blank sheet over what was not walked yet.
  .nmi of a dungeon, 316 bytes (overlay 8, 0212BBB4): s16 boxes, s16 others, s16 ways, width, height, by how much the marks are moved (x, z), one mark more (x, z), s16, flag of bank 1 that says
    the map is complete, s16; at 24 boxes (x, z, flag of bank 1) x 30, at 204 ways (x, z) x 20, at 284 others (x, z, two more) x 4.
  .nmi of a town: s16 marks, 12 x s16, 63, 100, width, height, by how much the marks are moved; of a world (field_0n_00): s16 marks, width, height, the same two; then for both 8 bytes a
    mark: x, z and two more (town: a number and a kind; world: a kind and a number, 500 and on).
  .nmd: u16 squares, 32 x 24 x u16: 1 where a square has to be walked, u16 0.
Read-only on its input.
"""
import argparse
import collections
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff3_nds_effects as E
import ff3_nds_menus as W
import ff4_nds as Q
import ff4_nds_maps as X
import nds_2d
import nds_sound
import nds_textures

FONTS = ('BABIL_SMALL', 'BABIL_LARGE')


class Menus:
    """`menus` {name: (file, Node)}: StatusMenu, ShopEffect ... A name that several files use has the file's behind it."""

    def __init__(self, game, pictures=None):
        self.game = game if isinstance(game, Q.Game) else Q.Game(game)
        self.pictures = pictures or nds_2d.Pictures(self.game.rom)
        self.menus, self.left = {}, {}
        for n in self.game.rom.listed('MENU_LAYOUT/'):
            file = n.split('/')[1].split('.')[0].replace('MenuLayout_', '')
            root, self.left[file] = W.tree(self.game.rom.get(n))
            for unit in root.all('unit'):
                name = unit.get('name')
                self.menus[name if name not in self.menus else '%s (%s)' % (name, file)] = (file, unit)

    def frames(self, menu):
        out = []

        def go(node, depth, x, y):
            for f in node.all('frame'):
                fx, fy = x + (f.get('x') or 0), y + (f.get('y') or 0)
                out.append((depth, f, fx, fy)); go(f, depth + 1, fx, fy)
        go(self.menus[menu][1], 0, 0, 0)
        return out

    def listing(self, menu):
        tx, out = self.game.texts(), []
        for depth, f, x, y in self.frames(menu):
            says = []
            for b in f.all('behavior'):
                p = [n.value for n in b.all('parameter')]
                says.append('"%s"' % self.game.plain(tx.get(p[0], '?')) if b.value == 'FBText' and p else '%s(%s)' % (b.value, ', '.join(map(str, p))))
            near = ', '.join('%s %s' % (n.name, n.value) for n in f.below if n.name in ('group', 'choices', 'link', 'top') and n.value is not None)
            out.append('%s%s at %d %d, %d x %d%s%s' % ('  ' * depth, f.get('id') if f.get('id') is not None else '(no id)', x, y, f.get('width') or 0, f.get('height') or 0,
                                                     ': ' + '; '.join(says) if says else '', '; ' + near if near else ''))
        return out

    def draw(self, menu):
        """The menu's words where they stand and an outline round what the program fills: (w, h, rgba)."""
        c, tx = nds_2d.Canvas(256, 192), self.game.texts()
        for k in range(0, len(c.b), 4): c.b[k:k + 4] = bytes((26, 34, 74, 255))
        for _d, f, x, y in self.frames(menu):
            w, h = f.get('width') or 0, f.get('height') or 0
            b = next(iter(f.all('behavior')), None); p = [n.value for n in b.all('parameter')] if b else []
            if b is not None and b.value == 'FBText' and p and p[0] in tx: self.write(c, self.game.plain(tx[p[0]]), x, y, w, h, bool(p[1]) if len(p) > 1 else False, p[2] if len(p) > 2 else 0)
            elif w > 1 and h > 1:
                for k in range(0, w, 2): c.dot(x + k, y, (120, 170, 220)); c.dot(x + k, y + h - 1, (120, 170, 220))
                for k in range(0, h, 2): c.dot(x, y + k, (120, 170, 220)); c.dot(x + w - 1, y + k, (120, 170, 220))
        return c.done()

    def write(self, canvas, text, x, y, w, h, large=False, side=0):
        font = self.pictures.get(FONTS[bool(large)], 'NFTR')
        glyph = lambda ch: font.glyphs[font.letters.get(ord(ch), font.letters.get(ord('?'), 0))]
        long = sum(glyph(ch)[3] for ch in text); px = x + (w - long if side == 1 else (w - long) // 2 if side == 2 else 0); py = y + ((h - font.high) // 2 if h else 0)
        for ch in text:
            rows, left, _w, step = glyph(ch)
            for j, row in enumerate(rows):
                for i, v in enumerate(row):
                    if v: canvas.dot(px + left + i, py + j, (248, 248, 248))
            px += step


class DrawnMaps:
    """The maps of the lower screen: what is marked on them and what they are painted from."""

    def __init__(self, maps, pictures=None):
        self.maps = maps if isinstance(maps, X.Maps) else X.Maps(maps)
        self.rom = self.maps.rom; self.pictures = pictures or nds_2d.Pictures(self.rom)
        self.files = {n.split('/')[1][:-4]: n for n in self.rom.listed('NAVIMAP/') if n.endswith('.nmi')}

    def marks(self, name):
        """{kind 'dungeon' or 'town', size, middle, boxes [(x, z, flag)], ways [(x, z)], flag, ... or marks [(x, z, kind, number)]}"""
        d = self.rom.get(self.files[name])
        if len(d) == 316:
            h = struct.unpack_from('<12h', d); boxes, others, ways = h[:3]
            if any(d[24 + 6 * boxes:204]) or any(d[204 + 4 * ways:284]) or any(d[284 + 8 * others:]): raise ValueError('marks of ' + name)
            return {'kind': 'dungeon', 'size': h[3:5], 'middle': h[5:7], 'mark': h[7:9], 'after': h[9], 'flag': h[10], 'last': h[11], 'boxes': [struct.unpack_from('<3h', d, 24 + 6 * i) for i in range(boxes)],
                    'ways': [struct.unpack_from('<2h', d, 204 + 4 * i) for i in range(ways)], 'others': [struct.unpack_from('<4h', d, 284 + 8 * i) for i in range(others)]}
        if name.startswith('field_'):
            n, w, h, x, z = struct.unpack_from('<5h', d)
            if len(d) != 10 + 8 * n: raise ValueError('marks of ' + name)
            return {'kind': 'world', 'size': (w, h), 'middle': (x, z), 'marks': [struct.unpack_from('<4h', d, 10 + 8 * i) for i in range(n)]}
        h = struct.unpack_from('<19h', d)
        if h[0] < 0 or len(d) != 38 + 8 * h[0]: raise ValueError('marks of ' + name)
        return {'kind': 'town', 'size': h[15:17], 'middle': h[17:19], 'head': h[1:15], 'marks': [struct.unpack_from('<4h', d, 38 + 8 * i) for i in range(h[0])]}

    def squares(self, name):
        """The 768 squares of the map, 1 where one has to be walked; None when the map has no such list."""
        path = 'NAVIMAP/%s.nmd' % name
        if path not in self.rom.ids: return None
        d = self.rom.get(path); n, *grid, last = struct.unpack('<770H', d)
        if last or sum(grid) != n or set(grid) - {0, 1}: raise ValueError('squares of ' + name)
        return grid

    def layers(self, name):
        """The screens of a map: `_00` the map, `_02` the blank sheet that covers what was not walked yet."""
        return [n for n in sorted(self.pictures.names) if re.fullmatch('NAVIMAP/' + re.escape(name) + r'(_\d\d)?', n) and 'NSCR' in self.pictures.names[n]]

    def colours(self, name):
        """Its own, or for the three Crystal Chambers (d06_09, d08_23, d12_22), which have none, those of the dungeon's map before it."""
        own = self.pictures.get('NAVIMAP/' + name, 'NCLR')
        if own is not None: return own
        before = [n for n in sorted(self.files) if n[:4] == name[:4] and n < name and 'NCLR' in self.pictures.names.get('NAVIMAP/' + n, {})]
        return self.pictures.get('NAVIMAP/' + before[-1], 'NCLR') if before else None

    def paint(self, name, marks=True):
        p, base = self.pictures, 'NAVIMAP/' + name
        tiles, colours = p.get(base, 'NCGR'), self.colours(name)
        names = self.layers(name)
        if tiles is None or colours is None or not names: return None
        w, h, dots = nds_2d.paint_screen(p.get(names[0], 'NSCR'), tiles, colours)
        c = nds_2d.Canvas(w, h); c.b[:] = dots
        q = self.marks(name) if name in self.files else None
        if marks and q:                                        # a map spans its whole screen of 256 x 192
            place = lambda x, z: (int(128 + (x + q['middle'][0]) * 256 / q['size'][0]), int(96 + (z + q['middle'][1]) * 192 / q['size'][1]))
            for rgb, points in (((255, 210, 60), [b[:2] for b in q.get('boxes', ())]), ((90, 220, 255), q.get('ways', ())), ((255, 120, 120), [b[:2] for b in q.get('marks', ())])):
                for x, z in points:
                    u, v = place(x, z)
                    for j in range(-2, 3):
                        for i in range(-2, 3): c.dot(u + i, v + j, (20, 20, 20) if max(abs(i), abs(j)) == 2 else rgb)
        return c.done()

    def rewards(self):
        """[(map, flag, thing, count)]: what the scripts give when the drawn map is complete."""
        out, m = [], self.maps
        flags = {self.marks(n)['flag']: n for n in self.files if self.marks(n)['kind'] == 'dungeon'}
        for n in m.names():
            code = m.script(n).code
            for k, (p, op, w) in enumerate(code):
                if m.ops[op]['name'] != 'jump_unless' or w[0] != 1 or w[1] not in flags or p not in m.reached(n): continue
                for _p, o, v in code[k + 1:k + 12]:
                    if m.ops[o]['name'] in ('give', 'give_gil'): out.append((flags[w[1]], w[1], v[0] if m.ops[o]['name'] == 'give' else None, v[1] if m.ops[o]['name'] == 'give' else v[0])); break
                    if m.ops[o]['name'] in ('end', 'jump_unless'): break
        return sorted(set(out))


class Effects(E.Effects):
    """The files of the pack EFFECT. The makers' names of the parts are not on this cartridge; pictures and models keep theirs."""

    def __init__(self, game):
        self.game = game if isinstance(game, Q.Game) else Q.Game(game)
        rom = self.rom = self.game.rom
        self.files = {n.split('/')[1].split('.')[0]: E.File(rom.get(n)) for n in rom.listed('EFFECT/') if '.efp' in n}
        self.by_number = {f.number: n for n, f in self.files.items()}
        self.list = self._list(rom.get('EFFECT/effect.efi.lz'), lambda d, a: a)
        self.names = {}

    def name(self, number, member):
        if number not in self.by_number: return '?'
        p = self.members(number).get(member)
        return '?' if p is None else (os.path.basename(p.source.replace('\\', '/')).split('.')[0] or 'sequence %d' % member)

    def used(self):
        """{(file, member): [what starts it]}: spells and abilities of the party (cast_look) and of monsters (monster_effect)."""
        out, names = collections.defaultdict(list), self.game.names()
        for table in ('cast_look', 'monster_effect'):
            for r in self.game.table(table):
                if r['effect']: out[r['effect'], r['show']].append(names.get(r['number']) or 'ability %d' % r['number'])
        return out

    def check(self):
        lines, ok = [], lambda what, yes, note='': lines.append((what, bool(yes), note))
        left = {n: f.left() for n, f in self.files.items()}
        kinds = collections.Counter(p.kind for f in self.files.values() for p in f.parts); every = [p for f in self.files.values() for p in f.parts]
        ok('%d files of effects, every part of one of five classes, no two parts share a byte' % len(self.files), len(self.files) == 533 and None not in left.values() and None not in kinds, ', '.join('%s %d' % kv for kv in sorted(kinds.items(), key=str)))
        loud = {n: v for n, v in left.items() if v and v[1]}
        ok('what lies between the parts is zero, or the CCh the makers\' compiler fills with, but in four files', sorted(loud) == ['e127', 'e642', 'e646', 'e650'], '%d bytes%s' % (sum(v[0] for v in left.values() if v), '; otherwise: %s' % loud if loud else ''))
        ok('every film and every picture has the lengths its head says', all(p.looks.good and p.picture.good for p in every if p.looks))
        starts = [(f.number, o) for f in self.files.values() for p in f.parts if p.kind == 'sequence' for o in p.orders if o[0] == 'start']
        gone = [(n, o[1], o[2]) for n, o in starts if o[1] not in self.list or o[2] >= len(self.list[o[1]]) or not self.list[o[1]][o[2]]]
        ok('every sequence starts only parts that are there', not gone, '%d starts%s' % (len(starts), '; not there: %s' % gone[:4] if gone else ''))
        odd = [f.number for f in self.files.values() if [v for v in self.list.get(f.number, ()) if v] != [p.number for p in f.parts]]
        spare = sorted(set(self.by_number) - set(self.list))
        ok('the list names the parts of each file in their order, but for three files that it leaves out', odd == spare == [231, 242, 435], '%d files, %d members; left out: %s' % (len(self.list), sum(map(len, self.list.values())), ' '.join('e%d' % n for n in spare)))
        used = self.used(); gone = {k: v for k, v in used.items() if k[0] not in self.list or k[1] >= len(self.list[k[0]])}
        ok('every effect of a spell or an ability, of the party and of monsters, is there', not gone and len(used) > 100, '%d%s' % (len(used), '; not there: %s' % dict(list(gone.items())[:4]) if gone else ''))
        return lines


class Sounds:
    def __init__(self, game):
        self.game = game if isinstance(game, Q.Game) else Q.Game(game); self.rom = self.game.rom
        self.archives, self.behind = {}, {}
        for kind in ('BGM', 'SE'):
            d = self.rom.file('SOUND/%s/sound_data.sdat' % kind); size, = struct.unpack_from('<I', d, 8)
            self.archives[kind], self.behind[kind] = nds_sound.Archive(d[:size]), d[size:]
        self.header = {}
        for line in self.rom.file('SOUND/BGM/sound_data.sadl').decode('ascii').splitlines():
            word = line.split()
            if len(word) == 3 and word[0] == '#define': self.header[word[1]] = int(word[2])

    def songs(self):
        """[(number, the makers' name, title in the music player or '')]"""
        a, tx = self.archives['BGM'], self.game.texts()
        listed = {r['song']: tx.get(r['title_message'], '') for r in self.game.table('music_player')}
        return [(i, a.name('sequence', i), listed.get(i, '')) for i in a.there('sequence')]


def check(game):
    g = game if isinstance(game, Q.Game) else Q.Game(game)
    pictures = nds_2d.Pictures(g.rom); lines, ok = [], None
    ok = lambda what, yes, note='': lines.append((what, bool(yes), note))
    for what, yes, note in nds_2d.check(pictures):
        if 'cells with their own dots' in what: ok(what + ', but one of wireless_support', note.count('wireless_support') == 3 and note.count(':') == 3); continue
        ok(what, yes, note)
    for what, yes, note in nds_textures.check(g.rom): ok(what, yes, note)
    menus = Menus(g, pictures)
    lost = [(n, p[0]) for n in menus.menus for _d, f, *_ in menus.frames(n) for b in f.all('behavior') if b.value == 'FBText' for p in [[q.value for q in b.all('parameter')]] if p and p[0] not in g.texts()]
    ok('34 files of menus read to their last byte; every message they name is there, but for words of the link play', len(menus.left) == 34 and all(menus.menus[n][0].startswith('CS') for n, _m in lost), '%d menus, %d frames; not there: %s' % (len(menus.menus), sum(len(menus.frames(n)) for n in menus.menus), lost[:6]))
    drawn = DrawnMaps(X.Maps(g), pictures); kinds = collections.Counter(drawn.marks(n)['kind'] for n in drawn.files)
    ok('%d drawn maps: marks read to the last byte' % len(drawn.files), kinds == {'dungeon': 148, 'town': 107, 'world': 3}, str(dict(kinds)))
    box = collections.defaultdict(set)
    for b in drawn.maps.boxes(): box[b[0]].add(b[4])
    odd = {n: sorted({b[2] for b in drawn.marks(n)['boxes']} ^ box[n]) for n in drawn.files if drawn.marks(n)['kind'] == 'dungeon' and {b[2] for b in drawn.marks(n)['boxes']} != box[n]}
    ok('the boxes on 142 of 148 dungeon maps are the boxes of the scripts; on six the scripts have one or two more', len(odd) == 6 and all({b[2] for b in drawn.marks(n)['boxes']} <= box[n] for n in odd), ', '.join('%s flag %s' % (n, ' '.join(map(str, f))) for n, f in odd.items()))
    grids = [n for n in {k.split('/')[1][:-4] for k in g.rom.listed('NAVIMAP/') if k.endswith('.nmd')} if drawn.squares(n) is not None]
    ok('152 lists of the squares that have to be walked add up to the number in front of them', len(grids) == 152)
    r = drawn.rewards(); ok('rewards for maps that were walked whole', len({x[0] for x in r}) == 75, '%d maps' % len({x[0] for x in r}))
    for what, yes, note in Effects(g).check(): ok(what, yes, note)
    s = Sounds(g)
    for kind, a in s.archives.items():
        for what, yes, note in nds_sound.check(a): ok('%s: %s' % (kind, what), yes, note)
    whole = g.rom.file('SOUND/BGM/sound_data.sdat'); tail = s.behind['BGM']
    ok('behind the archive of the songs its own last 157,984 bytes stand once more', len(tail) == 157984 and whole[len(whole) - 2 * len(tail):-len(tail)] == tail and not s.behind['SE'])
    songs = s.songs(); ok('56 songs, 54 of them in the music player with a title', len(songs) == 56 and sum(bool(t) for *_, t in songs) == 54, 'without: ' + ', '.join('%d %s' % x[:2] for x in songs if not x[2]))
    return lines


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('game')
    for a in ('check', 'songs', 'menus', 'rewards', 'effects'): p.add_argument('--' + a, action='store_true')
    p.add_argument('--menu'); p.add_argument('--effect', type=int); p.add_argument('--midi'); p.add_argument('--wav'); p.add_argument('--draw'); p.add_argument('--only', default='')
    a = p.parse_args()
    g = Q.Game(a.game)
    if a.check:
        bad = 0
        for what, yes, note in check(g): print('%-4s %s%s' % ('ok' if yes else 'FAIL', what, ' (%s)' % note if note else '')); bad += not yes
        sys.exit(bad != 0)
    if a.songs:
        for number, name, title in Sounds(g).songs(): print('%3d  %-16s %s' % (number, name, title))
    if a.midi or a.wav:
        s = Sounds(g); os.makedirs(a.midi or a.wav, exist_ok=True)
        if a.midi:
            for number, name, title in s.songs():
                if a.only.lower() in (name + title).lower():
                    with open(os.path.join(a.midi, '%02d_%s.mid' % (number, name)), 'wb') as f: f.write(nds_sound.midi(s.archives['BGM'].sequence(number)[0], title=title or name))
        else:
            for kind, x in s.archives.items():
                for i in x.there('waves'):
                    w = x.waves(i)
                    for k in range(len(w.all)):
                        name = '%s_%03d_%03d' % (kind, i, k)
                        if a.only.lower() in name.lower():
                            with open(os.path.join(a.wav, name + '.wav'), 'wb') as f: f.write(w.wav(k))
    if a.menus:
        m = Menus(g)
        for name, (file, _u) in m.menus.items(): print('%-28s %-20s %4d frames' % (name, file, len(m.frames(name))))
    if a.menu: print('\n'.join(Menus(g).listing(a.menu)))
    if a.rewards:
        d = DrawnMaps(X.Maps(g)); names = g.names()
        for name, flag, thing, count in d.rewards(): print('%-8s %-24s flag 1 %d  %s' % (name, d.maps.place(name)[0], flag, '%d %s' % (count, names.get(thing, thing)) if thing is not None else '%d gil' % count))
    if a.effects or a.effect is not None:
        e = Effects(g); used = e.used()
        if a.effect is not None: print('\n'.join(e.told(a.effect)))
        else:
            for number, name in sorted(e.by_number.items()):
                by = ['%d %s' % (k[1], ', '.join(v)) for k, v in sorted(used.items()) if k[0] == number]
                print('%4d %-8s %s%s' % (number, name, ', '.join(e.name(number, i) for i in e.members(number)), '  <- ' + '; '.join(by) if by else ''))
    if a.draw:
        os.makedirs(a.draw, exist_ok=True); pictures = nds_2d.Pictures(g.rom); d, m = DrawnMaps(X.Maps(g), pictures), Menus(g, pictures)
        save = lambda name, picture: nds_2d.png(os.path.join(a.draw, re.sub(r'[/ ]', '_', name) + '.png'), *picture)
        for name in sorted(d.files):
            if a.only in 'map ' + name: x = d.paint(name); x and save('map ' + name, x)
        for name in m.menus:
            if a.only in 'menu ' + name: save('menu ' + name, m.draw(name))
        for name in sorted(pictures.names):
            if a.only not in name or name.startswith('NAVIMAP/'): continue
            screen, tiles, colours, cells = (pictures.get(name, k) for k in ('NSCR', 'NCGR', 'NCLR', 'NCER'))
            if screen and tiles and colours: save(name, nds_2d.paint_screen(screen, tiles, colours))
            dots = pictures.get(name, 'NCBR') or tiles
            if cells and dots and colours:
                for i in range(len(cells.cells)): save('%s cell %02d' % (name, i), nds_2d.paint_cell(cells, i, dots, colours))


if __name__ == '__main__':
    main()
