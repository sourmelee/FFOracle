"""Event scripts of Final Fantasy III for PSP: the forms and words of the Nintendo DS game, with six instructions of the disc's own."""
from __future__ import annotations

from ..ff3nds.scripts import Ff3NdsAiService, Ff3NdsEventService


class Ff3PspEventService(Ff3NdsEventService):
    pass


class Ff3PspAiService(Ff3NdsAiService):
    note = Ff3NdsAiService.note + "; the rule was read in the Nintendo DS cartridge's program, this disc's is closed"
