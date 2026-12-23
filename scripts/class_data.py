#!/usr/bin/env python3
"""Structured class records, read from rules/classes/*.md. The one place class rows are parsed for data output.

load() returns one record per playable class (8 martial, 4 Magic User). Every printed row stays its own row: Scout's Heal at 2nd
and Heal at 5th are two grants, never one merged entry. Row ids are '<class>/<level>/<ability>' ('<class>/ltp/<ability>' for
Look The Part) and are unique within an edition.
Consumers: scripts/meta_source.py (metadata/abilities.json) and scripts/build_data.py (data/<edition>/).
Anything that cannot be parsed raises, so a rulebook change can never silently drop a row.
"""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import interop_data as I

NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
CATEGORY = {"T": "trait", "ex": "extraordinary", "m": "magical", "A": "archetype"}
WEAPONS = {"all melee": "all-melee", "dagger": "dagger", "short": "short", "long": "long", "magic staff": "magic-staff", "bow": "bow",
           "javelins": "javelin", "light thrown": "light-thrown", "heavy thrown": "heavy-thrown", "rocks": "rock"}
META = r"Ambulant|Swift"


def parse_frequency(f):
    """'1/Refresh Charge x10' -> {uses:1, per:'refresh', charge:10}; '2 Balls / Unlimited' -> {uses:2, unit:'balls', per:'unlimited'}."""
    f = (f or "").strip()
    out = dict(raw=f, uses=None, per=None, charge=None, unit=None)
    if not f or f == "-":
        return out
    m = re.search(r"Charge x(\d+)", f)
    if m:
        out["charge"] = int(m.group(1))
    m = re.match(r"(\d+)\s*(Balls?|Arrows?)\s*/\s*(Unlimited|Life|Refresh)", f, re.I)
    if m:
        out.update(uses=int(m.group(1)), unit=m.group(2).lower().rstrip("s") + "s", per=m.group(3).lower())
        return out
    m = re.match(r"(\d+)\s*/\s*(Life|Refresh|Game)", f, re.I)
    if m:
        out.update(uses=int(m.group(1)), per=m.group(2).lower())
        return out
    if f.lower().startswith("unlimited"):
        out["per"] = "unlimited"
    return out


def _int(s, where):
    s = s.strip()
    if s in ("", "-"):
        return None
    if not s.isdigit():
        raise ValueError(f"{where}: expected a number or '-', got {s!r}")
    return int(s)


def _field(text, name, required=True):
    """'**Garb:** ...' as a paragraph or list item, or a plain 'Examples: ...' line."""
    m = re.search(r"^(?:- )?(?:\*\*)?" + name + r":(?:\*\*)?[ \t]*(.*)$", text, re.M)
    if not m:
        if required:
            raise ValueError(f"no {name!r} field")
        return None
    return m.group(1).strip()


def _ability(s, ab, where):
    """(slug, title) of the ability a printed row starts with; longest title wins, so 'Poison Arrow' is not 'Poison'."""
    m = re.match(r"Immune to (\w+)", s)
    if m:
        return "immune-to-" + m.group(1).lower(), m.group(0)
    for k in sorted(ab, key=lambda k: -len(ab[k]["title"])):
        if re.match(re.escape(ab[k]["title"]) + r"(?![\w-])", s, re.I):
            return k, ab[k]["title"]
    raise ValueError(f"{where}: no ability matches {s!r}")


def _printed(s, ab, code, where):
    """Parse 'Name (Range) Frequency (Category) (Notes)'."""
    slug, title = _ability(s, ab, where)
    rest = s[len(title):]
    tags = re.findall(r"\(([^)]*)\)", rest)
    cat = [CATEGORY[t] for t in tags if t in CATEGORY]
    unknown = [t for t in tags if t not in CATEGORY and not re.fullmatch(META + "|Self|Other|Touch", t)]
    if len(cat) != 1 or unknown:
        raise ValueError(f"{where}: cannot read the tags of {s!r}")
    a = ab.get(slug, {})
    rng = next((t for t in tags if t in ("Self", "Other", "Touch")), None) or I.class_range(a.get("Range", ""), code)
    freq = re.sub(r"\([^)]*\)", " ", rest)
    freq = re.sub(r"\s+", " ", freq).strip(" -")
    fq = parse_frequency(freq)
    if (fq["per"] is None) != (cat[0] in ("trait", "archetype")):
        raise ValueError(f"{where}: unexpected frequency {freq!r} in {s!r}")
    return dict(ability=slug, name=title, category=cat[0], frequency=fq, range=rng or "", meta=[t for t in tags if re.fullmatch(META, t)])


def _pick(label, where):
    m = re.match(r"Pick (one|two|three)\b", label, re.I)
    if not m:
        raise ValueError(f"{where}: cannot read choice {label!r}")
    return NUM[m.group(1).lower()]


def _unique(rows, where):
    ids = [r["id"] for r in rows]
    if len(ids) != len(set(ids)):
        raise ValueError(f"{where}: duplicate row ids {sorted(i for i in ids if ids.count(i) > 1)}")


def _martial(c, text, ab):
    grants, choices = [], {}
    for level, group, s in I._martial_rows(text):
        where = f"{c['name']} {level}"
        g = _printed(s, ab, c["code"], where)
        g = dict(id=f"{c['id']}/{level}/{g['ability']}", level=level, choice=None, option="", **g)
        if g["category"] == "archetype":                 # always the class's one optional pick, however the heading is laid out
            key, choose, optional = f"{c['id']}/{level}/archetype", 1, True
        elif group:
            key, choose, optional = f"{c['id']}/{level}/pick", _pick(group, where), False
            g["option"] = group
        else:
            key = None
        if key:
            g["choice"] = key
            choices.setdefault(key, dict(id=key, level=level, choose=choose, optional=optional, options=[]))["options"].append(g["id"])
        grants.append(g)
    return grants, list(choices.values())


def _spell_table(c, text, ab):
    rows, level = [], None
    for line in text[text.index("## Spell List"):].splitlines():
        h = re.match(r"### (\d)(?:st|nd|rd|th) Level", line)
        if h:
            level = int(h.group(1))
        if not line.startswith("|"):
            continue
        x = [I.clean(v) for v in line.strip().strip("|").split("|")]
        if x[0] == "Name" or set("".join(x)) <= set("-: "):
            continue
        where = f"{c['name']} {level} {x[0]}"
        if len(x) != 7 or level is None:
            raise ValueError(f"{where}: bad spell table row")
        slug = I.slug(x[0])
        if slug not in ab:
            raise ValueError(f"{where}: no ability file")
        typ, fq = ab[slug]["Type"], parse_frequency(x[3])
        cat = {"Trait": "trait", "Archetype": "archetype"}.get(typ, "magical")
        cost = _int(x[1], where)
        if cost is None or (fq["per"] is None) != (cat != "magical"):
            raise ValueError(f"{where}: missing cost or unexpected frequency {x[3]!r}")
        rows.append(dict(id=f"{c['id']}/{level}/{slug}", level=level, ability=slug, name=x[0], cost=cost, max=_int(x[2], where),
                         category=cat, school=x[5], frequency=dict(fq, raw="" if x[3] == "-" else x[3]), range="" if x[6] == "-" else x[6]))
    return rows


def _look_the_part(c, text, ab):
    first = _field(text, "Look The Part")
    m = re.match(r"(\d+) extra magic points? at the \w+'s highest level", first)
    if m:
        return dict(text=first, magic_points=int(m.group(1)), choose=None, grants=[])
    where = f"{c['name']} Look The Part"
    m = re.match(r"(Pick one)(?: Ability)?:\s*(.*)$", first, re.I)
    if not m:
        rows, choose, raw = [first], None, first
    elif m.group(2):                                      # 'Pick One Ability: A, B, C; <shared frequency>'
        names, tail = m.group(2).split(";")
        rows, choose, raw = [f"{n.strip()} {tail.strip()}" for n in names.split(",")], 1, first
    else:                                                 # 'Pick one:' followed by an indented list
        block = text[text.index(first, text.index("Look The Part")) + len(first):]
        rows = re.match(r"\n((?:  - .*\n)+)", block).group(1)
        rows = [r.strip()[2:] for r in rows.splitlines()]
        choose, raw = 1, first + " " + "; ".join(rows)
    grants = []
    for s in rows:
        g = _printed(s, ab, c["code"], where)
        grants.append(dict(id=f"{c['id']}/ltp/{g['ability']}", level=1, **g))
    return dict(text=raw, magic_points=None, choose=choose, grants=grants)


def _list(raw, table, where):
    if raw == "None":
        return []
    out = []
    for w in raw.split(","):
        if w.strip().lower() not in table:
            raise ValueError(f"{where}: unknown {w.strip()!r}")
        out.append(table[w.strip().lower()])
    return out


def load(ab=None):
    ab = ab or I.load_abilities()
    out = []
    for key, name, code, kind in I.CLASSES:
        text = open(os.path.join(I.CL, key + ".md")).read()
        c = dict(id=key, name=name, code=code, kind="magic-user" if kind == "magic" else "martial")
        body = text.split("\n# ", 1)[1]
        c["description"] = body.split("\n")[2].strip()
        c["examples"], c["garb"] = _field(text, "Examples"), _field(text, "Garb")
        c["sash_color"] = re.match(r"(.+?) sash\b", c["garb"]).group(1).lower()
        req = _field(text, "Requirements", required=False)
        m = re.fullmatch(r"Must be (\d)th level in at least one class\.", req or "")
        if req and not m:
            raise ValueError(f"{name}: cannot read requirement {req!r}")
        c["requirement"] = dict(text=req, min_level_in_any_class=int(m.group(1))) if req else None
        armor, shield = _field(text, "Armor"), _field(text, "Shields")
        c["armor_max"] = 0 if armor == "None" else int(re.fullmatch(r"(\d+)pts?", armor).group(1))
        if shield not in ("None", "Small", "Medium", "Large"):
            raise ValueError(f"{name}: unknown shield {shield!r}")
        c["shield_max"] = None if shield == "None" else shield.lower()
        c["weapons"] = _list(_field(text, "Weapons"), WEAPONS, name)
        c["look_the_part"] = _look_the_part(c, text, ab)
        c["grants"], c["choices"] = _martial(c, text, ab) if kind == "martial" else ([], [])
        c["purchases"] = _spell_table(c, text, ab) if kind == "magic" else []
        _unique(c["grants"] + c["purchases"] + c["look_the_part"]["grants"], name)
        c["printed_pages"] = re.search(r"^printed_pages?: (.*)$", text, re.M).group(1)
        c["source_file"] = f"rules/classes/{key}.md"
        out.append(c)
    return out


def archetype_grants(classes, ab):
    """{(class name, ability slug): [archetype slug]} for abilities a class only gets by taking an archetype
    ('Gain X', 'Replace Y with X'), from the reviewed records in metadata/source/records/."""
    by_title = {a["title"]: s for s, a in ab.items()}
    out = {}
    for c in classes:
        for r in c["grants"] + c["purchases"]:
            if r["category"] != "archetype":
                continue
            rec = json.load(open(os.path.join(I.ROOT, "metadata", "source", "records", r["ability"] + ".json")))
            for e in rec["effects"]:
                t = {"ability.grant": "ability", "ability.replace": "with"}.get(e["kind"])
                if t:
                    out.setdefault((c["name"], by_title[e["params"][t]]), []).append(r["ability"])
    return out


def header_conflicts(classes, ab, granted):
    """Where an ability's own header contradicts the class page. The class page wins in the data.
    Headers print the first level a class gets an ability, and level 6 for archetype-only abilities, so a header level is a
    conflict only when the class page has the ability at no such level."""
    printed = {}
    for c in classes:
        for r in c["grants"] + c["purchases"] + c["look_the_part"]["grants"]:
            printed.setdefault((c["name"], r["ability"]), set()).add(r["level"])
    out = []
    for sl, a in sorted(ab.items()):
        for item in a["avail"]:
            cls, lv = item.rsplit(" ", 1)
            table = printed.get((cls, sl), set())
            if int(lv) not in table and not (int(lv) == 6 and (cls, sl) in granted):
                out.append(dict(cls=cls, ability=sl, class_page_levels=sorted(table), ability_header_level=int(lv)))
    return out


if __name__ == "__main__":
    for c in load():
        print(f"{c['name']:13} armor {c['armor_max']} shield {c['shield_max']} {c['weapons']} sash={c['sash_color']} "
              f"grants={len(c['grants'])} choices={[(x['choose'], len(x['options'])) for x in c['choices']]} purchases={len(c['purchases'])}")
        print("   LTP", c["look_the_part"]["magic_points"], c["look_the_part"]["choose"], [(g["name"], g["frequency"]["raw"], g["category"], g["meta"]) for g in c["look_the_part"]["grants"]])
