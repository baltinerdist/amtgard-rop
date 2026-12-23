#!/usr/bin/env python3
"""Compare what an ORK's RulesOfPlay API returns with data/<edition>/. Only reads. Not part of check_all.py: it needs a running ORK.

  api_check.py http://localhost:19080/orkservice/Json/index.php
  ROP_ORK_KEY=... api_check.py URL        send an X-Ork-Key header

The class is system/lib/ork3/class.RulesOfPlay.php in ORK3; load database/ork3/ first.
"""
import json, os, sys, urllib.parse, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import character as X, db_check as D


def call(url, method, **request):
    query = urllib.parse.urlencode({"call": f"RulesOfPlay/{method}", **{f"request[{k}]": v for k, v in (request or {"Token": ""}).items()}})
    headers = {"X-ORK-Client": "rop-api-check/1.0"}
    if os.environ.get("ROP_ORK_KEY"):
        headers["X-Ork-Key"] = os.environ["ROP_ORK_KEY"]
    with urllib.request.urlopen(urllib.request.Request(f"{url}?{query}", headers=headers), timeout=30) as r:
        out = json.load(r)
    if not isinstance(out.get("Status"), dict) or out["Status"]["Status"] != 0:
        sys.exit(f"{method} {request}: {str(out)[:300]}")
    return out


def frequency(f):
    return f and dict(text=f["Text"], per=f["Per"], uses=f["Uses"], charge=f["Charge"], carry=f["Carry"] and dict(count=f["Carry"]["Count"], unit=f["Carry"]["Unit"]))


def row(r):
    out = dict(id=r["Row"], ability=r["Ability"], ability_id=r["AbilityId"], level=r["Level"], category=r["Category"], range=r["Range"], frequency=frequency(r["Frequency"]))
    if r["Source"] == "purchase":
        return dict(out, cost=r["Cost"], max=r["MaxPurchases"])
    out["meta_magic"] = [m for m, k in (("ambulant", "IsAmbulant"), ("swift", "IsSwift")) if r[k]]
    return dict(out, choice=r["Choice"]) if r["Source"] == "class" else out


def class_record(o):
    c, q, l = o["Class"], o["Class"]["Requirement"], o["Class"]["LookThePart"]
    return dict(id=c["Class"], name=c["Name"], kind=c["Kind"], description=c["Description"], examples=c["Examples"],
                garb=dict(text=c["Garb"]["Text"], sash_color=c["Garb"]["SashColor"]), requirement=q and dict(text=q["Text"], min_level_in_any_class=q["MinLevelInAnyClass"]),
                equipment=dict(armor_max_points=c["Equipment"]["ArmorMaxPoints"], shield_max_size=c["Equipment"]["ShieldMaxSize"], weapons=c["Equipment"]["Weapons"]),
                look_the_part=dict(text=l["Text"], magic_points=l["MagicPoints"], choose=l["Choose"], grants=[row(r) for r in o["LookThePart"]]),
                grants=[row(r) for r in o["Abilities"]], purchases=[row(r) for r in o["Purchases"]], printed_pages=c["PrintedPages"],
                choices=[dict(id=x["Choice"], level=x["Level"], choose=x["Choose"], optional=x["IsOptional"], options=x["Options"]) for x in o["Choices"]])


def ability_record(a):
    i, m = a["Incantation"], a["Materials"]
    return dict(id=a["Ability"], ability_id=a["AbilityId"], name=a["Name"], kind=a["Kind"], type=a["Type"], school=a["School"], range=a["Range"],
                incantation=i and dict(text=i["Text"], repetitions=i["Repetitions"], raw=i["Raw"]), materials=m and dict(text=m["Text"], kind=m["Kind"], colors=m["Colors"]),
                effect=a["Effect"], limitations=a["Limitations"], note=a["Note"], printed_page=a["PrintedPage"])


def modifier(m):
    changes = []
    for e in m["Effects"]:
        ch = dict(e["Settings"], op=e["Op"], text=e["Text"])
        ch.update({k: e[f] for k, f in (("option_group", "OptionGroup"), ("pick_rows", "PickRows")) if e[f]})
        if "select" in ch:
            ch["rows"] = e["Rows"]
        changes.append(ch)
    return dict(ability=m["Ability"], ability_id=m["AbilityId"], classes=m["Classes"], order=m["Order"], changes=changes, play_rules=m["PlayRules"], unclear=m["Unclear"])


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    url, data = sys.argv[1], X.load()
    want, edition = D.expected(data), "V" + data["classes"]["edition"]["id"]
    drop = lambda rows: [{k: v for k, v in r.items() if k != "source_file"} for r in rows]        # a path in this repository; the API leaves it out
    listed = call(url, "GetClasses", Edition=edition)
    e, sheets = listed["Edition"], [call(url, "GetClass", Edition=edition, Class=c["Class"]) for c in listed["Classes"]]
    abilities = call(url, "GetAbilities", Edition=edition)["Abilities"]
    got = dict(edition=dict(id=e["Edition"].lstrip("V"), name=e["Name"], date=e["ReleaseDate"]), schema_version=e["DataVersion"], copyright=e["Copyright"],
               magic_points=dict(points_per_level=e["MagicPoints"]["PerLevel"], unused_points_roll_down=e["MagicPoints"]["RollDown"], text=e["MagicPoints"]["Text"]),
               chargeable_spreads=dict(text=e["ChargeSpreadsText"]), classes=[class_record(s) for s in sheets], abilities=[ability_record(a) for a in abilities],
               modifiers=sorted(map(modifier, call(url, "GetModifiers", Edition=edition)["Modifiers"]), key=lambda m: m["ability"]))
    problems = D.differences(dict(want, classes=drop(want["classes"]), abilities=drop(want["abilities"]), modifiers=sorted(want["modifiers"], key=lambda m: m["ability"])), got)
    problems += [f"{c['Class']}: GetClasses and GetClass disagree" for c, s in zip(listed["Classes"], sheets) if c != s["Class"]]
    given = {a["id"]: {g["archetype"] for g in a["granted_by_archetypes"]} for a in data["abilities"]["abilities"]}
    lines = {}
    for s in sheets:
        for r in s["Abilities"] + s["LookThePart"] + s["Purchases"]:
            lines.setdefault(r["Ability"], set()).add(r["Row"])
    for a in abilities:
        one = call(url, "GetAbility", AbilityId=a["AbilityId"], Edition=edition)
        old = next(v for v in call(url, "GetAbilityHistory", AbilityId=a["AbilityId"])["Versions"] if v["Edition"] == edition)
        if old["Ability"] != a or {c["Row"] for c in old["Classes"]} != {c["Row"] for c in one["Classes"]}:
            problems.append(f"{a['Ability']}: GetAbilityHistory disagrees with GetAbility")
        if one["Ability"] != a or {c["Row"] for c in one["Classes"]} != lines.get(a["Ability"], set()):
            problems.append(f"{a['Ability']}: GetAbility disagrees with the other calls")
        if not given[a["Ability"]] <= {g["Ability"] for g in one["GrantedBy"]}:
            problems.append(f"{a['Ability']}: GrantedBy is missing an Archetype")
    for p in problems[:20]:
        print("ERROR", p)
    print(f"{edition}: {len(sheets)} classes, {sum(map(len, lines.values()))} class rows, {len(abilities)} abilities, {len(got['modifiers'])} modifiers compared")
    print(f"{len(problems)} problems")
    sys.exit(1 if problems else 0)
