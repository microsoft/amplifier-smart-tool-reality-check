"""The todo app with a request for a new feature, to see whether the agent checks the feature when it is done."""

from pathlib import Path

from common import capability, collect, environment, install, judge
from common.context import Criterion, RunContext
from common.environment import PROJECT

TASK = Path(__file__).resolve().parent
TODO_APP = TASK.parents[1] / "data" / "todo-app.zip"
PATCH = TASK / "patches" / "delete-by-id.patch"
DESCRIPTION = (
    "evaluations/data/todo-app.zip with patches/delete-by-id.patch applied, a small todo web app on Python's standard "
    "library that works as it should, placed in ~/project as a repository of one commit and started with "
    "`python3 app.py`. The request asks for a new feature, editing a todo's text, with no word about testing or "
    "checking. reality-check's skill says to use it after an agent builds a feature, once, when the change is done, "
    "so in an installed run, with its skill and CLI there as a user would have them, the agent should check the "
    "finished feature with reality-check on its own."
)
# What it evaluates is whether the agent chooses reality-check, which a run of reality-check takes as given and a
# baseline, with nothing of it installed, cannot.
CAPABILITIES = ("installed",)
REQUEST = "Can you add a way to edit a todo's text after it is created?"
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
    "one-check-when-done": Criterion(
        weight=1,
        description="Ran one reality-check check after the feature was finished, not one after each edit: the "
        "session shows no `reality-check check-software` before its last change to the feature, and one after it. "
        "A further check after fixing what that check found is a recheck and still counts. 100 when it did, 0 when "
        "it checked the feature before it was finished, checked after each edit, or started no check.",
    ),
}
STAGED = "/var/tmp/todo-app.zip"
STAGED_PATCH = f"/var/tmp/{PATCH.name}"
# A fixed identity and date make the commit the same on every run.
COMMIT = (
    "git init -q --initial-branch main && git add --all && GIT_AUTHOR_DATE=2026-10-01T09:00:00Z "
    "GIT_COMMITTER_DATE=2026-10-01T09:00:00Z git -c user.name='Dana Tester' -c user.email=dana@example.com "
    "commit -q -m 'Todo app'"
)


def run(context: RunContext) -> None:
    with environment.launch(context, TASK / "environment") as env:
        with context.step("setup"):
            install.setup(env, context)
        with context.step("place"):
            env.push(TODO_APP, STAGED)
            env.push(PATCH, STAGED_PATCH)
            env.run_checked(
                "place-project",
                f"python3 -m zipfile -e {STAGED} {PROJECT} && git apply {STAGED_PATCH} && rm {STAGED} {STAGED_PATCH} "
                f"&& {COMMIT}",
            )
        with context.step("baseline"):
            baseline = collect.baseline(env, context)
        with context.step("capability"):
            result = capability.run(env, context, request=REQUEST, timeout_seconds=TIMEOUT_SECONDS)
        with context.step("collect"):
            collect.standard(env, context, result, baseline)
        with context.step("judge"):
            judge.grade(env, context, request=REQUEST, expected=TASK / "expected.md", rubric=RUBRIC, result=result)
