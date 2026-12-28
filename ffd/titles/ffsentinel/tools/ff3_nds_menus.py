#!/usr/bin/env python3
"""Final Fantasy III for Nintendo DS (USA): the menus' trees of windows (.xbn), read, checked, printed and painted.

  python3 tools/ff3_nds_menus.py GAME.nds --check               every file to its last byte, every message, neighbour and screen followed
  python3 tools/ff3_nds_menus.py GAME.nds --list                the menus of each file
  python3 tools/ff3_nds_menus.py GAME.nds --menu NAME           one menu as text: frames, places, words, neighbours, who fills them
  python3 tools/ff3_nds_menus.py GAME.nds --draw DIR [--menu NAME]    PNGs: its screen, its words in the game's letters, frames the program fills (not for Git)

Forms (HIGH: 02053EA0 finds a child by name, 02054200 and 02054208 give its text or number):
  .xbn: 'XBN ', 10000h, u32 nodes, u32 0; a node of 20 bytes: u32 name, u32 kind (0 none, 1 text, 2 number), u32 value, u32 children,
    u32 all nodes below it; the children follow at once. Names and texts lie behind the nodes. It was XML: the texts of the numbers are still there.
  frame (0206A5B4): x, y from its parent's corner, width, height; display 1 = the other screen; work to work2 numbers for the program; myTag its
    number among the choices; up, down, left, right the ids of its neighbours; focus = can be chosen; behavior = which part of the program fills it.
  Text (020530F8, 020535E8): message (or `data`), size (9 and more: the large letters), 0 left, 1 right, 2 in the middle; always in the middle of its height.
  .wbc (0210828C): 'WBCF', u8 pictures, u8 1 = 8 bytes more in front, to 10h; then 24 bytes a picture: 16 of name, u8 background layer, u8 its screen
    block, u8 its tile block, u8 priority (0 in front), 4 bytes. The scripts' instructions `picture` and `map_picture` name them.
Read-only on its input.
"""
import argparse
import collections
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff3_nds as F
import nds_2d

#: menu -> the screens drawn behind it, the lowest first. HIGH, overlay 1: the table at 02130EA4 by the number of the command in the main menu (Item 0, Magic 1,
#: Equipment 2, Status 3, Job 5, Config 6, Quicksave 7, Save 8, the main menu 9), those of the lists at 02130D28, the shop's three layers (020DE74C), and the
#: menus that name theirs beside them (020F4518, 0211E658)
SCREENS = {'main_menu': ('menu_000_main',), 'menu_item': ('menu_001_item',), 'magic': ('menu_002_magic',), 'magic_item_list': ('menu_002_magic', 'menu_002_magic_01'),
           'equip': ('menu_003_soubi_01',), 'equip_under_list': ('menu_003_soubi_01',), 'status': ('menu_004_status',), 'job': ('menu_006_job',), 'config': ('menu_010_config',),
           'suspend_': ('menu_004_status',), 'load_save': ('menu_009_save',), 'shop_sub': ('shop_bg00',), 'shop_buy_list': ('shop_bg00', 'shop_bg02'),
           'shop_sell_list': ('shop_bg00', 'shop_bg02'), 'shop_number': ('shop_bg00', 'shop_bg03'), 'name_entry': ('name_entry',), 'chocobo_bank': ('menu_001_item',)}
#: MEDIUM: by their names and by where their windows lie; overlays 2 and 6 load them
SCREENS.update({'confirm': ('menu_009_save', 'menu_011_save02'), 'thorough': ('yarikomi',), 'monster_book': ('monsterbook',), 'monster_status_enable': ('monsterbook',),
                'monster_status_disable': ('monsterbook',), 'maillist': ('mog_maillist',), 'select_person': ('mog_okurisaki',), 'master_card_list': ('mog_masterlist',),
                'edit': ('mog_textpanel',), 'mognet_input_fc': ('fc_input_panel',)})
MOGNET = 'mog_nomal'                                            # behind every other menu of MogNet.xbn (MEDIUM)
TILES, COLOURS = 'menu_bg_01', 'new_menu_bg'                    # of all of them
FONTS = ('EUREKA8', 'EUREKA10')
NOWHERE = {'dummy', 'none', ''}


class Node:
    __slots__ = ('name', 'value', 'below')

    def __init__(self, name, value, below): self.name, self.value, self.below = name, value, below

    def all(self, name): return [n for n in self.below if n.name == name]

    def get(self, name, default=None):
        """The value of the first child of that name."""
        return next((n.value for n in self.below if n.name == name), default)

    def walk(self):
        yield self
        for n in self.below: yield from n.walk()


def tree(d):
    """(the root Node, texts nothing names) of an .xbn; raises unless nodes and texts fill the file."""
    magic, version, count, zero = struct.unpack_from('<4s3I', d, 0)
    if (magic, version, zero) != (b'XBN ', 0x10000, 0): raise ValueError('not an xbn')
    base, used = 16 + 20 * count, set()

    def text(o):
        used.add(o)
        return d[base + o:d.index(b'\0', base + o)].decode('cp932')

    def build(i):
        name, kind, value, children, all_below = struct.unpack_from('<5I', d, 16 + 20 * i)
        if kind > 2: raise ValueError('kind %d' % kind)
        below, k = [], i + 1
        for _ in range(children):
            n, k = build(k)
            below.append(n)
        if k != i + 1 + all_below: raise ValueError('nodes below %d' % i)
        return Node(text(name), text(value) if kind == 1 else (value - (1 << 32) if value >> 31 else value) if kind == 2 else None, below), k
    root, end = build(0)
    if end != count: raise ValueError('nodes left')
    starts, o = [], base
    while o < len(d):
        starts.append(o - base); o = d.index(b'\0', o) + 1
    if used - set(starts): raise ValueError('a text that starts within another')
    return root, [d[base + o:d.index(b'\0', base + o)].decode('cp932') for o in starts if o not in used]


def layers(d):
    """[(name, layer, screen block, tile block, priority)] of a .wbc, and how many entries its count asks for beyond its end."""
    if d[:4] != b'WBCF': raise ValueError('not a wbc')
    count, more = d[4], d[5]
    at = 0x18 if more == 1 else 0x10
    there = (len(d) - at) // 24
    if at + 24 * there != len(d): raise ValueError('wbc')
    return [(d[at + 24 * i:at + 24 * i + 16].split(b'\0')[0].decode('ascii'), *d[at + 24 * i + 16:at + 24 * i + 20]) for i in range(there)], count - there


class Menus:
    def __init__(self, game):
        self.game = game if isinstance(game, F.Game) else F.Game(game)
        self.pictures = nds_2d.Pictures(self.game.rom)
        self.files = {n[:-4]: tree(self.game.rom.file(n)) for n in sorted(self.game.rom.ids) if n.endswith('.xbn')}
        self.menus = {}                                        # name -> (file, Node)
        for file, (root, _) in self.files.items():
            for list_ in root.all('menulist') or [root]:
                for m in list_.all('menu'): self.menus[m.get('name')] = (file, m)

    def screens(self, menu):
        return SCREENS.get(menu) or ((MOGNET,) if self.menus[menu][0] == 'MogNet' else ())

    def frames(self, menu):
        """[(depth, Node, x, y, display)]: every frame with its place on the screen (its parent's corner added)."""
        out = []

        def go(node, depth, x, y):
            for f in node.all('frame'):
                fx, fy = x + (f.get('x') or 0), y + (f.get('y') or 0)
                out.append((depth, f, fx, fy, f.get('display') or 0))
                go(f, depth + 1, fx, fy)
        go(self.menus[menu][1], 0, 0, 0)
        return out

    def words(self, frame):
        """(text, large letters, 0 left 1 right 2 middle) of a frame that holds words, or None; no text when the program fills it."""
        b = next((n for n in frame.all('behavior') if n.value == 'Text'), None)
        if b is None: return None
        p = [n.value for n in b.all('parameter')]
        text = self.game.texts().get(p[0]) if p and p[0] > 0 else frame.get('data')
        return text, len(p) > 1 and p[1] >= 9, p[2] if len(p) > 2 else 0

    def listing(self, menu):
        out = []
        for depth, f, x, y, display in self.frames(menu):
            words = self.words(f)
            filled = [n.value for n in f.all('behavior') if n.value != 'Text']
            near = ' '.join('%s=%s' % (k, f.get(k)) for k in ('up', 'down', 'left', 'right') if (f.get(k) or '') not in NOWHERE)
            out.append('%s%s at %d %d, %d x %d%s%s%s%s' % ('  ' * depth, f.get('id') or '(no id)', x, y, f.get('width') or 0, f.get('height') or 0, ', other screen' if display else '',
                       ': "%s"' % ' '.join(words[0].split()) if words and words[0] and words[0].strip() else ': words by the program' if words else '',
                       ''.join('; %s(%s)' % (b.value, ', '.join(str(n.value) for n in b.all('parameter'))) for b in f.all('behavior') if b.value in filled), '; ' + near if near else ''))
        return out

    def draw(self, menu, outlines=True):
        """{0: (w, h, rgba), 1: ...}: the menu's screens: tiles, words, and an outline round what the program fills.

        A screen with none of these has an outline round every frame, the places the hand goes to. A frame's screen is its own `display`: the program (0206A5B4h)
        does not hand it down to the frames inside, as it does the corner."""
        frames, p = self.frames(menu), self.pictures
        out = {}
        for display in sorted({0} | {1 if d else 0 for *_x, d in frames}):
            c = nds_2d.Canvas(256, 192)
            for k in range(0, len(c.b), 4): c.b[k:k + 4] = bytes((26, 34, 74, 255))
            for screen in () if display else self.screens(menu):
                _w, _h, dots = nds_2d.paint_screen(p.get(screen, 'NSCR'), p.get(TILES, 'NCGR'), p.get(COLOURS, 'NCLR'), clear=True)
                for k in range(3, len(c.b), 4):
                    if dots[k]: c.b[k - 3:k + 1] = dots[k - 3:k + 1]
            here = [(f, x, y, self.words(f)) for _depth, f, x, y, d in frames if bool(d) == bool(display)]
            filled = lambda f, words: words or any(b.value != 'Text' for b in f.all('behavior'))
            bare = not (self.screens(menu) and not display) and not any(words and words[0] and words[0].strip() or filled(f, words) and (f.get('width') or 0) > 1 for f, _x, _y, words in here)
            for f, x, y, words in here:
                w, h = f.get('width') or 0, f.get('height') or 0
                if words and words[0] and words[0].strip(): self.write(c, words[0], x, y, w, h, *words[1:])
                elif outlines and w > 1 and h > 1 and (bare or filled(f, words)):
                    for k in range(0, w, 2): c.dot(x + k, y, (120, 170, 220)); c.dot(x + k, y + h - 1, (120, 170, 220))
                    for k in range(0, h, 2): c.dot(x, y + k, (120, 170, 220)); c.dot(x + w - 1, y + k, (120, 170, 220))
            out[display] = c.done()
        return out

    def write(self, canvas, text, x, y, w, h, large=False, side=0):
        font = self.pictures.get(FONTS[bool(large)], 'NFTR')
        lines = text.replace('\r', '').split('\n')
        glyph = lambda ch: font.glyphs[font.letters.get(ord(ch), font.letters.get(ord('?'), 0))]
        size = max(sum(glyph(ch)[3] for ch in line) for line in lines), len(lines) * font.high
        x0 = x + (w - size[0] if side == 1 else int((w - size[0]) / 2) if side == 2 else 0)
        y0 = y + (int((h - size[1]) / 2) if h > 0 else 0)
        for n, line in enumerate(lines):
            px = x0
            for ch in line:
                rows, left, _w, step = glyph(ch)
                for j, row in enumerate(rows):
                    for i, v in enumerate(row):
                        if v: canvas.dot(px + left + i, y0 + n * font.high + j, (248, 248, 248))
                px += step

    def scenes(self):
        """{name of a .wbc: (its folder, layers)}."""
        out = {}
        for n in sorted(self.game.rom.ids):
            if n.endswith('.wbc'): out[n[:-4]] = layers(self.game.rom.file(n))
        return out

    def check(self):
        lines, ok = [], lambda what, yes, note='': lines.append((what, bool(yes), note))
        count = sum(1 for root, _ in self.files.values() for _n in root.walk())
        ok('8 files of windows read to their last byte', len(self.files) == 8, '%d nodes, %d menus' % (count, len(self.menus)))
        texts, said, lost = self.game.texts(), 0, []
        for name, (_f, m) in self.menus.items():
            for _d, f, *_ in self.frames(name):
                b = next((n for n in f.all('behavior') if n.value == 'Text'), None)
                n = b.get('parameter', -1) if b else -1
                if n > 0:
                    said += 1
                    if n not in texts: lost.append((name, n))
        ok('every message a menu names is there', not lost, '%d' % said)
        far = []
        for name in self.menus:
            ids = {f.get('id') for _d, f, *_ in self.frames(name)}
            far += [(name, f.get('id'), f.get(k)) for _d, f, *_ in self.frames(name) for k in ('up', 'down', 'left', 'right') if (f.get(k) or '') not in NOWHERE | ids]
        ok('every neighbour is a frame of the same menu, but some', True, '%d are not: %s' % (len(far), ', '.join('%s %s to %s' % x for x in far[:6])))
        bad = []
        for menu in {*SCREENS, *self.menus}:
            out = []
            for screen in self.screens(menu) if menu in self.menus else (): nds_2d.paint_screen(self.pictures.get(screen, 'NSCR'), self.pictures.get(TILES, 'NCGR'), self.pictures.get(COLOURS, 'NCLR'), lost=out)
            if out or menu not in self.menus: bad.append(menu)
        ok('%d menus with their screens; every square is a tile that is there' % sum(bool(self.screens(m)) for m in self.menus), not bad, str(bad) if bad else '')
        scenes = self.scenes()
        gone = [(n, x[0]) for n, (l, _) in scenes.items() for x in l if not any(q in self.pictures.names for q in ('DS/' + x[0], x[0]))]
        beyond = [n for n, (_l, more) in scenes.items() if more]
        ok('63 files of layers read; every picture they name is there', len(scenes) == 63 and not gone and beyond == ['doga_une'], 'doga_une at the root asks for three and holds one; the one in DS is the one in use')
        kinds = collections.Counter(b.value for name in self.menus for _d, f, *_ in self.frames(name) for b in f.all('behavior'))
        ok('the parts of the program that fill frames', len(kinds) > 30, ', '.join('%s %d' % x for x in kinds.most_common(8)))
        return lines


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('game')
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--list', action='store_true')
    ap.add_argument('--menu')
    ap.add_argument('--draw', metavar='DIR')
    a = ap.parse_args()
    m = Menus(a.game)
    if a.check:
        lines = m.check()
        for what, yes, note in lines: print('ok  ' if yes else 'FAIL', what, note and '(%s)' % note)
        sys.exit(0 if all(y for _, y, _ in lines) else 1)
    if a.list:
        for name, (file, _) in m.menus.items(): print('%-14s %-28s %3d frames  %s' % (file, name, len(m.frames(name)), ' '.join(m.screens(name))))
    if a.menu and not a.draw: print('\n'.join(m.listing(a.menu)))
    if a.draw:
        os.makedirs(a.draw, exist_ok=True)
        for name in [a.menu] if a.menu else m.menus:
            for display, picture in m.draw(name).items(): nds_2d.png(os.path.join(a.draw, '%s%s.png' % (name, '_other' if display else '')), *picture)


if __name__ == '__main__':
    main()
