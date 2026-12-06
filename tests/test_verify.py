"""R9: the verification report must not hide requirements without evidence."""
import verify

TABLE = """
| ID | Requirement | Method | Acceptance criterion |
|---|---|---|---|
| R1 | a | Test | x |
| R2 | b | Test | y |
| R3 | c | Demonstration | z |
"""


def status(rows):
    return {r["id"]: r["status"] for r in rows}


def test_R9_parser_ignores_header_and_separator_rows():
    assert list(verify.parse_requirements(TABLE)) == ["R1", "R2", "R3"]


def test_R9_requirement_without_test_is_flagged_unverified():
    reqs = verify.parse_requirements(TABLE)
    rows, counts = verify.evaluate(reqs, {"R1": [("test_R1_a", "PASS")]}, {})
    assert status(rows) == {"R1": "PASS", "R2": "UNVERIFIED", "R3": "OPEN"}
    assert counts["blocking"] == 1


def test_R9_failing_test_marks_requirement_fail():
    reqs = verify.parse_requirements(TABLE)
    rows, counts = verify.evaluate(reqs, {"R1": [("test_R1_a", "PASS"), ("test_R1_b", "FAIL")],
                                          "R2": [("test_R2_a", "PASS")]}, {})
    assert status(rows)["R1"] == "FAIL"
    assert counts["blocking"] == 1


def test_R9_manual_requirement_follows_signoff_and_is_not_blocking_when_open():
    reqs = verify.parse_requirements(TABLE)
    tests = {"R1": [("test_R1_a", "PASS")], "R2": [("test_R2_a", "PASS")]}
    rows, counts = verify.evaluate(reqs, tests, {})
    assert status(rows)["R3"] == "OPEN" and counts["blocking"] == 0
    rows, _ = verify.evaluate(reqs, tests, {"R3": {"status": "PASS", "evidence": "ran on scene X"}})
    assert status(rows)["R3"] == "PASS"
