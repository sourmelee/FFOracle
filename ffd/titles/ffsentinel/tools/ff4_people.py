#!/usr/bin/env python3
"""Final Fantasy IV: who stands on the maps of a new game, what they say, and what lies in the chests: the common tables `people`, `talk`, `chests` of the
modules `ff4-advance` and `ff4-psp` (docs/modules/format.md), read from Final Fantasy IV Advance (USA).

  python3 -B tools/ff4_people.py --gba ROM.gba --map 30          # one map: each person, what he does, and how his words begin (at most 40 letters)
  python3 -B tools/ff4_people.py --gba ROM.gba --counts          # the counts that docs/games/ff4-module.md names

A map's list of people begins with a row of kind 0: its script runs when the map is entered, adds people, takes some away and goes on for as long as one is there.
`Dwellers` follows it with every flag at 0, as in a new game, until it comes to a scene, to a place where it waits, or back to a place it was at.
What a kind does, from the program (tables 0xE594C and 0xE5994, addresses of the file):
  2  stands (0x4E07C): closes his square and marks time, a picture every 21 frames; `way` 80: no turning to who speaks to him (0x2EDEC)
  3  wanders (0x4E17C): a way by lot, the next one round when that is closed; 51.2 / `value` frames a square (0x4A988: 0x5000 * value of a dot a frame;
     the party's is 4), then a rest of 204/256 * `speed` frames and up to 7 more (0x52F7A, 0x4E3D2)
  4  is seen, closes nothing (0x349E8)          5  is not seen, closes nothing, can be asked (0x55280)
  6  is not seen; runs its script at once, then waits to be asked (0x349D8)          7, 8  not seen until a script shows them (0x55238, 0x52D98)
`move` says from where one is asked (0x2EB26 to 0x2ED50; the edges in dots at 0xD2200): 0 from the square before him, 1 also over a square from below,
2 from every side and as wide as two squares, FF never. Standard library only; read-only.
"""
import argparse, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
SELF = 0xFFFF; PARTY = 0x8000; HEARTH = 95; FACES = {0: 0, 2: 3, 4: 1, 6: 2}                       # the way of the game -> 0 up, 1 down, 2 left, 3 right
SHOWN, HELD = 1, 0x10                                                             # two bits of the word at 20 of a person (`trait`)


class Dwellers:
    """The people of the maps of a new game. `r`: tools/ff4_gba.py's Rom."""
    #: what ends the following of a script: a scene (the player is held), words, a choice, a fight, a shop, another map, the wish for an item
    SCENE = ('hold', 'fade_out', 'white_out', 'go', 'battle', 'shop', 'yes_no', 'pick', 'bed', 'name', 'vehicle_ride', 'camera')
    WORDS = ('text', 'message', 'message_end', 'message_time')

    def __init__(self, r, party=(0,)): self.r = r; self.party = party; self.known = {}

    def code(self, s):
        if s not in self.known: lines = self.r.script(s)[0]; self.known[s] = lines, {a: i for i, (a, _c, _d) in enumerate(lines)}
        return self.known[s]

    def follow(self, s, off, own, stop):
        """[(name, arguments, script)] of the commands met from a place of a script, and why it ended. `own`: the flags that are set, ('map', flag) those of the map, ('var', n): value."""
        out = []; back = []; seen = set(); r = self.r; lines, at = self.code(s); i = at.get(off)
        while i is not None and i < len(lines):
            a, c, d = lines[i]; i += 1
            if (s, a, len(back)) in seen: return out, 'again'
            seen.add((s, a, len(back)))
            if c in (None, 0xFF): return out, 'end'
            n = r.commands[c]['name']; go = None
            if n in stop: return out, n
            out.append((n, d, s))
            if n in ('jump', 'jump_pause'): go = r.goal(s, d['to'], d.get('script', SELF))
            elif n in ('if_flag', 'if_map_flag'):
                k = d['flag'] if n == 'if_flag' else ('map', d['flag'])
                if (k in own) == bool(d['set']): go = r.goal(s, d['to'], d.get('script', SELF))
            elif n == 'flag': own[d['flag']] = 1
            elif n == 'flag_off': own.pop(d['flag'], None)
            elif n == 'map_flag': own['map', d['flag']] = 1
            elif n == 'map_flag_off': own.pop(('map', d['flag']), None)
            elif n == 'set': own['var', d['variable']] = d['value']
            elif n in ('wait_flag', 'wait_map_flag'):
                if ((d['flag'] if n == 'wait_flag' else ('map', d['flag'])) in own) != bool(d['set']): return out, 'waits'
            elif n in ('wait_place',): return out, 'waits'
            elif n == 'if_place_not': go = (s, d['to'])                                    # nobody has walked a step yet: the party stands in no field of the script
            elif n in ('if_member', 'if_member_not'):
                if (d['member'] in self.party) == (n == 'if_member'): go = (s, d['to'])
            elif n == 'if':
                v = own.get(('var', d['variable']), 0); w = d['value']
                if (v == w, v != w, v > w, v < w, v >= w, v <= w)[d['test']]: go = r.goal(s, d['to'], d.get('script', SELF))
            elif n == 'call': back.append((s, i)); go = r.goal(s, d['place'], d['script'])
            elif n in ('end', 'stay', 'message_end', 'become'):
                if back and n == 'end': s, i = back.pop(); lines, at = self.code(s); continue
                return out, n
            if go: s, off = go; lines, at = self.code(s); i = at.get(off)
        return out, 'lost'

    def of(self, m):
        """[person] of map `m` when a new game comes there, the flags as its script leaves them, and why the script was left. A person: kind, figure, x, y, floor, way, move, value,
        speed, place (script, offset) of what he says, shown, solid, held (keeps still), pose, animation, walks (his script moves him about)."""
        r = self.r; own = {}; people = []; why = None
        if not r.row('maps', m)['people']: return [], own, why
        def one(kind, figure, x, y, floor, way, move, value, speed, place, held):
            people.append({'kind': kind, 'figure': figure, 'x': x, 'y': y, 'floor': floor, 'way': way, 'move': move, 'value': value, 'speed': speed, 'place': place if place[0] else None,
                           'shown': 1 <= kind <= 4, 'solid': kind in (1, 2, 3), 'held': held, 'pose': None, 'animation': None, 'walks': False, 'id': PARTY + 1 + len(people), 'gone': False})
        rows = r.people(m)
        for p in rows:
            if p['kind']: one(p['kind'], p['figure'], p['x'], p['y'], p['floor'], p['way'], p['move'], p['value'], p['speed'], (p['script'], p['offset']), False)
        def whom(n, me):
            if n == SELF: return me
            return next((p for p in people if not p['gone'] and (p['id'] == n if n & PARTY else p['figure'] == n)), None)          # 0x50AB4, 0x50B14
        def act(s, off, me, deep=0):
            out, end = self.follow(s, off, own, self.SCENE + self.WORDS)
            for n, d, here in out:
                p = whom(d['person'], me) if 'person' in d else me
                if n in ('appear', 'appear_hidden'):
                    x, y = d['x'], d['y']; one(d['kind'], d['figure'], abs(x), abs(y), 2 if x < 0 and y < 0 else 1, d['direction'], d['value'], d['value_2'], d['value_3'], r.goal(here, d['place'], d['script']), n == 'appear_hidden')
                elif p is None: continue
                elif n == 'trait': p['shown'] |= bool(d['bits'] & SHOWN); p['held'] |= bool(d['bits'] & HELD)
                elif n == 'trait_off': p['shown'] &= not d['bits'] & SHOWN; p['held'] &= not d['bits'] & HELD
                elif n == 'blocks': p['solid'] = True
                elif n == 'blocks_not': p['solid'] = False
                elif n == 'remove': p['gone'] = True
                elif n in ('talk', 'become'): p['place'] = r.goal(here, d['place'], d['script'])
                elif n in ('face', 'turn'): p['way'] = d['direction']
                elif n == 'hold_person': p['held'] = True
                elif n == 'let_go': p['held'] = False
                elif n == 'pose': p['pose'] = d['pose']; p['animation'] = None
                elif n == 'animate': p['animation'] = d['animation']; p['pose'] = None
                elif n == 'animate_off': p['animation'] = None
                elif n in ('walk', 'drift', 'slide'): p['walks'] = True
                elif n == 'start' and deep < 4: act(*r.goal(here, d['place'], d['script']), p, deep + 1)
            return end
        for p in rows:
            if not p['kind'] and p['script']: why = act(p['script'], p['offset'], None)
        for p in people:
            if p['kind'] in (4, 6) and p['place'] and not p['gone']: act(*p['place'], p)
        return [p for p in people if not p['gone']], own, why

    # -- what is said ------------------------------------------------------------------------------
    PRICE = ('var', 41)                                                           # {181}: the price of the inn, which its script sets before the question
    SIGNS = {'{48}': '*', '{69}': ';'}                                            # two letters the reader has no word for: the PSP disc writes them so in the same lines
    #: the program's routines that make whole, and what (docs/modules/format.md, `heals`): 11 the HP and what ails (0x34F40), 12 the MP of who lives (0x42A98), 172 the white chocobo's
    HEALS = {11: 5, 12: 2, 172: 2}

    def pages(self, words, own):
        """[(speaker, text)] of a text: a page ends where the player presses a key; a portrait's sign and `NAME: ` begin what somebody says."""
        out = []; speaker = ''; words = self.of_disc(words)
        for page in words.replace('{181}', str(own.get(self.PRICE, ''))).split('{key}'):
            for k, v in self.SIGNS.items(): page = page.replace(k, v)
            page = ' '.join(re.sub(r'\{\w+\}', '', page).split()); who = re.match(r"((?:[A-Z][\w'.-]*|\?\?\?)(?: (?:of|[A-Z][\w'.-]*|\([A-Z][\w ]*\))){0,3}): (?=\S)", page)
            if who: speaker = who.group(1); page = page[who.end():]
            if page: out.append((speaker, page))
        return out

    #: signs of the PSP disc's texts: a page, a line, the number that Advance writes as {181}, buttons
    DISC = (('|', '{key}'), (' / ', '\n'), ('<ef><n9>', '{181}'), ('<ef><n15>', 'L and R'), ('<ef><n35>', 'L'), ('<ef><n36>', 'R'))

    def of_disc(self, words):
        """A text of the PSP disc (tools/ff4_psp.py) written with Advance's signs; one of Advance stays as it is. <n1> to <n12> are the members, whose names Advance lists in the same order from text 244 on."""
        if '<' not in words and '|' not in words and ' / ' not in words: return words
        for k, v in self.DISC: words = words.replace(k, v)
        words = re.sub(r'<n([1-9]|1[0-4])>', lambda m: self.r.text(243 + int(m.group(1)), True), words); return re.sub(r'<[^<>]*>', '', words)

    def said(self, p, own, text):
        """(pages, what is made whole) when person `p` is asked in a new game: his script up to a scene, a question, a shop, a fight or its end. `text`: number -> words."""
        if not p['place']: return [], 0
        own = dict(own); out, _why = self.follow(*p['place'], own, self.SCENE); pages = []; heals = 0
        for n, d, _s in out:
            if n in self.WORDS: pages += self.pages(text(d['text']), own)
            elif n == 'routine': heals |= self.HEALS.get(d['routine'], 0)
            elif n == 'heal': heals |= 7
        return pages, heals

    # -- how one is drawn --------------------------------------------------------------------------
    POSES = 0xE5696; MOVES = 0xD233C                                              # (block, mirrored) of what is shown; frames of 8 bytes: time, block, colours, mirrored, shape
    FIRE = (((0, 0), (1, 0), (2, 0), (1, 0)), 4)                                    # figure 95 where routine 226 runs (0x3C6E4, 0xD3CE8): a picture every 9 frames

    def look(self, p):
        """How a person is drawn, or None: ('walk', ticks), or ('shows', ((picture, mirrored), ...), ticks): the same on every side."""
        b = self.r.b
        if p['kind'] == 8 and p['figure'] == HEARTH and p['place']:
            return ('shows', *self.FIRE) if any(n == 'routine' and d['routine'] == 226 for n, d, _s in self.follow(*p['place'], {}, ())[0]) else None
        if not p['shown'] or p['kind'] not in (1, 2, 3, 4): return None
        if p['animation'] is not None:
            out = []
            for k in range(16):
                q = self.MOVES + 8 * (p['animation'] + k)
                if not int.from_bytes(b[q + 6:q + 8], 'little'): break
                out.append((b[q], (b[q + 2] - 1, b[q + 5] & 1)))
            tick = min(t for t, _f in out); frames = [f for t, f in out for _ in range(max(1, round(t / tick)))]; return 'shows', tuple(frames), max(1, tick // 2)
        if p['pose'] is not None: return 'shows', ((b[self.POSES + 2 * p['pose']] - 1, b[self.POSES + 2 * p['pose'] + 1]),), 12
        return 'walk', 12 if p['kind'] != 3 else max(1, 6 // p['value'])             # marking time: 24 frames a picture (0x4A7DA); walking: four pictures a square

    # -- the tables a module shares with every other -------------------------------------------------
    def tables(self, maps, text, figures, turning):
        """(people, talk, chests, looks): rows in the common columns. `maps`: the numbers of the maps the module has; `text`: number -> words; `figures`: how many rows the table `figures` has
        before these; `turning`: figure -> has it a picture for each side, None: no picture at all. `looks`: [(figure, look)] of the rows that follow in `figures`."""
        import module_people
        r = self.r; people = []; chests = []; talk = module_people.Talk(); looks = []; at = {}
        for m in maps:
            who, own, _why = self.of(m); w, h, _L, F = r.layout(m); floor = F[0] if F else None
            for p in who:
                look = self.look(p); pages, heals = self.said(p, own, text)
                if look and turning(p['figure']) is None: look = None
                if p['kind'] in (1, 2, 3) and not p['shown'] or look is None and not pages and not (p['solid'] and p['shown']): continue     # waits for his scene; or is neither seen nor heard
                if not (0 <= p['x'] < w and 0 <= p['y'] < h): continue
                if look and (p['figure'], look) not in at: at[p['figure'], look] = figures + len(looks); looks.append((p['figure'], look))
                still = look and look[0] == 'shows'; moves = p['kind'] == 3 and not p['held']
                row = {'map': m, 'x': p['x'], 'y': p['y'], 'figure': at[p['figure'], look] if look else None, 'says': talk.of(pages), 'facing': 1 if still else FACES[p['way'] & 6],
                       'solid': int(p['solid']), 'turns': int(bool(look) and not still and not p['way'] & 0x80 and turning(p['figure'])), 'moves': int(moves),
                       'treads': int(p['kind'] == 2 and not p['held'] and not still or bool(still) and len(look[1]) > 1), 'pause': 95, 'pace': 12, 'keeps': [], 'over': int(p['move'] == 1), 'heals': heals, 'there': 1,
                       'kind': p['kind'], 'number': p['figure'], 'floor': p['floor'], 'script': p['place'][0] if p['place'] else 0, 'place': p['place'][1] if p['place'] else 0}
                if moves:
                    row['pause'] = max(1, round(((204 * p['speed'] >> 8 or p['speed']) + 3.5) / 2)); row['pace'] = max(1, 24 // p['value'])
                    if floor: row['keeps'] = self.near(floor, w, h, p['x'], p['y'])
                people.append(row)
                if p['move'] == 2 and p['x'] + 1 < w and pages: people.append({**row, 'x': p['x'] + 1, 'figure': None, 'solid': 0, 'turns': 0, 'moves': 0, 'treads': 0, 'keeps': []})      # as wide as two squares
            for c in r.chests(m) if floor and r.row('maps', m)['chests'] else ():
                for i in (i for i, v in enumerate(floor) if v == c['square']):
                    chests.append({'map': m, 'x': i % w, 'y': i // w, 'mark': c['flag'], 'number': c.get('item', -1), 'count': 1, 'gil': c.get('gil', 0), 'solid': 1, 'closed': 0, 'opened': 0, 'there': 1,
                                   'formation': c.get('formation') or -1})
        return people, talk, chests, looks

    def exits(self, maps, worlds=None):
        """The doors of the maps in the columns every module shares: a square of the floor with a number from 0x40 on is a door, and its row names the map and the square of arrival. `worlds`
        (ff4_worlds.Worlds): the worlds are maps of the module too, with their own ways in; without it a way out to them has to_map -1 and names the world in `to_number`."""
        r = self.r; out = []; big = set(worlds.WORLDS) if worlds else set(); own = set(maps) | big
        for m in maps:
            w, _h, _L, F = r.layout(m); doors = {v: rest for v, *rest in r.doors(m)} if F else {}
            for i, v in enumerate(F[0] if doors else ()):
                if v not in doors: continue
                to, x, y, way, name, square, plane = doors[v]
                out.append({'map': m, 'x': i % w, 'y': i // w, 'wide': 1, 'high': 1, 'to_map': to if to in own else -1, 'to_x': x, 'to_y': y, 'way': 2 if to in big or to not in own else 0, 'remembers': 0, 'facing_to': FACES.get(way & 6, 4),
                            'there': int(to not in big or bool(x or y)), 'level': -1, 'to_level': worlds.arrives(to, x, y) if to in big else 0, 'to_number': to, 'door': v, 'place': name})      # one door, never reached, leads to 0, 0 of the Overworld
        return out + [e for m in sorted(big) for e in worlds.exits(m, own)]

    @staticmethod
    def near(floor, w, h, x, y):
        """The squares a person can come to, or [] when the walls of the map say it already: he goes on nothing closed and on no square of the kind 12, which the party may cross (0x54074)."""
        free = lambda v: not (v < 0x20 and v & 15 == 1 or 0x20 <= v <= 0x3E); seen = {(x, y)}; todo = [(x, y)]; met = False
        while todo:
            a, b = todo.pop()
            for c, d in ((a, b - 1), (a, b + 1), (a - 1, b), (a + 1, b)):
                if not (0 <= c < w and 0 <= d < h) or (c, d) in seen or not free(floor[d * w + c]): continue
                if floor[d * w + c] == 0x12: met = True; continue
                seen.add((c, d)); todo.append((c, d))
        return sorted(b * w + a for a, b in seen) if met else []


def turned(pic):
    """An RGBA picture seen in a mirror."""
    w, h, d = pic; return w, h, b''.join(d[4 * (y * w + x):4 * (y * w + x) + 4] for y in range(h) for x in range(w - 1, -1, -1))


def raised(pic, dots):
    """The same picture standing `dots` higher: clear lines below."""
    w, h, d = pic; return w, h + dots, d + bytes(4 * w * dots)


def name_of(figure, look, number=None):
    """The file of a figure as it is drawn; the game has no names for them. The look most have keeps the plain name. `number`: what this version calls it."""
    number = figure if number is None else number
    if look[0] == 'walk': return 'unnamed-%d' % number + ('' if look[1] == 12 else '-walks-%d' % look[1])
    return 'unnamed-%d-' % number + ('fire' if figure == HEARTH else 'moves' if len(set(look[1])) > 1 else 'pose-%d' % look[1][0][0] + ('-turned' if look[1][0][1] else ''))


def sheet_of(pictures, look):
    """(RGBA of the sheet, walk, ticks). `pictures`: the figure's pictures as RGBA, each dot doubled: 0, 1 down; 2, 3 up; 4, 5 to the left, further poses behind; a thing has fewer and looks the same from every side."""
    import module_pictures as P
    times = 2 if max(p[0] for p in pictures) > P.CELL or max(p[1] for p in pictures) > P.CELL else 1
    if look[0] == 'shows':
        kinds = list(dict.fromkeys(look[1]))[:P.ACROSS]; cells = [turned(pictures[k]) if mirror else pictures[k] for k, mirror in kinds]; walk = [kinds.index(f) if f in kinds else len(kinds) - 1 for f in look[1]]
        poses = dict(zip(('down', 'down step', 'down other step', 'fallen forward', 'waves'), cells)); poses.update({'up': cells[0], 'left': cells[0]}); return P.sheet(poses, battle=False, times=times), walk, look[2]
    more = []
    if len(pictures) >= 6:
        more = pictures[6:]; poses = dict(zip(('down', 'down step', 'up', 'up step', 'left'), pictures)); poses['left step'] = raised(pictures[5], 2)          # a dot higher in the stride, to the side only (0x4ADD8)
    else: poses = {way + step: p for way in ('down', 'up', 'left') for step, p in zip(('', ' step'), pictures)}
    return P.sheet(poses, more, battle=False, times=times), [0, 1], look[1]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('--gba', required=True); ap.add_argument('--map', type=int); ap.add_argument('--counts', action='store_true')
    a = ap.parse_args(); import ff4_gba_media; r = ff4_gba_media.Media(a.gba); d = Dwellers(r)
    def whole(m):
        h = r.row('maps', m)
        try: w, n, L, _f = r.layout(m) if h['layout'] not in (0, 0xFFFF) else (0, 0, [], [])
        except Exception: return False
        return 0 < w <= 1024 and 0 < n <= 1024 and bool(L) and len(L[0]) == w * n
    maps = [a.map] if a.map is not None else [m for m in range(r.count('maps')) if whole(m)]
    people, talk, chests, looks = d.tables(maps, r.text, 0, lambda f: len(r.figure(f)[0]) >= 6); pages = list(talk)
    if a.map is not None:
        for p in people: print('%2d,%2d kind %d figure %3d %s%s%s%s' % (p['x'], p['y'], p['kind'], p['number'], 'not seen' if p['figure'] is None else name_of(*looks[p['figure']]), ', walks' if p['moves'] else '', ', over a counter' if p['over'] else '', ': "%s ..."' % pages[p['says'][0]][1][:40] if p['says'] else ''))
        for c in chests: print('%2d,%2d chest %d' % (c['x'], c['y'], c['mark']))
    else: print('%d people, %d walk, %d speak, %d not seen; %d pages; %d chests; %d doors; %d figures' % (len(people), sum(p['moves'] for p in people), sum(bool(p['says']) for p in people), sum(p['figure'] is None for p in people), len(pages), len(chests), len(d.exits(maps)), len(looks)))
    return 0


if __name__ == '__main__': sys.exit(main())
