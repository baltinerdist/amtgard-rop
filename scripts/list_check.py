#!/usr/bin/env python3
"""Compare an ORK's SpellList/CheckList with character.py on random lists, legal and not. Stores nothing. Not part of check_all.py: it needs a running ORK.

  list_check.py http://localhost:19080/orkservice/Json/index.php [how many, default 1500]
  ROP_ORK_KEY=... list_check.py URL        send an X-Ork-Key header

The class is system/lib/ork3/class.SpellList.php in ORK3. Use a test server: this makes a lot of calls.
"""
import collections, json, os, random, sys, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import character as X


def call(url, method, **request):
    body = urllib.parse.urlencode({"call": f"SpellList/{method}", **{f"request[{k}]": v for k, v in request.items()}}).encode()
    headers = {"X-ORK-Client": "rop-list-check/1.0"}
    if os.environ.get("ROP_ORK_KEY"):
        headers["X-Ork-Key"] = os.environ["ROP_ORK_KEY"]
    with urllib.request.urlopen(urllib.request.Request(url, body, headers), timeout=30) as r:
        return json.load(r)


def random_list(data, rnd):
    c = rnd.choice(data["classes"]["classes"])
    if rnd.random() < .5:
        c = rnd.choice([c for c in data["classes"]["classes"] if c["purchases"]])
    names = {a["id"]: a["name"] for a in data["abilities"]["abilities"]}
    level, look = rnd.choice([6, 6, 6, rnd.randint(1, 6)]), rnd.random() < .6
    ltp = c["look_the_part"]["grants"]
    options = [r for r in c["purchases"] + c["grants"] if r.get("choice", True)] + ltp
    if rnd.random() < .8:                                        # mostly things this player can have
        options = [r for r in options if r["level"] <= level and (look or r not in ltp)]
    if rnd.random() < .1:
        options += c["grants"]
    archetypes = [r for r in options if r["category"] == "archetype"]
    chosen = rnd.sample(options, min(len(options), rnd.randint(0, 7)))
    if archetypes and rnd.random() < .6:
        chosen = [r for r in chosen if r["category"] != "archetype"] + [rnd.choice(archetypes)]
    picks = []
    for r in chosen:
        count = rnd.choice([1, 1, 1, 2, 3]) if "cost" in r else rnd.choice([1] * 15 + [2])
        p = {"Count": count}
        way = rnd.random()
        if way < .25:
            p["Row"] = r["id"]
        else:
            if way < .75:
                p["AbilityId"] = r["ability_id"]
            else:
                p["Ability"] = rnd.choice([r["ability"], names[r["ability"]]])
            if rnd.random() < .8:
                p["Level"] = "ltp" if r in ltp else r["level"]
        picks.append(p)
    exp = next((r for r in options if r["ability"] == "experienced"), None)
    if exp and picks and rnd.random() < .5:
        picks = [p for p in picks if "experienced" not in (p.get("Row", "") + p.get("Ability", "")).lower() and p.get("AbilityId") != exp["ability_id"]] + [{"Row": exp["id"]}]
        rnd.choice(picks[:-1] or picks)["Experienced"] = rnd.choice([1, 1, 1, 1, 2])
    if rnd.random() < .03:
        picks.append(rnd.choice([{"Ability": "Meteor Swarm"}, {"AbilityId": 9999}]))
    return {"Format": 1, "Edition": "V" + data["classes"]["edition"]["id"], "Class": rnd.choice([c["id"], c["name"]]), "Level": level, "LookThePart": look, "Picks": picks}


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    url, data, rnd = sys.argv[1], X.load(), random.Random(808)
    lists = [random_list(data, rnd) for _ in range(int(sys.argv[2]) if len(sys.argv) == 3 else 1500)]
    seen, wrong = collections.Counter(), 0
    with ThreadPoolExecutor(4) as pool:
        for lst, got in zip(lists, pool.map(lambda l: call(url, "CheckList", List=json.dumps(l)), lists)):
            build, unmatched = X.from_list(data, lst)
            out = X.resolve(data, build)
            legal = not (unmatched or out["problems"])
            want = (0, legal, out["magic_points"] and (out["magic_points"]["available"], out["magic_points"]["spent"]), build["take"], sorted(build["experienced"]))
            back, points = got.get("List", {"Picks": []}), got.get("MagicPoints")
            have = (got["Status"]["Status"], got.get("Legal"), points and (points["Available"], points["Spent"]), {p["Row"]: p["Count"] for p in back["Picks"]},
                    sorted(p["Row"] for p in back["Picks"] for _ in range(p["Experienced"])))
            # character.py leaves rows it does not know in 'take'; the API drops them
            ok = have == want
            seen["legal" if legal else "not legal"] += 1
            seen["with an Archetype"] += any("archetype" in str(r["category"]) for r in out["abilities"])
            seen["with Experienced, legal"] += legal and bool(build["experienced"])
            if not ok:
                wrong += 1
                if wrong <= 5:
                    print("DIFFERENT", json.dumps(lst), "\n  python", want, unmatched + out["problems"], "\n  ork   ", have, got.get("Problems", got["Status"]))
            elif legal and call(url, "CheckList", List=json.dumps(back))["List"] != back:
                wrong += 1
                print("the list returned does not come back the same:", json.dumps(back))
    print(f"{len(lists)} lists:", ", ".join(f"{n} {k}" for k, n in seen.items()))
    print(f"{wrong} differences")
    sys.exit(1 if wrong or not seen["legal"] else 0)
