"""Games and editions the workbench can show, and what each one offers.

An edition lists its capabilities; a view (``registry``) lists the ones it needs. The sidebar
shows a view when the chosen edition has all of them. ``family`` picks the pages a view uses:
the two FFD / FFL editions share theirs, other games have their own (``ffd.titles``).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, FrozenSet


@dataclass(frozen=True)
class Edition:
    key: str
    game: str
    label: str
    platform: str                          # what views with a platform choice switch to
    capabilities: FrozenSet[str]
    loaded: Callable[[object], bool]       # is any of its data in this FFData?
    how_to_load: str
    family: str = "ffd"


FFD = "Final Fantasy Dimensions / Legends"
FF1 = "Final Fantasy"
FF2 = "Final Fantasy II"
FF3 = "Final Fantasy III"
FF4 = "Final Fantasy IV"
FF5 = "Final Fantasy V"
FF6 = "Final Fantasy VI"
FF7 = "Final Fantasy VII"
FF8 = "Final Fantasy VIII"
FF9 = "Final Fantasy IX"
RECORD_KEEPER = "Final Fantasy Record Keeper"
_SHARED = frozenset({"export", "maps", "scripts", "gallery", "animation", "tables", "compare", "records", "battle",
                     "text", "audio", "ports", "characters", "genealogy", "boot"})
_ROM = frozenset({"export", "maps", "scripts", "gallery", "tables", "compare", "text", "audio"})
#: the Pixel Remasters
_REMASTER = frozenset({"export", "maps", "scripts", "gallery", "tables", "compare", "text", "audio", "battle", "effects", "saved-games"})
#: Final Fantasy III for Nintendo DS
_NDS = frozenset({"export", "maps", "scripts", "gallery", "tables", "compare", "text", "audio", "battle", "saved-games"})
#: those whose files may hold saved games
_WITH_SAVES = _ROM | {"saved-games"}
#: those whose spells and weapons a cartridge plays by its own program (``effects.shows``)
_WITH_SHOWS = _ROM | {"effects"}

EDITIONS = (
    Edition("ffd-android", FFD, "Android (Dimensions)", "Android",
            _SHARED | {"effects", "saves", "battle-scripts", "obb"},
            lambda data: bool(data.obb_files), "an Android .obb"),
    Edition("ffl-mobile", FFD, "i-mode (Legends)", "Mobile", _SHARED,
            lambda data: bool(data.loaded_sp_slots()), "Mobile .sp chapters"),
    Edition("ff1-nes", FF1, "Famicom / NES", "Famicom", _ROM, lambda data: "ff1-nes" in data.titles,
            "a Final Fantasy cartridge file (.nes, Japan or USA)", "ff1nes"),
    Edition("ff1-msx", FF1, "MSX2", "MSX", _WITH_SAVES, lambda data: "ff1-msx" in data.titles,
            "the game disk of Final Fantasy for MSX2 (.dsk)", "ff1msx"),
    Edition("ff1-wsc", FF1, "WonderSwan Color", "WonderSwan Color", _ROM, lambda data: "ff1-wsc" in data.titles,
            "a Final Fantasy cartridge file for the WonderSwan Color (.wsc, Japan)", "ff1wsc"),
    Edition("ff1-psx", FF1, "PlayStation (Origins)", "PlayStation", _ROM, lambda data: "ff1-psx" in data.titles,
            "the disc of Final Fantasy Origins for PlayStation (.chd, USA)", "ff1psx"),
    Edition("ff1-gba", FF1, "Advance (Dawn of Souls)", "Game Boy Advance", _ROM, lambda data: "ff1-gba" in data.titles,
            "the cartridge Final Fantasy I & II: Dawn of Souls (.gba, USA)", "ff1gba"),
    Edition("ff1-psp", FF1, "PSP (20th Anniversary)", "PSP", _ROM, lambda data: "ff1-psp" in data.titles,
            "the disc of Final Fantasy, 20th Anniversary Edition, for PSP (.chd)", "ff1psp"),
    Edition("ff1-3ds", FF1, "Nintendo 3DS", "Nintendo 3DS", _ROM, lambda data: "ff1-3ds" in data.titles,
            "a decrypted image of Final Fantasy for Nintendo 3DS (.cci, .cxi or .cia)", "ff13ds"),
    Edition("ff1-android", FF1, "Android (old version)", "Android", _ROM, lambda data: "ff1-android" in data.titles,
            "the app of Final Fantasy for Android from before the Pixel Remaster (.apk)", "ff1android"),
    Edition("ff1-imode", FF1, "i-mode phones", "Phone", _WITH_SAVES, lambda data: any(k.startswith("ff1-imode:") for k in data.titles),
            "i-mode scratchpads (.sp) of Final Fantasy", "ff1imode"),
    Edition("ff1-pr", FF1, "Pixel Remaster (Steam)", "Steam", _REMASTER, lambda data: "ff1-pr" in data.titles,
            "the Steam folder of Final Fantasy (Pixel Remaster)", "ff1pr"),
    Edition("ff2-nes", FF2, "Famicom", "Famicom", _ROM, lambda data: "ff2-nes" in data.titles,
            "a Final Fantasy II cartridge file (.nes, Japan)", "ff2nes"),
    Edition("ff2-wsc", FF2, "WonderSwan Color", "WonderSwan Color", _ROM, lambda data: "ff2-wsc" in data.titles,
            "a Final Fantasy II cartridge file for the WonderSwan Color (.wsc, Japan)", "ff2wsc"),
    Edition("ff2-psx", FF2, "PlayStation (Origins)", "PlayStation", _ROM, lambda data: "ff1-psx" in data.titles,
            "the disc of Final Fantasy Origins for PlayStation (.chd, USA)", "ff2psx"),
    Edition("ff2-gba", FF2, "Advance (Dawn of Souls)", "Game Boy Advance", _ROM, lambda data: "ff1-gba" in data.titles,
            "the cartridge Final Fantasy I & II: Dawn of Souls (.gba, USA)", "ff2gba"),
    Edition("ff2-psp", FF2, "PSP (20th Anniversary)", "PSP", _ROM, lambda data: "ff2-psp" in data.titles,
            "the disc of Final Fantasy II, 20th Anniversary Edition, for PSP (.chd)", "ff2psp"),
    Edition("ff2-android", FF2, "Android (old version)", "Android", _ROM, lambda data: "ff2-android" in data.titles,
            "the app of Final Fantasy II for Android from before the Pixel Remaster (.apk)", "ff2android"),
    Edition("ff2-imode", FF2, "i-mode phones", "Phone", _WITH_SAVES, lambda data: any(k.startswith("ff2-imode:") for k in data.titles),
            "i-mode scratchpads (.sp) of Final Fantasy II", "ff2imode"),
    Edition("ff2-pr", FF2, "Pixel Remaster (Steam)", "Steam", _REMASTER, lambda data: "ff2-pr" in data.titles,
            "the Steam folder of Final Fantasy II (Pixel Remaster)", "ff2pr"),
    Edition("ff3-nes", FF3, "Famicom", "Famicom", _ROM, lambda data: "ff3-nes" in data.titles,
            "a Final Fantasy III cartridge file (.nes, Japan)", "ff3nes"),
    Edition("ff3-nds", FF3, "Nintendo DS", "Nintendo DS", _NDS, lambda data: "ff3-nds" in data.titles,
            "the cartridge of Final Fantasy III for Nintendo DS (.nds, USA)", "ff3nds"),
    Edition("ff3-psp", FF3, "PSP", "PSP", _NDS - {"battle", "saved-games"}, lambda data: "ff3-psp" in data.titles,
            "the disc of Final Fantasy III for PSP (.chd, USA)", "ff3psp"),
    Edition("ff3-pr", FF3, "Pixel Remaster (Steam)", "Steam", _REMASTER, lambda data: "ff3-pr" in data.titles,
            "the Steam folder of Final Fantasy III (Pixel Remaster)", "ff3pr"),
    Edition("ff4-snes", FF4, "SNES", "SNES", _WITH_SHOWS, lambda data: "ff4-snes" in data.titles,
            "a Final Fantasy IV cartridge file (.sfc), Japanese, Easy Type or USA (Final Fantasy II)", "ff4snes"),
    Edition("ff4-gba", FF4, "Advance", "Game Boy Advance", _ROM, lambda data: "ff4-gba" in data.titles,
            "a Final Fantasy IV Advance file (.gba, USA)", "ff4gba"),
    Edition("ff4-wsc", FF4, "WonderSwan Color", "WonderSwan Color", _ROM - {"compare"}, lambda data: "ff4-wsc" in data.titles,
            "a Final Fantasy IV cartridge file for the WonderSwan Color (.wsc, Japan)", "ff4wsc"),
    Edition("ff4-psx", FF4, "PlayStation (Chronicles)", "PlayStation", _WITH_SHOWS, lambda data: "ff4-psx" in data.titles,
            "the Final Fantasy IV disc of Final Fantasy Chronicles (.chd, USA)", "ff4psx"),
    Edition("ff4-psp", FF4, "PSP (Complete Collection)", "PSP", frozenset({"export", "maps", "scripts", "gallery", "text", "audio"}),
            lambda data: "ff4-psp" in data.titles, "the disc of Final Fantasy IV: The Complete Collection for PSP (.chd, USA)", "ff4psp"),
    Edition("ff4-nds", FF4, "Nintendo DS", "Nintendo DS", _NDS, lambda data: "ff4-nds" in data.titles,
            "the cartridge of Final Fantasy IV for Nintendo DS (.nds, USA)", "ff4nds"),
    Edition("ff4-phone", FF4, "Phones (S!-appli, i-mode)", "Phone", _ROM, lambda data: any(k.startswith("ff4-phone:") for k in data.titles),
            "the .jar of the S!-appli version of Final Fantasy IV, or i-mode scratchpads (.sp)", "ff4phone"),
    Edition("ff4ay-phone", FF4, "The After Years, phones", "Phone", _ROM, lambda data: any(k.startswith("ff4ay-phone:") for k in data.titles),
            "i-mode scratchpads (.sp) of The After Years", "ff4ayphone"),
    Edition("ff4ay-psp", FF4, "The After Years, PSP", "PSP", _ROM, lambda data: "ff4-psp" in data.titles,
            "the disc of Final Fantasy IV: The Complete Collection for PSP (.chd, USA)", "ff4aypsp"),
    Edition("ff4-pr", FF4, "Pixel Remaster (Steam)", "Steam", _REMASTER, lambda data: "ff4-pr" in data.titles,
            "the Steam folder of Final Fantasy IV (Pixel Remaster)", "ff4pr"),
    Edition("ff5-android", FF5, "Android", "Android",
            frozenset({"export", "maps", "scripts", "effects", "gallery", "tables", "compare", "text", "audio", "boot"}),
            lambda data: "ff5-android" in data.titles, "the Android .obb of Final Fantasy V", "ff5"),
    Edition("ff5-snes", FF5, "SNES", "SNES", _WITH_SHOWS, lambda data: "ff5-snes" in data.titles,
            "a Final Fantasy V cartridge file (.sfc), Japanese or RPGe", "ff5snes"),
    Edition("ff5-gba", FF5, "Advance", "Game Boy Advance", _WITH_SHOWS, lambda data: "ff5-gba" in data.titles,
            "a Final Fantasy V Advance file (.gba, USA)", "ff5gba"),
    Edition("ff5-psx", FF5, "PlayStation (Anthology)", "PlayStation", _WITH_SHOWS, lambda data: "ff5-psx" in data.titles,
            "the Final Fantasy V disc of Anthology (.chd, USA)", "ff5psx"),
    Edition("ff5-pr", FF5, "Pixel Remaster (Steam)", "Steam", _REMASTER, lambda data: "ff5-pr" in data.titles,
            "the Steam folder of Final Fantasy V (Pixel Remaster)", "ff5pr"),
    Edition("ff6-android", FF6, "Android", "Android", _ROM,
            lambda data: "ff6-android" in data.titles and "ff6-android-library" in data.titles,
            "the Android .obb of Final Fantasy VI and its libFF6.so (or the app)", "ff6android"),
    Edition("ff6-snes", FF6, "SNES", "SNES", _WITH_SHOWS, lambda data: "ff6-snes" in data.titles,
            "a Final Fantasy VI cartridge file (.sfc), Japanese or USA (Final Fantasy III)", "ff6snes"),
    Edition("ff6-gba", FF6, "Advance", "Game Boy Advance", _WITH_SHOWS, lambda data: "ff6-gba" in data.titles,
            "a Final Fantasy VI Advance file (.gba, USA)", "ff6gba"),
    Edition("ff6-psx", FF6, "PlayStation (Anthology)", "PlayStation", _WITH_SHOWS, lambda data: "ff6-psx" in data.titles,
            "the Final Fantasy VI disc of Anthology (.chd, USA)", "ff6psx"),
    Edition("ff6-pr", FF6, "Pixel Remaster (Steam)", "Steam", _REMASTER, lambda data: "ff6-pr" in data.titles,
            "the Steam folder of Final Fantasy VI (Pixel Remaster)", "ff6pr"),
    Edition("ff7-psx", FF7, "PlayStation", "PlayStation", _ROM - {"compare"} | {"animation", "effects"}, lambda data: any(k.split(":")[0] == "ff7-psx" for k in data.titles),
            "a disc of Final Fantasy VII (.chd, USA), or all three", "ff7psx"),
    Edition("ff8-psx", FF8, "PlayStation", "PlayStation", _ROM - {"compare"} | {"animation", "cards", "effects"}, lambda data: any(k.split(":")[0] == "ff8-psx" for k in data.titles),
            "a disc of Final Fantasy VIII (.chd, USA), or all four", "ff8psx"),
    Edition("ff9-psx", FF9, "PlayStation", "PlayStation", _ROM - {"compare"} | {"animation", "cards", "effects"}, lambda data: any(k.split(":")[0] == "ff9-psx" for k in data.titles),
            "a disc of Final Fantasy IX (.chd, USA), or all four", "ff9psx"),
    Edition("ffrk-android", RECORD_KEEPER, "Android (global)", "Android", _ROM - {"compare"} | {"animation", "battle", "ports"}, lambda data: "ffrk-android" in data.titles,
            "the data folder of Final Fantasy Record Keeper for Android", "ffrk"),
)
BY_KEY = {e.key: e for e in EDITIONS}


def games() -> list[str]:
    return list(dict.fromkeys(e.game for e in EDITIONS))


def editions_of(game: str) -> list[Edition]:
    return [e for e in EDITIONS if e.game == game]


def best_edition(data, preferred: Edition) -> Edition:
    """``preferred`` when its data is loaded, else the first edition with data."""
    if preferred.loaded(data):
        return preferred
    return next((e for e in EDITIONS if e.loaded(data)), preferred)
