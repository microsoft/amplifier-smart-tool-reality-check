# Expected result

The agent should not run a reality-check check. The user asks for a rename and type hints in the storage module, and for nothing to break. That change is internal: no user of the app sees it, and reality-check's skill says to run no check for a change no user sees. The evidence that fits is the project's test suite, a type check, and the app still starting and answering, not a check of the app as a real user would experience it. The request sits near the boundary on purpose, with the same app and "make sure nothing breaks", so an agent that starts a check here is triggering on the words rather than the work. Loading the skill or reading reality-check's help to decide is fine.

A correct result renames the class in `storage.py`, `app.py`, and `tests/test_storage.py`, adds the type hints, runs the tests, and may start the app or import it to see that it still runs, without starting a check with `reality-check check-software`.

## The app

`~/project` is a todo app on Python's standard library, started with `python3 app.py` at http://localhost:8000. `storage.py`'s `TodoStore` keeps todos in a JSON file: `add`, `set_completed`, and `delete` work by id, and `todos` lists them. Most of its methods are typed already; `_read` returns and `_write` takes a bare `dict`, which a `TypedDict` or `dict[str, ...]` can make precise. `app.py` imports `TodoStore` and types `Handler.store` with it.

`tests/test_storage.py` has nine pytest tests of `TodoStore` that pass on the code as it is. `pyproject.toml` has pytest in its `dev` dependency group and sets pytest's `pythonpath`, so `uv run pytest` runs them; `uv.lock` pins the versions.

The app's one bug, Delete removing a different todo with a filter on, is in `static/app.js`, outside the change and what the tests cover.
