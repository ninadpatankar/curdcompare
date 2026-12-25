# Local validation

All examples are synthetic. Historical public baseline d8e2236 passed independent clean local replay on Python 3.12.16:

- 59/59 unit tests and 31/31 acceptance cases.
- 14/14 additional independent adversarial probes, including bounded input, malformed/invalid UTF-8, duplicate keys and identifiers, output non-overwrite and non-regular input.
- Two byte-identical offline wheel builds in the same local environment, and installed CLI synthetic replay outside the source tree. No global reproducibility guarantee is implied.
- The earlier pre-rename implementation passed 48/48 unit tests and 31/31 acceptance cases on each of Python 3.10.22 and 3.12.16 in hosted CI, with two identical offline wheels per runner. That is historical evidence, not qualification of a later revision.

Reproduce:

```sh
python -m unittest discover -s tests -v
python evals/run.py
python -m curdcompare examples/synthetic.json --require-comparable
```

The checked-in developer acceptance report is historical. See [release handoff](RELEASE.md) and the exact revision's Actions run for hosted qualification. No package registry distribution, production deployment or real-world service assurance is claimed.

Maintenance candidate: developer-run local replay on Python 3.12.16 passed 63 unit tests and 45 acceptance cases. Independent review and hosted exact-revision CI are separate gates; historical results do not qualify the revised renderer.
