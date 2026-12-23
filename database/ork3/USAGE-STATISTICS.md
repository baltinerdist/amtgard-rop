# Usage statistics from spell lists

A design, not built yet. The goal is to be able to say "these spells are on 80% of lists, and that one is on none", using lists made in
third-party generators.

## Reading the API is not enough

The ORK already counts API calls per app and method (`ork_api_tally`), but looking a spell up says nothing about taking it, and a good
generator downloads everything once and keeps it. **The generator has to send the finished list back.**

The read API already provides what that needs: each line has a `Row` such as `wizard/4/fireball`, stable within an edition. A report is just the edition, the
class, the level, Look The Part, and the rows with how many were bought. Archetypes and martial picks are rows too, so they are counted the same way.

## Proposed call: `SpellList/SubmitList`

A separate class, so that `RulesOfPlay` stays read-only.

| Field | |
|---|---|
| `Edition`, `Class`, `Level`, `LookThePart` | What the list is for |
| `Rows` | `{"wizard/4/fireball": 2, "wizard/1/experienced": 1}` |
| `Experienced` | Rows that Experienced was used on |
| `ListKey` | A random id the app makes for each list. Sending the same key again replaces the earlier report |

It answers with whether the list is legal, what is wrong with it, and the points spent. **That is the reason for an app to call it:** its developer gets a rules check
without having to write one, and we get the list. The logic already exists in [`scripts/character.py`](../../scripts/character.py) and would be ported to PHP.

Apps send a list when the player **saves, prints or shares** it, not on every change. Otherwise half-finished lists would outnumber real ones.

## What is stored

```
ork_rop_list_report       list_report_id, edition_id, client, list_key, rop_class_id, level, look_the_part, reported_on (date)
                          unique (client, list_key)
ork_rop_list_report_row   list_report_id, row_slug, times_bought, times_experienced
```

* **Nothing about the player:** no `mundane_id`, token or IP address, the same rule as `ork_api_tally`. The random key cannot be traced to a person by the ORK.
* **Whole lists, not just totals.** Totals cannot answer "what do people take with it?" or "how many have neither?" later.
* **`row_slug` is text on purpose.** Reloading the rules deletes lines that errata removed. A foreign key would either block that or delete the history.
* **Only legal lists are stored.** This keeps out broken apps and most junk.

## Making the percentages mean something

* **Count only lists that could have taken it.** A 6th level Wizard spell should be measured against 6th level Wizards. Measured against
  every list, all high level spells look unpopular.
* **Start from the rulebook, not from the reports.** A spell nobody takes has no report rows, so it only shows up if the query starts from `ork_rop_class_ability`.
* **Show the number of lists.** "0%" of 9 lists is not a reason to cut a spell.
* **Look at each app separately too.** One popular generator's defaults or sample lists could decide the result.
* **Compare within an edition.** Costs change between editions. The slug links the same spell across them.

The core report, for one edition:

```sql
SELECT c.name AS class, a.name AS ability, r.level, r.cost,
       COUNT(l.list_report_id) AS lists_that_could, COUNT(p.row_slug) AS lists_with_it,
       ROUND(100 * COUNT(p.row_slug) / NULLIF(COUNT(l.list_report_id), 0), 1) AS percent
FROM ork_rop_edition e
JOIN ork_rop_class c ON c.edition_id = e.edition_id
JOIN ork_rop_class_ability r ON r.rop_class_id = c.rop_class_id AND r.source = 'purchase'
JOIN ork_rop_ability a ON a.ability_id = r.ability_id
LEFT JOIN ork_rop_list_report l ON l.rop_class_id = c.rop_class_id AND l.level >= r.level
LEFT JOIN ork_rop_list_report_row p ON p.list_report_id = l.list_report_id AND p.row_slug = r.slug
WHERE e.version = '8.08'
GROUP BY r.class_ability_id, c.name, a.name, r.level, r.cost
ORDER BY percent, lists_that_could DESC;
```

## What it will not tell us

A saved list is not a played list, and people who use generators are not all players. A spell nobody takes may be too weak, too expensive, or
simply next to a better one at the same level. The numbers say where to look, not what to cut.

## To decide

1. Is reporting **required** for third-party apps, or requested? If required, it belongs in the terms that come with an `X-Ork-Key`.
2. What do apps tell players? Suggested: "Saved lists are shared anonymously with Amtgard to help balance the rules."
3. Who sees the results: everyone, or only the people who work on the rules?
