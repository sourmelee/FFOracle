"""Text page of Record Keeper: names and descriptions of the server's answers. The words of the theatre were never in the app."""
from __future__ import annotations

from .tables import TABLES

WITH_TEXT = ("heroes", "soul_breaks", "abilities", "legend_materia", "record_materia", "magicite", "magicite_passives", "historia_crystals", "historia_materia", "soul_break_effects", "memory_crystals", "equipment", "outfits")


def _lines(game, table):
    return lambda: [f"{row.name}\n{row.desc}".strip() if row.desc != row.name else row.name for row in game.tables.rows(table)]


def _stories(game):
    return [f"{row.name}\nBefore: {row.fields['before'] or '-'}\nAfter: {row.fields['after'] or '-'}" for row in game.tables.rows("dungeons")]


def sources(game) -> dict:
    out = {TABLES[t][0]: _lines(game, t) for t in WITH_TEXT if game.database.rows.get(t)}
    if game.database.rows.get("dungeons"):
        out["Dungeons: before and after"] = lambda: _stories(game)
    out["Statuses in words"] = lambda: [f"{row.id} {', '.join(row.fields['names'])}\n{row.desc}" for row in game.tables.rows("statuses")]
    return out
