"""Script Tools of Record Keeper: the scripts of enemies, and the cues of scenes in the order in which they come."""
from __future__ import annotations

from collections import defaultdict

from ...services.scripts import BscLine, EventPacket
from .data import KINDS, MENUS, FfrkGame

THEATRE, ABILITIES, BOSSES, OTHERS = range(4)
GROUPS = {THEATRE: "Theatre", ABILITIES: "Abilities", BOSSES: "Bosses", OTHERS: MENUS}
PLAIN = {"sound", "setAction", "setVisible", "playTag", "play", "suspendParticle", "resumeParticle", "setText"}
WORDS = {"next": "the next blow or scene may come", "ability": "the ability takes effect", "damage": "the damage is shown", "end": "over", "show_message": "a line of speech; its words came from the server",
         "trans_bgm": "the song changes", "trans_effect": "a transition", "special_name_in": "the name of the attack appears", "special_name_out": "the name of the attack goes",
         "bg_color_black": "the ground turns black", "bg_color_reset": "the ground turns back", "shake_single": "the screen shakes once", "stop_sound": "the sound stops"}


class FfrkEventService:
    """The interface of ``services.scripts.EventService``: an event is a file of a scene, a line is what happens at one frame."""
    USAGE = ("sound", "figure", "shows")

    def __init__(self, game: FfrkGame):
        self.game, self._index = game, None

    def maps(self):
        return [(group, 0, n) for group, kind in GROUPS.items() for n in self.game.shows(kind)]

    @staticmethod
    def group_label(group):
        return GROUPS[group]

    def map_label(self, group, _pack, number):
        return self.game.label(GROUPS[group], number)

    def events(self, group, number):
        files = [s for s in self.game.shows(GROUPS[group])[number] if not s.figure]
        out = {"events": [self._event(i, s) for i, s in enumerate(files)]}
        self.game.store.forget()
        return out

    def _event(self, number, show):
        lines = self.lines(show)
        cues = sum(1 for _op, text, _links in lines if text.startswith("frame"))
        parts = len(lines) - cues
        return {"event_id": number, "type": 0, "boot": 0, "chara_img": 0, "chara_var": 0, "flags": (), "scripts": lines, "summary": f"{show.part}: {parts} part{'s' if parts != 1 else ''}, {cues} moments"}

    def lines(self, show) -> list:
        """[(-1, text, links)]: each named part, and below it the moments at which something is told to happen."""
        from .drawing import M
        scene = M.scene(self.game.store, show.file)
        figures = {}
        for node, _depth in scene.nodes():
            source = (node.get("attrs") or {}).get("sprite") or {}
            if source.get("file"):
                folder = source["file"].rsplit("/", 2)[-2:]
                figures[node["name"]] = int(folder[0]) if folder[0].isdigit() else int(folder[1][:-7]) if folder[1][:-7].isdigit() else 0
        moments = defaultdict(list)
        for cue in scene.cues:
            moments[cue["frame"]].append(cue)
        out, told = [], set()
        for name, (first, last, *again) in sorted(scene.tags.items(), key=lambda t: t[1][0]):
            out.append((-1, f"{name}: frames {first:g} to {last:g}{', again and again' if again and again[0] else ''}", []))
            for frame in sorted(f for f in moments if min(first, last) <= f <= max(first, last)):
                told.add(frame)
                out.append(self._moment(frame, moments[frame], figures))
        rest = sorted(set(moments) - told)
        if rest:
            out.append((-1, "outside every part, so never reached", []))
            out += [self._moment(f, moments[f], figures) for f in rest]
        return out

    def _moment(self, frame, cues, figures):
        words, links = [], []
        for cue in cues:
            text, link = self._cue(cue, figures)
            words.append(text)
            links += [l for l in link if l not in links]
        return -1, f"frame {frame:g}: " + "; ".join(words), links

    def _cue(self, cue, figures):
        name, node = cue["actionName"].removeprefix("action_"), cue.get("node", "")
        who = node.removesuffix("_sprite").removeprefix("char_") if node else ""
        if name == "sound":
            return f"sound {cue.get('id')}" + (f" at {cue['volume']}" if cue.get("volume") else ""), [("sound", cue.get("id"))]
        if name == "setAction":
            return f"{who} {cue.get('action')}", [("figure", figures[node])] if figures.get(node) else []
        if name == "setVisible":
            return f"{who} {'appears' if str(cue.get('visible')).lower() == 'true' else 'goes'}", []
        if name in ("playTag", "play"):
            return f"plays {cue.get('tag')} of {who}", []
        if name in ("suspendParticle", "resumeParticle"):
            return f"{who} {'stops' if name.startswith('s') else 'begins again'}", []
        if name == "setText":
            return f"{who} shows a text", []
        if name in WORDS:
            return WORDS[name], []
        more = ", ".join(f"{k} {v}" for k, v in cue.items() if k not in ("frame", "actionName"))
        off = "" if name.isidentifier() and name.isascii() and not name.startswith(("_", "-")) else " (not a cue the program knows: switched off or mistyped)"
        return f"{name}{' ' + more if more else ''}{off}", []

    # ------------------------------------------------------------- links
    def packets(self, lines):
        return [EventPacket(i, op, b"", text, [(self._label(kind, n), kind, n) for kind, n in links]) for i, (op, text, links) in enumerate(lines)]

    def _label(self, kind, n):
        return f"figure {n} {self.game.show_name('Heroes' if n in self.game.heroes else 'Bosses', n)}".rstrip() if kind == "figure" else f"{kind} {n}"

    def usage_index(self):
        """(kind, id) -> [(group, number, event, line)], for the theatre: the shows of abilities are too many to read for one question."""
        if self._index is None:
            index = defaultdict(list)
            for number in self.game.shows(GROUPS[THEATRE]):
                for i, event in enumerate(self.events(THEATRE, number)["events"]):
                    seen = set()
                    for line, (_op, _text, links) in enumerate(event["scripts"]):
                        for link in links:
                            if link not in seen:            # once a file is enough: a figure moves hundreds of times
                                seen.add(link)
                                index[link].append((THEATRE, number, i, line))
            self._index = dict(index)
        return self._index


class FfrkAiService:
    """The scripts of enemies: states, ways between them and pieces of program, as FFSentinel's ``ffrk_tables`` writes them."""

    def __init__(self, game: FfrkGame):
        self.game = game

    def scripts(self, _bank):
        name = self.game.tables.script_name
        return [(int(i), f"{i}  {name(i)}".rstrip(), False) for i in self.game.program.scripts]

    def listing(self, _bank, slot):
        lines = self.game.program.script(slot).split("\n")
        return {"slot": slot}, [BscLine(i, "", line, "") for i, line in enumerate(lines)]

    def stepper(self, *_a, **_k):
        raise NotImplementedError("these scripts are pieces of JavaScript; they are shown, not run")


__all__ = ["FfrkAiService", "FfrkEventService", "KINDS"]
