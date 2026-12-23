#!/usr/bin/env python3
"""Tests of scripts/character.py against answers worked out by hand from the rule text. Exits non-zero on failure."""
import itertools, json, os, sys
from jsonschema import Draft202012Validator
import character as X

D = X.load()
CLS = {c["id"]: c for c in D["classes"]["classes"]}
fails = count = 0


def check(name, got, want):
    global fails, count
    count += 1
    if got != want:
        fails += 1
        print(f"FAIL {name}\n   got  {got}\n   want {want}")


def run(cls, take=(), level=6, ltp=False, exp=()):
    take = take if isinstance(take, dict) else {k: 1 for k in take}
    return X.resolve(D, {"class": cls, "level": level, "look_the_part": ltp, "take": {f"{cls}/{k}": n for k, n in take.items()},
                         "experienced": [f"{cls}/{e}" for e in exp]})


def freq(out, ability):
    return sorted(r["frequency"]["text"] if r["frequency"] else "on" for r in out["abilities"] if r["ability"] == ability for _ in range(r["count"]))


def abilities(out):
    return {r["ability"] for r in out["abilities"]}


# the book's own examples
check("Warlock example 2/Life becomes 4/Life", freq(run("wizard", ["6/warlock", "3/ravage"]), "ravage"), ["4/Life"])
check("Dervish example 1/Refresh becomes 2/Refresh", freq(run("bard", ["6/dervish", "2/greater-release"]), "greater-release"), ["2/Refresh"])
check("Legend example 1/Life becomes 2/Life", freq(run("bard", ["6/legend", "3/extension"]), "extension"), ["2/Life"])
check("Charge is kept when uses double", freq(run("bard", ["6/dervish", "1/confidence"]), "confidence"), ["2/Refresh Charge x5"])
check("Warlock doubles balls", freq(run("wizard", ["6/warlock", "4/fireball"]), "fireball"), ["2 Balls / Unlimited"])

# magic points
full = {"6/finger-of-death": 5, "5/steal-life-essence": 2, "5/contagion": 3, "4/wounding": 5, "3/ravage": 5, "2/release": 5, "1/shove": 5}
check("30 points, 5 per level", (run("wizard", full)["legal"], run("wizard", full)["magic_points"]), (True, {"available": 30, "spent": 30}))
check("points do not roll up", run("wizard", {"6/finger-of-death": 6})["problems"], ["level 6 and above costs 6 points, 5 available"])
check("Look The Part gives a point at the highest level", run("wizard", {"6/finger-of-death": 6}, ltp=True)["legal"], True)
check("points roll down", run("wizard", {"1/shove": 30})["legal"], True)
check("31 is too many", run("wizard", {"1/shove": 31})["legal"], False)
check("level 1 has 5", (run("wizard", {"1/shove": 5}, level=1)["legal"], run("wizard", {"1/shove": 6}, level=1)["legal"]), (True, False))
check("level is needed", run("wizard", ["4/fireball"], level=3)["problems"][0], "wizard/4/fireball needs level 4")
check("max is kept", run("wizard", {"4/fireball": 5})["problems"], ["wizard/4/fireball: bought 5, the maximum is 4"])

# costs
check("Ranger", run("druid", {"6/ranger": 1, "5/equipment-weapon-great": 1, "4/flame-blade": 1, "1/mend": 1})["magic_points"]["spent"], 2 + 0 + 4 + 1)
check("Ranger may use Bows", "bow" in run("druid", ["6/ranger"])["equipment"]["weapons"], True)
check("Dervish equipment", run("bard", ["6/dervish", "1/equipment-weapon-short"])["magic_points"]["spent"], 6)
check("Priest", (run("healer", ["6/priest", "1/heal"])["magic_points"]["spent"], freq(run("healer", ["6/priest", "6/persistent"]), "persistent")), (1, ["1/Life Charge x3"]))

# purchase bans
for cls, arch, bad, ok in (("wizard", "evoker", "4/fireball", None), ("wizard", "evoker", None, "4/shatter"), ("wizard", "battlemage", "4/shatter", "4/fireball"),
                           ("wizard", "warlock", "5/contagion", "2/release"), ("healer", "necromancer", "3/raise-dead", "1/harden"),
                           ("healer", "warder", "1/harden", "5/abeyance"), ("druid", "summoner", "2/equipment-shield-small", "4/equipment-weapon-long"),
                           ("druid", "summoner", "1/mend", "6/call-lightning"), ("bard", "legend", "3/extension", "4/swift")):
    if bad:
        check(f"{arch} allows {bad}", run(cls, [f"6/{arch}", bad])["legal"], True)
    if ok:
        check(f"{arch} forbids {ok}", run(cls, [f"6/{arch}", ok])["problems"], [f"{arch} forbids buying {cls}/{ok}"])

# other Magic User changes
check("Evoker", freq(run("wizard", ["6/evoker", "6/elemental-barrage"]), "elemental-barrage"), ["1/Refresh Charge x10"])
check("Battlemage", freq(run("wizard", ["6/battlemage", "5/ambulant"]), "ambulant"), ["Unlimited"])
check("Necromancer", freq(run("healer", ["6/necromancer", "5/undead-minion"]), "undead-minion"), ["1/Refresh Charge x3"])
r = {x["ability"]: x["range"] for x in run("druid", ["6/avatar-of-nature", "4/golem", "4/flame-blade", "5/ironskin"])["abilities"]}
check("Avatar of Nature", (r["golem"], r["flame-blade"], r["ironskin"]), ("Other", "Self", "Other"))

# Experienced
check("Experienced per life", freq(run("wizard", ["1/experienced", "3/ravage"], exp=["3/ravage"]), "ravage"), ["2/Life Charge x5"])
check("Experienced per refresh", freq(run("wizard", ["1/experienced", "3/throw"], exp=["3/throw"]), "throw"), ["1/Refresh Charge x10"])
check("Experienced changes one copy", freq(run("wizard", {"1/experienced": 1, "3/throw": 2}, exp=["3/throw"]), "throw"), ["1/Refresh", "1/Refresh Charge x10"])
check("Experienced twice, two copies", freq(run("wizard", {"1/experienced": 2, "3/throw": 2}, exp=["3/throw"] * 2), "throw"), ["1/Refresh Charge x10"] * 2)
check("Experienced stops at 4th", run("wizard", ["1/experienced", "6/finger-of-death"], exp=["6/finger-of-death"])["legal"], False)
check("Experienced is for Verbals", run("wizard", ["1/experienced", "2/innate"], exp=["2/innate"])["legal"], False)
check("Experienced needs a target", run("wizard", ["1/experienced"])["legal"], False)
check("Experienced with Warlock", freq(run("wizard", ["6/warlock", "1/experienced", "3/ravage"], exp=["3/ravage"]), "ravage"), ["4/Life Charge x5"])

# martial classes
check("5th level Scout", freq(run("scout", level=5), "heal"), ["1/Life Charge x5"] * 2)
check("chargeable spreads to Look The Part", freq(run("monk", level=4, ltp=True), "heal"), ["1/Life Charge x3"] * 2)
check("not before it is chargeable", freq(run("monk", level=3, ltp=True), "heal"), ["1/Life"])
check("Medium", [freq(run("monk", ["6/medium"], ltp=True), a) for a in ("banish", "heal", "resurrect")],
      [["1/Life Charge x3"], ["1/Life Charge x3"] * 2, ["1/Refresh Charge x3"]])
check("Corruptor: all uses of Terror", freq(run("anti-paladin", ["6/corruptor"], ltp=True), "terror"), ["1/Life Charge x10"] * 2)
o = run("anti-paladin", ["6/infernal"])
check("Infernal", (freq(o, "fireball"), freq(o, "flame-blade"), "steal-life-essence" in abilities(o), o["equipment"]["shield_max_size"]),
      (["2 Balls / Unlimited"], ["2/Refresh Charge x5"], False, None))
o = run("warrior", ["6/marauder"], ltp=True)
check("Marauder", (freq(o, "insult"), freq(o, "ancestral-armor"), o["equipment"]["armor_max_points"], o["equipment"]["shield_max_size"]),
      (["1/Life Charge x5"] * 2, ["3/Refresh"], 4, "medium"))
o = run("warrior", ["6/juggernaut"])
check("Juggernaut", (abilities(o) - {"juggernaut"}, freq(o, "greater-harden")),
      ({"greater-harden", "scavenge", "insult", "shake-it-off", "harden-armor", "phoenix-tears"}, ["1/Life"]))
o = run("barbarian", ["6/raider"], ltp=True)
check("Raider", ("rage" in abilities(o), freq(o, "brutal-strike")), (False, ["1/Life Charge x3"] * 2))
o = run("archer", ["6/artificer", "1/poison-arrow", "1/pinning-arrow", "ltp/poison-arrow"], ltp=True)
check("Artificer", [freq(o, a) for a in ("pinning-arrow", "phase-arrow", "suppression-arrow", "poison-arrow", "mend")],
      [["1 Arrow / Unlimited", "3 Arrows / Unlimited"], ["2 Arrows / Unlimited"], ["2 Arrows / Unlimited"], [], ["2/Life Charge x3"]])
o = run("archer", ["6/sniper", "1/poison-arrow", "ltp/poison-arrow"], ltp=True)
check("Sniper", [freq(o, a) for a in ("poison-arrow", "phase-arrow", "mend")], [["1 Arrow / Life Charge x3"], ["1 Arrow / Life Charge x3"], ["1/Life Charge x5"] * 2])
check("Hunter follows the 4th level pick", (freq(run("scout", ["6/hunter", "4/hold-person"]), "hold-person"), freq(run("scout", ["6/hunter", "4/pinning-arrow"]), "pinning-arrow")),
      (["1/Life Charge x3"], ["2 Arrows / Unlimited"]))
check("Apex", abilities(run("scout", ["6/apex", "4/hold-person"])) - {"apex"},
      {"tracking", "heal", "release", "dispel-magic", "shadow-step", "adaptive-protection", "mend", "sleight-of-mind"})
check("Spy", (freq(run("assassin", ["6/spy"]), "blink"), run("assassin", ["6/spy"])["equipment"]["armor_max_points"]), (["2/Life Charge x3"], 0))
check("one Archetype", run("scout", ["6/hunter", "6/apex"])["legal"], False)
check("pick two of three", run("archer", ["1/poison-arrow", "1/pinning-arrow", "1/destruction-arrow"])["legal"], False)
check("Archetype needs 6th", run("scout", ["6/apex"], level=5)["legal"], False)
check("Look The Part pick needs Look The Part", run("archer", ["ltp/poison-arrow"])["legal"], False)

# every Archetype resolves, and for Magic Users taking two gives the same list in either order
for c in CLS.values():
    arch = [r["id"] for r in c["grants"] + c["purchases"] if r["category"] == "archetype"]
    for a in arch:
        out = X.resolve(D, {"class": c["id"], "level": 6, "look_the_part": True, "take": {a: 1}})
        check(f"{a} resolves", out["problems"], [])
    if c["kind"] == "magic-user":
        everything = {r["id"]: 1 for r in c["purchases"] if r["ability"] != "experienced" and r["id"] not in arch}
        for pair in itertools.combinations(arch, 2):
            res = []
            for flip in (1, -1):
                d2 = dict(D, modifiers=dict(D["modifiers"], modifiers=D["modifiers"]["modifiers"][::flip]))
                res.append({r["id"]: r for r in X.resolve(d2, {"class": c["id"], "level": 6, "take": {**everything, **{p: 1 for p in pair}}})["abilities"]})
            check(f"{pair} in either order", res[0] == res[1], True)

# the standard spell list format: the examples satisfy the schema and are legal, and naming a pick either way gives the same build
folder = os.path.join(X.ROOT, "data", "examples")
schema = Draft202012Validator(json.load(open(os.path.join(X.ROOT, "data", "schema", "v1", "spell-list.schema.json"))))
Draft202012Validator.check_schema(schema.schema)
for f in sorted(os.listdir(folder)):
    lst = json.load(open(os.path.join(folder, f)))
    build, problems = X.from_list(D, lst)
    check(f"{f} satisfies the schema", [e.message for e in schema.iter_errors(lst)], [])
    check(f"{f} is legal", problems + X.resolve(D, build)["problems"], [])
    ids = {a["id"]: a["ability_id"] for a in D["abilities"]["abilities"]}
    for way in ("AbilityId", "Row", "Ability"):
        picks = []
        for row, n in build["take"].items():
            _, level, slug = row.split("/")
            level = level if level == "ltp" else int(level)
            name = {"AbilityId": {"AbilityId": ids[slug], "Level": level, "Ability": "our own name for it"}, "Row": {"Row": row}, "Ability": {"Ability": slug, "Level": level}}[way]
            picks.append(dict(name, Count=n, Experienced=build["experienced"].count(row)))
        check(f"{f} by {way}", X.from_list(D, dict(lst, Picks=picks)), (build, []))
for bad in ({"Level": 7}, {"Edition": 8.08}, {"Picks": [{}]}, {"Picks": [{"Row": "Fireball"}]}, {"Picks": [{"AbilityId": "62"}]}, {"LookThePart": "yes"}):
    check(f"schema refuses {bad}", schema.is_valid(dict(lst, **bad)), False)
check("a name that is there twice needs a Level", len(X.from_list(D, dict(lst, Picks=[{"Ability": "Poison Arrow"}]))[1]), 1)

print(f"{count - fails}/{count} pass")
sys.exit(1 if fails else 0)
