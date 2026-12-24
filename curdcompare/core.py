"""Deterministic quote validation and comparison. Never fetches live data."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation, localcontext, Context
from pathlib import Path
from typing import Any

ZERO = Decimal("0")
CENT = Decimal("0.01")
MAX_INPUT_BYTES = 1024 * 1024


class InputError(ValueError):
    """Malformed input, distinct from a valid but non-comparable quote."""


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for k, v in pairs:
        if k in result:
            raise InputError("duplicate JSON key")
        result[k] = v
    return result


def load(path: str | Path) -> dict:
    try:
        packet_path = Path(path)
        if not packet_path.is_file():
            raise InputError("cannot read packet: invalid or unreadable JSON")
        with packet_path.open("rb") as stream:
            raw = stream.read(MAX_INPUT_BYTES + 1)
        if len(raw) > MAX_INPUT_BYTES:
            raise InputError("JSON input exceeds 1 MiB")
        data = json.loads(raw.decode("utf-8"),
                          object_pairs_hook=_pairs, parse_int=_parse_int,
                          parse_float=_parse_decimal, parse_constant=_reject_constant)
        _validate_unicode(data)
    except InputError:
        raise
    except (OSError, ValueError, UnicodeError, RecursionError, InvalidOperation) as exc:
        raise InputError("cannot read packet: invalid or unreadable JSON") from exc
    return obj(data, "document")


def _parse_int(value: str) -> int:
    if len(value.lstrip("-")) > 16:
        raise InputError("JSON integer exceeds 16-digit limit")
    return int(value)


def _parse_decimal(value: str) -> Decimal:
    if len(value) > 64:
        raise InputError("JSON decimal exceeds length limit")
    return Decimal(value)


def _validate_unicode(value: Any) -> None:
    # JSON permits escaped lone surrogates even though they cannot be displayed as UTF-8.
    pending = [value]
    try:
        while pending:
            node = pending.pop()
            if isinstance(node, str):
                node.encode("utf-8")
            elif isinstance(node, list):
                pending.extend(node)
            elif isinstance(node, dict):
                pending.extend(node.keys())
                pending.extend(node.values())
    except UnicodeError as exc:
        raise InputError("JSON contains an invalid Unicode scalar") from exc


def _reject_constant(value: str) -> None:
    raise InputError("invalid JSON number")


def obj(value: Any, label: str) -> dict:
    if not isinstance(value, dict):
        raise InputError(f"{label}: expected an object")
    return value


def arr(value: Any, label: str) -> list:
    if not isinstance(value, list):
        raise InputError(f"{label}: expected an array")
    return value


def string(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise InputError(f"{label}: expected nonblank text")
    return value.strip()


def integer(value: Any, label: str, minimum: int = 1) -> int:
    if type(value) is not int or value < minimum:
        raise InputError(f"{label}: expected integer >= {minimum}")
    return value


def number(value: Any, label: str, minimum: Decimal = ZERO,
           maximum: Decimal = Decimal("1000000000"), max_scale: int = 10) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, str, Decimal)):
        raise InputError(f"{label}: expected a decimal number")
    if isinstance(value, str) and len(value) > 64:
        raise InputError(f"{label}: excessive decimal length")
    try:
        parsed = Decimal(value)
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise InputError(f"{label}: invalid decimal") from exc
    if not parsed.is_finite() or not minimum <= parsed <= maximum:
        raise InputError(f"{label}: outside allowed numeric range")
    parts = parsed.as_tuple()
    if len(parts.digits) > 20 or not -max_scale <= parts.exponent <= 10:
        raise InputError(f"{label}: excessive decimal precision (maximum {max_scale} fractional digits)")
    return parsed


def day(value: Any, label: str) -> date:
    try:
        result = date.fromisoformat(string(value, label))
        if result.isoformat() != value:
            raise ValueError("not YYYY-MM-DD")
        return result
    except ValueError as exc:
        raise InputError(f"{label}: expected YYYY-MM-DD") from exc


def currency(value: Any, label: str) -> str:
    c = string(value, label)
    if c != value or len(c) != 3 or not c.isascii() or not c.isalpha() or c != c.upper():
        raise InputError(f"{label}: expected uppercase three-letter currency code")
    return c


def names(value: Any, label: str, require_nonempty: bool = True) -> list[str]:
    result = [string(v, label) for v in arr(value, label)]
    if (require_nonempty and not result) or len(set(result)) != len(result):
        raise InputError(f"{label}: must contain unique names"
                         + (" and be nonempty" if require_nonempty else ""))
    return result


def money(value: Decimal) -> str:
    return format(value.quantize(CENT, rounding=ROUND_HALF_UP), "f")


def evidence_reason(raw: Any, snapshot: date, max_days: int) -> str | None:
    """Evidence is reviewer-entered provenance, not a verified assertion."""
    if not isinstance(raw, dict):
        return "missing evidence record"
    try:
        string(raw.get("source"), "evidence.source")
        string(raw.get("note"), "evidence.note")
        observed = day(raw.get("observed_on"), "evidence.observed_on")
    except InputError:
        return "incomplete evidence record"
    age = (snapshot - observed).days
    if age < 0:
        return "evidence dated in the future"
    if age > max_days:
        return "evidence is stale"
    return None


def provenance(raw: Any) -> dict | None:
    """Return only declared provenance fields, not arbitrary vendor input."""
    if not isinstance(raw, dict):
        return None
    return {key: raw.get(key) if isinstance(raw.get(key), str) else None
            for key in ("source", "observed_on", "note")}


def scope(raw: Any) -> dict:
    raw = obj(raw, "scope")
    start = day(raw.get("start"), "scope.start")
    finish = day(raw.get("end"), "scope.end")
    nights = integer(raw.get("nights"), "scope.nights")
    if (finish - start).days != nights:
        raise InputError("scope: nights must equal end minus start")
    return {"start": start.isoformat(), "end": finish.isoformat(), "nights": nights,
            "travelers": integer(raw.get("travelers"), "scope.travelers"),
            "cabin": string(raw.get("cabin"), "scope.cabin")}


def compare(packet: dict) -> dict:
    # Bounded inputs + local high-precision context avoid caller-dependent rounding.
    with localcontext(Context(prec=64, rounding=ROUND_HALF_UP)):
        return _compare(packet)


def _compare(packet: dict) -> dict:
    root = obj(packet, "packet")
    if type(root.get("schema_version")) is not int or root["schema_version"] != 1:
        raise InputError("schema_version: expected 1")
    policy = obj(root.get("policy"), "policy")
    snapshot = day(policy.get("as_of"), "policy.as_of")
    desired = scope(policy.get("scope"))
    if date.fromisoformat(desired["start"]) < snapshot:
        raise InputError("policy: travel starts before review date")
    base = currency(policy.get("base_currency"), "policy.base_currency")
    required = names(policy.get("required_categories"), "policy.required_categories")
    optional = names(policy.get("optional_categories", []),
                     "policy.optional_categories", False)
    if set(required) & set(optional):
        raise InputError("policy: required and optional categories overlap")
    gates = names(policy.get("hard_gates"), "policy.hard_gates")
    max_age = integer(policy.get("max_evidence_age_days", 30), "max_evidence_age_days")
    fx_age = integer(policy.get("max_fx_age_days", 7), "max_fx_age_days")
    price_weight = number(policy.get("price_weight"), "price_weight", maximum=Decimal("100"), max_scale=4)
    raw_weights = obj(policy.get("quality_weights"), "quality_weights")
    weights = {}
    for raw_name, value in raw_weights.items():
        key = string(raw_name, "quality criterion")
        if key in weights:
            raise InputError("duplicate normalized quality criterion")
        weights[key] = number(value, "quality weight", maximum=Decimal("100"), max_scale=4)
    if price_weight + sum(weights.values(), ZERO) != Decimal("100"):
        raise InputError("weights must total 100")
    rates = obj(root.get("fx", {}), "fx")
    parsed_rates = {base: (Decimal(1), None)}
    for k, r in rates.items():
        k = currency(k, "fx currency")
        if k == base:
            raise InputError("base currency must not have an explicit rate")
        if k in parsed_rates:
            raise InputError("duplicate normalized FX currency")
        r = obj(r, "fx entry")
        rate = number(r.get("base_per_unit"), "fx entry.base_per_unit",
                      minimum=Decimal("0.0000000001"))
        parsed_rates[k] = (rate, evidence_reason(r.get("evidence"), snapshot, fx_age))
    reports = []
    ids = set()
    for raw in arr(root.get("quotes"), "quotes"):
        raw = obj(raw, "quote")
        qid = string(raw.get("id"), "quote.id")
        if qid in ids:
            raise InputError("duplicate quote id")
        ids.add(qid)
        provider = string(raw.get("provider"), "quote.provider")
        cc = currency(raw.get("currency"), "quote.currency")
        quote_scope = scope(raw.get("scope"))
        expires = day(raw.get("valid_through"), "quote.valid_through")
        reasons: list[str] = []
        if quote_scope != desired:
            reasons.append("scope differs from requested dates, party, nights or cabin")
        if expires < snapshot:
            reasons.append("quote has expired")
        quote_evidence = evidence_reason(raw.get("evidence"), snapshot, max_age)
        if quote_evidence:
            reasons.append(f"quote provenance: {quote_evidence}")
        items = arr(raw.get("items"), "quote.items")
        total = ZERO
        item_reports = []
        covered_cats = set()
        item_ids = set()
        for item in items:
            item = obj(item, "item")
            iid = string(item.get("id"), "item.id")
            if iid in item_ids:
                raise InputError("quote: duplicate item id")
            item_ids.add(iid)
            category = string(item.get("category"), "item.category")
            label = string(item.get("description"), "item.description")
            status = string(item.get("status"), "item.status")
            if category not in required and category not in optional:
                reasons.append(f"{category}/{iid}: unclassified category")
            if status not in {"firm", "included", "estimate", "excluded", "unknown"}:
                raise InputError("item: invalid item status")
            if status != "included" and "included_in" in item:
                raise InputError("item: only included items may declare included_in")
            # Optional extras are non-comparable by definition: they never enter baseline.
            in_baseline = category not in optional
            amount = None
            if status in {"firm", "estimate"}:
                unit = number(item.get("unit_cost"), "item.unit_cost")
                qty = integer(item.get("quantity"), "item.quantity")
                if qty > 100000:
                    raise InputError("item: excessive quantity")
                amount = unit * qty
                if in_baseline:
                    total += amount
            else:
                if "unit_cost" in item or "quantity" in item:
                    raise InputError("item must not carry a separate price")
                if status == "included":
                    if not isinstance(item.get("included_in"), str) or not item["included_in"].strip():
                        raise InputError("included item needs included_in")
            if in_baseline and status in {"firm", "included", "estimate"}:
                covered_cats.add(category)
            if in_baseline and status in {"estimate", "excluded", "unknown"}:
                reasons.append(f"{category}/{iid}: unresolved {status} cost")
            if in_baseline and status in {"firm", "included"}:
                why = evidence_reason(item.get("evidence"), snapshot, max_age)
                if why:
                    reasons.append(f"{category}/{iid}: {why}")
            item_reports.append({"id": iid, "category": category, "description": label,
                                 "status": status, "amount": money(amount) if amount is not None else None,
                                 "baseline": in_baseline, "evidence": provenance(item.get("evidence")),
                                 "included_in": item.get("included_in") if status == "included" else None})
        by_id = {i["id"]: i for i in item_reports}
        for item in item_reports:
            if item["baseline"] and item["status"] == "included":
                parent = by_id.get(item["included_in"])
                if not parent or parent["status"] != "firm" or not parent["baseline"]:
                    reasons.append(f"{item['category']}/{item['id']}: included cost not linked to a firm baseline item")
        for category in required:
            if category not in covered_cats:
                reasons.append(f"{category}: required category missing")
        assessments = obj(raw.get("gates"), "quote.gates")
        gate_report = {}
        for gate in gates:
            record = assessments.get(gate, {})
            record = obj(record, "gate assessment")
            state = string(record.get("status", "unknown"), "gate.status")
            if state not in {"pass", "fail", "unknown"}:
                raise InputError("invalid gate status")
            why = evidence_reason(record.get("evidence"), snapshot, max_age)
            gate_report[gate] = {"status": state, "evidence_issue": why, "evidence": provenance(record.get("evidence"))}
            if state != "pass":
                reasons.append(f"gate {gate}: {state}")
            elif why:
                reasons.append(f"gate {gate}: {why}")
        quality = obj(raw.get("quality"), "quote.quality")
        quality_total = ZERO
        quality_report = {}
        for key, weight in weights.items():
            value = quality.get(key)
            if not value:
                reasons.append(f"quality {key}: missing rating")
                continue
            value = obj(value, "quality assessment")
            rating = number(value.get("rating"), "quality.rating",
                            maximum=Decimal("100"), max_scale=4)
            why = evidence_reason(value.get("evidence"), snapshot, max_age)
            if why:
                reasons.append(f"quality {key}: {why}")
            quality_report[key] = {"rating": str(rating), "evidence_issue": why, "evidence": provenance(value.get("evidence"))}
            quality_total += weight * rating / 100
        rate_info = parsed_rates.get(cc)
        converted = None
        if rate_info is None:
            reasons.append(f"{cc}: no explicit FX rate")
        elif rate_info[1]:
            reasons.append(f"{cc}: FX {rate_info[1]}")
        else:
            converted = total * rate_info[0]
        if total <= ZERO:
            reasons.append("baseline total must be positive")
        eligible = not reasons
        reports.append({"id": qid, "provider": provider, "eligible": eligible,
                        "status": "comparable" if eligible else "hold",
                        "scope": quote_scope, "valid_through": expires.isoformat(),
                        "reasons": reasons, "currency": cc, "evidence": provenance(raw.get("evidence")), "baseline_subtotal": money(total),
                        "base_subtotal": money(converted) if converted is not None else None,
                        "gates": gate_report, "quality": quality_report,
                        "items": item_reports, "score": None, "rank": None,
                        "_normalized": converted, "_quality_points": quality_total})
    viable = [r for r in reports if r["eligible"]]
    if viable:
        lowest = min(r["_normalized"] for r in viable)
        for r in viable:
            price = price_weight * lowest / r["_normalized"]
            r["_score"] = price + r["_quality_points"]
            r["score"] = money(r["_score"])
            r["price_points"] = money(price)
            r["quality_points"] = money(r["_quality_points"])
        # Rank by unrounded values; tie-break by cost then stable ID.
        viable.sort(key=lambda r: (-r["_score"], r["_normalized"], r["id"]))
        for i, record in enumerate(viable, 1):
            record["rank"] = i
    for r in reports:
        r.pop("_normalized")
        r.pop("_quality_points")
        r.pop("_score", None)
    reports.sort(key=lambda r: (r["rank"] is None, r["rank"] or 0, r["id"]))
    return {"schema_version": 1, "as_of": snapshot.isoformat(), "base_currency": base,
            "scope": desired, "fx": {k: {"base_per_unit": str(v[0]), "evidence_issue": v[1],
                                           "evidence": provenance(rates[k].get("evidence")) if k in rates else None}
                                    for k, v in parsed_rates.items()}, "comparable_count": len(viable), "quote_count": len(reports),
            "scoring": {"price_weight": str(price_weight),
                        "quality_weights": {k: str(v) for k, v in weights.items()},
                        "price_formula": "weight * lowest comparable cost / quote comparable cost"},
            "quotes": reports,
            "disclaimer": "Reviewer-entered evidence is not independently verified; held subtotals are incomplete and must not be treated as trip prices."}
