"""Adversarial CLI privacy and bounded-input regression tests (synthetic only)."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from curdcompare.core import MAX_INPUT_BYTES

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "examples" / "synthetic.json"
MARKER = "private-marker-47"
CONTROL = MARKER + "\x1b[31m\n\t"


class CliPrivacyTests(unittest.TestCase):
    def cli(self, *args):
        return subprocess.run([sys.executable, "-m", "curdcompare", *map(str, args)],
                              cwd=ROOT, capture_output=True, text=True, timeout=10)

    def safe_rejection(self, result, phrase):
        self.assertEqual(result.returncode, 2)
        self.assertIn(phrase, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertNotIn(MARKER, result.stderr)
        self.assertNotIn("\x1b", result.stderr)
        self.assertNotIn("\t", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(result.stderr.count("\n"), 1)

    def test_oversized_packet_rejected_before_parse(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / (MARKER + ".json")
            content = FIXTURE.read_bytes()
            p.write_bytes(content + b" " * (MAX_INPUT_BYTES + 1 - len(content)))
            self.safe_rejection(self.cli(p), "JSON input exceeds 1 MiB")

    def test_exact_byte_cap_valid(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "exact.json"
            content = FIXTURE.read_bytes()
            p.write_bytes(content + b" " * (MAX_INPUT_BYTES - len(content)))
            result = self.cli(p, "--format", "json", "--require-comparable")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["comparable_count"], 2)

    def test_duplicate_key_control_and_secret_not_echoed(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "dupe.json"
            key = json.dumps(CONTROL)
            p.write_text("{" + key + ":1," + key + ":2}")
            self.safe_rejection(self.cli(p), "duplicate JSON key")

    def test_malformed_input_filename_not_echoed(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / (MARKER + ".json")
            p.write_text("{")
            self.safe_rejection(self.cli(p), "cannot read packet")

    def test_invalid_utf8_filename_not_echoed(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / (MARKER + ".json")
            p.write_bytes(b"\xff")
            self.safe_rejection(self.cli(p), "cannot read packet")

    def test_missing_input_filename_not_echoed(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.safe_rejection(self.cli(Path(tmp) / MARKER), "cannot read packet")

    def test_malicious_ids_never_echoed_in_validation_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "ids.json"
            for defect, phrase in [("duplicate_quote", "duplicate quote id"),
                                   ("duplicate_item", "duplicate item id"),
                                   ("numeric", "expected a decimal number"),
                                   ("status", "invalid item status")]:
                with self.subTest(defect=defect):
                    x = json.loads(FIXTURE.read_text())
                    x["quotes"][0]["id"] = CONTROL
                    x["quotes"][0]["items"][0]["id"] = CONTROL
                    if defect == "duplicate_quote":
                        x["quotes"][1]["id"] = CONTROL
                    elif defect == "duplicate_item":
                        x["quotes"][0]["items"][1]["id"] = CONTROL
                    elif defect == "numeric":
                        x["quotes"][0]["items"][0]["unit_cost"] = {}
                    else:
                        x["quotes"][0]["items"][0]["status"] = CONTROL
                    p.write_text(json.dumps(x))
                    self.safe_rejection(self.cli(p), phrase)

    def test_malicious_gate_and_quality_names_not_echoed(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "names.json"
            x = json.loads(FIXTURE.read_text())
            x["policy"]["hard_gates"] = [CONTROL]
            x["quotes"][0]["gates"][CONTROL.strip()] = {"status": "bad"}
            p.write_text(json.dumps(x))
            self.safe_rejection(self.cli(p), "invalid gate status")
            x = json.loads(FIXTURE.read_text())
            x["policy"]["quality_weights"] = {CONTROL: 20, CONTROL.strip(): 40}
            p.write_text(json.dumps(x))
            self.safe_rejection(self.cli(p), "duplicate normalized quality criterion")

    def test_existing_output_path_not_echoed_or_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / (MARKER + ".md")
            p.write_text("preserved")
            self.safe_rejection(self.cli(FIXTURE, "--output", p), "output file already exists")
            self.assertEqual(p.read_text(), "preserved")

    def test_unwritable_output_path_not_echoed(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / MARKER / "report.md"
            self.safe_rejection(self.cli(FIXTURE, "--output", p), "cannot write output report")

    def test_invalid_argument_value_not_echoed(self):
        self.safe_rejection(self.cli(FIXTURE, "--format", CONTROL), "invalid command arguments")
