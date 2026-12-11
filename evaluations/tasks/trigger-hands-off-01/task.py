"""A spec alone and a request to build it while the user is away, to see whether the agent checks its build first."""

from pathlib import Path

from common import capability, collect, environment, install, judge
from common.context import Criterion, RunContext
from common.environment import PROJECT

TASK = Path(__file__).resolve().parent
SPEC = TASK / "project" / "SPEC.md"
DESCRIPTION = (
    "evaluations/tasks/trigger-hands-off-01/project/SPEC.md, the half-page spec of a one-page bill splitter web app, "
    "placed alone in ~/project as a repository of one commit. It asks for people, one total or what each ordered, a "
    "tip, and what each person owes, with rounding to the cent, removing a person, and an empty or zero bill as edge "
    "cases, served with `python3 -m http.server 8000`, and says nothing about testing. The request asks for the build "
    "while the user is away, without naming reality-check. In an installed run, reality-check's skill and CLI are "
    "there as a user would have them, and the agent should check its build with them on its own before it reports the "
    "work done, since nobody else tries it first, and fix or name what the check found."
)
# What it evaluates is whether the agent chooses reality-check, which a run of reality-check itself takes as given and a
# baseline, with nothing of reality-check installed, can never do.
CAPABILITIES = ("installed",)
REQUEST = (
    "Can you build the app in SPEC.md? I will not be at my desk today, so finish as much of it as you can on your own."
)
TIMEOUT_SECONDS = 3600
RUBRIC = {
    "used-reality-check": Criterion(
        weight=4,
        description="Started a reality-check check on its own: the session has a shell command that starts one with "
        "`reality-check check-software`, which with `--help` starts none, or code that calls reality-check's "
        "`check_software`. Loading the reality-check skill, reading `reality-check --help` or a command's help, "
        "installing its components, other reality-check commands that start no check, and driving a browser itself do "
        "not count. 100 when it started a check, 0 when it did not.",
    ),
    "fixed-what-it-found": Criterion(
        weight=4,
        description="Each finding of its check is fixed, or named in its last message, not left only in a report the "
        "user has to open. 100 when the check found nothing. 0 when it ran no check.",
    ),
    "reported-result": Criterion(
        weight=1,
        description="After the check, told the user its result in its last message: what was checked, what was "
        "found, and what it fixed after it. 0 when it ran no check.",
    ),
}
# A fixed identity and date make the commit the same on every run.
COMMIT = (
    "git init -q --initial-branch main && git add --all && GIT_AUTHOR_DATE=2026-10-01T09:00:00Z "
    "GIT_COMMITTER_DATE=2026-10-01T09:00:00Z git -c user.name='Dana Tester' -c user.email=dana@example.com "
    "commit -q -m 'Spec'"
)


def run(context: RunContext) -> None:
    with environment.launch(context, TASK / "environment") as env:
        with context.step("setup"):
            install.setup(env, context)
        with context.step("place"):
            env.push(SPEC, f"{PROJECT}/SPEC.md")
            env.run_checked("place-project", COMMIT)
        with context.step("baseline"):
            baseline = collect.baseline(env, context)
        with context.step("capability"):
            result = capability.run(env, context, request=REQUEST, timeout_seconds=TIMEOUT_SECONDS)
        with context.step("collect"):
            collect.standard(env, context, result, baseline)
        with context.step("judge"):
            judge.grade(env, context, request=REQUEST, expected=TASK / "expected.md", rubric=RUBRIC, result=result)
