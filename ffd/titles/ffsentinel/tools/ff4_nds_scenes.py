#!/usr/bin/env python3
"""Final Fantasy IV for Nintendo DS (USA): the scenes that run inside its battles, file battle_ai.bbd.

  python3 tools/ff4_nds_scenes.py GAME.nds                     every scene, in words, under the battles that run it
  python3 tools/ff4_nds_scenes.py GAME.nds --scene N           one of them
  python3 tools/ff4_nds_scenes.py GAME.nds --battle N          those of one battle (a row of monster_party_table)
  python3 tools/ff4_nds_scenes.py GAME.nds --check [--cases N] every scene ends where the next begins; the scenes, played, equal to the program's (overlay 1)

A battle's row names up to three scenes (7Ch, 80h, 84h): one that is run whenever nobody acts, one before every deed, one after it. A scene begins at its top each time and
ends at the first `end` it comes to; what it must remember it keeps in 32 flags and ten variables, which last for the battle. Scenes talk, do deeds of their own, set the stages
that the monsters' plans ask for (tools/ff4_nds_minds.py), and lead the battles of the story. Instructions: data/ff4_nds_scenes.json. Read-only. Evidence: docs/games/ff4-nds-rules.md.
"""
import argparse
import copy
import json
import os
import random
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff4_nds as Q
import ff4_nds_minds as M
import ff4_nds_rules as R

FILE = 'battle_ai.bbd'
MARK = b'HESD'                                                                # the first four bytes
WHEN = ('while nobody acts', 'before a deed', 'after a deed')
VARIABLES = {-100000 - k: k for k in range(10)}
SIGNS = {0: '=', 1: 'is not', 2: 'at least', 3: 'at most', 4: 'above', 5: 'below', 6: '+', 7: '-', 8: '*', 9: '/', 10: 'rest by'}
LENGTH = {'z': 32}                                                            # bytes of a name; every other word has four

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'ff4_nds_scenes.json'), encoding='utf-8') as _f:
    OPS = {int(k): v for k, v in json.load(_f)['instructions'].items()}


def compare(sign, a, b):
    return (a == b, a != b, a >= b, a <= b, a > b, a < b)[sign] if 0 <= sign < 6 else False


def reckoned(sign, a, b):
    if sign == 6: return a + b
    if sign == 7: return a - b
    if sign == 8: return a * b
    if b == 0: return 0
    return R.tdiv(a, b) if sign == 9 else a - b * R.tdiv(a, b)


class Scenes:
    def __init__(self, game):
        self.game = g = game if isinstance(game, Q.Game) else Q.Game(game)
        self.data = d = g.rom.get(FILE)
        head = struct.unpack_from('<13i', d, 0)
        if d[:4] != MARK or head[1] != 1: raise ValueError('not a file of scenes')
        self.count, rows = head[5], head[8]
        self.sizes = {}
        for i in range(self.count):
            op, size = struct.unpack_from('<2i', d, head[6] + 16 * i); self.sizes[op] = size
        first = struct.unpack_from('<i', d, rows + 4)[0]
        self.rows = [struct.unpack_from('<3i', d, rows + 12 * i) for i in range((first - rows) // 12)]
        self.scenes, self.ends = {}, {}
        for number, at, many in self.rows:
            self.scenes[number], self.ends[number] = self._read(at, many)
        self.battles = {}                                                     # scene -> [(battle, 0 to 2)]
        self.of = {}                                                          # battle -> its three scenes, -1 for none
        for r in g.table('monster_party_table'):
            three = tuple(r[k] for k in ('scene_idle', 'scene_before', 'scene_after'))
            if max(three) >= 0: self.of[r['number']] = three
            for when, n in enumerate(three):
                if n >= 0: self.battles.setdefault(n, []).append((r['number'], when))
        self.monsters, self.names, self.members, self._texts = g.monster_names(), g.names(), g.schema['characters'], None
        self.minds = M.Minds(g)

    def _read(self, at, many):
        """[(instruction, its words)] and where the last one ends."""
        out = []
        for _ in range(many):
            op, = struct.unpack_from('<i', self.data, at); p, words = at + 4, []
            for kind in OPS[op][1]:
                n = LENGTH.get(kind, 4)
                words.append(self.data[p:p + n].split(b'\0')[0].decode('latin-1') if kind == 'z' else struct.unpack_from('<i', self.data, p)[0]); p += n
            if p != at + self.sizes[op]: raise ValueError('instruction %d has %d bytes, not %d' % (op, self.sizes[op], p - at))
            out.append((op, words)); at = p
        return out, at

    @property
    def texts(self):
        if self._texts is None:
            self._texts = {}
            for number, _a, _b, text in self.game.messages('N/babil_battle.msd'): self._texts.setdefault(number, text)
        return self._texts

    # -------------------------------------------------------------- words
    def word(self, kind, v, before=()):
        if kind == 'z': return v
        if v in VARIABLES: return 'v%d' % VARIABLES[v]
        if kind == 'v': return 'v%d' % v
        if kind == 'l': return 'goes on' if v < 0 else 'to %d' % v
        if kind == 'o': return SIGNS.get(v, 'sign %d' % v)
        if kind == 'd': return self.minds.deed_name(v)
        if kind == 'c' or kind == 'w' and before and before[0] == 0: return self.members[v] if 0 <= v < len(self.members) else 'member %d' % v
        if kind == 'm' or kind == 'w' and before and before[0] == 1: return self.monsters.get(v, 'monster %d' % v)
        if kind == 'w': return 'nobody'
        if kind == 'k': return self.game.conditions(1 << v & 0xFFFFFFFF, 1 << v >> 32)[0] if 0 <= v < 64 else str(v)
        if kind in 'pa': return '%g' % (v / 4096)
        return str(v)

    def line(self, op, words):
        """One instruction in words."""
        name, kinds = OPS[op][:2]
        if words and words[0] == 2 and name in ('doer', 'aim_at'): return name.replace('_', ' ') + ' nobody'
        say = [self.word(k, v, words[:i]) for i, (k, v) in enumerate(zip(kinds, words))]
        if name == 'label': return '%s:' % say[0]
        if name == 'say': return 'say %s: %s' % (say[0], ' / '.join((self.texts.get(words[0]) or '?').split('\n')))
        if name == 'if': return 'if %s %s %s: %s, else %s' % (*say[:3], *say[3:])
        if name == 'reckon': return '%s = %s %s %s' % tuple(say)
        if name == 'set': return '%s = %s' % tuple(say)
        if name == 'doer': return 'who does it: %s' % say[1]
        if name == 'aim_at': return 'at whom: %s' % say[1]
        if name.startswith('if_') and kinds.endswith('ll'): return '%s%s: %s, else %s' % (name.replace('_', ' '), ''.join(' ' + x for x in say[:-2]), *say[-2:])
        return ' '.join([name.replace('_', ' ')] + say)

    def lines(self, number, quiet=False):
        """A scene in words. quiet: without waits and what takes a message away."""
        return ['    ' * (op != 10) + self.line(op, words) for op, words in self.scenes[number] if op not in (0, 15) and not (quiet and op == 16)]

    def title(self, number):
        parties = {n: monsters for n, monsters, _row in self.game.parties()}
        return '; '.join('battle %d (%s), %s' % (b, ', '.join(dict.fromkeys(self.monsters.get(m, str(m)) for m in parties[b])), WHEN[w]) for b, w in self.battles.get(number, ())) or 'run by no battle'


# ---------------------------------------------------------------- a scene played

class Someone:
    """Who stands in a place of the battle."""

    def __init__(self, place, side, who, hp=100, most=100, conditions=0, marks=0, gauge=0, stages=(0, 0, 0, 0, 0), gauges=(0, 0)):
        self.place, self.side, self.who, self.hp, self.most, self.conditions, self.marks, self.gauge = place, side, who, hp, most, conditions, marks, gauge
        self.stages, self.waited, self.needs = list(stages), 0, 0


class Stage:
    """All that a scene asks and changes. deed: (command, thing, spell, action, targets) of the battler in the place `actor`; hurt: place -> what that deed took."""
    FULL = 0x64000

    def __init__(self, there, actor=None, deed=(0, -1, -1, 0, ()), hurt=None, own=None, flags=0, variables=None, rules=0, frames=0, answer=False, lost=False, stepped=(), drawn=None, reach=1, seed=0):
        self.there = {s.place: s for s in there}
        self.actor, self.deed, self.hurt, self.own, self.flags, self.variables = actor, deed, hurt or {}, own, flags, list(variables or [0] * 10)
        self.rules, self.frames, self.answer, self.lost, self.drawn, self.reach = rules, frames, answer, lost, drawn, reach
        self.away = set(stepped)                                              # places whose battler was put out of reach of the deed by another who stepped in
        self.command, self.number, self.also, self.targets, self.doer = 0, 0, 0, [-1] * 11, -1
        self.quiet, self.log, self.given, self.chance = False, [], {}, random.Random(seed)

    def who(self, side, who):
        return next((s for _p, s in sorted(self.there.items()) if s.side == side and s.who == who), None)


class Outside(Exception):
    """The scene reads or writes where nobody stands or no variable is: the console then uses whatever lies there."""


#: group of a spell -> the command that casts it (02103808)
CASTS = {0: 6, 1: 5, 2: 13, 3: 18, 5: 9, 6: 0x53, 7: 4}


def play(scenes, number, s, book, items, blows, most=2000):
    """Runs a scene to its end and changes the Stage `s`; s.log tells what was said and done. book: spell -> group; items: numbers of things; blows: commands that are blows."""
    code = scenes.scenes[number]
    n = lambda x: s.variables[VARIABLES[x]] if x in VARIABLES else x

    def put(v, x):
        if not 0 <= n(v) < 10: raise Outside('variable %d' % n(v))
        s.variables[n(v)] = n(x)

    def goto(at, label):
        for k in range(at + 1, len(code)):
            if code[k][0] == 10 and code[k][1][0] == label: return k
        raise ValueError('scene %d has no label %d behind %d' % (number, label, at))
    at, steps = 0, 0
    while True:
        op, w = code[at]; name = OPS[op][0]; to = None; steps += 1
        if steps > most: raise ValueError('scene %d does not end' % number)
        two = lambda so, a, b: a if so else b
        here = lambda p: s.there.get(n(p))
        actor = s.there.get(s.actor)
        if name == 'draw': put(w[0], s.chance.randrange(n(w[2]) + 1))
        elif name == 'deed': s.command = w[0]
        elif name == 'aim_by_itself':
            me = s.doer if s.own is None else s.own
            if me not in s.there: raise Outside('nobody does it')
            s.targets = [s.drawn(me)] + [-1] * 10
        elif name == 'who_acts': put(w[0], actor.place if actor else -1)
        elif name == 'go_to': to = w[0]
        elif name == 'say': s.log.append(('say', w[0]))
        elif name == 'side_of': put(w[1], here(w[0]).side if here(w[0]) else -1)
        elif name in ('member_of', 'monster_of'):
            x = here(w[0]); put(w[1], x.who if x and x.side == (name == 'monster_of') else -1)
        elif name == 'if': to = two(compare(w[1], n(w[0]), n(w[2])), n(w[3]), n(w[4]))
        elif name == 'if_mark': to = two(here(w[0]).marks >> n(w[1]) & 1, n(w[2]), n(w[3]))
        elif name == 'set_rule': s.rules = s.rules & ~(1 << w[0]) | bool(n(w[1])) << n(w[0])
        elif name in ('unknown_place', 'unknown_deed'): put(w[0], -1)
        elif name == 'stage_of':
            if not here(w[0]): raise Outside('the stage of nobody')
            put(w[2], here(w[0]).stages[n(w[1])])
        elif name == 'set_stage':
            if here(w[0]): here(w[0]).stages[n(w[1])] = n(w[2])
        elif name == 'add_stage':
            if here(w[0]): here(w[0]).stages[n(w[1])] += n(w[2])
        elif name == 'what_was_done':
            command, thing, spell = s.deed[:3]
            put(w[0], 0 if actor is None else thing if command == 4 else spell if command in (5, 6, 9, 13, 18) else command)
        elif name in ('own_place', 'if_aimed_at_own', 'give_deed', 'answer_with'):
            if s.own is None: raise Outside('the scene runs for nobody')
            if name == 'own_place': put(w[0], s.own)
            elif name == 'if_aimed_at_own': to = two(actor and s.own in s.deed[4], w[0], w[1])
            else: s.given[name] = (s.command, tuple(t for t in s.targets if t >= 0))
        elif name == 'aim_at_others' or name in ('aim_at_own_side', 'aim_at_everybody'):
            me = s.there.get(s.doer) or s.there.get(s.own)
            if me:
                found = [p for p, x in sorted(s.there.items()) if name == 'aim_at_everybody' or (x.side == me.side) == (name == 'aim_at_own_side')]
                s.targets = found + [-1] * (11 - len(found))
        elif name in ('set_flag', 'clear_flag'): s.flags = s.flags & ~(1 << n(w[0])) | (name == 'set_flag') << n(w[0])
        elif name == 'if_flag': to = two(s.flags >> n(w[0]) & 1, w[1], w[2])
        elif name == 'tentacles': pass
        elif name == 'unknown_1C': put(w[0], 0)
        elif name == 'do_it':
            command, also = s.command, s.also
            if s.command in book: also, command = s.command, CASTS.get(book[s.command], s.command)
            elif s.command in items: also, command = s.command, 4
            s.log.append(('do', command, also if command != s.command or s.command in book else None, s.doer, tuple(t for t in s.targets if t >= 0))); s.command = command
        elif name in ('doer', 'aim_at'):
            side, who = n(w[0]), n(w[1]); x = s.who(side, who) if side in (0, 1) else None
            if name == 'doer':
                if x: s.doer = x.place
            else: s.targets = [x.place if x else -1] + [-1] * 10
        elif name == 'clear_the_fallen': s.log.append(('clear',))
        elif name in ('scene_begins', 'scene_ends'): s.quiet = name == 'scene_begins'
        elif name in ('if_member_ready', 'if_monster_ready'):
            x = s.who(name == 'if_monster_ready', n(w[0])); to = two(x and x.gauge == s.FULL, w[1], w[2])
        elif name == 'end_battle': s.log.append(('end',))
        elif name in ('hp_of_member', 'hp_of_monster'):
            x = s.who(name == 'hp_of_monster', n(w[0])); put(w[1], x.hp if x else 0)
        elif name == 'song': s.log.append(('song', n(w[0])))
        elif name in ('member_starts_anew', 'monster_starts_anew'):
            x = s.who(name == 'monster_starts_anew', n(w[0]))
            if x: x.gauge = 0; s.log.append(('anew', x.place))
        elif name == 'side_of_doer': put(w[0], actor.side if actor else -1)
        elif name == 'who_did_it': put(w[0], actor.who if actor else -1)
        elif name == 'falls':
            x = s.who(1, n(w[0]))
            if x: s.log.append(('falls', x.place))
        elif name == 'reckon': put(w[0], reckoned(w[2], n(w[1]), n(w[3])))
        elif name == 'place_of_monster':
            x = s.who(1, n(w[0])); put(w[1], x.place if x else -1)
        elif name in ('hold_at_one', 'let_fall'):
            if here(w[0]): here(w[0]).marks = here(w[0]).marks & ~(1 << 12) | (name == 'hold_at_one') << 12
        elif name == 'hurt_of': put(w[1], s.hurt.get(n(w[0]), 0) if here(w[0]) and n(w[0]) in s.deed[4] else -1)
        elif name == 'joins': s.log.append(('joins', w[0]))
        elif name == 'if_can_be_aimed': put(w[0], s.reach if s.doer in s.there and s.targets[0] in s.there else 0)
        elif name == 'twincast':
            a, b = s.who(0, n(w[0])), s.who(0, n(w[1])); s.log.append(('twincast', a.place, b.place))
        elif name in ('raise_the_fallen', 'mend_member'):
            for x in s.there.values():
                if x.side: continue
                if name == 'mend_member' and x.who == n(w[0]): x.hp = x.most; x.conditions &= ~(1 << 9 | 1 << 10)
                elif name == 'raise_the_fallen' and x.hp < 1 and x.conditions >> 9 & 1: x.hp = max(0, min(x.most // 10, x.most)); x.conditions = x.conditions & ~(1 << 9) | 1 << 10
        elif name == 'set': put(w[0], w[1])
        elif name == 'turn_healing_round':
            for x in s.there.values(): x.conditions ^= 1 << 38
        elif name == 'if_nobody_is_away': to = two(not any(x.side == 0 and (x.marks >> 21 & 1 or x.conditions >> 25 & 1) for x in s.there.values()), n(w[0]), n(w[1]))
        elif name == 'if_all_lost': to = two(s.lost, n(w[0]), n(w[1]))
        elif name == 'lay': s.log.append(('lay', w[0]))
        elif name == 'if_blow_aimed_at': to = two(actor is not None and n(w[0]) & 0xFFFF in [t & 0xFFFF for t in s.deed[4]] + [0xFFFF] * (len(s.deed[4]) < 11) and s.deed[0] in blows, n(w[1]), n(w[2]))
        elif name == 'if_reached':
            x = s.who(1, n(w[0])); to = two(bool(actor and x and (x.marks >> 23 & 1 or x.place in s.deed[4] and x.place not in s.away)), n(w[1]), n(w[2]))
        elif name in RULES: bit, on = RULES[name]; s.rules = s.rules & ~(1 << bit) | on << bit
        elif name == 'if_answer': to = n(w[0]) if s.answer else -1
        elif name == 'if_confused':
            x = s.who(1, n(w[0])); to = two(bool(x and x.conditions >> 2 & 1), n(w[1]), n(w[2]))
        elif name == 'clock_from_0': s.frames = 0
        elif name == 'clock': put(w[0], s.frames)
        elif name == 'if_condition': to = two(bool(here(w[0]) and here(w[0]).conditions >> n(w[1]) & 1), w[2], w[3])
        elif name == 'set_stage_of_all':
            for x in s.there.values():
                if x.side: x.stages[n(w[0])] = n(w[1])
        elif name in ('sound', 'load_sounds', 'stop_sounds'): s.log.append((name, *map(n, w)))
        if to is not None and to >= 0: at = goto(at, to)
        at += 1
        if code[at][0] == 1: return s


RULES = {'most_hurt': (2, 1), 'usual_hurt': (2, 0), 'rule_4': (4, 1), 'rule_4_off': (4, 0), 'always_laid': (5, 1), 'not_always_laid': (5, 0), 'no_victory': (11, 1), 'no_reflect': (14, 1), 'reflect_again': (14, 0)}


# ---------------------------------------------------------------- the check beside the program

def signed(v): return v - (1 << 32) if v >> 31 else v


class Theatre:
    """Overlay 1 on the bench with the program's own player of scenes and battlers of ours. What only shows (messages, figures, sounds, a deed's course) is noted instead of run."""
    PLAYER, RUN, GO_ON = 0x0210554C, 0x02105F2C, 0x02106454
    RULES, CLOCK, QUIET = 0x0214DEA0 + 0xAC, 0x0214DF20 + 0x38, 0x0214DF20 + 0x34

    def __init__(self, rom):
        self.b = b = R.Bench(rom, 1).start().new_game(); self.c = c = b.c
        b.draws = lambda n: self.s.chance.randrange(n)
        self.rom, self.log, self.s, self.blocks = rom, [], None, [b.alloc(0x700) for _ in range(11)]
        self.fronts, self.tables = [b.alloc(0x100) for _ in range(11)], [b.alloc(0x240) for _ in range(11)]
        self.battle, self.p, self.gone = b.alloc(0x5000), b.alloc(0x700), b.alloc(0x100)
        self.empty, self.empty_table = b.alloc(0x400), b.alloc(0x200)          # what the program hands out for a place where nobody stands
        c.write(self.empty, self.empty_table + 0x100); c.write(self.empty_table + 0x100 - 0xC, 0x80)
        c.write(0x0214DB28, b.alloc(0x100)); c.map(0, 0x400)                   # a place where nobody stands is address 0, which the console has too
        slot = lambda k, fn: (c.hook(0x027E8000 + 4 * k, fn), 0x027E8000 + 4 * k)[1]
        at = {p: i for i, p in enumerate(self.blocks)}; front = {p: i for i, p in enumerate(self.fronts)}
        block = {0x2C: lambda c: self.front(at[c.r[0]], 0), 0x30: lambda c: self.front(at[c.r[0]], 1), 0x54: lambda c: c.r[0] + 0x680, 0x44: lambda c: 0, 0x68: lambda c: self.log.append(('falls', at[c.r[0]])) or 0}
        face = {0x14: lambda c: self.s.there[front[c.r[0]]].who, 0x1C: lambda c: self.s.there[front[c.r[0]]].who, 0x38: lambda c: 1, 0x84: lambda c: self.blocks[front[c.r[0]]] + 0x680,
                0x9C: lambda c: self.blocks[front[c.r[0]]] + 0x680, 0x54: lambda c: 0, 0x18: lambda c: 0}
        self.calls = {('b', k): slot(i, fn) for i, (k, fn) in enumerate(block.items())} | {('f', k): slot(32 + i, fn) for i, (k, fn) in enumerate(face.items())}
        for i, t in enumerate(self.tables):
            for (kind, k), a in self.calls.items(): c.write(t + (0x100 if kind == 'f' else 0) + k, a)
            c.write(t + 0x100 - 0xC, self.blocks[i] - self.fronts[i])
            c.write(self.blocks[i], t); c.write(self.fronts[i], t + 0x100)
        find = lambda side, who: self.front_of(self.s.who(side, who))
        for a, fn in ((0x020EAA0C, lambda c: self.blocks[R.s16(c.r[1])] if R.s16(c.r[1]) in self.s.there else 0),
                      (0x020F9EBC, lambda c: find(0, signed(c.r[1]))), (0x020F1EB8, lambda c: find(1, signed(c.r[1]))),
                      (0x020F0C10, lambda c: self.nth(1, c.r[1])), (0x020FA200, lambda c: self.nth(0, c.r[1])),
                      (0x020E6FBC, lambda c: c.r[0] + 0x20), (0x020EA6B4, lambda c: 11), (0x020E0C68, lambda c: self.gone), (0x020E06C0, lambda c: self.log.append(('say', c.r[1])) or 0), (0x020E07C8, lambda c: 0),
                      (0x020E6CE8, lambda c: self.anew(at[c.r[0]])), (0x0213845C, lambda c: 0), (0x02138588, lambda c: 0), (0x0211F7CC, self.deed), (0x0211F750, lambda c: 1), (0x02122400, lambda c: 0), (0x020FD0FC, lambda c: 0),
                      (0x020FB068, lambda c: self.log.append(('load_sounds', c.r[1])) or 0), (0x020FB114, lambda c: 0), (0x020FB284, lambda c: self.log.append(('sound', c.r[1], c.r[2])) or 0), (0x020FB254, lambda c: self.log.append(('stop_sounds',)) or 0),
                      (0x020FACBC, lambda c: int(not self.s.lost)), (0x020FC340, lambda c: 0), (0x020FE4F0, lambda c: self.s.reach), (0x02126FBC, lambda c: 0), (0x020FF618, lambda c: 1),
                      (0x02102D70, lambda c: self.s.drawn(at[c.r[1]]) & 0xFFFFFFFF), (0x02102D9C, lambda c: self.s.drawn(at[c.r[1]]) & 0xFFFFFFFF),
                      (0x02103AA8, lambda c: self.log.append(('clear',)) or 1), (0x02103B70, lambda c: self.log.append(('end',)) or 1),
                      (0x02103CBC, lambda c: self.log.append(('song', c.read(c.r[2] + 4))) or 1), (0x02104854, lambda c: self.log.append(('joins', c.read(c.r[2] + 4))) or 1),
                      (0x02104E00, lambda c: self.log.append(('lay', c.read(c.r[2] + 4))) or 1), (0x02104A08, self.twincast)):
            c.hook(a, fn)
        for op in list(range(49, 63)): c.hook(int(OPS[op][3], 16), lambda c: 1)   # figures: only shown
        c.call(self.PLAYER, self.p); c.call(0x021065C0, self.p)

    def front(self, i, side): return self.fronts[i] if self.s.there[i].side == side else 0
    def front_of(self, x): return self.fronts[x.place] if x else 0

    def anew(self, i):
        self.c.write(self.blocks[i] + 4, 0); self.log.append(('anew', i))
        return 0

    def nth(self, side, k):
        """The k-th member or monster, or what the program finds in an empty place."""
        found = [x for _p, x in sorted(self.s.there.items()) if x.side == side]
        return self.front_of(found[k]) if k < len(found) else self.empty

    def _targets(self, plan): return tuple(t for t in (R.s16(self.c.read(plan + 6 + 2 * k, 2)) for k in range(11)) if t >= 0)

    def deed(self, c):
        plan = c.r[2]; command, also = R.s16(c.read(plan, 2)), R.s16(c.read(plan + (2 if c.read(plan, 2) == 4 else 4), 2))
        self.log.append(('do', command, also, R.s16(c.read(self.p + 0x5C8, 2)), self._targets(plan)))
        return 0

    def twincast(self, c):
        a, b = (self.s.who(0, c.read(c.r[2] + 4 * k)) for k in (1, 2)); self.log.append(('twincast', a.place, b.place))
        return 1

    def run(self, number, s, limit=6000):
        """Plays a scene with the program and gives (log, Stage as it was left)."""
        c, self.s, self.log = self.c, s, []
        for i, p in enumerate(self.blocks):
            x = s.there.get(i); c.put(p + 4, bytes(0x6FC))
            if not x: continue
            c.write(p + 4, x.gauge); c.put(p + 0x20, struct.pack('<3i', x.hp, x.most, x.most)); c.write(p + 0x100, 1, 1); c.write(p + 0x102, i, 2); c.write(p + 0x108, x.side, 1)
            c.put(p + 0x114, struct.pack('<Q', x.marks)); c.put(p + 0x1D0, struct.pack('<5i', *x.stages)); c.put(p + 0x680, struct.pack('<Q', x.conditions))
            c.write(p + 0x168, 5 if i in s.away else 0xFFFFFFFF); c.put(p + 0xF0, struct.pack('<i4xi4x', s.hurt.get(i, 0), 0))
        command, thing, spell, action, targets = s.deed; q = self.blocks[s.actor] if s.actor is not None else 0
        c.put(self.battle, bytes(0x1400)); c.write(self.battle + 0x12A4, q); c.write(self.battle + 0x12A0, action, 2); c.write(self.battle + 0x5CC + 0xCEC, int(s.answer))
        if q:
            c.write(q + 0x1E8, command, 2); c.write(q + 0x1EA, thing, 2); c.write(q + 0x1EC, spell, 2)
            for k in range(11): c.write(q + 0x1EE + 2 * k, targets[k] if k < len(targets) else 0xFFFF, 2)
        c.write(self.RULES, s.rules); c.put(self.CLOCK, struct.pack('<Q', s.frames << 12)); c.write(self.QUIET, int(s.quiet))
        c.put(self.p + 0x480, struct.pack('<10i', *s.variables)); c.write(self.p + 0x5C4, s.flags); c.write(self.p + 0x5C8, 0xFFFF, 2)
        c.write(self.p + 0x59C, 0); c.write(self.p + 0x5A0, 0, 2); [c.write(self.p + 0x5A2 + 2 * k, 0xFFFF, 2) for k in range(11)]; c.write(self.p + 0x1C, 0)
        self.b.heap = max(self.b.heap, self.b.floor)
        done = c.call(self.RUN, self.p, self.battle, number, self.blocks[s.own] if s.own is not None else 0); frames = 0
        while not done & 0xFF:
            done = c.call(self.GO_ON, self.p, self.battle); frames += 1
            if frames > limit: raise ValueError('scene %d goes on and on' % number)
        left = {'flags': c.read(self.p + 0x5C4), 'variables': list(struct.unpack('<10i', c.bytes(self.p + 0x480, 40))), 'rules': c.read(self.RULES), 'frames': struct.unpack('<Q', c.bytes(self.CLOCK, 8))[0] >> 12, 'quiet': bool(c.read(self.QUIET)), 'given': {}}
        for name, at in (('give_deed', 0x20C), ('answer_with', 0x254)):
            if s.own is not None and c.read(self.blocks[s.own] + at, 2): left['given'][name] = (R.s16(c.read(self.blocks[s.own] + at, 2)), self._targets(self.blocks[s.own] + at))
        for i, x in s.there.items():
            p = self.blocks[i]; left[i] = (c.read(p + 4), signed(c.read(p + 0x20)), struct.unpack('<Q', c.bytes(p + 0x114, 8))[0], struct.unpack('<Q', c.bytes(p + 0x680, 8))[0], struct.unpack('<5i', c.bytes(p + 0x1D0, 20)))
        return self.log, left


def left_of(s):
    out = {'flags': s.flags, 'variables': s.variables, 'rules': s.rules, 'frames': s.frames, 'quiet': bool(s.quiet), 'given': s.given}
    for i, x in s.there.items(): out[i] = (x.gauge, x.hp, x.marks, x.conditions, tuple(x.stages))
    return out


def anything(scenes, number, rnd, book):
    """A Stage drawn at random with everybody and everything that the scene names."""
    code = scenes.scenes[number]; members, monsters, numbers, limits = set(), set(), [], [0]
    for op, w in code:
        kinds = OPS[op][1]
        for i, (k, v) in enumerate(zip(kinds, w)):
            if k == 'c' or k == 'w' and w[i - 1] == 0: members.add(v)
            elif k == 'm' or k == 'w' and w[i - 1] == 1: monsters.add(v)
        if op == 20: numbers.append(w[2]); limits.append(w[2])
    needed = {w[k] for op, w in code if op == 82 for k in (0, 1)}
    some = lambda all_of, most: [x for x in sorted(all_of) if x in needed or rnd.random() < .85][:most]
    who = [(0, x) for x in some({m for m in members if 0 <= m < 15}, 5)] or [(0, rnd.randrange(15))]
    who += [(1, x) for x in some({m for m in monsters if m >= 0}, 6)]
    if len([1 for side, _x in who if side]) < 6 and rnd.random() < .5: who.append((1, rnd.randrange(220)))
    places = sorted(rnd.sample(range(5), sum(side == 0 for side, _x in who))) + sorted(rnd.sample(range(5, 11), sum(side == 1 for side, _x in who)))
    marks = lambda: sum(1 << k for k in (12, 21, 23, 33) if rnd.random() < .12)
    there = []
    for place, (side, x) in zip(places, who):
        most = rnd.choice((100, 7000, 60000)); near = rnd.choice(limits) + rnd.randint(-1, 1)
        there.append(Someone(place, side, x, rnd.choice((0, 0, 1, most, max(0, min(most, near)), rnd.randint(0, most))), most, sum(1 << k for k in (0, 2, 9, 10, 25, 38) if rnd.random() < .12), marks(),
                             rnd.choice((0, Stage.FULL, rnd.randrange(Stage.FULL))), [rnd.choice((0, 1, 2, 3, rnd.randint(0, 16), max(0, min(200, near)))) for _ in range(5)]))
    actor = rnd.choice(places + [None]); spells = [n for n in numbers if n in book]
    deeds = [n for n in numbers if 0 <= n < 0x8000] or [1]; done = rnd.choice(deeds + [1, 13, 4502])
    command = CASTS.get(book[done], 6) if done in book and rnd.random() < .8 else rnd.choice((1, 4, 5, 6, 13, 31, done))
    aimed = tuple(rnd.sample(range(11), rnd.randint(0, 6))); drawn = rnd.choice(places)
    return Stage(there, actor, (command, done, done, 0, aimed), {p: rnd.choice((0, 5, 999)) for p in places}, rnd.choice(places) if any(op in (12, 28, 29, 35) for op, _w in code) else None, sum(1 << k for k in range(8) if rnd.random() < .4), [rnd.randrange(10) for _ in range(9)] + [rnd.randrange(300)],
                 rnd.choice((0, 0, 1 << 2 | 1 << 11)), rnd.choice((0, 249, 250, 299, 300, 450, 9000)), rnd.random() < .2, rnd.random() < .3, rnd.sample(range(11), 2), lambda _p: drawn, rnd.randrange(2), rnd.random())


def check(rom, cases=60, seed=11, say=print):
    x, bad = Scenes(Q.Game(rom)), 0

    def ok(text, good):
        nonlocal bad
        say(('ok    ' if good else 'FAIL  ') + text); bad += not good
    starts = [at for _n, at, _many in x.rows]
    ok('%d scenes of %d instructions: each ends where the next begins, the last at the end of the file' % (len(x.scenes), sum(map(len, x.scenes.values()))), [x.ends[n] for n, _at, _many in x.rows] == starts[1:] + [len(x.data)])
    ok('%d kinds of instruction, as many as the program has routines for' % x.count, sorted(x.sizes) == sorted(OPS))
    ok('every scene that a battle names is there', set(x.battles) <= set(x.scenes))
    ok('every place that is gone to lies further on in the same scene', all(any(o == 10 and u[0] == v for o, u in code[i + 1:]) for code in x.scenes.values() for i, (op, w) in enumerate(code) for k, v in zip(OPS[op][1], w) if k == 'l' and v >= 0))
    ok('every message is a line of the battle\'s texts, but for two of scenes that were left over', [w[0] for code in x.scenes.values() for op, w in code if op == 14 and w[0] not in x.texts] == [552, 68])
    ok('every member, monster and deed has a row', all((k != 'm' or v in x.monsters) and (k != 'c' or v < 15) and (k != 'd' or v in x.minds.flags) for code in x.scenes.values() for op, w in code for k, v in zip(OPS[op][1], w)))
    if R.arm9 is None: return bad
    book, items, blows = {n: r['group'] for n, r in x.minds.book.items()}, set(x.minds.things), {n for n, f in x.minds.flags.items() if f & 0x100}
    t, rnd, wrong, played, outside = Theatre(rom), random.Random(seed), None, 0, 0
    for number in sorted(x.scenes):
        for _ in range(cases):
            s = anything(x, number, rnd, book); mine = copy.deepcopy(s); theirs = copy.deepcopy(s)
            try: play(x, number, mine, book, items, blows)
            except Outside: outside += 1; continue
            log, left = t.run(number, theirs); played += 1
            plain = [(*e[:2], None, *e[3:]) if e[0] == 'do' and m[0] == 'do' and m[2] is None else e for e, m in zip(log, mine.log)] + log[len(mine.log):]
            if plain != mine.log or left != left_of(mine):
                wrong = 'scene %d: program %r %r, played here %r %r' % (number, plain, {k: v for k, v in left.items() if v != left_of(mine)[k]}, mine.log, {k: v for k, v in left_of(mine).items() if v != left[k]}); break
        if wrong: break
    ok('the scenes played here say and do the same as the program\'s, and leave the same flags, variables, stages, marks, HP and conditions%s' % (' (%d times; %d more would have asked an empty place)' % (played, outside) if not wrong else ': ' + wrong), not wrong)
    return bad


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('rom'); ap.add_argument('--scene', type=int); ap.add_argument('--battle', type=int); ap.add_argument('--check', action='store_true'); ap.add_argument('--cases', type=int, default=60)
    ap.add_argument('--quiet', action='store_true', help='without the waits')
    a = ap.parse_args()
    if a.check: sys.exit(1 if check(a.rom, a.cases) else 0)
    x = Scenes(a.rom)
    for n in [a.scene] if a.scene is not None else [n for n in dict.fromkeys(x.of.get(a.battle, ())) if n >= 0] if a.battle is not None else sorted(x.scenes):
        print('scene %d: %s' % (n, x.title(n)))
        for line in x.lines(n, a.quiet): print('  ' + line)


if __name__ == '__main__':
    main()
