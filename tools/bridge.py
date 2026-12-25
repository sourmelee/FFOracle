"""Convert between Final Fantasy Legends (i-mode phone) and Final Fantasy Dimensions (Android), and rebuild the lost phone chapters.

Examples (paths are your own files; nothing here is shipped, and what comes out holds game data: keep it local)::

    # how well does it work? round trips, and dumped chapters rebuilt without their dump
    python tools/bridge.py check --sp-dir ../Mobile/Scratchpads --obb ../Android/main.obb

    # everything at once: the nine lost chapters with their songs, and the dumped ones with the doors of the Finale (also in the FFOracle
    # window, and as the stand-alone tools/chapter_rebuilder.py)
    python tools/bridge.py rebuild --obb ../Android/main.obb --dumps ../Mobile/Scratchpads --out rebuilt/

    # Android's English texts for the phone game in FFTrainman (rebuild makes them too)
    python tools/bridge.py texts --obb ../Android/main.obb --dumps ../Mobile/Scratchpads --out rebuilt/

    # the lost chapters as phone files (.sp); 2, 6, 7, 8, 9, 10, 11, 12, 14 or "lost" for all nine
    python tools/bridge.py build lost --sp-dir ../Mobile/Scratchpads --obb ../Android/main.obb --out rebuilt/

    # drafts of the four songs that no phone file has (new arrangements of the Android chiptunes, .mld and .mid), then a chapter with them
    python tools/bridge.py songs --obb ../Android/main.obb --out songs/
    python tools/bridge.py build 9 ... --songs songs/

    # a phone chapter as files of the Android archive, and back without loss
    python tools/bridge.py to-android 3 --sp-dir ../Mobile/Scratchpads --obb ../Android/main.obb --out android3/ --originals 3.originals
    python tools/bridge.py build 3 --sp-dir ../Mobile/Scratchpads --obb ../Android/main.obb --overlay android3/ --originals 3.originals --out back/

    # a save: phone slot 0 into slot 3 of Android's save.bin, and back into a rebuilt chapter
    python tools/bridge.py save android --phone Chapter4.sp --android save.bin --android-slot 3 --sp-dir ... --obb ...
    python tools/bridge.py save phone --phone rebuilt/06_Memorist.sp --android save.bin --android-slot 3 --sp-dir ... --obb ...

``--values phone`` (default) takes the numbers of items, magic, jobs, monsters and texts from the phone where a dump has them,
``--values android`` from Android. A chapter over the phone's 800,000 bytes is written and reported; it runs only in FFTrainman.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from ffd.bridge import chapter as C, check, files, packs, rebuild, switch   # noqa: E402

NAMES = {**C.LOST, **{g: n for g, n in C.DUMPED.items()}}


def _sources(args):
    s = files.load(args.sp_dir, args.obb, args.jar, not args.no_recipes, args.accepted, args.accepted_pictures, _songs(args), not getattr(args, "no_recovered", False), getattr(args, "missing", "stand-in"),
                   not getattr(args, "no_drafts", False))
    s.world = not getattr(args, "closed", False)
    s.plain_hits = getattr(args, "plain_hits", False)
    if getattr(args, "overlay", None):
        s.android = {**s.android, **{p.name: p.read_bytes() for p in Path(args.overlay).iterdir() if p.is_file()}}
        s.tables = C.tables.android_sections(s.android["boot_data.dat"])
    return s


def _songs(args):
    folder = getattr(args, "songs", None)
    return {int(p.stem.split("_")[0]): p.read_bytes() for p in Path(folder).glob("*.mld")} if folder else None


def _scenarios(text):
    if text == "lost":
        return list(C.LOST)
    return [int(x) for x in text.split(",")]


def cmd_build(args):
    s, out = _sources(args), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    packs.EFFORT = args.effort
    ledger = switch.Originals.load(args.originals) if args.originals and Path(args.originals).is_file() else switch.Originals()
    rows = {g: rebuild.write(s, g, out, args.values, ledger) for g in _scenarios(args.scenarios)}
    (out / "report.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    if args.originals:
        ledger.save(args.originals)
    return 0


def cmd_rebuild(args):
    made = rebuild.rebuild(args.obb, args.dumps, args.out, args.jar, None, args.effort, _songs(args), log=print,
                           **({"accepted": args.accepted, "accepted_pictures": args.accepted_pictures} if args.accepted else rebuild.reviewed()),
                           progress=lambda i, n, name: print(f"[{i}/{n}] {name}", flush=True))
    return 0 if made else 1


def cmd_to_android(args):
    s, out = _sources(args), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    ledger = switch.Originals.load(args.originals) if args.originals and Path(args.originals).is_file() else switch.Originals()
    report = C.Report()
    for g in _scenarios(args.scenarios):
        if g not in s.phone:
            print(f"scenario {g}: no dump", file=sys.stderr)
            return 2
        made = switch.to_android(s, g, args.values, ledger, report)
        s.android = {**s.android, **made}                                                      # chapters share form.bin, bsc.dat, boot_data.dat
        for name, b in made.items():
            (out / name).write_bytes(b)
        print(f"{NAMES[g]}: {len(made)} files")
    for reason, n in sorted(report.items()):
        print(f"  {n} x {reason}")
    if args.originals:
        ledger.save(args.originals)
    return 0


def cmd_save(args):
    from ffd.bridge import saves
    from ffd.formats import android_save as A
    from ffd.formats.save_edit import SaveFile, write_edited_file
    from ffd.mobile import saves as P
    s = files.load(args.sp_dir, args.obb, None, False)
    phone, android = Path(args.phone), Path(args.android)
    sp, at = bytearray(phone.read_bytes()), packs.DUMP + P.SLOT_OFFSETS[args.phone_slot]
    book = SaveFile(android.read_bytes() if android.is_file() else saves.new_android_file())
    if args.to == "android":
        slot = bytes(sp[at:at + P.SLOT_SIZE])
        d = P.decode_slot(slot)
        if d is None:
            print(f"{phone.name}: slot {args.phone_slot} is empty or damaged", file=sys.stderr)
            return 2
        old = bytes(book.raw_slot(args.android_slot)) if book.state(args.android_slot) == "ok" else None
        record, lost = saves.to_android(slot, saves.World(s, d["chapter"]), old)
        o = A.slot_offset(args.android_slot)
        book.data[o:o + A.SAVE_SIZE] = record
        write_edited_file(args.out or android, book.data)
    else:
        if book.state(args.android_slot) != "ok":
            print(f"{android.name}: slot {args.android_slot} is empty or damaged", file=sys.stderr)
            return 2
        record = bytes(book.raw_slot(args.android_slot))[:A.SAVE_SIZE]
        chapter = sp[packs.DUMP + 8]
        if record[0x13] != chapter:
            print(f"the save belongs to scenario {record[0x13]}, {phone.name} holds scenario {chapter}", file=sys.stderr)
            return 2
        slot, lost = saves.to_phone(record, saves.World(s, chapter))
        sp[at:at + P.SLOT_SIZE] = slot
        write_edited_file(args.out or phone, sp)
    print("saved" + "".join(f"\n  not carried over: {x}" for x in lost))
    return 0


def cmd_texts(args):
    rebuild.texts(args.obb, args.dumps, args.out, args.jar, args.language)
    return 0


def cmd_songs(args):
    from ffd.bridge import songs
    from ffd.containers.obb import load_obb_as_dict
    from ffd.titles.ffsentinel import tool
    android, out = load_obb_as_dict(args.obb, mode="raw"), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for number in [int(x) for x in args.numbers.split(",")] if args.numbers else songs.NEEDED:
        name = f"sndc0_{number}.dat"
        if name not in android:
            print(f"song {number}: Android has no chiptune of it")
            continue
        b, found = songs.transcribe(android[name], number)
        (out / f"{number}_draft.mld").write_bytes(b)
        (out / f"{number}_draft.mid").write_bytes(tool("mfi").Song(b).midi())
        print(f"song {number}: {found['seconds']} s, {found['tempo']} beats a minute, notes {found['notes']}")
    return 0


def cmd_check(args):
    s = _sources(args)
    r, bad = check.round_trips(s), 0
    for whole, part in (("phone maps", "phone maps written back"), ("phone maps", "phone maps to Android and back"), ("Android maps", "Android maps written back"),
                        ("Android maps of lost chapters", "Android maps of lost chapters to the phone and back"),
                        ("Android battle scripts", "Android battle scripts to the phone and back")):
        bad += r[part] != r[whole]
        print(f"{part}: {r[part]} of {r[whole]}")
    for g in (3, 4, 5):
        if g in s.phone and len(s.phone) > 1:
            found = check.leave_one_out(s, g)
            m = found["maps"]
            share = lambda a, b: f"{100 * m[a] / max(1, m[b]):.1f} %"                            # noqa: E731
            print(f"{NAMES[g]} rebuilt without its dump: size {share('size', 'maps')}, cells {share('cells', 'cells compared')}, songs {share('song', 'maps')}, "
                  f"names {share('name', 'maps')}, commands {share('commands', 'commands compared')} equal and {share('commands of equal kind', 'commands compared')} "
                  f"of the same kind, monsters of formations {found['formations'][0]} of {found['formations'][1]}")
            bad += m["cells"] < 0.9 * m["cells compared"]
    if s.recovered:
        m = check.recovered(s)
        print(f"Finale 1 against {m['maps']} recovered maps: size {m['size']}, cells {m['cells']} of {m['cells compared']}, "
              f"commands {m['commands']} of {m['commands compared']}")
    return int(bool(bad))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    for name, run in (("build", cmd_build), ("to-android", cmd_to_android), ("check", cmd_check)):
        q = sub.add_parser(name)
        q.set_defaults(run=run)
        if name != "check":
            q.add_argument("scenarios", help='scenario numbers with commas, or "lost"' if name == "build" else "scenario numbers of dumped chapters")
            q.add_argument("--out", required=True)
            q.add_argument("--values", choices=C.tables.VALUES, default="phone")
            q.add_argument("--originals", help="ledger file that makes the way back exact (holds game data)")
        if name == "build":
            q.add_argument("--effort", type=int, default=5, help="iterations of zopfli (pip install zopfli); 0 = zlib, about 8 %% larger")
            q.add_argument("--overlay", help="folder with Android files that replace the archive's")
            q.add_argument("--songs", help="folder with songs of your own: 9_name.mld fills song 9 where no phone file has it")
        q.add_argument("--sp-dir", required=True, help="folder with the .sp dumps")
        q.add_argument("--obb", required=True, help="Android main.obb")
        q.add_argument("--jar", help="the phone's jar (some port recipes)")
        q.add_argument("--missing", choices=("stand-in", "placeholder"), default="stand-in",
                       help="pictures that no phone file or approved drawing has: Android's in the phone's style (listed for review), or a visible placeholder")
        q.add_argument("--plain-hits", action="store_true", help="a plain hit for the battle effects that no dump has (about 0.5 MB less a chapter)")
        q.add_argument("--closed", action="store_true", help="without the doors between the Finale and the earlier chapters, which only FFTrainman can open")
        q.add_argument("--no-recipes", action="store_true", help="placeholders in place of pictures from data/approved_ports.json")
        q.add_argument("--no-drafts", action="store_true", help="Android's pictures in the phone's style where only an unreviewed draft exists (data/palette_shape_candidates.json)")
        q.add_argument("--no-recovered", action="store_true", help="do not use what the Gladiators' Hall dump kept of the Finale")
        q.add_argument("--accepted", help="local/recreation/remaster: character sheets accepted in the Character review")
        q.add_argument("--accepted-pictures", help="the folder of pictures that was reviewed")
    q = sub.add_parser("rebuild", help="all lost chapters, the songs they need and the visits from the Finale in one go")
    q.set_defaults(run=cmd_rebuild)
    q.add_argument("--obb", required=True, help="your Android main.obb")
    q.add_argument("--dumps", required=True, help="the folder with your .sp dumps, under any name")
    q.add_argument("--out", required=True, help="folder for the rebuilt chapters")
    q.add_argument("--jar", help="the phone's jar (a few more pictures)")
    q.add_argument("--effort", type=int, default=0, help="5 = zopfli (pip install zopfli): about 8 %% smaller, many times slower")
    q.add_argument("--songs", help="folder with songs of your own: 9_name.mld replaces the arrangement of song 9")
    q.add_argument("--accepted", help="local/recreation/remaster: character sheets accepted in the Character review")
    q.add_argument("--accepted-pictures", help="the folder of pictures that was reviewed")
    q = sub.add_parser("texts", help="Android's texts as a language pack for FFTrainman")
    q.set_defaults(run=cmd_texts)
    q.add_argument("--obb", required=True)
    q.add_argument("--dumps", required=True, help="the folder with your .sp dumps")
    q.add_argument("--out", required=True)
    q.add_argument("--jar", help="the phone's jar (only to count)")
    q.add_argument("--language", choices=("en", "fr"), default="en", help="fr has Android's texts and none of our own")
    q = sub.add_parser("songs", help="drafts of the songs that no phone file has (needs numpy and soundfile or ffmpeg)")
    q.set_defaults(run=cmd_songs)
    q.add_argument("numbers", nargs="?", help="song numbers with commas; default: the four that the lost chapters need")
    q.add_argument("--obb", required=True)
    q.add_argument("--out", required=True)
    q = sub.add_parser("save", help="a save of a phone chapter as one of Android, or back")
    q.set_defaults(run=cmd_save)
    q.add_argument("to", choices=("android", "phone"))
    q.add_argument("--phone", required=True, help="the chapter's .sp")
    q.add_argument("--phone-slot", type=int, choices=(0, 1), default=0)
    q.add_argument("--android", required=True, help="save.bin (made when it does not exist)")
    q.add_argument("--android-slot", type=int, choices=range(15), default=0, metavar="0-14")
    q.add_argument("--out", help="write here and leave the file as it is")
    q.add_argument("--sp-dir", required=True)
    q.add_argument("--obb", required=True)
    args = p.parse_args(argv)
    if args.command not in ("songs", "save", "texts") and bool(args.accepted) != bool(args.accepted_pictures):
        p.error("--accepted and --accepted-pictures belong together")
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
