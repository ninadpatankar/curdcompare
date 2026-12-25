import copy
from decimal import localcontext
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from curdcompare.core import InputError, compare, load
from curdcompare.cli import identifier_cell, markdown

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "examples" / "synthetic.json"


class CompareTests(unittest.TestCase):
    def setUp(self):
        self.packet = load(FIXTURE)

    def result(self, qid):
        return next(q for q in compare(self.packet)["quotes"] if q["id"] == qid)

    def test_rank_quality_not_cheapest(self):
        result = compare(self.packet)
        self.assertEqual(result["comparable_count"], 2)
        self.assertEqual(result["quotes"][0]["id"], "b")
        self.assertEqual(result["quotes"][0]["base_subtotal"], "2376.00")
        self.assertEqual(result["quotes"][1]["base_subtotal"], "2350.00")

    def test_cheaper_hold_never_scored(self):
        q = self.result("c")
        self.assertFalse(q["eligible"])
        self.assertIsNone(q["rank"])
        self.assertIsNone(q["score"])
        self.assertTrue(any("unresolved unknown" in r for r in q["reasons"]))
        self.assertTrue(any("accessible_room" in r for r in q["reasons"]))

    def test_optional_not_added(self):
        self.packet["quotes"][0]["items"][-1]["unit_cost"] = "999999"
        self.assertEqual(self.result("a")["base_subtotal"], "2350.00")

    def test_missing_required_cost(self):
        del self.packet["quotes"][0]["items"][0]
        self.assertIn("flights: required category missing", self.result("a")["reasons"])

    def test_stale_gate_evidence(self):
        self.packet["quotes"][0]["gates"]["accessible_room"]["evidence"]["observed_on"] = "2029-01-01"
        self.assertIn("gate accessible_room: evidence is stale", self.result("a")["reasons"])

    def test_future_gate_evidence(self):
        self.packet["quotes"][0]["gates"]["accessible_room"]["evidence"]["observed_on"] = "2030-01-16"
        self.assertIn("gate accessible_room: evidence dated in the future", self.result("a")["reasons"])

    def test_fail_gate_blocks(self):
        self.packet["quotes"][0]["gates"]["licensed_operator"]["status"] = "fail"
        self.assertIn("gate licensed_operator: fail", self.result("a")["reasons"])

    def test_scope_mismatch(self):
        self.packet["quotes"][0]["scope"]["travelers"] = 4
        self.assertFalse(self.result("a")["eligible"])

    def test_expired(self):
        self.packet["quotes"][0]["valid_through"] = "2030-01-14"
        self.assertIn("quote has expired", self.result("a")["reasons"])

    def test_missing_fx(self):
        self.packet["fx"] = {}
        self.assertIn("EUR: no explicit FX rate", self.result("b")["reasons"])

    def test_stale_fx(self):
        self.packet["fx"]["EUR"]["evidence"]["observed_on"] = "2030-01-01"
        self.assertIn("EUR: FX evidence is stale", self.result("b")["reasons"])

    def test_unknown_extra_blocks(self):
        self.packet["quotes"][0]["items"][0]["category"] = "mystery_fee"
        self.assertTrue(any("unclassified category" in r for r in self.result("a")["reasons"]))

    def test_included_line_reference_valid(self):
        row = self.packet["quotes"][0]["items"][3]
        row["status"] = "included"
        del row["unit_cost"]
        del row["quantity"]
        row["included_in"] = "2"
        self.assertTrue(self.result("a")["eligible"])
        self.assertEqual(self.result("a")["base_subtotal"], "2150.00")

    def test_markdown_included_line_names_parent_and_id(self):
        row = self.packet["quotes"][0]["items"][3]
        row["status"] = "included"
        del row["unit_cost"], row["quantity"]
        row["included_in"] = "2"
        result = compare(self.packet)
        rendered = markdown(result)
        self.assertIn("Declared included-in ID", rendered)
        self.assertIn("| &quot;2&quot; | Lodging | lodging | firm | baseline | USD 900.00 | — |", rendered)
        self.assertIn("| &quot;4&quot; | Meals | meals | included | baseline | — | &quot;2&quot; |", rendered)
        self.assertEqual(self.result("a")["base_subtotal"], "2150.00")
        self.assertTrue(self.result("a")["eligible"])

    def test_markdown_dangling_link_visible_without_promoting_quote(self):
        row = self.packet["quotes"][0]["items"][3]
        row["status"] = "included"
        del row["unit_cost"], row["quantity"]
        row["included_in"] = "unknown-parent"
        rendered = markdown(compare(self.packet))
        self.assertIn("| &quot;4&quot; | Meals | meals | included | baseline | — | &quot;unknown-parent&quot; |", rendered)
        self.assertIn("included cost not linked to a firm baseline item", rendered)
        self.assertFalse(self.result("a")["eligible"])

    def test_identifier_cells_are_reversible_and_distinct(self):
        import html
        ids = ["bundle\nparent", "bundle parent", "bundle  parent", r"bundle\u0020parent", r"bundle\nparent",
               "bundle\tparent", r"bundle\tparent", "bundle\u2028parent",
               "bundle\u2029parent", r"bundle\u2028parent", "—",
               'quote"|[x](https://example.invalid)', "bundle\x00parent",
               "bundle\rparent", "bundle\x85parent", "😀"]
        encoded = [identifier_cell(value) for value in ids]
        self.assertEqual(len(set(encoded)), len(ids))
        self.assertEqual([json.loads(html.unescape(x)) for x in encoded], ids)
        self.assertTrue(all("\n" not in x and "|" not in x and " " not in x for x in encoded))

    def test_markdown_distinguishes_similar_parent_ids(self):
        items = self.packet["quotes"][0]["items"]
        ids = ["bundle\nparent", "bundle parent", r"bundle\nparent"]
        for item, value in zip(items, ids):
            item["id"] = value
        row = items[3]
        row["status"] = "included"
        del row["unit_cost"], row["quantity"]
        row["included_in"] = ids[0]
        report = markdown(compare(self.packet))
        for value, label in zip(ids, ["Flights", "Lodging", "Ground Transport"]):
            self.assertIn(f"| {identifier_cell(value)} | {label} |", report)
        self.assertIn(f"| &quot;4&quot; | Meals | meals | included | baseline | — | {identifier_cell(ids[0])} |", report)
        self.assertTrue(self.result("a")["eligible"])

    def test_included_line_reference_invalid(self):
        row = self.packet["quotes"][0]["items"][3]
        row["status"] = "included"
        del row["unit_cost"]
        del row["quantity"]
        row["included_in"] = "missing"
        self.assertFalse(self.result("a")["eligible"])

    def test_included_cost_contradiction_rejected(self):
        row = self.packet["quotes"][0]["items"][3]
        row["status"] = "included"
        row["included_in"] = "2"
        with self.assertRaises(InputError):
            compare(self.packet)

    def test_malformed_gate_status_rejected(self):
        self.packet["quotes"][0]["gates"]["accessible_room"]["status"] = []
        with self.assertRaises(InputError):
            compare(self.packet)

    def test_markdown_does_not_embed_vendor_tracking_url(self):
        self.packet["quotes"][0]["provider"] = "![logo](https://example.invalid/tracker)"
        report = markdown(compare(self.packet))
        self.assertNotIn("![logo](", report)
        self.assertIn("&#33;&#91;logo&#93;&#40;", report)

    def test_estimate_is_not_firm(self):
        self.packet["quotes"][0]["items"][0]["status"] = "estimate"
        self.assertIn("flights/1: unresolved estimate cost", self.result("a")["reasons"])

    def test_item_provenance_missing(self):
        del self.packet["quotes"][0]["items"][0]["evidence"]
        self.assertIn("flights/1: missing evidence record", self.result("a")["reasons"])

    def test_no_quality_rating_blocks_score(self):
        del self.packet["quotes"][0]["quality"]["comfort"]
        self.assertIn("quality comfort: missing rating", self.result("a")["reasons"])

    def test_negative_amount_rejected(self):
        self.packet["quotes"][0]["items"][0]["unit_cost"] = "-0.01"
        with self.assertRaises(InputError):
            compare(self.packet)

    def test_duplicate_id_rejected(self):
        self.packet["quotes"][1]["id"] = "a"
        with self.assertRaises(InputError):
            compare(self.packet)

    def test_weights_must_total_100(self):
        self.packet["policy"]["price_weight"] = 50
        with self.assertRaises(InputError):
            compare(self.packet)

    def test_whitespace_base_currency_override_rejected(self):
        self.packet["fx"][" USD "] = {"base_per_unit":"0.01","evidence":self.packet["fx"]["EUR"]["evidence"]}
        with self.assertRaises(InputError):
            compare(self.packet)

    def test_whitespace_foreign_currency_key_rejected(self):
        self.packet["fx"][" EUR "] = self.packet["fx"].pop("EUR")
        with self.assertRaises(InputError):
            compare(self.packet)

    def test_explicit_base_rate_rejected(self):
        self.packet["fx"]["USD"] = self.packet["fx"]["EUR"]
        with self.assertRaises(InputError):
            compare(self.packet)

    def test_currency_field_must_be_canonical(self):
        self.packet["quotes"][0]["currency"] = " USD "
        with self.assertRaises(InputError):
            compare(self.packet)

    def test_duplicate_normalized_quality_weight_rejected(self):
        self.packet["policy"]["quality_weights"]["comfort "] = 20
        with self.assertRaises(InputError):
            compare(self.packet)

    def test_precision_bounded_before_weight_summation(self):
        self.packet["policy"]["price_weight"] = "40.000000000000000000000000001"
        with self.assertRaises(InputError):
            compare(self.packet)

    def test_context_independent_rank(self):
        expected = compare(self.packet)
        with localcontext() as ctx:
            ctx.prec = 3
            self.assertEqual(expected, compare(self.packet))

    def test_firm_inclusion_reference_rejected(self):
        self.packet["quotes"][0]["items"][1]["included_in"] = "1"
        with self.assertRaises(InputError):
            compare(self.packet)

    def test_bare_autolink_inert(self):
        self.packet["quotes"][0]["provider"] = "https://example.invalid/unsafe www.example.invalid x@example.invalid"
        rendered = markdown(compare(self.packet))
        for raw in ("https://example.invalid", "www.example.invalid", "x@example.invalid"):
            self.assertNotIn(raw, rendered)
        self.assertIn("https&#58;&#47;&#47;example&#46;invalid&#47;unsafe", rendered)

    def test_quote_scope_and_expiry_reported(self):
        self.packet["quotes"][0]["scope"]["travelers"] = 4
        self.packet["quotes"][0]["valid_through"] = "2030-01-14"
        result = compare(self.packet)
        record = next(q for q in result["quotes"] if q["id"] == "a")
        self.assertEqual(record["scope"]["travelers"],4)
        self.assertEqual(record["valid_through"],"2030-01-14")
        rendered = markdown(result)
        self.assertIn("Actual quote scope: 2030-05-12 to 2030-05-17; 5 nights; 4 travelers; economy",rendered)
        self.assertIn("Valid through: 2030-01-14",rendered)

    def test_input_immutable(self):
        before = copy.deepcopy(self.packet)
        compare(self.packet)
        self.assertEqual(before, self.packet)

    def test_markdown_escapes_html_pipe(self):
        self.packet["quotes"][0]["provider"] = "<script>|test"
        rendered = markdown(compare(self.packet))
        self.assertNotIn("<script>", rendered)
        self.assertIn("&lt;script&gt;&#124;test", rendered)

    def test_duplicate_json_keys_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "bad.json"
            p.write_text('{"a":1,"a":2}')
            with self.assertRaises(InputError):
                load(p)

    def test_json_report_retains_provenance(self):
        q = self.result("a")
        self.assertEqual(q["gates"]["licensed_operator"]["evidence"]["observed_on"], "2030-01-15")
        self.assertIn("Synthetic fixture", q["items"][0]["evidence"]["source"])


class CliTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-m", "curdcompare", *map(str,args)],
                              cwd=ROOT, text=True, capture_output=True)

    def test_cli_json(self):
        p = self.run_cli(FIXTURE, "--format", "json")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout)["comparable_count"], 2)

    def test_cli_md(self):
        p = self.run_cli(FIXTURE)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("Example Meadow", p.stdout)
        self.assertIn("Reasons on hold", p.stdout)

    def test_cli_require_comparable(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "packet.json"
            packet = load(FIXTURE)
            packet["quotes"] = [packet["quotes"][-1]]
            p.write_text(json.dumps(packet))
            result = self.run_cli(p, "--require-comparable")
            self.assertEqual(result.returncode, 3)

    def test_cli_output_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "report.md"
            p.write_text("preserved")
            result = self.run_cli(FIXTURE, "--output", p)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(p.read_text(), "preserved")

    def test_cli_oversized_integer_fails_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "packet.json"
            p.write_text('{"schema_version":' + "9"*5000 + '}')
            result = self.run_cli(p)
            self.assertEqual(result.returncode, 2)
            self.assertIn("JSON integer exceeds", result.stderr)
            self.assertNotIn("Traceback", result.stderr)

    def test_cli_invalid_unicode_fails_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "packet.json"
            packet = json.loads(FIXTURE.read_text())
            packet["quotes"][0]["provider"] = chr(0xd800)
            p.write_text(json.dumps(packet))
            result = self.run_cli(p)
            self.assertEqual(result.returncode, 2)
            self.assertIn("invalid Unicode scalar", result.stderr)
            self.assertNotIn("Traceback", result.stderr)

    def test_cli_missing_file(self):
        result = self.run_cli(ROOT / "no-such-file.json")
        self.assertEqual(result.returncode, 2)
        self.assertIn("cannot read", result.stderr)


if __name__ == "__main__":
    unittest.main()
