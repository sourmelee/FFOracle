"""The sidebar: every entry, its group, what it needs from an edition, and its pages.

An entry with several pages shows them as tabs. The pages are the existing views; when one is
rebuilt or merged, only its line here changes. A game with its own pages for an entry lists them
under its edition family (``ff5=[...]``). Page classes are imported when first used.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from importlib import import_module
from typing import FrozenSet, Mapping, Optional, Tuple

from .editions import EDITIONS

ADVANCED = "Advanced"


@dataclass(frozen=True)
class Page:
    label: str
    target: str                            # "package.module:Class" under ``ffd``

    @property
    def cls(self):
        module, name = self.target.split(":")
        return getattr(import_module("ffd." + module), name)


@dataclass(frozen=True)
class View:
    key: str
    label: str
    group: str
    pages: Tuple[Page, ...]
    needs: FrozenSet[str] = frozenset()
    other: Mapping[str, Tuple[Page, ...]] = field(default_factory=dict, compare=False)

    @property
    def advanced(self) -> bool:
        return self.group == ADVANCED

    def pages_for(self, family: str) -> Tuple[Page, ...]:
        """The pages an edition family uses: its own when it has any, else the common ones."""
        return self.other.get(family, self.pages)


def _view(key, label, group, *pages, needs=(), **other):
    """``other``: edition family -> pages that replace ``pages`` for it."""
    make = lambda rows: tuple(Page(*p) for p in rows)
    return View(key, label, group, make(pages), frozenset(needs), {k: make(v) for k, v in other.items()})


#: cartridge and disc editions: family -> module and class prefix of its pages (``titles.rom_pages``)
ROMS = {"ff1nes": "titles.ff1nes.views:Nes", "ff1wsc": "titles.ff1wsc.views:Wsc", "ff1psx": "titles.ff1psx.views:Psx", "ff1gba": "titles.ff1gba.views:Gba", "ff1psp": "titles.ff1psp.views:Psp", "ff13ds": "titles.ff1psp.views:N3ds", "ff1android": "titles.ff1psp.views:Android", "ff1msx": "titles.ff1msx.views:Msx", "ff1imode": "titles.ff1imode.views:Imode", "ff2imode": "titles.ff2imode.views:Imode", "ff2nes": "titles.ff2nes.views:Nes", "ff2wsc": "titles.ff2wsc.views:Wsc", "ff2psx": "titles.ff2psx.views:Psx", "ff2gba": "titles.ff2gba.views:Gba", "ff2psp": "titles.ff2psp.views:Psp", "ff2android": "titles.ff2psp.views:Android", "ff3nes": "titles.ff3nes.views:Nes", "ff4snes": "titles.ff4rom.views:Snes", "ff4gba": "titles.ff4gba.views:Gba", "ff4wsc": "titles.ff4wsc.views:Wsc", "ff4psx": "titles.ff4rom.views:Psx", "ff4psp": "titles.ff4psp.views:Psp", "ff4phone": "titles.ff4phone.views:Ff4Phone", "ff4ayphone": "titles.ff4phone.views:AfterYears", "ff4aypsp": "titles.ff4phone.views:AfterYearsPsp",
        "ff5snes": "titles.ff5rom.views:Snes", "ff5gba": "titles.ff5rom.views:Gba", "ff5psx": "titles.ff5rom.views:Psx",
        "ff6android": "titles.ff6rom.views:Android", "ff6snes": "titles.ff6rom.views:Snes", "ff6gba": "titles.ff6rom.views:Gba", "ff6psx": "titles.ff6rom.views:Psx",
        "ff7psx": "titles.ff7psx.views:Psx",
        "ff3nds": "titles.ff3nds.views:Nds", "ff3psp": "titles.ff3psp.views:Psp", "ff4nds": "titles.ff4nds.views:Nds",
        "ff8psx": "titles.ff8psx.views:Psx", "ff9psx": "titles.ff9psx.views:Psx",
        "ffrk": "titles.ffrk.views:Rk",
        **{f"ff{n}pr": f"titles.pixel.views:Pr{n}" for n in range(1, 7)}}
#: the six Pixel Remasters, one engine
REMASTERS = tuple(f"ff{n}pr" for n in range(1, 7))
#: those whose menus are pictures of their own
WITH_INTERFACE = ("ff3nds", "ff3psp", "ff4nds", "ff7psx", "ff8psx", "ff9psx", "ffrk", "ff1msx", "ff1imode", "ff2imode", "ff6android", "ff4phone", "ff4ayphone", *REMASTERS)
#: those whose files may hold saved games
WITH_SAVES = ("ff3nds", "ff4nds", "ff1msx", "ff1imode", "ff2imode", *REMASTERS)
#: those whose battle shows the cartridge itself plays, and those that borrow them
WITH_SHOWS = ("ff4snes", "ff4psx", "ff5snes", "ff5psx", "ff5gba", "ff6snes", "ff6psx", "ff6gba")
#: those whose own battle program runs on the bench of a console, figures and camera included
WITH_STAGE = ("ff7psx", "ff8psx", "ff9psx")
#: those whose effects are not read yet
WITHOUT_EFFECTS = ("ff1wsc", "ff1psx", "ff2wsc", "ff3nes", "ff4psp", "ff4phone", "ff4ayphone", "ff4aypsp", "ff8psx", "ff9psx")
#: those whose tables lie in a program that is not read, so they have no Data Browser
WITHOUT_TABLES = ("ff4psp",)


#: those whose places are painted whole, not put together from tiles
WITHOUT_TILESETS = ("ff7psx", "ff8psx", "ff9psx")
#: those whose monsters are models that are not read yet
WITHOUT_MONSTERS = ("ff3nds", "ff3psp", "ff4nds")


def _roms(*pages):
    """The pages of the cartridge and disc editions: each has its own classes, such as ``SnesMapTab``."""
    out = {family: [(label, prefix + name) for label, name in pages] for family, prefix in ROMS.items()}
    if any(name == "BrowserTab" for _label, name in pages):
        for family in WITHOUT_TABLES:
            del out[family]
    if any(name == "EffectTab" for _label, name in pages):
        for family in WITHOUT_EFFECTS:
            out[family] = [p for p in out[family] if not p[1].endswith("EffectTab")]
        for family in WITH_INTERFACE:
            out[family].append(("Interface", ROMS[family] + "InterfaceTab"))
        for family in WITHOUT_TILESETS:
            out[family] = [p for p in out[family] if not p[1].endswith("TilesetTab")]
        for family in WITHOUT_MONSTERS:
            out[family] = [p for p in out[family] if not p[1].endswith("MonsterTab")]
    return out


VIEWS = (
    _view("sources", "Sources", "Project", ("Files", "files_io.files_tab:FilesTab")),
    _view("export", "Export", "Project", ("With names", "titles.dimensions.views:DimensionsExportTab"),
          ("Raw files and maps", "files_io.extract_tab:ExtractTab"),
          needs=("export",), ff5=[("Extract", "titles.ff5.views:Ff5ExportTab")],
          **_roms(("Extract", "ExtractTab"))),
    _view("saved-games", "Saves", "Project", needs=("saved-games",), **{family: [("Saves", ROMS[family] + "SavesTab")] for family in WITH_SAVES}),
    _view("saves", "Save Editor", "Project", ("Save Editor", "saves_view.tab:SaveEditorTab"), needs=("saves",)),

    _view("maps", "Maps", "World", ("Maps", "maps.tab:MapTab"), needs=("maps",),
          ff5=[("Maps", "titles.ff5.views:Ff5MapTab")],
          **_roms(("Maps", "MapTab"))),
    _view("scripts", "Script Tools", "World",
          ("Scripts", "scripts_view.tab:ScriptToolsTab"),
          ("Raw events", "events.tab:EventScriptTab"), needs=("scripts",),
          ff5=[("Scripts", "titles.ff5.views:Ff5ScriptToolsTab")],
          **_roms(("Scripts", "ScriptTab"))),

    _view("gallery", "Gallery", "Graphics",
          ("Characters", "characters.tab:CharacterTab"),
          ("Monsters", "monsters.tab:MonsterTab"),
          ("Tilesets", "tilesets.tab:TilesetTab"),
          ("Backgrounds", "backgrounds.tab:BackgroundTab"),
          ("Battle effects", "battle_effects.tab:BattleEffectTab"), needs=("gallery",),
          ff5=[("Characters", "titles.ff5.views:Ff5CharacterTab"),
               ("Monsters", "titles.ff5.views:Ff5MonsterTab"),
               ("Tilesets", "titles.ff5.views:Ff5TilesetTab"),
               ("Backgrounds", "titles.ff5.views:Ff5BackgroundTab"),
               ("Battle effects", "titles.ff5.views:Ff5BattleEffectTab"),
               ("Interface", "titles.ff5.views:Ff5InterfaceTab")],
          **_roms(("Characters", "CharacterTab"), ("Monsters", "MonsterTab"), ("Tilesets", "TilesetTab"),
                      ("Backgrounds", "BackgroundTab"), ("Battle effects", "EffectTab"))),
    _view("animation", "Animation", "Graphics", ("Animation", "animation.tab:AnimationTab"), needs=("animation",),
          ffrk=[("Animation", "titles.ffrk.player:PlayerTab")], ff7psx=[("Animation", "titles.ff7psx.motion_tab:MotionTab")],
          ff8psx=[("Animation", "titles.ff8psx.motion_tab:MotionTab")], ff9psx=[("Animation", "titles.ff9psx.motion_tab:MotionTab")]),
    _view("effects", "Effect Player", "Graphics", ("Effect Player", "effects.tab:EffectPlayerTab"),
          needs=("effects",), ff5=[("Effect Player", "titles.ff5.views:Ff5EffectPlayerTab")],
          **{family: [("Effect Player", ROMS[family] + "ShowTab")] for family in (*WITH_SHOWS, *REMASTERS)},
          **{family: [("Effect Player", f"titles.{family}.shows_tab:ShowTab")] for family in WITH_STAGE}),

    _view("data", "Data Browser", "Data",
          ("Browser", "browser.tab:DataBrowserTab"), needs=("tables",),
          ff5=[("Browser", "titles.ff5.views:Ff5DataBrowserTab")],
          **_roms(("Browser", "BrowserTab"))),
    _view("compare", "Compare", "Data", ("Compare", "comparison.page:CompareTab"), needs=("compare",)),

    _view("battle", "Battle Sandbox", "Battle", ("Battle Sandbox", "sandbox.tab:BattleSandboxTab"),
          needs=("battle",), ffrk=[("Battle Calculator", "titles.ffrk.calculator:CalculatorTab")],
          ff3nds=[("Battle Sandbox", "titles.ff3nds.sandbox_tab:SandboxTab"), ("Battle Calculator", "titles.ff3nds.calculator:CalculatorTab")],
          ff4nds=[("Battle Calculator", "titles.ff4nds.calculator:CalculatorTab")],
          **{family: [("Battle Calculator", ROMS[family] + "CalculatorTab"), ("Rules of Battle", ROMS[family] + "RulesTab")] for family in REMASTERS}),
    _view("cards", "Card Table", "Battle", needs=("cards",),
          ff8psx=[("Card Table", "titles.ff8psx.card_game:CardTab")], ff9psx=[("Card Table", "titles.ff9psx.card_game:CardTab")]),

    _view("text", "Text", "Text & audio", ("Text", "titles.dimensions.views:DimensionsTextTab"), needs=("text",),
          ff5=[("Text", "titles.ff5.views:Ff5TextTab")],
          **_roms(("Text", "TextTab"))),
    _view("music", "Music", "Text & audio", ("Music", "music.tab:MusicTab"), needs=("audio",),
          ff5=[("Music", "titles.ff5.views:Ff5MusicTab")],
          **_roms(("Music", "SoundTab"))),

    _view("ports", "Ports", "Ports",
          ("Choose and convert", "ports.tab:PortBuilderTab"),
          ("Effects", "ports.effect_tab:EffectPortTab"),
          ("Weapons", "ports.weapon_tab:WeaponPortTab"),
          ("Battle UI", "ports.ui_tab:BattleUIPortTab"),
          ("Party", "ports.party_tab:PartyPortTab"),
          ("Recolor", "ports.character_tab:CharacterRecolorTab"),
          ("Manual mapping", "sprites.converter_tab:SpriteConverterTab"),
          ("PNG batches", "android_export.tab:AndroidExportTab"),
          ("Build", "ports.tab:PortOutputTab"),
          ("Lost chapters", "bridge.window:RebuildTab"), needs=("ports",),
          ffrk=[("Heroes for Dimensions", "titles.ffrk.port_tab:FigurePortTab"), ("Everything by game", "titles.ffrk.sheets_tab:SheetsTab"), ("Tilesets for Dimensions", "titles.ffrk.tiles_tab:TilesTab"),
                ("Build", "titles.ffrk.port_tab:BuildTab")]),

    _view("workshop", "Character Workshop", ADVANCED,
          ("Character Workshop", "character_workshop.tab:CharacterWorkshopTab"), needs=("characters",)),
    _view("genealogy", "Tileset Genealogy", ADVANCED,
          ("Tileset Genealogy", "tileset_genealogy.tab:TilesetGenealogyTab"), needs=("genealogy",)),
    _view("boot", "Boot Data", ADVANCED, ("Boot Data", "tools_view.analysis_tabs:BootDataTab"),
          ("Job learning", "tools_view.analysis_tabs:JobTablesTab"), needs=("boot",),
          ff5=[("Boot Data", "titles.ff5.views:Ff5BootDataTab")]),
    _view("records", "Raw Records", ADVANCED, ("Raw Records", "comparison.tab:ComparisonTab"), needs=("records",)),
    _view("battle-analysis", "Battle Analysis", ADVANCED,
          ("Script checks", "tools_view.analysis_tabs:BscChecksTab"),
          ("Census", "tools_view.analysis_tabs:BattleCensusTab"), needs=("battle-scripts",)),
    _view("tools", "Tool Runner", ADVANCED, ("Tool Runner", "tools_view.tab:ToolRunnerTab")),
    _view("packaging", "Packaging", ADVANCED,
          ("FFSmith bundle", "tools_view.pipeline_tabs:FFSmithBakeTab"),
          ("OBB pack / extract", "tools_view.pipeline_tabs:ObbToolsTab"), needs=("obb",)),
)
BY_KEY = {v.key: v for v in VIEWS}


def groups() -> list[str]:
    return list(dict.fromkeys(v.group for v in VIEWS))


def visible(edition, advanced: bool) -> list[View]:
    """The entries the sidebar shows for an edition."""
    return [v for v in VIEWS if v.needs <= edition.capabilities and (advanced or not v.advanced)]


def _for_all(view) -> bool:
    """Whether the editions of several games show the same pages of an entry, as far as they offer it."""
    return not view.other and len({e.game for e in EDITIONS if view.needs <= e.capabilities}) > 1


def find(cls) -> Optional[Tuple[View, int, Optional[str]]]:
    """The entry, page number and edition family that show a view class. The family is ``None``
    for a page that several games share."""
    name = ":" + cls.__name__
    for view in VIEWS:
        for family, pages in [("ffd", view.pages), *view.other.items()]:
            for i, page in enumerate(pages):
                if page.target.endswith(name) and page.cls is cls:
                    return view, i, None if family == "ffd" and _for_all(view) else family
    return None


def page_classes() -> list[type]:
    """Every page class once, in sidebar order, the first family's pages before the others."""
    families = ["ffd", *dict.fromkeys(k for v in VIEWS for k in v.other)]
    return [page.cls for f in families for view in VIEWS
            for page in (view.pages if f == "ffd" else view.other.get(f, ()))]
