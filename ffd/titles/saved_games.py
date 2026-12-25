"""Saved games of the games read from a cartridge, a disk or a phone: what the Saves page and the export show of them. They are only read.

A game that has some gives them as ``saves``, a list of ``SavedGame``. The readers are FFSentinel's; here numbers get their names.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Iterable, List, Sequence, Tuple


@dataclass(frozen=True)
class Part:
    """One table of a saved game."""
    label: str
    columns: Tuple[str, ...]
    rows: Tuple[tuple, ...]


@dataclass(frozen=True)
class SavedGame:
    name: str
    summary: str
    parts: Tuple[Part, ...]


def clock(seconds: int) -> str:
    return f"{seconds // 3600}:{seconds // 60 % 60:02d}:{seconds % 60:02d}"


def part(label: str, columns: Sequence[str], rows: Iterable[Sequence]) -> Part:
    return Part(label, tuple(columns), tuple(tuple(row) for row in rows))


def members(rows: Sequence[dict]) -> Part:
    """The members side by side: a line for everything that is known of them, a column for each."""
    longest = max(rows, key=len, default={})                # its order holds; what only others have stands behind
    fields = list(dict.fromkeys(name for row in (longest, *rows) for name in row if name != "name"))
    return part("Members", ("", *(row["name"] or f"member {i + 1}" for i, row in enumerate(rows))), ((name, *(row.get(name, "") for row in rows)) for name in fields))


def as_json(saved: Iterable[SavedGame]) -> str:
    return json.dumps([{"name": s.name, "summary": s.summary, **{p.label: [dict(zip(p.columns, row)) for row in p.rows] for p in s.parts}} for s in saved], ensure_ascii=False, indent=1, default=str)


def of_game(game) -> List[SavedGame]:
    return getattr(game, "saves", None) or []
