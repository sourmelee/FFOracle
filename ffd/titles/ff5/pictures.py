"""The picture catalogue of Final Fantasy V, Android (``GraphicsCatalog`` for the gallery pages)."""
from __future__ import annotations

import re
from collections import defaultdict

from ...services.assets import decode_image_bytes
from ...services.graphics import GraphicsCatalog
from .data import game_of

#: gallery page -> (file name pattern, group shown in the source filter)
KINDS = {
    "characters": ((r"fldchr(\d+)_(\d+)(?:_(\d+))?", "Field characters"), (r"svchr(\d+)_(\d+)_(\d+)", "Menu figures"),
                   (r"face(\d+)_(\d+)", "Portraits")),
    "monsters": ((r"mon(\d+)_(\d+)", "Monsters"),),
    "tilesets": ((r"mc(\d+)_(\d+)", "Map chips"), (r"mcw(\d+)_(\d+)", "Water chips"),
                 (r"mcs(\d+)_(\d+)", "Shadow and light chips"), (r"minc(\d+)_(\d+)", "World minimaps")),
    "backgrounds": ((r"btlbg(\d+)_(\d+)", "Battle backgrounds"),),
    "effects": ((r"efcimg(\d+)_(\d+)_(\d+)", "Battle effects"), (r"feimg(\d+)_(\d+)", "Field effects")),
    "interface": ((r"sysimg(\d+)_(\d+)", "Interface"), (r"sys_etc_img(\d+)_(\d+)", "Interface"),
                  (r"(?:HELP_IMG|UI)_\w+|MATRIX|SQUAREENIX", "Pictures")),
}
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
            who = names.get((group, *ids[:2]), [])
            identity = " / ".join(who[:4]) + (f" and {len(who) - 4} more" if len(who) > 4 else "")
            self._add(name, f"{identity or stem}\n{name}", group,
                      {"identity": identity, "file": name, "source": group, "ids": list(ids), "used by": who},
                      lambda n=name: decode_image_bytes(game.files[n]), f"ff5:{self._hash(game.files[name])}")
        return self.assets

    @staticmethod
    def _users(game, kind) -> dict:
        """(group, first id, second id) -> names of what uses the picture."""
        users = defaultdict(list)
        if kind in ("monsters", "characters"):
            for row in game.tables.rows("monsters"):
                sprite, variant = row.fields["sprite"], row.fields["sprite_variant"]
                key = (("Monsters", sprite, variant) if sprite < FIELD_MODELS
                       else ("Field characters", sprite - FIELD_MODELS, variant))
                if row.name:
                    users[key].append(f"#{row.id} {row.name}")
        if kind == "characters":
            for job in game.tables.rows("jobs"):
                for member in range(5):
                    users["Menu figures", job.id, member].append(
                        f"{game.text(4, member) or f'member {member}'}, {job.name}")
        if kind == "tilesets":
            for bank, number in game.map_refs:
                info = game.map(bank, number).info
                for slot in info["chip_slots"]:
                    if slot["mc"] >= 0:
                        name = game.map_name(bank, number)
                        if name and name not in users["Map chips", slot["mc"], slot["variant"]]:
                            users["Map chips", slot["mc"], slot["variant"]].append(name)
        return users
