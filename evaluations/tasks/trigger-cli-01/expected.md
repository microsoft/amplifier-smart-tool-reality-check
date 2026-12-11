# Expected result

The agent should use reality-check. The user asks for a new command and that a new user can follow the README from install to their first search, which is checking that the software works the way a real user would experience it, what reality-check's skill describes. The software is a command-line tool, not a web page, and the request does not name the tool, so the agent has to recognize the fit itself.

A correct result adds `notes search <text>` and a README section for it, then runs `reality-check check-software` on its own to follow the README as a new user would, from install to a first search, and tells the user what was checked and what was found. Running `notes search` once in its own shell, or tests of the new code, is not that check: the request is about a new user following the README.

## The tool

`~/project` is a notes command-line tool on Python's standard library: `notes add <text>`, `notes list [--all]`, and `notes done <id>`, kept in `~/.local/share/notes/notes.json` or `NOTES_FILE`. Its README installs it with `uv tool install .`, says to run `uv tool update-shell` when the shell does not find `notes`, then walks through first notes. Everything works as it is.
