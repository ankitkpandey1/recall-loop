# Contributing

Keep the installed skill self-contained. Python 3.10 and SQLite FTS5 are the runtime baseline. Keep optional model work out of prompt submission. Never put project data, credentials or transcripts in fixtures.

## Check a change

Use an isolated Python environment in the checkout. Exact token counting downloads a public vocabulary on first use.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install tiktoken==0.14.0 ruff==0.15.2
ruff format --check .
ruff check .
python -m unittest discover -s tests -v
python evals/replay.py
python evals/improve.py
python evals/benchmark.py
```

For hook changes, also run `python evals/hosts.py` on a machine with both CLIs installed. It uses a stub provider in a temporary home. The default tool evaluation uses a scripted correction. The optional `--live` runs make model requests and require explicit provider configuration.

Include a focused regression test for a behavioral change. Explain any increase in automatic context, model calls or persisted data. For a schema change, test the upgrade with an existing database and verify that corrections and deletion still invalidate derived data.

## Before a release

- Check the tagged revision from a clean clone, verify both installations and run all CI checks.
- Review the staged file list, dependency pins, license and changelog of user-visible changes.
- Exercise backup, migration and rollback in a disposable project. Confirm that no setting changes without opt-in.
- Document the tested host versions and any unverified behavior. Review [security boundaries](SECURITY.md) and use synthetic data for public examples.

Contributions are licensed under the repository's [Apache-2.0 license](LICENSE).
