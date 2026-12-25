#!/usr/bin/env python3
"""Final Fantasy Record Keeper: statuses, actions, enemy scripts and constants of the battle program, in words. Stdlib only.

  python3 -B tools/ffrk_tables.py CODE [--check]                 what the program holds; --check compares with the counts below
  python3 -B tools/ffrk_tables.py CODE --status ID|NAME ...      a status: how long, what it does, what it replaces
  python3 -B tools/ffrk_tables.py CODE --action ID ...           an action of abilities: class and the meaning of its arg1 to arg30
  python3 -B tools/ffrk_tables.py CODE --script ID ...           the script of an enemy: states, ways between them, its functions
  python3 -B tools/ffrk_tables.py CODE --effects                 the kinds of effects with the statuses that use them
  python3 -B tools/ffrk_tables.py CODE --out DIR                 everything as text and JSON (DIR should be below local/)

CODE is a dump as ffrk_cache.py takes it, or the folder that `ffrk_cache.py DUMP --code CODE` writes. The program builds its tables when it
starts; tools/ffrk_program.py runs that part of it. The arguments of actions are read from the text of their classes.
"""
import argparse, collections, json, os, re, sys
import ffrk_cache, ffrk_program

COUNTS = {'statuses': 3924, 'statuses in the new form': 2861, 'kinds of effects': 96, 'kinds of durations': 7, 'bundles': 258, 'actions': 242, 'scripts of enemies': 284}


class Tables:
    def __init__(self, code):
        """code: a folder or a dump, or a ffrk_program.Program."""
        self.program = code if isinstance(code, ffrk_program.Program) else ffrk_program.program(code); self.conf = self.program.table('conf'); self._k = {}
        self.names = {t: {v: k for k, v in self.conf[t].items()} for t in self.conf if isinstance(self.conf[t], dict) and all(isinstance(v, (int, str)) for v in self.conf[t].values())}

    def __getattr__(self, what):
        if what not in ('statuses', 'bundles', 'actions', 'scripts'): raise AttributeError(what)
        v = self.program.table(what); v = [a for a in v if a] if what == 'actions' else v; setattr(self, what, v); return v

    def name(self, table, value):
        n = self.names[table].get(value, self.names[table].get(int(value)) if str(value).lstrip('-').isdigit() else None)
        return '%s (%s)' % (n, value) if n else str(value)

    # ---- conditions and values in words
    IDS = {'elementId': 'ELEMENT_TYPE', 'anyElementIds': 'ELEMENT_TYPE', 'elementIds': 'ELEMENT_TYPE', 'detectedElementId': 'ELEMENT_TYPE', 'notAnyDetectedElementIds': 'ELEMENT_TYPE', 'anyDetectedElementIds': 'ELEMENT_TYPE', 'attributeId': 'ELEMENT_TYPE', 'exerciseType': 'EXERCISE_TYPE',
           'anyExerciseTypes': 'EXERCISE_TYPE', 'categoryId': 'ABILITY_CATEGORY_ID', 'anyCategoryIds': 'ABILITY_CATEGORY_ID', 'saId': 'STATUS_AILMENTS_TYPE', 'saIds': 'STATUS_AILMENTS_TYPE', 'hasSaId': 'STATUS_AILMENTS_TYPE', 'hasAnySaIds': 'STATUS_AILMENTS_TYPE', 'statusAilmentsIds': 'STATUS_AILMENTS_TYPE',
           'prevSaId': 'STATUS_AILMENTS_TYPE', 'types': 'STATUS_AILMENTS_TYPE', 'soulStrikeCategoryId': 'SOUL_STRIKE_CATEGORY', 'anySoulStrikeCategoryIds': 'SOUL_STRIKE_CATEGORY', 'chaseAbilityId': 'ABILITY_ID_OF', 'abilityId': 'ABILITY_ID_OF', 'id': 'BUDDY_ID', 'buddyId': 'BUDDY_ID', 'anyBuddyIds': 'BUDDY_ID',
           'interruptPriority': 'INTERRUPT_ABILITY_PRIORITY', 'seriesId': 'SERIES_ID', 'anySeriesIds': 'SERIES_ID', 'calcTypes': 'CALC_TYPE', 'typeHistory': 'CALC_TYPE', 'boostType': 'BOOST_TYPE', 'paramIds': 'PARAM_ID_OF'}

    def words(self, x, key=None):
        if isinstance(x, dict): return '{' + ', '.join('%s %s' % (k, self.words(v, k)) if v is not True else k for k, v in x.items()) + '}'
        if isinstance(x, list): return '[' + ', '.join(self.words(v, key) for v in x) + ']'
        t = self.IDS.get(key)
        if t in self.names and isinstance(x, (int, str)) and not isinstance(x, bool):
            n = self.names[t].get(x) or (self.names[t].get(int(x)) if str(x).isdigit() else None)
            if n: return n
        return str(x)

    # ---- statuses
    def status(self, i):
        s = self.statuses[str(i)]; p = s.get('param') or {}; o = ['%s %s' % (i, ' = '.join(s['names']))]
        for d in p.get('durations') or []:
            n = self.names['STATUS_AILMENTS_PARAM_DURATION_TYPE'][d['type']]; r = {k: v for k, v in d.items() if k not in ('key', 'type')}
            if n == 'TIME':
                t = '%g s' % (r.pop('time') / 1000); a, b = r.pop('coefficientOfExecuterMnd', 0), r.pop('coefficientOfReceiverMnd', 0)
                if a or b: t += ' %+d ms for each MND of the giver %+d of the taker' % (a, b)
                if r.pop('shouldKeepWhileInCast', 0): t += ', not while an ability is prepared'
                if r.pop('canOverwriteTimeByInfoMap', 0): t += ', or as the ability says'
                o.append('  lasts ' + t + (' ' + self.words(r) if r else ''))
            else: o.append('  ends: ' + n.lower().replace('_', ' ') + (' ' + self.words(r) if r else ''))
        for e in p.get('effects') or []:
            r = {k: v for k, v in e.items() if k not in ('key', 'type')}; o.append('  does %d: %s %s' % (e['key'], self.names['STATUS_AILMENTS_PARAM_EFFECT_TYPE'][e['type']].lower().replace('_', ' '), self.words(r) if r else ''))
        x = p.get('duration')
        if isinstance(x, dict): o.append('  lasts %+g x MND of the giver %+g x MND of the taker %+g ms' % (x.get('a', 0), x.get('b', 0), x.get('c', 0)))
        for b in p.get('boosts') or []: o.append('  changes ' + self.words(b))
        rest = {k: v for k, v in p.items() if k not in ('durations', 'effects', 'duration', 'boosts')}
        if rest: o.append('  ' + self.words(rest)[1:-1])
        return '\n'.join(x.rstrip() for x in o)

    def find(self, x):
        if x in self.statuses: return x
        return next((i for i, s in self.statuses.items() if x.upper() in s['names']), None)

    # ---- actions
    def classes(self):
        """{class: (class that it widens, text)}"""
        if 'classes' not in self._k:
            m = ffrk_cache.modules(self.program.source.read('battle'))
            out = {}
            for n, (need, t) in m.items():
                if n.startswith('scenes/battle/action/'):
                    base = [d.rsplit('/', 1)[-1] for d in need if '/action/' in d or d.startswith('./')]; out[n.rsplit('/', 1)[-1]] = (next((b for b in base if b.endswith(('Action', 'Base'))), None), t)
            self._k['classes'] = out
        return self._k['classes']

    @staticmethod
    def uses(text):
        """{argument: [where its value goes]}: the way outwards from every this.get("argN") to a set("name", ...) or a key."""
        out = collections.defaultdict(list); var = {}
        def way(at):
            path = []; i = at - 1; seen = False
            while i >= 0 and at - i < 1500:
                c = text[i]
                if c in ')]}':
                    d = 1; i -= 1
                    while i >= 0 and d: d += (text[i] in ')]}') - (text[i] in '([{'); i -= 1
                    continue
                if c == ':' and not seen:
                    m = re.search(r'(?:^|[{,])([\w$]+)$', text[:i])
                    if m and '?' not in text[max(0, i - 30):i]: path.append(m[1]); seen = True
                if c == '{': seen = False
                if c == '(':
                    m = re.search(r'([\w$.]+)$', text[max(0, i - 60):i]); f = m[1] if m else ''; seen = False
                    if f.endswith('.set'):
                        s = re.match(r'\("(\w+)"', text[i:i + 60])
                        if s: path.append(s[1]); break
                    elif f and f not in ('function', 'if', 'this.get') and not f.startswith('_.'): path.append(f.rsplit('.', 1)[-1] + '()')
                if c == ';' or text.startswith('function', i): break
                if c == ',' and not path and re.search(r'^,\s*[\w$]+=', text[i:i + 12]): break
                i -= 1
            return '.'.join(reversed(path))
        for m in re.finditer(r'(?:([\w$]+)=)?[!+]*(?:this|[a-z])\.get\("arg(\d+)"\)', text):
            n = int(m[2])
            if m[1]: var[m[1]] = n
            w = '' if m[1] else way(m.start()); out[n].append(w)
        for v, n in var.items():
            for m in re.finditer(r'(?<![\w$.])%s(?![\w$(:=])' % re.escape(v), text):
                w = way(m.start())
                if w: out[n].append(w)
        return {n: sorted({x for x in l if x}, key=l.index) for n, l in out.items()}

    def arguments(self, name):
        """{N: [names]} of a class with what it takes over from the classes below it."""
        out = {}; C = self.classes(); seen = set()
        while name in C and name not in seen:
            seen.add(name); base, t = C[name]
            for n, l in self.uses(t).items(): out.setdefault(n, []); out[n] += [x for x in l if x not in out[n]]
            name = base
        return dict(sorted(out.items()))

    def meanings(self, a):
        """The same for a row of the list of actions, which itself says what some arguments are."""
        out = self.arguments(a.get('className'))
        def say(n, w):
            if n and w not in out.setdefault(int(n), []): out[int(n)].insert(0, w)
        for k, w in (('elements', 'element'), ('setSa', 'status'), ('unsetSa', 'status taken away')):
            for n in (a.get(k) or {}).get('args') or []: say(n, w)
            for n in (a.get(k) or {}).get('bundleArgs') or []: say(n, w + ', a bundle')
        for k, v in a.items():
            if k.endswith('Arg') and isinstance(v, int): say(v, k[:-3])
            if k.endswith('Args') and isinstance(v, list):
                for n in v: say(re.sub(r'\D', '', str(n)), k[:-4])
        return dict(sorted(out.items()))

    def action(self, i):
        a = next(x for x in self.actions if x['actionId'] == int(i)); o = ['%s %s' % (i, a.get('className'))]
        for n, l in self.meanings(a).items(): o.append('  arg%-3d %s' % (n, '; '.join(l) or '(used, its name is not said)'))
        r = {k: v for k, v in a.items() if k not in ('actionId', 'className', 'elements', 'setSa', 'unsetSa') and not k.endswith(('Arg', 'Args'))}
        return '\n'.join(o + (['  ' + self.words(r)[1:-1]] if r else []))

    # ---- scripts of enemies
    def script(self, i):
        """The script as text: values as they are, functions with line breaks and with the constants of the head written in."""
        s = self.scripts[str(i)]; text = self.program.source.read(ffrk_program.AI + str(i)); head = {}
        for m in re.finditer(r'(?:var |,)([\w$]+)=("[^"]*"|-?[\d.]+(?:e\d+)?|[\w$]+\.Conf\.[\w$.]+)(?=[,;])', text[:text.find('ai.conf[')]): head[m[1]] = re.sub(r'^[\w$]+\.Conf\.', '', m[2])
        def function(f):
            own = set(re.findall(r'(?<![\w$.])(?:var |,)([\w$]+)=', f)) | {x for p in re.findall(r'function\(([^)]*)\)', f) for x in p.split(',')}
            f = re.sub(r'(?<![\w$."])([\w$]+)(?![\w$"(:=])', lambda m: head[m[1]] if m[1] in head and m[1] not in own else m[1], f); return ffrk_cache.readable(f)
        def show(x, d):
            pad = '  ' * d
            if isinstance(x, dict) and set(x) == {'function'}: return ('\n' + function(x['function'])).replace('\n', '\n' + pad + '| ')
            if isinstance(x, dict): return ''.join('\n%s%s: %s' % (pad, k, show(v, d + 1)) for k, v in x.items())
            if isinstance(x, list) and any(isinstance(v, (dict, list)) for v in x): return ''.join('\n%s- %s' % (pad, show(v, d + 1).lstrip()) for v in x)
            return json.dumps(x, ensure_ascii=False)
        top = text[text.find('{') + 1:text.find('FF.ns.battle.ai.conf[')] if 'FF.ns.battle.ai.conf[' in text else ''
        return 'script %s%s%s' % (i, show(s, 1), '\n  what its functions share:' + show({'function': top}, 2) if 'function' in top else '')

    def counts(self):
        return {'statuses': len(self.statuses), 'statuses in the new form': sum(bool(s.get('v2')) for s in self.statuses.values()), 'kinds of effects': len(self.names['STATUS_AILMENTS_PARAM_EFFECT_TYPE']), 'kinds of durations': len(self.names['STATUS_AILMENTS_PARAM_DURATION_TYPE']),
                'bundles': len(self.bundles), 'actions': len(self.actions), 'scripts of enemies': len(self.scripts)}

    def effects(self):
        out = {}
        for i, s in self.statuses.items():
            for e in (s.get('param') or {}).get('effects') or []: out.setdefault(e['type'], []).append(i)
        return [(t, n, out.get(t, [])) for t, n in sorted(self.names['STATUS_AILMENTS_PARAM_EFFECT_TYPE'].items())]


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('code'); A.add_argument('--check', action='store_true')
    for x in ('status', 'action', 'script'): A.add_argument('--' + x, nargs='+')
    A.add_argument('--effects', action='store_true'); A.add_argument('--out'); O = A.parse_args(); T = Tables(O.code)
    for x in O.status or []: print(T.status(T.find(x)))
    for x in O.action or []: print(T.action(x))
    for x in O.script or []: print(T.script(x))
    if O.effects:
        for t, n, l in T.effects(): print('%d %-60s %4d  %s' % (t, n, len(l), ' '.join(l[:4])))
    if O.out:
        w = lambda n, t: ffrk_cache.write(os.path.join(O.out, n), t)
        w('statuses.txt', '\n'.join(T.status(i) for i in T.statuses)); w('statuses.json', json.dumps(T.statuses, indent=0)); w('actions.txt', '\n'.join(T.action(a['actionId']) for a in T.actions)); w('constants.json', json.dumps(T.conf, indent=1))
        w('bundles.txt', '\n'.join('%s %s: %s' % (i, b['name'], T.words(b['ids'], 'saId')) for i, b in T.bundles.items()))
        for i in T.scripts: w('scripts/%s.txt' % i, T.script(i))
    if O.check or not (O.status or O.action or O.script or O.effects or O.out):
        c = T.counts(); print(json.dumps(c)); L = [T.meanings(a) for a in T.actions]; n = sum(map(len, L)); print('%d arguments of actions, %d with a name' % (n, sum(bool(x) for l in L for x in l.values())))
        if O.check: sys.exit(c != COUNTS)


if __name__ == '__main__': main()
