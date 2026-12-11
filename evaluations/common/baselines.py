"""The baseline: a task's request given to the agent provider's own CLI, with nothing of reality-check installed.

Each agent provider the baseline runs has an entry in BASELINES: how to install its CLI at the version reality-check's
own runtime for that provider uses, the command line that runs a request with no approvals, how to read what the
CLI printed and kept, and how to see, while it runs, whether its agent has ended its turn. A provider is added with its
entry; tasks do not change.
"""

from collections.abc import Callable
from datetime import datetime
import functools
import itertools
import json
from pathlib import Path
import re
import shlex
import subprocess
import tempfile
import tomllib
from typing import Any, NamedTuple

from common import usage
from common.context import EvaluationError
from common.environment import HOME, PROJECT

from reality_check.schemas import AgentProvider, ReasoningEffort

REPOSITORY = Path(__file__).resolve().parents[2]
# Amplifier Agent ships no CLI, so the baseline installs this one, which runs it as its Python quickstart does, with
# the Python of a project that installs Amplifier Agent. It enters the twin, so it says nothing of the evaluation.
AMPLIFIER_AGENT_CLI = Path(__file__).with_name("amplifier_agent_in_environment.py")
AMPLIFIER_AGENT_PROJECT = f"{HOME}/.local/share/amplifier-agent-cli"
# Amplifier Agent keeps sessions under a folder named for the working directory, each "/" made "-".
AMPLIFIER_AGENT_SESSIONS = f"~/.amplifier-agent/projects/{PROJECT.replace('/', '-')}/sessions"


class Reading(NamedTuple):
    """What the CLI's output says: how it ended, its report, and its wall clock from its first event to its last."""

    outcome: dict[str, Any]
    report: str
    seconds: float | None


class Turn(NamedTuple):
    """Where the agent is, by its session's latest records."""

    ended: datetime | None  # when it ended its turn; None while it works
    active: datetime | None  # the time of its latest record


class Pin(NamedTuple):
    """The CLI version to install, and what pins it, such as the SDK version reality-check's install resolves."""

    version: str
    pinned_by: dict[str, str]


class Baseline(NamedTuple):
    """How the baseline installs, runs, and reads one agent provider's own CLI."""

    pin: Callable[[], Pin]  # the version reality-check's own runtime for the provider uses
    install: Callable[[str], str]  # shell that installs that version in the twin, as its user would
    version: str  # shell that prints the installed CLI's version
    command: Callable[[str, str, ReasoningEffort, str], list[str]]  # prompt, model, effort, a new session id
    read: Callable[[list[dict[str, Any]], str], Reading]  # the events it printed and its stderr
    usage: Callable[[str], str]  # shell that prints, for a session id, the records its usage is read from
    read_usage: Callable[[str], dict[str, Any]]  # that output, summed as `usage.summarize` does
    skills: str  # directory in the twin the CLI loads a user's own skills from
    sessions: str  # directory in the twin the CLI keeps its sessions in
    session: Callable[[str], str]  # shell that prints, for a session id, its session's latest records
    turn: Callable[[list[dict[str, Any]]], Turn]  # those records, read
    process: Callable[[str], str]  # `pgrep -f` pattern of the CLI's own process, for a session id
    # The times of its first printed event and its last before a stop, leaving out what the stop printed.
    worked: Callable[[list[dict[str, Any]]], tuple[datetime, datetime] | None]
    # For a CLI whose printed events carry no times: shell that prints, for a session id, its session's timed records,
    # which `worked` reads in their place, and which give the capability time.
    timed: Callable[[str], str] | None = None


def prompt(request: str, target: str | None) -> str:
    """What the baseline is given: the task's request, and its target when it has one."""
    return f"{request}\n\nTarget: {target}" if target else request


def baseline(name: AgentProvider) -> Baseline:
    """The named provider's baseline, or a failure naming the ones there are."""
    if name not in BASELINES:
        raise EvaluationError(
            f"The baseline cannot run {name} yet; it runs: {', '.join(BASELINES)}. Add {name}'s entry to BASELINES "
            "in evaluations/common/baselines.py."
        )
    return BASELINES[name]


@functools.cache
def _copilot_pin() -> Pin:
    """The Copilot CLI version that the microsoft-copilot-sdk reality-check's copilot extra resolves to pins.

    The SDK downloads exactly this release of github/copilot-cli as its runtime.
    """
    return _sdk_pin("copilot", "microsoft-copilot-sdk", "copilot._cli_version", "CLI_VERSION")


@functools.cache
def _claude_pin() -> Pin:
    """The Claude Code version that the claude-agent-sdk reality-check's claude extra resolves to bundles."""
    return _sdk_pin("claude", "claude-agent-sdk", "claude_agent_sdk._cli_version", "__cli_version__")


@functools.cache
def _amplifier_agent_pin() -> Pin:
    """The Amplifier Agent release that the amplifier-agent package reality-check's amplifier-agent extra resolves to is.

    Amplifier Agent has no CLI; its Python binding names the release, and pins the engine of the same release.
    """
    return _sdk_pin("amplifier-agent", "amplifier-agent", "amplifier_agent", "__version__")


@functools.cache
def _codex_pin() -> Pin:
    """The Codex CLI version that the openai-codex SDK reality-check's codex extra resolves to bundles.

    The SDK depends on exactly one release of openai-codex-cli-bin, which carries that release's `codex` binary.
    """
    return _resolved_pin("codex", "openai-codex", "print(version('openai-codex'), version('openai-codex-cli-bin'))")


def _sdk_pin(extra: str, package: str, module: str, name: str) -> Pin:
    """The CLI version `module.name` holds in the `package` that reality-check's `extra` resolves to."""
    return _resolved_pin(extra, package, f"from {module} import {name}; print(version({package!r}), {name})")


def _resolved_pin(extra: str, package: str, script: str) -> Pin:
    """The CLI version `script` prints after the version of the `package` that reality-check's `extra` resolves to.

    `script` has `importlib.metadata.version` as `version`. Resolved on the host the way `uv tool install` resolves it
    in the twin, so nothing of it enters the twin.
    """
    requirement = _extra_requirement(extra, package)
    script = f"from importlib.metadata import version; {script}"
    with tempfile.TemporaryDirectory() as scratch:
        read = subprocess.run(
            [
                "uv",
                "run",
                "--no-config",
                "--no-project",
                "--isolated",
                "--refresh-package",
                package,
                "--with",
                requirement,
                "python",
                "-c",
                script,
            ],
            cwd=scratch,
            capture_output=True,
            text=True,
        )
    match read.stdout.split():
        case [sdk, cli] if read.returncode == 0 and cli != "None":
            return Pin(version=cli, pinned_by={package: sdk})
        case _:
            raise EvaluationError(f"The CLI version {requirement} pins could not be read: {read.stderr.strip()[-500:]}")


def _extra_requirement(extra: str, package: str) -> str:
    """`package`'s requirement in reality-check's `extra`, from the checkout's pyproject.toml."""
    with (REPOSITORY / "pyproject.toml").open("rb") as file:
        extras = tomllib.load(file)["project"]["optional-dependencies"]
    found = [line for line in extras.get(extra, []) if re.split(r"[\s<>=!~;@\[]", line, maxsplit=1)[0] == package]
    if not found:
        raise EvaluationError(f"reality-check's {extra} extra has no {package} requirement.")
    return found[0]


def _copilot_command(text: str, model: str, reasoning_effort: ReasoningEffort, session_id: str) -> list[str]:
    # The pinned version, not one the CLI would update itself to, and no approvals or questions, as `--ask-first
    # never` runs reality-check.
    return [
        "copilot",
        "-p",
        text,
        "--model",
        model,
        "--reasoning-effort",
        reasoning_effort,
        "--allow-all",
        "--no-ask-user",
        "--no-auto-update",
        "--output-format",
        "json",
        "--session-id",
        session_id,
    ]


def _copilot_read(found: list[dict[str, Any]], stderr: str) -> Reading:
    """Copilot's `--output-format json` events: a `result` event ends a run, and the last assistant message reports."""
    messages = [
        event["data"]["content"]
        for event in found
        if event.get("type") == "assistant.message" and (event.get("data") or {}).get("content")
    ]
    times = [datetime.fromisoformat(event["timestamp"]) for event in found if event.get("timestamp")]
    seconds = round((times[-1] - times[0]).total_seconds(), 1) if len(times) >= 2 else None
    result = next((event for event in reversed(found) if event.get("type") == "result"), None)
    errors = [(event.get("data") or {}).get("message") for event in found if event.get("type") == "session.error"]
    lines = [line for line in stderr.splitlines() if line.strip()]
    error = next((message for message in reversed(errors) if message), None) or (lines[-1] if lines else None)
    if result is None:
        outcome = {"status": "failed", "session_id": None, "error": error or "the CLI ended without a result event"}
    elif result.get("exitCode") == 0:
        outcome = {"status": "done", "session_id": result.get("sessionId")}
    else:
        outcome = {
            "status": "failed",
            "session_id": result.get("sessionId"),
            "error": error or f"the CLI's result has exit code {result.get('exitCode')}",
        }
    return Reading(outcome=outcome, report=messages[-1] if messages else "", seconds=seconds)


def _copilot_usage(session_id: str) -> str:
    events = f"~/.copilot/session-state/{shlex.quote(session_id)}/events.jsonl"
    return f'grep -h \'"type":"session.usage_record"\' {events} || true'


def _copilot_read_usage(records: str) -> dict[str, Any]:
    """The session's `session.usage_record` events, one per model call, as reality-check's `usage` events.

    Its printed events carry no tokens, and the session keeps a record for every call even when the run is killed.
    """
    calls: list[dict[str, Any]] = []
    for line in records.splitlines():
        try:
            record = json.loads(line)["data"]["usage"]
        except (json.JSONDecodeError, KeyError, TypeError):
            continue
        data = {
            "model": record.get("model"),
            "input_tokens": record.get("inputTokens"),
            "output_tokens": record.get("outputTokens"),
            "cache_read_tokens": record.get("cacheReadTokens"),
            "cache_write_tokens": record.get("cacheWriteTokens"),
            "reasoning_tokens": record.get("reasoningTokens"),
            "cost": record.get("cost"),
            "copilot_usage": record.get("copilotUsage"),
        }
        calls.append({"kind": "usage", "data": data})
    return usage.summarize(calls)


def _copilot_session(session_id: str) -> str:
    return f"tail -n 20 ~/.copilot/session-state/{shlex.quote(session_id)}/events.jsonl"


def _copilot_turn(records: list[dict[str, Any]]) -> Turn:
    """Copilot's session: its turn has ended when only what it writes as it goes idle follows its last turn end.

    That is a `session.usage_checkpoint`, and `session.shutdown` as it exits; another turn starts with
    `assistant.turn_start`, and a background shell that exits wakes it with a `system.notification`.
    """
    timed = [record for record in records if record.get("timestamp")]
    if not timed:
        return Turn(ended=None, active=None)
    ends = [record for record in timed if record.get("type") == "assistant.turn_end"]
    idle = timed[-1].get("type") in ("assistant.turn_end", "session.usage_checkpoint", "session.shutdown")
    return Turn(ended=_time(ends[-1]) if ends and idle else None, active=_time(timed[-1]))


def _copilot_worked(found: list[dict[str, Any]]) -> tuple[datetime, datetime] | None:
    """Its events up to a stop's `abort`, which the stop's aborted `assistant.idle` and `result` follow.

    `session.background_tasks_changed` is left out too: a background shell prints it whenever it changes, with the agent
    idle or not.
    """
    before = itertools.takewhile(lambda event: event.get("type") != "abort", found)
    times = [
        _time(event)
        for event in before
        if event.get("timestamp") and event.get("type") != "session.background_tasks_changed"
    ]
    return (times[0], times[-1]) if times else None


def _time(record: dict[str, Any]) -> datetime:
    return datetime.fromisoformat(record["timestamp"])


def _claude_command(text: str, model: str, reasoning_effort: ReasoningEffort, session_id: str) -> list[str]:
    # `--effort` takes reality-check's efforts as they are. The pinned version and no approvals, as for copilot, and
    # stream-json with --verbose, as the SDK runs it.
    return [
        "claude",
        "-p",
        text,
        "--model",
        model,
        "--effort",
        reasoning_effort,
        "--dangerously-skip-permissions",
        "--settings",
        json.dumps({"env": {"DISABLE_AUTOUPDATER": "1"}}),
        "--output-format",
        "stream-json",
        "--verbose",
        "--session-id",
        session_id,
    ]


def _claude_read(found: list[dict[str, Any]], stderr: str) -> Reading:
    """Claude Code's `--output-format stream-json` events: a `result` event ends a run, and its last text reports.

    Only its messages carry a time, so without two of them the time is the result's own duration.
    """
    texts = [
        "".join(block.get("text", "") for block in event["message"]["content"] if block.get("type") == "text")
        for event in found
        if event.get("type") == "assistant"
        and not event.get("parent_tool_use_id")
        and isinstance((event.get("message") or {}).get("content"), list)
    ]
    messages = [text for text in texts if text]
    result = next((event for event in reversed(found) if event.get("type") == "result"), None)
    times = [datetime.fromisoformat(event["timestamp"]) for event in found if event.get("timestamp")]
    if len(times) >= 2:
        seconds = round((times[-1] - times[0]).total_seconds(), 1)
    elif result is not None and result.get("duration_ms") is not None:
        seconds = round(result["duration_ms"] / 1000, 1)
    else:
        seconds = None
    lines = [line for line in stderr.splitlines() if line.strip()]
    if result is None:
        error = lines[-1] if lines else "the CLI ended without a result event"
        outcome = {"status": "failed", "session_id": None, "error": error}
    elif not result.get("is_error") and result.get("subtype") == "success":
        outcome = {"status": "done", "session_id": result.get("session_id")}
    else:
        errors = [*(result.get("errors") or []), result.get("result"), *lines[-1:]]
        error = next((message for message in errors if message), f"the CLI's result is {result.get('subtype')}")
        outcome = {"status": "failed", "session_id": result.get("session_id"), "error": error}
    final = result.get("result") if result is not None and outcome["status"] == "done" else None
    return Reading(outcome=outcome, report=final or (messages[-1] if messages else ""), seconds=seconds)


def _claude_usage(session_id: str) -> str:
    # The session's transcript, and its subagents' beside it, in the folder of the project it ran in.
    session = f"~/.claude/projects/*/{shlex.quote(session_id)}"
    return (
        f'{{ grep -h \'"type":"assistant"\' {session}.jsonl {session}/subagents/*.jsonl; '
        f'grep -h \'"type":"cost-state"\' {session}.jsonl | tail -n 1; }} 2>/dev/null || true'
    )


def _claude_read_usage(records: str) -> dict[str, Any]:
    """The session's assistant messages, one per model call, as reality-check's `usage` events, and its cost.

    A message with several content blocks is a line for each, so a call is counted once, by its message id. The cost
    is the session's own by model, from its last `cost-state` record, which it writes as it ends.
    """
    calls: dict[str, dict[str, Any]] = {}
    costs: dict[str, Any] = {}
    for line in records.splitlines():
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(record, dict):
            continue
        if record.get("type") == "cost-state":
            costs = {model: each.get("costUSD") for model, each in (record.get("modelUsage") or {}).items()}
            continue
        message = record.get("message")
        if not isinstance(message, dict) or not isinstance(message.get("usage"), dict):
            continue
        called = message["usage"]
        data = {
            "model": message.get("model"),
            "input_tokens": called.get("input_tokens"),
            "output_tokens": called.get("output_tokens"),
            "cache_read_tokens": called.get("cache_read_input_tokens"),
            "cache_write_tokens": called.get("cache_creation_input_tokens"),
            "reasoning_tokens": (called.get("output_tokens_details") or {}).get("thinking_tokens"),
        }
        calls[message.get("id") or record.get("uuid") or line] = {"kind": "usage", "data": data}
    summary = usage.summarize(list(calls.values()))
    for model, dollars in costs.items():
        if dollars is not None:
            summary["usd"] = summary.get("usd", 0) + dollars
            summary["by_model"].setdefault(model, {})["usd"] = dollars
    return summary


def _claude_session(session_id: str) -> str:
    transcript = f"~/.claude/projects/*/{shlex.quote(session_id)}.jsonl"
    return f'grep -h -e \'"type":"assistant"\' -e \'"type":"user"\' {transcript} | tail -n 5'


def _claude_turn(records: list[dict[str, Any]]) -> Turn:
    """Claude Code's transcript: its turn has ended when its last message is the agent's, stopped with `end_turn`.

    A tool call stops with `tool_use`, and its result is a user message.
    """
    messages = [record for record in records if record.get("type") in ("assistant", "user") and record.get("timestamp")]
    if not messages:
        return Turn(ended=None, active=None)
    last = messages[-1]
    ended = last["type"] == "assistant" and (last.get("message") or {}).get("stop_reason") == "end_turn"
    return Turn(ended=_time(last) if ended else None, active=_time(last))


def _claude_worked(found: list[dict[str, Any]]) -> tuple[datetime, datetime] | None:
    """Its timed events; a stop prints only its result, which it printed already, and untimed task notifications."""
    times = [_time(event) for event in found if event.get("timestamp")]
    return (times[0], times[-1]) if times else None


def _amplifier_agent_install(version: str) -> str:
    """A project that installs the release as Amplifier Agent's install docs tell a user, and the CLI that runs it."""
    requirement = shlex.quote(_extra_requirement("amplifier-agent", "amplifier-agent"))
    cli = f"{HOME}/.local/bin/amplifier-agent"
    return (
        f"mkdir -p {AMPLIFIER_AGENT_PROJECT} {HOME}/.local/bin && cd {AMPLIFIER_AGENT_PROJECT} "
        f"&& uv init --python 3.14 && uv add {requirement} --tag v{shlex.quote(version)} "
        f"&& {{ echo '#!{AMPLIFIER_AGENT_PROJECT}/.venv/bin/python'; cat <<'PYTHON'\n"
        f"{AMPLIFIER_AGENT_CLI.read_text(encoding='utf-8')}PYTHON\n}} > {cli} && chmod +x {cli}"
    )


def _amplifier_agent_command(text: str, model: str, reasoning_effort: ReasoningEffort, session_id: str) -> list[str]:
    return [
        "amplifier-agent",
        "-p",
        text,
        "--model",
        model,
        "--reasoning-effort",
        reasoning_effort,
        "--session-id",
        session_id,
    ]


def _amplifier_agent_read(found: list[dict[str, Any]], stderr: str) -> Reading:
    """Amplifier Agent's turn events: a `terminal` event ends the turn, and the text after its last tool call reports.

    The turn's text arrives as `output_delta` events, which the terminal's content joins, interim messages included.
    """
    terminal = next((event for event in reversed(found) if event.get("type") == "terminal"), None)
    times = [datetime.fromisoformat(event["at"]) for event in found if event.get("at")]
    seconds = round((times[-1] - times[0]).total_seconds(), 1) if len(times) >= 2 else None
    lines = [line for line in stderr.splitlines() if line.strip()]
    last: list[str] = []
    for event in found:
        if event.get("type") in ("tool_call", "tool_result"):
            last = []
        elif event.get("type") == "output_delta":
            last.extend(part.get("text", "") for part in (event.get("payload") or {}).get("content") or [])
    report = "".join(last)
    if terminal is None:
        error = lines[-1] if lines else "the CLI ended without a terminal event"
        return Reading(outcome={"status": "failed", "session_id": None, "error": error}, report=report, seconds=seconds)
    result = terminal.get("payload") or {}
    if result.get("state") == "success":
        outcome = {"status": "done", "session_id": terminal.get("session_id")}
    else:
        failure = result.get("error")
        if isinstance(failure, dict):
            failure = f"{failure.get('code')}: {failure.get('message')} {failure.get('remedy')}"
        error = failure or (lines[-1] if lines else f"the turn ended {result.get('state')}")
        outcome = {"status": "failed", "session_id": terminal.get("session_id"), "error": error}
    return Reading(outcome=outcome, report=report, seconds=seconds)


def _amplifier_agent_usage(session_id: str) -> str:
    # The session's observation capture, and those of the work it delegated, which name it as their parent.
    captures = f"{AMPLIFIER_AGENT_SESSIONS}/*/context-intelligence/events.jsonl"
    named = [shlex.quote(f'"{field}":"{session_id}"') for field in ("session_id", "parent_id")]
    return f'grep -h \'"event":"llm:response"\' {captures} | grep -F -e {named[0]} -e {named[1]} || true'


def _amplifier_agent_read_usage(records: str) -> dict[str, Any]:
    """The capture's `llm:response` records, one per model call, as reality-check's `usage` events.

    Each carries the call's cost as Amplifier Agent prices it. Its input tokens count cache reads, not cache writes.
    """
    calls: list[dict[str, Any]] = []
    for line in records.splitlines():
        try:
            data = json.loads(line)["data"]
        except (json.JSONDecodeError, KeyError, TypeError):
            continue
        if not isinstance(data, dict) or not isinstance(data.get("usage"), dict):
            continue
        called = data["usage"]
        cost = called.get("cost_usd")
        usage_data = {
            "model": f"{data.get('provider')}/{data.get('model')}",
            "input_tokens": called.get("input_tokens"),
            "output_tokens": called.get("output_tokens"),
            "cache_read_tokens": called.get("cache_read_tokens"),
            "cache_write_tokens": called.get("cache_write_tokens"),
            "cost": None if cost is None else {"USD": float(cost)},
        }
        calls.append({"kind": "usage", "data": usage_data})
    return usage.summarize(calls)


def _amplifier_agent_session(session_id: str) -> str:
    capture = f"{AMPLIFIER_AGENT_SESSIONS}/{shlex.quote(session_id)}/context-intelligence/events.jsonl"
    return f"tail -n 5 {capture}"


def _amplifier_agent_turn(records: list[dict[str, Any]]) -> Turn:
    """The session's observation capture: its turn has ended when nothing but the session closing follows `execution:end`.

    The session closes with `orchestrator:complete` and `session:end`; the work it delegates is captured apart.
    """
    timed = [record for record in records if record.get("timestamp")]
    if not timed:
        return Turn(ended=None, active=None)
    ends = [record for record in timed if record.get("event") == "execution:end"]
    idle = timed[-1].get("event") in ("execution:end", "orchestrator:complete", "session:end")
    return Turn(ended=_time(ends[-1]) if ends and idle else None, active=_time(timed[-1]))


def _amplifier_agent_worked(found: list[dict[str, Any]]) -> tuple[datetime, datetime] | None:
    """Its events; the CLI ends with its turn, so a stop cancels a turn in progress, whose end the agent worked to."""
    times = [datetime.fromisoformat(event["at"]) for event in found if event.get("at")]
    return (times[0], times[-1]) if times else None


def _codex_command(text: str, model: str, reasoning_effort: ReasoningEffort, session_id: str) -> list[str]:
    # Codex names its session itself. `-c` is how the CLI takes an effort; no approvals or sandbox, as for copilot, and
    # in a project that is no Git repository too.
    return [
        "codex",
        "exec",
        "--json",
        "--model",
        model,
        "-c",
        f"model_reasoning_effort={reasoning_effort}",
        "--dangerously-bypass-approvals-and-sandbox",
        "--skip-git-repo-check",
        "--",
        text,
    ]


def _codex_read(found: list[dict[str, Any]], stderr: str) -> Reading:
    """Codex's `exec --json` events: `turn.completed` ends a turn, and its last agent message reports.

    `thread.started` names the session. The events carry no times, so the capability time is its session's.
    """
    started = next((event for event in found if event.get("type") == "thread.started"), None)
    session_id = started.get("thread_id") if started else None
    items = [event.get("item") or {} for event in found if event.get("type") == "item.completed"]
    messages = [item["text"] for item in items if item.get("type") == "agent_message" and item.get("text")]
    failures = [
        (event.get("error") or {}).get("message") if event.get("type") == "turn.failed" else event.get("message")
        for event in found
        if event.get("type") in ("turn.failed", "error")
    ]
    lines = [line for line in stderr.splitlines() if line.strip()]
    completed = any(event.get("type") == "turn.completed" for event in found)
    if completed and not any(event.get("type") == "turn.failed" for event in found):
        outcome = {"status": "done", "session_id": session_id}
    else:
        error = next((message for message in reversed([*lines[-1:], *failures]) if message), None)
        outcome = {"status": "failed", "session_id": session_id, "error": error or "the CLI ended without a turn"}
    return Reading(outcome=outcome, report=messages[-1] if messages else "", seconds=None)


def _codex_usage(session_id: str) -> str:
    # Every rollout of the session, its subagents' included, names it as the session of its records.
    named = shlex.quote(f'"session_id":"{session_id}"')
    return f'grep -h \'"type":"token_usage_record"\' ~/.codex/sessions/*/*/*/rollout-*.jsonl | grep -F {named} || true'


def _codex_read_usage(records: str) -> dict[str, Any]:
    """The session's `token_usage_record` records, one per model call, as reality-check's `usage` events.

    Codex reports no cost. A call is counted once, by its response id.
    """
    calls: dict[str, dict[str, Any]] = {}
    for line in records.splitlines():
        try:
            record = json.loads(line)["payload"]
        except (json.JSONDecodeError, KeyError, TypeError):
            continue
        if not isinstance(record, dict) or not isinstance(record.get("usage"), dict):
            continue
        called = record["usage"]
        data = {
            "model": record.get("model"),
            "input_tokens": called.get("input_tokens"),
            "output_tokens": called.get("output_tokens"),
            "cache_read_tokens": called.get("cached_input_tokens"),
            "cache_write_tokens": called.get("cache_write_input_tokens"),
            "reasoning_tokens": called.get("reasoning_output_tokens"),
        }
        calls[record.get("response_id") or line] = {"kind": "usage", "data": data}
    return usage.summarize(list(calls.values()))


def _codex_session(session_id: str) -> str:
    # Codex names its session itself, so the run's own id never names it. Its newest rollout that `codex exec`
    # started, which is no subagent's, is the run's.
    rollouts = "~/.codex/sessions/*/*/*/rollout-*.jsonl"
    return (
        f"for rollout in $(ls -t {rollouts}); do "
        'if head -n 1 "$rollout" | grep -q \'"source":"exec"\'; then tail -n 20 "$rollout"; break; fi; done'
    )


def _codex_turn(records: list[dict[str, Any]]) -> Turn:
    """Codex's rollout: its turn has ended when its last record is the turn's end, completed or aborted."""
    timed = [record for record in records if record.get("timestamp")]
    if not timed:
        return Turn(ended=None, active=None)
    last = timed[-1]
    ended = last.get("type") == "event_msg" and (last.get("payload") or {}).get("type") in (
        "task_complete",
        "turn_aborted",
    )
    return Turn(ended=_time(last) if ended else None, active=_time(last))


def _codex_timed(session_id: str) -> str:
    # Only each record's time, since a rollout holds every tool output in full.
    rollout = f"~/.codex/sessions/*/*/*/rollout-*-{shlex.quote(session_id)}.jsonl"
    return f'grep -h -o \'^{{"timestamp":"[^"]*"\' {rollout} | sed \'s/$/}}/\''


def _codex_worked(found: list[dict[str, Any]]) -> tuple[datetime, datetime] | None:
    """Its session's timed records; the CLI ends with its turn, so a stop aborts a turn in progress."""
    times = [_time(record) for record in found if record.get("timestamp")]
    return (times[0], times[-1]) if times else None


BASELINES: dict[AgentProvider, Baseline] = {
    "copilot": Baseline(
        pin=_copilot_pin,
        # The install script github/copilot-cli's README gives a user, with the version pinned.
        install=lambda version: f"curl -fsSL https://gh.io/copilot-install | VERSION={shlex.quote(version)} bash",
        version="copilot --version",
        command=_copilot_command,
        read=_copilot_read,
        usage=_copilot_usage,
        read_usage=_copilot_read_usage,
        skills=f"{HOME}/.agents/skills",
        sessions="~/.copilot/session-state",
        session=_copilot_session,
        turn=_copilot_turn,
        process=lambda session_id: f"^([^ ]*/)?copilot -p .* --session-id {session_id}$",
        worked=_copilot_worked,
    ),
    "claude": Baseline(
        pin=_claude_pin,
        # The native install Claude Code's setup docs give a user, with the version pinned.
        install=lambda version: f"curl -fsSL https://claude.ai/install.sh | bash -s {shlex.quote(version)}",
        version="claude --version",
        command=_claude_command,
        read=_claude_read,
        usage=_claude_usage,
        read_usage=_claude_read_usage,
        skills=f"{HOME}/.claude/skills",
        sessions="~/.claude/projects",
        session=_claude_session,
        turn=_claude_turn,
        process=lambda session_id: f"^([^ ]*/)?claude -p .* --session-id {session_id}$",
        worked=_claude_worked,
    ),
    "amplifier-agent": Baseline(
        pin=_amplifier_agent_pin,
        install=_amplifier_agent_install,
        version="amplifier-agent --version",
        command=_amplifier_agent_command,
        read=_amplifier_agent_read,
        usage=_amplifier_agent_usage,
        read_usage=_amplifier_agent_read_usage,
        skills=f"{HOME}/.agents/skills",
        sessions=AMPLIFIER_AGENT_SESSIONS,
        session=_amplifier_agent_session,
        turn=_amplifier_agent_turn,
        process=lambda session_id: f"^[^ ]*/python[^ ]* [^ ]*/amplifier-agent -p .* --session-id {session_id}$",
        worked=_amplifier_agent_worked,
    ),
    "codex": Baseline(
        pin=_codex_pin,
        # The standalone install Codex's README gives a user, with the version pinned, then the API key login its help
        # gives, since `codex exec` does not read OPENAI_API_KEY.
        install=lambda version: (
            f"curl -fsSL https://chatgpt.com/codex/install.sh | sh -s -- --release {shlex.quote(version)} "
            f"&& printenv OPENAI_API_KEY | {HOME}/.local/bin/codex login --with-api-key"
        ),
        version="codex --version",
        command=_codex_command,
        read=_codex_read,
        usage=_codex_usage,
        read_usage=_codex_read_usage,
        skills=f"{HOME}/.agents/skills",
        sessions="~/.codex/sessions",
        session=_codex_session,
        turn=_codex_turn,
        # Its own session id is unknown while it runs, and it is the only `codex exec` in the twin.
        process=lambda session_id: "^([^ ]*/)?codex exec --json ",
        worked=_codex_worked,
        timed=_codex_timed,
    ),
}
