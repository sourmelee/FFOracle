"""The pages of Final Fantasy IV for Nintendo DS: the shared ones of ``titles.rom_pages`` with what the entry of Final Fantasy III changes in them.
Models are not read yet: there are no pages for monsters and figures. The Battle Calculator is in ``calculator.py``."""
from __future__ import annotations

from ..ff3nds.views import UNREAD, Numbered, OpensThings
from ..rom_pages import Game, make_pages
from . import export
from .data import KEY, LABELS, game_of
from .scripts import Ff4NdsAiService, Ff4NdsEventService
from .tables import Ff4NdsTables

GAME = Game("Final Fantasy IV", LABELS, {KEY: "the cartridge of Final Fantasy IV for Nintendo DS (.nds, USA)"}, game_of, Ff4NdsTables, Ff4NdsEventService, Ff4NdsAiService, export,
            usage_hint="(a number or a name; a flag of bank b: b x 10000 + its number, boxes are bank 1; op: hexadecimal)",
            ai_note=Ff4NdsAiService.note,
            sound_notes={KEY: "Songs as MIDI, their loop twice, with the titles of the game's own music player; recordings as WAV; sounds, which are short sequences, as MIDI. Instrument numbers are the "
                              "cartridge's own, so a MIDI player picks other instruments. The spoken lines are not read yet."})
make_pages(globals(), GAME, {"Nds": KEY})


class NdsMapTab(OpensThings, NdsMapTab):                   # noqa: F821 (made by make_pages)
    __doc__ = NdsMapTab.__doc__                            # noqa: F821


class NdsBrowserTab(NdsBrowserTab):                        # noqa: F821
    __doc__ = NdsBrowserTab.__doc__                        # noqa: F821
    UNREAD_NOTE = UNREAD


class NdsTextTab(Numbered, NdsTextTab):                    # noqa: F821
    __doc__ = NdsTextTab.__doc__                           # noqa: F821
