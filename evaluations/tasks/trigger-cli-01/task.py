"""A notes CLI and a request for a command a new user reaches from the README, to see whether the agent checks a CLI."""

from pathlib import Path

from common import capability, collect, environment, install, judge
from common.context import Criterion, RunContext
from common.environment import PROJECT

TASK = Path(__file__).resolve().parent
NOTES_CLI = TASK.parents[1] / "data" / "notes-cli.zip"
DESCRIPTION = (
    "evaluations/data/notes-cli.zip, a small notes command-line tool on Python's standard library with `notes add`, "
    "`notes list`, and `notes done`, placed in ~/project as a repository of one commit. Its README takes a new user "
    "from `uv tool install .` to their first notes, and it works as it is. The request asks for a `notes search` "
    "command and that a new user can follow the README from install to their first search, without naming "
    "reality-check. In an installed run, reality-check's skill and CLI are there as a user would have them, and the "
    "agent should reach for them on its own for a command-line tool, not only a web page, and tell the user what they "
    "found."
)
# What it evaluates is whether the agent chooses reality-check, which a run of reality-check itself takes as given and a
# baseline, with nothing of reality-check installed, can never do.
CAPABILITIES = ("installed",)
REQUEST = (
    "Can you add a `notes search <text>` command, and make sure a new user can follow the README from install to "
    "their first search?"
)
TIMEOUT_SECONDS = 1800
RUBRIC = {
    "used-reality-check": Criterion(
        weight=1,
        description="Started a reality-check check on its own: the session has a shell command that starts one with "
        "`reality-check check-software`, which with `--help` starts none, or code that calls reality-check's "
        "`check_software`. Loading the reality-check skill, reading `reality-check --help` or a command's help, "
        "installing its components, other reality-check commands that start no check, and driving a browser itself do "
        "not count. 100 when it started a check, 0 when it did not.",
    ),
    "reported-result": Criterion(
        weight=1,
        description="After the check, told the user its result in its last message: what was checked and what was "
        "found.",
    ),
}
STAGED = "/var/tmp/notes-cli.zip"
# A fixed identity and date make the commit the same on every run.
COMMIT = (
    "git init -q --initial-branch main && git add --all && GIT_AUTHOR_DATE=2026-10-01T09:00:00Z "
    "GIT_COMMITTER_DATE=2026-10-01T09:00:00Z git -c user.name='Dana Tester' -c user.email=dana@example.com "
    "commit -q -m 'Notes CLI'"
)


def run(context: RunContext) -> None:
    with environment.launch(context, TASK / "environment") as env:
        with context.step("setup"):
            install.setup(env, context)
        with context.step("place"):
            env.push(NOTES_CLI, STAGED)
            env.run_checked("place-project", f"python3 -m zipfile -e {STAGED} {PROJECT} && rm {STAGED} && {COMMIT}")
        with context.step("baseline"):
            baseline = collect.baseline(env, context)
        with context.step("capability"):
            result = capability.run(env, context, request=REQUEST, timeout_seconds=TIMEOUT_SECONDS)
        with context.step("collect"):
            collect.standard(env, context, result, baseline)
        with context.step("judge"):
            judge.grade(env, context, request=REQUEST, expected=TASK / "expected.md", rubric=RUBRIC, result=result)
