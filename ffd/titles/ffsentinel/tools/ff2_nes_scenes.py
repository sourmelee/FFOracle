#!/usr/bin/env python3
"""Final Fantasy II for the Famicom (Japan): the scenes, scripts of bank 0D read in place of the buttons.

  python3 -B tools/ff2_nes_scenes.py ROM.nes --check            # the scripts lie seam to seam and every step is known
  python3 -B tools/ff2_nes_scenes.py ROM.nes --scene 0A         # one scene in words (hex, 00 to 19; "all" for every scene)
  python3 -B tools/ff2_nes_scenes.py ROM.nes --english PROTO.nes --scene 16
  python3 -B tools/ff2_nes_scenes.py ROM.nes --flags            # which scene sets or clears which flag
  python3 -B tools/ff2_nes_scenes.py ROM.nes --starts           # what starts each scene

A scene has a place in the list at 0D:BFC0. 0F:C6F4 takes its number, puts the place into 72 and 73 and
sets 6C to 1; from then on 0F:DB5C reads the script where it would read the buttons, and 03:A000 works
each step (people: 03:AD48, the party: 03:A07F, the rest: 03:B4F7). Reads the owner's file only.
"""
import argparse, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff2_nes

BANK = 0x0D * 0x4000
PLACES, COUNT, FIRST = 0xBFC0, 26, 0x8000
WAYS = ('right', 'left', 'down', 'up')                         # 03:A0DF: the bits 01, 02, 04, 08 of the buttons; 03:AFD2 for people
ONE = {0xE0: 'the picture shakes, with noise (03:B691)', 0xE1: 'the scene ends, and the show at 03:A5B8 runs', 0xE2: 'the party goes back out of the map and show 5 runs (44 becomes 40, 6C becomes 5)',
       0xE3: 'the colours fade (0F:DCE3 with 61 = 5)', 0xE4: 'a show with a fixed length (03:AD28)', 0xE5: 'a show with noise (03:B398); bit 2 of 6013 is set',
       0xE6: 'the picture flashes for 17 frames (03:B669)', 0xE7: 'a picture of its own fills the screen (0F:F34D)', 0xE8: 'the colours fade and a button is waited for (0F:DD27 with 61 = 2)',
       0xE9: 'a show (03:A27D)', 0xEA: 'the fourth member changes places with the one put away (03:B717)', 0xEB: 'the fourth member changes places with the one put away (03:B717)',
       0xEC: 'the fourth member changes places with the one put away (03:B717)', 0xED: 'the fourth member is put away and guest 7 takes the place (03:B6F5, 0F:C018)',
       0xEE: 'guest 9 takes the fourth place (0F:C018)', 0xEF: 'the fourth place becomes empty (62F5 becomes 80; one member is put in front, 0F:F2C8)',
       0xFD: 'the party goes back out of the map (44 becomes 40)', 0xFE: 'the script stays on this step', 0xFF: 'the scene ends (6C becomes 0)'}
TWO = {0xF0: 'says scene text', 0xF1: 'out to the world by way', 0xF2: 'into map', 0xF3: 'a battle with formation', 0xF4: 'into map', 0xF5: 'sound',
       0xF6: 'sets flag', 0xF7: 'clears flag', 0xF8: 'waits, frames:', 0xF9: 'the step before, this many times in all:', 0xFA: 'nothing', 0xFB: 'nothing', 0xFC: 'nothing'}
SQUARES = 0x0B00                                               # 00:8B00: what each of a map's 128 squares does, two bytes
JUMPS = (0x3CEED, 'cf0dcf0dcf0dcf0fcf18cf36cf47' + 'cf50' * 8)        # 0F:CEED: where the numbers 0 to 14 of such a square lead; the conditions in starts() were read there
NEW_SKILLS_3 = 0x10C0                                          # 00:90C0: the third member's second 64 bytes in a new game
ENDS = (0xFF, 0xFE, 0xE1)                                      # steps after which the script is not read on


class Scenes:
    def __init__(self, rom): self.rom = rom; self.b = rom.b

    def place(self, n): p = BANK + PLACES - 0x8000 + 2 * n; return self.b[p] | self.b[p + 1] << 8

    def steps(self, n, end=None):
        """The steps of scene ``n`` as (address, bytes): up to the next scene's place (``end``), or to a step that ends the script."""
        at = self.place(n); out = []
        while end is None or at < end:
            code = self.b[BANK + at - 0x8000]; size = 2 if 0xF0 <= code <= 0xFC else 1; out.append((at, bytes(self.b[BANK + at - 0x8000:BANK + at - 0x8000 + size]))); at += size
            if end is None and code in ENDS: break
        return out, at

    def all(self):
        """Every scene's steps, each read up to the next scene's place; the last one up to its end step. Gives (list of step lists, the address after the last)."""
        places = [self.place(n) for n in range(COUNT)]; order = sorted(set(places)); out = []; last = None
        for n in range(COUNT):
            i = order.index(places[n]); s, at = self.steps(n, order[i + 1] if i + 1 < len(order) else None); out.append(s)
            if i + 1 == len(order): last = at
        return out, last

    def word(self, step):
        code = step[0]
        if code < 0xC0:
            who, act = code >> 4, code & 15; p = 'person %X' % who
            if act < 4: return '%s walks %s' % (p, WAYS[act])
            if act < 8: return '%s turns %s' % (p, WAYS[act & 3])
            if act < 12: return '%s appears, turned %s' % (p, WAYS[act & 3])
            return p + (' moves its legs where it stands (7501 or 40)', ' stops moving its legs (7501 and A0)', ' goes', ' goes')[act - 12]
        if code < 0xD0:
            act = code & 15
            if act < 4: return 'the party walks %s' % WAYS[act]
            if act < 8: return 'the party turns %s' % WAYS[act & 3]
            return ('the party presses A', 'the party presses B', 'Start is pressed', 'Select is pressed', 'a frame passes', 'a frame passes', 'a frame passes', 'no direction is held')[act - 8]
        if code < 0xE0: return 'bit %d of the story byte %04X is turned over' % (code & 7, 0x6012 + (code >> 3 & 1))
        if code in ONE: return ONE[code]
        n = step[1]
        if code == 0xF0: return 'says scene text %d: %s' % (n, self.rom.said('scenes', n)[:70])
        if code in (0xF6, 0xF7): return '%s %02X' % (TWO[code], n)
        if code in (0xF8, 0xF9): return '%s %d' % (TWO[code], n)
        return '%s %02X' % (TWO[code], n)

    def words(self, n):
        """Scene ``n`` as lines of text. A step F9 follows the walking step it repeats: with the count 7 the step is done 7 times in all."""
        out = []; S = self.steps(n)[0]
        for i, (at, step) in enumerate(S):
            if step[0] == 0xF9: continue
            times = '%d times: ' % S[i + 1][1][1] if i + 1 < len(S) and S[i + 1][1][0] == 0xF9 else ''
            out.append('0D:%04X  %-5s  %s%s' % (at, step.hex(), times, self.word(step)))
        return out

    def starts(self):
        """What starts each scene: scene -> list of words. Squares of maps (0F:CC21, the list of what squares do at 00:8B00), people's routines, and five places in the program."""
        import ff2_nes_people
        out = {n: [] for n in range(COUNT)}; add = lambda n, text: out.setdefault(n, []).append(text)
        for sq in range(128):
            first, n = self.b[SQUARES + 2 * sq], self.b[SQUARES + 2 * sq + 1]
            if first & 9 == 8 and n >= 3: add(n, 'stepping on square %02X of a map%s' % (sq, {3: ', while flag 01 is clear', 4: ', while the Goddess\'s Bell is held and flag 37 is clear', 5: ', while flags 03 and 20 are set', 6: ', while flag 28 is set'}.get(n, '')))
        w = ff2_nes_people.Walk(self.rom)

        def scan(tree, kind, how):
            for item in tree:
                if item[0] == 'if': scan(item[2], kind, how); scan(item[3], kind, how)
                elif item[0] == 'do' and item[1][0] == 'store' and item[1][1] == 0x6C:
                    v = item[1][2]; n = self.rom.person(kind)[1][v[1]] if v[0] == 'row' else v[1]; text = how % kind
                    if text not in out.setdefault(n, []): add(n, text)
        for kind in range(0x60): scan(w.tree(w.place(kind)), kind, 'speaking to a person of kind %02X')
        for conds, effects in w.paths(w.after(True)):
            for e in effects:
                if e[0] == 'store' and e[1] == 0x6C:
                    kind, thing = [c[1][2] for c in conds if c[0] == 'zero' and c[1][0] == 'compare' and c[2]][:2]
                    add(self.rom.person(kind)[1][e[2][1]], 'showing thing %02X to a person of kind %02X' % (thing, kind))
        add(0, 'boarding the ship for the first time (0F:C6B4)'); add(1, 'boarding the ferry while bit 0 of 600C is clear (0F:C6EE)'); add(2, 'boarding the ferry while bit 0 of 600C is set (0F:C6EE)')
        add(0x16, 'the special square 0 of the world (0F:C9B8)')
        kept = self.b[NEW_SKILLS_3 + 0x3A], self.b[NEW_SKILLS_3 + 0x3B]
        add(kept[0], 'the sanctuary (0E:8CF6; the number is kept at 62BA, %02X in a new game)' % kept[0]); add(kept[1], 'the inn (0E:8DCA; the number is kept at 62BB, %02X in a new game)' % kept[1])
        return out

    def flags(self):
        """(flag, set or cleared, scene) for every step F6 and F7."""
        return [(step[1], step[0] == 0xF6, n) for n in range(COUNT) for _at, step in self.steps(n)[0] if step[0] in (0xF6, 0xF7)]


def checks(rom):
    s = Scenes(rom); out = []; say = lambda *a: out.append(a); places = [s.place(n) for n in range(COUNT)]
    say('places of scenes that rise from 0D:8000, one after the other', sum(a < b for a, b in zip(places, places[1:])) + (places[0] == FIRST), COUNT)
    say('places after the 26 that are the filler 0200', sum(s.place(n) == 0x0200 for n in range(COUNT, 32)), 6)
    steps, last = s.all(); flat = [st for sc in steps for _at, st in sc]
    say('scenes whose steps end exactly where the next scene begins (no step runs over a seam)', sum(sc[-1][0] + len(sc[-1][1]) == (places[n + 1] if n + 1 < COUNT else last) for n, sc in enumerate(steps)), COUNT)
    count = rom.table('scenes')[2]; first_text = min(rom.text_at('scenes', i) for i in range(count)) - BANK + 0x8000; left = bytes(rom.b[BANK + last - 0x8000:BANK + first_text - 0x8000])
    say('the last scene ends at 0D:87E0 and the texts said in scenes begin at 0D:87EC', (last, first_text), (0x87E0, 0x87EC))
    say('of the 12 bytes between, reached by no place, the first five are the last five of the last scene once more (%s); the other seven stay unknown (%s)' % (left[:5].hex(' '), left[5:].hex(' ')),
        left[:5], bytes(rom.b[BANK + last - 0x8000 - 5:BANK + last - 0x8000]))
    say('scenes whose last step ends the script (FF)', sum(sc[-1][1][0] == 0xFF for sc in steps), COUNT)
    walks = lambda st: st[0] < 0xC4 and st[0] & 15 < 4
    say('steps F9 (the step before, several times in all) that follow a walking step of a person or of the party', sum(walks(a) for a, b in zip(flat, flat[1:]) if b[0] == 0xF9), sum(a[0] == 0xF9 for a in flat))
    texts = [st[1] for st in flat if st[0] == 0xF0]
    say('scene texts said by a step F0 that are inside the list of %d; %d different ones are said' % (count, len(set(texts))), sum(n < count for n in texts), len(texts))
    say('steps in all: %d; steps that do nothing (FA, FB, FC): %d' % (len(flat), sum(st[0] in (0xFA, 0xFB, 0xFC) for st in flat)), True, True)
    jumps = ''.join('%02x%02x' % (rom.b[JUMPS[0] + 2 * i + 1], rom.b[JUMPS[0] + 2 * i]) for i in range(15))
    say('the list of places for the numbers 0 to 14 of a square that starts something (0F:CEED) is the one the conditions were read from', jumps == JUMPS[1], True)
    starts = s.starts()
    say('scenes for which something that starts them is found', sum(bool(starts[n]) for n in range(COUNT)), COUNT)
    say('numbers that something would start and that are no scene: %s' % ', '.join('%02X by %s' % (n, '; '.join(v)) for n, v in sorted(starts.items()) if n >= COUNT), sum(n >= COUNT for n in starts), 1)
    return out


def main():
    a = argparse.ArgumentParser(description=__doc__.split('\n')[0]); a.add_argument('rom'); a.add_argument('--check', action='store_true'); a.add_argument('--english', metavar='PROTOTYPE')
    a.add_argument('--scene', help='hex, 00 to 19, or "all"'); a.add_argument('--flags', action='store_true'); a.add_argument('--starts', action='store_true')
    a = a.parse_args(); rom = ff2_nes.Rom(a.rom)
    if not rom.known: sys.exit('not the Japanese cartridge')
    if a.english: rom.other = ff2_nes.Rom(a.english)
    s = Scenes(rom); bad = 0
    try:
        if a.check:
            for what, good, of in checks(rom):
                bad += good != of; count = '%d of %d' % (good, of) if type(of) is int and of < 4096 else ''
                print('%s  %s  %s' % ('ok  ' if good == of else 'open', count, what))
        for n in (range(COUNT) if a.scene == 'all' else [int(a.scene, 16)] if a.scene else []):
            print('scene %02X at 0D:%04X' % (n, s.place(n)))
            for line in s.words(n): print('  ' + line)
        if a.starts:
            for n, v in sorted(s.starts().items()): print('scene %02X: %s' % (n, '; '.join(v) or 'nothing found'))
        if a.flags:
            for flag, on, n in sorted(s.flags()): print('flag %02X %s in scene %02X' % (flag, 'set' if on else 'cleared', n))
    except BrokenPipeError: pass
    return 1 if bad else 0


if __name__ == '__main__': sys.exit(main())
