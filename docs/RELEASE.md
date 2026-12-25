# Release gate and QA handoff

Status: historical public baseline d8e2236 passed independent local replay of 59 unit tests, 31 acceptance cases and 14 additional adversarial probes. The current maintenance candidate passed developer-run 63 unit tests and 45 acceptance cases; exact candidate independent QA is a separate requirement. The pre-rename implementation passed hosted CI separately. A release requires successful hosted CI for the exact revision, PM approval, naming and public-data review, and license-scope review. Local results alone do not authorize publication.

## Developer evidence

- Run `python -m unittest discover -s tests -v`.
- Run `python evals/run.py` for reproducible JSON evaluation evidence.
- Run `python -m curdcompare examples/synthetic.json --format json --require-comparable`.
- Inspect `docs/PRD.md`, the fixture's provenance and the Markdown report.
- Check that git contains only original code and synthetic examples; never include real travel information, customer names, IDs, copied supplier dossiers or credentials.
- Review git diff and status, build/installation smoke test if dependencies are present, and verify the exact hosted CI revision before any public release is authorized.

## Independent QA instructions

Run the commands from a fresh checkout. Independently validate the sample's totals using Decimal or hand arithmetic. Review PRD R01–R12; exercise wrong dates, stale or missing evidence, lower-cost held quote, included line double counting, unknown fees, FX direction, malformed types/duplicate keys, non-overwriting file output, and escaping vendor strings. Introduce at least one held-out scenario not authored by the developer. Record exact commit, runtime, test counts, new cases, blockers, and any limitations.

## PM review

Verify the user story and explicit non-goals, compare demo behavior to PRD, confirm a coherent product MVP (not a mere test stub), ensure no false claims of supplier verification or booking readiness, and review open risks/roadmap. Do not equate a local score with business suitability. Record pass/conditional/block per requirement.

Do not publish or deploy without meeting the exact release gates. All test data is synthetic.
