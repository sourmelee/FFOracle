"""Event scripts of Final Fantasy for PlayStation, for Script Tools: those of the WonderSwan Color, whose groups and numbers they keep."""
from __future__ import annotations

from ..ff1wsc.scripts import CALL, JUMP, Ff1WscAiService, Ff1WscEventService
from ..ffsentinel import tool


class Ff1PsxEventService(Ff1WscEventService):
    @staticmethod
    def at(place):
        """The place in the unpacked file that holds the scripts."""
        return f"{place % tool('ff1_psx').ROOM:05X}"

    def told(self, op, v):
        """Places that a command names are shortened like those before the commands."""
        room = tool("ff1_psx").ROOM
        text, links = super().told(op, v)
        if op in (JUMP, CALL):
            return f"{self.game.book['commands'][f'{op:02X}']['name']} {v[0] % room:05X}", links
        for value in v:
            if value >= room:
                text = text.replace(f"{value:04X}", f"{value % room:05X}")
        return text, links


class Ff1PsxAiService(Ff1WscAiService):
    pass
