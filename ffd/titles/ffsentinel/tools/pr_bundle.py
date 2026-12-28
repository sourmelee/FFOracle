#!/usr/bin/env python3
"""Unity asset bundles (UnityFS) with the standard library: the container of the six Pixel Remasters. Page: docs/games/pr-engine.md.

  python3 -B tools/pr_bundle.py FILE.bundle                 the objects of a bundle, by kind, and the assets it names
  python3 -B tools/pr_bundle.py FILE.bundle --check         every object read to its last byte
  python3 -B tools/pr_bundle.py FILE.bundle --object ID     one object as JSON (long byte strings as their length)

Reads format 6 and 7 of the bundle, blocks that are stored, LZ4 or LZMA, and serialized files of version 17 to 22 that carry their type trees, as all bundles of the
Pixel Remasters do. Blocks are unpacked only when something in them is asked for, so the large picture streams cost nothing until then. Read-only."""
import argparse, collections, json, lzma, struct, sys

# Unity's table of common names: a type tree names a field by its place in this string when the top bit is set.
NAMES = ('AABB|AnimationClip|AnimationCurve|AnimationState|Array|Base|BitField|bitset|bool|char|ColorRGBA|Component|data|deque|double|dynamic_array|FastPropertyName|first|float|Font|GameObject|Generic Mono|'
         'GradientNEW|GUID|GUIStyle|int|list|long long|map|Matrix4x4f|MdFour|MonoBehaviour|MonoScript|m_ByteSize|m_Curve|m_EditorClassIdentifier|m_EditorHideFlags|m_Enabled|m_ExtensionPtr|m_GameObject|m_Index|'
         'm_IsArray|m_IsStatic|m_MetaFlag|m_Name|m_ObjectHideFlags|m_PrefabInternal|m_PrefabParentObject|m_Script|m_StaticEditorFlags|m_Type|m_Version|Object|pair|PPtr<Component>|PPtr<GameObject>|PPtr<Material>|'
         'PPtr<MonoBehaviour>|PPtr<MonoScript>|PPtr<Object>|PPtr<Prefab>|PPtr<Sprite>|PPtr<TextAsset>|PPtr<Texture>|PPtr<Texture2D>|PPtr<Transform>|Prefab|Quaternionf|Rectf|RectInt|RectOffset|second|set|short|size|'
         'SInt16|SInt32|SInt64|SInt8|staticvector|string|TextAsset|TextMesh|Texture|Texture2D|Transform|TypelessData|UInt16|UInt32|UInt64|UInt8|unsigned int|unsigned long long|unsigned short|vector|Vector2f|Vector3f|'
         'Vector4f|m_ScriptingClassIdentifier|Gradient|Type*|int2_storage|int3_storage|BoundsInt|m_CorrespondingSourceObject|m_PrefabInstance|m_PrefabAsset|FileSize|Hash128').split('|')
COMMON = {}
for _n in NAMES: COMMON[sum(len(x) + 1 for x in COMMON.values())] = _n
KINDS = {1: 'GameObject', 4: 'Transform', 21: 'Material', 23: 'MeshRenderer', 28: 'Texture2D', 33: 'MeshFilter', 43: 'Mesh', 48: 'Shader', 49: 'TextAsset', 74: 'AnimationClip', 83: 'AudioClip', 91: 'AnimatorController',
         95: 'Animator', 114: 'MonoBehaviour', 115: 'MonoScript', 128: 'Font', 142: 'AssetBundle', 198: 'ParticleSystem', 199: 'ParticleSystemRenderer', 212: 'SpriteRenderer', 213: 'Sprite', 221: 'AnimatorOverrideController',
         222: 'CanvasRenderer', 224: 'RectTransform', 687078895: 'SpriteAtlas'}
PLAIN = {'SInt8': 'b', 'UInt8': 'B', 'char': 'B', 'bool': '?', 'short': 'h', 'SInt16': 'h', 'UInt16': 'H', 'unsigned short': 'H', 'int': 'i', 'SInt32': 'i', 'UInt32': 'I', 'unsigned int': 'I', 'Type*': 'I', 'long long': 'q', 'SInt64': 'q',
         'UInt64': 'Q', 'unsigned long long': 'Q', 'FileSize': 'Q', 'float': 'f', 'double': 'd'}


def lz4(b, size):
    """One LZ4 block of a known whole size."""
    out = bytearray(); i, end = 0, len(b)
    while i < end:
        token = b[i]; i += 1; n = token >> 4
        if n == 15:
            while b[i] == 255: n += 255; i += 1
            n += b[i]; i += 1
        out += b[i:i + n]; i += n
        if i >= end: break
        back = b[i] | b[i + 1] << 8; i += 2; n = token & 15
        if n == 15:
            while b[i] == 255: n += 255; i += 1
            n += b[i]; i += 1
        n += 4; at = len(out) - back
        if at < 0 or not back: raise ValueError('LZ4: copy from before the start')
        if back >= n: out += out[at:at + n]
        else: piece = bytes(out[at:]); out += (piece * (n // back + 1))[:n]
    if len(out) != size: raise ValueError('LZ4: %d bytes, not %d' % (len(out), size))
    return bytes(out)


def unpack(kind, b, size):
    if kind == 0: return b
    if kind in (2, 3): return lz4(b, size)
    if kind == 1:
        p = b[0]; return lzma.LZMADecompressor(lzma.FORMAT_RAW, filters=[{'id': lzma.FILTER_LZMA1, 'dict_size': struct.unpack_from('<I', b, 1)[0], 'lc': p % 9, 'lp': p // 9 % 5, 'pb': p // 45}]).decompress(b[5:], size)
    raise ValueError('compression %d' % kind)


class Bundle:
    """A bundle: ``assets`` {path as the game names it, in small letters: [object ids]}, ``objects`` {id: kind}, ``read(id)``, ``text(path)``, ``stream(info)``."""
    def __init__(self, source):
        if isinstance(source, (bytes, bytearray)): b = source
        else:
            with open(source, 'rb') as f: b = f.read()
        if b[:8] != b'UnityFS\0': raise ValueError('no UnityFS bundle')
        self.b = b; form, = struct.unpack_from('>I', b, 8); p = b.index(0, 12) + 1; e = b.index(0, p); self.unity = b[p:e].decode(); whole, packed, size, flags = struct.unpack_from('>QIII', b, e + 1); p = e + 21
        if whole != len(b): raise ValueError('the file has %d bytes, its head says %d' % (len(b), whole))
        if form >= 7: p = p + 15 & ~15
        at = len(b) - packed if flags & 0x80 else p; info = unpack(flags & 63, b[at:at + packed], size)
        if not flags & 0x80: p += packed
        n, = struct.unpack_from('>I', info, 16); q = 20; self.blocks = []; start = 0
        for _ in range(n): u, c, f = struct.unpack_from('>IIH', info, q); q += 10; self.blocks.append((start, u, p, c, f & 63)); start += u; p += c
        if p != (at if flags & 0x80 else len(b)): raise ValueError('blocks end at %d of %d' % (p, len(b)))
        n, = struct.unpack_from('>I', info, q); q += 4; self.files = {}
        for _ in range(n): o, s, _f = struct.unpack_from('>QQI', info, q); q += 20; e = info.index(0, q); self.files[info[q:e].decode()] = (o, s); q = e + 1
        if q != len(info): raise ValueError('list of files ends at %d of %d' % (q, len(info)))
        self._cache = collections.OrderedDict(); self.parts = {n: Serialized(self.piece(*w)) for n, w in self.files.items() if not n.endswith(('.resS', '.resource', '.sharedAssets'))}
        self.home = {i: s for s in self.parts.values() for i in s.objects}; self.objects = {i: s.objects[i][0] for i, s in self.home.items()}; self.assets = {}; self.named = {}
        for i, k in self.objects.items():
            if k == 142:
                for path, a in self.read(i)['m_Container']: self.assets.setdefault(path.lower(), []).append(a['asset']['m_PathID']); self.named.setdefault(path.lower(), path)

    def _block(self, k):
        if k in self._cache: self._cache.move_to_end(k); return self._cache[k]
        _s, u, p, c, kind = self.blocks[k]; d = self._cache[k] = unpack(kind, self.b[p:p + c], u)
        if len(self._cache) > 64: self._cache.popitem(False)
        return d

    def piece(self, at, size):
        """Unpacked bytes, whichever blocks they lie in."""
        lo, hi = 0, len(self.blocks)
        while hi - lo > 1:
            m = (lo + hi) // 2
            if self.blocks[m][0] <= at: lo = m
            else: hi = m
        out = []; left = size
        while left: d = self._block(lo); o = at - self.blocks[lo][0]; x = d[o:o + left]; out.append(x); left -= len(x); at += len(x); lo += 1
        return b''.join(out)

    def read(self, i): return self.home[i].read(i)

    def stream(self, info):
        """Bytes that lie beside the objects: ``m_StreamData`` of a picture."""
        o, _s = self.files[info['path'].rsplit('/', 1)[-1]]; return self.piece(o + info['offset'], info['size'])

    def find(self, path, kind): return next((i for i in self.assets.get(path.lower(), ()) if self.objects.get(i) == kind), None)

    def text(self, path):
        i = self.find(path, 49)
        if i is None: raise KeyError(path)
        return self.read(i)['m_Script']

    def picture(self, i):
        """(name, width, height, format, bytes from the lowest row up) of a Texture2D. Smaller copies behind an open picture are checked and left off."""
        t = self.read(i); w, h, form = t['m_Width'], t['m_Height'], t['m_TextureFormat']; data = t['image data'] or (self.stream(t['m_StreamData']) if t['m_StreamData']['size'] else b'')
        if form in (3, 4) and t['m_MipCount'] > 1 and data:
            sizes = [form * max(1, w >> k) * max(1, h >> k) for k in range(t['m_MipCount'])]
            if sum(sizes) != len(data): raise ValueError('%s: %d bytes for %d by %d in %d sizes' % (t['m_Name'], len(data), w, h, len(sizes)))
            data = data[:sizes[0]]
        return t['m_Name'], w, h, form, data


class Node:
    __slots__ = ('type', 'name', 'align', 'kids', 'plain')
    def __init__(self, type_, name, align): self.type, self.name, self.align, self.kids, self.plain = type_, name, align, [], PLAIN.get(type_)


class Serialized:
    """A serialized file inside a bundle: ``objects`` {id: (kind, place, size, type)}."""
    def __init__(self, b):
        self.b = b; head, whole, self.version, data = struct.unpack_from('>4I', b); p = 20; E = self.E = '>' if b[16] else '<'
        if not 17 <= self.version <= 22: raise ValueError('serialized file of version %d' % self.version)
        if self.version >= 22: head, whole, data = struct.unpack_from('>IQQ', b, 20); p = 48
        if whole != len(b): raise ValueError('serialized file of %d bytes, not %d' % (len(b), whole))
        first = p; e = b.index(0, p); self.unity = b[p:e].decode(); self.target, trees = struct.unpack_from(E + 'iB', b, e + 1); p = e + 6; self.types = []
        if not trees: raise ValueError('no type trees')
        n, = struct.unpack_from(E + 'i', b, p); p += 4
        for _ in range(n): kind, root, p = self._type(p, False); self.types.append((kind, root))
        n, = struct.unpack_from(E + 'i', b, p); p += 4; self.objects = {}
        for _ in range(n):
            p = p + 3 & ~3; i, = struct.unpack_from(E + 'q', b, p); p += 8; o, = struct.unpack_from(E + ('q' if self.version >= 22 else 'I'), b, p); p += 8 if self.version >= 22 else 4
            size, t = struct.unpack_from(E + 'Ii', b, p); p += 8; self.objects[i] = (self.types[t][0], data + o, size, t)
        n, = struct.unpack_from(E + 'i', b, p); p += 4
        for _ in range(n): p = (p + 4 + 3 & ~3) + 8                                     # scripts: number of a file, id
        n, = struct.unpack_from(E + 'i', b, p); p += 4; self.outside = []
        for _ in range(n): p = b.index(0, p) + 1 + 20; e = b.index(0, p); self.outside.append(b[p:e].decode()); p = e + 1
        if self.version >= 20:
            n, = struct.unpack_from(E + 'i', b, p); p += 4
            for _ in range(n): _k, _r, p = self._type(p, True)
        p = b.index(0, p) + 1
        if p - first != head: raise ValueError('the head ends at %d, not %d' % (p - first, head))

    def _type(self, p, reference):
        b, E = self.b, self.E; kind, _strip, script = struct.unpack_from(E + 'iBh', b, p); p += 7
        if reference and script >= 0 or not reference and kind == 114: p += 16
        n, size = struct.unpack_from(E + 'ii', b, p + 16); p += 24; w = 32 if self.version >= 19 else 24; words = b[p + n * w:p + n * w + size]; stack = []
        for k in range(n):
            _v, depth, _f, t, name, _s, _i, meta = struct.unpack_from(E + 'HBBIIiII', b, p + k * w); node = Node(self._name(words, t), self._name(words, name), bool(meta & 0x4000)); del stack[depth:]
            if stack: stack[-1].kids.append(node)
            stack.append(node)
            if not depth: root = node
        p += n * w + size
        if self.version >= 21:
            if reference:
                for _ in range(3): p = b.index(0, p) + 1
            else: n, = struct.unpack_from(E + 'i', b, p); p += 4 + 4 * n
        return kind, root, p

    @staticmethod
    def _name(words, at): return COMMON[at & 0x7FFFFFFF] if at >> 31 else words[at:words.index(0, at)].decode()

    def read(self, i):
        """The fields of an object. Fails unless the type tree ends where the object does."""
        _k, at, size, t = self.objects[i]; v, p = self._value(self.types[t][1], at)
        if p - at != size and (p + 3 & ~3) - at != size: raise ValueError('object %d ends at %d of %d' % (i, p - at, size))
        return v

    def _value(self, node, p):
        b, E = self.b, self.E
        if node.plain: v, = struct.unpack_from(E + node.plain, b, p); p += struct.calcsize(node.plain)
        elif node.type == 'string': n, = struct.unpack_from(E + 'i', b, p); v = b[p + 4:p + 4 + n]; p = p + 4 + n + 3 & ~3; v = v if node.name == 'm_Script' else v.decode('utf8', 'surrogateescape')
        elif node.type == 'TypelessData': n, = struct.unpack_from(E + 'i', b, p); v = b[p + 4:p + 4 + n]; p = p + 4 + n + 3 & ~3
        elif node.kids and node.kids[0].type == 'Array':
            a = node.kids[0]; n, = struct.unpack_from(E + 'i', b, p); p += 4; item = a.kids[1]
            if item.plain and not item.align:
                size = struct.calcsize(item.plain) * n; v = b[p:p + n] if item.plain == 'B' else list(struct.unpack_from('%s%d%s' % (E, n, item.plain), b, p)); p += size
            else:
                v = []
                for _ in range(n): x, p = self._value(item, p); v.append(x)
            if a.align: p = p + 3 & ~3
        elif node.type == 'pair': x, p = self._value(node.kids[0], p); y, p = self._value(node.kids[1], p); v = (x, y)
        else:
            v = {}
            for k in node.kids: v[k.name], p = self._value(k, p)
        return v, p + 3 & ~3 if node.align else p


def shown(v):
    if isinstance(v, (bytes, bytearray)): return '%d bytes' % len(v)
    if isinstance(v, dict): return {str(k): shown(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)): return [shown(x) for x in v]
    return v


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('bundle'); a.add_argument('--check', action='store_true'); a.add_argument('--object', type=int); q = a.parse_args()
    B = Bundle(q.bundle)
    if q.object is not None: print(json.dumps(shown(B.read(q.object)), ensure_ascii=False, indent=1)); return 0
    print('Unity', B.unity, '|', ', '.join('%s %d' % (KINDS.get(k, k), n) for k, n in collections.Counter(B.objects.values()).most_common()))
    if q.check:
        for i in B.objects: B.read(i)
        print('PASS every one of %d objects read to its last byte' % len(B.objects)); return 0
    for path, ids in sorted(B.assets.items()): print(B.named[path], ' '.join('%s:%d' % (KINDS.get(B.objects.get(i), B.objects.get(i)), i) for i in ids))
    return 0


if __name__ == '__main__':
    try: sys.exit(main())
    except BrokenPipeError: pass
