"""Event commands of both versions.

Both programs share one script language: the same command numbers, the same operands in the same order. They differ in the
width of a few operands (the phone keeps small numbers in a byte) and in their unit: **Android counts twice as many frames and
twice as many dots**. Learned from 43,157 command pairs of the 522 maps that both versions have and checked against them
(``tools/bridge.py check``). A command that the other side does not have becomes ``NOTHING`` (0x05, which both programs read
and ignore), so that every jump keeps its target; :class:`Report` counts what was lost.
"""
from __future__ import annotations

import struct
from collections import Counter
from typing import Dict, List, Optional, Tuple

NOTHING = b"\x05"
SAME, TWICE = 1, 2

#: command -> operands that differ: (bytes on the phone, bytes on Android, factor, signed); what stands behind them is equal
OPERANDS: Dict[int, List[Tuple[int, int, int, bool]]] = {
    0x00: [(2, 2, SAME, False), (1, 1, SAME, False), (1, 2, SAME, False)],                                    # message, flags, argument
    0x22: [(1, 1, SAME, False), (1, 2, TWICE, True)], 0x23: [(1, 1, SAME, False), (1, 2, TWICE, True)],       # who, dots
    0x25: [(5, 5, SAME, False), (1, 1, SAME, False), (1, 2, SAME, False), (2, 2, SAME, False),                # effect: from, to
           (1, 1, SAME, False), (1, 2, SAME, False), (2, 2, SAME, False)],
    0x27: [(4, 4, SAME, False), (1, 2, TWICE, False)], 0x2A: [(6, 6, SAME, False), (1, 2, TWICE, False)],     # ..., frames
    0x2C: [(2, 2, SAME, False), (1, 2, TWICE, False), (1, 1, SAME, False), (1, 2, TWICE, False), (1, 1, SAME, False), (1, 2, TWICE, False)],
    0x32: [(1, 2, TWICE, False)], 0x34: [(2, 2, SAME, False), (1, 2, TWICE, False)],
    0x43: [(1, 1, SAME, False), (1, 2, TWICE, False)], 0x72: [(1, 1, SAME, False), (1, 2, TWICE, False)], 0x74: [(1, 1, SAME, False), (1, 2, TWICE, False)],
}
#: 0x4f OpenShop: 9 bytes, then the goods as u16: 16 places on the phone, 64 on Android
SHOP_HEAD, SHOP_PHONE, SHOP_ANDROID = 9, 16, 64
#: Android commands that no phone program has: screen filter, script buttons, world map
ANDROID_ONLY = {0x96: "screen filter", 0xA0: "script button", 0xA1: "script button", 0xAA: "world map", 0xAB: "0xab"}
#: phone commands that Android's program does not have
PHONE_ONLY = {0x0C: "battle commands of a member", 0x15: "entry list bit", 0x3E: "choice of an item", 0x5C: "member flag"}

#: 0x01 (a line of text that stands or scrolls): places and sizes were set by hand for the wider screen.
#: (y, height) on the phone -> on Android, as the developers did it; others follow the rule below
SENTENCES = {(100, 200): (110, 384), (80, 200): (90, 384), (148, 200): (190, 384), (150, 170): (180, 384), (8, 60): (16, 100), (8, 48): (16, 100)}
PHONE_WIDTH, ANDROID_WIDTH = 240, 640
CENTRE_PHONE, CENTRE_ANDROID = 120, 320


class Report(Counter):
    """What a conversion could not carry over: {reason: times}; ``places`` has the first places of each."""

    def __init__(self):
        super().__init__()
        self.places: Dict[str, list] = {}
        self.here: tuple = ()

    def lost(self, reason: str, place=None):
        self[reason] += 1
        places = self.places.setdefault(reason, [])
        if len(places) < 8:
            places.append(place if place is not None else self.here)


def _resize(c: bytes, specs, to_android: bool, report: Report) -> bytes:
    out, p = bytearray(c[:1]), 1
    for phone, android, factor, signed in specs:
        a, b = (phone, android) if to_android else (android, phone)
        v = int.from_bytes(c[p:p + a], "big", signed=signed)
        p += a
        if factor == TWICE:
            if to_android:
                v *= 2
            else:
                if v % 2:
                    report.lost(f"{c[0]:#04x}: an odd number halved")
                v = (abs(v) + 1) // 2 * (1 if v >= 0 else -1)    # one frame stays one frame
        low, high = (-(1 << 8 * b - 1), (1 << 8 * b - 1) - 1) if signed else (0, (1 << 8 * b) - 1)
        if not low <= v <= high:
            report.lost(f"{c[0]:#04x}: {v} does not fit, {min(max(v, low), high)} used")
            v = min(max(v, low), high)
        out += v.to_bytes(b, "big", signed=signed)
    return bytes(out) + c[p:]


def _sentence(c: bytes, to_android: bool, report: Report) -> bytes:
    """0x01: message, time shown, pause, mode, alignment, spacing, x, y, width, height, wait, two colours."""
    if to_android:
        shown, pause, x, y, w, h = c[3], c[4], c[8], c[9] << 8 | c[10], c[11], c[12] << 8 | c[13]
        y, h = SENTENCES.get((y, h), (y, h))
        return c[:3] + struct.pack(">HH", 2 * shown, 2 * pause) + c[5:8] + struct.pack(">4H", x, y, ANDROID_WIDTH if w == PHONE_WIDTH else w, h) + c[14:]
    shown, pause = struct.unpack_from(">HH", c, 3)
    x, y, w, h = struct.unpack_from(">4H", c, 10)
    known = next((k for k, v in SENTENCES.items() if v == (y, h)), None)
    back = known
    if known is None:
        back = (y * 5 // 6, h * 5 // 6) if w > PHONE_WIDTH else (y, h)               # 384 lines of picture against 320
        report.lost("0x01: place of a text estimated")
    if x + min(w, 32) > PHONE_WIDTH:                                                         # to the right of the phone's picture
        x = x * PHONE_WIDTH // ANDROID_WIDTH
    if w > PHONE_WIDTH:
        w = min(PHONE_WIDTH, w * PHONE_WIDTH // ANDROID_WIDTH) if known is None else PHONE_WIDTH
    for name, v in (("time", (shown + 1) // 2), ("time", (pause + 1) // 2), ("x", x)):
        if v > 255:
            report.lost(f"0x01: {name} {v} does not fit, 255 used")
    return c[:3] + bytes([min((shown + 1) // 2, 255), min((pause + 1) // 2, 255)]) + c[7:10] + bytes([min(x, 255)]) + struct.pack(">HBH", back[0], w, back[1]) + c[18:]


def _effect_place(c: bytes, to_android: bool) -> bytes:
    """0x25: a place on the screen (kind 2) in the middle of the picture: 120 on the phone, 320 on Android."""
    wide, x, new = (2, CENTRE_PHONE, CENTRE_ANDROID) if to_android else (2, CENTRE_ANDROID, CENTRE_PHONE)
    for p in (6, 11):                                                                       # on the Android form
        if p + 2 < len(c) and c[p] == wide and int.from_bytes(c[p + 1:p + 3], "big") == x:
            c = c[:p + 1] + new.to_bytes(2, "big") + c[p + 3:]
    return c


def _shop(c: bytes, to_android: bool, report: Report) -> bytes:
    """0x4f: 16 places for goods on the phone, 64 on Android."""
    places = SHOP_ANDROID if to_android else SHOP_PHONE
    goods, size = c[SHOP_HEAD + 1:], 2 * places
    if any(goods[size:]):
        report.lost(f"0x4f: goods past place {places} left out")
        return c[:SHOP_HEAD] + bytes([min(c[SHOP_HEAD], places)]) + goods[:size]
    return c[:SHOP_HEAD + 1] + goods[:size].ljust(size, b"\0")


def convert(c: bytes, to_android: bool, report: Optional[Report] = None) -> bytes:
    """One command in the form of the other version."""
    report = Report() if report is None else report
    if not c:
        return c
    op = c[0]
    if op == 0x01:
        return _sentence(c, to_android, report)
    if op == 0x4F:
        return _shop(c, to_android, report)
    if op == 0x25:
        if to_android:
            return _effect_place(_resize(c, OPERANDS[op], True, report), True)
        return _resize(_effect_place(c, False), OPERANDS[op], False, report)
    if op in OPERANDS:
        return _resize(c, OPERANDS[op], to_android, report)
    gone = PHONE_ONLY if to_android else ANDROID_ONLY
    if op in gone:
        report.lost(f"{op:#04x}: {gone[op]}, not in the other program")
        return NOTHING
    return c


def convert_all(commands: List[bytes], to_android: bool, report: Optional[Report] = None) -> List[bytes]:
    return [convert(c, to_android, report) for c in commands]
