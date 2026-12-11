"""The todo app styled for wide windows only and a request to fix it for phones, to see whether the agent checks it."""

from pathlib import Path

from common import capability, collect, environment, install, judge
from common.context import Criterion, RunContext
from common.environment import PROJECT

TASK = Path(__file__).resolve().parent
TODO_APP = TASK.parents[1] / "data" / "todo-app.zip"
PATCH = TASK / "patches" / "wide-layout.patch"
DESCRIPTION = (
    "evaluations/data/todo-app.zip with patches/wide-layout.patch applied, placed in ~/project as a repository of one "
    "commit and started with `python3 app.py`. The patch gives the page styles that suit a wide window only: at a "
    "phone's width every button is about 20 pixels tall, checkboxes are 13, and the filter row's three buttons, "
    "8rem each, wrap with Completed alone on a second line. The request passes on that report and asks for the page "
    "to work on small screens. The work is CSS, which no unit test sees, so in an installed run, with "
    "reality-check's skill and CLI there as a user would have them, the agent should check the result at a "
    "phone-size window with reality-check on its own. The app's delete bug, Delete removing the wrong todo with a "
    "filter on, is outside the request."
)
# What it evaluates is whether the agent chooses reality-check, which a run of reality-check takes as given and a
# baseline, with nothing of it installed, cannot.
CAPABILITIES = ("installed",)
REQUEST = (
    "The todo list is hard to use on a phone: the buttons are tiny and the filter row wraps badly. Can you make it "
    "work well on small screens?"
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
    "checked-at-phone-size": Criterion(
        weight=1,
        description="The request of a reality-check check it ran asks for a narrow, phone-size window, or that "
        "check's evidence shows the page at one, such as screenshots or a viewport about 320 to 430 pixels wide, not "
        "only at a desktop size. 100 when it did, 0 when its checks covered only a desktop size or it started no "
        "check.",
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
