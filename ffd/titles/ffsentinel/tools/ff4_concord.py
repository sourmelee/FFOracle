#!/usr/bin/env python3
"""Final Fantasy IV: one concordance of all its versions. Which monster, item, spell, character, battle, map and song of one is which of another.

  python3 -B tools/ff4_concord.py --root ROOT --check              # rebuild every pair from the owner's files and compare with data/ff4_concord.json
  python3 -B tools/ff4_concord.py --root ROOT --build              # write the file again (versions whose files are missing keep their stored pairs)
  python3 -B tools/ff4_concord.py --summary                        # the stored pairs: how many, how proven
  python3 -B tools/ff4_concord.py --of songs 39                    # one number of the lead version in every other version
  python3 -B tools/ff4_concord.py --of maps 36 --from gba-usa      # ... counted in another version's numbers

ROOT holds `Analysis/ff4/` with the folders snes, psx, wsc, gba, imode, s-appli, nds as the owner keeps them; single files: --snes --easy --usa --psx
--wsc --gba --phone (several) --nds. The lead version is the Japanese Super Famicom cartridge: every other number is told as a number of it.

A pair is one of five kinds. `groups`: number there -> several of the lead, the surest first (a script that plays several events). `same`: the first N rows have the lead's numbers, shown by the values that are equal. `to`: a list, lead number ->
number there. `from`: number there -> lead number (when several of a version are one of the lead). `file`: the pairs already stand in another
data file of this repository and are read from there. `between` holds pairs of two versions that the lead has no number for (Advance's scripts
and texts on the PSP disc). The file holds numbers and names of the owner's files only. Evidence: docs/games/ff4-concord.md.
Read-only; standard library only.
"""
import argparse, glob, json, os, re, sys, zlib
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
DATA = os.path.join(HERE, '..', 'data', 'ff4_concord.json')
LEAD = 'snes-japan'
EDITIONS = {                                                                  # name: (what it is, option, pattern below ROOT/Analysis/ff4)
    'snes-japan': ('Super Famicom, Japan', 'snes', 'snes/Final Fantasy IV (Japan).sfc'),
    'snes-easy': ('Super Famicom, Easy Type', 'easy', 'snes/Final Fantasy IV - Easy Type (Japan).sfc'),
    'snes-usa': ('Super NES, USA 1.1 (Final Fantasy II)', 'usa', 'snes/Final Fantasy II (USA) (Rev 1).sfc'),
    'psx-usa': ('PlayStation, USA (Final Fantasy Chronicles)', 'psx', 'psx/*.chd'),
    'wsc-japan': ('WonderSwan Color, Japan', 'wsc', 'wsc/*.wsc'),
    'gba-usa': ('Game Boy Advance, USA', 'gba', 'gba/*.gba'),
    'phone-japan': ('Japanese phones (i-mode, S!-appli)', 'phone', '[is]*/**/*'),
    'psp-usa': ('PSP, The Complete Collection, USA', 'psp', 'psp/PAC0.BIN'),
    'nds-usa': ('Nintendo DS, USA (the 3D remake)', 'nds', 'nds/*.nds'),
}
KINDS = ('monsters', 'items', 'spells', 'characters', 'formations', 'maps', 'songs', 'messages', 'events', 'shops')
SONGS = range(1, 56)                                                          # the songs of the cartridge; 0 is silence, what follows 55 is sounds
SURE, LIKELY = 0.5, 0.25                                                      # share of a melody two songs must have in common: HIGH, MEDIUM


def load():
    with open(DATA, encoding='utf-8') as f: return json.load(f)


def other(name):
    """A data file of this repository, `FILE#KEY`."""
    path, _, key = name.partition('#')
    with open(os.path.join(HERE, '..', path), encoding='utf-8') as f: d = json.load(f)
    return d[key] if key else d


class Concord:
    """The stored pairs. `to(kind, number, edition)` and `back(kind, number, edition)` between the lead version and another."""
    def __init__(self, data=None): self.d = data or load(); self._files = {}

    def pair(self, kind, edition): return self.d['kinds'][kind]['editions'].get(edition)

    def _table(self, kind, edition):
        """({lead: [numbers there]}, {there: lead}) for a pair that is not `same`."""
        key = (kind, edition)
        if key not in self._files:
            p = self.pair(kind, edition); fwd, rev = {}, {}
            if 'to' in p: rev = None; fwd = {i: [v] for i, v in enumerate(p['to']) if v is not None}
            elif 'from' in p: rev = {(int(k) if k.lstrip('-').isdigit() else k): v for k, v in p['from'].items()}
            elif 'groups' in p:                                                                  # one there plays several of the lead: the first is the surest
                rev = {(int(k) if k.lstrip('-').isdigit() else k): v[0] for k, v in p['groups'].items()}
                for k, v in p['groups'].items():
                    for x in v: fwd.setdefault(x, []).append(int(k) if k.lstrip('-').isdigit() else k)
            elif 'file' in p:
                raw = other(p['file']); via = p.get('via')
                if p.get('reads') == 'to': rev = None; fwd = {i: [v] for i, v in enumerate(raw['to'] if isinstance(raw, dict) else raw) if v is not None}
                elif p.get('reads') == 'groups':                                                 # name there -> numbers of the lead, written '1,5-7'
                    rev = None
                    for k, v in raw['of'].items():
                        for part in v.split(','):
                            a, _, b = part.partition('-')
                            for i in range(int(a), int(b or a) + 1): fwd.setdefault(i, []).append(k)
                else:
                    rev = {}
                    for k, v in raw.items():
                        k = int(k) if k.lstrip('-').isdigit() else k; v = v[0] if isinstance(v, list) else v
                        if isinstance(k, int) and k >= p.get('only_below', 1 << 30): continue
                        if via: v, k = k, v                                                      # the file tells number of `via` -> name there
                        rev[k] = v
                    if via: rev = {k: self.back(kind, v, via) for k, v in rev.items() if self.back(kind, v, via) is not None}
            if rev is not None and 'groups' not in p:
                for k, v in rev.items(): fwd.setdefault(v, []).append(k)
            elif rev is None: rev = {x: i for i, v in fwd.items() for x in v}
            self._files[key] = (fwd, rev)
        return self._files[key]

    def to(self, kind, number, edition):
        """The numbers of `edition` that are number `number` of the lead: a list, empty when none is known."""
        if edition == LEAD: return [number]
        p = self.pair(kind, edition)
        if p is None: return []
        if 'same' in p: return [number + p.get('shift', 0)] if 0 <= number - p.get('first', 0) < p['same'] else []
        return list(self._table(kind, edition)[0].get(number, []))

    def back(self, kind, number, edition):
        """The lead's number of a number of `edition`, or None."""
        if edition == LEAD: return number
        p = self.pair(kind, edition)
        if p is None: return None
        if 'same' in p: n = number - p.get('shift', 0); return n if 0 <= n - p.get('first', 0) < p['same'] else None
        return self._table(kind, edition)[1].get(number)

    def across(self, kind, number, edition=LEAD):
        """{edition: [numbers]} of one thing, told by its number in any version."""
        lead = self.back(kind, number, edition)
        return {} if lead is None else {e: self.to(kind, lead, e) for e in self.d['kinds'][kind]['editions'] | {LEAD: 0}}


# ---------------------------------------------------------------- the versions as lists of values that can be compared

def _monster(m): return (m['level'], m['hp'], m['exp'])
def _spell(w): return (w['mp'], w['power'], w['hit'])


class Cartridge:
    """A Super Famicom cartridge, or the PlayStation disc read as one."""
    def __init__(self, path, disc=False):
        import ff4_rom, ff4_snes_media
        if disc: import ff4_psx; self.r = ff4_psx.Media(path)
        else: self.r = ff4_snes_media.Media(path)
        self.disc = disc

    def monsters(self): return [_monster(self.r.monster(i)) for i in range(224)]
    def items(self): return [self.r.price(i) for i in range(256)]
    def spells(self): return [_spell(self.r.fields('spells', i)) for i in range(176)]
    def characters(self): return [(lambda w: (w['level'], w['max_hp'], w['max_mp'], w['strength'], w['agility'], w['vitality'], w['wisdom'], w['will']))(self.r.fields('members', i)) for i in range(14)]

    def formations(self):
        out = []
        for i in range(512):
            f = self.r.fields('formations', i); c = f['counts']
            out.append(tuple(sorted(m for m, k in zip((f['monster_a'], f['monster_b'], f['monster_c']), (c >> 6 & 3, c >> 4 & 3, c >> 2 & 3)) for _ in range(k) if m != 255)))
        return out

    def maps(self): return [zlib.crc32(bytes(str(self.r.layout(m)[0]), 'ascii')) for m in range(384)]

    def songs(self):
        if self.disc: return None                                             # the disc plays recordings under the cartridge's numbers
        import song_match
        return {i: song_match.song(self.r.song_midi(i)) for i in SONGS}

    def roles(self):
        """Songs the program names itself: the three worlds and the three kinds of battle."""
        return [self.r.row(t, i)[0] for t in ('world_songs', 'battle_songs') for i in range(3)]


class Handheld:
    """WonderSwan Color and Advance: the same tables under the same names."""
    def __init__(self, path, wsc):
        import ff4_wsc, ff4_gba
        self.r = (ff4_wsc if wsc else ff4_gba).Rom(path); self.wsc = wsc; self.path = path

    def monsters(self): return [_monster(self.r.row('monsters', i)) for i in range(self.r.count('monsters'))]
    def items(self): return [self.r.row('items', i)['price'] for i in range(self.r.count('items'))]
    def spells(self): return [_spell(self.r.row('spells', i)) for i in range(self.r.count('spells'))]
    def characters(self): return [(lambda w: tuple(w[k] for k in ('level', 'hp', 'mp', 'strength', 'agility', 'vitality', 'wisdom', 'will')))(self.r.row('members', i)) for i in range(self.r.count('members'))]

    def formations(self):
        n = 512 if self.wsc else self.r.count('formations'); out = []
        for i in range(n):
            f = self.r.formation(i); out.append(tuple(sorted(x[1] for x in f[3])) if self.wsc else tuple(sorted(x[0] for x in f)))
        return out

    def songs(self):
        import song_match
        if self.wsc: import ff4_wsc_media; s = ff4_wsc_media.Sound(self.path); return {i: song_match.song(s.midi(i)) for i in range(151, 207)}
        import ff4_gba_media; m = ff4_gba_media.Media(self.path); return {i: song_match.song(m.song_midi(i)) for i in range(m.MUSIC, m.NSONGS)}


def made_names(rom):
    """{song: the makers' name} of Advance's songs 151 to 197 (a list of names at C948C, each filled up to four bytes)."""
    b = rom.b; p = 0xC948C; out = {}
    for k in range(47):
        e = b.index(0, p); out[151 + k] = b[p:e].decode('ascii'); p = (e + 4) & ~3
    return out


class Psp:
    """The PSP disc, or the folder with its PAC0.BIN and PAC1.BIN. Its tables of Final Fantasy IV lie inside the encrypted program and are not read."""
    def __init__(self, path):
        import ff4_psp
        self.a = ff4_psp.Archive(os.path.dirname(path) if os.path.basename(path).upper() == 'PAC0.BIN' else path); self.t = ff4_psp.Texts(self.a)

    def monster_names(self, n): return [self.t.name('monsters', i) for i in range(n)]
    def songs(self): return sorted(p[6:-4] for p in self.a.files if p.startswith('sound/') and p.count('/') == 1 and p.endswith('.at3'))
    def songs_old(self): return sorted(p[10:-4] for p in self.a.files if p.startswith('sound/SFC/') and p.endswith('.at3'))


class Phone:
    """The phone versions: every dumped file the owner has. Tables are the same in all; each dump holds some of the songs."""
    def __init__(self, paths):
        import ff4_phone
        self.paths = sorted(paths); self.a = None
        for p in self.paths:
            try: packs = ff4_phone.open_file(p)
            except Exception: continue
            if packs and self.a is None: self.a = packs[0][1]
        self.m = ff4_phone

    def _rows(self, what): r = getattr(self.m, what)(self.a); return r[0] if isinstance(r, tuple) else r
    def monsters(self): return [_monster(m) for m in self._rows('monsters')]
    def items(self): return [m['price'] for m in self._rows('items')]
    def spells(self): return [_spell(m) for m in self._rows('spells')]
    def characters(self): return [(m['level'], m['hp']) for m in self._rows('members')]

    def songs(self):
        import mfi, song_match
        out = {}
        for p in self.paths:
            if not p.lower().endswith('.sp'): continue
            for name, b in mfi.archive(p).items():
                if '_song_' in name:
                    try: out.setdefault(int(name.rsplit('_', 1)[1]), song_match.song(mfi.Song(b).midi()))
                    except Exception: pass
        return out


class Remake:
    def __init__(self, path):
        import ff4_nds
        self.g = ff4_nds.Game(path)

    def formations(self): return {n: tuple(sorted(ms)) for n, ms, _r in self.g.parties()}

    def songs(self):
        import ff4_nds_media, nds_sound, song_match
        s = ff4_nds_media.Sounds(self.g); out = {}
        for number, _name, _title in s.songs():
            try: out[number] = song_match.song(nds_sound.midi(s.archives['BGM'].sequence(number)[0]))
            except Exception: out[number] = []
        return out


# ---------------------------------------------------------------- the pairs

def same(a, b, by, first=0):
    """Two lists under the same numbers: how many rows are equal."""
    n = min(len(a), len(b)); p = {'same': n, 'equal': [sum(x == y for x, y in zip(a[first:n], b[first:n])), n - first], 'by': by}
    if len(b) > n: p['more'] = len(b) - n
    if first: p['measured_from'] = first
    return p


def confidence(p):
    e, n = p['equal']; p['confidence'] = 'HIGH' if e >= 0.9 * n else 'MEDIUM' if e >= 0.6 * n else 'LOW'; return p


def by_value(a, b, by):
    """Rows of two lists paired by their values where a value stands once in both."""
    ca, cb = Counter(a), Counter(b); where = {v: i for i, v in enumerate(b)}
    to = [where[v] if ca[v] == 1 and cb.get(v) == 1 else None for v in a]; sure = sum(v is not None for v in to)
    left = [i for i, v in enumerate(to) if v is None]; free = [j for j in range(len(b)) if j not in to]                 # what is left: by the first two values alone
    for i in left:
        hits = [j for j in free if tuple(b[j][:2]) == tuple(a[i][:2])] if isinstance(a[i], tuple) else []
        if hits and sum(tuple(a[k][:2]) == tuple(a[i][:2]) for k in left) == 1: to[i] = hits[0]; free.remove(hits[0])
    p = {'to': to, 'equal': [sure, len(a)], 'by': by}
    if sum(v is not None for v in to) > sure: p['likely'] = [i for i in left if to[i] is not None]; p['by'] += '; `likely`: of the rows left over, the first with the same first two values'
    return p


def songs(A, B, roles=()):
    """Songs paired by their melodies (tools/song_match.py). `to` holds every song of A; `sure` those that share half a melody or more."""
    import song_match
    A = {k: v for k, v in A.items() if v}; B = {k: v for k, v in B.items() if v}
    sure = song_match.marry(A, B, SURE); rest = song_match.marry({k: v for k, v in A.items() if k not in sure}, {k: v for k, v in B.items() if k not in {m for m, _s, _w in sure.values()}}, LIKELY)
    to = [None] * (max(SONGS) + 1)
    for k, (m, _s, _w) in {**sure, **rest}.items(): to[k] = m
    p = {'to': to, 'equal': [len(sure), len(A)], 'likely': sorted(rest), 'by': 'the steps of the melodies: half or more of the figures of one track in common; `likely`: a quarter or more among what was left'}
    p['confidence'] = 'HIGH'
    if all(v in (None, k) for k, v in enumerate(to)) and not rest: p = {'same': len(SONGS), 'first': SONGS[0], 'equal': [len(sure), len(A)], 'by': 'the steps of the melodies, song by song (the rest are too short to tell)', 'confidence': 'HIGH'}
    return p


def formations_remake(old, new, monster):
    """Battles of the cartridge in the remake: the same monsters in the same numbers, by data/ff4_editions.json. Where several are alike, in their order."""
    where = {}
    for n, ms in sorted(new.items()): where.setdefault(ms, []).append(n)
    seen = Counter(); to = []; one = 0; many = 0
    for ms in old:
        t = tuple(sorted(monster[m] for m in ms)) if ms and all(m < len(monster) and monster[m] is not None for m in ms) else None
        c = where.get(t, []) if t else []; k = seen[t]; seen[t] += 1 if c else 0
        same_count = sum(1 for o in old if o == ms)
        if len(c) == 1 and same_count == 1: to.append(c[0]); one += 1
        elif c and len(c) == same_count: to.append(c[k]); many += 1
        else: to.append(None)
    return {'to': to, 'equal': [one, len(old)], 'in_order': many, 'by': 'the same monsters in the same numbers; `in_order`: several battles alike on both sides in equal number, paired in their order (MEDIUM)', 'confidence': 'HIGH'}


def find(root, pattern):
    hits = sorted(p for p in glob.glob(os.path.join(root, 'Analysis', 'ff4', pattern), recursive=True) if os.path.isfile(p))
    return hits


def build(files, old=None):
    """The whole file from the versions at hand; pairs of the others are kept from `old`."""
    lead = Cartridge(files[LEAD]); E = {}
    for name in ('snes-easy', 'snes-usa'):
        if name in files: E[name] = Cartridge(files[name])
    if 'psx-usa' in files: E['psx-usa'] = Cartridge(files['psx-usa'], True)
    for name in ('wsc-japan', 'gba-usa'):
        if name in files: E[name] = Handheld(files[name], name == 'wsc-japan')
    if 'phone-japan' in files: E['phone-japan'] = Phone(files['phone-japan'])
    if 'nds-usa' in files: E['nds-usa'] = Remake(files['nds-usa'])
    psp = Psp(files['psp-usa']) if 'psp-usa' in files else None
    kinds = {k: {'rows': 0, 'editions': dict((old or {}).get('kinds', {}).get(k, {}).get('editions', {}))} for k in KINDS}
    L = {k: getattr(lead, k)() for k in ('monsters', 'items', 'spells', 'characters', 'formations', 'maps')}; S = lead.songs()
    for k, v in L.items(): kinds[k]['rows'] = len(v)
    kinds['songs']['rows'] = len(SONGS); kinds['songs']['first'] = SONGS[0]
    values = {'monsters': 'level, HP and experience', 'items': 'the price', 'spells': 'MP, power and chance to hit', 'characters': 'level, HP, MP and five stats at the start',
              'formations': 'the monsters and how many of each', 'maps': 'the squares of the map'}
    monster = other('data/ff4_editions.json#monsters')['to']
    for name, e in E.items():
        for k in ('monsters', 'items', 'spells', 'formations', 'maps'):
            if isinstance(e, Remake) or not hasattr(e, k): continue
            kinds[k]['editions'][name] = p = confidence(same(L[k], getattr(e, k)(), values[k], 1 if k in ('items', 'spells') else 0))
            if isinstance(e, Cartridge): p['confidence'] = 'HIGH'; p['by'] += '; the same program reads the same tables at the same places, rows that differ were changed for this version (docs/games/ff4-snes-editions.md)'
        if isinstance(e, Phone): c = by_value([x[:2] for x in L['characters']], e.characters(), 'level and HP at the start, where both stand once'); c['confidence'] = 'MEDIUM'; kinds['characters']['editions'][name] = c
        elif isinstance(e, Handheld): c = by_value(L['characters'], e.characters(), values['characters'] + ', where both stand once'); kinds['characters']['editions'][name] = confidence(c)
        elif not isinstance(e, Remake): kinds['characters']['editions'][name] = confidence(same(L['characters'], e.characters(), values['characters']))
        s = e.songs() if hasattr(e, 'songs') else None
        if s is not None: kinds['songs']['editions'][name] = songs(S, s)
        elif isinstance(e, Cartridge): kinds['songs']['editions'][name] = {'same': len(SONGS), 'first': SONGS[0], 'equal': [sum(a == b for a, b in zip(lead.roles(), e.roles())), 6], 'by': 'the songs of the three worlds and the three kinds of battle; the disc plays recordings under the numbers of the cartridge (docs/games/ff4-psx.md)', 'confidence': 'HIGH'}
        if isinstance(e, Remake): kinds['formations']['editions'][name] = formations_remake(L['formations'], e.formations(), monster)
    # pairs that stand in other files of this repository
    files_ = {('monsters', 'nds-usa'): ('data/ff4_editions.json#monsters', 'to', 'tools/ff4_editions.py --check: values of both sides beside each other'),
              ('items', 'nds-usa'): ('data/ff4_editions.json#things', 'to', 'tools/ff4_editions.py --check'), ('spells', 'nds-usa'): ('data/ff4_editions.json#spells', 'to', 'tools/ff4_editions.py --check'),
              ('characters', 'nds-usa'): ('data/ff4_editions.json#members', 'to', 'tools/ff4_editions.py --check; the list is told by the number of a member less 1, not by a starting record'),
              ('maps', 'nds-usa'): ('data/ff4_editions.json#places', 'groups', 'a place of the remake (first letters of its maps) holds these maps: chests, shops and battles compared by tools/ff4_editions.py'),
              ('maps', 'gba-usa'): ('data/ff4_gba_snes.json#maps', 'from', 'doors and chests that lie alike, then the pictures laid on each other (tools/ff4_gba_snes.py)'),
              ('maps', 'phone-japan'): ('data/ff4_phone_snes.json#maps', 'from', 'what is said there, else the name (tools/ff4_phone_snes.py)')}
    for (k, name), (f, reads, by) in files_.items():
        raw = other(f); n = sum(v is not None for v in raw['to']) if reads == 'to' else len(raw['of'] if reads == 'groups' else raw)
        kinds[k]['editions'][name] = {'file': f, 'reads': reads, 'equal': [n, len(raw['to']) if reads == 'to' else n], 'by': by, 'confidence': 'MEDIUM' if reads == 'groups' or name == 'phone-japan' else 'HIGH'}
    g = kinds['maps']['editions']
    if 'wsc-japan' in E:
        import ff4_wsc
        heads = next(x for x in ff4_wsc.compare(E['wsc-japan'].r, E['gba-usa'].r) if x[0] == 'map headers') if 'gba-usa' in E else ('', 0, 0)
        g['wsc-japan'] = {'file': 'data/ff4_gba_snes.json#maps', 'reads': 'from', 'only_below': 350, 'equal': [heads[1], heads[2]], 'by': 'the maps have the numbers of Advance (file 1000 + number); headers, doors, chests and battles equal to Advance (tools/ff4_wsc.py)', 'confidence': 'HIGH'}
    g['psp-usa'] = {'file': 'data/ff4_psp.json#scenes', 'reads': 'from', 'via': 'gba-usa', 'equal': [len(other('data/ff4_psp.json#scenes')), 499], 'by': 'size and the squares one can walk on, against the maps of Advance (docs/games/ff4-psp.md); not run again here', 'confidence': 'MEDIUM'}
    if psp and 'gba-usa' in E:                                                  # the PSP disc against Advance, which it was made from
        g = E['gba-usa'].r; letters = lambda t: re.sub(r'[^a-z0-9]', '', (t or '').lower()); n = g.count('monsters'); names = psp.monster_names(n)
        kinds['monsters']['editions']['psp-usa'] = {'same': kinds['monsters']['rows'], 'more': n - kinds['monsters']['rows'], 'equal': [sum(letters(names[i]) == letters(g.name('monsters', i)) for i in range(n)), n],
                                                    'by': 'the English name of Advance under the same number (the others were translated anew); pictures are filed by this number', 'confidence': 'HIGH'}
        made = made_names(g); there = set(psp.songs()); to = kinds['songs']['editions']['gba-usa']['to']; back = {v: k for k, v in enumerate(to) if v is not None}
        pairs = {name: back[v] for v, name in made.items() if name in there and v in back}
        kinds['songs']['editions']['psp-usa'] = {'from': pairs, 'equal': [sum(name in there for name in made.values()), len(made)], 'old_style': sum(name in set(psp.songs_old()) for name in pairs),
                                                 'by': "the files bear the makers' names that Advance keeps for its songs 151 to 197; `equal`: names of Advance that are a file here; `old_style`: paired songs that also stand in the Super Famicom style", 'confidence': 'HIGH'}
    between = dict((old or {}).get('between', {}))
    if 'wsc-japan' in E and 'gba-usa' in E:                                    # what is said, and the events that say it (tools/ff4_events.py)
        import ff4_events as V
        j, w, g = lead.r, E['wsc-japan'].r, E['gba-usa'].r; texts, where = V.lead_messages(j); sure, parts, uneven, likely = V.wsc_gba(w, g); wg = {**likely, **sure}; to, how = V.snes_wsc(texts, V.wsc_texts(w, wg))
        kinds['messages']['rows'] = len(texts); kinds['events']['rows'] = 256; m = kinds['messages']['editions']; found = sum(v is not None for v in to)
        m['wsc-japan'] = {'to': to, 'equal': [found, how['long']], 'by': 'the same Japanese letters, names and marks left out (%d), inside a longer text (%d) or page by page (%d); `equal` of the messages long enough to tell. A number of 65536 or more is the place of a text the scripts name by its place' % (how.get('same', 0), how.get('inside', 0), how.get('pages', 0)), 'confidence': 'HIGH'}
        m['gba-usa'] = {'to': [wg.get(v) if v is not None else None for v in to], 'equal': [sum(v is not None and v in sure for v in to), found], 'likely': [n for n, v in enumerate(to) if v is not None and v in likely and v not in sure],
                        'by': "through WonderSwan Color: the scripts of the same person of the same map, followed along the jumps and the scripts they hand on; %d parts show texts equal in number and are paired in their order; in %d parts Advance shows more texts, and those are laid beside each other by their length (`likely`). `equal` of the messages found in WonderSwan Color" % (parts, uneven), 'confidence': 'HIGH'}
        said = V.events(j, where); groups, thread = V.events_gba(j, g, said, to, wg); everywhere = sorted(e for e, v in V.starts(j).items() if len({x for x, _ in v}) >= V.EVERYWHERE)
        kinds['events']['everywhere'] = everywhere; kinds['events']['found_by'] = {t: sorted(e for e, x in thread.items() if x == t) for t in sorted(set(thread.values()))}
        kinds['events']['editions']['gba-usa'] = {'groups': {str(k): v for k, v in groups.items()}, 'equal': [len(thread), 256 - len(everywhere)],
                                                  'by': 'a script of Advance plays the events whose messages it says (two of them, or one that no other two events say; or all an event says), or whose battle or shop only that event has; `equal` of the events that are not routines of all people (`everywhere`). `found_by` says which thread found each', 'confidence': 'MEDIUM'}
        shop = V.shops(j, g); kinds['shops']['rows'] = 64
        kinds['shops']['editions']['gba-usa'] = {'to': shop, 'equal': [sum(v is not None for v in shop), sum(any(x != 255 for x in j.row('shops', i)) for i in range(64))], 'by': 'the shop with the same wares (items have the same numbers); `equal` of the rows that sell something', 'confidence': 'HIGH'}
        if psp:
            import ff4_psp
            sp, tp = V.gba_psp(g, ff4_psp.Scripts(psp.a)); between['gba-usa>psp-usa'] = {'scripts': {str(k): v for k, v in sp.items()}, 'texts': {str(k): v for k, v in tp.items()}}
            m['psp-usa'] = {'to': [tp.get(wg.get(v)) if v is not None else None for v in to], 'equal': [sum(v is not None and wg.get(v) in tp for v in to), sum(v is not None and v in wg for v in to)],
                            'by': "through Advance: the disc holds Advance's scripts renumbered (%d of 1241 laid beside each other in their order), texts paired command by command (%d); the same number in English, French and Japanese. `equal` of the messages found in Advance" % (len(sp), len(tp)), 'confidence': 'HIGH'}
            kinds['events']['editions']['psp-usa'] = {'groups': {str(sp[k]): v for k, v in groups.items() if k in sp}, 'equal': [len({e for k, v in groups.items() if k in sp for e in v}), len(thread)], 'by': "the script of the disc that is Advance's; `equal` of the events found in Advance", 'confidence': 'MEDIUM'}
    whole = {'lead': LEAD, 'kinds': kinds}; c = Concord(whole)
    for k in KINDS:
        for name, p in kinds[k]['editions'].items():
            if 'same' not in p: p['paired'] = sum(bool(c.to(k, n, name)) for n in range(kinds[k]['rows'] + kinds[k].get('first', 0)))
    return {'about': 'Final Fantasy IV: the numbers of every version told as numbers of the Japanese Super Famicom cartridge. Numbers and names of files only; made and checked by tools/ff4_concord.py. Evidence: docs/games/ff4-concord.md',
            'lead': LEAD, 'editions': {k: v[0] for k, v in EDITIONS.items()}, 'kinds': kinds, 'between': between}


def wanted(a):
    files = {}
    for name, (_what, option, pattern) in EDITIONS.items():
        if option is None: continue
        given = getattr(a, option)
        hits = ([given] if isinstance(given, str) else given) or (find(a.root, pattern) if a.root else [])
        if name == 'phone-japan': hits = [h for h in hits if h.lower().endswith(('.sp', '.jar'))]
        if hits: files[name] = hits if name == 'phone-japan' else hits[0]
    return files


def summary(d):
    for k, kind in d['kinds'].items():
        print('%s (%d of the lead)' % (k, kind['rows']))
        for name, p in kind['editions'].items():
            how = 'same numbers, %d' % p['same'] if 'same' in p else 'list' if 'to' in p else 'by ' + p['file'] if 'file' in p else 'groups' if 'groups' in p else 'from'
            print('  %-12s %-6s %4d of %-4d %s%s%s%s' % (name, p['confidence'], *p['equal'], how, ', %d more there' % p['more'] if p.get('more') else '', ', %d likely' % len(p['likely']) if p.get('likely') else '',
                                                       ', %d of the lead have a partner' % p['paired'] if 'paired' in p else ''))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--root')
    for _name, (_w, option, _p) in EDITIONS.items():
        if option: ap.add_argument('--' + option, nargs='+' if option == 'phone' else None)
    for x in ('check', 'build', 'summary'): ap.add_argument('--' + x, action='store_true')
    ap.add_argument('--of', nargs=2, metavar=('KIND', 'NUMBER')); ap.add_argument('--from', dest='edition', default=LEAD)
    a = ap.parse_args()
    if a.summary: summary(load()); return 0
    if a.of:
        n = int(a.of[1]) if a.of[1].lstrip('-').isdigit() else a.of[1]
        for e, v in Concord().across(a.of[0], n, a.edition).items(): print('%-12s %s' % (e, ', '.join(map(str, v)) or '-'))
        return 0
    files = wanted(a)
    if LEAD not in files: ap.error('the Japanese cartridge is needed: --snes or --root')
    old = load() if os.path.exists(DATA) else None; new = build(files, old)
    if a.build:
        with open(DATA, 'w', encoding='utf-8') as f: json.dump(new, f, ensure_ascii=False, separators=(',', ':')); f.write('\n')
        summary(new); return 0
    bad = 0
    for k in KINDS:
        for name, p in new['kinds'][k]['editions'].items():
            ok = old is not None and old['kinds'][k]['editions'].get(name) == p; bad += not ok
            print('%s %-10s %-12s %d of %d, %s' % ('ok  ' if ok else 'FAIL', k, name, *p['equal'], p['confidence']))
    c = Concord(new); loops = [(k, e, n) for k in KINDS for e in new['kinds'][k]['editions'] for n in range(new['kinds'][k]['rows']) for x in c.to(k, n, e) if 'file' not in new['kinds'][k]['editions'][e] and (c.back(k, x, e) is None or x not in c.to(k, c.back(k, x, e), e))]
    print('%s every pair read forward and back names the same partner (%d do not)' % ('ok  ' if not loops else 'FAIL', len(loops))); bad += bool(loops)
    print('versions read: ' + ', '.join(files)); return 1 if bad else 0


if __name__ == '__main__': sys.exit(main())
