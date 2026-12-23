# Usage statistics from spell lists

The goal is to be able to say "these spells are on 80% of lists, and that one is on none", using lists made in third-party generators.

The API that receives lists is `SpellList` on the ORK3 branch `feature/spell-list-api`, with `docs/api/spell-lists.md` for app developers. **It has not been
accepted by the ORK team.** Reporting is optional for apps. There is no page or call that shows the results yet, only the query below.

## How it works

* **Reading the API is not enough.** The ORK counts API calls (`ork_api_tally`), but looking a spell up says nothing about taking it. The generator has to send
  the finished list.
* **An app gets something back:** a rules check, so its developer does not have to write one.
* **One format** for every app: [`spell-list.schema.json`](../../data/schema/v1/spell-list.schema.json), with [examples](../../data/examples/). Picks are
  named by [Amtgard ID](../../data/README.md#amtgard-ids) and level. An app that does not have the IDs yet can send names; the ORK stores the ID.
* **Nothing about the player is stored,** the same rule as `ork_api_tally`.
* **Whole lists are stored, not totals.** Totals cannot answer "what do people take with it?" later.
* **Only legal lists are stored,** which keeps out broken apps and most junk. `scripts/list_check.py` compares the ORK's check with
  [`scripts/character.py`](../../scripts/character.py) on random lists.

## What other tools save

The format was compared with four public list builders in December 2026, by reading their code. mORK's own code is not public, so it is not included.

| Tool | A list has | A spell is |
|---|---|---|
| [Swiftgard](https://github.com/Hopper2021/amtgard-sappy-spellbook) | version (`V8.08`), name, class, level, Look The Part, spells by level | own number, `purchased`, `experienced`; martial picks are `chosen` in a copy of the class table |
| [Metagard](https://github.com/ZacharyLHarvey/Metagard) | name, class, level, Look The Part, notes | own number, level, `purchased`, `experienced`, `chosen` |
| [Amtrec](https://github.com/cwhite56/Amtrec) | title, class, Look The Part, two Experienced spells, Archetypes | position in a fixed list |
| [Sappy Spellbook](https://github.com/Mythronn/mythronn.github.io) | title, level, Look The Part, two Experienced spells | position in the class's list |

All of them have the class, Look The Part, a count for each spell and what Experienced is used on. Numbers and positions mean something only inside one app, and positions
change when a spell is added. That is why every ability now has one Amtgard ID for all apps. Only Swiftgard records the rulebook version, which statistics need.

## Making the percentages mean something

* **Count only lists that could have taken it.** A 6th level Wizard spell should be measured against 6th level Wizards. Measured against
  every list, all high level spells look unpopular.
* **Start from the rulebook, not from the reports.** A spell nobody takes has no report rows, so it only shows up if the query starts from `ork_rop_class_ability`.
* **Show the number of lists.** "0%" of 9 lists is not a reason to cut a spell.
* **Look at each app separately too.** One popular generator's defaults or sample lists could decide the result.
* **Compute percentages within an edition,** because costs and rules change. `ability_id` links the same ability across editions, so you can see whether
  a rules change made more people take it.

The core report, for one edition. It covers purchases, martial picks and Look The Part picks:

```sql
SELECT c.name AS class, a.ability_id, a.name AS ability, r.source, r.level, r.cost,
       COUNT(l.list_report_id) AS lists_that_could, COUNT(p.ability_id) AS lists_with_it,
       ROUND(100 * COUNT(p.ability_id) / NULLIF(COUNT(l.list_report_id), 0), 1) AS percent
FROM ork_rop_edition e
JOIN ork_rop_class c ON c.edition_id = e.edition_id
JOIN ork_rop_class_ability r ON r.rop_class_id = c.rop_class_id
     AND (r.source = 'purchase' OR r.class_choice_id IS NOT NULL OR (r.source = 'look_the_part' AND c.ltp_choose IS NOT NULL))
JOIN ork_rop_ability a ON a.rop_ability_id = r.rop_ability_id
LEFT JOIN ork_rop_list_report l ON l.edition = e.version AND l.class_slug = c.slug AND l.level >= r.level
     AND (r.source <> 'look_the_part' OR l.look_the_part = 1)
LEFT JOIN ork_rop_list_report_row p ON p.list_report_id = l.list_report_id AND p.ability_id = a.ability_id
     AND p.level = IF(r.source = 'look_the_part', 0, r.level)
WHERE e.version = '8.08'
GROUP BY r.class_ability_id, c.name, a.ability_id, a.name, r.source, r.level, r.cost
ORDER BY percent, lists_that_could DESC;
```

To compare editions, use `WHERE a.ability_id = 62` in place of the edition, and add `e.version` to `SELECT` and `GROUP BY`.

An Archetype can forbid a spell. Those lists still count as lists that could have taken it.

## What it will not tell us

A saved list is not a played list, and people who use generators are not all players. A spell nobody takes may be too weak, too expensive, or
simply next to a better one at the same level. The numbers say where to look, not what to cut.

## To decide

Who sees the results: everyone, or only the people who work on the rules?
