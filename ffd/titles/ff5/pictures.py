"""The picture catalogue of Final Fantasy V, Android (``GraphicsCatalog`` for the gallery pages)."""
from __future__ import annotations

import re
from collections import defaultdict
from functools import lru_cache

from ...services.assets import decode_image_bytes
from ...services.graphics import GraphicsCatalog
from ...services.names import animation_images, effect_index, effect_parts
from ..ffsentinel import picture_names
from .data import game_of

#: gallery page -> (file name pattern, group shown in the source filter)
KINDS = {
    "characters": ((r"fldchr(\d+)_(\d+)(?:_(\d+))?", "Field characters"), (r"svchr(\d+)_(\d+)_(\d+)", "Menu figures"),
                   (r"face(\d+)_(\d+)", "Portraits")),
    "monsters": ((r"mon(\d+)_(\d+)", "Monsters"),),
    "tilesets": ((r"mc(\d+)_(\d+)", "Map chips"), (r"mcw(\d+)_(\d+)", "Water chips"),
                 (r"mcs(\d+)_(\d+)", "Shadow and light chips"), (r"minc(\d+)_(\d+)", "World minimaps")),
    "backgrounds": ((r"btlbg(\d+)_(\d+)", "Battle backgrounds"),),
    "effects": ((r"efcimg(0)_(\d+)_(\d+)", "Weapons"), (r"efcimg(1)_(\d+)_(\d+)", "Spells"),
                (r"efcimg([23])_(\d+)_(\d+)", "Scenes and summons"), (r"feimg(\d+)_(\d+)", "Field effects")),
    "interface": ((r"sysimg(\d+)_(\d+)", "Interface"), (r"sys_etc_img(\d+)_(\d+)", "Interface"),
                  (r"(?:HELP_IMG|UI)_\w+|MATRIX|SQUAREENIX", "Pictures")),
}
OWN_FIGURES = 10                           # figure of the first member without a job
SPELL_EFFECTS = 4                          # bank of btlefc_sp.dat that spells number
FIELD_MODELS = 0x200                       # monster pictures from here on are field characters


class Ff5Pictures(GraphicsCatalog):
    NOTE = "names come from the tables that use a picture."

    def build(self, kind, platform="android", composed=True):
        self.assets.clear()
        self.images.clear()
        self.errors.clear()
        game = game_of(self.data)
        if game is None:
            return self.assets
        names = self._users(game, kind)
        found = []
        for name in game.files:
            stem = name.rsplit(".", 1)[0]
            for order, (pattern, group) in enumerate(KINDS[kind]):
                match = re.fullmatch(pattern, stem)
                if match:
                    ids = tuple(int(x) for x in match.groups() if x is not None)
                    found.append((order, ids, stem, name, group))
                    break
        for _order, ids, stem, name, group in sorted(found):
            who = names.get((group, *ids), []) or names.get((group, *ids[:2]), [])
            identity = " / ".join(who[:4]) + (f" and {len(who) - 4} more" if len(who) > 4 else "") if who else self._seen(group, ids)
            self._add(name, f"{identity or stem}\n{name}", group,
                      {"identity": identity, "file": name, "source": group, "ids": list(ids), "used by": who},
                      lambda n=name: decode_image_bytes(game.files[n]), f"ff5:{self._hash(game.files[name])}")
        return self.assets

    @staticmethod
    def _seen(group, ids) -> str:
        """The name given by sight to a picture that no table names."""
        kind = {"Field characters": "field_characters", "Portraits": "portraits", "Battle backgrounds": "backgrounds", "Monsters": "monsters"}.get(group)
        if kind is None:                                    # the first weapons are those of Final Fantasy Dimensions, left in the archive
            return {"Weapons": "Weapon that no item uses", "Map chips": "Chips that no map uses", "World minimaps": "World map, small"}.get(group, "")
        names = picture_names("ff5_android")[kind]
        if kind in ("field_characters", "monsters"):
            return names.get(f"{ids[0]}_{ids[1]}") or names.get(str(ids[0]), "")
        return names.get(ids[0], "") if len(ids) < 2 or not ids[1] else f"{names.get(ids[0], '')}, look {ids[1]}"

    @staticmethod
    def _users(game, kind) -> dict:
        """(group, first id, second id[, third]) -> names of what uses the picture."""
        users = defaultdict(list)
        if kind in ("monsters", "characters"):
            for row in game.tables.rows("monsters"):
                sprite, variant = row.fields["sprite"], row.fields["sprite_variant"]
                key = (("Monsters", sprite, variant) if sprite < FIELD_MODELS
                       else ("Field characters", sprite - FIELD_MODELS, variant))
                if row.name and key[0] == "Monsters" and sprite:
                    users[key].append(f"#{row.id} {row.name}")
        if kind == "characters":
            # GameClass::CalcPlayerJobModelPattern: 1 is the Frog and 2 Mini whatever the job; a job names its picture, 0 = the
            # member's own (10 to 14). The second number is the member. "svchr" is the figure of the menus, "fldchr" of the maps.
            for member in range(5):
                name = game.text(4, member) or f"member {member}"
                for group in ("Menu figures", "Field characters"):
                    users[group, 1, member].append(f"{name}, Frog")
                    users[group, 2, member].append(f"{name}, Mini")
                    for job in game.tables.rows("jobs"):
                        if job.id:
                            figure = job.fields["figure"]
                            users[(group, figure, member) if figure else (group, OWN_FIGURES + member, 0)].append(f"{name}, {job.name}")
        if kind == "effects":
            Ff5Pictures._effects(game, users)
        if kind == "tilesets":
            for bank, number in game.map_refs:
                info = game.map(bank, number).info
                for slot in info["chip_slots"]:
                    if slot["mc"] >= 0:
                        name = game.map_name(bank, number)
                        if name and name not in users["Map chips", slot["mc"], slot["variant"]]:
                            users["Map chips", slot["mc"], slot["variant"]].append(name)
        return users

    @staticmethod
    def _effects(game, users):
        """Weapons name their picture; spells name an effect, which draws pictures itself, through animations and other effects."""
        for row in game.tables.rows("items"):
            if row.fields["attack_effect"] and row.name:
                users["Weapons", 0, row.fields["attack_effect"], row.fields["attack_variant"]].append(row.name)
        raw, moving = game.files.get("btlefc_sp.dat"), game.files.get("btlanm_sp.dat")
        if not raw or not moving:
            return
        counts, sizes = effect_index(raw), effect_index(moving)

        @lru_cache(maxsize=None)
        def pictures(bank, entry, depth=0):
            if not (0 <= bank < len(counts) and 0 <= entry < counts[bank]) or depth > 4:
                return ()
            part = effect_parts(raw, bank, entry)
            found = list(part["images"])
            for a, b in part["animations"]:
                if 0 <= a < len(sizes) and 0 <= b < sizes[a]:
                    found += animation_images(moving, a, b)
            for child in part["effects"]:
                found += pictures(*child, depth + 1)
            return tuple(dict.fromkeys(found))

        for row in game.tables.rows("magic"):
            for field in ("cast_effect", "party_effect", "enemy_effect", "hit_effect"):
                if row.fields[field] and row.name:
                    for group, entry in pictures(SPELL_EFFECTS, row.fields[field] - 1):
                        if group == 1 and row.name not in users["Spells", group, entry]:
                            users["Spells", group, entry].append(row.name)
