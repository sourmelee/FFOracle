"""The sidebar: every entry, its group, what it needs from an edition, and its pages.

An entry with several pages shows them as tabs. The pages are the existing views; when one is
rebuilt or merged, only its line here changes. Page classes are imported when first used.
"""

from __future__ import annotations

from dataclasses import dataclass
from importlib import import_module
from typing import FrozenSet, Optional, Tuple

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

    @property
    def advanced(self) -> bool:
        return self.group == ADVANCED


def _view(key, label, group, *pages, needs=()):
    return View(key, label, group, tuple(Page(*p) for p in pages), frozenset(needs))


VIEWS = (
    _view("sources", "Sources", "Project", ("Files", "files_io.files_tab:FilesTab")),
    _view("export", "Export", "Project", ("Extract", "files_io.extract_tab:ExtractTab")),
    _view("saves", "Save Editor", "Project", ("Save Editor", "saves_view.tab:SaveEditorTab"), needs=("saves",)),

    _view("maps", "Maps", "World", ("Maps", "maps.tab:MapTab"), needs=("maps",)),
    _view("scripts", "Script Tools", "World",
          ("Scripts", "scripts_view.tab:ScriptToolsTab"),
          ("Raw events", "events.tab:EventScriptTab"), needs=("scripts",)),

    _view("gallery", "Gallery", "Graphics",
          ("Characters", "characters.tab:CharacterTab"),
          ("Monsters", "monsters.tab:MonsterTab"),
          ("Tilesets", "tilesets.tab:TilesetTab"),
          ("Backgrounds", "backgrounds.tab:BackgroundTab"),
          ("Battle effects", "battle_effects.tab:BattleEffectTab"), needs=("gallery",)),
    _view("animation", "Animation", "Graphics", ("Animation", "animation.tab:AnimationTab"), needs=("animation",)),
    _view("effects", "Effect Player", "Graphics", ("Effect Player", "effects.tab:EffectPlayerTab"),
          needs=("effects",)),

    _view("data", "Data Browser", "Data",
          ("Browser", "browser.tab:DataBrowserTab"),
          ("Items", "items.tab:ItemTab"),
          ("Abilities", "abilities.tab:AbilityTab"),
          ("Jobs", "jobs.tab:JobTab"),
          ("Cross-reference", "cross_ref.tab:CrossRefTab"),
          ("Job learning", "tools_view.analysis_tabs:JobTablesTab"), needs=("tables",)),
    _view("compare", "Compare", "Data", ("Compare", "comparison.tab:ComparisonTab"), needs=("compare",)),

    _view("battle", "Battle Sandbox", "Battle", ("Battle Sandbox", "sandbox.tab:BattleSandboxTab"),
          needs=("battle",)),

    _view("text", "Text", "Text & audio", ("Text", "text.tab:TextTab"), needs=("text",)),
    _view("music", "Music", "Text & audio", ("Music", "music.tab:MusicTab"), needs=("audio",)),

    _view("ports", "Ports", "Ports",
          ("Choose and convert", "ports.tab:PortBuilderTab"),
          ("Effects", "ports.effect_tab:EffectPortTab"),
          ("Weapons", "ports.weapon_tab:WeaponPortTab"),
          ("Battle UI", "ports.ui_tab:BattleUIPortTab"),
          ("Party", "ports.party_tab:PartyPortTab"),
          ("Recolor", "ports.character_tab:CharacterRecolorTab"),
          ("Manual mapping", "sprites.converter_tab:SpriteConverterTab"),
          ("PNG batches", "android_export.tab:AndroidExportTab"),
          ("Build", "ports.tab:PortOutputTab"), needs=("ports",)),

    _view("workshop", "Character Workshop", ADVANCED,
          ("Character Workshop", "character_workshop.tab:CharacterWorkshopTab"), needs=("characters",)),
    _view("genealogy", "Tileset Genealogy", ADVANCED,
          ("Tileset Genealogy", "tileset_genealogy.tab:TilesetGenealogyTab"), needs=("genealogy",)),
    _view("boot", "Boot Data", ADVANCED, ("Boot Data", "tools_view.analysis_tabs:BootDataTab"), needs=("boot",)),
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


def find(cls) -> Optional[Tuple[View, int]]:
    """The entry and page number that show a view class."""
    name = ":" + cls.__name__
    for view in VIEWS:
        for i, page in enumerate(view.pages):
            if page.target.endswith(name) and page.cls is cls:
                return view, i
    return None


def page_classes() -> list[type]:
    """Every page class once, in sidebar order."""
    return [page.cls for view in VIEWS for page in view.pages]
