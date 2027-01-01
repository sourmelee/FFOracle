#!/usr/bin/env python3
"""Copy the readers and schemas FFOracle uses from an FFSentinel checkout, unchanged.

    python tools/ffsentinel_sync.py                    # from ../FFSentinel
    python tools/ffsentinel_sync.py --from PATH
    python tools/ffsentinel_sync.py --only ffrk        # these files alone, while others are still being worked on
    python tools/ffsentinel_sync.py --check            # is the copy intact, and is it current?

FFSentinel owns the multi-game research. FFOracle ships a copy so that it works without a
second checkout. Never edit files under ``ffd/titles/ffsentinel/``: change them in FFSentinel,
commit there, and run this again. ``SOURCE.json`` records the commit and each file's hash.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "ffd" / "titles" / "ffsentinel"
FILES = ("tools/boot_schema.py", "tools/msd.py", "tools/onepack.py", "tools/ff5_maps.py", "tools/ff5_bsc.py",
         "tools/ff5_form.py", "tools/ff5_anm.py", "data/ff5_event_opcodes.json",
         "schemas/ff5_android_boot_data_ad.json",
         "tools/ff5_rom.py", "tools/ff5_script.py", "tools/ff5_snes_media.py", "tools/ff5_gba_media.py",
         "tools/ff5_psx.py", "tools/chd.py", "schemas/ff5_snes_gba.json", "data/ff5_snes_event_opcodes.json",
         "data/ff5_gba_event_opcodes.json", "data/ff5_snes_animation_commands.json", "data/ff5_snes_j_charset.json",
         "data/ff5_snes_rpge_charset.json", "data/ff5_gba_charset.json", "data/ff5_psx_banks.json",
         "tools/ff6_rom.py", "tools/ff6_script.py", "tools/ff6_snes_media.py", "tools/ff6_snes_anim.py", "tools/ff6_snes_sound.py",
         "schemas/ff6_snes.json", "data/ff6_snes_ai_commands.json", "data/ff6_snes_event_commands.json", "data/ff6_snes_j_charset.json",
         "data/ff6_snes_animation_commands.json", "data/ff6_snes_sound_commands.json",
         "tools/ff6_psx.py", "tools/tim.py", "data/ff6_psx_banks.json",
         "tools/ff6_gba.py", "tools/mp2000.py", "data/ff6_gba.json",
         "tools/ff6_android.py", "tools/ff6_obb.py", "tools/flb.py", "tools/thumb.py", "tools/ff6_save.py", "data/ff6_android.json",
         "tools/ff4_rom.py", "tools/ff4_snes_media.py", "schemas/ff4_snes.json", "data/ff4_snes_event_commands.json",
         "tools/ff4_psx.py", "tools/ff4_psp.py", "tools/ff4_psp_media.py", "data/ff4_psp.json", "tools/ff4_wsc.py", "tools/ff4_wsc_media.py", "data/ff4_wsc.json", "tools/ff4_gba.py", "tools/ff4_gba_media.py", "tools/ff4_gba_snes.py", "data/ff4_gba.json", "data/ff4_gba_snes.json",
         "tools/ff1_nes.py", "tools/ff1_nes_media.py", "tools/ff1_nes_people.py", "tools/ff1_nes_rules.py", "tools/ff1_nes_menu.py", "tools/ff1_nes_sound.py", "data/ff1_nes.json",
         "tools/ff1_psx.py", "tools/ff1_psx_media.py", "tools/ff1_psx_sound.py", "data/ff1_psx.json", "tools/ff2_psx.py", "tools/ff2_psx_media.py", "tools/ff2_psx_sound.py", "data/ff2_psx.json",
         "tools/ff1_gba.py", "tools/ff2_gba.py", "tools/dawn_gba_media.py", "tools/dawn_gba_sound.py", "data/ff1_gba.json", "data/ff2_gba.json",
         "tools/ctr.py", "tools/dex.py", "tools/ctr_sound.py", "tools/ff1_psp.py", "tools/ff1_psp_media.py", "data/ff1_psp.json", "tools/ff2_psp.py", "tools/ff2_psp_media.py", "data/ff2_psp.json",
         "tools/ff1_wsc.py", "tools/ff1_wsc_media.py", "tools/ff1_wsc_sound.py", "data/ff1_wsc.json", "tools/ff2_wsc.py", "tools/ff2_wsc_media.py", "tools/ff2_wsc_sound.py", "data/ff2_wsc.json",
         "tools/ff1_msx.py", "tools/ff1_msx_media.py", "tools/ff1_msx_people.py", "tools/ff1_msx_sound.py", "data/ff1_msx.json",
         "tools/jclass.py", "tools/ff1_imode.py", "data/ff1_imode.json", "tools/ff2_imode.py", "data/ff2_imode.json",
         "tools/ff2_nes.py", "tools/ff2_nes_media.py", "tools/ff2_nes_people.py", "tools/ff2_nes_scenes.py", "tools/ff2_nes_rules.py", "tools/ff2_nes_menu.py",
         "tools/ff2_nes_save.py", "tools/ff2_nes_sound.py", "data/ff2_nes.json",
         "tools/ff3_nes.py", "tools/ff3_nes_media.py", "tools/ff3_nes_sound.py", "tools/ff3_nes_rules.py", "tools/mos6502.py", "data/ff3_nes.json",
         "tools/ff4_phone.py", "tools/ff4_phone_media.py", "tools/ff4_phone_battle.py", "tools/ff4_phone_snes.py", "tools/mfi.py",
         "data/ff4_phone_event_commands.json", "data/ff4_phone_fields.json", "data/ff4_phone_snes.json",
         "tools/dimensions.py", "tools/dimensions_lost.py", "tools/legends_figures.py", "tools/inflate_tail.py", "data/ffd_names.json", "schemas/ffd_android_boot_data.json",
         "schemas/ffl_imode_boot_data.json", "schemas/ffl_imode_boot_data_v6.json", "data/picture_names.json")
FILES += ("tools/snes_dis.py", "tools/snes_bench.py", "tools/snes_stage.py", "tools/ff4_snes_stage.py", "tools/ff5_snes_stage.py", "tools/ff6_snes_stage.py")
FILES += ("tools/gte.py", "tools/r3000.py", "tools/psx_gpu.py", "tools/psx_paint.py", "tools/psx_voice.py", "tools/battle_songs.py", "tools/story.py", "data/story/ff4.json", "data/story/ff5.json", "data/battle_songs.json", "tools/psx_console.py", "tools/ff7_stage.py", "tools/ff8_slot.py", "tools/ff8_stage.py", "tools/ff9_stage.py")
FILES += ("tools/psx_3d.py", "tools/ff7_psx.py", "tools/ff7_ai.py", "tools/ff7_field.py", "tools/ff7_scene.py", "tools/ff7_models.py", "tools/ff7_battle_models.py", "tools/ff7_battle_scripts.py", "tools/ff7_rules.py", "tools/ff7_save.py", "tools/ff7_world.py",
          "tools/ff7_sound.py", "tools/ff7_menus.py", "tools/ff7_shows.py", "tools/ff7_small.py", "schemas/ff7_psx.json", "data/ff7_field_commands.json", "data/ff7_battle_commands.json", "data/ff7_world_commands.json", "data/ff7_song_commands.json")
FILES += ("tools/ff8_psx.py", "tools/ff8_junction.py", "tools/ff8_battle.py", "tools/ff8_tables.py", "tools/ff8_monsters.py", "tools/ff8_ai.py", "tools/ff8_battles.py", "tools/ff8_field.py", "tools/ff8_background.py",
          "tools/ff8_card_rules.py", "tools/ff8_figures.py", "tools/ff8_scene.py", "tools/ff8_particles.py", "tools/ff8_world.py", "tools/ff8_bodies.py", "tools/ff8_actors.py", "tools/ff8_menu.py", "tools/ff8_sound.py", "tools/ff8_cards.py", "schemas/ff8_psx.json", "schemas/ff8_field_script.json")
FILES += ("tools/ff9_psx.py", "tools/ff9_text.py", "tools/ff9_tables.py", "tools/ff9_rules.py", "tools/ff9_flow.py", "tools/ff9_script.py", "tools/ff9_field.py", "tools/ff9_bodies.py", "tools/ff9_actors.py", "tools/ff9_scene.py",
          "tools/ff9_battle.py", "tools/ff9_world.py", "tools/ff9_cards.py", "tools/ff9_chocobo.py", "tools/ff9_save.py", "tools/ff9_sound.py", "schemas/ff9_psx.json", "schemas/ff9_script.json", "data/ff9_fields.json")
FILES += ("tools/js_lite.py", "tools/ffrk_cache.py", "tools/ffrk_program.py", "tools/ffrk_tables.py", "tools/ffrk_db.py", "tools/ffrk_rules.py", "tools/ffrk_media.py", "data/ffrk_names.json")
FILES += ("tools/ff4_nds.py", "tools/ff4_nds_rules.py", "tools/ff4_nds_minds.py", "tools/ff4_nds_maps.py", "tools/ff4_nds_media.py", "tools/ff4_nds_save.py", "data/ff4_nds.json", "data/ff4_nds_script.json", "tools/ff4_editions.py", "data/ff4_editions.json", "tools/ff4_nds_scenes.py", "data/ff4_nds_scenes.json", "tools/ff4_nds_deeds.py")
FILES += ("tools/pr_bundle.py", "tools/pr_meta.py", "tools/pr_game.py", "tools/pr_media.py", "data/pr_builds.json", "data/pr_commands.json", "data/pr_columns.json", "data/pr_syscalls.json")
FILES += ("tools/pr_program.py", "tools/pr_oracle.py", "tools/pr_rules.py", "tools/pr_rules_ff5.py", "tools/pr_rules_ff6.py", "tools/pr_rules_ff6_words.py", "tools/pr_rules_words.py", "tools/pr_rules_numbers.py", "tools/pr_rules_turns.py", "tools/pr_rules_growth.py", "tools/pr_rules_between.py", "tools/pr_rules_spoils.py", "tools/pr_rules_learning.py", "data/pr_rule_vectors.json")   # the rules of battle of the Pixel Remasters and their test against the program
FILES += ("tools/nds.py", "tools/ff3_nds.py", "tools/ff3_nds_rules.py", "tools/ff3_nds_maps.py", "tools/ff3_nds_menus.py", "tools/ff3_nds_effects.py", "tools/ff3_nds_save.py", "tools/ff3_editions.py", "data/ff3_editions.json", "tools/nds_2d.py", "tools/nds_sound.py", "tools/nds_textures.py", "tools/ff3_psp.py", "tools/ff3_psp_media.py", "data/ff3_psp.json", "data/ff3_nds.json", "data/ff3_nds_script.json")
FILES += ("tools/ff4_concord.py", "tools/song_match.py", "data/ff4_concord.json", "tools/ff4_module.py", "tools/module_check.py", "tools/module_ways.py", "tools/module_people.py", "tools/module_scenes.py", "tools/module_songs.py", "tools/module_songs_play.py", "tools/gba_sound.py", "tools/psx_songs.py", "tools/module_fights.py", "tools/module_save.py", "tools/module_pictures.py", "tools/module_vehicles.py", "data/module_providers.json", "tools/ff4_events.py")
FILES += ("tools/ff5_concord.py", "data/ff5_concord.json", "tools/ff5_places.py", "tools/ff5_module.py", "tools/ff5_worlds.py", "tools/ff5_android_module.py", "tools/ff5_android_people.py", "tools/ff4_people.py", "tools/ff5_people.py")
FILES += ("tools/ff6_concord.py", "data/ff6_concord.json", "tools/ff6_module.py", "tools/ff6_story.py", "data/story/ff6.json")
FILES += ("tools/ff3_concord.py", "data/ff3_concord.json", "tools/ff3_module.py")
FILES += ("tools/ff1_concord.py", "data/ff1_concord.json", "tools/ff2_concord.py", "data/ff2_concord.json", "tools/ff1_module.py", "tools/ff2_module.py")
FILES += ("data/ff7_module_recipe.json", "tools/ff7_module_tables.py", "tools/ff7_battle_made_up.py", "tools/ff7_encounters.py", "tools/ff9_encounters.py", "tools/ff9_module_battles.py", "tools/spu.py", "tools/spu_song.py", "data/ff8_module_recipe.json", "tools/ff8_module_tables.py", "tools/ff8_trade.py", "tools/ff8_use.py", "data/ff9_module_recipe.json", "tools/ff9_module_tables.py", "tools/ff9_use.py")
FILES += ("docs/games/pr-rules.md", "tools/pr_calc.py", "tools/pr_sound.py", "tools/pr_save.py", "tools/pr_textures.py", "tools/pr_concord.py", "data/pr_save.json", "data/pr_concord.json", "data/pr_special.json", "tools/pr_effects.py", "tools/pr_effect_play.py", "tools/pr_shader.py", "tools/pr_moving.py", "tools/pr_module.py")


def content(path: Path) -> bytes:
    """File bytes with Unix line endings, so that a Windows checkout hashes the same."""
    return path.read_bytes().replace(b"\r\n", b"\n")


def sha(path: Path) -> str:
    return hashlib.sha256(content(path)).hexdigest()


def changed_here() -> list[str]:
    """Copied files that differ from SOURCE.json."""
    recorded = json.loads((TARGET / "SOURCE.json").read_text(encoding="utf-8"))["files"]
    return sorted(name for name in set(FILES) | set(recorded)
                  if not (TARGET / name).is_file() or sha(TARGET / name) != recorded.get(name))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--from", dest="source", type=Path, default=ROOT.parent / "FFSentinel", help="FFSentinel checkout")
    p.add_argument("--check", action="store_true", help="compare only, write nothing")
    p.add_argument("--only", nargs="+", metavar="TEXT", help="copy only files whose name contains one of these; SOURCE.json notes their commit apart")
    a = p.parse_args(argv)
    if a.check:
        bad = changed_here()
        print("copy matches SOURCE.json" if not bad else "changed here: " + ", ".join(bad))
        if a.source.is_dir():
            old = [name for name in FILES if sha(a.source / name) != sha(TARGET / name)]
            print("copy is current" if not old else "FFSentinel differs: " + ", ".join(old))
        return 1 if bad else 0
    if not a.source.is_dir():
        p.error(f"no FFSentinel checkout at {a.source}; pass --from")
    git = lambda *args: subprocess.run(["git", "-C", str(a.source), *args], capture_output=True, text=True,
                                       check=True).stdout.strip()
    chosen = [name for name in FILES if not a.only or any(text in name for text in a.only)]
    if git("status", "--porcelain", "--", *chosen):
        p.error("these FFSentinel files have uncommitted changes; commit them first")
    record = {"repository": "https://github.com/sourmelee/FFSentinel", "commit": git("rev-parse", "HEAD"), "files": {}}
    if a.only:
        head, record = record["commit"], json.loads((TARGET / "SOURCE.json").read_text(encoding="utf-8"))
        record["later"] = {**record.get("later", {}), **dict.fromkeys(chosen, head)}
    for name in chosen:
        target = TARGET / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content(a.source / name))
        record["files"][name] = sha(target)
    (TARGET / "SOURCE.json").write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"copied {len(chosen)} files from {(head if a.only else record['commit'])[:7]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
