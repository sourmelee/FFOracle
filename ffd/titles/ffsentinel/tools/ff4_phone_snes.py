#!/usr/bin/env python3
"""Final Fantasy IV for phones beside the Super Famicom cartridge: which map, person and record is which.

  python3 -B tools/ff4_phone_snes.py --rom J.sfc FF4O.jar --with FF4.sp --archive 101 --map 1100   what the cartridge's people say in place of a lost text
  python3 -B tools/ff4_phone_snes.py --rom J.sfc FF4O.jar --with FF4.sp --score                    how often a person is found right where both texts are there
  python3 -B tools/ff4_phone_snes.py --rom J.sfc FF4O.jar --with FF4.sp --build OUT.json           make data/ff4_phone_snes.json again

FF4O.jar: the S!-appli version. FF4.sp: the i-mode dump of 2011 (chapter 3). Nobody dumped the texts of the chapters 1 and 2 (scenarios 101 to 210); their maps and events are
there, with the numbers of the messages. The phone version tells the cartridge's words again in Kanji, with a box for each speaker. How the pairs are made:
  1. Maps: where the texts are there (chapters 0 and 3), compare what a person says with every person of the cartridge. Most partners of a map lie on one map. Maps that only
     silent chapters have are paired by name and floor (``BY_NAME``).
  2. Looks: the same comparison tells which picture number of the cartridge a picture number of the phone is.
  3. People: on a pair of maps give each phone person who speaks one of the cartridge by place (the maps are cut differently, so any shift is tried) and by looks.
``--score`` leaves a map out of steps 2 and 3 and compares with step 1. The data file has numbers only. Records: ``SAME`` says which numbers mean the same thing in both.
Read-only, standard library only; keep printed texts out of the repository (clean-room rule).
"""
import argparse, collections, difflib, json, os, re, sys, unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff4_phone as P
import ff4_phone_media as M

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'ff4_phone_snes.json')
#: table of the phone -> (first number, end, numbers in between that are something else); The After Years kept these numbers
SAME = {'monsters': (0, 224, ()), 'items': (1, 252, (56, 96, 235, 237)), 'spells': (1, 173, ())}
#: command of the phone -> command of the cartridge, by name (data of both; the order was changed)
BY_NAME = {504: 44, 1301: 311, 1600: 324, 1611: 333, 1619: 341, 1621: 343, 1622: 345, 1804: 72, 1811: 82, 2001: 194, 2450: 289, 2460: 293, 2461: 301, 2465: 296, 2801: 119, 3504: 143, 3508: 147,
           3600: 132, 3601: 133, 3603: 135, 3604: 135, 3903: 226, 3904: 224, 4400: 152, 4404: 157, 4405: 157, 4406: 158, 4407: 159, 5600: 325}
SAYS = {0xF0: (0, 1), 0xF1: (256, 1), 0xF8: (256, 1), 0xF6: (0, 3)}                  # event command -> first message, bank


def plain(t):
    """Kana and signs made equal, so that a line of the cartridge (Hiragana) and one of the phone (Kanji) share what they can."""
    t = unicodedata.normalize('NFKC', re.sub(r'<[^>]*>', '', t)); t = ''.join(chr(ord(c) - 0x60) if 'ァ' <= c <= 'ヶ' else c for c in t)
    return re.sub(r'[^\w]|ー', '', t)


# -- the cartridge -------------------------------------------------------------------------------------------------------------------
def speech(rom, m, kind, number):
    """The texts that a person (``number`` of ``rom.people``) or an event point of map ``m`` shows, in the order of its scripts."""
    rows, own = rom.talk(number) if kind == 'person' else (rom.point(number), []); texts, out = rom.map_messages(m), []
    for _on, _off, script in rows:
        for _p, raw in rom.script_bytes(rom.script_at(script))[0]:
            op, t = raw[0], None
            if op == 0xEB: continue
            if op in SAYS: first, bank = SAYS[op]; t = rom.message(first + raw[1], bank)
            elif op in (0xEE, 0xEF):
                n = raw[1] if op == 0xEF else own[raw[1]] if raw[1] < len(own) else -1; t = texts[n] if 0 <= n < len(texts) else None
            if t and t not in out: out.append(t)
    return out


def speakers(rom, m):
    """{(kind, number): (x, y, look, [text])} of a map"""
    out = {}
    for p in rom.people(m):
        t = speech(rom, m, 'person', p['person'])
        if t: out['person', p['person']] = p['x'], p['y'], rom.row('npc_pictures', p['person'])[0], t
    for p in rom.points(m):
        if p['kind'] == 'event':
            t = speech(rom, m, 'point', p['event'])
            if t: out.setdefault(('point', p['event']), (p['x'], p['y'], None, t))
    return out


# -- the phone -----------------------------------------------------------------------------------------------------------------------
def spoken(script):
    """Numbers of the messages of an event script."""
    out = []
    for op, d in script:
        n = M.operands(op, d).get('message')
        if n is not None and n not in out: out.append(n)
    return out


def chapters(jar, sp):
    """[(archive, {map: record}, messages or None)]; '300' is the chapter in the dump of 2011"""
    out = [(n, {k: M.field_map(b) for k, b in M.Phone(q.archives[-1]).map_files().items()}, M.messages(q) if q.own_text else None) for n, q in M.phones(jar, sp)]
    q = M.phones(sp)[0][1]; return out + [('300', {k: M.field_map(b) for k, b in q.map_files().items()}, M.messages(q))]


# -- pairs ---------------------------------------------------------------------------------------------------------------------------
class Pairs:
    def __init__(self, rom, archives):
        self.rom, self.archives = rom, archives; self.sfc = {m: s for m in range(384) if (s := speakers(rom, m))}; index = collections.defaultdict(set)
        for m, s in self.sfc.items():
            for key, v in s.items():
                t = plain(''.join(v[3]))
                for j in range(len(t) - 3): index[t[j:j + 4]].add((m, key))
        index = {g: sorted(q) for g, q in index.items()}                     # one order for every run
        found, votes = {}, collections.defaultdict(collections.Counter)
        for name, maps, said in archives:
            for k, m in maps.items() if said else ():
                for e, script in m['events']:
                    t = plain(''.join(said[n][1] for n in spoken(script) if 0 <= n < len(said))); c = collections.Counter()
                    if len(t) < 6: continue
                    for j in range(len(t) - 3):
                        for q in index.get(t[j:j + 4], ()): c[q] += 1 / len(index[t[j:j + 4]])
                    near = [(self.alike(t, plain(''.join(self.sfc[q[0]][q[1]][3]))), q[0], q[1]) for q, _n in sorted(c.items(), key=lambda x: (-round(x[1], 6), x[0]))[:12]]; top = max(near, default=(0,))[0]
                    if top > .55:
                        same = [x[1:] for x in near if x[0] > top - 1e-9]; found[name, k, e[0]] = same, e      # several people say the same words: each gets a part of the vote,
                        for m in {m for m, _key in same}: votes[k][m] += 1 / len({m for m, _key in same})
        self.maps = {**BY_NAME, **{k: min(v, key=lambda m: (-round(v[m], 6), m)) for k, v in votes.items() if k not in BY_NAME}}
        self.truth = {i: (*next((x for x in same if x[0] == self.maps[i[1]]), same[0]), e) for i, (same, e) in found.items()}               # and the map of the others decides

    @staticmethod
    def alike(a, b):
        return sum(x.size for x in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks() if x.size > 1) / min(len(a), len(b)) if a and b else 0

    def looks(self, without=None):
        out = collections.defaultdict(collections.Counter)
        for (_n, k, _i), (m, key, e) in self.truth.items():
            if k != without and e[5] == 0 and key[0] == 'person': out[M.s16(e, 18)][self.sfc[m][key][2]] += 1
        return out

    def people(self, k, record, looks, limit=1):
        """{event number: person of the cartridge} of the speaking people of a map; ``limit``: worst cost that counts as found"""
        theirs = [(key[1], *v[:3]) for key, v in self.sfc.get(self.maps.get(k), {}).items() if key[0] == 'person']; mine = [(e[0], e[1], e[2], M.s16(e, 18)) for e, s in record['events'] if e[5] == 0 and spoken(s)]; best = None
        def look(a, b): c = looks.get(a); return 0 if not c else -3 * c[b] / sum(c.values()) if c[b] else 1.5
        same = {(a[3], b[3]): look(a[3], b[3]) for a in mine for b in theirs}
        for ox, oy in sorted({(a[1] - b[1], a[2] - b[2]) for a in mine for b in theirs}):
            costs = sorted((min(8, abs(a[1] - b[1] - ox) + abs(a[2] - b[2] - oy)) + same[a[3], b[3]], i, j) for i, a in enumerate(mine) for j, b in enumerate(theirs)); total, left, right, found = (abs(ox) + abs(oy)) * .05, set(), set(), {}
            for cost, i, j in costs:
                if i not in left and j not in right: left.add(i); right.add(j); total += cost; found[mine[i][0]] = theirs[j][0], cost
            if best is None or total < best[0]: best = total, found
        return {i: n for i, (n, cost) in best[1].items() if cost <= limit} if best else {}

    def score(self):
        tried = right = 0
        for name, maps, said in self.archives:
            for k, m in maps.items() if said else ():
                for i, n in self.people(k, m, self.looks(k)).items() if k in self.maps else ():
                    t = self.truth.get((name, k, i))
                    if t and t[0] == self.maps[k] and t[1][0] == 'person': s = self.sfc[t[0]]; tried += 1; right += s['person', n][3] == s[t[1]][3]
        return right, tried

    def build(self):
        looks, lines, count = self.looks(), {}, collections.Counter()
        for name, maps, said in self.archives:
            if said: continue
            for k, m in maps.items():
                found = self.people(k, m, looks) if k in self.maps else {}
                if found: lines.setdefault(name, {})[str(k)] = {str(i): n for i, n in sorted(found.items())}
                for e, s in m['events']: count['person' if e[5] == 0 else 'scene'] += bool(spoken(s))
                count['found'] += len(found)
        return {'about': 'Final Fantasy IV for phones and for the Super Famicom, numbers only. maps: map of the phone -> map of the cartridge, by what is said there, else by name. people: archive -> map -> event -> person of the cartridge, by place and looks, for the archives whose text is lost. '
                         'Made by tools/ff4_phone_snes.py --build.', 'maps': {str(k): v for k, v in sorted(self.maps.items())}, 'people': lines}, count


_pairs = None


def pairs():
    global _pairs
    if _pairs is None:
        with open(DATA, encoding='utf-8') as f: _pairs = json.load(f)
    return _pairs


def partner(k):
    """Map of the cartridge for a map of the phone, or None."""
    return pairs()['maps'].get(str(k))


def lost_lines(rom, archive, k, event, person=True):
    """(what, [text]) of the cartridge in place of a lost text. what: 'person' when the same person was found, 'place' when only the place is known: the scenes there, or None."""
    m = partner(k)
    if m is None: return None, []
    n = pairs()['people'].get(archive, {}).get(str(k), {}).get(str(event))
    if n is not None: return 'person', speech(rom, m, 'person', n)
    if person: return None, []
    known = set(pairs()['people'].get(archive, {}).get(str(k), {}).values())
    return 'place', [t for key, v in speakers(rom, m).items() if key[1] not in known or key[0] == 'point' for t in v[3]]


def number_there(table, i, rom=None, name=''):
    """Number of the cartridge's record that is the phone's record ``i``, or None. Commands go by their Japanese name (``rom``: the Japanese cartridge)."""
    if table in SAME: a, end, other = SAME[table]; return i if a <= i < end and i not in other else None
    if table == 'abilities' and rom is not None and plain(name): return next((k for k, n in enumerate(rom.names('commands', plain=True)) if plain(n) == plain(name)), None)
    return None


def main():
    import ff4_snes_media
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('jar'); ap.add_argument('--rom', required=True, help='Japanese cartridge'); ap.add_argument('--with', dest='sp', required=True)
    ap.add_argument('--archive'); ap.add_argument('--map', type=int); ap.add_argument('--score', action='store_true'); ap.add_argument('--build'); q = ap.parse_args(); rom = ff4_snes_media.Media(q.rom); all_ = chapters(q.jar, q.sp)
    if q.score or q.build:
        p = Pairs(rom, all_); right, tried = p.score(); print('%d events with a partner by their text, %d maps; people by place and looks: %d of %d right (%.0f %%)' % (len(p.truth), len(p.maps), right, tried, 100 * right / tried))
        if q.build:
            made, count = p.build(); print(dict(count))
            with open(q.build, 'w', encoding='utf-8', newline='\n') as f: json.dump(made, f, ensure_ascii=False, separators=(',', ':')); f.write('\n')
    if q.map is not None:
        for name, maps, said in all_:
            if name == q.archive:
                for e, s in maps[q.map]['events']:
                    if spoken(s): what, t = lost_lines(rom, name, q.map, e[0], e[5] == 0); print('\n%s\n  %s: %s' % (M.point(e), what, t))


if __name__ == '__main__': main()
