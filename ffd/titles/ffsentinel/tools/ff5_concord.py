#!/usr/bin/env python3
"""Final Fantasy V: one concordance of its versions. Which monster, item, spell, job, battle, shop, map, event, message and song of one is which of another.

  python3 -B tools/ff5_concord.py --root ROOT --check              # rebuild every pair from the owner's files and compare with data/ff5_concord.json
  python3 -B tools/ff5_concord.py --root ROOT --build              # write the file again (versions whose files are missing keep their stored pairs)
  python3 -B tools/ff5_concord.py --summary                        # the stored pairs: how many, how proven
  python3 -B tools/ff5_concord.py --of events 20                   # one number of the lead version in every other version
  python3 -B tools/ff5_concord.py --of events 135 --from gba-usa   # ... counted in another version's numbers

ROOT holds `Analysis/ff5/` with the folders snes, psx, gba as the owner keeps them; single files: --snes --rpge --psx --gba. The lead version is the
Japanese Super Famicom cartridge. The file has the form of data/ff4_concord.json (tools/ff4_concord.py reads both) and holds numbers only.

Final Fantasy V is kinder to this work than IV: the PlayStation disc holds the cartridge's bytes, and Advance carries the cartridge's own numbers along (a table
at 142C58 turns the number of a cartridge script into its own; its lists of events and its events name maps, songs, shops, items and battles by the old
numbers). Evidence: docs/games/ff5-concord.md. Read-only; standard library only.
"""
import argparse, glob, json, os, sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import ff4_concord as base

DATA = os.path.join(HERE, '..', 'data', 'ff5_concord.json')
LEAD = 'snes-japan'
EDITIONS = {'snes-japan': ('Super Famicom, Japan', 'snes', 'snes/Final Fantasy V (Japan).sfc'),
            'snes-rpge': ('Super Famicom with the RPGe translation', 'rpge', 'snes/Final Fantasy V.sfc'),
            'psx-usa': ('PlayStation, USA (Final Fantasy Anthology)', 'psx', 'psx/*.chd'),
            'gba-usa': ('Game Boy Advance, USA', 'gba', 'gba/*.gba'),
            'android': ('Android 1.2.5', None, None)}
KINDS = ('monsters', 'items', 'magic', 'jobs', 'formations', 'shops', 'maps', 'events', 'messages', 'songs')
#: kind: the tables of schemas/ff5_snes_gba.json that hold it, one after the other
TABLES = {'monsters': ('monsters',), 'items': ('weapons', 'armour', 'consumables'), 'magic': ('magic',), 'jobs': ('job_stats',), 'formations': ('formations',), 'shops': ('shops',), 'maps': ('map_headers',)}
SONGS = 72


def load():
    with open(DATA, encoding='utf-8') as f: return json.load(f)


class Concord(base.Concord):
    """`to`, `back` and `across` as in tools/ff4_concord.py, over data/ff5_concord.json."""
    def __init__(self, data=None): self.d = data or load(); self._files = {}


def rows(r, kind):
    out = []
    for t in TABLES[kind]:
        n = r.tables[t]['count'] if hasattr(r, 'tables') and not getattr(r, 'gba', False) else None
        for i in range(n if n is not None else 0): out.append(tuple(r.row(t, i)))
    return out


def events_of(script, own=None, count=1940):
    """[[(first two words, [(kind, id)])] of every command] of each event; `own`: number of the cartridge -> number there."""
    import re
    word = lambda t: tuple(re.sub(r'[^a-z]+', ' ', t.lower().split('"')[0]).split()[:2])
    return [[(word(t), k) for _o, _b, t, k in script.event(own(i) if own else i)] for i in range(count)]


def advance(lead, g, kinds):
    """Advance against the cartridge: tables by tools/ff5_rom.py's own comparison, events by the program's table, messages along the events."""
    import ff5_rom, ff5_script
    c = ff5_rom.compare(lead, g)
    for kind, tables in TABLES.items():
        n = sum(c[t][0] for t in tables); bad = sum(len(c[t][1]) for t in tables); there = sum((lead.tables[t].get('gba') or {}).get('count') or lead.tables[t]['count'] for t in tables)
        p = {'equal': [n - bad, n], 'by': 'the rows are the same bytes, field by field (tools/ff5_rom.py --compare); rows that differ were changed for Advance', 'confidence': 'HIGH'}
        if kind == 'monsters': p['to'] = [i if i < 256 else i + 256 for i in range(n)]; p['by'] += '; the bosses, 256 on, stand 256 higher there'
        else: p['same'] = n
        if there > n and kind != 'monsters': p['more'] = there - n
        kinds[kind]['rows'] = max(kinds[kind]['rows'], sum(lead.tables[t]['count'] for t in tables)); kinds[kind]['editions']['gba-usa'] = p
    sj, sg = ff5_script.Script(lead), ff5_script.Script(g); own = [sg.own_event(i) for i in range(sj.events)]
    A = events_of(sj, None, sj.events); B = events_of(sg, lambda i: own[i], sj.events)
    even = calls = named = 0; said = {}; same = Counter()
    for a, b in zip(A, B):
        if len(a) != len(b): continue
        even += 1
        for (_w, ka), (_v, kb) in zip(a, b):
            for (x, xi), (y, yi) in zip(ka, kb):
                if x != y: continue
                if x == 'event' and xi < len(own): calls += 1; named += own[xi] == yi
                elif x == 'dialogue': said.setdefault(xi, Counter())[yi] += 1
                else: same[(x, xi == yi)] += 1
    kinds['events']['rows'] = len(own)
    kinds['events']['editions']['gba-usa'] = {'to': own, 'equal': [even, len(own)], 'calls': [named, calls], 'more': len(sg.r.event_offsets()) - len(own),
                                              'by': "the program's own table (142C58) that turns the number of a cartridge script into Advance's; `equal`: pairs with the same number of commands; `calls`: commands that call another event and name the partner of the event the cartridge calls", 'confidence': 'HIGH'}
    n = lead.tables['text_pointers']['count']; to = [said[i].most_common(1)[0][0] if i in said else None for i in range(n)]
    kinds['messages']['rows'] = n; found = sum(v is not None for v in to); runs = []
    for i, v in enumerate(to):                                                 # the numbers move in runs of one shift: what lies inside a run takes its shift
        if v is None: continue
        if runs and runs[-1][0] == v - i: runs[-1][2] = i; runs[-1][3] += 1
        else: runs.append([v - i, i, i, 1])
    for shift, first, last, _count in runs:
        for i in range(first, last + 1):
            if to[i] is None: to[i] = i + shift
    kinds['messages']['editions']['gba-usa'] = {'to': to, 'equal': [found, len(said)], 'one_partner': sum(len(c) == 1 for c in said.values()), 'runs': runs, 'filled': sum(v is not None for v in to) - found,
                                                'by': 'the dialogue the same command of the same event shows; `equal` of the dialogues that events of equal length name; `one_partner`: those that every such command pairs alike. `runs`: [shift, first, last, how many found]: the found pairs lie in runs of one shift without an exception, so the numbers between two found ones of a run take its shift too (`filled`, MEDIUM)', 'confidence': 'HIGH'}
    return {k: [n for (x, ok), n in same.items() if x == k and ok][0:1] + [sum(n for (x, _ok), n in same.items() if x == k)] for k in sorted({x for x, _ in same})}


def songs(lead_media, there, numbers):
    """How many songs under the same number share half a melody (tools/song_match.py)."""
    import song_match
    found = told = 0
    for i in numbers:
        try: a, b = song_match.song(lead_media.song_midi(i)), song_match.song(there(i))
        except Exception: continue
        if a and b: told += 1; found += song_match.alike(a, b) >= 0.5
    return found, told


def build(files, old=None):
    import ff5_rom
    lead = ff5_rom.Rom(files[LEAD]); kinds = {k: {'rows': 0, 'editions': dict((old or {}).get('kinds', {}).get(k, {}).get('editions', {}))} for k in KINDS}
    for kind, tables in TABLES.items(): kinds[kind]['rows'] = sum(lead.tables[t]['count'] for t in tables)
    kinds['songs']['rows'] = SONGS
    named = {}
    if 'gba-usa' in files:
        g = ff5_rom.Rom(files['gba-usa']); named = advance(lead, g, kinds)
        import ff5_snes_media, ff5_gba_media
        a = ff5_gba_media.Advance(files['gba-usa']); found, told = songs(ff5_snes_media.Media(files[LEAD]), a.song_midi, range(SONGS)); s = named.get('song', [0, 0])
        kinds['songs']['editions']['gba-usa'] = {'same': SONGS, 'equal': [found, told], 'in_events': [s[0] if len(s) > 1 else 0, s[-1]], 'more': a.NSONGS - SONGS,
                                                 'by': 'the same number plays the same melody (half of a track or more, tools/song_match.py; `equal` of the songs both sides have notes for); `in_events`: commands of paired events that name a song by the same number', 'confidence': 'HIGH'}
        kinds['events']['named_alike'] = {k: v for k, v in named.items() if k != 'song'}
    for name in ('snes-rpge', 'psx-usa'):
        if name not in files: continue
        if name == 'psx-usa': import ff5_psx; o = ff5_psx.Anthology(files[name])
        else: o = ff5_rom.Rom(files[name])
        for kind, tables in TABLES.items():
            n = e = 0
            for t in tables:
                for i in range(lead.tables[t]['count']):
                    n += 1
                    try: e += tuple(o.row(t, i)) == tuple(lead.row(t, i))
                    except Exception: pass
            kinds[kind]['editions'][name] = {'same': n, 'equal': [e, n], 'by': 'the same bytes at the same places' + (' (the disc holds the banks of the cartridge, data/ff5_psx_banks.json)' if name == 'psx-usa' else ' (the translation changed words, not tables)'), 'confidence': 'HIGH'}
        a, b = lead.event_offsets(), o.event_offsets(); n = min(len(a), len(b)) - 1; e = 0
        for i in range(n):
            try: e += lead.b[a[i]:a[i + 1]] == o.b[b[i]:b[i + 1]]
            except Exception: pass
        kinds['events']['editions'][name] = {'same': n + 1, 'equal': [e, n], 'by': 'the bytes of the scripts', 'confidence': 'HIGH'}
        kinds['messages']['editions'][name] = {'same': lead.tables['text_pointers']['count'], 'equal': [kinds['events']['editions'][name]['equal'][0], n], 'by': 'the scripts are the same bytes and name the dialogues by the same numbers; the words are in another language', 'confidence': 'HIGH'}
        if name == 'psx-usa':
            import ff5_psx
            numbers = ff5_psx.Disc(files[name]).song_numbers()
            kinds['songs']['editions'][name] = {'same': SONGS, 'equal': [sum(x is not None for x in numbers), SONGS], 'by': "the program's own list gives each of the 72 numbers of the cartridge a song of the disc or a piece of a recording (tools/ff5_psx.py)", 'confidence': 'HIGH'}
        else: kinds['songs']['editions'][name] = {'same': SONGS, 'equal': [SONGS, SONGS], 'by': 'the same cartridge', 'confidence': 'HIGH'}
    whole = {'lead': LEAD, 'kinds': kinds}; c = Concord(whole)
    for k in KINDS:
        for name, p in kinds[k]['editions'].items():
            if 'same' not in p: p['paired'] = sum(bool(c.to(k, n, name)) for n in range(kinds[k]['rows']))
    return {'about': 'Final Fantasy V: the numbers of every version told as numbers of the Japanese Super Famicom cartridge. Numbers only; made and checked by tools/ff5_concord.py. Evidence: docs/games/ff5-concord.md',
            'lead': LEAD, 'editions': {k: v[0] for k, v in EDITIONS.items()}, 'kinds': kinds}


def wanted(a):
    files = {}
    for name, (_what, option, pattern) in EDITIONS.items():
        if option is None: continue
        given = getattr(a, option); hits = [given] if given else sorted(glob.glob(os.path.join(a.root, 'Analysis', 'ff5', pattern))) if a.root else []
        if hits: files[name] = hits[0]
    return files


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--root')
    for _name, (_w, option, _p) in EDITIONS.items():
        if option: ap.add_argument('--' + option)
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
