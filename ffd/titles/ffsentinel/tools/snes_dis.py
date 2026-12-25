#!/usr/bin/env python3
"""65C816 disassembler for SNES ROM images (HiROM or LoROM), with M/X tracking by following the code.

It follows branches, JMP and (optionally) JSR/JSL from the given entry points, carrying the accumulator and index
widths through REP/SEP, PHP/PLP. After a call the widths are assumed to be unchanged. Bytes never reached are not
printed. Read-only; print the listing to your terminal, do not commit it (clean-room rule).

Usage:
  python3 -B tools/snes_dis.py ROM C2/0000 [C2/1234 ...] [--m 8|16] [--x 8|16] [--calls] [--limit N]
  python3 -B tools/snes_dis.py ROM --find D1/0B80 [--span 16] [--banks C0-C3]   # long operands that point there
  python3 -B tools/snes_dis.py ROM --words C2/5000 16                           # a table of 16-bit words
"""
import argparse
import sys

# mode letters: see operand(); one entry per opcode
OPS = ('BRK.b ORA.dxi COP.b ORA.s TSB.d ORA.d ASL.d ORA.dil PHP ORA.m ASL.A PHD TSB.a ORA.a ASL.a ORA.l '
       'BPL.r ORA.diy ORA.di ORA.siy TRB.d ORA.dx ASL.dx ORA.dily CLC ORA.ay INC.A TCS TRB.a ORA.ax ASL.ax ORA.lx '
       'JSR.a AND.dxi JSL.l AND.s BIT.d AND.d ROL.d AND.dil PLP AND.m ROL.A PLD BIT.a AND.a ROL.a AND.l '
       'BMI.r AND.diy AND.di AND.siy BIT.dx AND.dx ROL.dx AND.dily SEC AND.ay DEC.A TSC BIT.ax AND.ax ROL.ax AND.lx '
       'RTI EOR.dxi WDM.b EOR.s MVP.mv EOR.d LSR.d EOR.dil PHA EOR.m LSR.A PHK JMP.a EOR.a LSR.a EOR.l '
       'BVC.r EOR.diy EOR.di EOR.siy MVN.mv EOR.dx LSR.dx EOR.dily CLI EOR.ay PHY TCD JML.l EOR.ax LSR.ax EOR.lx '
       'RTS ADC.dxi PER.rl ADC.s STZ.d ADC.d ROR.d ADC.dil PLA ADC.m ROR.A RTL JMP.ai ADC.a ROR.a ADC.l '
       'BVS.r ADC.diy ADC.di ADC.siy STZ.dx ADC.dx ROR.dx ADC.dily SEI ADC.ay PLY TDC JMP.axi ADC.ax ROR.ax ADC.lx '
       'BRA.r STA.dxi BRL.rl STA.s STY.d STA.d STX.d STA.dil DEY BIT.m TXA PHB STY.a STA.a STX.a STA.l '
       'BCC.r STA.diy STA.di STA.siy STY.dx STA.dx STX.dy STA.dily TYA STA.ay TXS TXY STZ.a STA.ax STZ.ax STA.lx '
       'LDY.x LDA.dxi LDX.x LDA.s LDY.d LDA.d LDX.d LDA.dil TAY LDA.m TAX PLB LDY.a LDA.a LDX.a LDA.l '
       'BCS.r LDA.diy LDA.di LDA.siy LDY.dx LDA.dx LDX.dy LDA.dily CLV LDA.ay TSX TYX LDY.ax LDA.ax LDX.ay LDA.lx '
       'CPY.x CMP.dxi REP.b CMP.s CPY.d CMP.d DEC.d CMP.dil INY CMP.m DEX WAI CPY.a CMP.a DEC.a CMP.l '
       'BNE.r CMP.diy CMP.di CMP.siy PEI.di CMP.dx DEC.dx CMP.dily CLD CMP.ay PHX STP JML.ail CMP.ax DEC.ax CMP.lx '
       'CPX.x SBC.dxi SEP.b SBC.s CPX.d SBC.d INC.d SBC.dil INX SBC.m NOP XBA CPX.a SBC.a INC.a SBC.l '
       'BEQ.r SBC.diy SBC.di SBC.siy PEA.a SBC.dx INC.dx SBC.dily SED SBC.ay PLX XCE JSR.axi SBC.ax INC.ax SBC.lx').split()
LEN = {'b': 1, 'r': 1, 'rl': 2, 'mv': 2, 'l': 3, 'lx': 3, 'a': 2, 'ax': 2, 'ay': 2, 'ai': 2, 'axi': 2, 'ail': 2, 'A': 0}
SHOW = {'d': '$%02x', 'dx': '$%02x,X', 'dy': '$%02x,Y', 'di': '($%02x)', 'dxi': '($%02x,X)', 'diy': '($%02x),Y',
        'dil': '[$%02x]', 'dily': '[$%02x],Y', 's': '$%02x,S', 'siy': '($%02x,S),Y', 'b': '#$%02x',
        'a': '$%04x', 'ax': '$%04x,X', 'ay': '$%04x,Y', 'ai': '($%04x)', 'axi': '($%04x,X)', 'ail': '[$%04x]',
        'l': '$%06x', 'lx': '$%06x,X'}


class Rom:
    def __init__(self, path):
        b = open(path, 'rb').read()
        self.b = b[512:] if len(b) % 1024 == 512 else b
        self.hi = self.score(0xffc0) >= self.score(0x7fc0)

    def score(self, h):
        return sum(32 <= c < 127 for c in self.b[h:h + 21]) + (self.b[h + 0x15] & 1 == (h == 0xffc0)) * 8

    def off(self, a):
        bank, w = a >> 16, a & 0xffff
        o = ((bank & 0x3f) << 16 | w) if self.hi else ((bank & 0x7f) << 15 | (w & 0x7fff))
        return o if o < len(self.b) else None


def addr(s):
    s = s.replace('/', '').replace(':', '').replace('$', '')
    return int(s, 16)


def decode(rom, pc, m, x):
    """(length, mnemonic, mode, operand value) at pc for widths m, x (True = 8 bit)."""
    o = rom.off(pc)
    op = rom.b[o]
    name, _, mode = OPS[op].partition('.')
    n = {'m': 1 if m else 2, 'x': 1 if x else 2}.get(mode, LEN.get(mode, 1 if mode else 0))
    return n + 1, name, mode, int.from_bytes(rom.b[o + 1:o + 1 + n], 'little')


def text(pc, n, name, mode, v):
    if mode in ('m', 'x'):
        return '%s #$%0*x' % (name, 2 * (n - 1), v)
    if mode == 'r':
        return '%s $%04x' % (name, (pc + 2 + (v - 256 if v > 127 else v)) & 0xffff)
    if mode == 'rl':
        return '%s $%04x' % (name, (pc + 3 + v) & 0xffff)
    if mode == 'mv':
        return '%s $%02x,$%02x' % (name, v >> 8, v & 255)
    if mode in ('', 'A'):
        return name
    return name + ' ' + SHOW[mode] % v


def trace(rom, entries, m=True, x=True, calls=False, limit=4000):
    """{pc: (length, text, m, x)} for everything reached."""
    todo = [(e, m, x) for e in entries]
    seen = {}
    while todo and len(seen) < limit:
        pc, m, x = todo.pop()
        stack = []
        while pc not in seen and rom.off(pc) is not None and len(seen) < limit:
            n, name, mode, v = decode(rom, pc, m, x)
            seen[pc] = (n, text(pc, n, name, mode, v), m, x)
            nxt = (pc & 0xff0000) | ((pc + n) & 0xffff)
            if name == 'REP':
                m, x = m and not v & 0x20, x and not v & 0x10
            elif name == 'SEP':
                m, x = m or bool(v & 0x20), x or bool(v & 0x10)
            elif name == 'PHP':
                stack.append((m, x))
            elif name == 'PLP' and stack:
                m, x = stack.pop()
            if mode == 'r':
                t = (pc & 0xff0000) | ((pc + 2 + (v - 256 if v > 127 else v)) & 0xffff)
                if name == 'BRA':
                    pc = t
                    continue
                todo.append((t, m, x))
            elif mode == 'rl' and name == 'BRL':
                pc = (pc & 0xff0000) | ((pc + 3 + v) & 0xffff)
                continue
            elif name in ('JMP', 'JML'):
                if mode in ('a', 'l'):
                    pc = v if mode == 'l' else (pc & 0xff0000) | v
                    continue
                break
            elif name in ('JSR', 'JSL') and calls and mode in ('a', 'l'):
                todo.append((v if mode == 'l' else (pc & 0xff0000) | v, m, x))
            elif name in ('RTS', 'RTL', 'RTI', 'BRK', 'STP'):
                break
            pc = nxt
    return seen


def find(rom, target, span, banks):
    """Long-addressed operands (l, lx modes) whose address falls in [target, target + span)."""
    longops = {i for i, t in enumerate(OPS) if t.endswith(('.l', '.lx'))}
    for bank in banks:
        for w in range(0x10000 if rom.hi else 0x8000):
            pc = bank << 16 | (w if rom.hi else w | 0x8000)
            o = rom.off(pc)
            if o is None or o + 4 > len(rom.b) or rom.b[o] not in longops:
                continue
            v = int.from_bytes(rom.b[o + 1:o + 4], 'little')
            if target <= v < target + span:
                yield pc, OPS[rom.b[o]].split('.')[0], v


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('rom')
    ap.add_argument('at', nargs='*')
    ap.add_argument('--m', type=int, default=8)
    ap.add_argument('--x', type=int, default=8)
    ap.add_argument('--calls', action='store_true')
    ap.add_argument('--limit', type=int, default=400)
    ap.add_argument('--find')
    ap.add_argument('--span', type=lambda s: int(s, 0), default=1)
    ap.add_argument('--banks', default='C0-C4')
    ap.add_argument('--words', nargs=2)
    a = ap.parse_args()
    rom = Rom(a.rom)
    if a.find:
        lo, hi = (int(v, 16) for v in a.banks.split('-'))
        for pc, name, v in find(rom, addr(a.find), a.span, range(lo, hi + 1)):
            print('%02X/%04X %s $%06x' % (pc >> 16, pc & 0xffff, name, v))
        return 0
    if a.words:
        o = rom.off(addr(a.words[0]))
        print(' '.join('%04x' % int.from_bytes(rom.b[o + 2 * i:o + 2 * i + 2], 'little') for i in range(int(a.words[1], 0))))
        return 0
    seen = trace(rom, [addr(s) for s in a.at], a.m == 8, a.x == 8, a.calls, a.limit)
    last = None
    for pc in sorted(seen):
        n, t, m, x = seen[pc]
        if last is not None and pc != last:
            print()
        print('%02X/%04X %s%s %s' % (pc >> 16, pc & 0xffff, 'm' if m else 'M', 'x' if x else 'X', t))
        last = pc + n
    return 0


if __name__ == '__main__':
    sys.exit(main())
