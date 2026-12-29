#!/usr/bin/env python3
"""Final Fantasy V: the maps, events, shops and songs of Android laid on the Japanese cartridge's.

  python3 -B tools/ff5_places.py --snes CARTRIDGE --android FOLDER             # how many are found, and how
  python3 -B tools/ff5_places.py --snes CARTRIDGE --android FOLDER --map 100300   # one Android map: its partner, the offset, what proves it

Android keeps the cartridge's maps as they were laid: a chip of a map has the number of the cartridge's tile on the same square (the cartridge's one
tile is split over Android's layers, so the tile's number is looked for among the chips of the square). That gives the tilemap and the offset of a
map. Several cartridge maps share a tilemap; which of them it is, is told by what stands on the squares (people, chests, exits, triggers) and by the
neighbours: an exit of a paired Android map and the cartridge's exit on the same square lead to partners. With the offset known, an event of Android
and the list of events of the cartridge's person or trigger on the same square are partners; the words they show are a second witness.

Numbers of Android used here: a map is bank * 100000 + its id (bank = world 0, 1, 2); an event is that number * 1000 + the event's id.
Evidence: docs/games/ff5-concord.md, ff5-android-maps.md, ff5-android-events.md. Read-only; standard library only.
"""
import argparse, os, struct, sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import ff5_maps, ff5_script, ff5_snes_media

WEIGHT = {'people': 1.0, 'chests': 2.0, 'exits': 1.0, 'triggers': 0.5}
CALL_BATTLE, CALL_CHEST, CALL_EXIT = 257, 259, 260           # common events of Android: a fight, a chest, a change of map (they read variables of bank 2)
LEAD_MAPS = 511                                              # the lists of the cartridge's last map run past their tables; it is left out
number = lambda key: key[0] * 100000 + key[1]


class Lead:
    """The cartridge: what stands on each map, with the events and the words each person or trigger leads to."""
    def __init__(self, path):
        self.r = ff5_snes_media.Media(path); self.s = ff5_script.Script(self.r); self._refs = {}; self.maps = {}
        for m in range(LEAD_MAPS):
            h = self.r.header(m); w = lambda k: h[k] | h[k + 1] << 8; o = self.s.objects(m); o['tilemap'] = ((w(12) | w(14) << 16) & 0x3FF) - 1; o['music'] = h[25]
            for q in o['people'] + o['triggers']:
                rows, talk, _left = self.s.event_list(q['list']); q['events'] = [e for _c, e in rows]
                q['said'] = set(talk) | {n for e in q['events'] for k, n in self.refs(e) if k == 'dialogue'}
            self.maps[m] = o
        self.tilemaps = {}
        for m, o in self.maps.items():
            t = o['tilemap']
            if t >= 0 and t not in self.tilemaps:
                try: b = self.r.layer(t)
                except Exception: b = b''
                self.tilemaps[t] = b if len(b) == 4096 and len(set(b)) > 1 else None
        self.by_tilemap = defaultdict(list)
        for m, o in self.maps.items():
            if self.tilemaps.get(o['tilemap']): self.by_tilemap[o['tilemap']].append(m)

    def refs(self, i, depth=0):
        """(kind, number) of everything event i names, with the events it calls (three calls deep)."""
        if i in self._refs: return self._refs[i]
        self._refs[i] = out = []
        if not 0 <= i < self.s.events - 1 or depth > 3: return out
        for _o, _b, _t, named in self.s.event(i):
            for k, n in named: out.extend(self.refs(n, depth + 1) if k == 'event' else [(k, n)])
        return out

    def points(self, m):
        o = self.maps[m]; return {k: {(p['x'], p['y']) for p in o[k]} for k in WEIGHT}


class There:
    """Android: the maps of the three banks, their layers of chips and their events."""
    def __init__(self, folder):
        self.maps = {}; table = ff5_maps.opcode_table()
        for bank in ff5_maps.banks(folder):
            _index, packs = ff5_maps.all_chunks(folder, bank)
            for p in packs:
                for e in p['entries']:
                    b = p['data'][e['offset']:e['offset'] + e['size']]; c = ff5_maps.read_chunk(b); i = c['info']; w, h = i['width'], i['height']
                    layers = [struct.unpack_from('>%dH' % (w * h), b, l['tile_at']) for l in i['layers'] if l['tile_at'] is not None]
                    o = {'w': w, 'h': h, 'music': i['music'], 'exits': [], 'chests': [], 'battles': [], 'events': [],
                         'cells': [frozenset(l[q] >> 8 for l in layers if l[q]) for q in range(w * h)] if layers else []}
                    for ev in c['events']:
                        r = ev['record']; one = {'id': ev['id'], 'x': r[2], 'y': r[3], 'w': max(1, r[4]), 'h': max(1, r[5]), 'start': r[10], 'picture': struct.unpack_from('>H', r, 0x2D)[0], 'said': [], 'songs': [], 'shops': [], 'calls': []}
                        last = None
                        for raw in ev['commands']:
                            name, a = ff5_maps.decode_command(raw, table)
                            if name == 'MESSAGE': one['said'].append(a['text'])
                            elif name == 'BGM_PLAY' and not a['indirect']: one['songs'].append(a['id'])
                            elif name == 'SHOP': one['shops'].append((a['type'], tuple(a['items'][:a['count']])))
                            elif name == 'VARIABLE_SET_LIST' and a['bank'] == 2: last = dict(map(tuple, a['pairs']))
                            elif name == 'CALL' and a['event'] < 256: one['calls'].append(a['event'])
                            elif name == 'CALL' and last is not None:
                                if a['event'] == CALL_EXIT: o['exits'].append({**one, 'map': last.get(0), 'to_x': last.get(2, 0), 'to_y': last.get(3, 0)})
                                elif a['event'] == CALL_CHEST: o['chests'].append({**one, 'holds': last.get(8), 'gil': last.get(10)})
                                elif a['event'] == CALL_BATTLE: o['battles'].append({**one, 'formation': last.get(0)})
                        o['events'].append(one)
                    self.maps[(bank, e['map'])] = o

    @staticmethod
    def squares(e): return {(e['x'] + i, e['y'] + j) for i in range(e['w']) for j in range(e['h'])}

    def points(self, key):
        o = self.maps[key]; chest = {e['id'] for e in o['chests']}; leave = {e['id'] for e in o['exits']}; join = lambda sets: set().union(*sets) if sets else set()
        return {'people': {(e['x'], e['y']) for e in o['events'] if e['picture'] and e['id'] not in chest}, 'chests': {(e['x'], e['y']) for e in o['chests']},
                'exits': join([self.squares(e) for e in o['exits']]),
                'triggers': join([self.squares(e) for e in o['events'] if not e['picture'] and e['start'] in (6, 7, 8) and e['id'] not in leave])}


def agree(o, tiles, dx, dy):
    """The share of an Android map's squares on which the cartridge's tile number is among the chips."""
    w, h, cells = o['w'], o['h'], o['cells']; hit = 0
    for y in range(h):
        base = (y + dy) % 64 * 64; row = y * w
        for x in range(w): hit += tiles[base + (x + dx) % 64] in cells[row + x]
    return hit / (w * h) if w * h else 0.0


def tilemap_votes(lead):
    """(tile, tile to its right) -> where the cartridge's tilemaps have that pair."""
    index = defaultdict(list)
    for t, b in lead.tilemaps.items():
        if b:
            for y in range(64):
                for x in range(63): index[(b[y * 64 + x], b[y * 64 + x + 1])].append((t, x, y))
    return index


def laid(o, index, lead, keep=6):
    """[(votes, tilemap, dx, dy, share)] for an Android map, most votes first: pairs of neighbouring squares that a tilemap has at the same offset."""
    w, h, cells = o['w'], o['h'], o['cells']; v = Counter()
    for y in range(h):
        for x in range(w - 1):
            for a in cells[y * w + x]:
                for b in cells[y * w + x + 1]:
                    found = index.get((a, b))
                    if found and len(found) <= 400:
                        for t, sx, sy in found: v[(t, sx - x, sy - y)] += 1
    return [(n, t, dx, dy, agree(o, lead.tilemaps[t], dx, dy)) for (t, dx, dy), n in v.most_common(keep)]


def standing(lead, there, key, m, dx, dy):
    """How much of what stands on the Android map stands on the cartridge map at the offset (exits and triggers may lie one square off)."""
    mine, his = lead.points(m), there.points(key); found = Counter()
    for kind in WEIGHT:
        play = 1 if kind in ('exits', 'triggers') else 0
        for x, y in his[kind]:
            found[kind] += any(((x + dx + i) % 64, (y + dy + j) % 64) in mine[kind] for i in range(-play, play + 1) for j in range(-play, play + 1))
    return sum(WEIGHT[k] * found[k] for k in WEIGHT), dict(found)


def neighbours(lead, there, pairs):
    """Android map -> Counter of (cartridge map, dx, dy) that the exits of paired maps name."""
    out = defaultdict(Counter)
    for key, p in pairs.items():
        if p['by'] == 'world': continue
        at = defaultdict(list)
        for e in lead.maps[p['map']]['exits']: at[(e['x'], e['y'])].append(e)
        for e in there.maps[key]['exits']:
            if e['map'] is None: continue
            seen = set()
            for x, y in There.squares(e):
                for i in (-1, 0, 1):
                    for j in (-1, 0, 1):
                        for s in at.get(((x + p['dx'] + i) % 64, (y + p['dy'] + j) % 64), ()): seen.add((s['map'], s['to_x'] - e['to_x'], s['to_y'] - e['to_y']))
            for one in seen: out[(key[0], e['map'])][one] += 1
    return out


def maps(lead, there):
    """Android map -> {'map', 'dx', 'dy', 'by', 'tiles', 'standing'}: a square (x, y) of Android is the square (x + dx, y + dy) of the cartridge map."""
    index = tilemap_votes(lead); pairs = {}; found = {}
    for key, o in there.maps.items():
        if not o['cells'] or o['w'] >= 200: continue
        found[key] = c = laid(o, index, lead)
        if not c: continue
        n, t, dx, dy, share = c[0]; next_best = max([x[0] for x in c if x[1] != t], default=0)
        if n < 12 or n < 2 * next_best or (share < 0.5 and n < 60): continue
        who = sorted(((standing(lead, there, key, m, dx, dy)[0], -m) for m in lead.by_tilemap[t]), reverse=True)
        if len(who) == 1 or who[0][0] > who[1][0]:
            pairs[key] = {'map': -who[0][1], 'dx': dx, 'dy': dy, 'by': 'tiles' if len(who) == 1 else 'tiles and what stands on them', 'tiles': round(share, 3), 'standing': who[0][0]}
    for _round in range(8):
        new = 0
        for key, named in neighbours(lead, there, pairs).items():
            o = there.maps.get(key)
            if key in pairs or o is None or not o['cells'] or o['w'] >= 200: continue
            votes = Counter()
            for (m, _x, _y), n in named.items(): votes[m] += n
            best = None
            for (m, ox, oy), _n in named.items():
                tiles = lead.tilemaps.get(lead.maps[m]['tilemap']) if m in lead.maps else None
                if not tiles: continue
                for i in (0, -1, 1):
                    for j in (0, -1, 1):
                        share = agree(o, tiles, ox + i, oy + j)
                        if share >= 0.5 and (best is None or (votes[m], share) > best[:2]): best = (votes[m], share, m, ox + i, oy + j)
            if best:
                pairs[key] = {'map': best[2], 'dx': best[3], 'dy': best[4], 'by': 'a neighbour and the tiles', 'tiles': round(best[1], 3), 'standing': standing(lead, there, key, *best[2:])[0]}; new += 1
        if not new: break
    for key, named in neighbours(lead, there, pairs).items():          # the worlds: no tiles to compare, the exits of the towns and caves on them speak
        o = there.maps.get(key)
        if key in pairs or o is None or o['w'] < 200: continue
        votes = Counter()
        for (m, _x, _y), n in named.items(): votes[m] += n
        (m, n), *rest = votes.most_common(2)
        if m < 5 and n >= 3 and (not rest or n > rest[0][1]): pairs[key] = {'map': m, 'dx': 0, 'dy': 0, 'by': 'world', 'tiles': None, 'standing': n}
    return pairs, found


def witnesses(lead, there, pairs):
    """Of the paired maps, how many the neighbours also name (and how many they name otherwise)."""
    named = neighbours(lead, there, pairs); yes = no = silent = 0
    for key, p in pairs.items():
        votes = Counter()
        for (m, _x, _y), n in named.get(key, {}).items(): votes[m] += n
        if not votes: silent += 1
        elif votes.most_common(1)[0][0] == p['map']: yes += 1
        else: no += 1
    return yes, no, silent


def events(lead, there, pairs, said_there):
    """Android event -> the cartridge's events it plays, surest first, by three threads. ``said_there``: the cartridge's dialogue -> Android's record.
    square: the events of the person or trigger on the same square of the paired map (those whose words it shows first);
    words:  the Android events that show most of the words an event of the cartridge shows itself;
    calls:  where an Android event and its one partner call as many events, these are partners in their order.
    Returns (groups, how: Android event -> thread, measures)."""
    groups = {}; how = {}; both = same = 0; plain = lambda ev: ev > 1                      # event 0 does nothing, event 1 only says the list's words
    own = lambda ev: [n for _o, _b, _t, named in lead.s.event(ev) for k, n in named if k == 'dialogue'] if 0 < ev < lead.s.events - 1 else []
    record = lambda d: said_there[d] if d < len(said_there) else None
    for key, p in sorted(pairs.items()):
        if p['by'] == 'world': continue
        o = lead.maps[p['map']]; people = defaultdict(list); triggers = defaultdict(list)
        for q in o['people']: people[(q['x'], q['y'])].append(q)
        for q in o['triggers']: triggers[(q['x'], q['y'])].append(q)
        for e in there.maps[key]['events']:
            if e['picture']: met = people.get(((e['x'] + p['dx']) % 64, (e['y'] + p['dy']) % 64), [])
            elif e['start'] in (1, 6, 7, 8): met = [q for x, y in There.squares(e) for q in triggers.get(((x + p['dx']) % 64, (y + p['dy']) % 64), [])]
            else: met = []
            shown = set(e['said']); order = []; told = {record(d) for q in met for d in q['said']} - {None}
            if told and shown: both += 1; same += bool(told & shown)                   # the square's witness: what is said there, by event or by plain talk
            for q in met:
                for ev in filter(plain, q['events']):
                    words = {record(d) for k, d in lead.refs(ev) if k == 'dialogue'} - {None}
                    if ev not in [x for _s, x in order]: order.append((-len(words & shown), ev))
            if order: groups[number(key) * 1000 + e['id']] = [ev for _s, ev in sorted(order)]; how[number(key) * 1000 + e['id']] = 'square'
    shows = defaultdict(list)
    for key, o in sorted(there.maps.items()):
        for e in o['events']:
            for r in set(e['said']): shows[r].append(number(key) * 1000 + e['id'])
    for ev in range(2, lead.s.events - 1):
        votes = Counter(a for r in {record(d) for d in own(ev)} - {None} for a in shows.get(r, ()))
        if not votes: continue
        top = votes.most_common(1)[0][1]; best = [a for a, n in votes.items() if n == top]
        for a in best[:4] if len(best) <= 4 else []:
            g = groups.setdefault(a, []); how.setdefault(a, 'words')
            if ev in g: g.remove(ev)
            g.insert(0, ev)
    calls = lambda ev: [n for _o, _b, _t, named in lead.s.event(ev) for k, n in named if k == 'event' and plain(n)]
    local = {number(key) * 1000 + e['id']: e['calls'] for key, o in there.maps.items() for e in o['events']}
    for _round in range(4):
        new = 0
        for a, g in sorted(groups.items()):
            if len(g) != 1 or not local.get(a): continue
            mine = calls(g[0]); his = local[a]
            if len(mine) != len(his): continue
            for ev, i in zip(mine, his):
                b = a // 1000 * 1000 + i
                if b not in groups: groups[b] = [ev]; how[b] = 'calls'; new += 1
        if not new: break
    by = Counter(); reached = {}
    for a, g in groups.items():
        for ev in g: reached.setdefault(ev, how[a])
    for ev, thread in reached.items(): by[thread] += 1
    return groups, how, {'words_on_both': both, 'same_words': same, 'reached': len(reached), 'reached_by': dict(by), 'do_something': sum(1 for ev in range(2, lead.s.events - 1) if len(lead.s.event(ev)) > 1)}


def chests(lead, there, pairs, items_to):
    """A witness that used neither tiles nor exits: Android chests on the square of a cartridge chest, and whether they hold the partner item or the same gil."""
    m = {'on_a_chest': 0, 'items': 0, 'same_item': 0, 'gil': 0, 'same_gil': 0}
    for key, p in pairs.items():
        if p['by'] == 'world': continue
        mine = {(q['x'], q['y']): q for q in lead.maps[p['map']]['chests']}
        for e in there.maps[key]['chests']:
            q = mine.get(((e['x'] + p['dx']) % 64, (e['y'] + p['dy']) % 64))
            if not q: continue
            m['on_a_chest'] += 1
            if q['what'] == 'items' and items_to[q['id']] is not None: m['items'] += 1; m['same_item'] += items_to[q['id']] == e['holds']
            elif q['what'] == 'gil': m['gil'] += 1; m['same_gil'] += q['id'] == e['gil']
    return m


def shops(lead_rows, there, items_to, magic_to):
    """The cartridge's shop -> the Android event that sells the same wares (wares counted Android's way through the pairs of items and of magic)."""
    sold = {}
    for key, o in sorted(there.maps.items()):
        for e in o['events']:
            for kind, wares in e['shops']: sold.setdefault((kind, frozenset(wares)), number(key) * 1000 + e['id'])
    to = []
    for row in lead_rows:
        magic = row[0] & 7 == 0; turn = magic_to if magic else items_to; wares = [turn[g] for g in row[1:9] if g]
        to.append(sold.get((1 if magic else 0, frozenset(wares))) if wares and None not in wares else None)
    return to, len(sold)


def songs(lead, there, pairs, groups):
    """The cartridge's song -> Android's: the song of a paired map, and the songs that paired events start, in their order."""
    votes = defaultdict(Counter)
    for key, p in pairs.items():
        if p['by'] != 'world': votes[lead.maps[p['map']]['music']][there.maps[key]['music']] += 1
        for e in there.maps[key]['events']:
            mine = groups.get(number(key) * 1000 + e['id'])
            if mine and len(mine) == 1:
                his = [n for k, n in lead.refs(mine[0]) if k == 'song']
                if len(his) == len(e['songs']):
                    for a, b in zip(his, e['songs']): votes[a][b] += 1
    return votes


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--snes', required=True); ap.add_argument('--android', required=True); ap.add_argument('--map', type=int)
    a = ap.parse_args(); lead = Lead(a.snes); there = There(a.android); pairs, found = maps(lead, there)
    if a.map is not None:
        key = divmod(a.map, 100000); o = there.maps[key]; print('Android map %d: %d x %d squares, %d events' % (a.map, o['w'], o['h'], len(o['events'])))
        for n, t, dx, dy, share in found.get(key, []): print('  tilemap %3d at offset %3d, %3d: %3d pairs of squares, %.3f of the squares hold the tile' % (t, dx, dy, n, share))
        print('  partner:', pairs.get(key)); return 0
    how = Counter(p['by'] for p in pairs.values()); yes, no, silent = witnesses(lead, there, pairs)
    print('maps: %d of %d Android maps have their cartridge map (%s); %d of the cartridge\'s %d maps are reached' % (len(pairs), len(there.maps), ', '.join('%d by %s' % (n, k) for k, n in how.most_common()), len({p['map'] for p in pairs.values()}), LEAD_MAPS))
    print('      the neighbours name the same map for %d, another for %d, none speak for %d' % (yes, no, silent))
    import json
    with open(os.path.join(HERE, '..', 'data', 'ff5_concord.json'), encoding='utf-8') as f: stored = json.load(f)['kinds']
    said = stored['messages']['editions'].get('android', {}).get('to', []); c = chests(lead, there, pairs, stored['items']['editions']['android']['to'])
    print('      chests: %d Android chests stand on a chest of the cartridge; %d of %d hold the partner item, %d of %d the same gil' % (c['on_a_chest'], c['same_item'], c['items'], c['same_gil'], c['gil']))
    groups, how, m = events(lead, there, pairs, said)
    print('events: %d Android events have their events of the cartridge; %d of the cartridge\'s %d events that do something are reached (%s)' % (len(groups), m['reached'], m['do_something'], ', '.join('%d by %s' % (n, k) for k, n in sorted(m['reached_by'].items()))))
    print('        squares where both sides show words: %d of %d show the same' % (m['same_words'], m['words_on_both']))
    votes = songs(lead, there, pairs, groups); sure = {a: v.most_common(1)[0] for a, v in votes.items() if len(v) == 1 or v.most_common(2)[0][1] >= 2 * v.most_common(2)[1][1]}
    print('songs: %d of the cartridge\'s songs are named by paired maps and events, %d with one clear partner' % (len(votes), len(sure)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
