#!/usr/bin/env python3
"""Read a sectioned boot table with an FFSentinel schema, consuming every table exactly.

  python3 tools/boot_schema.py SCHEMA.json BOOT_FILE                 section report
  python3 tools/boot_schema.py SCHEMA.json BOOT_FILE --dump NAME     one table as JSON lines
  python3 tools/boot_schema.py SCHEMA.json BOOT_FILE --check         exit 1 on any problem
  ... --dump NAME --names MESSAGE_FILE [--lang en,ja]                add localized names to a dump
  ... --names MESSAGE_FILE                                            report name-table agreement

Read-only, standard library only. The schema says, per section, how the game's loader walks it
(see schemas/*.json). A table that does not land exactly on its declared size, or runs past its
section, is reported; nothing is guessed. Bytes after the last record are reported as an
unexplained tail with their length and hash, never treated as padding. In a dump, `at` is the file offset of the
record body. A section with `strings` starts each record with that many length-prefixed texts; `empty` is the byte that stands
for a slot without a record; `toc.endian` and `toc.first_id` describe files of other platforms. Dumps print values from your own file to standard output; keep them out of the repository (clean-room rule).
"""
import argparse, hashlib, json, struct, sys

SIZE = {'u16be+u8': 3, 'u8': 1, 's8': 1, 'u16be': 2, 's16be': 2, 'u32be': 4, 's32be': 4, 'u16le': 2, 's16le': 2, 'u32le': 4}
FMT = {'u8': 'B', 's8': 'b', 'u16be': '>H', 's16be': '>h', 'u32be': '>I', 's32be': '>i', 'u16le': '<H', 's16le': '<h', 'u32le': '<I'}


def field_end(f):
    n = f.get('count', 1); step = f.get('step', SIZE[f['type']])
    return f['at'] + step * (n - 1) + SIZE[f['type']]


def check_schema(sec):
    """Fields must tile the body exactly once: no gap, no overlap."""
    if sec['kind'] != 'records':
        return []
    used = [0] * sec['body']
    for f in sec['fields']:
        n = f.get('count', 1); step = f.get('step', SIZE[f['type']])
        for k in range(n):
            for b in range(SIZE[f['type']]):
                p = f['at'] + k * step + b
                if p >= sec['body']:
                    return ['field at %d runs past body %d' % (f['at'], sec['body'])]
                used[p] += 1
    bad = [i for i, u in enumerate(used) if u != 1]
    return ['body bytes not covered exactly once: %s' % bad[:12]] if bad else []


def read_record(buf, p, sec):
    out = {}
    for f in sec['fields']:
        n = f.get('count', 1); step = f.get('step', SIZE[f['type']]); at = [p + f['at'] + k * step for k in range(n)]
        if f['type'] == 'u16be+u8':                        # FFD: two bytes big-endian, then bits 16-23
            v = [buf[a] << 8 | buf[a + 1] | buf[a + 2] << 16 for a in at]
        else:
            v = [struct.unpack_from(FMT[f['type']], buf, a)[0] for a in at]
        key = 'rt_' + f['rt'][2:] if f['rt'].startswith('0x') else 'b' + f['rt'].lstrip('+')
        out[key] = v if n > 1 else v[0]
    return out


def section_offsets(boot, schema):
    """[section starts, file end]. ``toc``: ``endian`` (little unless said otherwise), ``count_at`` (absent when the file has no count)."""
    toc = schema['toc']; order = '>I' if toc.get('endian') == 'big' else '<I'; count = toc['section_count']
    if 'count_at' in toc and struct.unpack_from(order, boot, toc['count_at'])[0] != count:
        raise ValueError('expected %d sections, file says %d' % (count, struct.unpack_from(order, boot, toc['count_at'])[0]))
    return [struct.unpack_from(order, boot, toc['offsets_at'] + 4 * i)[0] for i in range(count + 1)]


def walk(boot, schema, want=None, encoding='shift_jis'):
    offs = section_offsets(boot, schema); first = schema['toc'].get('first_id', 0)
    if offs[-1] != len(boot) or any(b < a for a, b in zip(offs, offs[1:])):
        raise ValueError('section offsets out of order or not ending at file end')
    report = []
    for sec in schema['sections']:
        a, e = offs[sec['id'] - first], offs[sec['id'] - first + 1]; s = boot[a:e]
        r = {'id': sec['id'], 'name': sec['name'], 'bytes': len(s), 'errors': check_schema(sec), 'rows': []}
        if sec['kind'] == 'raw':
            r['sha256'] = hashlib.sha256(s).hexdigest(); report.append(r); continue
        n = struct.unpack_from('>H', s, 0)[0] if len(s) >= 2 else 0; p = 2; r['count'] = n
        delims = set(); over_cap = 0
        for i in range(n):
            row = {'index': i}
            if sec['kind'] == 'groups':
                if p + 2 > len(s): r['errors'].append('group %d past section' % i); break
                ln = struct.unpack_from('>h', s, p)[0]; p += 2; k = max(0, min(sec['group']['cap'], ln))
                over_cap += ln > sec['group']['cap']
                if p + 4 * k > len(s): r['errors'].append('group %d past section' % i); break
                row['at'] = a + p; row['length'] = ln; row['pairs'] = [list(struct.unpack_from('>hh', s, p + 4 * j)) for j in range(k)]; p += 4 * k
            else:
                if 'empty' in sec and p < len(s) and s[p] == sec['empty']:      # a slot without a record
                    p += 1; row.update(at=a + p, empty=True)
                    if want == sec['name']: r['rows'].append(row)
                    continue
                if sec.get('strings'):                                       # u8 length and text, one after the other
                    for key in sec['strings']:
                        ln = s[p] if p < len(s) else 0; row[key] = s[p + 1:p + 1 + ln].decode(encoding, 'replace'); p += 1 + ln
                elif sec['named']:
                    if p >= len(s): r['errors'].append('record %d: no name length' % i); break
                    ln = s[p]; row['name'] = s[p + 1:p + 1 + ln].decode(encoding, 'replace'); delims.add(s[p + 1 + ln] if p + 1 + ln < len(s) else None)
                    p += ln + 2
                if p + sec['body'] > len(s): r['errors'].append('record %d past section' % i); break
                row['at'] = a + p; row.update(read_record(s, p, sec)); p += sec['body']
            if want == sec['name']:
                r['rows'].append(row)
        r['consumed'] = p; r['tail'] = len(s) - p
        if r['tail'] < 0: r['errors'].append('consumed past section')
        if r['tail'] > 0: r['tail_sha256'] = hashlib.sha256(s[p:]).hexdigest()
        if sec.get('max_count') and n > sec['max_count']: r['errors'].append('count %d over engine limit %d' % (n, sec['max_count']))
        if over_cap: r['errors'].append('%d groups longer than the engine cap' % over_cap)
        if sec.get('named'): r['name_delimiters'] = sorted(x for x in delims if x is not None)
        report.append(r)
    return offs, report


def read_names(path, spec):
    """Localized name tables described by schema['names']: {table: [[name, desc] per language] per record}."""
    b = bytes(path) if isinstance(path, (bytes, bytearray)) else open(path, 'rb').read(); n = struct.unpack_from('<I', b, 0)[0]
    offs = struct.unpack_from('<%dI' % (n + 1), b, 4); langs = len(spec['languages']); out = {}
    for table, t in spec['tables'].items():
        s = b[offs[t['section']]:offs[t['section'] + 1]]; c = struct.unpack_from('>H', s, 0)[0]; p = 2; rows = []
        for _ in range(c):
            row = []
            for _ in range(langs):
                strings = []
                for _ in range(t['per_language']):
                    ln = struct.unpack_from('>H', s, p)[0]; strings.append(s[p + 2:p + 2 + ln].decode('utf-8', 'replace')); p += 3 + ln
                row.append(strings)
            rows.append(row)
        out[table] = rows
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('schema'); ap.add_argument('boot'); ap.add_argument('--dump'); ap.add_argument('--check', action='store_true')
    ap.add_argument('--encoding', default='shift_jis'); ap.add_argument('--names'); ap.add_argument('--lang', default='en')
    o = ap.parse_args(); schema = json.load(open(o.schema, encoding='utf-8')); boot = open(o.boot, 'rb').read()
    offs, rep = walk(boot, schema, o.dump, o.encoding)
    names = read_names(o.names, schema['names']) if o.names else {}
    langs = schema.get('names', {}).get('languages', [])
    if o.dump:
        for r in rep:
            if r['name'] == o.dump:
                for row in r['rows']:
                    loc = names.get(o.dump)
                    if loc is not None and row['index'] < len(loc):
                        row['names'] = {l: loc[row['index']][langs.index(l)] for l in o.lang.split(',')}
                    print(json.dumps(row, ensure_ascii=False))
        return
    if names:
        import unicodedata
        norm = lambda t: unicodedata.normalize('NFKC', t).replace(' ', '').replace('\u3000', '')
        for table, loc in names.items():
            _, rr = walk(boot, schema, table, o.encoding); rows = [x for x in rr if x['name'] == table][0]['rows']
            same = sum(1 for row in rows if row['index'] < len(loc) and norm(loc[row['index']][0][0]) == norm(row.get('name', '')))
            print('%-18s boot %4d  names %4d  Japanese names agree %4d' % (table, len(rows), len(loc), same))
        return
    known = {s['id'] for s in schema['sections']}; bad = 0
    print('%s, %d bytes, sha256 %s' % (o.boot.replace('\\', '/').split('/')[-1], len(boot), hashlib.sha256(boot).hexdigest()))
    for r in rep:
        bad += bool(r['errors'])
        extra = '' if 'count' not in r else ' count %4d consumed %6d tail %5d%s' % (r['count'], r['consumed'], r['tail'], ' delim %s' % r['name_delimiters'] if 'name_delimiters' in r else '')
        print('%2d %-19s %7d B%s %s' % (r['id'], r['name'], r['bytes'], extra, '; '.join(r['errors'])))
    for i in range(len(offs) - 1):
        k = i + schema['toc'].get('first_id', 0)
        if k not in known: print('%2d %-19s %7d B (no loader in schema)' % (k, '-', offs[i + 1] - offs[i]))
    if o.check: sys.exit(bool(bad))


if __name__ == '__main__':
    main()
