"""Drives check_software with a scripted intelligence, so no agent provider or network is needed."""

from collections.abc import Callable
from importlib.machinery import ModuleSpec
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Any

from fakes import (
    SESSION,
    FakeIntelligence,
    FakeRun,
    Script,
    Unavailable,
    fails,
    finishes,
    waits_for_steering,
    works_forever,
)
import pytest
from typer.testing import CliRunner
import yaml

from reality_check import lib
from reality_check.capabilities.check_software import check
from reality_check.capabilities.check_software.record import CHECKS_GITIGNORE, process_started
from reality_check.cli import app
from reality_check.intelligence import interface
from reality_check.intelligence.schemas import AgentRequest, AgentResult
from reality_check.schemas import (
    DEFAULT_INTELLIGENCE_MODELS,
    AgentProvider,
    CheckEvent,
    CheckRecord,
    CheckTimeoutError,
    CheckUsage,
    Image,
    RealityCheckError,
)

REQUEST = "Check that notes.md is followed and the page shows a button labelled Go"

runner = CliRunner()


async def collect(run: lib.CheckRun) -> list[CheckEvent]:
    return [event async for event in run.events()]


async def started(run: lib.CheckRun) -> None:
    """Wait until the agent runs, so a message from another process has something to land in."""
    async for event in run.events():
        if event.kind == "progress":
            return


@pytest.fixture(autouse=True)
def skills_cache(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> Path:
    cache = tmp_path_factory.mktemp("skills-cache")
    monkeypatch.setattr(check, "SKILLS_CACHE_DIRECTORY", cache)
    return cache


@pytest.fixture
def workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "notes.md").write_text("Sign in as demo.", encoding="utf-8")
    return tmp_path


async def test_a_check_streams_its_events_and_ends_with_the_agent_s_report(workspace: Path, skills_cache: Path) -> None:
    fake = FakeIntelligence(finishes())

    run = await lib.check_software(REQUEST, target="http://localhost:8000", intelligence=fake)
    events = await collect(run)
    result = await run.result()

    assert [event.kind for event in events] == [
        "started",
        "progress",
        "reasoning",
        "tool",
        "usage",
        "tool",
        "finished",
    ]
    assert events[0].data["directory"] == str(run.directory)
    assert events[2].data == {"reasoning_id": "r1"}
    assert events[3].data["arguments"] == {"command": "curl http://localhost"}
    assert events[5].data["phase"] == "result"
    assert events[5].text == "x" * 2000
    assert "result" not in events[5].data
    assert result.status == "done"
    assert result.report == "# Report\n\nGo: pass"
    assert result.session_id == SESSION
    assert result.agent_provider == "copilot"
    assert events[-1].data == result.model_dump(mode="json")
    assert run.directory.parent == workspace / ".agents" / "reality-check"
    lines = (run.directory / "events.jsonl").read_text(encoding="utf-8").splitlines()
    assert [CheckEvent.model_validate_json(line) for line in lines] == events
    assert [event.id for event in events] == list(range(1, len(lines) + 1))
    record = CheckRecord.model_validate_json((run.directory / "check.json").read_text(encoding="utf-8"))
    assert (record.status, record.session_id, record.model) == ("done", SESSION, "gpt-6.2-sol")

    request = fake.runs[0].request
    assert request.workspace is not None
    assert request.workspace.path == workspace
    assert request.resume is None
    assert REQUEST in request.initial_message
    assert "http://localhost:8000" in request.initial_message
    assert str(workspace / "notes.md") in request.initial_message
    assert (run.directory / "evidence").is_dir()
    assert f"Put every piece of evidence in `{run.directory / 'evidence'}`." in request.initial_message
    assert f"saved as `{run.directory / 'report.md'}`" in request.initial_message
    assert request.mcp_servers == {}
    assert check._dtu_command() in request.initial_message
    assert (check.HERE / "report-format.md").read_text(encoding="utf-8") in request.initial_message
    skills = {path.name for directory in request.skill_directories for path in directory.iterdir()}
    assert skills == {
        "reaching-software",
        "using-software",
        "using-computer-use",
        "using-browser",
        "gathering-evidence",
        "checking-ux",
        "digital-twin-universe",
    }
    dtu_skills = request.skill_directories[-1]
    assert dtu_skills.parent == skills_cache
    dtu_skill = (dtu_skills / "digital-twin-universe" / "SKILL.md").read_text(encoding="utf-8")
    assert yaml.safe_load(dtu_skill.split("---")[1])["name"] == "digital-twin-universe"
    assert not (run.directory / "skills").exists()


async def test_checks_share_one_cached_digital_twin_universe_skill(tmp_path: Path, skills_cache: Path) -> None:
    for _ in range(2):
        run = await lib.check_software(REQUEST, checks_directory=tmp_path, intelligence=FakeIntelligence(finishes()))
        await run.result()

    assert [path.name for path in skills_cache.rglob("*") if path.is_file()] == ["SKILL.md"]


@pytest.fixture
def uv_at(monkeypatch: pytest.MonkeyPatch) -> Callable[[Path | None], None]:
    """Make `uv` resolve to the given path, or to nothing, leaving every other command as it is."""
    which = shutil.which

    def place(uv: Path | None) -> None:
        def found(name: str, *args: Any, **kwargs: Any) -> str | None:
            if name == "uv":
                return None if uv is None else str(uv)
            return which(name, *args, **kwargs)

        monkeypatch.setattr(shutil, "which", found)

    return place


async def test_uv_s_folder_goes_first_on_the_agent_s_path_only_when_this_path_lacks_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, uv_at: Callable[[Path | None], None]
) -> None:
    uv = tmp_path / "tools" / "uv"
    uv_at(uv)
    requests: list[AgentRequest] = []
    for path in [tmp_path / "bin", os.pathsep.join([str(tmp_path / "bin"), str(uv.parent)])]:
        monkeypatch.setenv("PATH", str(path))
        fake = FakeIntelligence(finishes())
        await (await lib.check_software(REQUEST, checks_directory=tmp_path, intelligence=fake)).result()
        requests.append(fake.runs[0].request)

    assert [request.path_directories for request in requests] == [[uv.parent], []]


async def test_the_prompt_says_uv_is_missing_only_when_it_is(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, uv_at: Callable[[Path | None], None]
) -> None:
    templates = tmp_path / "templates"
    templates.mkdir()
    (templates / "prompt.md").write_text("[$uv_missing]", encoding="utf-8")
    shutil.copy(check.HERE / "report-format.md", templates)
    monkeypatch.setattr(check, "HERE", templates)
    prompts: list[str] = []
    for uv in [None, tmp_path / "tools" / "uv"]:
        uv_at(uv)
        fake = FakeIntelligence(finishes())
        await (await lib.check_software(REQUEST, checks_directory=tmp_path / "checks", intelligence=fake)).result()
        prompts.append(fake.runs[0].request.initial_message)

    assert prompts == [f"[{check.UV_MISSING}]", "[]"]


async def test_a_checks_directory_holding_only_checks_gets_a_gitignore_that_keeps_them_out_of_git(
    tmp_path: Path,
) -> None:
    new, existing, kept, shared = (tmp_path / name for name in ["new", "existing", "kept", "shared"])
    first = await lib.check_software(REQUEST, checks_directory=existing, intelligence=FakeIntelligence(finishes()))
    await first.result()
    (existing / ".gitignore").unlink()
    (existing / ".DS_Store").write_bytes(b"Finder")
    kept.mkdir()
    (kept / ".gitignore").write_text("/*\n", encoding="utf-8")
    shared.mkdir()
    (shared / "README.md").write_text("Notes.\n", encoding="utf-8")

    for root in [new, existing, kept, shared]:
        await (
            await lib.check_software(REQUEST, checks_directory=root, intelligence=FakeIntelligence(finishes()))
        ).result()

    assert (new / ".gitignore").read_text(encoding="utf-8") == CHECKS_GITIGNORE
    assert (existing / ".gitignore").read_text(encoding="utf-8") == CHECKS_GITIGNORE
    assert (kept / ".gitignore").read_text(encoding="utf-8") == "/*\n"
    assert not (shared / ".gitignore").exists()


async def test_a_new_and_a_resumed_check_s_prompt_state_what_the_machine_has_free(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    machine = "When this check started, this machine had 2 CPUs and 1.5 GB of memory free."
    monkeypatch.setattr(check, "machine_text", lambda: machine)
    first = FakeIntelligence(finishes())
    run = await lib.check_software(REQUEST, checks_directory=tmp_path, intelligence=first)
    await run.result()
    resumed = FakeIntelligence(finishes())
    await (
        await lib.check_software("Go on.", resume=run.check_id, checks_directory=tmp_path, intelligence=resumed)
    ).result()

    assert f"\n{machine}\n" in first.runs[0].request.initial_message
    assert f"\n{machine}\n" in resumed.runs[0].request.initial_message


async def test_the_agent_s_final_message_is_the_report_and_is_kept_in_report_md(tmp_path: Path) -> None:
    run = await lib.check_software(
        REQUEST, checks_directory=tmp_path, intelligence=FakeIntelligence(finishes("What I need: a sign-in."))
    )
    events = await collect(run)
    result = await run.result()

    assert events[-1].kind == "finished"
    assert str(run.directory / "report.md") in events[-1].text
    assert result.status == "done"
    assert result.report == "What I need: a sign-in."
    assert (run.directory / "report.md").read_text(encoding="utf-8") == "What I need: a sign-in."
    assert result.next == (
        f'reality-check check-software --resume {run.check_id} --request "<your answer>" --checks-directory {tmp_path}'
    )


async def test_an_empty_final_message_fails_the_check_with_no_report_and_how_to_go_on(tmp_path: Path) -> None:
    run = await lib.check_software(REQUEST, checks_directory=tmp_path, intelligence=FakeIntelligence(finishes("  ")))
    with pytest.raises(RealityCheckError) as failure:
        await run.result()
    failed = (await collect(run))[-1]

    next_command = (
        f'reality-check check-software --resume {run.check_id} --request "<your answer>" --checks-directory {tmp_path}'
    )
    assert failure.value.code == "no-report"
    assert failure.value.message == f"The agent running check {run.check_id} ended without writing its report."
    assert f"Its evidence so far is 0 files in {run.directory / 'evidence'}." in failure.value.remedy
    assert f"go on with `{next_command}` and a request for its report, which resumes its session {SESSION}" in (
        failure.value.remedy
    )
    assert (failed.kind, failed.data["code"], failed.data["next"]) == ("failed", "no-report", next_command)
    assert not (run.directory / "report.md").exists()
    assert (record_of(run).status, record_of(run).session_id) == ("failed", SESSION)
    resumed = FakeIntelligence(finishes())
    again = await lib.check_software(
        "Write your report.", resume=run.check_id, checks_directory=tmp_path, intelligence=resumed
    )
    assert (await again.result()).status == "done"
    assert resumed.runs[0].request.resume == SESSION


async def test_a_steering_message_from_another_process_is_delivered(tmp_path: Path) -> None:
    fake = FakeIntelligence(waits_for_steering)
    run = await lib.check_software(REQUEST, checks_directory=tmp_path, intelligence=fake)

    lib.steer_check(run.check_id, "Use the second account.", checks_directory=tmp_path)
    events = await collect(run)
    result = await run.result()

    assert fake.runs[0].steered == ["Use the second account."]
    assert [event.text for event in events if event.kind == "steered"] == ["Use the second account."]
    assert result.report == "Did: Use the second account."
    assert not list((run.directory / "steer").iterdir())


async def test_a_cancel_from_another_process_ends_the_check_cancelled_without_an_empty_report(tmp_path: Path) -> None:
    run = await lib.check_software(
        REQUEST, checks_directory=tmp_path, intelligence=FakeIntelligence(works_forever, stopped_text="")
    )
    await started(run)
    running = CheckRecord.model_validate_json((run.directory / "check.json").read_text(encoding="utf-8"))

    lib.cancel_check(run.check_id, checks_directory=tmp_path)
    result = await run.result()
    finished = (await collect(run))[-1]

    assert (running.status, running.session_id) == ("running", SESSION)
    assert result.status == "cancelled"
    assert result.session_id == SESSION
    assert result.report.startswith("No report: it was cancelled before the agent wrote one.")
    assert f"--resume {run.check_id}" in result.report
    assert not (run.directory / "report.md").exists()
    assert finished.kind == "finished"
    assert "there is no report" in finished.text
    assert "report.md" not in finished.text
    for late in (
        lambda: lib.steer_check(run.check_id, "too late", checks_directory=tmp_path),
        lambda: lib.cancel_check(run.check_id, checks_directory=tmp_path),
    ):
        with pytest.raises(RealityCheckError) as failure:
            late()
        assert failure.value.code == "check-not-running"


async def test_resume_continues_the_session_on_the_same_agent_provider(tmp_path: Path) -> None:
    first = await lib.check_software(
        REQUEST, checks_directory=tmp_path, agent_provider="codex", intelligence=FakeIntelligence(finishes())
    )
    await first.result()
    fake = FakeIntelligence(finishes())

    with pytest.raises(RealityCheckError) as other:
        await lib.check_software(
            "Go on.", resume=first.check_id, checks_directory=tmp_path, agent_provider="copilot", intelligence=fake
        )
    second = await lib.check_software("Go on.", resume=first.check_id, checks_directory=tmp_path, intelligence=fake)
    result = await second.result()

    assert other.value.code == "resume-other-provider"
    assert result.agent_provider == "codex"
    request = fake.runs[0].request
    assert request.resume == SESSION
    assert "<request>\nGo on.\n</request>" in request.initial_message
    assert "your final message is the report" in request.initial_message
    assert (check.HERE / "report-format.md").read_text(encoding="utf-8") in request.initial_message
    assert f"Put every piece of evidence in `{second.directory / 'evidence'}`." in request.initial_message
    assert f"before this request is in `{first.directory / 'evidence'}`" in request.initial_message
    assert f"`../{first.check_id}/evidence/01-open-home.png`" in request.initial_message


async def test_a_resumed_check_is_told_a_new_target_and_not_the_old_one_again(tmp_path: Path) -> None:
    first = await lib.check_software(
        REQUEST, target="http://localhost:3000", checks_directory=tmp_path, intelligence=FakeIntelligence(finishes())
    )
    await first.result()
    fake = FakeIntelligence(finishes())

    await (
        await lib.check_software("Go on.", resume=first.check_id, checks_directory=tmp_path, intelligence=fake)
    ).result()
    await (
        await lib.check_software(
            "Go on.",
            resume=first.check_id,
            target="http://localhost:4000",
            checks_directory=tmp_path,
            intelligence=fake,
        )
    ).result()

    assert "The software is now at" not in fake.runs[0].request.initial_message
    assert "\nThe software is now at: http://localhost:4000\n" in fake.runs[1].request.initial_message


async def test_a_new_check_is_told_the_newest_checks_and_their_requests_and_a_resumed_one_is_not(
    tmp_path: Path,
) -> None:
    earlier: list[lib.CheckRun] = []
    for number in range(check.MAX_RECENT_CHECKS + 1):
        run = await lib.check_software(
            f"Check\nstep {number}", checks_directory=tmp_path, intelligence=FakeIntelligence(finishes())
        )
        await run.result()
        earlier.append(run)
    fresh = FakeIntelligence(finishes())
    resumed = FakeIntelligence(finishes())

    await (await lib.check_software(REQUEST, checks_directory=tmp_path, intelligence=fresh)).result()
    await (
        await lib.check_software("Go on.", resume=earlier[-1].check_id, checks_directory=tmp_path, intelligence=resumed)
    ).result()

    newest = [f"- `{run.directory}` (done): Check step {number}" for number, run in enumerate(earlier)][1:]
    prompt = fresh.runs[0].request.initial_message
    assert "\n".join(reversed(newest)) in prompt
    assert str(earlier[0].directory) not in prompt
    assert str(earlier[1].directory) not in resumed.runs[0].request.initial_message


async def test_a_check_past_its_timeout_fails_with_the_result_so_far(tmp_path: Path) -> None:
    run = await lib.check_software(
        REQUEST, checks_directory=tmp_path, timeout_seconds=1, intelligence=FakeIntelligence(works_forever)
    )

    with pytest.raises(CheckTimeoutError) as failure:
        await run.result()
    events = await collect(run)

    assert failure.value.code == "check-timeout"
    assert failure.value.result.report == "Stopped early."
    assert failure.value.result.session_id == SESSION
    assert events[-1].kind == "failed"
    assert events[-1].data["code"] == "check-timeout"
    assert events[-1].data["result"]["report"] == "Stopped early."
    assert failure.value.result.status == "timed-out"
    assert failure.value.result.timeout_seconds == 1
    record = CheckRecord.model_validate_json((run.directory / "check.json").read_text(encoding="utf-8"))
    assert (record.status, record.session_id, record.timeout_seconds) == ("timed-out", SESSION, 1)


async def test_a_check_near_its_timeout_tells_its_agent_to_report_with_the_time_left(tmp_path: Path) -> None:
    fake = FakeIntelligence(waits_for_steering)
    run = await lib.check_software(REQUEST, checks_directory=tmp_path, timeout_seconds=2, intelligence=fake)

    result = await run.result()
    steered = [event for event in await collect(run) if event.kind == "steered"]

    assert result.status == "done"
    assert fake.runs[0].steered[0].startswith("This check has 1 seconds left before it is stopped.")
    assert steered[0].data["origin"] == "reality-check"


async def test_a_check_without_a_timeout_has_no_deadline(tmp_path: Path) -> None:
    fake = FakeIntelligence(finishes())
    run = await lib.check_software(REQUEST, checks_directory=tmp_path, intelligence=fake)

    result = await run.result()

    assert result.timeout_seconds is None
    assert fake.runs[0].request.timeout_seconds is None
    record = CheckRecord.model_validate_json((run.directory / "check.json").read_text(encoding="utf-8"))
    assert record.timeout_seconds is None


async def test_a_check_sums_its_usage_the_same_way_for_every_agent_provider(tmp_path: Path) -> None:
    async def script(run: FakeRun) -> AgentResult:
        for _ in range(2):
            run.emit(
                "usage",
                data={
                    "input_tokens": 1000,
                    "fresh_input_tokens": 100,
                    "cache_read_tokens": 850,
                    "cache_write_tokens": 50,
                    "output_tokens": 20,
                    "billing": {"AIU": 1.5},
                },
            )
        return AgentResult(text="# Report", session_id=SESSION)

    run = await lib.check_software(REQUEST, checks_directory=tmp_path, intelligence=FakeIntelligence(script))
    result = await run.result()

    assert result.usage == CheckUsage(
        model_calls=2,
        fresh_input_tokens=200,
        cache_read_tokens=1700,
        cache_write_tokens=100,
        output_tokens=40,
        billing={"AIU": 3.0},
    )
    assert result.elapsed_seconds >= 0
    record = CheckRecord.model_validate_json((run.directory / "check.json").read_text(encoding="utf-8"))
    assert record.usage == result.usage


async def test_usage_that_counts_several_calls_or_is_incomplete_adds_up_so(tmp_path: Path) -> None:
    async def script(run: FakeRun) -> AgentResult:
        run.emit("usage", data={"fresh_input_tokens": 10, "calls": 3})
        run.emit("usage", data={"fresh_input_tokens": 5, "calls": 2, "incomplete": True})
        run.emit("usage", data={"output_tokens": 1})
        return AgentResult(text="# Report", session_id=SESSION)

    run = await lib.check_software(REQUEST, checks_directory=tmp_path, intelligence=FakeIntelligence(script))
    result = await run.result()

    assert result.usage == CheckUsage(model_calls=6, fresh_input_tokens=15, output_tokens=1, incomplete=True)


async def test_an_agent_that_fails_ends_the_check_failed_with_what_it_had_and_no_report(tmp_path: Path) -> None:
    async def script(run: FakeRun) -> AgentResult:
        [directory] = [path for path in tmp_path.iterdir() if (path / "check.json").is_file()]
        (directory / "evidence" / "shots").mkdir(parents=True)
        (directory / "evidence" / "home.png").write_bytes(b"png")
        (directory / "evidence" / "shots" / "menu.png").write_bytes(b"png")
        return AgentResult(text=f"  {'x' * 600}  ", error="ProcessError: Claude Code exited", session_id=SESSION)

    run = await lib.check_software(REQUEST, checks_directory=tmp_path, intelligence=FakeIntelligence(script))
    with pytest.raises(RealityCheckError) as failure:
        await run.result()
    failed = (await collect(run))[-1]

    next_command = (
        f'reality-check check-software --resume {run.check_id} --request "<your answer>" --checks-directory {tmp_path}'
    )
    evidence = run.directory / "evidence"
    assert failure.value.code == "agent-failed"
    assert failure.value.message == (
        f"The agent running check {run.check_id} failed: ProcessError: Claude Code exited\n\n"
        f"Its last message: {'x' * 500}..."
    )
    assert f"Its evidence so far is 2 files in {evidence}." in failure.value.remedy
    assert f"go on with `{next_command}`, which resumes its session {SESSION}" in failure.value.remedy
    assert failed.kind == "failed"
    assert failed.data == {
        "code": "agent-failed",
        "message": failure.value.message,
        "remedy": failure.value.remedy,
        "last_message": f"{'x' * 500}...",
        "session_id": SESSION,
        "evidence": str(evidence),
        "evidence_files": 2,
        "next": next_command,
    }
    assert not (run.directory / "report.md").exists()
    assert (record_of(run).status, record_of(run).session_id) == ("failed", SESSION)


@pytest.mark.parametrize(
    ("script", "exit_code", "status", "error"),
    [(finishes(), 0, "done", None), (fails, 1, None, "model unavailable"), (finishes(""), 1, None, "without writing")],
)
def test_the_cli_prints_one_json_line_per_event_and_exits_by_how_the_check_ended(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    script: Script,
    exit_code: int,
    status: str | None,
    error: str | None,
) -> None:
    monkeypatch.setattr(interface, "resolve_intelligence", lambda *arguments: FakeIntelligence(script))

    result = runner.invoke(
        app, ["check-software", "--request", REQUEST, "--checks-directory", str(tmp_path), "--ask-first", "never"]
    )

    lines = [json.loads(line) for line in result.stdout.splitlines()]
    assert result.exit_code == exit_code
    assert lines[0]["kind"] == "started"
    assert lines[-1]["kind"] == ("finished" if status else "failed")
    if status:
        assert lines[-1]["data"]["status"] == status
    else:
        assert error is not None
        assert error in result.stderr


class RefusingRun(FakeRun):
    async def steer(self, message: str) -> None:
        raise RealityCheckError("agent-steer-failed", "The steering message was not delivered.", "Send it again.")


class RefusesSteering(FakeIntelligence):
    async def start(self, request: AgentRequest) -> FakeRun:
        run = RefusingRun(request, works_forever, "")
        self.runs.append(run)
        return run


def record_of(run: lib.CheckRun) -> CheckRecord:
    return CheckRecord.model_validate_json((run.directory / "check.json").read_text(encoding="utf-8"))


def without_fake_resolution(monkeypatch: pytest.MonkeyPatch, script: Script | None = None) -> list[FakeIntelligence]:
    """Have the agent provider's own implementation be a fake, so the static model check runs as for a real one."""
    made: list[FakeIntelligence] = []

    def resolve(*arguments: Any) -> FakeIntelligence:
        made.append(FakeIntelligence(script or finishes()))
        return made[-1]

    monkeypatch.setattr(interface, "resolve_intelligence", resolve)
    return made


def dead_pid() -> int:
    process = subprocess.Popen([sys.executable, "-c", "pass"])
    process.wait()
    return process.pid


async def ended_running(tmp_path: Path, pid: int, pid_started: float | None) -> lib.CheckRun:
    """A check that ended, then made to look running in the process `pid`, as one whose process died mid-run."""
    run = await lib.check_software(REQUEST, checks_directory=tmp_path, intelligence=FakeIntelligence(finishes()))
    await run.result()
    record = record_of(run).model_copy(
        update={"status": "running", "ended_at": None, "pid": pid, "pid_started": pid_started}
    )
    (run.directory / "check.json").write_text(record.model_dump_json(), encoding="utf-8")
    return run


async def test_started_carries_the_whole_request_and_check_json_the_process_and_the_last_event(
    tmp_path: Path, workspace: Path
) -> None:
    fake = FakeIntelligence(finishes())

    run = await lib.check_software(
        REQUEST,
        checks_directory=tmp_path,
        model="any-model",
        reasoning_effort="high",
        images=[Image(name="shot.png", data=b"png")],
        intelligence=fake,
    )
    running = record_of(run)
    events = await collect(run)
    ended = record_of(run)

    started = events[0].data
    assert started["request"] == REQUEST
    assert (started["model"], started["reasoning_effort"], started["origin"]) == ("any-model", "high", "unknown")
    assert started["images"] == [str(run.directory / "images" / "shot.png")]
    assert (started["pid"], started["detached"], started["implementation"]) == (os.getpid(), False, "fake")
    assert started["agent_request"]["initial_message"] == fake.runs[0].request.initial_message
    assert started["agent_request"]["session_directory"] == str(run.directory / "session")
    assert started["files"]["events"]["path"] == str(run.directory / "events.jsonl")
    assert started["files"]["report"]["path"] == str(run.directory / "report.md")
    assert "process_log" not in started["files"]
    assert (
        f"`reality-check read-check-activity --check-id {run.check_id} --after-event <N-1> --before-event <N+1> "
        f"--no-truncate --checks-directory {tmp_path}`" in started["files"]["events"]["use"]
    )
    assert (running.pid, running.origin) == (os.getpid(), "unknown")
    assert running.pid_started == process_started(os.getpid())
    assert running.last_event is not None
    assert ended.last_event == events[-1].time
    assert events[-1].time > running.last_event


async def test_images_are_saved_into_the_check_by_name_and_shown_to_the_agent(tmp_path: Path) -> None:
    fake = FakeIntelligence(finishes())
    images = [Image(name="shot.png", data=b"\x89PNG one"), Image(name="shot.png", data=b"\x89PNG two")]

    run = await lib.check_software(REQUEST, checks_directory=tmp_path, images=images, intelligence=fake)
    await run.result()

    saved = [run.directory / "images" / "shot.png", run.directory / "images" / "shot-2.png"]
    assert fake.runs[0].request.images == saved
    assert record_of(run).images == saved
    assert [path.read_bytes() for path in saved] == [b"\x89PNG one", b"\x89PNG two"]


@pytest.mark.parametrize(
    ("image", "code"),
    [
        (Image(name="notes.md", data=b"# Notes"), "image-not-supported"),
        (Image(name="../shot.png", data=b"png"), "bad-image-name"),
        (Image(name="C:shot.png", data=b"png"), "bad-image-name"),
        (Image(name="shot.png", data=b""), "empty-image"),
    ],
)
async def test_an_image_that_cannot_be_shown_fails_before_the_check(tmp_path: Path, image: Image, code: str) -> None:
    with pytest.raises(RealityCheckError) as failure:
        await lib.check_software(
            REQUEST, checks_directory=tmp_path / "checks", images=[image], intelligence=FakeIntelligence(finishes())
        )

    assert failure.value.code == code
    assert not (tmp_path / "checks").exists()


@pytest.mark.parametrize("unusable", ["a-file", "a-file/checks"])
async def test_a_checks_directory_that_cannot_hold_checks_fails_naming_it(tmp_path: Path, unusable: str) -> None:
    (tmp_path / "a-file").write_text("not a folder", encoding="utf-8")
    fake = FakeIntelligence(finishes())

    with pytest.raises(RealityCheckError) as failure:
        await lib.check_software(REQUEST, checks_directory=tmp_path / unusable, intelligence=fake)

    assert failure.value.code == "checks-directory-unusable"
    assert str(tmp_path / unusable) in failure.value.message
    assert "Pass a checks directory this user can write to" in failure.value.remedy
    assert fake.runs == []


@pytest.mark.parametrize(
    ("arguments", "code"),
    [
        ({"model": "gemini-4-argon"}, "model-not-allowed"),
        ({"model": "auto", "reasoning_effort": "low"}, "bad-reasoning-effort"),
        ({"reasoning_effort": "ultra"}, "bad-reasoning-effort"),
        ({"model": "auto", "images": [Image(name="shot.png", data=b"png")]}, "model-without-vision"),
    ],
)
async def test_a_model_or_effort_reality_check_does_not_run_fails_before_the_check(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, workspace: Path, arguments: dict[str, Any], code: str
) -> None:
    without_fake_resolution(monkeypatch)

    with pytest.raises(RealityCheckError) as failure:
        await lib.check_software(REQUEST, checks_directory=tmp_path / "checks", agent_provider="copilot", **arguments)

    assert failure.value.code == code
    assert not (tmp_path / "checks").exists()
    if code == "model-not-allowed":
        assert "gpt-6.1-sol" in failure.value.remedy
        assert "list-intelligence-models" in failure.value.remedy


async def test_a_model_that_takes_no_effort_is_sent_none_and_the_default_model_medium(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    made = without_fake_resolution(monkeypatch)

    auto = await lib.check_software(REQUEST, checks_directory=tmp_path, agent_provider="copilot", model="auto")
    default = await lib.check_software(REQUEST, checks_directory=tmp_path, agent_provider="copilot")
    await auto.result()
    await default.result()

    assert [fake.runs[0].request.reasoning_effort for fake in made] == [None, "medium"]
    assert (record_of(auto).reasoning_effort, record_of(default).reasoning_effort) == (None, "medium")


async def test_an_injected_intelligence_runs_any_model(tmp_path: Path) -> None:
    run = await lib.check_software(
        REQUEST, checks_directory=tmp_path, model="gemini-4-argon", intelligence=FakeIntelligence(finishes())
    )

    assert (await run.result()).status == "done"


async def test_a_failure_to_start_the_agent_ends_the_check_failed_with_its_code_and_remedy(tmp_path: Path) -> None:
    run = await lib.check_software(REQUEST, checks_directory=tmp_path, intelligence=Unavailable(finishes()))

    with pytest.raises(RealityCheckError) as failure:
        await run.result()
    events = await collect(run)

    assert failure.value.code == "model-not-available"
    assert (events[-1].kind, events[-1].data["code"], events[-1].data["remedy"]) == (
        "failed",
        "model-not-available",
        "Pick another.",
    )
    assert record_of(run).status == "failed"


async def test_resume_copies_the_session_into_the_new_check_and_leaves_the_old_one_alone(tmp_path: Path) -> None:
    first = await lib.check_software(REQUEST, checks_directory=tmp_path, intelligence=FakeIntelligence(finishes()))
    await first.result()
    state = first.directory / "session" / "session-state" / SESSION
    state.mkdir(parents=True)
    (state / "events.jsonl").write_text("{}\n", encoding="utf-8")
    (state / "inuse.lock").write_text("", encoding="utf-8")
    fake = FakeIntelligence(finishes())

    second = await lib.check_software("Go on.", resume=first.check_id, checks_directory=tmp_path, intelligence=fake)
    await second.result()

    copy = second.directory / "session" / "session-state" / SESSION
    assert fake.runs[0].request.session_directory == second.directory / "session"
    assert (copy / "events.jsonl").read_text(encoding="utf-8") == "{}\n"
    assert not (copy / "inuse.lock").exists()
    assert sorted(path.name for path in state.iterdir()) == ["events.jsonl", "inuse.lock"]


async def test_resume_of_a_check_that_kept_no_session_leaves_it_to_the_agent_provider(tmp_path: Path) -> None:
    first = await lib.check_software(REQUEST, checks_directory=tmp_path, intelligence=FakeIntelligence(finishes()))
    await first.result()
    fake = FakeIntelligence(finishes())

    second = await lib.check_software("Go on.", resume=first.check_id, checks_directory=tmp_path, intelligence=fake)
    await second.result()

    assert fake.runs[0].request.session_directory is None
    assert not (second.directory / "session").exists()


async def test_steering_carries_who_sent_it(tmp_path: Path) -> None:
    run = await lib.check_software(
        REQUEST, checks_directory=tmp_path, origin="app", intelligence=FakeIntelligence(waits_for_steering)
    )
    other = await lib.check_software(
        REQUEST, checks_directory=tmp_path, intelligence=FakeIntelligence(waits_for_steering)
    )

    await run.steer("Use the second account.")
    lib.steer_check(other.check_id, "Skip settings.", checks_directory=tmp_path, origin="claude-code:abc")
    steered = [event for event in await collect(run) if event.kind == "steered"]
    from_file = [event for event in await collect(other) if event.kind == "steered"]

    assert record_of(run).origin == "app"
    assert [event.data["origin"] for event in steered] == ["app"]
    assert [(event.text, event.data["origin"]) for event in from_file] == [("Skip settings.", "claude-code:abc")]


async def test_a_steering_message_that_is_not_delivered_is_steered_with_its_error(tmp_path: Path) -> None:
    run = await lib.check_software(REQUEST, checks_directory=tmp_path, intelligence=RefusesSteering(works_forever))
    await started(run)

    lib.steer_check(run.check_id, "Skip settings.", checks_directory=tmp_path, origin="app")
    async for event in run.events():
        if event.kind == "steered":
            break
    await run.cancel()

    assert event.text == "Skip settings."
    assert event.data["code"] == "agent-steer-failed"
    assert event.data["origin"] == "app"
    assert "not delivered" in event.data["error"]


@pytest.mark.parametrize("reused", [False, True])
async def test_a_running_check_whose_process_is_gone_has_crashed_and_refuses_steering_and_cancel(
    tmp_path: Path, reused: bool
) -> None:
    # A live process with another start time is a later process given the dead one's pid.
    pid, started_at = (os.getpid(), (process_started(os.getpid()) or 0) - 1000) if reused else (dead_pid(), 1.0)
    run = await ended_running(tmp_path, pid, started_at)
    before = sorted(path.name for path in run.directory.rglob("*"))

    for late in (
        lambda: lib.steer_check(run.check_id, "too late", checks_directory=tmp_path),
        lambda: lib.cancel_check(run.check_id, checks_directory=tmp_path),
    ):
        with pytest.raises(RealityCheckError) as failure:
            late()
        assert failure.value.code == "check-crashed"
        assert f"process {pid}" in failure.value.message
        assert f"--resume {run.check_id}" in failure.value.remedy
    assert sorted(path.name for path in run.directory.rglob("*")) == before


async def test_a_crashed_check_resumes_and_a_live_one_refuses_a_second_process(tmp_path: Path) -> None:
    crashed = await ended_running(tmp_path, dead_pid(), 1.0)
    live = await ended_running(tmp_path, os.getpid(), process_started(os.getpid()))
    fake = FakeIntelligence(finishes())

    resumed = await lib.check_software("Go on.", resume=crashed.check_id, checks_directory=tmp_path, intelligence=fake)
    with pytest.raises(RealityCheckError) as running:
        await lib.check_software("Go on.", resume=live.check_id, checks_directory=tmp_path, intelligence=fake)

    assert (await resumed.result()).status == "done"
    assert fake.runs[0].request.resume == SESSION
    assert running.value.code == "check-running"


class SignedIn(FakeIntelligence):
    """An agent provider's implementation that counts its preflights, which fail when it is not signed in."""

    def __init__(self, agent_provider: AgentProvider, signed_in: bool) -> None:
        super().__init__(finishes())
        self.agent_provider = agent_provider
        self.signed_in = signed_in
        self.preflights = 0

    def preflight(self) -> None:
        self.preflights += 1
        if not self.signed_in:
            raise RealityCheckError(
                f"{self.agent_provider}-not-signed-in",
                f"{self.agent_provider} is not signed in.",
                f"Sign in to {self.agent_provider}.",
            )


def installed_signed_in(
    monkeypatch: pytest.MonkeyPatch, signed_in: dict[AgentProvider, bool]
) -> dict[AgentProvider, list[SignedIn]]:
    """Have only the agent providers in `signed_in` installed, each signed in or not, and keep what each made."""
    modules = {interface.SDK_MODULES[agent_provider] for agent_provider in signed_in}
    made: dict[AgentProvider, list[SignedIn]] = {agent_provider: [] for agent_provider in signed_in}

    def find_spec(name: str) -> ModuleSpec | None:
        return ModuleSpec(name, None) if name in modules else None

    def resolve(agent_provider: AgentProvider, model: str | None = None) -> SignedIn:
        made[agent_provider].append(SignedIn(agent_provider, signed_in[agent_provider]))
        return made[agent_provider][-1]

    monkeypatch.setattr(interface, "find_spec", find_spec)
    monkeypatch.setattr(interface, "resolve_intelligence", resolve)
    return made


@pytest.mark.parametrize(
    ("signed_in", "used"),
    [
        ({"copilot": True, "amplifier-agent": True, "codex": True}, "copilot"),
        ({"copilot": False, "amplifier-agent": True, "codex": True}, "amplifier-agent"),
        ({"amplifier-agent": False, "codex": False, "claude": True}, "claude"),
    ],
)
async def test_without_an_agent_provider_named_the_first_installed_that_is_signed_in_runs_the_check(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, signed_in: dict[AgentProvider, bool], used: AgentProvider
) -> None:
    made = installed_signed_in(monkeypatch, signed_in)

    run = await lib.check_software(REQUEST, checks_directory=tmp_path)
    events = await collect(run)

    expected = (used, DEFAULT_INTELLIGENCE_MODELS[used])
    assert (record_of(run).agent_provider, record_of(run).model) == expected
    assert (events[0].data["agent_provider"], events[0].data["model"]) == expected
    assert events[-1].data["status"] == "done"
    order = list(signed_in)
    tried = order[: order.index(used) + 1]
    assert {agent_provider: [fake.preflights for fake in fakes] for agent_provider, fakes in made.items()} == {
        agent_provider: [1] if agent_provider in tried else [] for agent_provider in signed_in
    }
    assert len(made[used][0].runs) == 1


async def test_global_choice_matches_the_check_and_explicit_options_win(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, user_config: Path
) -> None:
    installed_signed_in(monkeypatch, {"copilot": True, "amplifier-agent": True})
    user_config.write_text(
        '[intelligence]\nagent_provider = "amplifier-agent"\nmodel_provider = "github-copilot"\n'
        'model = "gemini-4-neon"\nreasoning_effort = "high"\n'
    )
    choice = lib.list_intelligence_models().default
    assert (choice.agent_provider, choice.model, choice.reasoning_effort) == (
        "amplifier-agent",
        "github-copilot/gemini-4-neon",
        "high",
    )
    run = await lib.check_software(REQUEST, checks_directory=tmp_path)
    await run.result()
    record = record_of(run)
    assert (record.agent_provider, record.model, record.reasoning_effort) == (
        choice.agent_provider,
        choice.model,
        choice.reasoning_effort,
    )
    other = await lib.check_software(REQUEST, checks_directory=tmp_path, agent_provider="copilot")
    await other.result()
    assert record_of(other).model == DEFAULT_INTELLIGENCE_MODELS["copilot"]
    assert record_of(other).reasoning_effort == "medium"
    named = await lib.check_software(
        REQUEST, checks_directory=tmp_path, model="openai/gpt-6.2-sol", reasoning_effort="low"
    )
    await named.result()
    assert (record_of(named).model, record_of(named).reasoning_effort) == ("openai/gpt-6.2-sol", "low")

    user_config.write_text('[intelligence]\nagent_provider = "copilot"\n')
    resumed = await lib.check_software(REQUEST, checks_directory=tmp_path, resume=run.check_id)
    await resumed.result()
    assert record_of(resumed).model == choice.model
    assert record_of(resumed).reasoning_effort == "high"


async def test_configured_agent_does_not_fall_back_when_signed_out(
    monkeypatch: pytest.MonkeyPatch, user_config: Path, tmp_path: Path
) -> None:
    made = installed_signed_in(monkeypatch, {"copilot": True, "codex": False})
    user_config.write_text('[intelligence]\nagent_provider = "codex"\n')
    with pytest.raises(RealityCheckError) as failure:
        await lib.check_software(REQUEST, checks_directory=tmp_path)
    assert failure.value.code == "codex-not-signed-in"
    assert made["copilot"] == []


async def test_a_named_agent_provider_that_is_not_signed_in_raises_its_own_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    made = installed_signed_in(monkeypatch, {"copilot": False, "amplifier-agent": True})

    with pytest.raises(RealityCheckError) as failure:
        await lib.check_software(REQUEST, checks_directory=tmp_path / "checks", agent_provider="copilot")

    assert failure.value.code == "copilot-not-signed-in"
    assert made["amplifier-agent"] == []
    assert not (tmp_path / "checks").exists()


async def test_a_model_named_alone_stays_with_the_first_installed_agent_provider(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    made = installed_signed_in(monkeypatch, {"copilot": False, "amplifier-agent": True})

    with pytest.raises(RealityCheckError) as failure:
        await lib.check_software(REQUEST, checks_directory=tmp_path / "checks", model="gpt-6.2-sol")

    assert failure.value.code == "copilot-not-signed-in"
    assert made["amplifier-agent"] == []


async def test_the_one_installed_agent_provider_not_signed_in_raises_its_own_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    installed_signed_in(monkeypatch, {"codex": False})

    with pytest.raises(RealityCheckError) as failure:
        await lib.check_software(REQUEST, checks_directory=tmp_path / "checks")

    assert failure.value.code == "codex-not-signed-in"
    assert not (tmp_path / "checks").exists()


async def test_several_installed_and_none_signed_in_raises_one_error_naming_each(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    installed_signed_in(monkeypatch, {"copilot": False, "codex": False, "claude": False})

    with pytest.raises(RealityCheckError) as failure:
        await lib.check_software(REQUEST, checks_directory=tmp_path / "checks")

    assert failure.value.code == "no-agent-provider-ready"
    assert failure.value.message == (
        "No installed agent provider is ready. copilot: copilot is not signed in. codex: codex is not signed in. "
        "claude: claude is not signed in."
    )
    assert failure.value.remedy == (
        "Set up one of them. copilot: Sign in to copilot. codex: Sign in to codex. claude: Sign in to claude."
    )
    assert not (tmp_path / "checks").exists()


async def test_a_resumed_check_stays_on_its_agent_provider_when_it_is_not_signed_in(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    first = await lib.check_software(REQUEST, checks_directory=tmp_path, intelligence=FakeIntelligence(finishes()))
    await first.result()
    made = installed_signed_in(monkeypatch, {"copilot": False, "amplifier-agent": True})

    with pytest.raises(RealityCheckError) as failure:
        await lib.check_software("Go on.", resume=first.check_id, checks_directory=tmp_path)

    assert failure.value.code == "copilot-not-signed-in"
    assert made["amplifier-agent"] == []


async def test_detach_with_an_intelligence_is_refused(tmp_path: Path) -> None:
    with pytest.raises(RealityCheckError) as failure:
        await lib.check_software(
            REQUEST, checks_directory=tmp_path, detach=True, intelligence=FakeIntelligence(finishes())
        )

    assert failure.value.code == "detach-with-intelligence"


def test_the_cli_passes_images_and_origin_and_prints_tool_lines_without_their_full_content(
    tmp_path: Path, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    made = without_fake_resolution(monkeypatch)
    for name in ("one.png", "two.png"):
        (workspace / name).write_bytes(b"png")

    result = runner.invoke(
        app,
        [
            *("check-software", "--request", REQUEST, "--checks-directory", str(tmp_path / "checks")),
            *("--image", "one.png", "--image", "two.png", "--origin", "app"),
        ],
    )

    lines = [json.loads(line) for line in result.stdout.splitlines()]
    assert result.exit_code == 0, result.output
    assert [path.name for path in made[0].runs[0].request.images] == ["one.png", "two.png"]
    assert lines[0]["data"]["origin"] == "app"
    tools = [line for line in lines if line["kind"] == "tool"]
    assert tools
    assert all("result" not in line["data"] and "arguments" not in line["data"] for line in tools)


def test_the_cli_names_an_image_it_cannot_read_before_the_check(
    tmp_path: Path, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    made = without_fake_resolution(monkeypatch)

    result = runner.invoke(
        app,
        ["check-software", "--request", REQUEST, "--checks-directory", str(tmp_path / "checks"), "--image", "gone.png"],
    )

    # main() prints a RealityCheckError to stderr and exits 1; the runner calls the app beneath it.
    assert result.exit_code == 1
    assert isinstance(result.exception, RealityCheckError)
    assert result.exception.code == "image-not-found"
    assert str(workspace / "gone.png") in result.exception.message
    assert made == []
    assert not (tmp_path / "checks").exists()


def test_the_cli_prints_each_event_short_with_its_id_and_leaves_out_usage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(interface, "resolve_intelligence", lambda *arguments: FakeIntelligence(finishes()))

    result = runner.invoke(app, ["check-software", "--request", REQUEST, "--checks-directory", str(tmp_path)])

    lines = [json.loads(line) for line in result.stdout.splitlines()]
    assert result.exit_code == 0, result.output
    assert [line["kind"] for line in lines] == ["started", "progress", "reasoning", "tool", "tool", "finished"]
    assert [line["id"] for line in lines] == [1, 2, 3, 4, 6, 7]
    assert "initial_message" not in lines[0]["data"]["agent_request"]
    assert lines[4]["text"] == f"{'x' * 500}...[cut at 500 of 2,000 chars; full: line 6 of events.jsonl]"
    assert max(len(text) for line in lines for text in strings(line)) <= len(lines[4]["text"])


def strings(value: Any) -> list[str]:
    """Every string in a JSON value, however deep."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [text for item in value.values() for text in strings(item)]
    if isinstance(value, list):
        return [text for item in value for text in strings(item)]
    return []
