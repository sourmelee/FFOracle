#!/usr/bin/env python3
"""Final Fantasy VIII, PlayStation: the rules of the card game region by region, how they spread, where the Queen of Cards goes, and who has the 33 rare cards when a new game begins.

  python3 -B tools/ff8_card_rules.py DISC [DISC ...] --check       # every field's own copy of the scripts is the same but for its texts
  python3 -B tools/ff8_card_rules.py DISC --start                  # rules and trades of the eight regions at first, owners of the rare cards
  python3 -B tools/ff8_card_rules.py DISC --rare                   # each rare card: its first player, who else may get it, which monster leaves it
  python3 -B tools/ff8_card_rules.py DISC --queen                  # where she goes from where
  python3 -B tools/ff8_card_rules.py DISC --bench [--cases 3000]   # `Rules` beside the scripts, command by command
  python3 -B tools/ff8_card_rules.py DISC --spread 100             # a hundred games in one region after another: what became of the rules

The rules are not in the program: 22 scripts of one entity, the same in every field where cards are played, keep them in 28 numbers of the saved game (272 to 299) and ask the program for chance (0 to 255) only.
Two scripts for each region (`before` and `after` a game), then six they share. The Queen's own scripts stand in the fields she can be met in.
"""
import argparse
import collections
import os
import random
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff8_cards as G
import ff8_field as F
import ff8_psx as X

REGIONS = ('Balamb', 'Galbadia', 'Trabia', 'Centra', 'Dollet', "Fisherman's Horizon", 'Lunar', 'Esthar')      # 1 to 8, by the words of the opponents who offer them (scripts +16)
START = (1, 2, 12, 14, 136, 144, 223, 192)                                                                    # the rules of the eight regions when a new game begins (fields 73 and 74; `--start` reads them there)
RULES, TRADE, LAST, NOW, QUEEN, FROM, MANY, WEARY, HERS = 272, 280, 288, 292, 295, 296, 297, 298, 299         # the numbers of the saved game: eight, eight, the last two regions (their rules 288, 289; which 290, 291), rules and trade of this game
ALL = 223                                                                                                     # every rule but 20h; the region of the moon begins with them
PICK = (1, 2, 4, 8, 16, 1, 64, 128)                                                                           # the rule an eighth of the chance picks: Open twice, 20h never
PLACE = 200                                                                                                   # 801E7428 of the menu of saving: rare card 77 + n belongs to player 200 + n
SET_CARD, GIVE = 0x15E, 0x136


class Rules:
    """The kept numbers of the regions as rules that run. `chance` gives 0 to 255."""
    def __init__(self, rules=START, trade=(1,) * 8, queen=1, hers=1):
        self.rules = list(rules); self.trade = list(trade); self.last = [[0, 0], [0, 0]]; self.queen = queen; self.hers = hers; self.source = 1; self.many = 0; self.weary = 0; self.new = self.offered = 0

    def remember(self, region): self.last = [[region, self.new], self.last[0]]

    def before(self, region, chance):
        """An opponent is asked for a game: (the rules of the game, the rule for taking cards, the region whose rules he offers to mix in or 0)."""
        r = region - 1; self.new = self.rules[r]; self.offered = 0; mixed = 0; trade = self.trade[r]; offer = 0
        if chance() < 64: self.remember(region)
        where, rules = self.last[0] if self.last[0][0] != region else self.last[1]                           # the region played in before this one
        if self.new | rules != self.new and chance() < 255:
            self.offered = 1; offer = where
            if 1 <= where <= 8: mixed = self.rules[where - 1]
            else: mixed = self.rules[r]
        else: mixed = self.rules[r]
        if self.queen == region and chance() < 90: trade = self.trade[r] = self.hers
        if self.source == region: self.many += self.many < 10                                                # whose trade is in fashion: a region played in again and again
        elif self.many == 0: self.source = region
        else: self.many -= 1
        return mixed | self.rules[r], trade, offer

    def after(self, region, chance):
        """The game is over: ('abolished' or 'spread' and the rule, or None). What it does to the trades of the world is in `trade`."""
        said = None; pick = lambda: PICK[chance() // 32]
        if self.last[0][0] != region: self.remember(region)
        if self.new == ALL:
            if chance() < 64: rule = pick(); self.new &= ~rule; self.remember(region); self.remember(region); said = ('abolished', rule)
        elif self.offered:
            for _ in range(3):
                rule = pick()
                if rule & self.last[1][1] & ~self.new: self.new |= rule; self.remember(region); self.remember(region); said = ('spread', rule); break
            else:
                if self.new & rule and chance() < 128: self.new &= ~rule; self.remember(region); self.remember(region); said = ('abolished', rule)
        if self.many > chance() // 25:
            self.trade[chance() // 32] = self.trade[self.source - 1]; self.weary += chance() // 32
            if self.weary > 240: self.weary = 0
            if chance() < self.weary: self.trade[chance() // 32] = 1
        self.rules[region - 1] = self.new; return said


# -- the scripts ---------------------------------------------------------------------------------------------------------
def numbers(w, i): return w[i][1] if w[i][0] == 7 else None


def common(script):
    """The number of the first of the 22 scripts in a field, None where no cards are played: it begins by taking rules and trade of the first region."""
    for k, at in enumerate(script.starts):
        w = [F.decode(x) for x in script.words[at + 1:at + 9]]
        if w[:5] == [(10, RULES), (11, NOW), (10, TRADE), (11, NOW + 1), (7, 1)] and w[5][0] == 11: return k
    return None


def shape(script, first):
    """The 22 scripts with the numbers of scripts counted from the first, the field's own places (1,024 on) in the order they come and the texts left out: what must be the same in every field."""
    out = []; own = {}
    for k in range(first, first + 22):
        a, b = script.script(k); w = [F.decode(x) for x in script.words[a:b]]; w[0] = (w[0][0], None)
        for i, (c, n) in enumerate(w):
            if c in (0x14, 0x15, 0x16): w[i] = (c, None); w[i - 1] = (7, numbers(w, i - 1) - first)
            elif c in (10, 11) and n >= 1024: w[i] = (c, 1024 + own.setdefault(n, len(own)))
            elif c in (0x64, 0x65): w[i - 3] = (7, None); w[i - 2] = w[i - 1] = (7, None)
        out.append(tuple(w))
    return tuple(out)


class Runner:
    """Runs the scripts of cards by the meaning of each command: numbers of the saved game, sums, jumps, chance, a request as a call."""
    SUMS = {0: lambda a, b: a + b, 1: lambda a, b: a - b, 2: lambda a, b: a * b, 3: lambda a, b: int(a / b), 6: lambda a, b: a == b, 7: lambda a, b: a > b, 8: lambda a, b: a >= b, 9: lambda a, b: a < b, 10: lambda a, b: a <= b, 11: lambda a, b: a != b,
            12: lambda a, b: a & b, 13: lambda a, b: a | b, 14: lambda a, b: a ^ b}

    def __init__(self, script, schema, chance):
        self.s = script; self.schema = schema['commands']; self.kept = collections.defaultdict(int); self.t0 = 0; self.chance = chance; self.said = []
        self.draw = next(int(k, 16) for k, v in self.schema.items() if v.get('name') == 'chance')

    def run(self, k):
        a, b = self.s.script(k); w = [F.decode(x) for x in self.s.words[a:b]]; stack = []; i = 0
        while True:
            c, n = w[i]
            if c == 6: return
            if c == 5: pass
            elif c == 7: stack.append(n)
            elif c == 8: stack.append(self.t0)
            elif c == 9: self.t0 = stack.pop()
            elif c == 10: stack.append(self.kept[n])
            elif c == 11: self.kept[n] = stack.pop() & 255
            elif c == 2: i += n; continue
            elif c == 3:
                if not stack.pop(): i += n; continue
            elif c == 1 and n == 5: stack.append(-stack.pop())
            elif c == 1 and n == 15: stack.append(~stack.pop())
            elif c == 1: y, x = stack.pop(), stack.pop(); stack.append(int(self.SUMS[n](x, y)))
            elif c == self.draw: self.t0 = self.chance()
            elif c == 0x14: number = stack.pop(); stack.pop(); self.run(number)
            else:
                take = -self.schema['%03X' % c]['stack']; args = stack[len(stack) - take:]; del stack[len(stack) - take:]; self.said.append((c, args))
            i += 1


def fields(disc):
    """The fields of a disc (or of `ff8_psx.Game`, several discs as one) that have a script, each with the number the scripts call it by in `place`."""
    number = {v: k for k, v in sorted(F.numbers(disc).items(), reverse=True)}
    for f in F.fields(disc):
        if not f.empty and f.script is not None: f.place = number.get(f.number, -1); yield f


def start(disc):
    """{number of the saved game: value} the first scripts of a new game put in 272 to 299, and the fields that do so: those that give Balamb its Open."""
    found = collections.defaultdict(list)
    for f in fields(disc):
        w = [F.decode(x) for x in f.script.words]; put = {w[i][1]: w[i - 1][1] for i in range(1, len(w)) if w[i][0] == 11 and w[i][1] is not None and RULES <= w[i][1] <= HERS and w[i - 1][0] == 7}
        if put.get(RULES + 6) == ALL: found[tuple(sorted((k, v) for k, v in put.items() if k < LAST or k in (QUEEN, HERS)))].append(f.place)
    return found


def owners(disc):
    """{rare card: the number of the player who has it}, from the routine that a new game runs (801E7428 of `menusav`), run here."""
    import r3000
    m = r3000.Machine(stack=0x801FF000); m.load(0x80010000, disc.program()); m.load(0x801E2800, disc.read('root/15')); m.r[28] = 0x8005EC24; m.call(0x801E7428); return {c: m.bytes(0x80078658 + c, 1)[0] for c in range(77, 110)}


def players(disc):
    """{number of a player: [fields]} of the opponents whose number a script gives."""
    out = collections.defaultdict(set)
    number = {v: k for k, v in sorted(F.numbers(disc).items(), reverse=True)}
    for n, g in games(disc):
        if g['opponent'] is not None: out[g['opponent']].add(number.get(n, -1))
    return {k: sorted(v) for k, v in out.items()}


def games(disc):
    """`ff8_cards.games` with the region (1 to 8) each opponent plays by: the last script `before` that his own script asks for ahead of the game, else the only one the whole field asks for; None where neither is there."""
    out = []
    for f in F.fields(disc):
        if f.empty or f.script is None: continue
        w = [F.decode(x) for x in f.script.words]; first = common(f.script); starts = set(f.script.starts)
        asked = lambda j: next(((k - first) // 2 + 1 for k in (numbers(w, j - 1),) if k is not None and 0 <= k - first < 16 and not (k - first) & 1), None) if first is not None and w[j][0] in (0x14, 0x15, 0x16) else None
        field = {asked(j) for j in range(1, len(w))} - {None}
        for i in range(7, len(w)):
            if w[i][0] != G.GAME: continue
            region = None; j = i - 1
            while region is None and j > 0 and j not in starts: region = asked(j); j -= 1
            if region is None and len(field) == 1: region = min(field)
            out.append((f.number, dict(zip(('opponent', 'rules', 'trade', 'rare', 'depth', 'mind', 'levels'), (numbers(w, x) for x in range(i - 7, i))), region=region)))
    return out


def sources(disc):
    """{rare card: [(what, who or where)]}: its first player with his fields, scripts that move it to a player (command 15E) or give it (136), monsters whose own card it is or whose script leaves it (AI command 37)."""
    import ff8_ai, ff8_monsters
    who = players(disc); first = owners(disc); out = {c: [('first', p, who.get(p, []))] for c, p in first.items()}; moves = collections.defaultdict(set)
    for f in fields(disc):
        w = [F.decode(x) for x in f.script.words]
        if f.name.startswith('test') or f.name.startswith('start'): continue                                 # rooms of the makers
        for i in range(2, len(w)):
            c = numbers(w, i - 1)
            if w[i][0] == SET_CARD and c in out: moves[c, 'moves to', numbers(w, i - 2)].add(f.place)
            elif w[i][0] == GIVE and c in out: moves[c, 'given', None].add(f.place)
    for (c, what, to), n in sorted(moves.items(), key=str): out[c].append((what, to, sorted(n)))
    for n, m in ff8_monsters.monsters(disc):
        if m.card in out: out[m.card].append(('card of', n, m.name + (', always left' if m.marks2 & 0x80 else '')))
    for n, name, ai in ff8_ai.all_scripts(disc):
        for c in sorted({v[0] for s in ai.scripts for _, code, v in s if code == 0x37}):
            if c in out: out[c].append(('left by the script of', n, name))
    return out


def queen(disc):
    """{(the region she is in, (the region she goes to by an eighth of the chance)): fields}: after a game with her in which a rare card changed hands. Her region is the one her words are kept for."""
    out = {}
    for f in fields(disc):
        w = [F.decode(x) for x in f.script.words]
        here = None
        for i in range(len(w)):
            if w[i] == (1, 11) and w[i - 2] == (10, QUEEN) and w[i - 1][0] == 7: here = w[i - 1][1]
            if w[i][0] != 1 or w[i][1] != 3 or numbers(w, i - 1) != 32: continue
            to = []; j = i + 2; eighth = 0
            while eighth < 8 and j + 6 < len(w):
                if w[j][0] == 8 and w[j + 1] == (7, eighth) and w[j + 2] == (1, 6) and w[j + 3][0] == 3 and w[j + 4][0] == 7 and w[j + 5] == (11, QUEEN): to.append(w[j + 4][1]); j += 7; eighth += 1
                elif eighth == 7 and w[j][0] == 7 and w[j + 1] == (11, QUEEN): to.append(w[j][1]); eighth += 1
                else: break
            if len(to) == 8: out.setdefault((here, tuple(to)), []).append(f.place)
    return out


def bench(disc, cases=3000, seed=8, number=None):
    """[what differs] between `Rules` and the scripts of one field."""
    f = next(f for f in fields(disc) if common(f.script) is not None and number in (None, f.place)); first = common(f.script); rnd = random.Random(seed); bad = []
    for case in range(cases):
        draws = [rnd.randrange(256) for _ in range(60)]; region = rnd.randrange(1, 9); r = Rules([rnd.choice((ALL, rnd.randrange(256) & ALL)) for _ in range(8)], [rnd.randrange(1, 5) for _ in range(8)], rnd.randrange(1, 9), rnd.randrange(1, 5))
        r.last = [[rnd.randrange(0, 9), rnd.randrange(256) & ALL] for _ in range(2)]; r.source = rnd.randrange(1, 9); r.many = rnd.randrange(11); r.weary = rnd.randrange(241); a, b = iter(draws), iter(draws)
        s = Runner(f.script, f.script.schema, lambda: next(a)); k = s.kept
        for i in range(8): k[RULES + i] = r.rules[i]; k[TRADE + i] = r.trade[i]
        k[288], k[290], k[289], k[291] = r.last[0][1], r.last[0][0], r.last[1][1], r.last[1][0]; k[QUEEN], k[HERS], k[FROM], k[MANY], k[WEARY] = r.queen, r.hers, r.source, r.many, r.weary
        now = lambda: ([k[RULES + i] for i in range(8)], [k[TRADE + i] for i in range(8)], [[k[290], k[288]], [k[291], k[289]]], k[FROM], k[MANY], k[WEARY]); ours = lambda: (r.rules, r.trade, r.last, r.source, r.many, r.weary)
        s.run(first + 2 * region - 2); got = r.before(region, lambda: next(b))
        if (k[NOW], k[NOW + 1]) != got[:2] or now() != ours() or len(s.said) != bool(got[2]): bad.append((case, 'before', region, (k[NOW], k[NOW + 1]), got, now(), ours())); continue
        s.said.clear(); s.run(first + 2 * region - 1); said = r.after(region, lambda: next(b))
        if now() != ours() or len(s.said) != bool(said) or next(a) != next(b): bad.append((case, 'after', region, said, now(), ours()))
    return bad


def words(rules): return ', '.join(n for bit, n in G.RULES.items() if rules & bit) or 'none'


def check(disc):
    shapes = collections.defaultdict(list); bad = []
    for f in fields(disc):
        k = common(f.script)
        if k is not None: shapes[shape(f.script, k)].append(f.place)
    return shapes


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('disc', nargs='+')
    for o in ('check', 'start', 'rare', 'queen', 'bench'): ap.add_argument('--' + o, action='store_true')
    ap.add_argument('--cases', type=int, default=3000); ap.add_argument('--spread', type=int); a = ap.parse_args(); disc = X.Game(a.disc) if len(a.disc) > 1 else X.Disc(a.disc[0])
    if a.check:
        for s, n in sorted(check(disc).items(), key=lambda x: -len(x[1])): print('%d fields with the same 22 scripts (%d commands): %s' % (len(n), sum(map(len, s)), ', '.join(map(str, n[:12])) + (' ...' if len(n) > 12 else '')))
    if a.start:
        for put, n in start(disc).items():
            put = dict(put); print('fields %s:' % ', '.join(map(str, n)), 'the Queen in region %s, her trade %s' % (put.get(QUEEN), put.get(HERS)))
            for i, name in enumerate(REGIONS): print('  %-20s %-72s trade %s' % (name, words(put[RULES + i]), G.TRADES.get(put.get(TRADE + i), put.get(TRADE + i)) if isinstance(G.TRADES, dict) else G.TRADES[put.get(TRADE + i, 0)]))
    if a.rare:
        import ff8_menu
        names = [c[0] for c in ff8_menu.Menus(disc).cards()]
        for c, s in sources(disc).items(): print('%3d %-16s %s' % (c, names[c], '; '.join('%s %s %s' % (w, '' if x is None else x, y if isinstance(y, str) else 'in ' + ', '.join(map(str, y)) if y else '(nobody by this number)') for w, x, y in s)))
    if a.queen:
        for (here, to), n in sorted(queen(disc).items()): print('from %s (fields %s) to %s' % (REGIONS[here - 1], ', '.join(map(str, n)), ', '.join('%s %d/8' % (REGIONS[r - 1], c) for r, c in collections.Counter(to).most_common())))
    if a.bench: bad = bench(disc, a.cases); print('%d cases, %d differ' % (a.cases, len(bad)), bad[:2]); sys.exit(bool(bad))
    if a.spread is not None:
        put = dict(next(iter(start(disc)))); rnd = random.Random(1); r = Rules([put[RULES + i] for i in range(8)], [put.get(TRADE + i, 1) for i in range(8)]); here = 1; chance = lambda: rnd.randrange(256)
        for n in range(a.spread):
            if n % 10 == 9: here = rnd.choice([x for x in (1, 2, 3, 4, 5, 6, 8) if x != here])
            _, _, offer = r.before(here, chance); said = r.after(here, chance)
            if said: print('game %d, %s: %s %s' % (n + 1, REGIONS[here - 1], words(said[1]), said[0]))
        for i, name in enumerate(REGIONS): print('  %-20s %-60s trade %d' % (name, words(r.rules[i]), r.trade[i]))


if __name__ == '__main__': main()
