"""Evaluate reality-check's capabilities on tasks, each run in its own evaluation environment, all tasks at once.

uv run evaluations/run.py list
uv run evaluations/run.py run --task excalidraw-01 --model gpt-6.1-sol --repeat 3
uv run evaluations/run.py run --capability baseline
uv run evaluations/run.py run --task trigger-verify-01 --capability installed
uv run evaluations/run.py waiting
uv run evaluations/run.py stop trigger-verify-01-installed-copilot-gpt-6.1-sol-1
uv run evaluations/run.py cleanup
"""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
import importlib.util
import json
from pathlib import Path
import re
import secrets
import threading
import traceback
from types import ModuleType
from typing import Annotated, get_args

from common import baselines, idle, providers
from common.context import Capability, EvaluationError, Live, RunContext, RunRecord, RunSpec
from common.environment import destroy_leftovers
import typer

from reality_check.schemas import DEFAULT_INTELLIGENCE_MODELS, AgentProvider, ReasoningEffort

EVALUATIONS = Path(__file__).resolve().parent
TASKS_DIRECTORY = EVALUATIONS / "tasks"
RUNS_DIRECTORY = EVALUATIONS / "runs"

TaskRun = Callable[[RunContext], None]

app = typer.Typer(add_completion=False, no_args_is_help=True)
_print_lock = threading.Lock()


def _print(line: str) -> None:
    with _print_lock:
        typer.echo(f"{datetime.now().strftime('%H:%M:%S')} {line}", err=True)


def task_names() -> list[str]:
    """Every task under the tasks directory, by name."""
    return sorted(path.parent.name for path in TASKS_DIRECTORY.glob("*/task.py"))


def load_task(name: str) -> ModuleType:
    """The named task's module, checked to have `DESCRIPTION`, `run`, and if it sets them, known `CAPABILITIES`."""
    path = TASKS_DIRECTORY / name / "task.py"
    if not path.is_file():
        raise EvaluationError(f"No task {name!r}; the tasks are: {', '.join(task_names())}.")
    spec = importlib.util.spec_from_file_location(f"tasks.{name}", path)
    if spec is None or spec.loader is None:
        raise EvaluationError(f"{path} cannot be loaded as a module.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not isinstance(getattr(module, "DESCRIPTION", None), str) or not callable(getattr(module, "run", None)):
        raise EvaluationError(f"{path} must define DESCRIPTION, a string, and run(context).")
    unknown = set(capabilities(module)) - set(get_args(Capability))
    if unknown:
        raise EvaluationError(f"{path} names unknown CAPABILITIES {sorted(unknown)}; there are {get_args(Capability)}.")
    return module


def capabilities(task: ModuleType) -> tuple[Capability, ...]:
    """The capabilities a task supports: its `CAPABILITIES`, or every one when it sets none."""
    return getattr(task, "CAPABILITIES", get_args(Capability))


def supporting(tasks: dict[str, ModuleType], capability: Capability) -> tuple[dict[str, TaskRun], list[str]]:
    """The runs of the tasks that support `capability`, and the names of those that do not."""
    kept = {name: task.run for name, task in tasks.items() if capability in capabilities(task)}
    return kept, [name for name in tasks if name not in kept]


def run_name(spec: RunSpec) -> str:
    """A run's directory name, which names its capability unless that is reality-check."""
    capability = "" if spec.capability == "reality-check" else f"{spec.capability}-"
    return _slug(f"{spec.task}-{capability}{spec.agent_provider}-{spec.model}-{spec.repeat}")


@app.command("list")
def list_tasks() -> None:
    """List every task with its description."""
    for name in task_names():
        typer.echo(f"{name}\n  {load_task(name).DESCRIPTION}\n")


@app.command()
def run(
    task: Annotated[
        list[str] | None, typer.Option("--task", help="A task to run; repeatable. Every task when omitted.")
    ] = None,
    capability: Annotated[
        Capability,
        typer.Option(
            "--capability",
            help="reality-check; baseline: the agent provider's own CLI given the same request; or installed: that "
            "CLI with reality-check installed.",
        ),
    ] = "reality-check",
    agent_provider: Annotated[AgentProvider, typer.Option("--agent-provider")] = "copilot",
    model: Annotated[
        list[str] | None,
        typer.Option("--model", help="A model to run; repeatable. The provider's default when omitted."),
    ] = None,
    reasoning_effort: Annotated[ReasoningEffort, typer.Option("--reasoning-effort")] = "high",
    checks_agent_provider: Annotated[
        AgentProvider | None,
        typer.Option(
            "--checks-agent-provider",
            help="With --capability installed, the agent provider reality-check runs the agent's checks with. "
            "copilot when omitted.",
        ),
    ] = None,
    repeat: Annotated[int, typer.Option("--repeat", min=1, help="Runs of each task and model.")] = 1,
    parallel: Annotated[int, typer.Option("--parallel", min=1, help="Runs of one task at the same time.")] = 1,
    max_parallel: Annotated[
        int | None,
        typer.Option("--max-parallel", min=1, help="Runs of the whole batch at the same time. No limit when omitted."),
    ] = None,
    judge_agent_provider: Annotated[AgentProvider, typer.Option("--judge-agent-provider")] = "copilot",
    judge_model: Annotated[
        str | None, typer.Option("--judge-model", help="The judge provider's default when omitted.")
    ] = None,
    judge_reasoning_effort: Annotated[ReasoningEffort, typer.Option("--judge-reasoning-effort")] = "high",
    judge_timeout_seconds: Annotated[int, typer.Option("--judge-timeout-seconds", min=1)] = 1800,
    keep: Annotated[bool, typer.Option("--keep", help="Leave each evaluation environment running.")] = False,
) -> None:
    """Run every task x model x repeat, and write a batch directory under evaluations/runs.

    Tasks run at the same time as each other; the runs of one task run `--parallel` at a time, and the runs of the
    whole batch `--max-parallel` at a time.
    """
    if capability != "installed" and checks_agent_provider is not None:
        raise typer.BadParameter(f"--checks-agent-provider is for --capability installed, not {capability}.")
    checks_agent_provider = checks_agent_provider or "copilot"
    try:
        tasks, skipped = supporting({name: load_task(name) for name in (task or task_names())}, capability)
        if capability in ("baseline", "installed"):
            baselines.baseline(agent_provider)
        checks = [checks_agent_provider] if capability == "installed" else []
        for name in dict.fromkeys([agent_provider, *checks, judge_agent_provider]):
            providers.export_credentials(name)
    except EvaluationError as error:
        raise typer.BadParameter(str(error)) from error
    if skipped:
        _print(f"skipping the tasks that do not support {capability}: {', '.join(skipped)}")
    if not tasks:
        raise typer.BadParameter(f"No task given supports {capability}.")
    specs = [
        RunSpec(
            task=name,
            capability=capability,
            agent_provider=agent_provider,
            model=each_model,
            reasoning_effort=reasoning_effort,
            repeat=index,
            judge_agent_provider=judge_agent_provider,
            judge_model=judge_model or DEFAULT_INTELLIGENCE_MODELS[judge_agent_provider],
            judge_reasoning_effort=judge_reasoning_effort,
            judge_timeout_seconds=judge_timeout_seconds,
            keep=keep,
            checks_agent_provider=checks_agent_provider if capability == "installed" else None,
        )
        for name in tasks
        for each_model in (model or [DEFAULT_INTELLIGENCE_MODELS[agent_provider]])
        for index in range(1, repeat + 1)
    ]
    batch = RUNS_DIRECTORY / f"{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}-{secrets.token_hex(3)}"
    batch.mkdir(parents=True)
    live = Live()
    limit = f", {max_parallel} at a time in all" if max_parallel else ""
    _print(
        f"batch {batch} with {len(specs)} {capability} runs of {len(tasks)} tasks, {parallel} at a time per task{limit}"
    )
    try:
        records = run_batch(batch, tasks, specs, parallel, max_parallel, live)
    except KeyboardInterrupt:
        _print("interrupted; destroying the running evaluation environments")
        for universe in live.destroy_all():
            _print(f"destroyed {universe}")
        raise typer.Exit(130) from None
    for record in records.values():
        typer.echo(
            json.dumps(
                {
                    "run_id": record.run_id,
                    "capability": record.spec.capability,
                    "status": record.status,
                    "score": record.score,
                    "capability_seconds": record.capability_seconds,
                    "aiu": record.usage.get("capability", {}).get("aiu"),
                    "usd": record.usage.get("capability", {}).get("usd"),
                    "agent_checks_aiu": record.usage.get("agent_checks", {}).get("aiu"),
                    "agent_checks_usd": record.usage.get("agent_checks", {}).get("usd"),
                    "error": record.error,
                }
            )
        )


@app.command()
def waiting(
    batch: Annotated[
        str | None,
        typer.Argument(
            metavar="BATCH", help="A batch directory, or its name under evaluations/runs. The newest when omitted."
        ),
    ] = None,
) -> None:
    """Show each running baseline or installed run's agent: whether it ended its turn, and what runs under its CLI.

    Reads the twin and changes nothing, so the operator can judge whether to `stop` a run.
    """
    try:
        directory = idle.batch(RUNS_DIRECTORY, batch)
        runs = idle.running(directory)
    except EvaluationError as error:
        raise typer.BadParameter(str(error)) from error
    if not runs:
        typer.echo(f"No baseline or installed run of {directory.name} is running its CLI.")
    for each in runs:
        try:
            typer.echo(idle.describe(each, idle.look(each), datetime.now(UTC)))
        except EvaluationError as error:
            typer.echo(f"{each.run_id}: {error}")


@app.command()
def stop(
    run_id: Annotated[str, typer.Argument(metavar="RUN", help="The run's id, which is its directory's name.")],
    batch: Annotated[
        str | None,
        typer.Option("--batch", help="A batch directory, or its name under evaluations/runs. The newest when omitted."),
    ] = None,
    force: Annotated[bool, typer.Option("--force", help="Stop it even if its agent has not ended its turn.")] = False,
) -> None:
    """Stop a run's CLI as Ctrl+C does, with no further agent turn, once its agent has ended its turn.

    Writes the run's `stopped.json` on the host, then sends SIGTERM to the CLI alone, never the processes under it.
    The run then goes on to collect and judge, with the stop in its `outcome.stopped`.
    """
    try:
        written = idle.stop(idle.batch(RUNS_DIRECTORY, batch) / run_id, force=force)
    except EvaluationError as error:
        raise typer.BadParameter(str(error)) from error
    typer.echo(json.dumps(written, indent=2))


@app.command()
def cleanup() -> None:
    """Destroy every evaluation environment on this machine, including ones a killed batch left running."""
    for universe in destroy_leftovers():
        typer.echo(f"destroyed {universe}")


def run_batch(
    batch: Path,
    tasks: dict[str, TaskRun],
    specs: list[RunSpec],
    parallel: int,
    max_parallel: int | None,
    live: Live,
) -> dict[str, RunRecord]:
    """Run every spec: one thread per task, up to `parallel` runs of a task and `max_parallel` in all at the same time."""
    records: dict[str, RunRecord] = {}
    lock = threading.Lock()
    stopped = threading.Event()
    slots = threading.BoundedSemaphore(max_parallel or len(specs) or 1)

    def execute(spec: RunSpec) -> None:
        with slots:
            if stopped.is_set():
                return
            directory = batch / run_name(spec)
            record = _execute(tasks[spec.task], RunContext(spec, directory, live, _print))
            with lock:
                records[record.run_id] = record
                _write_batch(batch, specs, records)

    def run_task(name: str) -> None:
        with ThreadPoolExecutor(max_workers=parallel) as runs:
            for future in [runs.submit(execute, spec) for spec in specs if spec.task == name]:
                future.result()

    executor = ThreadPoolExecutor(max_workers=max(len(tasks), 1))
    try:
        for future in [executor.submit(run_task, name) for name in tasks]:
            future.result()
    except KeyboardInterrupt:
        # Runs not started yet never start; the caller destroys the environments of the ones running.
        stopped.set()
        executor.shutdown(wait=False, cancel_futures=True)
        raise
    executor.shutdown()
    _write_batch(batch, specs, records)
    return records


def _execute(task: TaskRun, context: RunContext) -> RunRecord:
    """One run, start to end; a failure is recorded in the run, never raised."""
    context.save()
    try:
        task(context)
        context.record.status = "completed"
    except Exception as error:
        context.record.status = "failed"
        context.record.error = f"{type(error).__name__}: {error}" + (context.record.error or "")
        (context.directory / "logs").mkdir(parents=True, exist_ok=True)
        (context.directory / "logs" / "harness-error.txt").write_text(traceback.format_exc(), encoding="utf-8")
    context.record.ended_at = datetime.now(UTC)
    context.save()
    kept = (
        f"; kept: digital-twin-universe destroy --id {context.record.universe_id}"
        if context.spec.keep and context.record.universe_id
        else ""
    )
    context.report(f"{context.record.status}, score {context.record.score}{kept}")
    return context.record


def _write_batch(batch: Path, specs: list[RunSpec], records: dict[str, RunRecord]) -> None:
    summary = {
        "runs": len(specs),
        "finished": len(records),
        "records": {
            run_id: record.model_dump(
                mode="json", include={"status", "score", "capability_seconds", "usage", "timings", "error"}
            )
            for run_id, record in sorted(records.items())
        },
    }
    (batch / "batch.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")


def _slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", text)


if __name__ == "__main__":
    app()
