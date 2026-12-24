#!/usr/bin/env python3
"""Final Fantasy IV: The Complete Collection (PSP): the archive of the disc, with Final Fantasy IV, the Interlude and The After Years.

  python3 -B tools/ff4_psp.py DISC.chd --check             # every file unpacks to its size, every list of files holds
  python3 -B tools/ff4_psp.py DISC.chd --list [TEXT]       # files, and what lies in them
  python3 -B tools/ff4_psp.py DISC.chd --out DIR [TEXT]    # those files unpacked
  python3 -B tools/ff4_psp.py DISC.chd --texts en [FIRST LAST] | --script 302 | --tale ryd

PAC0.BIN lists the files of PAC1.BIN; `DISC` may also be a folder that holds both. Pictures and maps: tools/ff4_psp_media.py. Evidence: docs/games/ff4-psp.md. Files are only read; keep DIR out of Git. Standard library only.
"""
import argparse, json, os, struct, sys
from collections import namedtuple
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

File = namedtuple('File', 'name folder at size room')
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'ff4_psp.json'), encoding='utf-8') as _f: BOOK = json.load(_f)
LETTERS = ''.join(BOOK['letters'])                         # by glyph: codes 1 to C7 are glyphs 0 to 198, two-byte codes from C800 on are 199 and up
LANGUAGES = {'en': 'message_en', 'fr': 'message_fr', 'jp': 'message_jp'}
LIST, DATA = 'PSP_GAME/USRDIR/PAC0.BIN', 'PSP_GAME/USRDIR/PAC1.BIN'


def unpack(d):
    """(bytes, bytes read) of an .lzs file: the size, then LZSS with a ring of 4,096 bytes that starts at FEE; the lowest bit of a flag byte comes first."""
    n = int.from_bytes(d[:4], 'little') + 0xFEE; out = bytearray(0xFEE); p = 4
    while len(out) < n:
        flags = d[p]; p += 1
        for k in range(8):
            if len(out) >= n: break
            if flags >> k & 1: out.append(d[p]); p += 1; continue
            a, b = d[p], d[p + 1]; p += 2; m = (b & 15) + 3; q = len(out); s = q - ((q - (a | (b & 0xF0) << 4)) % 4096 or 4096)
            if q - s >= m: out += out[s:s + m]
            else:
                for i in range(m): out.append(out[s + i])
    return bytes(out[0xFEE:n]), p


def contents(u):
    """[(name, kind, place, size)] of the files in an unpacked file, or None. Rows of 64 bytes: how many files (first row only), kind, place, size, number, name."""
    n = struct.unpack_from('<H', u)[0]; out = []
    if not 0 < n * 64 <= len(u): return None
    for i in range(n):
        _n, kind, at, size, number = struct.unpack_from('<2H3I', u, 64 * i)
        if number != i or at < 64 * n or at + size > len(u): return None
        out.append((u[64 * i + 16:64 * i + 64].split(b'\0')[0].decode('cp932', 'replace'), kind, at, size))
    return out


def picture(b):
    """A picture as TIM2; most are packed behind the letters LZTX."""
    return unpack(b[4:])[0] if b[:4] == b'LZTX' else b


class Archive:
    def __init__(self, path):
        if os.path.isdir(path):
            with open(os.path.join(path, 'PAC0.BIN'), 'rb') as f: b = f.read()
            self.f = open(os.path.join(path, 'PAC1.BIN'), 'rb'); self.size = os.path.getsize(self.f.name); self._read = lambda at, n: (self.f.seek(at), self.f.read(n))[1]
        else:
            import chd
            d = self.f = chd.Chd(path); files = {n: (lba, size) for n, lba, size in chd.iso(d)[1]}; b = d.read(*files[LIST]); lba, self.size = files[DATA]
            self._read = lambda at, n: d.read(lba + at // 2048, at % 2048 + n)[at % 2048:]
        _head, count, names, _x = struct.unpack_from('<4I', b); start = len(b) - names; rows = start - 64 * count
        name = lambda o: b[start + o:b.index(0, start + o)].decode('ascii')
        self.folders = [struct.unpack_from('<6i', b, p) for p in range(32, rows, 32)]          # number, parent, first file, files, files, row that names it
        self.rows = [struct.unpack_from('<8I', b, rows + 64 * i) for i in range(count)]
        title = {f[0]: name(self.rows[f[5]][1]) if f[5] >= 0 else '' for f in self.folders}; parent = {f[0]: f[1] for f in self.folders}
        def path_of(k): return (path_of(parent[k]) + '/' if parent[k] > 0 else '') + title[k]
        self.files = {}
        for f in self.folders:
            for r in self.rows[f[2]:f[2] + f[3]] if f[2] >= 0 else []:
                x = File(name(r[1]), path_of(f[0]) if f[0] else '', r[3], r[4], r[7])
                if x.size: self.files[(x.folder + '/' if x.folder else '') + x.name] = x

    def raw(self, path): f = self.files[path]; return self._read(f.at, f.size)

    def file(self, path): return unpack(self.raw(path))[0] if path.endswith('.lzs') else self.raw(path)

    def inside(self, path):
        """{name: bytes} of the files in a file."""
        u = self.file(path); return {n: u[at:at + size] for n, _k, at, size in contents(u) or ()}


def words(b):
    """A text in signs. <n3>: a number the text carries, which names a member, an item or an amount; <who 3>: who speaks; ' / ' and ' | ': new line, next window."""
    out, i, n = '', 0, len(b)
    while i < n:
        c = b[i]; more = b[i + 1] if i + 1 < n else 0; i += 1
        if 0 < c < 0xC8: out += LETTERS[c - 1]
        elif c <= 0xD0 and c:
            g = 199 + (c - 0xC8 << 8 | more); out += LETTERS[g] if g < len(LETTERS) else '<%02x%02x>' % (c, more); i += 1
        elif c == 0xFD: out += ' '
        elif c == 0xFE: out += ' / '
        elif c == 0xFF: out += ' | '
        elif c == 0xF5: out += '<n%d>' % (more - 1); i += 1
        elif c == 0xF2 and more == 0xF5: out += '<who %d>' % (b[i + 1] - 1 if i + 1 < n else -1); i += 2
        elif c in (0xF1, 0xFC) or not c and i == n: pass            # the number that follows is a name; a line set in by one sign; the end
        else: out += '<%02x>' % c
    return out


class Texts:
    """25,651 texts in three languages under the same numbers."""
    def __init__(self, archive): self.archive = archive; self._raw = {}

    def raw(self, language):
        if language not in self._raw:
            b = self.archive.file('data/message/%s.lzs' % LANGUAGES[language]); n = struct.unpack_from('<I', b)[0] // 4; at = struct.unpack_from('<%dI' % n, b) + (len(b),)
            self._raw[language] = [b[p:q] for p, q in zip(at, at[1:])]
        return self._raw[language]

    def text(self, i, language='en'): return words(self.raw(language)[i])

    def name(self, kind, i, language='en'): return ' '.join(self.text(BOOK['texts'][kind] + i, language).replace('<f3><n3>', ', ').replace('<f3><n2>', ' ').split()).replace(' ,', ',')


class Scripts:
    """data/event.lzs, script.bin: the scripts of Final Fantasy IV and the Interlude in the language of the Advance version. Commands are u16, some arguments are wider, 41 commands are new."""
    def __init__(self, archive):
        import ff4_gba
        self.size, self.code = ff4_gba.SIZE, ff4_gba.CODE; b = archive.inside('data/event.lzs')['script.bin']; n = struct.unpack_from('<I', b)[0]; at = struct.unpack_from('<%dI' % n, b, 4); base = 4 + 4 * n
        self.raw = [b[base + p:base + q] for p, q in zip(at, at[1:] + (len(b) - base,))]
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'ff4_gba.json'), encoding='utf-8') as f: old = json.load(f)['commands']
        self.commands = {}
        for k, v in old.items():
            wide = BOOK['wider'].get('%02X' % int(k, 16), ())
            self.commands[int(k, 16)] = {**v, 'args': [[f[0], 'u16'] + list(f[2:]) if f[0] in wide else f for f in v['args']]}
        for k, n in BOOK['new_commands'].items(): self.commands[int(k, 16)] = {'name': 'new_%s' % k.lower(), 'args': [['byte_%d' % j, 'u8'] for j in range(n)]}

    def script(self, i):
        """[(place, command, {argument: value})] of script ``i``, counted from 1; FFFF ends a part. ValueError where the bytes do not fit the commands."""
        s, p, out = self.raw[i - 1], 0, []
        while p < len(s):
            c = struct.unpack_from('<H', s, p)[0]; q = p + 2; d = {}
            if c == 0xFFFF: out.append((p, None, d)); p = q; continue
            if c not in self.commands: raise ValueError('script %d: command %04X at %d' % (i, c, p))
            for f in self.commands[c]['args']:
                if f[1] == 'u16x32': d[f[0]] = list(struct.unpack_from('<32H', s, q)); q += 64; continue
                if q + self.size[f[1]] > len(s): raise ValueError('script %d ends inside a command' % i)
                d[f[0]] = struct.unpack_from('<' + self.code[f[1]], s, q)[0]; q += self.size[f[1]]
            out.append((p, c, d)); p = q
        return out


TALE_FILES = {'epk.dat': 'fep/epk.dat', 'mpk.dat': 'fmp/mpk.dat', 'mpidx.dat': 'fmp/mpidx.dat', 'anim.dat': 'fld/anim.dat', 'monster.dat': 'ene/monster.dat', 'item.dat': 'item.dat', 'magic.dat': 'magic.dat',
              'abirity.dat': 'abirity.dat', 'band.bin': 'band.bin', 'level.dat': 'fld/level.dat', 'start.dat': 'start.dat', 'eth.bin': 'btl/eth.bin', 'form.bin': 'btl/form.bin',
              'WorldData_List.bin': 'wld/data/WorldData_List.bin', 'W_Encount.ewb': 'wld/data/W_Encount.ewb'}


def phone_items(b, texts):
    """item.dat in the form of the phones. This version keeps the rows, 36 bytes each, without the two texts in front of them: name and help are texts 3483 and 7225 on."""
    n = struct.unpack_from('<h', b)[0]; out = bytearray(b[:2])
    if len(b) != 2 + 36 * n: raise ValueError('item.dat')
    for i in range(n):
        for kind in ('items', 'item_help_later'):
            t = texts.text(BOOK['texts'][kind] + i, 'jp').replace(' / ', ';').replace('<f3><n3>', ';').replace('<f3><n2>', '').encode('cp932', 'replace')[:255]; out += bytes((len(t),)) + t
        out += b[2 + 36 * i:38 + 36 * i]
    return bytes(out)


def tale(archive, which, texts=None):
    """The files of a tale of The After Years under the names they have on the phones, as tools/ff4_phone.py and ff4_phone_media.py want them. With ``texts``, the items too."""
    out = {}
    extra = [p for p in archive.files if p.startswith('data/tadat/sp/') and p.lower().endswith('_%s.lzs' % which.lower())]
    for path in ('data/tadat/tadat.lzs', *extra, 'data/event/evtta_%s.lzs' % which):
        for n, b in archive.inside(path).items(): out[TALE_FILES.get(n, n)] = b
    if texts is not None and 'item.dat' in out: out['item.dat'] = phone_items(out['item.dat'], texts)
    return out


def checks(r):
    """{claim: (hits, of)}"""
    out = {}; F = sorted(r.files.values(), key=lambda f: f.at)
    out['files that follow each other, the last ends the archive'] = (sum(a.at + a.room == b for a, b in zip(F, [f.at for f in F[1:]] + [r.size])), len(F)); good = lists = of = inner = 0
    for path in r.files:
        if not path.endswith('.lzs'): continue
        d = r.raw(path); u, end = unpack(d); of += 1; good += end == len(d); c = contents(u)
        if c is None: continue
        lists += 1; inner += len(c)
    out['packed files read to their last byte'] = (good, of); out['packed files with a list of files (the others are the three of texts)'] = (lists, of - 3); out['files in them'] = (inner, inner)
    T = Texts(r); out['texts closed by 0, in the order of their places'] = (sum(x[-1:] == b'\0' for l in LANGUAGES for x in T.raw(l)), 3 * len(T.raw('en')))
    unknown = sum('<c' in T.text(i, l) or '<d' in T.text(i, l) for l in LANGUAGES for i in range(len(T.raw(l)))); out['texts with a sign that has no letter'] = (unknown, 0)
    S = Scripts(r); good = said = full = 0
    for i in range(1, len(S.raw) + 1):
        try: x = S.script(i)
        except ValueError: continue
        good += 1
        for _p, _c, d in x:
            if 'text' in d: said += 1; full += len(T.raw('en')[d['text']]) > 1
    out['scripts of Final Fantasy IV and the Interlude read to their last byte'] = (good, len(S.raw)); out['texts they name that are not empty'] = (full, said); good = of = 0
    import ff4_phone, ff4_phone_media
    for k in BOOK['tales']:
        for b in ff4_phone_media.Phone(tale(r, k)).map_files().values(): of += 1; good += ff4_phone_media.field_map(b)['end'] == len(b)
    out['maps of The After Years that the reader of the phone version takes whole'] = (good, of)
    rows, at = ff4_phone._counted(tale(r, 'pro', T)['item.dat'], ff4_phone.ITEM + ' u8:equip_high'); out['items read with the fields of the phones'] = (len(rows) if at.p == len(at.b) else 0, 495); return out


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('disc'); A.add_argument('--check', action='store_true')
    A.add_argument('--list', nargs='?', const=''); A.add_argument('--out', nargs='+')
    A.add_argument('--texts', nargs='+'); A.add_argument('--script', type=int); A.add_argument('--tale'); a = A.parse_args(); r = Archive(a.disc)
    if a.check:
        v = checks(r)
        for k, (n, of) in v.items(): print('%-4s %d of %d %s' % ('ok' if n == of else 'FAIL', n, of, k))
        return any(n != of for n, of in v.values())
    if a.list is not None:
        for path, f in r.files.items():
            if a.list not in path: continue
            print('%-44s %9d' % (path, f.size))
            if a.list and path.endswith('.lzs'):
                for n, kind, _at, size in contents(r.file(path)) or (): print('    %-40s %9d  kind %d' % (n, size, kind))
    if a.texts:
        T = Texts(r); lo, hi = (list(map(int, a.texts[1:])) + [None, None])[:2] if a.texts[1:] else (0, None)
        for i in range(lo or 0, (hi if hi is not None else (lo if a.texts[1:] else len(T.raw(a.texts[0])) - 1)) + 1):
            x = T.text(i, a.texts[0])
            if x: print(i, x)
    if a.script:
        T, S = Texts(r), Scripts(r)
        for p, c, d in S.script(a.script): print('%5d  %s' % (p, 'end' if c is None else S.commands[c]['name'] + ' ' + ', '.join('%s %s' % (k, '%d "%s"' % (v, T.text(v)) if k == 'text' else v) for k, v in d.items())))
    if a.tale:
        import ff4_phone_media as M
        T = Texts(r); base = BOOK['tales'][a.tale]['texts']; said = lambda n: T.text(base + n)
        for n, m in M.maps(M.Phone(tale(r, a.tale))).items():
            print('%d %s, %d x %d' % (n, m['name'], m['width'], m['height']))
            for e, script in m['events']:
                for op, d in script:
                    if op == 0: print('    ' + said(M.operands(op, d)['message']))
    if a.out:
        for path in r.files:
            if (a.out[1] if len(a.out) > 1 else '') not in path: continue
            for n, b in (r.inside(path) or {'': r.file(path)}).items():
                there = os.path.join(a.out[0], *path.replace('.lzs', '').split('/'), *([os.path.basename(n.replace('\\', '/'))] if n else [])); os.makedirs(os.path.dirname(there), exist_ok=True)
                with open(there, 'wb') as o: o.write(picture(b))
    return 0


if __name__ == '__main__': sys.exit(main())
