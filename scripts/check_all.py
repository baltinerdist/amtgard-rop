#!/usr/bin/env python3
"""Run every check that does not need the rulebook PDF. GitHub runs this on each push (.github/workflows/checks.yml).

  check_all.py            everything (pip install jsonschema; MariaDB for the database check)
  check_all.py --no-db    skip the database check

Generated files are rebuilt in a temporary copy and compared with the ones here, so nothing in the working folder changes.
Not covered: gen_abilities.py, verify_abilities.py and verify_prose.py compare with the PDF, which is not in the repository.
"""
import os, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHECKS = ["lint_corpus.py", "meta_check.py", "data_check.py", "character_test.py"]
# In order: later ones read what earlier ones write. meta_acceptance.py is also a test
GENERATORS = ["gen_interop.py", "gen_indexes.py", "meta_build.py", "meta_acceptance.py", "build_meta_explorer.py", "build_viewer_data.py", "build_viewer.py",
              "build_chord.py", "build_data.py", "build_sql.py"]


def run(root, script):
    """(passed, report)"""
    p = subprocess.run([sys.executable, os.path.join(root, "scripts", script)], cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    report = f"{'FAIL' if p.returncode else 'ok  '} {script}"
    if p.returncode:
        report += "\n     " + p.stdout.strip()[-3000:].replace("\n", "\n     ")
    return p.returncode == 0, report


def git(*args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


def generated_files():
    """Run the generators in a copy; report every file that comes out different."""
    with tempfile.TemporaryDirectory(prefix="rop-check-") as tmp:
        for f in git("ls-files", "-z", "--cached", "--others", "--exclude-standard", cwd=ROOT).split("\0"):
            if f and os.path.exists(os.path.join(ROOT, f)):
                os.makedirs(os.path.dirname(os.path.join(tmp, f)), exist_ok=True)
                shutil.copy2(os.path.join(ROOT, f), os.path.join(tmp, f))
        git("init", "-q", cwd=tmp)
        git("add", "-A", cwd=tmp)
        results = [run(tmp, g) for g in GENERATORS]
        changed = [l[3:] for l in git("status", "--porcelain", "--untracked-files=all", cwd=tmp).splitlines() if l[1] != " "]
    lines = [report for _, report in results] + [f"{'FAIL' if changed else 'ok  '} generated files are up to date"] + [f"     {f}" for f in changed[:20]]
    if changed:
        lines.append(f"     {len(changed)} out of date: run the generators and commit the result. Never edit these files by hand.")
    return all(ok for ok, _ in results) and not changed, "\n".join(lines)


if __name__ == "__main__":
    checks = CHECKS + ([] if "--no-db" in sys.argv else ["db_check.py"])
    with ThreadPoolExecutor(4) as pool:                      # none of them writes to the repository
        jobs = [pool.submit(generated_files)] + [pool.submit(run, ROOT, c) for c in checks]
        failed = 0
        for job in jobs:
            ok, report = job.result()
            print(report, flush=True)
            failed += not ok
    print(f"{failed} failed" if failed else "all checks passed")
    sys.exit(1 if failed else 0)
