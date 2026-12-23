#!/usr/bin/env python3
"""Build data/<edition>/classes.json, abilities.json and modifiers.json: the developer data set described by data/schema/v1/.

  build_data.py            write the files
  build_data.py --check    fail if the committed files differ from what the sources produce

Deterministic: everything comes from rules/ and metadata/source/. Check the result with scripts/data_check.py.
"""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import class_data as C, interop_data as I, meta_source as MS, modifier_data as MD, rop_version as RV

SCHEMA_VERSION = "1.2.0"
IDS = os.path.join(I.ROOT, "data", "ability-ids.json")
EDITION = RV.VERSION.lstrip("V")
OUT = os.path.join(I.ROOT, "data", EDITION)


def nil(s):
    return s if s not in ("", None) else None


def frequency(f):
    """null for always-on rows. 'N Balls / Unlimited' limits how many balls are carried, not how often the ability is used;
    '1 Arrow / Life' (Sniper) limits both."""
    if f["per"] is None:
        return None
    carry = dict(count=f["uses"], unit=f["unit"][:-1]) if f["unit"] else None
    return dict(text=f["raw"], per=f["per"], uses=None if f["per"] == "unlimited" else f["uses"], charge=f["charge"], carry=carry)


def row(r, *extra):
    return dict(id=r["id"], ability=r["ability"], level=r["level"], **{k: r[k] for k in extra}, category=r["category"],
                frequency=frequency(r["frequency"]), range=nil(r["range"]))


def grant(r, *extra):
    return dict(row(r, *extra), meta_magic=[m.lower() for m in r["meta"]])


def class_record(c):
    l = c["look_the_part"]
    return dict(id=c["id"], name=c["name"], kind=c["kind"], description=c["description"], examples=c["examples"],
                garb=dict(text=c["garb"], sash_color=c["sash_color"]), requirement=c["requirement"],
                equipment=dict(armor_max_points=c["armor_max"], shield_max_size=c["shield_max"], weapons=c["weapons"]),
                look_the_part=dict(text=l["text"], magic_points=l["magic_points"], choose=l["choose"], grants=[grant(g) for g in l["grants"]]),
                grants=[grant(g, "choice") for g in c["grants"]], choices=c["choices"],
                purchases=[row(r, "cost", "max") for r in c["purchases"]],
                printed_pages=c["printed_pages"], source_file=c["source_file"])


def magic_points():
    texts = set()
    for key, _, _, kind in I.CLASSES:
        if kind == "magic":
            t = open(os.path.join(I.CL, key + ".md")).read()
            texts.add(re.search(r"Magic Users may purchase .*", t).group(0).strip())
    if len(texts) != 1:
        raise ValueError("the Magic User rules differ between classes")
    text = texts.pop()
    m = re.match(r"Magic Users may purchase (\w+) magic points from each level\. Unused points from higher levels can be rolled down to lower levels\.", text)
    return dict(points_per_level=C.NUM[m.group(1)], unused_points_roll_down=True, text=text)


def chargeable_rule():
    t = open(os.path.join(I.CL, "_overview.md")).read()
    return re.search(r"When an ability is made chargeable .*?Look the Part\.", t).group(0)


def class_levels():
    t = open(os.path.join(I.CL, "_overview.md")).read()
    out = []
    for lv, s in re.findall(r"^\| (\d)(?:st|nd|rd|th) \| (.*?) \|$", t, re.M):
        lo = re.search(r"At least (\d+)|(\d+) or more", s)
        hi = re.search(r"less than (\d+)", s, re.I)
        out.append(dict(level=int(lv), min_credits=int(lo.group(1) or lo.group(2)) if lo else 0, max_credits=int(hi.group(1)) - 1 if hi else None))
    return out


def ability_record(e, records, granted, names, table_school):
    text = lambda k: nil("\n".join(e["_fields"].get(k, [])))
    inc, mat = e["incantation"], e["materials"]
    return dict(id=e["slug"], name=e["title"], kind=e["kind"], type=e["type"], school=nil(e["school"]) or table_school.get(e["slug"]), range=nil(e["range"]),
                incantation=dict(text=inc["text"], repetitions=inc["repetitions"], raw=inc["raw"]) if inc["raw"] else None,
                materials=dict(text=mat["raw"], kind=mat["kind"], colors=mat["colors"]) if mat["raw"] else None,
                effect=text("Effect"), limitations=text("Limitations"), note=text("Note"),
                granted_by_archetypes=[dict(**{"class": names[cls]}, archetype=a) for (cls, sl), archs in granted.items() if sl == e["slug"] for a in archs],
                open_questions=records[e["slug"]]["open_questions"], printed_page=e["_page"], source_file=e["source_file"])


def ability_ids():
    """slug: permanent number, for the abilities in this edition"""
    return {e["slug"]: e["ability_id"] for e in json.load(open(IDS))["abilities"] if e["retired"] is None}


def with_ids(x, ids):
    """Beside every ability slug, its permanent number."""
    if isinstance(x, list):
        return [with_ids(v, ids) for v in x]
    if not isinstance(x, dict):
        return x
    out = {}
    for k, v in x.items():
        out[k] = with_ids(v, ids)
        if k == "ability":
            out["ability_id"] = ids[v]
    return out


def build():
    ids = ability_ids()
    ab = I.load_abilities()
    classes = C.load(ab)
    names = {c["name"]: c["id"] for c in classes}
    granted = C.archetype_grants(classes, ab)
    # Equipment traits have no School in their own entry; the spell tables print one
    table_school = {r["ability"]: r["school"] for c in classes for r in c["purchases"]}
    entries, records = MS.load(), {}
    for slug, e in entries.items():
        records[slug] = json.load(open(os.path.join(I.ROOT, "metadata", "source", "records", slug + ".json")))
        if e["kind"] == "ability":
            md = open(os.path.join(I.ROOT, e["source_file"])).read()
            e["_fields"] = {k: [I.clean(u) for u in v] for k, v in MS.parse_fields(md).items()}
            e["_page"] = int(re.search(r"^printed_page: (\d+)", md, re.M).group(1))
        else:                                             # class traits: the text is the Immune mechanic
            e["_fields"] = {k: [I.clean(s["text"]) for s in e["sentences"] if s["field"] == k] for k in ("Effect", "Note")}
            e["_page"] = None
    missing = sorted(set(entries) - set(ids))
    if missing:
        raise SystemExit(f"no Amtgard ID for {', '.join(missing)}: add them to data/ability-ids.json with the next free numbers")
    head = lambda name: {"$schema": f"../schema/v1/{name}.schema.json", "schema_version": SCHEMA_VERSION,
                         "edition": dict(id=EDITION, name=RV.NAME, date=RV.DATE),
                         "copyright": "Copyright Amtgard International. All rights reserved. See LICENSE."}
    conflicts = [dict(**{"class": names[x["cls"]]}, ability=x["ability"], class_page_levels=x["class_page_levels"],
                      ability_header_level=x["ability_header_level"], used="class_page") for x in C.header_conflicts(classes, ab, granted)]
    class_records = [class_record(c) for c in classes]
    ability_records = [ability_record(e, records, granted, names, table_school) for _, e in sorted(entries.items())]
    sentences = {k: {x["id"]: I.clean(x["text"]) for x in e["sentences"]} for k, e in entries.items()}
    ability_records = [{k2: v2 for k, v in a.items() for k2, v2 in ([(k, v), ("ability_id", ids[v])] if k == "id" else [(k, v)])} for a in ability_records]
    return with_ids({"classes.json": dict(head("classes"), magic_points=magic_points(), class_levels=class_levels(),
                                 classes=class_records, source_conflicts=conflicts),
            "abilities.json": dict(head("abilities"), abilities=ability_records),
            "modifiers.json": dict(head("modifiers"), chargeable_spreads=dict(text=chargeable_rule()),
                                   modifiers=MD.build(class_records, ability_records, sentences, frequency))}, ids)


def dumps(d):
    return json.dumps(d, indent=1, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    files = build()
    if "--check" in sys.argv:
        stale = [n for n, d in files.items() if not os.path.exists(os.path.join(OUT, n)) or open(os.path.join(OUT, n)).read() != dumps(d)]
        if stale:
            sys.exit(f"out of date: {', '.join(stale)}; run scripts/build_data.py")
        print("data is up to date")
    else:
        os.makedirs(OUT, exist_ok=True)
        for n, d in files.items():
            open(os.path.join(OUT, n), "w").write(dumps(d))
        c = files["classes.json"]["classes"]
        print(f"wrote data/{EDITION}: {len(c)} classes, {sum(len(x['grants']) for x in c)} grants, {sum(len(x['look_the_part']['grants']) for x in c)} "
              f"Look The Part grants, {sum(len(x['purchases']) for x in c)} purchases, {len(files['abilities.json']['abilities'])} abilities, "
              f"{len(files['modifiers.json']['modifiers'])} modifiers")
