"""The contract every model-backed capability runs through, so the implementation is swappable."""

from collections.abc import AsyncIterator
from importlib.util import find_spec
import os
from pathlib import Path
import sys
from typing import Protocol

from reality_check.core.skill import DISTRIBUTION, repository_url, version
from reality_check.intelligence.schemas import AgentEvent, AgentRequest, AgentResult, Steering
from reality_check.schemas import AGENT_PROVIDERS, AgentProvider, RealityCheckError

# The import each agent provider's SDK answers to; its extra is named after the agent provider.
SDK_MODULES: dict[AgentProvider, str] = {
    "copilot": "copilot",
    "amplifier-agent": "amplifier_agent",
    "codex": "openai_codex",
    "claude": "claude_agent_sdk",
}


class AgentRun(Protocol):
    """One running agent: what it does as it happens, a way to talk to it, and how it ended."""

    @property
    def session_id(self) -> str | None:
        """The session a later run resumes, once the agent provider has made it; None before."""
        ...

    def events(self) -> AsyncIterator[AgentEvent]:
        """Every event from the start, then live ones until the run ends with `terminal`."""
        ...

    async def steer(self, message: str) -> None:
        """Send a message to the agent while it works; the implementation's `steering` says how it lands."""
        ...

    async def cancel(self) -> None:
        """End the run and drain it, so its session can still be resumed."""
        ...

    async def result(self) -> AgentResult:
        """Wait for the run to end.

        When the request carries an output schema, the result either holds a conforming
        `output` or an `error`; retry mechanics are the implementation's own business.
        """
        ...


class Intelligence(Protocol):
    """Runs agents against models; the library depends on this contract, never on an SDK."""

    implementation: str
    steering: Steering

    def preflight(self) -> None:
        """Raise RealityCheckError naming exactly what to configure when the implementation cannot run."""
        ...

    async def start(self, request: AgentRequest) -> AgentRun:
        """Start one agent and return once it runs; failures after that end the run with `AgentResult.error`."""
        ...


def installed(agent_provider: AgentProvider) -> bool:
    """Whether the agent provider's SDK is importable, without importing it."""
    return find_spec(SDK_MODULES[agent_provider]) is not None


def resolve_agent_provider(agent_provider: AgentProvider | None = None) -> AgentProvider:
    """The named agent provider when it is installed, else the first installed one in `AGENT_PROVIDERS` order."""
    if agent_provider is not None:
        if not installed(agent_provider):
            raise RealityCheckError(
                code="agent-provider-not-installed",
                message=f"The {agent_provider} agent provider is not installed.",
                remedy=f"Install reality-check with it: `uv tool install {_install_source(agent_provider)}`, or "
                f"`uv add {_install_source(agent_provider)}` in a project that uses the library.",
            )
        return agent_provider
    for candidate in AGENT_PROVIDERS:
        if installed(candidate):
            return candidate
    raise _none_installed()


def resolve_intelligence(agent_provider: AgentProvider | None = None, model: str | None = None) -> Intelligence:
    """The shipped implementation for the agent provider `resolve_agent_provider` picks.

    `model` is what its preflight checks, when the implementation can check one before a run.
    """
    match resolve_agent_provider(agent_provider):
        case "copilot":
            from reality_check.intelligence.copilot import CopilotIntelligence

            return CopilotIntelligence()
        case "amplifier-agent":
            from reality_check.intelligence.amplifier_agent import AmplifierAgentIntelligence

            return AmplifierAgentIntelligence() if model is None else AmplifierAgentIntelligence(model)
        case "codex":
            from reality_check.intelligence.codex import CodexIntelligence

            return CodexIntelligence()
        case "claude":
            from reality_check.intelligence.claude import ClaudeIntelligence

            return ClaudeIntelligence()


def select_intelligence(
    intelligence: Intelligence | None,
    agent_provider: AgentProvider | None,
    model: str | None,
    default_models: dict[AgentProvider, str],
) -> tuple[Intelligence, str]:
    """The intelligence a capability runs through and the model it asks for.

    An injected intelligence wins over `agent_provider`, which then only picks the default model; with neither
    named, that default is the first agent provider's, since nothing about an injected implementation says which
    agent provider it speaks for.
    """
    if intelligence is None:
        agent_provider = resolve_agent_provider(agent_provider)
        model = default_models[agent_provider] if model is None else model
        return resolve_intelligence(agent_provider, model), model
    return intelligence, default_models[agent_provider or AGENT_PROVIDERS[0]] if model is None else model


def first_ready_intelligence(default_models: dict[AgentProvider, str]) -> tuple[Intelligence, AgentProvider, str]:
    """The first installed agent provider in `AGENT_PROVIDERS` order that is ready, its intelligence, and its model.

    Ready means its preflight passes with its default model. When none is ready, a lone installed one raises its own
    error, and several raise one that names each.
    """
    failures: list[tuple[AgentProvider, RealityCheckError]] = []
    for candidate in AGENT_PROVIDERS:
        if not installed(candidate):
            continue
        model = default_models[candidate]
        intelligence = resolve_intelligence(candidate, model)
        try:
            intelligence.preflight()
        except RealityCheckError as error:
            failures.append((candidate, error))
            continue
        return intelligence, candidate, model
    if not failures:
        raise _none_installed()
    if len(failures) == 1:
        raise failures[0][1]
    raise RealityCheckError(
        code="no-agent-provider-ready",
        message="No installed agent provider is ready. "
        + " ".join(f"{candidate}: {error.message.rstrip('.')}." for candidate, error in failures),
        remedy="Set up one of them. "
        + " ".join(f"{candidate}: {error.remedy.rstrip('.')}." for candidate, error in failures),
    )


def state_directory(agent_provider: AgentProvider) -> Path:
    """The platform's per-user state location for the agent provider, where what a later run resumes lives."""
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state")
    return base / DISTRIBUTION / agent_provider


def agent_environment(request: AgentRequest) -> dict[str, str]:
    """The variables the agent runs with over this process's: the request's, and its path directories ahead of PATH."""
    variables = dict(request.environment)
    if request.path_directories:
        directories = [str(directory) for directory in request.path_directories]
        inherited = os.environ.get("PATH")
        variables["PATH"] = os.pathsep.join([*directories, inherited] if inherited else directories)
    return variables


def _none_installed() -> RealityCheckError:
    return RealityCheckError(
        code="no-agent-provider",
        message="Model-backed capabilities need an agent provider and none is installed.",
        remedy=f"Install reality-check with every one: `uv tool install {_install_source('all')}`, or put "
        + " or ".join(f"[{candidate}]" for candidate in AGENT_PROVIDERS)
        + " in place of [all] for just one. Use `uv add` instead of `uv tool install` in a project that uses the "
        "library.",
    )


def _install_source(extra: str) -> str:
    url = repository_url()
    return f'"{DISTRIBUTION}[{extra}] @ git+{url}@v{version()}"' if url else f'"{DISTRIBUTION}[{extra}]"'
