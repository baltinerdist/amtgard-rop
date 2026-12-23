#!/usr/bin/env python3
"""Check data/<edition>/ (needs: pip install jsonschema). Exits non-zero on any problem.

1. The files match what scripts/build_data.py produces now.
2. The schemas are valid and the files satisfy them.
3. Every id is unique and every reference resolves.
4. Round trip: every row, written back out in the book's notation, is found in its class page, and the class page has no other rows.
5. Modifiers: every sentence of every Archetype and of Experienced is used, every quoted ability and frequency is in the sentence it
   cites, and gains, losses and purchase bans agree with the separately written records in metadata/source/records/.
"""
import hashlib, json, os, re, sys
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


def check_modifiers(mods, ab, row_ids, archetypes):
    src = json.load(open(B.MD.SRC))
    entries = B.MS.load()
    names = {a["name"]: i for i, a in ab.items()}
    want = {a for s in archetypes.values() for a in s} | {"experienced"}
    err({m["ability"] for m in mods} != want, f"modifiers do not cover exactly the Archetypes and Experienced: {want ^ {m['ability'] for m in mods}}")
    for m in mods:
        slug, s = m["ability"], src[m["ability"]]
        text = {x["id"]: x["text"] for x in entries[slug]["sentences"]}
        cited = {i for ch in s["changes"] for i in ch["from"]} | set(s.get("play_rules", []))
        err(cited != set(text), f"{slug}: sentences not used, or unknown: {sorted(cited ^ set(text))}")
        for ch in s["changes"]:
            quote = " ".join(text[i] for i in ch["from"]).lower()
            if ch["op"] != "look_the_part":                      # Look The Part changes are not always printed with a frequency
                err(ch.get("printed", "").lower() not in quote, f"{slug}: {ch.get('printed')!r} is not in {quote!r}")
            for w, n in (("charge", "x{}"), ("armor_max_points", "{}pts")):
                if ch.get(w):
                    err(n.format(ch[w]) not in quote, f"{slug}: {w} {ch[w]} is not in {quote!r}")
        for ch in m["changes"]:
            for i in ch.get("rows", []):
                err(i not in row_ids or i.split("/")[0] not in m["classes"], f"{slug}: bad row {i}")
        rec = json.load(open(os.path.join(B.I.ROOT, "metadata", "source", "records", slug + ".json")))
        fx = lambda kind, key: sorted(names[e["params"][key]] for e in rec["effects"] if e["kind"] == kind and e["params"].get(key) in names)
        gains = sorted(c["grant"]["ability"] for c in m["changes"] if c["op"] == "gain")
        err(gains != fx("ability.grant", "ability"), f"{slug}: gains {gains} differ from the record")
        for e in rec["effects"]:
            g = next((c["grant"] for c in m["changes"] if c["op"] == "gain" and c["grant"]["ability"] == names.get(e["params"].get("ability"))), None)
            if e["kind"] == "ability.grant" and g:               # a missing gain is already reported above
                want = (f"{g['frequency']['text']} ({TAG[g['category']]})", g["meta_magic"])
                p = e["params"]
                err(want[0] not in p["frequency"] or want[1] != ([p["meta"].lower()] if "meta" in p else []), f"{slug}: {g} differs from the record {p}")
        lost = {i.split("/")[2] for c in m["changes"] if c["op"] == "lose" for i in c["rows"]}
        if slug != "artificer":                                  # its loss is worded 'rather than the normal amount'
            err(lost != set(fx("ability.remove", "ability")) - {"swift"}, f"{slug}: losses {sorted(lost)} differ from the record")
        bans = sum(c["op"] == "forbid_purchase" for c in m["changes"])
        err(bans != sum(e["kind"] == "economy.purchase-restrict" for e in rec["effects"]), f"{slug}: purchase bans differ from the record")
        err(sum(c.get("field") == "cost" or "cost" in c.get("values", {}) for c in m["changes"]) != sum(e["kind"] == "economy.cost" for e in rec["effects"]),
            f"{slug}: cost changes differ from the record")


# Numbers that apps have been told never change: a digest of "number first-slug" for those given in each released edition.
# When an edition is released, add its line. A mismatch means an existing number was changed; do not fix it by editing the digest.
ISSUED = {"8.08": "5357b30180806da10ca3490eed11172c683c54be9eb72790ec4f53b440ff8658"}


def ability_ids():
    """data/ability-ids.json: numbers run 1, 2, 3 ..., none was changed, and every edition in data/ agrees with it."""
    folder = os.path.join(B.I.ROOT, "data")
    reg = json.load(open(B.IDS))
    schema = json.load(open(os.path.join(folder, "schema", "v1", "ability-ids.schema.json")))
    Draft202012Validator.check_schema(schema)
    for e in Draft202012Validator(schema).iter_errors(reg):
        errs.append(f"ability-ids.json: {'/'.join(map(str, e.absolute_path))}: {e.message[:200]}")
        return
    entries = reg["abilities"]
    err([e["ability_id"] for e in entries] != list(range(1, len(entries) + 1)), "ability-ids.json: the numbers must run 1, 2, 3 ... with none missing; retire an ability, never delete it")
    slugs = [s for e in entries for s in [e["slug"], *e.get("former_slugs", [])]]
    for s in {s for s in slugs if slugs.count(s) > 1}:
        err(True, f"ability-ids.json: {s} is there twice")
    for edition, digest in ISSUED.items():
        text = "".join(f"{e['ability_id']} {e.get('former_slugs', [e['slug']])[0]}\n" for e in entries if e["added"] == edition)
        err(hashlib.sha256(text.encode()).hexdigest() != digest, f"ability-ids.json: a number given in V{edition} was changed. Numbers are permanent")
    number = lambda v: [int(n) for n in v.split(".")]
    for edition in sorted(d for d in os.listdir(folder) if d[0].isdigit()):
        got = {a["ability_id"]: a["id"] for a in json.load(open(os.path.join(folder, edition, "abilities.json")))["abilities"]}
        want = {e["ability_id"]: {e["slug"], *e.get("former_slugs", [])} for e in entries
                if number(e["added"]) <= number(edition) and (e["retired"] is None or number(e["retired"]) > number(edition))}
        for n in sorted(got.keys() | want.keys()):
            err(got.get(n) not in want.get(n, ()), f"ability {n} is {got.get(n)} in data/{edition} and {want.get(n)} in ability-ids.json")


def main():
    ability_ids()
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
    names = {e["ability_id"]: e["name"] for e in json.load(open(B.IDS))["abilities"]}
    for a in ab.values():
        err(names.get(a["ability_id"]) != a["name"], f"{a['id']}: ability-ids.json calls it {names.get(a['ability_id'])}")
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
    check_modifiers(data["modifiers.json"]["modifiers"], ab, seen, archetypes)
    for x in data["classes.json"]["source_conflicts"]:
        err(x["ability"] not in ab, f"conflict names unknown ability {x['ability']}")
    print(f"{rows_checked} class rows round-tripped, {len(ab)} abilities; not on any class list: {sorted(set(ab) - used) or 'none'}")


if __name__ == "__main__":
    main()
    for e in errs:
        print("ERROR", e)
    print(f"==== {len(errs)} problem(s) ====")
    sys.exit(1 if errs else 0)
