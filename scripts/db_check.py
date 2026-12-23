#!/usr/bin/env python3
"""Load database/ork3/ into MariaDB the way the ORK would, and check the result.

  db_check.py             start a private MariaDB for the check, if mariadbd is installed
  ROP_DB_HOST=127.0.0.1 ROP_DB_PORT=3306 ROP_DB_USER=root ROP_DB_PASSWORD=... db_check.py
                          use a running server. A database named rop_check_<pid> is created and dropped; nothing else is touched.

Checks that the files load twice, that the tables hold exactly what data/<edition>/ says, that ids survive a reload, that an error
changes nothing, that two editions can sit side by side, and that every query in database/ork3/README.md runs and returns rows.
"""
import json, os, re, shutil, subprocess, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_sql as S, character as X

# ork_class as the ORK creates it: Attendance::_create_system_classes(), whose list has Color twice and starts at id 1
ORK_CLASSES = ["Anti-Paladin", "Archer", "Assassin", "Barbarian", "Bard", "Color", "Druid", "Healer", "Monk", "Monster", "Paladin", "Peasant", None,
               "Reeve", "Scout", "Warrior", "Wizard"]
ORK_CLASS = """CREATE TABLE ork_class (class_id int(11) NOT NULL AUTO_INCREMENT, name varchar(50) NOT NULL, active tinyint(1) NOT NULL DEFAULT '1',
PRIMARY KEY (class_id), UNIQUE KEY name (name)) ENGINE=MyISAM DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
""" + "INSERT INTO ork_class (class_id, name) VALUES " + ", ".join(f"({i}, '{n}')" for i, n in enumerate(ORK_CLASSES, 1) if n) + ";"
UNESCAPE = {"\\n": "\n", "\\t": "\t", "\\\\": "\\", "\\0": "\0"}
errors = []


def check(ok, message):
    if not ok:
        errors.append(message)


class Db:
    def __init__(self, args, env=None):
        client = shutil.which("mariadb") or shutil.which("mysql") or sys.exit("no mariadb or mysql client found")
        self.cmd, self.env, self.name = [client, "--no-defaults", *args, "--default-character-set=utf8mb4", "--batch"], dict(os.environ, **(env or {})), None

    def run(self, sql, fails=False):
        p = subprocess.run(self.cmd + ([self.name] if self.name else []), input=sql, capture_output=True, text=True, encoding="utf-8", env=self.env)
        if fails:
            return p.returncode != 0
        if p.returncode:
            raise RuntimeError(p.stderr.strip())
        return p.stdout

    def rows(self, sql):
        """Rows as dicts of strings; NULL is None."""
        lines = self.run(sql).splitlines()
        cell = lambda v: None if v == "NULL" else re.sub(r"\\[nt0\\]", lambda m: UNESCAPE[m.group(0)], v)
        head = lines[0].split("\t") if lines else []
        return [dict(zip(head, map(cell, l.split("\t")))) for l in lines[1:]]


class PrivateServer:
    def __enter__(self):
        server, install = shutil.which("mariadbd"), shutil.which("mariadb-install-db")
        if not (server and install):
            sys.exit("no MariaDB server: install mariadb-server, or set ROP_DB_HOST to use a running one")
        self.dir = tempfile.mkdtemp(prefix="rop-db-")
        data, sock = os.path.join(self.dir, "data"), os.path.join(self.dir, "s.sock")
        user = ["--user=root"] if os.geteuid() == 0 else []
        subprocess.run([install, "--no-defaults", f"--datadir={data}", "--auth-root-authentication-method=normal", "--skip-test-db", *user],
                       check=True, capture_output=True)
        self.log = open(os.path.join(self.dir, "log"), "w+")
        self.proc = subprocess.Popen([server, "--no-defaults", f"--datadir={data}", f"--socket={sock}", "--skip-networking",
                                      f"--pid-file={self.dir}/pid", *user], stdout=self.log, stderr=self.log)
        db = Db([f"--socket={sock}", "--user=root"])
        for _ in range(150):
            if not db.run("SELECT 1", fails=True):
                return db
            if self.proc.poll() is not None:
                break
            time.sleep(0.2)
        self.log.seek(0)
        message = self.log.read()[-1500:]
        self.__exit__()
        sys.exit("MariaDB did not start:\n" + message)

    def __exit__(self, *_):
        self.proc.terminate()
        self.proc.wait(30)
        self.log.close()
        shutil.rmtree(self.dir)


class RunningServer:
    def __enter__(self):
        e = os.environ
        return Db(["--protocol=tcp", f"--host={e['ROP_DB_HOST']}", f"--port={e.get('ROP_DB_PORT', '3306')}", f"--user={e.get('ROP_DB_USER', 'root')}"],
                  {"MYSQL_PWD": e.get("ROP_DB_PASSWORD", "")})

    def __exit__(self, *_):
        pass


def num(v):
    return None if v is None else int(v)


def group(rows, key):
    out = {}
    for r in rows:
        out.setdefault(r[key], []).append(r)
    return out


def read_back(db, version):
    """The data set rebuilt from the tables alone, in the shape of the JSON files."""
    ed = db.rows(f"SELECT * FROM ork_rop_edition WHERE version = '{version}'")[0]
    eid = ed["edition_id"]
    of_class = f"JOIN ork_rop_class c ON c.rop_class_id = x.rop_class_id WHERE c.edition_id = {eid}"
    weapons = group(db.rows(f"SELECT x.* FROM ork_rop_class_weapon x {of_class} ORDER BY x.rop_class_id, x.sort_order"), "rop_class_id")
    ability = {r["rop_ability_id"]: r for r in db.rows(f"SELECT * FROM ork_rop_ability WHERE edition_id = {eid} ORDER BY slug")}
    choices = group(db.rows(f"SELECT x.* FROM ork_rop_class_choice x {of_class} ORDER BY x.rop_class_id, x.sort_order"), "rop_class_id")
    choice_slug = {r["class_choice_id"]: r["slug"] for rs in choices.values() for r in rs}
    lines = group(db.rows(f"SELECT x.* FROM ork_rop_class_ability x {of_class} ORDER BY x.rop_class_id, x.source, x.sort_order"), "rop_class_id")

    def line(r):
        out = dict(id=r["slug"], ability=ability[r["rop_ability_id"]]["slug"], ability_id=num(ability[r["rop_ability_id"]]["ability_id"]), level=num(r["level"]), category=r["category"], range=r["range_text"],
                   frequency=dict(text=r["freq_text"], per=r["freq_per"], uses=num(r["freq_uses"]), charge=num(r["freq_charge"]),
                                  carry=dict(count=num(r["carry_count"]), unit=r["carry_unit"]) if r["carry_count"] else None) if r["freq_text"] else None)
        if r["source"] == "purchase":
            return dict(out, cost=num(r["cost"]), max=num(r["max_purchases"]))
        out["meta_magic"] = [m for m in ("ambulant", "swift") if r["is_" + m] == "1"]
        return dict(out, choice=choice_slug.get(r["class_choice_id"])) if r["source"] == "class" else out

    classes, class_slug = [], {}
    for c in db.rows(f"SELECT * FROM ork_rop_class WHERE edition_id = {eid} ORDER BY sort_order"):
        cid, by = c["rop_class_id"], group(lines[c["rop_class_id"]], "source")
        class_slug[cid] = c["slug"]
        part = lambda s: [line(r) for r in by.get(s, [])]
        classes.append(dict(
            id=c["slug"], name=c["name"], kind=c["kind"], description=c["description"], examples=c["examples"],
            garb=dict(text=c["garb_text"], sash_color=c["sash_color"]),
            requirement=dict(text=c["requirement_text"], min_level_in_any_class=num(c["requirement_min_level"])) if c["requirement_text"] else None,
            equipment=dict(armor_max_points=num(c["armor_max_points"]), shield_max_size=c["shield_max_size"], weapons=[w["weapon"] for w in weapons[cid]]),
            look_the_part=dict(text=c["ltp_text"], magic_points=num(c["ltp_magic_points"]), choose=num(c["ltp_choose"]), grants=part("look_the_part")),
            grants=part("class"), purchases=part("purchase"), printed_pages=c["printed_pages"], source_file=c["source_file"],
            choices=[dict(id=x["slug"], level=num(x["level"]), choose=num(x["choose_count"]), optional=x["is_optional"] == "1",
                          options=[r["slug"] for r in by["class"] if r["class_choice_id"] == x["class_choice_id"]]) for x in choices.get(cid, [])]))

    mods = db.rows(f"SELECT m.* FROM ork_rop_modifier m JOIN ork_rop_ability a ON a.rop_ability_id = m.rop_ability_id WHERE a.edition_id = {eid} ORDER BY a.slug")
    mod_classes = group(db.rows("SELECT * FROM ork_rop_modifier_class"), "modifier_id")
    effects = group(db.rows("SELECT * FROM ork_rop_modifier_effect ORDER BY modifier_id, sort_order"), "modifier_id")
    notes = group(db.rows("SELECT * FROM ork_rop_modifier_note ORDER BY modifier_id, sort_order"), "modifier_id")
    effect_rows = group(db.rows("SELECT x.modifier_effect_id, r.slug FROM ork_rop_modifier_effect_row x JOIN ork_rop_class_ability r "
                                "ON r.class_ability_id = x.class_ability_id"), "modifier_effect_id")
    modifiers, granted = [], {}
    for m in mods:
        changes = []
        in_classes = [class_slug[x["rop_class_id"]] for x in mod_classes[m["modifier_id"]]]
        for e in effects.get(m["modifier_id"], []):
            ch = dict(json.loads(e["settings"]), op=e["op"], text=e["rule_text"])
            if e["option_group"]:
                ch["option_group"] = e["option_group"]
            if e["pick_rows"]:
                ch["pick_rows"] = num(e["pick_rows"])
            if "select" in ch:
                ch["rows"] = [r["slug"] for r in effect_rows.get(e["modifier_effect_id"], [])]
            given = ch.get("grant") or ch.get("with")
            check(e["rop_ability_id"] == (given and next(i for i, a in ability.items() if a["slug"] == given["ability"])), f"{m}: effect rop_ability_id and settings disagree")
            changes.append(ch)
        note = lambda t: [n["body"] for n in notes.get(m["modifier_id"], []) if n["type"] == t]
        modifiers.append(dict(ability=ability[m["rop_ability_id"]]["slug"], ability_id=num(ability[m["rop_ability_id"]]["ability_id"]), classes=in_classes, order=num(m["apply_order"]), changes=changes,
                              play_rules=note("play_rule"), unclear=note("unclear")))

    abilities = [dict(id=a["slug"], ability_id=num(a["ability_id"]), name=a["name"], kind=a["kind"], type=a["type"], school=a["school"], range=a["range_text"],
                      incantation=dict(text=a["incantation_text"], repetitions=num(a["incantation_repeat"]), raw=a["incantation_raw"]) if a["incantation_raw"] else None,
                      materials=dict(text=a["material_text"], kind=a["material_kind"], colors=json.loads(a["material_colors"])) if a["material_text"] else None,
                      effect=a["effect"], limitations=a["limitations"], note=a["note"], printed_page=num(a["printed_page"]), source_file=a["source_file"])
                 for a in ability.values()]
    return dict(edition=dict(id=ed["version"], name=ed["name"], date=ed["release_date"]), schema_version=ed["data_version"], copyright=ed["copyright"],
                magic_points=dict(points_per_level=num(ed["points_per_level"]), unused_points_roll_down=ed["points_roll_down"] == "1", text=ed["points_text"]),
                chargeable_spreads=dict(text=ed["charge_spreads_text"]), classes=classes, abilities=abilities, modifiers=modifiers)


# Kept out of the tables on purpose; database/ork3/README.md says why
NOT_LOADED = {"classes": {"$schema", "class_levels", "source_conflicts"}, "ability": {"open_questions", "granted_by_archetypes"}}


def expected(data):
    c, m = data["classes"], data["modifiers"]
    head = {k: v for k, v in c.items() if k not in NOT_LOADED["classes"]}
    return dict(head, chargeable_spreads=m["chargeable_spreads"], modifiers=m["modifiers"],
                abilities=[{k: v for k, v in a.items() if k not in NOT_LOADED["ability"]} for a in data["abilities"]["abilities"]])


def differences(a, b, where=""):
    """Paths where two values differ. Row lists in modifiers have no order."""
    if isinstance(a, dict) and isinstance(b, dict):
        return [d for k in sorted(a.keys() | b.keys()) for d in
                (differences(a[k], b[k], f"{where}/{k}") if k in a and k in b else [f"{where}/{k} is only in the {'data' if k in a else 'tables'}"])]
    if isinstance(a, list) and isinstance(b, list):
        if where.endswith(("/rows", "/classes")) and all(isinstance(x, str) for x in a + b):
            a, b = sorted(a), sorted(b)
        if len(a) == len(b):
            return [d for i, (x, y) in enumerate(zip(a, b)) for d in differences(x, y, f"{where}/{x.get('id', x.get('ability', i)) if isinstance(x, dict) else i}")]
        return [f"{where}: {len(a)} in the data, {len(b)} in the tables"]
    return [] if type(a) is type(b) and a == b else [f"{where}: {a!r} in the data, {b!r} in the tables"]


def same(db, want, when, version):
    diff = differences(want, read_back(db, version))
    check(not diff, f"{when}: {len(diff)} differences, e.g. " + "; ".join(diff[:3]))


STABLE = {"ork_rop_edition": ("edition_id", "version"), "ork_rop_class": ("rop_class_id", "slug"), "ork_rop_ability": ("rop_ability_id", "slug"),
          "ork_rop_class_choice": ("class_choice_id", "slug"), "ork_rop_class_ability": ("class_ability_id", "slug")}


def ids(db):
    return {t: {(r[k], r[s]) for r in db.rows(f"SELECT {k}, {s} FROM {t}")} for t, (k, s) in STABLE.items()}


def run(db, data, schema, seed):
    version, want = data["classes"]["edition"]["id"], expected(data)
    loose = "SET GLOBAL sql_mode = '';\n" if isinstance(db.server, PrivateServer) else ""       # how the ORK runs its database
    db.run(loose + ORK_CLASS)
    db.run(schema)
    unlinked = db.run(seed)
    check(not unlinked.strip(), f"classes not found in ork_class: {unlinked.split()[1:]}")
    same(db, want, "after loading", version)
    links = {r["name"]: r["ork_name"] for r in db.rows("SELECT r.name, c.name AS ork_name FROM ork_rop_class r JOIN ork_class c ON c.class_id = r.class_id")}
    check(len(links) == len(want["classes"]) and all(k == v for k, v in links.items()), "a class points at the wrong ork_class row")
    check(db.rows("SELECT is_current FROM ork_rop_edition") == [{"is_current": "1"}], "the first edition loaded is not current")

    before = ids(db)
    db.run(schema + seed)
    same(db, want, "after loading twice", version)
    check(ids(db) == before, "ids changed when the data was loaded again")

    # The rules change: text and costs differ, a row is new to the data, other rows are gone from it
    db.run("UPDATE ork_rop_ability SET effect = 'old text', note = NULL WHERE slug = 'heal'; UPDATE ork_rop_ability SET slug = 'old-name', name = 'Old Name' WHERE slug = 'banish'; UPDATE ork_rop_class_ability SET cost = 9, freq_uses = 7;"
           "UPDATE ork_rop_class_choice SET choose_count = 3; UPDATE ork_rop_class SET armor_max_points = 9, class_id = NULL;"
           "INSERT INTO ork_rop_ability (edition_id, ability_id, slug, name, kind, type, school, effect, source_file)"
           " SELECT edition_id, 60000, 'gone', 'Gone', 'ability', 'Verbal', 'Death', 'x', 'x' FROM ork_rop_edition;"
           "INSERT INTO ork_rop_class_ability (rop_class_id, rop_ability_id, slug, source, sort_order, level, category)"
           " SELECT rop_class_id, rop_ability_id, 'bard/1/gone', 'purchase', 99, 1, 'magical' FROM ork_rop_class c JOIN ork_rop_ability a ON a.slug = 'gone' WHERE c.slug = 'bard';"
           "DELETE FROM ork_rop_class_ability WHERE slug = 'bard/1/heal' OR slug = 'wizard/1/banish';")
    db.run(seed)
    same(db, want, "after loading over older data", version)
    now = ids(db)
    lost = {t: len(before[t] - now[t]) for t in before if before[t] - now[t]}
    deleted = sum(s in ("bard/1/heal", "wizard/1/banish") for _, s in before["ork_rop_class_ability"])
    check(lost == {"ork_rop_class_ability": deleted}, f"ids changed for rows that were still there: {lost}")

    # An error just before the end leaves everything as it was
    check(seed.count("\nCOMMIT;\n") == 1, "the data file is not one transaction")
    changed = seed.replace("Target", "Tarjet").replace("\nCOMMIT;\n", "\nSELECT * FROM no_such_table;\nCOMMIT;\n")
    check(db.run(changed, fails=True), "a broken data file loaded without an error")
    same(db, want, "after a failed load", version)
    check(ids(db) == now, "a failed load changed ids")

    # A value that does not fit is an error, even though the ORK runs without strict mode
    check(db.run(seed.replace("'White strip'", lit_long, 1), fails=True), "a value too long for its column was cut short without an error")
    same(db, want, "after a value that does not fit", version)

    # A row the rules dropped, but a player's saved list still points at
    db.run("INSERT INTO ork_rop_class_ability (rop_class_id, rop_ability_id, slug, source, sort_order, level, category)"
           " SELECT rop_class_id, rop_ability_id, 'bard/1/gone', 'purchase', 99, 1, 'magical' FROM ork_rop_class c JOIN ork_rop_ability a ON a.slug = 'heal' WHERE c.slug = 'bard';"
           "CREATE TABLE saved (class_ability_id INT UNSIGNED NOT NULL, FOREIGN KEY (class_ability_id) REFERENCES ork_rop_class_ability (class_ability_id)) ENGINE=InnoDB;"
           "INSERT INTO saved SELECT class_ability_id FROM ork_rop_class_ability WHERE slug = 'bard/1/gone';")
    check(db.run(seed, fails=True), "a row in use was deleted")
    check(len(db.rows("SELECT * FROM saved JOIN ork_rop_class_ability USING (class_ability_id)")) == 1, "a row in use did not survive the load")
    db.run("DROP TABLE saved;" + seed)
    same(db, want, "after releasing a row in use", version)

    # A second edition beside the first
    at = f"SET @rop_version = {S.lit(version)};"
    check(seed.count(at) == 1, "the edition is not set in one place")
    db.run(seed.replace(at, "SET @rop_version = '99.1';"))
    same(db, want, "after loading a second edition", version)
    same(db, dict(want, edition=dict(want["edition"], id="99.1")), "the second edition", "99.1")
    check(now[t := "ork_rop_ability"] <= ids(db)[t], "a second edition changed the first one's ids")
    check(db.rows("SELECT version FROM ork_rop_edition WHERE is_current = 1") == [{"version": version}], "a second edition became current by itself")
    # The same ability with new rules: found by its Amtgard ID in both editions, and the old rules are untouched
    db.run("UPDATE ork_rop_ability a JOIN ork_rop_edition e USING (edition_id) SET a.effect = 'New rules', a.slug = 'big-fireball', a.name = 'Big Fireball' "
           "WHERE e.version = '99.1' AND a.slug = 'fireball';")
    fireball = next(a for a in want["abilities"] if a["id"] == "fireball")
    both = db.rows("SELECT e.version, a.name, a.effect FROM ork_rop_ability a JOIN ork_rop_edition e USING (edition_id) "
                   f"WHERE a.ability_id = {fireball['ability_id']} ORDER BY e.edition_id")
    check(both == [dict(version=version, name="Fireball", effect=fireball["effect"]), dict(version="99.1", name="Big Fireball", effect="New rules")],
          f"an ability is not the same in two editions: {both}")
    same(db, want, "after changing an ability in the second edition", version)
    db.run("DELETE FROM ork_rop_edition WHERE version = '99.1';")
    same(db, want, "after deleting the second edition", version)
    counts = {t: db.rows(f"SELECT COUNT(*) AS n FROM {t}")[0]["n"] for t in re.findall(r"^CREATE TABLE IF NOT EXISTS (\w+)", schema, re.M)}

    readme = open(os.path.join(S.OUT, "README.md"), encoding="utf-8").read()
    queries = re.findall(r"```sql\n(.*?)```", readme, re.S)
    check(queries, "no queries found in database/ork3/README.md")
    for q in queries:
        try:
            check(db.rows(q), f"README query returns no rows: {q.strip().splitlines()[0]}")
        except RuntimeError as e:
            check(False, f"README query fails: {e}")
    db.run("DELETE FROM ork_rop_edition;")
    left = [t for t in counts if db.rows(f"SELECT COUNT(*) AS n FROM {t}")[0]["n"] != "0"]
    check(not left, f"deleting the edition left rows in {left}")
    return counts, len(queries)


lit_long = S.lit("x" * 300)


if __name__ == "__main__":
    data = X.load()
    schema, seed = (open(p, encoding="utf-8").read() for p in (S.SCHEMA, S.path(data)))
    check(seed == S.build(data), "the data file is out of date; run scripts/build_sql.py")
    server = RunningServer() if os.environ.get("ROP_DB_HOST") else PrivateServer()
    with server as db:
        db.server, name = server, f"rop_check_{os.getpid()}"
        version = db.rows("SELECT VERSION() AS v")[0]["v"]
        db.run(f"CREATE DATABASE {name} CHARACTER SET utf8mb4;")
        db.name = name
        try:
            counts, queries = run(db, data, schema, seed)
        finally:
            db.run(f"DROP DATABASE {name};")
    for e in errors:
        print("ERROR", e)
    print(f"{version}: {len(counts)} tables, " + ", ".join(f"{n} {t.removeprefix('ork_rop_')}" for t, n in counts.items()) + f"; {queries} README queries")
    print(f"{len(errors)} problems")
    sys.exit(1 if errors else 0)
