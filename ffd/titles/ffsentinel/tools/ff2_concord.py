#!/usr/bin/env python3
"""Final Fantasy II: one concordance of its versions. Which monster, thing, spell, member, battle, shop, map, chest, scene or person, message, word to learn and song of one is which of another.

  python3 -B tools/ff2_concord.py --root ROOT --check              # rebuild every pair from the owner's files and compare with data/ff2_concord.json
  python3 -B tools/ff2_concord.py --root ROOT --build              # write the file again (versions whose files are missing keep their stored pairs)
  python3 -B tools/ff2_concord.py --summary                        # the stored pairs: how many, how proven
  python3 -B tools/ff2_concord.py --of items 172                   # one number of the lead version in every other version
  python3 -B tools/ff2_concord.py --of events 543 --from psx-usa   # and one of another version

ROOT holds `Analysis/ff2/` with the folders nes, wsc, psx, gba, imode, psp, android_old, and `Analysis/ff1/` for the files that hold both games; single files have options of their own.
The lead version is the Japanese Famicom cartridge. The file has the form of data/ff4_concord.json (tools/ff4_concord.py reads it) and holds numbers only.

This game is kinder than the first: things, spells, monsters, battles, shops and chests keep the Famicom's numbers to the last version, but for two tomes that the PSP put in between. New are the numbers of maps
(every room became one), of scripts, of lines from 256 on and of songs; each version's reader tells the step from the one before. What the WonderSwan Color made of the 26 scenes is found by their words and battles.
Evidence: docs/games/ff2-concord.md. Read-only; standard library only.
"""
import collections, functools, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import ff4_concord as base
import ff1_concord as first
from ff1_concord import same, differ

DATA = os.path.join(HERE, '..', 'data', 'ff2_concord.json')
LEAD = 'nes-japan'
LEAD_SUM, LEAD_NAME = 0xD29DB3C7, 'the Japanese cartridge of Final Fantasy II alone'
EDITIONS = {'nes-japan': ('Famicom, Japan', 'nes', ('nes/Final Fantasy II (Japan).nes',)),
            'nes-collection': ('Famicom, Final Fantasy I, II (Japan, 1994), its second game', 'collection', ('nes/*I, II*.nes', '../ff1/nes/*I, II*.nes')),
            'nes-prototype': ('NES, the American version that was never sold', 'prototype', ('nes/*Proto*.nes',)),
            'wsc-japan': ('WonderSwan Color, Japan', 'wsc', ('wsc/*.wsc',)),
            'psx-usa': ('PlayStation, USA (Final Fantasy Origins)', 'psx', ('psx/*.chd', '../ff1/psx/*.chd')),
            'gba-usa': ('Game Boy Advance, USA (Dawn of Souls)', 'gba', ('gba/*.gba', '../ff1/gba/*.gba')),
            'imode': ('i-mode phones, Japan (2005): the dump of the P900iV; the two are one game', 'imode', ('imode/P900iV/*.sp', 'imode/*/*.sp')),
            'android-old': ('Android, version 6.2 of the old app: the archive of its files, with the app (--android-app)', 'android', ('android_old/*cache*.zip', 'android_old/*.obb')),
            'psp-europe': ('PSP, Europe (20th Anniversary Edition); its closed program is lent the tables of the Android app', 'psp', ('psp/*.chd',))}
NEEDS = {**{e: ('wsc-japan',) for e in ('psx-usa', 'gba-usa', 'imode')}, **{e: ('wsc-japan', 'android-app') for e in ('android-old', 'psp-europe')}}    # what else must be there to pair a version
CARTRIDGES = ('nes-collection', 'nes-prototype')
KINDS = ('monsters', 'items', 'magic', 'attacks', 'characters', 'formations', 'shops', 'maps', 'chests', 'events', 'messages', 'words', 'songs')
THINGS, SPELLS, ATTACKS, MEMBERS, MAPS, WORLD, SCENES, PERSON, WORDS = 192, 40, 30, 9, 256, 256, 26, 1000, 15
FIGURES = 224                                                  # kinds of person from here on are things that stand on a map: speaking to them does nothing (0E:8ED0)
LINES = (('lines', 256, 0), ('more', 256, 256), ('scenes', 81, 512))          # the lead's three lists in one row of numbers
FIELDS = {'monsters': ('acts', 'hp', 'mp', 'hits', 'accuracy', 'attack', 'touch', 'evade_count', 'evade_chance', 'defence', 'magic_count', 'magic_chance', 'kinds', 'resists', 'weak', 'fear', 'absorbs', 'rewards'),
          'weapons': ('kind', 'chance', 'power', 'evade', 'magic_penalty', 'elements', 'strong_against', 'touch'), 'armour': ('defence', 'weight', 'magic_penalty', 'resists', 'raises', 'magic_defence'),
          'spells': ('kind', 'chance', 'power', 'elements', 'states'), 'characters': ('hp', 'mp', 'strength', 'agility', 'stamina', 'intelligence', 'spirit', 'magic_power', 'weapons')}


BUILT = set()                                                  # the versions that the last build read


def load():
    with open(DATA, encoding='utf-8') as f: return json.load(f)


class Concord(first.Concord):
    """`to`, `back` and `across` as in tools/ff4_concord.py, over data/ff2_concord.json."""
    def __init__(self, data=None): self.d = data or load(); self._files = {}


# ---------------------------------------------------------------- the lead
class Lead:
    def __init__(self, rom):
        import ff2_nes_media, ff2_nes_people, ff2_nes_scenes
        self.r = rom; self.media = ff2_nes_media.Maps(rom); self.walk = ff2_nes_people.Walk(rom); self.scenes = ff2_nes_scenes.Scenes(rom); self._marks = {}

    def monster(self, i): m = self.r.monster(i); return {**m, 'acts': 255 if m['acts'] is None else m['acts']}
    def fight(self, i): return self.r.formation(i & 0x7F, i > 0x7F)
    def gear(self, i):
        for t, a, n in (('weapons', 0x30, 64), ('armour', 0x70, 41)):
            if a <= i < a + n: return t, i - a
        return None, 0
    def goods(self, i): r = self.r.row('shops', i); return [(r['thing_%d' % k], self.r.price(r['price_%d' % k])) for k in range(4) if r['thing_%d' % k]]
    def holds(self, n): return self.r.chest(n)
    def marks(self, m): return self._marks.setdefault(m, self.media.marks(m))
    def chests(self): return {n for m in range(MAPS) for _x, _y, w, n in self.marks(m) if w == 'chest' and n}
    def met(self, m): r = self.r; return (r.row('map_chance', m)['below'], r.row('map_group', m)['group'])
    def song(self, m): return self.r.b[0x2000 + 16 * m + 15] & 0x3F                                          # byte 15 of a map's 16 (0F:D0C9)
    def words(self, i): return next(self.r.text(t, i - a) for t, n, a in LINES if a <= i < a + n)

    def midi(self, n):
        import ff2_nes_sound
        from ff3_nes_sound import midi, FRAMES
        s = ff2_nes_sound.Sound(self.r); p = ff2_nes_sound.Player(s, s.song(n)); p.run(1); return midi([(0, None, 'tempo', FRAMES * 60 / 24)] + p.events, p.ticks, (0, 1, 2))


# ---------------------------------------------------------------- the later versions: numbers of the WonderSwan Color -> their own
class Color:
    members, things = 10, 192

    def __init__(self, rom): self.r = rom
    def thing(self, n): return n
    def spell(self, n): return n
    def script(self, n): return n
    def line(self, n): return n
    def word_name(self, n): return self.r.name(240 + n).strip()
    def monster(self, i): return self.r.row('monsters', i)
    def fight(self, i): return self.r.formation(i & 0x7F, i > 0x7F)
    def gear(self, t, i): return self.r.row(t, i)
    def cast(self, i): return self.r.row('spells', i)
    def member(self, i): return self.r.member(i)
    def goods(self, i): return self.r.shop(i)[1]
    def holds(self, n): k, v = self.r.chest(n)[:2]; return ('gil' if k == 'gil' else 'thing', v)
    def met(self, m): return self.r.chance(m)
    def said(self, i): return self.r.line(i)
    def song(self, m): return self.r.header(m)['song']
    def count(self, t): return self.r.count(t)
    maps = 344
    def chests(self, m): import ff2_wsc; return sorted({w[4] for w in self.r.ways(m)[0] if w[3] in (0x4B, 'chest')})
    def persons(self, m): return [p[1] for p in self.r.people(m)[0]]


class Disc(Color):
    def script(self, n): return self.r.wsc_rewritten(n)
    def line(self, n): return self.r.wsc_line(n)
    def there(self, m): return m in self.r.maps()
    def chests(self, m): return super().chests(m) if self.there(m) else None
    def persons(self, m): return super().persons(m) if self.there(m) else None
    def song(self, m): return super().song(m) if self.there(m) else None


class Dawn(Disc):
    members = 14
    @property
    def maps(self): return len(self.r.maps())
    @property
    def things(self): return self.r.count('sales')
    def word_name(self, n): t = self.r.WORDS_AT + n - 1; return self.r.string(t).strip()
    def song(self, m): return self.r.song_entry(m)
    def script(self, n): i = self.disc.wsc_rewritten(n); return None if i is None else self.r.psx_script(i)
    def line(self, n): i = self.disc.wsc_line(n); return None if i is None else self.r.psx_line(i)


class Anniversary(Dawn):
    def thing(self, n): import ff2_psp; return ff2_psp.here('things', n)
    def spell(self, n): import ff2_psp; return ff2_psp.here('spells', n)


# ---------------------------------------------------------------- one kind after the other
def cartridge(L, there, name):
    C = Lead(there); out = {}; A, B = L.r, C.r; how = 'the same number; the same bytes in the table'
    def put(kind, rows, a, b, first=0, by=how, **extra):
        other = [i for i in range(first, rows) if a(i) != b(i)]; out[kind] = same(rows - first, [rows - first - len(other), rows - first], by, other, first=first, **extra)
    gear = lambda X: lambda i: (X.r.row(*X.gear(i)) if X.gear(i)[0] else None, X.r.price(i))
    put('monsters', 128, L.monster, C.monster); put('items', THINGS, gear(L), gear(C), 1)
    put('magic', SPELLS, lambda i: A.row('spells', i), lambda i: B.row('spells', i)); put('attacks', ATTACKS, lambda i: A.row('spells', 40 + i), lambda i: B.row('spells', 40 + i))
    member = lambda r: lambda i: {k: v for k, v in r.party(i).items() if k in FIELDS['characters']}; put('characters', MEMBERS, member(A), member(B))
    put('formations', 256, L.fight, C.fight, by=how + '; from 128 on the second numbers of the battle 128 lower'); put('shops', 28, L.goods, C.goods)
    other = [m for m in range(MAPS) if (L.media.squares(m), L.media.people(m), L.marks(m)) != (C.media.squares(m), C.media.people(m), C.marks(m))]; worlds = [[r.world_row(y)[0] for y in range(256)] for r in (A, B)]
    out['maps'] = {'to': [*range(MAPS), WORLD], 'equal': [MAPS - len(other) + (worlds[0] == worlds[1]), MAPS + 1], 'other': (other + ([WORLD] if worlds[0] != worlds[1] else []))[:40], 'more': 0, 'confidence': 'HIGH', 'by': 'the same number; the same squares, people and things on the ground. 256: the world, which has no number in the game'}
    put('chests', 256, L.holds, C.holds)
    stand = {k - PERSON for k in L.events if k >= PERSON}
    def persons(X, k):
        try: return X.walk.tree(X.walk.place(k)), X.r.person(k)[1]
        except Exception: return None
    scenes = [n for n in range(SCENES) if [s for _a, s in L.scenes.steps(n)[0]] != [s for _a, s in C.scenes.steps(n)[0]]]; other = [k for k in sorted(stand) if k < 192 and persons(L, k) != persons(C, k)]
    out['events'] = {'to': [*range(SCENES), *[None] * (PERSON - SCENES), *(PERSON + k if k in stand else None for k in range(FIGURES))], 'equal': [SCENES + len(stand) - len(scenes) - len(other), SCENES + len(stand)], 'other': (scenes + [PERSON + k for k in other])[:40], 'confidence': 'HIGH',
                     'by': 'a scene (0 to 25) and a kind of person (1000 on) keep their numbers; `equal`: the same steps, the same routine and lines. Kinds 224 to 255 are things that stand on a map and say nothing; they keep their numbers too and are not counted'}
    total = sum(n for _t, n, _a in LINES); mine, his = [L.words(i).strip() for i in range(total)], [C.words(i).strip() for i in range(total)]
    out['messages'] = same(total, [sum(bool(a) == bool(b) for a, b in zip(mine, his)), total], 'the same number: persons and scenes name their lines by it. `equal`: words on both sides or on neither; `words`: the very same words', [i for i in range(total) if bool(mine[i]) != bool(his[i])], words=sum(a == b for a, b in zip(mine, his)))
    out['words'] = same(WORDS, [sum(bool(B.name(240 + i).strip()) for i in range(1, WORDS + 1)), WORDS], 'the same number, 1 to 15: name 240 and the number', first=1)
    S = __import__('ff2_nes_sound'); a, b = S.Sound(A), S.Sound(B); n = len(L.song_numbers); other = [i for i in L.song_numbers if [[x[1:] for x in a.listing(p)] for p in a.song(i) if p] != [[x[1:] for x in b.listing(p)] for p in b.song(i) if p]]
    out['songs'] = same(max(L.song_numbers) + 1, [n - len(other), n], 'the same number; the same commands in all three voices', other); return out


def later(L, T, name, files):
    out = {}; lent = ' (read from the Android app, which lends its tables to the closed program of the disc)' if name == 'psp-europe' else ''; sure = 'MEDIUM' if lent else 'HIGH'; W = L.color
    other = differ(range(128), L.monster, T.monster, FIELDS['monsters']); out['monsters'] = same(128, [128 - len(other), 128], 'the same number; `equal`: rows whose 18 values are the same' + lent, other, T.count('monsters') - 128, confidence=sure)
    # things and spells
    to = [None] + [T.thing(i) for i in range(1, THINGS)]; other = []; n = 0
    for i in range(1, THINGS):
        t, k = L.gear(i)
        if t: n += 1; a, b = L.r.row(t, k), T.gear(t, k); other += [i] if any(a[f] != b[f] for f in FIELDS[t] if f in a and f in b) else []
    prices = collections.Counter()
    for s in range(28):
        mine, his = dict(L.goods(s)), dict(T.goods(s))
        for i, gil in mine.items():
            if to[i] in his: prices[i, gil == his[to[i]]] = 1
    good, sold = sum(1 for (_i, ok) in prices if ok), len({i for i, _ok in prices}); said = {'equal': [n - len(other), n], 'other': other[:40], 'prices': [good, sold]}
    by = 'the same number' + ('; two tomes were put in, so 172 to 191 are one higher' if name in ('psp-europe', 'android-old') else '') + '. `equal`: weapons and armour that do the same; `prices`: things that a shop sells for the same' + lent
    if to[1:] == list(range(1, THINGS)): out['items'] = same(THINGS - 1, said['equal'], by, said['other'], T.things - THINGS, first=1, confidence=sure, prices=said['prices'])
    else: out['items'] = {'to': to, **said, 'more': T.things - THINGS, 'by': by, 'confidence': sure}
    for kind, a, n in (('magic', 0, SPELLS), ('attacks', 40, ATTACKS)):
        to = [T.spell(a + i) for i in range(n)]; other = differ(range(n), lambda i: L.r.row('spells', a + i), lambda i: T.cast(to[i]), FIELDS['spells'])
        by = ('the same row of the spells' if kind == 'magic' else 'what things and monsters do stands behind the forty spells: row 40 and the number') + (', moved by the two new spells' if to != list(range(a, a + n)) else '') + '; `equal`: the same kind, chance, power, elements and states' + lent
        out[kind] = same(n, [n - len(other), n], by, other, shift=a, confidence=sure) if to == list(range(a, a + n)) else {'to': to, 'equal': [n - len(other), n], 'other': other, 'by': by, 'confidence': sure}
    member = lambda i: {k: v for k, v in T.member(i).items() if k in FIELDS['characters']}
    other = differ(range(MEMBERS), L.r.party, member, FIELDS['characters']); out['characters'] = same(MEMBERS, [MEMBERS - len(other), MEMBERS], 'the same number, 0 to 8, in the order of the story; `equal`: members who join with the same values and skills' + lent, other, T.members - MEMBERS, confidence=sure)
    other = [i for i in range(256) if L.fight(i) != T.fight(i)]; out['formations'] = same(256, [256 - len(other), 256], 'the same number, from 128 on the second numbers of the battle 128 lower (bit 7, as the tables of the game write it); `equal`: the same monsters in the same numbers' + lent, other, T.count('formations') - 128, confidence=sure)
    other = [i for i in range(28) if [(T.thing(t)) for t, _g in L.goods(i)] != [t for t, _g in T.goods(i)]]; out['shops'] = same(28, [28 - len(other), 28], 'the same number; `equal`: the same goods in the same order' + lent, other, T.count('shops') - 28, confidence=sure)
    # maps
    groups = {str(m): ks for m, ks in L.rooms.items()}; fights = [(m, ks[0]) for m, ks in L.rooms.items() if m and L.met(ks[0])[0]]; meets = [T.met(m) for m, _k in fights]; rows = sum(b[1] == L.met(k)[1] for (m, k), b in zip(fights, meets)); chance = sum(b == L.met(k) for (m, k), b in zip(fights, meets))
    boxes = [(W.chests(m), T.chests(m)) for m in L.rooms if m]; boxes = [(a, b) for a, b in boxes if b is not None and (a or b)]; who = [({k for k in W.persons(m) if k is not None}, {k for k in T.persons(m) if k is not None}) for m in L.rooms if m and T.persons(m) is not None]; who = [(a, b) for a, b in who if a or b]
    out['maps'] = {'groups': groups, 'equal': [len({k for v in groups.values() for k in v}), MAPS + 1], 'more': T.maps - 344, 'witness': {'fights': [rows, len(fights)], 'chances': [chance, len(fights)], 'chests': [sum(a == b for a, b in boxes), len(boxes)], 'people': [sum(a <= b for a, b in who), len(who)]}, 'confidence': 'HIGH',
                   'by': 'the maps of the WonderSwan Color, whose numbers all later versions keep: every room is a map of its own there (data/ff2_wsc.json). Behind a Famicom map stand those that repeat its squares because it had too many doors. 256: the world. '
                         '`witness`: maps with battles that have the same row of battles, and the same chance too; maps that hold the same chests, and maps that show all the kinds of person of the WonderSwan Color' + lent}
    stand = L.chests(); value = lambda h: h if h[0] == 'gil' else ('thing', T.thing(h[1]) if h[1] else 0); other = [n for n in sorted(stand) if value(L.holds(n)) != T.holds(n)]
    out['chests'] = same(256, [len(stand) - len(other), len(stand)], 'the same number; `equal`: chests that hold the same, of those that stand on a map of the Famicom' + lent, other, T.count('chests') - 256, confidence=sure)
    # events: persons under the kind they keep, scenes by words and battles
    groups = {}
    for n, lead in L.color_events.items():
        i = T.script(n)
        if i is not None: groups[str(i)] = lead
    done = {k for v in groups.values() for k in v}
    out['events'] = {'groups': groups, 'equal': [len(done), len(L.events)], 'scenes': [sum(k < PERSON for k in done), SCENES], 'confidence': 'HIGH', 'by': 'an event of the Famicom is a scene (0 to 25) or a kind of person (1000 and its number); a later one is the number of a script'
                     + (' (32768 and the number for the list of people)' if name == 'wsc-japan' else '') + '. A person of the WonderSwan Color still carries the kind it had, and names its script. A scene is the script that says its words (pairs of syllables) and begins the same battles, or that the person who starts it calls. `scenes`: scenes with a partner'}
    total = sum(n for _t, n, _a in LINES); to = [T.line(i if i < 256 else i + 3) for i in range(total)]; mine = [bool(L.words(i).strip()) for i in range(total)]; his = [i is not None and first.spoken(plain(T.said(i))) for i in to]
    p = {'equal': [sum(a and b for a, b in zip(mine, his)), sum(mine)], 'empty': [i for i in range(total) if mine[i] and not his[i]][:80], 'confidence': 'HIGH', 'by': 'three lists of the Famicom in one row: 0 on what people say, 256 on more of it, 512 on the scenes. The WonderSwan Color put them behind one another (three texts more in between); every later version moved them in stretches. `equal`: lines that have words there; `empty`: lines that scenes tell anew elsewhere'}
    if name == 'wsc-japan': p['words'] = sum(a and syllables(L.words(i)) == syllables(T.said(k)) for i, (a, k) in enumerate(zip(mine, to)))
    out['messages'] = {'to': to, **p}
    out['words'] = same(WORDS, [sum(bool(T.word_name(i)) for i in range(1, WORDS + 1)), WORDS], 'the same number, 1 to 15, in the order of the older lists', first=1)
    to = [None] * (max(L.song_numbers) + 1)
    for k, v in L.color_songs.items(): to[k] = entries().get(v) if isinstance(T, Dawn) else v
    tune = melodies(L, files, name, to); tunes = [(to[L.song(ks[0])], T.song(m)) for m, ks in L.rooms.items() if m and to[L.song(ks[0])] is not None and T.song(m) is not None]
    out['songs'] = {'to': to, 'equal': [sum(v is not None for v in to), len(L.song_numbers)], **({'heard': tune} if tune else {}), 'maps_agree': [sum(a == b for a, b in tunes), len(tunes)], 'confidence': 'HIGH',
                    'by': 'the same tune (tools/song_match.py) as the song of the WonderSwan Color, whose numbers the later maps keep' + ('; Dawn of Souls turns them into entries of its list of songs by a table of its program (22FE64), which the Android app has too (23BDB4)' if isinstance(T, Dawn) else '') + '. `heard`: pairs whose tune is the same, of those with enough notes; `maps_agree`: paired maps that play the pair'}
    return out


def plain(t): return re.sub(r'<[^>]*>', '', t or '')
def syllables(t): return re.sub(r'<[^>]*>|[\s\u3000「」。、！？‥…ー\-0-9]', '', t or '')
def bigrams(t): t = syllables(t); return collections.Counter(t[i:i + 2] for i in range(len(t) - 1))
def likeness(a, b): return 2 * sum((a & b).values()) / max(1, sum(a.values()) + sum(b.values()))


def rooms(L):
    """{map of the WonderSwan Color: [map of the lead, then those that repeat it]}"""
    fam = L.color.r.famicom(); square = {m: tuple(map(tuple, L.media.squares(m))) for m in range(MAPS)}; have = set(fam.values()); twins = collections.defaultdict(list)
    for m in range(MAPS):
        if m not in have:
            like = [k for k in have if square[k] == square[m]]
            if len(like) == 1: twins[like[0]].append(m)
    out = {0: [WORLD]}; out.update({m: [k, *twins[k]] for m, k in sorted(fam.items())}); return out


def events(L):
    """{script of the WonderSwan Color: [events of the lead]}: persons first, then the scenes."""
    import ff2_wsc
    r = L.color.r; out = {}; bank = {g: int(ff2_wsc.BOOK['scripts'][g]['at'], 16) for g in ('field', 'people')}; starts = {g: r.scripts(g) for g in bank}; stand = {k - PERSON for k in L.events if k >= PERSON}
    for m in range(344):
        for p in r.people(m)[0]:
            if p[1] in stand and p[10] is not None and p[10] >= 0x8000:
                if PERSON + p[1] not in out.setdefault(p[10], []): out[p[10]].append(PERSON + p[1])
    out = {n: sorted(v) for n, v in sorted(out.items())}
    said, fights, calls = {}, {}, {}
    for n, p in enumerate(starts['field']):
        seen, called, _bad = r.walk(bank['field'], [p]); said[n] = {v[1][0] for v in seen.values() if v[0] in (0x05, 0x5D)}; fights[n] = collections.Counter(v[1][0] for v in seen.values() if v[0] == 0x30)
    texts = {i: bigrams(r.text('lines', i)) for i in range(r.book['texts']['lines']['count'])}; texts = {i: g for i, g in texts.items() if sum(g.values()) >= 4}
    begins = collections.defaultdict(set)                       # scene -> kinds of person that start it
    for n, how in L.scenes.starts().items():
        for text in how:
            if 'a person of kind' in text and n < SCENES: begins[n].add(int(text.split()[-1], 16))
    for sc in range(SCENES):
        parts = []; called = set()                               # what the scene says and whom one fights, each with the scripts that do it
        for _a, s in L.scenes.steps(sc)[0]:
            if s[0] == 0xF0:
                g = bigrams(L.r.text('scenes', s[1]))
                if sum(g.values()) < 4: continue
                best = max(texts, key=lambda i: likeness(g, texts[i]))
                if likeness(g, texts[best]) >= 0.45: parts.append((1, {n for n in said if best in said[n]}))
            elif s[0] == 0xF3: parts.append((3, {n for n in fights if fights[n][s[1]]}))
        for k in begins[sc]:
            for n, who in out.items():
                if n >= 0x8000 and PERSON + k in who: called |= r.walk(bank['people'], [starts['people'][n & 0x7FFF]])[1]
        found = []; parts = [p for p in parts if p[1]]
        while parts:                                            # the script that does the most of it, then the one that does the most of the rest
            vote = collections.Counter()
            for w, who in parts: vote.update({n: w for n in who})
            top = max(vote.values()); best = [n for n, v in vote.items() if v == top]; best = [n for n in best if n in called] or best
            if len(best) > 1 or found and top < 2: break
            found += best; parts = [p for p in parts if best[0] not in p[1]]
        if not found: found = [n for n in called if n not in COMMON]; found = found if len(found) == 1 else []
        for n in found: out.setdefault(n, []).append(sc)
    return out


#: scripts of the field that many persons call: they belong to no scene
COMMON = (189, 316, 317)
def entries():
    """{song of the WonderSwan Color: entry of the list of songs in Dawn of Souls}, from the table of its program (data/ff2_gba.json, `sound`); the PSP line keeps it."""
    import ff2_gba
    return dict(map(tuple, ff2_gba.BOOK['sound']['older']['FF2']))


#: 5 and 6 are 4 once more (the same three places in the cartridge); 7, a thing of the story is got, has the same notes but for some that the later version strikes twice
ROLES = {5: 7, 6: 7, 7: 22}


def songs_there(L):
    """{song of the lead: song of the WonderSwan Color} by the tune."""
    import song_match
    A = {i: L.tune(i) for i in L.song_numbers}; B = {i: t for i, t in ((i, L.color_tune(i)) for i in range(1, 32)) if t}; out = {}
    out = {k: v[0] for k, v in song_match.marry({k: v for k, v in A.items() if v}, B, 0.5).items()}; out.update(first.calls(L, L.color_sound, out, L.song_numbers, range(1, 32))); out.update(ROLES); return dict(sorted(out.items()))


def melodies(L, files, name, to):
    import song_match
    if name == 'wsc-japan': there = L.color_tune
    elif name == 'psx-usa':
        import ff2_psx_sound; songs = ff2_psx_sound.Sound(files['psx']).songs(); there = lambda n: song_match.song(songs[n].midi()) if n in songs else []
    elif name == 'gba-usa':
        import dawn_gba_sound; s = dawn_gba_sound.Sound(files['gba']); there = lambda n: song_match.song(s.song_midi(n))
    elif name == 'imode':
        import mfi; songs = files['imode'].songs(); there = lambda n: song_match.song(mfi.Song(songs[n]).midi()) if n < len(songs) and songs[n] else []
    else: return None
    good = of = 0
    for i, n in enumerate(to):
        if n is None: continue
        a, b = L.tune(i), there(n)
        if a and b: of += 1; good += song_match.alike(a, b) >= 0.5
    return [good, of]


# ---------------------------------------------------------------- the phones
def phone(L, g, files):
    """The i-mode version: numbers of the WonderSwan Color, but for chests, shops, words and lines, for which its reader keeps lists (data/ff2_imode.json)."""
    import ff2_imode
    B = ff2_imode.BOOK; W = L.color; out = {}
    other = differ(range(128), L.monster, lambda i: g.row('monsters', i), FIELDS['monsters']); out['monsters'] = same(128, [128 - len(other), 128], 'the same number; `equal`: rows whose 18 values are the same', other)
    other = [i for i in range(1, THINGS) if L.gear(i)[0] for t, k in [L.gear(i)] if any(L.r.row(t, k)[f] != g.row(t, k)[f] for f in FIELDS[t] if f in L.r.row(t, k))]; n = sum(1 for i in range(1, THINGS) if L.gear(i)[0]); cost = {i: gil for s in range(28) for i, gil in L.goods(s)}
    out['items'] = same(THINGS - 1, [n - len(other), n], 'the same number; `equal`: weapons and armour that do the same; `prices`: things that a shop sells for the same (twice what they bring)', other, first=1, prices=[sum(2 * g.row('things', i)['price'] == gil for i, gil in cost.items()), len(cost)])
    for kind, a, n in (('magic', 0, SPELLS), ('attacks', 40, ATTACKS)):
        other = differ(range(n), lambda i: L.r.row('spells', a + i), lambda i: {**g.row('spells', a + i + 1), 'elements': 0}, tuple(f for f in FIELDS['spells'] if f != 'elements')); out[kind] = same(n, [n - len(other), n], 'row of the list of spells, one higher than on the Famicom; `equal`: the same kind, chance, power and states (elements are written in another order of bits)', other, shift=a + 1)
    def member(i): m = g.members()[i]; return {'hp': m['hp'][0], 'mp': m['mp'][0], **dict(zip(('strength', 'agility', 'stamina', 'intelligence', 'spirit', 'magic_power'), m['numbers']))}
    other = differ(range(MEMBERS), L.r.party, member, FIELDS['characters']); out['characters'] = same(MEMBERS, [MEMBERS - len(other), MEMBERS], 'the same number, 0 to 8; `equal`: members who join with the same values', other, len(g.members()) - MEMBERS)
    def fight(i): return [(m, b if i > 127 else a) for m, a, b in g.formation(i & 127)]
    mine = lambda i: [(m, *n) for m, *n in L.fight(i)]; pack = lambda v: (v & 15, v >> 4); other = [i for i in range(256) if sorted((m, *pack(v)) for m, v in fight(i) if v) != sorted(mine(i))]
    out['formations'] = same(256, [256 - len(other), 256], 'the same number, from 128 on the second numbers of the battle 128 lower; `equal`: the same monsters in the same numbers (the second numbers are listed in the other direction)', other)
    there = {str(i): n for i, n in enumerate(B['shops_from_wsc'])}; wares = lambda i: [v for v in g.row('shops', i).values() if v]; good = sum(sorted(wares(int(i))) == sorted(t for t, _g in L.goods(n)) for i, n in there.items())
    out['shops'] = {'from': there, 'equal': [len(set(there.values())), 28], 'goods': [good, len(there)], 'confidence': 'HIGH', 'by': 'counter of this version: shop of the Famicom; one shop shared by several towns is several counters here. `goods`: counters that sell the same'}
    swap = {int(k): v for k, v in B['maps_from_wsc'].items()}; groups = {str(m): L.rooms[swap.get(m, m)] for m in g.maps() if swap.get(m, m) in L.rooms}
    fights = [(int(m), ks[0]) for m, ks in groups.items() if ks[0] != WORLD and L.met(ks[0])[0]]; rows = sum(g.row('maps', m)['group'] == L.met(k)[1] for m, k in fights)
    out['maps'] = {'groups': groups, 'equal': [len({k for v in groups.values() for k in v}), MAPS + 1], 'witness': {'fights': [rows, len(fights)]}, 'confidence': 'HIGH', 'by': 'the numbers of the WonderSwan Color to 305 (23 and 24 are exchanged), without its copies for scenes; one layout serves several maps. 256: the world. `witness`: maps with battles that have the same row of battles'}
    boxes = g.chests(); there = {str(i): n for i, n in enumerate(B['chests_from_wsc'])}; stand = L.chests()
    def held(i): _m, _x, _y, thing, gil = boxes[i]; return ('gil', gil) if thing is None else ('thing', thing)
    out['chests'] = {'from': there, 'equal': [len(set(there.values()) & stand), len(stand)], 'holds': [sum(held(int(i)) == L.holds(n) for i, n in there.items()), len(there)], 'confidence': 'HIGH', 'by': 'chests were counted anew, in the order of the maps: chest here: chest of the Famicom, by the place where it stands (data/ff2_imode.json). `equal`: chests with a partner, of those that stand on a map of the Famicom; `holds`: pairs that hold the same'}
    lines = B['lines_from_wsc']; back = {k: n for n, k in ((i, i if i < 256 else i + 3) for i in range(593))}; there = {str(i): back[n] for i, n in enumerate(lines) if n in back}
    out['messages'] = {'from': there, 'equal': [len(set(there.values())), sum(bool(L.words(i).strip()) for i in range(593))], 'there': len(lines), 'confidence': 'MEDIUM', 'by': 'a line has no number here: it is told by its place among all lines in the order of layouts and scripts (ff2_imode.Game.lines). The words were written anew; the partner is the line of the WonderSwan Color that the same person says there (data/ff2_imode.json)'}
    import ff2_wsc
    r = W.r; bank = {k: int(ff2_wsc.BOOK['scripts'][k]['at'], 16) for k in ('field', 'people')}; starts = {k: r.scripts(k) for k in bank}; said = {}
    for n in L.color_events:
        group, i = ('people', n & 0x7FFF) if n >= 0x8000 else ('field', n); seen, called, _bad = r.walk(bank[group], [starts[group][i]]); said[n] = {v[1][0] for v in seen.values() if v[0] in (0x05, 0x5D)}
    mine = collections.defaultdict(set)
    for (m, script, _t), n in zip(g.lines(), lines):
        if n is not None and m is not None: mine[m, script].add(n)
    pair = {}; places = collections.defaultdict(set)
    for m in range(1, 344):
        for p in r.people(m)[0]:
            if p[10] in said: places[p[10]].add(m)
    layouts = collections.defaultdict(set)
    for m in g.maps(): layouts[g.row('maps', m)['layout']].add(swap.get(m, m))
    for (m, script), own in sorted(mine.items()):
        score = {n: len(own & said[n]) / len(own | said[n]) for n in said if own & said[n] and (n < 0x8000 or places[n] & layouts[m])}
        if score: best = max(score, key=lambda n: (score[n], -n)); pair['%d:%d' % (m, script)] = L.color_events[best]
    done = {k for v in pair.values() for k in v}
    out['events'] = {'groups': pair, 'equal': [len(done), len(L.events)], 'scenes': [sum(k < PERSON for k in done), SCENES], 'confidence': 'MEDIUM', 'by': 'an event here is `layout:script`: the script that says the lines of one of the WonderSwan Color on the same map, and through it the person or scene of the Famicom'}
    name = lambda t: t.translate(str.maketrans('', '', ' \u3000')); own = {name(g.word(n)): n for n in range(1, WORDS + 1)}; to = [None] * (WORDS + 1)
    for n, there_ in PHONE_WORDS.items(): to[n] = there_
    out['words'] = {'to': to, 'equal': [len(own), WORDS], 'confidence': 'HIGH', 'by': 'the same fifteen words, in the order of the story here; by their meaning (most are written with kanji)'}
    to = [None] * (max(L.song_numbers) + 1)
    for k, v in L.color_songs.items(): to[k] = v - 1
    out['songs'] = {'to': to, 'equal': [sum(v is not None for v in to), len(L.song_numbers)], 'heard': melodies(L, files, 'imode', to), 'confidence': 'HIGH', 'by': "the song of the WonderSwan Color, one lower (the maps name it so). `heard`: pairs whose tune is the same"}
    return out


#: word to learn of the Famicom -> its number on the phones, read from their names: Wild Rose, Mythril, Dreadnought, Palamecia, airship, Goddess's Bell, Sunfire, Mysidia, Ultima, Dragoons, wyvern, cyclone, Jade, mask, Ekmet Teloess
PHONE_WORDS = {1: 1, 2: 2, 3: 3, 4: 14, 5: 4, 6: 6, 7: 5, 8: 9, 9: 12, 10: 7, 11: 8, 12: 13, 13: 15, 14: 10, 15: 11}


# ---------------------------------------------------------------- everything
def build(paths, old=None):
    import ff2_nes, ff2_nes_sound, ff2_wsc, ff2_wsc_sound, song_match
    kinds = {k: {'rows': 0, 'editions': dict((old or {}).get('kinds', {}).get(k, {}).get('editions', {}))} for k in KINDS}
    L = Lead(ff2_nes.Rom(paths[LEAD])); sound = ff2_nes_sound.Sound(L.r); L.song_numbers = [n for n in range(ff2_nes_sound.COUNT) if any(sound.song(n)) and song_match.tracks(L.midi(n))]; L.events = [*range(SCENES), *sorted({PERSON + p[0] for m in range(MAPS) for p in L.media.people(m) if p[0] < FIGURES})]
    for k, n in zip(KINDS, (128, THINGS - 1, SPELLS, ATTACKS, MEMBERS, 256, 28, MAPS + 1, 256, len(L.events), sum(n for _t, n, _a in LINES), WORDS, len(L.song_numbers))): kinds[k]['rows'] = n
    BUILT.clear()
    def put(name, pairs):
        BUILT.add(name)
        for k, p in pairs.items(): kinds[k]['editions'][name] = p
    for name in CARTRIDGES:
        if name in paths: put(name, cartridge(L, ff2_nes.Rom(paths[name]), name))
    if 'wsc-japan' in paths:
        L.color = Color(ff2_wsc.Rom(paths['wsc-japan'])); S = ff2_wsc_sound.Sound(L.color.r); L.tune = functools.lru_cache(None)(lambda n: song_match.song(L.midi(n)))
        @functools.lru_cache(None)
        def color_tune(n):
            try: return song_match.song(S.midi(n))
            except (ValueError, IndexError, KeyError, TypeError): return []           # a number without a song
        L.color_tune = color_tune; L.color_sound = S; L.color_songs = songs_there(L); L.rooms = rooms(L); L.color_events = events(L); files = {}
        put('wsc-japan', later(L, L.color, 'wsc-japan', files))
        if 'psx-usa' in paths:
            import ff2_psx
            files['psx'] = ff2_psx.Disc(paths['psx-usa']); put('psx-usa', later(L, Disc(files['psx']), 'psx-usa', files))
        if 'imode' in paths: import ff2_imode; files['imode'] = ff2_imode.Game(paths['imode']); put('imode', phone(L, files['imode'], files))
        import ff2_gba, ff2_psp
        if 'gba-usa' in paths:
            files['gba'] = paths['gba-usa']; T = Dawn(ff2_gba.Rom(paths['gba-usa'])); T.disc = __import__('ff2_psx').Disc; T.r.WORDS_AT = ff2_gba.BOOK['texts']['lists']['keywords'][0]; put('gba-usa', later(L, T, 'gba-usa', files))
        app = paths.get('android-app')
        for name in ('android-old', 'psp-europe'):
            if name not in paths or not app: continue
            T = Anniversary(ff2_psp.Game(paths[name], app)); T.disc = __import__('ff2_psx').Disc; T.r.WORDS_AT = ff2_psp.BOOK['texts']['lists']['keywords'][0]; put(name, later(L, T, name, files))
    return {'about': 'Final Fantasy II: the numbers of every version told as numbers of the Japanese Famicom cartridge. Numbers only; made and checked by tools/ff2_concord.py. Evidence: docs/games/ff2-concord.md',
            'lead': LEAD, 'editions': {k: v[0] for k, v in EDITIONS.items()}, 'kinds': kinds}


#: files that a version needs beside its own: option, patterns
BESIDE = {'android-app': ('android-app', ('android_old/*.apk',))}


def main(): return first.run(sys.modules[__name__], 'ff2', __doc__)


if __name__ == '__main__': sys.exit(main())
