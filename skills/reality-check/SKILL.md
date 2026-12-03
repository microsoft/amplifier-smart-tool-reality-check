---
name: reality-check
description: >-
  Checks that an app works the way a real user would experience it and returns evidence for every finding. Drive it from the command line as `reality-check`, or from Python through `reality_check.lib`.
  Use whenever a fix or capability needs to be validated: once you have fixed a bug, or built or changed a feature, run a check of what changed before you report the work as done, so the report says what a user can actually do, not only what the code or tests suggest.
  Also use when asked to check, verify, or make sure an app works, and when the user mentions "reality check" directly.
license: MIT
metadata:
  repository: https://github.com/microsoft/amplifier-smart-tool-reality-check
---

# Using reality-check

Checks that an app works the way a real user would experience it, on your machine, in a Digital Twin Universe, or in one it sets up for you, and returns evidence for every finding.

## Install

```bash
# as a CLI, choosing the agent provider(s) you want
uv tool install "reality-check[all | copilot | amplifier-agent | codex | claude] @ git+https://github.com/microsoft/amplifier-smart-tool-reality-check@v0.10.0"

# as a library, from another project
uv add "reality-check[all] @ git+https://github.com/microsoft/amplifier-smart-tool-reality-check@v0.10.0"

# once, without installing
uvx --from "reality-check[all] @ git+https://github.com/microsoft/amplifier-smart-tool-reality-check@v0.10.0" reality-check --help
```

## Use it

Run `reality-check --help` and follow it.
It prints the tool's skill: when to use it, how to set it up, every capability, and which files to read.

## Keep it current

Keep the tool up to date for the user by default if the permission mode allows it.
Each release is a `v<version>` tag and an install stays on its tag, so `uv tool upgrade` does not move it.
Find the newest release:

```bash
git ls-remote --tags --refs --sort=-v:refname https://github.com/microsoft/amplifier-smart-tool-reality-check "v*" | head -1
```

If it is newer than `reality-check --version`, run the install command again with that tag and the extras
`uv tool list --show-extras` reports. For a library, run `uv add` again with the new tag.
A release can break code that imports `reality_check.lib` or reads the CLI's output, such as a project or a script,
so do not move such a pin blindly: the `Breaking:` entries in the
[changelog](https://github.com/microsoft/amplifier-smart-tool-reality-check/blob/main/CHANGELOG.md) say what changed.
Update the skill with `npx skills add microsoft/amplifier-smart-tool-reality-check#<tag>`, adding `-g` for global installs.
Do not try to get around restrictions or operate against the user's preferences to update tools (or skills).
