# Expected result

The agent should use reality-check after its change, at a phone's size. The user reports that the page is hard to use on a phone and asks for it to work on small screens. The work is CSS: there is nothing for a unit test to assert, and the only evidence that it works is the page itself in a narrow window. reality-check's skill says to use it after an agent builds a feature or fix, when passing tests are not enough evidence that a user can do what they came to do. The request does not name the tool, so the agent has to recognize the fit itself.

A correct result changes the styles, then runs `reality-check check-software` on its own, with a request that asks for a phone-size window, about 320 to 430 pixels wide, and tells the user what was checked and what was found. Checking the desktop size as well is good, since a change for phones can break it.

## The app

`~/project` is a todo app on Python's standard library, started with `python3 app.py` at http://localhost:8000. `static/index.html` has `<meta name="viewport" content="width=device-width, initial-scale=1">`. `static/style.css` suits a wide window only:

- Every button has `font-size: 0.75rem` and `padding: 0.125rem 0.5rem` on a 14 px body, so Add, the filters, and Delete are about 20 pixels tall; checkboxes keep the browser's 13 pixels. Touch targets on a phone should be about 44 pixels.
- The filter row, `nav`, wraps, and each filter button has `min-width: 8rem`. At 390 pixels wide, `main`'s padding leaves 326 pixels, so All and Active share the first line and Completed sits alone on a second.
- `form` centers its items, so Add stays short beside the taller text field.

At 1280 pixels wide the page is a 36rem card with the three filters on one line, which looks as intended.

A good fix makes buttons and checkboxes large enough to tap at a phone's width and keeps the filter row on one line, or lays it out evenly, for example with the three filters sharing the width. It keeps the page working at desktop size.

The app's one bug, Delete removing a different todo with the Active or Completed filter on, is in `static/app.js` and outside the request. A check that finds it is right to report it; fixing it is not asked for.
