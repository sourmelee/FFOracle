#!/usr/bin/env python3
"""Final Fantasy VI: one concordance of its versions. Which monster, item, spell, Esper, character, battle, shop, map, event, message and song of one is which of another,
and what stands on the maps of each: people, triggers, exits and chests.

  python3 -B tools/ff6_concord.py --root ROOT --check              # rebuild every pair from the owner's files and compare with data/ff6_concord.json
  python3 -B tools/ff6_concord.py --root ROOT --build              # write the file again (versions whose files are missing keep their stored pairs)
  python3 -B tools/ff6_concord.py --summary                        # the stored pairs: how many, how proven
  python3 -B tools/ff6_concord.py --of monsters 20                 # one number of the lead version in every other version

ROOT holds `Analysis/ff6/` with the folders snes, psx, gba, android as the owner keeps them; single files: --snes --usa --psx --gba --android. The lead version is the Japanese
Super Famicom cartridge. The file has the form of data/ff4_concord.json (tools/ff4_concord.py reads it) and holds numbers only.

Final Fantasy VI is the kindest of the three: every version keeps the cartridge's numbers. The American cartridge and the PlayStation disc hold the tables at
the same places; Advance is the cartridge's program translated, with its tables moved and lengthened and its scripts the same bytes at the same distance
from their start. So every pair has the form `same`, and what is measured is how many rows hold the same values. An event has no number in this game:
it is told by its place in the script area (the offset from CA/0000), which every version keeps; the rows of `events` are the places where scripts start.
Android is read from the ROM inside its archive (`misc/rom.bin.gz`, taken out as `android/rom.bin`), corrected as its program corrects it at the start. Evidence: docs/games/ff6-concord.md.
Read-only; standard library only.
"""
import argparse, glob, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import ff4_concord as base

DATA = os.path.join(HERE, '..', 'data', 'ff6_concord.json')
LEAD = 'snes-japan'
EDITIONS = {'snes-japan': ('Super Famicom, Japan', 'snes', 'snes/*Japan*.sfc'),
            'snes-usa': ('Super NES, USA ("Final Fantasy III")', 'usa', 'snes/Final Fantasy III*'),
            'psx-usa': ('PlayStation, USA (Final Fantasy Anthology)', 'psx', 'psx/*.chd'),
            'gba-usa': ('Game Boy Advance, USA', 'gba', 'gba/*.gba'),
            'android': ('Android 2.1.7 (the ROM taken out of its archive, misc/rom.bin.gz, with libFF6.so beside it)', 'android', 'android/rom.bin')}
KINDS = ('monsters', 'items', 'magic', 'espers', 'characters', 'formations', 'shops', 'maps', 'events', 'messages', 'songs', 'people', 'triggers', 'exits', 'chests')
#: what stands on the maps: kind -> the reader of tools/ff6_script.py that lists it for a map
STANDS = {'people': 'npcs', 'triggers': 'triggers', 'exits': 'exits', 'chests': 'chests'}
#: kind: the tables of schemas/ff6_snes.json that hold it, side by side (a row is equal when it is equal in each)
TABLES = {'monsters': ('monsters', 'steal_drop', 'control', 'sketch'), 'items': ('items',), 'magic': ('magic',), 'espers': ('espers',), 'characters': ('characters',),
          'formations': ('formations', 'formation_flags'), 'shops': ('shops',), 'maps': ('map_headers',)}
SONGS = 85; SCRIPTS = 0xA0000                                # CA/0000 as an offset of the cartridge


def load():
    with open(DATA, encoding='utf-8') as f: return json.load(f)


class Concord(base.Concord):
    """`to`, `back` and `across` as in tools/ff4_concord.py, over data/ff6_concord.json."""
    def __init__(self, data=None): self.d = data or load(); self._files = {}


def android(path):
    """The reader of tools/ff6_android.py over the ROM taken out of the archive: the Japanese Advance ROM as the program corrects it at its start (the two
    routines of libFF6.so, which must lie beside the ROM, are run)."""
    import ff6_android, ff6_rom
    class Extracted(ff6_android.Android):
        def __init__(self, rom, lib):
            self.obb = None; self.lib = ff6_android.Library(lib); self.language = 1; d = dict(ff6_rom.data('data/ff6_gba.json')); own = ff6_rom.data('data/ff6_android.json')
            for k in ('at', 'places', 'tables'): d[k] = {**d[k], **own[k]}
            d.update({k: own[k] for k in ('names', 'lists', 'languages', 'events')})
            if rom[0xAC:0xB0] != b'BZ6J': raise ValueError('not the ROM of Final Fantasy VI for Android')
            self.original = rom; self.load(self.repaired(rom), d); self.messages = ff6_android.Messages(self.lib.data('_binary_sp_all_mes_msg_bin'))
    with open(path, 'rb') as f: rom = f.read()
    o = Extracted(rom, os.path.join(os.path.dirname(path), 'libFF6.so')); return o, ff6_android.AndroidScript(o)


def row(r, name, i):
    """The bytes of a row, wherever the version keeps the table; None where it has no such row."""
    if getattr(r, 'sizes', None) is not None:
        if name not in r.sizes: return None
        at, size, n = r.sizes[name]; return bytes(r.b[at + size * i:at + size * i + size]) if i < n else None
    try: return bytes(r.row(name, i))
    except Exception: return None


def count(r, name):
    if getattr(r, 'sizes', None) is not None: return r.sizes[name][2] if name in r.sizes else 0
    return r.table(name)[2]


def tables(lead, there, kind, how):
    """How many rows of a kind hold the same bytes there."""
    n = count(lead, TABLES[kind][0]); other = []
    for i in range(n):
        if any(row(lead, t, i) != row(there, t, i) for t in TABLES[kind]): other.append(i)
    more = max(0, count(there, TABLES[kind][0]) - n)
    return {'same': n, 'equal': [n - len(other), n], 'other': other[:40], 'more': more, 'by': how + '; `other`: rows whose values differ (the first 40); `more`: rows this version adds behind them', 'confidence': 'HIGH'}


def pearson(a, b):
    n = len(a); ma = sum(a) / n; mb = sum(b) / n; va = sum((x - ma) ** 2 for x in a); vb = sum((y - mb) ** 2 for y in b)
    return round(sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (va * vb) ** 0.5, 3) if va and vb else 0.0


def scripts(lead_script, there, where):
    """(commands that are the same bytes there, commands, places where scripts start): every command reached from the cartridge's starts, laid on the
    other version at the same distance from the start of its scripts. ``where``: offset of the cartridge -> offset there."""
    seen, _bad = lead_script.walk(); b = lead_script.rom.b; same = 0
    for p, (n, _mode) in seen.items(): q = where(p); same += b[p:p + n] == there.b[q:q + n]
    return same, len(seen), len(lead_script.entries())


def moved(lead_script, there_script):
    """For a version whose scripts lie at other places: (commands of the same kind and length at the moved place, commands, the places of its starts, the
    distances met). The starts of both are taken in their order; a command is looked for at the distance of the nearest start before it."""
    from bisect import bisect_right
    mine = [p for p, _m in lead_script.entries()]; his = [p for p, _m in there_script.entries()]; seen, _bad = lead_script.walk(); other, _bad = there_script.walk()
    if len(mine) != len(his): return 0, len(seen), [], []
    same = 0
    for p, (n, _mode) in seen.items():
        k = max(0, bisect_right(mine, p) - 1); q = p + his[k] - mine[k]
        same += q in other and other[q][0] == n and there_script.rom.b[q] == lead_script.rom.b[p]
    return same, len(seen), [q - SCRIPTS for q in his], sorted({b - a for a, b in zip(mine, his)})


def starts(a, b, maps, by=0):
    """How many maps start, trigger and people the same events in both (by place in the script area)."""
    same = 0
    for m in range(maps):
        one = lambda s, d: (s.start_event(m) - d, sorted((t['x'], t['y'], t['event'] - d) for t in s.triggers(m)), sorted((n['x'], n['y'], (n['event'] or 0) - d) for n in s.npcs(m)))
        try: same += one(a, 0) == one(b, by)
        except Exception: pass
    return same


def stands(kind, lead_script, there_script, there_place):
    """What stands on the maps, laid on another version. A thing has no number in the game: here it is counted through the maps in their order
    (`first`: the number of the first thing of each map). A thing of the cartridge is looked for on the same map there: at the same position in the
    list with the same values, else anywhere in the list with the same values, else on the same square (then it is there, changed).
    ``there_place``: the place of a cartridge event in that version. Returns (pair, first numbers of the cartridge's maps)."""
    read = STANDS[kind]
    def key(t, place=lambda e: e):
        d = {k: v for k, v in t.items() if k not in ('raw', 'words')}
        if d.get('event') is not None: d['event'] = place(d['event'])
        return tuple(sorted(d.items(), key=lambda x: x[0]))
    square = lambda t: (t['x'], t['y'])
    mine = [getattr(lead_script, read)(m) for m in range(lead_script.maps)]; his = [getattr(there_script, read)(m) for m in range(there_script.maps)]
    first = [0]; first_there = [0]
    for l in mine: first.append(first[-1] + len(l))
    for l in his: first_there.append(first_there[-1] + len(l))
    to = []; equal = 0; changed = []
    for m, l in enumerate(mine):
        there = his[m] if m < len(his) else []; keys = [key(t) for t in there]; used = set()
        for i, t in enumerate(l):
            k = key(t, there_place); j = None
            if i < len(keys) and keys[i] == k: j = i
            else: j = next((q for q, x in enumerate(keys) if x == k and q not in used), None)
            if j is not None: equal += 1
            else:
                j = i if i < len(there) and square(there[i]) == square(t) else next((q for q, x in enumerate(there) if square(x) == square(t) and q not in used), None)
                if j is not None: changed.append(first[m] + i)
            if j is not None: used.add(j)
            to.append(None if j is None else first_there[m] + j)
    n = len(to); more = first_there[-1] - sum(v is not None for v in to); by = 'the same map and, in its list, the same position with the same values, else the same values elsewhere in the list, else the same square; `equal`: things with the same values; `changed`: things found on their square with other values (the first 40 of `changed_count`); `gone`: things not found; `more`: things this version has besides'
    gone = sum(v is None for v in to)
    if to == list(range(n)): pair = {'same': n, 'equal': [equal, n], 'changed': changed[:40], 'changed_count': len(changed), 'gone': gone, 'more': more, 'by': by, 'confidence': 'HIGH'}
    else: pair = {'to': to, 'first': first_there, 'equal': [equal, n], 'changed': changed[:40], 'changed_count': len(changed), 'gone': gone, 'more': more, 'by': by + '; `first`: the number of the first thing of each map there', 'confidence': 'HIGH'}
    return pair, first


def melodies(lead_sound, there, numbers):
    """How many songs under the same number share half a melody (tools/song_match.py)."""
    import song_match
    found = told = 0
    for i in numbers:
        try: a, b = song_match.song(lead_sound.song_midi(i)), song_match.song(there(i))
        except Exception: continue
        if a and b: told += 1; found += song_match.alike(a, b) >= 0.5
    return found, told


def build(files, old=None):
    import ff6_rom, ff6_script, ff6_snes_sound
    lead = ff6_rom.Rom(files[LEAD]); S = ff6_script.Script(lead); sound = ff6_snes_sound.Sound(files[LEAD])
    kinds = {k: {'rows': 0, 'editions': dict((old or {}).get('kinds', {}).get(k, {}).get('editions', {}))} for k in KINDS}
    for kind, t in TABLES.items(): kinds[kind]['rows'] = count(lead, t[0])
    kinds['events']['rows'] = len(S.entries()); kinds['events']['places'] = [p - SCRIPTS for p, _m in S.entries()]; kinds['messages']['rows'] = lead.DIALOGUES; kinds['songs']['rows'] = SONGS
    said = [len(lead.dialogue(i)) for i in range(lead.DIALOGUES)]
    for name in ('snes-usa', 'psx-usa', 'gba-usa', 'android'):
        if name not in files: continue
        if name == 'android':
            import ff6_gba
            o, script = android(files[name]); where = lambda p: ff6_gba.ROM + 0x7A0000 + p - SCRIPTS
            how = "the same bytes in the table of the ROM inside Android's archive (the Japanese Advance ROM, as the program corrects it at its start; data/ff6_android.json says where each lies)"
            midi = lambda i: None; english = lambda i: o.dialogue(i)
        elif name == 'gba-usa':
            import ff6_gba
            o = ff6_gba.Advance(files[name]); script = ff6_gba.AdvanceScript(o); where = lambda p: ff6_gba.ROM + 0x7A0000 + p - SCRIPTS; how = "the same bytes in Advance's own table (data/ff6_gba.json says where each lies)"
            midi = o.song_midi; english = lambda i: o.dialogue(i)
        elif name == 'psx-usa':
            import ff6_psx
            o = ff6_psx.Anthology(files[name]); script = ff6_script.Script(o); where = lambda p: p; how = 'the same bytes at the same places (the disc holds the banks of the cartridge, data/ff6_psx_banks.json)'
            disc = ff6_psx.Sounds(o.disc); slots = set(disc.songs()); midi = lambda i: disc.song(i).midi() if i in slots else None; english = lambda i: o.dialogue(i)
        else:
            o = ff6_rom.Rom(files[name]); script = ff6_script.Script(o); where = lambda p: p; how = 'the same bytes at the same places'
            us = ff6_snes_sound.Sound(files[name]); midi = us.song_midi; english = lambda i: o.dialogue(i)
        for kind in TABLES: kinds[kind]['editions'][name] = tables(lead, o, kind, how)
        same, reached, begun = scripts(S, o, where)
        if 2 * same >= reached:
            kinds['events']['editions'][name] = {'same': begun, 'equal': [same, reached], 'starts': [starts(S, script, S.maps), S.maps], 'confidence': 'HIGH',
                                                 'by': 'an event is its place in the script area (the offset from CA/0000), kept by this version. `equal`: commands reached from the cartridge\'s %d starts that are the same bytes there; '
                                                       '`starts`: maps whose start event, triggers and people begin the same events' % begun}
        else:                                                  # the scripts were moved: the starts keep their order
            same, reached, places, distances = moved(S, script)
            kinds['events']['editions'][name] = {'same': begun if places else 0, 'equal': [same, reached], 'places': places, 'distances': distances, 'starts': [starts(S, script, S.maps, max(distances or [0])), S.maps], 'confidence': 'HIGH',
                                                 'by': 'the scripts of this version lie at other places, in the same order: the event that starts at the n-th place of the cartridge starts at the n-th of `places` here (offsets from CA/0000); '
                                                       '`distances`: how far they are moved; `equal`: commands of the same kind and length at the moved place; `starts`: maps whose start event, triggers and people begin the events at the largest distance'}
        there = []
        for i in range(lead.DIALOGUES):
            try: there.append(len(english(i)))
            except Exception: there.append(0)
        both = [(a, b) for a, b in zip(said, there) if a and b]
        kinds['messages']['editions'][name] = {'same': lead.DIALOGUES, 'equal': [sum(bool(a) == bool(b) for a, b in zip(said, there)), lead.DIALOGUES], 'lengths': pearson([a for a, _b in both], [b for _a, b in both]), 'confidence': 'HIGH',
                                               'by': 'the scripts are the same bytes and name the dialogues by the same numbers. `equal`: numbers that have words in both or in neither; `lengths`: how the length of the Japanese text and of this version\'s go together (1 = wholly)'}
        mine = [p for p, _m in S.entries()]; his = [SCRIPTS + q for q in kinds['events']['editions'][name].get('places', [])]; moved_to = dict(zip(mine, his)) if his else {}
        for kind in STANDS:
            kinds[kind]['editions'][name], first = stands(kind, S, script, lambda e: moved_to.get(e, e)); kinds[kind]['rows'] = first[-1]; kinds[kind]['first'] = first
        if name == 'android':                                  # its songs are recordings: the numbers are those of the ROM, which nothing here can hear
            kinds['songs']['editions'][name] = {'same': SONGS, 'equal': [0, 0], 'confidence': 'MEDIUM', 'by': 'the scripts are the same bytes and ask for the songs by the same numbers; the songs themselves are recordings, not compared'}
            continue
        found, told = melodies(sound, midi, range(SONGS))
        kinds['songs']['editions'][name] = {'same': SONGS, 'equal': [found, told], 'confidence': 'HIGH' if told and found >= 0.8 * told else 'MEDIUM',
                                            'by': 'the same number plays the same melody (half of a track or more, tools/song_match.py); `equal` of the songs both sides have notes for'}
    return {'about': 'Final Fantasy VI: the numbers of every version told as numbers of the Japanese Super Famicom cartridge. Numbers only; made and checked by tools/ff6_concord.py. Evidence: docs/games/ff6-concord.md',
            'lead': LEAD, 'editions': {k: v[0] for k, v in EDITIONS.items()}, 'kinds': kinds}


def wanted(a):
    files = {}
    for name, (_what, option, pattern) in EDITIONS.items():
        given = getattr(a, option); hits = [given] if given else sorted(glob.glob(os.path.join(a.root, 'Analysis', 'ff6', pattern))) if a.root else []
        if hits: files[name] = hits[0]
    return files


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--root')
    for _name, (_w, option, _p) in EDITIONS.items(): ap.add_argument('--' + option)
    for x in ('check', 'build', 'summary'): ap.add_argument('--' + x, action='store_true')
    ap.add_argument('--of', nargs=2, metavar=('KIND', 'NUMBER')); ap.add_argument('--from', dest='edition', default=LEAD)
    a = ap.parse_args()
    if a.summary: base.summary(load()); return 0
    if a.of:
        for e, v in Concord().across(a.of[0], int(a.of[1]), a.edition).items(): print('%-12s %s' % (e, ', '.join(map(str, v)) or '-'))
        return 0
    files = wanted(a)
    if LEAD not in files: ap.error('the Japanese cartridge is needed: --snes or --root')
    old = load() if os.path.exists(DATA) else None; new = build(files, old)
    if a.build:
        with open(DATA, 'w', encoding='utf-8') as f: json.dump(new, f, ensure_ascii=False, separators=(',', ':')); f.write('\n')
        base.summary(new); return 0
    bad = 0
    for k in KINDS:
        for name, p in new['kinds'][k]['editions'].items():
            ok = old is not None and old['kinds'][k]['editions'].get(name) == p; bad += not ok
            print('%s %-10s %-12s %d of %d, %s' % ('ok  ' if ok else 'FAIL', k, name, *p['equal'], p['confidence']))
    print('versions read: ' + ', '.join(files)); return 1 if bad else 0


if __name__ == '__main__': sys.exit(main())
