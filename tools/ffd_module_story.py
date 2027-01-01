#!/usr/bin/env python3
"""The story of Final Fantasy Dimensions for its game module: the game's own events, in their own language, and its shops.

Used by ``tools/ffd_module.py``. FFSeraph's neutral core plays them on the event machine it shares with the game itself
(FFSeraph ``docs/MODULES.md``, "Final Fantasy Dimensions as a module"; ``src/neutral/story_field.*``). So nothing of an event
is told anew here: the files the machine reads go into the folder ``story`` of the module under names of the module's own, and
the table ``story`` says which file is what. The rows of ``people``, ``exits`` and ``chests`` stay what they are: the maps as a
new game finds them, for everything that asks a module without playing its story.

Nothing of the game is in this file. It reads the owner's files and only writes into the module's folder.
"""
import struct

#: what the machine reads once: role, the game's file
ONCE = (("rules", "field_constant.dat"), ("figures", "field_anm.dat"), ("views", "feanm.dat"), ("tiles", "capk.dat"), ("system", "system_message.msd"),
        ("fights", "form.bin"), ("effects", "btlefc_sp.dat"), ("motions", "btlanm_sp.dat"))
#: pictures: as the machine asks for them, and how the files are called here
PICTURES = (("fldchr", "person"), ("mc", "ground"), ("feimg", "view"), ("sysimg", "numbers"))
#: and one by a word of the module: the map of the whole world
CHART = "sys_etc_img0_0"
#: the sounds: bank (the variant) and how the files are called here; bank 1 are the jingles, which stand in the table `songs`
SOUNDS = ((2, "sound"),)
KEPT = (1, 14)          # of the record file only the chapters and the kinds of animation: every other number comes from the module's tables
SHOP = 0x4F
COLUMNS = {"what": "text", "number": "u16", "variant": "u16", "file": "text"}


def start_file(boot: bytes) -> bytes:
    """The record file with every section but ``KEPT`` empty; it begins with their number and where each begins (one more word where the last ends)."""
    many = struct.unpack_from("<I", boot, 0)[0]
    marks = struct.unpack_from(f"<{many + 1}I", boot, 4)[:many + 1] if struct.unpack_from("<I", boot, 4)[0] >= 4 * (many + 2) else (*struct.unpack_from(f"<{many}I", boot, 4), len(boot))
    head = marks[0]
    out, at = bytearray(), []
    for section in range(many):
        at.append(head + len(out))
        if section + 1 in KEPT:
            out += boot[marks[section]:marks[section + 1]]
    words = [many, *at, head + len(out)][:head // 4]
    return struct.pack(f"<{len(words)}I", *words) + bytes(out)


def files(game, out, edition) -> tuple:
    """Writes ``story/`` and returns (the table ``story``, how many files)."""
    folder, rows = out / "story", []
    folder.mkdir(parents=True, exist_ok=True)

    def put(what, number, variant, name, data):
        (folder / name).write_bytes(data)
        rows.append({"what": what, "number": number, "variant": variant, "file": f"story/{name}"})

    for what, file in ONCE:
        put(what, 0, 0, f"{what}.bin", game.need(file))
    put("start", 0, 0, "start.bin", start_file(game.need("boot_data.dat")))
    for chapter in range(16):
        index = game.source.get(f"mpkh{chapter}.dat")
        if index is None:
            continue
        put("places", chapter, 0, f"places-{chapter:02d}.bin", index)
        put("words", chapter, 0, f"words-{chapter:02d}.bin", game.need(f"msg{chapter}.msd"))
        pack = 0
        while (data := game.source.get(f"mpk{chapter}_{pack}.dat")) is not None:
            put("place", chapter, pack, f"places-{chapter:02d}-{pack:02d}.bin", data)
            pack += 1
    for what, called in PICTURES:
        for number in range(1024) if what != "sysimg" else (1,):
            for variant in range(64) if what != "sysimg" else (0,):
                sheet = f"tilesets/sheet-{number}-{variant}.png"
                if what == "mc" and (out / sheet).is_file():    # the maps have it already
                    rows.append({"what": what, "number": number, "variant": variant, "file": sheet})
                    continue
                picture = game.picture(f"{what}{number}_{variant}")
                if picture is None:
                    continue
                name = f"{called}-{number:03d}-{variant}.png"
                picture.save(folder / name)
                rows.append({"what": what, "number": number, "variant": variant, "file": f"story/{name}"})
    chart = game.picture(CHART)
    if chart is not None:
        chart.save(folder / "chart.png")
        rows.append({"what": "chart", "number": 0, "variant": 0, "file": "story/chart.png"})
    for bank, called in SOUNDS:
        for number in range(1024):
            data = game.source.get(f"snd{bank}_{number}.ogg")
            if data is not None:
                put("sound", number, bank, f"{called}-{number:03d}.ogg", data)
    return {"table": "story", "source": {**edition, "from": "the files the game's own event machine reads, under names of the module: rules field_constant.dat, figures field_anm.dat, "
                                         "views feanm.dat, tiles capk.dat, start the chapters and the kinds of animation of boot_data.dat, places and place the map packs of a chapter (number) and pack (variant), "
                                         "words its messages; fldchr, mc, feimg, sysimg: pictures by number and variant, called as the machine asks for them; chart: the map of the whole world; sound: the sounds of bank 2"},
            "columns": COLUMNS, "rows": rows}, len(rows)


def shops(scripts, titles, places, edition) -> dict:
    """The table ``shops``: a row for every shop a script of the game opens, once for each chapter it is in. ``scripts`` yields (chapter, map, code), ``titles(chapter, message)`` and ``places(chapter, map)`` are words."""
    rows, seen = [], {}
    for chapter, number, code in scripts:
        if code[:1] != bytes([SHOP]) or len(code) < 138:
            continue
        magic, title, many = int(code[1] != 0), struct.unpack_from(">h", code, 2)[0], code[9]
        goods = list(struct.unpack_from(f">{many}h", code, 10))
        key = chapter, title, magic, tuple(goods)
        if key in seen:
            if places(chapter, number) not in rows[seen[key]]["places"]:
                rows[seen[key]]["places"].append(places(chapter, number))
            continue
        seen[key] = len(rows)
        rows.append({"name": titles(chapter, title), "places": [places(chapter, number)], "chapter": chapter, "title": title, "magic": magic, "goods": goods})
    for r in rows:
        r["place"] = ", ".join(sorted({p for p in r.pop("places") if p}))
    return {"table": "shops", "source": {**edition, "from": "the command 0x4f in the scripts of the maps: a title (a message of the chapter), whether it sells magic, up to 64 things or spells"},
            "columns": {"name": "text", "place": "text", "chapter": "u8", "title": "u16", "magic": "u8", "goods": "list:u16"}, "rows": rows}
