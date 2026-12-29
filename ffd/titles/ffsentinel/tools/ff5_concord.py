#!/usr/bin/env python3
"""Final Fantasy V: one concordance of its versions. Which monster, item, spell, job, battle, shop, map, event, message and song of one is which of another.

  python3 -B tools/ff5_concord.py --root ROOT --check              # rebuild every pair from the owner's files and compare with data/ff5_concord.json
  python3 -B tools/ff5_concord.py --root ROOT --build              # write the file again (versions whose files are missing keep their stored pairs)
  python3 -B tools/ff5_concord.py --summary                        # the stored pairs: how many, how proven
  python3 -B tools/ff5_concord.py --of events 20                   # one number of the lead version in every other version
  python3 -B tools/ff5_concord.py --of events 135 --from gba-usa   # ... counted in another version's numbers

ROOT holds `Analysis/ff5/` with the folders snes, psx, gba, android as the owner keeps them; single files: --snes --rpge --psx --gba --android (the folder with the files taken out of the obb). The lead version is the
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
            'android': ('Android 1.2.5 (the folder with boot_data_ad.dat and msg0.dat)', 'android', 'android/extracted_obb/ffv/raw')}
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


def android(lead, folder, kinds, g=None, cartridge=None):
    """Android against the cartridge: its tables are new records in another order, so rows are found by what they hold. Monsters by level, HP, MP, experience
    and gil; jobs by their four changes of stats; items by their Japanese names; messages through Advance, whose English words Android shows page by page."""
    import re, boot_schema, msd
    with open(os.path.join(folder, 'boot_data_ad.dat'), 'rb') as f: boot = f.read()
    with open(os.path.join(HERE, '..', 'schemas', 'ff5_android_boot_data_ad.json'), encoding='utf-8') as f: schema = json.load(f)
    table = lambda name: next(x for x in boot_schema.walk(boot, schema, want=name)[1] if x['name'] == name)['rows']
    # monsters
    there = table('monsters'); where = {}
    for k, m in enumerate(there): where.setdefault((m['rt_08'], m['rt_0c'], m['rt_10'], m['rt_14'], m['rt_18']), []).append(k)
    hits = [where.get((r[31], r[8] | r[9] << 8, r[10] | r[11] << 8, r[12] | r[13] << 8, r[14] | r[15] << 8), []) for r in (lead.row('monsters', i) for i in range(384))]
    to = []; one = 0
    for half in (range(256), range(256, 384)):                                  # the monsters met on the way and the bosses each keep their order: one shift a half
        shift = Counter(h[0] - i for i in half for h in [hits[i]] if len(h) == 1).most_common(1)[0][0]
        for i in half: h = hits[i]; one += len(h) == 1; to.append(h[0] if len(h) == 1 else i + shift if i + shift in h else None)
    kinds['monsters']['editions']['android'] = {'to': to, 'equal': [sum(v is not None for v in to), 384], 'one_candidate': one, 'more': len(there) - 384,
                                                'by': 'the row there with the same level, HP, MP, experience and gil; where several rows hold them, the one that keeps the shift of its half (the first 256 stand 1 higher, the bosses 33 higher)', 'confidence': 'HIGH'}
    # jobs
    jobs = table('jobs'); p = base.by_value([tuple(lead.row('job_stats', i)[:4]) for i in range(22)], [tuple(j['rt_20'][1:5]) for j in jobs], 'the four changes of strength, agility, vitality and magic a job brings, where both stand once')
    plain = lambda t: re.sub(r'[\s\u3000・]', '', t or ''); there_names = [plain(j['name']) for j in jobs]; by_name = []
    for i, n in enumerate(lead.names('jobs')):                                  # two jobs change nothing and so are not told by values: by their name
        if p['to'][i] is None and there_names.count(plain(n)) == 1: p['to'][i] = there_names.index(plain(n)); by_name.append(i)
    p['confidence'] = 'HIGH'; p['more'] = len(jobs) - 22; p['by_name'] = by_name; p['by'] += '; `by_name`: jobs found by their Japanese name instead'; kinds['jobs']['editions']['android'] = p
    # items
    names = [plain(x['name']) for x in table('items')]; count = Counter(names)
    to = [names.index(plain(n)) if count[plain(n)] == 1 else None for n in lead.names('items')]
    kinds['items']['editions']['android'] = {'to': to, 'equal': [sum(v is not None for v in to), len(to)], 'more': len(names) - len(to), 'by': 'the same Japanese name, where it stands once there', 'confidence': 'MEDIUM'}
    # magic: by name, and the MP it costs as a second witness
    there = table('magic'); names = [plain(x['name']) for x in there]; count = Counter(names); spells = lead.names('spells')
    to = [names.index(plain(n)) if count[plain(n)] == 1 else None for n in spells] + [None] * (256 - len(spells))
    costs = sum(there[v]['rt_1c'] == lead.row('magic', i)[3] & 0x7F for i, v in enumerate(to) if v is not None)
    kinds['magic']['editions']['android'] = {'to': to, 'equal': [sum(v is not None for v in to), 256], 'same_cost': costs, 'more': len(there) - 256,
                                             'by': 'the same Japanese name, where it stands once there; `same_cost`: of those, how many cost the same MP', 'confidence': 'MEDIUM'}
    # battles: one higher, and each holds the same monsters once those are counted the cartridge's way
    import ff5_form
    bank = ff5_form.read(os.path.join(folder, 'form.bin'))['data'][0]; back = {v: i for i, v in enumerate(kinds['monsters']['editions']['android']['to']) if v is not None}; to = []; whole = 0
    for i in range(512):
        r = lead.row('formations', i); mine = sorted(m + (256 if r[15] & 0x20 else 0) for m in r[4:12] if m != 0xFF); at = bank['table'][i + 1]
        his = bank['by_offset'][at] if at else None; same = his is not None and sorted(back.get(m['monster'], -1) for m in his['monsters']) == mine
        to.append(i + 1 if same else None); whole += same and (his['v_a82c'], his['v_a830']) == (r[2], r[1] & 0x7F)
    kinds['formations']['editions']['android'] = {'to': to, 'equal': [sum(v is not None for v in to), 512], 'same_rewards': whole, 'more': bank['records'] - 512,
                                                  'by': 'the battle one number higher, where it holds the same monsters (told through the pairs of monsters); `same_rewards`: of those, how many also give the same ability points and chance of escape', 'confidence': 'HIGH'}
    # messages
    if g is not None and 'gba-usa' in kinds['messages']['editions']:
        with open(os.path.join(folder, 'msg0.dat'), 'rb') as f: records = msd.read_table(f.read(), 0, 2)[0]
        letters = lambda t: re.sub(r'[^A-Za-z0-9]', '', t or '').lower(); index = {}
        for k, r in enumerate(records):
            e = letters(r[1][0])
            if len(e) >= 6: index.setdefault(e, k)
        def first(text):
            pages = [letters(re.sub(r"^\s*[A-Za-z?' ]{2,18}:\s*", '', re.sub(r'<[^>]*>', '', p))) for p in re.split(r'<c2b7>', text)]; pages = [p for p in pages if len(p) >= 6]
            got = [index.get(p) for p in pages]
            return next(x for x in got if x is not None) if pages and 2 * sum(x is not None for x in got) >= len(pages) else None
        via = kinds['messages']['editions']['gba-usa']['to']; to = [first(g.text(v)) if v is not None else None for v in via]
        kinds['messages']['editions']['android'] = {'to': to, 'equal': [sum(v is not None for v in to), sum(v is not None for v in via)], 'more': len(records),
                                                    'by': "through Advance: Android shows Advance's English words, a window a record and without the speaker's name; the first record whose letters are a window of the text, where half its windows or more are found. `equal` of the messages that reach Advance; `more`: all records there", 'confidence': 'MEDIUM'}


    # maps, events, shops and songs: tools/ff5_places.py lays Android's maps on the cartridge's
    if cartridge:
        import ff5_places as places
        L = places.Lead(cartridge); T = places.There(folder); pairs, _found = places.maps(L, T); yes, no, silent = places.witnesses(L, T, pairs)
        kinds['maps']['editions']['android'] = {
            'from': {str(places.number(k)): p['map'] for k, p in sorted(pairs.items())}, 'offsets': {str(places.number(k)): [p['dx'], p['dy']] for k, p in sorted(pairs.items()) if p['by'] != 'world'},
            'equal': [len(pairs), len(T.maps)], 'how': dict(Counter(p['by'] for p in pairs.values())), 'neighbours': [yes, no, silent], 'confidence': 'HIGH',
            'chests': places.chests(L, T, pairs, kinds['items']['editions']['android']['to']),
            'by': "a map there is bank * 100000 + its id. Android keeps the cartridge's tile numbers as chip numbers, which gives the tilemap and the offset (`offsets`: add them to a square of Android to have "
                  "the cartridge's); among the maps of one tilemap, what stands on the squares decides; others are reached through an exit of a paired neighbour, the worlds through such exits alone. "
                  '`equal` of the maps there; `how`: maps by each way; `neighbours`: paired maps for which the exits of other pairs name the same map, another one, or none speak; `chests`: a witness that used neither: Android chests on the square of a cartridge chest, and how many hold the partner item or the same gil'}
        said = kinds['messages']['editions'].get('android', {}).get('to', [])
        groups, _how, m = places.events(L, T, pairs, said)
        kinds['events']['editions']['android'] = {
            'groups': {str(a): v for a, v in sorted(groups.items())}, 'equal': [m['reached'], m['do_something']], 'reached_by': m['reached_by'], 'same_words': [m['same_words'], m['words_on_both']], 'confidence': 'MEDIUM',
            'by': "an event there is its map's number * 1000 + its id. Three threads: the events of the cartridge's person or trigger on the same square of the paired map; the Android events that show most of an "
                  "event's own words; events called in the same order by two partners. `equal`: events of the cartridge reached, of those that do something; `reached_by`: by each thread; "
                  '`same_words`: of the squares where both sides show words, how many show the same'}
        to, sets = places.shops([lead.row('shops', i) for i in range(64)], T, kinds['items']['editions']['android']['to'], kinds['magic']['editions']['android']['to'])
        kinds['shops']['editions']['android'] = {'to': to, 'equal': [sum(v is not None for v in to), 64], 'more': sets, 'confidence': 'MEDIUM',
                                                 'by': 'Android has no table of shops: an event opens one with its wares. The event (map * 1000 + id) that first sells the same wares, counted through the pairs of items and of magic; `more`: the different sets of wares sold there'}
        votes = places.songs(L, T, pairs, groups); to = [None] * SONGS; agreed = 0
        for a, v in votes.items():
            (b, n), *rest = v.most_common(2)
            if a < SONGS and n >= 2 and (not rest or n >= 2 * rest[0][1]): to[a] = b; agreed += n
        kinds['songs']['editions']['android'] = {'to': to, 'equal': [sum(v is not None for v in to), SONGS], 'named': len(votes), 'votes': agreed, 'confidence': 'MEDIUM',
                                                 'by': 'the song of a paired map and the songs that paired events start, in their order: a partner named twice or more and twice as often as any other; `named`: songs of the cartridge that maps and events name at all; `votes`: namings behind the pairs'}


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
    named = {}; g = None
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
    if 'android' in files: android(lead, files['android'], kinds, g, files[LEAD])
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
