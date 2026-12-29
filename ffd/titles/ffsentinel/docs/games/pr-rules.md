# The six Pixel Remasters: the rules of battle, tested against the program

Begun 2026-12-28 (step 4 of the lane). Tools: [`tools/pr_program.py`](../../tools/pr_program.py) (where the program keeps things),
[`tools/pr_oracle.py`](../../tools/pr_oracle.py) (runs one routine of the program), [`tools/pr_rules.py`](../../tools/pr_rules.py) (the rules, written out,
and their test; FF5 in [`tools/pr_rules_ff5.py`](../../tools/pr_rules_ff5.py), FF6 in [`tools/pr_rules_ff6.py`](../../tools/pr_rules_ff6.py) and [`tools/pr_rules_ff6_words.py`](../../tools/pr_rules_ff6_words.py); what words do besides in [`tools/pr_rules_words.py`](../../tools/pr_rules_words.py); the numbers that go in in [`tools/pr_rules_numbers.py`](../../tools/pr_rules_numbers.py); who acts when in [`tools/pr_rules_turns.py`](../../tools/pr_rules_turns.py); what a fight brings in [`tools/pr_rules_spoils.py`](../../tools/pr_rules_spoils.py) and [`tools/pr_rules_learning.py`](../../tools/pr_rules_learning.py)). The tables that the rules read are on [pr-tables.md](pr-tables.md).

    python3 -B tools/pr_rules.py GAME_FOLDER                  # each rule of this game beside the routine of the program, 300 cases
    python3 -B tools/pr_rules.py GAME_FOLDER --tell 17        # one case: what went in, what came out, and the makers' own notes as the routine writes them
    python3 -B tools/pr_rules.py replay                       # the rules against the kept cases: no game, no emulator
    python3 -B tools/pr_oracle.py GAME_FOLDER --calls Last.Battle.CalcExecuteFF1::MagicExecution     # what a routine asks of the game, in order
    python3 -B tools/pr_program.py GAME_FOLDER --class Last.Battle.CalcExecuteFF1                    # methods with addresses, fields with places

What the first cartridges do the same way and what another way: [pr-rules-old.md](pr-rules-old.md).

Steam only: the test runs x64 code. The Android programs are ARM and are not run; that their rules are the same is not tested.

**After a change to `tools/pr_oracle.py` run the bench on all six games** (some twenty-five minutes, two games at a time). `replay` checks the rules alone and never touches the emulator: on 2026-12-29 a change for the
sixteen newest rules had broken the bench for older ones, which replay could not show. All 121 passed again on that day with the bench as it stands.

## State

| Game | Where the rules are | Code | Rules written and tested |
|---|---|---|---|
| FF1 | `Last.Battle.CalcExecuteFF1` | 11 methods, 46,061 bytes | **all five**: an attack with a weapon (with the condition that a monster's blow adds), the damage of a spell, healing, a condition laid by a spell, the spells told by a word |
| FF2 | `Serial.FF2.Calc.CalcExecuteFF2` | 20 methods, 63,700 bytes | **all seven**: an attack with a weapon, the conditions that a blow adds, the attack that a hand brings, the damage of a spell, healing, a spell that lays a condition, the spells and weapons told by a word |
| FF3 | `Last.Battle.CalcExecuteFF3` | 35 methods, 96,423 bytes | **all ten**: an attack with weapons, the conditions that weapons add, a number as conditions leave it, healing, the damage of a spell, whether a spell lays its condition, Steal, Throw, whether a monster's blow lays its condition, the abilities told by a word |
| FF4 | `Last.Battle.ClacExecuteFF4` (the makers' spelling) | 12 methods, 64,239 bytes | **all eight**: an attack with weapons (with the conditions that weapons add), the damage of a spell and healing, whether a spell lays its condition, whether a monster's blow does, Steal, Throw, the moves told by a word, which spell two cast together |
| FF5 | `Last.Battle.Calc.ClacExecuteFF5` and 89 classes beside it (`Last.Battle.Calc.*`) | 109 methods, 94,567 bytes | **all five**: the 50 formulas (47 classes) for attack, defense, chance, dodge and multiplier, with the line of each of the 112 words; one action on one target (`MainExecution`); what weapons, conditions, equipment and abilities make of the numbers (`SpCalc`); what a word does besides its damage (38 classes); four small questions |
| FF6 | `Last.Battle.CalcExecuteFF6`, `CalcExecuteCorrection`; words in `Serial.FF6.Calc.UniqueUpdateParameterProvider` | 28 methods, 83,103 bytes; words: about 34,000 bytes | **all fifteen**: one blow, what it asks about weapon and relics, the damage of a spell, healing, whether a spell lays its condition, what elements make of the damage, Throw, Steal, Tapir; the 29 words (what they do first, their answers, what they leave behind), spells for levels, what kills the undead, Tentacle |

**All six: the numbers that go in**, 13 more rules: what a member brings of its own (`Serial.FFn.Management.ParameterProvider`), and what the parts add up to (`Last.Data.PlayerCharacterParameter`). See [the section below](#the-numbers-that-go-in).

**All six: who acts when**, 24 more rules: how a fight begins, whether running succeeds, the order of a turn (FF1 to FF3), the gauge (FF4 to FF6). See [the section below](#who-acts-when).

**All six: how a member grows**, 6 more rules: levels (FF1, FF3 to FF6), and what one learns by doing (FF2). See [the section below](#how-a-member-grows).

**All six: the calculator between**, 6 more rules: which routine a kind of act asks, with which columns, and what is made of the answer. See [the section below](#the-calculator-between).

**All six: what a fight brings**, 12 more rules, and **what a member learns** (FF3 to FF6), 4 more: things left, experience, gil and who shares them; job levels, skill of the hands, spells by level, job, esper and what was seen. See [the section below](#what-a-fight-brings). 121 rules in all.

Counts: methods with code, without getters, setters, constructors and `Log` (HIGH, `pr_program.py`). Every routine that works out an answer is written and tested, and the way to it.

## How a rule is tested

`pr_oracle.py` loads `GameAssembly.dll` into the Unicorn processor emulator and runs one routine. The code of the routine is the program's; the
world around it is ours:

- **Objects** are a class and the fields we set. A class of ours carries what the code looks at by itself: its table of replaceable methods
  (so `user.ConfirmedAttack()` arrives at the method of `PlayerCharacterParameter` or of `EnemyCharacterParameter`), its line of parents (so
  "is this an enemy?" answers as in the game), and an empty block of static fields.
- **Every call out of the routine is stopped and answered by name**: a fact of the object it is put to, or a rule we gave. Bodies of a few
  bytes run as they are (a getter, an empty constructor: several names share such a body, so the code is the better witness), and so do
  routines named as `own` (the other methods of the same class). A call that nobody answers stops the run with its name. Nothing is guessed.
- **Lists** are ours, the tests in them are the program's: for `list.Any(x => ...)` the small routine that the program hands over is run on
  each item.
- **Chance** comes from us: `UnityEngine.Random::Range(a, b)` is answered from a seeded source, and each asking is written down.
- **The game's own numbers** (`MAX_ATTACK` ...) are read from its table `game_constant_int`.
- **The makers' notes**: the routines build a line of text for a log at every step (the formula, then the same with numbers). The log itself
  is compiled out, but the lines are still built, so the run can show them (`--tell`). In FF1 they are still handed to a routine that does
  nothing; in FF2 even that call is gone, and the run takes the texts as they are put together. They are the makers' text: shown from the
  owner's files when asked, never kept here.

A rule in `pr_rules.py` is a plain function of numbers and lists. The test draws cases by chance (also unlikely ones: an attack of 0, an
evasion of 400, the game's own limits set lower), runs the rule and the routine with the same chance, and asks that both give the same answer
**and ask for the same chance in the same order with the same bounds**. It also says how much of the routine ran.

**Kept cases**: for each rule forty cases with the chance as it fell and what the program answered lie in
[`data/pr_rule_vectors.json`](../../data/pr_rule_vectors.json) (`pr_rules.py GAME_FOLDER --vectors 40` writes them, and refuses if one case differs).
`pr_rules.py replay` runs the rules against them with no game and no emulator; FFOracle's tests do the same. The cases are made up by us
and the answers are a few numbers; of the game they hold only the limits that a rule reads (`MAX_ATTACK` ...).

How sure (HIGH for all of these, each by a run): methods and fields are found by the program's own tables, which are searched and then tested
(`pr_program.py`: the record of the metadata by its count of classes, each module by the count of methods of its image, the table of generic
methods by its bounds; all six programs: 69,940 to 78,640 methods with code). What the test does not show: a branch that no case reached. The
share of the routine that ran is given for that reason; the rest was looked at (below).

## FF1: one attack with a weapon

`Last.Battle.CalcExecuteFF1::PhysicalExecution(user, target, ability, weapon)` gives (damage, kind of hit, blows that landed, conditions
added). HIGH: 4,000 cases without a difference, a quarter of them with the game's limits set otherwise; `ff1_attack` in `pr_rules.py` is the
rule as code. Tested with a member of the party against a monster, and with a monster whose blow carries a condition against a member of the party.

1. **Chance to hit** starts at 205, or at `MAX_ACCURACY_RATE` if that is lower (255 in the game).
2. **Blind**: an attacker who is blind has 40 less chance to hit, and the target 40 more evasion. A target that is blind: 40 more chance to
   hit, 40 less evasion. Each stays within 0 and its limit (`MAX_ACCURACY_RATE`, `MAX_EVASION_RATE`).
3. **Weak point**: if the target is of a race that the attacker is strong against, or weak (`1` in its list of elements) to an element of
   the weapon's group of elements or of the attacker's own: 40 more chance to hit and 4 more attack. Once, however many weak points meet.
4. **Asleep or paralysed target**: attack × 1.25 (rounded down), and neither the attacker's accuracy nor the target's evasion counts.
   Otherwise: chance to hit + accuracy − evasion, within 0 and the limit.
5. A chance to hit of 0 becomes 1. A chance of a critical blow above the chance to hit becomes the chance to hit.
6. **Blows**: multiplier × speed of the attacker, at least one. For each blow two numbers are drawn, always both: A from 0 to 200, and an
   extra from 0 to the attack. The blow is attack + extra, at most `MAX_ATTACK` (255). The attack itself is not held to that limit before
   (300 + 4 draws an extra of up to 304).
   - It lands if the chance to hit is A or more. Damage: blow − defense, at least 1.
   - It is critical if the chance of a critical blow is A or more, the same A: the blow is added once more (after the defense, so a critical
     blow goes through armour).
   - The sum of all blows stays within `MAX_HIT_VALUE` (99,999).
7. **A monster whose blow carries a condition** (`BaseAdditionalAttack`, the number of a condition): after each blow that landed a third
   number from 0 to 200 is drawn. The chance is 100, or 0 if the target resists that condition (`1` in its list of conditions), less the
   target's magic evasion (`ConfirmedAbilityEvasionRate`), at least 1; the condition is added if the chance is the number or more. Once it
   is added, the blows that follow draw no more (the code compares the count of the answer's list with 0 at +346c). *Corrected on
   2026-12-28: until then this said that each blow can add it again, because the test bench did not keep a list's count in memory.*
8. **Defending target**: the sum is halved, and is then at least 1, also when every blow missed.
9. **Kind of hit**: miss if no blow landed, critical if one was, else hit.

This is the rule of the NES game in its shape (205 less 40 for blindness, 40 and 4 against a weak point, ×1.25 against the sleeping, a
critical blow that adds the blow again); whether the numbers are the NES numbers one for one has not been compared here (see
[ff1-nes.md](ff1-nes.md)).

**What ran**: 73 % of the 16,472 bytes. The rest, looked at piece by piece (MEDIUM: by a listing of the pieces that did not run and what
they call): 1,999 bytes at the end that only raise errors (an index outside a list, a missing object), the calls that set up a class the
first time (ours are set up), the jumps to those errors, and two pieces of 44 and 43 bytes that would run only if the game set
`MAX_ACCURACY_RATE` below 1 or `MAX_HIT_VALUE` below 0 (HIGH for these two: the listing was read). No other piece that reads a number or
draws chance stayed unrun. In no case was `ability` asked anything; of `weapon` only its group of elements (`WeakAttribute`).

## FF1: the damage of a spell

`MagicExecution(user, target, ability)` gives the damage. HIGH: 3,000 cases without a difference (`ff1_magic`). The rule works with
intelligence, which the NES game did not use for spells.

1. A base from the caster's intelligence: below 50 it is intelligence / 10, at least 1; from 50 on (intelligence − 50) / 16 + 5.
2. Damage = base × the spell's power (`standard_value`) + (intelligence + luck) / 2 + half of a number drawn from 0 to the caster's luck.
3. A chance of 148 + the spell's `adding_hit_rate` − the target's magic evasion. If the target is weak to the spell's element the spell's
   `weak_hit_rate` is added; if it halves the element, the chance is the spell's `valid_hit_rate` when that is lower.
4. A number from 0 to 200 is drawn. If the chance is **above** it, intelligence / 5 is added. In this routine a spell does not miss: the draw only decides
   the bonus (the makers' note calls it a critical hit).
5. Weak to the element: × 1.5. Halves it: / 2. "Immune" and "absorbs" change nothing in this routine.
6. **A member of the party is spared a share by magic evasion**: an eighth below 100, a quarter below 200, half from 200 on. A monster is
   not.
7. At least 1. After each step the damage stays within `MAX_HIT_VALUE`.

All divisions round down. What ran: 72 %; unrun are the errors at the end and one piece of 44 bytes for a `MAX_HIT_VALUE` below 0 (MEDIUM,
by the listing of unrun pieces). Tested with a member of the party as caster, against a monster and against a member of the party.

## FF1: healing

`RecoveryExection(user, target, baseValue, rank)`: (baseValue + the caster's intelligence) × rank + half of a number drawn from 0 to the
**target's** luck, less 1. HIGH: 3,000 cases (`ff1_recovery`). No limit is applied here, above or below: with everything at 0 the routine
answers −1. Which spell hands over which `baseValue` and `rank` is decided by its caller and is open.

## FF1: a condition laid by a spell

`AddConditionExection(user, target, ability, conditionId)` answers hit or miss. HIGH: 3,000 cases (`ff1_condition`).

1. The chance starts at 148.
2. The condition's own row says how resistance is judged (`resistance_decision`). By the element of the spell (1): 40 more if the target is
   weak to it, 148 less if it halves it. By the target's list of conditions (2): 148 less if it resists this condition. Otherwise nothing.
3. Plus the spell's `adding_hit_rate`, less the target's magic evasion. The spell takes hold if the chance is the number drawn from 0 to
   200, or more.

So resistance does not forbid a condition outright; it takes 148 off, which a spell with a high `adding_hit_rate` against a target with
little magic evasion can still pass. The 40 here is fixed in the code; the damage of a spell takes it from the spell's row.

## FF1: the spells told by a word

`UniqueExection(user, target, ability)` reads the spell's `process_prog` and gives (0, kind of hit, 0, conditions added). HIGH: 3,000 cases
(`ff1_word`); 86 % of the routine ran, the rest raises errors.

- `BM_STUN`, `BM_KILL`, `BM_BLIND` lay paralysis, death (`UnableFight`) or blindness: the first row of the table of conditions with that
  kind. **No chance is drawn.** The spell misses if the target already bears the condition and the condition does not pile up; if the target
  resists (judged as the condition's row says: it halves the spell's element, or it resists the condition); or if it has more than 300 HP.
  Otherwise it takes hold. Magic evasion plays no part.
- `WM_DISPEL` asks the routine for conditions (above) with no condition: 148 + the spell's `adding_hit_rate` − magic evasion against a
  number from 0 to 200. Nothing is added here; what a hit then removes is the caller's business.
- Any other word: a hit that does nothing, and an error in the game's log.

## FF2: one attack with a weapon

`Serial.FF2.Calc.CalcExecuteFF2::PhysicalExecution(user, target, ownedCharacterData, isDomination, userCorpsId, targetCorpsId, accuracyRate,
attackCount, isHealingStaff, weapon)` gives (damage, kind of hit, blows that landed, conditions added). HIGH: 6,000 cases without a difference
(`ff2_attack`). Two parts of it are answered in the test and have rules of their own below: the attack of the hand (`GetAttackPoint`) and what
a blow adds (`AdditionalAttack`).

1. **Attack.** A member of the party: the attack of the hand + the attack of the weapon handed over + what is added for the time being
   (`TemporaryAttack`), at most `MAX_ATTACK` (256). A monster (it has no data of a character): its own attack, nothing added.
2. **Weak point**: + 20 attack, over the limit too, if the target is of a kind the attacker is strong against or weak (`1`) to an element of
   the blow. The attacker's own kinds and elements count (the lists set for the time being), and those of the weapon handed over only when it
   is the weapon of the leading hand.
3. **Conditions.** Attacker blind: accuracy halved. Target blind: evasion halved. Attacker cursed: attack halved, after the 20. Target
   cursed: defense halved; target defending: defense doubled, after the halving. Accuracy is at most 255.
4. **Tries**: the count handed over + the attacker's speed − 20, at least one. Each try draws a number from 0 to 100 and counts if the
   accuracy is **above** it. An attacker made small or a toad has no tries.
5. **Evasions**: the target's count of evasions, each drawing 0 to 100 and counting if the evasion is above it. A target made small or a
   toad has none.
6. **Blows that land**: tries that counted less evasions that counted. If at least one is left, **every blow of the count lands** (if that
   is more) when the target sleeps or is paralysed, or when both stand on the same side.
7. **Each blow**: attack + a number from 0 to the attack − defense, not below 0. Then the rows: divided by `BATTLE_REAR_GUARD_CORRECTION`
   (2) once if the attacker stands in the rear and once if the target does; not for two of one side who both stand in the rear, and not when
   a weapon that reaches was handed over (`back_flag`). Then a number from 0 to 100: below 5 the blow is critical and the attack is
   added once more, in full, whatever the rows took.
8. **Kind of hit**: miss if nothing landed, "zero" if blows landed and did nothing, critical if one was, else hit.
9. A target that no weapon can touch (`HavePhysicalInvalidationCondition`): miss, nothing drawn.
10. **The staff that heals**: once a try gets through to a member of the party, every blow of the count lands (also if the count is 0);
    the damage is 0 and the hit reads "zero". What it gives back is worked out elsewhere.

"On the same side" is told in the code by the attacker's intelligence: a target of the party with an attacker of intelligence above 0, or a
monster with an attacker of intelligence 0. In the game's tables all 142 monsters have intelligence 0 and all ten characters more (HIGH, read
from `monster` and `character_status`), so the test says what the words above say; a monster given intelligence would hit like a friend.

What ran: 76 %. Unrun (MEDIUM, by the listing): the errors at the end, and the piece that turns what `AdditionalAttack` returns into rows of
conditions (the test answers that routine with nothing). `isDomination` only reaches `GetAttackPoint`. Attack below 0 is not tested.

## FF2: the conditions that a blow adds

`AdditionalAttack(user, target, damage, accuracyValue, weapon)` gives the numbers of the conditions added. HIGH: 2,000 cases without a
difference (`ff2_adds`).

1. **The group of conditions** is the monster's own (`BaseAdditionalAttackGroup`) when a monster strikes, else that of the weapon handed
   over (`additional_condition_group_id`). No group, nothing added, nothing drawn.
2. **The target may shake it off**: as many tries as its count of magic defenses, each drawing 0 to 100 and counting if its chance is above
   the number. The chance is asked of a member of the party as `ConfirmedAbilityDefense` and of a monster as `ConfirmedAbilityDefenseRate`.
3. If the blows that landed, less the tries that counted, leave nothing: nothing is added.
4. Otherwise **every condition of the group** (table `condition_group`) is added that the target does not resist (`1` in its list of
   conditions). No further chance: one blow left is as good as eight.

`damage` plays no part in the cases tested, nor do the attacker's conditions (the routine asks whether the attacker is small or a toad; no
case showed what for: LOW). What ran: 75 %. One piece of 330 bytes did not run (MEDIUM, by the listing): when the group holds poison or venom
(kinds 10, 204) the routine looks at what the target wears (`BattleUtility::GetUnitData`, then its equipment); what that decides is open.

## FF2: the attack that a hand brings

`GetAttackPoint(ownedCharacterData, isDomination)` gives the part of the attack that comes from the one who strikes; the attack routine adds
the weapon's own attack to it. HIGH: 1,500 cases without a difference (`ff2_hand`); 94 % of the routine ran.

A hand always holds something: a weapon, a shield, or one of two things that stand for nothing ("Empty" among the weapons, kind 43, and
"None" among the armour). With strength (`ConfirmedPower`) and the level of the skill with bare hands (skill 7):

| The two hands | Attack |
|---|---|
| Both empty | strength / 2 + 8 × level: the fists |
| A shield and no weapon (or "None" in both) | half of that |
| One weapon, the other hand empty | strength / 2 if the weapon is in the leading hand, else strength / 4 |
| Two weapons, or a weapon and a shield | strength / 4 for the blow of the leading hand (`isDomination`), strength / 8 for the other |

So a shield beside a weapon halves what strength gives, like a second weapon does. The level of the skill with the weapon, its kind and
whether it takes two hands change nothing here (varied in the test); the skill enters elsewhere (the count of blows and the accuracy are
handed to the attack routine by its caller: open). How a level comes from practice (`ExpUtility::GetExpLevel`) is another table: the test
hands the level over as it is.

How an item says what it is (HIGH, from table `weapon`, `armor` and the reading routine): `TypeId` of an owned item is the kind of content
(2 weapon, 3 armour); its `ListTypeId` is the `type_id` of the weapon or armour itself, 1 for a real one and 2 for the one that stands for
none (one such weapon, four such pieces of armour).

## FF2: the damage of a spell

`MagicExecution(ability, user, target, targetMonster, baseValue, accuracyRate, attribute, typeId, attackCount, isAllTarget, fixType,
isTargetMP)` gives (damage, kind of hit, 0). HIGH: 8,000 cases drawn by chance and 720 set by hand without a difference (`ff2_magic`);
78 % of the routine ran, and what did not is its errors.

1. **The mind behind it**: spirit for white magic (`typeId` 1), intelligence for black (2), nothing for any other kind.
2. **Chance** = the accuracy handed over + (mind − `ConfirmedAbilityDisturbedRate`, not below 0). **Base** = the base handed over + mind / 2.
   **A monster casts with the spell's own numbers**: chance = the accuracy (255 at most), base = the base.
3. Cast on all: chance halved, base quartered. Caster blind: chance halved. Caster cursed: base halved.
4. **Tries**: as many as the count handed over, each drawing 0 to 100 and counting if the chance is above it. **Dodges**: as many as the
   target's count of magic defenses (halved for a cursed monster), each counting if its chance is above the number; a blind target has half
   the chance. The chance is `ConfirmedAbilityDefense` for a member of the party, `ConfirmedAbilityDefenseRate` for a monster.
5. **Blows** = tries that counted − dodges that counted (not below 0) **+ the count itself**: a spell always strikes as often as its count,
   and the tries only add to that.
6. **Each blow**: base + a number from 0 to the base. Then a number from 0 to 100: below 5 the base is added once more (the answer never
   calls the hit critical). Nothing is taken off for the target's magic defense: the makers' note prints "− 0", and the code subtracts
   nothing (HIGH: the listing was read at this place).
7. **Three spells named by number** (rows of the table `ability`; the flags of a monster are those of `monster_flag_group` for its
   `monster_flag_group_id`). Earthquake (721, 782) misses a monster with flag 7 (what flies) outright, nothing drawn, and strikes one with
   flag 6 (what lives on the ground) twice as hard. Cyclone (722, 781) strikes flag 7 twice as hard, Tsunami (703) flag 8 (what lives in
   water). The doubling comes before the elements and is left out for a target that absorbs the spell's element.
8. **Elements** (how the target stands to the spell's element): weak: every try counts and no dodge does, though all are drawn, and the sum
   is doubled. Halved: no try counts, and the sum is halved. Absorbs: no dodge is drawn, and the sum turns negative (the routine also marks
   the target's figure for it). "Immune" (3) changes nothing in this routine.
9. A caster made small or a toad: no tries and no dodges are drawn; the spell strikes its count.
10. **Kind of hit**: "zero" if the sum is 0, else hit, or the hit on MP when `isTargetMP` is set. A target that no magic can touch
    (`HaveMagicalInvalidationCondition`): miss, nothing drawn.

`fixType` changed nothing in any case (LOW what it is for).

## FF2: healing

`RecoveryExection(user, target, baseValue, rank, accuracyRate, attribute, typeId, attackCount, isAllTarget, fixType)` gives (amount, hit, 1).
HIGH: 1,500 cases without a difference (`ff2_recovery`); 75 % ran, the rest is the routine's errors.

The damage of a spell without a target that resists: mind, chance and base as there (a monster with the spell's own numbers; all, blind and
curse as there), tries as many as the count, **blows = tries that counted + the count**, each blow base + 0 to base, with the base once
more below 5 in 100. Two differences: **any kind that is not white magic takes intelligence** (there, only black does), and nothing of the
target is asked: no dodge, no element, no flag. `rank`, `attribute` and `fixType` changed nothing (LOW what they are for). That healing
harms the undead is not in this routine.

## FF2: a spell that lays a condition

`AddConditionExection(user, target, accuracyRate, attribute, typeId, attackCount, isAllTarget)` gives a kind of hit as a plain number: 0
(hit) or 2 (miss). HIGH: 3,000 cases without a difference (`ff2_condition`); 78 % ran, the rest is errors.

1. Chance as for healing (white: spirit, else intelligence; a monster: the accuracy itself; all and blind halve it). No base.
2. Tries and dodges as for the damage of a spell, except that **a curse on the target does not halve its dodges here**.
3. Weak to the spell's element: every try counts, no dodge does. Halved **or absorbed**: no try counts.
4. **Hit if the tries that counted are more than the dodges that counted.** The count is not added here: one dodge undoes one try.

Which condition, and whether the target can bear it, is settled outside this routine.

## FF2: the spells and weapons told by a word

`UniqueExection(user, target, command, accuracyRate, attribute, value1, value2, attackSum, isAllTarget, isAttackMinwu, typeId,
abilityAttackCount)` gives (amount, kind of hit, 0, a list that stays empty). The word is `process_prog` of the table `ability`. HIGH: 3,000
cases without a difference (`ff2_word`); 76 % ran, the rest is errors. `value2` and `attackSum` are not read.

| Word | What it does |
|---|---|
| `WM_ESUNA16` | Hit if the target bears one of the conditions of the game's group 28 (`GroupMasterUtility::GetConditions`) or the one of the kind "down"; else miss. Nothing drawn |
| `WM_DISPEL`, `WM_CHANGE` | The rule of a spell that lays a condition, its answer as the kind of hit |
| `WM_ULTIMA` | Below |
| `RIPPER_KNIFE` | Amount = `value1` × the blows that the attack before it landed (`prevHitCount`); hit if above 0, else miss |
| `HEALING_STAFF` | No blow landed before: miss. Else amount = what those blows took (`prevTotalDamage`) + a number from 30 to 60 for each of them; kind "recovery" (4) |
| any other | Miss |

**Ultima.** The mean level = (levels of the weapon skills + levels of the spells) / how many those are, whole numbers. The skills are the
entries of `SkillLevelTargets` other than the two evasions (8, 9): sword, knife, spear, axe, staff, bow, shield, bare hands and, where the
list holds them, right and left arm. The spells are the caster's white and black ones (`AbilityUtility::GetForAiType` = 2, which the table
`chanting` gives to ability types 1 and 2). Each level is `ExpUtility::GetExpLevel(1, points, 1)`; the test hands levels over as they are.

- **Base = 100 + (mean × 1.5)², at least 1, × `value1`.** The square is taken in reals by the C library's routine, which runs as it is.
- A monster as caster has no levels: the mean is 0, so base = 100 + `value1`.
- **`isAttackMinwu`**: base = (100 + spirit) × 3 × `value1`, levels not asked.
- Cast on all: a quarter. Caster cursed: half.
- **One blow**: base + a number from 0 to the base; below 5 in 100 the base once more. Never below 0. Always "hit"; nothing of the target is
  asked.

## FF3: what the routines share

FF3's routines still hand their notes to a log, line by line: the formula in words, then the same line with the numbers. They work in
reals where FF1 and FF2 work in whole numbers, so a rule rounds each step to four bytes as the program does (`single`), or its last digit
differs. Chance comes as whole numbers (0 to 99, 0 to 100, 10 to 12) and as a real (0.9 to 1).

The class sets its own lists when it is made (HIGH, read out after its constructor ran): spells 17 and 27, jobs 4 and 10, things 30 and 36,
spells 10 and 11 that never fail within the party, the three conditions of the Barrier Shift (310 to 312), job 1 the onion knight and 9
the ninja, and what an element does to a blow with a weapon: weak 2, halved 0.5, absorbed 0.5.

**A number as conditions leave it** (`GetParameterCorrectionValue(target, type, value, isDefanse)`, `ff3_corrected`; HIGH, 1,500 cases):
small or a toad: strength, vitality and defense are 1. Blind: the chance of a spell (asked as type 0) and magic evasion are halved; the
chance to hit is halved for the one who strikes and doubled against the one struck. The condition the makers call `Warrior` (304): the
chance of a critical blow is 0. Everything else comes back as it went in.

**What a thing is worth in learned hands** (`GetItemsKnowledge`, `ff3_knowledge`; HIGH, inside the rules below): with the flag set the
base is doubled, times 2.5 from job level 21, times 3 from 51.

**The share of several targets** (`GetTargetSum`, `ff3_share`): 1 for one target or for a reach (`renge_id`) of 2 or 4, else 0.6 for two,
0.5 for three, 0.4 for more.

**A target's job level** is looked up among those in the battle (`GetJobLevel`); a monster has none (0). The test answers it.

## FF3: healing

`RecoveryExection(user, target, baseValue, jobLevel, targetSum, isItemKnowledge, rengeId)` gives the amount. HIGH: 3,000 cases without a
difference (`ff3_recovery`); 72 % ran, the rest is errors.

- Basic amount = (spirit / 2 + job level / 4 + the target's vitality / 8) × the base (after the knowledge of things). The vitality of a
  target made small or a toad counts as 1.
- **From the menu** (`BattlePlugManager.isBattle` not set): basic amount / the number of targets.
- **In battle**: basic amount × a real from 0.9 to 1 × 2 for an undead monster, / the number of targets. The routine also works out the
  share of several targets and then does not use it: the plain number divides.

## FF3: the damage of a spell

`MagicExecution(user, target, baseValue, AttributeId, jobLevel, typeId, targetJobLevel, targetSum, isItemKnowledge, accuracyRate, rengeId,
isItem, isSummonMagic)` gives (damage, kind of hit) and sets `isAbsorption`. HIGH: 1,500 cases without a difference (`ff3_magic`); 75 % ran,
the rest is errors. `targetJobLevel` is not read.

1. **Dodges** = (the target's intelligence + spirit) / 32 + its agility / 32, added as reals before the fraction is dropped (so 2.8 + 1.9
   gives 4, not 3).
2. **The mind**: spirit for white magic (`typeId` 1), intelligence for every other kind.
3. **Chance** = the spell's accuracy (halved if the caster is blind) + mind / 2. **Tries** = 1 + mind / 16 + (level − 1) / 16 + (job level
   − 1) / 32.
4. Each try counts if the chance is above a number from 0 to 99; each dodge counts if the target's magic evasion (halved if it is blind)
   is above one.
5. **Landed** = tries that counted − dodges that counted. None left: miss, damage 0. **A thing that casts the spell** (`isItem`) lands at
   least once.
6. **Basic damage** = (base + mind / 2 − the target's magic defense) × landed.
7. **Damage** = basic × a number from 10 to 12, tenths (so 1.0, 1.1 or 1.2) × the element (weak 2, halved 0.5, else 1) × the share of
   several targets.
8. A target under a knight's Defend (condition 307, not the plain Defend): less 40 + its job level / 5 percent.
9. 0 or less becomes 1. The answer is "hit".
10. **Absorbed** (the routine's flag, read by its caller): the target absorbs the element, unless the spell is summoned and the target
    bears one of the three conditions of the Barrier Shift.

## FF3: whether a spell lays its condition

`AddConditionExection(user, target, abilityType, baseValue, jobLevel, conditionId, isItemKnowledge, abilityId)` gives the kind of hit. HIGH:
4,000 cases without a difference (`ff3_condition`); 78 % ran, the rest is errors.

1. The target resists the condition (`ConfirmedResistanceCondtionList` has it): miss, nothing drawn.
2. `abilityType` 304, the command that draws the enemy's blows: by the job level alone, 60 in a hundred up to level 20, 70 to 40, 80 to 80,
   90 to 98, then 100; hit if a number from 0 to 99 is **not above** it (the makers' note says "below").
3. Spells 10 and 11 cast by the party on its own: hit, nothing drawn.
4. Base: after the knowledge of things; halved for a blind caster, doubled against a blind target.
5. **Chance** = base + level / 7 + the caster's intelligence − the target's spirit. The level is the job level for the party and the
   monster's own level for a monster. Spells 17 and 27: half of it.
6. Hit if the chance is above a number from 0 to 100.

## FF3: Steal

`StealExecution(user, jobLevel)` gives (the place of the thing taken, kind of hit); `IsSteal(rate, jobLevel)` is one try. HIGH: 1,500 cases
without a difference (`ff3_steal`); 86 % ran.

A monster holds up to four things. **The better places open with the job level** and the best is tried first: place 4 from job level 99,
place 3 from 71, place 2 from 31, place 1 always. One try: 30 + the game's own number for the place (`MONSTER_STEAL_RATE_1` to `_4` of
`game_constant_int`) + job level / 5, above a number from 0 to 100. The first try that succeeds is the answer; none: (0, miss). Nothing of
the thief but the job level is read, and nothing of the monster.

## FF3: Throw

`ThrowExecution(user, target, jobLevel, attackPoint)` gives (damage, hit). HIGH: 1,500 cases without a difference (`ff3_throw`); 67 % ran:
the rest is the miss that cannot happen, and errors.

- **A throw does not miss.** The routine works out a chance, 95 + job level / 22, writes the makers' line "chance above the number
  drawn?" and then sets it against 0: no number is drawn (HIGH, read in the code: the place of the number holds 0).
- **Damage** = (the weapon's attack × 2.5 + 100) × (100 + job level) × 10 / 99 × a real from 1 to 1.8, worked in reals of eight bytes and
  cut to a whole number at the end. Neither the thrower nor the target is asked for anything.

## FF3: whether a monster's blow lays its condition

`AdditionalAttack(user, target, damage)` gives yes or no. HIGH: 600 cases without a difference (`ff3_adds`); 73 % ran, the rest is errors.

Chance = 100, or 0 if the target resists the monster's condition (`base_additional_attack` is in `ConfirmedResistanceCondtionList` with
the value 1), less the target's magic evasion, not below 0; **a blow that took nothing adds 1**. Yes if the chance is **not below** a
number from 0 to 200: so at best one blow in two lays the condition, and a blow of 0 damage against full resistance still does once in 201.

## FF3: the abilities told by a word

`UniqueExection(user, target, ability, jobLevel, dataA, userCorpsId, baseValue)` gives (amount, two more numbers, a list of conditions). The
word is `process_prog` of the ability; the routine picks its branch by a hash of the word. HIGH: 4,000 cases without a difference
(`ff3_word`); 77 % ran, the rest is errors.

| Word | Amount |
|---|---|
| `SELF_DESTRUCT` | the user's HP × 2 |
| `ESCAPEC` | (base + intelligence + spirit) × ((50 + job level) / 30, a whole number first: 1 up to level 9, 2 to 39, 3 to 69, 4 from 70) |
| `INVINCIBLE` | the target's highest HP × `data_a` / `data_b` |
| `SG_HEAL` | the target's highest HP × (10 + job level / 11) percent; the second number is 4, "recovery" |
| `TERRIAN` | (`standard_value` + job level / 2) × (intelligence + spirit − the target's magic defense) / the routine's `dataA`, whole, × a real from 0.8 to 1; below 0 becomes 1, 0 stays 0 |
| `KICK` | job level × 10 × a real from 0.7 to 1, + (attack − the weapon's attack); × 2 after one turn of building up, × 3 after more; half from the rear row |
| `RAND_CONDITION` | No amount. The ability's accuracy must be above a number from 0 to 99, else miss. Then one row of the group that `dataA` names in `condition_group` is drawn by the rows' weights (`invocation_rate`): a number from 0 to their sum less 1, the first row whose running sum is above it. The target resists that condition (value 1): miss; else the condition is in the list of the answer |
| `None`, any other | 0 |

**Kick: the makers' note and the code disagree.** The note says (attack without the weapon + job level × 10) × the number; the code
multiplies the level's part alone and adds the attack whole (HIGH: read in the code, then 1,500 cases). An attack below the weapon's own
makes the routine give up with an error ("attacker null player data"); the cases leave that out.

## FF3: one attack with weapons

`PhysicalExecution(user, target, ability, jobLevel, targetJobLevel, rightSkill, leftSkill, targetSum, rightWeapon, leftWeapon, userCorps,
targetCorps, userJob)` gives (damage, kind of hit, blows landed, a list that stays empty, whether the right hand landed, whether the left hand
did). HIGH: 6,000 cases without a difference (`ff3_attack`); 84 % of the routine ran, the rest is errors and two limits that the numbers of
the game do not reach. `targetSum` is not read.

**The two hands** (`GetPhysicalWeaponType`): nothing; the row that stands for bare hands (`type_id` 2); a bow or an arrow (`category_type`
12, 13); a harp (16); any other weapon. They choose one of five ways to strike, tried in this order:

| Way | When | Chance to hit | Tries, for each hand |
|---|---|---|---|
| A monster | the attacker is one | (165 + s) / 2 | 1 + agility / 7 + (level − 1) / 10; drawn for two hands, only the first counts |
| Harp | in either hand | intelligence − the target's spirit + 40 | 1 + agility / 6 + (both skills − 2) / 14 + job level / 22 |
| Bow and arrow | both | (80 + s + accuracy / 2) / 2 | 1 + agility / 9 + (both skills − 2) / 49 + job level / 14 |
| Weapons | a weapon in at least one hand | (80 + s − weight / 6 + accuracy / the number of armed hands) / 2 | 1 + agility / 7 + job level / 14 + the hand's skill / 33 − weight / 6 |
| Fists | none | (165 + s) / 2 | as with weapons |

s = agility / 10 − the target's agility / 20 + job level / 10. Accuracy is `EquipAccuracyRate`, what the attacker wears. The tries are at
most `MAX_ATTACK_SPEED` (16).

1. **Blind**: half the chance for the attacker; half the evasion for the target.
2. **Blows of a hand** = tries whose chance is above a number from 0 to 99 − as many draws of the target whose evasion is above one. Only the
   hands that strike count: the armed ones; with fists both. No blow: miss, 0.
3. **Critical**: the smaller of 10 and agility − the target's agility + 5, plus the attacker's critical rate, **not below** a number from 0 to
   100. One critical blow makes the whole attack critical.
4. **The attack** is 1 for one made small or a toad, who strikes no critical blow. Bladeblitz (302) takes 0.4 of it, 0.6 from job level 21,
   0.8 from 51; Kick (28) a fifth.
5. **Guard** g = (the target's vitality + defense) / 2.

| Way | Basic damage (at least 0) |
|---|---|
| A monster | (level / 9 + attack / 2 + strength − g) × the ability's element |
| Harp | (attack + spirit − the target's spirit − its magic defense) × the element that the attacker itself adds |
| Bow and arrow | (attack × 0.7 + strength + both skills / 33 − g) × the thing's two elements, **once for the bow and once for the arrow**, added up |
| Weapons | (attack + strength + the hand's skill / 11 − g) × the weapon's two elements; with two weapons half of each hand's |
| Fists | strength / 4 + the hand's skill / 33 − g; monk and black belt: strength + attack × 0.7 + skill / 33 − g; both hands added up |

6. **The two elements of a weapon.** What it is good against (`weak_attribute`): the first entry of the target's own list that is among them
   (`GetWeaponAttCorrectionValue`). What it carries (`attribute_group_id`): of those the target stands to in some way the first, but two
   that pull apart (weak and halved, say) cancel out (`GetAddAttCorrectionValue`). Weak 2; halved 0.5; **absorbed 0.5 too**: a blow never heals.
7. **From the rear row** a hand's basic damage is halved unless its weapon reaches (`back_flag`), not for Kick, and not at all for bow and
   arrow or a monster.
8. **Damage** = basic × a number from 7 to 9, tenths × the blows landed. A monster: basic × 2 × 8 to 10, tenths × the blows; the Two-Headed
   Dragon (monster 222) twice that.
9. **More blows**: with both hands at 16 tries (32 together) a ninja adds level / 9 blows, an onion knight level / 3. Barrage (303) counts 16
   blows at most, before that.
10. Then in this order, each cut to a whole number: both hands striking (bow and arrow too, harp not) × 0.6; critical × 1.6; **exactly one blow
    landed + 30 %**; the target's Guard (307) − (40 + its job level / 5) %; Barrage × 0.4, 0.5 from job level 21, 0.6 from 71; building up × 2 or
    × 3; Jump (16) × (1.8 + job level / 200), twice that if the target is weak to element 5; the target defends (1): half; the target stands
    in the rear row: half again, not for Kick.
11. 0 becomes 1. A target that no blow can touch (`HavePhysicalInvalidationCondition`): miss, nothing drawn.

The weapon's own attack is not read here: `ConfirmedAttack` holds it already.

## FF3: the conditions that weapons add

`AdditionalCondition(rightWeapon, leftWeapon, target)`, called at the end of an attack that landed. HIGH: 3,000 cases without a difference
(`ff3_weapons_add`); 83 % ran, the rest is errors.

For the right weapon, then the left: the first row of its group (`additional_condition_group_id` in `condition_group`; later rows are not
read) gives a condition and a chance (`invocation_rate`). It is laid if a number from 0 to 99 is below the chance, also on a target that
bears it already; the target is marked as newly struck (`IsAdditionalCondition`) only if it did not.

**A target that resists the right weapon's condition is safe from the left weapon's too**: the routine ends at the first resisted condition
instead of going on to the next weapon. To be in the target's list is enough, whatever the value there.

## FF4: one attack with weapons

`PhysicalExecution(user, target, data, weapons, armors, userCorpsId, targetCorpsId, isUserLeader, isTargetLeader, isJumpAbility,
isUserEquipYannBangles, isTargetEquipYannBangles, abilityTypeId, isIgnoreCorps, baseHitRate)` gives (damage, kind of hit, the blows that
landed, the conditions laid). HIGH: 5,000 cases without a difference (`ff4_attack`); 83 % ran, the rest is errors.

1. **Immune**: miss, nothing drawn.
2. **Chance** = the attacker's accuracy (or the ability's own number), at most 255. Blind: half. From the rear row: half. The party's leader: × 1.25,
   at most 255. **A target in the rear row: half again.** The two rows do not count for Jump and for weapons that reach (`isIgnoreCorps`). Aim
   (`type_id` 18), condition 443 on the attacker or 444 on the target: 100, whatever came before. (A chance of 512 or more would become 255 where it is
   halved, but none can be: it was cut to 255 first.)
3. **Tries** = `ConfirmedDamageDiemeter`, the number of blows; at least 1. Each counts if the chance is above a number from 0 to 98.
4. **Dodge**: the target's evasion; 0 against Aim, 443 and 444; half if blind; × 1.25 if it leads. As many tries as its defense count, **at least 1**; a child or
   frog has a count and a defense of 0. Blows that landed = hits − dodges; below 1: miss.
5. **Attack**: berserk × 1.5; Jump × 2; built up (421) × 2, **× 3 with the bangles** that the routine names; cursed half.
6. **Defense**: target in the rear row × 2 (not against what reaches); cursed half; defending × 2; built up: half, **a third with the bangles**.
7. **Critical**: a child or frog strikes with an attack of 1 and draws nothing. Else the critical rate × 3 (a monster: × 1; two weapons or a bow: × 2) above a
   number from 0 to 98.
8. A target that is a child or frog: attack × 2.
9. **Damage of one blow** = attack + a number from 0 to half of it (at most 255).
10. **Element**: what the weapons carry (a monster: its own) against the target's list, **the first that applies**: 1 double; 401 or 403 × 4; 402 nothing; 2 or 4 half.
    The value 3 does nothing here. A weapon never heals: what absorbs (4) is half, and **403, which absorbs a spell, takes four times the damage from a weapon** (HIGH;
    in the code both tests stand side by side).
11. **Species**: a weapon made for the target's species × 4. The other way round, a member whose armour is made against the monster's species takes half.
12. **Critical hit**: a monster doubles the damage. With two weapons or a bow: + luck + half of both weapons' attack. Else + luck + the attack of the **second**
    hand's weapon, or, if that hand holds none, the defense of the second piece of armour (the shield). The routine asks which arm leads and does nothing with the answer.
13. **Total** = (damage − defense) × blows that landed, from 1 to 9,999. The kind of hit is "critical" if step 7 said so.
14. **Conditions**: for each weapon, each row of its group in `condition_group`: a target that has the condition in its list of resistances, with any value, is safe; else it
    is laid if the row's weight is above a number from 0 to 100. A monster's added condition is a rule of its own (below).

**Darkness** (`type_id` 14) leaves after step 4: slimes (species 7) are missed; damage = attack × blows / 2 + a number from 0 to the attack; the undead (species 4)
take a quarter. No defense, no element, one blow.

## FF4: the damage of a spell

`MagicExecution(user, target, baseValue, accuracyRate, attribute, typeId, ..., numCount, rangeId, fixType, baseHitRate)` gives (damage, kind of
hit, the blows that landed, a list of conditions). `RecoveryExection` hands the same numbers on to it and does nothing else, so healing is
this rule with a target of one's own side. HIGH: 4,000 cases without a difference (`ff4_magic`); 79 % ran, the rest is errors.

1. **Immune** (`HaveMagicalInvalidationCondition`): miss, nothing drawn.
2. **Mind** = a monster's magic; a character's spirit for white magic (`type_id` 1), intelligence for everything else. A spell for two
   (`type_id` 22) adds the intelligence of every **other** member who bears condition 430, the sign of the pair.
3. **Chance** = the spell's accuracy + mind / 2, at most 255; half if the caster is blind; × 1.25 (at most 255) if the caster leads the party.
4. **Tries** = mind / 4 + 1. A thing used as an item: 8. The power of a thing that is worn: 1. Each try counts if the chance is above a number
   from 0 to 98.
5. **Dodge**: the target's magic evasion, half if blind, × 1.25 if it leads; tried as often as its magic defense count says. A frog and a
   monster have 0 tries. **0 tries are 1**: the loop looks at its count after the first round (HIGH: code and cases).
6. **Conditions 443 and 444** ("always hit", on the caster or on the target): chance 100, dodge 0.
7. **Blows that landed** = tries that counted less dodges that counted. **On one's own side the dodges are drawn and do not count.** None: miss.
8. **Damage of one blow** = base × 4 (a summon, `type_id` 9: × 8) + a number from 0 to half of that.
9. **Element**, by what the target's list says of it (an element id with a value): 1 double, 2 half, 3 **miss**, 4 absorbs, 401 × 4, 402 nothing (0 damage,
   which step 11 makes 1), 403 absorbs. Any other value: no change.
10. **Less the target's magic defense**, unless it is on one's own side.
11. **Total** = damage × blows, at most 65,535; divided by the number of targets unless the spell's reach (`rangeId`) is 2 or 4; then from 1 to
    9,999. Absorbed: the same number below 0.

`fixType` 2: the base is the answer (at most 9,999), if one blow lands. `fixType` 1: the base stands for step 8, no magic defense, one blow at most.
A spell strong enough against no defense at all still takes 1: a spell that lands never takes 0 (HIGH), except by `fixType` 2.

## FF4: whether a spell lays its condition

`AddConditionExection` gives the kind of hit. HIGH: 1,500 cases without a difference (`ff4_condition`); 77 % ran, the rest is errors.

Chance and evasion as in steps 2 to 5 above, without the pair and without conditions 443 and 444. **One try** (an item: 8), one dodge for a member
of the party, none for a monster. More tries than dodges: hit. On one's own side the dodge does not count. The routine asks whether the
target is a frog and sets its dodges to 0 then, but **the loop runs once all the same: a frog dodges like anyone** (HIGH; it looks like a slip).

## FF4: whether a monster's blow lays its condition

`AdditionalAttack(user, target, damage)`: the rule of FF3 with the target's **magic defense** in the place of its magic evasion, and only the value 1 in the list
counts as resisting. HIGH: 1,500 cases without a difference (`ff4_adds`); 79 % ran.

## FF4: Steal

`StealExecution(user, target)` gives (damage to the thief, the place of the thing taken, kind of hit). HIGH: 1,500 cases without a difference
(`ff4_steal`); 74 % ran.

- **Chance** = 4 × (the thief's level − the monster's), at most 95; **below the monster's level it is 5**, at the same level 0. It succeeds if the chance is not
  below a number from 0 to 100, so at the same level one time in 101, and one level below it six times.
- **Which thing**: `CommonUtility::GetRandWeight` over the game's own numbers `MONSTER_STEAL_RATE_1` to `_3`: a number below their sum, the first place
  whose running sum is above it.
- **Failed**: a second number from 0 to 100. Below 10: nothing happens. Else the monster hits back, by **the thief's highest HP** / 256: 32 or more takes 514,
  16 or more 258, 2 or more 2, less 4. (514, 258 and 2 are 0x202, 0x102 and 0x002: the pattern of a number kept in two bytes. That the 4 is meant is not known.)

## FF4: Throw

`ThrowExecution(user, target, attackPoint)`: the thrower's level × the thing's attack + a number from 0 to 98, at most 9,999. The target is not asked for anything and
there is no miss. HIGH: 1,500 cases without a difference (`ff4_throw`); 76 % ran.

## FF4: the moves told by a word

`UniqueExection(user, target, command, value1, value2, value3)` gives (damage, kind of hit, 0, a list of conditions); the word is `process_prog` of the
ability. HIGH: 1,500 cases (`ff4_word`) and 1,500 for the pair (`ff4_together`), none differs.

| Word | What it does |
|---|---|
| `KICK` | attack × (the kicker's number of blows / 2) / 2 + a number from 0 to the attack − the target's defense × (**the kicker's** blows / 2); at least 1. Always a hit. The number of blows is `ConfirmedDamageDiemeter`, whatever its name says: the attack below uses it as its tries |
| `RAND_CONDITION` | one row of `condition_group` (group `value1`) by the rows' weights; a target that resists it (value 1) is missed, else it is in the list of the answer |
| `COVER` | a target that is down: miss; else the condition `value1` is laid on it at once and the condition `value2` is in the list |
| `PAIR_SKILL` | the ability `value1` is set going for the pair, if the character's turn can still be chosen (read in the code, not run) |
| `PAIR_SKILL_RAND` | which spell two cast together: below |
| `BLACK_HOLE`, `ENEMY_ARISE` | a hit, and nothing else: what they do is done elsewhere |
| any other | miss, with an error in the makers' log |

**Which spell two cast together.** Nothing happens while another move of the user waits. The rows are those of `ability_random_group` with the group
`value1`. At least two members must bear condition 430, else the ability `value2` comes (in the game's data 221, the one that says they are out of step).
The first group of conditions named by a row that shares a condition with the user decides which rows count; one of them is drawn by weight. **If any of
the pair has less MP than that spell costs, it is `value2` again.**

## FF5: words and formulas

The fifth game does not have a routine for a blow, one for a spell and so on. **Every weapon, ability and thing names a word**, the program has a line of formulas for each
word (`CalcMaster`, made when it is first asked), and one routine works off that line: attack, defense, chance to hit, dodge, multiplier, then what else happens (`Add_...`).
`python3 -B tools/pr_rules_ff5.py GAME_FOLDER` reads the 112 lines from your own program and prints them. The formulas are in `tools/pr_rules_ff5.py`; HIGH: 10,000 cases,
200 for each formula, without a difference (`formula`); 85 % of the 47 classes ran, the rest is notes and errors.

Every division drops the rest. A, B and C are the three numbers of the ability, weapon or thing (`data_a` to `data_c`). "The weapon's attack" is its attack + 20 for each condition of kind 106
the bearer has (`Weapon::GetCalcAttack`).

| Attack | |
|---|---|
| 1 | attack + a number from 0 to attack / 8 |
| 2 | attack × 8 + a number from 0 to attack / 8 |
| 3 | attack + B |
| 3_23 (Rune Axe) | as 23; with C MP left: + B, C MP are taken and the blow is critical |
| 8 | attack; for Goblin Punch the attack without its upper limit |
| 9 (fists) | level × 2 + the weapon's attack + a number from 0 to level / 4 |
| 10 | level + 10 |
| 11 | half of the HP the attacker has lost |
| 13 | the thing's attack as it is |
| 16 | the weapon's attack + a number from 0 to 3 |
| 17 | the weapon's attack + a number from 0 to an eighth of it |
| 19 | A |
| 20 | B + a number from 0 to B |
| 21_a, 21_b | B + a number from 0 to B / 8, or to B / 32 |
| 22_a, 22_b | 50 to 200, or 10 to 100 |
| 23 | a number from half the weapon's attack to one and a half times it |
| 24 | a number from 0 to twice the weapon's attack |
| 25 (Brave Blade) | the weapon's attack + what was earned back − the escapes, from 0 to the attack that the game's data sets for it |
| 26 (Chicken Knife) | the thing's attack + escapes / 2, at most half of `MAX_ATTACK` |

| Defense | | Chance | | Dodge | |
|---|---|---|---|---|---|
| 1 | 0 | 1 | 100 | 1 | 0 |
| 2 | defense | 4 | level + A − the target's level | 4 | evasion |
| 3 | defense / 4 | 5, 7 | A | 5 | evasion / 2 |
| magic 1 | magic defense | 6 | 128 | magic 1 | magic evasion |
| magic 2 | magic defense / 32 | | | | |

| Multiplier | (L level, S strength, G agility, M magic) |
|---|---|
| 1_a, 1_b, 13 | 1; 2; B |
| 4 | L × G / 128 + L × M / 128 + 2 |
| 5, 15 | L × M / 256 + 4; + 2 |
| 6_a, 6_b | L × S / 128 + 2; L × S / 256 + 2. Rune Axe with a critical blow: + L × M / 128 |
| 7, 14 | L × S / 128 + L × G / 128 + 2 |
| 8, 8_14 | L × S / 128, an odd number one up; 8 is at least 1 |
| 9 | the attacker's own number of blows |
| 10, 6_14 | L × S / 128 + 2 |
| 6_9 | as 10 for a member of the party, as 9 for a monster |
| 11 | L / 8 + 2 |
| 16 (knives, bows, whips) | L × S / 128 + **(L × G cut to one byte)** / 128 + 2, at least 1 |

- **The slip of the first FF5 is kept**: in multiplier 16, level × agility loses everything above 255 before it is divided, so agility gives 0 or 1 instead of up to 76. The code does it on
  purpose, with a mask, where the cartridge's processor ran over (HIGH for the code; that it was a slip there is what players found out, not checked by us).
- **Two words name a dodge where a defense belongs**: Earthquake and Zombie Breath are set against the target's *magic evasion* as their defense (HIGH, read by running the program's own table).

| Weapon's word | Attack | Defense | Chance | Dodge | Multiplier |
|---|---|---|---|---|---|
| `PUNCH` | 9 | 2 | 1 | 4 | 6_b |
| `SWORD` | 17 | 2 | 1 | 4 | 10 |
| `BLADE`, `LANCE` | 17 | 2 | 1 | 4 | 6_a |
| `SP_LANCE` | 17 | 2 | 1 | 4 | 6_14 |
| `DAGGER`, `SP_BOW` | 16 | 2 | 1 | 5 | 16 |
| `BOW1`, `BOW2` | 16 | 2 | 5 | 5 | 16 |
| `WHIP` | 16 | 2 | 5 | 4 | 16 |
| `AXE`, `FRAIL` | 23 | 3 | 5 | 4 | 6_a |
| `RUNE_AXE` | 3_23 | 3 | 5 | 4 | 6_a |
| `ROD`; `D_ROD` | 24 | magic 1 | 5 | magic 1 | 15; 5 |
| `HARP` | 17 | magic 1 | 6 | magic 1 | 4, then `Add_Heap` |

## FF5: one action on one target

`MainExecution(user, target, ability, characterData, targetCharaData, mainWeapon, two slots of the user, the target's slots, targetMine, item, WeakMonsterCate, targetAll, two rows)`
gives eight parts: damage, kind of hit, multiplier, the conditions laid, the word, a second kind of hit with its value (what the attacker drains), the kind of miss. HIGH: 6,000 cases
without a difference (`action`); 85 % ran, the rest is errors and a branch for an action without an ability, which cannot be reached: the routine gives up long before it.
The formulas, the effects, `SpCalc` and `GolemCalc` are routines of their own; the test makes up their answers, so this rule says what happens **around** them.

1. **Which word**: the ability's. An ability without one (or "None") takes it from the thing used, or else from the weapon; an empty hand takes the first weapon of type 2 in the table.
2. **What fails at once**: a user under condition 517, with an ability that leans on the weapon, holding a weapon of category 16 or 17 (except the weapons 111 and 112); a weapon of category 16 with an
   ability from a fixed list; outside a battle, thing 11 on somebody who is not fallen (condition 34).
3. **Five numbers** by the word's formulas. A target of the party always meets the Healing Staff and `NO_ACT` with a chance of 128. **A chance of 0 is replaced by the ability's own accuracy.**
4. **Shield** = the evasion of what the target carries in its two hands, or its magic evasion if the ability is of another kind (`GetForAiType` other than 1 and not below 0).
5. **The effects of the word**, one after the other; each says one of 21 things: nothing; the damage stands; a hit; a miss, or "ends here", which end the action; heals (with or without the test of step 7);
   gives or takes MP; the damage is turned round for the undead (one of them also kills); cures. "Stands" means that the formula of step 8 is not used.
6. **`SpCalc`** gets kind of hit and numbers and gives them back changed, with one of twelve further kinds: critical; reversed (not on a fallen target); drains HP or MP; lays poison, silence, sleep or stone;
   kills (condition 75); misses; takes nothing. On one's own side draining gives 0.
7. **Does it land** (chance below 128 only, and only if no effect said "hits for sure"): three numbers from 0 to 100, each drawn only if the one before let the blow through: miss if the first is **above** the chance, if the
   second is **below** the dodge, or if the third is below the shield. Then the target's conditions may turn the ability away (Blink and its like).
8. **Damage** = (attack − defense, at least 0) × multiplier. 0 with an attack or a defense at all, by an ability of system 1 or 3: shown as "zero".
9. **Turned round** for the undead, and once more for what is reversed: both together are damage again. `ASPIL` takes no more MP than there is. Draining MP takes **a quarter of the target's MP**, whatever the damage says.
10. Then `GolemCalc`; × 2 for the ability 607 (coming down from Jump) with a weapon of category 6, except weapon 44; × the factor of `SpCalc`, cut to a whole number.
11. By number of the ability: 18 halves the damage and lays a condition of kind 8 in 60 of 100; 290 lays kind 9 in 50 of 100; 12, 18 and 22 miss with certain weapons of magic.
12. **Outside a battle**, healing somebody who is full, or giving MP to somebody who has all of it, is a miss. The thing 11 is exempt.

`GUARD_OFF` changes the target for good at step 7, by B: 2 attack − C; 4 attack + C; 8 level − C; 16 level + C; 32 defense and magic defense halved; 64 and 128 level halved.

## FF5: what weapons, conditions, equipment and abilities make of the numbers

`SpCalc`, 24,444 bytes, the largest routine of the game: step 6 above. It takes attack, defense, chance, dodge, multiplier and shield, and hands them back changed with a further kind of hit and a factor.
HIGH: 9,800 cases without a difference (`beside`), a good part of them bent towards one branch (magic on a blade, throwing, dodging, breath); 86 % ran, the rest is errors and two pieces that repeat a loop.

"A blow" is an ability that leans on the weapon or counts as Attack, with a weapon that is not one of magic; everything else is "a spell". "Half" drops the rest; × 1.5 is worked out as a real number and cut.
Draws are numbers from 0 to 100, so "33 of 101" is a draw below 33. In this order:

| | What | Then |
|---|---|---|
| **Spell** | the target is a frog | defense 0 |
| | the target has Shell; the ability is magic or an attack, not Goblin Punch | chance and multiplier half |
| | the user has the condition `ElementalPower`; ability or thing has an element | attack × 1.5 |
| | the target sleeps or is paralysed | no dodge, no shield |
| | in battle, the target wears the **Aegis Shield** and can move | 33 of 101: turned away |
| **Blow** | the user is a frog, or small | attack 3 (not for Zeninage) |
| | the target is a frog; is small | shield, dodge and defense 0; defense 0 and dodge × 2, at most 99 |
| | the user is blind (not when throwing, not with a weapon that says so) | chance a quarter |
| | the target sleeps, is paralysed, confused or stopped | no dodge, no shield |
| | otherwise: Elven Mantle; Defender, Main Gauche, Sasuke's Katana | 33 of 101; 25 of 101 each: turned away |
| | the user is berserk; the target has Protect | attack × 1.5; multiplier half |
| | Rapid Fire | multiplier half; defense and dodge 0, but not with weapons of category 10 and 11 |
| **Any** | a monster weak to the weapon's kind (`GetWeakCategori`) | multiplier × 2, never misses |
| | Zeninage | costs level × A gil; nothing happens if the purse, less what this fight has cost, does not hold it |
| | on one's own side | never misses |
| | fists, and the member lacks **Barehanded** | attack = the fist's + a number from 0 to level / 4, multiplier 2 |
| | blow: a number from 0 to 99 below the critical rate | attack × 2, defense 0, critical |
| | **Pharmacology**, with potions and ethers, in battle | attack × 2 |
| | blow on somebody with **Shirahadori** who can move | 25 of 101: caught |
| | Throw | attack = (the thing's + 0 to an eighth of it) × 2; multiplier L × S / 128 + L × G / 128 + 2 |
| | **Two-Handed**, a weapon of group 2 of the table `wepon_group`, the other hand empty | attack × 2 |
| | Aim; Focus | never misses; damage × 2 at the very end |
| | flags of the ability: 6 on species 1; 7; 8; 9; 11; 12 | attack × 2; multiplier half; × 2; attack × 2; defense 0; attack × 1.5 |
| | blow on somebody who defends | multiplier half |
| | the weapon is made against the target's species | attack × 2, defense 0 |
| | on all: an attack; an ability of range 6 | chance half (but for a fixed list), at least 1; damage half |
| | blow by somebody in a **Ribbon, Rainbow Dress or Red Slippers** | chance × 2 |
| | **Kaiser Knuckles** with Barehanded | attack + 50, multiplier L × S / 256 + 2 |
| | Sword Dance | attack × 2, multiplier × 2 |
| | something worn that strengthens the element (not after `ElementalPower`) | attack × 1.5, once however many |
| | an attack from the back row; at the back row (weapons for a distance and Jump are exempt) | multiplier half each, at least 1 |

**Magic on a blade** comes next, in place of the weapon's own element, if the user has the condition `MagicSword`, the weapon can bear it and the ability allows it (MEDIUM, by the name of the flag `EnableMagicSword`, which Attack, Mug, Mineuchi, Aim and Rapid Fire have). `MAGIC_SWORD1` to `3` are the three strengths:

| The target | 1 | 2 | 3 |
|---|---|---|---|
| is weak to the element | attack × 2 | × 3 | × 4 on somebody whom instant death does not touch, **dead on the spot for all others** |
| halves; is immune; absorbs | multiplier half; nothing; turned round, defense 0 | the same | the same |

Poison, Silence, Sleep and Break lay their condition instead, unless the target resists it. Flare: attack + 100 and a quarter of the defense. Drain and Osmose: the blow drains HP or MP.
Without magic on the blade the elements of the weapon (or of the ability) count: absorbs, immune, half, and attack × 2 with defense 0 for weak.

At the end: a blow at somebody under `PhysicalInvalidation` does nothing. **A monster that is a frog does nothing with its special attack.** `AQ_BREATH` on species 4: attack × 8, and × 8 again if the weapon is made against the species: 64 times.
**Goblin Punch at one's own level: attack × 8 and defense 0.** Outside a battle nothing misses.

Two findings against what the makers' own names suggest: Goblin Punch is not halved by Shell, and the dancer's clothes double the chance of *every* blow, not of Sword Dance alone, which is sure to hit anyway.

## FF5: what a word does besides its damage

One class for each of 38 effects (`AddCalc*::execute`), step 5 above. HIGH: 12,000 cases, about 315 for each, without a difference (`effect`); 76 % ran, the rest is notes and errors. "Down to a digit": with 10 HP or more, all
but 1 to 9 of them; below 10, all but one; with 1 HP it is a miss.

| Effect | |
|---|---|
| `AllHit`, `Heal`, `HealMp`, `MpHit`, `Silph`, `AllHitZeroDamage` | only say what kind of hit it is |
| `Undead`, `PlayerUndead`, `Requiem`, `Leviteto`, `Heap` | turned round for the undead; for undead members only; hits nobody but the undead; misses who floats; misses while silence lies on the field |
| `HpRatio` | value × B / 16, where the value is the target's HP, or for `BREATH1` its highest HP, for `BREATH2` and `3` the user's HP, for `MAGIC_HAMMER` its MP. For Gravity and its like a miss on whom instant death does not touch |
| `Breath` | value × B / 16; weak × 2, halves, immune, heals who absorbs it. For the elements of the ability and those of the user. With the check for instant death only `BREATH2` misses who is safe |
| `Return` | value × B / 16, nothing else asked (the class is called `BreathReturn`; the class `Return` serves no word) |
| `Static`, `Margin`, `Recover`, `FixedDamage` | C × 256 + B; what the user has lost; what the user has; the number in the program |
| `Dying`, `Hug` | down to a digit. `Hug` does that to undead monsters only; members are healed in full, other monsters keep what they have |
| `TailScrew` | a number from 0 to 100 below A: down to a digit, a miss on whom instant death does not touch; **otherwise the condition 102, `Giant`** |
| `Safety` | nothing, or the end of the action, on whom instant death does not touch |
| `Capture` | hits if the target has an eighth of its highest HP or less, **with the Kornago Gourd half** |
| `Level` | hits if the target's level can be divided by A. Level 5 Death (ability 386) heals the undead in full |
| `UndeadHeal`, `HealAll` | death heals the undead in full; full healing brings undead down to a digit in battle, and adds nothing when cast on all |
| `CureDead` | on the fallen: HP × C / 16, but in battle not for a fallen undead. On undead who stand, in battle: A of 100, dead if they do not resist it, **or if they wear the Bone Mail** |
| `CureDeadMp` | the same with all MP |
| `Elixir`, by A | 1 all HP; 2 all MP; 3 half of both; 4 all of both, which brings undead down to a digit and gives them their MP |
| `Fusion` | all HP and MP; undead down to a digit |
| `Element` | on the fallen only: A of 101 makes a zombie of them, else HP × C / 16 |
| `Zombie` | HP × C / 16, and the kind of hit that lays the condition |
| `GrandCross` | one row of condition group 220 by chance: down to a digit if it is that one, else the condition if the target does not resist |
| `Golem`, `Mute` | set on the field; the golem stands **level × B + 1,000** HP long, and a new one replaces the old |
| `GrowthPotion`, `Drug` | doubles the highest HP and the HP; magic + C |

## FF5: four small questions

HIGH: 6,000 cases without a difference (`question`).

- `CheckMagicSwordForAddCondition`: which condition magic on a blade lays, and whether the target resists it (then it stays the blow it was).
- `IsStopCondition`: asleep, paralysed, confused or stopped. Those four and no others keep somebody from dodging a blow.
- `GolemCalc`: an attack (not a spell, not a monster's special attack) of a monster on somebody the golem covers goes to the golem, conditions included.
- `GetWeakCategori`: the kind of monster an ability is strong against, from the table `ability_prog_list` in the file of extra rules; the last line that names the ability counts.

## FF6: one blow

`PhysicalExecution`, 30,205 bytes. HIGH: 12,000 cases without a difference (`blow`), a quarter of them bent towards the Ultima Weapon, the Valiant Knife and draining weapons; 90 % ran. L level, S strength; every division drops the rest; draws are
from 0, so "0 to 7" has eight outcomes.

1. **Attack** = the ability's own number (a thing's, if there is no ability) + for a member with an ordinary attack the weapon's; of both hands together if one thing is held with both. Throw: the thrown weapon's. A monster's is its attack.
   **Strength** = S × 2 for members, 56 to 63 for monsters, at most 255. Sketch takes level and attack of the target and a strength of 112 to 126, in steps of two.
2. **Damage**: a member attack + (L² × (strength + attack) / 256 × 1.5), **what is above 65,535 lost**, as on the cartridge; a monster L² × (attack × 4 + strength) / 256.
3. Half from the back row (not for Jump, Throw and three Bushido: Fang, Flurry, Tempest). With Fight only: Master's Scroll × 0.5 and **the blow cannot miss**; Genji Glove × 0.75 for the second of two. Gigas Glove or Hero's Ring × 1.25 (one, however many).
   Hawkeye and its like × 1.5 on somebody on the ground, × 3 on somebody in the air; coming down from Jump × 1.5, with a weapon of category 6 × 2. Trance × 2, berserk × 1.5; the word `multiply` × A / 100.
   **The Ultima Weapon leaves out Trance and berserk.**
4. **Chance** = accuracy, at most 255. Blind: half. The bracelet that the program calls `mikiri`: half. Always 255, with no evasion: the user cannot miss (condition 443) or has `SnipersEye`; the target has 444, sleeps, is stone, frozen or stopped; from the side;
   flag 1. Otherwise **the target's** state counts: confused, charmed, zombie, blind, Reraise or slow × 1.25; sapped, near death, poisoned or hasted × 0.75. Aim leaves out the evasion.
   Then the blow lands if a number from 0 to 99 is below (128 − evasion) × 2 × chance / 256; with 255 no number is drawn.
5. `Accumulate` × 2, `Curse` half. Then × a number from 224 to 255 / 256.
6. **Defense**, unless ignored: Protect × 170 / 256; × (255 − defense) / 256, + 1; half in the back row, half when defending, half between members; × 1.5 from the side. Ignored by flag 5, by the Ultima Weapon and the Valiant Knife, and by Drill and Chainsaw.
   The Healing Rod and Throw leave out only the defense itself. Small or a frog: × 2, always.
7. **Elements** of the weapon (of the thing, if one is used): absorbs, immune (nothing at all), half, weak × 2, the first that applies. If none does: a monster striking its own kind does half.
8. **Ultima Weapon**: × (HP / 256 + 1) × L / (highest HP / 256 + 1), what is above 255 lost, / 64, + 1.
9. **Critical** (× 2): with Rune Blade, Organyx, Lightbringer, Ragnarok or Punisher, for somebody who knows magic or bears an esper, by paying **10 to 20 MP**, if there is as much; a weapon made against the target's species; `IMP_CRITICAL`; else a number from 0 to 99 below the critical rate.
   Not paid for after Jump, with Mug, or with Master's Scroll.
10. **Valiant Knife**: + 1.2 × the HP the user has lost. Then × the factor the caller hands over; half when on several, at least 1; between −9,999 and 9,999.
11. A **zombie's** blow lays Poison and Blind, 1 in 16 each. A golem takes the whole blow, conditions included. Throw: × 2 at the very end, after the limit, so **up to 19,998**.

Dice: the product of two or three dice × L × 2; if all show the same, that number to the power of the dice + 1, × L × 2. At most 9,999; nothing else counts but berserk (× 1.5, after the limit). Mug does nothing with dice when the ability does not lean on the weapon.

- **Two swords that never drain here.** The branch for Blood Sword and Soul Saber asks for the *weapon* numbers 112 and 116, which are their *content* numbers; the table of weapons ends at 91. The lists of healing and MP weapons have the right numbers. Where the
  game makes the Blood Sword drain is not read yet.
- The fault of the first FF6 that let blows go against magic evasion is not here: a blow asks the evasion, a spell the magic evasion (HIGH for the code; the fault is known from players, not checked by us).
- `AdditionalAttack` (whether a monster's blow lays its condition) is still in the class, but nothing calls it.

## FF6: spells, elements, Throw, Steal, Tapir

- **Damage of a spell** (`MagicExecution`, 13,926 bytes; HIGH: 6,000 cases, `spell`) = L × magic × power / 32 + 4 × power, for monsters × 1.5 in the first part; at most 65,535. An Earring or Hero's Ring + a quarter each; Trance × 2. Chance as in step 4 above (without blindness and the sides), and **a vanished target
  cannot be missed**. × (224 to 255) / 256 + 1; × (255 − magic defense) / 256 + 1; Shell × 170 / 256 + 1; × 2 when marked as critical; half between members. A target in Trance takes half,
  unless the defense is ignored. Elements; half when on several, at least 1 (absorbed: at least −1); at most 9,999.
- **Healing** is the same routine with a mark (HIGH: 6,000 cases): no defense and no Shell (unless the caller asks for them), no halving between members, but elements count.
- **Elements** (`DamageAppliedResistanceAttribute`; HIGH, `element`): of several answers the first of absorbs, immune, 402, 403, half, 401, weak counts. The weakness that Barrier Change opens beats everything but absorbing, a force field too. 402 is nothing, 403 heals.
- **A spell that only lays a condition**: flag 1 always; else a number from 0 to 99 below (128 − magic evasion) × 2 × chance / 256.
- **Throw** (`ThrowExecution`): attack × L + 0 to 98, elements, at most 9,999.
- **Steal**: (L + 50 − the target's L) / 99 in a hundred, twice that with the mark `isStealItem` (the Thief's Bracer, MEDIUM); it must be above a number from 0 to 100. Which of three things: `MONSTER_STEAL_RATE_1` to `3` in the game's own numbers.
- **Tapir** (word `BAKU`): sleepers get the ability's 9,999 back, the merely hasted an eighth of their highest HP, all others nothing; and it takes a group of conditions away.
- `RAND_CONDITION`, `PAIR_SKILL`, `PAIR_SKILL_RAND` and `KICK` stand in the routine too, left over from the fourth game: no ability of FF6 names them. They were not run.

## FF6: the abilities with a word of their own

Class `Serial.FF6.Calc.UniqueUpdateParameterProvider`: the ability's `process_prog` picks the branch. Three steps, each a rule here: what the word does first (`FixedTarget`), its answer for each target (`HitCalc`, 17,870 bytes, with ten
routines beside it), what it leaves behind (`UpdateParameter`). HIGH: 9,300 cases for the answers (300 for each word), 6,000 for what is left, 2,100 for the first step, no difference; 88 to 90 % of the bytes ran. What the calculator of
spells and blows answers is given in these tests; it is the rules above. A stone target makes every answer "no effect", but a miss stays a miss.

| Word | Ability | What it does |
|---|---|---|
| `StealAttack` | Mug | a blow; if it does not miss, one try to steal. When the act aims by chance, one of the enemies within reach is drawn first |
| `GIL_THROW` | Gil Toss | costs L × 30 gil, or what is there; each target takes twice the cost shared by the targets, at least 1 (then as a spell of that strength). **Paid only if somebody is hit.** A monster pays from its own purse |
| `ff6_ability_sketch` | Sketch | works if a number from 0 to 100 is below (L + 20 − the target's L) × 5, twice that with the Beret; never on a vanished target, one that withstands it, or one without moves to copy. Then one of the monster's moves by weight; for Fight the user borrows the monster's weapon |
| `CHAKRA` | Chakra | the user's HP shared by the *others*; hurts the undead, nothing for the fallen and the user |
| `GOLEM` | Golem | sets up the golem with as many HP as **the one who calls it has now**; a new one takes the place of the old |
| `SM_RAGNAROK` | Ragnarok (the esper) | turns a monster into a thing: each monster has its chance in percent and four things, one of the four is drawn. The monster loses all its HP |
| `SM_RAGNAROK_ITEM` | Ragnarok (ability 241) | the same with the first or the third thing only |
| `ForceField` | Force Field | one more of the eight elements, drawn from those left, does nothing to anybody; after eight nothing more happens. A weakness that Barrier Change opened for that element is gone |
| `WALK_COUNT` | Traveler | the steps walked / 32; no limit in this routine |
| `FixedDamage` | 1000 Needles | 1,000, if the spell does not miss |
| `DISCHORD` | Dischord | halves the level (dropping the rest); not of a target that withstands KO |
| `FLARE_STAR` | Flare Star | **the level of each target** × 80 / number of targets, with elements, at most 9,999 |
| `DRAGON` | Dragon | drains HP (strength 49) and MP (strength 12): never more than the one has or the other can still hold; the other way round against the undead (not between monsters) |
| `GAST_SMOKE` | Crypt Dust | makes a zombie, only of somebody who is down or undead, and not of who withstands it |
| `BARRIERCHANGE` | Barrier Change | of the eight elements one, drawn, is weak, another heals, six do nothing |
| `USE_HAMON_TARGET_HEIST_PLAYER` | Rippler (ability 1257) | a member who is hasted, drawn, becomes the target of the real Rippler (159); if nobody is, nothing |
| `THROW_PLAYER` | Release | lets go of the member whom the user holds |
| `SM_ERASER` | four without a name | takes a target out of the fight: HP 0 and KO, always |
| `MOVE` | three without a name | moves the picture of the user sideways by `data_a` |
| `ATB_CHANGE` | 1375, without a name | sets the user's gauge to `data_a` percent (0 to 100) |
| `BATTLE_FORCE`, `…_ON_SAVE` | 736, 1414 | ends the fight |
| `CHADSWITCH` | 1107, 1108 | the user bears `NoSelectChad` from now on |
| `SET_VARIABLE_CALC`, `ADD_VARIABLE_CALC` | 38 and 91 | a monster keeps eight numbers for its script: number `data_b` becomes, or grows by, `data_c`; `…_TWO_DIMENTIONAL` (11) does it for `data_a` as well. `CRANE_…`, `VARGAS_…`, `IFRIT_SHIVA_…`: number 3 or 2 grows by one, number 4 becomes 0 |

Words of weapons and things work on top of an answer that stands already:

- **Assassin's Dagger, Ichigeki, Wing Edge, Viper Darts** (`ASSASIN_WEAPON`) and **Zantetsuken** (`SWORD_THAT_CUTS_IRON`): with Fight only, after a blow that did not miss, if a number from 0 to 100 is below 25. Then the condition goes the way of any other (the target may
  withstand it). An **undead target of the four gets all its HP back, each time, with no number drawn**.
- **Super Ball**: 1 to 32 hits of strength 256, each on a target drawn anew; who gets none is no target any more.

Beside this class (HIGH, 3,000 to 4,000 cases each):

- **Spells for levels** (`IsAppliedLevelCondition`): Lv. 5 Death, Lv. 4 Flare, Lv. 3 Confuse strike if the level can be divided by the number in the word; **Lv. ? Holy by the last digit of the party's gil** (0 strikes nobody).
- **What kills heals the undead** (`CheckOverrideUnnableFightToUndead`), but not Joker's Death, Roulette, Possess, Self-Destruct, Saber Soul, Star Prism, Raiden, one ability without a name (205), abilities of kind 3, the Chainsaw and thing 87 (which the table does not have);
  and Lv. 5 Death kills a member who is undead by the Lich Ring alone.
- **Tentacle** (`ALIVE_PLAYER_TO_USE_TAKOASHI`) is meant for one member by number (Terra 1, Sabin 6, Banon 15); if he is there and can fight, it goes to him.
- `STONE` is a word of the calculator (`GetMagicStatus`) and not read yet. `NOSELECT_REMOVE` and the weapon words `ADD_MAGIC` and `THIEFS_KNIFE` are named by no text of the program: only the tables have them (HIGH; how a sword casts its spell is open).

## FF1 to FF5: what a word does besides its answer

The same class in the older games (`Serial.FFn.Calc.UniqueUpdateParameterProvider`; [`tools/pr_rules_words.py`](../../tools/pr_rules_words.py)). HIGH, each beside the Steam program without a difference:

- **FF1, Dispel** (2,000 cases): every condition that gives the target anything but a weakness ends; of the elements the target keeps the weaknesses **it was born with**, all that protects goes, also what it was born with. Then the row 7
  of resistances to conditions counts instead of its own.
- **FF2, Dispel** (1,500 cases): reaches the elements of group 800 + level (1 to 8; cast on all, the count of blows − 1). Weaknesses stay **as they stand now**, all that protects goes, but a monster that is born to absorb an element keeps
  that. A condition with nothing left of what it gave goes as well.
- **FF2, Swap** (1,000 cases): the two change HP and MP; what is above one's own highest is lost. Esuna 16 works through two groups of the game's own functions (`data_a`, then `data_b`); not written out.
- **FF3**: a Dispel like FF1's stands in the class, but no ability of the table names it.
- **FF4** (1,500 cases): Regenerate and Full-Life (`ENEMY_ARISE`) raise a fallen monster with **all** its HP. Black Hole and Time Distortion take Sap, Float, Berserk, Blink, Haste, Shell, Protect, Reflect, Slow and Stop away: one of each, or all of those
  that may lie on somebody more than once.
- **FF5, the Magic Lamp** (1,500 cases): Bahamut, Leviathan, Odin, Syldra, Carbuncle, Catoblepas, Golem, Titan, Ifrit, Ramuh, Shiva, Remora, Sylph, then 19 times Chocobo, and from the 33rd time on always Egg Chop. The count is
  `ScenarioVariable[0]`, which the save keeps; two scripts put it back to 0 (`sc_e_0524`, where the lamp lies, and `sc_e_0313`), both with the line that the lamp has its power again. The program and the scripts agree.
- **FF5, whom an act meets** (3,000 cases): two monster spells (abilities 831 and 832, Blizzara by name) strike the front or the back row, or one member by chance if nobody stands there; Meteor and Cave-In draw one target for each hit; Flames of Rebirth goes
  to the first fallen member unless the first target is one; Atomos pulls at the fallen only.

## The numbers that go in

Rules: [`tools/pr_rules_numbers.py`](../../tools/pr_rules_numbers.py). HIGH, each beside the Steam program without a difference (FF1 4,000 cases, FF2 3,500, FF3 2,000, FF4 1,500, FF5 3,000, FF6 1,500; the frame 1,500 in each game). S, V, A, M, I, P: strength, vitality,
agility, magic, intelligence, spirit; L level, J level of the job; divisions round toward 0. "Worn" is the sum over the pieces worn.

### What a member brings

| | Attack | Blows | Chance to hit | Evasion, dodges | Defense and magic |
|---|---|---|---|---|---|
| **FF1** | S/2 + worn, 1 more for Monk, Master, Black Mage and Black Wizard. Bare hands: Monk S×0.5 + V×0.75, Master S×0.5 + V | accuracy/32 + 1, at most 8; Monk and Master with bare hands twice that, at most 16 | born + grown + A | born + grown + A − weight | Monk and Master with nothing on: body V×3/8 (Master V/2), head V/8, hands V/8. Critical in a hundred = L for their bare hands |
| **FF2** | two things held: S/4 for the good hand and S/8 for the other, also when one is a shield, + the weapons; one weapon alone S/2 in the good hand, else S/4, + worn; bare hands S/2 + 8 × level of the fist; shields alone half of that | level of the skill of the hand that counts | S + the weapon of that hand, not the sum | A − weight + level of the skill × evasion, each piece by its own skill; dodges and guards: points/100 + born + grown | magic defense (V + M)/2 |
| **FF3** | worn + (J − 1)/4 + S/4. Bare hands: Monk + (L − 1)×1.5 + 2, Black Belt (J + S)×1.5 | 1 + (skill − 1)/7 + J/14 + A/7 − weight/6; hammers and staves have a line of their own | worn + 80 + A/10 − (weight/6)/2, at most 95 | A/4 | defense V/2, magic evasion (I + P)/2 |
| **FF4** | S/4 + L/4 + worn. Monk always 2L + S/4 + 2; Ninja with two weapons L/2 + S/2 + worn; bow with arrows bow/2 + arrows + S/4, only one of the two S/4 + L/4 + 1 | 1 + S/8 + A/16 | the weapon's + L/4 (two weapons: half their sum; the bow's when there are arrows; 50 for bare hands) | 10 for each bare part; dodges A/8, and L/16 more with a shield | defense V/2, magic evasion (I + P)/8, guards A/32 + (I + P)/32 |
| **FF5** | what the weapons bring and nothing else (both hands added): level, strength and magic come in through [the formulas](#ff5-words-and-formulas). **Chicken Knife**: attack + times fled/2, at most half of `MAX_ATTACK` (127). **Brave Blade**: 150 − times fled, given back one for every five of a count of relief, never above 150 | – | – | – | the Bone Mail makes its wearer undead |
| **FF6** | born; with two empty hands 10 more, an imp 1. Weapons added apart | – | the weapon's of the hand that strikes | born | the armor's sum. Lich Ring: undead |

FF6's **imp**: every piece that is not an imp's counts 1 (if it is worth anything), and an imp's pieces (Impartisan; Tortoise Shield, Saucer, Reed Cloak) count 1 for everybody else. A Gau who rages strikes with the weapon that a list in the game's
own asset `MiscAssetDesc` gives that monster (read, not run: MEDIUM).

FF2's class of the same name stands under the fourth game's name (`Serial.FF4.Management.ParameterProvider`) in the makers' source; FF4 has its own.

### What the parts add up to

One frame for all six (`PlayerCharacterParameter::Confirmed…`, 20 to 24 numbers), with a few lines that differ. Limits from `game_constant_int`; a limit that a game does not name counts as 0.

1. **Strength, vitality, agility, magic**: born + grown + the job's part, kept within 0 and the limit; then what is lent in battle and what is worn, kept again. Intelligence, spirit and luck the same without the job's part. Magic stops at `MAX_ABILITY_ATTACK` the second time (FF5: at `MAX_MAGIC`).
2. **Highest HP and MP**: born + grown, kept within the limit; then lent + worn + what abilities bring, at most the limit.
3. **Attack**: what the member brings, kept within the limit; then lent + what the weapons bring besides; times what one weapon in two hands gives; kept again. FF5 has the same number once more without the last limit. **FF6 stops at the limit before the weapons are added, and no more after that**: its attack may pass 255.
4. **Rates** (chance to hit, evasion, magic evasion, critical): the member's, then lent + worn, kept within the limit. Asked as "so many in a hundred" the value is divided by its limit. The critical rate goes through that twice, so with FF3's limit of 30 a rate of 3 already counts as 30;
   no weapon of FF3 has one. Magic evasion does so too when asked in hundredths (FF1 and FF6: 208 of 255 gives 31, not 81), but battle asks for the plain number.
5. **Counts** (dodges, guards): only FF2 names a limit (16); without one they run free.
6. **FF5's abilities**: HP +10%, +20%, +30% (contents 328 to 330), MP +10%, +30% (331, 332) multiply one after the other, each rounded down (1,000 cases). **FF6's relics** for HP and MP do not add up, the best one counts (read: MEDIUM); the Hyper Wrist gives strength × 1.5 once, after everything worn.

## Who acts when

Rules: [`tools/pr_rules_turns.py`](../../tools/pr_rules_turns.py). HIGH, each beside the Steam program without a difference (300 to 1,500 cases for each rule in each game). FF1, FF2 and FF3 go by turns
(`BattleProgressTurn`), FF4, FF5 and FF6 by a gauge (`BattleProgressATB`); every program holds both.

### How a fight begins

One of six beginnings is drawn by weight (`BattlePopPlug`). The weights stand in `game_constant_int`, one row for a party whose **average level** is above that of the monsters (`HIGH_WALKING_…`), one for the rest (`LOW_WALKING_…`); `battle_pattern1` to `6` of the
formation switch each beginning on or off: 1 plain, 5 the party strikes first, 2 from behind, 6 the monsters strike first, 3 a pincer, 4 the party on both sides. If nothing is allowed the fight begins plainly. A second pair of rows (`…_DASH_…`) is read by nobody.

- **FF5**: a member who owns the ability First Strike makes that beginning three times as likely, Vigilance rules out one from behind. The routine looks through all abilities owned, not at those that are set.
- **FF6**: a member alone cannot stand on both sides (but for formation 470, the Goddess), one monster cannot be a pincer; the **Alarm Earring** rules out the attack from behind and the pincer, except in formations that a list names; the **Gale Hairpin** takes 13 from the plain weight and gives 13
  to the first strike, if the formation allows one.

### Running

Where the formation leaves it to chance (FF1 to FF4): 50 (FF3: 70) if the average level of the party is at least that of the monsters, else `GETAWAY_PROBABILITY_IS_LOW` (30, 20, 50, 20), and the member's `Fear` on top, at most 100; it works if a number from 0 to 100 is not above that, so 50 means
51 in 101. FF5 has a list of formations with their chance; for a formation that is not in it the first line of the list counts. FF6: not written out.

### The order of a turn (FF1, FF2, FF3)

1. Everybody who acts draws **agility + a number from 0 to 40**, at most 255; the highest goes first, equals in the order in which they were chosen. The same routine in all three games.
2. **FF3**: songs, Provoke (`Attract`) and the knight's Guard (kinds of ability 11, 304, 305) go before the rest.
3. Whoever **defends** goes before all.
4. **Not too many monsters in a row**: with 1 to 9 monsters that can act, at most 1, 2, 3, 4, 4, 5, 5, 6, 6 of their acts follow each other (`ENEMY_CONTINUOUS_ACT_TIMES_LIMIT_n`). **What is above that is lost, not put off.** After an ambush the count runs on into the next turn.

### The gauge (FF4, FF5, FF6)

At each picture the gauge grows by `time × 30 × ((agility − weight) / c + 1) × pace × speed / 100`; at 100 its owner may act. The answers agree to the last bit of a four-byte real.

| | c | Monsters | Speed of battle |
|---|---|---|---|
| **FF4** | 32 | as members | 100 + Haste 20 each, − Slow 10 each, kept within 50 and 200 |
| **FF5** | 64 | as members; bosses × 0.9 | Haste + 100, Slow − 50, within 50 and 200 |
| **FF6** | 21 | divided by 1.2; and everything × 100 / 550 | Haste + 50, Slow − 50, within 50 and 150 |

The pace is what the player sets: 0.5, 0.75, 1, 1.5 or 2.

- **At the start** each gauge draws a number (`ACCUMULATION_ATB_…`): in a plain beginning 25 to 50 for members and 15 to 30 for monsters (FF6: 50 to 80 for all), 100 for whoever strikes first, 0 to 25 for whoever is caught (FF6: 0). FF4 has a list of monsters with a start of their own; in **FF5 the Masamune** starts its bearer
  at 100.
- **Not too many monsters in a row** here too, by the same limits, counted since a member was last ready (or unable to act). An act above the limit is lost and that gauge starts from 0; in FF4 and FF5 a list of kinds and abilities is put off instead. FF6 gives more room to acts that go on by themselves.
- **Between choosing and doing** (`ability_wait`): FF4 and FF5 count the number down by twice the pace each second (read: MEDIUM). **FF6**: `wait × 20 / ((agility / 2 + 20) × 2 for Haste × 0.5 for Slow × pace)` seconds, counted down by the pace once more, so the player's setting works twice; Tools take the wait of the
  command's ability; a sword technique does not ask for agility; monsters wait only with Jump.

## How a member grows

Rules: [`tools/pr_rules_growth.py`](../../tools/pr_rules_growth.py), each game's `StatusUpProvider`. HIGH, each beside the Steam program without a difference (1,000 cases for each game with levels, 1,200 for FF2).
Five games raise levels from the table `growth_curve`; FF2 has no such row and counts what a member did.

### Levels (FF1, FF3 to FF6)

The table says three times how to read a row (`insert_type_1` for hit and magic points, `_2` for strength and its kind, `_3` for accuracy and magic evasion): 1 the number itself, 2 one between two numbers or one of several sets, 3 a formula. Which of them the games use is a claim of `verify.py`.

| Game | Hit points and magic points | Strength and its kind | Besides |
|---|---|---|---|
| FF1 | + vitality / 4 + 1; at a strong level (the row says 1, or else 1 in 7) + 20 to 24 more | + 1 where the row says 1, or else 1 in 7 | accuracy and magic evasion as the row says; the uses of spells are set to the row, but a Knight and a Ninja add them up to 4 at most |
| FF3 | + the old level + vitality + 0 to below half of vitality | set to the row of the job, not raised | the uses of spells are set to the row; what is left of them today is cut to the new most |
| FF4 | one between two numbers | up to level 70 the row; above it one of the sets that the row names is drawn (`parameter_set`) | |
| FF5 | worked out anew: row + row × vitality / 32, and row + row × magic / 32 | the row | |
| FF6 | the row; an esper worn adds 10, 30 or 50 hundredths of it | nothing; an esper worn adds 1 or 2 to one of them | espers stand in the program (`Serial.FF6.Management.MagicStoneData`), 20 of the 27 bring something |

**Chance is sown anew at each level**: `Random.InitState(seed × old level × number of the character + …)`. The seed is the thousandth of the second (0 to 999) in which the game works out what the fight brought (`BattleResultProvider`, all six). So one fight has at most 1,000 outcomes, and all that a member gains hangs on that moment (HIGH: the clock is a claim, the sowing is in the rules).

The level itself is the highest one of the table `exp_table` whose total is not above what the member has.

### Doing (FF2)

After a fight, for each member; the monsters' `rank` here is their average. Points of a skill make its level by the table `exp_table` (16 levels), for dodging and guarding each 100 points are one level.

| What | How |
|---|---|
| A weapon's skill | for each act that struck with a hand, one count for that hand's skill; if the counts − level + rank are above 0, points + that + 10, never past the next level |
| Shield | counts with every act of the hand beside it; two shields count for shield and for bare hands |
| Bare hands | beside a weapon a bare hand learns nothing; two bare hands, or one beside a shield, learn |
| A spell | uses − level + rank + 2, not below 0, never past the next level; used from the menu, 2 points. At the next level the spell's own row changes to the next one |
| Dodging | blows that met the member − level + rank − 3, not below 0, never past the next level, up to level 16; a member that the fight names (`ForcedAvoidanceCountUpCharacterId`) gets one point and nothing else |
| Guarding against magic | the same with spells, + 4 instead of − 3, and only if there was one |
| Hit points | if a number from 0 to 9 is at least highest hit points / damage taken: + vitality (at most 99), and vitality + 1. With the player's setting for it, each tenth fight without that luck brings the hit points alone |
| Magic points | the same with the magic points spent or lost, magic and magic + 1 |
| Strength, intelligence, spirit | + 1 if the blows, black spells, white spells of the fight are above a number from 0 to the value itself, at most 45, 25, 15 |
| Agility | + 1 if a quarter of the evasion is above a number from 0 to 255 |

Nothing goes down again: the losses of the NES game are not in the routine. An act whose result names no hand, which the calculator leaves out when whoever strikes has fallen, counts for swords ([below](#whom-an-act-reaches); MEDIUM, whether a fight comes to that was not looked at).
The player's boost settings multiply points and gains (`CheatSettingsClient`); the rules stand at 1.

## What a fight brings

Rules: [`tools/pr_rules_spoils.py`](../../tools/pr_rules_spoils.py) (2026-12-29). HIGH, each beside the Steam program without a difference (1,000 cases for each of the two rules in each game). `Last.Battle.BattleItemDropPlug`,
`BattleAddExpPlug`, `BattleResultProvider`.

**The fallen.** Every monster that fell (KO, or carried off by Banish and its like) is asked by itself, so a fight may leave several things.

- **A thing**: 0 to 99 must be below the monster's `drop_rate`; then one of its eight places is drawn by weights that the whole game shares (`MONSTER_DROP_RATE_1` to `_8`). An empty place leaves nothing. The same thing from several monsters becomes one line; money stands apart.
- **Experience**: the sum over the fallen. FF6 has five fights in which a monster that comes again and again counts only a few times (`monster_party_max_exp`, [the special cases](pr-special.md)).
- **Gil**: the sum, and what was stolen; nothing with the battle flag `NoGil`. FF3 and FF6 take off what was lost, FF5 keeps that sum apart; not below 0.
- **Ability points and magic points** belong to the formation (`get_ap`, `get_value` of `monster_party`), not to the monsters: who is made to flee takes none away (HIGH: the routine asks the formation alone).

| | Monsters' own chance | Weights of the eight places |
|---|---|---|
| FF1 | 0 to 8 in a hundred; 80 of them never | 100, and seven times 0 |
| FF2 | 100, four never | 20, 20, 20, 10, 10, 10, 5, 5 |
| FF3 | 1 to 10; one always, eight never | 20, 18, 16, 13, 10, 8, 6, 3 |
| FF4 | 6 for all but one | 43, 31, 19, 7 |
| FF5 | 100, 63 never | 7, 93 |
| FF6 | 100, 12 or 87; 218 never | 88, 12 |

**Who gets how much.** `BattleResultProvider.Genelate`:

- Experience is divided among those who are up, and the rest is dropped. Down is KO alone in FF2, FF4 and FF5; KO and Escape in FF1, FF3 and FF6, there also Ghost. In FF5 (if there is any) and FF3 each gets 1 at least.
- **FF4: those who are not in the party get the same share**; so does the routine of FF2, where experience is 0 for all. With the flag `OnlyExpGilbart` Edward alone gets it.
- FF5: the ability points go to the job of each who is up. FF6: the magic points also fill the gauge of Terra's other shape, up to its most.
- FF6: Growth Egg doubles the share of its wearer, one Cat-Ear Hood in the party doubles the gil. In the Colosseum nobody grows.
- **FF5 and FF6 look through the fallen too**, at no gain, for spells they have seen: a Blue Mage who is down still learns.

Read, not run (MEDIUM): with `NoExp` the gil is kept and the rest is not worked out; with `NoResultNoSave` nothing is.

## What a member learns

Rules: [`tools/pr_rules_learning.py`](../../tools/pr_rules_learning.py) (2026-12-29), the second half of each `StatusUpProvider`. HIGH, each beside the Steam program without a difference (1,500 cases a game). The rows are the table `learning`.

- **FF3, the level of a job**: every act counts 20 points, **99 make a level for each of the 22 jobs alike**, and one fight brings one level at most: five acts. Fleeing and changing the row do not count, a thing used does, and an ability that only begins another one (the eight calls of a summoner, Terrain, Boost) leaves the counting to that one.
- **FF3, the skill of the hands**: one point for an act that reached somebody (a blow or a spell chosen from the menu), or that is Defend, Jump, Throw, Terrain, Boost or a thing; 33 points a level, 33 a fight at most. **Both hands learn the same, whichever struck.** The program asks whether the answer names a hand, but every answer is of the kind that could.
- FF3, songs: a Bard gets Minuet, Elegy and Requiem at the job levels 10, 20 and 30, the only three rows of the table.
- **FF4**: 107 rows by level. Neither FF3 nor FF4 looks whether the spell is there already (the test compares objects, and a new one is never the old one): MEDIUM that a double can come about.
- **FF5, jobs**: the rows of the job between its level before the fight and after it. **Blue magic**: whoever has the ability Learn learns each spell of that kind that an enemy used on it without missing. Some spells of monsters stand for another number (`BlueMagicData`).
- **FF6, by level**: 60 rows for five jobs, at once whole (100 hundredths). **Espers**: rate × magic points of the fight. **Things worn**: nine of them, 1 or 5 × magic points, from a list in the program that agrees with the table; not for Gogo and Umaro. Who learns a first spell that way gets the command Magic.
- **FF6, dances**: a dance is learned by a fight on its ground (50 rows). **Lores**: the act is marked when Strago is there and no condition keeps him from seeing it; then the routine asks of each member whether it has ability 74. That is the number of *Learn* in FF5, and in FF6 it is Float. How Strago passes that test was not found out (open).
- FF1 has nothing of the kind, FF2 [learns by doing](#doing-ff2).

## The calculator between

Rules: [`tools/pr_rules_between.py`](../../tools/pr_rules_between.py), `CalcControllerProvider` of each game. HIGH, each beside the Steam program without a difference (2,800 cases for each game). A function of battle
(`function.type_id`, [pr-tables.md](pr-tables.md#the-functions-of-battle)) puts one of fourteen questions to the calculator; the calculator looks whether the act reaches its target at all, collects the numbers, asks the
routine that has the rule, and hands on what comes back. On the bench every number carries the name of its place, so the rule says for each argument which column it comes from.

| Question | Who asks (`Last.Battle.Function`) | Routine |
|---|---|---|
| fight | normal attack, attack of a fixed coefficient | `PhysicalExecution` |
| spell | magic (function 3; value 2 is the chance to hit to begin with, read by FF4 and FF6), absorption | `MagicExecution` |
| healing, fixed healing | healing (function 1): value 1 = 1 by the rule, 2 as much as the power says; value 3 is the rank, read by FF1 alone (Cure 1, Cura 2, Curaga 3) | `RecoveryExection`, or none |
| spell, healing of a base; healing by a number | functions 33, 32, 34 | the same routines with a base of the function's own, or none |
| condition, life | conditions; a life spell | `AddConditionExection`, or none |
| throw, steal, word | Throw, Steal, `process_prog` | `ThrowExecution`, `StealExecution`, `UniqueExection` (FF5: `MainExecution`) |

FF1 and FF2 answer throw and steal with a miss, FF1 also the questions of a base; **FF5 answers all but the word, a condition and a fixed answer with a miss: there every act is a word**.

### Whom an act reaches

- FF1: whoever has a condition with `attack_target` (KO, Petrify, Escape) is out of reach, but not for a word. The others ask for KO alone. **From FF2 on a blow asks whether the one who strikes has fallen, not the target**
  (FF3, FF4 and FF6 also for Throw, FF4 and FF6 for Steal); every other question asks for the target.
- FF1: Dia, Diara, Diaga and Diaja (element 9) hit the undead alone. FF2: the ability Garlic (740) likewise.
- FF6: spells of the ground miss whoever floats, spells for levels ask the level first, Meteor Strike looks into a list of monsters that are too heavy (`BattleExtraDesc`), Throw misses the Invisible.
- **A life spell on the undead** fells them, if they do not resist KO (hit type -1). FF2 asks the routine for conditions first, if an ability does it.

### Where the numbers come from

- An ability brings `standard_value`, `accuracy_rate`, `attribute_id`, `type_id`, `attack_count`, `ability_lv`; a thing has `standard_value`, `accuracy_rate` and `attribute_id`, the rest is 0.
- **FF2, the hand that does not lead**: chance = the weapon's `accuracy_rate` + strength (at most `MAX_ACCURACY_RATE_PERCENTAGE`), blows = the level of that weapon's skill. The leading hand takes what the member brings.
- FF2: a spell that lays a condition, or a word, on a target that absorbs its element becomes a spell that hurts, so it heals.
- FF4: the rows do not count if every weapon worn, arrows aside, has `back_flag`; a bow brings the arrows of the other hand along, and the other way round. FF6: `back_flag` of the weapon that strikes, a Tool, or a Blitz (type 602).
- FF6: the Prayer Beads of the target, Ultima Weapon and Valiant Knife in the hand that strikes, the Thief's Bracer for Steal are told by number. Meteor and the Tools do not lose strength over many targets. A spell that a weapon adds loses strength from the back row, as a blow does.
- FF6, **Stone**: eight times the power if both levels are the same.

### What it makes of the answer

- FF3: what the target absorbs becomes healing. FF6: on a target of stone everything but a miss is 0 (healing stays healing, the rest is hit type 3); damage of a fixed number (function 33) is 0 against the Memento Ring and the Safety Bit, but not
  Self-Destruct's; a blow that the hound Interceptor catches is 0; healing by the runic blade gives what the blade took.
- A condition needs no luck where the thing or spell is of `system_id` 2 (FF1, FF3) or the condition of `system_type` 2 (FF4, FF6); FF6: magic (`chanting.for_ai_type_id` 2) always reaches the Invisible.
- FF5, words: Drain and Vampire give what they took (hit type 8, nothing on oneself), Osmose likewise for MP (9); Whisperwind gives a quarter to each member who can be healed; Speed sets the pace of the gauge to a half; the
  breaths give the user the damage back if the target absorbs one of the user's elements; Paraclete raises the fallen, unless they wear the Bone Mail; `SET_HP`, `HEAL_ALL`, `DEATH_CLOW`, `TAIL_SCREW`, `FUSION`, `HUG`, `MAGIC_HAMMER` may pass the
  limit of damage. A condition that is there already is only laid again through a line of type 4 in `erase_condition_group`.

### Oddities of the programs

- FF2: healing of a base hands over base and rank the wrong way round; no ability or thing of the game asks for it (function 32).
- FF2: whether Minwu casts (`isAttackMinwu`, a rule of its own for Ultima) is read from a field that nothing fills, so it is never so.
- FF3: a thing used as a spell hands over its own number (`item.id`) where the kind of ability belongs.
- FF4: the flag for Yang's bangles asks for content 1, which is Gil: never so. An act with a word done with a thing in hand hands over no word.

### From names to numbers

[`tools/pr_calc.py`](../../tools/pr_calc.py) puts the pieces together: a character with a level, a job and what he wears, a monster, a spell, all by name, and out come the damage from least to most, how often it strikes
and what it lays. The numbers come from the tables of your own game, the rules from this page; no emulator is needed.

    python3 -B tools/pr_calc.py GAME_FOLDER --who Bartz --level 20 --job Knight --right Broadsword --left "Iron Shield" --foe Goblin --spell Fire
    python3 -B tools/pr_calc.py GAME_FOLDER --people | --foes | --weapons | --armor | --spells          # what can be named

- **What a piece gives** (HIGH, asked of all six programs: `pr_rules_numbers.gives`): `OwnedCharacterData::UpdateEquipParameter` adds up every piece, a shield like any other. Attack, accuracy and critical rate count on
  weapons only, defense, magic defense and magic evasion on armor only; weight, evasion, hindrance and the six gifts on both.
- **So a shield in FF5 is tried twice**: once in the target's evasion, once for the hands by themselves (step 4 of the action). An Iron Shield (20) lets 64 of 100 blows through, not 80. HIGH for both sums, each by itself; the
  fight as a whole was not run.
- **Elements and kinds of foe** (HIGH, the columns that the routines ask for): the striker's own come from `weak_attribute` and `effective_species` of the weapons. The weapon in the blow is looked up by `weak_attribute` in FF1,
  FF3 and FF4, by `attribute_id` in FF2, by `attribute_group_id` in FF5 and FF6 (FF3 has both).
- **FF5's lines** are read out of the program without running it (`pr_rules_ff5.lines`); the weapon's word and three numbers stand in the game's `battle_extra_data.json`.
- **The level** is reckoned from the character's own start by the rule of levels, with the mean where chance is in it. FF2 has none: there the skill counts.
- Not reckoned: who leads the party, relics and abilities that change a blow, FF2 to FF4 and FF6 weapons and spells with a word of their own, what an FF5 word does besides its damage.

Not written out: who leads (`IsLeader`: FF4 to FF6, the member in the middle of the party, the first monster), several conditions at once (`GetAddConditionStatus` with a list: each is asked by itself, one that hits is enough).

## Traps

- **A long routine lies in pieces** in the program's table of functions (`.pdata`): a piece that says "see the one before" belongs to it.
  Taken as functions of their own, the pieces made a routine end early and the run leave it at the seam.
- **Several names share one body** (the linker folds equal code): an empty constructor answers to the name of an XML parser, a getter of a
  condition to that of an ability. A name alone must not decide what a call is; the class of the object it is put to does.
- **A routine that returns several parts** (`ValueTuple`) takes the place to write them as its first argument, before `this`.
- **Rows of tables are not plain objects**: a getter of `Master.Condition` reads a list of columns by a static index. So rows are answered
  by name, not laid out.
- **A pair of a number and an object is too wide for a register**: a routine that hands one over writes it where its first argument points, and a
  test on such pairs gets an address. The lists of rows (`MasterManager::GetList`) are of this kind.
- **An array is not a list**: what `ToArray` gives is read by the code itself, length at 0x18 and items from 0x20, with no call to stop.
- **"Is it an enemy?" is asked of the class in line** (depth and parents), with no call to stop: a class of ours needs both or the routine
  takes the object for something else without a word.
- **An array of numbers that the routine makes itself** (two numbers of spells to look for) is filled without a call, so a list of ours
  that only remembers what it was told stays empty: such arrays are read from memory when asked. Until then the test said that the
  flags of a monster change nothing.
- **The C library has no names**: the power of two reals is told by the first bytes of its code (their CRC-32) and runs as it is.
- **The makers' notes are a guide, not the rule.** Three times so far the line in the log says one thing and the code does another: a
  number "below" that also counts when equal, a throw that is set against 0, a kick that multiplies less than the note says.
- **How much a lookup writes.** `TryGetValue` puts a number of four bytes where it is told; an answer of eight wiped the attacker's strength
  beside it, and a rule without strength agreed on 800 cases.
- **A list's count is read from memory without a call**, so a list that grows has to be written back each time. Before that was so, the rule of
  FF1's attack agreed with the program and was wrong: bench and rule shared the mistake. After a change of the bench every game is run again.
- **A register may still hold the method of an earlier call**: which list method a nameless routine is, counts only if it stands at the place
  that the method's own number of arguments gives.
- **The empty text is a thing of the class of texts**, picked up without a call; so is each letter of a word that the routine hashes.
- **A walk behind an interface**: `foreach` over a list that is only known as `IEnumerable` asks the runtime for the object that walks and then, at every step, for
  the routine behind each question; bench and walk are ours there (`World._walk`).
- **"Is it one of these?" asked by a call** answered yes for everything, so a monster passed for a member and its species did not count. It looks at the line of
  parents now (`World._is`); all older rules were run again and held.
- **A list of words is compared letter by letter**, a list of numbers by value: until the bench knew that, no word was ever "in the list".
- **A yes or no that may be missing takes two bytes, a number that may be missing eight** (`Nullable`). Written as eight, "yes" read as "missing": the Bone Mail had no effect, and one case in 12,000 showed it.
- **A thing worn has three numbers**: of the thing, of its content and of the content's own row; an effect asked the third while the world set the first two.
- **An array written out in the source** is a copy of a block in the metadata (`InitializeArray`): `Program.block` reads it.
- **A question put to an interface of the game** (`ICalcControllerProvider`) goes by the number of the question in its list; `World._walk` finds the name, and a rule answers it.
- **The same question in two shapes**: FF6's program asks an interface through a helper that hands over number, interface and object and wants the answer itself; the other games ask for the routine and call it. Taken for the wrong one, a list looked empty and no element counted.
- **A list of numbers in the source may be of two kinds**: content numbers and weapon numbers overlap, so a wrong list looks right (the Blood Sword above).
- **A number taken out of its box** lies 16 bytes further on; handed back as it was, the kind of hit became the address of a class.
- **A call after which nothing follows** (`int3`) is the routine giving up by an error of its own; mostly it met nothing where it needed an
  object, which means the world lacks something.
- **A row of a condition has two numbers**, its own and that of its kind (Haste: row 21, kind 15). A target's resistances go by the row, its conditions by the kind. As long as the bench gave both the same number it could not tell; now they differ.
- **Equal values hide a rule**: "above" and "at least" differ only when two averages are equal, which one case in 1,000 showed (running succeeds more often at equal levels; an ambush does not count equal levels as above).
- **A limit that a game does not name** is 0, and the routines treat that in two ways: counts take 0 as "no limit", rates as a limit of 0.
- **An answer that stands already**: words of weapons work on the answers of the blow, so those lie in the list before the routine starts.

## Open

- FF6: which member passes the test for lores (ability 74, there Float); Gau's rages come from a script (`LearningRampageAbility`), not from the end of the fight.
- FF2: in `AdditionalAttack`, a piece of 330 bytes about poison, venom and the target's armour did not run, and what the attacker's small
  or toad test there is for is unknown. `isDomination` of the attack only reaches `GetAttackPoint`. `fixType`, `rank`: no effect found.
- Not checked: the rules on the owner's PC (the tests ran in the cloud on copies of the Steam programs); the Android programs (ARM) were
  not run; no number was compared one for one with the NES or WonderSwan games.
