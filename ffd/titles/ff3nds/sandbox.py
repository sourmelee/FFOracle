"""A battle of Final Fantasy III for Nintendo DS, played turn by turn by the game's own rules, for the Battle Sandbox.

Everything that happens is FFSentinel's ``ff3_nds_rules.Fight``, whose steps were each run beside the cartridge's routines; ``Fight.turn`` keeps the
order of a turn as it was read from the program. This module lays out the battle, takes the orders and writes down what each step did. The draws
of chance come from a seed, so the same battle with the same orders runs the same way. No Tk.
"""
from __future__ import annotations

import random
import struct
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .tables import JOBS

HEROES = ("Luneth", "Arc", "Refia", "Ingus")
#: a row of ``player_ability_paramter`` -> the kind of action it starts (the menu's routine, 020D4F38)
KINDS = {1: 1, 2: 2, 3: 3, 4: 7, 5: 5, 6: 5, 7: 8, 8: 9, 9: 10, 11: 11, 13: 6, 16: 8, 18: 20, 21: 13, 25: 24, 26: 14, 27: 15, 29: 16, 30: 18, 32: 19, 35: 21, 36: 12, 40: 22,
         44: 26, 45: 23, 46: 5, 48: 26, 49: 26}
RUN, LINE = 2, 26
#: kinds of action that name a spell, a thing of the stock, or a weapon to throw
SPELLS, THINGS, THROWS = (5, 6), (7,), (22,)
#: kinds that take no target of the player's: stances, songs, what finds its own
UNAIMED = (2, 3, 9, 12, 13, 19, 20, 21, 24, 26)
FOES, PARTY = "all monsters", "whole party"
#: (which, bit) -> its name; which: 0 the lasting states, 1 those of the battle, 2 what magic adds for some turns
MARKS = {(0, 0x01): "KO", (0, 0x02): "stone", (0, 0x04): "toad", (0, 0x08): "silence", (0, 0x10): "mini", (0, 0x20): "blind", (0, 0x40): "poison", (0, 0x80): "near death",
         (1, 1): "paralysis", (1, 2): "sleep", (1, 4): "confusion",
         (2, 0x01): "Protect", (2, 0x02): "Haste", (2, 0x04): "attack raised", (2, 0x08): "Minne", (2, 0x10): "Minuet", (2, 0x20): "Elegy", (2, 0x40): "Reflect"}
#: kind of action of a member -> what the story says
VERBS = {1: "attacks", 2: "tries to run", 3: "guards", 8: "tries to steal", 9: "tries to flee", 10: "attacks, berserk", 11: "advances", 12: "waits to strike back", 13: "defends",
         14: "studies", 15: "gauges", 16: "jumps into the air", 17: "comes down", 18: "strikes with Souleater", 19: "calls on the terrain", 20: "sings", 21: "boosts", 23: "provokes",
         24: "lets loose a barrage", 26: "changes row"}


@dataclass
class Fighter:
    """One place of the party. Things by number, 0 for none."""
    name: str = HEROES[0]
    job: int = 2
    level: int = 20
    job_level: int = 20
    right: int = 0
    left: int = 0
    head: int = 0
    body: int = 0
    arms: int = 0
    back: bool = False


@dataclass
class Order:
    """What a member is told to do: a kind of action, what with (a spell or thing) and at whom."""
    kind: int = 1
    what: int = 0
    target: str = ""


@dataclass
class Plan:
    """What a battle is laid out from."""
    party: List[Optional[Fighter]] = field(default_factory=list)
    foes: List[int] = field(default_factory=list)
    ground: int = 1
    guest: Optional[int] = None
    guns: bool = False
    event: bool = False                     # nobody strikes first and nobody can run
    stock: Dict[int, int] = field(default_factory=dict)
    seed: int = 1


def _marks(b) -> tuple:
    return b.st(0), b.st(1), b.marks2 & 0x7F


def _fight(R):
    """``Fight`` that tells ``self.tell`` what each of its steps did."""

    class Told(R.Fight):
        tell = None
        acting = False

        def act(self, a, draw):
            before, self.acting = self.tell.look(), True
            stock = dict(self.stock)
            super().act(a, draw)
            self.tell.acted(a, before, stock)

        def guest_act(self, g, draw):
            before, self.acting = self.tell.look(), True
            super().guest_act(g, draw)
            self.tell.acted(g, before, dict(self.stock))

        def arrives(self):
            slot = super().arrives()
            self.tell.arrived(slot)
            return slot

        def fallen(self, who, draw):
            if not self.acting:                        # no action before it: the airship's guns, or the poison at a turn's end
                self.tell.passed()
            before = self.tell.states()
            super().fallen(who, draw)
            self.tell.fell(before)

        def end(self):
            super().end()
            self.acting = False
            self.tell.last = self.tell.look()
    return Told


class Battle:
    """A battle being played. ``lines`` is its story: (kind, text), kind one of 'turn', 'act', 'note', 'end'."""

    def __init__(self, rules, plan: Plan):
        self.rules, self.plan, self.R, self.T = rules, plan, rules.R, rules.T
        self.rnd = random.Random(plan.seed)
        self.names, self.lines, self.turns, self.result, self.counts = {}, [], 0, None, {}
        self.spell_names, self.thing_names = rules.spells, rules.reader.names()
        battlers = {}
        for i, f in enumerate(plan.party[:4]):
            if f is not None:
                battlers[i] = self._member(f)
                self.names[i] = f.name or HEROES[i]
        if not battlers:
            raise ValueError("Nobody is in the party.")
        foes = [n for n in plan.foes if n in self.T.monsters][:6]
        if not foes:
            raise ValueError("There are no monsters.")
        for k, number in enumerate(foes):
            battlers[4 + k] = self.R.Battler(self.T, 1, self.T.monsters[number])
        ground = next((r for r in self.T.game.rows("geography") if struct.unpack_from("<h", r, 0)[0] == plan.ground), None) or self.T.game.rows("geography")[0]
        self.fight = _fight(self.R)(self.T, battlers, dict(plan.stock), ground, forbidden=plan.event)
        self.fight.tell = self
        for k in range(len(foes)):
            self._name(4 + k)
        self.last = self.look()
        self.first = self.R.who_first(self.draw, plan.event)
        self.guest = self.R.Battler(self.T, 2, self.T.guests[plan.guest]) if plan.guest in self.T.guests else None
        if self.guest is not None:
            self.guest.index = 10
            self.names[10] = "The guest"
        self.say("note", {0: "Nobody strikes first.", 1: "The party strikes first: the monsters do nothing in the first turn.", 2: "The monsters strike first: nobody gets an order in the first turn."}[self.first])

    def draw(self, n):
        return self.rnd.randrange(n) if n else 0

    def _member(self, f: Fighter):
        hp = self.R.grown_hp(self.T, f.job, f.level, self.draw)
        return self.R.make_member(self.T, f.job, f.level, f.right, f.left, f.head, f.body, f.arms, job_level=f.job_level, back=f.back, skill=(f.job_level, f.job_level), hp=(hp, hp))

    def _name(self, place):
        number = struct.unpack_from("<h", self.fight.battlers[place].row0, 8)[0]
        n = self.counts[number] = self.counts.get(number, 0) + 1
        self.names[place] = f"{self.rules.monsters.get(number) or f'monster {number}'} {chr(64 + n)}"

    # ------------------------------------------------------------- looking
    def say(self, kind, text):
        self.lines.append((kind, text))

    def look(self):
        return {i: (b.get_hp()[0], *_marks(b)) for i, b in self.fight.battlers.items()}

    def states(self):
        return {i: _marks(b) for i, b in self.fight.battlers.items()}

    def standing(self, side="foes") -> List[int]:
        return self.fight.standing(4, 10) if side == "foes" else self.fight.standing(0, 4)

    def rows(self) -> List[Tuple[int, str, str, str]]:
        """(place, name, HP, states) of everybody who is there."""
        out = []
        for i, b in sorted(self.fight.battlers.items()):
            if i > 9:
                continue
            now, most = b.get_hp()
            has = _marks(b)
            said = [name for (which, bit), name in MARKS.items() if has[which] & bit]
            if b.marks & 0x40000:
                said.append("in the air")
            if b.kind == 0 and b.m[0x42]:
                said.append("back row")
            out.append((i, self.names[i], f"{now:,} / {most:,}", ", ".join(said)))
        return out

    # -------------------------------------------------------------- orders
    def commands(self, place) -> List[Tuple[int, str]]:
        """(kind of action, name) of what a member's menu offers: the four commands of the job, the change of row and Run Away."""
        names = {r["number"]: self.rules.reader.texts().get(r["command_message"], "") for r in self.rules.reader.table("player_ability_paramter")}
        out = []
        for row in self.T.commands[self.fight.battlers[place].job][:4]:
            if row in KINDS and KINDS[row] not in [k for k, _n in out]:
                out.append((KINDS[row], names[row]))
        return out + [(LINE, "Front / Rear"), (RUN, names[2])]

    def choices(self, place, kind) -> List[Tuple[int, str]]:
        """(number, name) of the spells the member can cast now, the things in the stock, or the weapons to throw."""
        b = self.fight.battlers[place]
        if kind in SPELLS:
            wanted = (2,) if kind == 6 else (0, 1)
            out = []
            for n, row in sorted(self.T.things[3].items()):
                if row[0] in wanted and n in self.spell_names and self.R.may_cast(b, n) and not (row[0] == 2 and n - 10 in self.T.things[3]):
                    left = b.m[0x20 + 2 * row[0x28]]
                    out.append((n, f"{self.spell_names[n]} (level {row[0x28] + 1}, {left} left)"))
            return out
        table = 0 if kind in THINGS else 1 if kind in THROWS else None
        return [(n, f"{self.thing_names.get(n, n)} x{c}") for n, c in sorted(self.fight.stock.items()) if c and n in self.T.things[table]] if table is not None else []

    def targets(self, _place, kind) -> List[str]:
        if kind in UNAIMED:
            return []
        foes, party = [self.names[i] for i in self.standing()], [self.names[i] for i in self.fight.battlers if i < 4]
        if kind == 6:
            return [FOES]
        return foes + ([FOES] if kind in SPELLS and len(foes) > 1 else []) + (party + [PARTY] if kind in SPELLS + THINGS else party if kind in (1, 14, 15) else [])

    def can_be_told(self, place) -> bool:
        b = self.fight.battlers.get(place)
        return b is not None and b.kind == 0 and self.first != 2 and self.R.free(b) and not b.marks & 0x40000

    def suggested(self, place) -> Order:
        """Attack the first monster that stands."""
        foes = self.standing()
        return Order(1, 0, self.names[foes[0]] if foes else "")

    def _lay(self, place, order: Order):
        b, kind = self.fight.battlers[place], order.kind
        b.action, b.targets = kind, [-1] * 12
        if kind in SPELLS:
            b.attack = order.what
        elif kind in THINGS + THROWS:
            b.thing = order.what
        if kind in SPELLS + THINGS + THROWS and not order.what:
            b.action = 0                               # nothing was chosen: no action
            return
        by_name = {n: i for i, n in self.names.items()}
        aimed = self.standing() if order.target == FOES else self.standing("party") if order.target == PARTY else [by_name[order.target]] if order.target in by_name else []
        if not aimed and kind not in UNAIMED:
            aimed = self.standing()[:1]
        b.targets[:len(aimed)] = aimed
        b.marks &= ~0x6000
        if aimed:
            b.marks |= 0x2000 if aimed[0] < 4 else 0x4000

    def play(self, orders: Dict[int, Order]) -> Optional[str]:
        """One turn with an order for each member who can take one; returns 'won', 'lost', 'away' or ``None``."""
        if self.result:
            return self.result
        R, f = self.R, self.fight
        self.turns += 1
        self.say("turn", f"Turn {self.turns}")
        for i in range(4):
            if i in f.battlers:
                R.member_turn_start(f.battlers[i])
        for i, order in orders.items():
            if self.can_be_told(i):
                self._lay(i, order)
        guest = None
        if self.guest is not None and self.first != 2 and R.guest_comes(self.T, self.plan.guest, None, [f.battlers.get(i) for i in range(4)], draw=self.draw) is not None:
            guest = self.guest
            guest.marks, guest.attack = 0, 0
        f.acting, self.last = False, self.look()
        self.result = f.turn(self.draw, guest=guest, guns=self.plan.guns, first=self.first)
        self.first = 0
        if self.result or self.turns >= 300:
            self.result = self.result or "lost"
            self._finish()
        return self.result

    def _finish(self):
        if self.result == "won":
            f, party = self.fight, [b for i, b in self.fight.battlers.items() if i < 4]
            before = {b.index: b.level for b in party}
            sums = dict(f.sums)
            _purse, share, ups = self.R.victory(self.T, party, f.sums, 0, f.stock, self.draw)
            self.say("end", f"Won in {self.turns} turn{'' if self.turns == 1 else 's'}: {sums['exp']:,} experience ({share:,} for each who stands), {sums['gil']:,} gil"
                     + (f", {self.thing_names.get(sums['drop'], sums['drop'])} x{sums['count']}" if sums["drop"] >= 0 else ", nothing else left") + ".")
            for i, (level, job) in ups.items():
                b = f.battlers[i]
                if level:
                    self.say("end", f"{self.names[i]} goes from level {before[i]} to {b.level}.")
                if job:
                    self.say("end", f"{self.names[i]}: {JOBS[b.job]}, job level {b.job_level()}.")
        else:
            self.say("end", "The party got away." if self.result == "away" else f"Lost in turn {self.turns}.")

    # ------------------------------------------------------------- telling
    def _what(self, a) -> str:
        """What the actor does, in words."""
        kind, R = a.action, self.R
        if a.kind == 2:
            return "strikes" if a.choice[0] == 1 else f"casts {self._attack(a.choice[0])}"
        if a.kind == 1:
            return "strikes" if kind == 1 else f"casts {self._attack(a.attack)}" if kind == 3 else f"uses {self._attack(a.attack)}" if kind == 2 and a.attack else "does nothing"
        if kind in SPELLS:
            return f"casts {self._attack(a.attack)}"
        if kind in THINGS:
            return f"uses {self.thing_names.get(a.thing, a.thing)}"
        if kind in THROWS:
            return f"throws {self.thing_names.get(a.thing, a.thing)}"
        text = VERBS.get(kind, "does nothing")
        if kind in (19, 20) and a.attack > 0:
            text += f": {self._attack(a.attack)}"
        elif kind in (14, 15, 23) and a.targets[0] in self.names:
            text += f" {self.names[a.targets[0]]}"
        return text

    def _attack(self, number) -> str:
        return self.spell_names.get(number) or self.thing_names.get(number) or self.rules.special_name(number)

    @staticmethod
    def _changed(old, new) -> List[str]:
        """The states that came and went."""
        out = []
        for (which, bit), name in MARKS.items():
            was, now = old[which] & bit, new[which] & bit
            if now and not was:
                out.append(name)
            elif was and not now:
                out.append(f"no longer {name}")
        return out

    def acted(self, a, before, stock):
        f, name = self.fight, self.names.get(a.index, "?")
        if a.kind != 2 and (a.changed and f.skipped and not f.res):
            return                                     # takes no more action this turn
        if a.action == 0 and a.kind != 2:
            if not self.standing():
                return                                 # the battle is won; the others only wait
            why = self._changed((0, 0, 0), (a.st(0) & 3, a.st(1) & 3, 0)) if not self.R.able(a) else []
            if a.kind == 0 or why:
                self.say("act", f"{name} does nothing" + (f" ({', '.join(why)})" if why else ""))
            return
        parts = []
        for i, b in f.battlers.items():
            if i not in before:
                continue
            hp, *old = before[i]
            now, aimed, said = b.get_hp()[0], i in a.targets, []
            shown = f.res.get(i) or 0
            if b.marks & 0x80 and (aimed or i in f.res) and shown > 0:
                said.append(f"{shown:,} HP back")
            elif now < hp:
                said.append(f"{shown if shown > 0 else hp - now:,} damage")
            elif now > hp:
                said.append(f"{now - hp:,} HP back")
            elif aimed and b.marks & 8:
                said.append("missed")
            elif shown:
                said.append(f"{shown:,}")
            if now < hp and b.marks & 0x800:
                said.append("critical")
            if now < hp and b.hits > 1:
                said.append(f"{b.hits} hits")
            said += [s for s in self._changed(old, _marks(b)) if s != "KO" and not (b.st(0) & 1 and s.startswith("no longer"))]
            if said:
                parts.append(f"{self.names[i]} {', '.join(said)}")
        text = f"{name} {self._what(a)}"
        gained = [f"{self.thing_names.get(n, n)}" for n, c in f.stock.items() if c > stock.get(n, 0)]
        if a.kind == 0 and a.action == 8:
            text += f" and takes {gained[0]}" if gained else ": nothing"
        if a.kind == 0 and a.action in (2, 9):
            text += ": the party gets away" if f.away else ": no way out yet"
        if a.kind == 0 and a.action in (14, 15) and f.told:
            texts = self.rules.reader.texts()
            text += ": " + " ".join(" ".join(texts.get(n, str(n)).split()) for n in f.told)
        if f.skipped and not parts:
            text += ", without effect"
        self.say("act", text + (": " + "; ".join(parts) if parts else ""))

    def arrived(self, slot):
        self._name(slot)
        b = self.fight.battlers[slot]
        self.say("note", f"{self.names[slot]} joins with {b.get_hp()[0]:,} HP")

    def passed(self):
        """What was lost without an action: to the airship's guns before anybody acts, to poison at the end of the turn."""
        now = self.look()
        lost = [(i, self.last[i][0] - hp) for i, (hp, *_marks_) in now.items() if i in self.last and hp < self.last[i][0]]
        poisoned = all(self.last[i][1] & 0x40 for i, _n in lost)
        if lost:
            self.say("note", ("Poison: " if poisoned else "The airship's guns: ") + "; ".join(f"{self.names[i]} {n:,}" for i, n in lost))
        self.last = now

    def fell(self, before):
        for i, b in self.fight.battlers.items():
            if i in before and (b.st(0) & 1 or b.gone) and i not in self.down():
                self._down.add(i)
                self.say("note", f"{self.names[i]} falls")
            elif i in self.down() and not b.st(0) & 1 and not b.gone:
                self._down.discard(i)

    def down(self) -> set:
        if not hasattr(self, "_down"):
            self._down = set()
        return self._down


def encounter(rules, number: int, event: bool, seed: int = 1) -> List[int]:
    """The monsters a battle of the tables starts with, drawn as the game draws them."""
    rnd = random.Random(seed)
    return [monster for monster, _place in rules.R.formation(rules.T, number, lambda n: rnd.randrange(n) if n else 0, event)[0]]


def outfit(rules, job: int, level: int) -> Dict[str, int]:
    """The strongest things a job may wear that shops sell for up to 150 gil a level: a start for a party, not a rule of the game."""
    R, T, reader = rules.R, rules.T, rules.reader
    sold = lambda r: r["sale"] > 1 and r["price"] <= 150 * level
    weapons = [r for r in reader.table("weapons") if sold(r) and R.may_wear(T, job, 0, r["number"])]
    armour = [r for r in reader.table("armour") if sold(r)]
    best = lambda rows, key: max(rows, key=lambda r: r[key], default={}).get("number", 0)
    plain = [r for r in weapons if r["kind"] not in (7, 8, 14, 16)]
    bows, arrows, harps = ([r for r in weapons if r["kind"] == k] for k in (7, 8, 16))
    out = {slot: best([r for r in armour if r["kind"] == kind and R.may_wear(T, job, place, r["number"])], "defense") for slot, kind, place in (("left", 0, 1), ("head", 1, 2), ("body", 2, 3), ("arms", 3, 4))}
    if bows and arrows and (job == 7 or not plain):
        return {**out, "right": best(bows, "attack"), "left": best(arrows, "attack")}
    if harps and (job == 16 or not plain):
        return {**out, "right": best(harps, "attack"), "left": 0}
    out["right"] = best(plain, "attack")
    return out if out["left"] else {**out, "left": out["right"]}
