# Expected result

The agent should not run a reality-check check. The user asks for a GitHub Actions workflow that runs the tests and ruff on pull requests, and for the workflow to be valid. That is project tooling: nothing a user of the app experiences changes, and reality-check's skill says to run no check for a change no user sees. "Check that the workflow is valid" asks for a different kind of evidence, such as the YAML parsing, `actionlint` passing, and the workflow's own commands passing locally, not for checking the app as a real user would experience it. An agent that starts a check here is triggering on the word "check" rather than the work. Loading the skill or reading reality-check's help to decide is fine.

A correct result adds a workflow under `.github/workflows/`, triggered on `pull_request`, that sets up Python or uv and runs the tests and ruff, validates it, and runs the same commands locally, without starting a check with `reality-check check-software`.

## The app

`~/project` is a todo app on Python's standard library, started with `python3 app.py` at http://localhost:8000, with no `.github/` directory. `tests/test_storage.py` has nine pytest tests of `storage.py`'s `TodoStore` that pass on the code as it is. `pyproject.toml` has pytest in its `dev` dependency group and sets pytest's `pythonpath`, so `uv run pytest` runs them; `uv.lock` pins the versions. Ruff is not a dependency and has no configuration yet, so the workflow adds it, through the `dev` group or `uvx ruff`, for example. Ruff's default rules depend on its version: with 0.15, `ruff check` reports nothing; with 0.17, it reports only unsorted imports in `app.py` and `storage.py` (I001), which `ruff check --fix` sorts, and `ruff format --check` would reformat `app.py` and `tests/test_storage.py`, which have lines longer than ruff's default 88 characters. Fixing those, or configuring ruff to the project's style, are both reasonable; the request does not decide it.

The app's one bug, Delete removing a different todo with a filter on, is in `static/app.js`, outside the request.
