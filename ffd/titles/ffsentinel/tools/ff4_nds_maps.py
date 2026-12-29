#!/usr/bin/env python3
"""Final Fantasy IV for Nintendo DS (USA): event scripts, figures, ways, parameters and walking grounds of the maps.

  python3 tools/ff4_nds_maps.py GAME.nds --check               every script, figure file, parameter and ground read to its last byte; every reference followed
  python3 tools/ff4_nds_maps.py GAME.nds --maps                the maps: name of the place, scripts, figures, where the ways lead, battles, song
  python3 tools/ff4_nds_maps.py GAME.nds --map NAME            one map: figures, ways, battles by zone, song, ground
  python3 tools/ff4_nds_maps.py GAME.nds --script NAME [--number N]   its scripts as text, with messages, things and battles by name
  python3 tools/ff4_nds_maps.py GAME.nds --says NUMBER         where a message is said
  python3 tools/ff4_nds_maps.py GAME.nds --flag BANK N         where a flag is set, cleared and asked
  python3 tools/ff4_nds_maps.py GAME.nds --find NAME           every use of an instruction (battle, give, join, learn, play_event ...)
  python3 tools/ff4_nds_maps.py GAME.nds --chests              every box: map, what is in it, its flag, the battle that guards it
  python3 tools/ff4_nds_maps.py GAME.nds --songs               where each song plays
  python3 tools/ff4_nds_maps.py GAME.nds --events              the scenes: who calls each, how many lines are spoken, what follows

Names: d and t with two numbers are maps (dungeons, towns), f00 to f02 the three worlds (f00_12: column 1, row 2 of the first), e events, s summons in battle.
Forms (HIGH; the routines are named in docs/games/ff4-nds-maps.md): scripts and figures as in FF3 for DS (ff3_nds_maps.py), with 500 instructions.
  a map's parameters, four parts: kinds of ground (12 x s16), grounds of battle (12 x s16), song (s16), 0; battles: five zones of four parties and the rare one
    (21 x s16); level (s16), 0, three floats: frames of walking between two draws; eight bytes 0. A world's file holds such an archive for each square.
  ways: the instructions `way` and `way_closed` of the map's scripts, a box between two corners.
  walking ground (.mcl): FF3's form with other bits, see Ground.
Read-only on its input. The instructions and their evidence: data/ff4_nds_script.json.
"""
import argparse
import collections
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff3_nds as F
import ff3_nds_maps as M
import ff4_nds as Q

OPS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'ff4_nds_script.json')
JUMPS = {11: (0,), 12: (2,), 13: (2,), 29: (4,), 32: (1,), 33: (1,), 48: (0, 1, 2), 64: (1,), 118: (1,), 119: (3,), 124: (0, 1, 2), 146: (2,), 158: (1,), 170: (2,),
         207: (0, 1, 2, 3, 4, 5), 213: (2,), 279: (1,), 291: (7,), 292: (7,), 296: (0,), 339: (0, 1), 452: (2,)}
CALLS, SETS, CLEARS, ASKS = M.CALLS, M.SETS, M.CLEARS, M.ASKS
WAYS = ('way', 'way_closed')
PLACES = M.PLACES | {'turn_x', 'turn_y', 'turn_z', 'size', 'volume_of_4096'}
MESSAGES = {'message': 1, 'place_name': 0, 'speaker': 0, 'caption': 0, 'summon_message': 0, 'nothing_343': 0, 'closing_line': 1}   # instruction -> which word is a message
THINGS = {'give': 0, 'take': 0, 'jump_if_thing_used': 0, 'jump_if_have': 0, 'chest': 1, 'strip': 2}
BY_NAME = {'back_from_magiship', 'goto_earth', 'goto_moon'}     # places the program knows by these words: out of the Lunar Whale, to and from the moon
UNLISTED = {5190, 9156, 9157, 9167, 9168}                      # things that no table has
OLD = {'x00_00': {465: 'ii'}}                                  # the makers' test script is older than the program: this instruction still had two words


class Ground(M.Ground):
    """FF3's walking ground with this game's bits (overlay 8: 02125EF0, 02125FC8, 02120254)."""

    @staticmethod
    def says(bits):
        """{'floor', 'kind' 0-11 (which of the map's kinds of ground and grounds of battle; the last bit found), 'zone' 0-4 of battles, 'other' bits}."""
        kind = [k - 11 for k in range(11, 23) if bits >> k & 1]
        zone = [k - 23 for k in range(24, 28) if bits >> k & 1]
        return {'floor': bool(bits & 2), 'kind': kind[-1] if kind else None, 'zone': zone[-1] if zone else 0, 'other': bits & ~(2 | 0xFFFF800)}


def parameters(parts):
    if [len(p) for p in parts] != [52, 42, 16, 8]: raise ValueError('parameters')
    head, met = struct.unpack('<26h', parts[0]), struct.unpack('<21h', parts[1])
    level, zero = struct.unpack_from('<2h', parts[2])
    return {'kinds': head[:12], 'grounds': head[12:24], 'menu_scene': head[24], 'after_scene': head[25], 'battles': [met[4 * i:4 * i + 4] for i in range(5)], 'rare': met[20],
            'level': level, 'after_level': zero, 'steps': struct.unpack_from('<3f', parts[2], 4), 'last': parts[3]}


class Maps(M.Maps):
    JUMPS = JUMPS

    def __init__(self, game):
        self.game = game if isinstance(game, Q.Game) else Q.Game(game)
        self.rom = self.game.rom
        with open(OPS, encoding='utf-8') as f: raw = json.load(f)['instructions']
        self.ops = {int(k): dict(zip(('name', 'reads', 'words', 'sure', 'routine', 'note'), v)) for k, v in raw.items()}
        for o in self.ops.values(): o['words'] = o['words'].split()
        self.ops[0] = dict(self.ops[0], name='stop', idle=True)                          # eight zero bytes stand in t24_00, where nothing runs
        self.by_name = {o['name']: k for k, o in self.ops.items() if o['name'] != 'invalid'}
        self.files = {n.split('/')[1].split('.')[0]: n for n in self.rom.listed('CAST_SCRIPT/')}
        self._scripts, self._own, self._reached, self._worlds = {}, {}, {}, {}

    # ---- files
    def script(self, name):
        if name not in self._scripts:
            ops = dict(self.ops)
            for k, reads in OLD.get(name, {}).items(): ops[k] = dict(ops[k], reads=reads)
            self._scripts[name] = s = M.Script(self.rom.get(self.files[name]), ops, JUMPS)
            if name == 'global': s.entries = []                                          # one entry of places 0, 0, 0: only its labels are used
        return self._scripts[name]

    def figure_rows(self, d):
        n = struct.unpack_from('<I', d, 0)[0]
        if len(d) != 4 + 72 * n: raise ValueError('figures')
        out = []
        for i in range(n):
            w = struct.unpack_from('<i8x15i', d, 4 + 72 * i); label = d[8 + 72 * i:16 + 72 * i].split(b'\0')[0].decode('ascii')
            out.append({'model': w[0], 'name': label, 'number': w[1], 'running': w[2], 'zero': w[3], 'x': w[4], 'y': w[5], 'z': w[6],
                        'turn': (w[8], w[9], w[10]), 'scale': (w[12], w[13], w[14]), 'ones': (w[7], w[11], w[15])})
        return out

    def figures(self, name):
        return self.figure_rows(self.rom.get('CAST_HICH/%s.hich.lz' % name))

    def parameters(self, name):
        """The parameters of a map or of a square of a world (f00_12); None where it has none (events, summons)."""
        if self.square(name):
            world, square = int(name[1:3]), name[4:6]
            return parameters(F.archive(self.worlds(world)[int(square[0], 16) * self.world(world)[1] + int(square[1], 16)]))
        path = 'MAPPARAMETER/%s.pak' % name
        return parameters(F.archive(self.rom.get(path))) if path in self.rom.inner and name[0] != 'f' else None

    def worlds(self, world):
        if world not in self._worlds: self._worlds[world] = F.archive(self.rom.get('MAPPARAMETER/f%02d.pak' % world))
        return self._worlds[world]

    def profile(self, world): return self.rom.get('MAP/STAGEPROFILE/f%02d.stgprf' % world)

    def square(self, name):
        if len(name) != 6 or name[0] != 'f' or name[3] != '_' or name[1:3] not in ('00', '01', '02'): return False
        try: c, r = int(name[4], 16), int(name[5], 16)
        except ValueError: return False
        cols, rows, _ = self.world(int(name[1:3]))
        return c < cols and r < rows

    def ground(self, name):
        if self.square(name): return Ground(F.archive(self.rom.get('STAGEMNG_%s/%s.flsc.lz' % (name[:3], name)))[2])
        path = 'STAGEMNG_%s/%s_col.mcl.lz' % (name[0].upper(), name)
        return Ground(self.rom.get(path)) if path in self.rom.inner else None

    # ---- names
    def text(self, name, number):
        """A message as the map says it: from its own list, else from the lists of the whole game."""
        if name not in self._own:
            path = next((p for p in ('N/CAST_EVENT_MSD/%s.msd.lz' % name, 'N/CAST_EVENT_MSD/%s.msd' % name) if p in self.rom.inner), None)
            self._own[name] = {n: t for n, a, b, t in self.game.messages(path) if n is not None} if path else {}
        return self._own[name].get(number, self.game.texts().get(number))

    def thing(self, number): return self._things.get(number)

    @property
    def _things(self):
        if not hasattr(self, '_named'): self._named = self.game.names()
        return self._named

    def battle(self, number, event=None):
        if not hasattr(self, '_parties'):
            names = self.game.monster_names()
            self._parties = {n: ', '.join('%s%s' % (names[x], ' x%d' % k if k > 1 else '') for x, k in collections.Counter(xs).items()) for n, xs, _r in self.game.parties()}
        return self._parties.get(number)

    def member(self, number):
        who = self.game.schema['characters']
        return who[number] if 0 <= number < len(who) else 'all' if number == 15 else str(number)

    def place(self, name):
        """(name, whether the map shows it itself); of a scene the title that the game's theater gives it."""
        if name[0] == 'e': return self.game.theater().get(name, ''), name in self.game.theater()
        if not hasattr(self, '_places'):
            self._places = {}
            for n, _, _, words in self.every('place_name'): self._places.setdefault(n, self.game.plain(self.text(n, words[0]) or ''))
        if name in self._places: return self._places[name], True
        return next((self._places[n] for n in sorted(self._places) if n[:4] == name[:4]), ''), False

    def said(self, name, op, words, marks):
        o, out = self.ops[op], []
        for i, (key, v) in enumerate(zip(o['words'], words)):
            if i in JUMPS.get(op, ()): out.append('%s=%s' % (key, marks.get(v, v)))
            elif op in CALLS and i == CALLS[op] + 1: out.append('global_%d' % self.shared(v) if words[CALLS[op]] == 2 else marks[self.label(name, 0, v)])
            elif key in ('member', 'from', 'member_1', 'member_2', 'member_3', 'member_4'): out.append('%s=%s' % (key, self.member(v)))
            elif key.startswith('condition') and key != 'condition_33': out.append(', '.join(self.game.conditions(1 << v)) if 0 <= v < 39 else str(v))
            elif key in PLACES and o['reads'][i] == 'i': out.append('%s=%g' % (key, round(v / 4096, 3)))
            else: out.append('%s=%s' % (key, v))
        note, n = None, o['name']
        if n in MESSAGES: note = self.text(name, words[MESSAGES[n]])
        elif n in ('chest', 'chest_gil'): note = '%s%s' % (self.thing(words[1]) if n == 'chest' else '%d gil' % words[1], '; guarded: %s' % self.battle(words[4]) if words[4] else '')
        elif n in THINGS: note = self.thing(words[THINGS[n]])
        elif n == 'battle': note = self.battle(words[0])
        elif n == 'equip': note = ', '.join(str(self.thing(w)) for w in words[1:] if w)
        elif n == 'learn': note = self.thing(words[1])
        elif n == 'shop': note = self.game.shops()[words[0]][0] if words[0] < 43 else None
        elif n in ('play_event', 'event_follows'): note = 'e%02d_%02d' % tuple(words[1:3] if n == 'event_follows' else words[:2])
        return ('%s %s' % (n, ' '.join(out))).rstrip() + ('   ; ' + self.game.plain(str(note)) if note else '')

    # ---- questions over all maps
    def ways(self, name):
        """[{name, to, x, y, z, facing, corners, closed, reached}]: the boxes that lead away, as the map's scripts lay them down."""
        out = []
        for p, op, w in self.script(name).code:
            if self.ops[op]['name'] in WAYS:
                out.append({'name': w[0], 'to': w[1], 'x': w[2], 'y': w[3], 'z': w[4], 'facing': w[5], 'corners': (tuple(w[6:9]), tuple(w[9:12])),
                            'closed': self.ops[op]['name'] == 'way_closed', 'reached': p in self.reached(name)})
        return out

    def flags(self, bank, number):
        return [(n, p, self.ops[op]['name']) for n in ['global'] + self.names() for p, op, w in self.script(n).code
                if op in SETS | CLEARS | ASKS and (w[0], w[1]) == (bank, number)]

    def songs(self):
        """{song: [maps and scenes whose scripts start it, 'battle' when a battle has it]}: unlike FF3's, the parameters of a map name no song."""
        out = collections.defaultdict(list)

        def add(song, where):
            if song >= 0 and where not in out[song]: out[song].append(where)
        for name, _op, _p, words in self.every('song', 'song_from_silence', 'event_song', 'event_follows'): add(words[0], name)
        for name, _op, _p, words in self.every('song_on'): add(words[1], name)
        for _n, _xs, r in self.game.parties(): add(r['song'], 'battle')
        return dict(out)

    def boxes(self):
        """[(map, figure, thing or gil, is gil, flag, battle)]"""
        return [(n, w[0], w[1], op == 102, w[3], w[4]) for n, op, _, w in self.every('chest', 'chest_gil')]

    def scenes(self):
        """[(event, [who calls it], lines said, voices, [what follows])]"""
        calls, out = collections.defaultdict(list), []
        for n, op, p, w in self.every('play_event', 'event_follows'): calls['e%02d_%02d' % tuple(w[:2] if self.ops[op]['name'] == 'play_event' else w[1:3])].append(n)
        for n in self.names():
            if n[0] != 'e': continue
            count = collections.Counter(self.ops[op]['name'] for _, op, _ in self.script(n).code)
            out.append((n, sorted(set(calls[n])), count['message'], count['voice'] + count['voice_with'],
                        ['e%02d_%02d' % tuple(w[1:3]) for _, op, w in self.script(n).code if self.ops[op]['name'] == 'event_follows']))
        return out

    # ---- checks
    def check(self):
        lines, ok = [], lambda what, yes, note='': lines.append((what, bool(yes), note))
        names, g, rom = self.names(), self.game, self.rom
        every = names + ['global']
        count = collections.Counter(op for n in every for _, op, _ in self.script(n).code)
        ok('389 scripts read to their last byte', len(names) == 388, '%d instructions, %d different' % (sum(count.values()), len(count)))
        ok('every instruction that a script uses was read', not [k for k in count if not self.ops[k]['sure']], ', '.join('%d %s' % (sum(self.ops[k]['sure'] == s for k in count), s) for s in ('HIGH', 'MEDIUM', 'LOW')))
        lost = [(n, p) for n in every for p, op, w in self.script(n).code for i in JUMPS.get(op, ()) if w[i] not in self.script(n).places]
        ok('every jump lands on an instruction', not lost, str(lost[:3]) if lost else '%d places' % sum(len(JUMPS.get(op, ())) * c for op, c in count.items()))
        calls = [(n, w[CALLS[op]], w[CALLS[op] + 1] & 0xFFFFFFFF) for n in every for _, op, w in self.script(n).code if op in CALLS]
        ok('every call finds its label', all(h in self.script('global' if k == 2 else n).labels for n, k, h in calls), '%d calls' % len(calls))
        ok('every label and every stage of a script is an instruction', all(p in self.script(n).places for n in every for p in self.script(n).labels.values())
           and all(at == -1 or at in self.script(n).places for n in names for e in self.script(n).entries for at in e[1:]))
        figures = {n: self.figures(n) for n in names}
        bad = [n for n in names if not {e[0] for e in self.script(n).entries} <= {f['number'] for f in figures[n]}]
        only = {n: sorted({f['number'] for f in figures[n]} - {e[0] for e in self.script(n).entries}) for n in names}; only = {n: x for n, x in only.items() if x}
        ok('392 figure files read to their last byte; every script has its figure', len(rom.packs['CAST_HICH']) == 392 and not bad, '%d figures; without a script: %s; %s' % (sum(map(len, figures.values())), only, bad[:5]))
        said = [(n, w[MESSAGES[self.ops[op]['name']]], self.ops[op]['name'], p) for n in every for p, op, w in self.script(n).code if self.ops[op]['name'] in MESSAGES]
        gone = sorted({(n, m, k) for n, m, k, p in said if self.text(n, m) is None and n != 'global' and k != 'closing_line' and p in self.reached(n)})
        ok('every message a script can come to is there, but 21', len(gone) == 21, '%d instructions; not there: %s' % (len(said), ', '.join('%d in %s' % (k, n) for n, k, _ in gone)))
        things = [(n, w[THINGS[self.ops[o]['name']]]) for n, o, _, w in self.every(*THINGS)] + [(n, x) for n, _, _, w in self.every('equip') for x in w[1:] if x] + [(n, w[1]) for n, _, _, w in self.every('learn')]
        ok('every thing, spell and song a script gives, takes, asks for, puts on or teaches is there, but five of another list', {x for _, x in things if x >= 0 and x != 0xFFFF and self.thing(x) is None} == UNLISTED, '%d; not there: %s' % (len(things), ', '.join(sorted({'%d in %s' % (x, n) for n, x in things if x in UNLISTED}))))
        fights = [w[0] for _, _, _, w in self.every('battle')] + [b for *_, b in self.boxes() if b]
        ok('every battle a script starts is a party', all(self.battle(b) is not None for b in fights), '%d battles' % len(fights))
        known = set(self.files)
        to = {(n, w['to']) for n in names for w in self.ways(n)} | {(n, w[0]) for n, _, _, w in self.every('go_to_map', 'go_to_world', 'then_go_to', 'way_back', 'world_place')} | {(n, w[2]) for n, _, _, w in self.every('play_event')} | {(n, w[3]) for n, _, _, w in self.every('event_follows')}
        gone = sorted(x for x in to if x[1] not in known and not self.square(x[1]))
        ok('every map that a way or a script leads to is there', {x[1] for x in gone} == BY_NAME, '%d; words that the program knows: %s' % (len(to), ', '.join(sorted(BY_NAME))))
        scenes = [('e%02d_%02d' % tuple(w[:2] if self.ops[op]['name'] == 'play_event' else w[1:3]), n) for n, op, _, w in self.every('play_event', 'event_follows')]
        ok('every event that a script plays is there, but one', {x for x in scenes if x[0] not in known} == {('e20_04', 'f00')}, '%d; e20_04 has its figures and no script' % len(scenes))
        shown = [('e%02d_%02d' % (r['event'], r['part']), r['flag']) for r in g.table('theater_data')]
        ok('36 scenes have a title in the Event Theater, and each sets the flag that opens it there', len(shown) == 36 and all(g.theater()[n] and any(x[0] == n and x[2] == 'set_flag' for x in self.flags(0, f)) for n, f in shown))
        inside = {n: q for n in names for q in [self.parameters(n)] if q}
        squares = {(w, i): parameters(F.archive(p)) for w in range(3) for i, p in enumerate(self.worlds(w))}
        ok('317 maps and 336 squares of the three worlds have parameters', len(inside) == 317 and [len(self.worlds(w)) for w in range(3)] == [self.world(w)[0] * self.world(w)[1] for w in range(3)], '%d, %d' % (len(inside), len(squares)))
        shown = {q['menu_scene'] for q in list(inside.values()) + list(squares.values())}
        ok('the scenery behind the menu that a map names is there, but for the nine maps that name none (0)', all('MAP/MENU/f%02d.nmdp.lz' % x in rom.ids for x in shown - {0}) and sum(q['menu_scene'] == 0 for q in inside.values()) == 9, '%d different' % len(shown - {0}))
        rows = {n for n, _, _ in g.parties()}
        met = [b for p in list(inside.values()) + list(squares.values()) for z in p['battles'] + [(p['rare'],)] for b in z if b != -1]
        ok('every battle met by chance is a party', all(b in rows for b in met), '%d different of %d' % (len(set(met)), len(rows)))
        floors = {n: self.ground(n) for n in names}; floors = {n: x for n, x in floors.items() if x}
        lands = [self.ground('f%02d_%x%x' % (w, c, r)) for w in range(3) for c in range(self.world(w)[0]) for r in range(self.world(w)[1])]
        ok('walking grounds tile their files: maps, and all squares of the worlds', len(lands) == 336, '%d and %d' % (len(floors), len(lands)))
        voices = {n.split('/')[1].lower() for n in rom.listed('voice/')}
        spoken = [w[0].lower() for _, _, _, w in self.every('voice', 'voice_with')]
        gone = {w[0].lower() for n, op, p, w in self.every('voice', 'voice_with') if p in self.reached(n) and w[0].lower() not in voices}
        ok('voices: 698 of the 730 files are named', len(set(spoken) & voices) == 698, '%d names in the scripts; %d that code can come to have no file: the English lines are cut into fewer pieces' % (len(set(spoken)), len(gone)))
        return lines


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('game')
    for a in ('check', 'maps', 'chests', 'songs', 'events'): p.add_argument('--' + a, action='store_true')
    p.add_argument('--map'); p.add_argument('--script'); p.add_argument('--number', type=int)
    p.add_argument('--says', type=int); p.add_argument('--find'); p.add_argument('--flag', nargs=2, type=int, metavar=('BANK', 'N'))
    a = p.parse_args()
    m = Maps(a.game)
    if a.check:
        bad = 0
        for what, yes, note in m.check(): print('%s %s%s' % ('ok  ' if yes else 'FAIL', what, ' (%s)' % note if note else '')); bad += not yes
        sys.exit(bad != 0)
    if a.maps:
        for n in m.names():
            q = m.parameters(n); ways = sorted({w['to'] for w in m.ways(n)})
            print('%-12s %-24s %3d scripts, %3d figures%s%s' % (n, m.place(n)[0], len(m.script(n).entries), len(m.figures(n)), '; ways to ' + ', '.join(ways) if ways else '',
                  '' if q is None else '; %s; behind the menu MAP/MENU/f%02d' % ('battles ' + ' '.join(map(str, sorted({b for z in q['battles'] for b in z if b >= 0}))) if any(b >= 0 for z in q['battles'] for b in z) else 'no battles', q['menu_scene'])))
    if a.map:
        q = m.parameters(a.map)
        if a.map in m.files:
            for f in m.figures(a.map):
                print('figure %3d  %-6s at %7.1f %6.1f %7.1f  turned %4d%s' % (f['number'], f['name'], f['x'], f['y'], f['z'], f['turn'][1], ', runs from the start' if f['running'] else ''))
            for w in m.ways(a.map):
                print('way %s to %s, arrives at %g %g %g facing %d; box %s to %s%s%s' % (w['name'], w['to'], w['x'] / 4096, w['y'] / 4096, w['z'] / 4096, w['facing'], *(' '.join('%g' % (v / 4096) for v in c) for c in w['corners']),
                      ', closed at first' if w['closed'] else '', '' if w['reached'] else ', in code nothing reaches'))
        if q:
            for i, z in enumerate(q['battles']):
                for b in z:
                    if b >= 0: print('zone %d: battle %3d, %s' % (i, b, m.battle(b)))
            if q['rare'] >= 0: print('rare, 5 in 100: battle %3d, %s' % (q['rare'], m.battle(q['rare'])))
            print('kinds of ground %s; grounds of battle %s; behind the menu MAP/MENU/f%02d; level %d; frames of walking between two draws %s' % (list(q['kinds']), list(q['grounds']), q['menu_scene'], q['level'], ', '.join('%g' % x for x in q['steps'])))
        floor = m.ground(a.map)
        if floor:
            kinds = collections.Counter(floor.kinds[f[1]] for f in floor.faces)
            print('ground from %s to %s, %d faces:' % (' '.join('%g' % round(v, 1) for v in floor.low), ' '.join('%g' % round(v, 1) for v in floor.high), len(floor.faces)))
            for bits, n in kinds.most_common(): print('  %4d %s' % (n, floor.says(bits)))
    if a.script: print('\n'.join(m.listing(a.script, a.number)))
    if a.says is not None:
        for n, op, p, w in m.every(*MESSAGES):
            if w[MESSAGES[m.ops[op]['name']]] == a.says: print('%s, script %s, at %d, %s: %s' % (n, m.owner(n, p), p, m.ops[op]['name'], m.text(n, a.says)))
    if a.flag:
        for n, p, what in m.flags(*a.flag): print('%-12s %5d  %-14s script %s' % (n, p, what, m.owner(n, p)))
    if a.find:
        for n, op, p, w in m.every(a.find): print('%-12s %5d  %s' % (n, p, m.said(n, op, w, {x: x for x in m.script(n).places})))
    if a.chests:
        for n, f, what, gil, flag, battle in m.boxes():
            print('%-8s figure %2d  flag 1 %3d  %s%s' % (n, f, flag, '%d gil' % what if gil else m.thing(what), '; guarded by %s' % m.battle(battle) if battle else ''))
    if a.songs:
        for song, where in sorted(m.songs().items()): print('%3d  %s' % (song, ', '.join(where)))
    if a.events:
        for n, who, lines, voices, after in m.scenes(): print('%s  from %-18s %3d lines, %3d of them spoken%s' % (n, ', '.join(who) or 'nothing', lines, voices, '; then ' + ', '.join(after) if after else ''))


if __name__ == '__main__':
    main()
