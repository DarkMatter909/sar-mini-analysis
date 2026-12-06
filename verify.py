"""Run the tests, then write VERIFICATION_REPORT.md (requirement -> evidence -> status).

Usage: python verify.py        (exit code 1 if any Test requirement is FAIL or UNVERIFIED)
"""
from __future__ import annotations

import datetime
import json
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).parent
MANUAL_METHODS = ("inspection", "demonstration")


def parse_requirements(text: str) -> dict:
    """Read the requirements table: | ID | Requirement | Method | Acceptance criterion |"""
    reqs = {}
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 4 and re.fullmatch(r"R\d+", cells[0]):
            reqs[cells[0]] = {"statement": cells[1], "method": cells[2], "criterion": cells[3]}
    return reqs


def parse_junit(xml_path) -> dict:
    """Group test results by requirement ID taken from names like test_R3_..."""
    results: dict = {}
    for case in ET.parse(xml_path).getroot().iter("testcase"):
        m = re.match(r"test_(R\d+)_", case.get("name", ""))
        if not m:
            continue
        failed = case.find("failure") is not None or case.find("error") is not None
        results.setdefault(m.group(1), []).append((case.get("name"), "FAIL" if failed else "PASS"))
    return results


def evaluate(reqs: dict, results: dict, manual: dict):
    rows = []
    for rid, req in reqs.items():
        tests = results.get(rid, [])
        is_manual = any(w in req["method"].lower() for w in MANUAL_METHODS) and "test" not in req["method"].lower()
        if is_manual:
            m = manual.get(rid, {})
            status = m.get("status", "OPEN").upper()
            evidence = m.get("evidence", "") or "no sign-off yet"
            if tests:
                evidence += "; supporting tests: " + ", ".join(f"{n} {s}" for n, s in tests)
        elif not tests:
            status, evidence = "UNVERIFIED", "no test found"
        elif any(s == "FAIL" for _, s in tests):
            status, evidence = "FAIL", ", ".join(f"{n} {s}" for n, s in tests)
        else:
            status, evidence = "PASS", ", ".join(f"{n} {s}" for n, s in tests)
        rows.append({"id": rid, "statement": req["statement"], "method": req["method"],
                     "status": status, "evidence": evidence})
    counts = {k: sum(r["status"] == k for r in rows) for k in ("PASS", "FAIL", "UNVERIFIED", "OPEN")}
    counts["blocking"] = counts["FAIL"] + counts["UNVERIFIED"]
    return rows, counts


def build_report(rows, counts) -> str:
    today = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    out = [f"# Verification report ({today})", "",
           f"PASS {counts['PASS']} | FAIL {counts['FAIL']} | UNVERIFIED {counts['UNVERIFIED']} | OPEN (manual) {counts['OPEN']}", "",
           "| ID | Requirement | Method | Status | Evidence |", "|---|---|---|---|---|"]
    for r in rows:
        out.append(f"| {r['id']} | {r['statement']} | {r['method']} | **{r['status']}** | {r['evidence']} |")
    open_items = [r["id"] for r in rows if r["status"] in ("OPEN", "FAIL", "UNVERIFIED")]
    out += ["", "Open items: " + (", ".join(open_items) if open_items else "none")]
    return "\n".join(out) + "\n"


def main() -> int:
    reqs = parse_requirements((ROOT / "REQUIREMENTS.md").read_text())
    manual = json.loads((ROOT / "manual_checks.json").read_text())
    with tempfile.TemporaryDirectory() as tmp:
        xml_path = Path(tmp) / "junit.xml"
        subprocess.run([sys.executable, "-m", "pytest", "-q", f"--junitxml={xml_path}"], cwd=ROOT)
        if not xml_path.exists():
            print("pytest produced no results file")
            return 2
        results = parse_junit(xml_path)
    rows, counts = evaluate(reqs, results, manual)
    (ROOT / "VERIFICATION_REPORT.md").write_text(build_report(rows, counts))
    print(f"PASS {counts['PASS']}  FAIL {counts['FAIL']}  UNVERIFIED {counts['UNVERIFIED']}  OPEN {counts['OPEN']}")
    return 1 if counts["blocking"] else 0


if __name__ == "__main__":
    sys.exit(main())
