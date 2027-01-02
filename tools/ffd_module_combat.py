"""Export the supported bank-0 decisions, without copying bsc.dat into a module.

Each instruction is five signed integers: operation, three operands and the
failure destination (instruction index). A missing row means unsupported.
Presentation waits and animation are left to the battle screen.
"""
from ffd.bsc import disassemble_script, parse_bsc


def decision(ins):
    a = ins.args
    op = ins.op
    if op in (2, 17, 21, 80, 82):
        return (0, 0, 0, 0)
    if op in (1, 240, 255):
        return (op, 0, 0, 0)
    if op == 7 and a["bank"] == 1 and (a["key"], a["mode"]) in (
            (-32768, 0), (-32767, 1), (4109, 0)):
        return (op, a["key"], a["mode"], 0)
    if op == 7 and a["bank"] == 5 and (a["key"], a["mode"]) in (
            (4104, 0), (4105, 0), (-32767, 1)):
        return (70, a["key"], a["mode"], 0)
    if op == 8 and (a["dst_bank"], a["dst_key"], a["calc"]) == (3, 32, 0):
        if a["src_bank"] in (0, 5):
            return (op, a["src_bank"], a["src_key"], 0)
    if op == 9 and a["sub"] == 1 and a["b_bank"] == 0 and a["cmp"] in (0, 2, 3, 5):
        bank, key = a["a_bank"], a["a_key"]
        if (bank, key) in ((2, 0), (2, 9), (3, 32)) or bank == 5:
            return (20 + a["cmp"], bank, key, a["b_key"])
    if op == 9 and a["sub"] == 4 and not a["indirect"] and a["kind"] in (1, 2):
        return (94, a["kind"], a["id"], 0)
    if op == 9 and a["sub"] == 2:
        if (a["field"], a["mask"], a["mode"], a["clear"]) == (7, 1, 1, 1):
            return (90, 0, 0, 0)
        if (a["field"], a["mask"], a["mode"], a["clear"]) == (0, 128, 0, 0):
            return (91, 0, 0, 0)
    if op == 10 and a["mode"] in (1, 2, 250):
        return (op, a["mode"], 0, 0)
    if op == 11 and not a["indirect"] and a["kind"] in (0, 1, 2):
        return (op, a["kind"], a["id"], 0)
    if op == 12 and not a["hold"]:
        return (op, a["msg"], 0, 0)
    if op == 100 and (a["type"] == 1 or (a["type"], a["id"]) == (0, 1)):
        return (op, a["type"], a["id"], 0)
    if op == 101 and a["n"] == 2:
        first, second = a["choices"]
        if first[1:] == (0, 1) and second[1] == 1:
            return (op, first[0], second[0], second[2])
    return None


def compile_script(monster, entries, instructions):
    if "main" not in entries or set(entries) - {"init", "main", "counter"}:
        return None
    positions = {pc: i for i, pc in enumerate(sorted(instructions))}
    code = []
    for pc in positions:
        ins = instructions[pc]
        fields = decision(ins)
        if fields is None or (ins.target is not None and ins.target not in positions):
            return None
        code.extend((*fields, positions.get(ins.target, -1)))
    return {"monster": monster, "main": positions[entries["main"]],
            "init": positions.get(entries.get("init"), -1),
            "counter": positions.get(entries.get("counter"), -1), "code": code}


def scripts(bsc, count, edition, formation=False):
    rows = []
    for monster in range(count, len(bsc.records[0])) if formation else range(count):
        if bsc.is_empty_slot(0, monster):
            continue
        _, entries, instructions = disassemble_script(bsc, 0, monster)
        row = compile_script(monster, entries, instructions)
        if row is not None:
            if formation:
                # The formation monitor runs between turns. It can inspect
                # actors and end a battle, but cannot take a monster's turn.
                if set(entries) != {"main"} or not set(row["code"][::5]) <= {0, 1, 11, 20, 22, 23, 25, 70, 94, 240, 255}:
                    continue
                row["script"] = row.pop("monster")
            rows.append(row)
    key = {"script": "u16"} if formation else {"monster": "ref:monsters"}
    name = "formation_scripts" if formation else "monster_scripts"
    return {"table": name, "source": {**edition, "from": "bsc.dat bank 0, supported decisions"},
            "columns": {**key, "main": "i32", "init": "i32", "counter": "i32",
                        "code": "list:i32"}, "rows": rows}
