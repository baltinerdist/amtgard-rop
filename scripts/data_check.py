#!/usr/bin/env python3
"""Check data/<edition>/ (needs: pip install jsonschema). Exits non-zero on any problem.

1. The files match what scripts/build_data.py produces now.
2. The schemas are valid and the files satisfy them.
3. Every id is unique and every reference resolves.
4. Round trip: every row, written back out in the book's notation, is found in its class page, and the class page has no other rows.
"""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_data as B
from jsonschema import Draft202012Validator, FormatChecker

TAG = {"trait": "T", "extraordinary": "ex", "magical": "m", "archetype": "A"}
errs = []


def err(cond, msg):
    if cond:
        errs.append(msg)


def norm(s):
    """Compare printed rows without caring about links, spacing or the dash before some frequencies."""
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)
    return re.sub(r"\s+", " ", re.sub(r"\s-\s", " ", s)).strip().lower()


def printed(r, name):
    """'Heal 1/Life Charge x5 (ex)', with optional (Self) and (Ambulant). The range tag is only printed for some rows, so try both."""
    f = " " + r["frequency"]["text"] if r["frequency"] else ""
    tail = f"{f} ({TAG[r['category']]})" + "".join(f" ({m})" for m in r["meta_magic"])
    return {norm(name + tail), norm(f"{name} ({r['range']}){tail}")}


def main():
    data = {}
    for n, want in B.build().items():
        path = os.path.join(B.OUT, n)
        text = open(path).read() if os.path.exists(path) else "{}"
        err(text != B.dumps(want), f"{n}: out of date, run scripts/build_data.py")
        d = data[n] = json.loads(text)
        schema = json.load(open(os.path.join(B.I.ROOT, "data", "schema", "v1", n.replace(".json", ".schema.json"))))
        Draft202012Validator.check_schema(schema)
        for e in Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(d):
            errs.append(f"{n}: {'/'.join(map(str, e.absolute_path))}: {e.message[:200]}")
    if errs:
        return
    ab = {a["id"]: a for a in data["abilities.json"]["abilities"]}
    err(len(ab) != len(data["abilities.json"]["abilities"]), "duplicate ability ids")
    seen, rows_checked, used = set(), 0, set()
    archetypes = {}
    for c in data["classes.json"]["classes"]:
        text = open(os.path.join(B.I.ROOT, c["source_file"])).read()
        ltp = c["look_the_part"]["grants"]
        rows = c["grants"] + c["purchases"] + ltp
        for r in rows:
            err(r["id"] in seen, f"duplicate row id {r['id']}")
            err(r["ability"] not in ab, f"{r['id']}: unknown ability")
            err(r["id"].split("/") != [c["id"], "ltp" if r in ltp and r["id"].split("/")[1] == "ltp" else str(r["level"]), r["ability"]], f"{r['id']}: id does not match the row")
            seen.add(r["id"])
            used.add(r["ability"])
            if r["category"] == "archetype":
                archetypes.setdefault(c["id"], set()).add(r["ability"])
        grants = {r["id"]: r for r in c["grants"]}
        for ch in c["choices"]:
            err(ch["options"] != [i for i, r in grants.items() if r["choice"] == ch["id"]], f"{ch['id']}: options and rows disagree")
            err(ch["choose"] >= len(ch["options"]), f"{ch['id']}: not a real choice")
        err({r["choice"] for r in c["grants"]} - {None} != {x["id"] for x in c["choices"]}, f"{c['id']}: unknown choice")

        if c["kind"] == "martial":
            # cut the level table into cells without using the parser that built the data
            sec = text.split("## Level Progression")[1].split("\n## ")[0]
            cells, level = [], 0
            for cell in re.split(r"<br>|\||;|\n", sec):
                cell = re.sub(r"^\s*-\s+", "", cell).strip().strip("*").strip()
                m = re.fullmatch(r"([1-6])(?:st|nd|rd|th)", cell)
                level = int(m.group(1)) if m else level
                cell = re.sub(r"^Optional – Pick one:\s*", "", cell)
                if re.search(r"\((T|ex|m|A)\)", cell):
                    cells.append((level, norm(cell)))
            err(len(cells) != len(c["grants"]), f"{c['id']}: {len(cells)} printed rows, {len(c['grants'])} in the data")
            for (lv, cell), r in zip(cells, c["grants"]):
                err(lv != r["level"] or cell not in printed(r, ab[r["ability"]]["name"]), f"{r['id']}: printed {lv} {cell!r}")
            for r in ltp:
                near = norm(text.split("Look The Part")[1].split("\n## ")[0])
                f = norm(f"{r['frequency']['text']} ({TAG[r['category']]})")
                err(ab[r["ability"]]["name"].lower() not in near or f not in near, f"{r['id']}: not printed under Look The Part")
        else:
            table, level = [], 0
            for line in text.split("## Spell List")[1].splitlines():
                m = re.match(r"### ([1-6])", line)
                level = int(m.group(1)) if m else level
                if re.match(r"\| .*\| \d+ \|", line):
                    table.append((level, [x.strip() for x in re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", line).strip("| ").split("|")]))
            err(len(table) != len(c["purchases"]), f"{c['id']}: {len(table)} printed rows, {len(c['purchases'])} in the data")
            for (lv, cells), r in zip(table, c["purchases"]):
                a, dash = ab[r["ability"]], lambda v: "-" if v is None else str(v)
                want = [a["name"], str(r["cost"]), dash(r["max"]), dash(r["frequency"] and r["frequency"]["text"]), a["type"], a["school"], dash(r["range"])]
                cells[4] = cells[4].replace("Magic-Ball", "Magic Ball")          # the Wizard table misprints Fireball's type
                err(lv != r["level"] or cells != want, f"{r['id']}: printed {lv} {cells}, data {want}")
        rows_checked += len(rows)
    for a in ab.values():
        for g in a["granted_by_archetypes"]:
            err(g["archetype"] not in archetypes.get(g["class"], ()), f"{a['id']}: {g['class']} has no archetype {g['archetype']}")
            used.add(a["id"])
    for x in data["classes.json"]["source_conflicts"]:
        err(x["ability"] not in ab, f"conflict names unknown ability {x['ability']}")
    print(f"{rows_checked} class rows round-tripped, {len(ab)} abilities; not on any class list: {sorted(set(ab) - used) or 'none'}")


if __name__ == "__main__":
    main()
    for e in errs:
        print("ERROR", e)
    print(f"==== {len(errs)} problem(s) ====")
    sys.exit(1 if errs else 0)
