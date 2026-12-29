#!/usr/bin/env python3
"""Final Fantasy IV: which message and which event of one version is which of another.

  python3 -B tools/ff4_events.py --snes J.sfc --wsc W.wsc --gba A.gba [--psp DISC_OR_FOLDER] --check    # every step with its measure
  python3 -B tools/ff4_events.py --snes J.sfc --wsc W.wsc --gba A.gba --message 31                       # one message of the cartridge in each version

Used by tools/ff4_concord.py for the kinds `messages` and `events`. No table says which text is which, so each step has its own proof:

  cartridge -> WonderSwan Color   the same Japanese letters (names and marks left out): the handheld took the cartridge's words over
  WonderSwan Color -> Advance     the scripts of the same person of the same map, followed along the jumps both have (tools/ff4_wsc.py);
                                  where both parts show the same number of texts they are paired in their order
  Advance -> PSP                  the PSP disc holds Advance's scripts in Advance's language, renumbered and added to: the two lists are laid
                                  beside each other in their order (most alike commands first), then the commands of each pair of scripts
  cartridge event -> Advance      an event of the cartridge is the scripts of Advance that say its messages

The messages of the cartridge get one row of numbers: 0 to 511 the first bank, 512 to 767 the third, from 768 the messages of the maps, map
after map. Read-only; holds no word of the game. Standard library only.
"""
import argparse, difflib, os, re, sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
BANK_3, MAPS = 512, 768
OWN = ('start', 'talk', 'become', 'appear', 'appear_hidden', 'call')        # commands that hand a script to a person or call one
MARKS = r'[\s\u3000「」『』…‥・！？!?。、,.:：~〜ー-]'
LONG = 5                                                                      # letters a text needs to be told from another
EVERYWHERE = 9                                                                # an event begun on this many maps is a routine of all people (talk, shop, inn), not a scene


def lead_messages(j):
    """([text], {(map, index): number}) of the cartridge's messages in one row of numbers."""
    out = []; where = {}
    for i in range(512): out.append(_try(j.message, i))
    for i in range(256): out.append(_try(j.message, i, 3))
    for m in range(384):
        for k, s in enumerate(_try(j.map_messages, m) or ()): where[(m, k)] = len(out); out.append(s)
    return out, where


def _try(f, *a):
    try: return f(*a)
    except Exception: return ''


def wsc_texts(w, far=()):
    """{text: words} of WonderSwan Color: the numbered texts, and those a script names by their place in the cartridge (`far`)."""
    out = {}
    while len(out) < 6000:
        try: out[len(out)] = w.text(len(out))
        except Exception: break
    for p in far:
        if p >= 0x10000: out[p] = _try(lambda: w.words(w.string(p)))
    return out


def snes_wsc(lead, texts):
    """[text of WonderSwan Color or None] for every message of the cartridge, and how each was found: {'same': n, 'inside': n, 'pages': n, 'long': n}."""
    names = sorted({m for t in lead for m in re.findall(r'<([^>]*)>', t) if not re.match(r'^[ -~]*$', m)}, key=len, reverse=True)   # names the cartridge writes as one sign
    ns = lambda s: re.sub(MARKS, '', re.sub(r'<[^>]*>', '', s or ''))
    def nw(s):
        s = re.sub(r'\{[^}]*\}|<[^>]*>', '', s or '')
        for n in names: s = s.replace(n, '')
        return re.sub(MARKS, '', s)
    W = {n: nw(s) for n, s in texts.items()}; index = {}
    for n, k in W.items():
        if len(k) >= LONG: index.setdefault(k, n)
    to = []; how = Counter()
    for s in lead:
        k = ns(s)
        if len(k) < LONG: to.append(None); continue
        how['long'] += 1
        if k in index: to.append(index[k]); how['same'] += 1; continue
        inside = next((n for n, x in W.items() if k in x), None)
        if inside is not None: to.append(inside); how['inside'] += 1; continue
        pages = [ns(x) for x in re.split(r'\n\s*\n', s) if len(ns(x)) >= LONG]
        got = [next((n for n, x in W.items() if p == x or (len(p) >= 8 and p in x)), None) for p in pages]
        if pages and 2 * sum(g is not None for g in got) >= len(pages): to.append(next(g for g in got if g is not None)); how['pages'] += 1
        else: to.append(None)
    return to, dict(how)


def wsc_gba(r, g):
    """({text of WonderSwan Color: text of Advance}, parts whose texts are equal in number, parts where they are not)."""
    import ff4_wsc
    todo = []; seen = set(); cache = {}; votes = {}; same = other = 0
    for m in range(r.count('maps')): todo += [(r.place(x['script'], x['segment']), (y['script'], y['offset'])) for x, y in zip(r.people(m), g.people(m)) if x['segment'] and x['kind'] != 8]
    def here(p): return [a['text'] for _q, c, a, _n in r.part('event', p) if c != 0xFF and 8 <= int(r.d['event_commands']['%02X' % c].get('advance', '1000'), 16) <= 0x14 and 'text' in a]
    def there(script, offset):
        if script not in cache: cache[script] = g.script(script)[0]
        out = []
        for q, c, a in cache[script]:
            if q < offset: continue
            if c in (None, 0xFF, 0xA5): break
            if 8 <= c <= 0x14 and 'text' in a: out.append(a['text'])
            if c in (0x05, 0x0F, 0x10, 0x1D, 0x43): break
        return out
    line = lambda q: ff4_wsc._advance_line(g, *q, cache)
    def fit(A, q):
        try: return difflib.SequenceMatcher(None, [x[0] for x in A], [x[0] for x in line(q)], False).ratio()
        except Exception: return -1.0
    first = len(todo)
    for n, t in enumerate(todo): todo[n] = (t[0], [t[1]], True)
    while todo:
        p, candidates, sure = todo.pop(0)
        if p in seen: continue
        try: A = ff4_wsc._event_line(r, g, p)
        except Exception: continue
        q = max(candidates, key=lambda c: fit(A, c))
        if not sure and fit(A, q) < 0.6: continue                              # a script reached through a person's own script: only when the commands agree
        seen.add(p); Z = line(q); a, z = here(p), there(*q)
        if a or z:
            if len(a) == len(z):
                same += 1
                for x, y in zip(a, z): votes.setdefault(x, Counter())[y] += 1
            else: other += 1
        for t, i1, i2, j1, j2 in difflib.SequenceMatcher(None, [x[0] for x in A], [x[0] for x in Z], False).get_opcodes():
            if t != 'equal': continue
            for x, y in zip(A[i1:i2], Z[j1:j2]):
                if x[0] == 'message': continue
                args = g.commands[y[3]]['args']
                if x[0] in OWN and x[2].get('to'):                             # a script handed to a person: Advance names it as place and script, once or twice
                    there_ = [g.goal(q[0], y[2][k], y[2][k2]) for k, k2 in (('place', 'script'), ('place_2', 'script_2')) if k in y[2] and k2 in y[2]]
                    if there_: todo.append((x[2]['to'], there_, False))
                    continue
                for f in r.d['event_commands']['%02X' % x[3]]['args']:
                    v = x[2].get(f[0]); k = next((k for k, h in enumerate(args) if h[0] == f[0] and len(h) > 2 and h[2] == 'jump' and h[1] != 'u16x32'), None)
                    if len(f) < 3 or f[2] not in ('jump', 'script') or not v or k is None: continue
                    todo.append(((x[1] & ~0xFFFF) + v if f[1] == 'u16' else v, [g.goal(q[0], y[2][f[0]], y[2][args[k + 1][0]] if k + 1 < len(args) and 'script' in args[k + 1][0] else 0xFFFF)], True))
    return {a: c.most_common(1)[0][0] for a, c in votes.items()}, same, other


def gba_psp(g, scripts, count=1241):
    """({script of Advance: script of PSP}, {text of Advance: text of PSP}). The scripts keep their order on the disc, so the lists are laid beside each other
    by the commands they use (half in common at least, the most alike first, order kept); then each pair of scripts command by command."""
    G = {n: g.script(n)[0] for n in range(1, count + 1)}; P = {}
    while True:
        try: P[len(P) + 1] = scripts.script(len(P) + 1)
        except ValueError: P[len(P) + 1] = []
        except Exception: break
    cg = {n: Counter(c for _, c, _a in s) for n, s in G.items()}; cp = {n: Counter(c for _, c, _a in s) for n, s in P.items()}; NP = len(P)
    def alike(a, b): t = sum(a.values()) + sum(b.values()); return 2 * sum((a & b).values()) / t if t else 1.0
    table = [[0.0] * (NP + 1)]; pick = {}
    for i in range(1, count + 1):
        prev = table[-1]; cur = [0.0] * (NP + 1)
        for j in range(1, NP + 1):
            best = max(prev[j], cur[j - 1])
            if i - 60 <= j <= i + 260:
                s = alike(cg[i], cp[j])
                if s >= 0.5 and prev[j - 1] + s > best: best = prev[j - 1] + s; pick[(i, j)] = s
            cur[j] = best
        table.append(cur)
    pairs = {}; i, j = count, NP
    while i > 0 and j > 0:
        if (i, j) in pick and table[i][j] == table[i - 1][j - 1] + pick[(i, j)] and table[i][j] > max(table[i - 1][j], table[i][j - 1]): pairs[i] = j; i -= 1; j -= 1
        elif table[i - 1][j] >= table[i][j - 1]: i -= 1
        else: j -= 1
    votes = {}
    for a, b in pairs.items():
        A, B = G[a], P[b]
        for t, i1, i2, j1, j2 in difflib.SequenceMatcher(None, [c for _, c, _ in A], [c for _, c, _ in B], False).get_opcodes():
            if t != 'equal': continue
            for x, y in zip(A[i1:i2], B[j1:j2]):
                if 'text' in x[2] and 'text' in y[2]: votes.setdefault(x[2]['text'], Counter())[y[2]['text']] += 1
    return dict(sorted(pairs.items())), {a: c.most_common(1)[0][0] for a, c in sorted(votes.items())}


def starts(j):
    """{event script: {(map, the messages its person can say)}}: where the people and the squares of a map start it."""
    out = {}
    for m in range(384):
        for o in _try(j.people, m) or ():
            rows, left = _try(j.talk, o['person']) or ((), ())
            for _on, _off, script in rows: out.setdefault(script, set()).add((m, tuple(left)))
        for o in _try(j.points, m) or ():
            if o.get('kind') == 'event':
                for _on, _off, script in _try(j.point, o['event']) or (): out.setdefault(script, set()).add((m, ()))
    return out


def events(j, where):
    """{event script of the cartridge: the messages it shows} (numbers of `lead_messages`). A message of the map or of the person counts where the event names
    its map, or where a person or a square of a map starts it. Routines begun on many maps (`everywhere`) show nothing of their own and get an empty set."""
    out = {}; begun = starts(j)
    for i in range(256):
        said = set()
        if len({m for m, _ in begun.get(i, ())}) >= EVERYWHERE: out[i] = said; continue
        try: commands = j.script_bytes(j.script_at(i))[0]
        except Exception: out[i] = said; continue
        for first, left in begun.get(i, ()) or {(None, ())}:
            state = {'map': first}
            def one(raw):
                c = raw[0]
                if c == 0xEB:
                    q = 3
                    while q < len(raw): n = j.command_length(raw, q); one(raw[q:q + n]); q += n
                elif c == 0xF0: said.add(raw[1])
                elif c in (0xF1, 0xF8): said.add(raw[1] + 256)
                elif c == 0xF6: said.add(BANK_3 + raw[1])
                elif c == 0xFE and raw[1] < 0xFB: state['map'] = raw[1] | (raw[4] & 0x80) << 1
                elif c == 0xEF and (state['map'], raw[1]) in where: said.add(where[(state['map'], raw[1])])
                elif c == 0xEE and state['map'] == first and raw[1] < len(left) and (first, left[raw[1]]) in where: said.add(where[(first, left[raw[1]])])
            for _p, raw in commands: one(raw)
        out[i] = said
    return out


def events_gba(g, said, to_wsc, wsc_to_gba, count=734):
    """{script of Advance: event of the cartridge} where the script says messages of one event above all, and {event: messages of it found in Advance}."""
    text_of = {}                                                             # text of Advance -> message of the cartridge
    for lead, w in enumerate(to_wsc):
        if w is not None and w in wsc_to_gba: text_of.setdefault(wsc_to_gba[w], lead)
    owner = {}
    for e, ms in said.items():
        for m in ms: owner.setdefault(m, []).append(e)
    pairs = {}; found = Counter()
    for s in range(1, count + 1):
        votes = Counter()
        for _q, _c, a in g.script(s)[0]:
            m = text_of.get(a.get('text'))
            for e in owner.get(m, ()): votes[e] += 1
        if votes:
            e, n = votes.most_common(1)[0]
            if 2 * n >= sum(votes.values()): pairs[s] = e; found[e] += n
    return pairs, dict(found)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for x in ('snes', 'wsc', 'gba', 'psp'): ap.add_argument('--' + x)
    ap.add_argument('--check', action='store_true'); ap.add_argument('--message', type=int)
    a = ap.parse_args()
    if not (a.snes and a.wsc and a.gba): ap.error('--snes, --wsc and --gba are needed')
    import ff4_rom, ff4_wsc, ff4_gba
    j, w, g = ff4_rom.Rom(a.snes), ff4_wsc.Rom(a.wsc), ff4_gba.Rom(a.gba)
    lead, where = lead_messages(j); wg, same, other = wsc_gba(w, g); texts = wsc_texts(w, wg); to, how = snes_wsc(lead, texts)
    sp = tp = {}
    if a.psp:
        import ff4_psp
        sp, tp = gba_psp(g, ff4_psp.Scripts(ff4_psp.Archive(a.psp)))
    if a.message is not None:
        x = to[a.message]; y = wg.get(x); z = tp.get(y)
        print('cartridge %d\nWonderSwan Color %s\nAdvance %s\nPSP %s' % (a.message, x, y, z)); return 0
    said = events(j, where); pairs, found = events_gba(g, said, to, wg)
    found_all = sum(v is not None for v in to); reach = sum(v is not None and v in wg for v in to)
    print('messages of the cartridge: %d, %d long enough to tell; in WonderSwan Color %d (%d the same letters, %d inside a text, %d by pages)' % (len(lead), how['long'], found_all, how.get('same', 0), how.get('inside', 0), how.get('pages', 0)))
    print('texts of WonderSwan Color with their text of Advance: %d (%d parts of scripts with texts equal in number, %d not); messages of the cartridge that reach Advance: %d' % (len(wg), same, other, reach))
    if a.psp: print('scripts of Advance with their script of PSP: %d of 1241; texts: %d; messages of the cartridge that reach PSP: %d' % (len(sp), len(tp), sum(v is not None and wg.get(v) in tp for v in to)))
    talk = [e for e, ms in said.items() if ms]; routines = sum(len({m for m, _ in v}) >= EVERYWHERE for v in starts(j).values())
    print('events of the cartridge: %d are routines of all people; %d of the others show a message; with scripts of Advance: %d (%d scripts)' % (routines, len(talk), len(set(pairs.values())), len(pairs)))
    return 0


if __name__ == '__main__': sys.exit(main())
