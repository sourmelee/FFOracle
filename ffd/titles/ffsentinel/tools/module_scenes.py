#!/usr/bin/env python3
"""Scenes on the maps of a game module, and what a story changes there: the reference rule (docs/modules/format.md, "Scenes").

  python3 -B tools/module_scenes.py MODULE                         its scenes in words: where and when each begins, and what happens
  python3 -B tools/module_scenes.py MODULE --route 6000 [--out F]  a walk of so many steps of the game that sets its scenes off, a line a step
  python3 -B tools/module_scenes.py --rule                         the rule in words

FFSeraph (src/neutral/scenes.*, story.*, branch `modules`) walks the same route: after every step of the game everybody must stand on the same
square, the same scene must have come as far, and the same things must have been asked of the window. The module is only read.
"""
import argparse, collections, json, os, random, sys, zlib
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import module_people as P  # noqa: E402

RULE = """\
THE STORY is a number (0 in a new game) and a set of marks (0 to 65535), both in the saved game. WHAT DEPENDS ON IT carries up to four columns: it is there while the
story number is at least `from` and, unless `before` is -1, below `before`; and while the mark `needs` is set and the mark `without` is not (-1: neither is asked).
Scenes, people, ways (exits) and rows of map_changes have all four; fights have `from` and `before` (their `needs` is a fight that was won). A way that is not there is no way:
where its square is closed one stands before a wall. People are looked at when one comes to a map and whenever a scene has ended: who is no longer there vanishes, who is there now
stands at their place. Who is not `there` in a new game (people.there 0) comes only when a scene lets them stand somewhere, and goes when the map is left.

map_changes: the first row of a map that is there gives its songs instead of the table maps, each where it is not -2, and says whether battles come by chance (`peace` 1: none).

WHEN A SCENE BEGINS (`begins`), the first of the table that is there and whose mark `once` is not set yet; that mark is set as it begins. After every step of the game in which no
scene ran and the party stands still and no picture changes, in this order:
 4  the countdown has run out: on any map when `map` is empty, else on this one. The countdown is taken away first;
 0  one has come to the map since the last time this was asked, also as a new game begins. A saved game that is loaded comes to no map;
 1  this step ended on one of its squares (x, y, wide, high) and took no way. Neither a fight nor a battle by chance comes then;
and when the player asks (Enter, A):
 3  the one who would answer is `person`: instead of what they say. They have turned round to the party, and stay so;
 2  nobody and no chest answers, and the party stands on one of its squares or before one: before fights and ways.

WHAT HAPPENS. A scene is its rows of scene_steps in their order. In every step of the game first the countdown goes on, then the scene does what it can until it has to wait, then
everybody moves. While a scene runs the player steers nobody, no way is taken, nobody walks about by themselves (who is on the way to a square arrives there, and rests for their
whole `pause` afterwards), and walls, people and chests stop nobody who is sent.
 say     the lines `says`, one after the other; the scene goes on in the step after the last
 walk    `who` goes to x, y: first across, then up or down, b 1: the other way round; a steps of the game a square, 0: 6 (the party always 6). `waits` 1: the scene waits until they are there
 look    `who` looks a (0 up, 1 down, 2 left, 3 right), standing
 stand   `who` stands on x, y looking a, whether they were there or not
 leave   `who` is gone, until the map is left
 all     waits until everybody who was sent has arrived
 wait    a steps of the game
 story   the story number is a
 mark    the mark a is set, b 1: taken away
 clock   a seconds are left, 0: no countdown
 go      the party comes to the map a, on x, y looking b, as through a door; the scene goes on in the middle of the dark. Its people stand there as the story has them
 battle  the battle a; the scene goes on after it, won or fled. b: its song instead of the map's, -1 that of the map, -2 none of its own
 join    the character a comes into the party, on the first free place of those who fight; part: leaves it
 song    a is heard over the map's song, -1: the map's again
 sound   the sound a of the table effects; b 1: again and again until another b 1 or a scene's sound -1 ends it
 shake   the picture trembles by b dots for a steps
 flash   the picture is covered with the colour b (0xRRGGBB), which goes away in a steps
 fade    b 1: the picture goes dark in a steps, b 0: it comes back. It stays dark until told
 view    the middle of the picture moves in a steps to x, y; a -1: follows the party again
 give    b of the number a in the bag; stone: a new stone of the kind a; heal: a as people.heals
 over    the game is over
shake, flash, fade and view go on beside the scene, with `waits` 1 it waits a steps. `who`: -1 whoever leads the party, else a row of people of the map the scene is on.
A walk is a line of free or closed squares inside the map; it never goes over the seam of a map that goes round. The squares of a scene count on every level of a map; the party comes by `go` to level 0,
and who is sent takes the lifts they step on.

THE COUNTDOWN counts 30 steps of the game for a second. It goes on while somebody speaks, in battles and in the menu, as the game's own does (VII, 800115D4: the routine that counts the time
played, stops for nothing but a battle's own pause; MEDIUM: read, not run). A battle or the menu in which it runs out is left. In this reference what is said takes no time and a battle none."""

BEGINS = {0: 'as one comes to the map', 1: 'by a step onto its squares', 2: 'asked for on its squares', 3: 'asked of somebody', 4: 'when the countdown has run out'}
DOES = ('say', 'walk', 'look', 'stand', 'leave', 'all', 'wait', 'story', 'mark', 'clock', 'go', 'battle', 'join', 'part', 'song', 'sound', 'shake', 'flash', 'fade', 'view', 'give', 'stone', 'heal', 'over')
#: those that are only asked of the window, or of the rules
ASKED = ('battle', 'join', 'part', 'song', 'sound', 'shake', 'flash', 'fade', 'view', 'give', 'stone', 'heal', 'over')
LASTS = ('shake', 'flash', 'fade', 'view')
WHEN = P.WHEN
SCENES = {'map': 'ref:maps', 'begins': 'u8', 'x': 'i16', 'y': 'i16', 'wide': 'u16', 'high': 'u16', 'person': 'ref:people', **{k: 'i32' for k in WHEN}, 'once': 'i32'}
STEPS = {'scene': 'ref:scenes', 'does': 'text', 'who': 'i32', 'x': 'i16', 'y': 'i16', 'a': 'i32', 'b': 'i32', 'waits': 'u8', 'says': 'list:ref:talk'}
CHANGES = {'map': 'ref:maps', **{k: 'i32' for k in WHEN}, 'song': 'i32', 'battle_song': 'i32', 'won_song': 'i32', 'lost_song': 'i32', 'peace': 'u8'}
SECOND = 30


class Stage(P.Town):
    """A module's maps with everybody on them, its story and its scenes, a step of the game at a time."""
    def __init__(self, folder):
        self.story = 0; self.set = set(); self.clock = -1; self.play = None; self.at_ = 0; self.rest = 0; self.sent = {}; self.log = []; self.fresh = True; self.over = False; self.gone = set(); self.scenes = []; self.acts = collections.defaultdict(list)
        self.changes = []; super().__init__(folder); m = json.load(open(os.path.join(folder, 'module.json'), encoding='utf-8'))
        def table(name):
            if name not in m['tables']: return []
            with open(os.path.join(folder, m['tables'][name]), encoding='utf-8') as f: return json.load(f)['rows']
        self.scenes = [{**r, 'row': i} for i, r in enumerate(table('scenes'))]; self.changes = table('map_changes')
        for r in table('scene_steps'): self.acts[r['scene']].append(r)
        self.come(); self.triggers(False)

    # -- the story --------------------------------------------------------------------------------------------------
    def change(self, row): return next((c for c in self.changes if c['map'] == row and self.holds(c)), None)
    def come(self): super().come(); self.gone = set(); self.fresh = True

    def refresh(self):
        """After a scene: who the story takes away goes, who it brings stands at their place."""
        self.here = [p for p in self.here if not p.r['there'] or self.holds(p.r)]; there = {p.r['row'] for p in self.here}; land = self.land(self.row)
        for r in self.people:
            if r['there'] and r['map'] == self.row and r['row'] not in there | self.gone and self.holds(r) and land.inside(r['x'], r['y']): self.add(r)

    def add(self, r):
        p = P.Somebody(r, None, self.land(self.row)); p.wait = r['pause']; self.here.append(p); self.here.sort(key=lambda q: q.r['row']); return p

    # -- when one begins ----------------------------------------------------------------------------------------------
    def begin_scene(self, s):
        if s['once'] >= 0: self.set.add(s['once'])
        self.play, self.at_, self.rest, self.sent = s, 0, 0, {}; self.log.append('scene %d' % s['row'])

    def first(self, begins, *more):
        return next((s for s in self.scenes if s['begins'] == begins and (s['map'] == self.row or begins == 4 and s['map'] is None) and (s['once'] < 0 or s['once'] not in self.set) and self.holds(s) and all(f(s) for f in more)), None)

    @staticmethod
    def covers(*squares): return lambda s: any(s['x'] <= x < s['x'] + s['wide'] and s['y'] <= y < s['y'] + s['high'] for x, y in squares)

    def triggers(self, arrived):
        if self.play or self.over or self.walking or self.dark: return
        if self.clock == 0:
            self.clock = -1; s = self.first(4)
            if s: self.begin_scene(s); return
        if self.fresh:
            self.fresh = False; s = self.first(0)
            if s: self.begin_scene(s); return
        if arrived:
            s = self.first(1, self.covers((self.x, self.y)))
            if s: self.begin_scene(s)

    # -- a step of the game -------------------------------------------------------------------------------------------
    def tick(self, held):
        self.log = []
        if self.over: return
        if self.clock > 0: self.clock -= 1
        if self.play: self.act()
        if self.over: return
        if self.play: self.staged(); return
        before, arrivals = (self.x, self.y), self.arrivals; walked = self.walking == P.WALK - 1
        self.step_of_the_game(held); self.triggers(walked and not self.dark and self.arrivals == arrivals and before != (self.x, self.y))

    def stands(self, row, x, y, level):
        return self.wary and row == self.row and (any(p.r['solid'] and not p.r['moves'] and (p.x, p.y, p.level) == (x, y, level) for p in self.here) or any(c['solid'] and (c['x'], c['y'], self.land(row).on(c['level'])) == (x, y, level) for c in self.boxes))

    def somebody(self, row): return next((p for p in self.here if p.r['row'] == row), None)

    def where(self, who):
        """(x, y, whether they are on the way) of the leader or somebody; None for one who is not there."""
        if who < 0: return self.x, self.y, bool(self.walking)
        p = self.somebody(who); return (p.x, p.y, p.walking) if p else None

    def act(self):
        if self.rest: self.rest -= 1
        if self.rest: return
        if 1 <= self.dark <= P.DARK // 2: return
        for who in [w for w, t in self.sent.items() if (self.where(w) or (*t[:2], False)) == (*t[:2], False)]: del self.sent[who]
        steps = self.acts[self.play['row']]
        if self.at_ and steps[self.at_ - 1]['does'] == 'walk' and steps[self.at_ - 1]['waits'] and steps[self.at_ - 1]['who'] in self.sent: return
        while self.at_ < len(steps):
            s = steps[self.at_]; does, who, a, b = s['does'], s['who'], s['a'], s['b']
            if does == 'all' and self.sent: return
            self.at_ += 1
            if does == 'say': self.log.append('say ' + ','.join(map(str, s['says']))); return
            if does == 'walk':
                if self.where(who) is None or self.where(who) == (s['x'], s['y'], False): continue
                self.sent[who] = s['x'], s['y'], b, a or P.WALK
                if s['waits']: return
            elif does == 'look':
                if who < 0: self.facing = self.facing if self.walking else a
                elif self.somebody(who) and not self.somebody(who).walking: self.somebody(who).facing = a
            elif does == 'stand':
                self.sent.pop(who, None)
                if who < 0: self.x, self.y, self.facing, self.walking = s['x'], s['y'], a, 0
                else: p = self.somebody(who) or self.add(self.people[who]); p.x, p.y, p.facing, p.walking, p.elapsed = s['x'], s['y'], a, False, 0; self.gone.discard(who)
            elif does == 'leave': self.sent.pop(who, None); self.here = [p for p in self.here if p.r['row'] != who]; self.gone.add(who)
            elif does == 'wait':
                self.rest = a
                if a: return
            elif does == 'story': self.story = a
            elif does == 'mark': (self.set.discard if b else self.set.add)(a)
            elif does == 'clock': self.clock = a * SECOND if a else -1
            elif does == 'go': self.sent = {}; self.walking = 0; self.next = (a, s['x'], s['y'], b, self.behind, 0); self.dark = 1; return
            elif does in ASKED:
                self.log.append(' '.join(map(str, (does, a, b, *((s['x'], s['y']) if does == 'view' else ())))))
                if does == 'over': self.over = True; self.play = None; return
                if does == 'battle': return
                if does in LASTS and s['waits'] and a > 0: self.rest = a; return
        if self.sent: return                                   # whoever was sent arrives before the scene is over
        self.play = None; self.refresh()

    @staticmethod
    def way(x, y, to):
        across = 2 if to[0] < x else 3 if to[0] > x else None; along = 0 if to[1] < y else 1 if to[1] > y else None
        return (along if along is not None else across) if to[2] else across if across is not None else along

    def staged(self):
        """Everybody moves as the scene has sent them."""
        if self.dark:
            if self.dark == P.DARK // 2: self.row, self.x, self.y, self.facing, self.behind, self.level = self.next; self.arrivals += 1; self.walking = 0; self.blocked = False; self.come()
            self.dark = (self.dark + 1) % (P.DARK + 1); return
        self.blocked = False; land = self.land(self.row)
        if self.walking: self.walking += 1
        elif -1 in self.sent:
            d = self.way(self.x, self.y, self.sent[-1])
            if d is not None: self.facing = d; self.walking = 1
        if self.walking == P.WALK: self.x, self.y = land.next(self.x, self.y, self.facing, self.level); self.level = land.lifted(self.x, self.y, self.level); self.walking = 0
        for p in self.here:
            to = self.sent.get(p.r['row'])
            if to and not p.walking:
                d = self.way(p.x, p.y, to)
                if d is not None: p.facing = d; p.walking = True; p.elapsed = 0
            if p.walking:
                p.elapsed += 1
                if p.elapsed >= (to[3] if to else p.r['pace']): p.x, p.y = p.to(); p.level = land.lifted(p.x, p.y, p.level); p.walking = False; p.elapsed = 0; p.wait = p.r['pause']

    # -- the player asks ------------------------------------------------------------------------------------------------
    def speaks(self, p): return bool(p.r['says']) or self.first(3, lambda s: s['person'] == p.r['row']) is not None

    def ask(self):
        self.log = []
        if self.play or self.over: return -1
        who = super().ask()
        if who >= 0:
            s = self.first(3, lambda s: s['person'] == who)
            if s: self.turned = None; self.begin_scene(s)
        return who

    def asked(self, i, j):
        s = self.first(2, self.covers((self.x, self.y), (i, j)))
        if s: self.begin_scene(s)
        return s is not None

    def state(self): mine = super().state(); return (*mine[:8], self.story, self.clock, self.play['row'] if self.play else -1, self.at_ if self.play else 0, len(self.set), zlib.crc32(' '.join(map(str, sorted(self.set))).encode()), zlib.crc32(';'.join(self.log).encode()), *mine[8:])


def route(stage, many, seed=1):
    """A walk that sets scenes off and else goes where P.route would go: [(what is held or 4 for a question, 5 for nothing; who answered; the state after it)]."""
    dice = random.Random(seed); used = collections.Counter(); out = []; plan = []; tries = stopped = 0

    def tick(held): stage.tick(held); out.append((5 if held is None else held, -1, *stage.state()))
    def ask(): heard = stage.ask(); out.append((4, heard, *stage.state()))
    while len(out) < many and not stage.over:
        if stage.play or stage.dark or stage.walking: tick(dice.choice((None, stage.facing, dice.randrange(4)))); plan = []; continue
        if not plan:
            seen, ways = stage.around((stage.row, stage.x, stage.y, stage.facing, stage.behind, stage.level)); land = stage.land(stage.row); goals = [(used['way', n], stage.far(seen, p), ('way', n), p, d) for n, (p, d) in ways.items()]
            for p in stage.here + stage.boxes:
                x, y, on, row = (p.x, p.y, p.level, ('one', p.r['row'])) if isinstance(p, P.Somebody) else (p['x'], p['y'], land.on(p['level']), ('chest', p['row']))
                near = [((*land.next(x, y, d ^ 1, on), on), d) for d in range(4) if (*land.next(x, y, d ^ 1, on), on) in seen]
                if near: q, d = min(near, key=lambda c: stage.far(seen, c[0])); goals.append((used[row], stage.far(seen, q), row, q, 'a%d' % d))
            for s in stage.scenes:
                if s['begins'] in (1, 2) and s['map'] == stage.row and stage.holds(s) and s['once'] not in stage.set:
                    q = next((q for q in seen if stage.covers(q[:2])(s)), None)
                    if q: goals.append((used['scene', s['row']] - 1, stage.far(seen, q), ('scene', s['row']), q, 'a' if s['begins'] == 2 else None))
            if not goals: tick(dice.randrange(4)); continue
            _n, _far, row, p, d = min(goals, key=lambda g: g[:3]); used[row] += 1; path = []
            while seen[p]: p, by = seen[p]; path.append(by)
            plan = [*reversed(path), *([d] if d is not None else [])]; tries = 0
            if not plan: tick(None); continue
        by = plan[0]
        if isinstance(by, str):
            if by != 'a': tick(int(by[1]))
            while stage.walking and not stage.play: tick(None)
            if not stage.dark and not stage.play: ask()
            plan = []; continue
        before = stage.x, stage.y, stage.row; tick(by)
        while (stage.walking or stage.dark) and not stage.play and len(out) < many: tick(by if stage.walking else None)
        if (stage.x, stage.y, stage.row) == before:
            tries += 1
            for _ in range(dice.randrange(12)):
                if not stage.play: tick(None)
            if tries > 3: plan = []; stopped += 1; stage.wary = stopped > 99
        else: plan.pop(0)
        if stage.row != before[2]: plan = []
    return out[:many]


def words(stage):
    """The scenes in words."""
    out = []; name = lambda i: 'any map' if i is None else stage.maps[i]['map']
    for s in stage.scenes:
        when = ['story %d' % s['from'] + (' to %d' % (s['before'] - 1) if s['before'] >= 0 else ' on')] if s['from'] or s['before'] >= 0 else []
        when += ['mark %d' % s['needs']] * (s['needs'] >= 0) + ['without mark %d' % s['without']] * (s['without'] >= 0) + ['once (%d)' % s['once']] * (s['once'] >= 0)
        out.append('%d  %s, %s%s%s' % (s['row'], name(s['map']), BEGINS[s['begins']], ' %d,%d %dx%d' % (s['x'], s['y'], s['wide'], s['high']) if s['begins'] in (1, 2) else ' (%d)' % s['person'] if s['begins'] == 3 else '', '; ' + ', '.join(when) if when else ''))
        for r in stage.acts[s['row']]:
            who = 'the party' if r['who'] < 0 else 'person %d' % r['who']
            if r['does'] == 'say': out += ['      %s%s' % ((stage.talk[n]['speaker'] + ': ') if stage.talk[n]['speaker'] else '', stage.talk[n]['text']) for n in r['says']]
            else: out.append('    %-7s %s' % (r['does'], ' '.join(map(str, ([who] if r['does'] in ('walk', 'look', 'stand', 'leave') else []) + ['%d,%d' % (r['x'], r['y'])] * (r['does'] in ('walk', 'stand', 'go', 'view')) + ([r['a'], r['b']] if r['does'] not in ('leave', 'all') else []) + ['and waits'] * r['waits']))))
    return out


def check(tables, lands, need):
    """The tables scenes, scene_steps and map_changes, and the columns of WHEN elsewhere; `need(true, sentence)` refuses. `lands`: {row of maps: (wide, high)}."""
    for of in ('people', 'exits', 'fights'):
        for c in WHEN if of != 'fights' else ('from', 'before'):
            if of in tables and c in tables[of]['kinds']: need(tables[of]['kinds'][c][0] in ('u8', 'i8', 'u16', 'i16', 'u32', 'i32'), f'{of}.{c} is a number')
    for name, columns in (('scenes', SCENES), ('scene_steps', STEPS), ('map_changes', CHANGES)):
        if name in tables:
            for c in columns: need(c in tables[name]['kinds'], f'{name} has no column {c}')
    if ('scenes' in tables) != ('scene_steps' in tables): need(False, 'scenes and scene_steps come together')
    if 'scenes' not in tables: return
    scenes = tables['scenes']['rows']; people = tables['people']['rows'] if 'people' in tables else []; last = 0; where = {i: s['map'] for i, s in enumerate(scenes)}
    for n, s in enumerate(scenes):
        need(s['begins'] in BEGINS, f'scenes row {n}: begins is 0 to 4'); need(s['begins'] == 4 or s['map'] is not None, f'scenes row {n} has no map')
        need(s['begins'] != 3 or s['person'] is not None and people[s['person']]['map'] == s['map'], f'scenes row {n}: its person stands on another map, or there is none')
        for c in ('once', 'needs', 'without'): need(-1 <= s[c] <= 65535, f'scenes row {n}: {c} is a mark, 0 to 65535, or -1')
        if s['begins'] in (1, 2): w, h = lands.get(s['map'], (0, 0)); need(s['wide'] > 0 and s['high'] > 0 and 0 <= s['x'] and 0 <= s['y'] and s['x'] + s['wide'] <= w and s['y'] + s['high'] <= h, f'scenes row {n}: its squares lie beside the map')
    for n, r in enumerate(tables['scene_steps']['rows']):
        does = r['does']; here = where[r['scene']]; w, h = lands.get(here, (4096, 4096)); inside = 0 <= r['x'] < w and 0 <= r['y'] < h; say = lambda what: f'scene_steps row {n} ({does}): {what}'
        need(r['scene'] >= last, say('the steps of a scene stand together, the scenes in their order')); last = r['scene']; need(does in DOES, say('nobody knows what that is')); need(r['waits'] in (0, 1), say('waits is 0 or 1'))
        if does in ('walk', 'look', 'stand', 'leave'):
            need(-1 <= r['who'] < len(people), say('who is nobody')); need(r['who'] < 0 or here is None or people[r['who']]['map'] == here, say('they belong to another map')); need(does != 'leave' or r['who'] >= 0, say('the party cannot leave'))
        if does in ('walk', 'stand', 'view'): need(inside or does == 'view' and r['a'] < 0, say('the square lies beside the map'))
        if does == 'walk': need(0 <= r['a'] <= 255 and r['b'] in (0, 1), say('a is 0 to 255 steps a square, b is 0 or 1'))
        if does == 'look' or does == 'stand': need(0 <= r['a'] <= 3, say('a is a direction, 0 to 3'))
        if does in ('wait', *LASTS): need((0 if does != 'view' else -1) <= r['a'] <= 65535, say('a is a number of steps'))
        if does == 'mark': need(0 <= r['a'] <= 65535 and r['b'] in (0, 1), say('a is a mark, b is 0 or 1'))
        if does == 'story': need(0 <= r['a'] <= 65535, say('a is 0 to 65535'))
        if does == 'clock': need(0 <= r['a'] <= 359999, say('a is a number of seconds, below a hundred hours'))
        if does == 'go':
            need(r['a'] in lands and 0 <= r['b'] <= 3, say('a is a row of maps whose map is here, b a direction')); w, h = lands[r['a']]; need(0 <= r['x'] < w and 0 <= r['y'] < h, say('the square lies beside the map')); where[r['scene']] = r['a']
        if does == 'battle': need('battles' in tables and 0 <= r['a'] < len(tables['battles']['rows']), say('there is no such battle'))
        if does == 'sound': need(r['a'] < 0 or 'effects' in tables and r['a'] < len(tables['effects']['rows']), say('there is no such sound'))
        if does in ('join', 'part'): need(0 <= r['a'] < len(tables['characters']['rows']), say('there is no such character'))
        if does == 'give': need('bag' in tables and r['a'] >= 0 and 0 < r['b'] <= 65535, say('a is a number of the bag, b how many'))
        if does == 'say': need(bool(r['says']), say('nothing is said'))


def of_recipe(book, source, said, talk, numbers=None):
    """For builders: the tables `scenes`, `scene_steps` and `map_changes` of a recipe whose scenes are told anew. `scenes`: map (a name), begins (come, step, ask, person, clock), at (x, y, wide, high), person (the `name` of somebody of the recipe's
    people), from, before, needs, without, once, and `steps`: a list of short lists, [does, ...]: ["say", n, ...] texts by number in the scene's `field` (or {"field", "texts"}, or {"own": words}), ["walk", who, x, y, {"pace", "first": "up", "goes": 1}],
    ["stand", who, x, y, facing], ["look", who, facing], ["leave", who], ["go", map, x, y, facing], [does, a, b] for the rest, a last {"waits": 1} where it matters. who: "party" or a name. `said(lines)` gives the pages; `numbers(does, what)` a number for
    a name (join, part, battle, give, stone), None: as it is."""
    row = {m['name']: i for i, m in enumerate(book['maps'])}; facings = 'up', 'down', 'left', 'right'; people = {}; n = 0
    for p in book.get('people', []): people.setdefault(p.get('name'), n); n += len(p['at'])
    begins = {'come': 0, 'step': 1, 'ask': 2, 'person': 3, 'clock': 4}; S, A, C = [], [], []; whose = lambda w: -1 if w == 'party' else people[w]
    for s in book.get('scenes', []):
        x, y, wide, high = s.get('at', (0, 0, 0, 0)); S.append({'map': row[s['map']] if s.get('map') else None, 'begins': begins[s['begins']], 'x': x, 'y': y, 'wide': wide, 'high': high, 'person': people[s['person']] if s.get('person') else None, **{k: s.get(k, v) for k, v in WHEN.items()}, 'once': s.get('once', -1)})
        for step in s['steps']:
            does, *rest = step; more = rest.pop() if rest and isinstance(rest[-1], dict) and does != 'say' else {}; r = {'scene': len(S) - 1, 'does': does, 'who': -1, 'x': 0, 'y': 0, 'a': 0, 'b': 0, 'waits': more.get('waits', 0), 'says': []}
            if does == 'say':
                for one in rest: r['says'] += talk.of([(one.get('speaker', ''), one['own'])] if isinstance(one, dict) and 'own' in one else said(one if isinstance(one, dict) else {'field': s['field'], 'texts': [one]}))
            elif does == 'walk': r.update(who=whose(rest[0]), x=rest[1], y=rest[2], a=more.get('pace', 0), b=int(more.get('first') == 'up'), waits=1 - more.get('goes', 0))
            elif does == 'stand': r.update(who=whose(rest[0]), x=rest[1], y=rest[2], a=facings.index(rest[3]))
            elif does == 'look': r.update(who=whose(rest[0]), a=facings.index(rest[1]))
            elif does == 'leave': r.update(who=whose(rest[0]))
            elif does == 'go': r.update(a=row[rest[0]], x=rest[1], y=rest[2], b=facings.index(rest[3]))
            elif does == 'view': r.update(**(dict(zip(('x', 'y', 'a'), rest)) if len(rest) == 3 else {'a': -1}))
            elif does != 'all':
                if rest and isinstance(rest[0], str): rest[0] = int(rest[0], 16) if does == 'flash' else numbers(does, rest[0])
                if does == 'flash': rest = rest[::-1]
                r.update(zip(('a', 'b'), rest))
                if does == 'battle' and len(rest) < 2: r['b'] = -1
            A.append(r)
    for c in book.get('map_changes', []): C += [{'map': row[m], **{k: c.get(k, v) for k, v in WHEN.items()}, **{k: c.get(k, -2) for k in ('song', 'battle_song', 'won_song', 'lost_song')}, 'peace': c.get('peace', 0)} for m in ([c['map']] if isinstance(c['map'], str) else c['map'])]
    make = lambda name, columns, rows: {'table': name, 'source': dict(source, **{'from': "the scenes of the game told anew for these maps (the recipe); every line by its number in the game's own texts"}), 'columns': dict(columns), 'rows': rows}
    return {**({'scenes': make('scenes', SCENES, S), 'scene_steps': make('scene_steps', STEPS, A)} if S else {}), **({'map_changes': make('map_changes', CHANGES, C)} if C else {})}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('module', nargs='?'); ap.add_argument('--route', type=int, metavar='STEPS'); ap.add_argument('--out', metavar='FILE'); ap.add_argument('--rule', action='store_true')
    a = ap.parse_args()
    if a.rule: print(RULE); return 0
    if not a.module: ap.error('the folder of a module is needed')
    stage = Stage(a.module)
    if not a.route: print('\n'.join(words(stage)) or 'no scenes'); return 0
    text = ''.join(' '.join(map(str, s)) + '\n' for s in route(stage, a.route))
    if a.out:
        with open(a.out, 'w', encoding='ascii', newline='\n') as f: f.write(text)
    else: sys.stdout.write(text)
    return 0


if __name__ == '__main__': sys.exit(main())
