# Developer data set

Class and ability data from the Amtgard Rules of Play as JSON, one folder per rulebook edition. It has what a spell list or class
builder needs: who gets what, at what level, at what cost and how often, and what Archetypes and Experienced change.

| Path | What it is |
| --- | --- |
| [`ability-ids.json`](ability-ids.json) | The permanent Amtgard ID of every ability, spell, Trait and Archetype, for all editions |
| [`8.08/classes.json`](8.08/classes.json) | The 12 playable classes: equipment, garb, Look The Part, abilities by level, choices, spell lists, magic point rules, credits per level |
| [`8.08/abilities.json`](8.08/abilities.json) | All 183 abilities: type, School, range, incantation, materials and rule text |
| [`8.08/modifiers.json`](8.08/modifiers.json) | What each of the 28 Archetypes, and Experienced, changes: abilities, frequencies, costs, purchase bans and equipment |
| [`schema/v1/`](schema/v1/) | JSON Schema (2020-12) for each file. Every field is described there |
| [`examples/`](examples/) | A player's list in the [standard spell list format](schema/v1/spell-list.schema.json), for moving lists between apps and sending them to the ORK |

> **Permission:** the rules and this data belong to Amtgard International. Publishing them here does not license them for use in other
> projects. See [`LICENSE`](../LICENSE).

## Amtgard IDs

**Every ability has one permanent number, `ability_id`. Use it as the key in your app, your saved lists and anything you exchange.** Fireball is 62.

* **It never changes and is never used for anything else,** also when an ability is renamed, moved to another level, reworded or dropped.
* **The number says which ability; the edition says which rules.** If Fireball works differently in V9, it is still 62: `8.08/abilities.json` keeps the
  V8.08 rules and the V9 folder has the new ones. Save the edition with every list.
* To name one line of a class, use the class, the level (or `ltp`) and the `ability_id`. Martial classes can have an ability at two levels.
* The text ids (`fireball`, `wizard/4/fireball`) are for reading. They follow the name, so they can change in a new edition.
* The numbers mean nothing by themselves. The first 183 are in alphabetical order; new abilities get the next free number.

**The numbers are proposed.** They become official when Amtgard International adopts them. Until then they are kept to the same rule.

## How it fits together

* `ability_id` on a class row or change is the ability's Amtgard ID; `ability` is the `id` of the same entry in `abilities.json`.
* **Martial classes** have `grants`, one row per printed line. Scout has `scout/2/heal` and `scout/5/heal`: both apply, so a 5th level
  Scout has two uses. A row with a `choice` is only gained if picked; `choices` says how many to take.
* **Magic Users** have `purchases` with a `cost` and `max`. `max: null` means no limit.
* `frequency: null` means always on (Traits and Archetypes). `carry` is how many balls or arrows may be brought to the field, not a number of uses.
* Use the `range` on the class row. The one in `abilities.json` is as printed and may cover several classes.

## Checking a Magic User list

A player of level *N* has 5 points from each level 1 to *N*, plus 1 at level *N* with Look The Part. Points may be spent at their own
level or lower. So a list is affordable when, for every level *L*, the total cost of purchases at level *L* and above is no more than
the points from level *L* and above.

## Applying Archetypes and Experienced

Each entry in `modifiers.json` has a list of `changes`. For most, find the listed `rows` the player has and apply the operation:

| `op` | What to do |
| --- | --- |
| `lose` | Remove the rows |
| `gain` | Add `grant` |
| `look_the_part` | If the player has Look The Part, its ability becomes `grant` |
| `replace` | Turn the rows into the ability in `with`, keeping their frequency |
| `set` | Overwrite the fields in `values`. `charge` alone keeps the uses |
| `multiply` | Multiply `uses` (and `carry.count`) or `cost` |
| `forbid_purchase` | The rows may not be bought |
| `equipment` | Change armor, shield or weapons. A forbidden weapon overrides `all-melee` |

1. Take modifiers by `order`, and `changes` in the order listed.
2. A change with `pick_rows` affects only the purchase the player names. That is Experienced: one Verbal each time it is bought.
3. For martial classes, then apply `chargeable_spreads`: if one copy of an ability can be Charged, so can the others.
4. Check magic points last, with the changed costs.
5. `frequency.text` is as printed. Rewrite it from the other fields after changing them.

`play_rules` is rule text that matters on the field but does not change the list, such as Combat Caster not needing an empty hand. Show
it to the player.

[`scripts/character.py`](../scripts/character.py) is a working example that uses only these files. It reports whether a build is legal and
prints the final list.

## Not covered yet

* What buying an Equipment trait allows (one more Short weapon, a Small shield ...) is only in its rule text.
* Peasant, Color and Monster, magic items, and weapon and armor construction rules.

## Decisions made where the book is unclear

* The book contradicts itself on two Scout abilities. The class page is used, and both are listed in `source_conflicts`: Evolution
  (class page 1st, ability header 4th) and Pinning Arrow (class page 4th, ability header 5th).
* `all-melee` is left as printed instead of being expanded into weapon types.
* `unclear` in `modifiers.json` gives each Archetype wording that can be read more than one way, and the reading used: Battlemage, Experienced,
  Infernal, Sniper and Warlock.
* Nothing in the book limits a Magic User to one Archetype, so buying two is allowed if the points allow it. The result is the same in either order.
* `open_questions` and `unclear` are reviewer notes, not official rulings.

## Versions

The folder is the rulebook edition. `schema_version` is the shape of the data: a new field raises the minor number, a removed or changed
field raises the major number and gets a new `schema/v2/` folder. `ability_id` is the same in every
edition; the text ids are stable within one.

For a new edition, in [`ability-ids.json`](ability-ids.json):

| What happened to the ability | What to do |
| --- | --- |
| Its rules, level or cost changed | Nothing. The new edition's files hold the new rules |
| It was renamed | Change `slug` and `name`, and add the old slug to `former_slugs` |
| It is new | Add it at the end with the next number and `added` |
| It was dropped | Set `retired` to the edition. Never delete it. If it returns, clear `retired` |
| It was replaced by something that is really another ability | Retire the old one and add the new one |

Whether a changed ability is still the same one is for the rules team to decide. The build stops if an ability has no number, and `data_check.py` fails if
a number was changed, reused or removed. Keep the older edition's folder.

## Rebuilding

```bash
python3 scripts/build_data.py       # rebuild from rules/ and metadata/source/
python3 scripts/data_check.py       # Amtgard IDs, schemas, references, every class row and modifier compared with the rule text (pip install jsonschema)
python3 scripts/character_test.py   # characters worked out by hand, including the book's own examples
python3 scripts/build_sql.py        # the same data as database tables, see ../database/ork3/
python3 scripts/check_all.py        # every check in the repository; GitHub runs it on each push
```

The Archetype and Experienced changes are written by hand in [`metadata/source/modifiers.json`](../metadata/source/modifiers.json), in the
book's notation, each citing its rule sentences. Update that file when their text changes; the check fails if a sentence is unused or a quote no longer matches.

Do not edit the files in `8.08/` by hand.
