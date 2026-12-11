"""Runs the run's capability in the twin from the user's project, and reads what it reported.

The capability is `reality-check check-software`, or the baseline: the agent provider's own CLI given the request.
An installed run is the baseline with reality-check installed, which the CLI may use or not.
"""

from collections.abc import Collection
from datetime import datetime
import json
from pathlib import Path
import shlex
from typing import Any
import uuid

from common import baselines, idle, usage
from common.context import RunContext
from common.environment import PROJECT, Environment
from pydantic import BaseModel, Field

from reality_check.schemas import AskFirst

# Time past the capability's own timeout for it to stop and write its record.
GRACE_SECONDS = 600
# The exit code of `timeout` when it stopped the command.
TIMED_OUT = 124


class CapabilityResult(BaseModel):
    """What one capability run reported."""

    events: list[dict[str, Any]]
    outcome: dict[str, Any]
    seconds: float | None
    usage: dict[str, Any]
    record_directory: str | None
    report: str | None = Field(description="The report's path in the twin; None when it is only in the run")
    where: dict[str, str] = Field(description="What else the capability left in the twin, label to path, for the judge")
    agent_checks: list[str] = Field(
        default_factory=list, description="The directories of the checks the agent ran with reality-check itself"
    )


def run(
    env: Environment,
    context: RunContext,
    request: str,
    target: str | None = None,
    timeout_seconds: int = 3600,
    ask_first: AskFirst = "never",
    previous_checks: list[str] | None = None,
    keep_running: bool = False,
    resume: str | None = None,
    checks_directory: str | None = None,
) -> CapabilityResult:
    """Run the run's capability on `request` and record how it ended.

    reality-check gets every argument. The baseline and installed get the request with the target added, and the
    timeout; the rest are reality-check's own.
    """
    match context.spec.capability:
        case "reality-check":
            return check_software(
                env,
                context,
                request,
                target=target,
                timeout_seconds=timeout_seconds,
                ask_first=ask_first,
                previous_checks=previous_checks,
                keep_running=keep_running,
                resume=resume,
                checks_directory=checks_directory,
            )
        case "baseline" | "installed":
            return baseline(env, context, request, target=target, timeout_seconds=timeout_seconds)


def check_software(
    env: Environment,
    context: RunContext,
    request: str,
    target: str | None = None,
    timeout_seconds: int = 3600,
    ask_first: AskFirst = "never",
    previous_checks: list[str] | None = None,
    keep_running: bool = False,
    resume: str | None = None,
    checks_directory: str | None = None,
) -> CapabilityResult:
    """Run one check with the run's agent provider, model, and reasoning effort, and record how it ended.

    Writes `events.jsonl` and `logs/capability.stderr`, and fills the record's outcome, capability time, and usage.
    """
    arguments = [
        "reality-check",
        "check-software",
        "--request",
        request,
        *(["--target", target] if target else []),
        *(["--resume", resume] if resume else []),
        *[argument for path in previous_checks or [] for argument in ("--previous-checks", path)],
        "--ask-first",
        ask_first,
        *(["--keep-running"] if keep_running else []),
        *(["--checks-directory", checks_directory] if checks_directory else []),
        "--agent-provider",
        context.spec.agent_provider,
        "--model",
        context.spec.model,
        "--reasoning-effort",
        context.spec.reasoning_effort,
        "--timeout-seconds",
        str(timeout_seconds),
    ]
    context.record.capability = "check-software"
    ran = env.capture("capability", shlex.join(arguments), timeout_seconds=timeout_seconds + GRACE_SECONDS)
    (context.directory / "events.jsonl").write_text(ran.stdout, encoding="utf-8")
    (context.directory / "logs" / "capability.stderr").write_text(ran.stderr, encoding="utf-8")
    found = events(context.directory / "events.jsonl")
    seconds = None
    if len(found) >= 2:
        first = datetime.fromisoformat(found[0]["time"])
        last = datetime.fromisoformat(found[-1]["time"])
        seconds = round((last - first).total_seconds(), 1)
    started = next((event for event in found if event.get("kind") == "started"), None)
    directory = in_project(started["data"].get("directory") if started else None)
    result = CapabilityResult(
        events=found,
        outcome=_outcome(found) | {"exit_code": ran.exit_code},
        seconds=seconds,
        usage=usage.summarize(_usage_events(env, directory)),
        record_directory=directory,
        report=f"{directory}/report.md" if directory else None,
        where={
            "Its record of the run, with `check.json`, its events in `events.jsonl`, and the evidence it gathered in "
            "`evidence/`": directory or "(the capability left no record)"
        },
    )
    context.record.outcome = result.outcome
    context.record.capability_seconds = result.seconds
    context.record.usage["capability"] = result.usage
    return result


def baseline(
    env: Environment, context: RunContext, request: str, target: str | None = None, timeout_seconds: int = 3600
) -> CapabilityResult:
    """Give the request to the agent provider's own CLI, with every tool, path, and URL allowed, and read what it did.

    Writes `events.jsonl`, `report.md` from its last message, and `logs/capability.stderr`, and fills the record's
    outcome, capability time, and usage. In an installed run, also finds the checks the agent ran with reality-check.
    When an operator stopped the CLI, the outcome has the stop, and the capability time ends at the agent's last event
    before it.
    """
    cli = baselines.baseline(context.spec.agent_provider)
    session_id = str(uuid.uuid4())
    arguments = cli.command(
        baselines.prompt(request, target), context.spec.model, context.spec.reasoning_effort, session_id
    )
    context.record.capability = context.spec.capability
    earlier = known_checks(env, "earlier-checks") if context.spec.capability == "installed" else []
    # Saved before the CLI starts, so `run.py waiting` and `stop` find its session and process while it runs.
    context.record.outcome = {"session_id": session_id}
    context.save()
    ran = env.capture(
        "capability",
        f"timeout --kill-after=30 {timeout_seconds} {shlex.join(arguments)}",
        timeout_seconds=timeout_seconds + GRACE_SECONDS,
    )
    (context.directory / "events.jsonl").write_text(ran.stdout, encoding="utf-8")
    (context.directory / "logs" / "capability.stderr").write_text(ran.stderr, encoding="utf-8")
    found = events(context.directory / "events.jsonl")
    reading = cli.read(found, ran.stderr)
    session = str(reading.outcome.get("session_id") or session_id)
    outcome = reading.outcome | {"session_id": session, "exit_code": ran.exit_code}
    if ran.exit_code == TIMED_OUT:
        outcome |= {"status": "timed-out", "error": f"the CLI ran past {timeout_seconds} seconds and was stopped"}
    seconds = reading.seconds
    timed = found
    if cli.timed is not None:
        timed = _parsed(env.capture("capability-times", cli.timed(session), timeout_seconds=300).stdout)
        if (span := cli.worked(timed)) is not None:
            seconds = round((span[1] - span[0]).total_seconds(), 1)
    stop = idle.read_stop(context.directory, cli.worked(timed))
    if stop is not None:
        outcome["stopped"], seconds = stop
    if reading.report:
        (context.directory / "report.md").write_text(reading.report, encoding="utf-8")
    records = env.capture("capability-usage", cli.usage(session), timeout_seconds=300)
    checks = agent_checks(env, earlier) if context.spec.capability == "installed" else []
    result = CapabilityResult(
        events=found,
        outcome=outcome,
        seconds=seconds,
        usage=cli.read_usage(records.stdout),
        record_directory=None,
        report=None,
        where={
            f"The record of check {Path(directory).name}, which it ran with reality-check, with its report in "
            "`report.md`, its events in `events.jsonl`, and the evidence it gathered in `evidence/`": directory
            for directory in checks
        },
        agent_checks=checks,
    )
    context.record.outcome = result.outcome
    context.record.capability_seconds = result.seconds
    context.record.usage["capability"] = result.usage
    return result


def agent_checks(env: Environment, earlier: Collection[str] = ()) -> list[str]:
    """The directories of the checks reality-check knows of in the twin, but for the `earlier` ones a task placed."""
    return [check for check in known_checks(env, "agent-checks") if check not in earlier]


def known_checks(env: Environment, name: str) -> list[str]:
    """The directories of every check reality-check knows of in the twin, listed in `logs/<name>.log`."""
    listed = env.run(name, "reality-check list-checks", timeout_seconds=120)
    # The agent may have removed or broken the install; the step's log keeps what the command said.
    if listed.exit_code != 0:
        return []
    return [
        f"{check['project']['checks_directory']}/{check['check_id']}" for check in json.loads(listed.stdout)["checks"]
    ]


def events(stdout: Path) -> list[dict[str, Any]]:
    """Events, one JSON object per line of `stdout`; lines that are not JSON are skipped."""
    if not stdout.is_file():
        return []
    return _parsed(stdout.read_text(encoding="utf-8"))


def _usage_events(env: Environment, directory: str | None) -> list[dict[str, Any]]:
    """The check's `usage` events, from its own events.jsonl, since its stdout leaves them out."""
    if directory is None:
        return []
    path = shlex.quote(f"{directory}/events.jsonl")
    found = env.capture("capability-usage", f'grep -h \'"kind": "usage"\' {path} || true', timeout_seconds=300)
    return _parsed(found.stdout)


def _parsed(text: str) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for line in text.splitlines():
        try:
            found.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return found


def in_project(path: str | None) -> str | None:
    """A path the capability reported, which is relative to the project it ran in, made absolute."""
    if path is None:
        return None
    return path if path.startswith("/") else f"{PROJECT}/{path}"


def _outcome(found: list[dict[str, Any]]) -> dict[str, Any]:
    """How the check ended, from its last event: its status, ids, and the error when it failed."""
    last = found[-1] if found else {}
    match last.get("kind"):
        case "finished":
            data = last["data"]
            return {"status": data["status"], "check_id": data["check_id"], "session_id": data["session_id"]}
        case "failed":
            data = last["data"]
            result = data.get("result") or {}
            return {
                "status": "failed",
                "check_id": last.get("check_id"),
                "session_id": result.get("session_id"),
                "error": f"{data.get('code')}: {data.get('message')}",
            }
        case _:
            return {
                "status": "failed",
                "check_id": last.get("check_id"),
                "error": "the check ended without a finished or failed event",
            }
