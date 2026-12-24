"""Everything ``GameClass::SetMemberPassiveAbility`` writes into a MEMBER_STATUS.

The selection and the command level words are :func:`ffd.jobs.progression.add_passive` (ARM-
verified).  This module adds what ``AddPassiveAbility`` does with each accepted ability:

======  =====================================================================================
member  from the ability record
======  =====================================================================================
+0x124  OR of the sign-extended s16 body 13
+0x128  OR of the equip types, body 9..12 (after the job's own mask)
+0x12c  OR of the sign-extended s16 body 15 (bit 1 two-hand grip, 2 dual wield, 3 Recollect)
+0x130  OR of body 17
+0x138  modifier block, 32 words: two (type, value) pairs per ability; types 26 and 27 keep the
        highest value, the others add up; type 0 is none
+0x28c  20 command level words
+0x310  number of selected abilities, their ids as s16 from +0x312
======  =====================================================================================

Evidence: HIGH.  FFSeraph's independent C++ port (``src/passives.cpp``) writes the same bytes: every
member of the archived FFSeraph saves is reproduced (``tools/save_rules_check.py``).
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field
from typing import Iterable, List, Sequence

from . import progression as P

HIGHEST = (26, 27)              # modifier types that keep the highest value


@dataclass
class PassiveEffects:
    selection: P.PassiveState = field(default_factory=P.PassiveState)
    f124: int = 0
    f128: int = 0
    f12c: int = 0
    f130: int = 0
    modifiers: List[int] = field(default_factory=lambda: [0] * 32)

    def write(self, image: bytearray, base: int = 0) -> None:
        """Store the result; +0x128 is ORed, everything else replaced."""
        put = struct.pack_into
        put('<I', image, base + 0x124, self.f124)
        put('<I', image, base + 0x128, struct.unpack_from('<I', image, base + 0x128)[0] | self.f128)
        put('<II', image, base + 0x12c, self.f12c, self.f130)
        put('<32i', image, base + 0x138, *self.modifiers)
        put('<20H', image, base + 0x28c, *self.selection.command_levels)
        chosen = self.selection.selected
        image[base + 0x310:base + 0x412] = bytes(0x102)
        put(f'<{1 + len(chosen)}H', image, base + 0x310, len(chosen), *chosen)


def passive_effects(candidates: Iterable[int], defs: Sequence[P.AbilityDef], commands: Sequence[P.CommandDef],
                    learned: Iterable[int]) -> PassiveEffects:
    """Run ``AddPassiveAbility`` over ``candidates`` in their original order."""
    known = set(learned)
    out = PassiveEffects()
    for ability in candidates:
        if not 1 <= ability < len(defs) or not P.add_passive(out.selection, ability, defs, commands, known):
            continue
        d = defs[ability]
        out.f124 |= d.flags124 & 0xFFFFFFFF
        out.f128 |= d.equip_types
        out.f12c |= d.flags12c & 0xFFFFFFFF
        out.f130 |= d.flags130
        for kind, value in (d.mod1, d.mod2):
            if 0 < kind < 32:
                old = out.modifiers[kind]
                out.modifiers[kind] = max(old, value) if kind in HIGHEST else old + value
    return out


def candidate_order(innate: Iterable[int], cells: Iterable[int], item_abilities: Iterable[int],
                    magic_categories: Iterable[int], defs: Sequence[P.AbilityDef],
                    commands: Sequence[P.CommandDef]) -> List[int]:
    """Attack, the innate list, the equipped cells, the items' abilities, then every ability with
    flag bit 0 whose command lists a category the member knows a spell of."""
    categories = set(magic_categories)
    derived = [i for i, d in enumerate(defs) if d.flags130 & 1 and d.command
               and any(commands[d.command].category_mask >> (c & 31) & 1 for c in categories)]
    return [1, *innate, *cells, *item_abilities, *derived]
