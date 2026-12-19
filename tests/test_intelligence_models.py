"""The models a check runs on, listed and checked with no agent provider signed in."""

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from reality_check import lib
from reality_check.capabilities.check_software.intelligence_models import require_allowed
from reality_check.cli import app
from reality_check.schemas import (
    ALL_EFFORTS,
    DEFAULT_INTELLIGENCE_MODELS,
    DEFAULT_INTELLIGENCE_REASONING_EFFORT,
    INTELLIGENCE_MODELS,
    AgentProvider,
    Image,
    RealityCheckError,
)

SHOT = Image(name="shot.png", data=b"png")

runner = CliRunner()


@pytest.mark.parametrize(
    "setting",
    [
        'agent_provider = "unknown"',
        'agent_provider = "codex"\nmodel_provider = "openai"',
        'agent_provider = "codex"\nmodel = "unknown"',
        'agent_provider = "codex"\nmodel = "auto"',
        'agent_provider = "copilot"\nmodel = "auto"\nreasoning_effort = "high"',
        'agent_provider = "codex"\nmodle = "typo"',
        "agent_provider = [",
    ],
)
def test_invalid_defaults_name_the_config_file(user_config: Path, setting: str) -> None:
    user_config.write_text(f"[intelligence]\n{setting}\n")
    with pytest.raises(RealityCheckError) as failure:
        lib.list_intelligence_models()
    assert str(user_config) in failure.value.message


def test_the_list_is_the_allowlist_with_its_efforts_and_the_default() -> None:
    models = lib.list_intelligence_models()

    assert models.models == list(INTELLIGENCE_MODELS)
    sol = next(model for model in models.models if model.id == "gpt-6.1-sol")
    auto = next(model for model in models.models if model.id == "auto")
    assert (sol.reasoning_efforts, sol.vision) == (ALL_EFFORTS, True)
    assert "none" not in sol.reasoning_efforts
    assert (auto.reasoning_efforts, auto.vision) == ([], False)
    assert models.default.model_dump() == {
        "agent_provider": "copilot",
        "model": "gpt-6.2-sol",
        "reasoning_effort": "medium",
    }


@pytest.mark.parametrize(
    ("model", "effort", "images", "expected"),
    [
        ("gpt-6.1-sol", None, [], "medium"),
        ("claude-opus-5.5", "high", [SHOT], "high"),
        ("auto", None, [], None),
        ("auto", "medium", [], "bad-reasoning-effort"),
        ("gpt-6.1-sol", "none", [], "bad-reasoning-effort"),
        ("auto", None, [SHOT], "model-without-vision"),
        ("no-such-model-xyz", None, [], "model-not-allowed"),
    ],
)
def test_require_allowed_returns_the_effort_to_send_or_names_the_problem(
    model: str, effort: str | None, images: list[Image], expected: str | None
) -> None:
    if expected is None or expected in ALL_EFFORTS:
        assert require_allowed("copilot", model, effort, images) == expected
        return
    with pytest.raises(RealityCheckError) as failure:
        require_allowed("copilot", model, effort, images)
    assert failure.value.code == expected


def test_the_cli_prints_the_list_as_json() -> None:
    result = runner.invoke(app, ["list-intelligence-models"])

    assert result.exit_code == 0
    assert json.loads(result.stdout) == lib.list_intelligence_models().model_dump(mode="json")


@pytest.mark.parametrize(
    ("agent_provider", "model", "expected"),
    [
        ("amplifier-agent", "openai/gpt-6.3-astra", "medium"),
        ("amplifier-agent", "openai/gpt-6.2-sol", "medium"),
        ("amplifier-agent", "openai/gpt-6.2-astra", "medium"),
        ("amplifier-agent", "openai/gpt-6.1-sol", "medium"),
        ("amplifier-agent", "gpt-6.1-sol", "model-not-allowed"),
        ("codex", "gpt-6.1-sol", "medium"),
        ("copilot", "gpt-6.3-astra", "medium"),
        ("copilot", "gpt-6.2-sol", "medium"),
        ("copilot", "gpt-6.2-astra", "medium"),
        ("codex", "gpt-6.3-astra", "medium"),
        ("codex", "gpt-6.2-sol", "medium"),
        ("codex", "gpt-6.2-astra", "medium"),
        ("claude", "claude-sonnet-5-5", "medium"),
        ("claude", "claude-fable-5-2", "medium"),
        ("claude", "gpt-6.2-sol", "model-not-allowed"),
        ("claude", "claude-sonnet-5.5", "model-not-allowed"),
    ],
)
def test_every_agent_provider_runs_only_its_listed_models(
    agent_provider: AgentProvider, model: str, expected: str
) -> None:
    if expected in ALL_EFFORTS:
        assert require_allowed(agent_provider, model, None, []) == expected
        return
    with pytest.raises(RealityCheckError) as failure:
        require_allowed(agent_provider, model, None, [])
    assert failure.value.code == expected


def test_each_agent_provider_lists_its_newest_models_first_and_defaults_to_medium() -> None:
    def ids(agent_provider: AgentProvider) -> list[str]:
        return [entry.id for entry in INTELLIGENCE_MODELS if entry.agent_provider == agent_provider]

    assert ids("copilot")[:4] == ["gpt-6.3-astra", "gpt-6.2-sol", "gpt-6.2-astra", "gpt-6.1-sol"]
    assert ids("codex")[:4] == ["gpt-6.3-astra", "gpt-6.2-sol", "gpt-6.2-astra", "gpt-6.1-sol"]
    assert ids("amplifier-agent")[:4] == [
        "openai/gpt-6.3-astra",
        "openai/gpt-6.2-sol",
        "openai/gpt-6.2-astra",
        "openai/gpt-6.1-sol",
    ]
    assert ids("claude") == ["claude-sonnet-5-5", "claude-opus-5-5", "claude-fable-5-2"]
    assert DEFAULT_INTELLIGENCE_MODELS == {
        "copilot": "gpt-6.2-sol",
        "amplifier-agent": "openai/gpt-6.2-sol",
        "codex": "gpt-6.2-sol",
        "claude": "claude-opus-5-5",
    }
    assert DEFAULT_INTELLIGENCE_REASONING_EFFORT == "medium"


def test_check_software_help_names_the_default_reasoning_effort() -> None:
    result = runner.invoke(app, ["check-software", "-h"], env={"COLUMNS": "200"})

    assert result.exit_code == 0
    assert f"{DEFAULT_INTELLIGENCE_REASONING_EFFORT} when omitted" in result.stdout
