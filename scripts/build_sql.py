#!/usr/bin/env python3
"""Build database/ork3/rules-of-play-<edition>-data.sql from data/<edition>/*.json, for the tables in rules-of-play-schema.sql.

  build_sql.py            write the file
  build_sql.py --check    fail if the committed file differs from what the data produces

The file can be loaded any number of times. Editions, classes, abilities, choices and class rows are matched (abilities by
their Amtgard ID, the rest by slug) and keep their row ids; rows no longer in the data are deleted; modifier tables are refilled. Test it with scripts/db_check.py.
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import character as X

OUT = os.path.join(X.ROOT, "database", "ork3")
SCHEMA = os.path.join(OUT, "rules-of-play-schema.sql")


class Sql(str):
    """An expression to write as it is."""


def lit(v):
    if v is None:
        return "NULL"
    if isinstance(v, Sql):
        return str(v)
    if isinstance(v, bool):
        return str(int(v))
    if isinstance(v, int):
        return str(v)
    if isinstance(v, (list, dict)):
        v = json.dumps(v, ensure_ascii=False)
    return "'" + v.replace("\\", "\\\\").replace("'", "''").replace("\n", "\\n") + "'"


def find(column, table, **where):
    return Sql(f"(SELECT {column} FROM {table} WHERE " + " AND ".join(f"{k} = {lit(v)}" for k, v in where.items()) + ")")


EDITION = Sql("@rop_edition_id")


def cls(slug):
    return find("rop_class_id", "ork_rop_class", edition_id=EDITION, slug=slug)


def ability(slug):
    return find("rop_ability_id", "ork_rop_ability", edition_id=EDITION, slug=slug)


def class_row(slug):
    return find("class_ability_id", "ork_rop_class_ability", rop_class_id=cls(slug.split("/")[0]), slug=slug)


def insert(table, rows, key=()):
    """One INSERT. With key (the unique columns), rows that exist are updated and keep their id."""
    cols = list(rows[0])
    if any(list(r) != cols for r in rows):
        raise ValueError(f"{table}: rows with different columns")
    s = f"INSERT INTO {table}\n  ({', '.join(cols)})\nVALUES\n" + ",\n".join("  (" + ", ".join(lit(r[c]) for c in cols) + ")" for r in rows)
    if key:
        s += "\nON DUPLICATE KEY UPDATE\n  " + ",\n  ".join(f"{c} = VALUES({c})" for c in cols if c not in key)
    return s + ";\n"


def delete_missing(table, scope, slugs):
    return f"DELETE FROM {table}\nWHERE {scope}\n  AND slug NOT IN (\n    " + ",\n    ".join(lit(s) for s in slugs) + "\n  );\n"


def class_record(i, c):
    q, e, l = c["requirement"] or {}, c["equipment"], c["look_the_part"]
    return dict(edition_id=EDITION, class_id=find("class_id", "ork_class", name=c["name"]), sort_order=i, slug=c["id"], name=c["name"], kind=c["kind"],
                description=c["description"], examples=c["examples"], garb_text=c["garb"]["text"], sash_color=c["garb"]["sash_color"],
                requirement_text=q.get("text"), requirement_min_level=q.get("min_level_in_any_class"),
                armor_max_points=e["armor_max_points"], shield_max_size=e["shield_max_size"],
                ltp_text=l["text"], ltp_magic_points=l["magic_points"], ltp_choose=l["choose"],
                printed_pages=c["printed_pages"], source_file=c["source_file"])


def ability_record(a):
    inc, mat = a["incantation"] or {}, a["materials"] or {}
    return dict(edition_id=EDITION, ability_id=a["ability_id"], slug=a["id"], name=a["name"], kind=a["kind"], type=a["type"], school=a["school"], range_text=a["range"],
                incantation_text=inc.get("text"), incantation_repeat=inc.get("repetitions"), incantation_raw=inc.get("raw"),
                material_text=mat.get("text"), material_kind=mat.get("kind"), material_colors=mat.get("colors"),
                effect=a["effect"], limitations=a["limitations"], note=a["note"], printed_page=a["printed_page"], source_file=a["source_file"])


def class_ability_record(c, source, i, r):
    f, choice = r["frequency"] or {}, r.get("choice")
    carry, meta = f.get("carry") or {}, r.get("meta_magic", [])
    return dict(rop_class_id=cls(c["id"]), rop_ability_id=ability(r["ability"]),
                class_choice_id=find("class_choice_id", "ork_rop_class_choice", rop_class_id=cls(c["id"]), slug=choice) if choice else None,
                slug=r["id"], source=source, sort_order=i, level=r["level"], cost=r.get("cost"), max_purchases=r.get("max"), category=r["category"],
                freq_text=f.get("text"), freq_per=f.get("per"), freq_uses=f.get("uses"), freq_charge=f.get("charge"),
                carry_count=carry.get("count"), carry_unit=carry.get("unit"), range_text=r["range"],
                is_ambulant="ambulant" in meta, is_swift="swift" in meta)


def modifier_sql(m):
    out = [f"\n-- {m['ability']}\n", insert("ork_rop_modifier", [dict(rop_ability_id=ability(m["ability"]), apply_order=m["order"])]),
           "SET @rop_modifier_id = LAST_INSERT_ID();\n"]
    mid = Sql("@rop_modifier_id")
    out.append(insert("ork_rop_modifier_class", [dict(modifier_id=mid, rop_class_id=cls(c)) for c in m["classes"]]))
    for i, ch in enumerate(m["changes"], 1):
        given = ch.get("grant") or ch.get("with")
        settings = {k: v for k, v in ch.items() if k not in ("op", "text", "option_group", "pick_rows", "rows")}
        out.append(insert("ork_rop_modifier_effect", [dict(
            modifier_id=mid, sort_order=i, op=ch["op"], rule_text=ch["text"], rop_ability_id=ability(given["ability"]) if given else None,
            option_group=ch.get("option_group"), pick_rows=ch.get("pick_rows"), settings=settings)]))
        if ch.get("rows"):
            out.append("SET @rop_effect_id = LAST_INSERT_ID();\n")
            out.append(insert("ork_rop_modifier_effect_row", [dict(modifier_effect_id=Sql("@rop_effect_id"), class_ability_id=class_row(r)) for r in ch["rows"]]))
    notes = [dict(modifier_id=mid, sort_order=i, type=t, body=b) for t, k in (("play_rule", "play_rules"), ("unclear", "unclear"))
             for i, b in enumerate(m[k], 1)]
    return "".join(out + ([insert("ork_rop_modifier_note", notes)] if notes else []))


def build(data):
    head, classes, abilities, mods = data["classes"], data["classes"]["classes"], data["abilities"]["abilities"], data["modifiers"]
    ed, mp = head["edition"], head["magic_points"]
    rows = [class_ability_record(c, source, i, r) for c in classes
            for source, rs in (("class", c["grants"]), ("look_the_part", c["look_the_part"]["grants"]), ("purchase", c["purchases"]))
            for i, r in enumerate(rs, 1)]
    choices = [dict(rop_class_id=cls(c["id"]), slug=x["id"], sort_order=i, level=x["level"], choose_count=x["choose"], is_optional=x["optional"])
               for c in classes for i, x in enumerate(c["choices"], 1)]
    in_edition = "edition_id = @rop_edition_id"
    of_class = "rop_class_id IN (SELECT rop_class_id FROM ork_rop_class WHERE edition_id = @rop_edition_id)"
    parts = [f"""-- ============================================================================
-- Rules of Play {ed['name']}: reference data for the ork_rop_* tables.
--
-- GENERATED by scripts/build_sql.py in the amtgard-rop repository. Do not edit.
-- {head['copyright']}
--
-- Requires rules-of-play-schema.sql and ork_class. Re-runnable: rows that exist
-- are updated and keep their row ids, and rows no longer in the rules are deleted.
-- It is one transaction, so an error part way leaves the old data in place.
-- The first edition loaded becomes current; after that is_current is left alone.
-- ============================================================================

-- The collation of the tables, so the variables below compare with their columns
SET NAMES utf8mb4 COLLATE utf8mb4_unicode_ci;
-- Strict, so a value that does not fit is an error and not a silent truncation.
SET @rop_old_sql_mode = @@SESSION.sql_mode;
SET SESSION sql_mode = 'STRICT_ALL_TABLES';

START TRANSACTION;

SET @rop_version = {lit(ed['id'])};
SET @rop_first = (SELECT COUNT(*) = 0 FROM ork_rop_edition);
""",
             insert("ork_rop_edition", [dict(version=Sql("@rop_version"), name=ed["name"], release_date=ed["date"], is_current=Sql("@rop_first"),
                                             data_version=head["schema_version"], points_per_level=mp["points_per_level"],
                                             points_roll_down=mp["unused_points_roll_down"], points_text=mp["text"],
                                             charge_spreads_text=mods["chargeable_spreads"]["text"], copyright=head["copyright"])],
                    key=("version", "is_current")),
             "SET @rop_edition_id = (SELECT edition_id FROM ork_rop_edition WHERE version = @rop_version);\n",
             "-- Refilled below\nDELETE FROM ork_rop_modifier\nWHERE rop_ability_id IN (SELECT rop_ability_id FROM ork_rop_ability WHERE edition_id = @rop_edition_id);\n"
             f"DELETE FROM ork_rop_class_weapon\nWHERE {of_class};\n",
             insert("ork_rop_class", [class_record(i, c) for i, c in enumerate(classes, 1)], key=("edition_id", "slug")),
             insert("ork_rop_class_weapon", [dict(rop_class_id=cls(c["id"]), weapon=w, sort_order=i) for c in classes
                                             for i, w in enumerate(c["equipment"]["weapons"], 1)]),
             insert("ork_rop_ability", [ability_record(a) for a in abilities], key=("edition_id", "ability_id")),
             insert("ork_rop_class_choice", choices, key=("rop_class_id", "slug")),
             insert("ork_rop_class_ability", rows, key=("rop_class_id", "slug")),
             "-- Rows that are no longer in the rules\n" + delete_missing("ork_rop_class_ability", of_class, [r["slug"] for r in rows]),
             delete_missing("ork_rop_class_choice", of_class, [c["slug"] for c in choices]),
             delete_missing("ork_rop_ability", in_edition, [a["id"] for a in abilities]),
             delete_missing("ork_rop_class", in_edition, [c["id"] for c in classes]),
             "-- Archetypes and Experienced\n" + "".join(modifier_sql(m) for m in mods["modifiers"]),
             "COMMIT;\n\nSET SESSION sql_mode = @rop_old_sql_mode;\n",
             "-- Verification: must return no rows. A row here is a class whose name is not in ork_class.\n"
             "SELECT name AS class_not_in_ork_class FROM ork_rop_class WHERE edition_id = @rop_edition_id AND class_id IS NULL;\n"]
    return "\n".join(parts)


def path(data):
    return os.path.join(OUT, f"rules-of-play-{data['classes']['edition']['id']}-data.sql")


if __name__ == "__main__":
    data = X.load()
    sql, out = build(data), path(data)
    if "--check" in sys.argv:
        if not os.path.exists(out) or open(out, encoding="utf-8").read() != sql:
            sys.exit(f"out of date: {os.path.relpath(out, X.ROOT)}; run scripts/build_sql.py")
        print("SQL is up to date")
    else:
        open(out, "w", encoding="utf-8").write(sql)
        print(f"wrote {os.path.relpath(out, X.ROOT)}: {len(sql):,} characters")
