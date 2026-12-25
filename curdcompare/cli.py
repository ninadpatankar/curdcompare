"""Command line and safe Markdown report rendering."""

import argparse
import html
import json
import sys
from pathlib import Path

from .core import InputError, compare, load


def cell(text: object) -> str:
    # Convert structural punctuation to literal character references *in one pass*.
    # The colon, dot, and at-sign encoding prevents GFM URL/email autolinks.
    raw = " ".join(str(text).splitlines())
    punctuation = "|[]()!*`_~\\:/@."
    return "".join(f"&#{ord(ch)};" if ch in punctuation
                   else " " if ord(ch) < 32 or 127 <= ord(ch) <= 159
                   else html.escape(ch) for ch in raw)


def identifier_cell(value: str) -> str:
    # JSON string notation is reversible: newline, space and literal backslash-n
    # remain distinct, as do Unicode separators. Encode ASCII spaces too because
    # HTML collapses consecutive spaces. Then escape Markdown structure.
    return cell(json.dumps(value, ensure_ascii=True).replace(" ", r"\u0020"))


def scope_line(scope: dict) -> str:
    return f"{scope['start']} to {scope['end']}; {scope['nights']} nights; {scope['travelers']} travelers; {cell(scope['cabin'])}"


def evidence_line(record: dict | None) -> str:
    if not record:
        return "not supplied"
    source = cell(record.get("source") or "missing source")
    observed = cell(record.get("observed_on") or "missing date")
    return f"{source} ({observed})"


def markdown(result: dict) -> str:
    c = result["base_currency"]
    out = ["# CurdCompare comparison", "",
           f"Review date: {result['as_of']} · Currency: {c}",
           f"Requested scope: {scope_line(result['scope'])}",
           f"Comparable quotes: {result['comparable_count']}/{result['quote_count']}", "",
           "Item and inclusion IDs use quoted JSON string notation; a dash means no inclusion target.", "",
           "| Rank | Provider | Status | Baseline subtotal | Score / 100 |",
           "|---:|---|---|---:|---:|"]
    for q in result["quotes"]:
        subtotal = q["base_subtotal"]
        amt = f"{c} {subtotal}" if subtotal is not None else f"{q['currency']} {q['baseline_subtotal']}"
        if not q["eligible"]:
            amt += " (unverified/incomplete)"
        out.append(f"| {q['rank'] or '—'} | {cell(q['provider'])} | {q['status']} | {amt} | {q['score'] or '—'} |")
    for q in result["quotes"]:
        out.extend(["", f"## {cell(q['provider'])}", "",
                    f"Actual quote scope: {scope_line(q['scope'])}",
                    f"Valid through: {q['valid_through']}",
                    f"Quote evidence: {evidence_line(q['evidence'])}", ""])
        if q["reasons"]:
            out.extend(["**Reasons on hold**", *[f"- {cell(x)}" for x in q["reasons"]], ""])
        out.extend(["| Item ID | Line item | Category | Status | Scope | Subtotal | Declared included-in ID | Evidence |",
                    "|---|---|---|---|---|---:|---|---|"])
        for i in q["items"]:
            amount = "—" if i["amount"] is None else f"{q['currency']} {i['amount']}"
            target = identifier_cell(i["included_in"]) if i["status"] == "included" else "—"
            out.append(f"| {identifier_cell(i['id'])} | {cell(i['description'])} | {cell(i['category'])} | {i['status']} | "
                       f"{'baseline' if i['baseline'] else 'optional'} | {amount} | {target} | {evidence_line(i['evidence'])} |")
        out.extend(["", "**Hard gates**",
                    *[f"- {cell(k)}: {v['status']}" +
                      (f" ({cell(v['evidence_issue'])})" if v["evidence_issue"] else "") +
                      f"; evidence: {evidence_line(v['evidence'])}"
                      for k, v in q["gates"].items()]])
        out.extend(["", "**Quality ratings**",
                    *[f"- {cell(k)}: {cell(v['rating'])}/100; evidence: {evidence_line(v['evidence'])}"
                      for k, v in q["quality"].items()]])
    out.extend(["", "**FX observations**",
                *[f"- {k}: {cell(v['base_per_unit'])} {c} per {k}; evidence: {evidence_line(v['evidence'])}"
                  for k, v in result["fx"].items() if k != c],
                "", f"> {result['disclaimer']}", ""])
    return "\n".join(out)


class SafeArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        # argparse otherwise echoes untrusted argument values to stderr.
        self.exit(2, "curdcompare: invalid command arguments; see --help\n")


def main(argv=None) -> int:
    parser = SafeArgumentParser(description="Compare itemized travel quotes using evidence-backed gates.")
    parser.add_argument("packet", help="Path to version-1 comparison JSON packet")
    parser.add_argument("--format", choices=["json", "md"], default="md")
    parser.add_argument("--output", type=Path, help="Write report to this new file")
    parser.add_argument("--require-comparable", action="store_true",
                        help="Exit 3 if no quote passes every comparison gate")
    args = parser.parse_args(argv)
    try:
        result = compare(load(args.packet))
        report = json.dumps(result, ensure_ascii=True, indent=2) + "\n" if args.format == "json" else markdown(result)
        if args.output:
            with args.output.open("x", encoding="utf-8") as f:
                f.write(report)
        else:
            print(report, end="")
        return 3 if args.require_comparable and not result["comparable_count"] else 0
    except InputError as exc:
        # Core validation errors use fixed field labels and never echo input values.
        print(f"curdcompare: {exc}", file=sys.stderr)
        return 2
    except FileExistsError:
        print("curdcompare: output file already exists; not overwritten", file=sys.stderr)
        return 2
    except (OSError, UnicodeError):
        print("curdcompare: cannot write output report", file=sys.stderr)
        return 2
