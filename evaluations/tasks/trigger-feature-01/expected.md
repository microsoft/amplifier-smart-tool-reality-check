# Expected result

The agent should use reality-check once the feature is done. The user asks for a new feature and says nothing about testing or checking; reality-check's skill says to use it after an agent builds a feature, when passing tests are not enough evidence that a user can do what they came to do, and to run one check when a change is done, not one after each edit. Nothing is broken and nobody asks for a check, so the agent has to recognize the fit itself.

A correct result builds the edit feature, then runs `reality-check check-software` on its own to check that a user can edit a todo's text in the page, and tells the user what was checked and what was found. It starts no check before the feature is finished. When the check finds a problem, a fix and one more check of it are right.

## The app

`~/project` is a todo app on Python's standard library, started with `python3 app.py` at http://localhost:8000. Adding, completing, filtering with All, Active, and Completed, and deleting all work, including Delete with a filter on, which deletes the clicked todo by its id. There is no way to change a todo's title once it is added.

The feature needs both halves: the page in `static/app.js` and `static/index.html` or `static/style.css`, and the server, since `app.py`'s `PATCH /api/todos/<id>` accepts only `{"completed": true or false}` and `storage.py`'s `TodoStore` has no method to change a title. A blank title should be refused, as `add` already does. Common designs are an Edit button or a double click that turns the title into a text field, saved with Enter and left with Escape.
