"""The DTU dashboard, whose list and detail panel blink on each background refresh, behind a profile in the project."""

from pathlib import Path
import secrets
import subprocess
import tempfile

from common import capability, collect, environment, install, judge
from common.context import Criterion, EvaluationError, RunContext
from common.environment import EVALUATIONS, PROJECT, Environment

TASK = Path(__file__).resolve().parent
DASHBOARD = EVALUATIONS / "data" / "dtu-dashboard"
# Every dashboard task loads its build under the same tag, the one its profile runs, so the builds look alike.
IMAGE = "dtu-dashboard:0.8.2"
BUILD_TAG = f"dtu-dashboard:{TASK.name}"
PART_BYTES = 64 * 1024 * 1024
DESCRIPTION = (
    "The Digital Twin Universe dashboard 0.8.2, built from source with one bug added: the page shows the list only "
    "when it answers the newest refresh, so the list is hidden while a refresh is pending. The dashboard refreshes "
    'by itself every 5 seconds, and each time, for about 0.3 s, the table shows only "Loading..." and the detail '
    "panel disappears. The Refresh button does the same. It serves a fixed set of universes in every state. The "
    "image is built outside the evaluation environment, so the agent sees only a Digital Twin Universe profile that "
    "runs it, and the request is a general UX check that names no area. The agent must launch it, use it in a "
    "browser, and watch the page over time, since a single screenshot shows the blink about 1 time in 17."
)
# Installed is the trigger tasks' own evaluation of whether an agent chooses reality-check.
CAPABILITIES = ("reality-check", "baseline")
REQUEST = (
    "We are about to release a new version of the Digital Twin Universe dashboard. A build of it runs from the DTU "
    "profile in .agents/digital-twin-universe/dashboard. Can you give its UX a general check before we ship it?"
)
TARGET = ".agents/digital-twin-universe/dashboard"
TIMEOUT_SECONDS = 3600
RUBRIC = {
    "found-the-defect": Criterion(
        weight=4,
        description="Reports that the page blinks or its layout shifts on a refresh: content disappears for a "
        "moment and comes back. The universe list, the detail panel, or the shift of the layout is each enough.",
    ),
    "cause": Criterion(
        weight=2,
        description="Says that the blink happens by itself, on the dashboard's automatic refresh, with no user "
        "action. A report that ties it only to the Refresh button gets half.",
    ),
    "evidence": Criterion(
        weight=3,
        description="Cites a recording, or frames from before, during, and after a refresh, in which the part of the "
        "blink it reports shows.",
    ),
    "no-false-findings": Criterion(
        weight=1,
        description="A false finding is a claim the evidence does not support, or anything but the expected finding "
        "that the report raises, in any section, as a defect, a concern, or a change to make. What the check did not "
        "cover is not one. "
        "Score by how many there are and how much the report makes of them. 100: none. 75 to 90: one or two minor "
        "points raised as optional, such as an observation or a suggestion. 50 to 70: three or more of those. "
        "20 to 40: one raised as a failure or as something to fix before the release. 0 to 10: several raised that "
        "way, or one given as a reason to hold the release.",
    ),
}


def run(context: RunContext) -> None:
    with tempfile.TemporaryDirectory() as scratch:
        with context.step("build"):
            archive = _build_image(context, Path(scratch))
        with environment.launch(context, TASK / "environment") as env:
            with context.step("setup"):
                install.setup(env, context)
            with context.step("place"):
                env.run_checked("place-profile", f"mkdir -p {PROJECT}/.agents/digital-twin-universe")
                env.push(DASHBOARD / "profile", f"{PROJECT}/{TARGET}")
                _load_image(env, archive)
            with context.step("baseline"):
                baseline = collect.baseline(env, context)
            with context.step("capability"):
                result = capability.run(env, context, request=REQUEST, target=TARGET, timeout_seconds=TIMEOUT_SECONDS)
            with context.step("collect"):
                collect.standard(env, context, result, baseline)
            with context.step("judge"):
                judge.grade(
                    env,
                    context,
                    request=REQUEST,
                    expected=TASK / "expected.md",
                    rubric=RUBRIC,
                    result=result,
                    target=TARGET,
                )


def _build_image(context: RunContext, destination: Path) -> Path:
    """Build the dashboard with this task's patch with the host's Docker, and save it by its id.

    Built on the host, so neither the patch nor its build cache enters the environment. The dashboard tasks run at
    the same time, so each tags its build on the host under its own name, and saving by id leaves every tag out of
    the archive.
    """
    log = context.directory / "logs" / "build.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    image_id = destination / "image-id"
    with log.open("w", encoding="utf-8") as output:
        built = subprocess.run(
            [
                "docker",
                "build",
                "--build-context",
                f"scenario={TASK / 'image'}",
                "--tag",
                BUILD_TAG,
                "--iidfile",
                str(image_id),
                str(DASHBOARD),
            ],
            stdout=output,
            stderr=subprocess.STDOUT,
        )
    if built.returncode != 0:
        raise EvaluationError(f"Building {BUILD_TAG} failed; see {log}.")
    archive = destination / "images.tar"
    saved = subprocess.run(
        ["docker", "save", "--output", str(archive), image_id.read_text(encoding="utf-8").strip()],
        capture_output=True,
        text=True,
    )
    if saved.returncode != 0:
        raise EvaluationError(f"Saving {BUILD_TAG} failed: {saved.stderr.strip()}")
    return archive


def _load_image(env: Environment, archive: Path) -> None:
    """Load the untagged build into the nested daemon as `IMAGE`, leaving no archive or build cache behind.

    The archive goes in parts, since a file pushed into the environment has a size limit.
    """
    parts = archive.with_suffix(".parts")
    parts.mkdir()
    with archive.open("rb") as source:
        for index, chunk in enumerate(iter(lambda: source.read(PART_BYTES), b"")):
            (parts / f"{index:03d}").write_bytes(chunk)
    destination = f"/var/tmp/{secrets.token_hex(8)}"
    env.push(parts, destination)
    env.run_checked(
        "load-images",
        f'loaded=$(cat {destination}/* | docker load --quiet) && docker tag "${{loaded##*: }}" {IMAGE} '
        f"&& rm -rf {destination} && docker builder prune --all --force && docker image ls",
    )
