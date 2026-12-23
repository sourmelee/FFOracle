"""Unmodified copy of FFSentinel readers and schemas. See ``tools/ffsentinel_sync.py``; do not edit."""
from __future__ import annotations

import importlib
import json
import sys
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent


@lru_cache(maxsize=None)
def load_json(name: str):
    """A copied JSON file, such as ``schemas/ff5_android_boot_data_ad.json`` (do not modify the result)."""
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def picture_names(game: str) -> dict:
    """Names given by sight to pictures that no table names (``data/picture_names.json``): kind -> number -> name."""
    groups = load_json("data/picture_names.json")[game]
    return {kind: dict(enumerate(names)) if isinstance(names, list) else names for kind, names in groups.items()}


def tool(name: str):
    """A copied reader that imports its neighbours by their plain names, such as ``ff5_psx``."""
    folder = str(ROOT / "tools")
    if name not in sys.modules:
        sys.path.insert(0, folder)
        try:
            importlib.import_module(name)
        finally:
            sys.path.remove(folder)
    return sys.modules[name]
