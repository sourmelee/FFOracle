#!/usr/bin/env python3
"""Inspect and edit FFSeraph native saves (*.ffsave). Not for the original save.bin
(use tools/save_edit.py). Writes are non-destructive: -o OUT, or --in-place
which keeps OUT.bak first. Every edit is validated (ffd/formats/ffseraph_save.py).

  ffsave_edit.py info  FILE
  ffsave_edit.py dump  FILE              canonical lines (= FFSeraph tools/ffsave_dump)
  ffsave_edit.py json  FILE [-o OUT.json]
  ffsave_edit.py check-data FILE EXTRACTED_GAME_DATA_DIR
  ffsave_edit.py restore-party FILE (-o OUT | --in-place)
  ffsave_edit.py apply FILE EDITED.json (-o OUT | --in-place)
  ffsave_edit.py set   FILE path=value ... (-o OUT | --in-place)
     paths: gil.wallets.0=500  members.0.fields.hp=80  bags.counts.0.1=12  bank.flags1.0.3=128
  ffsave_edit.py member FILE ID key=value ... --data EXTRACTED_GAME_DATA_DIR (-o OUT | --in-place)
     a character with the game's own rules, so maximum HP, stats, commands and spells follow
     keys: name level exp job hp mp row status jp  bonus.K (0 HP, 1 MP, 2..6 stats)
           job_level.JOB job_cap.JOB job_ap.JOB  equipment.PART ability.SLOT (0 = none)
           learn.ability.N=1  learn.magic.N=0
  ffsave_edit.py move FILE map=ID x=X y=Y [layer=0 direction=1 chapter=BANK] --data DIR (-o OUT | --in-place)
     a save of a game made with FFArchitect also needs its game file: --game FILE.ffgame, found by itself in FFSeraph's library
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from ffd.formats import ffseraph_save as F  # noqa: E402
from ffd.formats import save_edit as E  # noqa: E402


def _set(d, path, value):
    keys = [int(k) if k.lstrip('-').isdigit() else k for k in path.split('.')]
    if keys[0] == 'members':        # members.<id>... addresses a member by id
        node = next(m for m in d['members'] if m['id'] == keys[1])
        rest = keys[2:]
    else:
        node, rest = d, keys
    for k in rest[:-1]:
        node = node[k]
    node[rest[-1]] = value


OPERATIONS = {'name': 'set_name', 'level': 'set_level', 'exp': 'set_exp', 'job': 'set_job', 'row': 'set_row',
              'status': 'set_status', 'jp': 'set_job_points', 'bonus': 'set_bonus', 'job_level': 'set_job_level',
              'job_cap': 'set_job_cap', 'job_ap': 'set_job_ap', 'equipment': 'set_equipment', 'ability': 'set_ability'}


def _pairs(items):
    return [(path, value) for path, _, value in (item.partition('=') for item in items)]


def _book(file, folder, path, game_path=None):
    from ffd.containers.ffgame import GameAssets, GameFile, beside
    from ffd.saves_view.book import SaveBook
    from ffd.saves_view.catalog import SaveCatalog
    from ffd.services.assets import AssetSource
    assets, wanted = AssetSource(None, folder), F.decode(file.data).get('game')
    if wanted or game_path:
        game_path = game_path or beside(path)
        if game_path is None:
            raise E.SaveEditError(f'This save belongs to “{wanted["title"]}”, a game made with FFArchitect. Give its game file with --game')
        game = GameFile(game_path)
        if wanted is None or game.id != wanted['id']:
            raise E.SaveEditError(f'{game_path} is not the game of this save')
        assets = GameAssets(assets, game)
    catalog = SaveCatalog(assets)
    if catalog.rules is None:
        raise E.SaveEditError(f'{folder} has no boot_data.dat')
    return SaveBook(file, 0, catalog)


def _edit_member(book, member_id, edits):
    """Print what else each change did."""
    if member_id not in book.member_ids():
        raise E.SaveEditError(f'The save has no character {member_id}')
    for path, value in edits:
        key, *numbers = path.split('.')
        if key == 'learn' and len(numbers) == 2 and numbers[0] in ('ability', 'magic'):
            call = ('learn', numbers[0], [int(numbers[1])], bool(int(value)))
        elif key in ('hp', 'mp') and not numbers:
            call = ('set_points', key, value)
        elif key in OPERATIONS and len(numbers) == int(key in ('bonus', 'job_level', 'job_cap', 'job_ap', 'equipment', 'ability')):
            call = (OPERATIONS[key], *map(int, numbers), value if key == 'name' else int(value, 0))
        else:
            raise E.SaveEditError(f'Unknown member key {path}')
        notes = book.change_member(call[0], member_id, *call[1:])
        print(f'{path}={value}' + (': ' + '; '.join(notes) if notes else ''))


def _move(book, edits):
    place = {**book.place(), 'layer': 0}
    keys = {'chapter': 'story'}
    for key, value in edits:
        if keys.get(key, key) not in ('map', 'x', 'y', 'layer', 'direction', 'story'):
            raise E.SaveEditError(f'Unknown place key {key}')
        place[keys.get(key, key)] = int(value)
    for line in book.change('position', tuple(place[k] for k in ('map', 'layer', 'x', 'y', 'direction')), book.catalog, place['story']):
        print(line)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('command', choices=('info', 'dump', 'json', 'apply', 'set', 'check-data', 'restore-party', 'member', 'move'))
    ap.add_argument('file')
    ap.add_argument('rest', nargs='*')
    ap.add_argument('--data', metavar='DIR', help='extracted Android game data, for member and move')
    ap.add_argument('--game', metavar='FILE', help='the .ffgame of a save that belongs to a game made with FFArchitect')
    target = ap.add_mutually_exclusive_group()
    target.add_argument('-o', '--output')
    target.add_argument('--in-place', action='store_true')
    args = ap.parse_intermixed_args(argv)
    command = args.command
    writes = command in ('apply', 'set', 'restore-party', 'member', 'move')
    if writes and not (args.output or args.in_place):
        ap.error('choose -o OUT or --in-place')
    if not writes and (args.in_place or (args.output and command != 'json')):
        ap.error('this command does not support the selected output option')
    if command in ('apply', 'check-data') and len(args.rest) != 1:
        ap.error(f'{command} requires one additional path')
    if command == 'set' and (not args.rest or any('=' not in item for item in args.rest)):
        ap.error('set requires one or more path=value arguments')
    if command in ('member', 'move'):
        edits = args.rest[command == 'member':]
        if not args.data:
            ap.error(f'{command} needs --data')
        if not edits or any('=' not in item for item in edits) or command == 'member' and not args.rest[0].isdigit():
            ap.error(f'{command} requires ' + ('a character number and ' if command == 'member' else '') + 'key=value arguments')
    if command not in ('apply', 'check-data', 'set', 'member', 'move') and args.rest:
        ap.error(f'{command} takes no additional arguments')
    try:
        if args.output and E.same_file(args.file, args.output):
            raise E.SaveEditError('Choose a different output path. Use --in-place to update a save with a backup.')
        f = F.NativeSaveFile.load(args.file)
        original = f.data
        if command == 'info':
            print(f.summary(0))
        elif command == 'dump':
            print('\n'.join(F.dump_lines(F.decode(f.data))))
        elif command == 'check-data':
            expected = F.decode(f.data)['meta']['game_data']
            actual = F.replay_data_fingerprint(args.rest[0])
            print(f'Expected {expected:016x}; found {actual:016x}')
            print('Game data matches.' if expected == actual else 'Game data differs.')
            return int(expected != actual)
        elif command == 'json':
            text = json.dumps(f.decode(0), ensure_ascii=False, indent=1)
            if args.output:
                E.write_edited_file(args.output, text.encode('utf-8'))
            else:
                print(text)
        else:
            if command == 'restore-party':
                f.restore_active_party()
            elif command == 'member':
                _edit_member(_book(f, args.data, args.file, args.game), int(args.rest[0]), _pairs(edits))
            elif command == 'move':
                _move(_book(f, args.data, args.file, args.game), _pairs(edits))
            elif command == 'apply':
                with open(args.rest[0], encoding='utf-8') as fh:
                    f.encode(0, json.load(fh))
            else:
                d = f.decode(0)
                for item in args.rest:
                    path, _, value = item.partition('=')
                    try:
                        value = json.loads(value)
                    except json.JSONDecodeError:
                        pass
                    _set(d, path, value)
                f.encode(0, d)
            path = args.file if args.in_place else args.output
            backup = E.write_edited_file(path, f.data, original=original if args.in_place else None)
            if args.in_place and backup is None:
                print(f'unchanged {path}')
            else:
                print(f'wrote {path}' + (f' (backup {backup})' if backup else ''))
    except (OSError, ValueError, TypeError, KeyError, StopIteration, IndexError) as e:
        sys.exit(f'error: {e}')


if __name__ == '__main__':
    sys.exit(main())
