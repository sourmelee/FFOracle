"""Every text of Final Fantasy Dimensions (Android) and Legends (i-mode) as sources for the Text page.

A source is a list of records, a record holds a list of texts per language of ``LANGUAGES``. The old Japanese texts that
the ``.obb`` still carries, and what an earlier dialogue left in a scratchpad, are sources of their own."""
from __future__ import annotations

import re
import struct
from typing import Callable, Dict, List

from ...services.names import BANKS, LANGUAGES, android_names, imode_names

Records = List[List[List[str]]]
#: section of ``system_message.dat`` -> (label, texts per language)
SECTIONS = {1: ("System texts", 1), 4: ("Battle messages", 1), 3: ("Help", 1), 5: ("Characters", 1), 6: ("Commands", 2), 7: ("Items", 2),
            8: ("Jobs", 2), 9: ("Magic", 2), 10: ("Abilities", 2), 13: ("Monsters", 1), 11: ("Map names", 1), 12: ("Scenarios", 3), 15: ("Purchases", 1)}


def _japanese(rows) -> Records:
    """Records of a list that is only Japanese."""
    return [[[r] if isinstance(r, str) else list(r)] + [[] for _ in LANGUAGES[1:]] for r in rows]


def system_section(raw: bytes, section: int, per: int) -> Records:
    """A section of ``system_message.dat``: u16 count, then per language ``per`` texts (u16 length, UTF-8, 0)."""
    p = struct.unpack_from("<I", raw, 4 * section)[0]
    count, p, out = struct.unpack_from(">H", raw, p)[0], p + 2, []
    for _ in range(count):
        record = []
        for _ in LANGUAGES:
            strings = []
            for _ in range(per):
                n = struct.unpack_from(">H", raw, p)[0]
                strings.append(raw[p + 2:p + 2 + n].decode("utf-8", "replace"))
                p += 3 + n
            record.append(strings)
        out.append(record)
    return out


def _dialogue(names, scenario) -> Records:
    return [[[row[2 * k + 1], row[2 * k]] for k in range(len(LANGUAGES))] for row in names.messages(scenario)]


def _developers(names) -> Records:
    """The developers' names of songs, jingles and sounds; the English column is ours."""
    out = []
    for (bank, i), row in names.sound_names.items():
        kind = BANKS[bank].replace("_", " ").rstrip("s")
        ours = names.labels[BANKS[bank]][i]
        out.append([[f"{kind} {i}", row[1]], [f"{kind} {i}", ours], [row[2]], [row[3]], [row[4]], [row[5]] if len(row) > 5 else []])
    return out


def _battle_messages(raw) -> Records:
    """``bem.dat``: what battle scripts show; u16 count, then texts behind their length. Two dumps end with the last line of a
    longer, older list."""
    p, out = 2, []
    for _ in range(struct.unpack_from(">H", raw, 0)[0]):
        out.append(raw[p + 1:p + 1 + raw[p]].decode("cp932", "replace"))
        p += 1 + raw[p]
    return _japanese(out)


def _sysmes(raw) -> Records:
    from ...mobile.text import parse_sysmes
    return _japanese(parse_sysmes(raw))


def android_sources(data) -> Dict[str, Callable[[], Records]]:
    files = getattr(data, "obb_files", None)
    if not files:
        return {}
    names = android_names(data)
    out = {}
    for scenario in sorted(int(m[1]) for n in files if (m := re.fullmatch(r"msg(\d+)\.(?:dat|msd)", str(n).rsplit("/", 1)[-1]))):
        out[f"Dialogue {scenario}: {names.group_name(scenario)}"] = lambda s=scenario: _dialogue(names, s)
    system = names.files.get("system_message.dat")
    if system:
        for section, (label, per) in SECTIONS.items():
            out[label] = lambda s=section, k=per: system_section(system, s, k)
    if names.sound_names:
        out["Music and sounds (developers' names)"] = lambda: _developers(names)
    old = names.files.get("message.dat")
    if old:
        for scenario in range(struct.unpack_from("<I", old, 0)[0]):
            out[f"Unused: i-mode dialogue {scenario}: {names.group_name(scenario)}"] = lambda s=scenario: _japanese(
                (speaker, text) for text, speaker in _old_table(old, s)[0])
        out["Unused: Final Fantasy V, behind i-mode dialogue 14"] = lambda: _japanese(
            (speaker, text) for text, speaker in _behind(_old_table(old, 14)[1]))
    raw = names.files.get("sysmes.dat")
    if raw:
        out["Unused: i-mode system texts"] = lambda: _sysmes(raw)
    battle = names.files.get("bem.dat")
    if battle:
        out["Unused: i-mode battle messages"] = lambda: _battle_messages(battle)
    return out


def _old_table(raw, section):
    """(messages, rest) of a section of ``message.dat``."""
    from ..ffsentinel import tool
    n = struct.unpack_from("<I", raw, 0)[0]
    places = struct.unpack_from(f"<{n}I", raw, 4) + (len(raw),)
    return tool("dimensions").message_table(raw[places[section]:places[section + 1]])


def _behind(rest):
    """The messages in the rest of an older table; it begins with a whole one."""
    count = p = 0
    while p < len(rest):
        p += 1 + rest[p]
        count += 1
    from ..ffsentinel import tool
    return tool("dimensions").message_table(struct.pack(">H", count // 2) + rest)[0] if p == len(rest) else []


def imode_sources(data) -> Dict[str, Callable[[], Records]]:
    from ...mobile.tables import parse_help
    out = {}
    slots, seen = {}, set()
    for slot, files in (getattr(data, "sp_slots", None) or {}).items():
        boot = files.get("boot_data.dat") if files else None
        if boot is not None and boot not in seen:              # one of the dumps is a damaged copy of another
            seen.add(boot)
            slots[slot] = files
    for slot, files in slots.items():
        out[f"{slot}: dialogue"] = lambda f=files: _japanese((speaker, text) for text, speaker in imode_names(f).messages)
        if files.get("bem.dat"):
            out[f"{slot}: battle messages"] = lambda f=files: _battle_messages(f["bem.dat"])
    if slots:
        first = next(iter(slots.values()))
        out["Help"] = lambda: _japanese(["\n".join(page)] for page in parse_help(first["boot_data.dat"]))
    jar = {str(n).rsplit("/", 1)[-1]: b for n, b in (getattr(data, "jar_files", None) or {}).items()}
    if jar.get("sysmes.dat"):
        out["System texts"] = lambda: _sysmes(jar["sysmes.dat"])
    hall = next((files for files in slots.values() if _is_hall(files)), None)
    if hall and getattr(data, "obb_files", None):
        out['An earlier "Finale: Part 2", from Gladiators\' Hall'] = lambda: earlier_finale(hall, android_names(data))
    return out


def _is_hall(files) -> bool:
    """The chapter whose text table was written over that of Finale: Part 2."""
    from ..ffsentinel import tool
    m = tool("dimensions")
    return len(m.message_table(m.Chapter(files=files).section(14))[1]) > 1000


def earlier_finale(files, names) -> Records:
    """Messages of the earlier state next to those of today; the record number is the message number."""
    from ..ffsentinel import tool
    m = tool("dimensions")
    found, _older = tool("dimensions_lost").old_messages(m.Chapter(files=files), m.Android(files=names.files))
    now, out = names.messages(12), []
    for i in range(max(found) + 1 if found else 0):
        text, speaker = found.get(i, ("", ""))
        changed = i in found and m.squeeze(text) != m.squeeze(now[i][0])
        out.append([[speaker, text, f"now: {now[i][0]}" if changed else ""], [f"now: {now[i][2]}"] if changed else []] + [[] for _ in LANGUAGES[2:]])
    return out


def sources(data, platform="Android") -> Dict[str, Callable[[], Records]]:
    """Label -> records of everything that is loaded, the platform's own texts first."""
    android = {f"{'' if platform == 'Android' else 'Android: '}{k}": v for k, v in android_sources(data).items()}
    imode = {f"i-mode: {k}" if platform == "Android" else k: v for k, v in imode_sources(data).items()}
    return {**android, **imode} if platform == "Android" else {**imode, **android}
