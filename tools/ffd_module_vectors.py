#!/usr/bin/env python3
"""Vectors for FFSeraph's providers of Final Fantasy Dimensions in its neutral core (``ffd-levels``, ``ffd-jobs``, ``ffd-abilities``, ``ffd-equipment``).

    python tools/ffd_module_vectors.py --program OUT                      the original program's own answers
    python tools/ffd_module_vectors.py MODULE [--out OUT] [--cases 300] [--seed 7]
    python tools/ffd_module_vectors.py --example FOLDER --like MODULE     a small module with made-up tables of the same names

**--program** rewrites ``tests/fixtures/job_oracle_vectors.json``, the cells and lists of ``menu_ability_vectors.json`` and what is worn of
``menu_equip_vectors.json`` and ``battle_oracle_vectors.json`` (what ``libjniproxy.so`` itself answered under the ARM oracle on made-up tables;
``tools/job_oracle.py``, ``ability_oracle.py``, ``menu_oracle.py``, ``battle_oracle.py``) as lines of whole numbers for ``seraph_neutral_ffd_tests``. **MODULE** asks this repository's reference
(``ffd.jobs.progression``, ``ffd.menus.ability``, ``ffd.menus.equip``, equal to the program on those vectors) about a module's own tables: the made-up ones of ``--example``, or
your built ``modules/ffd`` on your machine. ``--like`` lends the example its map, sheet of tiles and figure.

A line is a case: who is asked, the question, what goes in, ``=``, what must come out. A list stands as its length and its members.

    program gains FLAGS (COST KIND WHAT)*20 LEVEL MOST POINTS MORE [KNOWN*] [ABILITY*] [SPELL*] = ROSE LEVEL POINTS [KIND WHAT ...] [ABILITY*] [SPELL*]
        KNOWN: abilities the whole party has learned, which count as known
    program may FLAGS (COST KIND WHAT)*20 LEVEL MOST = 0 or 1
    program worth HP MP STAT SHARE*7 JOBLEVEL OWN*7 = VALUE*7
    program slots NUMBER SLOTS FLAGS (COST KIND WHAT)*20 LEVEL = SLOTS
    program innate INNATE*6 [FAMILY STEP FLAGS ...] [LEARNED*] = [ABILITY*]
    program selects [COST FAMILY STEP COMMAND RANKS FLAGS ...] [MASK*] [LEARNED*] [CANDIDATE*] = [CHOSEN*] OPENS*20 [COMMAND*]
    program mastered SIDE [FLAGS SIDE LEVEL ...] = 0 or 1
    program sets COUNT CELL*6 AT ABILITY [A*7 ...] = 0 or 1, CELL*6      joins COUNT CELL*6 ABILITY [A*7 ...] = 0 or 1, CELL*6
    program releases COUNT CELL*6 AT = CELL*6                         fits COUNT AT ABILITY [A*7 ...] = 0 or 1
    program above COUNT CELL*6 AT ABILITY [A*7 ...] = PLACE or -1, CELL*6
    program lists COMMANDSONLY [A*7 ...] [LEARNED*] = [ABILITY*]
    program sorts ORDER [A*7 ...] TAUGHT*400 [ABILITY*] = [ABILITY*]     TAUGHT: job for job, level for level, -1 no ability
    program covers [INNATE*] COUNT CELL*6 [A*7 ...] [ABILITY*] = 0 or 1 for each
        A*7: COST FAMILY STEP COMMAND FLAGS GROUP KIND, for every ability from number 0 on
    program maywear WHO THINGS WORN*5 PART ITEM INBATTLE = 0 or 1                program open WHO THINGS WORN*5 PART = 0 or 1
    program holdsboth WHO THINGS ITEM = 0 or 1                                   program shown ATTACK STRENGTH LEVEL = NUMBER
    program wears WHO THINGS WORN*5 BAG PART ITEM = 0 or 1, WORN*5 BAG           program takesoff WHO THINGS WORN*5 BAG PART = 0 or 1, WORN*5 BAG
    program strips WHO THINGS WORN*5 BAG = 0 or 1, WORN*5 BAG                    program canstrip WHO THINGS WORN*5 BAG = 0 or 1
    program arranges WHO THINGS WORN*5 BAG PART HOW = [ITEM*]                    program strongest WHO THINGS WORN*5 BAG = 0 or 1, WORN*5 BAG
    program counts WHO THINGS WORN*5 LEVEL BASE*7 REMEMBERED*5 [LIFTS PLAIN HUNDREDTHS ...] NEVER EFFECT*32
        = VALUE*7 ATTACK ACCURACY GUARD*4 HITSWITH WEAKTO HALVES NOTHINGFROM HEALEDBY STRONGAGAINST GUARDSAGAINST GIVES KEEPSOUT ALWAYS EFFECT*32 (KIND ATTACK ACCURACY)*2
        WHO: KINDS CLASS MARKS FIXED LEFTHANDED                                  BAG: [SLOT ITEM*] [ITEM COUNT ...]
        THINGS: [ITEM KIND MARKS JOBS STRENGTH*4 LIFT*5 ELEMENT HALF NONE ABSORBED RACE STATUS ALWAYS EFFECT MUCH GIVENMARKS ...]
    program level [TOTAL*] EXPERIENCE = INDEX              program adds [TOTAL*] EXPERIENCE MORE = EXPERIENCE

    ffd-levels start C = LEVEL EXPERIENCE OWN*7            ffd-levels experience C LEVEL = E      ffd-levels level C E = LEVEL
    ffd-levels gain C EXPERIENCE MORE = EXPERIENCE LEVEL ROSE
    ffd-jobs start C = JOB MOST CHANGES [ABILITY*] [SPELL*]
    ffd-jobs offers C [KNOWN JOB*] = [JOB*]                ffd-jobs lessons J = (COST KIND WHAT)*20, nothing without levels
    ffd-jobs worth C LEVEL JOB JOBLEVEL ADDED*7 = VALUE*7 SLOTS
    ffd-jobs gain C JOB LEVEL MOST POINTS MORE [ABILITY*] [SPELL*] = LEVEL POINTS LEVELS [KIND WHAT ...] [ABILITY*] [SPELL*]
    ffd-jobs takes C JOB JOBLEVEL*20 [KNOWN JOB*] [ABILITY*] [SPELL*] = [ABILITY*] [SPELL*]
    ffd-jobs innate C JOB [ABILITY*] = [INNATE*]
    ffd-abilities start C = CELL*6                         ffd-abilities offers C ORDER [ABILITY*] = [ABILITY*]
    ffd-abilities sets C JOB JOBLEVEL [ABILITY*] [PLACE ABILITY ...] = CELL*6 BEGINS...     what the page does with each choice; ABILITY -1 empties
    ffd-abilities active C JOB JOBLEVEL [ABILITY*] CELL*6 [ASKED*] = 0 or 1 for each
    ffd-abilities worth C LEVEL JOB JOBLEVEL [ABILITY*] [SPELL*] CELL*6 = VALUE*7 [COMMAND*]
    ffd-equipment start C = WORN*5
    ffd-equipment offers C JOB CELL*6 WORN*5 PART ORDER [ITEM*] = [ITEM*]        ORDER 0 to 2 of the screen; those of the bag that go there
    ffd-equipment wear C JOB CELL*6 WORN*5 [ITEM COUNT ...] PART ITEM = 0 or 1, WORN*5 [ITEM COUNT ...]     ITEM 0 takes off; a refusal changes nothing
    ffd-equipment strongest C JOB CELL*6 WORN*5 [ITEM COUNT ...] = 0 or 1, WORN*5 [ITEM COUNT ...]
    ffd-equipment worth C LEVEL JOB JOBLEVEL [ABILITY*] [SPELL*] CELL*6 WORN*5 = VALUE*7 SHOWNATTACK ACCURACY GUARD*4 [COMMAND*]
Values: hp, mp, strength, speed, vitality, intellect, mind. Guards: defence, evasion, magic defence, magic evasion.
"""
from __future__ import annotations

import argparse
import json
import random
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ffd.battle import actor as B  # noqa: E402
from ffd.battle.derive import member_equip_status  # noqa: E402
from ffd.battle.vectors import unruns  # noqa: E402
from ffd.jobs import passives as E  # noqa: E402
from ffd.jobs import progression as P  # noqa: E402
from ffd.menus import ability as A  # noqa: E402
from ffd.menus import ability_vectors as AV  # noqa: E402
from ffd.menus import equip as Q  # noqa: E402
from ffd.menus import vectors as QV  # noqa: E402
from ffd.menus import use as U  # noqa: E402

CHECKER = ROOT / "ffd" / "titles" / "ffsentinel" / "tools" / "module_check.py"
PROGRAM = ROOT / "tests" / "fixtures" / "job_oracle_vectors.json"
CELLS = ROOT / "tests" / "fixtures" / "menu_ability_vectors.json"
WORN = ROOT / "tests" / "fixtures" / "menu_equip_vectors.json"
BATTLE = ROOT / "tests" / "fixtures" / "battle_oracle_vectors.json"
REMEMBERED = [10] * 5                                    # what Recollect knows in a new game (InitGameData)
OWN = ("hp", "mp", "strength", "speed", "vitality", "intellect", "mind")
SHARES = ("hp_pct", "mp_pct", "str_pct", "spd_pct", "vit_pct", "int_pct", "mnd_pct")
PLACES = ("right_hand", "left_hand", "head", "body", "accessory")
HELD = P.MEMBER_JOB_SLOTS


def row(values) -> list:
    values = list(values)
    return [len(values), *values]


def pairs(values) -> list:
    values = [x for pair in values for x in pair]
    return [len(values), *values]


def line(who, question, given, answer) -> str:
    return f"{who} {question} {' '.join(str(int(x)) for x in given)} = {' '.join(str(int(x)) for x in answer)}".rstrip()


# ---------------------------------------------------------------- the program
def lessons(job) -> list:
    return [x for entry in job[6] for x in entry]


def from_program() -> list[str]:
    out = []
    for c in json.loads(PROGRAM.read_text(encoding="utf-8"))["cases"]:
        fn = c["fn"]
        if fn in ("AddAp", "IsMemberAddApEnable", "SetJobStatus"):
            m = c["member"]
            number = m["job"]
            job, level = c["jobs"][number], m["lv"][number]
        if fn == "AddAp":
            after = c["after"]
            out.append(line("program", "gains", [job[8], *lessons(job), level, m["cap"][number], m["ap"][number], c["ap"], *row(c["shared"]), *row(m["ab"]), *row(m["mg"])],
                            [c["ret"], after["lv"][number], after["ap"][number], *pairs(c["learned"]), *row(after["ab"]), *row(after["mg"])]))
        elif fn == "IsMemberAddApEnable":
            out.append(line("program", "may", [job[8], *lessons(job), level, m["cap"][number]], [c["ret"]]))
        elif fn == "SetJobStatus":
            hp, mp, stat, _exp = c["rows"][c["level_index"]]
            b = {int(k, 16): v for k, v in c["bonus"].items()}
            own = [b[0x3C] + b[0x40], b[0x3E] + b[0x42], *(b[k] for k in range(0x44, 0x4E, 2))]
            for at, answer in ((level if job[8] & 1 else 0, c["final"]), (0, c["plain"])):
                out.append(line("program", "worth", [hp, mp, stat, *job[2], at, *own], answer))
            out.append(line("program", "slots", [number, job[4], job[8], *lessons(job), level], [c["capacity"]]))
            out.append(line("program", "level", [*row(r[3] for r in c["rows"]), c["exp"]], [c["level_index"]]))
        elif fn == "InitMemberAbilitySlot":
            job = c["jobs"][c["member"]["job"]]
            out.append(line("program", "innate", [*job[5], *row(x for d in c["defs"] for x in (d[1], d[2], d[5])), *row(sorted({*c["shared"], *c["member"]["ab"]}))], row(c["innate"])))
        elif fn == "Passives":
            known = {c["magic"][s][0] for s in c["known_magic"]}
            asked = [1, *c["innate"], *c["slots"][:c["capacity"]], *c["item_abilities"],
                     *(u for u, d in enumerate(c["defs"]) if d[5] & 1 and d[3] and any(c["cmds"][d[3]] >> (k & 31) & 1 for k in known))]
            out.append(line("program", "selects", [*row(x for d in c["defs"] for x in d), *row(c["cmds"]), *row(c["learned"]), *row(asked)],
                            [*row(c["selected"]), *c["levels"], *row(c["commands"])]))
        elif fn == "IsJobAllMaster" and c["member"]["sys"]:
            out.append(line("program", "mastered", [c["member"]["side"], *row(x for j, level in zip(c["jobs"], c["member"]["lv"]) for x in (j[8], j[0], level))], [c["ret"]]))
        elif fn in ("AddExp", "LevelUp") and 0 <= c["slot"] < (9 if fn == "AddExp" else 8):
            who = P.party_member_index(c["party"], c["side"], c["slot"])
            if who == -1:
                continue
            exp, level = c["members"][str(who)]
            if fn == "AddExp":
                out.append(line("program", "adds", [*row(c["thresholds"]), exp, c["gained"]], [c["exp_after"][str(who)]]))
            elif who < 24:
                level -= 256 if level & 128 else 0
                index = P.level_of_exp(c["thresholds"], exp)
                assert int(index > level) == c["ret"]                       # the program's answer: it rose
                out.append(line("program", "level", [*row(c["thresholds"]), exp], [index]))
    return out


def cells_of_program() -> list[str]:
    """The same for the cells and the lists of the Ability screen; each case is played on the model and must be the program's own."""
    out = []
    for c in json.loads(PROGRAM.read_text(encoding="utf-8"))["cases"]:
        if c["fn"] == "CreateMemberSelectAbilityList":
            defs = [x for cost, family, step, command, _rank, flags in c["defs"] for x in (cost, family, step, command, flags, 0, 0)]
            out.append(line("program", "lists", [c["commands_only"], *row(defs), *row(c["learned"])], row(c["list"])))
    for c in json.loads(CELLS.read_text(encoding="utf-8"))["cases"]:
        case, a = c["case"], c["args"]
        if case not in ("setslot", "addslot", "release", "fits", "upper", "sellist", "sortlist", "setcheck"):
            continue
        ok, wrong = AV.replay(c)
        assert ok, wrong
        before, (after, ret) = AV.decode_world(c["state"]), AV.run(c)
        m, count = before.m(a["chara"]), before.slots(before.m(a["chara"]))
        cells = lambda w: [w.cell(m, k) for k in range(A.CELLS)]
        many = min(len(before.abilities) // A.ABIL_SIZE, max(before.n_abilities(), a.get("aid", 0) + 1, 0x80))
        defs = row(before.ab8(i, off) for i in range(many) for off in (A.A_COST, A.A_CATEGORY, A.A_PRIORITY, A.A_CMD, A.A_FLAGS, A.A_SORT, A.A_SORT_FLAGS))
        listed = lambda w: [int.from_bytes(w.gc[A.SEL_LIST + 4 * i:A.SEL_LIST + 4 * i + 4], "little", signed=True) for i in range(int.from_bytes(w.gc[A.SEL_LIST_N:A.SEL_LIST_N + 4], "little"))]
        if "cell" in a and not -1 <= a["cell"] < A.CELLS or count > A.CELLS or any(not 0 <= x < many for x in listed(before)) and case in ("sortlist", "setcheck"):
            continue                                                            # beyond the six cells the program writes into its neighbours
        if case == "setslot":
            out.append(line("program", "sets", [count, *cells(before), a["cell"], a["aid"], *defs], [ret, *cells(after)]))
        elif case == "addslot":
            out.append(line("program", "joins", [count, *cells(before), a["aid"], *defs], [ret, *cells(after)]))
        elif case == "release" and a["cell"] >= 0:
            out.append(line("program", "releases", [count, *cells(before), a["cell"]], cells(after)))
        elif case == "fits":
            out.append(line("program", "fits", [count, a["cell"], a["aid"], *defs], [ret]))
        elif case == "upper" and a["cell"] >= 0:
            out.append(line("program", "above", [count, *cells(before), a["cell"], a["aid"], *defs], [ret, *cells(after)]))
        elif case == "sellist":
            names = [i for i in range(min(0x80, before.n_abilities())) if before.learned_ability(m, i)]
            out.append(line("program", "lists", [a["commands"], *row([x for i in range(before.n_abilities()) for x in defs[1 + 7 * i:8 + 7 * i]]), *row(names)], row(listed(after))))
        elif case == "sortlist":
            taught = [before.job16(j, A.J_LEARN_ID + 2 * k) if before.job8(j, A.J_LEARN_KIND + k) == 1 else -1 for j in range(20) for k in range(20)]
            out.append(line("program", "sorts", [a["mode"], *defs, *taught, *row(listed(before))], row(listed(after))))
        elif case == "setcheck":
            innate = [int.from_bytes(before.gc[m + A.M_INNATE + 2 * k:m + A.M_INNATE + 2 * k + 2], "little", signed=True) for k in range(max(0, before.innate_n(m)))]
            asked = [x for x in listed(before) if x > 0]
            out.append(line("program", "covers", [*row(innate), count, *cells(before), *defs, *row(asked)], [A.is_ability_set_check(after, x) for x in asked]))
    return out


def thing(number: int, item, marks: int = 0) -> list:
    """An item (``ffd.battle.actor.Item``) as the lines have it; ``marks``: what the ability it brings says about what may be worn."""
    b = item.b
    return [number, item.type, item.flags, item.u32(0x5C), *(item.get(0x38 + 2 * k, "i16") for k in range(4)), *(item.get(0x40 + 2 * k, "i16") for k in range(5)),
            b[0x29] if 0x10 <= item.type < 0x18 else b[0x28], b[0x2A], b[0x2B], b[0x2C], b[0x31], item.get(0x2E, "i16"), item.u32(0x34), item.get(0x4A, "u16"), item.get(0x4C, "i16"), marks]


def totals(m) -> list:
    """What SetMemberEquipStatus leaves of a member, in the order of the lines ``counts``."""
    return [*(m.i32(0x1F0 + 4 * k) for k in range(7)), m.i32(0x20C), m.i32(0x210), *(m.i32(at) for at in (0x214, 0x218, 0x21C, 0x220)),
            *(m.get(at, "u16") for at in (0x244, 0x246, 0x248, 0x24A, 0x24C, 0x24E, 0x252)), *(m.u32(at) for at in (0x254, 0x25C, 0x260)),
            *(m.i32(0x138 + 4 * k) for k in range(32)), *(m.get(at + 2 * h, "i16") for h in range(2) for at in (0x240, 0x224, 0x228))]


def worn_of_program() -> list[str]:
    """What the program says about what is worn: the routines of the Equip screen, and SetMemberEquipStatus with its battle totals."""
    out = []
    for c in json.loads(WORN.read_text(encoding="utf-8"))["cases"]:
        case, a = c["case"], c["args"]
        if case not in ("isequip", "partequip", "bothhand", "equip", "unequip", "takeoff", "cantakeoff", "sort", "strong", "viewatc"):
            continue
        ok, wrong = QV.replay(c)
        assert ok, wrong
        before, (after, ret) = QV.decode_world(c["state"]), QV.run(c)
        gc = before.gc
        chara = before.party_member(a["pos"]) if case == "takeoff" else a["chara"]
        if case in ("isequip", "equip", "unequip") and not (0 <= chara < Q.MEMBERS and 0 <= a["part"] < 5) or gc[before.m(chara) + Q.M_INDEX] != chara and case in ("takeoff", "strong"):
            continue                                                            # a record that names another member
        m = before.m(chara)
        if case == "viewatc":
            level = int.from_bytes(gc[m + Q.M_LEVEL:m + Q.M_LEVEL + 1], "little", signed=True) + 1
            out.append(line("program", "shown", [Q._i32(gc, m + Q.M_ATK), Q._i32(gc, m + Q.M_STR), level], [ret]))
            continue
        kinds, marks = Q._u32(gc, m + Q.M_TYPES), gc[m + Q.M_FLAGS]
        passive = before.passive.get(chara, Q.Passive())
        if case == "strong":                                                    # it reckons them anew once all is taken off
            kinds, marks = Q._u32(before.jobs, Q.JOB_SIZE * gc[m + Q.M_JOB] + Q.JOB_TYPES) | passive.types, passive.f12c & 0xFF
        who = [kinds, before.equip_class(chara) & 31, marks, Q._u32(gc, m + Q.M_LOCK) & 31, int(gc[m + Q.M_HAND] == 1)]
        worn = lambda w: [w.slot(chara, k) for k in range(5)]
        slots = [before.bag_slot(k) for k in range(Q.BAG_SLOTS)]
        used = sorted({x for x in (*worn(before), *slots, a.get("item", 0)) if x > 0})
        if any(x >= Q.ITEM_COUNT for x in used) or min(worn(before)) < 0:
            continue
        things = row(x for i in used for x in thing(i, before.item(i), passive.item_f12c.get(i, 0) if case == "strong" else 0))

        def bag(w):
            lie = [w.bag_slot(k) for k in range(Q.BAG_SLOTS)]
            while lie and not lie[-1]:
                lie.pop()
            return [*row(lie), *pairs((i, w.count(i)) for i in used)]

        given = [*who, *things, *worn(before)]
        if case == "isequip":
            out.append(line("program", "maywear", [*given, a["part"], a["item"], a["battle"]], [ret]))
        elif case == "partequip":
            out.append(line("program", "open", [*given, a["part"]], [ret]))
        elif case == "bothhand":
            if 0 <= a["part"] < 2 and worn(before)[a["part"]]:
                out.append(line("program", "holdsboth", [*who, *things, worn(before)[a["part"]]], [ret]))
        elif case == "equip":
            out.append(line("program", "wears", [*given, *bag(before), a["part"], a["item"]], [ret, *worn(after), *bag(after)]))
        elif case == "unequip":
            out.append(line("program", "takesoff", [*given, *bag(before), a["part"]], [ret, *worn(after), *bag(after)]))
        elif case == "takeoff":
            out.append(line("program", "strips", [*given, *bag(before)], [1 - ret, *worn(after), *bag(after)]))
        elif case == "cantakeoff":
            out.append(line("program", "canstrip", [*given, *bag(before)], [ret]))
        elif case == "sort":
            out.append(line("program", "arranges", [*given, *bag(before), a["part"], a["flags"]], row(x for x in Q.list_ids(after) if x)))
        elif case == "strong":
            out.append(line("program", "strongest", [*given, *bag(before)], [ret, *worn(after), *bag(after)]))
    for c in json.loads(BATTLE.read_text(encoding="utf-8"))["equip"]:
        s = c["state"]
        m = B.Member(unruns(s["member"], 0x4C4))
        items = {int(i): B.Item(unruns(b, 0x60)) for i, b in s["items"].items()}
        worn = [m.get(0x4E + 2 * k, "i16") for k in range(5)]
        chosen = [m.get(0x312 + 2 * k, "i16") for k in range(max(0, m.get(0x310, "i16")))]
        level, base = m.get(0x114, "i8") + 1, [m.i32(0x1D4 + 4 * k) for k in range(7)]
        given = [0, 0, s["flags12c"] & 0xFF, 0, int(m.b[0x33] == 1), *row(x for i in sorted(set(worn) - {0}) for x in thing(i, items[i])), *worn, level, *base, *s["recollect"],
                 *row(x for i in chosen for x in s["abilities"][str(i)][:3]), s["f124"], *(s["mods"].get(str(k), 0) for k in range(32))]
        for at, changed in c["expect"]["member"]:
            m.b[at:at + len(changed) // 2] = bytes.fromhex(changed)
        out.append(line("program", "counts", given, totals(m)))
    return out


# ------------------------------------------------------- the reference on a module
class Module:
    def __init__(self, folder: Path):
        rows = lambda name: json.loads((folder / "tables" / f"{name}.json").read_text(encoding="utf-8"))["rows"]
        self.people, self.levels, self.magic = rows("characters"), rows("levels"), rows("magic")
        self.totals = [r["exp"] for r in self.levels]
        self.jobs = [P.JobRecord(i, "", r["side_mask"], (0, 0, 0, 0), 0, tuple(r[k] for k in SHARES), 0, r["base_slots"], tuple(r[f"innate_{k}"] for k in range(1, 7)),
                                 tuple(P.LearnEntry(r[f"ap_{k}"], r[f"learn_kind_{k}"], r[f"learn_{k}"]) for k in range(1, 21)), r["menu_order"], r["job_flags"])
                     for i, r in enumerate(rows("jobs"))]
        self.abilities = [P.AbilityDef(i, "", r["cost"], r["stat_mask"], r["stat_flat"], r["stat_pct"], r["category"], r["priority"], r["command"], r["rank"], r["equip_types"], r["flags124"], r["flags12c"],
                                       r["flags130"], (0, 0), (0, 0), r["sort_group"], r["sort_flags"]) for i, r in enumerate(rows("abilities"))]
        # the same tables as the Ability screen's model reads them
        self.world = w = A.AbilityWorld(jobs=bytearray(A.JOB_SIZE * max(20, len(self.jobs))), abilities=bytearray(A.ABIL_SIZE * max(0x80, len(self.abilities))))
        w.gc[U.ABIL_COUNT:U.ABIL_COUNT + 4] = len(self.abilities).to_bytes(4, "little")
        for i, d in enumerate(self.abilities):
            for off, v in ((A.A_COST, d.cost), (A.A_CATEGORY, d.category), (A.A_PRIORITY, d.priority), (A.A_CMD, d.command), (A.A_FLAGS, d.flags130), (A.A_SORT, d.sort_group), (A.A_SORT_FLAGS, d.sort_flags)):
                w.abilities[A.ABIL_SIZE * i + off] = v & 0xFF
        for j, J in enumerate(self.jobs):
            for k, e in enumerate(J.learn):
                w.jobs[A.JOB_SIZE * j + A.J_LEARN_KIND + k] = e.kind
                w.jobs[A.JOB_SIZE * j + A.J_LEARN_ID + 2 * k:A.JOB_SIZE * j + A.J_LEARN_ID + 2 * k + 2] = (e.ident & 0xFFFF).to_bytes(2, "little")
        self.items = [self.as_item(r) for r in rows("items")]
        self.wearing = [(r["equip_type_mask"], r["equip_class"]) for r in rows("jobs")]
        self.commands = [P.CommandDef(i, "", 0, 0, 0, 0, 0, 0, 0, 0, r["category_mask"], 0, 0, 0, 0, 0, 0) for i, r in enumerate(rows("commands"))]
        self.links = [(r["magic"], r["known_with"]) for r in rows("magic_links")]
        self.most = rows("scenarios")[0]["start_job_cap"]

    def knows(self, learned, spell) -> bool:
        """IsMagicLearn without the party's shared spells: learned, or through a spell it goes with."""
        if not 0 <= spell < 256:
            return False
        if spell in learned:
            return True
        return spell < len(self.magic) and 1 <= self.magic[spell]["school"] <= 13 and any(self.knows(learned, w) for s, w in self.links if s == spell)

    def member(self, job, levels=(), most=(), points=0, abilities=(), spells=()):
        m = P.MemberProgress(job=job, abilities=set(abilities), magic=set(spells))
        m.job_levels, m.job_caps = list(levels) or [0] * HELD, list(most) or [self.most] * HELD
        if job < HELD:
            m.job_ap[job] = points
        return m

    def worth(self, level, job, job_level, own):
        r = self.levels[level - 1]
        J = self.jobs[job]
        final, _plain = P.job_status_values(r["hp"], r["mp"], r["stat"], J.growth, job_level if J.ap_enabled else 0, bonus_hp=own[0], bonus_mp=own[1], bonus_stats=own[2:])
        m = self.member(job, [job_level if k == job else 0 for k in range(HELD)]) if job < HELD else None
        return [*final, P.slot_capacity(J, m) if m else J.base_slots]

    def taught(self, levels, known, abilities, spells):
        """SetJobStatus(m, true): what the levels of the jobs known have taught is given again."""
        abilities, spells = set(abilities), set(spells)
        for j in range(min(HELD, len(self.jobs))):
            if j in known and self.jobs[j].ap_enabled:
                for e in self.jobs[j].learn[:levels[j]]:
                    if e.kind == P.LEARN_ABILITY and 0 <= e.ident < 128:
                        abilities.add(e.ident)
                    elif e.kind == P.LEARN_MAGIC and 0 <= e.ident < 256 and not self.knows(spells, e.ident):
                        spells.add(e.ident)
        return sorted(abilities), sorted(spells)

    def innate(self, job, abilities):
        return P.innate_abilities(self.jobs[job], self.abilities, abilities)

    def slots(self, job, level):
        J = self.jobs[job]
        return P.slot_capacity(J, self.member(job, [level if k == job else 0 for k in range(HELD)])) if job < HELD else J.base_slots

    def seat(self, count, cells, abilities=()):
        """Member 0 of the screen's model with those cells and those abilities learned."""
        w, m = self.world, self.world.m(0)
        w.gc[m + A.M_SLOTS:m + A.M_SLOTS + 2] = count.to_bytes(2, "little")
        for k in range(A.CELLS):
            w.set_cell(m, k, cells[k])
        w.gc[m + U.M_ABIL_BITS:m + U.M_ABIL_BITS + 16] = sum(1 << a for a in abilities if a < 128).to_bytes(16, "little")
        return w, m

    def cells(self, w, m):
        return [w.cell(m, k) for k in range(A.CELLS)]

    def offers(self, abilities, order):
        w, m = self.seat(0, [0] * A.CELLS, abilities)
        n = A.create_member_select_ability_list(w, m, False)
        A.sort_member_select_ability_list(w, m, order)
        return [int.from_bytes(w.gc[A.SEL_LIST + 4 * i:A.SEL_LIST + 4 * i + 4], "little") for i in range(n)]

    def sets(self, job, level, abilities, choices):
        """What AbilityFunc does with each choice of its list: at the cell, else at the cell the program finds going up, else nothing."""
        fixed, count, begins = len(self.innate(job, abilities)), self.slots(job, level), []
        w, m = self.seat(count, [0] * A.CELLS, abilities)
        for place, ability in choices:
            at = place - fixed
            if not 0 <= at < count:
                begins.append(-1)
            elif ability < 1:
                A.release_member_slot_ability(w, m, at)
                begins.append(place)
            else:
                start = at if A.is_set_member_slot_ability(w, m, at, ability) else A.is_set_member_slot_ability_to_upper(w, m, at, ability)
                begins.append(fixed + start if start >= 0 and A.set_member_slot_ability(w, m, start, ability) else -1)
        return self.cells(w, m), begins

    def active(self, job, level, abilities, cells, asked):
        w = self.world
        there = [*self.innate(job, abilities), *cells[:self.slots(job, level)]]
        return [any(A._covered(w, x, y) for y in there) for x in asked]

    def item(self, number):
        return self.items[number]

    @staticmethod
    def as_item(r):
        it = B.Item()
        for at, name in ((0x10, "item_type"), (0x19, "ability"), (0x28, "element"), (0x29, "element"), (0x2A, "elem_half"), (0x2B, "elem_null"), (0x2C, "elem_absorb"), (0x31, "race")):
            it.b[at] = r[name]
        for at, name in ((0x26, "item_flags"), (0x2E, "status_mask"), (0x38, "primary_stat"), (0x3A, "accuracy"), (0x3C, "mdef"), (0x3E, "mevade"), (0x4A, "mod_type"), (0x4C, "mod_value")):
            it.put(at, r[name], "u16")
        for k, name in enumerate(("str_bonus", "spd_bonus", "vit_bonus", "int_bonus", "mnd_bonus")):
            it.put(0x40 + 2 * k, r[name] & 0xFFFF, "u16")
        it.set32(0x34, r["auto_status"])
        it.set32(0x5C, r["job_mask"])
        return it

    def effects(self, job, job_level, abilities, spells, cells, worn=()):
        schools = {self.magic[s]["school"] for s in range(min(256, len(self.magic))) if self.knows(spells, s)}
        brought = [self.items[i].b[0x19] for i in worn if i and self.items[i].b[0x19]]
        order = E.candidate_order(self.innate(job, abilities), cells[:self.slots(job, job_level)], brought, schools, self.abilities, self.commands)
        return E.passive_effects(order, self.abilities, self.commands, abilities)

    def dressed(self, c, job, cells, worn, bag):
        """Member 0 of the Equip screen's model as character ``c``, what they wear, and the bag [(item, count)]."""
        w, p = Dressed(self, job, cells), self.people[c]
        m = w.m(0)
        w.gc[m + Q.M_HAND], w.gc[m + Q.M_JOB] = p["left_handed"], job
        w.gc[m + Q.M_LOCK:m + Q.M_LOCK + 4] = p["equipment_lock"].to_bytes(4, "little")
        for k, i in enumerate(worn):
            w.set_slot(0, k, i)
        for k, (i, n) in enumerate(bag):
            w.set_bag_slot(k, i)
            w.set_count(i, n)
        w.member_equip_status(0)
        return w

    def used(self, level, job, job_level, own, abilities, spells, cells, hand=0, worn=(0, 0, 0, 0, 0)):
        """SetMemberEquipStatus: the values, the commands of battle, and the numbers of what is worn."""
        effects = self.effects(job, job_level, abilities, spells, cells, worn)
        m = B.Member()
        for k, v in enumerate(self.worth(level, job, job_level, own)[:7]):
            m.set32(0x1D4 + 4 * k, v)
        m.b[0x114], m.b[0x33] = level - 1, hand
        for k, i in enumerate(worn):
            m.put(0x4E + 2 * k, i, "u16")
        member_equip_status(self, m, {i: (d.stat_mask, d.stat_flat, d.stat_pct, d.command) for i, d in enumerate(self.abilities)}, REMEMBERED, passive=lambda member: effects.write(member.b))
        return [m.i32(0x1F0 + 4 * k) for k in range(7)], [m.get(0x414 + 2 * k, "i16") for k in range(m.get(0x412, "i16"))], [Q.calc_view_atc(m.b), m.i32(0x210), *(m.i32(at) for at in (0x214, 0x218, 0x21C, 0x220))]


class Dressed(Q.World):
    """The Equip screen's world of a module's items; what the member's abilities let them wear is reckoned anew, as SetMemberPassiveAbility does."""

    def __init__(self, module: Module, job: int, cells):
        super().__init__(jobs=bytearray(Q.JOB_SIZE * max(20, len(module.wearing))), abilities=bytearray(Q.ABIL_SIZE * len(module.abilities)))
        self.module, self.job, self.cells = module, job, cells
        for i, it in enumerate(module.items):
            self.gc[Q.ITEMS + Q.ITEM_SIZE * i:Q.ITEMS + Q.ITEM_SIZE * (i + 1)] = it.b
        for j, (types, kind) in enumerate(module.wearing):
            Q._w32(self.jobs, Q.JOB_SIZE * j + Q.JOB_TYPES, types)
            self.jobs[Q.JOB_SIZE * j + Q.JOB_CLASS] = kind

    def worn(self):
        return [self.slot(0, k) for k in range(5)]

    def bag_now(self):
        return [(i, self.count(i)) for i in (self.bag_slot(k) for k in range(Q.BAG_SLOTS)) if i]

    def member_equip_status(self, chara):
        effects, m = self.module.effects(self.job, 0, (), (), self.cells, self.worn()), self.m(chara)
        Q._w32(self.gc, m + Q.M_TYPES, self.module.wearing[self.job][0] | effects.f128)
        Q._w32(self.gc, m + Q.M_FLAGS, effects.f12c & 0xFFFFFFFF)


def from_module(m: Module, cases: int, seed: int) -> list[str]:
    r, out, many = random.Random(seed), [], range(len(m.people))
    top = len(m.totals)
    held = [j for j in range(min(HELD, len(m.jobs)))]
    some = lambda n, chance=.25: sorted(i for i in range(n) if r.random() < chance)
    for c in many:
        p = m.people[c]
        level = max(1, min(p["level"], top))
        out.append(line("ffd-levels", "start", [c], [level, m.totals[level - 1], *(p[k] for k in OWN)]))
        out.append(line("ffd-jobs", "start", [c], [p["job"], m.most, p["job_system"] & 1, *row(sorted({a for a in p["learned_abilities"] if a < 128})), *row(sorted({s for s in p["learned_spells"] if s < 256}))]))
    for level in range(1, top + 1):
        out.append(line("ffd-levels", "experience", [0, level], [m.totals[level] if level < top else 0]))
    for e in sorted({0, 1, m.totals[-1] + 5, *(t + d for t in m.totals for d in (-1, 0, 1) if t + d >= 0)}):
        out.append(line("ffd-levels", "level", [0, e], [P.level_of_exp(m.totals, e) + 1]))
    for _ in range(cases):
        level = r.randint(1, top)
        e = r.randint(m.totals[level - 1], m.totals[level] - 1 if level < top else m.totals[-1])
        more = r.choice((0, 1, r.randrange(500), r.randrange(m.totals[-1]), 0x7FFFFFFF - e))
        after = P.add_exp(m.totals, e, more)
        now = max(level, P.level_of_exp(m.totals, after) + 1)
        out.append(line("ffd-levels", "gain", [r.choice(many), e, more], [after, now, now - level]))
    for j, J in enumerate(m.jobs):
        out.append(line("ffd-jobs", "lessons", [j], [x for e in J.learn for x in (e.threshold, e.kind, e.ident)] if J.ap_enabled else []))
    for _ in range(cases):
        c, known = r.choice(many), some(len(held), .7)
        p = m.people[c]
        out.append(line("ffd-jobs", "offers", [c, *row(known)], row(P.job_menu(m.jobs, sum(1 << j for j in known), p["side_mask"]) if p["job_system"] & 1 else [])))
    for _ in range(cases * 2):
        c, level, job = r.choice(many), r.randint(1, top), r.randrange(len(m.jobs))
        at = r.randint(0, 20) if job < HELD else 0
        added = [r.choice((0, 0, r.randrange(60))) for _ in OWN]
        out.append(line("ffd-jobs", "worth", [c, level, job, at, *added], m.worth(level, job, at, [m.people[c][k] + a for k, a in zip(OWN, added)])))
    for _ in range(cases * 2):
        job = r.choice([j for j in held if m.jobs[j].ap_enabled] or held)
        level = r.randint(0, 20)
        most = max(level, r.choice((3, 20, r.randint(0, 20))))
        cost = m.jobs[job].learn[min(level, 19)].threshold
        points = r.randrange(max(1, cost))
        more = r.choice((r.randrange(20), r.randrange(1000), max(0, cost - points)))
        abilities, spells = some(128), some(min(256, len(m.magic)))
        who = m.member(job, [level if k == job else 0 for k in range(HELD)], [most if k == job else 0 for k in range(HELD)], points, abilities, spells)
        given = [r.choice(many), job, level, most, points, more, *row(abilities), *row(spells)]
        got = P.add_ap(m.jobs, who, more, is_magic_learned=lambda mm, s: m.knows(mm.magic, s)) if P.is_member_add_ap_enable(m.jobs[job], who) else P.AddApResult(False, [], 0, [])
        out.append(line("ffd-jobs", "gain", given, [who.job_levels[job], who.job_ap[job], got.levels_gained, *pairs(got.learned), *row(sorted(who.abilities)), *row(sorted(who.magic))]))
    for _ in range(cases // 2):
        c, job = r.choice(many), r.choice(held)
        levels, known, abilities, spells = [r.choice((0, r.randint(0, 20))) for _ in range(HELD)], some(len(held), .6), some(128, .1), some(min(256, len(m.magic)), .1)
        after = m.taught(levels, known, abilities, spells)
        out.append(line("ffd-jobs", "takes", [c, job, *levels, *row(known), *row(abilities), *row(spells)], [*row(after[0]), *row(after[1])]))
    for _ in range(cases // 2):
        job, abilities = r.randrange(len(m.jobs)), some(min(128, len(m.abilities)))
        out.append(line("ffd-jobs", "innate", [r.choice(many), job, *row(abilities)], row(m.innate(job, abilities))))
    for c in many:
        p = m.people[c]
        w, at = m.seat(m.slots(p["job"], 0), [0] * A.CELLS)
        for ability in p["slot_abilities"]:
            A.add_member_slot_ability(w, at, ability)
        out.append(line("ffd-abilities", "start", [c], m.cells(w, at)))
    for k in range(cases // 2):
        abilities = some(min(128, len(m.abilities)), r.choice((.1, .5, 1)))
        out.append(line("ffd-abilities", "offers", [r.choice(many), k % 3, *row(abilities)], row(m.offers(abilities, k % 3))))
    listed = [i for i in range(3, min(128, len(m.abilities)))]
    for _ in range(cases):
        c, job = r.choice(many), r.choice(held)
        level = r.choice((0, 10, 20, r.randint(0, 20))) if m.jobs[job].ap_enabled or job == 1 else 0
        abilities = some(min(128, len(m.abilities)))
        choices = [(r.randrange(0, 9), r.choice((-1, *(r.choice(listed) for _ in range(4))))) for _ in range(r.randint(1, 8))]
        cells, begins = m.sets(job, level, abilities, choices)
        out.append(line("ffd-abilities", "sets", [c, job, level, *row(abilities), *pairs(choices)], [*cells, *begins]))
        asked = r.sample(listed, min(12, len(listed)))
        out.append(line("ffd-abilities", "active", [c, job, level, *row(abilities), *cells, *row(asked)], m.active(job, level, abilities, cells, asked)))
        spells, at = some(min(256, len(m.magic)), r.choice((0, .02, .2))), r.randint(1, top)
        values, commands, _ = m.used(at, job, level, [m.people[c][k] for k in OWN], abilities, spells, cells)
        out.append(line("ffd-abilities", "worth", [c, at, job, level, *row(abilities), *row(spells), *cells], [*values, *row(commands)]))
    for c in many:
        out.append(line("ffd-equipment", "start", [c], [max(0, m.people[c][k]) for k in PLACES]))
    holding = [i for i, d in enumerate(m.abilities) if d.flags12c & 6 and 0 < i < 128 and d.cost]       # abilities that say what may be worn
    wearable = [i for i, it in enumerate(m.items) if 1 <= it.type <= 23]

    def dressed():
        """Somebody by chance, with what they could have come to wear, and a bag."""
        c, job = r.choice(many), r.randrange(len(m.jobs))
        cells = [0] * A.CELLS
        if holding and r.random() < .6:
            w, at = m.seat(m.slots(job, 0), cells)
            for ability in r.sample(holding, r.randint(1, len(holding))):
                A.add_member_slot_ability(w, at, ability)
            cells = m.cells(w, at)
        bag = {i: r.choice((1, 1, 2, 98, 99)) for i in r.sample(range(1, len(m.items)), min(len(m.items) - 1, r.choice((0, 5, 30, 200))))}
        w = m.dressed(c, job, cells, [0] * 5, [(i, 5) for i in r.sample(wearable, min(len(wearable), 60))])
        for part in r.sample(range(5), 5):
            may = [i for i in w.bag_now() if Q.is_equip(w, i[0], part, 0)]
            if may and r.random() < .8:
                Q.equip(w, r.choice(may)[0], part, 0)
                w.member_equip_status(0)
        return c, job, cells, w.worn(), list(bag.items())

    for _ in range(cases):
        c, job, cells, worn, _bag = dressed()
        part, order, lie = r.randrange(5), r.randrange(3), r.sample(range(1, len(m.items)), min(len(m.items) - 1, 80))
        w = m.dressed(c, job, cells, worn, [(i, 1) for i in lie])
        Q.make_sort(w, part, 0, False, Q.EQUIP_SORT_FLAGS[order + 3 * part])
        out.append(line("ffd-equipment", "offers", [c, job, *cells, *worn, part, order, *row(lie)], row(Q.list_ids(w))))
    for _ in range(cases * 2):
        c, job, cells, worn, bag = dressed()
        w, part = m.dressed(c, job, cells, worn, bag), r.randrange(5)
        may = [i for i, _n in bag if Q.is_equip(w, i, part, 0)]
        item = r.choice(may) if may and r.random() < .7 else r.choice((0, r.randrange(1, len(m.items))))
        done = Q.equip(w, item, part, 0) if item else int(bool(Q.is_part_equip(w, part, 0)) and (not worn[part] or Q.unequip(w, part, 0)))
        out.append(line("ffd-equipment", "wear", [c, job, *cells, *worn, *pairs(bag), part, item], [done, *(w.worn() if done else worn), *pairs(w.bag_now() if done else bag)]))
    for _ in range(cases):
        c, job, cells, worn, bag = dressed()
        w = m.dressed(c, job, cells, worn, bag)
        done = Q.set_equip_strong(w, 0)
        out.append(line("ffd-equipment", "strongest", [c, job, *cells, *worn, *pairs(bag)], [done, *w.worn(), *pairs(w.bag_now())]))
    for _ in range(cases * 2):
        c, job, cells, worn, _bag = dressed()
        level = r.randint(0, 20) if job < HELD and m.jobs[job].ap_enabled else 0
        abilities, spells, at = some(min(128, len(m.abilities))), some(min(256, len(m.magic)), r.choice((0, .02, .2))), r.randint(1, top)
        values, commands, numbers = m.used(at, job, level, [m.people[c][k] for k in OWN], abilities, spells, cells, m.people[c]["left_handed"], worn)
        out.append(line("ffd-equipment", "worth", [c, at, job, level, *row(abilities), *row(spells), *cells, *worn], [*values, *numbers, *row(commands)]))
    return out


# --------------------------------------------------------------- made-up tables
ITEM_COLUMNS = {"name": "text", "help": "text", "price": "u32", "item_type": "u8", "item_flags": "u16", "ability": "u8", "job_mask": "u32", "primary_stat": "u8", "accuracy": "u8", "mdef": "u8", "mevade": "u8",
                "str_bonus": "i8", "spd_bonus": "i8", "vit_bonus": "i8", "int_bonus": "i8", "mnd_bonus": "i8", "element": "u8", "elem_half": "u8", "elem_null": "u8", "elem_absorb": "u8", "race": "u8",
                "status_mask": "u16", "auto_status": "u32", "mod_type": "u8", "mod_value": "u8", "unused": "u8"}


def made_up_items(r, abilities: int) -> list:
    kinds = {1: "Knife", 2: "Sword", 3: "Blade", 6: "Axe", 7: "Spear", 9: "Staff", 11: "Bow", 12: "Harp", 15: "Star", 16: "Shield", 17: "Cap", 18: "Helmet", 19: "Ribbon", 20: "Coat", 21: "Mail", 22: "Robe", 23: "Ring", 25: "Key"}
    nothing = {name: "" if kind == "text" else 0 for name, kind in ITEM_COLUMNS.items()}
    out = [dict(nothing), {**nothing, "name": "Tea", "help": "Warm.", "price": 5}]
    for kind, called in kinds.items():
        for made in ("Wooden", "Iron", "Silver", "Old"):
            armour = 16 <= kind <= 23
            i = {**nothing, "name": f"{made} {called}", "help": f"Made of {made.lower()} things.", "price": 10 * r.randrange(1, 90), "item_type": kind}
            i.update(item_flags=1 if kind in (11, 12) else r.choice((6, 6, 6, 2, 4, 0)) if kind < 15 else 0, primary_stat=r.randrange(1, 60) if kind != 25 else 0, accuracy=r.randrange(0, 20) if armour else 0 if kind == 25 else r.choice((80, 90, 100)),
                     mdef=r.randrange(0, 30) if armour else 0, mevade=r.randrange(0, 10) if armour else 0)
            if kind != 25:
                for k in ("str_bonus", "spd_bonus", "vit_bonus", "int_bonus", "mnd_bonus"):
                    i[k] = r.choice((0, 0, 0, 0, r.randrange(-6, 12)))
                i.update({k: 1 << r.randrange(8) if r.random() < .15 else 0 for k in ("element", "elem_half", "elem_null", "elem_absorb", "race", "status_mask", "auto_status")})
                if r.random() < .15:
                    i.update(mod_type=r.choice((1, 5, 13, 26, 27)), mod_value=r.randrange(1, 100))
                if r.random() < .12:
                    i["job_mask"] = r.getrandbits(18) << 1 | 2
                if r.random() < .08:
                    i["ability"] = r.randrange(2, abilities)
            out.append(i)
    out[-1].update(name="Giver", item_type=23, ability=11, help="Whoever wears it holds two weapons.", primary_stat=1)       # the tests ask for these two by name
    next(i for i in out if i["name"] == "Old Star")["unused"] = 1
    return out


def example(folder: Path, like: Path) -> None:
    """A small module of the same tables: every number by chance from a fixed beginning, every name made up."""
    r = random.Random(20261229)
    for part in ("maps", "tilesets", "figures", "tables"):
        (folder / part).mkdir(parents=True, exist_ok=True)
    for name in ("maps/room.json", "tilesets/room-1.png", "figures/walker.png"):
        shutil.copyfile(like / name, folder / name)
    from PIL import Image
    red, green, blue, alpha = Image.open(like / "figures" / "walker.png").convert("RGBA").split()
    Image.merge("RGBA", (blue, red, green, alpha)).save(folder / "figures" / "walker-fighter.png")
    source = {"game": "example", "edition": "made up for this page", "from": "made up by tools/ffd_module_vectors.py of FFOracle"}
    tables = {}

    def table(name, columns, rows):
        tables[name] = {"table": name, "source": source, "columns": columns, "rows": rows}

    n, spells, commands = 44, 60, 12
    abilities = [{"name": f"Ability {i}" if i else "", "help": f"What ability {i} does.", "cost": r.randint(1, 3), "category": r.choice((0, 0, r.randint(1, 5))), "priority": r.randint(0, 5),
                  "command": r.choice((0, 0, r.randrange(1, commands))), "rank": r.choice((1, 3, 7, 15)), "flags130": r.choice((0, 0, 0, 0, 1, 4, 12))} for i in range(n)]
    more = random.Random(20261230)                                                   # of its own, so that what stood before stays as it was
    for a in abilities:
        lifts = more.choice((0, 0, 1, 2, 4, 64, 124, 127))
        a.update(stat_mask=lifts, stat_flat=more.choice((0, 5, 12)) if lifts else 0, stat_pct=more.choice((0, 10, 20)) if lifts else 0, flags12c=8 if more.random() < .06 else 0, sort_group=more.randrange(12), sort_flags=more.randrange(2))
    abilities[1].update(name="Attack", category=0, command=1, flags130=0, stat_mask=0, flags12c=0)
    abilities[7].update(name="Stout", cost=1, category=0, command=0, flags130=0, stat_mask=1, stat_flat=0, stat_pct=20, flags12c=0)     # the tests ask for these three by name
    abilities[8].update(name="Wide", cost=3, category=0, command=0, flags130=0, stat_mask=0, flags12c=0)
    abilities[9].update(name="Remembers", cost=1, category=0, command=0, flags130=0, stat_mask=0, flags12c=8)
    table("abilities", {"name": "text", "help": "text", "cost": "u8", "category": "u8", "priority": "u8", "command": "u8", "rank": "i16", "flags130": "u8",
                        "stat_mask": "u8", "stat_flat": "u8", "stat_pct": "u8", "flags12c": "i16", "sort_group": "u8", "sort_flags": "u8"}, abilities)
    table("commands", {"name": "text", "category_mask": "u32"}, [{"name": ("", "Attack", "Items", "Defend", "Change")[i] if i < 5 else f"Command {i}", "category_mask": 0 if i < 5 else r.getrandbits(6) << 1} for i in range(commands)])
    table("magic", {"name": "text", "help": "text", "school": "u8"}, [{"name": f"Spell {i}", "help": "", "school": r.choice((1, 2, 3, 5, 12, 16))} for i in range(spells)])
    school = [s["school"] for s in tables["magic"]["rows"]]
    table("magic_links", {"magic": "u16", "known_with": "u16"}, [{"magic": s, "known_with": r.randrange(s)} for s in r.sample([s for s in range(10, spells) if school[s] <= 13], 6)])
    table("scenarios", {"name": "text", "start_job_cap": "u8"}, [{"name": "The room", "start_job_cap": 3}, {"name": "", "start_job_cap": 20}])
    totals, hp, mp, stat, levels = 0, 35, 12, 18, []
    for i in range(99):
        levels.append({"name": f"Level {i + 1}", "hp": hp, "mp": mp, "stat": stat, "exp": totals})
        totals += 30 + i * i * r.randint(2, 9)
        hp, mp, stat = hp + r.randint(3, 90), mp + r.randint(1, 9), min(255, stat + r.randint(0, 2))
    table("levels", {"name": "text", "hp": "i16", "mp": "i16", "stat": "u8", "exp": "i32"}, levels)
    called = ("Nobody's", "Without a job", "Fighter", "Reader", "Runner", "Healer", "Singer", "Digger", "Miller", "Baker", "Smith", "Rider", "Guard", "Weaver", "Painter", "Sailor", "Hunter", "Clerk", "Cooper", "Guest", "Guest", "Guest")
    jobs = []
    for i, name in enumerate(called):
        has = 2 <= i <= 18
        J = {"name": name, "help": f"{name}: made up.", "side_mask": 3 if i < 9 else r.choice((1, 2)) if has else 0, "base_slots": 4 if i == 1 else r.choice((0, 2, 2)), "menu_order": r.choice((i, i, i, 5)), "job_flags": 3 if has else 2}
        J.update({k: r.randint(30, 160) for k in SHARES})
        J.update({f"innate_{k}": r.randrange(2, n) if has and k < 3 else 0 for k in range(1, 7)})
        for k in range(1, 21):
            kind = r.choice((0, 1, 1, 2, 2, 2, 3)) if has else 0
            J[f"ap_{k}"] = 5 * k + r.randrange(20) if has else 0
            J[f"learn_kind_{k}"] = kind
            J[f"learn_{k}"] = {0: 0, 1: r.randrange(2, n), 2: r.randrange(spells), 3: r.choice((1, 1, 2))}[kind]
        jobs.append(J)
    jobs[1].update({f"innate_{k}": 0 for k in range(1, 7)}, menu_order=0)
    jobs[2].update(hp_pct=140, str_pct=130, mp_pct=30)                              # the tests ask for this one by name
    table("jobs", {"name": "text", "help": "text", "side_mask": "u8", **{k: "u8" for k in SHARES}, "base_slots": "u8", **{f"innate_{k}": "u8" for k in range(1, 7)},
                   **{f"ap_{k}": "i16" for k in range(1, 21)}, **{f"learn_kind_{k}": "u8" for k in range(1, 21)}, **{f"learn_{k}": "i16" for k in range(1, 21)}, "menu_order": "u8", "job_flags": "u8"}, jobs)
    people = []
    for i, name in enumerate(("Ann", "Ben", "Cid's aunt", "Dora", "Emil", "A guest")):
        guest = i == 5
        people.append({"name": name, "job": 20 if guest else 1, "level": (1, 5, 12, 40, 99, 30)[i], **{k: r.randrange(0, 25) if a < 2 else r.randrange(0, 7) for a, k in enumerate(OWN)}, "side_mask": 0 if guest else 1 + i % 2, "job_system": 2 if guest else 1,
                       "learned_abilities": sorted(r.sample(range(2, n), 3)), "learned_spells": sorted(r.sample(range(spells), r.randrange(0, 6))), "figure": 0})
        people[-1]["slot_abilities"] = people[-1]["learned_abilities"][:2]
    table("characters", {"name": "text", "job": "ref:jobs", "level": "u8", **{k: "u8" for k in OWN}, "side_mask": "u8", "job_system": "u8", "learned_abilities": "list:u16", "learned_spells": "list:u16", "slot_abilities": "list:u16", "figure": "ref:figures"}, people)
    things = made_up_items(random.Random(20261231), n)
    table("items", ITEM_COLUMNS, things)
    wear = random.Random(20261232)
    for i, J in enumerate(jobs):
        J.update(equip_type_mask=0x7FBFFF if i < 2 else wear.getrandbits(14) | 0x8000 * wear.randrange(2) | wear.getrandbits(7) << 16, equip_class=min(i, 17))
    tables["jobs"]["columns"].update(equip_type_mask="u32", equip_class="u8")
    kind = lambda k: [i for i, t in enumerate(things) if t["item_type"] in k and not t["job_mask"] and not t["ability"] and not t["item_flags"] & 1]
    for i, p in enumerate(people):
        p.update(left_handed=int(i == 3), right_hand=wear.choice((0, *kind((1, 2, 3)))), left_hand=0, head=wear.choice((0, *kind((17, 18)))), body=wear.choice(kind((20, 21))), accessory=wear.choice((0, *kind((23,)))), equipment_lock=8 if i == 5 else 0)
    tables["characters"]["columns"].update(left_handed="u8", **{k: "ref:items" for k in PLACES}, equipment_lock="u8")
    for a in abilities:
        a.update(equip_types=0, flags124=0)
    for i, name, cost, marks, types, keeps in ((10, "Both hands", 1, 2, 0, 0), (11, "Two weapons", 1, 4, 0, 0), (12, "Heavy things", 2, 0, 0x7F0000, 0), (13, "Never asleep", 1, 0, 0, 8)):
        abilities[i].update(name=name, cost=cost, category=0, command=0, flags130=0, stat_mask=0, flags12c=marks, equip_types=types, flags124=keeps)
    tables["abilities"]["columns"].update(equip_types="u32", flags124="i16")
    table("bag", {"table": "text", "first": "u16", "many": "u16", "most": "u8"}, [{"table": "items", "first": 0, "many": len(things), "most": 99}])
    table("starting_bag", {"slot": "u16", "number": "u16", "count": "u8"}, [])
    table("figures", {"name": "text", "walk": "list:u8", "ticks": "u8"}, [{"name": "walker", "walk": [1, 0, 2, 0], "ticks": 4}, {"name": "walker-fighter", "walk": [1, 0, 2, 0], "ticks": 4}])
    table("outfits", {"character": "ref:characters", "job": "ref:jobs", "figure": "ref:figures"}, [{"character": 0, "job": 2, "figure": 1}, {"character": 1, "job": 2, "figure": 1}])
    for name, made in tables.items():
        (folder / "tables" / f"{name}.json").write_text(json.dumps(made, ensure_ascii=False, indent=0) + "\n", encoding="utf-8", newline="\n")
    manifest = {"format": "module/1", "id": "example-jobs", "title": "Example with jobs", "author": "FFOracle", "version": "1", "saves": 1, "local": False,
                "sources": [{"game": "example", "edition": "made up for this page"}],
                "ruleset": {"name": "example", "party": {"active": 4, "reserve": 0, "parties": 1}, "turns": "ffd-atb", "growth": ["ffd-levels"], "abilities": ["ffd-jobs", "ffd-abilities"], "resources": ["mp", "items"],
                            "equipment": "ffd-equipment", "battle": "ffd-battle", "monsters": "ffd-ai", "menus": ["jobs", "abilities", "equipment", "status", "order", "config", "cheats"], "look": "ffseraph"},
                "cheats": {"everything": True, "party": True}, "tables": {name: f"tables/{name}.json" for name in tables}, "start": {"party": [0, 1, 2], "map": "room"}}
    (folder / "module.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8", newline="\n")
    done = subprocess.run([sys.executable, "-B", str(CHECKER), str(folder), "--pack-maps", "--pack", str(folder / "tables.ffmd"), "--card", str(folder / "ffseraph-game.txt")], capture_output=True, text=True)
    if done.returncode:
        raise RuntimeError(done.stdout + done.stderr)
    print(done.stdout.strip().splitlines()[-1])


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("module", nargs="?", type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--cases", type=int, default=300)
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--program", type=Path, metavar="OUT")
    p.add_argument("--example", type=Path, metavar="FOLDER")
    p.add_argument("--like", type=Path, metavar="MODULE")
    a = p.parse_args(argv)
    if a.program:
        said = from_program() + cells_of_program() + worn_of_program()
        a.program.write_text("# the original program's answers on made-up tables (FFOracle tests/fixtures/job_oracle_vectors.json, menu_ability_vectors.json, menu_equip_vectors.json, battle_oracle_vectors.json), written by its tools/ffd_module_vectors.py\n" + "\n".join(said) + "\n", encoding="utf-8", newline="\n")
        print(f"{a.program}: {len(said)} cases")
    if a.example:
        if not a.like:
            p.error("--example needs --like: a module that lends map, tiles and figure")
        example(a.example, a.like)
    if a.module:
        said = from_module(Module(a.module), a.cases, a.seed)
        text = f"# {a.cases} cases a rule, seed {a.seed}, by FFOracle's reference (ffd/jobs, ffd/menus); written by its tools/ffd_module_vectors.py\n" + "\n".join(said) + "\n"
        if a.out:
            a.out.write_text(text, encoding="utf-8", newline="\n")
            print(f"{a.out}: {len(said)} cases")
        else:
            sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
