#!/usr/bin/env python3
"""Final Fantasy, MSX2 (Micro Cabin, 1989): files, tables, texts, maps and people, read from the owner's disk images.

  python3 -B tools/ff1_msx.py GAME.dsk --check                     # what is read whole
  python3 -B tools/ff1_msx.py GAME.dsk --files                     # the files of the disk
  python3 -B tools/ff1_msx.py GAME.dsk --extract NAME OUT          # one of them
  python3 -B tools/ff1_msx.py GAME.dsk --against FAMICOM.nes       # every value that is another one there
  python3 -B tools/ff1_msx.py GAME.dsk --people 0                  # who stands on a map
  python3 -B tools/ff1_msx.py USER.dsk --saves                     # what a user disk holds

The game keeps the Famicom's tables, texts and maps byte for byte, in files with names. The reader puts them back to their places on the
cartridge and lets tools/ff1_nes.py read them. Places: data/ff1_msx.json; evidence: docs/games/ff1-msx.md."""
import argparse, json, os, struct, sys, zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff1_nes


BOOK = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "ff1_msx.json"), encoding="utf-8")); NES = ff1_nes.BOOK; SECTOR = 512
at = lambda v: int(v, 16)
MARKED = [*range(0x8F, 0x9E), *range(0xA3, 0xA8), *range(0xCF, 0xDE), *range(0xE3, 0xE8), *range(0xA3, 0xA8), *range(0xE3, 0xE8)]      # the letters that take a mark, in the order of codes 48 to 79


class Disk:
    """A disk image: its files by name and by number."""
    def __init__(self, path=None, data=None):
        if data is None:
            with open(path, 'rb') as f: data = f.read()
        if len(data) != BOOK['size']: raise ValueError('not an image of 737,280 bytes')
        self.b = data; self.known = BOOK['disks'].get('%08x' % zlib.crc32(data)); self.files = {}; self.sectors = {}; self.numbers = {}; k = BOOK['directory']
        for i in range(k['count']):
            row = data[at(k['at']) + k['size'] * i:][:k['size']]; first, last = struct.unpack('<2H', row[12:])
            if row[:1] in (b'@', b'\0', b'\x55') or not first <= last < len(data) // SECTOR: continue
            try: name = row[:12].decode('ascii').replace(' ', '')
            except UnicodeDecodeError: continue
            self.files[name] = data[first * SECTOR:(last + 1) * SECTOR]; self.sectors[name] = first, last; self.numbers[i] = name

    def at(self, place, n): name, p = place; return self.files[name][at(p):at(p) + n]

    def sector(self, first, n): return self.b[first * SECTOR:(first + n) * SECTOR]


class Rom(ff1_nes.Rom):
    """The game, asked as if it were the Famicom cartridge: ``b`` is the program data of one, with the disk's bytes in it and 0 where the disk has nothing (its machine code, its pictures)."""
    def __init__(self, path=None, data=None):
        d = self.disk = Disk(path, data)
        if not {'MONNAME.MSG', 'BDATA.TBL', 'SMAP.COM', 'EXDATA1.COM', 'MAIN.MAP'} <= set(d.files): raise ValueError('not the game disk of Final Fantasy for MSX2')
        self.known = d.known; b = self.b = bytearray(NES['size']); self.filled = []
        for name, p, there, n in BOOK['famicom']: b[at(there):at(there) + at(n)] = d.files[name][at(p):at(p) + at(n)]; self.filled.append((at(there), at(n), name, at(p)))
        self.latin = b[0x28200] >= 0x80 and sum(v >= 0xA4 and v < 0xBE for v in b[0x28200:0x2B580]) > 4000 if self.known is None else self.known.get('letters') == 'latin'
        self.letters = {at(k): v for k, v in NES['letters']['latin' if self.latin else 'kana'].items()}; self.two = {}
        if self.latin:
            self.letters.update({at(k): v for k, v in BOOK['letters']['latin'].items()}); p = NES['pairs']; self.two = {at(p['first']) + i: bytes(v) for i, v in enumerate(self._pairs())}
        else:
            m = NES['marked']
            for i, v in enumerate(MARKED): self.letters[at(m['first']) + i] = chr(ord(self.letters[v]) + (1 if i < m['voiced'] else 2))
        self._made(); self.b = bytes(b)

    def _pairs(self):
        """The two letters of each short code of the English translation, nearly those of the American cartridge: they stand in the first sector."""
        k = BOOK['pairs']; p = at(k['at']); return [self.disk.b[p + 2 * i:p + 2 * i + 2] for i in range(k['count'])]

    def _made(self):
        """What the disk has in another form: the places of texts, layouts and their places, people, what may be learnt, the chances of formations."""
        b, d = self.b, self.disk
        if self.latin:                                       # the translation has its menus behind the Japanese ones (MENU.COM A831) and counts from there
            name, p, n = BOOK['made']['menus_latin']; t = NES['texts']['menus']; q = self.place(at(t['bank']), at(t['at'])) + 2 * t['count']; b[q:q + at(n)] = d.files[name][at(p):at(p) + at(n)]
        for name in BOOK['made']['pointers']:
            t = NES['texts'][name]; bank = at(t['bank']); list_ = self.place(bank, at(t['at'])); own = BOOK['made'][name] if name in BOOK['made'] else None; p = at(own['first']) if own else list_ + 2 * t['count']; found = []
            for _ in range(own['texts'] if own else t['count']): found.append(p); p = self.end(p, t.get('numbered', False))
            for i, n in enumerate(d.at(own['at'], t['count']) if own else range(t['count'])): struct.pack_into('<H', b, list_ + 2 * i, found[n] - bank * ff1_nes.BANK + 0x8000)
        if self.latin:                                       # in the translation the first one is a name of an attack, the messages come behind it
            t = NES['texts']['battle']; bank = at(t['bank']); p = self.end(at('2CC40'))
            for i in range(t['count']): struct.pack_into('<H', b, self.place(bank, at(t['at'])) + 2 * i, p - bank * ff1_nes.BANK + 0x8000); p = self.end(p)
        k = NES['maps']; list_ = at(k['layouts']['at']); p = list_ + 2 * k['count']; self.layouts = []
        for m in range(k['count']):
            x = d.files['SUB%02X.MAP' % m]; q = 0; n = 0
            while x[q] != 0xFF: n += 1 if x[q] < 0x80 else x[q + 1] or 256; q += 1 if x[q] < 0x80 else 2
            q += 1; self.layouts.append((n, any(x[q:]))); b[p:p + q] = x[:q]; struct.pack_into('<H', b, list_ + 2 * m, (p // ff1_nes.BANK - 4) << 14 | p % ff1_nes.BANK); p += q
        k = NES['maps']['people']; self.rows = [self.people(m) for m in range(NES['maps']['count'])]; flags = at(NES['values']['start']['flags']); shown = d.at(BOOK['people']['start']['at'], BOOK['people']['start']['count'])
        for m, rows in enumerate(self.rows):
            for i, r in enumerate(rows[:15]): b[at(k['at']) + 0x30 * m + 3 * i:at(k['at']) + 0x30 * m + 3 * i + 3] = bytes([r['kind'], r['across'] | r['still'] << 6 | r['in_room'] << 7, r['down']])
            for r in rows: b[at(k['look']) + r['kind']] = r['look']; b[flags + r['kind']] = 1 if not r['shown_by'] else shown[r['shown_by'] - 1]
        p = at(NES['values']['world_rates']['at']); b[p:p + 2] = bytes([b[at(NES['tables']['rates']['at'])]] * 2)      # on foot and at sea: 435C takes the first number of the list by map for both
        words = struct.unpack('<64H', d.at(BOOK['learn']['at'], 128)); list_ = at(NES['fixed']['may_learn'][0]); p = list_ + 24
        for c in range(12): struct.pack_into('<H', b, list_ + 2 * c, p + 8 * c - 0x38000 + 0x8000); b[p + 8 * c:p + 8 * c + 8] = bytes(sum((words[8 * lv + i] >> 11 - c & 1) << 7 - i for i in range(8)) for lv in range(8))
        limits = [*d.at(BOOK['chances']['at'], 7), 256]; p = at(NES['fixed']['formation_chances'][0]); b[p:p + 64] = bytes(next(i for i, v in enumerate(limits) if 4 * n < v) for n in range(64))
        p = at(NES['fixed']['class_bits'][0]); b[p:p + 24] = struct.pack('<12H', *(1 << 11 - c for c in range(12)))
        p = at(NES['fixed']['armour_kinds'][0]); b[p:p + 40] = bytes([0] * 16 + [1] * 9 + [2] * 7 + [3] * 8)          # A46B of MENU.COM compares with these places

    def fixed(self, name): return at(NES['fixed'][name][0])

    def people(self, m):
        """The rows of the persons of map ``m`` as {field: number}."""
        k = BOOK['people']; raw = b''.join(self.disk.files[f] for f in k['files'])[256 * m:256 * m + 256]
        return [dict(zip(k['fields'], raw[16 * i:16 * i + 16])) for i in range(16) if raw[16 * i]]


def user(disk):
    """Whether this is a user disk: a slot that says NEW or holds four members as the rules allow them."""
    k = BOOK['save']; r = disk.sector(k['first'], k['sectors'])
    return r[:3] == b'NEW' or all(r[64 * i] < 12 and r[64 * i + 38] <= 50 and all(0 < v or not n for n, v in enumerate(r[64 * i + 2:64 * i + 6])) and struct.unpack_from('<2H', r, 64 * i + 10)[1] in range(1, 1000) for i in range(4)) and len(set(r)) > 8


def saves(disk):
    """What a user disk holds: {slot: {members, spells, things, gil, place, chests}}."""
    k = BOOK['save']; out = {}; kana = {at(a): v for a, v in NES['letters']['kana'].items()}; [kana.__setitem__(0x48 + i, chr(ord(kana[v]) + (1 if i < 40 else 2))) for i, v in enumerate(MARKED)]
    for slot in range(4):
        raw = disk.sector(k['first'] + k['step'] * slot, k['sectors'])
        if raw[:3] == b'NEW' or len(set(raw)) < 4: continue
        members = []
        for i in range(4):
            r = raw[64 * i:64 * i + 64]; s = raw[256 + 64 * i:320 + 64 * i]
            members.append({'class': r[0], 'state': r[1], 'name': ''.join(kana.get(v, '?') for v in r[2:6]).strip(), 'experience': int.from_bytes(r[6:10], 'big'), 'hp': struct.unpack_from('<2H', r, 10), 'numbers': tuple(r[16:21]),
                            'weapons': [(v & 0x7F, v > 0x7F) for v in r[24:28] if v], 'armour': [(v & 0x7F, v > 0x7F) for v in r[28:32] if v], 'level': r[38], 'spells': [v for v in s[:32] if v], 'charges': tuple(s[32:40]), 'most_charges': tuple(s[40:48])})
        out[slot] = {'members': members, 'things': {i + 1: v for i, v in enumerate(raw[k['things']:k['things'] + 27]) if v}, 'gil': int.from_bytes(raw[k['gil']:k['gil'] + 3], 'big'), 'map': raw[k['place']], 'across': 32 * raw[k['place'] + 1] + raw[k['place'] + 2], 'down': 32 * raw[k['place'] + 3] + raw[k['place'] + 4], 'chests_left': sum(map(bool, raw[k['chests']:])), 'story': {a: raw[a - 0xC000] for a in (*range(0xC200, 0xC215), *range(0xC2D5, 0xC2F4))}}
    return out


def against(r, o):
    """[(table, row, field, there, here)] beside a Famicom cartridge, with the texts, the shops, the maps and the people."""
    out = [(t, i, f, o.row(t, i)[f], v) for t in NES['tables'] if t != '_' for i in range(r.count(t)) for f, v in r.row(t, i).items() if v != o.row(t, i)[f]]
    out += [('texts', name, i, o.text(name, i), r.text(name, i)) for name in NES['texts'] for i in range(NES['texts'][name]['count']) if r.text(name, i) != o.text(name, i)]
    out += [('shops', i, 'goods', o.shop(i), r.shop(i)) for i in range(NES['values']['shops']['count']) if r.shop(i) != o.shop(i)]
    out += [('usable', '%s %d' % (kind, i), 'classes', o.usable(kind, i), r.usable(kind, i)) for kind in ('weapons', 'armour') for i in range(40) if r.usable(kind, i) != o.usable(kind, i)]
    G = NES['values']['growth_by_class']; out += [('growth_by_class', c, k, o.b[at(G[k]) + c], r.b[at(G[k]) + c]) for k in ('hit', 'magic_defence') for c in range(12) if r.b[at(G[k]) + c] != o.b[at(G[k]) + c]]
    out += [('learnable', i, 'classes', o.learnable(i), r.learnable(i)) for i in range(64) if r.learnable(i) != o.learnable(i)]
    p = at(NES['values']['world_rates']['at']); out += [('world_rates', i, 'below', o.b[p + i], r.b[p + i]) for i in range(2) if o.b[p + i] != r.b[p + i]]
    import ff1_nes_media as media
    a, b = media.Maps(r), media.Maps(o); S = BOOK['songs']; tunes = [S['famicom'][r.disk.numbers[n][:-4]] for n in r.disk.at(S['by_map'], NES['maps']['count'])]
    out += [('songs', m, 'song', 7 + b.tiles(m), n) for m, n in enumerate(tunes) if n != 7 + b.tiles(m)]
    for m in range(NES['maps']['count']):
        if a.squares(m) != b.squares(m): out.append(('maps', m, 'squares', '', ''))
        if a.marks(m) != b.marks(m): out.append(('maps', m, 'marks', b.marks(m), a.marks(m)))
        here, there = ([p[:6] for p in x.people(m)] for x in (a, b))
        if here != there: out.append(('maps', m, 'people', there, here))
        out += [('looks', p[0], 'look', b.look(p[0]), a.look(p[0])) for p in b.people(m) if a.look(p[0]) != b.look(p[0])]
    if media.World(r).rows() != media.World(o).rows(): out.append(('world', 0, 'squares', '', ''))
    return out


def checks(r):
    d = r.disk; out = []; say = lambda what, good, of: out.append((what, good, of))
    taken = sorted((a, b) for a, b in d.sectors.values()); say('files that begin behind the one before', sum(a[1] < b[0] for a, b in zip(taken, taken[1:])), len(taken) - 1)
    say('maps whose layout has 4,096 squares, with nothing but 0 behind it in the file', sum(n == 4096 and not rest for n, rest in r.layouts), len(r.layouts))
    raw = b''.join(d.files[f] for f in BOOK['people']['files']); rows = [raw[i:i + 16] for i in range(0, 16 * 16 * 61, 16)]; full = [q for q in rows if q[0]]
    say('persons whose place is written twice alike, the first time doubled', sum(q[2] == 2 * q[10] and q[3] == 2 * q[11] and not any(q[12:]) and not q[1] and not q[6] for q in full), len(full)); say('bytes behind the last map', sum(map(bool, raw[16 * 16 * 61:])), 0)
    out += [c for c in ff1_nes.checks(r) if not c[0].startswith(('the program data is', 'spells with a kind', 'texts of the list "attacks"', 'one byte, 0', 'formations end') + (('texts of the list "battle"', 'texts with a byte') if r.latin else ()))]; return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); add = p.add_argument; add('disk'); add('--check', action='store_true'); add('--files', action='store_true'); add('--extract', nargs=2, metavar=('NAME', 'OUT')); add('--against'); add('--people', type=int)
    add('--saves', action='store_true'); add('--texts', choices=list(NES['texts'])); add('--table', choices=[k for k in NES['tables'] if k != '_']); a = p.parse_args(); d = Disk(a.disk)
    if a.files: [print('%3d %-12s sectors %4d to %4d  %6d bytes' % (i, n, *d.sectors[n], len(d.files[n]))) for i, n in d.numbers.items()]
    if a.extract:
        with open(a.extract[1], 'wb') as f: f.write(d.files[a.extract[0].upper()])
    if a.saves:
        for slot, s in saves(d).items():
            print('slot %d: map %d at %d,%d, %d gil, %d chests not opened, things %s' % (slot + 1, s['map'], s['across'], s['down'], s['gil'], s['chests_left'], s['things']))
            for m in s['members']: print('  ', m)
            import ff1_msx_people; print('   story: ' + ', '.join(ff1_msx_people.flag(b, v) for b, v in s['story'].items() if v or 0xC2D8 < b < 0xC2F0))
    if not (a.check or a.against or a.people is not None or a.texts or a.table): return 0
    r = Rom(a.disk); bad = 0
    if a.check:
        for what, good, of in checks(r): bad += good != of; print('%s  %-22s %s' % ('ok  ' if good == of else 'open', '%s of %s' % (good, of) if type(of) is int else good if good != of else '', what))
    if a.texts: [print('%3d %s' % (i, r.text(a.texts, i))) for i in range(NES['texts'][a.texts]['count'])]
    if a.table: [print('%3d %s %s' % (i, r.named(a.table, i), r.row(a.table, i))) for i in range(r.count(a.table))]
    if a.people is not None: [print(q) for q in r.rows[a.people]]
    if a.against: D = against(r, ff1_nes.Rom(a.against)); [print(*(str(x)[:100] for x in q)) for q in D]; print(len(D), 'differences')
    return 1 if bad else 0


if __name__ == '__main__': sys.exit(main())
