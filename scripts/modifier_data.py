#!/usr/bin/env python3
"""Turn metadata/source/modifiers.json into the modifiers of data/<edition>/modifiers.json.

The source is written by hand: each change names the sentences it comes from and quotes frequencies as printed. This module parses
the quotes with the same code as the class pages and lists the class rows each change touches, so users need not evaluate selectors.
"""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import class_data as C, interop_data as I

SRC = os.path.join(I.ROOT, "metadata", "source", "modifiers.json")
SELECT = {"abilities", "types", "schools", "not_schools", "ranges", "per", "min_level", "max_level", "equipment", "except"}
PARAMS = {"lose": {"select"}, "gain": {"printed"}, "look_the_part": {"printed"}, "replace": {"select", "printed"},
          "set": {"select", "printed", "charge", "category", "range", "cost"}, "multiply": {"select", "field", "by"},
          "forbid_purchase": {"select"}, "equipment": {"allow_weapons", "forbid_weapons", "armor_max_points", "shield_max_size"}}


def matches(sel, r, a):
    """Does class row r of ability a (records from data/) fit the selector? Every key given must fit."""
    tests = {"abilities": lambda v: r["ability"] in v, "types": lambda v: a["type"] in v, "schools": lambda v: a["school"] in v,
             "not_schools": lambda v: a["school"] not in v, "ranges": lambda v: r["range"] in v,
             "per": lambda v: bool(r["frequency"]) and r["frequency"]["per"] in v, "min_level": lambda v: r["level"] >= v,
             "max_level": lambda v: r["level"] <= v, "equipment": lambda v: r["ability"].startswith("equipment-") == v,
             "except": lambda v: r["ability"] not in v}
    return all(tests[k](v) for k, v in sel.items())


def has_effect(ch, r):
    """Leave out rows a change cannot alter: always-on rows have no uses, and an Unlimited ability has nothing to Charge or double."""
    f = r["frequency"]
    if "charge" in ch:
        return bool(f) and f["per"] != "unlimited"
    if ch.get("field") == "uses":
        return bool(f) and (f["uses"] is not None or f["carry"] is not None)
    return True


def build(classes, abilities, sentences, frequency):
    """classes and abilities are data/ records; sentences {slug: {id: text}}; frequency converts a parsed frequency."""
    ab = {a["id"]: a for a in abilities}
    raw_ab = I.load_abilities()
    code = {k: c for k, _, c, _ in I.CLASSES}
    out = []
    for slug, src in json.load(open(SRC)).items():
        text = sentences[slug]
        owners = [c for c in classes if any(r["ability"] == slug for r in c["grants"] + c["purchases"])]
        rows = [r for c in owners for r in c["grants"] + c["purchases"] + c["look_the_part"]["grants"]]
        if not owners or set(src) - {"changes", "play_rules", "unclear"}:
            raise ValueError(f"{slug}: no class has it, or unknown keys")
        changes = []
        for ch in src["changes"]:
            where = f"{slug} {ch['op']} {ch['from']}"
            extra = set(ch) - PARAMS[ch["op"]] - {"op", "from", "option_group", "pick_rows"}
            if extra or set(ch.get("select", {})) - SELECT:
                raise ValueError(f"{where}: unknown keys {sorted(extra) or ch['select']}")
            d = dict(op=ch["op"], text=" ".join(text[s] for s in ch["from"]))
            if ch["op"] in ("gain", "look_the_part"):
                g = C._printed(ch["printed"], raw_ab, code[owners[0]["id"]], where)
                d["grant"] = dict(ability=g["ability"], category=g["category"], frequency=frequency(g["frequency"]),
                                  range=g["range"] or None, meta_magic=[m.lower() for m in g["meta"]])
            elif ch["op"] == "replace":
                m = re.fullmatch(r"(.+?) \((Self|Other|Touch)\) \((m|ex)\)", ch["printed"])
                d["with"] = dict(ability=C._ability(m.group(1), raw_ab, where)[0], range=m.group(2), category=C.CATEGORY[m.group(3)])
            elif ch["op"] == "set":
                v = d["values"] = {k: ch[k] for k in ("charge", "category", "range", "cost") if k in ch}
                if "printed" in ch:
                    tags = re.findall(r"\(([^)]*)\)", ch["printed"])
                    v["frequency"] = frequency(C.parse_frequency(re.sub(r"\([^)]*\)", "", ch["printed"]).strip()))
                    for t in tags:
                        if t in C.CATEGORY:
                            v["category"] = C.CATEGORY[t]
                        elif t in ("Self", "Other", "Touch"):
                            v["range"] = t
                        elif re.fullmatch(C.META, t):
                            v["meta_magic"] = [t.lower()]
                        else:
                            raise ValueError(f"{where}: unknown tag {t!r}")
            elif ch["op"] == "multiply":
                d.update(field=ch["field"], by=ch["by"])
            elif ch["op"] == "equipment":
                d.update({k: ch[k] for k in PARAMS["equipment"] if k in ch})
                d = {k: d[k] for k in ("op", "text", "allow_weapons", "forbid_weapons", "armor_max_points", "shield_max_size") if k in d}
            if "select" in ch:
                d["select"] = ch["select"]
                d["rows"] = [r["id"] for r in rows if matches(ch["select"], r, ab[r["ability"]]) and has_effect(ch, r)]
                if not d["rows"]:
                    raise ValueError(f"{where}: changes nothing")
            for k in ("option_group", "pick_rows"):
                if k in ch:
                    d[k] = ch[k]
            changes.append(d)
        out.append(dict(ability=slug, classes=[c["id"] for c in owners], order=1 if slug == "experienced" else 2, changes=changes,
                        play_rules=[text[s] for s in src.get("play_rules", [])], unclear=src.get("unclear", [])))
    return out
