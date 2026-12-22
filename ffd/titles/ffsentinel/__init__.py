"""Unmodified copy of FFSentinel readers and schemas. See ``tools/ffsentinel_sync.py``; do not edit."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent


@lru_cache(maxsize=None)
def load_json(name: str):
    """A copied JSON file, such as ``schemas/ff5_android_boot_data_ad.json`` (do not modify the result)."""
    return json.loads((ROOT / name).read_text(encoding="utf-8"))
