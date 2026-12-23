#!/usr/bin/env python3
"""Reference implementation: apply data/<edition>/ to one character. Uses only the published JSON files.

  character.py build.json        check a build and print the resulting ability list (exit status 1 if it is not legal)

build.json: {"class": "wizard", "level": 6, "look_the_part": true,
             "take": {"wizard/6/warlock": 1, "wizard/4/fireball": 2, "wizard/1/experienced": 1, "wizard/3/ravage": 1},
             "experienced": ["wizard/3/ravage"]}
take         row ids: spells with how many are bought, or a martial class's picks (choices, Archetype, Look The Part pick)
experienced  the Verbal each purchased Experienced applies to

build.json can also be in the standard spell list format (data/schema/v1/spell-list.schema.json, examples in data/examples/).
"""
import copy, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(edition=None):
    """The given edition, or the newest one."""
    edition = edition or max((d for d in os.listdir(os.path.join(ROOT, "data")) if d[0].isdigit()), key=lambda d: [int(x) for x in d.split(".")])
    folder = os.path.join(ROOT, "data", edition)
    return {n: json.load(open(os.path.join(folder, n + ".json"))) for n in ("classes", "abilities", "modifiers")}


def frequency_text(f):
    if f is None:
        return None
    per = f["per"].capitalize()
    if f["carry"]:
        n = f["carry"]["count"]
        s = f"{n} {f['carry']['unit'].capitalize()}{'s' if n > 1 else ''} / {per}"
    else:
        s = per if f["per"] == "unlimited" else f"{f['uses']}/{per}"
    return s + (f" Charge x{f['charge']}" if f["charge"] else "")


def change_row(row, ch):
    """set, multiply and replace, on one row."""
    f = row["frequency"]
    if ch["op"] == "set":
        for k, v in ch["values"].items():
            if k == "charge":
                f["charge"] = v
            else:
                row[k] = copy.deepcopy(v)
    elif ch["op"] == "replace":
        row.update(ch["with"])
    elif ch["field"] == "cost":
        row["cost"] *= ch["by"]
    else:
        if f["uses"] is not None:
            f["uses"] *= ch["by"]
        if f["carry"]:
            f["carry"]["count"] *= ch["by"]


def from_list(data, lst):
    """(build, problems) for a list in the standard format. A pick is named by AbilityId, Row or Ability, the first it has; Level picks between lines."""
    cls = next(c for c in data["classes"]["classes"] if lst["Class"].lower() in (c["id"], c["name"].lower()))
    names = {a["id"]: a["name"].lower() for a in data["abilities"]["abilities"]}
    look = cls["look_the_part"]
    rows = cls["grants"] + cls["purchases"] + look["grants"]
    always = {r["id"] for r in cls["grants"] if r["choice"] is None} | ({r["id"] for r in look["grants"]} if not look["choose"] else set())
    take, experienced, problems = {}, [], []
    for p in lst["Picks"]:
        row = None if p.get("AbilityId") else p.get("Row")
        if not row:
            name = p.get("AbilityId") or p["Ability"]
            found = [r["id"] for r in rows if (r["ability_id"] == name if p.get("AbilityId") else name.lower() in (r["ability"], names[r["ability"]]))
                     and p.get("Level") in (None, "ltp" if r in look["grants"] else r["level"])]
            found = [i for i in found if i not in always] or found
            if len(found) != 1:
                problems.append(f"{name}: " + ("on the list more than once, Level is needed" if found else f"not on the {cls['name']} list"))
                continue
            row = found[0]
        take[row] = take.get(row, 0) + p.get("Count", 1)
        experienced += [row] * p.get("Experienced", 0)
    return dict(**{"class": cls["id"]}, level=lst["Level"], look_the_part=lst["LookThePart"], take=take, experienced=experienced), problems


def resolve(data, build):
    problems = []
    cls = next(c for c in data["classes"]["classes"] if c["id"] == build["class"])
    level, ltp, take = build["level"], build.get("look_the_part", False), dict(build.get("take", {}))
    look = cls["look_the_part"]
    base = {r["id"]: r for r in cls["grants"] + cls["purchases"] + look["grants"]}
    for i in take:
        if i not in base:
            problems.append(f"{i} is not on the {cls['name']} list")
    take = {i: n for i, n in take.items() if i in base and n > 0}

    # 1. what the class gives, and what was picked or bought
    have = [r for r in cls["grants"] if r["level"] <= level and r["choice"] is None]
    for ch in cls["choices"]:
        picked = [i for i in ch["options"] if i in take]
        if len(picked) > ch["choose"]:
            problems.append(f"{ch['id']}: picked {len(picked)}, only {ch['choose']} allowed")
        have += [base[i] for i in picked]
    ltp_ids = [r["id"] for r in look["grants"]]
    if ltp:
        picked = [i for i in ltp_ids if i in take] if look["choose"] else ltp_ids
        if look["choose"] and len(picked) > look["choose"]:
            problems.append(f"Look The Part: picked {len(picked)}, only {look['choose']} allowed")
        have += [base[i] for i in picked]
    elif any(i in take for i in ltp_ids):
        problems.append("a Look The Part ability was picked without Look The Part")
    have += [r for r in cls["purchases"] if r["id"] in take]
    chosen_ids = {r["id"] for r in have}
    always = {r["id"] for r in cls["grants"] if r["choice"] is None} | (set(ltp_ids) if not look["choose"] else set())
    for i in take:
        if i in always:
            problems.append(f"{i} is not a pick, the class always has it")
        elif base[i]["level"] > level:
            problems.append(f"{i} needs level {base[i]['level']}")
        if "cost" in base[i]:
            if base[i]["max"] is not None and take[i] > base[i]["max"]:
                problems.append(f"{i}: bought {take[i]}, the maximum is {base[i]['max']}")
        elif take[i] > 1:
            problems.append(f"{i}: may only be picked once")
    rows = [dict(copy.deepcopy(r), count=take[r["id"]] if "cost" in r else 1) for r in have]

    # 2. modifiers, in order
    gear = dict(copy.deepcopy(cls["equipment"]), forbidden_weapons=[])
    play_rules, unclear = [], []
    owned = {r["ability"] for r in rows}
    targets = list(build.get("experienced", []))
    bought = sum(r["count"] for r in rows if r["ability"] == "experienced")
    if len(targets) != bought:
        problems.append(f"Experienced was bought {bought} time(s) but {len(targets)} Verbal(s) were named")
    for m in sorted(data["modifiers"]["modifiers"], key=lambda m: m["order"]):
        if m["ability"] not in owned or cls["id"] not in m["classes"]:
            continue
        play_rules += m["play_rules"]
        unclear += m["unclear"]
        if any("pick_rows" in ch for ch in m["changes"]):        # Experienced: one named purchase, for each time it was bought
            for t in targets:
                ch = next((ch for ch in m["changes"] if t in ch["rows"]), None)
                row = next((r for r in rows if r["id"] == t and not r.get("experienced")), None)
                if not ch or not row:
                    problems.append(f"Experienced cannot be used on {t}")
                    continue
                if row["count"] > 1:                             # only one copy of the Verbal changes
                    row["count"] -= 1
                    row = dict(copy.deepcopy(row), count=1)
                    rows.append(row)
                row["experienced"] = True
                change_row(row, ch)
            continue
        for ch in m["changes"]:
            op = ch["op"]
            if op == "lose":
                rows = [r for r in rows if r["id"] not in ch["rows"]]
            elif op == "gain":
                rows.append(dict(copy.deepcopy(ch["grant"]), id=f"{cls['id']}/{m['ability']}/{ch['grant']['ability']}", level=6, count=1))
            elif op == "look_the_part":
                if ltp:
                    rows = [r for r in rows if r["id"] not in ltp_ids]
                    rows.append(dict(copy.deepcopy(ch["grant"]), id=f"{cls['id']}/ltp/{ch['grant']['ability']}", level=1, count=1))
            elif op == "forbid_purchase":
                problems += [f"{m['ability']} forbids buying {i}" for i in ch["rows"] if i in chosen_ids]
            elif op == "equipment":
                gear["weapons"] += [w for w in ch.get("allow_weapons", []) if w not in gear["weapons"]]
                gear["forbidden_weapons"] += ch.get("forbid_weapons", [])
                gear.update({k: ch[k] for k in ("armor_max_points", "shield_max_size") if k in ch})
            else:
                for r in rows:
                    if r["id"] in ch["rows"]:
                        change_row(r, ch)

    # 3. martial classes: an ability that can be Charged can be Charged in every copy, Look The Part included
    if cls["kind"] == "martial":
        charge = {r["ability"]: r["frequency"]["charge"] for r in rows if r["frequency"] and r["frequency"]["charge"]}
        for r in rows:
            f = r["frequency"]
            if f and f["per"] != "unlimited" and not f["charge"]:
                f["charge"] = charge.get(r["ability"])

    # 4. magic points: those of a level may be spent at that level or lower
    points = None
    if cls["kind"] == "magic-user":
        per = data["classes"]["magic_points"]["points_per_level"]
        points = {"available": per * level + (look["magic_points"] if ltp else 0), "spent": sum(r["cost"] * r["count"] for r in rows)}
        for L in range(1, level + 1):
            got = per * (level - L + 1) + (look["magic_points"] if ltp else 0)
            used = sum(r["cost"] * r["count"] for r in rows if r["level"] >= L)
            if used > got:
                problems.append(f"level {L} and above costs {used} points, {got} available")
                break
    for r in rows:
        if r["frequency"]:
            r["frequency"]["text"] = frequency_text(r["frequency"])
    return dict(legal=not problems, problems=problems, magic_points=points, equipment=gear, abilities=rows, play_rules=play_rules, unclear=unclear)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    build, unmatched = json.load(open(sys.argv[1])), []
    data = load(build["Edition"].lstrip("V") if "Picks" in build else None)
    if "Picks" in build:
        build, unmatched = from_list(data, build)
    names = {a["id"]: a["name"] for a in data["abilities"]["abilities"]}
    out = resolve(data, build)
    out["problems"] = unmatched + out["problems"]
    out["legal"] = not out["problems"]
    print("LEGAL" if out["legal"] else "NOT LEGAL")
    for p in out["problems"]:
        print("  -", p)
    if out["magic_points"]:
        print(f"Points: {out['magic_points']['spent']} of {out['magic_points']['available']}")
    for r in sorted(out["abilities"], key=lambda r: (r["level"], names[r["ability"]])):
        f = r["frequency"]
        print(f"  {r['level']}  {str(r['count']) + ' x ' if r['count'] > 1 else ''}{names[r['ability']]}  {f['text'] if f else 'always on'}")
    for k in ("play_rules", "unclear"):
        for t in out[k]:
            print(f"{'Also' if k == 'play_rules' else 'Unclear in the book'}: {t}")
    sys.exit(0 if out["legal"] else 1)
