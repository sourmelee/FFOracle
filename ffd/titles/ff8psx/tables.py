"""Data Browser tables of Final Fantasy VIII for PlayStation: the kernel's tables from FFSentinel's ``ff8_psx.json``, the monsters, the battles, the fields.

A record of the game becomes a row; bits are put in words by the schema, lists stay bytes. What a field means comes from the schema. No Tk.
"""
from __future__ import annotations

import re
from typing import Dict, List

from ...services.tables import DataContext, Row, TableSpec
from ..ffsentinel import load_json, tool


def one_line(text: str) -> str:
    return " ".join(text.split())


#: tables that are not in the kernel -> (label, columns)
OWN = {"monsters": ("Monsters", ["hp_level_1", "hp_level_100", "experience", "ap", "card", "carded", "carded_rarely", "draws", "stage_levels", "renzokuken"]),
       "battles": ("Battles", ["monsters", "marks", "scene"]),
       "fields": ("Fields", ["place", "script_number", "figures", "texts", "ways_out", "progress_asked", "progress_set"]),
       "item_uses": ("Items: prices and uses", ["buy", "sell", "buy_with_haggle", "sell_with_sell_high", "in_the_menu"]),
       "shops": ("Shops", ["sells", "with_familiar"]),
       "weapon_parts": ("Weapons: what they are made of", ["price", "parts"]),
       "refining": ("Refining", ["ability", "from", "how_many", "to", "given", "gf_level"]),
       "cards": ("Cards", ["level", "up", "down", "left", "right", "element", "worth", "card_mod", "where_it_is"]),
       "card_games": ("Games of cards", ["field", "region", "opponent", "rare_chance", "levels", "looks_ahead", "knows_your_hand", "rules"]),
       "places": ("Places", ["fields"]),
       "seed_tests": ("SeeD tests", ["test", "question", "right"]),
       "information": ("Information", ["above", "leads_to"]),
       "dog_tricks": ("Angelo's tricks", ["points"]),
       "new_game_characters": ("A new game: characters", ["level", "experience", "hp", "weapon", "spells"]),
       "new_game_gfs": ("A new game: GFs", ["experience", "with_the_party", "learns"])}
#: what the columns of the menus' tables mean
NOTES = {("monsters", "card"): "the card it leaves, by 9 in 256 | HIGH: 800AF068", ("monsters", "carded"): "what the command Card makes of it, F9h of its record | HIGH: 8009ED2C, run", ("monsters", "carded_rarely"): "the same by 16 in 256, FAh | HIGH: 8009ED2C, run",
         ("monsters", "renzokuken"): "how many blows, from the first to the fourth stage of the limit: 150h of its record | HIGH: 800A2E48, run",
         ("item_uses", "buy"): "price.bin: word x 10 | HIGH: 801E6ACC of the shops", ("item_uses", "sell"): "word x factor x 10 / 20 | HIGH: 801E6ACC", ("item_uses", "buy_with_haggle"): "word x 15 / 2 | HIGH: 801E6ACC",
         ("item_uses", "sell_with_sell_high"): "word x factor x 30 / 40 | HIGH: 801E6ACC", ("item_uses", "in_the_menu"): "mitem.bin in words | HIGH for what it does, MEDIUM for whom",
         ("shops", "with_familiar"): "shown only with the ability Familiar | HIGH: 801E6C3C", ("refining", "gf_level"): "a level the GF with the ability must have | MEDIUM: 801E5880, 801E5B88 of the refining menu",
         ("refining", "how_many"): "how many go in, by the row the program reads | HIGH; in row 179 the game's text says 10, the row 5", ("seed_tests", "right"): "the first byte of the question | HIGH: 801E5D74 of the test compares it",
         ("cards", "worth"): "what the opponent's search counts a card for | HIGH: 8009DBE8 of the game of cards", ("cards", "element"): "a bit | HIGH; its name by the cards that have it",
         ("card_games", "opponent"): "his number: he plays the rare cards kept under it | HIGH: 8009F5F0", ("card_games", "rare_chance"): "in a hundred for his first rare card, half for the next | HIGH: 8009F5F0",
         ("card_games", "levels"): "of his other cards | HIGH: 8009F5F0", ("card_games", "looks_ahead"): "row of the table of depths at 80182D63, 0 to 7 | HIGH that it chooses the row", ("card_games", "knows_your_hand"): "even without the rule Open | HIGH: mark 10h",
         ("cards", "where_it_is"): "of the 33 single cards: who has it when a new game begins (card 77 + n is with player 200 + n), scripts that give or move it, the monster that leaves it, on the loaded discs | HIGH: 801E7428 of the menu of saving, commands 136h and 15Eh",
         ("card_games", "region"): "whose rules he plays by: the script he asks for before the game | HIGH", ("card_games", "rules"): "those of the region (kept numbers) unless the script fixes them", ("fields", "place"): "the name the menu and the save show: command 133h | HIGH", ("places", "fields"): "fields whose scripts name it (first disc)"}
#: part of the kernel's abilities -> tables, in the order of their numbers
ABILITIES = ("junction_abilities", "command_abilities", "percent_abilities", "character_abilities", "party_abilities", "gf_abilities", "menu_abilities")
MARKS = ("no running", "the music goes on", "a countdown", "no experience", "no results screen", "the monsters strike first", "attacked from behind", "nobody strikes first")
STAGES = ("start", "its turn", "when hit", "when it dies", "after a blow")


class Ff8Tables(DataContext):
    ENGINE_NOTE = ""

    def __init__(self, game=None):
        self.game, self.disc = game, game and game.disc
        self._rows, self._maps, self._emaps, self._index = {}, {}, {}, {}
        self.schema = game.kernel.schema if game else load_json("schemas/ff8_psx.json")
        self.kernel_tables = self.schema["tables"]
        self.specs = {k: TableSpec(k, k.replace("_", " ").capitalize(), [f["name"] for f in t["fields"] if f["name"] not in ("name", "help")][:9]) for k, t in self.kernel_tables.items()}
        self.specs["slot_sets"] = TableSpec("slot_sets", "Slot sets", [f"spell{k}" for k in range(1, 9)])
        self.specs.update({k: TableSpec(k, label, columns) for k, (label, columns) in OWN.items()})

    def available(self) -> bool:
        return self.game is not None

    # ------------------------------------------------------------ schema
    def _fields(self, key) -> list:
        return self.kernel_tables[key]["fields"] if key in self.kernel_tables else []

    def meaning(self, key, name) -> str:
        for f in self._fields(key):
            if f["name"] == name:
                return " | ".join(x for x in (f.get("note") or name.replace("_", " "), f.get("sure"), self.kernel_tables[key].get("read_at")) if x)
        return NOTES.get((key, name), "")

    def byte_map(self, key) -> Dict[str, List[int]]:
        if key not in self._maps:
            size = self.game.kernel.size if self.game else (lambda f: 1)
            self._maps[key] = {f["name"]: list(range(f["at"], f["at"] + size(f))) for f in self._fields(key)}
        return self._maps[key]

    def unread_bytes(self, key):
        return sorted(o for name, offs in self.byte_map(key).items() for o in offs if name.startswith("unknown"))

    def rows(self, key: str) -> List[Row]:
        if key not in self._rows:
            if self.game is None:
                raise FileNotFoundError("no game loaded")
            if key not in self.specs:
                raise KeyError(key)
            rows = getattr(self, "_rows_" + key)() if key in OWN else self._rows_kernel(key)
            self._index[key] = {row.id: row for row in rows}
            self._rows[key] = rows
        return self._rows[key]

    def row(self, key, rid):
        self.rows(key)
        return self._index[key].get(rid)

    def name(self, key, i) -> str:
        row = self.row(key, i) if key in self.specs else None
        return row.name if row else ""

    # -------------------------------------------------------------- rows
    def _rows_kernel(self, key):
        kernel, table, out = self.game.kernel, self.kernel_tables[key], []
        gfs = [g["name"] for g in self.game.menus.start()["gfs"]] if key == "gfs" else ()
        for i in range(table["count"]):
            record, fields = kernel.row(key, i), {}
            for f in table["fields"]:
                v = record[f["name"]]
                if f["name"] in ("name", "help"):
                    continue
                fields[f["name"]] = v.hex(" ") if isinstance(v, bytes) else (kernel.bits(f["bits"], v) or "-") if f.get("bits") else v
            name = record.get("name")
            if key == "characters":                                      # two whom the player may name have none in the kernel
                name = name or tool("ff8_actors").CHARACTERS[i]
            elif key == "gfs" and i < len(gfs):                       # the kernel names the attack; the GF's own name stands in the data of a new game
                name = f"{gfs[i]}: {name}"
            elif key == "duel_rows":                                    # named by its blow; the rows that may follow with theirs
                blow = lambda n: kernel.row("duels", kernel.row(key, n)["blow"])["name"]
                name = blow(i)
                fields.update({k: "-" if v == 255 else f"{v}: {blow(v)}" for k, v in fields.items() if k != "blow"})
            elif key == "slot_sets":                                    # eight spells, each with the most times it may come
                spells = [(kernel.row("magic", record[f"spell{k}"])["name"], record[f"times{k}"]) for k in range(1, 9)]
                name = f"set {i}: {', '.join(dict.fromkeys(s for s, _n in spells))}"
                fields = {f"spell{k + 1}": f"{s}, 1 to {n} times" if n > 1 else f"{s}, once" for k, (s, n) in enumerate(spells)}
            elif key == "slot_rows":
                name = f"{(39, 120, 50, 40, 7)[i]} of 256 spins"
            name = name.replace("{03 40}", "Angelo") if name else name    # the text's word for the dog's name, which the player gives
            out.append(Row(i + table.get("first", 0), name or f"{key} {i}", desc=record.get("help", "") or "", fields=fields))
        return out

    def _magic(self, i) -> str:
        return self.name("magic", i) or f"magic {i}"

    def _rows_monsters(self):
        out, cards = [], [" ".join(c[0].split()) for c in self.game.menus.cards()]
        named = lambda n: cards[n] if n < len(cards) else "-"
        blows = {160: 4, 141: 5, 259: 6, 332: 7, 333: 8, 161: 6, 159: 4}      # how often each show of Renzokuken strikes (counted on FFSentinel's bench)
        for i, m in self.game.monsters.items():
            draws = ", ".join(dict.fromkeys(self._magic(a) for a, _b in m.draws[0] if a))
            fields = {"hp_level_1": m.hp(1), "hp_level_100": m.hp(100), "experience": m.experience, "ap": m.ap, "card": named(m.card), "carded": named(m.b[0xF9]), "carded_rarely": named(m.b[0xFA]), "draws": draws or "-",
                      "renzokuken": f"{blows[m.renzokuken[2]]} to {blows[m.renzokuken[6]]} blows" if len(set(m.renzokuken[2:7])) > 1 else f"{blows[m.renzokuken[2]]} blows" if m.renzokuken[2] in blows else "a show of its own",
                      "stage_levels": f"{m.stage_levels[0]}, {m.stage_levels[1]}"}
            out.append(Row(i, m.name or f"monster {i}", fields=fields, links=[(f"battle {b.number}", "battles", b.number) for b in self._battles_of(i)[:12]]))
        return out

    def _battles_of(self, monster) -> list:
        if "of" not in self._emaps:
            found = {}
            for b in self.game.battles:
                for s in b.monsters():
                    found.setdefault(s["monster"], []).append(b)
            self._emaps["of"] = found
        return self._emaps["of"].get(monster, [])

    def _rows_battles(self):
        monsters, out = self.game.monsters, []
        for b in self.game.battles:
            there = b.monsters()
            if not there:
                continue
            names = [monsters[s["monster"]].name if s["monster"] in monsters else f"monster {s['monster']}" for s in there]
            fields = {"monsters": ", ".join(f"{n} (level code {s['level']})" for n, s in zip(names, there)), "marks": ", ".join(MARKS[k] for k in range(8) if b.marks >> k & 1) or "-", "scene": b.scene}
            out.append(Row(b.number, ", ".join(dict.fromkeys(names)), fields=fields, links=[(n, "monsters", s["monster"]) for n, s in zip(names, there) if s["monster"] in monsters]))
        return out

    def _rows_fields(self):
        scene, out = tool("ff8_scene"), []
        for number, f in self.game.fields.items():
            asked, given = scene.progress_of(f)
            named = self.game.menus.places_named(f)
            fields = {"place": one_line(self.game.place_names[named[0]]) if named else "-", "script_number": self.game.numbers_of.get(number, ""), "figures": sum(1 for kind, _a, _b in f.script.entities if kind == "figure"), "texts": len(f.texts), "ways_out": len(f.ways()),
                      "progress_asked": ", ".join(map(str, asked)) or "-", "progress_set": ", ".join(map(str, given)) or "-"}
            out.append(Row(number, f.name, fields=fields, links=[("place", "places", named[0])] if named else []))
        return out

    # ------------------------------------------------- the menus' tables
    def _item(self, i) -> str:
        return self.name(*self.item_at(i)) or f"item {i}"

    @staticmethod
    def item_at(i) -> tuple:
        """The kernel has the items in two tables: 0 to 32 with their use in battle, 33 to 198."""
        return ("items", i) if i < 33 else ("other_items", i)

    def ability(self, i) -> tuple:
        """(table, name) of an ability by its number."""
        for key in ABILITIES:
            if self.row(key, i) is not None:
                return key, self.name(key, i)
        return "", f"ability {i}"

    def _rows_item_uses(self):
        menus, reader, out = self.game.menus, tool("ff8_menu"), []
        gfs = [g["name"] for g in menus.start()["gfs"]]
        names = [self.ability(i)[1] for i in range(116)]
        for i, ((price, factor), use) in enumerate(zip(menus.prices(), menus.uses())):
            if i:
                fields = {"buy": menus.buy(price), "sell": menus.sell(price, factor), "buy_with_haggle": menus.buy(price, True), "sell_with_sell_high": menus.sell(price, factor, True),
                          "in_the_menu": reader.used(*use, names, gfs)}
                out.append(Row(i, self._item(i), fields=fields, links=[("the item", *self.item_at(i))] + ([(names[use[2]], self.ability(use[2])[0], use[2])] if use[0] == 17 else [])
                               + [(f"battle {use[2] | use[3] << 8}", "battles", use[2] | use[3] << 8)] * (use[0] == 14)))
        return out

    def _rows_shops(self):
        names, out = self.game.menus.shop_names(), []
        for s, goods in enumerate(self.game.menus.shops()):
            fields = {"sells": ", ".join(self._item(i) for i, shown in goods if shown) or "-", "with_familiar": ", ".join(self._item(i) for i, shown in goods if not shown) or "-"}
            out.append(Row(s, names.get(s, f"shop {s}"), fields=fields, links=[(self._item(i), "item_uses", i) for i, _shown in goods]))
        return out

    def _rows_weapon_parts(self):
        return [Row(w, self.name("weapons", w) or f"weapon {w}", fields={"price": gil, "parts": ", ".join(f"{n} {self._item(i)}" for i, n in parts) or "-"},
                    links=[("the weapon", "weapons", w)] + [(self._item(i), "item_uses", i) for i, _n in parts]) for w, (gil, parts) in enumerate(self.game.menus.weapons())]

    def _rows_refining(self):
        menus, reader, out, cards = self.game.menus, tool("ff8_menu"), [], self.game.menus.cards()
        what = {"item": self._item, "magic": self._magic, "card": lambda i: f"{cards[i][0]} card"}
        for r in menus.refiners():
            source, target = reader.FROM_TO[r["list"]]
            rows = menus.refine(r["list"])
            for text, given, level, a, need, b in rows[r["first"]:r["last"] + 1]:
                fields = {"ability": r["name"], "from": what[source](a), "how_many": need, "to": what[target](b), "given": given, "gf_level": level}
                links = [(r["name"], "menu_abilities", 92 + r["row"])] + [(what[kind](i), "magic" if kind == "magic" else "item_uses", i) for kind, i in ((source, a), (target, b)) if kind != "card"]
                if source == "card":
                    fields["card"] = a
                out.append(Row(len(out), f"{need} {what[source](a)}: {given} {what[target](b)}", desc=one_line(text), fields=fields, links=links))
        return out

    def _rows_cards(self):
        reader, out = tool("ff8_cards"), []
        where = {c: self._where_a_card_is(s) for c, s in tool("ff8_card_rules").sources(self.disc).items()}
        mods = {r.fields["card"]: r for r in self.rows("refining") if "card" in r.fields}
        for i, (row, (name, *_at)) in enumerate(zip(reader.cards(self.disc), self.game.menus.cards())):
            shown = ["A" if v == reader.A else v for v in row[:4]]
            mod = mods.get(i)
            fields = {"level": i // 11 + 1, "up": shown[0], "down": shown[1], "left": shown[2], "right": shown[3], "element": reader.ELEMENTS.get(row[4], "-"), "worth": row[5], "card_mod": mod.name.partition(": ")[2] if mod else "-", "where_it_is": where.get(i, "-")}
            out.append(Row(i, name, fields=fields, links=[("Card Mod", "refining", mod.id)] if mod else []))
        return out

    def _where_a_card_is(self, sources) -> str:
        """The sources of a single card in words; places by their name."""
        at = self.game.field_numbers
        there = lambda numbers: ", ".join(dict.fromkeys(self.game.place(at[n]) if n in at else f"field {n}" for n in numbers))
        out = []
        for what, who, more in sources:
            if what == "first":
                out.append(f"player {who}: {there(more)}" if more else f"kept back (player {who}, whom nobody plays on the loaded discs)")
            elif what == "moves to":
                out.append(f"goes to {'the Queen of Cards' if who == 1 else f'player {who}'} in {there(more)}")
            elif what == "given":
                out.append(f"given in {there(more)}")
            else:
                out.append(f"{what} {more}")
        return "; ".join(out)

    def _rows_card_games(self):
        out, cards = [], tool("ff8_card_rules")
        for i, (number, g) in enumerate(cards.games(self.disc)):
            if number not in self.game.fields:
                continue
            levels = g["levels"] or 1
            fields = {"field": self.game.place(number), "region": cards.REGIONS[g["region"] - 1] if g["region"] else "-", "opponent": g["opponent"], "rare_chance": g["rare"], "levels": ", ".join(str(k + 1) for k in range(7) if levels >> k & 1),
                      "looks_ahead": g["depth"] & 7, "knows_your_hand": "yes" if g["depth"] & 16 else "no", "rules": "of the region" if g["rules"] is None else g["rules"]}
            out.append(Row(i, f"opponent {g['opponent']}, {self.game.place(number)}", fields=fields, links=[(self.game.fields[number].name, "fields", number)]))
        return out

    def _rows_places(self):
        there = {}
        for number, f in self.game.fields.items():
            for place in self.game.menus.places_named(f):
                there.setdefault(place, []).append(number)
        return [Row(i, one_line(name), fields={"fields": ", ".join(self.game.fields[n].name for n in there.get(i, ())) or "-"}, links=[(self.game.fields[n].name, "fields", n) for n in there.get(i, ())])
                for i, name in enumerate(self.game.place_names) if name.strip()]

    def _rows_seed_tests(self):
        out = []
        for t, test in enumerate(self.game.menus.tests()):
            for q, (text, yes) in enumerate(test):
                text = one_line(re.sub(r"\{0B 2[01]\}(YES|NO)|\{page\}|^\s*Question \d+", "", text.replace("{page}", "")))
                out.append(Row(10 * t + q, text, fields={"test": t + 1, "question": q + 1, "right": "Yes" if yes else "No"}))
        return out

    def _rows_information(self):
        pages = self.game.menus.pages()
        name = lambda i: one_line(pages[i]["title"])
        return [Row(i, name(i), desc=p["text"], fields={"above": name(p["above"]) if p["above"] is not None else "-", "leads_to": len(p["links"])},
                    links=([("page above", "information", p["above"])] if p["above"] is not None else []) + ([("next page", "information", p["next"])] if p["next"] is not None else [])
                    + [(name(v), "information", v) for v in p["links"]]) for i, p in enumerate(pages)]

    def _rows_dog_tricks(self):
        return [Row(i, name.replace("{03 40}", "Angelo"), desc=text, fields={"points": points}) for i, (name, text, points) in enumerate(self.game.menus.tricks())]

    def _rows_new_game_characters(self):
        out, word = [], lambda b, at, n: int.from_bytes(b[at:at + n], "little")
        for i, b in enumerate(self.game.menus.start()["characters"]):
            spells = ", ".join(f"{b[17 + 2 * k]} {self._magic(b[16 + 2 * k])}" for k in range(32) if b[16 + 2 * k])
            experience = word(b, 4, 4)
            out.append(Row(i, tool("ff8_actors").CHARACTERS[i], fields={"level": min(100, experience // 1000 + 1), "experience": experience, "hp": word(b, 0, 2), "weapon": self.name("weapons", b[9]), "spells": spells or "-"},
                           links=[("the character", "characters", i), (self.name("weapons", b[9]), "weapons", b[9])]))
        return out

    def _rows_new_game_gfs(self):
        out = []
        for i, g in enumerate(self.game.menus.start()["gfs"]):
            b, (table, name) = g["record"], self.ability(g["record"][64])
            out.append(Row(i, g["name"], fields={"experience": int.from_bytes(b[12:16], "little"), "with_the_party": "yes" if b[17] & 1 else "no", "learns": name}, links=[("the GF", "gfs", i), (name, table, b[64])]))
        return out
