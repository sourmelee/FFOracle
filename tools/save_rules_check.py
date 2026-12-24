#!/usr/bin/env python3
"""Check the Save Editor's character rules against real FFSeraph saves.

Every character of every save is worked out again from its level, job, equipment and abilities
(``ffd.saves_view.rules``: the game's SetJobStatus) and compared with the 0x4c4 bytes that the engine
stored.  Prints how many are identical and where the others differ.  Reads only.

  save_rules_check.py EXTRACTED_GAME_DATA_DIR SAVE.ffsave ...
"""
import argparse
import collections
import copy
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from ffd.formats import ffseraph_save as F  # noqa: E402
from ffd.formats.save_edit import SaveEditError  # noqa: E402
from ffd.saves_view.rules import SaveRules  # noqa: E402
from ffd.services.assets import AssetSource  # noqa: E402
from ffd.services.tables import DataContext  # noqa: E402


def compare(rules, data):
    """[(character id, offsets that differ)] of one decoded save."""
    again = copy.deepcopy(data)
    rules.refresh(again)
    return [(old['id'], [i for i, (a, b) in enumerate(zip(bytes.fromhex(old['image']), bytes.fromhex(new['image']))) if a != b])
            for old, new in zip(data['members'], again['members'])]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('data')
    ap.add_argument('saves', nargs='+')
    args = ap.parse_args(argv)
    context = DataContext(AssetSource(None, args.data))
    if not context.available():
        sys.exit(f'error: {args.data} has no boot_data.dat')
    rules, same, total, offsets = SaveRules(context), 0, 0, collections.Counter()
    for path in args.saves:
        try:
            with open(path, 'rb') as stream:
                rows = compare(rules, F.decode(stream.read()))
        except (OSError, SaveEditError) as exc:
            print(f'{os.path.basename(path)}: {exc}')
            continue
        total += len(rows)
        for member_id, differing in rows:
            same += not differing
            offsets.update(differing)
            if differing:
                print(f"{os.path.basename(path)}: character {member_id} differs at {' '.join(f'+{i:#x}' for i in differing[:12])}"
                      + (' ...' if len(differing) > 12 else ''))
    print(f'{same} of {total} characters are identical in all {F.MEMBER_SIZE} bytes')
    return int(same != total)


if __name__ == '__main__':
    sys.exit(main())
