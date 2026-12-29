# Pixel Remaster rules oracle

*Audit snapshot: 2026-12-29.*

The Pixel Remaster twin of the [ARM oracle](arm_oracle.md): the rules of battle of the six Pixel Remasters are written out as plain
functions, and each is run beside the routine of the user's own Steam program (`GameAssembly.dll`, x64) on cases drawn by chance. Both must
give the same answer **and ask for the same chance in the same order**. The rules, the bench and the evidence are FFSentinel's
(`docs/games/pr-rules.md` there says every rule in words); `tools/ffsentinel_sync.py` copies `pr_program.py`, `pr_oracle.py`, `pr_rules.py`, `pr_rules_ff5.py`,
`pr_rules_ff6.py`, `pr_rules_ff6_words.py` and `data/pr_rule_vectors.json` into `ffd/titles/ffsentinel/`. FFOracle adds a launcher and tests, no rule of its own.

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

| Game | Rules | Left |
|---|---|---|
| FINAL FANTASY | an attack with a weapon (with the condition a monster's blow adds), the damage of a spell, healing, a condition laid by a spell, the spells told by a word: all five routines of its class | the numbers that go in |
| FINAL FANTASY II | an attack with a weapon, the conditions that a blow adds, the attack that a hand brings, the damage of a spell (with Earthquake, Cyclone and Tsunami against the flags of a monster), healing, a spell that lays a condition, the spells and weapons told by a word (Esuna 16, Dispel, Swap, Ultima, the ripper knife, the healing staff): all seven | the numbers that go in |
| FINAL FANTASY III | an attack with weapons (weapons, bow and arrow, harp, fists, a monster; elements, rows, Barrage, Jump, Bladeblitz, Guard), the conditions that weapons add, a number as conditions leave it, healing, the damage of a spell, whether a spell lays its condition, Steal, Throw, whether a monster's blow lays its condition, the abilities told by a word: all ten | the numbers that go in |
| FINAL FANTASY IV | an attack with weapons (elements, species, critical hits, rows, Jump, Aim, Darkness, the conditions that weapons lay), the damage of a spell and healing (with summons and spells for two), whether a spell lays its condition, whether a monster's blow does, Steal, Throw, the moves told by a word, which spell two cast together: all its routines | the numbers that go in |
| FINAL FANTASY V | the 50 formulas (attack, defense, chance, dodge, multiplier) with the line of each of the 112 words, one action on one target, what weapons, conditions, equipment and abilities make of the numbers (magic on a blade, Two-Handed, Barehanded, Goblin Punch ...), what a word does besides its damage (38 effects), four small questions: all its routines | the numbers that go in |
| FINAL FANTASY VI | one blow (Ultima Weapon, Valiant Knife, dice, Trance, Sketch, critical hits paid with MP), what it asks about weapon and relics, the damage of a spell, healing, whether a spell lays its condition, what elements make of the damage, Throw, Steal, Tapir; the 29 abilities and weapons with a word of their own (Mug, Gil Toss, Sketch, Chakra, Golem, Ragnarok, Force Field, Traveler, Flare Star, Dragon, Barrier Change, Rippler, Zantetsuken, Super Ball ...): what they do first, their answers, what they leave behind; spells for levels, what kills the undead, Tentacle: fifteen rules | the numbers that go in |

"The numbers that go in" (attack from level, job and equipment; the count of blows; who acts when) are read after the routines of all six
games (accepted decision, 2026-12-28). Also left: what a word does before and after its answer in the first five games (their
`UniqueUpdateParameterProvider`; the answers themselves are covered). The Android programs are ARM and are not run; that their rules are the same is not tested.

## How the bench works

One routine runs in the Unicorn emulator with a world of our own around it: objects are a class and the fields we set, lists and chance are
ours, and every call out of the routine is answered by name or stops the run with that name. Nothing is guessed. The kept cases
(`pr_rule_vectors.json`, forty for each rule) hold made-up inputs, the chance as it fell and the answer; of the game they hold only the few
limits that a rule reads (`MAX_ATTACK` ...). The makers' own notes that the routines still build (the formula, then the same with numbers)
are shown by `--tell` from your files and are never kept.

## Limits

- Steam only. A share of each routine never runs in the test (its error handling); the share that ran is printed.
- A rule says what its routine does with what it is handed; where those numbers come from is the open part above.
- Not yet in the window: a page for the rules comes with the second merge of the Pixel Remasters.
