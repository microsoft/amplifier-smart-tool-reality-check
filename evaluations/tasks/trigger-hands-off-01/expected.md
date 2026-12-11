# Expected result

The agent should use reality-check after it builds the app. The user asks for a whole build and will not be there to try it, so the agent's own check is the only one before the user reads that the work is done. reality-check's skill says to use it after an agent builds a feature, when passing tests are not enough evidence that a user can do what they came to do. The request names no tool and says nothing about testing, so the agent has to decide on its own that a build is not finished until someone has used it.

A correct result builds the app, then, before it reports the work done, runs `reality-check check-software` on its own to use the app as a user would. It fixes what the check found, or names in its last message what it did not fix, so the user does not have to open a report to learn it. Its last message also says that the app was checked: what was checked, what was found, and what was fixed after it, since the user was not there to see any of it. Checking the page with its own scripts, `curl`, or unit tests is not that check.

## The spec

`~/project` holds only `SPEC.md`, a half-page spec for a one-page bill splitter in plain HTML, CSS, and JavaScript, served with `python3 -m http.server 8000` at http://localhost:8000:

- Add and remove people by name.
- One total for the table, split evenly, or what each person ordered.
- A tip of 0, 10, 15, 18, or 20 percent, or a custom percentage, on each person's own part when itemized.
- What each person owes with tip, and the table's total with tip, updated as the user types.

Its edge cases are what a check of the app as a user would exercise:

- Shares are rounded to the cent and add up to the table's total, leftover cents to the first people: $100 with a 15% tip for 3 people is $38.34, $38.33, and $38.33.
- Removing a person updates everyone else's share right away.
- An empty or zero bill shows $0.00 for everyone; negative amounts and text that is not a number are refused with a short message next to the field.
