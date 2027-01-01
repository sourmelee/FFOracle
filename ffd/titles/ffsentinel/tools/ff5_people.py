#!/usr/bin/env python3
"""Final Fantasy V: who stands on the maps of a new game, what they say, what lies in the chests, where the doors lead and where one can walk: the common tables
`people`, `talk`, `chests`, `exits` and the walls of the module `ff5-advance` (docs/modules/format.md), read from Final Fantasy V Advance (USA).

  python3 -B tools/ff5_people.py --gba ROM.gba --map 33          # one map: each person, what he does, and how his words begin (at most 40 letters)
  python3 -B tools/ff5_people.py --gba ROM.gba --counts          # the counts that docs/games/ff5-module.md names
  python3 -B tools/ff5_people.py --gba ROM.gba --walls 32        # the walls of a map as a module writes them

The rules are the program's, read in the Super Famicom version (Japan; addresses C0/...), whose records Advance keeps byte for byte but for a few rows.
Seven bytes a person: list of events (14 bits), sprite, x and y (bits 6 and 7 of both: how a way is chosen), movement, look.
  there       the bit of the person's list in 7E/0A54 (C0/3FB9), which a new game fills from D8/E000 (Advance: 0x141898)
  movement    bits 0-1 speed (C0/3CAB: 16, 64, 32 or 8 frames a square); 2: stays; 3: no rest between two squares, no rest in marking time; 4-6: what is shown; 7: does not turn
              to who speaks (C0/3230). Who rests, rests as long as a square takes him.
  look        bits 0-2 colours (four sets, twice), 5-7 which way or pose (C0/3F47, C0/4000)
  shown       kinds 0 and 5: a way and two pictures (pose 2 * way + step; kind 5: 40 and on), the second in the odd quarters of 16 frames (C0/3A18);
              else one, two or four poses in turn (C0/3B8C) from the one C0/4000 names
Ways (C0/33A3 to C0/3487) are drawn by lot, kept, or taken along a wall; the module draws them all by lot. A person keeps to squares of his own level (C0/34EB).
Standard library only; read-only.
"""
import argparse, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import module_people
from ff4_people import raised, turned                                                # noqa: F401  (the same two helpers of pictures)

SEEN_AT_START = 0x141898; LISTS = 1152                                              # who is there in a new game: a bit a list of events
FRAMES = (16, 64, 32, 8); FACES = (0, 3, 1, 2)                                      # frames a square by speed; up, right, down, left -> 0 up, 1 down, 2 left, 3 right
POSE = (0x08, 0x09, 0x0A, 0x0B, 0x0C, 0x22, 0x21, 0x0F)                             # C0/4000: the first pose by the look's upper bits
TURNS = {1: (0,), 2: (0, 1), 3: (0, 1, 2, 3), 4: (0, 4), 6: (0,), 7: (0,)}              # C0/3B8C: what is added to it, one after another; every 8, 16, 32 or 4 frames (C0/3B88)
#: up, down, left, right of a module: dx, dy, the bit of the square one leaves (C0/1725), and the way back
SIDES = ((0, -1, 8, 4), (0, 1, 4, 8), (-1, 0, 2, 1), (1, 0, 1, 2))
SHUT, OPEN = 0x02, 0x12                                                             # the tile of the first plane that is a chest, and what it becomes (C0/0E0E, C0/5D17)


class Dwellers:
    """The people, chests, doors and walls of a new game. `r`: tools/ff5_gba_media.py's Advance."""
    STOP = {0x2E, 0x49, 0x4D, 0x51, 0x52, 0x54, 0x5E, 0x69, 0x6A, 0x6B, 0x13, 0x14, 0x15, 0x16}   # shop, coded scene, fade out, fights, special scene, inn, another map, the player walks

    def __init__(self, r):
        import ff5_script
        self.r = r; self.s = ff5_script.Script(r); self.bits = r.b[SEEN_AT_START:SEEN_AT_START + LISTS // 8]; self._ground = {}; self.names = {'<c2b3>': 'Bartz'}

    # -- where one walks -----------------------------------------------------------------------------
    def ground(self, m):
        """[(first, second byte of the square's property)] of the 64 x 64 squares of a map, or None. Property set: byte 5 of the header (C0/6B44); two bytes a tile of the first plane."""
        if m not in self._ground:
            import ff5_gba_media as G
            h = self.r.header(m); i = (int.from_bytes(h[12:16], 'little') & 0x3FF) - 1; p = self.r.b[G.PROPS + 512 * h[5]:G.PROPS + 512 * h[5] + 512]; t = None
            if 0 <= i < 380:
                try: t = self.r.layer(i)
                except Exception: t = None
            self._ground = {m: [(p[2 * x], p[2 * x + 1]) for x in t] if t is not None and len(t) == 4096 and len(p) == 512 else None}
        return self._ground[m]

    @staticmethod
    def leaves(a, b, side):
        """Whether the party may step from a square `a` to `b` beyond its side (C0/1658, C0/1692 to C0/16B5): the side is open, and b has a level of a's, or is a bridge (4). On a bridge the
        level one came on counts, which a wall cannot say: either is let through."""
        if a[1] & 0x40: return True
        if not a[1] & side: return False
        return bool(b[0] & 7) if a[0] & 4 else bool(b[0] & (a[0] & 3 | 4))

    def walls(self, m):
        """(lines of walls as a module writes them, squares closed on some sides, steps that go one way only and are written open both ways), or None."""
        g = self.ground(m)
        if g is None: return None
        rows = []; sides = one = 0
        for y in range(64):
            row = ''
            for x in range(64):
                a = g[y * 64 + x]
                if not a[0] & 7: row += '#'; continue
                open_ = 0
                for k, (dx, dy, out, back) in enumerate(SIDES):
                    i, j = x + dx, y + dy; b = g[j * 64 + i] if 0 <= i < 64 and 0 <= j < 64 else (0, 0)
                    if not b[0] & 7: open_ |= 1 << k; continue                         # beyond is a wall, which closes the side itself
                    there, here = self.leaves(a, b, out), self.leaves(b, a, back); open_ |= (there or here) << k; one += there != here
                sides += open_ != 15; row += '.' if open_ == 15 else '%x' % open_
            rows.append(row)
        return rows, sides, one // 2

    def near(self, m, x, y):
        """The squares somebody can come to from x, y (C0/34EB: the side is open and the level the same), or [] where the module's walls say it already."""
        g = self.ground(m); lines = self.walls(m)[0]; own = lambda q: g[q][0] & 0x83; seen = {(x, y)}; todo = [(x, y)]
        while todo:
            a, b = todo.pop()
            for dx, dy, out, _back in SIDES:
                i, j = a + dx, b + dy
                if 0 <= i < 64 and 0 <= j < 64 and (i, j) not in seen and g[b * 64 + a][1] & 15 & out and own(j * 64 + i) == own(b * 64 + a): seen.add((i, j)); todo.append((i, j))
        side = lambda c: 0 if c == '#' else 15 if c in '.+' else int(c, 16); wide = {(x, y)}; todo = [(x, y)]
        while todo:
            a, b = todo.pop()
            for k, (dx, dy, _out, _back) in enumerate(SIDES):
                i, j = a + dx, b + dy
                if 0 <= i < 64 and 0 <= j < 64 and (i, j) not in wide and side(lines[b][a]) >> k & 1 and side(lines[j][i]) >> (k ^ 1) & 1: wide.add((i, j)); todo.append((i, j))
        return [] if wide <= seen else sorted(j * 64 + i for i, j in seen)

    def over(self, m, x, y):
        """Whether somebody on x, y is asked over the square before him: a counter has FF as its second byte (C0/3186), and one stands behind it."""
        g = self.ground(m); at = lambda i, j: g[j * 64 + i] if 0 <= i < 64 and 0 <= j < 64 else (0, 0)
        return any(at(x + dx, y + dy)[1] == 0xFF and at(x + 2 * dx, y + 2 * dy)[0] & 7 for dx, dy, _o, _b in SIDES)

    # -- what is said --------------------------------------------------------------------------------
    #: c28e a line, c2b7 a key, c387 a dash (Android writes the same lines so); the rest are portraits, waits and the like
    SIGNS = (('<c28e>', ' '), ('<c387>', '-'), ('<c2b7>', '\n'), ('<c391>', '\n'))

    def pages(self, i):
        """[(speaker, text)] of a text."""
        try: t = self.r.text(i)
        except IndexError: return []
        for a, b in (*self.names.items(), *self.SIGNS): t = t.replace(a, b)
        out = []; speaker = ''
        for page in t.split('\n'):
            page = ' '.join(re.sub(r'<[0-9A-Fa-f ]+>', '', page).split()); who = re.match(r"((?:[A-Z][\w'.-]*|\?\?\?)(?: (?:of|the|[A-Z][\w'.-]*)){0,3}): (?=\S)", page)
            if who: speaker = who.group(1); page = page[who.end():]
            if page: out.append((speaker, page))
        return out

    def holds(self, c):
        """A condition of a list with every flag and value 0; whoever asks does press the key, and looks the way that is asked for."""
        o = c[0]; w = lambda k: c[k] | c[k + 1] << 8
        if o in (0xFE, 0xFC, 0xF4): return False
        if o in (0xFD, 0xFB, 0xF3): return True
        if o in (0xFA, 0xF9): v = c[3] if o == 0xFA else w(3); return (v == 0, v <= 0, v > 0, False)[c[2] >> 6]
        return o in (0xF5, 0xF6, 0xF7)

    #: commands that may come before a script changes the map: sounds, the party's steps and poses, waits, fades and flashes, squares that change, loops of these
    PLAIN = {*range(0x0A), *range(0x0E, 0x27), 0x2A, 0x2B, *range(0x3F, 0x43), *range(0x44, 0x49), 0x4C, 0x4D, 0x53, 0x55, 0x56, 0x58, 0x59, 0x5A, 0x62, 0x63, 0x64, 0x6C, 0x6D, 0x6E, 0x71, 0x75, 0x76, *range(0x78, 0x80)}

    def leads(self, event, deep=0):
        """(map, x, y, way) to which an event takes one with nothing but PLAIN commands before; False when something else comes first, None when it ends without."""
        for _at, c, _text, links in self.s.event(event):
            if any(kind == 'map' for kind, _n in links):
                to = (c[1] | c[2] << 8) & 0x3FF; cut = 255 if to < 5 else 63; return to, c[4] & cut, c[5] & cut, c[3] & 3
            if c[0] == 0x61 and deep < 4:
                there = self.leads(c[1] | c[2] << 8, deep + 1)
                if there is not None: return there
            elif c[0] not in self.PLAIN: return False
        return None

    def led(self, m):
        """The squares of a map whose script leads to another map, in a new game: [(x, y, map, x there, y there, way, asked for with the button)]. The first row of the square's list whose conditions hold counts (C0/046A)."""
        out = []
        for t in self.s.objects(m)['triggers']:
            row = next((r for r in self.s.lists_of(t)[0] if all(map(self.holds, r[0]))), None); there = row and self.leads(row[1])
            if there: out.append((t['x'], t['y'], *there, int(any(c[0] == 0xF6 for c in row[0]))))
        return out

    def said(self, i):
        """(pages, what is made whole) when who has list `i` is asked in a new game: the first event whose conditions hold, up to a scene, a question, a shop, a fight or its end."""
        rows, talk, _left = self.s.event_list(i); event = next((e for cond, e in rows if all(map(self.holds, cond))), None)
        if event is None: return [], 0
        out = []; heals = 0; todo = [iter(self.s.event(event))]; deep = 0
        while todo:
            step = next(todo[-1], None)
            if step is None: todo.pop(); continue
            c = step[1]; o = self.s.ops.get(c[0], {}).get('snes') or ''
            if c[0] == 0x2D: out += self.pages(talk[c[1]]) if c[1] < len(talk) else []
            elif c[0] in (0x5C, 0x72, 0x73):
                out += self.pages((c[1] | c[2] << 8) & 0x7FFF)
                if c[0] != 0x5C: break                                              # a question: what follows is the answer's
            elif c[0] in self.STOP or o == '0x80-0x9F' and len(c) > 2 and 1 <= c[2] <= 4: break
            elif c[0] == 0x67: heals = 7
            elif c[0] == 0x61 and deep < 8: deep += 1; todo.append(iter(self.s.event(c[1] | c[2] << 8)))
            elif c[0] == 0x77: todo.pop()
        return out, heals

    # -- how one is drawn ------------------------------------------------------------------------------
    @staticmethod
    def look(p):
        """How a person is drawn, or None: ('walk', sprite, colours, first pose, pictures in turn, ticks) for who has a side for each way, ('shows', sprite, colours, poses in turn, ticks) for the rest."""
        speed, kind, way = p['movement'] & 3, p['movement'] >> 4 & 7, p['look'] >> 5
        if p['sprite'] == 0xFF or p['sprite'] >= 0x67: return None                   # nobody is seen; 67 and 68 are the two halves of a dragon the program lays by itself
        own = p['sprite'], p['look'] & 3
        if kind in (0, 5):
            beat = (0, 1) if p['movement'] & 8 else (0, 1, 0, 1, 0, 0, 0, 0)               # marking time, and half of it standing
            if way < 4:
                first = 0x40 if kind == 5 else 0
                return ('walk', *own, first, beat, max(1, FRAMES[speed] // 8)) if p['movement'] & 4 else ('walk', *own, first, (0, 1), max(1, round(6 * FRAMES[speed] / 64)))
            return ('shows', *own, tuple(2 * way + k for k in beat), max(1, FRAMES[speed] // 8))
        return 'shows', *own, tuple(POSE[way] + k for k in TURNS[kind]), (4, 8, 16, 2)[speed]

    def pose(self, sprite, colours, n):
        """(32, 32, RGBA) of pose `n` of a sprite (C0/2A95: four times x, y, tile, turned), each dot doubled; a corner whose tile the sprite does not have stays clear."""
        import module_pictures
        T = self.r.npc_tiles(sprite); pal = list(self.r.npc_colours(colours)) + [(0, 0, 0)] * 16; rows = [bytearray(16) for _ in range(16)]; p = self.r.FIELD_POSES + 16 * n
        for k in range(4):
            x, y, t, a = self.r.b[p + 4 * k:p + 4 * k + 4]; y = (y + 4) & 255
            if t >= len(T) or x > 8 or y > 8: continue
            g = T[t][::-1] if a & 0x80 else T[t]
            for j, line in enumerate(g): rows[y + j][x:x + 8] = bytes(line[::-1] if a & 0x40 else line)
        return module_pictures.doubled(rows, pal)

    def sheet(self, look):
        """(RGBA of the sheet, walk, ticks)."""
        import module_pictures as P
        if look[0] == 'walk':
            _w, sprite, colours, first, beat, ticks = look; cells = dict(zip(('up', 'up step', 'down', 'down step', 'left', 'left step'), (self.pose(sprite, colours, first + k) for k in (0, 1, 4, 5, 6, 7))))
            if not all(P.empty(v) for k, v in cells.items() if ' ' not in k): return P.sheet({**cells, **{k: cells['down'] for k in ('up', 'left') if P.empty(cells[k])}}, battle=False), list(beat), ticks
            return None
        _s, sprite, colours, poses, ticks = look; kinds = list(dict.fromkeys(poses)); cells = [self.pose(sprite, colours, k) for k in kinds]
        if P.empty(cells[0]): return None
        cells = dict(zip(('down', 'down step', 'down other step', 'fallen forward', 'waves'), cells)); cells.update(up=cells['down'], left=cells['down']); return P.sheet(cells, battle=False), [kinds.index(k) for k in poses], ticks

    @staticmethod
    def name_of(look):
        """The file of a figure as it is drawn; the game has no names for them."""
        kind = '%s-%d' % (('from-%d' % look[3] if look[3] else 'marks' if len(look[4]) > 2 else 'steps') if look[0] == 'walk' else 'pose-' + '-'.join(map(str, dict.fromkeys(look[3]))) + ('-rests' if len(look[3]) > 4 else ''), look[-1])
        if look[0] == 'walk' and look[3]: kind += '-marks' if len(look[4]) > 2 else ''
        return 'unnamed-%d%s-%s' % (look[1], '-colours-%d' % look[2] if look[2] else '', kind)

    # -- the tables a module shares with every other ---------------------------------------------------
    def scripted(self, m, own, big, walls=None):
        """The ways of `led` in the columns every module shares; `walls`: those of a world, whose closed squares are for ships."""
        return [{'map': m, 'x': x, 'y': y, 'wide': 1, 'high': 1, 'to_map': to if to in own else -1, 'to_x': tx, 'to_y': ty, 'way': 2 if to in big or to not in own else 0, 'remembers': int(m in big), 'facing_to': FACES[way],
                 'there': int(m not in big or walls[y][x] != '#'), 'asked': asked, 'to_number': to} for x, y, to, tx, ty, way, asked in self.led(m)]

    def tables(self, maps, figures, worlds=None):
        """(people, talk, chests, exits, figures drawn): rows in the common columns. `worlds` (tools/ff5_worlds.py): the worlds are maps too, with the ways into the maps and back out. `maps`: the numbers of the maps the module has; `figures`: how many rows the table `figures` has before these."""
        people, chests, exits, drawn, at = [], [], [], [], {}; talk = module_people.Talk(); big = set(worlds.WALKED) if worlds else set(); own = set(maps) | big
        for m in maps:
            o = self.s.objects(m); g = self.ground(m)
            for p in o['people']:
                if p['list'] >= LISTS or not self.bits[p['list'] >> 3] >> (p['list'] & 7) & 1 or g is None: continue
                look = self.look(p); pages, heals = self.said(p['list'])
                if look and look not in at:
                    made = self.sheet(look); at[look] = None if made is None else figures + len(drawn)
                    if made: drawn.append((self.name_of(look), *made))
                figure = at.get(look) if look else None; moves = not p['movement'] & 4 and figure is not None; pace = max(1, 6 * FRAMES[p['movement'] & 3] // 16); way = p['look'] >> 5
                people.append({'map': m, 'x': p['x'], 'y': p['y'], 'figure': figure, 'says': talk.of(pages), 'facing': FACES[way] if way < 4 and look and look[0] == 'walk' else 1, 'solid': 1,
                               'turns': int(figure is not None and look[0] == 'walk' and not p['movement'] & 0x80), 'moves': int(moves), 'treads': int(figure is not None and not moves and len(set(look[-2])) > 1),
                               'pause': 1 if p['movement'] & 8 else pace, 'pace': pace, 'keeps': self.near(m, p['x'], p['y']) if moves else [], 'over': int(self.over(m, p['x'], p['y'])), 'heals': heals, 'there': 1,
                               'list': p['list'], 'sprite': p['sprite'], 'movement': p['movement'], 'look': p['look']})
            for c in o['chests']:
                chests.append({'map': m, 'x': c['x'], 'y': c['y'], 'mark': c['number'], 'number': c['id'] if c['what'] == 'items' else -1, 'count': 1, 'gil': c['id'] if c['what'] == 'gil' else 0, 'solid': 1, 'closed': 0, 'opened': 0,
                               'there': int(c['what'] != 'magic'), 'magic': c['id'] if c['what'] == 'magic' else -1, 'battle': c.get('battle', -1)})
            for e in o['exits']:
                inside = e['map'] in own
                exits.append({'map': m, 'x': e['x'], 'y': e['y'], 'wide': 1, 'high': 1, 'to_map': e['map'] if inside else -1, 'to_x': e['to_x'], 'to_y': e['to_y'], 'way': 2 if e['map'] in big or not inside else 0, 'remembers': 0, 'facing_to': FACES[e['way'] & 3], 'there': 1, 'asked': 0, 'to_number': e['map']})
            if worlds: exits += self.scripted(m, own, big) + (worlds.back(m, g) if g else [])
        for w in sorted(big): exits += worlds.exits(w, own) + self.scripted(w, own, big, worlds.walls(w)[0])
        return people, talk, chests, exits, drawn


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('--gba', required=True); ap.add_argument('--map', type=int); ap.add_argument('--walls', type=int); ap.add_argument('--counts', action='store_true')
    a = ap.parse_args(); import ff5_gba_media; d = Dwellers(ff5_gba_media.Advance(a.gba))
    if a.walls is not None: print('\n'.join((d.walls(a.walls) or (['this map has none'],))[0])); return 0
    maps = [a.map] if a.map is not None else [m for m in range(5, d.r.MAPS) if d.ground(m)]; people, talk, chests, exits, drawn = d.tables(maps, 0); pages = list(talk)
    if a.map is not None:
        for p in people: print('%2d,%2d sprite %3d %s%s%s%s' % (p['x'], p['y'], p['sprite'], 'not seen' if p['figure'] is None else drawn[p['figure']][0], ', walks' if p['moves'] else '', ', over a counter' if p['over'] else '', ': "%s ..."' % pages[p['says'][0]][1][:40] if p['says'] else ''))
        for c in chests: print('%2d,%2d chest %d' % (c['x'], c['y'], c['mark']))
    else: print('%d people, %d walk, %d speak, %d not seen; %d pages; %d chests; %d doors; %d figures' % (len(people), sum(p['moves'] for p in people), sum(bool(p['says']) for p in people), sum(p['figure'] is None for p in people), len(pages), len(chests), len(exits), len(drawn)))
    return 0


if __name__ == '__main__': sys.exit(main())
