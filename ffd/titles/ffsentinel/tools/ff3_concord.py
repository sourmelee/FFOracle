#!/usr/bin/env python3
"""Final Fantasy III: one concordance of its versions. Which monster, item, spell, job, battle, shop, map, chest, song and event of one is which of another.

  python3 -B tools/ff3_concord.py --root ROOT --check              # rebuild every pair from the owner's files and compare with data/ff3_concord.json
  python3 -B tools/ff3_concord.py --root ROOT --build              # write the file again (versions whose files are missing keep their stored pairs)
  python3 -B tools/ff3_concord.py --summary                        # the stored pairs: how many, how proven
  python3 -B tools/ff3_concord.py --of monsters 20                 # one number of the lead version in every other version
  python3 -B tools/ff3_concord.py --root ROOT --place t01          # the maps of one place of the remake beside the Famicom's, with what tells them

ROOT holds `Analysis/ff3/` with the folders nes, nds, psp as the owner keeps them; single files: --nes --english --nds --psp. The lead version is the
Japanese Famicom cartridge. The file has the form of data/ff4_concord.json (tools/ff4_concord.py reads it) and holds numbers only.

The fan translation is the cartridge with other letters and texts: same numbers. The 3D remake (DS, and the PSP disc that holds the DS game's data) is
another game on the same story: its monsters, things, spells and jobs have partners by name (data/ff3_editions.json, tools/ff3_editions.py); what is
new here are the battles, the shops, the maps one by one, the chests one by one, the songs, and the scenes that do the same. A map of the remake is told by what it holds (chests,
shops, what people give, whom one fights there) and by its doors. Evidence: docs/games/ff3-concord.md. Read-only; standard library only.
"""
import argparse, collections, glob, json, os, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import ff4_concord as base

DATA = os.path.join(HERE, '..', 'data', 'ff3_concord.json')
LEAD = 'nes-japan'
EDITIONS = {'nes-japan': ('Famicom, Japan', 'nes', ('nes/*Japan*.nes',)),
            'nes-english': ('Famicom, the fan translation of 1997 (the file itself, or its patch laid over the Japanese cartridge)', 'english', ('nes/*T-Eng*.nes', 'nes/*.zip', 'nes/*.ips')),
            'nds-usa': ('DS, USA (the 3D remake)', 'nds', ('nds/*.nds',)),
            'psp-usa': ('PSP, USA (the 3D remake; the disc holds the data of the DS game)', 'psp', ('psp/*.chd',))}
KINDS = ('monsters', 'items', 'magic', 'jobs', 'formations', 'shops', 'maps', 'chests', 'songs', 'events')
#: kind: the tables of data/ff3_nes.json that hold it on the cartridge, side by side
TABLES = {'monsters': ('monsters', 'gil', 'exp_rows', 'capacity'), 'jobs': ('jobs', 'job_battle', 'job_commands'), 'formations': ('formations',), 'chests': ('chest_items',)}
SHOP_KIND = {7: 0, 8: 1, 9: 3, 10: 2}                         # title of a Famicom shop -> kind of a row of the remake's .shp
EVENT = 1000                                                  # a row of the remake's event_monster_party_table is told this much higher
SONGS = 65


def load():
    with open(DATA, encoding='utf-8') as f: return json.load(f)


class Concord(base.Concord):
    """`to`, `back` and `across` as in tools/ff4_concord.py, over data/ff3_concord.json."""
    def __init__(self, data=None): self.d = data or load(); self._files = {}

    def to(self, kind, number, edition): return [number] if edition == LEAD else super().to(kind, number, edition)
    def back(self, kind, number, edition): return number if edition == LEAD else super().back(kind, number, edition)

    def across(self, kind, number, edition=LEAD):
        lead = self.back(kind, number, edition)
        return {} if lead is None else {e: self.to(kind, lead, e) for e in [LEAD] + sorted(self.d['kinds'][kind]['editions'])}


# ---------------------------------------------------------------- the two games as things that can be laid beside each other

class Lead:
    """The Famicom game. Numbers of monsters and things are told as the remake's (data/ff3_editions.json) so that both sides say the same."""
    def __init__(self, path, E):
        import ff3_nes, ff3_nes_media
        self.E = E; self.rom = path if isinstance(path, ff3_nes.Rom) else ff3_nes.Rom(path); self.maps = ff3_nes_media.Maps(self.rom); self.s = ff3_nes.Scripts(self.rom)
        self.place = {m: c for c, ms in E.PLACES.items() for m in ms}; self.olds = sorted(self.place)
        self.layout = {m: self.maps.layout_number(m >> 8, m & 255) for m in self.olds}
        self._reached = {m: self.maps.reached(m >> 8, m & 255) for m in self.olds}; self.found = self.maps.found()

    def thing(self, v): return self.E.partner(self.E.THING, v)
    def monsters(self, f):
        """The kinds of monsters of formation ``f`` (0 to 511), as numbers of the remake; None for one without a partner."""
        r = self.rom; return [self.E.partner(self.E.MONSTER, m) for m in r.row('groups', r.row('formations', f)['group'])['monsters'] if m != 255]

    def counts(self, f):
        """[(least, most)] for the kinds of formation ``f``."""
        r = self.rom; w = r.row('formations', f); ms = r.row('groups', w['group'])['monsters']
        return [(v >> 4, v & 15) for m, v in zip(ms, r.row('numbers', w['numbers'] & 63)['of_each']) if m != 255]

    def scenes(self, m):
        """The scenes that the people and the squares of a map can start."""
        G, k = m >> 8, m & 255; out = set()
        for who, *_ in self.maps.people(G, k):
            if 0xE3 <= who < 0xFC and self.s.shop(G, who): continue
            rec = self.s.person(G, who)
            if rec: out |= {c[2] for c in rec[0]}
        for mark in self.maps.marks(G, k):
            if mark[3] == 'event': out |= {c[2] for c in self.s.event(mark[4]) or []}
        return out

    def commands(self, m):
        for s in sorted(self.scenes(m)):
            for c, v in self.s.scene(s)[0] or []: yield c, v

    def links(self, m):
        """The maps one gets to from a map: by doors and ways reached on foot, and by scenes (command FA)."""
        G = m >> 8
        return {256 * G + k[4] for k in self._reached[m][1] if k[3] in ('door', 'locked door', 'way')} | {256 * G + v for c, v in self.commands(m) if c == 0xFA}

    def boxes(self, m):
        """[(chest, 256 higher in the second group; what: a thing of the remake or 'N gil'; the formation that guards it or None)] one can stand beside."""
        G, k = m >> 8, m & 255; near = {x[:2] for x in self._reached[m][1]}
        return [(256 * G + chest, '%d gil' % value if kind == 'gil' else self.thing(value), battle) for x, y, _w, chest, kind, value, battle in self.maps.holds(G, k) if (x, y) in near]

    def shops(self, m):
        """[(shop: the person, 256 higher in the second group; kind as the remake counts; goods as the remake's numbers)] kept on a map."""
        G, k = m >> 8, m & 255; out = []
        for who, *_ in self.maps.people(G, k):
            s = self.s.shop(G, who) if 0xE3 <= who < 0xFC else None
            if s: out.append((256 * G + who, SHOP_KIND[s[0]], frozenset(self.thing(x) for x in s[1]) - {None}))
        return out

    def meets(self, m):
        """The formations met by chance on a map."""
        r = self.rom
        return [256 * (m >> 8) + f for f in r.row('encounters', r.row('map_rows', m)['encounters'])['formations']] if r.row('map_rates', m)['of_256'] else []

    def song(self, m):
        v = self.maps.header(m >> 8, m & 255)['song']; return v if v < SONGS else None


class There:
    """The remake: ff3_nds_maps.Maps or ff3_psp.Maps."""
    def __init__(self, maps, E):
        self.E = E; self.maps = maps; self.game = maps.game; self.news = [n for n in maps.names() if n[:3] in E.PLACES]
        self.random = {x['number']: [(x['monster_%d' % k], x['least_%d' % k], x['count_below_%d' % k]) for k in (1, 2, 3, 4) if x['monster_%d' % k] >= 0] for x in self.game.table('monster_party_table')}
        self.event = {x['number']: [(x['monster_%d' % k], x['least_%d' % k], x['count_below_%d' % k]) for k in (1, 2, 3, 4) if x['monster_%d' % k] >= 0] for x in self.game.table('event_monster_party_table')}
        self.rows = self.game.shops(); self._ops = collections.defaultdict(list)
        for name, op, _p, words in maps.every('shop', 'give', 'battle', 'chest', 'chest_gil', 'song', 'song_play', 'song_load'): self._ops[name].append((maps.ops[op]['name'], words))

    def party(self, n):
        """The kinds of monsters of a battle: a row of monster_party_table, or EVENT higher of event_monster_party_table."""
        return [m for m, _l, _b in (self.event.get(n - EVENT, []) if n >= EVENT else self.random.get(n, []))]

    def links(self, n):
        q = self.maps.parameters(n); return {x['to'].split('#')[0] for x in q['exits']} if q else set()

    def boxes(self, n):
        """[(flag of bank 1; what: a thing or 'N gil'; the battle that guards it, EVENT higher, or None)]"""
        return [(w[3], '%d gil' % w[1] if op == 'chest_gil' else w[1], EVENT + w[4] if w[4] else None) for op, w in self._ops[n] if op in ('chest', 'chest_gil')]

    def shops(self, n):
        """[(shop: 'tNN.shp' and its row, as 't01:2'; kind; goods)] opened on a map."""
        f = n[:3] + '.shp'; rows = self.rows.get(f, [])
        return [('%s:%d' % (n[:3], w[0]), rows[w[0]][0], frozenset(rows[w[0]][1])) for op, w in self._ops[n] if op == 'shop' and w[0] < len(rows)]

    def gives(self, n): return [w[0] for op, w in self._ops[n] if op == 'give']
    def fights(self, n): return [EVENT + w[0] for op, w in self._ops[n] if op == 'battle']

    def meets(self, n):
        """The battles met by chance on a map: the zones its ground names, and its rare battle."""
        ground, rare, q = self.maps.ground(n), self.maps.rare(n), self.maps.parameters(n)
        zones = {ground.says(ground.kinds[k])['battles'] for k in {f[1] for f in ground.faces}} - {None} if ground else set()
        return sorted({b for z in zones for b in q['battles'][z - 1] if b > 0} | ({rare[0]} if rare and rare[0] > 0 else set())) if q else []

    def song(self, n):
        q = self.maps.parameters(n); return q['song'] if q and q['song'] >= 0 else None


# ---------------------------------------------------------------- pairs

def shops(L, T):
    """{shop of the remake: [shops of the Famicom, the surest first]} and how many goods they share. A Famicom shop is a person, and the same person
    keeps shop in several towns; a shop of the remake is a row of its place's file. Within a place: the same kind, the most goods in common."""
    mine = collections.defaultdict(dict)
    for m in L.olds:
        for shop, kind, goods in L.shops(m): mine[L.place[m]][shop] = (kind, goods)
    out, shared = {}, {}
    for n in T.news:
        for shop, kind, goods in T.shops(n):
            best = sorted(((len(goods & g), -len(goods ^ g), -s) for s, (k, g) in mine[n[:3]].items() if k == kind), reverse=True)
            best = [b for b in best if b[0]]
            if best and (len(best) == 1 or best[0][:2] > best[1][:2]): out[shop] = [-best[0][2]]; shared[shop] = (best[0][0], len(goods))
    return out, shared


def formations(L, T, places):
    """([the remake's battle for each of the 512 formations, or None], {formation: how}). The same kinds of monsters: the only such battle of the remake,
    else the one met in the same place in the same way (by chance, or in a scene); `likely`: no battle has the same kinds, and the one of the same
    place that shares half of the kinds or more, or all the kinds of one side, is named."""
    there = {n: frozenset(m for m, _l, _b in v) for n, v in T.random.items() if v} | {EVENT + n: frozenset(m for m, _l, _b in v) for n, v in T.event.items() if v}
    by_set = collections.defaultdict(list)
    for n, s in there.items(): by_set[s].append(n)
    use_old, use_new = collections.defaultdict(set), collections.defaultdict(set)
    for m in L.olds:
        for f in L.meets(m): use_old[f].add((L.place[m], 0))
        for c, v in L.commands(m):
            if c == 0xF7: use_old[256 * (m >> 8) + v].add((L.place[m], 1))
        for _c, _w, battle in L.boxes(m):
            if battle is not None: use_old[battle].add((L.place[m], 1))
    for n in T.news:
        for b in T.meets(n): use_new[b].add((n[:3], 0))
        for b in T.fights(n): use_new[b].add((n[:3], 1))
        for _f, _w, battle in T.boxes(n):
            if battle is not None: use_new[battle].add((n[:3], 1))
    for code, (a, b) in places.items():                           # the worlds: f01 to f04
        for f in a: use_old[f].add((code, 0))
        for p in b: use_new[p].add((code, 0))
    to, how, likely = [None] * 512, {}, {}
    for f in range(512):
        kinds = L.monsters(f)
        if not kinds: continue
        s = frozenset(kinds); c = by_set.get(s, []) if None not in s else []
        if len(c) == 1: to[f] = c[0]; how[f] = 'kinds'
        elif c:
            near = [n for n in c if use_old[f] & use_new[n]] or [n for n in c if {p for p, _ in use_old[f]} & {p for p, _ in use_new[n]}]
            if len(near) == 1: to[f] = near[0]; how[f] = 'place'
            elif near or c:                                       # several of the same kinds in the same place: the numbers of monsters decide
                mine = sorted(L.counts(f)); pick = sorted(near or c, key=lambda n: (sum(abs(a[0] - l) + abs(a[1] - (max(l, b - 1))) for a, (_m, l, b) in zip(mine, sorted((T.event if n >= EVENT else T.random)[n % EVENT], key=lambda x: (x[1], x[2])))), n))
                to[f] = pick[0]; how[f] = 'numbers'
        else:
            s = s - {None}; c = [(len(s & there[n]) / len(s | there[n]), -n) for n in there if use_old[f] & use_new[n] and s & there[n]]
            c = [x for x in c if x[0] >= 0.5 or s <= there[-x[1]] or there[-x[1]] <= s]
            if c: likely[f] = -max(c)[1]
    return to, how, likely, len(use_old)


class Rooms:
    """The maps of both games paired. A room of the Famicom is one or more of its maps that are the same ground entered at another place or at another
    time of the story (the same layout, squares walked in common, the same ways out). Rooms and maps of a place are paired the surest first:
    by what they hold, then by the doors to maps already paired."""
    def __init__(self, L, T, shop_of):
        self.L, self.T = L, T; E = L.E
        top = {m: m for m in L.olds}

        def find(m):
            while top[m] != m: m = top[m]
            return m
        walked = {m: L._reached[m][0] for m in L.olds}; out = {m: L.links(m) for m in L.olds}; people = {m: L.maps.header(m >> 8, m & 255)['raw'][4] for m in L.olds}
        for a in L.olds:
            for b in L.olds:
                if a < b and L.place[a] == L.place[b] and L.layout[a] == L.layout[b] and walked[a] & walked[b] and out[a] == out[b] and (out[a] or people[a] == people[b]): top[find(b)] = find(a)
        self.rooms = collections.defaultdict(list)
        for m in L.olds: self.rooms[find(m)].append(m)
        self.room = {m: find(m) for m in L.olds}
        back = collections.defaultdict(set)                       # a new shop -> the Famicom shops it may be
        for new, olds in shop_of.items():
            for o in olds: back[o].add(new)
        self.O, self.N = {}, {}
        for k, ms in self.rooms.items():
            t = collections.Counter()
            for m in ms:
                one = collections.Counter()
                for _c, what, _b in L.boxes(m): one['box', what] += 1; one['a box',] += 1
                if one['a box',]: one['boxes', one['a box',]] = 1
                for shop, _kind, _goods in L.shops(m):
                    for new in back.get(shop, ()):
                        if new[:3] == L.place[m]: one['shop', new] = 1
                for c, v in L.commands(m):
                    if c == 0xF6: one['give', L.thing(v)] = 1
                    elif c == 0xF7:
                        for x in L.monsters(256 * (m >> 8) + v): one['fights', x] = 1
                for f in L.meets(m):
                    for x in L.monsters(f): one['meets', x] = 1
                if isinstance(L.found.get(m), str): one['world',] = 1
                for key, c in one.items(): t[key] = max(t[key], c)
            self.O[k] = t
        for n in T.news:
            t = collections.Counter()
            for _f, what, _b in T.boxes(n): t['box', what] += 1; t['a box',] += 1
            if t['a box',]: t['boxes', t['a box',]] = 1
            for shop, _kind, _goods in T.shops(n): t['shop', shop] = 1
            for x in T.gives(n): t['give', x] = 1
            for b in T.fights(n):
                for x in T.party(b): t['fights', x] = 1
            for b in T.meets(n):
                for x in T.party(b): t['meets', x] = 1
            if any(x.startswith('f') for x in T.links(n)): t['world',] = 1
            self.N[n] = t
        self.NX = {n: set() for n in T.news}
        for n in T.news:
            for x in T.links(n):
                if x in self.NX and x != n: self.NX[n].add(x); self.NX[x].add(n)
        self.OX = {k: set() for k in self.rooms}
        for m in L.olds:
            for x in out[m]:
                if x in self.room and self.room[x] != self.room[m]: self.OX[self.room[m]].add(self.room[x]); self.OX[self.room[x]].add(self.room[m])
        self.by = collections.defaultdict(list)
        for n in T.news: self.by[n[:3]].append(n)
        self.held = collections.Counter((n[:3], t) for n in T.news for t in self.N[n])
        self.pair, self.how = {}, {}; self._marry()

    def weight(self, code, t): return {'meets': 0.05, 'a box': 0.3, 'boxes': 0.5}.get(t[0], 1.0) / self.held[code, t]

    def scores(self, k):
        code = self.L.place[k]; out = {}
        for n in self.by[code]:
            s = sum(min(c, self.N[n][t]) * self.weight(code, t) for t, c in self.O[k].items() if t in self.N[n])
            near = sum(1 for p in self.OX[k] if p in self.pair and n in self.NX[self.pair[p]])
            out[n] = (s + near - (0.75 if n in self._taken else 0), s, near)
        return sorted(out.items(), key=lambda kv: (-kv[1][0], kv[0]))

    def _marry(self):
        self._taken = set()
        while True:
            c = []
            for k in self.rooms:
                if k in self.pair: continue
                best = self.scores(k)
                if not best or best[0][1][0] < 0.3: continue
                margin = best[0][1][0] - (best[1][1][0] if len(best) > 1 else 0)
                if margin < 0.3: continue
                n, (_all, s, near) = best[0]; c.append((-margin, -_all, k, n, 'holds' if s >= 0.3 and not near else 'doors' if s < 0.3 else 'both'))
            if not c: break
            _m, _a, k, n, how = min(c); self.pair[k] = n; self.how[k] = how; self._taken.add(n)
        for code, news in self.by.items():                        # one room and one map left in a place
            a = [k for k in self.rooms if self.L.place[k] == code and k not in self.pair]; b = [n for n in news if n not in self._taken and self.T.maps.parameters(n)]
            if len(a) == 1 and len(b) == 1: self.pair[a[0]] = b[0]; self.how[a[0]] = 'left'

    def groups(self):
        """{map of the remake: [maps of the Famicom]}"""
        out = collections.defaultdict(list)
        for k, n in self.pair.items(): out[n] += self.rooms[k]
        return {n: sorted(v) for n, v in sorted(out.items())}


def chests(L, T, rooms):
    """[flag of the remake's box for each of the 512 chests of the Famicom, or None] and how each was told: 'same' (the same thing on the paired map),
    'last' (the one chest and the one box left on a paired map), 'place' (the only chest and the only box of the place that hold that thing)."""
    to, how = [None] * 512, {}
    pairs = collections.defaultdict(list)
    for k, n in rooms.pair.items(): pairs[n] += rooms.rooms[k]
    left_old, left_new = collections.defaultdict(dict), collections.defaultdict(dict)
    for n in T.news:
        for flag, what, _b in T.boxes(n): left_new[n[:3]].setdefault(flag, (what, n))
    for m in L.olds:
        for chest, what, _b in L.boxes(m): left_old[L.place[m]].setdefault(chest, (what, m))
    for n, olds in sorted(pairs.items()):
        code = n[:3]; mine = sorted({c: w for m in olds for c, w, _b in L.boxes(m)}.items()); his = sorted({f: w for f, w, _b in T.boxes(n)}.items())
        for c, w in mine:
            if c not in left_old[code]: continue
            f = next((f for f, v in his if v == w and f in left_new[code]), None)
            if f is not None: to[c] = f; how[c] = 'same'; del left_old[code][c]; del left_new[code][f]
        a = [c for c, _w in mine if c in left_old[code]]; b = [f for f, _w in his if f in left_new[code]]
        if len(a) == 1 and len(b) == 1: to[a[0]] = b[0]; how[a[0]] = 'last'; del left_old[code][a[0]]; del left_new[code][b[0]]
    for code in left_old:
        a, b = collections.defaultdict(list), collections.defaultdict(list)
        for c, (w, _m) in left_old[code].items(): a[w].append(c)
        for f, (w, _n) in left_new[code].items(): b[w].append(f)
        for w in a:
            if len(a[w]) == 1 and len(b.get(w, ())) == 1: to[a[w][0]] = b[w][0]; how[a[w][0]] = 'place'
    return to, how


def songs(L, T, rooms, nes, nds):
    """([the remake's song for each of the Famicom's, or None], how): by the melody (tools/song_match.py) and by the maps that play them."""
    import ff3_nes_sound, nds_sound, song_match
    votes = collections.Counter()
    for k, n in rooms.pair.items():
        b = T.song(n)
        for m in rooms.rooms[k]:
            a = L.song(m)
            if a is not None and b is not None: votes[a, b] += 1
    A, B = {}, {}
    s = ff3_nes_sound.Sound(nes)
    for i in range(SONGS):
        try:
            pl = ff3_nes_sound.player(s, i); pl.run(rounds=1); A[i] = song_match.song(ff3_nes_sound.midi(pl.events, pl.ticks, [v.kind for v in pl.v]))
        except Exception: pass
    if nds is not None:
        for i in nds.there('sequence'):
            try: B[i] = song_match.song(nds_sound.midi(nds.sequence(i)[0]))
            except Exception: pass
    A = {k: v for k, v in A.items() if v}; B = {k: v for k, v in B.items() if v}
    heard = song_match.marry(A, B) if B else {}
    to, how = [None] * SONGS, {}
    best = {}
    for (a, b), n in votes.items():
        if n > best.get(a, (0, 0))[0]: best[a] = (n, b)
    for a in range(SONGS):
        by_map = best.get(a, (0, None))[1]; by_ear = heard.get(a, (None,))[0]
        if by_ear is not None: to[a] = by_ear; how[a] = 'both' if by_map == by_ear else 'melody'
        elif by_map is not None and votes[a, by_map] >= 2 and not any(heard.get(x, (None,))[0] == by_map for x in heard): to[a] = by_map; how[a] = 'maps'
    return to, how, len(A), len(B)


def events(L, T, rooms, song_to):
    """({script of the remake, as 'map:number': [scenes of the Famicom]}, scenes told). A scene of the Famicom is one of its 256 lists of commands; a
    script of the remake is a numbered script of a map. On a paired map a scene and a script are paired when they do the same: give or take the same
    thing, fight the same kinds of monsters, start the same song, lead to the same map. What few scenes and few scripts of the map do weighs most;
    each takes the other as its best, and half of a deed that only they do is the least."""
    there = collections.defaultdict(lambda: collections.defaultdict(set))
    for n in T.news:
        for p, op, words in T.maps.script(n).code:
            what = T.maps.ops[op]['name']; t = None
            if what in ('give', 'take'): t = [(what, words[0])]
            elif what == 'battle': t = [('fights', m) for m in T.party(EVENT + words[0])]
            elif what in ('song', 'song_play', 'song_load'): t = [('song', words[0])]
            elif what == 'go_to_map': t = [('to', str(words[0]).split('#')[0])]
            if t:
                for o in T.maps.owner(n, p): there[n][o].update(t)
    of_map = {m: n for k, n in rooms.pair.items() for m in rooms.rooms[k]}

    def deeds(scene, m):
        out = set(); G = m >> 8
        for c, v in L.s.scene(scene)[0] or []:
            if c == 0xF6: out.add(('give', L.thing(v)))
            elif c == 0xE7: out.add(('take', L.thing(v)))
            elif c == 0xF7: out.update(('fights', x) for x in L.monsters(256 * G + v))
            elif c == 0xF8 and v < SONGS and song_to[v] is not None: out.add(('song', song_to[v]))
            elif c == 0xFA and 256 * G + v in of_map: out.add(('to', of_map[256 * G + v]))
        return out
    out, told = collections.defaultdict(list), set()
    for k, n in sorted(rooms.pair.items()):
        mine = {}
        for m in rooms.rooms[k]:
            for sc in L.scenes(m):
                d = deeds(sc, m)
                if d: mine.setdefault(sc, set()).update(d)
        his = there.get(n, {})
        if not mine or not his: continue
        told |= set(mine)
        ca = collections.Counter(t for d in mine.values() for t in d); cb = collections.Counter(t for d in his.values() for t in d)
        score = {(a, b): sum(1.0 / (ca[t] * cb[t]) for t in mine[a] & his[b]) for a in mine for b in his}
        for a in mine:
            b = max(his, key=lambda x: (score[a, x], -x))
            if score[a, b] >= 0.5 and max(mine, key=lambda x: (score[x, b], -x)) == a: out['%s:%d' % (n, b)].append(a)
    return {k: sorted(v) for k, v in sorted(out.items())}, len(told)


def witness(L, T, rooms, heard):
    """Two things the pairs of maps were not made from: {'songs': [paired maps that play the two songs of one melody, of those whose song has a
    melody partner], 'monsters': [paired maps where half or more of the kinds met by chance are the same, of those where both sides meet any]}.
    (The monsters met weigh a twentieth of a chest when rooms are paired, so they are nearly but not wholly apart.)"""
    songs, monsters = [0, 0], [0, 0]
    for k, n in rooms.pair.items():
        for m in rooms.rooms[k]:
            a, b = L.song(m), T.song(n)
            if a in heard and b is not None: songs[1] += 1; songs[0] += heard[a] == b
            x = {v for f in L.meets(m) for v in L.monsters(f)}; y = {v for f in T.meets(n) for v in T.party(f)}
            if x and y: monsters[1] += 1; monsters[0] += 2 * len(x & y) >= min(len(x), len(y))
    return {'songs': songs, 'monsters': monsters}


# ---------------------------------------------------------------- the file

def find(root, patterns):
    for p in patterns:
        hits = sorted(glob.glob(os.path.join(root, 'Analysis', 'ff3', p)))
        if hits: return hits[0]


def same_rows(lead, other, kind):
    """How many rows of the cartridge's tables are the same bytes in another cartridge."""
    import ff3_nes
    n = lead.count(TABLES[kind][0]); equal = 0
    for i in range(n): equal += all(i >= lead.count(t) or lead.row(t, i) == other.row(t, i) for t in TABLES[kind])
    return equal, n


def english(files, L, kinds):
    """The fan translation: the same cartridge. Every table, map, script and song is compared byte for byte; `equal` says how many rows are the same."""
    import ff3_nes, ff3_nes_sound
    o = ff3_nes.english(files[LEAD], files['nes-english']); a, b = L.rom.b, o.b
    banks = sorted({i // ff3_nes.BANK for i in range(min(len(a), len(b))) if a[i] != b[i]})
    how = 'the same cartridge with other letters and texts: the tables are compared byte for byte'

    def put(kind, equal, rows, more='', numbers=None): kinds[kind]['editions']['nes-english'] = {'same': numbers or rows, 'equal': [equal, rows], 'confidence': 'HIGH', 'by': how + more}
    for kind in TABLES: put(kind, *same_rows(L.rom, o, kind))
    T = ff3_nes.BOOK['tables']; eq = sum(L.rom.row('equipment', i) == o.row('equipment', i) and L.rom.row('prices', i) == o.row('prices', i) for i in range(152)) + sum(L.rom.row('prices', i) == o.row('prices', i) for i in range(152, 200))
    put('items', eq, 200); put('magic', sum(L.rom.row('spells', i) == o.row('spells', i) and L.rom.row('prices', 200 + i) == o.row('prices', 200 + i) for i in range(56)), 56)
    other = Lead(o, L.E)
    mine = {s: (k, g) for m in L.olds for s, k, g in L.shops(m)}; his = {s: (k, g) for m in L.olds for s, k, g in other.shops(m)}
    put('shops', sum(his.get(s) == v for s, v in mine.items()), len(mine), '; a shop: the person who keeps it, its kind and its goods', 512)
    def a_map(g, m):
        try: return g.maps.header(m >> 8, m & 255)['raw'], g.maps.layout(g.maps.layout_number(m >> 8, m & 255))[0], g.maps.people(m >> 8, m & 255)
        except Exception: return None
    put('maps', sum(a_map(L, m) == a_map(other, m) for m in L.olds), len(L.olds), '; a map: its header, its squares and its people; `all`: the same over all 512 numbers', 512); kinds['maps']['editions']['nes-english']['all'] = [sum(a_map(L, m) == a_map(other, m) for m in range(512)), 512]
    scenes = [i for i in range(256) if L.s.scene(i)[0]]
    put('events', sum(L.s.scene(i)[0] == other.s.scene(i)[0] for i in scenes), len(scenes), '; an event: a scene, command for command', 256)
    sa, sb = ff3_nes_sound.Sound(files[LEAD]), ff3_nes_sound.Sound(o)
    def notes(s, i):
        try: pl = ff3_nes_sound.player(s, i); pl.run(rounds=1); return pl.events
        except Exception: return None
    put('songs', sum(notes(sa, i) == notes(sb, i) for i in range(SONGS)), SONGS, '; a song: the notes its player gives')
    return banks


def remake(name, files, L, E, kinds, sound=True):
    import ff3_nds_maps
    if name == 'psp-usa':
        import ff3_psp
        maps = ff3_psp.Maps(files[name]); archive = None
    else:
        import nds_sound
        maps = ff3_nds_maps.Maps(files[name]); archive = next((a for n, a in nds_sound.open_archives(files[name])), None) if sound else None
    T = There(maps, E); game = T.game; put = lambda kind, p: kinds[kind]['editions'].__setitem__(name, p)
    names = 'the same name in both games, laid side by side in the order of the lists (data/ff3_editions.json; evidence docs/games/ff3-editions.md)'
    known = {r['number'] for r in game.table('monster_parameter')}
    put('monsters', {'to': list(E.MONSTER), 'equal': [sum(m in known for m in E.MONSTER if m is not None), len(E.MONSTER)], 'unsure': E.PAIRS['unsure']['monsters'], 'confidence': 'HIGH', 'by': names + '; `unsure`: two that rest on a number only'})
    things = {r['number'] for t in ('items', 'weapons', 'armour', 'magic', 'key_items') for r in game.table(t)}
    put('items', {'to': list(E.THING[:200]), 'equal': [sum(t in things for t in E.THING[:200] if t is not None), 200], 'unsure': E.PAIRS['unsure']['things'], 'confidence': 'HIGH', 'by': names + '; rows 0 to 86 weapons, 88 to 151 worn, 152 to 199 things'})
    put('magic', {'to': list(E.THING[200:256]), 'equal': [sum(t in things for t in E.THING[200:256] if t is not None), 56], 'confidence': 'HIGH', 'by': names + '; row n is item 200 + n of the cartridge; all 56 on the same level'})
    put('jobs', {'to': list(E.JOB), 'equal': [len(E.JOB), 22], 'confidence': 'HIGH', 'by': names + "; the remake's Freelancer (0) is new"})
    shop_of, shared = shops(L, T); mine = {s for m in L.olds for s, _k, _g in L.shops(m)}
    put('shops', {'groups': shop_of, 'equal': [len(shop_of), len({s for n in T.news for s, _k, _g in T.shops(n)})], 'paired': len({o for v in shop_of.values() for o in v}), 'goods': [sum(a for a, _b in shared.values()), sum(b for _a, b in shared.values())],
                  'confidence': 'HIGH', 'by': "a shop of the remake is `place:row` of its place's .shp file, one of the Famicom the person who keeps it (256 higher in the second group of maps), and one person keeps shop in several towns. "
                                              'Within a place: the same kind and the most goods in common. `equal`: shops of the remake with a partner, of those a map opens; `goods`: goods of the paired shops that the Famicom shop sells too'})
    kinds['shops']['rows'] = len(mine)
    rooms = Rooms(L, T, shop_of); groups = rooms.groups(); hows = collections.Counter(rooms.how.values())
    put('maps', {'groups': groups, 'equal': [len(groups), len(T.news)], 'paired': sum(len(v) for v in groups.values()), 'how': dict(sorted(hows.items())), 'confidence': 'MEDIUM',
                 'by': 'the places are paired by their doors on the worlds (data/ff3_editions.json). Inside a place, a map of the remake and a room of the Famicom (maps that are the same ground) are paired the surest first: by what they hold '
                       '(chests, shops, what people give, whom one fights) and by doors to maps already paired; `how` counts rooms: holds, doors, both, left (the one room and the one map left over). `paired`: maps of the places of the Famicom with a partner. `witness`: what the pairs were not made from: paired maps that play the two songs of one melody, and paired maps where half or more of the kinds of monsters met by chance are the same'})
    kinds['maps']['rows'] = len(L.olds)
    world = {'f01': ([], []), 'f02': ([], []), 'f03': ([], []), 'f04': ([], [])}
    r = L.rom
    for table, regions in (('world_regions', ['f01'] * 16), ('lower_regions', ['f03'] * 64), ('other_regions', ['f01', 'f01', 'f02', 'f03', 'f03', 'f03', 'f04'])):
        for i, code in enumerate(regions): world[code][0].extend(256 * int(code != 'f01') + f for f in r.row('encounters', r.row(table, i)['encounters'])['formations'])
    for w in (1, 2, 3, 4):
        cols, _rows, squares = maps.world(w)
        for i in range(len(squares)):
            sq = 'f%02d_%x%x' % (w, i // cols, i % cols); ground, q = maps.ground(sq), maps.parameters(sq)
            if ground and q: world['f%02d' % w][1].extend(b for z in {ground.says(ground.kinds[k])['battles'] for k in {f[1] for f in ground.faces}} - {None} for b in q['battles'][z - 1] if b > 0)
    to, how, likely, used = formations(L, T, world); hows = collections.Counter(how.values())
    put('formations', {'to': to, 'equal': [sum(v is not None for v in to), sum(bool(L.monsters(f)) for f in range(512))], 'how': dict(sorted(hows.items())), 'likely': {str(k): v for k, v in sorted(likely.items())}, 'used': used, 'confidence': 'MEDIUM',
                       'by': "a battle of the remake is a row of monster_party_table, or %d higher a row of event_monster_party_table. Paired where both have the same kinds of monsters (through the pairs of monsters): `kinds` the only such battle, "
                             '`place` the one met in the same place in the same way, `numbers` the one whose numbers of monsters are nearest. `likely`: no battle has the same kinds; the one of the same place and way that shares half of the kinds or more, or holds all the kinds of one side. '
                             '`equal`: formations with a partner, of those that hold a monster; `used`: formations some map, scene or chest of the Famicom names' % EVENT})
    to, how = chests(L, T, rooms); hows = collections.Counter(how.values()); all_old = {c for m in L.olds for c, _w, _b in L.boxes(m)}
    put('chests', {'to': to, 'equal': [sum(v is not None for v in to), len(all_old)], 'how': dict(sorted(hows.items())), 'there': len({f for n in T.news for f, _w, _b in T.boxes(n)}), 'confidence': 'MEDIUM',
                   'by': "a chest of the Famicom is its number (256 higher in the second group of maps), a box of the remake its flag of bank 1. `same`: the same thing on the paired map (boxes of one map that hold the same thing are paired in the order of their numbers); "
                         '`last`: the one chest and the one box left on a paired map, which hold other things; `place`: the only chest and the only box of the place that hold that thing. `equal`: chests with a partner, of those one can stand beside in the places'})
    to, how, a, b = songs(L, T, rooms, files[LEAD], archive); hows = collections.Counter(how.values())
    heard = {i: v for i, v in enumerate(to) if how.get(i) in ('melody', 'both')} if archive is not None else {i: v for i, v in enumerate(kinds['songs']['editions'].get('nds-usa', {}).get('to', [])) if v is not None}
    kinds['maps']['editions'][name]['witness'] = witness(L, T, rooms, heard)
    if name == 'psp-usa' and 'nds-usa' in kinds['songs']['editions']:   # the disc's songs are recordings: the maps name them by the DS game's numbers
        ds = kinds['songs']['editions']['nds-usa']['to']; agree = sum(1 for x, y in zip(to, ds) if x is not None and x == y); told = sum(x is not None for x in to)
        put('songs', {'to': ds, 'equal': [sum(v is not None for v in ds), SONGS], 'maps_agree': [agree, told], 'confidence': 'MEDIUM',
                      'by': "the disc's maps and scripts name the songs by the numbers of the DS game, so the DS game's pairs are taken; the songs themselves are recordings and were not compared. `maps_agree`: songs that the disc's own maps pair, and how many of them alike"})
    else:
        put('songs', {'to': to, 'equal': [sum(v is not None for v in to), SONGS], 'how': dict(sorted(hows.items())), 'heard': [a, b], 'confidence': 'MEDIUM',
                      'by': 'a song of the remake is the number its maps name, taken as the sequence of that number in sound_data.sdat. `melody`: half of a track or more is the same steps between notes (tools/song_match.py); `both`: the paired maps play the two as well; '
                            '`maps`: no melody was found and two or more paired maps play the two. `heard`: songs of each side that have notes to compare'})
    ev, told = events(L, T, rooms, kinds['songs']['editions'][name]['to']); scenes = {x for v in ev.values() for x in v}
    put('events', {'groups': ev, 'equal': [len(ev), sum(len(maps.script(n).entries) for n in T.news)], 'paired': len(scenes), 'told': told, 'confidence': 'MEDIUM',
                   'by': "an event of the Famicom is a scene (one of 256 lists of commands), one of the remake a numbered script of a map, written `map:number`. On a paired map the two are paired when they do the same and each is the other's best: "
                         'give or take the same thing, fight the same kinds of monsters, start the same song, lead to the same map; half of a deed that only they do on that map is the least. `equal`: scripts with a partner, of all scripts of the places; '
                         '`paired`: scenes with a partner; `told`: scenes of paired maps that do any such deed. The scripts of the remake are many more: every figure that only speaks has one'})
    return T, rooms


def build(files, old=None, sound=True):
    import ff3_editions as E
    L = Lead(files[LEAD], E)
    kinds = {k: {'rows': 0, 'editions': dict((old or {}).get('kinds', {}).get(k, {}).get('editions', {}))} for k in KINDS}
    for k, n in (('monsters', len(E.MONSTER)), ('items', 200), ('magic', 56), ('jobs', 22), ('formations', 512), ('chests', 512), ('songs', SONGS), ('events', sum(bool(L.s.scene(i)[0]) for i in range(256)))): kinds[k]['rows'] = n
    if 'nes-english' in files: kinds['about_english'] = None; banks = english(files, L, kinds); del kinds['about_english']
    else: banks = (old or {}).get('english_banks')
    for name in ('nds-usa', 'psp-usa'):
        if name in files: remake(name, files, L, E, kinds, sound)
    for k in ('shops', 'maps'):
        if not kinds[k]['rows']: kinds[k]['rows'] = (old or {'kinds': {k: {'rows': 0}}})['kinds'][k]['rows']
    return {'about': 'Final Fantasy III: the numbers of every version told as numbers of the Japanese Famicom cartridge. Numbers only; made and checked by tools/ff3_concord.py. Evidence: docs/games/ff3-concord.md',
            'lead': LEAD, 'editions': {k: v[0] for k, v in EDITIONS.items()}, 'english_banks': banks, 'kinds': kinds}


def wanted(a):
    files = {}
    for name, (_what, option, patterns) in EDITIONS.items():
        hit = getattr(a, option) or (find(a.root, patterns) if a.root else None)
        if hit: files[name] = hit
    return files


def place(files, code):
    import ff3_editions as E, ff3_nds_maps
    L = Lead(files[LEAD], E); T = There(ff3_nds_maps.Maps(files['nds-usa']), E); rooms = Rooms(L, T, shops(L, T)[0])
    for k, ms in rooms.rooms.items():
        if L.place[k] == code: print('Famicom %-18s layout %3d  doors to %-22s -> %-8s %-6s %s' % (ms, L.layout[k], sorted(rooms.OX[k]), rooms.pair.get(k, '-'), rooms.how.get(k, ''), ', '.join('%s %s' % (' '.join(map(str, t)), c) for t, c in sorted(rooms.O[k].items(), key=str) if t[0] != 'meets')))
    for n in rooms.by[code]: print('remake  %-10s doors to %-40s %s' % (n, ' '.join(sorted(rooms.NX[n])), ', '.join('%s %s' % (' '.join(map(str, t)), c) for t, c in sorted(rooms.N[n].items(), key=str) if t[0] not in ('meets', 'give'))))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--root')
    for _name, (_w, option, _p) in EDITIONS.items(): ap.add_argument('--' + option)
    for x in ('check', 'build', 'summary'): ap.add_argument('--' + x, action='store_true')
    ap.add_argument('--of', nargs=2, metavar=('KIND', 'NUMBER')); ap.add_argument('--from', dest='edition', default=LEAD); ap.add_argument('--place')
    a = ap.parse_args()
    if a.summary: base.summary(load()); return 0
    if a.of:
        n = int(a.of[1]) if a.of[1].lstrip('-').isdigit() else a.of[1]
        for e, v in Concord().across(a.of[0], n, a.edition).items(): print('%-12s %s' % (e, ', '.join(map(str, v)) or '-'))
        return 0
    files = wanted(a)
    if LEAD not in files: ap.error('the Japanese cartridge is needed: --nes or --root')
    if a.place: place(files, a.place); return 0
    old = load() if os.path.exists(DATA) else None; new = build(files, old)
    if a.build:
        with open(DATA, 'w', encoding='utf-8') as f: json.dump(new, f, ensure_ascii=False, separators=(',', ':')); f.write('\n')
        base.summary(new); return 0
    bad = 0; new = json.loads(json.dumps(new))
    for k in KINDS:
        for name, p in new['kinds'][k]['editions'].items():
            ok = old is not None and old['kinds'][k]['editions'].get(name) == p; bad += not ok
            print('%s %-10s %-12s %d of %d, %s' % ('ok  ' if ok else 'FAIL', k, name, *p['equal'], p['confidence']))
    print('versions read: ' + ', '.join(files)); return 1 if bad else 0


if __name__ == '__main__': sys.exit(main())
