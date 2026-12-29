# Pixel Remaster rules oracle

*Audit snapshot: 2026-12-29.*

The Pixel Remaster twin of the [ARM oracle](arm_oracle.md): the rules of battle of the six Pixel Remasters are written out as plain
functions, and each is run beside the routine of the user's own Steam program (`GameAssembly.dll`, x64) on cases drawn by chance. Both must
give the same answer **and ask for the same chance in the same order**. The rules, the bench and the evidence are FFSentinel's
(`docs/games/pr-rules.md` there says every rule in words); `tools/ffsentinel_sync.py` copies `pr_program.py`, `pr_oracle.py`, `pr_rules.py`, `pr_rules_ff5.py`,
`pr_rules_ff6.py`, `pr_rules_ff6_words.py`, `pr_rules_words.py`, `pr_rules_numbers.py`, `pr_rules_turns.py`, `pr_rules_growth.py`, `pr_rules_between.py` and `data/pr_rule_vectors.json` into `ffd/titles/ffsentinel/`. FFOracle adds a launcher and tests, no rule of its own.

```
python tools/pixel_rules_oracle.py replay                      # every rule against the kept cases: no game, no emulator
python tools/pixel_rules_oracle.py GAME_FOLDER                 # every rule of that game beside your program, 300 cases
python tools/pixel_rules_oracle.py GAME_FOLDER --cases 3000 --only attack
python tools/pixel_rules_oracle.py GAME_FOLDER --tell 17       # one case: in, out, and the makers' notes as the routine writes them
```

`GAME_FOLDER` is the folder that Steam installed (for example `FINAL FANTASY II PR`). Running a routine needs the optional `unicorn`
(>= 2); `replay` and the first tier of `tests/test_pixel_rules.py` need nothing. The retail tier of the tests reads `FFPR_STEAM` (the folder
that holds the Steam folders).

## What is covered (HIGH: each rule by a run against the program)

| Game | Rules |
|---|---|
| FINAL FANTASY | an attack with a weapon (with the condition a monster's blow adds), the damage of a spell, healing, a condition laid by a spell, the spells told by a word, what Dispel takes away: six rules |
| FINAL FANTASY II | an attack with a weapon, the conditions that a blow adds, the attack that a hand brings, the damage of a spell (with Earthquake, Cyclone and Tsunami against the flags of a monster), healing, a spell that lays a condition, the spells and weapons told by a word (Esuna 16, Dispel, Swap, Ultima, the ripper knife, the healing staff), what Dispel takes away and what Swap does: nine rules |
| FINAL FANTASY III | an attack with weapons (weapons, bow and arrow, harp, fists, a monster; elements, rows, Barrage, Jump, Bladeblitz, Guard), the conditions that weapons add, a number as conditions leave it, healing, the damage of a spell, whether a spell lays its condition, Steal, Throw, whether a monster's blow lays its condition, the abilities told by a word: all ten |
| FINAL FANTASY IV | an attack with weapons (elements, species, critical hits, rows, Jump, Aim, Darkness, the conditions that weapons lay), the damage of a spell and healing (with summons and spells for two), whether a spell lays its condition, whether a monster's blow does, Steal, Throw, the moves told by a word, which spell two cast together, Regenerate and Black Hole: nine rules |
| FINAL FANTASY V | the 50 formulas (attack, defense, chance, dodge, multiplier) with the line of each of the 112 words, one action on one target, what weapons, conditions, equipment and abilities make of the numbers (magic on a blade, Two-Handed, Barehanded, Goblin Punch ...), what a word does besides its damage (38 effects), four small questions, the Magic Lamp, whom an act meets: seven rules |
| FINAL FANTASY VI | one blow (Ultima Weapon, Valiant Knife, dice, Trance, Sketch, critical hits paid with MP), what it asks about weapon and relics, the damage of a spell, healing, whether a spell lays its condition, what elements make of the damage, Throw, Steal, Tapir; the 29 abilities and weapons with a word of their own (Mug, Gil Toss, Sketch, Chakra, Golem, Ragnarok, Force Field, Traveler, Flare Star, Dragon, Barrier Change, Rippler, Zantetsuken, Super Ball ...): what they do first, their answers, what they leave behind; spells for levels, what kills the undead, Tentacle: fifteen rules |

Beside these, in every game (FFSentinel `0fead29`):

- **The numbers that go in** (`pr_rules_numbers.py`): what a member brings of its own (`ParameterProvider`: attack, blows, chance to hit, evasion, bare hands, the Brave Blade and the Chicken Knife, an imp's
  things), and the frame that adds up what is born, grown, worn and lent, with the game's limits (`PlayerCharacterParameter`).
- **Who acts when** (`pr_rules_turns.py`): how a fight begins, whether running succeeds (not FF6), the order of a turn (FF1 to FF3), the gauge, where it starts and how many monsters may act in a row (FF4 to FF6), FF6's
  wait between choosing and doing.
- **How a member grows** (`pr_rules_growth.py`): what a level brings (all but FF2), and in FF2 what one learns by doing. The seed of a level's chance is the thousandth of the second in which the game
  works out what the fight brought.
- **What an act asks** (`pr_rules_between.py`, the game's `CalcControllerProvider`): whether an act reaches its target at all, which routine it asks, from which column every number comes, and what is made of the
  answer. On the bench every number carries the name of its place, so the rule answers with names, not with sums. FINAL FANTASY V answers every act but a word, a condition and a fixed answer with a miss: there
  all acts are words.
- **What a fight brings** (`pr_rules_spoils.py`): what the fallen leave, experience, gil and points, and how they are shared out among those who stand.
- **What a member learns** (`pr_rules_learning.py`, the second half of each `StatusUpProvider`): levels of a job in FF3, spells by level in FF4, ability points and Blue Magic in FF5, magic points, lores, dances and rages in FF6.

121 rules in all, and with them every routine of battle that works out a number. Not written out: who leads (`IsLeader`), several conditions laid at once. The Android programs are ARM and are not run; that their rules are the same is not tested.

## How the bench works

One routine runs in the Unicorn emulator with a world of our own around it: objects are a class and the fields we set, lists and chance are
ours, and every call out of the routine is answered by name or stops the run with that name. Nothing is guessed. The kept cases
(`pr_rule_vectors.json`, forty for each rule) hold made-up inputs, the chance as it fell and the answer; of the game they hold only the few
limits that a rule reads (`MAX_ATTACK` ...). The makers' own notes that the routines still build (the formula, then the same with numbers)
are shown by `--tell` from your files and are never kept.

## Limits

- Steam only. A share of each routine never runs in the test (its error handling); the share that ran is printed.
- A rule says what its routine does with what it is handed; where those numbers come from is the open part above.
## In the window

**Battle > Rules of Battle** of each Pixel Remaster (`ffd/titles/pixel/rules.py`, `rules_tab.py`) lists its 13 to 24 rules in five groups. *In words* shows the section of FFSentinel's `docs/games/pr-rules.md` (copied unchanged)
and what goes into the function and comes out; *Try it* shows the forty kept cases, each with the program's own answer. Any value can be changed; the rule is then asked 2,000 times with chance from fixed seeds. It needs no game file.

**Battle > Battle Calculator** (`battle.py`, `calculator.py`) joins the same functions with the tables of the loaded game, through FFSentinel's `pr_calc.py`: a character, gear, a monster and a spell are chosen by name, and
an ordinary attack both ways and the spell are tried 1,000 times with draws from a fixed seed. One result was reckoned by hand and is kept as a test: Bartz as a level 20 Knight with a Broadsword against a Goblin does
135 to 144, (15 to 16) x (20 x 51 / 128 + 2). HIGH for each rule alone; MEDIUM for the joining, which has not been compared with a battle on the screen. Not reckoned: who leads the party, relics and abilities that change
a blow, conditions, weapons and spells with a word of their own (V's words are, but for their effects).
