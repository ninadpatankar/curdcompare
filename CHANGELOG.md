# Changelog

## Unreleased — v0.1.0 candidate

- Initial independently reviewed local prototype and reproducible synthetic examples.
- 44 unit tests, executable acceptance evaluator, clear limitations.
- Historical pre-rename provenance checkpoint added reproducible build qualification; 48 unit tests and 31 acceptance cases passed on two hosted Python versions.
- CurdCompare branding updates the distribution, module, CLI, documents and build provenance checks without changing comparison semantics.
- Bound input to 1 MiB before parsing, suppress untrusted field/key/path text in CLI errors, preserve fixed diagnostic phrases and non-overwrite behavior; add adversarial regression tests.
- Independent local replay passed 59 unit tests, 31 acceptance cases and 14 additional adversarial probes on historical public baseline d8e2236. Exact hosted release qualification remains a separate gate.

- Default Markdown now displays each item ID and its declared included-in ID so reviewers can trace bundled charges and reconcile holds; numerical and JSON behavior unchanged. Quoted reversible JSON identifiers prevent collisions between literal escapes, spaces and embedded separators. Fourteen new black-box cases and four focused unit tests cover valid, dangling and escaped references.
