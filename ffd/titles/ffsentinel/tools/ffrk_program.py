#!/usr/bin/env python3
"""Final Fantasy Record Keeper: the tables that the battle program builds when it starts, without Node.js. Stdlib only.

  python3 -B tools/ffrk_program.py DUMP|CODE conf|actions|statuses|bundles|scripts [--compare]     as JSON; --compare: against tools/ffrk_bench.js (Node.js)

DUMP is what ffrk_cache.py takes; CODE is the folder that `ffrk_cache.py DUMP --code CODE` writes. The program's own modules are read by
tools/js_lite.py, each when another one asks for it, so nothing of the page around it is needed.
"""
import argparse, json, math, os, re, subprocess, sys
import ffrk_cache, js_lite as J

WHAT = ('conf', 'actions', 'statuses', 'bundles', 'scripts'); AI = 'direct/battle/ai/conf/'


class Space(J.Obj):
    """A part of the name tree FF.ns; a name that is not there yet brings the module that sets it."""
    __slots__ = ('home', 'path')
    def __init__(self, home, path): super().__init__(); self.home = home; self.path = path
    def missing(self, k): return self.home.wanted(self, '.'.join(self.path + (k,)), k)
    def __setitem__(self, k, v):
        """Some modules set a whole branch at once; the others of that branch must still be found."""
        if type(v) is J.Obj and '.'.join(self.path + (k,)) in self.home.spaces and v.proto is None:
            old = dict.get(self, k); new = old if isinstance(old, Space) else Space(self.home, self.path + (k,)); dict.update(new, v); v = new
        dict.__setitem__(self, k, v)


def family():
    """What Backbone gives a class: extend(members, statics), and a constructor that calls initialize."""
    def extend(cls, members=J.undefined, statics=J.undefined):
        def build(this, *a):
            f = J.get(this, 'initialize'); return J.call(f, this, *a) and J.undefined if f is not J.undefined and f is not J.nothing else J.undefined
        c = J.Fn(build); o = J.Obj(proto=J.get(cls, 'prototype')); o.update(members if isinstance(members, J.Obj) else {}); c.props.update({k: v for k, v in cls.props.items() if k != 'prototype'}); c.props.update(statics if isinstance(statics, J.Obj) else {}); c.props.update(prototype=o, extend=J.Fn(extend)); o.setdefault('constructor', c); return c
    base = J.Fn(lambda this, *a: J.undefined); base.props['extend'] = J.Fn(extend); return base


class Program:
    def __init__(self, source):
        """source: name of a file of the program without .js ('battle', 'direct/battle/ai/conf/501') -> its unpacked text; and `source.names()` -> all such names."""
        self.source = source; self.defs = {}; self.done = {}; self.busy = set(); self.sets = {}; self.spaces = set(); self._k = {}; sys.setrecursionlimit(max(sys.getrecursionlimit(), 12000))
        for f in ('pre', 'lib', 'battle'):
            for n, d in ffrk_cache.modules(source.read(f)).items(): self.defs.setdefault(n, d)
        for n, (_, t) in self.defs.items():
            for m in re.finditer(r'FF\.ns\.([\w.]+)=(?!=)', t):
                self.sets.setdefault(m[1], n); p = m[1].split('.')
                for i in range(1, len(p)): self.spaces.add('.'.join(p[:i]))
            m = re.match(r'scenes/battle/(.+)/', n)
            if n.startswith('scenes/battle/'): self.sets.setdefault(n[7:].replace('/', '.'), n)          # most modules set the name of their own path
            if m: p = ('battle/' + m[1]).split('/'); self.spaces.update('.'.join(p[:i]) for i in range(1, len(p) + 1))
        self.spaces.add('battle.ai.conf'); self.names = N = J.standard(); w = J.Obj(N); N['window'] = N['self'] = w; self.ns = Space(self, ())
        env = J.Obj({k: J.Fn(lambda _, v=v: v) for k, v in dict(isWWRegion=True, isAndroid=True, isNative=False, isIOS=False, isDevelopment=False).items()}, mode='production', nickname=''); N['FF'] = J.Obj(ns=self.ns, env=env, scene=J.nothing, router=J.nothing, datas=J.Obj(), SoundMgr=J.nothing)
        N['sprintf'] = J.Fn(lambda _, f, *a: re.sub(r'%(?:%|(0?\d*)([sd]))', lambda m, l=iter(a): '%' if m[0] == '%%' else ('%' + m[1] + m[2]) % (int(J.number(next(l))) if m[2] == 'd' else J.text(next(l))), f))
        N['Backbone'] = J.Obj({k: family() for k in ('Model', 'View', 'Collection', 'Router')}, Events=J.Obj())
        for k in ('document', 'navigator', 'location', 'kickmotor', 'setTimeout', 'clearTimeout', 'localStorage'): N.setdefault(k, J.nothing)

    def wanted(self, space, path, k):
        n = self.sets.get(path)
        if n and n not in self.done and n not in self.busy: self.module(n)
        if k not in space and n and self.done.get(n, J.undefined) not in (J.undefined, J.nothing): space[k] = self.done[n]
        if k not in space and path in self.spaces: space[k] = Space(self, space.path + (k,))
        return dict.get(space, k, J.undefined)

    def run(self, text, base=''):
        """A file or module that calls define; gives what its function gives."""
        out = [J.undefined]
        def define(_, *a):
            f = a[-1]; need = next((x for x in a if isinstance(x, list)), []); out[0] = J.call(f, J.undefined, *[self.module(os.path.normpath(os.path.join(os.path.dirname(base), d)).replace(os.sep, '/') if d[0] == '.' else d) for d in need]) if isinstance(f, J.Fn) else f; return J.undefined
        old = self.names.get('define'); self.names['define'] = J.Fn(define)
        try: J.run(text, self.names)
        finally: self.names['define'] = old
        return out[0]

    def module(self, n):
        if n in self.done: return self.done[n]
        if n == 'underscore': return self.names['_']
        if n == 'jquery': return self.names['$']
        if n == 'backbone': return self.names['Backbone']
        if n not in self.defs: return J.nothing
        if n in self.busy: return J.undefined
        self.busy.add(n)
        try: self.done[n] = self.run(self.defs[n][1].rstrip().rstrip(',;'), n)
        finally: self.busy.discard(n)
        return self.done[n]

    @property
    def battle(self): return J.get(self.ns, 'battle')

    def table(self, what):
        if what not in self._k: self._k[what] = getattr(self, what)()
        return self._k[what]

    def conf(self): return J.plain(J.get(self.battle, 'Conf'))
    def actions(self): return J.plain(J.get(J.get(self.battle, 'AbilityFactory'), 'actionMap'))

    def statuses(self):
        S = J.get(self.battle, 'StatusAilmentsConfig'); out = {}
        for n, i in J.pairs(J.get(J.get(self.battle, 'Conf'), 'STATUS_AILMENTS_TYPE')):
            r = out.setdefault(J.text(i), {'names': []}); r['names'].append(n)
            try: p = J.call(J.get(S, 'getParam'), S, i)
            except J.Thrown: p = J.undefined
            if J.truth(p): r['param'] = J.plain(p); r['v2'] = J.truth(J.call(J.get(S, 'hasParamV2'), S, i))
        return dict(sorted(out.items(), key=lambda r: int(r[0])))

    def bundles(self):
        S = J.get(self.battle, 'StatusAilmentsConfig'); quiet = J.Obj(noThrow=True); out = {}
        for n, i in J.pairs(J.get(J.get(self.battle, 'Conf'), 'STATUS_AILMENTS_BUNDLE')):
            v = J.call(J.get(S, 'getBundle'), S, i, quiet); out[J.text(i)] = {'name': n} if v is J.undefined else {'name': n, 'ids': J.plain(v)}
        return dict(sorted(out.items(), key=lambda r: int(r[0])))

    def script(self, i):
        conf = J.get(J.get(self.battle, 'ai'), 'conf')
        if i not in conf: self.run(self.source.read(AI + i))
        return J.plain(conf[i], lambda f: {'function': f.source})

    def scripts(self):
        out = {}
        for n in sorted((x[len(AI):] for x in self.source.names() if x.startswith(AI)), key=lambda x: (len(x), x)):
            try: out[n] = self.script(n)
            except (J.Thrown, KeyError) as e: out[n] = {'error': str(e)}
        return out


class Folder:
    """The program in a folder of `ffrk_cache.py --code`."""
    def __init__(self, path): self.path = os.path.join(path, 'raw')
    def read(self, n): return open(os.path.join(self.path, n + '.js'), encoding='utf-8').read()
    def names(self): return [os.path.relpath(os.path.join(p, f), self.path).replace(os.sep, '/')[:-3] for p, _, l in os.walk(self.path) for f in l if f.endswith('.js')]


class Packed:
    """The program in the app's store of files."""
    def __init__(self, dump):
        self.dump = dump; self.by = {}
        for n in dump.names(r'(?:^|/)js/(?:pre|lib|battle|direct/battle/ai/conf/\d+)\.js$'): self.by[('/' + n).split('/js/', 1)[1][:-3]] = n
    def read(self, n): return ffrk_cache.unpack(self.dump.read(self.by[n]).decode('utf-8'))
    def names(self): return list(self.by)


def program(path): return Program(Folder(path) if os.path.isdir(os.path.join(path, 'raw')) else Packed(ffrk_cache.Dump(path)))


def differences(a, b, at=''):
    """[(place, one, other)] of two tables."""
    if isinstance(a, dict) and isinstance(b, dict): return [d for k in {**a, **b} for d in (differences(a[k], b[k], '%s.%s' % (at, k)) if k in a and k in b else [('%s.%s' % (at, k), a.get(k, '-'), b.get(k, '-'))])]
    if isinstance(a, list) and isinstance(b, list): return ([(at, len(a), len(b))] if len(a) != len(b) else []) + [d for i, (x, y) in enumerate(zip(a, b)) for d in differences(x, y, '%s[%d]' % (at, i))]
    return [] if a == b or isinstance(a, float) and isinstance(b, (int, float)) and math.isclose(a, b) else [(at, a, b)]


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('source'); A.add_argument('what', nargs='*', help=', '.join(WHAT)); A.add_argument('--compare', action='store_true'); O = A.parse_args(); P = program(O.source); bad = 0
    for w in O.what or WHAT:
        v = P.table(w)
        if not O.compare: print(json.dumps(v, ensure_ascii=False)); continue
        r = subprocess.run(['node', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ffrk_bench.js'), O.source, 'dump', w], capture_output=True, text=True); d = differences(v, json.loads(r.stdout)); bad += bool(d); print('%s: %d rows, %d differences' % (w, len(v), len(d)), *[(p, str(a)[:120], str(b)[:120]) for p, a, b in d[:8]], sep='\n  ')
    sys.exit(bool(bad))


if __name__ == '__main__': main()
