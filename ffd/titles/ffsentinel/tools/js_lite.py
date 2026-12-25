#!/usr/bin/env python3
"""A small reader of JavaScript (ES5), enough to build the tables that a packed program makes when it starts. Stdlib only.

  python3 -B tools/js_lite.py FILE.js          run a file and print the value of its last expression

The code it runs can reach nothing: no files, no network, no clock; only values and the few helpers below (Math, JSON, a part of
underscore.js and jQuery's extend). Function bodies are read when they are first called, so a large program costs only what is used.
Not there: getters and setters, labels, `with`, generators, dates, most of regular expressions' special forms.
"""
import functools, json, math, random, re, sys

TOKEN = re.compile(r'''[ \t\r\n\xa0\ufeff]+|//[^\n]*|/\*.*?\*/|(?P<n>0[xX][0-9a-fA-F]+|(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)|(?P<w>[A-Za-z_$][\w$]*)|(?P<s>"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*')|(?P<p>>>>=|===|!==|>>>|<<=|>>=|&&|\|\||[=!<>+\-*/%&|^]=|\+\+|--|<<|>>|[{}()\[\];,<>+\-*/%&|^!~?:=.])''', re.S)
REGEX = re.compile(r'/((?:[^/\\\[\n]|\\.|\[(?:[^\]\\\n]|\\.)*\])+)/([gimuy]*)')
ESCAPE = re.compile(r'\\(?:x([0-9a-fA-F]{2})|u([0-9a-fA-F]{4})|(\r\n|.))', re.S)
WORDS = {'break', 'case', 'catch', 'continue', 'default', 'delete', 'do', 'else', 'finally', 'for', 'function', 'if', 'in', 'instanceof', 'new', 'return', 'switch', 'this', 'throw', 'try', 'typeof', 'var', 'void', 'while'}


class Undefined:
    def __repr__(self): return 'undefined'
    def __bool__(self): return False
    def __deepcopy__(self, _): return self


undefined = Undefined()


class Thrown(Exception):
    """What `throw` threw."""
    def __init__(self, value): self.value = value
    def __str__(self): return text(get(self.value, 'message')) if isinstance(self.value, Obj) and 'message' in self.value else text(self.value)


def error(kind, message): return Thrown(Obj(name=kind, message=message))


class Obj(dict):
    """An object. Keys are strings; numbers among them come first and in order, as in JavaScript."""
    __slots__ = ('proto',)
    def __init__(self, *a, proto=None, **k): super().__init__(*a, **k); self.proto = proto
    def __hash__(self): return id(self)
    def names(self):
        k = list(self); n = [x for x in k if x.isdigit() and (x == '0' or x[0] != '0')]; return sorted(n, key=int) + [x for x in k if x not in set(n)] if n else k


class Fn:
    """A function of the program, or a Python function f(this, *arguments)."""
    def __init__(self, call, name='', source=''): self.call = call; self.props = Obj(); self.name = name; self.source = source
    def __call__(self, *a): return self.call(undefined, *a)


class Nothing:
    """Stands for a part of the page that is not there: whatever is asked of it is nothing again."""
    def __repr__(self): return 'nothing'


nothing = Nothing()


# ---- values --------------------------------------------------------------------------------------------------------------------
def truth(v): return not (v is undefined or v is None or v is False or v == '' and isinstance(v, str) or isinstance(v, (int, float)) and (v == 0 or v != v))


def text(v):
    if isinstance(v, str): return v
    if v is undefined: return 'undefined'
    if v is None: return 'null'
    if v is True: return 'true'
    if v is False: return 'false'
    if isinstance(v, int): return str(v)
    if isinstance(v, float):
        if v != v: return 'NaN'
        if v in (math.inf, -math.inf): return 'Infinity' if v > 0 else '-Infinity'
        return str(int(v)) if v == int(v) and abs(v) < 1e21 else repr(v).replace('e-0', 'e-').replace('e+0', 'e+')
    if isinstance(v, list): return ','.join('' if x is None or x is undefined else text(x) for x in v)
    if isinstance(v, Fn): return v.source or 'function () { [native code] }'
    return '[object Object]'


def number(v):
    if isinstance(v, bool): return int(v)
    if isinstance(v, (int, float)): return v
    if v is None: return 0
    if isinstance(v, str):
        s = v.strip()
        if not s: return 0
        try: return int(s, 16) if s[:2].lower() == '0x' else int(s) if re.fullmatch(r'[+-]?\d+', s) else float(s) if re.fullmatch(r'[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?', s) else math.nan
        except ValueError: return math.nan
    if isinstance(v, list): return number(text(v))
    return 0 if v is nothing else math.nan


def whole(v): return int(v) if isinstance(v, float) and v == v and abs(v) < 1e16 and v == int(v) else v
def int32(v): v = number(v); v = 0 if v != v or v in (math.inf, -math.inf) else int(v) & 0xFFFFFFFF; return v - (1 << 32) if v >> 31 else v
def key(k): return k if isinstance(k, str) else text(k)
def simple(v): return v if not isinstance(v, (list, Obj, Fn)) else text(v)


def equal(a, b):
    """==="""
    if isinstance(a, bool) or isinstance(b, bool): return a is b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)): return a == b
    return a == b if isinstance(a, str) and isinstance(b, str) else a is b


def alike(a, b):
    """=="""
    none = lambda v: v is None or v is undefined
    if none(a) or none(b): return none(a) and none(b)
    if isinstance(a, (list, Obj, Fn, Nothing)) and isinstance(b, (list, Obj, Fn, Nothing)): return a is b
    a, b = simple(a), simple(b); return a == b if isinstance(a, str) and isinstance(b, str) else number(a) == number(b)


def add(a, b):
    a, b = simple(a), simple(b); return text(a) + text(b) if isinstance(a, str) or isinstance(b, str) else whole(number(a) + number(b))


def divide(a, b):
    a, b = number(a), number(b)
    if b == 0: return math.nan if a == 0 or a != a else math.copysign(math.inf, a) * (math.copysign(1, b))
    return whole(a / b)


def rest(a, b): a, b = number(a), number(b); return math.nan if b == 0 or a != a or b != b or abs(a) == math.inf else whole(math.fmod(a, b))
def less(a, b): a, b = simple(a), simple(b); return a < b if isinstance(a, str) and isinstance(b, str) else number(a) < number(b)


def kind(v):
    return 'undefined' if v is undefined else 'boolean' if isinstance(v, bool) else 'number' if isinstance(v, (int, float)) else 'string' if isinstance(v, str) else 'function' if isinstance(v, (Fn, Nothing)) else 'object'


BINARY = {'+': add, '-': lambda a, b: whole(number(a) - number(b)), '*': lambda a, b: whole(number(a) * number(b)), '/': divide, '%': rest, '===': equal, '!==': lambda a, b: not equal(a, b), '==': alike, '!=': lambda a, b: not alike(a, b),
          '<': less, '>': lambda a, b: less(b, a), '<=': lambda a, b: (lambda x, y: x <= y if isinstance(x, str) and isinstance(y, str) else number(x) <= number(y))(simple(a), simple(b)), '>=': lambda a, b: BINARY['<='](b, a),
          '&': lambda a, b: int32(int32(a) & int32(b)), '|': lambda a, b: int32(int32(a) | int32(b)), '^': lambda a, b: int32(int32(a) ^ int32(b)), '<<': lambda a, b: int32(int32(a) << (int32(b) & 31)), '>>': lambda a, b: int32(a) >> (int32(b) & 31),
          '>>>': lambda a, b: (int32(a) & 0xFFFFFFFF) >> (int32(b) & 31), 'in': lambda a, b: has(b, key(a)), 'instanceof': lambda a, b: made_by(a, b)}
RANK = {'||': 1, '&&': 2, '|': 3, '^': 4, '&': 5, '==': 6, '!=': 6, '===': 6, '!==': 6, '<': 7, '>': 7, '<=': 7, '>=': 7, 'instanceof': 7, 'in': 7, '<<': 8, '>>': 8, '>>>': 8, '+': 9, '-': 9, '*': 10, '/': 10, '%': 10}


def has(o, k):
    while isinstance(o, Obj):
        if k in o: return True
        o = o.proto
    return isinstance(o, list) and k.isdigit() and int(k) < len(o) or isinstance(o, Fn) and k in o.props


def made_by(o, f):
    if not isinstance(f, Fn): return False
    p = f.props.get('prototype'); o = o.proto if isinstance(o, Obj) else None
    while o is not None:
        if o is p: return True
        o = o.proto
    return False


def get(o, k):
    if isinstance(o, Obj):
        k = key(k); x = o
        while x is not None:
            if k in x: return x[k]
            m = getattr(type(x), "missing", None)
            if m:
                v = m(x, k)
                if v is not undefined: return v
            x = x.proto
        return OBJECT.get(k, undefined)
    if isinstance(o, list):
        if isinstance(k, (int, float)) or k.isdigit():
            i = int(k); return o[i] if 0 <= i < len(o) and i == number(k) else undefined
        return len(o) if k == 'length' else ARRAY.get(k, OBJECT.get(k, undefined))
    if isinstance(o, str):
        if isinstance(k, (int, float)) or k.isdigit(): i = int(k); return o[i] if 0 <= i < len(o) else undefined
        return len(o) if k == 'length' else STRING.get(k, undefined)
    if isinstance(o, Fn):
        k = key(k)
        if k == 'prototype' and k not in o.props: o.props[k] = Obj(constructor=o)
        return o.props.get(k, FUNCTION.get(k, OBJECT.get(k, undefined)))
    if o is nothing: return nothing
    if o is undefined or o is None: raise error('TypeError', "'%s' of %s" % (text(k), text(o)))
    return REGEXP.get(k, undefined) if isinstance(o, re.Pattern) else NUMBER.get(k, undefined)


def put(o, k, v):
    if isinstance(o, Obj): o[key(k)] = v
    elif isinstance(o, list):
        if k == 'length': n = int(v); del o[n:]; o.extend([undefined] * (n - len(o)))
        elif isinstance(k, (int, float)) or k.isdigit():
            i = int(k); o.extend([undefined] * (i + 1 - len(o))); o[i] = v
    elif isinstance(o, Fn): o.props[key(k)] = v
    elif o is undefined or o is None: raise error('TypeError', "sets '%s' of %s" % (text(k), text(o)))
    return v


def call(f, this, *a):
    if isinstance(f, Fn): return f.call(this, *a)
    if f is nothing: return nothing
    raise error('TypeError', text(f)[:60] + ' is no function')


def make(f, *a):
    if f is nothing: return nothing
    if not isinstance(f, Fn): raise error('TypeError', text(f)[:60] + ' cannot be built')
    o = Obj(proto=get(f, 'prototype')); r = f.call(o, *a); return r if isinstance(r, (Obj, list, Fn, Nothing, re.Pattern)) else o


def pairs(o):
    """[(key, value)] of an object or a list, as the program would go through it."""
    if isinstance(o, list): return list(enumerate(o))
    if isinstance(o, Obj): return [(k, o[k]) for k in o.names()]
    if isinstance(o, str): return list(enumerate(o))
    return [(k, o.props[k]) for k in o.props.names()] if isinstance(o, Fn) else []


# ---- reading ---------------------------------------------------------------------------------------------------------------------
def tokens(s):
    """[(kind, value, place)], and for every opening bracket the token that closes it."""
    out = []; at = 0; ends = {}; open_ = []; n = len(s); last = None
    while at < n:
        if s[at] == '/' and s[at + 1:at + 2] not in ('/', '*') and (last is None or last[0] == 'p' and last[1] not in (')', ']', '}') or last[0] == 'w' and last[1] in WORDS and last[1] != 'this'):
            m = REGEX.match(s, at)
            if m: last = ('r', (m[1], m[2]), at); out.append(last); at = m.end(); continue
        m = TOKEN.match(s, at)
        if not m: raise SyntaxError('at %d: %r' % (at, s[at:at + 40]))
        k = m.lastgroup
        if k:
            last = (k, m[0], at)
            if k == 'p' and m[0] in '([{': open_.append(len(out))
            elif k == 'p' and m[0] in ')]}': ends[open_.pop()] = len(out)
            out.append(last)
        at = m.end()
    out.append(('end', '', n)); return out, ends


def unquote(s): return ESCAPE.sub(lambda m: chr(int(m[1] or m[2], 16)) if m[1] or m[2] else {'n': '\n', 't': '\t', 'r': '\r', 'b': '\b', 'f': '\f', 'v': '\v', '0': '\0', '\n': '', '\r\n': ''}.get(m[3], m[3]), s[1:-1]) if '\\' in s else s[1:-1]


class Scope:
    __slots__ = ('v', 'up', 'this', 'args')
    def __init__(self, v, up, this=undefined, args=()): self.v = v; self.up = up; self.this = this; self.args = args

    def where(self, n):
        s = self
        while s is not None:
            if n in s.v: return s.v
            s = s.up


BREAK, CONTINUE = object(), object()


class Return:
    __slots__ = ('v',)
    def __init__(self, v): self.v = v


class Parser:
    """Turns tokens into Python functions of a Scope."""
    def __init__(self, source, t, ends, i=0, stop=None): self.s = source; self.t = t; self.ends = ends; self.i = i; self.stop = len(t) - 1 if stop is None else stop; self.names = []; self.first = []
    def now(self): return self.t[self.i][1] if self.i < self.stop and self.t[self.i][0] in 'pw' else None
    def eat(self, v):
        if self.now() == v: self.i += 1; return True
        return False
    def need(self, v):
        if not self.eat(v): p = self.t[self.i][2]; raise SyntaxError('%r wanted at %d: %r' % (v, p, self.s[p:p + 40]))
    def word(self): k, v, _ = self.t[self.i]; self.i += 1; return v

    def body(self):
        l = []
        while self.i < self.stop: l.append(self.statement())
        return self.first + [x for x in l if x]

    @staticmethod
    def block(l):
        if len(l) == 1: return l[0]
        def run(e):
            for f in l:
                r = f(e)
                if r is not None: return r
        return run

    def braces(self):
        self.need('{'); l = []
        while not self.eat('}'):
            x = self.statement()
            if x: l.append(x)
        return self.block(l) if l else lambda e: None

    def variables(self, stop_in=False):
        l = []
        while True:
            n = self.word(); self.names.append(n)
            if self.eat('='):
                x = self.assign(stop_in)
                def give(e, n=n, x=x): e.where(n)[n] = x(e)
                l.append(give)
            if not self.eat(','): return l, n

    def statement(self):
        k, v, _ = self.t[self.i]
        if k == 'p':
            if v == ';': self.i += 1; return None
            if v == '{': return self.braces()
        elif k == 'w' and v in WORDS:
            m = getattr(self, 'do_' + v, None)
            if m and not (v == 'function' and self.t[self.i + 1][0] != 'w'): self.i += 1; return m()
        x = self.expression(); self.eat(';')
        def run(e): x(e)
        run.value = x; return run

    def do_var(self): l, _ = self.variables(); self.eat(';'); return self.block(l) if l else None
    def do_function(self):
        n = self.t[self.i][1]; f = self.function(); self.names.append(n)
        def give(e): e.v[n] = f(e)
        self.first.append(give); return None
    def do_return(self):
        if self.now() in (';', '}') or self.i >= self.stop: self.eat(';'); return lambda e: Return(undefined)
        x = self.expression(); self.eat(';'); return lambda e: Return(x(e))
    def do_if(self):
        self.need('('); c = self.expression(); self.need(')'); a = self.statement(); b = self.statement() if self.eat('else') else None
        def run(e):
            if truth(c(e)): return a(e) if a else None
            return b(e) if b else None
        return run
    def do_throw(self):
        x = self.expression(); self.eat(';')
        def run(e): raise Thrown(x(e))
        return run
    def do_break(self): self.eat(';'); return lambda e: BREAK
    def do_continue(self): self.eat(';'); return lambda e: CONTINUE

    @staticmethod
    def loop(test, step, body, after=False):
        def run(e):
            go = after or test is None or truth(test(e))
            while go:
                r = body(e) if body else None
                if r is BREAK: return
                if r is not None and r is not CONTINUE: return r
                if step: step(e)
                go = test is None or truth(test(e))
        return run
    def do_while(self): self.need('('); c = self.expression(); self.need(')'); return self.loop(c, None, self.statement())
    def do_do(self): b = self.statement(); self.need('while'); self.need('('); c = self.expression(); self.need(')'); self.eat(';'); return self.loop(c, None, b, True)

    def do_for(self):
        self.need('('); start = None
        if self.now() != ';':
            if self.eat('var'): l, n = self.variables(True); start = self.block(l) if l else None; target = lambda e, v: e.where(n).__setitem__(n, v)
            else: start = self.expression(True); target = getattr(start, 'set', None)
            if self.eat('in'):
                o = self.expression(); self.need(')'); b = self.statement()
                def run(e):
                    v = o(e); names = [text(k) for k, _ in pairs(v)]; p = v.proto if isinstance(v, Obj) else None
                    while p is not None: names += [k for k in p.names() if k not in names and k != 'constructor']; p = p.proto
                    for k in names:
                        target(e, k); r = b(e) if b else None
                        if r is BREAK: return
                        if r is not None and r is not CONTINUE: return r
                return run
        self.need(';'); c = None if self.now() == ';' else self.expression(); self.need(';'); s = None if self.now() == ')' else self.expression(); self.need(')'); again = self.loop(c, s, self.statement())
        def run(e):
            if start: start(e)
            return again(e)
        return run

    def do_switch(self):
        self.need('('); x = self.expression(); self.need(')'); self.need('{'); tests, l = [], []
        while not self.eat('}'):
            if self.eat('case'): tests.append((self.expression(), len(l))); self.need(':')
            elif self.eat('default'): tests.append((None, len(l))); self.need(':')
            else:
                y = self.statement()
                if y: l.append(y)
        def run(e):
            v = x(e); at = next((i for t, i in tests if t and equal(t(e), v)), next((i for t, i in tests if t is None), len(l)))
            for f in l[at:]:
                r = f(e)
                if r is BREAK: return
                if r is not None: return r
        return run

    def do_try(self):
        a = self.braces(); b = c = None; n = ''
        if self.eat('catch'): self.need('('); n = self.word(); self.need(')'); b = self.braces()
        if self.eat('finally'): c = self.braces()
        def run(e):
            r = None
            try: r = a(e)
            except Thrown as x:
                if b: r = b(Scope({n: x.value}, e, e.this, e.args))
                else: raise
            finally:
                if c:
                    z = c(e)
                    if z is not None: r = z
            return r
        return run

    # ---- expressions
    def expression(self, stop_in=False):
        a = self.assign(stop_in)
        if self.now() != ',': return a
        l = [a]
        while self.eat(','): l.append(self.assign(stop_in))
        z = l.pop()
        def run(e):
            for f in l: f(e)
            return z(e)
        return run

    def assign(self, stop_in=False):
        a = self.binary(self.unary(), 1, stop_in); v = self.now()
        if v == '?':
            self.i += 1; b = self.assign(); self.need(':'); c = self.assign(stop_in); return lambda e: b(e) if truth(a(e)) else c(e)
        if v and v[-1] == '=' and v not in RANK and self.t[self.i][0] == 'p':
            self.i += 1; b = self.assign(stop_in); put_ = a.set
            if v == '=':
                if hasattr(a, 'parts'):
                    o, k = a.parts
                    def run(e): t = o(e); n = k(e); return put(t, n, b(e))
                    return run
                def run(e): x = b(e); put_(e, x); return x
                return run
            f = BINARY[v[:-1]]
            def run(e): x = f(a(e), b(e)); put_(e, x); return x
            return run
        return a

    def binary(self, a, least, stop_in):
        while True:
            v = self.now(); r = RANK.get(v, 0)
            if r < least or v == 'in' and stop_in: return a
            self.i += 1; b = self.unary()
            while RANK.get(self.now(), 0) > r and not (stop_in and self.now() == 'in'): b = self.binary(b, r + 1, stop_in)
            if v == '&&': a = (lambda a, b: lambda e: (lambda x: b(e) if truth(x) else x)(a(e)))(a, b)
            elif v == '||': a = (lambda a, b: lambda e: (lambda x: x if truth(x) else b(e))(a(e)))(a, b)
            else: a = (lambda a, b, f: lambda e: f(a(e), b(e)))(a, b, BINARY[v])

    def unary(self):
        k, v, _ = self.t[self.i]
        if k in 'pw' and v in ('!', '-', '+', '~', 'typeof', 'void', 'delete', '++', '--'):
            self.i += 1; x = self.unary()
            if v == '!': return lambda e: not truth(x(e))
            if v == '-': return lambda e: whole(-number(x(e)))
            if v == '+': return lambda e: number(x(e))
            if v == '~': return lambda e: ~int32(x(e))
            if v == 'void': return lambda e: (x(e), undefined)[1]
            if v == 'typeof': return lambda e: kind(x.maybe(e)) if hasattr(x, 'maybe') else kind(x(e))
            if v == 'delete':
                def run(e):
                    if hasattr(x, 'parts'):
                        o, n = (p(e) for p in x.parts)
                        if isinstance(o, Obj): o.pop(key(n), None)
                    return True
                return run
            def run(e, d=1 if v == '++' else -1): n = whole(number(x(e)) + d); x.set(e, n); return n
            return run
        x = self.after(self.primary())
        if self.now() in ('++', '--'):
            d = 1 if self.word() == '++' else -1
            def run(e): n = number(x(e)); x.set(e, whole(n + d)); return n
            return run
        return x

    def arguments(self):
        l = []
        while not self.eat(')'): l.append(self.assign()); self.eat(',')
        return l

    def member(self, o, k):
        def run(e): return get(o(e), k(e))
        run.parts = (o, k); run.set = lambda e, v: put(o(e), k(e), v); return run

    def after(self, x, calls=True):
        while True:
            v = self.now()
            if v == '.': self.i += 1; n = self.word(); x = self.member(x, lambda e, n=n: n)
            elif v == '[': self.i += 1; k = self.expression(); self.need(']'); x = self.member(x, k)
            elif v == '(' and calls:
                self.i += 1; a = self.arguments()
                if hasattr(x, 'parts'):
                    def run(e, p=x.parts, a=a):
                        o = p[0](e); k = p[1](e); f = get(o, k)
                        if not isinstance(f, (Fn, Nothing)): raise error('TypeError', '%s is no function' % text(k))
                        return call(f, o, *[z(e) for z in a])
                else:
                    def run(e, f=x, a=a): return call(f(e), undefined, *[z(e) for z in a])
                x = run
            else: return x

    def primary(self):
        k, v, at = self.t[self.i]; self.i += 1
        if k == 'n': n = int(v, 16) if v[:2] in ('0x', '0X') else whole(float(v)) if re.search('[.eE]', v) else int(v); return lambda e: n
        if k == 's': s = unquote(v); return lambda e: s
        if k == 'r':
            flags = (re.I if 'i' in v[1] else 0) | (re.M if 'm' in v[1] else 0); p = re.compile(v[0].replace('(?<', '(?P<') if '(?<' in v[0] and v[0][v[0].index('(?<') + 3:][:1] not in '=!' else v[0], flags); return lambda e: p
        if v == '(': x = self.expression(); self.need(')'); f = (lambda e: x(e)); f.__dict__.update(x.__dict__); return f
        if v == '[':
            l = []
            while not self.eat(']'):
                if self.eat(','): l.append(lambda e: undefined); continue
                l.append(self.assign()); self.eat(',') if self.now() == ',' else None
            return lambda e: [x(e) for x in l]
        if v == '{':
            l = []
            while not self.eat('}'):
                q, n, _ = self.t[self.i]; self.i += 1; n = unquote(n) if q == 's' else text(whole(float(n)) if q == 'n' and n[:2].lower() != '0x' else int(n, 16) if q == 'n' else n); self.need(':'); l.append((n, self.assign())); self.eat(',')
            def run(e):
                o = Obj()
                for n, x in l: o[n] = x(e)
                return o
            return run
        if v == 'function': return self.function()
        if v == 'this': return lambda e: e.this
        if v == 'new':
            f = self.new() if self.now() == 'new' else self.after(self.primary(), False); a = self.arguments() if self.eat('(') else []; return lambda e: make(f(e), *[z(e) for z in a])
        if k != 'w' or v in WORDS: raise SyntaxError('%r at %d: %r' % (v, at, self.s[max(0, at - 30):at + 30]))
        if v in ('true', 'false', 'null'): c = {'true': True, 'false': False, 'null': None}[v]; return lambda e: c
        def run(e):
            w = e.where(v)
            if w is None:
                if v == 'arguments': return list(e.args)
                raise error('ReferenceError', v + ' is not defined')
            return w[v]
        def set_(e, x): w = e.where(v); (GLOBAL(e) if w is None else w)[v] = x
        def maybe(e): w = e.where(v); return undefined if w is None else w[v]
        run.set = set_; run.maybe = maybe; return run

    def new(self): self.i += 1; f = self.after(self.primary(), False); a = self.arguments() if self.eat('(') else []; return lambda e: make(f(e), *[z(e) for z in a])

    def function(self):
        """A function; its body is read at the first call."""
        start = self.t[self.i - 1][2]; name = self.word() if self.t[self.i][0] == 'w' else ''; self.need('('); names = []
        while not self.eat(')'): names.append(self.word()); self.eat(',')
        a = self.i; b = self.ends[a]; self.i = b + 1; whole_ = self; code = []; source = self.s[start:self.t[b][2] + 1]

        def build():
            p = Parser(whole_.s, whole_.t, whole_.ends, a + 1, b); l = p.body(); return l, p.names

        def value(e):
            def run(this, *args):
                if not code: code.append(build())
                l, own = code[0]; v = dict.fromkeys(own, undefined); n = len(args)
                for i, x in enumerate(names): v[x] = args[i] if i < n else undefined
                if name and name not in v: v[name] = f
                s = Scope(v, e, this, args)
                if 'arguments' not in v: v['arguments'] = list(args)
                for x in l:
                    r = x(s)
                    if r is not None: return r.v if r.__class__ is Return else undefined
                return undefined
            f = Fn(run, name, source); return f
        return value


def GLOBAL(e):
    while e.up is not None: e = e.up
    return e.v


# ---- what values can do ----------------------------------------------------------------------------------------------------------
def _f(f): return Fn(lambda this, *a: f(this, *a))
def _i(v, d=0): v = d if v is undefined else number(v); return 0 if v != v else v if v in (math.inf, -math.inf) else int(v)
def _cut(o, a=undefined, b=undefined):
    n = len(o); a, b = _i(a), _i(b, n); a = max(0, n + a) if a < 0 else min(a, n); b = max(0, n + b) if b < 0 else min(b, n); return o[int(a):int(max(a, b))]
def _go(f, this=undefined): return lambda *a: call(f, this, *a)
def _sort(l, f=undefined):
    l[:] = sorted(l, key=functools.cmp_to_key(lambda a, b: (lambda d: 0 if d != d else (d > 0) - (d < 0))(number(call(f, undefined, a, b)))) if f is not undefined else text); return l
def _splice(l, a, n=undefined, *new): a = _i(a); a = max(0, len(l) + a) if a < 0 else min(a, len(l)); n = len(l) - a if n is undefined else max(0, _i(n)); out = l[a:a + n]; l[a:a + n] = new; return out
def _fold(l, f, *start):
    l = list(enumerate(l)); v = start[0] if start else l.pop(0)[1]
    for i, x in l: v = call(f, undefined, v, x, i)
    return v


ARRAY = {'push': _f(lambda l, *a: (l.extend(a), len(l))[1]), 'pop': _f(lambda l: l.pop() if l else undefined), 'shift': _f(lambda l: l.pop(0) if l else undefined), 'unshift': _f(lambda l, *a: (l.__setitem__(slice(0, 0), a), len(l))[1]),
         'concat': _f(lambda l, *a: sum((x if isinstance(x, list) else [x] for x in a), list(l))), 'slice': _f(lambda l, *a: _cut(l, *a)), 'splice': _f(_splice), 'join': _f(lambda l, s=',': s.join('' if x is None or x is undefined else text(x) for x in l)),
         'reverse': _f(lambda l: (l.reverse(), l)[1]), 'sort': _f(_sort), 'indexOf': _f(lambda l, x, *_: next((i for i, y in enumerate(l) if equal(x, y)), -1)), 'forEach': _f(lambda l, f, t=undefined: ([call(f, t, x, i, l) for i, x in enumerate(l)], undefined)[1]),
         'map': _f(lambda l, f, t=undefined: [call(f, t, x, i, l) for i, x in enumerate(l)]), 'filter': _f(lambda l, f, t=undefined: [x for i, x in enumerate(l) if truth(call(f, t, x, i, l))]), 'some': _f(lambda l, f, t=undefined: any(truth(call(f, t, x, i, l)) for i, x in enumerate(l))),
         'every': _f(lambda l, f, t=undefined: all(truth(call(f, t, x, i, l)) for i, x in enumerate(l))), 'reduce': _f(_fold), 'toString': _f(text)}


def _replace(s, a, b, *_):
    one = lambda m: text(call(b, undefined, m.group(0), *[undefined if g is None else g for g in m.groups()])) if isinstance(b, Fn) else re.sub(r'\$(\d|&)', lambda q: m.group(0) if q[1] == '&' else m.group(int(q[1])) or '', text(b))
    return re.sub(a, one, s) if isinstance(a, re.Pattern) else s if text(a) not in s else s.replace(text(a), text(call(b, undefined, a)) if isinstance(b, Fn) else text(b), 1)


STRING = {'charAt': _f(lambda s, i=0: s[_i(i):_i(i) + 1]), 'charCodeAt': _f(lambda s, i=0: ord(s[_i(i)]) if _i(i) < len(s) else math.nan), 'indexOf': _f(lambda s, x, *_: s.find(text(x))), 'lastIndexOf': _f(lambda s, x: s.rfind(text(x))), 'slice': _f(lambda s, *a: _cut(s, *a)),
          'substring': _f(lambda s, a, b=undefined: s[min(max(_i(a), 0), len(s)):][:max(0, _i(b, len(s)) - max(_i(a), 0))]), 'substr': _f(lambda s, a, n=undefined: _cut(s, a)[:_i(n, len(s))]), 'split': _f(lambda s, x=undefined, *_: [s] if x is undefined else list(s) if x == '' else x.split(s) if isinstance(x, re.Pattern) else s.split(x)),
          'replace': _f(_replace), 'toLowerCase': _f(lambda s: s.lower()), 'toUpperCase': _f(lambda s: s.upper()), 'trim': _f(lambda s: s.strip()), 'toString': _f(lambda s: s), 'concat': _f(lambda s, *a: s + ''.join(map(text, a))),
          'match': _f(lambda s, p: (lambda m: [undefined if g is None else g for g in (m[0], *m.groups())] if m else None)(re.search(p, s)))}
REGEXP = {'test': _f(lambda p, s: bool(p.search(text(s)))), 'exec': _f(lambda p, s: (lambda m: [undefined if g is None else g for g in (m[0], *m.groups())] if m else None)(p.search(text(s))))}
NUMBER = {'toString': _f(lambda n, b=10: text(n) if b == 10 else (lambda d: d(d, int(n)))(lambda d, v: ('-' + d(d, -v)) if v < 0 else (d(d, v // b) if v >= b else '') + '0123456789abcdefghijklmnopqrstuvwxyz'[v % b])), 'toFixed': _f(lambda n, d=0: '%.*f' % (_i(d), n)), 'valueOf': _f(lambda n: n)}
FUNCTION = {'call': _f(lambda f, this=undefined, *a: call(f, this, *a)), 'apply': _f(lambda f, this=undefined, a=undefined: call(f, this, *(a if isinstance(a, list) else []))), 'bind': _f(lambda f, this=undefined, *a: Fn(lambda _, *b: call(f, this, *a, *b))), 'toString': _f(text)}
OBJECT = {'hasOwnProperty': _f(lambda o, k: key(k) in (o.props if isinstance(o, Fn) else o) if isinstance(o, (Obj, Fn)) else has(o, key(k))), 'toString': _f(text), 'valueOf': _f(lambda o: o)}


# ---- helpers of the page ---------------------------------------------------------------------------------------------------------
def clone(v): return Obj((k, clone(x)) for k, x in v.items()) if isinstance(v, Obj) else [clone(x) for x in v] if isinstance(v, list) else v


def extend(this, *a):
    """jQuery.extend, with a deep form."""
    deep = a and a[0] is True; a = a[1:] if deep else a; o = a[0] if len(a) > 1 else this; a = a[1:] if len(a) > 1 else a
    for x in a:
        for k, v in pairs(x) if isinstance(x, (Obj, list, Fn)) else ():
            if deep and isinstance(v, (Obj, list)):
                old = get(o, k) if has(o, key(k)) else undefined; v = extend(None, True, old if type(old) is type(v) else type(v)(), v)
            if v is not undefined: put(o, k, v)
    return o


def underscore(chance=random.Random(1)):
    U = Obj(); values = lambda o: [v for _, v in pairs(o)]; want = lambda f: (lambda v, *a: v) if f is undefined else (lambda v, *a: get(v, f)) if isinstance(f, (str, int)) else (lambda v, *a: all(equal(get(v, k), x) for k, x in f.items())) if isinstance(f, Obj) else _go(f)
    inside = lambda l, x: any(equal(x, y) for y in l)
    def uniq(l, *a):
        f = next((x for x in a if isinstance(x, (Fn, str))), undefined); seen, out = [], []
        for x in l:
            k = want(f)(x)
            if not inside(seen, k): seen.append(k); out.append(x)
        return out
    def flat(l, once=False, *_): return [y for x in l for y in ((x if once is True else flat(x)) if isinstance(x, list) else [x])]
    def best(up):
        def f(o, g=undefined, t=undefined):
            l = values(o)
            if not l: return -math.inf if up else math.inf
            return (max if up else min)(l, key=lambda v: number(want(g)(v)))
        return f
    def group(o, f): out = Obj(); [out.setdefault(text(want(f)(v)), []).append(v) for v in values(o)]; return out
    def first(l, n=undefined, *_): return (l[0] if l else undefined) if n is undefined else l[:_i(n)]
    def last(l, n=undefined, *_): return (l[-1] if l else undefined) if n is undefined else l[-_i(n):]
    def each(o, f, t=undefined):
        for k, v in pairs(o): call(f, t, v, k, o)
        return o
    def picked(o, *k): k = [key(x) for x in flat(list(k))]; return Obj((x, o[x]) for x in o if x in k)
    def sort(o, f, *_):
        ks = [(want(f)(v, k), v) for k, v in pairs(o)]; return [v for _, v in sorted(ks, key=functools.cmp_to_key(lambda a, b: -1 if less(a[0], b[0]) else 1 if less(b[0], a[0]) else 0))]
    def sample(o, n=undefined, *_): l = values(o); return (chance.choice(l) if l else undefined) if n is undefined else chance.sample(l, min(len(l), _i(n)))
    def memo(f, h=undefined):
        seen = {}
        def run(this, *a):
            k = text(call(h, this, *a) if h is not undefined else a[0] if a else undefined)
            if k not in seen: seen[k] = call(f, this, *a)
            return seen[k]
        return Fn(run)
    def once(f):
        seen = []
        def run(this, *a):
            if not seen: seen.append(call(f, this, *a))
            return seen[0]
        return Fn(run)
    T = dict(each=each, forEach=each, map=lambda o, f, t=undefined: [call(f, t, v, k, o) if isinstance(f, Fn) else want(f)(v) for k, v in pairs(o)], find=lambda o, f, t=undefined: next((v for k, v in pairs(o) if truth(want(f)(v, k))), undefined),
             filter=lambda o, f, t=undefined: [v for k, v in pairs(o) if truth(want(f)(v, k))], reject=lambda o, f, t=undefined: [v for k, v in pairs(o) if not truth(want(f)(v, k))], any=lambda o, f=undefined, t=undefined: any(truth(want(f)(v, k)) for k, v in pairs(o)),
             all=lambda o, f=undefined, t=undefined: all(truth(want(f)(v, k)) for k, v in pairs(o)), contains=lambda o, x: inside(values(o), x), extend=lambda o, *a: ([put(o, k, v) for x in a for k, v in pairs(x)], o)[1], defaults=lambda o, *a: ([put(o, k, v) for x in a for k, v in pairs(x) if get(o, k) is undefined], o)[1],
             clone=lambda o: Obj(o) if isinstance(o, Obj) else list(o) if isinstance(o, list) else o, union=lambda *a: uniq(flat([x for x in a if isinstance(x, list)], True)), compact=lambda l: [x for x in l if truth(x)], uniq=uniq, difference=lambda l, *a: [x for x in l if not inside(flat(list(a), True), x)],
             without=lambda l, *a: [x for x in l if not inside(a, x)], intersection=lambda l, *a: [x for x in uniq(l) if all(inside(y, x) for y in a)], invert=lambda o: Obj((key(v), k) for k, v in pairs(o)), range=lambda a, b=undefined, s=1: list(range(_i(a), _i(b), _i(s))) if b is not undefined else list(range(_i(a))),
             isUndefined=lambda v=undefined: v is undefined, isNull=lambda v=undefined: v is None, isArray=lambda v=undefined: isinstance(v, list), isObject=lambda v=undefined: isinstance(v, (Obj, list, Fn)), isFunction=lambda v=undefined: isinstance(v, Fn), isString=lambda v=undefined: isinstance(v, str),
             isNumber=lambda v=undefined: isinstance(v, (int, float)) and not isinstance(v, bool), isBoolean=lambda v=undefined: isinstance(v, bool), isNaN=lambda v=undefined: v != v, isEmpty=lambda v=undefined: not values(v) if v is not undefined and v is not None else True, keys=lambda o: [text(k) for k, _ in pairs(o)], values=values, pairs=lambda o: [[text(k), v] for k, v in pairs(o)],
             max=best(True), min=best(False), sortBy=sort, first=first, last=last, rest=lambda l, n=1, *_: l[_i(n):], initial=lambda l, n=1, *_: l[:-_i(n)], indexOf=lambda l, x, *_: next((i for i, y in enumerate(l) if equal(x, y)), -1), findWhere=lambda o, w: next((v for v in values(o) if want(w)(v)), undefined), where=lambda o, w: [v for v in values(o) if want(w)(v)],
             pluck=lambda o, k: [get(v, k) for v in values(o)], reduce=lambda o, f, s=undefined, t=undefined: _fold(values(o), f, *([] if s is undefined else [s])), times=lambda n, f, t=undefined: [call(f, t, i) for i in range(_i(n))], shuffle=lambda o: chance.sample(values(o), len(values(o))), sample=sample, size=lambda o: len(values(o)),
             pick=picked, omit=lambda o, *k: Obj((x, o[x]) for x in o if x not in picked(o, *k)), flatten=flat, object=lambda k, v=undefined: Obj((key(a), b) for a, b in (zip(k, v) if v is not undefined else k)), has=lambda o, k: key(k) in o if isinstance(o, dict) else has(o, key(k)), toArray=lambda o: values(o), identity=lambda v=undefined: v, constant=lambda v=undefined: Fn(lambda _, *a: v),
             noop=lambda *a: undefined, groupBy=group, countBy=lambda o, f: Obj((k, len(v)) for k, v in group(o, f).items()), indexBy=lambda o, f: Obj((text(want(f)(v)), v) for v in values(o)), memoize=memo, once=once, bind=lambda f, t=undefined, *a: Fn(lambda _, *b: call(f, t, *a, *b)), partial=lambda f, *a: Fn(lambda t, *b: call(f, t, *a, *b)),
             isEqual=lambda a, b: a == b, functions=lambda o: [k for k, v in pairs(o) if isinstance(v, Fn)], zip=lambda *a: [[x[i] if i < len(x) else undefined for x in a] for i in range(max(map(len, a)))], property=lambda k: Fn(lambda _, o: get(o, k)))
    for a, b in (('some', 'any'), ('every', 'all'), ('include', 'contains'), ('select', 'filter'), ('detect', 'find'), ('head', 'first'), ('take', 'first'), ('tail', 'rest'), ('drop', 'rest'), ('collect', 'map'), ('unique', 'uniq'), ('foldl', 'reduce'), ('inject', 'reduce')): T[a] = T[b]
    for n, f in T.items(): U[n] = Fn(lambda _, *a, f=f: f(*a))
    def chain(_, v):
        o = Obj(); o['value'] = Fn(lambda _, *a: v)
        for n, f in T.items(): o[n] = Fn(lambda _, *a, f=f: chain(None, f(v, *a)))
        return o
    U['chain'] = Fn(chain); return U


def standard():
    """The names that every program finds."""
    r = lambda f: Fn(lambda _, *a: whole(f(*map(number, a))))
    M = Obj(PI=math.pi, E=math.e, floor=r(lambda v: math.floor(v) if abs(v) < math.inf else v), ceil=r(math.ceil), round=r(lambda v: math.floor(v + .5)), abs=r(abs), min=r(lambda *a: min(a, default=math.inf)), max=r(lambda *a: max(a, default=-math.inf)), pow=r(lambda a, b: float(a) ** b), sqrt=r(lambda v: math.sqrt(v) if v >= 0 else math.nan),
            log=r(lambda v: math.log(v) if v > 0 else -math.inf), exp=r(math.exp), sin=r(math.sin), cos=r(math.cos), tan=r(math.tan), atan2=r(math.atan2), random=Fn(lambda _: random.Random(1).random()))
    def parse_int(_, v, b=10): m = re.match(r'\s*([+-]?\d+)', text(v)); return int(m[1]) if m else math.nan
    def error_(kind_): f = Fn(lambda this, m='': (put(this, 'message', text(m)), put(this, 'name', kind_), undefined)[2] if isinstance(this, Obj) else Obj(message=text(m), name=kind_)); return f
    O = Fn(lambda _, v=undefined: v if isinstance(v, (Obj, list, Fn)) else Obj()); O.props.update(keys=Fn(lambda _, o: [text(k) for k, _v in pairs(o)]), create=Fn(lambda _, p, *a: Obj(proto=p)), freeze=Fn(lambda _, o: o), assign=Fn(lambda _, o, *a: ([put(o, k, v) for x in a for k, v in pairs(x)], o)[1]), defineProperty=Fn(lambda _, o, k, d: put(o, k, get(d, 'value')) and o))
    O.props['prototype'] = Obj(OBJECT); A = Fn(lambda _, *a: [undefined] * a[0] if len(a) == 1 and isinstance(a[0], int) else list(a)); A.props.update(isArray=Fn(lambda _, v: isinstance(v, list)), prototype=Obj(ARRAY))
    S = Fn(lambda _, v='': text(v)); S.props.update(fromCharCode=Fn(lambda _, *a: ''.join(chr(int(x)) for x in a)), prototype=Obj(STRING)); N = Fn(lambda _, v=0: number(v)); N.props.update(MAX_VALUE=sys.float_info.max, POSITIVE_INFINITY=math.inf, NEGATIVE_INFINITY=-math.inf); F = Fn(lambda _, *a: undefined); F.props['prototype'] = Obj(FUNCTION)
    J = Fn(lambda *a: nothing); J.props.update(extend=Fn(extend), isPlainObject=Fn(lambda _, v: isinstance(v, Obj)), isArray=Fn(lambda _, v: isinstance(v, list)), noop=Fn(lambda *a: undefined), each=Fn(lambda _, o, f: ([call(f, v, k, v) for k, v in pairs(o)], o)[1]), Deferred=nothing, when=nothing)
    return {'Math': M, 'Object': O, 'Array': A, 'String': S, 'Number': N, 'Boolean': Fn(lambda _, v=False: truth(v)), 'Function': F, 'JSON': Obj(stringify=Fn(lambda _, v, *a: json.dumps(plain(v), separators=(',', ':'))), parse=Fn(lambda _, s, *a: value(json.loads(s)))),
            'undefined': undefined, 'NaN': math.nan, 'Infinity': math.inf, 'parseInt': Fn(parse_int), 'parseFloat': Fn(lambda _, v: (lambda m: number(m[0].strip()) if m else math.nan)(re.match(r'\s*[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?', text(v)))), 'isNaN': Fn(lambda _, v: number(v) != number(v)), 'isFinite': Fn(lambda _, v: abs(number(v)) < math.inf),
            'Error': error_('Error'), 'TypeError': error_('TypeError'), 'console': nothing, '_': underscore(), '$': J, 'jQuery': J}


def value(v): return Obj((k, value(x)) for k, x in v.items()) if isinstance(v, dict) else [value(x) for x in v] if isinstance(v, list) else v


def plain(v, function='function'):
    """A value as JSON would keep it. Functions become `function`: a text, or a Python function of the Fn."""
    if isinstance(v, Obj): return {k: plain(v[k], function) for k in v.names() if v[k] is not undefined}
    if isinstance(v, list): return [None if x is undefined else plain(x, function) for x in v]
    if isinstance(v, Fn): return function(v) if callable(function) else function
    return None if v is undefined or v is nothing or isinstance(v, float) and (v != v or abs(v) == math.inf) else v


def run(source, names):
    """Runs a program text with the given global names (a dict that it may change); gives the value of its last expression."""
    t, ends = tokens(source); p = Parser(source, t, ends); l = p.body(); [names.setdefault(n, undefined) for n in p.names]; e = Scope(names, None, names.get('window', undefined)); last = undefined
    for f in l: last = f.value(e) if hasattr(f, 'value') else (f(e), last)[1]
    return last


def main():
    sys.setrecursionlimit(20000); N = standard(); N['print'] = Fn(lambda _, *a: print(*map(text, a))); print(json.dumps(plain(run(open(sys.argv[1], encoding='utf-8').read(), N)), ensure_ascii=False)) if len(sys.argv) == 2 else print(__doc__)


if __name__ == '__main__': main()
