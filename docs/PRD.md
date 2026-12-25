# CurdCompare product requirements

**Document status:** v1 MVP scope, written against an existing prototype before the acceptance-evaluation and hardening phase. Publication requires independent QA and product sign-off; this document does not claim the initial prototype was developed PRD-first.

## Problem and audience

A trip organizer receives several quotations with different currency, dates, meal or transport inclusions, unknown charges, and vendor claims about access and safety. A cheap headline price can conceal exclusions and incomparable scope. CurdCompare gives organizers and QA reviewers a reproducible, auditable way to compare structured, independently collected data without exposing personal information to another service.

## Goals

- An offline, dependency-free comparison engine that accepts a documented structured packet.
- A hard-gated, explicit hold state for any material uncertainty.
- An itemized monetary subtotal showing unknown/estimate/excluded costs, exact scope, and explicit FX input.
- A transparent score balancing cost and quality only once the evidence gates pass.
- A readable report and a machine-readable report suitable for independent review.
- A verifiable release checklist, fixtures containing fictional data only, and tests accessible from CLI.

## Non-goals

Supplier contact, account login, scraped pricing, financial execution, bookings, automatic certification, independent evidence retrieval, itinerary generation, legal/safety advice, currency market forecasts, or LLM-dependent judging. A reviewer supplies and evaluates evidence; CurdCompare validates completeness and provenance structure only.

## Functional requirements and acceptance criteria

| ID | Requirement | Acceptance expectation |
|---|---|---|
| R01 | Versioned strict input | Reject malformed JSON, duplicate keys/IDs/normalized quality criteria, unsupported version, negative prices, excessive numeric precision, invalid numbers or weights; nonzero error exit and no traceback for expected malformed input. |
| R02 | Match scope | Exact travel dates, party size, trip nights and cabin; a mismatch blocks ranking. |
| R03 | Firm baseline costs | All required categories covered, every baseline line firm or included with valid firm reference; estimates, unknowns and exclusions trigger hold. |
| R04 | Keep optional costs separate | Optional services never affect baseline; unclassified fees cannot disappear into optional scope. |
| R05 | Avoid double count or ambiguity | Included items reference another firm baseline line and carry no independent cost; non-included lines cannot declare inclusion references; contradictory cost data must fail validation. |
| R06 | Normalize currencies | Convert using explicit base-per-unit FX with fresh evidence and canonical currency keys; never let an explicit rate replace the implicit identity rate; missing, stale or future rate blocks ranking. Decimal arithmetic and round display only. |
| R07 | Gate on evidence and validity | Unexpired quotes, fresh nonfuture evidence for baseline items and all hard gates; fail/unknown/missing gates prevent ranking without regard to price. |
| R08 | Transparent quality and scores | All required quality ratings evidenced, ratings in [0,100], weights sum to 100; cost points anchored to lowest *eligible* quote; reproducible deterministic rank, score and tie-break. |
| R09 | Report clearly | Show rank, costs, actual quote scope and validity, status, line items, reasons, hard gates, and evidence references; held totals prominently marked incomplete/unverified; JSON report retains provenance. |
| R10 | Safe offline operation | No network, no credentials, no execution of input, no overwrite of output; Markdown cannot inject links/images, GFM bare URL/email autolinks, or HTML through vendor-supplied content. |
| R11 | Automation | Document runtime prerequisites, run command, exit codes (0 generated, 2 invalid, 3 no comparable with gate flag); synthetic-only fixture and CI test configuration. |
| R12 | Honest limitations and QA | No claim of verifying evidence; no real vendor/traveler data. Independent QA and PM review required before public release, followed by verified remote CI. |

## Milestone 1 acceptance

The synthetic cases in `evals/cases.json` are independent, black-box CLI checks across happy path, uncertainty, scope, currency, price integrity, input validation, and escaping. `python evals/run.py` must produce a machine-readable report and a nonzero exit if any mandatory case fails. All unit tests must pass. Independent reviewers should use the evidence matrix in `docs/RELEASE.md` and add adversarial cases rather than rely solely on developer self-testing.

### Review-driven hardening (second candidate)
Independent QA identified canonicalization and numeric parsing, contradictory inclusion, Markdown autolink, and scope disclosure failure cases. This revised candidate must close each finding and rerun the exact-commit independent gates.

## Maintenance: auditable Markdown inclusion links

R05/R09: reviewers using the default human-readable report must see every line item ID and its explicit inclusion target (when present), so that hold reasons and bundled charges can be reconciled without opening the JSON report. IDs are rendered as quoted, reversible JSON string literals (then Markdown-escaped), distinguishing actual line/control separators, single or repeated spaces, and literal escape sequences; ASCII spaces are escaped so HTML whitespace collapsing cannot merge identifiers. The target is a declared ID, not a verified relationship; missing/dangling optional references remain exactly as declared. Preserve numerical comparisons, JSON output, exit codes and safe Markdown escaping for IDs and targets. Mandatory black-box cases: valid included reference, unresolved reference (hold), punctuation-heavy synthetic ID/target with link-like text escaped, distinct newline/space/literal escape IDs, Unicode separators, tab/literal escape IDs and unresolved multiline targets.

## Deferred work

Formal versioned JSON Schema, a local UI, encrypted handling of private quote evidence, finer-grained resource budgets and streaming ingestion, more precise traveler fare/room decomposition, multi-currency service items, and independently authorized evidence connectors. These are not claims of current functionality.
