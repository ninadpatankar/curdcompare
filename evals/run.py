"""Black-box, reproducible acceptance evaluation of CLI, no network."""

from __future__ import annotations

import argparse
import copy
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def get(node, path):
    for part in path.strip("/").split("/"):
        node = node[int(part)] if isinstance(node, list) else node[part]
    return node


def mutate(packet, changes):
    for change in changes:
        parent_path, _, key = change["path"].rpartition("/")
        parent = get(packet, parent_path) if parent_path else packet
        key = int(key) if isinstance(parent, list) else key
        if change["op"] == "set":
            parent[key] = copy.deepcopy(change["value"])
        elif change["op"] == "delete":
            del parent[key]
        else:
            raise ValueError("unsupported mutation")


def run(cases, fixture):
    results = []
    with tempfile.TemporaryDirectory(prefix="curdcompare-eval-") as tmp:
        path = Path(tmp) / "packet.json"
        for case in cases:
            packet = copy.deepcopy(fixture)
            mutate(packet, case["mutations"])
            if "oversized_json_int_digits" in case:
                digits = case["oversized_json_int_digits"]
                path.write_text('{"schema_version":' + '9'*digits + '}', encoding="utf-8")
            else:
                path.write_text(json.dumps(packet), encoding="utf-8")
            command = [sys.executable, "-m", "curdcompare", str(path), "--format",
                       case.get("format", "json"), "--require-comparable"]
            completed = subprocess.run(command, cwd=ROOT, text=True,
                                       capture_output=True, timeout=15)
            checks = [{"check": "exit", "actual": completed.returncode,
                       "expected": case["expected_exit"],
                       "pass": completed.returncode == case["expected_exit"]}]
            if "expected_text" in case:
                stream = completed.stderr if case["expected_exit"] == 2 else completed.stdout
                needles = case["expected_text"]
                checks.append({"check": "expected_text", "expected": needles,
                               "pass": needles in stream})
            for forbidden in case.get("forbidden_text", []):
                checks.append({"check": "forbidden_text", "expected_absent": forbidden,
                               "pass": forbidden not in completed.stdout and forbidden not in completed.stderr})
            checks.append({"check": "no_traceback", "pass": "Traceback" not in completed.stderr})
            if case.get("assertions"):
                try:
                    report = json.loads(completed.stdout)
                    report["by_id"] = {q["id"]: q for q in report["quotes"]}
                    for assertion in case["assertions"]:
                        actual = get(report, assertion["path"])
                        if "equals" in assertion:
                            passed = actual == assertion["equals"]
                        else:
                            # If comparing a reasons list, search each reason.
                            passed = (any(assertion["contains"] in item for item in actual)
                                      if isinstance(actual, list) else assertion["contains"] in actual)
                        checks.append({"check": assertion["path"], "actual": actual,
                                       "expected": assertion.get("equals", assertion.get("contains")),
                                       "pass": passed})
                except (ValueError, TypeError, KeyError, IndexError) as exc:
                    checks.append({"check": "report", "pass": False, "error": str(exc)})
            results.append({"id": case["id"], "requirements": case["requirements"],
                            "checks": checks, "pass": all(c["pass"] for c in checks)})
    passed = sum(r["pass"] for r in results)
    return {"schema_version": 1, "runtime": sys.version.split()[0],
            "passed": passed, "total": len(results), "cases": results,
            "release_status": "developer evaluation only; independent QA and PM review required"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, help="Optional new JSON report file")
    args = parser.parse_args()
    cases = json.loads((ROOT/"evals/cases.json").read_text())["cases"]
    fixture = json.loads((ROOT/"examples/synthetic.json").read_text())
    evidence = run(cases, fixture)
    output = json.dumps(evidence, indent=2) + "\n"
    if args.output:
        with args.output.open("x", encoding="utf-8") as f:
            f.write(output)
    else:
        print(output, end="")
    return 0 if evidence["passed"] == evidence["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
