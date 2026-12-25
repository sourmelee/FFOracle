"""Data Browser tables of Final Fantasy II for PlayStation, from FFSentinel's ``ff2_psx.json``: those of the WonderSwan Color, whose rows
this program has with a byte more here and there."""
from __future__ import annotations

from ...services.tables import Row
from ..ff2nes.tables import WEAPONS
from ..ff2wsc.tables import BARE_HAND, Ff2WscTables, of_the_famicom          # noqa: F401  (Compare asks this module for ``of_the_famicom``)
from ..ff2wsc.data import SPELL_NAMES
from ..rom_common import Named

PASSING = 27                               # the row of acts that is a list of chances on the other versions; not found here


def _without_places(text: str) -> str:
    """A note without the places in the other program."""
    return " | ".join(part for part in text.split(" | ") if ":" not in part or part.startswith(("HIGH", "MEDIUM", "LOW"))) if text else text


class Ff2PsxTables(Ff2WscTables):
    BOOK = "ff2_psx"
    TABLES = {**Ff2WscTables.TABLES, "shops": ("Shops", ["goods", "keeper", "places"])}
    OWN_BYTES = {
        **Ff2WscTables.OWN_BYTES,
        "formations": {"no_running": [0], "open_bytes": [1, 2, 3], "monsters": [4, 8, 12, 16], "open_bytes_2": [5, 9, 13, 17], "numbers": [6, 10, 14, 18], "other_numbers": [7, 11, 15, 19], "ready_first": [20]},
        "shops": {"keeper": [0, 1, 2, 3], "goods": list(range(4, 12))}, "monsters": {"magic_defence": [17, 18], "open_byte": [25], "rank": [26]},
        "party": {"who": [0], "left_handed": [0], "front_row": [0], "own_name": list(range(2, 10)), "hp": [10, 11, 12, 13], "mp": [14, 15, 16, 17], "strength": [18], "agility": [19], "stamina": [20], "intelligence": [21], "spirit": [22],
                  "magic_power": [23], "equipment": list(range(27, 34)), "spells": [*range(50, 66), *range(82, 114)], "weapon_levels": list(range(66, 82)), "evasion_level": [114, 115], "magic_defence_level": [116, 117],
                  "open_bytes": [1, *range(24, 27), *range(34, 50)]}}
    MEANING = {**{at: _without_places(text) for at, text in Ff2WscTables.MEANING.items() if at not in (("shops", "open_byte"), ("formations", "sizes"), ("map_headers", "layers"), ("map_headers", "tiles"), ("map_headers", "kind"))},
               ("formations", "open_bytes"): "0 in every formation", ("shops", "keeper"): "the text over the wares | HIGH", ("monsters", "open_byte"): "0 for every monster", ("weapons", "unknown_9"): "0 for every weapon", ("uses", "more"): "0 or 16: open",
               ("party", "open_bytes"): "bytes 1, 24 to 26 and 34 to 49, open", ("map_headers", "file"): "the area of maps it belongs to: they share squares and people's pictures | HIGH",
               ("map_headers", "colours"): "which table of colours of the area | HIGH", ("map_headers", "wide"): "squares across | HIGH", ("map_headers", "high"): "squares down | HIGH"}

    def _record(self, source, i):
        return bytes(self.rom.record(source, i))

    def meaning(self, key, name):
        return super().meaning(key, name).replace("3D25A0", "START 8602C")

    # ---------------------------------------------------------- battles
    def _ready(self, i):
        return {"ready_first": self.rom.row("ready_first", i)["chance"]}

    def _rows_formations(self):
        rows = []
        for i in range(self.rom.count("formations")):
            raw, first, other = self.rom.row("formations", i), self.rom.formation(i), self.rom.formation(i, True)
            kinds = list(dict.fromkeys(m for m, _lo, _hi in (*first, *other)))
            fields = {"monsters": [Named(m, self.name("monsters", m)) for m in kinds], "numbers": [f"{lo} to {hi}" if lo != hi else str(lo) for _m, lo, hi in first], "other_numbers": self._line_up(i, True), "no_running": "yes" if raw["no_running"] else "", **self._ready(i)}
            rows.append(Row(i, self._line_up(i), body=self._body("formations", i), fields=fields, links=[("monster", "monsters", m) for m in kinds]))
        return rows

    def _rows_acts(self):
        return [row for row in super()._rows_acts() if row.id != PASSING]

    # ------------------------------------------------------------ people
    def _rows_party(self):
        rows = []
        for i in range(self.rom.count("party")):
            m, body = self.rom.member(i), self._record("party", i)
            worn = [v for v in (m["head"], m["body"], m["arms"], m["right"], m["left"], *m["things"]) if v and v != BARE_HAND]
            fields = {"who": m["who"], "hp": f"{m['hp']} of {m['most_hp']}", "mp": f"{m['mp']} of {m['most_mp']}", **{k: m[k] for k in ("strength", "agility", "stamina", "intelligence", "spirit", "magic_power")},
                      "equipment": [self.game.item(v) for v in worn], "spells": [f"{self.game.item(SPELL_NAMES - 1 + v)}, level {level}" for v, level in m["spells"]], "weapon_levels": [f"{WEAPONS[k]} {level}" for k, level in m["weapons"].items()] or "all 1",
                      "evasion_level": m["evasion"], "magic_defence_level": m["magic_defence"], "left_handed": "yes" if m["left_handed"] else "", "front_row": "yes" if m["front_row"] else "", "open_bytes": [body[k] for k in self.OWN_BYTES["party"]["open_bytes"]]}
            rows.append(Row(i, m["name"], body=body, fields=fields, links=[("has", "items", v) for v in dict.fromkeys(worn)]))
        return rows

    def _keeper(self, i):
        return {"keeper": self.rom.shop(i)[0]}

    # ------------------------------------------------------------ places
    def _head(self, head):
        return {"wide": head["width"], "high": head["height"], "file": head["file"], "colours": head["colours"]}
