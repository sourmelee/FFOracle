"""The phone game in another language: a language pack for FFTrainman from Android's texts.

Android holds every text in six languages beside the Japanese one that the phone has too, so the Japanese text is the key: 2,820 of 2,836 lines
of the dumps' stories stand at the same number in both editions, and every name of an item, spell, job, ability, command and monster is found.
The pack holds game text: it is made from the user's own ``main.obb`` and stays with them.

``FTLANG1`` NUL, u16 language length and UTF-8 code, u32 count, then by key: u8 domain, u8 chapter (255 = any), u64 key, u16 length, UTF-8.
All little-endian. The key is FNV-1a (64 bits) of the Japanese text without white space, for a numbered line followed by NUL and the number.
"""
from __future__ import annotations

import json
import re
import struct
import textwrap
import unicodedata
import zipfile
from collections import Counter
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

from . import packs, tables
from .files import DATA

MAGIC, ANY = b"FTLANG1\0", 255
LANGUAGES = {"en": 1, "fr": 2}                                  # columns of Android's tables; the phone's font has no Korean or simplified Chinese
STORY, SPEAKER, SYSTEM, BATTLE, PLACE, CHARACTER, JAPANESE_NAME, HELP = range(8)                                                               # help: a whole topic by its joined lines; Android's own help explains a touch screen                                                               # help: a whole topic by its joined lines; Android's own help explains a touch screen
NAME, DESCRIPTION = 16, 32                                      # + section of the phone's boot_data
#: section of the phone's boot_data -> (section of system_message.dat, texts a record)
NAMES = {1: (9, 12), 2: (10, 12), 3: (6, 12), 4: (7, 12), 5: (8, 12), 8: (13, 6)}
#: groups of ``data/phone_texts.json``: our own translations by key, so that no Japanese text of the game is in the repository
OWN = {"system": SYSTEM, "story": STORY, "battle": BATTLE, "help": HELP, "speaker": SPEAKER, **{f"name {n}": NAME + n for n in NAMES}, **{f"description {n}": DESCRIPTION + n for n in NAMES}}
Entries = Dict[Tuple[int, int, int], str]


def key(text: str, number: Optional[int] = None) -> int:
    kept = "".join(c for c in text.replace("\\n", "") if c not in " \n\r\t\u3000").encode("utf-8")
    h = 0xCBF29CE484222325
    for b in kept + (b"" if number is None else b"\0" + str(number).encode()):
        h = (h ^ b) * 0x100000001B3 & 0xFFFFFFFFFFFFFFFF
    return h


def clean(text: str) -> str:
    """Android's text in letters that the phone's font has."""
    text = text.replace("\\n", "\n").replace("<temp", "<tmp").replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    text = text.replace("\u2026", "...").replace("\u2014", "--").replace("\u2013", "-").replace("\u00a0", " ").replace("\u0153", "oe")
    out = []
    for c in text:
        if ord(c) > 126 and unicodedata.category(c).startswith("L") and unicodedata.normalize("NFKD", c)[0] < "\x7f":
            c = unicodedata.normalize("NFKD", c)[0]
        out.append(c)
    return "".join(out).strip(" ")


def flow(text: str) -> str:
    """Line breaks that only fit Android's wide window become spaces; those behind a sentence, a heading or a short line stay."""
    rows, out = text.split("\n"), ""
    for i, row in enumerate(rows):
        out += row
        if i + 1 < len(rows):
            soft = len(row) >= 20 and row[-1:] not in ".!?:;\"')" and rows[i + 1][:1] not in " -" and rows[i + 1]
            out += " " if soft else "\n"
    return out


def spoken(text: str) -> str:
    """A line of a speaker in battle: the name, then the words without Android's line breaks."""
    name, _, words = text.partition("\n")
    return name + "\n" + words.replace("\n", " ") if name.endswith(":") else text


def fit(text: str, shorter: Sequence[Sequence[str]], columns: int = 36, lines: int = 2) -> str:
    """A description for the phone's two lines: shorter words, one replacement after the other, until it fits."""
    def size(t: str) -> int:
        return sum(len(textwrap.wrap(row, columns, break_long_words=False)) or 1 for row in t.strip("\n").split("\n"))
    text = text.strip("\n")
    for old, new in shorter:
        if size(text) <= lines:
            break
        text = re.sub(old, new, text)
    return text


def rows(b: bytes, at: int, texts: int) -> List[List[str]]:
    n, p, out = struct.unpack_from(">H", b, at)[0], at + 2, []
    for _ in range(n):
        row = []
        for _ in range(texts):
            k = struct.unpack_from(">H", b, p)[0]
            row.append(b[p + 2:p + 2 + k].decode("utf-8", "replace"))
            p += 3 + k
        out.append(row)
    return out


def section(b: bytes, number: int, texts: int) -> List[List[str]]:
    return rows(b, struct.unpack_from("<I", b, 4 * number)[0], texts)


def _pairs(b: bytes) -> List[Tuple[str, str]]:
    """Text and speaker of section 14 of a phone's boot_data."""
    n, p, out = struct.unpack_from(">H", b, 0)[0], 2, []
    for _ in range(n):
        row = []
        for _ in range(2):
            row.append(b[p + 1:p + 1 + b[p]].decode("cp932", "replace"))
            p += 1 + b[p]
        out.append((row[0], row[1]))
    return out


def system_messages(jar) -> List[str]:
    with zipfile.ZipFile(jar) as z:
        b = z.read("sysmes.dat")
    n, p, out = struct.unpack_from(">H", b, 0)[0], 2, []
    for _ in range(n):
        k = struct.unpack_from(">H", b, p)[0]
        out.append(b[p + 2:p + 2 + k].decode("cp932", "replace"))
        p += 2 + k
    return out


def _table(out: Entries, domain: int, chapter: int, lines: Sequence[Tuple[str, str]], numbered: bool = False):
    """``lines``: (Japanese, translation) in their order. Equal Japanese texts with several translations also get their numbers."""
    wanted: Dict[int, Counter] = {}
    for ours, theirs in lines:
        if ours and theirs:
            wanted.setdefault(key(ours), Counter())[theirs] += 1
    for k, found in wanted.items():
        out.setdefault((domain, chapter, k), found.most_common(1)[0][0])
    if numbered:
        for i, (ours, theirs) in enumerate(lines):
            if ours and theirs and out[domain, chapter, key(ours)] != theirs:
                out[domain, chapter, key(ours, i)] = theirs


_NUMBER = re.compile(r"\d+(?:[.．]\d+)?")                         # also full-width digits


def _plain(number: str) -> str:
    return unicodedata.normalize("NFKC", number)


def by_pattern(lines: Sequence[Tuple[str, str]]) -> Dict[str, str]:
    """{Japanese text with its numbers taken out: translation with places for them}, where each number of the translation is one of the original's."""
    out: Dict[str, str] = {}
    for ours, theirs in lines:
        numbers = [_plain(n) for n in _NUMBER.findall(ours)]
        said = _NUMBER.findall(theirs)
        if not numbers or not theirs or len(set(numbers)) != len(numbers) or any(_plain(n) not in numbers for n in said):
            continue
        out.setdefault(_NUMBER.sub("#", re.sub(r"[\s\u3000]", "", ours)), _NUMBER.sub(lambda m: "{%d}" % numbers.index(_plain(m[0])), theirs.replace("{", "(").replace("}", ")")))
    return out


def fill(patterns: Mapping[str, str], text: str) -> Optional[str]:
    form = patterns.get(_NUMBER.sub("#", re.sub(r"[\s\u3000]", "", text)))
    return None if form is None else form.format(*[_plain(n) for n in _NUMBER.findall(text)])


_STAT, _SAID = re.compile(r"([^\d\s\u3000]+?)(\d+)"), re.compile(r"([A-Z][A-Z. ]*?) (\d+)")


class Parts:
    """Descriptions of equipment, put together from the parts that Android's pairs teach: "攻撃６５ 炎属性" is "ATK 65" and "Element: Fire."."""

    def __init__(self, lines: Sequence[Tuple[str, str]], more: Optional[Mapping[str, str]] = None):
        stats: Dict[str, Counter] = {}
        rest: Dict[str, Counter] = {}
        for ours, theirs in lines:
            a, b = self._cut(ours)
            said = _SAID.findall(theirs)
            left = [x.strip() for x in re.split(r"(?<=[.])(?<!vs[.])\s+|\n", _SAID.sub("", theirs)) if x.strip()]
            if [n for _w, n in a] == [n for _w, n in said]:
                for (word, _n), (name, _m) in zip(a, said):
                    stats.setdefault(word, Counter())[name] += 1
                if len(b) == len(left):
                    for part, text in zip(b, left):
                        rest.setdefault(part, Counter())[text] += 1
        self.stats, self.rest = ({w: c.most_common(1)[0][0] for w, c in t.items()} for t in (stats, rest))
        self.rest = {**(more or {}), **self.rest}
        self.foes = {w[:-3]: t[len("Strong vs. "):].rstrip(".") for w, t in self.rest.items() if w.endswith("に有効") and t.startswith("Strong vs. ") and "・" not in w}

    @staticmethod
    def _cut(text: str) -> Tuple[List[Tuple[str, str]], List[str]]:
        stats, rest = [], []
        for part in re.split(r"[\s\u3000]+", text.strip()):
            m = _STAT.fullmatch(part)
            if m:
                stats.append((m[1], _plain(m[2])))
            elif part:
                rest.append(part)
        return stats, rest

    def say(self, text: str) -> Optional[str]:
        stats, rest = self._cut(text)
        said = []
        for part in rest:
            foes = part[:-3].split("・") if part.endswith("に有効") else ()
            t = self.rest.get(part) or ("Strong vs. " + " and ".join(self.foes[f] for f in foes) + "." if foes and all(f in self.foes for f in foes) else None)
            if t is None:
                return None
            said.append(t)
        if not (stats or said) or any(w not in self.stats for w, _n in stats):
            return None
        return "\n".join(x for x in (" ".join(f"{self.stats[w]} {n}" for w, n in stats), " ".join(said)) if x)


def entries(android: Mapping[str, bytes], dumps, jar=None, language: str = "en", report: Optional[dict] = None) -> Entries:
    from .chapter import old_messages
    k, out, system = LANGUAGES[language], {}, android["system_message.dat"]
    own = json.loads((DATA / "phone_texts.json").read_text(encoding="utf-8")).get(language, {}) if (DATA / "phone_texts.json").is_file() else {}
    for name, texts in own.items():                                                            # what only the phone says, or Android says at too great a length
        if name in OWN:
            for h, text in texts.items():
                out[OWN[name], ANY, int(h, 16)] = text
    seen: Dict[str, List[int]] = {}
    everywhere: List[Tuple[str, str]] = []
    pending: List[Tuple[int, List[str]]] = []

    def count(name: str, texts):
        for found in texts:
            seen.setdefault(name, [0, 0])[0 if found else 1] += 1

    for chapter in range(16):
        name = f"msg{chapter}.dat"
        if name not in android:
            continue
        theirs = rows(android[name], 0, 12)
        lines = [(r[0], flow(clean(r[2 * k]))) for r in theirs]
        old = [t for t, _s in old_messages(android["message.dat"], chapter)] if "message.dat" in android else []
        mine = [t for t, _s in _pairs(packs.read_boot(dumps[chapter][1]["boot_data.dat"])[14])] if chapter in dumps else []
        for phone in (mine, old):                                                             # the phone's wording first, by number
            _table(out, STORY, chapter, [(phone[i] if i < len(phone) else "", lines[i][1]) for i in range(len(lines))], True)
        _table(out, STORY, chapter, lines, True)
        speakers = [(r[1], clean(r[2 * k + 1])) for r in theirs]
        _table(out, SPEAKER, ANY, speakers)
        everywhere.extend(lines)
        if mine:
            pending.append((chapter, mine))
    _table(out, SYSTEM, ANY, [(r[0], clean(r[k])) for r in section(system, 1, 6)])
    _table(out, BATTLE, ANY, [(r[0], spoken(clean(r[k]))) for r in section(system, 4, 6)])
    _table(out, PLACE, ANY, [(r[0], clean(r[k]).replace("\n", " ")) for r in section(system, 11, 6)])
    people = [(r[0], clean(r[k])) for r in section(system, 5, 6)]
    _table(out, CHARACTER, ANY, people)
    _table(out, JAPANESE_NAME, ANY, [(b, a) for a, b in people])
    _table(out, STORY, ANY, everywhere)                                                        # lines that another chapter has too
    for _before, f in dumps.values():                                                          # guests stand only among the speakers
        for row, _body in tables.read_party(f["chara_set.dat"])[0]:
            name = row[1:].decode("cp932", "replace")
            said = out.get((SPEAKER, ANY, key(name)))
            if name and said and out.setdefault((CHARACTER, ANY, key(name)), said) == said:
                out.setdefault((JAPANESE_NAME, ANY, key(said)), name)
    names, texts_ = [], []
    for phone, (number, texts) in NAMES.items():
        found = section(system, number, texts)
        names.append([(r[0], clean(r[k * texts // 6]).replace(" Lv. ", " Lv")) for r in found])                                # fifteen letters fit
        _table(out, NAME + phone, ANY, names[-1])
        if texts == 12:
            texts_.append([(r[1], flow(clean(r[2 * k + 1]))) for r in found])
            _table(out, DESCRIPTION + phone, ANY, texts_[-1])
    names, texts_ = [x for t in names for x in t], [x for t in texts_ for x in t]
    any_name, any_text, forms, parts = dict(reversed(names)), dict(reversed(texts_)), by_pattern(texts_), Parts(texts_, own.get("parts"))

    def also(domain: int, text: str, *others):
        """A text of a dump that Android has elsewhere, or with other numbers in it."""
        if text and (domain, ANY, key(text)) not in out:
            found = next((x for x in (o(text) for o in others) if x), None)
            if found:
                out[domain, ANY, key(text)] = found

    for g, (_before, f) in dumps.items():                                                      # how much of the phone's texts is covered
        boot = packs.read_boot(f["boot_data.dat"])
        for phone in NAMES:
            if phone == 1 and g == 0:                                                         # an older list
                continue
            for r in tables.read_records(boot[phone], phone)[0]:
                if r:
                    b = r[0]
                    name = b[1:1 + b[0]].decode("cp932", "replace")
                    also(NAME + phone, name, any_name.get)
                    if name:
                        count("names", [(NAME + phone, ANY, key(name)) in out])
                    if tables.RECORDS[phone][0] > 1 and len(b) > 2 + b[0]:
                        text = b[2 + b[0]:].decode("cp932", "replace")
                        also(DESCRIPTION + phone, text, any_text.get, lambda t: fill(forms, t), parts.say if language == "en" else lambda t: None)
                        count("descriptions", [(DESCRIPTION + phone, ANY, key(text)) in out])
        for t in tables.read_battle_texts(f["bem.dat"]):
            also(BATTLE, t.decode("cp932", "replace"), any_name.get)
        count("battle texts", [(BATTLE, ANY, key(t.decode("cp932", "replace"))) in out for t in tables.read_battle_texts(f["bem.dat"]) if t])
    for chapter, mine in pending:
        count("story", [(STORY, chapter, key(t)) in out or (STORY, ANY, key(t)) in out for t in mine if t])
    if jar:
        count("system texts", [(SYSTEM, ANY, key(t)) in out for t in system_messages(jar) if t.strip()])
    for (domain, chapter, k), text in out.items():
        if DESCRIPTION < domain < DESCRIPTION + 16:
            out[domain, chapter, k] = fit(text, own.get("shorter", ()))
    if report is not None:
        report.update({name: tuple(v) for name, v in seen.items()})
    return out


def write(found: Entries, language: str) -> bytes:
    out = [MAGIC, struct.pack("<H", len(language)), language.encode(), struct.pack("<I", len(found))]
    for (domain, chapter, k), text in sorted(found.items()):
        b = text.encode("utf-8")
        out.append(struct.pack("<BBQH", domain, chapter, k, len(b)) + b)
    return b"".join(out)


def read(b: bytes) -> Tuple[str, Entries]:
    if b[:8] != MAGIC:
        raise ValueError("no language pack")
    n = struct.unpack_from("<H", b, 8)[0]
    language, p = b[10:10 + n].decode(), 10 + n
    count, p, out = struct.unpack_from("<I", b, p)[0], p + 4, {}
    for _ in range(count):
        domain, chapter, k, size = struct.unpack_from("<BBQH", b, p)
        out[domain, chapter, k] = b[p + 12:p + 12 + size].decode("utf-8")
        p += 12 + size
    if p != len(b):
        raise ValueError(f"{len(b) - p} bytes left")
    return language, out
