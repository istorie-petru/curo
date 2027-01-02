"""Grades every law and principle of docs/laws.md from five yes-or-no facts (docs/grades.md): the guard's kind, whether CI runs it,
whether it passes now, whether it covers all of it and whether it carries known breaks. Reads the table in docs/grades.md.

    uv run python scripts/grade_laws.py            prints the grades
    uv run python scripts/grade_laws.py --write    also writes them into the table's Grade column
    uv run python scripts/grade_laws.py --check    fails when a law is below the grade the table holds
    --no-scripts                                   does not run the hand scripts (measure.py takes minutes); they count as not passing
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

WEBAPP = Path(__file__).resolve().parents[1]
ROOT = WEBAPP.parent
GRADES = ROOT / "docs" / "grades.md"
CI = ROOT / ".github" / "workflows" / "ci.yml"
LETTERS = {6: "A", 5: "B", 4: "C", 3: "D", 2: "D", 1: "F", 0: "F"}
ORDER = "ABCDF"
ROW = re.compile(r"^\| ((?:L|Q)[0-9.]+) \|([^|]*)\|([^|]*)\|([^|]*)\|([^|]*)\|$")
# Hand scripts the grader can run on its own; anything else needs a person or a preview and counts as not passing.
# A rule about how the work is done (run check.sh, fix a flaky test, look at a kit change) has no code to test: like L8 it is
# graded by incidents, and its row says so in the Guard column.
INCIDENTS = "incidents"
RUNNABLE = {"scripts/measure.py": ["scripts/measure.py", "--check"]}


def rows(text: str) -> list[dict]:
    out = []
    for line in text.splitlines():
        m = ROW.match(line)
        if m:
            law, guard, whole, known, grade = (g.strip() for g in m.groups())
            out.append({"law": law, "guard": guard.split(), "all": whole == "yes", "known": known, "grade": grade, "line": line})
    return out


def test_files(table: list[dict]) -> list[str]:
    return sorted({g for r in table for g in r["guard"] if g.startswith("tests/")})


def run_tests(files: list[str]) -> dict[str, bool]:
    """Each test file's result from one pytest run (side by side when pytest-xdist is there)."""
    if not files:
        return {}
    with tempfile.TemporaryDirectory() as tmp:
        report = Path(tmp) / "report.xml"
        env = {**os.environ, "PYTHONPATH": "src"}
        subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-n", "4", f"--junitxml={report}", *files],
                       cwd=WEBAPP, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        failed: set[str] = set()
        seen: set[str] = set()
        if report.exists():
            for case in ET.parse(report).iter("testcase"):
                name = (case.get("classname") or "").replace(".", "/")
                path = next((f for f in files if name.startswith(f[:-3])), None)
                if path:
                    seen.add(path)
                    if case.find("failure") is not None or case.find("error") is not None:
                        failed.add(path)
    return {f: f in seen and f not in failed for f in files}


def run_script(guard: list[str], enabled: bool) -> bool:
    command = RUNNABLE.get(guard[0]) if guard else None
    if not (enabled and command):
        return False
    env = {**os.environ, "PYTHONPATH": "src"}
    return subprocess.run([sys.executable, *command], cwd=WEBAPP, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                          check=False).returncode == 0


def known_breaks(name: str) -> int:
    if not name:
        return 0
    path = WEBAPP / name
    if not path.exists():
        return 0
    text = path.read_text(encoding="utf-8").strip()
    if path.suffix == ".json":
        data = json.loads(text or "{}")
        return len(data)
    return len([line for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")])


def grade(row: dict, passed: dict[str, bool], scripts_ok: dict[str, bool], ci_text: str) -> tuple[int, dict]:
    guard = row["guard"]
    tests = [g for g in guard if g.startswith("tests/")]
    if tests:
        kind, in_ci, passes = 2, "pytest" in ci_text, all(passed.get(t, False) for t in tests)
    elif guard:
        kind, in_ci, passes = 1, Path(guard[0]).name in ci_text, scripts_ok.get(" ".join(guard), False)
    else:
        kind, in_ci, passes = 0, False, False
    facts = {"guard": kind, "ci": int(bool(guard) and in_ci), "passes": int(bool(guard) and passes),
             "all": int(bool(guard) and row["all"]), "exceptions": int(bool(guard) and known_breaks(row["known"]) == 0)}
    return sum(facts.values()), facts


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--no-scripts", action="store_true")
    args = parser.parse_args()
    text = GRADES.read_text(encoding="utf-8")
    table = rows(text)
    passed = run_tests(test_files(table))
    scripts_ok = {}
    for r in table:
        if r["guard"] and not r["guard"][0].startswith("tests/"):
            key = " ".join(r["guard"])
            if key not in scripts_ok:
                scripts_ok[key] = run_script(r["guard"], not args.no_scripts)
    ci_text = CI.read_text(encoding="utf-8") if CI.exists() else ""
    worse, counts = [], {c: 0 for c in ORDER}
    for r in table:
        if r["guard"] == [INCIDENTS]:  # a rule of how the work is done, graded by its R bugs coming back (docs/grades.md), not here
            print(f"{r['law']:6} by incidents")
            continue
        points, facts = grade(r, passed, scripts_ok, ci_text)
        letter = LETTERS[points]
        counts[letter] += 1
        print(f"{r['law']:6} {letter}  {points}/6  " + " ".join(f"{k}={v}" for k, v in facts.items()))
        if r["grade"] and ORDER.index(letter) > ORDER.index(r["grade"]):
            worse.append(f"{r['law']} fell from {r['grade']} to {letter}")
        if args.write:
            cells = r["line"].split("|")
            cells[-2] = f" {letter} "
            text = text.replace(r["line"], "|".join(cells), 1)
    print("  ".join(f"{c}: {n}" for c, n in counts.items()))
    if args.write:
        GRADES.write_text(text, encoding="utf-8")
    for line in worse:
        print("worse:", line)
    return 1 if args.check and worse else 0


if __name__ == "__main__":
    raise SystemExit(main())
