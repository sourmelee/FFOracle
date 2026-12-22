"""Export in parts: what a game offers and how the chosen parts are written."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Mapping


@dataclass(frozen=True)
class Part:
    label: str
    default: bool
    files: Callable                        # game -> iterable of (relative path, writer(path))


def write_parts(offer: Mapping[str, Part], game, folder: Path, parts: Iterable[str], log=print,
                stopped=lambda: False) -> int:
    """Write the chosen parts below ``folder``; returns the number of files written."""
    total = 0
    for key in parts:
        done = 0
        for name, write in offer[key].files(game):
            if stopped():
                return total
            path = folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            write(path)
            done += 1
            total += 1
        log(f"{offer[key].label}: {done} files")
    return total
