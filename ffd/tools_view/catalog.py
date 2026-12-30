"""Every command-line tool the workbench can run, grouped, with what each one needs.

The curated entries below give a title, a one-line summary and the requirements; the options
themselves are read from the tool (``introspect``), so a new option shows up in the form
without touching this file.  Any other ``tools/*.py`` with a ``__main__`` block is picked up
by ``discover`` and listed under *Other tools*, its requirements guessed from its imports.

Left out on purpose: library modules (``arm_harness``, ``ai_gen``), the two maintenance
one-shots (``regenerate_cpk_to_mc``, ``seed_mc_overrides_from_engine``) and the tools that
already have a view of their own (``ports`` → Ports, ``save_edit`` → Save Editor).
"""
from __future__ import annotations

import ast
import os
import shlex
import subprocess
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from .deps import ARM, JVM
from .settings import PY_DIR, python_exe

RUN = (' The fields fill themselves from what you have loaded on the Sources page and from the Modules folder under '
       'Your files; the last lines of the output say how FFSeraph walks the module.')

GROUPS = ('Bake & packaging', 'Analyzers', 'Oracles (ARM)', 'Oracle (Mobile JVM)', 'Verification', 'Versions and modules',
          'Other tools')

EXCLUDED = {'arm_harness', 'ai_gen', 'regenerate_cpk_to_mc', 'seed_mc_overrides_from_engine',
            'ports', 'save_edit'}


@dataclass
class Tool:
    key: str                                   # stable id (also the settings key)
    title: str
    group: str
    summary: str
    target: str                                # script path under Python/, or a module name
    module: bool = False                       # run as ``python -m target``
    deps: Tuple[str, ...] = ()
    sub_deps: Dict[str, Tuple[str, ...]] = field(default_factory=dict)
    spec: Optional[dict] = None                # hand-written spec (tools without argparse)
    prefix: Tuple[str, ...] = ()               # argv placed before the form's
    notes: str = ''
    sources: Dict[str, str] = field(default_factory=dict)   # option -> the field of the Sources page that fills it (forms.source_value)
    module_id: str = ''                        # a builder of a game module with --out: the module's own folder name, put after the modules folder

    def deps_for(self, sub: Optional[str]) -> Tuple[str, ...]:
        return self.sub_deps.get(sub, self.deps) if sub else self.deps

    def script_path(self) -> Optional[str]:
        return None if self.module else str(PY_DIR / self.target)

    def available(self) -> bool:
        if self.module:
            return (PY_DIR / (self.target.replace('.', os.sep) + '.py')).is_file()
        return (PY_DIR / self.target).is_file()

    def command(self, argv: Sequence[str], python: Optional[str] = None) -> List[str]:
        head = [python or python_exe(), '-u']
        head += ['-m', self.target] if self.module else [str(PY_DIR / self.target)]
        return head + list(self.prefix) + list(argv)


def command_text(cmd: Sequence[str]) -> str:
    """A command as the user would type it in this OS's shell."""
    if os.name == 'nt':
        return subprocess.list2cmdline(list(cmd))
    return ' '.join(shlex.quote(c) for c in cmd)


# ---- hand-written specs (same shape as ``introspect.parser_spec``) -------------------------
def _act(dest, options=(), *, kind='Store', default=None, type=None, choices=None, required=False,
         help='', metavar=None, nargs=None, path=None):
    a = {'kind': kind, 'options': list(options), 'dest': dest, 'nargs': nargs, 'const': None,
         'default': default, 'type': type, 'choices': choices, 'required': required, 'help': help,
         'metavar': metavar}
    if path:
        a['path'] = path                       # 'file' | 'dir' | 'save' (form hint)
    return a


BAKE_SPEC = {
    'description': 'Bake an FFSmith asset bundle (maps, tilesheets, sprites, text, UI, battle '
                   'data) from your Android data. Give either the proper OBB folder or main.obb.',
    'prog': 'ffd_toolkit.py --bake-ffsmith',
    'actions': [
        _act('out_dir', required=True, help='bundle folder to write (FFSmith reads it)', path='dir'),
        _act('proper', ['--proper'], help='proper OBB folder (faster than --obb)', path='dir'),
        _act('obb', ['--obb'], help='main.obb (decoded in memory)', path='file'),
        _act('limit', ['--limit'], type='int', help='bake only the first N maps (quick test)'),
        _act('only', ['--only'], help='bake only this map key'),
    ],
}

PACK_SPEC = {
    'description': 'Pack a folder of OBB entries into an FFD main.obb (the XOR-0x14 container '
                   'the game reads).',
    'prog': 'ffd_toolkit.py --pack-obb',
    'actions': [
        _act('in_folder', required=True, help='folder of entries (a raw extraction)', path='dir'),
        _act('out_obb', required=True, help='.obb file to write', path='save'),
    ],
}

SHEET_ANIM_SPEC = {
    'description': 'Classify every field-sprite sheet (fldchrN) into char / static / grid / '
                   'multifile and write the animation table. The shipped table is '
                   'data/sheet_anim.json; choose another file unless you mean to replace it.',
    'prog': 'python -m ffd.animation.sheet_anim',
    'actions': [
        _act('src', required=True, help='proper OBB folder', path='dir'),
        _act('out', required=True, help='table to write (.json)', path='save'),
    ],
}


def _arm(name, title, summary, **kw):
    return Tool(f'tools/{name}.py', title, 'Oracles (ARM)', summary, f'tools/{name}.py', deps=ARM, **kw)


def _an(name, title, summary, deps=(), **kw):
    return Tool(f'tools/{name}.py', title, 'Analyzers', summary, f'tools/{name}.py', deps=deps, **kw)


VECTORS_NOTE = ('export-vectors rewrites the committed fixture under tests/fixtures (synthetic '
                'inputs and observed outputs only).')

TOOLS: List[Tool] = [
    # ---- bake & packaging -----------------------------------------------------------------
    Tool('toolkit:bake-ffsmith', 'Bake FFSmith bundle', 'Bake & packaging',
         'FFSmith asset bundle from the proper OBB folder or main.obb.',
         'ffd_toolkit.py', prefix=('--bake-ffsmith',), spec=BAKE_SPEC,
         notes='Also in Advanced > Packaging, which summarises the manifest afterwards.'),
    Tool('toolkit:pack-obb', 'Pack OBB', 'Bake & packaging',
         'Folder of entries -> main.obb.', 'ffd_toolkit.py', prefix=('--pack-obb',), spec=PACK_SPEC,
         notes='Also in Advanced > Packaging, which reads the result back.'),
    Tool('ffd_obb_extractor.py', 'Extract OBB', 'Bake & packaging',
         'main.obb -> folder (raw payloads, or proper: decoded .png / .ogg / .msd).',
         'ffd_obb_extractor.py',
         notes='Also in Advanced > Packaging.'),
    # ---- analyzers -----------------------------------------------------------------------
    _an('boot_data_analyze', 'Boot data TOC (CLI)', 'Section TOC of a boot_data.dat with hex previews.',
        notes='Advanced > Boot Data shows the same TOC with the verified section labels.'),
    _an('bsc_disasm', 'Battle script disassembler', 'Disassemble / validate bsc.dat; opcode census.',
        notes='Advanced > Battle Analysis runs validate and census; World > Script Tools '
              'browses and steps scripts.'),
    _an('job_progression', 'Job learn tables', 'Dump / validate the job learn tables and abilities.',
        notes='Data > Data Browser shows the same data interactively.'),
    _an('battle_census', 'Battle census', 'What retail uses of the reaction / escape engine.',
        notes='Advanced > Battle Analysis runs it with a section picker.'),
    Tool('ffd.shops.parser', 'Shop tables', 'Analyzers', 'Every shop from the extracted OBB '
         '(with names and prices when boot_data.dat is given).', 'ffd.shops.parser', module=True,
         deps=('proper_obb',)),
    Tool('ffd.animation.sheet_anim', 'Field-sprite animation table', 'Analyzers',
         'Classify the fldchrN sheets and write the animation table.', 'ffd.animation.sheet_anim',
         module=True, deps=('numpy', 'proper_obb'), spec=SHEET_ANIM_SPEC),
    # ---- ARM oracles ---------------------------------------------------------------------
    _arm('action_oracle', 'Action oracle',
         'Whole battle actions of the original BattleScadule vs ffd.battle.action / escape.',
         notes=VECTORS_NOTE),
    _arm('battle_oracle', 'Battle oracle',
         'Battle-resolution routines (hit, damage, status, loaders) vs ffd.battle.', notes=VECTORS_NOTE),
    _arm('bsc_oracle', 'Battle-script VM oracle',
         'The original BattleScriptExec vs the reference VM ffd.bsc.vm.', notes=VECTORS_NOTE),
    _arm('chara_command_oracle', 'Chara command oracle',
         'What the 68 action commands of op 0x68 change on a chara vs ffd.field.chara_commands.', notes=VECTORS_NOTE),
    _arm('command_oracle', 'Command-menu oracle',
         'Command menu, Memorandom and the Recollect pool vs ffd.battle.commands.', notes=VECTORS_NOTE),
    _arm('direction_oracle', 'Direction oracle',
         'Which number is which direction: the step table and the walk / face commands vs ffd.field.directions.',
         notes=VECTORS_NOTE),
    _arm('effect_oracle', 'Effect oracle',
         'Field image-effect lifecycle and keyframes vs ffd.effects.', notes=VECTORS_NOTE),
    _arm('event_oracle', 'Event oracle',
         'Whole-event runs of the field event scheduler vs ffd.field.', notes=VECTORS_NOTE),
    _arm('field_oracle', 'Field oracle',
         'Field routines (poison, floors, HP, variables / flags) vs ffd.field.', notes=VECTORS_NOTE),
    _arm('handover_oracle', 'Battle handover oracle',
         'The field side of a battle (references, encounters, formations) vs ffd.field.handover.',
         notes=VECTORS_NOTE),
    _arm('job_oracle', 'Job / AP oracle',
         'Job, AP and ability routines vs ffd.jobs.progression.', notes=VECTORS_NOTE),
    _arm('menu_oracle', 'Equipment oracle',
         'Equipment rules, Optimal, the equipment list and the Equip screen vs ffd.menus.equip.',
         sub_deps={'export-engine': ()},
         notes=VECTORS_NOTE + ' export-engine projects the fixture for an engine (no ARM needed).'),
    _arm('use_oracle', 'Field use oracle',
         'Field item and magic use, the Item and Magic screens and the Memory screen vs ffd.menus.use.',
         sub_deps={'export-engine': ()},
         notes=VECTORS_NOTE + ' export-engine projects the fixture for an engine (no ARM needed).'),
    _arm('ability_oracle', 'Ability and job oracle',
         'The ability cells, SetJobStatus / ChangeJob and the Ability, Job and Formation screens vs '
         'ffd.menus.ability.',
         sub_deps={'export-engine': ()},
         notes=VECTORS_NOTE + ' export-engine projects the fixture for an engine (no ARM needed).'),
    _arm('btlmenu_oracle', 'Battle menu oracle',
         'The battle command menu, the spell / item lists, the target cursor and the menu queue vs '
         'ffd.battle.menu.',
         sub_deps={'export-engine': ()},
         notes=VECTORS_NOTE + ' export-engine projects the fixture for an engine (no ARM needed).'),
    _arm('help_oracle', 'Help screen oracle',
         'The Help screen (help table, column list, pages, the privacy column, the return to '
         'Config), the menu touch layer (MoveWidget: taps, scrolling, the scroll bar) and its '
         'drawing vs ffd.menus.help.',
         sub_deps={'export-engine': ()},
         notes=VECTORS_NOTE + ' export-engine projects the fixture for an engine (no ARM needed).'),
    _arm('chip_oracle', 'Map chip oracle',
         'Map chips (sheet loading, chip records, flags, animation, lookups, minimap) vs '
         'ffd.field.chips.',
         notes=VECTORS_NOTE + ' retail --capk runs every chip record of a capk.dat through the '
         'original loader (diff only, nothing written).'),
    _arm('texture_oracle', 'Texture oracle',
         'ICP / INP loading, MtxTexture and image UVs vs ffd.images.texture.', notes=VECTORS_NOTE),
    _arm('gl_oracle', 'OpenGL stream oracle',
         'What MtxGraphics3D hands to OpenGL ES (matrices, state, images, shapes, animation '
         'draws) vs ffd.images.graphics3d.',
         notes=VECTORS_NOTE + ' retail --file runs every animation of a retail archive through '
         'the original down to the GL calls (diff only, nothing written).'),
    _arm('anm_oracle', 'Animation playback oracle',
         'MtxAnmData / MtxAnmCtrl playback vs ffd.effects.anime.',
         notes=VECTORS_NOTE + ' retail --file runs every animation of a retail archive (diff '
         'only, nothing written).'),
    _arm('player_model_oracle', 'Party model oracle',
         'Which sheet and record a member is drawn with vs ffd.battle.player_model.',
         notes=VECTORS_NOTE),
    _arm('draworder_oracle', 'Field draw order oracle',
         'The field draw order (SortIndexOfChara, IndexSort, DrawMapAll) vs ffd.field.draw_order.',
         notes=VECTORS_NOTE),
    _arm('charadraw_oracle', 'Field chara drawing oracle',
         'How the field draws a chara (DrawChara: screen point, wrap seam, cull, alpha, shadow, '
         'wading scissor) vs ffd.field.chara_draw.',
         notes=VECTORS_NOTE + ' retail --obb draws every field_anm animation and a chara on the '
         'hidden / wading cells of every retail map through the original (diff only, nothing '
         'written).'),
    _arm('mapdraw_oracle', 'Map layer drawing oracle',
         'How the field draws a map layer (DrawMapChips, MtxPrimitive / DrawPrimitive, '
         'UnProject / Project) vs ffd.field.map_draw.',
         notes=VECTORS_NOTE + ' retail --obb draws every tiled layer of every retail map through '
         'the original (diff only, nothing written).'),
    _arm('fieldview_oracle', 'Field view and screen oracle',
         'The field camera and fog, the far backdrop and BG layer animation, fades, wipes, the '
         'screen filter, the encounter transition, effect controllers and objects down to GL, '
         'DrawMapField and SceneDraw whole vs ffd.field.field_view / backdrop / screen_draw / '
         'field_frame.',
         notes=VECTORS_NOTE),
    _arm('text_oracle', 'Text layout oracle',
         'The font (glyph cache, atlas, DrawString, word wrap), the MtxGraphics3D and GameClass '
         'string routines and the field text (message, name, map name, money, timer, sentences) '
         'vs ffd.text.font / layout / field_text, on a synthetic Java font.',
         notes=VECTORS_NOTE),
    _arm('presentation_oracle', 'Battle presentation oracle',
         'What the original battle shows frame by frame (poses, moves, effects).', notes=VECTORS_NOTE),
    _arm('save_oracle', 'Save oracle',
         'The original save-record writer / reader vs ffd.formats.android_save.', notes=VECTORS_NOTE),
    _arm('shop_oracle', 'Shop oracle',
         'Money, the bag and the shop screens vs ffd.shops.model.', notes=VECTORS_NOTE),
    # ---- Mobile JVM ----------------------------------------------------------------------
    Tool('tools/mobile_oracle.py', 'Mobile oracle', 'Oracle (Mobile JVM)',
         "FFOracle's Mobile models vs the original jar classes (boot, tables, saves, battle, maps, field charas …).",
         'tools/mobile_oracle.py', deps=JVM,
         notes='The first run compiles the oracle with javac (needs a JDK, not just a JRE). Most '
               'subcommands read your chapter scratchpads from Mobile/Scratchpads (--sp takes a '
               'name or a full path).'),
    Tool('tools/mobile_screen_oracle.py', 'Mobile field screen oracle', 'Oracle (Mobile JVM)',
         "FFL Mobile's field screen vs the jar, as display lists: the draw queue, fades, flash, "
         'shake, tint, the encounter transition, the far backdrop, tile layers, charas, the 3D '
         'world map, palette effects, the frame, the capture, the view switch, mode transitions, '
         'the string routines and the field text.',
         'tools/mobile_screen_oracle.py', deps=JVM,
         notes='--part picks the checks (comma-separated); --export FILE writes the synthetic '
               'cases as conformance vectors (tests/fixtures/mobile_screen_vectors.json). Reads '
               'your Chapter3 scratchpad (--sp).'),
    # ---- versions of a game beside each other, and game modules (FFSentinel's tools, copied unchanged) --
    Tool('ffsentinel:ff4-concord', 'Final Fantasy IV: its versions matched', 'Versions and modules',
         'Which monster, item, spell, character, battle, map and song of one version is which of another, '
         'told as numbers of the Japanese cartridge; songs by their melodies.',
         'ffd/titles/ffsentinel/tools/ff4_concord.py',
         notes='--summary and --of KIND NUMBER read the stored pairs and need no game file. --check '
               'rebuilds them from your own files: --root is the folder that holds Analysis/ff4/, or '
               'name single files.'),
    Tool('ffsentinel:ff5-concord', 'Final Fantasy V: its versions matched', 'Versions and modules',
         'Which monster, item, spell, job, battle, shop, map, event, message and song of the RPGe cartridge, '
         'the PlayStation disc, Advance and Android is which of the Japanese cartridge.',
         'ffd/titles/ffsentinel/tools/ff5_concord.py',
         notes='--summary and --of KIND NUMBER read the stored pairs and need no game file. --check '
               'rebuilds them from your own files: --root is the folder that holds Analysis/ff5/, or '
               'name single files. Android is in for all ten kinds: its maps lie on the cartridge\'s by the '
               'tile numbers it keeps (--android, or Analysis/ff5/android/extracted_obb/ffv/raw).'),
    Tool('ffsentinel:pr-concord', 'Pixel Remasters: numbers of the first versions', 'Versions and modules',
         'Which monster, item, spell, shop, song, map and scene of a Pixel Remaster is which of the first '
         'version of its game (Famicom for I to III, Super Famicom for IV to VI), and what changed.',
         'ffd/titles/ffsentinel/tools/pr_concord.py',
         notes='--summary and --of GAME KIND NUMBER read the stored pairs and need no game file (--back '
               'starts from the Pixel Remaster). With the Steam folder of a game and --older, the folder that '
               'holds ff1 to ff6 with the old versions: --check tries every pair again, --changed KIND lists '
               'the numbers that are others now.'),
    Tool('ffsentinel:ff1-concord', 'Final Fantasy: a number in every version', 'Versions and modules',
         'Which monster, item, spell, class, battle, shop, map, chest, person, message and song of the cartridges, MSX2, '
         'WonderSwan Color, PlayStation, Advance, i-mode, 3DS, Android and PSP is which of the Japanese Famicom cartridge.',
         'ffd/titles/ffsentinel/tools/ff1_concord.py',
         notes='The cartridges and MSX2 keep every number; everything from the WonderSwan Color on keeps the WonderSwan '
               'Color\'s. --summary and --of read the stored pairs and need no game file (--of items 28; --of maps 77 '
               '--from psx-usa); --check rebuilds them from your files: the Japanese cartridge Rev 0A and any others, '
               'the later ones together with the WonderSwan Color, PSP also with the 3DS version (--root is the folder '
               'that holds Analysis/ff1/).',
         sources={'nes': 'title:ff1-nes', 'usa': 'title:ff1-names', 'msx': 'title:ff1-msx', 'msx_english': 'title:ff1-msx-english',
                  'wsc': 'title:ff1-wsc', 'psx': 'title:ff1-psx', 'gba': 'title:ff1-gba',
                  'imode': 'title:ff1-imode:N905i|title:ff1-imode:P900i|title:ff1-imode:P900iV|title:ff1-imode:N900iS',
                  '3ds': 'title:ff1-3ds', 'android': 'title:ff1-android', 'psp': 'title:ff1-psp'}),
    Tool('ffsentinel:ff2-concord', 'Final Fantasy II: a number in every version', 'Versions and modules',
         'Which monster, item, spell, member, battle, shop, map, chest, scene or person, message, word to learn and song of the '
         'American prototype, WonderSwan Color, PlayStation, Advance, i-mode, Android and PSP is which of the Japanese '
         'Famicom cartridge.',
         'ffd/titles/ffsentinel/tools/ff2_concord.py',
         notes='Monsters, things, spells, battles, shops and chests keep their number to the end; maps, events, later lines and '
               'songs were counted anew. --summary and --of read the stored pairs and need no game file (--of events 15; '
               '--of events 12 --from psx-usa; a person is 1000 and its kind); --check rebuilds them from your files: the '
               'Japanese cartridge and any others, the later ones together with the WonderSwan Color, Android and PSP also '
               'with the Android app (--root is the folder that holds Analysis/ff2/ and Analysis/ff1/).',
         sources={'nes': 'title:ff2-nes', 'prototype': 'title:ff2-names', 'wsc': 'title:ff2-wsc', 'psx': 'title:ff1-psx',
                  'gba': 'title:ff1-gba', 'imode': 'title:ff2-imode:P900iV|title:ff2-imode:P901iS',
                  'android': 'title:ff2-android-data', 'android_app': 'title:ff2-android', 'psp': 'title:ff2-psp'}),
    Tool('ffsentinel:pr-module', 'Pixel Remasters: build a game module', 'Versions and modules',
         "Your Pixel Remaster of I to VI as a module/1 folder for FFSeraph's second core: every table of the "
         'game, every floor with walls, who and what stands on it, walking figures, monsters, portraits, texts, songs.',
         'ffd/titles/ffsentinel/tools/pr_module.py',
         notes='--plan prints the recipe. game is the folder of one Pixel Remaster (Steam or Android); --modules is '
               'the folder that holds your modules (the module is written into ff1-pixel to ff6-pixel there), --out '
               'names the module\'s folder itself. Either lies outside every repository: the module is your game '
               'and stays on your machine (8 to 46 seconds, 25 to 110 MB without songs; songs take ffmpeg and '
               'several minutes: --only leaves them out, --songs 5 builds five). One walks from map to map in it.' + RUN,
         sources={'game': 'title:ff1-pr|title:ff2-pr|title:ff3-pr|title:ff4-pr|title:ff5-pr|title:ff6-pr'}),
    Tool('ffsentinel:ff3-concord', 'Final Fantasy III: a number in every version', 'Versions and modules',
         'Which monster, item, spell, job, battle, shop, map, chest, song and scene of the fan translation, '
         'the DS game and the PSP disc is which of the Japanese Famicom cartridge.',
         'ffd/titles/ffsentinel/tools/ff3_concord.py',
         notes='The fan translation keeps every number. The 3D remake is another game on the same story: '
               'its maps are told by what they hold and by their doors, its songs by their melody. '
               '--summary and --of read the stored pairs and need no game file (--of maps 114; '
               '--of maps t01_04 --from nds-usa); --check rebuilds them from your files (--root with '
               'Analysis/ff3 below it, or --nes --english --nds --psp); --place t01 shows the maps of one '
               'place on both sides with what tells them.',
         sources={'nes': 'title:ff3-nes', 'english': 'patch:ff3-nes', 'nds': 'title:ff3-nds', 'psp': 'title:ff3-psp'}),
    Tool('ffsentinel:ff6-concord', 'Final Fantasy VI: a number in every version', 'Versions and modules',
         'Which monster, item, spell, Esper, character, battle, shop, map, event, message and song of the '
         'American cartridge, the PlayStation disc, Advance and Android is which of the Japanese cartridge, '
         'and which person, trigger, exit and chest of a map stands where in each.',
         'ffd/titles/ffsentinel/tools/ff6_concord.py',
         notes='Every version keeps the cartridge\'s numbers; the tool tells how many rows hold the same '
               'values. --summary and --of read the stored pairs and need no game file; --check rebuilds '
               'them from your files (--root with Analysis/ff6 below it, or --snes --usa --psx --gba '
               '--android). Android is read from the ROM inside its archive, taken out as '
               'Analysis/ff6/android/rom.bin with libFF6.so beside it.'),
    Tool('ffsentinel:ff6-module', 'Final Fantasy VI: build a game module', 'Versions and modules',
         "Tables, maps with walls, what stands on them, pictures and songs of your Final Fantasy VI Advance "
         "as a module/1 folder for FFSeraph's second core.",
         'ffd/titles/ffsentinel/tools/ff6_module.py',
         notes='--plan prints the recipe. --modules is the folder that holds your modules (the module is '
               'written into ff6-advance there); --out names the module\'s folder itself. Either lies outside '
               'every repository: the module is your game and stays on your machine (about 20 seconds, '
               '41 MB). --gba, or Analysis/ff6/gba below --root.' + RUN,
         sources={'gba': 'title:ff6-gba'}),
    Tool('ffsentinel:ff1-module', 'Final Fantasy: build a game module', 'Versions and modules',
         "Your Famicom cartridge as a module/1 folder for FFSeraph's second core: tables with the later "
         "versions' numbers beside the game's, the 61 maps and the world with walls, what stands on them, "
         'the twelve classes on the map and in battle, pictures, songs as MIDI, Japanese and English.',
         'ffd/titles/ffsentinel/tools/ff1_module.py',
         notes='--plan prints the recipe. --nes is the Japanese cartridge (Rev 0A); --english the American one, for the '
               'English names and texts; --names Dawn of Souls, for the names of the places, which the Famicom does '
               'not show; or Analysis/ff1/ below --root. --modules is the folder that holds your modules (the module '
               'is written into ff1-famicom there); 7 seconds, 5 MB. It begins on the world before Cornelia.' + RUN,
         sources={'nes': 'title:ff1-nes', 'english': 'title:ff1-names', 'names': 'title:ff1-gba'}),
    Tool('ffsentinel:ff2-module', 'Final Fantasy II: build a game module', 'Versions and modules',
         "Your Famicom cartridge as a module/1 folder for FFSeraph's second core: tables with the later "
         "versions' numbers beside the game's, the 256 maps and the world with walls, what stands on them, "
         'the 26 scenes, the nine who fight, pictures, songs as MIDI, Japanese and English.',
         'ffd/titles/ffsentinel/tools/ff2_module.py',
         notes='--plan prints the recipe. --nes is the Japanese cartridge; --english the unreleased American version, for '
               'the English names and texts; --names Dawn of Souls, for the names of the places and of the three who '
               'begin; or Analysis/ff2/ (and ff1/gba) below --root. --modules is the folder that holds your modules (the '
               'module is written into ff2-famicom there); 19 seconds, 8 MB. It begins in the rebels\' hideout.' + RUN,
         sources={'nes': 'title:ff2-nes', 'english': 'title:ff2-names', 'names': 'title:ff1-gba'}),
    Tool('ffsentinel:ff3-module', 'Final Fantasy III: build a game module', 'Versions and modules',
         "Your Famicom cartridge as a module/1 folder for FFSeraph's second core: tables with the 3D "
         "remake's numbers beside the game's, the 402 maps of the 58 places and the four worlds with "
         'walls, what stands on them, pictures, songs as MIDI, Japanese and, with the fan translation, English.',
         'ffd/titles/ffsentinel/tools/ff3_module.py',
         notes='--plan prints the recipe. --nes is the Japanese cartridge, --english the fan translation '
               '(the translated file, or its patch as .ips or .zip); or Analysis/ff3/nes below --root. '
               '--modules is the folder that holds your modules (the module is written into ff3-famicom '
               'there); 17 seconds, 15 MB. A module built anew has notes and no sound: take the songs of the old '
               'one along with "Play the songs of a game into its module" (--from).' + RUN,
         sources={'nes': 'title:ff3-nes', 'english': 'patch:ff3-nes'}),
    Tool('ffsentinel:ff5-module', 'Final Fantasy V: build a game module', 'Versions and modules',
         "With --look android: your Android game as a module/1 folder for FFSeraph's second core, from "
         'Android alone: its tables, its maps as they are with walls, pictures, songs as Ogg and twelve '
         'languages. Without it: the same from your Final Fantasy V Advance, in the cartridge\'s pixels.',
         'ffd/titles/ffsentinel/tools/ff5_module.py',
         notes='--plan prints the recipe. --modules is the folder that holds your modules (the module is '
               'written into ff5-android or ff5-advance there); --out names the module\'s folder itself. '
               'The module is your game and stays on your machine. Android: --android takes the .obb itself '
               'or a folder of the files taken out of it; about a minute, 146 MB. '
               'Advance: --gba or Analysis/ff5/gba; 20 seconds, 37 MB. Its own walls are not read yet: with '
               'the Android game beside it (--android, or below --root) Android\'s walls are laid on the '
               'maps both versions have, otherwise every square is free.' + RUN,
         sources={'gba': 'title:ff5-gba', 'android': 'title:ff5-android'}),
    Tool('ffsentinel:ff4-module', 'Final Fantasy IV: build a game module', 'Versions and modules',
         'Tables, pictures and songs of your Final Fantasy IV Advance as a module/1 folder for '
         "FFSeraph's second core, under the game's own names; with --look psp the same numbers, "
         'seen and heard as on your PSP disc.',
         'ffd/titles/ffsentinel/tools/ff4_module.py',
         notes='--plan prints the recipe. --modules is the folder that holds your modules (the module is '
               'written into ff4-advance or ff4-psp there); --out names the module\'s folder itself. The '
               'module is your game and stays on your machine. --look psp reads the PSP disc as well (--psp, '
               'or Analysis/ff4/psp below --root) and turns both sets of its songs into Ogg when ffmpeg is on '
               'the PATH (about two minutes). Scenes are not built yet.' + RUN,
         sources={'gba': 'title:ff4-gba', 'psp': 'title:ff4-psp'}),
    Tool('tools/ffd_module.py', 'Final Fantasy Dimensions: build a game module', 'Versions and modules',
         "Your Android game as a module/1 folder for FFSeraph's second core, beside FFSeraph's own rules "
         'of the game: the twelve record tables of boot_data.dat a field a column, what each character '
         'begins with, the maps with the game\'s own walls on every layer one can stand on, their doors, '
         'people and what they say, chests and songs, the walking figures. Checked and packed by module_check.py.',
         'tools/ffd_module.py',
         notes='--plan prints what is made and needs no file. --android takes main.obb or a folder of its '
               'files (Android/raw_obb, proper_obb). --out takes a folder outside every repository, such as '
               'modules/ffd beside FFSeraph: the module is your game and stays on your machine. --maps: '
               'start (the house the module begins in; the default), all (half a minute, about 200 MB with the '
               'songs), or names with commas; its door leads out only when the other maps are there too. '
               '--no-music leaves the songs out. What the format cannot say yet is counted, not guessed.',
         sources={'android': 'archive:obb'}, module_id='ffd'),
    Tool('tools/ff7_module.py', 'Final Fantasy VII: build a game module', 'Versions and modules',
         'The module ff7 for FFSeraph\'s second core from your Record Keeper dump, under the game\'s own '
         'names: the maps of the recipe with their sheets of tiles and walls, the walking figures and, '
         'with your disc, the game\'s own tables.',
         'tools/ff7_module.py',
         notes='--plan prints the recipe (FFSentinel\'s data/ff7_module_recipe.json) and needs no file. '
               '--ffrk is the dump (the app\'s data folder or an archive of it); --out a new folder named '
               'ff7 outside every repository, such as modules/ff7 beside FFSeraph. Takes about a '
               'quarter of a minute. --disc is your PlayStation disc (USA), an image or its folder of '
               'files: characters, curves of growth, commands, attacks, items, weapons, armour, accessories '
               'and Materia are written as tables, which the rules the module names read. Monsters, battles, '
               'shops and texts are not built yet.',
         sources={'ffrk': 'title:ffrk-android', 'disc': 'title:ff7-psx|title:ff7-psx:2|title:ff7-psx:3'}, module_id='ff7'),
    Tool('tools/ff8_module.py', 'Final Fantasy VIII: build a game module', 'Versions and modules',
         'The module ff8 for FFSeraph\'s second core from your Record Keeper dump and your disc, under the '
         'game\'s own names: Dollet\'s places with their sheets of tiles and walls, the walking figures of '
         'the eleven characters, the game\'s own tables, the look and the sounds of its menus.',
         'tools/ff8_module.py',
         notes='--plan prints the recipe (FFSentinel\'s data/ff8_module_recipe.json) and needs no file. '
               '--ffrk is the dump (the app\'s data folder or an archive of it); --disc your PlayStation '
               'disc 1 (USA), an image; --out a new folder named ff8 outside every repository, such as '
               'modules/ff8 beside FFSeraph. Characters, magic, GFs, weapons, commands, abilities and items '
               'are written as tables, which the rules the module names read. Monsters, battles, shops and '
               'texts are not built yet.',
         sources={'ffrk': 'title:ffrk-android', 'disc': 'title:ff8-psx'}, module_id='ff8'),
    Tool('tools/ff9_module.py', 'Final Fantasy IX: build a game module', 'Versions and modules',
         'The module ff9 for FFSeraph\'s second core from your Record Keeper dump and your disc, under the '
         'game\'s own names: eleven places of the Evil Forest, the Ice Cavern and Dali\'s underground, joined '
         'as the game joins them, with the ten chests, who can be spoken to and the songs; the walking '
         'figures of the twelve characters, the game\'s own tables, both looks and the sounds of its menus.',
         'tools/ff9_module.py',
         notes='--plan prints the recipe (FFSentinel\'s data/ff9_module_recipe.json) and needs no file. '
               '--ffrk is the dump (the app\'s data folder or an archive of it); --disc your PlayStation '
               'disc 1 (USA), an image; --out a new folder named ff9 outside every '
               'repository, such as modules/ff9 beside FFSeraph. Characters, levels, items with what they '
               'teach, weapons, abilities, actions and commands are written as tables, which the rules the '
               'module names read, shops and synthesis among them. The eight songs are played by the game\'s own sound program and take some two '
               'minutes. Battles and Trance are not built yet.',
         sources={'ffrk': 'title:ffrk-android', 'disc': 'title:ff9-psx'}, module_id='ff9'),
    Tool('ffsentinel:module-check', 'Check a game module', 'Versions and modules',
         'A module/1 folder against the format: manifest, ruleset, doors, tables, file names; packs the tables.',
         'ffd/titles/ffsentinel/tools/module_check.py',
         notes='Give the folder of a module. --pack OUT writes tables.ffmd; --read FILE reads one back.'),
    Tool('ffsentinel:module-ways', 'Where the doors of a game module lead', 'Versions and modules',
         'How many of its maps one reaches from where a module begins, by the ways of its table exits, and which ways lead out of it.',
         'ffd/titles/ffsentinel/tools/module_ways.py',
         notes='Give the folder of a module. --through: with walls that stop nobody, as the key G of FFSeraph\'s test program; '
               '--closed names the ways that lead out of the module and the maps one does not reach; --rule prints the rule in words; '
               '--route 5000 writes a walk that FFSeraph\'s own test follows step for step.'),
    Tool('ffsentinel:module-people', 'Who stands on the maps of a game module', 'Versions and modules',
         'How many people a module has in a new game, how many walk about and have something to say, and what its chests hold.',
         'ffd/titles/ffsentinel/tools/module_people.py',
         notes='Give the folder of a module. --rule prints in words who moves when, who is spoken to and what a chest does; '
               '--route 5000 writes a walk that FFSeraph\'s own test follows step for step.'),
    Tool('ffsentinel:module-songs', 'What songs a game module has', 'Versions and modules',
         'Every song with its length, where it comes round and how many maps play it; what cannot be heard, and why.',
         'ffd/titles/ffsentinel/tools/module_songs.py',
         notes='Give the folder of a module. --rule prints in words which song plays where one comes to; '
               '--route 5000 writes which song plays along a walk, as FFSeraph\'s own test plays it.'),
    Tool('ffsentinel:module-songs-play', 'Play the songs of a game into its module', 'Versions and modules',
         'Songs of Final Fantasy VII, VIII and IX by the game\'s own sound program, of I to III by their cartridge\'s routine, of Dimensions from its files: written into a built module as Ogg files that come round without a gap.',
         'ffd/titles/ffsentinel/tools/module_songs_play.py',
         notes='Give the folder of the module, then what it was built from: the disc, the cartridge, or Dimensions\' raw_obb folder. '
               '--songs maps (the default) plays the songs of its maps, --songs all every one (half an hour for a disc), --songs 3,17 those numbers. '
               '--minutes 10 begins no song after ten minutes; run it again to go on. --from OTHER takes the songs from the same module built before. '
               'ffmpeg makes Ogg files; without it they are WAV and ten times as large.'),
    Tool('ffsentinel:module-save', 'What a saved game of a module holds', 'Versions and modules',
         'The party with levels and values, where it stands, gil, the bag, the time played: a saved game that FFSeraph\'s test program wrote (*.ffmsave).',
         'ffd/titles/ffsentinel/tools/module_save.py',
         notes='Give one or more files (library/module-ID/saves beside FFSeraph). --module takes the module\'s folder, for the names of its characters. '
               'A damaged file is refused and says why. Nothing is written.'),
    # ---- verification --------------------------------------------------------------------
    Tool('tools/mutation_check.py', 'Mutation check', 'Verification',
         'Mutates the battle reference models and checks the ARM vectors catch every mutant.',
         'tools/mutation_check.py', deps=ARM, sub_deps={'run': ()},
         notes='corpus runs the oracles (needs the ARM set); run replays a corpus with the '
               'Python models only.'),
]


def _imports(path: str) -> set:
    try:
        with open(path, encoding='utf-8') as fh:
            tree = ast.parse(fh.read())
    except (OSError, SyntaxError, ValueError):
        return set()
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            out |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module:
            out.add(n.module)
    return out


def _has_main(path: str) -> bool:
    try:
        with open(path, encoding='utf-8') as fh:
            src = fh.read()
    except OSError:
        return False
    return "__name__ == '__main__'" in src or '__name__ == "__main__"' in src


def guess_deps(path: str) -> Tuple[str, ...]:
    """Requirements of an uncatalogued tool, from what it imports."""
    imps = _imports(path)
    roots = {i.split('.')[0] for i in imps}
    deps: List[str] = []
    if roots & {'arm_harness', 'unicorn', 'elftools'} or any(r.endswith('_oracle') and r != 'mobile_oracle'
                                                            for r in roots):
        deps += list(ARM)
    if any(i.startswith('ffd.mobile') for i in imps) and 'jvm' in ' '.join(imps):
        deps += ['java', 'jar']
    if 'numpy' in roots:
        deps.append('numpy')
    return tuple(deps)


def _docline(path: str) -> str:
    try:
        with open(path, encoding='utf-8') as fh:
            doc = ast.get_docstring(ast.parse(fh.read())) or ''
    except (OSError, SyntaxError, ValueError):
        return ''
    line = doc.strip().split('\n\n')[0].split('\n')[0]
    if '—' in line:
        line = line.split('—', 1)[1]
    return line.strip()


def discover(tools_dir: Optional[str] = None) -> List[Tool]:
    """The catalog plus every other runnable ``tools/*.py``."""
    tools_dir = tools_dir or str(PY_DIR / 'tools')
    known = {t.target for t in TOOLS}
    out = [t for t in TOOLS if t.available()]
    try:
        names = sorted(os.listdir(tools_dir))
    except OSError:
        names = []
    for fn in names:
        stem, ext = os.path.splitext(fn)
        rel = f'tools/{fn}'
        if ext != '.py' or stem in EXCLUDED or rel in known or stem.startswith('_'):
            continue
        path = os.path.join(tools_dir, fn)
        if not _has_main(path):
            continue
        out.append(Tool(rel, stem.replace('_', ' '), 'Other tools', _docline(path) or fn, rel,
                        deps=guess_deps(path)))
    return out


def by_key(tools: Sequence[Tool]) -> Dict[str, Tool]:
    return {t.key: t for t in tools}
