# QuoteLens

> **Project status:** early, AI-assisted, human-directed local prototype. Independent local QA accepted the narrow scope (44 unit tests; 31 executable acceptance checks). Hosted CI, package-registry distribution and production deployment are not yet verified. See [validation and limitations](docs/LOCAL-VALIDATION.md).

**Compare travel quotations on the same terms, not just the cheapest headline price.**

QuoteLens is an offline, deterministic Python CLI for reviewing structured travel quotes. It separates required services, optional extras and unresolved costs; checks explicit hard gates such as accessibility and emergency support; normalizes currencies using supplied FX observations; and ranks only fully comparable quotes.

It does not contact suppliers, scrape personal data, certify operators, book travel or independently verify evidence.

## Quick start

Python 3.10+; no runtime dependencies.

```bash
python -m quotelens examples/synthetic.json
python -m quotelens examples/synthetic.json --format json --output report.json
python -m unittest discover -s tests -v
```

Optional local installation: `python -m pip install .`, then use `quotelens` instead of `python -m quotelens`.

Use `--require-comparable` to gate CI: exit 0 means the report generated and at least one eligible quote exists; 2 means invalid input or I/O error; 3 means no eligible quote. Without that option, a successfully generated hold-only report exits 0.

### Synthetic example

Three fictional quotes with the same itinerary, travelers and cabin. The first two have written evidence for all baseline costs and hard gates. The cheapest headline quote is held because taxes and accessibility are unresolved. The higher-quality EUR quote ranks ahead of the slightly cheaper USD quote after applying declared weights. FX is synthetic, not live.

| Provider | Status | USD subtotal | Rank |
|---|---|---:|---:|
| Example Meadow | Comparable | 2,376.00 | 1 |
| Example Horizon | Comparable | 2,350.00 | 2 |
| Example Pebble | Hold | 1,300.00 **incomplete** | — |

## Data model

Copy `examples/synthetic.json` to a private file and replace the fictional records with your independently collected evidence.

A version 1 comparison packet has four parts:

- `schema_version`: integer 1
- `policy`: fixed trip scope (start, end, nights, travelers, cabin), review date, base currency, required and optional categories, hard gates, evidence age limits and weights
- `fx`: non-base currency entries with `base_per_unit` (one foreign unit multiplied by this rate yields a base-currency amount), plus evidence
- `quotes`: each quote has unique ID, label, scope, currency, validity date, evidence, line items, gate assessments and quality ratings

Every evidence record has `source`, `observed_on` in YYYY-MM-DD format and `note`. These are reviewer-entered references. No cryptographic attestation or live provider verification is implied.

Item IDs must be unique within a quote. Each item has a category, description, status:

| Status | Treatment |
|---|---|
| firm | Exact unit cost × positive integer quantity; current evidence required |
| included | Zero incremental charge; must reference the ID of another firm baseline line and have current evidence |
| estimate | Amount shown as partial subtotal, but required estimate prevents comparison |
| unknown | No amount; required cost prevents comparison |
| excluded | No amount; required exclusion prevents comparison |

Explicit optional categories never influence baseline pricing, even if their prices are known. Unknown categories are rejected from ranking rather than silently omitted. Every required category must be present, and every baseline line must be firm or validly included. Ensure the policy enumerates all mandatory costs, including taxes and fees. Amounts are never assumed per traveler; specify quantity explicitly. Non-included items cannot declare an inclusion reference. Decimal amounts and FX rates allow at most 10 fractional places; ratings and weights at most 4; JSON integers are limited to 16 digits. Malformed input is rejected rather than rounded to fit.

A gate assessment is `pass`, `fail` or `unknown`; only an evidenced, fresh pass qualifies. Quality ratings use a transparent reviewer-assigned 0–100 scale with evidence. Evidence dated in the future or older than the configured maximum is not accepted.

## Ranking

Hard gates first. QuoteLens ranks only complete, in-scope, unexpired quotes with current item/gate/rating/FX provenance.

```
price_points = price_weight * minimum_eligible_cost / quote_cost
quality_points = sum(weight * rating / 100)
score = price_points + quality_points
```

Weights total 100. Cost is computed with Decimal, rounded only for display. Ranking uses unrounded score, then cost, then stable quote ID. Prices are always compared relative to the cheapest *eligible* quote; a quote on hold cannot influence price points. Scores are not comparable across different packets.

The JSON report contains all supplied provenance (limited to declared evidence fields), line items, ranking details and hold reasons. Markdown provides a readable price, actual scope, quote expiry, evidence source/date and blocker report. Vendor-supplied text is escaped to prevent inline links and GFM bare URL/email autolinks. Source evidence itself is not opened or independently verified.

## Privacy and limitations

- Fully local, no network requests, no credentials, no transfer of data.
- JSON fixture is wholly synthetic. Do not commit private quotations, contact details, or traveler documents. Store real packets in `.private/` or outside the repository; exported reports may include sensitive evidence references.
- Currency conversion must be independently supplied and refreshed. Only canonical uppercase three-letter currency codes are accepted, with no surrounding whitespace; codes are not verified against an ISO database. The implicit base rate is exactly 1 and cannot be overridden.
- Hard gates and quality rubric must be set by accountable reviewers. A pass means the supplied record meets the structural policy, not that its claims are true.
- QuoteLens does not detect omitted costs unless those categories were declared required. It is a comparison aid, not a booking recommendation, insurer, agency verifier, or guarantee.
- CI configuration is provided; remote CI has not run until a real repository receives it.

## License

MIT.

## Acceptance evaluations and release process

See [the product requirements](docs/PRD.md) and [release handoff](docs/RELEASE.md).
Run the separate black-box acceptance suite:

```bash
python evals/run.py --output eval-report.json
```

The report is machine-readable and maps scenarios to requirement IDs. Developer-run unit and acceptance results are necessary, not sufficient, for release: independent QA, PM review, and verified remote CI remain required.
