"""Lazy graphics catalogues, native palette coverage and source provenance.

Chapter entries stay distinct. IDs/dimensions alone never establish image identity.
"""
from dataclasses import dataclass, field
import hashlib
from pathlib import Path
import re

import numpy as np
from PIL import Image
from .cache import ByteLRU, GraphicsDiskCache
from ..mobile.images import (iter_entries, entry_image, bip_groups,
                             battle_background_ids, battle_background)
from ..titles.ffsentinel import picture_names


@dataclass
class GraphicAsset:
    key: str
    label: str
    source: str
    metadata: dict
    loader: object = field(repr=False)
    fingerprint: str = ""


def first_figure(image) -> Image.Image:
    """What a thumbnail of a sheet shows: its first figure, because a row of twenty is only dots at that size.

    Rows and columns of transparent pixels part the figures. Where poses touch, a figure is taken to be two thirds as wide as high.
    A picture with one figure, and a sheet without transparent pixels, stay whole."""
    alpha = image.getchannel("A") if image.mode == "RGBA" else None
    if alpha is None or alpha.getextrema()[0] or not alpha.getbbox():
        return image

    def first(cells, least):
        start = next(i for i, used in enumerate(cells) if used)
        end = start
        while end < len(cells) and (cells[end] or end - start < least):
            end += 1
        return start, end
    solid = np.asarray(alpha) > 0
    top, bottom = first(solid.any(axis=1), 12)
    left, right = first(solid[top:bottom].any(axis=0), 8)
    if right - left > 1.6 * (bottom - top) and image.width >= 4 * (bottom - top):
        right = left + max(8, round((bottom - top) * 2 / 3))
    if (right - left) * 2 > image.width and (bottom - top) * 2 > image.height:
        return image
    return image.crop((left, top, right, bottom))


class GraphicsCatalog:
    NOTE = "chapter entries remain distinct."
    sheets = False                         # whether a picture holds many figures: its thumbnail shows the first

    def __init__(self, data, disk=None):
        self.data = data
        self.disk = disk or GraphicsDiskCache()
        self.images = ByteLRU(32*1024*1024, 64)
        self.assets = {}
        self._jobs = {}
        self._english = {}
        self._monster_names = {}
        self.errors = []

    def _hash(self, blob):
        return hashlib.sha256(blob).hexdigest()

    def _names(self):
        from ..text.system_message import parse_system_message_msd
        files = getattr(self.data, "obb_files", None) or {}
        raw = files.get("system_message.msd") or files.get("system_message.dat")
        if raw:
            try:
                tables = parse_system_message_msd(raw)
                self._english = {i: row.get("en", "") for i, row in enumerate(tables.get("Job", []))}
                self._monster_names = {i: row.get("en", "") for i,row in enumerate(tables.get("Monster", []))}
            except Exception as exc:
                self.errors.append(f"Job names: {exc}")

    def _job_names(self, slot, files, android=False):
        from ..jobs.parser import parse_jobs_mobile, parse_jobs_android
        if slot in self._jobs:
            return self._jobs[slot]
        result = {}
        boot = files.get("boot_data.dat")
        if boot:
            for job in (parse_jobs_android if android else parse_jobs_mobile)(boot):
                if not job:
                    continue
                body = job.get("body", b"")
                name = self._english.get(job["id"]) or job.get("name", "")
                if name == "D. Knight":
                    name = "Dark Knight"
                for k in (1, 3):
                    if len(body) > k and body[k]:
                        result.setdefault(body[k], []).append(name)
        self._jobs[slot] = result
        return result

    def _field_names(self, files, android=False):
        from ..characters.parser import parse_chara_set_mobile, parse_chara_set_android
        from ..constants import CHARA_TABLE
        raw = files.get("chara_set.dat")
        if not raw:
            return None
        names = {r[0]:r[2] for r in CHARA_TABLE}
        return {(r.get("f186"),r.get("f187")): names.get(r["id"],r.get("name",""))
                for r in (parse_chara_set_android if android else parse_chara_set_mobile)(raw) if r}

    def _identity(self, entry, palette, jobs, fields=None):
        from ..constants import CHARA_TABLE
        text = list(dict.fromkeys(jobs.get(entry, [])))
        if text:
            member = next((r[2] for r in CHARA_TABLE[:8] if r[4] == palette), None)
            return (f"{member}, " if member else "") + " / ".join(text) + ("" if member else f", look {palette}")
        if fields is not None:
            return fields.get((entry,palette),"")
        return next((r[2] for r in CHARA_TABLE if r[3] == entry), "")

    @staticmethod
    def _seen(entry, where) -> str:
        """A field figure that no table names: what it shows (both editions number them alike) and the maps it stands on."""
        name = picture_names("ffd")["field_characters"].get(str(entry), "")
        return f"{name} ({where})" if name and where else name or (f"seen in {where}" if where else "")

    def _add(self, key, label, source, meta, loader, fingerprint):
        self.assets[key] = GraphicAsset(key, label, source, meta, loader, fingerprint)

    def build(self, kind, platform="mobile", composed=True):
        self.assets.clear()
        self.images.clear()
        self._jobs.clear()
        self._english.clear()
        self._monster_names.clear()
        self.errors.clear()
        self._names()
        from .names import android_names, imode_names, places, places_in_english
        self._android_named = android_names(self.data) if getattr(self.data, "obb_files", None) else None
        english = places_in_english(self.data)
        self._imode_named, self._places = (lambda files: imode_names(files, english)), places
        if platform == "android":
            self._android(kind)
            return self.assets
        slots = {s: f for s, f in (getattr(self.data, "sp_slots", {}) or {}).items() if f}
        obb = getattr(self.data, "obb_files", None) or {}
        leftovers = {n: obb[n] for n in ("bg.dat", "bganm.dat", "bip.dat", "feimg.dat") if n in obb}
        if leftovers:
            slots["Android leftovers"] = leftovers
        android_enemies = self._enemy_models(obb, android=True) if kind == "monsters" and obb else {}
        for slot, files in slots.items():
            try:
                if kind == "tilesets":
                    self._tilesets(slot, files)
                    continue
                if kind == "backgrounds" and composed:
                    for e, n in battle_background_ids(files):
                        for p in range(n):
                            key = f"{slot}|background|{e}|{p}"
                            fingerprint = self._hash(files["bg.dat"])+self._hash(files["bganm.dat"])+key
                            where = places(self._imode_named(files).backgrounds.get((e, p), {}), 3) if "boot_data.dat" in files else ""
                            self._add(key, f"{where or 'Background'}\nbackground {e} · palette {p} · {slot}", slot,
                                      {"source": slot, "identity": where, "pack": "bganm.dat + bg.dat", "entry": e, "palette": p,
                                       "palettes": n, "frame": 0, "native_canvas": [240, 184]},
                                      lambda f=files, e=e, p=p: battle_background(f, e, p), fingerprint)
                    continue
                packs = []
                if kind == "characters" and "chpk.dat" in files:
                    packs = [("chpk.dat", files["chpk.dat"])]
                elif kind == "monsters" and "ene.dat" in files:
                    packs = [("ene.dat", files["ene.dat"])]
                elif kind == "backgrounds" and "bg.dat" in files:
                    packs = [("bg.dat", files["bg.dat"])]
                elif kind == "effects" and "bip.dat" in files:
                    packs = [(f"bip.dat#{i}", b) for i,b in enumerate(bip_groups(files["bip.dat"]))]
                jobs = self._job_names(slot, files) if kind == "characters" else {}
                field_names = self._field_names(files) if kind == "characters" else None
                enemies = self._enemy_models(files) if kind == "monsters" else {}
                for pack, blob in packs:
                    pack_hash = self._hash(blob)
                    index = self.disk.get_json("pack-index:"+pack_hash)
                    if (not isinstance(index, list) or any(not isinstance(row,(list,tuple)) or len(row) != 3
                            or type(row[0]) is not int or row[0] < 0 or type(row[1]) is not int
                            or not 1 <= row[1] <= 256 or row[2] not in ("ic","gif","bmp") for row in index)):
                        index = list(iter_entries(blob))
                        self.disk.put_json("pack-index:"+pack_hash, index)
                    for e, n, encoding in index:
                        for p in range(n):
                            key = f"{slot}|{pack}|{e}|{p}"
                            ident = self._identity(e, p, jobs,field_names) if kind == "characters" else ""
                            if kind == "characters" and not ident:
                                ident = self._seen(e, places(self._imode_named(files).sprite_places.get((e, p), {}), 2) if "boot_data.dat" in files else "")
                            users = enemies.get((e,p), [])
                            if users:
                                ident = " / ".join(f"#{r['id']} {r['name']}" for r in users if r["name"])
                            elif kind == "monsters" and android_enemies.get((e, p)):       # a chapter holds pictures of later ones
                                ident = " / ".join(r["name"] for r in android_enemies[e, p] if r["name"]) + " (named by Android)"
                            group = " · "+("weapons/icons", "status", "effects/other")[int(pack[-1])] if "#" in pack else ""
                            if "#" in pack and self._android_named:       # the same numbers on both platforms
                                ident = self._android_named.picture(f"efcimg{pack[-1]}_{e}_{p}")
                            label = f"{ident or pack} · entry {e} · palette {p}{group}\n{slot} · {encoding} · {n} palette(s)"
                            self._add(key, label, slot, {"source": slot, "pack": pack, "entry": e, "palette": p,
                                      "palettes": n, "encoding": encoding, "pack_bytes": len(blob), "identity": ident,
                                      **({"enemy_records":users,"relationship":"boot model_id + model_variant"} if kind == "monsters" else {})},
                                      lambda b=blob,e=e,p=p: entry_image(b,e,p), f"{pack_hash}:{e}:{p}")
            except Exception as exc:
                self.errors.append(f"{slot}: {exc}")
        if kind == "characters":
            self._recovered()
        return self.assets

    def _recovered(self):
        """Figures of chapters that nobody dumped, beside the loaded ones."""
        from ..mobile.recovered import FIGURES, figures
        for stem, name, repaired, make, raw in figures(self.data):
            state = "proposed repair" if repaired else "as found"
            note = ("The last two rows of dots are a proposal, not a find: the hem of the two figures nearest in shape (80 and 181), each dot in the colour of the one above it."
                    if repaired else "One front pose, dot for dot from the phone. Its last two rows were cut off.")
            self._add(f"{FIGURES}|{stem}|{state}", f"{name}, {state}\n{stem} · {FIGURES}", FIGURES,
                      {"source": FIGURES, "file": stem, "identity": name, "reconstruction": repaired, "note": note}, make, f"{self._hash(raw)}:legends:{repaired}")

    def _enemy_models(self, files, android=False):
        from ..monsters.parser import parse_monsters_mobile, parse_monsters_android, decode_monster_body
        boot = files.get("boot_data.dat")
        result = {}
        if boot:
            for record in (parse_monsters_android if android else parse_monsters_mobile)(boot):
                if not record:
                    continue
                decoded = decode_monster_body(record["body"])
                if not decoded:
                    continue
                row = {"id":record["id"], "name":self._monster_names.get(record["id"]) or record.get("name"),
                       "native_name":record.get("name"),"body_hex":record["body"].hex(),
                       **{k:(v.hex() if isinstance(v,bytes) else v) for k,v in decoded.items()}}
                result.setdefault((decoded["model_id"],decoded["model_variant"]),[]).append(row)
        return result

    def _tilesets(self, slot, files):
        if "boot_data.dat" not in files:
            return
        from ..tilesets.parser import MobileTilesetResolver
        from ..sprites.mobile_tile_to_android import count_cpk_palettes
        resolver = MobileTilesetResolver(files)
        source_hash = hashlib.sha256(b"".join(n.encode()+hashlib.sha256(b).digest()
                                             for n,b in sorted(files.items()) if n.startswith("cpk") or n == "boot_data.dat")).hexdigest()
        for e in sorted(resolver.cpk_index):
            if e == 255:
                continue
            n = count_cpk_palettes(files, e)
            where = self._places(self._imode_named(files).tilesets.get(e, {}), 3)
            for p in range(n):
                key = f"{slot}|cpk|{e}|{p}"
                self._add(key, f"{where or 'Tileset'}\ntileset {e} · palette {p} of {n} · {slot}", slot,
                          {"source": slot, "identity": where, "pack": "cpk", "entry": e, "palette": p, "palettes": n,
                           "index": "boot_data cpk table"}, lambda r=resolver,e=e,p=p: r.get(e,p),
                          f"{source_hash}:cpk:{e}:{p}")

    def _android(self, kind):
        from .assets import decode_image_bytes
        files = getattr(self.data, "obb_files", None) or {}
        prefix = {"characters": "fldchr", "effects": "efcimg", "backgrounds": "btlbg", "tilesets": "mc", "monsters":"mon"}[kind]
        jobs = self._job_names("Android", files, android=True) if kind == "characters" else {}
        fields = self._field_names(files,android=True) if kind == "characters" else None
        enemies = self._enemy_models(files,android=True) if kind == "monsters" else {}
        stems = {}
        for name in files:
            if Path(name).name.startswith(prefix) and Path(name).suffix in (".png", ".dat"):
                stem = Path(name).stem
                # Prefer raw container metadata when both encodings are loaded.
                if stem not in stems or name.endswith(".dat"):
                    stems[stem] = name
        for stem, name in sorted(stems.items(), key=lambda x: [int(n) for n in re.findall(r"\d+", x[0])]):
            key = "Android|"+name
            match = re.fullmatch(r"fldchr(\d+)_(\d+)(?:_(\d+))?", stem)
            ident = self._identity(int(match[1]), int(match[2]), jobs,fields) if match else ""
            if not ident and self._android_named:
                ident = self._android_named.picture(stem)
                if match:
                    ident = self._seen(int(match[1]), ident.removeprefix("seen in "))
            meta = {"source": "Android", "file": name, "identity": ident}
            if kind == "monsters":
                mid = re.fullmatch(r"mon(\d+)_(\d+)",stem)
                users = enemies.get((int(mid[1]),int(mid[2])),[]) if mid else []
                ident = " / ".join(f"#{r['id']} {r['name']}" for r in users if r["name"])
                meta.update(identity=ident,enemy_records=users,relationship="boot model_id + model_variant")
            if match:
                meta.update(model=int(match[1]), palette=int(match[2]), companion=bool(match[3]))
            # Flat folder metadata avoids opening/decoding every PNG at catalogue time.
            root = getattr(files, "root", None)
            path = root / name if root else None
            if path and path.is_file():
                st = path.stat()
                fingerprint = f"{path.resolve()}:{st.st_size}:{st.st_mtime_ns}"
                meta["file_bytes"] = st.st_size
            else:
                fingerprint = self._hash(files[name])
            self._add(key, f"{ident or stem}\n{name} · Android", "Android", meta,
                      lambda n=name: decode_image_bytes(files[n]), fingerprint)

    def image(self, key):
        hit = self.images.get(key)
        if hit is None:
            hit = self.assets[key].loader()
            if hit is None:
                raise ValueError("Image is absent or unsupported")
            hit = hit.convert("RGBA")
            self.images[key] = hit
        return hit

    def thumbnail(self, key, size=64):
        asset = self.assets[key]
        cache_key = f"thumb2:{asset.metadata.get('cell') if self.sheets else 0}:{asset.fingerprint}:{size}"
        hit = self.disk.get_image(cache_key)
        if hit is None:
            hit = self.image(key)
            if self.sheets:
                cell = asset.metadata.get("cell")
                hit = hit.crop((0, 0, *cell)) if cell and hit.size != tuple(cell) else first_figure(hit)
            hit = hit.copy()
            grow = size // max(hit.size)
            if grow > 1:
                hit = hit.resize((hit.width * grow, hit.height * grow), Image.Resampling.NEAREST)
            hit.thumbnail((size,size), Image.Resampling.NEAREST)
            self.disk.put_image(cache_key, hit)
        return hit


def native_character_sequences(files, entry, palette, sheet_size):
    """Known field-member record or standard job battle record; never guessed by grid.

    Unknown NPC sheet ownership stays available through exploratory cell slicing.
    """
    from ..mobile import field_chara as FC
    from ..mobile import anim as AN
    records = []
    if sheet_size == (112,48) and files.get("btlanm.dat"):
        from ..sprites.battle_spec import mobile_record
        an = mobile_record(files["btlanm.dat"], 1)
        if an is not None:
            records.append(("battle bank 0 record 1", an))
    elif files.get("boot_data.dat") and files.get("chara_set.dat"):
        sec = FC.anim_section(files["boot_data.dat"])
        ids = sorted({u["record"] for u in FC.chara_set_users(files["chara_set.dat"])
                      if u["sheet"] == entry and u["palette"] == palette and u["record"] >= 0})
        for record in ids:
            records.append((f"field boot §19 record {record}", FC.parse_record(sec,record)))
    out = []
    for label, an in records:
        atlas = [{"x":x,"y":y,"w":w,"h":h} for x,y,w,h,_ in an.sprites]
        for ai, seq in enumerate(an.anims):
            if not seq.frames:
                continue
            boxes = [AN.bounds(an,ai,fi) for fi in range(len(seq.frames))]
            boxes = [b for b in boxes if b]
            x0 = min((b[0] for b in boxes),default=0)-4
            y0 = min((b[1] for b in boxes),default=0)-4
            x1 = max((b[2] for b in boxes),default=24)+4
            y1 = max((b[3] for b in boxes),default=24)+4
            out.append({"label":f"Native {label} · anim {ai} · {len(seq.frames)} keys",
                        "kind":"mobile_native", "native_anim":an, "native_index":ai,
                        "native_origin":(-x0,-y0), "native_size":(x1-x0,y1-y0),
                        "atlas_frames":atlas, "loop_from":seq.loop_from,"loop_to":seq.loop_to,
                        "frames":[{"duration":f.duration,"parts":len(f.parts)} for f in seq.frames]})
    return out


def native_character_frame(sequence, sheet, key):
    from ..mobile.anim import render_frame
    an = sequence["native_anim"]
    return render_frame(an, {k:sheet for k in range(max(1,len(an.images)))},
                        sequence["native_index"], key, origin=sequence["native_origin"],
                        size=sequence["native_size"])


def next_native_character_key(sequence, current):
    """Key transition of class_18: loop at loop_to, otherwise stop at the last key."""
    lo,hi = sequence.get("loop_from",0),sequence.get("loop_to",0)
    if hi-lo > 0 and current == hi:
        return lo
    return current+1 if current+1 < len(sequence["frames"]) else None
