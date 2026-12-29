#!/usr/bin/env python3
"""What the menus of Final Fantasy VIII (PlayStation, USA) make and trade: refining, shops, the junk shop that remodels weapons, and which
of a GF's abilities for the party open them.

  python3 -B tools/ff8_trade.py DISC --bench [--cases 400]   # the rules here against the game's own menu programs
  python3 -B tools/ff8_trade.py DISC --magazines             # which weapons a magazine shows

Read in the menu programs (`root/10` menuext, `root/9` menushop, `root/8` menuabl, `root/11` menuitem, with menumain `root/4` and the main
program): the addresses stand beside each rule. The tables are those of `ff8_menu.Menus`; characters and GFs are the saved records of
`ff8_use.py`. Evidence and results: docs/games/ff8-psx-menu-rules.md. Read-only.
"""
import argparse
import os
import random
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff8_junction as J
import ff8_psx as X
import ff8_use as U

#: the abilities a GF knows for the whole party: their first number and how many (kernel part 17); the first three work by themselves
PARTY_ABILITIES, MANY = 0x5C, 24
HAGGLE, SELL_HIGH, FAMILIAR = 1, 2, 4                          # bits of what the party has (801F72C4)
CALL_SHOP, JUNK_SHOP, PASSIVE = 128, 129, 255                  # byte 5 of such an ability; under 5: its list of refining
PLACES, MOST, PURSE = 198, 100, 99999999                       # of the bag; of one thing; gil
SHOPS, MAKES, MAKERS = 20, 28, range(6)                        # shops; weapons a junk shop knows; whose: Squall to Selphie (801E7F4C: 3Fh)
SEEN = 0x80                                                    # of a common card: the player has met it; the seven bits below count
COMMON, CARDS, MINE = 77, 110, 0xF0                            # cards by number; from 77 on there is one of each, and its byte says who has it


class Purse(U.Save):
    """A saved game with what is traded: the bag of 198 places, gil, the cards, the weapons whose making was seen (80077E70), the shops the player was in."""

    def __init__(self, characters, gfs, items=bytes(396), gil=0, cards=bytes(CARDS + 5), designs=0, visited=0):
        super().__init__(characters, gfs); self.items, self.gil, self.cards, self.designs, self.visited = bytearray(items), gil, bytearray(cards), designs, visited

    def copy(self): return Purse(self.characters, self.gfs, self.items, self.gil, self.cards, self.designs, self.visited)
    def state(self): return (*super().state(), bytes(self.items), self.gil, bytes(self.cards), self.designs, self.visited)


# -- the bag and the cards ---------------------------------------------------------------------------------------------
def carried(items, item):
    """801E5FA8."""
    return next((items[2 * k + 1] for k in range(PLACES) if items[2 * k] == item and items[2 * k + 1]), 0)


def put_away(items, item, many):
    """80021034: onto what is there, else into the first empty place, up to a hundred; the sum is a byte."""
    if not item: return
    k = next((k for k in range(PLACES) if items[2 * k] == item), None)
    if k is None: k = next((k for k in range(PLACES) if not items[2 * k]), None)
    if k is None: return
    items[2 * k] = item; items[2 * k + 1] = min(MOST, items[2 * k + 1] + many & 0xFF)


def spend(items, item, many):
    """801E6114: with the last one the place is empty; the others stay where they are."""
    k = next((k for k in range(PLACES) if items[2 * k] == item), None)
    if k is None: return
    left = max(0, items[2 * k + 1] - many); items[2 * k + 1] = left
    if not left: items[2 * k] = 0


def cards_of(cards, i):
    """80023B14: how many of a card the player has; a card never met counts as none."""
    if i < COMMON: return cards[i] & 0x7F if cards[i] & SEEN else 0
    return int(cards[CARDS + (i - COMMON >> 3)] >> (i - COMMON & 7) & 1 and cards[i] == MINE)


def lose_card(cards, i, many):
    """801E6168, 8002390C: cards go one by one; a card there is only one of belongs to nobody then (0)."""
    for _ in range(many):
        if i >= COMMON: cards[i] = 0
        elif not cards[i] & 0x7F: return
        else: cards[i] -= 1


# -- the party's abilities ----------------------------------------------------------------------------------------------
def has(K, save):
    """801F72C4: a bit for each ability for the party that a GF the party has knows, whether the GF goes with somebody or not."""
    out = 0
    for i, g in enumerate(save.gfs):
        if g[0x11] & 1:
            for a, _k, _yes in U.learnable(K, i, g, False):
                if 0 <= a - PARTY_ABILITIES < MANY: out |= 1 << a - PARTY_ABILITIES
    return out


def best_level(K, save, ability):
    """801E5880: the highest level among the GFs that know it; what a row of refining asks for is measured by it."""
    return max((U.level_of_gf(K, i, g) for i, g in enumerate(save.gfs) if g[0x11] & 1 and any(a == ability for a, _k, _y in U.learnable(K, i, g, False))), default=0)


# -- refining ----------------------------------------------------------------------------------------------------------
#: a row of refining: (gives, level, takes, how many of it, makes). A card counts from 0.
def find(rows, thing, many, level):
    """801E5B88: the first row that takes this thing: (its number, whether there are enough of it), or None when nothing is made of it or the GF's level is too low."""
    for n, (_gives, least, takes, need, _makes) in enumerate(rows):
        if takes == thing: return None if level < least else (n, many >= need)
    return None


def _have(save, kind, who, thing): return cards_of(save.cards, thing) if kind == 'card' else U._count(save.characters[who], thing) if kind == 'magic' else carried(save.items, thing)
KINDS = {0: ('item', 'magic'), 1: ('item', 'item'), 2: ('magic', 'magic'), 3: ('item', 'item'), 4: ('card', 'item')}


def room(c, spell):
    """801E6338: whether a character can take a spell: it is held already, or one of the 32 places is empty."""
    return any(c[0x10 + 2 * k] == spell and c[0x11 + 2 * k] for k in range(32)) or not all(c[0x10 + 2 * k] and c[0x11 + 2 * k] for k in range(32))


def times(save, which, row, who=0):
    """801E61B4: how often a row can be worked: as far as what it takes lasts, and until there would be a hundred of what it makes; what goes over the hundred is lost."""
    gives, _level, takes, need, makes = row; a, b = KINDS[which]; gives = gives or 1
    there = _have(save, b, who, makes)
    if there == MOST: return 0
    return min(_have(save, a, who, takes) // need, (MOST - there + gives - 1) // gives)


def refine(K, save, which, row, often, who=0):
    """801E64B4: what is made comes first, then what it was made of goes."""
    gives, _level, takes, need, makes = row; a, b = KINDS[which]; c = save.characters[who]; gives *= often; need *= often
    if b == 'magic': U.put_in(c, makes, gives); U.tidy(c); U.cut_hp(K, c)
    if a == 'card': lose_card(save.cards, takes, need)
    if b == 'item': put_away(save.items, makes, gives)
    if a == 'item': spend(save.items, takes, need)
    if a == 'magic': U.take_out(c, takes, need)
    if 'magic' in (a, b): U.tidy(c); U.cut_hp(K, c)


# -- shops -------------------------------------------------------------------------------------------------------------
def price(word, bits): return max(1, word * 15 // 2 if bits & HAGGLE else word * 10)                                                    # 801E6ACC
def worth(word, factor, bits): return max(1, word * (factor & 255) * 30 // 40 if bits & SELL_HIGH else word * (factor & 255) * 10 // 20)


def on_sale(marks, bits):
    """801E6C3C: [(item, mark)] of a shop: what has no mark is only there with Familiar."""
    return [item for item, mark in marks if item and (256 if bits & FAMILIAR else 0) + mark > 0x80]


def most_bought(gil, each, there):
    """Case 0Bh of 801E5E90: how many of a thing can be bought; 0 when the gil does not reach or a hundred are carried."""
    return 0 if gil < each or there >= MOST else min(gil // each, MOST - there)


# -- the junk shop -----------------------------------------------------------------------------------------------------
#: what a weapon is made of: (gil, ((item, how many), ...)), as `ff8_menu.Menus.weapons` has it
def can_make(makes, bag, gil):
    """801E7E98: the whole price must be there, also when Haggle takes a quarter off."""
    return gil >= makes[0] and all(bag.get(item, 0) >= many for item, many in makes[1])


def weapons_for(K, save, makes, who):
    """801E7F4C: [(weapon, whether it can be made now)] for somebody: those whose making was seen, in a magazine or because there was once all for it in a junk shop, and those that can be made
    now, which are seen with that. Only Squall to Selphie have their weapons remodelled."""
    bag = {save.items[2 * k]: save.items[2 * k + 1] for k in range(PLACES) if save.items[2 * k]}; out = []
    if who not in MAKERS: return out
    for w, made in enumerate(makes[:MAKES]):
        if K.weapon(w)[4] != who: continue
        now = can_make(made, bag, save.gil)
        if now: save.designs |= 1 << w
        if save.designs >> w & 1: out.append((w, now))
    return out


def remodel(K, save, makes, who, weapon, bits):
    """Case 0Bh of 801E81A4: the weapon becomes another; the old one is gone. A weapon somebody has already is refused."""
    c = save.characters[who]
    if c[9] == weapon or (weapon, True) not in weapons_for(K, save, makes, who): return False
    save.gil -= makes[weapon][0] * (750 if bits & HAGGLE else 1000) // 1000; c[9] = weapon
    for item, many in makes[weapon][1]: spend(save.items, item, many)
    return True


def magazines(menus):
    """{item: weapons whose making it shows}: `mmag.bin`, 68 bytes a page, at 18h the weapon (FFh none); reading the page marks it as seen (801E8AF0). An item's row says its first and last page."""
    b = menus.table('mmag.bin'); out = {}
    for item, (kind, _whom, first, last) in enumerate(menus.uses()):
        if kind == 9: shown = [b[68 * p + 0x18] for p in range(first, last + 1)]; out[item] = [w for w in shown if w != 0xFF]
    return out


# -- the bench: the game's own programs -------------------------------------------------------------------------------
OVERLAYS = {'refine': ('root/10', 0x801E5800), 'shop': ('root/9', 0x801E5800), 'ability': ('root/8', 0x801E2800)}
BAG, GIL, DESIGNS, CARD, SHOP_MARKS, OPENED, ASKED, PAD = 0x80077EBC, 0x80077E84, 0x80077E70, 0x80078658, 0x80077CC8, 0x801CF000, 0x801CE000, 0x801FAB1A


class Bench(U.Bench):
    def __init__(self, disc, page):
        J.Bench.__init__(self, disc); m = self.m; m.load(0x801EF800, disc.read('root/4')); name, at = OVERLAYS[page]; m.load(at, disc.read(name)); self.asked = []
        for a in (0x80030D48, 0x80030D78): m.hooks[a] = lambda m, a=a: self.asked.append((a, m.r[4])) or 0
        if page == 'refine': m.load(0x801E2800, disc.read('root/8'))
        m.hooks[0x801F179C] = lambda m: OPENED                                                           # the page's own record, where this bench can read it
        # the hand, the windows and the words of a page are not needed
        for a in (0x801F0948, 0x801F7B60, 0x801F0A34, 0x801F6AA4, 0x801F23D0, 0x8002D6AC, 0x8002CA58, 0x8002DCF4) + ((0x801E5BA4, 0x801E5930, 0x801E8134, 0x801E816C, 0x801E7D30, 0x801F728C, 0x801F6F88) if page == 'shop' else ()): m.hooks[a] = lambda m: 0

    def lay(self, save, party=(0, 1, 2)):
        m = self.m; m.write(BAG, bytes(save.items)); m.write(GIL, struct.pack('<I', save.gil)); m.write(DESIGNS, struct.pack('<I', save.designs)); m.write(CARD, bytes(save.cards)); m.write(SHOP_MARKS, bytes(400))
        for k in range(SHOPS): m.write(SHOP_MARKS + 20 * k + 16, struct.pack('<H', save.visited >> k & 1))
        super().lay(save, party); m.call(0x801F72C4)

    def read(self):
        m = self.m; plain = super().read(); word = lambda a: struct.unpack('<I', m.bytes(a, 4))[0]
        return Purse(plain.characters, plain.gfs, m.bytes(BAG, 396), word(GIL), m.bytes(CARD, CARDS + 5), word(DESIGNS), sum(1 << k for k in range(SHOPS) if m.bytes(SHOP_MARKS + 20 * k + 16, 2) != b'\0\0'))

    def press(self, buttons): self.m.write(PAD, struct.pack('<HH', 0, buttons))


def some_purse(rng, K, wanted=()):
    """A saved game of chance with a bag, cards and gil; `wanted`: things that are likelier to be in it."""
    plain = U.some_save(rng, K); s = Purse(plain.characters, plain.gfs); things = rng.sample(range(1, 199), rng.choice((5, 60, 150))); things = list(dict.fromkeys([*rng.sample(sorted(wanted), rng.randrange(len(wanted) + 1)), *things]))[:PLACES]
    for item, k in zip(things, rng.sample(range(PLACES), len(things))): s.items[2 * k], s.items[2 * k + 1] = item, rng.choice((1, 5, 99, 100, rng.randrange(1, 101)))
    s.gil = rng.choice((0, rng.randrange(3000), rng.randrange(100000), PURSE)); s.designs = rng.choice((0, rng.getrandbits(28))); s.visited = rng.getrandbits(20)
    for i in range(COMMON): s.cards[i] = rng.choice((0, 0, SEEN, SEEN | rng.randrange(1, 101)))
    for i in range(COMMON, CARDS): s.cards[i] = rng.choice((MINE, 0, rng.randrange(1, 0xF0)))
    for k in range(5): s.cards[CARDS + k] = rng.randrange(256) if k < 4 else rng.randrange(2)
    for i in range(16):
        for a in rng.sample(range(PARTY_ABILITIES, PARTY_ABILITIES + MANY), rng.choice((0, 2, 6))): U.know(s.gfs[i], a)
    return s


def differs(real, own):
    out = []
    for name in ('gil', 'designs', 'visited'):
        if getattr(real, name) != getattr(own, name): out.append('%s: game %X rules %X' % (name, getattr(real, name), getattr(own, name)))
    for name, step in (('items', 2), ('cards', 1)):
        a, b = getattr(real, name), getattr(own, name); out += ['%s %d: game %s rules %s' % (name, k // step, a[k:k + step].hex(), b[k:k + step].hex()) for k in range(0, len(a), step) if a[k:k + step] != b[k:k + step]][:4]
    for i in range(8): out += ['character %d %Xh: game %02X rules %02X' % (i, k, real.characters[i][k], own.characters[i][k]) for k in range(0x98) if real.characters[i][k] != own.characters[i][k]][:4]
    out += ['GF %d' % i for i in range(16) if real.gfs[i] != own.gfs[i]]; return out


def bench(disc, cases, seed=8, say=print):
    rng = random.Random(seed); K = J.Kernel(disc.read('root/128')); import ff8_menu; menus = ff8_menu.Menus(disc); all_right = True; refiners = menus.refiners(); lists = {k: [r[1:] for r in menus.refine(k)] for k in KINDS}
    makes, prices, marks = menus.weapons(), menus.prices(), menus.table('shop.bin', 640)
    word = lambda m, a, form='<I': struct.unpack(form, m.bytes(a, struct.calcsize(form)))[0]; signed = lambda v: v - (1 << 32) if v >> 31 else v

    def told(name, wrong, many, first):
        nonlocal all_right
        all_right &= not wrong; say('%s %d of %d %s come out as in the game' % ('BAD ' if wrong else 'ok  ', many - wrong, many, name)); [say('   ' + x) for x in first[:4]]

    # the abilities for the party, and what each opens
    B = Bench(disc, 'ability'); m = B.m; wrong = many = 0; first = []
    for _n in range(cases // 2):
        save = some_purse(rng, K); B.lay(save); bits = m.call(0x801F72B4); own = has(K, save); m.call(0x801E3C28); m.call(0x801E2990); many += 1
        listed = [x for x in m.bytes(0x801E3D84, m.b[m.at(0x801E3D9C)])]; shops = [x for x in m.bytes(0x801E3DA4, m.b[m.at(0x801E3DB8)])]
        if bits != own or listed != [PARTY_ABILITIES + k for k in range(MANY) if own >> k & 1] or shops != called(save.visited): wrong += 1; first.append('game %06X %s %s, rules %06X %s' % (bits, listed, shops, own, called(save.visited)))
    told("lists of the party's abilities and of the shops that can be called", wrong, many, first)

    # refining: what a row takes, how often, and what the bag, the cards and the spells are then
    B = Bench(disc, 'refine'); m = B.m; m.hooks[0x800360D0] = lambda m: m.write(m.r[5], menus.part(m.r[4])) or 0; wrong = many = done = 0; first = []
    for _n in range(cases * 4):
        r = rng.choice(refiners); which = r['list']; rows = lists[which][r['first']:r['last'] + 1]; a, b = KINDS[which]; row = rng.choice(rows); save = some_purse(rng, K, {x[2] for x in rows} | {x[4] for x in rows} if a == 'item' else ()); who = rng.randrange(8); c = save.characters[who]; ability = PARTY_ABILITIES + r['row']
        if rng.random() < .8: g = rng.randrange(16); save.gfs[g][0x11] |= 1; U.know(save.gfs[g], ability)
        if a == 'magic' and not U.held(c, row[2]): k = rng.randrange(32); U.lift(c, c[0x10 + 2 * k]); c[0x10 + 2 * k], c[0x11 + 2 * k] = row[2], rng.choice((1, 5, 100)); U.cut_hp(K, c)
        B.lay(save); save = B.read(); m.write(OPENED, bytes(0x60)); m.write(ASKED + 0x3D, bytes((ability,))); m.call(0x801E8840, ASKED); page = m.bytes(OPENED, 0x60); at = struct.unpack_from('<I', page, 0x24)[0]; many += 1
        level = page[0x47]; assert page[0x45] == which and page[0x46] == len(rows)
        own_level = best_level(K, save, ability); thing = row[2]; have = _have(save, a, who, thing); asked = signed(m.call(0x801E5B88, which, at, len(rows), thing + (which == 4), have, level)); own = find(rows, thing, have, own_level)
        if level != own_level or asked != (0 if own is None else own[0] + 1 if own[1] else -own[0] - 1): wrong += 1; first.append('%s: %d of %d at level %d: game %d, rules %s at level %d' % (r['name'], have, thing, level, asked, own, own_level)); continue
        if b == 'magic':
            m.call(0x801E6338, rows[own[0]][4] if own else row[4], 1 << who); full = m.b[m.at(0x801E8C10) + who] == 0xFF
            if full == room(save.characters[who], rows[own[0]][4] if own else row[4]): wrong += 1; first.append('%s: room for spell %d: game %s' % (r['name'], row[4], not full)); continue
            if full: continue
        if own is None or not own[1]: continue
        at_ = lambda k, v: m.write(OPENED + k, v); at_(0x48, bytes((who,))); at_(0x4D, bytes((own[0],)))
        real = signed(m.call(0x801E61B4, OPENED)); mine = times(save, which, rows[own[0]], who)
        if real != mine: wrong += 1; first.append('%s row %d: game %d times, rules %d' % (r['name'], own[0], real, mine)); continue
        if not mine: continue
        often = rng.choice((1, mine, rng.randrange(1, mine + 1))); at_(0x4F, bytes((often,))); again = m.call(0x801E64B4, OPENED); refine(K, save, which, rows[own[0]], often, who); done += 1; bad = differs(B.read(), save)
        left = find(rows, thing - (which == 4), _have(save, a, who, thing), own_level)                    # whether the page stays open; of a card the program looks at the row before it, a slip of its own
        if bad or bool(again) != bool(left and left[1]): wrong += 1; first.append('%s row %d %d times for %d: %s' % (r['name'], own[0], often, who, '; '.join(bad)))
    told('steps of refining (%d worked)' % done, wrong, many, first)

    # shops: prices, goods, buying and selling
    B = Bench(disc, 'shop'); m = B.m; wrong = many = 0; first = []; [m.write(a, menus.table(n)[:size]) for a, n, size in ((0x801EA170, 'shop.bin', 640), (0x801EA3F0, 'price.bin', 800))]
    for _n in range(cases):
        save = some_purse(rng, K); B.lay(save); bits = has(K, save); shop = rng.randrange(SHOPS); m.call(0x801E6D54, shop); save.visited |= 1 << shop; many += 1; words = prices + [(0, 0)]
        goods = [(marks[32 * shop + 2 * i], marks[32 * shop + 2 * i + 1]) for i in range(16)]; real = [x for x in m.bytes(0x801EAA28, 32)[::2] if x]; own = on_sale(goods, bits)
        asks = struct.unpack('<199I', m.bytes(0x801EAD68, 796)); pays = struct.unpack('<199I', m.bytes(0x801EAA48, 796)); bad = [i for i in range(1, 199) if asks[i] != price(words[i][0], bits) or pays[i] != worth(*words[i], bits)]
        if real != own or bad: wrong += 1; first.append('shop %d: game %s, rules %s; prices of %s' % (shop, real, own, bad[:5])); continue
        selling = rng.random() < .5; at_ = lambda k, v: m.write(OPENED + k, v); m.write(OPENED, bytes(0x60)); gil = m.call(0x801E5D28); at_(0x28, struct.pack('<I', gil)); at_(0x2C, struct.pack('<I', BAG)); at_(0x46, bytes((selling, 2)))
        held = [k for k in range(PLACES) if save.items[2 * k]]; k = rng.choice(held) if selling else rng.randrange(len(own)); item = save.items[2 * k] if selling else own[k]; at_(0x3C + 2 * selling, struct.pack('<h', k)); at_(0x10, b'\x0b\0'); B.press(0x40); m.call(0x801E5E90, OPENED)
        there = carried(save.items, item); most = there if selling else most_bought(save.gil, asks[item], there); state = word(m, OPENED + 0x10, '<H')
        if (state == 0xC) != (most > 0) or most and m.b[m.at(OPENED + 0x49)] != most: wrong += 1; first.append('%s %d of %d: game state %d, %d; rules %d' % ('sell' if selling else 'buy', item, there, state, m.b[m.at(OPENED + 0x49)], most)); continue
        if not most: continue
        n = rng.choice((1, most, rng.randrange(1, most + 1))); at_(0x48, bytes((n,))); m.call(0x801E5E90, OPENED); m.call(0x801E5C08, word(m, OPENED + 0x28))
        if selling: save.gil = min(PURSE, save.gil + n * pays[item]); spend(save.items, item, n)
        else: save.gil -= n * asks[item]; put_away(save.items, item, n)
        bad = differs(B.read(), save)
        if bad: wrong += 1; first.append('%s %d x %d: %s' % ('sell' if selling else 'buy', n, item, '; '.join(bad)))
    told('visits to a shop: goods, every price, how many, and the bag after a trade', wrong, many, first)

    # the junk shop
    wrong = many = done = 0; first = []; needed = {i for _g, parts in makes for i, _n in parts}; m.write(0x801E9BA0, menus.table('mwepon.bin')[:396])
    for _n in range(cases * 2):
        save = some_purse(rng, K, needed); who = rng.randrange(8); B.lay(save); save = B.read(); bits = has(K, save); m.call(0x801E5D28); n = m.call(0x801E7F4C, who, save.gil); real = [(x & 0x3F, bool(x & 0x80)) for x in m.bytes(0x801EB150, n)]; own = weapons_for(K, save, makes, who); many += 1
        if real != own or word(m, DESIGNS) != save.designs: wrong += 1; first.append('weapons of %d: game %s %X, rules %s %X' % (who, real, word(m, DESIGNS), own, save.designs)); continue
        able = [k for k, (w, now) in enumerate(own) if now and w != save.characters[who][9]]
        if not able: continue
        k = rng.choice(able); at_ = lambda k, v: m.write(OPENED + k, v); m.write(OPENED, bytes(0x60)); m.call(0x801E9900); m.call(0x801E7F4C, who, save.gil); [weapons_for(K, save, makes, i) for i in MAKERS if save.characters[i][0x94] & 1]
        at_(0x38, struct.pack('<HH', 1 << who, 1 << who)); at_(0x3E, bytes((1, n))); at_(0x40, bytes((0, k, 0, 1))); at_(0x44, bytes(save.characters[who][9:10])); at_(0x10, b'\x0b\0'); B.press(0x40)
        m.call(0x801E81A4, OPENED); m.call(0x801E5C08, word(m, OPENED + 0x28)); ok = remodel(K, save, makes, who, own[k][0], bits); weapons_for(K, save, makes, who); done += 1; bad = differs(B.read(), save)
        if bad or not ok: wrong += 1; first.append('%d gets weapon %d: %s' % (who, own[k][0], '; '.join(bad)))
    told('visits to the junk shop (%d weapons remodelled)' % done, wrong, many, first)
    return all_right


#: which shops cannot be called while the party is that of the dream, and the other way round [801E3D70]
DREAM_SHOPS = range(9, 16)
def called(visited, dream=False): return [k for k in range(SHOPS) if visited >> k & 1 and (k in DREAM_SHOPS) == dream]          # 801E2990


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('disc'); A.add_argument('--bench', action='store_true'); A.add_argument('--cases', type=int, default=400); A.add_argument('--magazines', action='store_true')
    a = A.parse_args(); d = X.Disc(a.disc)
    if a.magazines:
        import ff8_menu, ff8_tables
        menus = ff8_menu.Menus(d); t = ff8_tables.Tables(d); names = [r['name'] for r in t.rows('items') + t.rows('other_items')]; weapons = [r['name'] for r in t.rows('weapons')]
        for item, shown in magazines(menus).items(): print('%-18s %s' % (names[item], ', '.join(weapons[w] for w in shown) or '-'))
    if a.bench: return 0 if bench(d, a.cases) else 1


if __name__ == '__main__':
    sys.exit(main())
