#!/usr/bin/env python3
"""What the phone version left, what was rebuilt and what is missing, as a page to look at and judge.

    python tools/bridge_gallery.py --sp-dir DUMPS --obb main.obb --jar GAME.jar --out FOLDER
        [--accepted DIR --accepted-pictures DIR] [--rebuilt FOLDER with the chapters and report.json] [--only textures,sheets,...]

Writes ``index.html`` and ``data/*.js`` (rows and pictures). The page opens from the disk; its buttons note a judgement for every drawing that is
not the phone's own, and "Save my choices" gives them as ``gallery_choices.json``. **The folder holds pictures of the game: it stays on the owner's computer and never goes into Git.**
"""
import argparse
import base64
import io
import json
import re
import sys
from collections import Counter, OrderedDict, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from ffd.bridge import art, chapter as C, effects as FX, files, packs  # noqa: E402
from ffd.ports import phone_style  # noqa: E402

KINDS = OrderedDict((("fldchr", "Characters"), ("mon", "Monsters"), ("mc", "Tile sheets"), ("btlbg", "Battle backgrounds"), ("efcimg0", "Weapons"), ("efcimg1", "Battle pictures"),
                     ("efcimg2", "Effect pictures"), ("efcimg3", "Titles and logos"), ("feimg", "Field effects")))
STEM = re.compile(r"(fldchr|mon|mc|btlbg|efcimg\d|feimg)_?(\d+(?:_\d+)*?)_(\d+)$")
SHEETS = (("chpk.dat", "Character sheets"), ("ene.dat", "Monsters"), ("bg.dat", "Battle backgrounds"), ("img_etc.dat", "Titles, logos, icons"), ("feimg.dat", "Field effects"))
NAMES = {0: "Prologue / Dawn", 2: "Dragoon", 3: "Ranger", 4: "Bard", 5: "Dark Knight", 6: "Memorist", 7: "Dancer", 8: "Paladin", 9: "Ninja", 10: "Dusk", 11: "Finale 1", 12: "Finale 2",
         14: "Ending", 15: "Gladiators' Hall"}


def webp(im: Image.Image, quality=None) -> str:
    out = io.BytesIO()
    if quality is None:
        im.save(out, "WEBP", lossless=True, quality=60, method=4, exact=False)
    else:
        im.convert("RGB").save(out, "WEBP", quality=quality, method=4)
    return base64.b64encode(out.getvalue()).decode()


class Out:
    def __init__(self, folder: Path, name: str, limit=12_000_000):
        self.folder, self.name, self.limit, self.rows, self.size, self.files = folder / "data", name, limit, [], 0, []
        self.folder.mkdir(parents=True, exist_ok=True)
        for p in self.folder.glob(f"{name}_*.js"):
            p.unlink()

    def add(self, row: dict):
        self.rows.append(row)
        self.size += sum(len(v) for v in row.values() if isinstance(v, str))
        if self.size > self.limit:
            self.flush()

    def flush(self):
        if self.rows:
            path = self.folder / f"{self.name}_{len(self.files)}.js"
            path.write_text(f"GALLERY.part({json.dumps(self.name)},{json.dumps(self.rows, ensure_ascii=False, separators=(',', ':'))});\n", encoding="utf-8")
            self.files.append(f"data/{path.name}")
        self.rows, self.size = [], 0


# ---------------------------------------------------------------- pictures
def textures(s, args, out: Out, counts):
    made = args.made
    names = sorted((n[:-4] for n in s.android if n.endswith(".dat") and STEM.match(n[:-4])), key=lambda n: (list(KINDS).index(STEM.match(n)[1]), [int(x) for x in re.findall(r"\d+", n)]))
    use = args.use
    for stem in names:
        kind, model, palette = STEM.match(stem).groups()
        theirs = C._android_picture(s, stem)
        if theirs is None:
            continue
        theirs = theirs.convert("RGBA")
        row = {"id": stem, "k": kind, "n": model, "p": int(palette), "u": use.get(stem, []), "w": theirs.width, "h": theirs.height}
        im, status = made(stem, theirs)
        row["s"] = status
        row["a"] = webp(theirs)
        if im is not None:
            row["r"] = webp(im)
        counts["textures"][kind][status] += 1
        out.add(row)


def phone_sheets(s, args, out: Out, counts):
    """Every picture of the dumps, once, with the chapters that hold it."""
    from ffd.mobile.images import entry_image
    for name, title in SHEETS + (("cpk", "Tile sheets"), ("bip0", "Weapons"), ("bip1", "Battle pictures"), ("bip2", "Effect pictures")):
        seen = OrderedDict()
        for g in s.order:
            if name == "cpk":
                entries = {}
                for k, rows in enumerate(packs.read_directory(s.boot[g][12])[1]):
                    at = 0
                    for number, size in rows:
                        if size:
                            entries[number] = bytes(s.phone[g][f"cpk{k}.dat"][at:at + size])
                        at += size
            elif name.startswith("bip"):
                entries = dict(enumerate(packs.read_pack(packs.read_pack(s.phone[g]["bip.dat"])[int(name[3])])))
            else:
                entries = dict(enumerate(packs.read_pack(s.phone[g][name])))
            for number, e in entries.items():
                if e:
                    seen.setdefault(number, []).append((g, e))
        for number, found in sorted(seen.items()):
            best = max((e for _g, e in found), key=lambda e: len(packs.read_pack(e)))
            pictures = []
            for k in range(max(1, len(packs.read_pack(best)))):
                try:
                    im = entry_image(packs.write_pack([best]), 0, k)
                except Exception:
                    im = None
                if im is None:
                    break
                pictures.append(webp(im.convert("RGBA")))
                size = im.size
            if not pictures:
                continue
            counts["sheets"][name] += 1
            counts["sheet pictures"][name] += len(pictures)
            out.add({"id": f"{name}:{number}", "k": name, "n": str(number), "u": sorted(g for g, _e in found), "w": size[0], "h": size[1], "i": pictures[:16], "more": max(0, len(pictures) - 16)})


# ---------------------------------------------------------------- effects
def effect_strips(s, args, out: Out, counts):
    from ffd.mobile import effects as ME
    from ffd.ports import effects as PE
    from ffd.ports.android import AndroidBase
    from ffd.services.effects import EffectSession
    own, shop = s.merged_banks("btlefc.dat"), s.workshop()
    banks = [list(b) for b in own]
    for b in range(len(banks)):
        for i in range(shop.records.entry_count(b)):
            while len(banks[b]) <= i:
                banks[b].append(b"")
            if not banks[b][i] or b == C.TITLE_BANK and i not in C.SAME_TITLES:
                banks[b][i] = shop.effect(b, i) or b""
    phone = dict(s.phone[s.order[0]])
    pack = lambda rows: packs.write_pack([packs.write_pack(b) for b in rows])                          # noqa: E731
    phone.update({"btlefc.dat": pack(banks), "btlanm.dat": pack(shop.animations), "bip.dat": pack(shop.pictures), "img_etc.dat": packs.write_pack(s.merged("img_etc.dat"))})
    session = EffectSession(PE.BaseAssets(AndroidBase(raw=s.android)))
    session.bg = (.25, .25, .35)
    ground = Image.new("RGB", (240, 184), (64, 64, 89))
    for b in range(shop.records.bank_count()):
        for i in range(shop.records.entry_count(b)):
            there = b < len(own) and i < len(own[b]) and bool(own[b][i]) and not (b == C.TITLE_BANK and i not in C.SAME_TITLES)
            length = max(1, shop.records and (session.load(b, i), session.duration)[1])
            theirs, ours = Image.new("RGB", (5 * 121, 92)), Image.new("RGB", (5 * 121, 92))
            session.base_pos, session.target_pos = ([320.0, 192.0], [176.0, 200.0]) if b in FX.FIELD_BANKS else ([480.0, 200.0], [176.0, 200.0])
            status = "phone" if there else "converted"
            try:
                trace = PE.trace_effect(phone, b, i, party=None, base_pos=(120, 92) if b in FX.FIELD_BANKS else (200, 96), target_pos=(48, 96), render=True)
            except Exception:
                trace = None
            for k in range(5):
                share = (k + .5) / 5
                try:
                    im = session.render(int(length * share)).image.convert("RGB").crop((80, 8, 560, 376))
                    theirs.paste(im.resize((120, 92), Image.BILINEAR), (121 * k, 0))
                except Exception:
                    pass
                if trace is not None and trace.pictures:
                    p = trace.pictures[min(int(len(trace.pictures) * share), len(trace.pictures) - 1)]
                    g = ground.copy()
                    g.paste(p, (0, 0), p)
                    ours.paste(g.resize((120, 92), Image.BILINEAR), (121 * k, 0))
            if trace is None and not there:
                status = "missing"
            counts["effects"][str(b)][status] += 1
            out.add({"id": f"effect {b}:{i}", "k": str(b), "n": str(i), "s": status, "t": length, "a": webp(theirs, 80), "r": webp(ours, 80), "note": "; ".join(shop.made.get((b, i), ()))})


# ---------------------------------------------------------------- maps
def map_pictures(s, args, out: Out, counts):
    import glob
    cache = {}

    def tiles(im, size):
        a = np.asarray(im.convert("RGBA"))
        step = size // 8
        a = a[step // 2::step, step // 2::step]                                                        # 8 dots a tile
        return [a[y:y + 8, x:x + 8] for y in range(0, 128, 8) for x in range(0, 128, 8)]

    def draw(width, height, layers, pick):
        im = np.zeros((height * 8, width * 8, 4), np.uint8)
        im[..., 3] = 255
        for cells in layers:
            if not cells:
                continue
            for at, v in enumerate(cells[:width * height]):
                sheet = pick(v >> 8)
                if v < 0 or sheet is None or (v & 255) >= len(sheet):
                    continue
                t = sheet[v & 255]
                y, x = at // width * 8, at % width * 8
                on = t[..., 3] > 127
                im[y:y + 8, x:x + 8][on] = t[on]
        return Image.fromarray(im[..., :3])

    def android_sheet(n, p):
        if n < 0:
            return None
        key = "a", n, p
        if key not in cache:
            im = C._android_picture(s, f"mc{n}_{p}") or C._android_picture(s, f"mc{n}_0")
            cache[key] = tiles(im, 32) if im is not None else None
        return cache[key]

    for path in sorted(glob.glob(str(Path(args.rebuilt) / "*.sp"))) if args.rebuilt else []:
        if "with_doors" in path or "Gladiator" in path:
            continue
        built = packs.read_scratchpad(Path(path).read_bytes())[1]
        scenario = int(Path(path).name[:2])
        maps_of(s, scenario, built, "rebuilt", draw, tiles, android_sheet, out, counts)
    for scenario in sorted(g for g in s.phone if g != 15):
        maps_of(s, scenario, s.phone[scenario], "phone", draw, tiles, android_sheet, out, counts)


def maps_of(s, scenario, built, status, draw, tiles, android_sheet, out, counts):
    from ffd.bridge.records import PhoneMap
    boot = packs.read_boot(built["boot_data.dat"])
    sheets, mine = {}, {}
    for k, rows in enumerate(packs.read_directory(boot[12])[1]):
        at = 0
        for number, size in rows:
            if size:
                sheets[number] = bytes(built[f"cpk{k}.dat"][at:at + size])
            at += size

    def sheet(n, p):
        if n not in sheets:
            return None
        if (n, p) not in mine:
            parts = packs.read_pack(sheets[n])
            im = C._canvas(C._entry_picture(parts, p if p < len(parts) else 0), (256, 256))
            mine[n, p] = tiles(im, 16)
        return mine[n, p]
    phone = {}
    for k, rows in enumerate(packs.read_directory(boot[9])[1]):
        at = 0
        for number, size in rows:
            if size:
                phone[number] = PhoneMap.read(bytes(built[f"mpk{k}.dat"][at:at + size]))
            at += size
    for number, a in sorted(s.android_maps(scenario).items()):
        m = phone.get(number)
        if number == C.COMMON or m is None or a.width * a.height <= 9:
            continue
        ours = draw(m.width, m.height, m.cells, lambda v, m=m: sheet(m.tilesets[v & 1], m.palettes[v & 1]) if v < 2 else None)
        theirs = draw(a.width, a.height, [x.cells for x in a.layers[:3]], lambda v, a=a: android_sheet(*a.sheets[v]) if 0 <= v < 2 else None)
        counts["maps"][str(scenario)][status] += 1
        if not np.asarray(theirs).any() and not np.asarray(ours).any():                                # scenes on a black ground
            continue
        name = m.name.decode("cp932", "replace")
        out.add({"id": f"map {scenario}:{number}", "k": str(scenario), "n": str(number), "s": status, "t": name, "w": m.width, "h": m.height, "a": webp(theirs, 58), "r": webp(ours, 58)})


# ---------------------------------------------------------------- songs
def songs(s, args, out: Out, counts):
    found, rebuilt = defaultdict(list), {}
    for g, f in list(s.phone.items()) + [(f"{g} (unused end of the Hall's dump)", f) for g, f in s.recovered.items()]:
        if "snd.dat" in f:
            for i, e in enumerate(C.read_sounds(f["snd.dat"])[0]):
                if e and i:
                    found[i].append(g)
    for i in s.songs:
        if i not in found:
            rebuilt[i] = "rearranged for the phone"
    theirs = {int(m[1]) for n in s.android for m in [re.match(r"snd0_(\d+)\.", n)] if m}
    for i in sorted(set(found) | set(rebuilt) | theirs):
        if i >= 100:
            continue
        status = "phone" if i in found else "converted" if i in rebuilt else "missing"
        counts["songs"]["all"][status] += 1
        out.add({"id": f"song {i}", "k": "song", "n": str(i), "s": status, "u": [str(g) for g in found.get(i, [])], "a": "", "t": rebuilt.get(i, "")})


def main():
    q = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    q.add_argument("--sp-dir", required=True)
    q.add_argument("--obb", required=True)
    q.add_argument("--jar")
    q.add_argument("--accepted")
    q.add_argument("--accepted-pictures")
    q.add_argument("--songs", help="folder with the rebuilt songs")
    q.add_argument("--rebuilt", help="folder with the rebuilt chapters and report.json")
    q.add_argument("--out", required=True)
    q.add_argument("--only", help="sections to make: textures, sheets, effects, maps, songs")
    args = q.parse_args()
    import bridge
    s = files.load(args.sp_dir, args.obb, args.jar, True, args.accepted, args.accepted_pictures, bridge._songs(args) if args.songs else None)
    folder = Path(args.out)
    args.use = used(args)
    if not args.only or "textures" in args.only.split(","):
        args.made = maker(s, args)
    counts = defaultdict(lambda: defaultdict(Counter))
    counts["sheets"], counts["sheet pictures"] = Counter(), Counter()
    index = folder / "data" / "index.js"
    old = json.loads(index.read_text(encoding="utf-8")[len("GALLERY.index("):-3]) if index.is_file() else {"counts": {}, "files": {}}
    sections = {"textures": textures, "sheets": phone_sheets, "effects": effect_strips, "maps": map_pictures, "songs": songs}
    for name, make in sections.items():
        if args.only and name not in args.only.split(","):
            continue
        out = Out(folder, name)
        make(s, args, out, counts)
        out.flush()
        old["files"][name] = out.files
        print(name, len(out.files), "files", flush=True)
        for k, v in json.loads(json.dumps(counts)).items():
            if v:
                old["counts"][k] = v
    old["kinds"], old["chapters"] = KINDS, NAMES
    index.write_text("GALLERY.index(" + json.dumps(old, ensure_ascii=False) + ");\n", encoding="utf-8")
    (folder / "index.html").write_text((Path(__file__).with_name("bridge_gallery.html")).read_text(encoding="utf-8"), encoding="utf-8")


def used(args):
    """{stem: chapters whose rebuilt file uses it as a stand-in or placeholder}."""
    path = Path(args.rebuilt or ".") / "report.json"
    out = defaultdict(list)
    if not path.is_file():
        return out
    family = {"characters": "fldchr", "monsters": "mon", "tile sheet palettes": "mc", "battle background palettes": "btlbg"}
    for g, r in json.loads(path.read_text(encoding="utf-8")).items():
        for part in ("stand-ins, not approved", "placeholders", "approved pictures"):
            for name, rows in (r.get(part) or {}).items():
                kind = next((v for k, v in family.items() if name.startswith(k)), None)
                for row in rows if kind else ():
                    m = re.findall(r"\d+", str(row))
                    if len(m) == 2:
                        out[f"{kind}{m[0]}_{m[1]}"].append(int(g))
    return out


def maker(s, args):
    """A function (stem, Android's picture) -> (the phone's version at the phone's size, status)."""
    from ffd.maps.mc_overrides import load_custom_palettes
    from ffd.ports.android import AndroidBase
    from ffd.ports.build import plan
    from ffd.ports.model import PortSet, load_portset
    from ffd.ports.sources import MobileSources, jar_files
    catalog = load_portset(files.DATA / "approved_ports.json")
    for item in catalog.items:
        spec = item.options.get("spec")
        if spec and "/" in spec:
            item.options["spec"] = str(files.DATA / spec)
    known = {i.id for i in catalog.items}
    drafts = []
    path = files.DATA / "palette_shape_candidates.json"
    if path.is_file():
        drafts = [i for i in load_portset(path).items if i.id not in known and i.kind in ("picture", "monster")]
        for i in drafts:
            i.enabled = True
    labels = {}
    for g in s.phone:
        labels[files.DUMPED[g]] = labels[files.DUMPED[g].replace("Chapter", "Chapter ", 1)] = s.phone[g]
    online = Path(args.sp_dir) / "ChapterOnline.sp"
    if online.is_file():
        from ffd.containers.sp import parse_sp
        labels["ChapterOnline"] = labels["Chapter Online"] = parse_sp(str(online))
    base = AndroidBase(raw=s.android)
    sources = MobileSources(labels, s.android, jar_files(args.jar) if args.jar else None)
    palettes = files.DATA / "custom_palettes.json"
    context = {"tileset_builds": load_custom_palettes(palettes) if palettes.exists() else None}
    done = {}
    for status, items in (("draft", drafts), ("phone", catalog.items)):
        part = PortSet(name="gallery", items=list(items))
        p = plan(part, sources, base, context)
        print(status, len(p.proper), "pictures", len(p.errors), "errors", flush=True)
        for name, b in p.proper.items():
            if name.endswith(".png"):
                done[name[:-4]] = status, b
        for c in p.converted:
            done[c.stem] = status, c.image
    accepted = files.accepted_references(args.accepted, args.accepted_pictures) if args.accepted else {}
    read = lambda b: b.convert("RGBA") if isinstance(b, Image.Image) else Image.open(io.BytesIO(b)).convert("RGBA")            # noqa: E731
    family = defaultdict(list)
    for stem, (status, _b) in done.items():
        m = STEM.match(stem)
        if m and status == "phone":
            family[m[1], m[2]].append(stem)

    def make(stem, theirs):
        kind, model, palette = STEM.match(stem).groups()
        key = kind, int(model) if model.isdigit() else model, int(palette)
        if key in accepted:
            return accepted[key], "accepted"
        if stem in done:
            status, b = done[stem]
            return art.half(read(b))[0], status
        if kind == "efcimg3":
            return FX.Workshop.small(theirs, True), "reduced"
        others = []
        for other in sorted(family[kind, model]):
            same = C._android_picture(s, other)
            if same is not None:
                others.append((lambda other=other: np.asarray(read(done[other][1])), lambda same=same: np.asarray(same.convert("RGBA"))))
        got, how = phone_style.one("efcimg" if kind.startswith("efcimg") else kind, np.asarray(theirs), others)
        return (None, "missing") if got is None else (art.half(Image.fromarray(got))[0], how)
    return make


if __name__ == "__main__":
    main()
