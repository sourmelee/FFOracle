#!/usr/bin/env python3
"""What moves on the maps of the six Pixel Remasters: squares that change, colours that run, water, far and near grounds. Page: docs/games/pr-moving.md.

  python3 -B tools/pr_moving.py GAME_FOLDER                       what moves, floor by floor
  python3 -B tools/pr_moving.py GAME_FOLDER 20011 --out DIR [--seconds 2] [--rate 10] [--part X Y W H]    a floor (or a part of it, in squares) as pictures one after the other
  python3 -B tools/pr_moving.py ANDROID_FOLDER --check            the two picture programs written out here beside their text in the Android version
  python3 -B tools/pr_moving.py GAME_FOLDER --older ANALYSIS_FOLDER    FF4 to FF6: what became of the squares that moved on the Super Famicom, and how long a picture stands

A square's pictures and their times stand in the map file, colours that run in a picture beside the sheet, the numbers of the water in the map file and, where it is silent, in the picture program itself.
Standard library only, read-only; keep the output local."""
import argparse, functools, glob, math, os, random, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import pr_bundle, pr_game, pr_media  # noqa: E402

#: what a map file calls a number of the water -> what the picture program calls it (``WaterLayer::.cctor``, read)
WATER = {'scroll_speed_x': '_ScrollSpeedX', 'scroll_speed_y': '_ScrollSpeedY', 'noise_speed': '_FluctuationSpeedScale', 'noise_magnification': '_FluctuationMagnification', 'noise_aspect_ratio': '_FluctuationAspectRatio', 'normal_map_scroll_speed_x': '_NormalSpeedX',
         'normal_map_scroll_speed_y': '_NormalSpeedY', 'normal_map_speed_scale': '_NormalSpeedScaleL', 'highlight_cutoff_threshold': '_HighlightCutoffThreshold', 'highlight_intensity': '_HighlightIntensity', 'reflection_intensity': '_ReflectionIntensity',
         'use_custom_water_color': '_UseCustomWaterColor', 'custom_water_color': '_WaterColor', 'water_blend_ratio': '_WaterBlendRatio', 'base_color_saturation': '_BaseColorSaturation', 'base_color_brightness': '_BaseColorBrightness', 'condensing_pattern_speed': '_CondensingPatternSpeed',
         'condensing_pattern_scale': '_CondensingPatternScale', 'condensing_pattern_intensity': '_CondensingPatternIntensity', 'condensing_pattern_color': '_CondensingPatternColor', 'falling_fluctuation_speed': '_FallFluctuationSpeed', 'falling_fluctuation_height': '_FallFluctuationHeight',
         'falling_speed': '_FallSpeed', 'falling_splash_length': '_FallLength', 'water_offset_x': '_WaterOffsetX', 'water_offset_y': '_WaterOffsetY'}
PICTURES = {'_NoiseTex': 'water_fluctuation_noise', '_NormalSmallTex': 'water_normal_small', '_NormalLargeTex': 'water_normal_large', '_CondensingPatternTex': 'water_condensing_pattern'}
COMMON = 'Assets/GameAssets/Common/Res/Map/Common/%s.png'
SHADER, SEA = 'Last/MapWaterOpaqueTileShader', 'Last/WorldmapFarBgWarterSurfaceShader'
OCEAN = {'ocean_surface_base_color': '_OceanBaseColor', 'ocean_surface_add_color': '_OceanAddColor', 'ocean_whitecap_intensity': '_OceanAlphaIntensity', 'ocean_tidal_speed_bias': '_OceanScrollSpeed', 'ocean_subsolar_point_x': '_SubSolarX', 'ocean_subsolar_point_y': '_SubSolarY',
         'ocean_subsolar_radius': '_SubSolarRadius', 'ocean_river_blend_bias': '_OceanRiverBlendRatio'}
SUN = .5, .5          # the whole of a world is drawn with the glow of the middle of the screen
RESTS = {'_Effect1T', '_Effect2T', '_Effect3A', '_Effect1A', '_Effect2R', '_Effect3R'}


# ------------------------------------------------------------------ the picture programs
def key(p):
    """Which run of colours a dot stands for: 1 to 7 by the parts of its colour that are half, 9 to 15 by those that are full; 0 is none. Asked of dots whose alpha is 0."""
    full = sum(b for x, b in zip(p, (4, 2, 1)) if x > 2 / 3); half = sum(b for x, b in zip(p, (4, 2, 1)) if abs(x - .5) <= 1 / 6); return (8 if full else 0) + full + half


def run(p, tex, u):
    """A dot after the runs of colours: one that is not clear stays. ``u`` the place along the runs, None in a game without them, where it is nothing."""
    if p[3] > 0: return p
    if u is None: return 0.0, 0.0, 0.0, 0.0
    k = key(p); q = tex('_PalAnimTex', u, 1 - (8 * k + 4) / 128); return q[0], q[1], q[2], q[3] * min(1, k)


def along(n, clock):
    """How far the runs of colours have come. Only FF5 and FF6 have pictures of them, and there the program has a speed; FF3's starts in the middle; the older form in FF1, FF2 and FF4 reads the key otherwise and never has a picture to read."""
    return n['_PalAnimSpeed'] * clock if '_PalAnimSpeed' in n else clock + .5 if '_BaseColorSaturation' in n else None


def mix(a, b, t): return tuple(x + (y - x) * t for x, y in zip(a, b))


def water(n, c, tex, uv, wuv, place, clock, size, wsize):
    """What the picture program of a square under water makes of a dot: (r, g, b, alpha), or None. ``uv`` its place in the sheet (``size`` dots), ``wuv`` in the picture of the water squares (``wsize`` dots), ``place`` on the map in dots / 128. A water square is a mask: red the edge that
    stays dry, green water that falls, blue where light shines back, alpha how deep."""
    u = along(n, clock); ground = run(tex('_MainTex', *uv), tex, u)
    if ground[3] < .996078432: return None
    w = run(tex('_WaterTex', *wuv), tex, u); deep = w[3]; T = 3 * clock; fx, fy = place[0] + T * n['_ScrollSpeedX'], place[1] + T * n['_ScrollSpeedY']; big = n['_FluctuationMagnification']; noise = lambda x, y: tex('_NoiseTex', x, y)[0] - .5
    a, b = n['_FluctuationAspectRatio'] * T * n['_FluctuationSpeedScale'] * deep, T * n['_FluctuationSpeedScale'] * deep; ox, oy = noise(fx + a, fy + b) * big / size[0], noise(fx - a, fy - b) * big / size[1]; own = n['_UseCustomWaterColor']; blend = n['_WaterBlendRatio']
    nx, ny = n['_NormalSpeedX'] * T, n['_NormalSpeedY'] * T; px, py = fx + ox, fy + oy; far = tex('_NormalLargeTex', 2 * (px - nx * n['_NormalSpeedScaleL']), 2 * (py - ny * n['_NormalSpeedScaleL'])); shine = tex('_WaterTex', wuv[0] + 1.5 * ox, wuv[1] + max(3 * oy, 0)); shine = max(0.0, (shine if u is None else run(shine, tex, u))[2] - .75)
    bend = big * n['_CondensingPatternSpeed']; pat = tex('_CondensingPatternTex', (ox * bend + fx) * n['_CondensingPatternScale'], (oy * bend + fy) * n['_CondensingPatternScale']); colour = mix(pat[:3], c['_WaterColor'][:3], own)
    lo = [math.floor(uv[k] * size[k] / 16) * 16 for k in (0, 1)]; under = between(tex, '_MainTex', (uv[0] + 3 * ox, uv[1] + oy), size, lo)[:3]; grey = sum(under) / 3; under = tuple((grey + (x - grey) * n.get('_BaseColorSaturation', 1.0)) * n.get('_BaseColorBrightness', 1.0) for x in under)
    out = mix(under, colour, deep * blend); grain = max(noise(fx, fy), 0) * 2; foam = grain * pat[3] * n['_CondensingPatternIntensity']; light = shine * n['_ReflectionIntensity'] * far[1] * 3.2; out = tuple(x + foam * q + light for x, q in zip(out, c['_CondensingPatternColor']))
    w2 = run(between(tex, '_WaterTex', (wuv[0], wuv[1] + 3 * oy), wsize, None), tex, u); s = [sum(v) for v in zip(tex('_NormalLargeTex', (px + nx + .5) / 2, (py + ny + .5) / 2), far, tex('_NormalSmallTex', 8 * (px + nx), 8 * (py + ny)))]
    light = min(1.0, max(0.0, .192450091 * sum(s[:3]) - n['_HighlightCutoffThreshold'])) * w2[2] * n['_HighlightIntensity']; out = tuple(x + light for x in out); dry = (1 - w2[0]) * (0 if w[0] > 0 else 1) * (1 if deep > 0 else 0) * (c['_WaterColor'][3] if '_WaterOffsetX' in n else 1)          # the last in FF6 alone
    if w[1]:                                                                          # water that falls
        f = T * n['_FallFluctuationSpeed']; y = uv[1] + 2 * noise(32 * fx, 32 * (fy + f)) * n['_FallFluctuationHeight'] / size[1]; y = min((lo[1] + 15) / size[1], max(lo[1] / size[1], y)); q = tex('_NoiseTex', 8 * (fx + 2 * noise(fx + f, fy) / size[0]), 8 * (T * n['_FallSpeed'] + fy * n['_FallLength']))[:3]
        p, m = tex('_CondensingPatternTex', uv[0], y), tex('_MainTex', uv[0], y)[:3]; p = mix((*p[:3], grain * p[3] * n['_CondensingPatternIntensity']), c['_WaterColor'], own); k = (blend + own * (blend * c['_WaterColor'][3] - blend)) * p[3]; e = [max(x - .6, 0) for x in q]; base = mix(m, p[:3], k)
        plain = tuple(x + min(z, 1) * 2 for x, z in zip(mix(base, p[:3], .2), e)); tinted = tuple(max(8 * k * e[0] * g + z - .6, 0) + x for x, z, g in zip(base, q, c['_CondensingPatternColor'])); out = mix(out, mix(plain, tinted, own), w[1])
    return (*mix(ground[:3], out, dry), ground[3])


def sea(n, c, tex, place, clock, screen=(.5, .5)):
    """What the picture program of a world's sea makes of a place (dots, y upward): (r, g, b, 1). It lies behind the squares, whose clear dots show it. The glow of the sun belongs to the screen: ``screen`` is where on it the place is (0 to 1).
    The program's three acts (ripples, whirlpool, ring), which scripts start, are left at rest."""
    x, y = place; a, b, w = (tex('_MainTex', (x - 8) / 4096, (y + 8) / 4096)[k] for k in (0, 1, 3)); tide = 16 * math.sin(n['_OceanScrollSpeed'] * clock); u, v = (x + tide) / 128, (y + tide) / 128; d = n['_WaveDirection']
    wave = .5 + .5 * math.sin((clock * n['_WaveSpeed'] + (x - 8) / 4096 * math.cos(d) + (y + 8) / 4096 * math.sin(d)) / n['_WaveLength']); sun = 1 - ((screen[0] - n['_SubSolarX']) ** 2 + (screen[1] - n['_SubSolarY']) ** 2) / n['_SubSolarRadius']; wave = wave * (1.25 - 1.25 * w) + sun
    q = (tex('_NoiseTex', clock * n['_OceanDisplacementSpeed'] + u, clock * n['_OceanDisplacementSpeed'] + v)[0] - .5) / n['_OceanDisplacementScaleFactor']; q = tex('_OceanTex', u - q * n['_OceanHorizontalDisplacementScale'], v - q * n['_OceanVerticalDisplacementScale']); one = lambda z: min(1.0, max(0.0, z))
    salt = [one(wave * z * q[3] * n['_OceanAlphaIntensity'] + base + wave * more * n['_OceanBaseIntensity']) for z, base, more in zip(q[:3], c['_OceanBaseColor'], c['_OceanAddColor'])]; u, v, t = x / 128, y / 128, clock / 20
    foam = max(0.0, tex('_NoiseTex', (u - 2 * t) / 4, (v + 2 * t) / 4)[0] * tex('_NoiseTex', 2 * (u + t / 4), 2 * (v - t / 4))[0] - .25) * 4; grey = sum(tex('_FreshTex', u, v)[:3]) / 3; foam = (foam * (grey * foam - grey / 2) + grey / 2) * n['_FreshAlphaIntensity'] * 4 * sun
    fresh = [one(foam + base / 2 + 4 * sun * more * n['_FreshBaseIntensity']) for base, more in zip(c['_FreshBaseColor'][:3], c['_FreshAddColor'])]; k = (b + (a - b) * n.get('_WaterControllerChannel', 0)) * n['_OceanRiverBlendRatio']; return (*mix(salt, fresh, k), 1.0)


def between(tex, name, at, size, lo):
    """A dot between four, each no farther than the edge of its square of 16 dots (``lo`` its first dot)."""
    x, y = at
    if lo is not None: x, y = (min((l + 15) / s, max(l / s, v)) for v, l, s in zip(at, lo, size))
    x, y = x * size[0], y * size[1]; i, j = math.floor(x + .5), math.floor(y + .5); out = [0.0] * 4
    for a in (i - .5, i + .5):
        for b in (j - .5, j + .5):
            u, v = a / size[0], b / size[1]
            if lo is not None: u, v = (min((l + 15) / s, max(l / s, q)) for q, l, s in zip((u, v), lo, size))
            k = abs(x - (2 * i - a)) * abs(y - (2 * j - b))
            for z, p in enumerate(tex(name, u, v)): out[z] += k * p
    return tuple(out)


# ------------------------------------------------------------------ a floor
class Look:
    """A picture asked at places (u, v), v from its lowest row up, as numbers from 0 to 1: between four dots or not, going on at its edges or not, as its own file says. ``rows`` may be given instead, the lowest first."""
    def __init__(self, G=None, path=None, rows=None, smooth=False, wrap=True):
        if path: b = G.home(path); i = b.find(path, 28); _n, w, h, form, data = b.picture(i); s = b.read(i)['m_TextureSettings']; rows, smooth, wrap = pr_media.lines(w, h, form, data)[::-1], s['m_FilterMode'] > 0, s['m_WrapU'] == 0
        self.rows, self.smooth, self.wrap, self.width, self.height, self.kept = rows, smooth, wrap, len(rows[0]) // 4, len(rows), {}

    def dot(self, x, y):
        k = (x, y); p = self.kept.get(k)
        if p is None:
            if self.wrap: x, y = x % self.width, y % self.height
            else: x, y = min(self.width - 1, max(0, x)), min(self.height - 1, max(0, y))
            p = self.kept[k] = tuple(v / 255 for v in self.rows[y][4 * x:4 * x + 4])
        return p

    def __call__(self, u, v):
        x, y = u * self.width, v * self.height
        if not self.smooth: return self.dot(math.floor(x), math.floor(y))
        x, y = x - .5, y - .5; i, j = math.floor(x), math.floor(y); x -= i; y -= j; a, b, c, d = self.dot(i, j), self.dot(i + 1, j), self.dot(i, j + 1), self.dot(i + 1, j + 1); p, q, r, s = (1 - x) * (1 - y), x * (1 - y), (1 - x) * y, x * y; return tuple(p * k + q * l + r * m + s * n for k, l, m, n in zip(a, b, c, d))


def colour(word): v = int(word[1:], 16); return (v >> 16 & 255) / 255, (v >> 8 & 255) / 255, (v & 255) / 255, (v >> 24) / 255 if len(word) == 9 else 1.0
def bytes4(p): return bytes(min(255, max(0, round(255 * x))) for x in p)


class Ground:
    """A far or a near ground: a picture that stands with the screen or passes slower than the floor, and may run by itself. ``MapMultipleScroll``: its place on the screen, the parts at its edges and the one between that repeats, its speeds in dots a second."""
    def __init__(self, G, package, name, image, own):
        self.name, self.own = name, own
        self.path = found(G, package, image, own.get('tex_asset_group')); self.sea = 'WarterSurface' in str(own.get('opaque_shader')); self.near = name.startswith('Near'); self.rank = int(name[-1]) if name[-1].isdigit() else 1
        self.mix = {1: 'add', 2: 'multiply'}.get(own.get('blend_type'), 'over'); self.group = own.get('tex_asset_group'); self.extra = [found(G, package, x, self.group) for x in str(own.get('textures') or '').split(',') if x]; self.off = own.get('active') is False

    def number(self, key, still=0): v = self.own.get(key); return still if v is None else v

    def runs(self): return bool(self.sea or self.number('auto_scroll') and (self.number('h_speed') or self.number('v_speed')))

    def line(self, axis, screen, corner, clock):
        """Along one axis: a function from a dot of the floor to the dot of the picture, or None. ``corner`` is where on the floor the screen's upper left lies."""
        h = axis == 'h'; a, c, b = (self.number(k) for k in (('h_left_width', 'h_center_width', 'h_right_width') if h else ('v_top_height', 'v_center_height', 'v_bottom_height'))); size = self.number('width' if h else 'height'); off = self.number('offsetx' if h else 'offsety'); manual = self.number(axis + '_manual_scroll')
        run = clock * self.number(axis + '_speed') if self.number('auto_scroll') else 0; run = -run if h else run; pivot = self.number('pivot_type') % 9
        if manual: k = self.number(axis + '_manual_speed_scale'); start = k * corner - off - corner
        else: start = -((screen - size) * ((pivot % 3) / 2 if h else (pivot // 3) / 2) + off) - corner
        def at(d):
            x = d + start + (run if h else -run)
            if manual: return a + math.floor(x - a) % c if c else None
            y = d + start
            if y < 0: return a + y if y >= -a else None
            if y >= size: return a + c + y - size if y < size + b else None
            return a + math.floor(x) % c if c else None
        return at


def found(G, package, image, group):
    """The path of a ground's picture: beside the map, or in the folder that the map names."""
    if not image: return None
    p = G.beside(package, image)
    if G.has(p): return p
    name = '/' + os.path.basename(image).lower(); every = [q for q in G.under('Assets/GameAssets/Serial/Res/Map/Map_') if q.lower().endswith(name)]; return next((q for q in every if group and '/%s/' % str(group).lower() in q.lower()), every[0] if every else None)


SCREEN = 398, 224          # dots of the floor on a wide screen, 16 to 9
WATERS = {'BottomLayer': 'bottom_', 'GroundLayer': 'ground_', 'UpperLayer': 'upper_'}


class Moving:
    """A floor whose pictures can be asked at any time. ``middle`` is where the camera stands (dots; else over the middle)."""
    def __init__(self, G, package, floor=None, middle=None, water=None):
        self.G, self.package = G, package; F = self.F = G.floor(package, floor); self.S = pr_media.Sheet(G, package, F.sheets); self.size = F.tile; self.tall, self.wide = F.height * F.tile, F.width * F.tile; self.layers = [l for l in F.layers if l.name.startswith('TileGroup/') and l.name.split('/')[1] in ('BottomLayer', 'GroundLayer', 'UpperLayer', 'CeilLayer')]
        spec = next(m for m in G.package(package)['map'] if m['name'] == F.name); tree = G.data('%s%s/%s.json' % (pr_game.MAPS, package, spec['tilemap'])); own = lambda l: {x['name']: x['value'] for x in l.get('properties') or ()}
        self.grounds = [Ground(G, package, l['name'], l.get('image'), {**own(l), 'offsetx': l.get('offsetx', 0), 'offsety': l.get('offsety', 0)}) for l in tree['layers'] if l['type'] == 'imagelayer' and l.get('image')]; self.grounds = [g for g in self.grounds if g.path and not g.off]
        self.far = sorted((g for g in self.grounds if not g.near), key=lambda g: -g.rank); self.near = sorted((g for g in self.grounds if g.near), key=lambda g: g.rank); top = {l['name']: l for l in tree['layers']}; self.back = colour(own(top.get('TileGroup', {})).get('backdrop', '#ff000000'))
        self.shows = {}                                                                 # square -> [(until, square)], thousandths of a second
        for s in F.sheets:
            for q in s.get('tiles', ()):
                a = q.get('animation')
                if a and len({x['tileid'] for x in a}) > 1: self.shows[s['firstgid'] + q['id']] = [(x['duration'], s['firstgid'] + x['tileid']) for x in a]
        self.regions = {}                                                              # places that wait for a script to move them: turned round or not
        for o in F.objects:
            if 'reverse' in o.values and o.values.get('object_type') == 1:
                for y in range(int(o.y // 16), int((o.y + max(o.height, 1) - 1) // 16) + 1):
                    for x in range(int(o.x // 16), int((o.x + max(o.width, 1) - 1) // 16) + 1): self.regions[(None if o.values.get('all_layers', True) else o.layer.replace('Object', 'Layer'), x, y)] = bool(o.values['reverse'])
        cx, cy = middle or (self.wide / 2, self.tall / 2); keep = lambda c, s, w: (w - s) / 2 if w <= s else min(w - s, max(0, c - s / 2)); self.corner = [math.floor(keep(cx, SCREEN[0], self.wide)), math.floor(keep(cy, SCREEN[1], self.tall))]
        self.looks, self.runs_at = {}, {}; self.pal = [self._runs(s[0]) for s in self.S.sets]; self.speed = {l.name: own(next((x for x in top.get('TileGroup', {}).get('layers', ()) if x['name'] == l.name.split('/')[1]), {})).get('pal_anim_speed', 1.0) for l in self.layers}
        self.water = {}; group = top.get('WaterGroup')
        if group:
            n, c = water or starts(G); base = {**own(tree), **own(group)}
            for l in group.get('layers', ()):
                name = l['name'].replace('Water', 'Layer')
                if l['type'] != 'tilelayer' or not any(l['data']): continue
                mine = {**base, **{k[len(WATERS[name]):]: v for k, v in base.items() if k.startswith(WATERS[name])}, **own(l)}; nn, cc = dict(n), dict(c)
                for k, v in mine.items():
                    if k in WATER: (cc if WATER[k] in cc else nn)[WATER[k]] = colour(v) if WATER[k] in cc else float(v)
                nn['_PalAnimSpeed'] = self.speed.get('TileGroup/' + name, 1.0) if '_PalAnimSpeed' in n else None; nn = {k: v for k, v in nn.items() if v is not None}; self.water['TileGroup/' + name] = (l['data'], nn, cc)
        self.seas = {}
        for g in self.grounds:
            if g.sea:
                n, c = starts(G, SEA); n, c = dict(n), dict(c)
                for k, v in g.own.items():
                    if k in OCEAN: (c if OCEAN[k] in c else n)[OCEAN[k]] = colour(v) if OCEAN[k] in c else float(v)
                self.seas[g.name] = (n, c, {'_MainTex': self.look(g.path), **{t: self.look(p) for t, p in zip(('_OceanTex', '_FreshTex', '_NoiseTex'), g.extra)}})

    def look(self, path):
        if path not in self.looks: self.looks[path] = Look(self.G, path)
        return self.looks[path]

    def _runs(self, sheet):
        path = self.G.beside(self.package, sheet['image']); path = path[:-4] + '_pal_anim.png'; p = self.look(path) if self.G.has(path) else None
        if p: p.wrap = True                                                            # its file says otherwise, ``PaletteAnimation::Setup`` sets it
        return p

    def of(self, square, clock, at=(0, 0), layer=''):
        """The square that stands in a place now. One in a region that a script plays waits in its own picture, and so do the doors and chests that change within a thousandth."""
        n = square & 0x1FFFFFFF; a = self.shows.get(n)
        if not a: return square
        turned = self.regions.get((None, *at), self.regions.get((layer, *at)))
        if turned is not None: return square & ~0x1FFFFFFF | (a[-1][1] if turned else n)
        if a[0][0] <= 10: return square
        t = clock * 1000 % sum(d for d, _g in a)
        for d, g in a:
            t -= d
            if t <= 0: return square & ~0x1FFFFFFF | g
        return square & ~0x1FFFFFFF | n

    def coloured(self, square):
        """The picture of the runs of colours that a square needs, or None."""
        n = square & 0x1FFFFFFF; pal = next(p for p, s in zip(self.pal, self.S.sets) if s[0]['firstgid'] <= n)
        if pal and n not in self.runs_at: self.runs_at[n] = any(r[i + 3] == 0 and key([v / 255 for v in r[i:i + 3]]) for r in self.S.square(n) for i in range(0, len(r), 4))
        return pal if pal and self.runs_at[n] else None

    def dots(self, square, clock, speed):
        """The 16 rows of a square, colours that run put in."""
        rows = self.S.square(square); pal = self.coloured(square)
        if not pal: return rows
        out = []; tex = lambda _n, u, v: pal(u, v)
        for r in rows:
            b = bytearray(r)
            for i in range(0, len(r), 4):
                if r[i + 3] == 0: q = bytes4(run([v / 255 for v in r[i:i + 4]], tex, speed * clock)); b[i:i + 4] = q if q[3] >= 254 else b'\0\0\0\0'
            out.append(bytes(b))
        return out

    def moves(self):
        """{what: how many squares or grounds} that move on this floor without a script."""
        out = {}; add = lambda k, n=1: out.__setitem__(k, out.get(k, 0) + n)
        for l in self.layers:
            for i, g in enumerate(l.squares):
                if not g: continue
                n = g & 0x1FFFFFFF; at = i % self.F.width, i // self.F.width
                if n in self.shows:
                    if (None, *at) in self.regions or (l.name.split('/')[1], *at) in self.regions: add('wait for a script')
                    elif self.shows[n][0][0] <= 10: add('change within a thousandth')
                    else: add('squares that change')
                add('squares with colours that run', any(self.coloured(f) for f in [g] + [f for _d, f in self.shows.get(n, ())]))
        for d, _n, _c in self.water.values(): add('squares of water', sum(1 for g in d if g)); add('squares with colours that run', sum(1 for g in d if g and self.coloured(g)))
        for g in self.grounds: add('sea of a world' if g.sea else 'grounds that run' if g.runs() else 'grounds that stand')
        return {k: v for k, v in out.items() if v}

    def round(self):
        """Seconds after which the changing squares start again (up to a minute), or None where only water, seas, colours or grounds move."""
        used = {g & 0x1FFFFFFF for l in self.layers for i, g in enumerate(l.squares) if g and (None, i % self.F.width, i // self.F.width) not in self.regions}; t = {sum(d for d, _g in self.shows[g]) for g in used if g in self.shows and self.shows[g][0][0] > 10}
        return min(60.0, math.lcm(*t) / 1000) if t else None

    def picture(self, clock=0.0, part=None):
        """A Picture of the floor, or of a part of it (x, y, width, height in squares), at a time in seconds."""
        px, py, pw, ph = part or (0, 0, self.F.width, self.F.height); z = self.size; rows = [bytearray(bytes4(self.back) * (pw * z)) for _ in range(ph * z)]; screen = lambda d, k: (d - self.corner[k]) / SCREEN[k]
        def lay(g):
            if g.sea:
                n, c, tex = self.seas[g.name]; look = lambda name, u, v: tex[name](u, v)
                hidden = lambda x, y: any(self._full(l, x // z, y // z, clock) for l in self.layers)
                for y in range(ph * z):
                    for x in range(pw * z):
                        dx, dy = px * z + x, py * z + y
                        if (x % z == 0): skip = hidden(dx, dy)
                        if not skip: rows[y][4 * x:4 * x + 4] = bytes4(sea(n, c, look, (dx + 8, self.tall - dy - 8), clock, SUN))
                return
            look = self.look(g.path); fx, fy = g.line('h', SCREEN[0], self.corner[0], clock), g.line('v', SCREEN[1], self.corner[1], clock); xs = [fx(px * z + x) for x in range(pw * z)]
            for y in range(ph * z):
                v = fy(py * z + y)
                if v is None or not 0 <= v < look.height: continue
                src = look.rows[look.height - 1 - int(v)]; r = rows[y]
                for x, u in enumerate(xs):
                    if u is None or not 0 <= u < look.width: continue
                    p = src[4 * int(u):4 * int(u) + 4]; a = p[3] / 255
                    if a: q = r[4 * x:4 * x + 3]; r[4 * x:4 * x + 3] = bytes(min(255, round(w * a + (e if g.mix == 'add' else e * (1 - a)))) if g.mix != 'multiply' else round(e * (1 - a + a * w / 255)) for w, e in zip(p, q))
        for g in self.far: lay(g)
        for cy in range(py, py + ph):
            for cx in range(px, px + pw):
                i = cy * self.F.width + cx
                for l in self.layers:
                    g = l.squares[i]
                    if not g: continue
                    s = self.dots(self.of(g, clock, (cx, cy), l.name.split('/')[1]), clock, self.speed[l.name]); w = self.water.get(l.name)
                    if w and w[0][i]: s = self.wet(s, self.of(g, clock, (cx, cy), l.name.split('/')[1]), w, cx, cy, clock)
                    x = 4 * z * (cx - px)
                    for k in range(z): r = rows[(cy - py) * z + k]; r[x:x + 4 * z] = pr_media.over(bytes(r[x:x + 4 * z]), s[k], l.opacity)
        for g in self.near: lay(g)
        return pr_media.Picture([bytes(r) for r in rows])

    def _full(self, l, x, y, clock):
        """Whether a square hides what lies behind it."""
        if not (0 <= x < self.F.width and 0 <= y < self.F.height): return False
        g = l.squares[y * self.F.width + x]
        if not g: return False
        k = ('full', g)
        if k not in self.runs_at: self.runs_at[k] = l.opacity == 1 and all(min(r[3::4]) == 255 for r in self.S.square(g))
        return self.runs_at[k]

    def wet(self, rows, square, water_, cx, cy, clock):
        """A square under water: the program asks the sheet of the squares and the picture of all water squares by places, so both are stood in for by looks of the same shape."""
        data, n, c = water_; z = self.size; W, H = self.F.width, self.F.height; s = next(s for s in self.S.sets if s[0]['firstgid'] <= square & 0x1FFFFFFF); pal = next((p for p, q in zip(self.pal, self.S.sets) if q is s), None); common = {k: self.look(COMMON % v) for k, v in PICTURES.items()}; own = rows; S = self.S
        def tex(name, u, v):
            if name == '_MainTex': x, y = math.floor(u * z), math.floor(v * z); r = own[min(z - 1, max(0, y))]; x = min(z - 1, max(0, x)); return tuple(w / 255 for w in r[4 * x:4 * x + 4])
            if name == '_WaterTex':
                x, y = math.floor(u * W * z), H * z - 1 - math.floor(v * H * z); x, y = min(W * z - 1, max(0, x)), min(H * z - 1, max(0, y)); g = data[y // z * W + x // z]
                if not g: return 0.0, 0.0, 0.0, 0.0
                r = S.square(g)[y % z]; x %= z; return tuple(w / 255 for w in r[4 * x:4 * x + 4])
            if name == '_PalAnimTex': return pal(u, v) if pal else (0.0, 0.0, 0.0, 0.0)
            return common[name](u, v)
        out = []; sheet = len(s[1][0]) // 4, len(s[1]); row, col = divmod((square & 0x1FFFFFFF) - s[0]['firstgid'], s[2]); gx, gy = col * z, row * z
        look = lambda name, u, v: tex(name, (u * sheet[0] - gx) / z, (v * sheet[1] - gy) / z) if name == '_MainTex' else tex(name, u, v)          # the sheet's own size decides how far the water shifts
        for y in range(z):
            b = bytearray(rows[y])
            for x in range(z):
                if b[4 * x + 3] < 254: continue
                dx, dy = cx * z + x + .5, H * z - (cy * z + y + .5); q = water(n, c, look, ((gx + x + .5) / sheet[0], (gy + y + .5) / sheet[1]), (dx / (W * z) + n.get('_WaterOffsetX', 0), dy / (H * z) + n.get('_WaterOffsetY', 0)), (dx / 128, dy / 128), clock, sheet, (W * z, H * z))
                if q: b[4 * x:4 * x + 4] = bytes4(q)
            out.append(bytes(b))
        return out


def check(folder, tries=300, seed=1):
    """(dots, dots that differ, largest difference) of ``water`` beside its text."""
    import pr_shader
    r = random.Random(seed); S = pr_shader.shaders(folder)[SHADER]; go = pr_shader.machine(next(t for k, t in pr_shader.variants(S) if not k).replace('0.142857149', '0.142857')); d, c0 = defaults(S); dots = bad = 0; worst = 0.0          # (their seventh is a hair too large for sums as fine as ours)
    sizes = {'_MainTex': (256, 512), '_WaterTex': (640, 480)}
    def look(name, u, v):
        if name == '_PalAnimTex' and '_BaseColorSaturation' not in d: return 0.0, 0.0, 0.0, 0.0
        if name not in sizes and name != '_PalAnimTex': a = math.sin(12.9898 * u + 7.233 * v + len(name)); return tuple(abs(math.sin(a * k)) for k in (1.3, 2.1, 3.7, 4.9))
        w, h = sizes.get(name, (1, 128)); q = math.sin(math.floor(w * u) * 12.9898 + math.floor(h * v) * 78.233 + len(name)) * 43758.5453; q -= math.floor(q); p = [abs(math.sin(q * k * 99)) for k in (1.3, 2.1, 3.7, 4.9)]
        if name in sizes and q < .4: p = [(0, .5, 1)[int(3 * x) % 3] for x in p[:3]] + [0.0]
        elif name == '_MainTex': p[3] = 1.0
        elif name == '_WaterTex': p[0] = 0.0 if q < .9 else p[0]; p[1] = 0.0 if q < .75 else p[1]
        return tuple(p)
    for _ in range(tries):
        n = {k: v if k == '_NormalSpeedScaleL' else v * r.uniform(.3, 2) for k, v in d.items()}; n.update(_UseCustomWaterColor=float(r.randint(0, 1)), _ScrollSpeedX=r.uniform(-.1, .1), _ScrollSpeedY=r.uniform(-.1, .1), _HighlightCutoffThreshold=r.uniform(0, 1), _WaterBlendRatio=r.uniform(0, 1), _CondensingPatternIntensity=r.uniform(0, 3))
        c = {k: tuple(r.random() for _ in range(4)) for k in ('_WaterColor', '_CondensingPatternColor')}; uv, wuv, place, clock, size, wsize = (r.random(), r.random()), (r.random(), r.random()), (r.uniform(0, 5), r.uniform(0, 5)), r.uniform(0, 9), sizes['_MainTex'], sizes['_WaterTex']
        a = go(n, c, look, uv, (1, 1, 1, 1), clock, {'vs_TEXCOORD2': wuv, 'vs_TEXCOORD1': place, '_MainTex_TexelSize': (1 / size[0], 1 / size[1], *size), '_WaterTex_TexelSize': (1 / wsize[0], 1 / wsize[1], *wsize)}); b = water(n, c, look, uv, wuv, place, clock, size, wsize); dots += 1
        if (a is None) != (b is None): bad += 1; continue
        if a is not None: d_ = max(abs(x - y) for x, y in zip(a, b)); worst = max(worst, d_); bad += not d_ < 2e-3
    return dots, bad, worst


def check_sea(folder, tries=300, seed=1):
    """The same of ``sea``."""
    import pr_shader
    r = random.Random(seed); S = pr_shader.shaders(folder)[SEA]; go = pr_shader.machine(next(t for k, t in pr_shader.variants(S) if not k).replace('vec4 hlslcc_FragCoord = vec4(gl_FragCoord.xyz, 1.0/gl_FragCoord.w);', '').replace('hlslcc_FragCoord', 'vs_FragCoord')); d, _c = defaults(S); bad = 0; worst = 0.0
    def look(name, u, v): a = math.sin(12.9898 * u + 7.233 * v + len(name)); return tuple(1.0 if name == '_ExtraTex2' else abs(math.sin(a * k)) for k in (1.3, 2.1, 3.7, 4.9))
    for _ in range(tries):
        n = {k: v if k in RESTS else v * r.uniform(.5, 1.5) for k, v in d.items()}; c = {k: tuple(r.random() for _ in range(4)) for k in ('_OceanBaseColor', '_OceanAddColor', '_FreshBaseColor', '_FreshAddColor')}; x, y, clock, at = r.uniform(0, 4096), r.uniform(0, 4096), r.uniform(0, 60), (r.random(), r.random())
        if '_WaterControllerChannel' in n: n['_WaterControllerChannel'] = float(r.randint(0, 1))
        tide = 16 * math.sin(n['_OceanScrollSpeed'] * clock); more = {'vs_TEXCOORD1': ((x + tide) / 128, (y + tide) / 128), 'vs_TEXCOORD2': (x / 128, y / 128), 'vs_TEXCOORD3': (.1, .2), 'vs_TEXCOORD4': (.3, .4), 'vs_TEXCOORD5': (.5, .6), 'vs_FragCoord': (at[0] * 640, at[1] * 480, 0, 1), '_ScreenParams': (640, 480, 1, 1)}
        a = go(n, c, look, ((x - 8) / 4096, (y + 8) / 4096), (1, 1, 1, 1), clock, more); b = sea(n, c, look, (x, y), clock, at); d_ = max(abs(p - q) for p, q in zip(a[:3], b)); worst = max(worst, d_); bad += not d_ < 2e-3
    return tries, bad, worst


def defaults(shader):
    """({number: value}, {colour: value}) that a picture program starts with."""
    n, c = {}, {}
    for p in shader['m_ParsedForm']['m_PropInfo']['m_Props']:
        if p['m_Type'] in (2, 3): n[p['m_Name']] = p['m_DefValue[0]']
        elif p['m_Type'] == 0: c[p['m_Name']] = tuple(p['m_DefValue[%d]' % i] for i in range(4))
    return n, c


@functools.lru_cache(None)
def starts(G, name=SHADER):
    """What a picture program starts with, out of the game's own file of programs."""
    import pr_shader
    return defaults(pr_shader.shaders(G.folder)[name])


# ------------------------------------------------------------------ beside the Super Famicom
def old_steps(n, path):
    """For a map of the first FF4, FF5 or FF6: a function from (layer, square) to the set of thousandths of a second that its moving parts keep a picture (0 where the file does not say)."""
    if n == 6:
        import ff6_snes_media; r = ff6_snes_media.Media(path)
        def of(m):
            h = r.map_info(m); at = r.at(0x9134) + r.moved + r.u(r.at(0x910A) + r.moved + 2 * h['tile_animation']); speed = [r.u(at + 10 * b) for b in range(16)]; many = [len({r.u(at + 10 * b + 2 + 2 * z) for z in range(4)}) > 1 for b in range(16)]; form = [r.tileset(h['tilesets'][q]) for q in (0, 1)]
            return lambda q, t: {round(2048 / speed[b] * 1000 / 60) for c in form[q][t] for b in [((c & 0x3FF) - 0x280) // 4] if 0 <= b < 16 and many[b] and speed[b] > 1}
    elif n == 5:
        import ff5_snes_media as F; r = F.Media(path)
        def of(m):
            h = r.header(m); k = h[8] & 63; w = [int.from_bytes(b, 'little') for b in zip(*[iter(F.lzss(r.b, 0xF0000 + r.u(0xF0000 + 2 * k))[0])] * 2)]; kind = r.b[0x9D9B + 36 * k:][:12]
            return lambda q, t: set() if h[4] & 0x80 else {round(16 / ((kind[b] >> 2 & 7) + 1) * 1000 / 60) for z in range(4) for b in [((w[t + 256 * z] & 0x3FF) - 0x2E0) // 4] if 0 <= b < 8}
    else:
        import ff4_snes_media; r = ff4_snes_media.Media(path)
        def of(m):
            k = r.map_info(m); k = k.get('tileset', k.get('graphics')); form, a = r.tileset(k), r.moving(k); many = [len({str(a[16 * (t // 4) + 4 * z + t % 4]) for z in range(4)}) > 1 for t in range(16)]
            return lambda q, t: {0 for c in form[t & 127] if 0 <= (c & 0x3FF) - 0x120 < 16 and many[(c & 0x3FF) - 0x120]}
    return of


def beside(G, older):
    """(what became of the squares that moved in the first version, {old step: {new step: squares}}), over all floors with a partner."""
    import collections, pr_concord as C
    n = G.number; path = os.path.join(older, C.FIRST[n]); maps = C.OLD[n](path).maps(); of = old_steps(n, path); where = C.where(G); now, steps = collections.Counter(), collections.defaultdict(collections.Counter)
    for k, (m, dx, dy, _grade) in C.book()['games'][str(n)]['maps']['floors'].items():
        f = 'Map_' + k
        if f not in where or m not in maps: continue
        v = Moving(G, where[f], f); layers, speed = maps[m][0], of(m)
        for i in range(v.F.width * v.F.height):
            x, y = i % v.F.width, i // v.F.width; old = set().union(*(speed(q, l[y - dy][x - dx]) for q, l in enumerate(layers) if 0 <= y - dy < len(l) and 0 <= x - dx < len(l[0]))); here = [g & 0x1FFFFFFF for l in v.layers for g in [l.squares[i]] if g]
            if not old or not here: continue
            new = {round(sum(d for d, _g in v.shows[g]) / len(v.shows[g])) for g in here if g in v.shows and v.shows[g][0][0] > 10 and (None, x, y) not in v.regions}; now['under water' if any(w[0][i] for w in v.water.values()) else 'changes its picture' if new else 'stands still'] += 1
            for a in old: steps[a].update(new)
    return now, steps


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('game'); ap.add_argument('floor', nargs='?'); ap.add_argument('--out'); ap.add_argument('--seconds', type=float, default=2.0); ap.add_argument('--rate', type=float, default=10.0)
    ap.add_argument('--part', type=int, nargs=4, metavar=('X', 'Y', 'W', 'H')); ap.add_argument('--check', action='store_true'); ap.add_argument('--tries', type=int, default=300); ap.add_argument('--older', metavar='ANALYSIS_FOLDER'); a = ap.parse_args()
    if a.check:
        for name, go in (('squares under water', check), ("a world's sea", check_sea)): n, bad, worst = go(a.game, a.tries); print('%s: %d dots, %d differ (the largest difference %.2g)' % (name, n, bad, worst))
        return
    G = pr_game.Game(a.game); total = {}; count = 0
    if a.older:
        now, steps = beside(G, a.older); print('squares that moved in the first version: %d; now %s' % (sum(now.values()), ', '.join('%s %d' % x for x in now.most_common())))
        for k in sorted(steps, reverse=True): print('  %s -> %s' % ('%d thousandths a picture' % k if k else 'a picture', ', '.join('%d (%d squares)' % x for x in steps[k].most_common(5))))
        return
    for package in G.maps:
        for f in G.floors(package):
            if a.floor and a.floor.lower().replace('map_', '') != f.lower().replace('map_', ''): continue
            m = Moving(G, package, f); w = m.moves(); count += 1
            for k in w: total[k] = total.get(k, 0) + 1
            if a.floor or w: print('%-14s %s' % (f, ', '.join('%s %d' % x for x in w.items()) or 'nothing moves'))
            if a.floor and a.out:
                os.makedirs(a.out, exist_ok=True); z = m.round(); print('its changing squares start again after %s' % ('%g s' % z if z else 'no time: nothing changes by the clock'))
                for k in range(max(1, round(a.seconds * a.rate))): open(os.path.join(a.out, '%s_%03d.png' % (f, k)), 'wb').write(m.picture(k / a.rate, tuple(a.part) if a.part else None).png())
    print('%d floors; of them with %s' % (count, ', '.join('%s: %d' % x for x in sorted(total.items(), key=lambda t: -t[1]))))


if __name__ == '__main__': main()
