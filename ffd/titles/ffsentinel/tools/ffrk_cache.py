#!/usr/bin/env python3
"""Final Fantasy Record Keeper: the files that the Android app keeps, by their names on the server. Read-only, stdlib only.

  python3 -B tools/ffrk_cache.py DUMP [--check]                    what is there; --check compares every file with its sum
  python3 -B tools/ffrk_cache.py DUMP --list [--match REGEX]       names and sizes
  python3 -B tools/ffrk_cache.py DUMP --match REGEX --out DIR      copy files out under their own names
  python3 -B tools/ffrk_cache.py DUMP --pack FILE.zip              everything in one archive; every option takes it as DUMP
  python3 -B tools/ffrk_cache.py DUMP --code DIR                   the program: DIR/raw as it runs, DIR/read with line breaks,
                                                                   DIR/modules one file per module
  python3 -B tools/ffrk_cache.py DUMP --replies DIR                saved answers of the server as JSON
  python3 -B tools/ffrk_cache.py DUMP --catalogue FILE.json        every asset by kind, number and size

DUMP is the folder of the app's data (it holds cache/ddb_cache) or an archive made by --pack.

A file of the server lies in cache/ddb_cache/XX/NAME: NAME is its address with every reserved sign as %xx in small letters, XX the
first byte of the MD5 of the address. NAME.ver is a file of its own (with its own XX) and holds the MD5 of the content in base64
without the padding, or, for many pictures and scripts, a mark of a version that whole folders share. Files of accounts (cookies, sign-in, preferences, databases) are never opened by this tool.
"""
import argparse, base64, collections, concurrent.futures, hashlib, json, ntpath, os, re, struct, sys, urllib.parse, zipfile, zlib

SITE = 'https://ffrk.denagames.com/dff/static/'
LANG = 'ww/compile/en/'                                      # the folder of the English version, left out of short names
EOF1 = struct.pack('<Q', 0xF4FA6F45970D41D8)                 # end mark of a stream in Chromium's "simple" cache
SECRET = re.compile(r'(?i)token|session|csrf|cookie|user_id$|nickname|device|uuid|invite|friend_code')


def file_name(address): return re.sub('%..', lambda m: m[0].lower(), urllib.parse.quote(address, safe="-_.~!*'()"))
def folder(address): return hashlib.md5(address.encode()).hexdigest()[:2]
def short(name): return name.replace(LANG, '', 1)


def far(path):
    """A path of Windows in the form that may be longer than 260 characters; the names here alone have up to 180."""
    path = ntpath.abspath(path)
    return path if path.startswith('\\\\?\\') else '\\\\?\\UNC' + path[1:] if path.startswith('\\\\') else '\\\\?\\' + path


class Dump:
    """name -> bytes, for the folder of the app or for an archive made by --pack. Names are the addresses behind SITE."""
    def __init__(self, path):
        self.path = path; self.zip = None
        if os.path.isfile(path):
            self.zip = zipfile.ZipFile(path); self.index = {i.filename: i.file_size for i in self.zip.infolist() if not i.filename.startswith('@')}
            return
        if os.path.isdir(os.path.join(path, 'lang')):                                                  # written by --out: short names
            self.root = path; self.where = {n: n for n in (os.path.relpath(os.path.join(p, f), path).replace(os.sep, '/') for p, _, l in os.walk(path) for f in l)}
            self.index = dict.fromkeys(self.where); self.sums = {}; self.partial = []; self.base = path; return
        base = next((p for p, d, _ in os.walk(path) if os.path.isdir(os.path.join(p, 'cache', 'ddb_cache'))), None)
        if base is None: raise FileNotFoundError(path + ': no cache/ddb_cache')
        self.base = base; self.root = os.path.join(base, 'cache', 'ddb_cache'); self.where = {}; self.index = {}; self.sums = {}; self.partial = []
        def one(d):
            return d, os.listdir(os.path.join(self.root, d))
        with concurrent.futures.ThreadPoolExecutor(64) as ex:
            for d, L in ex.map(one, sorted(x for x in os.listdir(self.root) if re.fullmatch('[0-9a-f]{2}', x))):
                for n in L:
                    u = urllib.parse.unquote(n)
                    if not u.startswith(SITE): self.partial.append(u); continue
                    u = u[len(SITE):]
                    if re.search(r'\.tmp\d+$', u): self.partial.append(u)
                    elif u.endswith('.ver'): self.sums[u[:-4]] = d + '/' + n
                    else: self.where[u] = d + '/' + n; self.index[u] = None

    def place(self, where):
        path = os.path.join(self.root, where); return far(path) if os.name == 'nt' else path

    def names(self, match=None):
        r = re.compile(match) if match else None
        return sorted(n for n in self.index if r is None or r.search(n) or r.search(short(n)))

    def sizes(self, names):
        """{name: bytes}; asked for late, since it costs a look at every file."""
        if not self.zip:
            todo = [n for n in names if self.index[n] is None]
            with concurrent.futures.ThreadPoolExecutor(64) as ex: self.index.update(zip(todo, ex.map(lambda n: os.path.getsize(self.place(self.where[n])), todo)))
        return {n: self.index[n] for n in names}

    def read(self, name):
        if self.zip: return self.zip.read(name)
        with open(self.place(self.where[name]), 'rb') as f: return f.read()

    def many(self, names, workers=48):
        if self.zip:
            for n in names: yield n, self.read(n)
            return
        with concurrent.futures.ThreadPoolExecutor(workers) as ex: yield from zip(names, ex.map(self.read, names))

    def sum_of(self, name):
        """The sum that the app keeps beside a file, or None."""
        if self.zip: return json.loads(self.zip.read('@sums')).get(name) if '@sums' in self.zip.namelist() else None
        p = self.sums.get(name)
        if p is None: return None
        with open(self.place(p), 'rb') as f: return f.read().decode('latin1')

    def replies(self):
        """[(address, bytes)] of the server's answers that the app's browser part kept. Pictures passed through it are left out."""
        if self.zip: return [(json.loads(self.zip.read('@replies/names'))[i.filename[9:]], self.zip.read(i)) for i in self.zip.infolist() if re.fullmatch(r'@replies/\d+', i.filename)]
        d = os.path.join(self.base, 'cache', 'org.chromium.android_webview'); out = []
        if not os.path.isdir(d): return out
        for f in sorted(x for x in os.listdir(d) if x.endswith('_0')):
            with open(os.path.join(d, f), 'rb') as h: b = h.read()
            if len(b) < 24 or struct.unpack_from('<Q', b)[0] != 0xFCFB6D1BA7725C30: continue
            n = struct.unpack_from('<I', b, 12)[0]; at = 20 if b[20:24] == b'http' else 24; key = b[at:at + n].decode('latin1')
            if '/dff/' not in key: continue
            body = b[at + n:b.find(EOF1, at + n)]; out.append((key.split('/dff/', 1)[1], zlib.decompress(body, 47) if body[:2] == b'\x1f\x8b' else body))
        return out


def clean(x):
    """A reply without what belongs to the account: tokens, names of players, numbers of users."""
    if isinstance(x, dict): return {k: clean(v) for k, v in x.items() if not SECRET.search(k)}
    return [clean(v) for v in x] if isinstance(x, list) else x


# ---- the packed program ----------------------------------------------------------------------------------------------------------
DIGITS = '0123456789abcdefghijklmnopqrstuvwxyz'


def literal(s, i):
    q = s[i]; j = i + 1; o = []
    while s[j] != q:
        if s[j] == '\\':
            c = s[j + 1]; j += 2
            if c != '\n': o.append({'n': '\n', 'r': '\r', 't': '\t'}.get(c, c))
        else: o.append(s[j]); j += 1
    return ''.join(o), j + 1


def unpack(s):
    """Undo the packer p,a,c,k,e,r by reading its table; nothing is run. Returns the text itself when it is not packed."""
    out = []
    while s.lstrip().startswith('eval(function(p,a,c,k,e'):
        p, i = literal(s, s.index('return p}(') + 10); m = re.match(r',(\d+),(\d+),', s[i:]); a, c = int(m[1]), int(m[2])
        k, j = literal(s, i + m.end()); k = k.split('|'); assert s.startswith(".split('|')", j)
        def word(n): return ('' if n < a else word(n // a)) + (chr(n % a + 29) if n % a > 35 else DIGITS[n % a])
        table = {word(n): k[n] for n in range(min(c, len(k))) if k[n]}
        out.append(re.sub(r'\b\w+\b', lambda m: table.get(m[0], m[0]), p, flags=re.A)); s = s[s.index('))', j) + 2:].lstrip('; \n')
    return '\n'.join(out + [s]) if s.strip() or not out else '\n'.join(out)


def tokens(s):
    """(kind, text) of a program: strings, regular expressions, signs. Enough to break lines and to cut modules."""
    i = 0; n = len(s); last = ''
    while i < n:
        c = s[i]
        if c in '"\'':
            j = i + 1
            while j < n and s[j] != c: j += 2 if s[j] == '\\' else 1
            yield 'text', s[i:j + 1]; i = j + 1; last = '"'; continue
        if c == '/' and s[i + 1:i + 2] == '*': j = s.index('*/', i) + 2; yield 'note', s[i:j]; i = j; continue
        if c == '/' and s[i + 1:i + 2] == '/': j = s.find('\n', i); j = n if j < 0 else j; yield 'note', s[i:j]; i = j; continue
        if c == '/' and (last in '(,=:[!&|?{};+-*%~^<>' or last == '' or re.search(r'(?<![\w$.])(?:return|typeof|case|in)\s*$', s[max(0, i - 10):i])):
            j = i + 1; inside = False
            while j < n and s[j] != '\n' and (s[j] != '/' or inside):
                if s[j] == '\\': j += 1
                elif s[j] == '[': inside = True
                elif s[j] == ']': inside = False
                j += 1
            if j < n and s[j] == '/':                             # else it was a division
                j += 1
                while j < n and s[j].isalpha(): j += 1
                yield 'regex', s[i:j]; i = j; last = '"'; continue
        yield 'sign', c; i += 1
        if not c.isspace(): last = c


def readable(s):
    o = []; depth = 0
    for kind, t in tokens(s):
        if kind == 'sign' and t in '{};':
            if t == '{': depth += 1; o.append('{\n' + ' ' * depth)
            elif t == '}': depth = max(0, depth - 1); o.append('\n' + ' ' * depth + '}')
            else: o.append(';\n' + ' ' * depth)
        else: o.append(t)
    return re.sub(r'\{\n *\n *\}', '{}', ''.join(o))


def modules(s): 
    """{name: (names of what it needs, text)} of a program in the form define("name", [...], function...)."""
    at = [(m.start(), m[1]) for m in re.finditer(r'(?<![\w.$])define\("([^"]+)"', s)]; out = {}
    for i, (p, n) in enumerate(at):
        t = s[p:at[i + 1][0] if i + 1 < len(at) else len(s)]; m = re.match(r'define\("[^"]+",\[([^\]]*)\]', t)
        out.setdefault(n, (re.findall(r'"([^"]+)"', m[1]) if m else [], t))
    return out


# ---- catalogue -------------------------------------------------------------------------------------------------------------------
def kind(name):
    """(kind, number) of an asset: the folders of its short name that are no numbers, and the first number in it."""
    p = short(name).split('/'); m = next((x for x in p if re.fullmatch(r'\d{3,}', x)), None) or (re.findall(r'\d{3,}', p[-1]) or [None])[0]
    return '/'.join(x for x in p[:-1] if not re.fullmatch(r'\d+', x)), m


def write(path, b):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, 'wb') as f: f.write(b if isinstance(b, bytes) else b.encode())


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('dump')
    A.add_argument('--check', action='store_true'); A.add_argument('--list', action='store_true'); A.add_argument('--match'); A.add_argument('--out')
    A.add_argument('--pack'); A.add_argument('--code'); A.add_argument('--replies'); A.add_argument('--catalogue'); O = A.parse_args(); D = Dump(O.dump)
    names = D.names(O.match)
    if O.list:
        for n, size in D.sizes(names).items(): print(size, short(n))
    elif O.out:
        for n, b in D.many(names): assert '..' not in n; write(os.path.join(O.out, short(n)), b)
        print(len(names), 'files')
    elif O.pack:
        sums = {}; bad = 0
        with zipfile.ZipFile(O.pack, 'w', zipfile.ZIP_DEFLATED) as z:
            for n, b in D.many(names):
                z.writestr(zipfile.ZipInfo(n), b, zipfile.ZIP_STORED if n.endswith('.png') else zipfile.ZIP_DEFLATED); s = D.sum_of(n)
                if s: sums[n] = s
            z.writestr('@sums', json.dumps(sums)); R = D.replies(); z.writestr('@replies/names', json.dumps({str(i): k for i, (k, _) in enumerate(R)}))
            for i, (_, b) in enumerate(R): z.writestr('@replies/%d' % i, json.dumps(clean(json.loads(b)), ensure_ascii=False) if b[:1] in b'{[' else b)
        print(len(names), 'files,', len(sums), 'sums,', len(R), 'replies')
    elif O.code:
        for n, b in D.many([x for x in D.names(r'\.js$') if O.match is None or re.search(O.match, x)]):
            t = unpack(b.decode()); q = n.split('/js/', 1)[1]; write(os.path.join(O.code, 'raw', q), t); write(os.path.join(O.code, 'read', q), readable(t))
            if '/' not in q:
                for m, (_, x) in modules(t).items(): write(os.path.join(O.code, 'modules', q[:-3], m + '.js'), readable(x))
    elif O.replies:
        for i, (k, b) in enumerate(D.replies()):
            if b[:1] == b'{': write(os.path.join(O.replies, re.sub(r'\W+', '_', k.split('?')[0]) + '_%d.json' % i), json.dumps(clean(json.loads(b)), ensure_ascii=False, indent=1))
    elif O.catalogue:
        C = {}; Z = D.sizes(names)
        for n in names: k, m = kind(n); C.setdefault(k, {}).setdefault(m or '', []).append([short(n).rsplit('/', 1)[-1], Z[n]])
        write(O.catalogue, json.dumps(C, indent=0, sort_keys=True)); print(len(names), 'files in', len(C), 'kinds')
    else:
        c = collections.Counter(); s = collections.Counter()
        for n, size in D.sizes(names).items(): e = n.rsplit('.', 1)[-1]; c[e] += 1; s[e] += size
        print(len(names), 'files', ', '.join('%s %d (%.1f MiB)' % (e, k, s[e] / 1048576) for e, k in c.most_common())); print(len(D.replies()), 'replies of the server')
        if O.check:
            good = bad = none = stamp = 0
            for n, b in D.many(names):
                v = D.sum_of(n); h = base64.b64encode(hashlib.md5(b).digest()).decode().rstrip('=')
                if not v: none += 1
                elif len(v) != 22: stamp += 1                                             # a mark that many files share: no sum
                elif v == h: good += 1
                else: bad += 1; print('  other sum', short(n), v)
            print('%d equal their sum, %d differ, %d have only the mark of a version, %d nothing' % (good, bad, stamp, none))


if __name__ == '__main__': main()
