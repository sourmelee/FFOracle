#!/usr/bin/env python3
"""Saved games of the six Pixel Remasters: opened, laid out field by field, in words. Page: docs/games/pr-saves.md.

  python3 -B tools/pr_save.py GAME_FOLDER SAVE                what is in it, in short: when, where, who, with what
  python3 -B tools/pr_save.py GAME_FOLDER SAVE --all          every field with what it means
  python3 -B tools/pr_save.py GAME_FOLDER SAVE --json OUT     the whole as JSON, the texts inside texts opened
  python3 -B tools/pr_save.py GAME_FOLDER SAVE --picture OUT  the picture beside the slot (PNG)
  python3 -B tools/pr_save.py GAME_FOLDER --names             which file in the folder of saves is which slot

Saves of the Steam versions lie in Documents/My Games/FINAL FANTASY ... PR/Steam/<number of the account>/ under names that say nothing (``--names`` tells). The key that opens them is made from two words that
stand in the game's own list of names (global-metadata.dat); the tool reads them from the user's folder and does not hold them. Standard library only, read-only: it writes no saves."""
import argparse, base64, functools, hashlib, json, os, struct, sys, zlib

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import pr_game, pr_meta  # noqa: E402

with open(os.path.join(HERE, '..', 'data', 'pr_save.json'), encoding='utf8') as f: BOOK = json.load(f)
CLASSES, FILES = BOOK['classes'], BOOK['files']
MANAGER = 'Last.Management.SaveSlotManager'


# -- the lock: Rijndael with blocks and keys of 256 bits, block after block (CBC); not AES, whose blocks have 128 bits

def _tables():
    power, log = [1] * 255, [0] * 256; x = 1
    for k in range(255): power[k] = x; log[x] = k; x ^= x << 1; x = (x ^ 0x11B) & 0xFF if x > 0xFF else x
    box = [0x63] * 256
    for v in range(1, 256): b = power[(255 - log[v]) % 255]; box[v] = b ^ (b << 1 | b >> 7) & 0xFF ^ (b << 2 | b >> 6) & 0xFF ^ (b << 3 | b >> 5) & 0xFF ^ (b << 4 | b >> 4) & 0xFF ^ 0x63
    return power, log, box


POWER, LOG, BOX = _tables(); BACK = [BOX.index(v) for v in range(256)]


def times(a, b): return POWER[(LOG[a] + LOG[b]) % 255] if a and b else 0


def mixed(box, row): return [[struct.unpack('>I', bytes(times(box[v], row[(k - r) % 4]) for k in range(4)))[0] for v in range(256)] for r in range(4)]


LOCK, OPEN = mixed(BOX, (2, 1, 1, 3)), mixed(BACK, (14, 9, 13, 11)); TURN = [mixed(range(256), (14, 9, 13, 11))[r] for r in range(4)]
SHIFT = (0, 1, 3, 4)                                                    # how far each line of a block of eight columns is moved


class Lock:
    """``shut`` and ``open`` for whole blocks of 32 bytes; ``key`` 32 bytes, ``start`` 32 bytes."""

    def __init__(self, key, start):
        w = list(struct.unpack('>8I', key)); r = 1; self.start = start
        word = lambda v: BOX[v >> 24] << 24 | BOX[v >> 16 & 255] << 16 | BOX[v >> 8 & 255] << 8 | BOX[v & 255]
        for k in range(8, 120):
            v = w[k - 1]
            if k % 8 == 0: v = word((v << 8 | v >> 24) & 0xFFFFFFFF) ^ r << 24; r = times(r, 2)
            elif k % 8 == 4: v = word(v)
            w.append(w[k - 8] ^ v)
        self.keys = [w[k:k + 8] for k in range(0, 120, 8)]; a, b, c, d = TURN
        self.back = [self.keys[14]] + [[a[v >> 24] ^ b[v >> 16 & 255] ^ c[v >> 8 & 255] ^ d[v & 255] for v in k] for k in self.keys[13:0:-1]] + [self.keys[0]]

    @staticmethod
    def _run(block, keys, tables, box, way):
        s = [a ^ b for a, b in zip(struct.unpack('>8I', block), keys[0])]; a, b, c, d = tables; one, two, three = (way * k for k in SHIFT[1:])
        for key in keys[1:14]: s = [a[s[k] >> 24] ^ b[s[(k + one) % 8] >> 16 & 255] ^ c[s[(k + two) % 8] >> 8 & 255] ^ d[s[(k + three) % 8] & 255] ^ key[k] for k in range(8)]
        return struct.pack('>8I', *((box[s[k] >> 24] << 24 | box[s[(k + one) % 8] >> 16 & 255] << 16 | box[s[(k + two) % 8] >> 8 & 255] << 8 | box[s[(k + three) % 8] & 255]) ^ keys[14][k] for k in range(8)))

    def open(self, data):
        if len(data) % 32: raise ValueError('%d bytes are no whole blocks of 32' % len(data))
        out = []; last = self.start
        for k in range(0, len(data), 32): b = data[k:k + 32]; out.append((int.from_bytes(self._run(b, self.back, OPEN, BACK, -1), 'big') ^ int.from_bytes(last, 'big')).to_bytes(32, 'big')); last = b
        return b''.join(out)

    def shut(self, data):
        out = []; last = self.start; data = data + bytes(-len(data) % 32)
        for k in range(0, len(data), 32): last = self._run((int.from_bytes(data[k:k + 32], 'big') ^ int.from_bytes(last, 'big')).to_bytes(32, 'big'), self.keys, LOCK, BOX, 1); out.append(last)
        return b''.join(out)


# -- a file

def constants(names, kind=MANAGER):
    """{name: value} of the fixed numbers and words of a class, as the game's list of names holds them."""
    i = names.index[kind]; first = names.types[i][9]; out = {}
    for k, n in enumerate(names.fields(i)):
        d = names.defaults.get(first + k)
        if d is None: continue
        at = names.at['defdata'][0] + d; v = struct.unpack_from('<i', names.b, at)[0]; out[n] = names.b[at + 4:at + 4 + v].decode('utf8') if n in ('Password', 'Salt') else v
    return out


def lock(names):
    c = constants(names); k = hashlib.pbkdf2_hmac('sha1', c['Password'].encode(), c['Salt'].encode(), c['IterationCount'], 64); return Lock(k[:32], k[32:])


def unpack(data, lock_):
    """The text (JSON) in a file."""
    raw = lock_.open(base64.b64decode(data.lstrip(b'\xef\xbb\xbf').strip(), validate=True)); d = zlib.decompressobj(-15); out = d.decompress(raw) + d.flush()
    if not d.eof or d.unused_data.strip(b'\0') or len(d.unused_data) > 31: raise ValueError('the packed text does not end where the file ends')
    return out.decode('utf8')


def pack(text, lock_):
    """The file for a text, as the game writes it."""
    c = zlib.compressobj(9, zlib.DEFLATED, -15); return b'\xef\xbb\xbf' + base64.b64encode(lock_.shut(c.compress(text.encode('utf8')) + c.flush())) + b'\r\n'


def file_name(name): return base64.b64encode(hashlib.sha256(name.encode()).digest()).decode().replace('/', '=')


def file_names():
    """{name in the folder: what it is}"""
    out = {file_name(FILES['slot'].format(n=n)): 'slot %d%s' % (n, {21: ', the game\'s own', 22: ', quick save'}.get(n, '')) for n in range(1, 23)}
    return {**out, file_name(FILES['slots']): 'which slots there are', file_name(FILES['book']): 'the library', file_name(FILES['system']): 'settings of the program'}


# -- what is in it

def opened(v, form):
    """A value whose text is JSON once more, opened by the form that data/pr_save.json gives; a text that is empty stays."""
    if form.startswith('[['): return [opened(x, form[2:-2]) for x in v]                                             # a list of the program itself
    if v == '' or v is None: return v
    if isinstance(v, str): v = json.loads(v)
    if form.startswith('['): return [opened(x, form[1:-1]) for x in v['target']]
    if form.startswith('{'):
        _key, _c, inner = form[1:-1].partition(':')
        if len(v['keys']) != len(v['values']): raise ValueError('%d keys for %d values' % (len(v['keys']), len(v['values'])))
        return {k: opened(x, inner) for k, x in zip(v['keys'], v['values'])}
    if form in ('int', 'bool'): return v
    return part(v, form)


def part(v, name):
    fields = CLASSES[name]['fields']; return {k: opened(x, fields[k]['holds']) if 'holds' in fields.get(k, {}) else x for k, x in v.items()}


def kind_of(d): return next((n for n, first in (('slot', 'userData'), ('book', 'monsterDefeats'), ('system', 'bgmType')) if first in d), None)


class Save:
    """A saved game: ``data`` (all texts opened), ``kind`` (slot, book, system, or slots: {number: whether there})."""

    def __init__(self, data, names):
        self.text = unpack(data, lock(names)); d = json.loads(self.text); self.kind = kind_of(d)
        if self.kind: self.data = part(d, self.kind)
        elif set(d) == {'keys', 'values'}: self.kind = 'slots'; self.data = dict(zip(d['keys'], d['values']))
        else: raise ValueError('no saved game: ' + ', '.join(list(d)[:6]))


def strange(v, name, number, where=''):
    """What the list of fields does not say of this save: fields that nobody named, fields that are missing."""
    fields = CLASSES[name]['fields']; out = ['%s%s is not in the list' % (where, k) for k in v if k not in fields]
    out += ['%s%s is missing' % (where, k) for k, f in fields.items() if k not in v and number in f.get('games', (number,)) and k != 'gamePadKeyConfigDictionary']

    def go(x, form, at):
        if form.startswith('[['): form = form[1:-1]
        if x in ('', None) or form in ('int', 'bool'): return
        if form.startswith('['): [go(y, form[1:-1], '%s.%d' % (at, k)) for k, y in enumerate(x)]
        elif form.startswith('{'): [go(y, form[1:-1].partition(':')[2], '%s.%s' % (at, k)) for k, y in x.items()]
        else: out.extend(strange(x, form, number, at + '.'))
    for k, x in v.items():
        if 'holds' in fields.get(k, {}): go(x, fields[k]['holds'], where + k)
    return out


def named(g, kind, v, lang='en'):
    """A number in words, or ''."""
    what, _, to = kind.partition(':')
    if what == 'row': return g.title(to, v, lang).split('>')[-1]
    if what == 'line': return g.text(v, lang)
    if what == 'list': return str(g.enum(to).get(v, ''))
    if what == 'flag': return 'yes' if v else 'no'
    return ''


def lines(g, v, name, lang='en', depth=0):
    """Every field with its value, what it is, and its number in words."""
    fields = CLASSES[name]['fields']; pad = '  ' * depth

    def short(x): t = json.dumps(x, ensure_ascii=False); return t if len(t) < 100 else t[:80] + ' ... (%d)' % (len(x) if hasattr(x, '__len__') else 0)
    for k, x in v.items():
        f = fields.get(k, {'is': '?'}); form = f.get('holds', ''); kind = f.get('kind', ''); inner = form.strip('[]{}').rpartition(':')[2].strip('[]')
        if form and inner in CLASSES and x not in ('', None):
            yield '%s%s  (%s)' % (pad, k, f['is'])
            many = x.items() if isinstance(x, dict) and form[0] == '{' else enumerate(x) if isinstance(x, list) else [(None, x)]
            for n, y in many:
                if n is not None: yield '%s  %s%s:' % (pad, n, ' ' + named(g, kind, n, lang) if form[0] == '{' and kind else '')
                for z in y if isinstance(y, list) else [y]: yield from lines(g, z, inner, lang, depth + 2)
            continue
        said = ', '.join('%s %s' % (named(g, kind, a, lang) or a, b) for a, b in x.items()) if form.startswith('{') and isinstance(x, dict) else ', '.join(named(g, kind, a, lang) or str(a) for a in x) if form == '[int]' and kind and isinstance(x, list) else named(g, kind, x, lang) if kind and not isinstance(x, (list, dict)) else ''
        yield '%s%s = %s%s  (%s)' % (pad, k, short(x), '  ' + said[:300] if said else '', f['is'])


def clock(s): s = int(s); return '%d:%02d:%02d' % (s // 3600, s // 60 % 60, s % 60)


def summary(g, d, lang='en'):
    u, m = d['userData'], d['mapData']; who = {c['id']: c for c in u['ownedCharacterList']}; content = lambda i: g.title('content', i, lang).split('>')[-1] or 'content %d' % i
    yield 'slot %d, %s, played %s%s' % (d['id'], d['timeStamp'], clock(d['playTime']), ', after the end' if d['clearFlag'] else '')
    yield 'at %s, map %d; %d gil, %d steps, %d fights, %d chests' % (', '.join(x for x in (g.text(u['currentArea'], lang) or u['currentArea'], g.text(u['currentLocation'], lang) or u['currentLocation']) if x), m['mapId'], u['owendGil'], u['steps'], u['battleCount'], u['openChestCount'])
    for c in u['corpsList']:
        x = who.get(c['characterId'])
        if x: p = x['parameter']; yield '%d  %-12s %-16s EXP %-8d HP %-5d %s' % (c['id'], x['name'] or named(g, 'row:character_status', x['characterStatusId'], lang), g.title('job', x['jobId'], lang), x['currentExp'], p['currentHP'], ', '.join(content(i['contentId']) for i in x['equipmentList'].values() if i and i['contentId']))
    yield 'things: ' + ', '.join('%s %d' % (content(i['contentId']), i['count']) for i in u['normalOwnedItemList']); yield 'key items: ' + ', '.join(content(i['contentId']) for i in u['importantOwendItemList'])
    yield 'scenario flags set: %d' % sum(bin(v & 0xFFFFFFFF).count('1') for v in d['dataStorage']['scenario'])


# -- the list of fields against the program

def written(folder):
    """{class: [names of the fields that are written, in order]} out of the Steam program: fields that the makers marked for Unity to write, and open ones."""
    import pr_program
    P = pr_program.Program(folder); N = P.names; b = N.b; w = struct.unpack_from('<56i', b, 8); images = [struct.unpack_from('<10i', b, w[40] + 40 * k) for k in range(w[41] // 40)]
    marks = {(n, struct.unpack_from('<I', b, w[52] + 12 * k)[0]): struct.unpack_from('<2i', b, w[52] + 12 * k + 4) for n, im in enumerate(images) for k in range(im[8], im[8] + im[9])}

    def of(t):
        row = N.types[t]; image = next(n for n, x in enumerate(images) if x[2] <= t < x[2] + x[3]); up = P.parent(t); fields = of(up) if up is not None and N.name(up).startswith('Last.') else []
        for k in range(row[19]):
            name, ti, token = struct.unpack_from('<iiI', b, N.at['fields'][0] + 12 * (row[9] + k)); bits = struct.unpack_from('<I', P.b, P.off(P.tptr[ti]) + 8)[0]; at, n = marks.get((image, token), (0, 0))
            said = [P.type_name(struct.unpack_from('<i', b, w[54] + 4 * (at + j))[0]) for j in range(n)]
            if not bits & 0x10 and ('UnityEngine.SerializeField' in said or bits & 7 == 6 and not bits & 0x80): fields.append(N.word(name))
        return fields
    return {c['class']: of(N.index[c['class']]) for c in CLASSES.values() if c['class'] in N.index}


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('game'); a.add_argument('save', nargs='?'); a.add_argument('--all', action='store_true'); a.add_argument('--json'); a.add_argument('--picture'); a.add_argument('--names', action='store_true'); a.add_argument('--lang', default='en'); q = a.parse_args()
    if q.names or not q.save:
        for n, what in file_names().items(): print(n, what)
        return 0
    g = pr_game.Game(q.game); s = Save(open(q.save, 'rb').read(), g.names); d = s.data
    if q.json:
        with open(q.json, 'w', encoding='utf8') as f: json.dump(d, f, ensure_ascii=False, indent=1)
    if q.picture:
        with open(q.picture, 'wb') as f: f.write(base64.b64decode(d['pictureData']))
    if s.kind == 'slots': print(', '.join('%s: %s' % (k, 'yes' if v else 'no') for k, v in d.items())); return 0
    for line in lines(g, d, s.kind, q.lang) if q.all or s.kind != 'slot' else summary(g, d, q.lang): print(line)
    for x in strange(d, s.kind, g.number): print('NEW ', x)
    return 0


if __name__ == '__main__':
    try: sys.exit(main())
    except BrokenPipeError: sys.exit(0)
