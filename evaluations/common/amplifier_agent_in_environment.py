"""Amplifier Agent on the command line, run with the Python of a project that installs it.

`amplifier-agent -p PROMPT --model PROVIDER/MODEL --reasoning-effort EFFORT --session-id ID` runs one turn on the
prompt in the current directory, as Amplifier Agent's Python quickstart does, with every action allowed and the skills
in ~/.agents/skills, in a durable session with that id, kept where Amplifier Agent keeps sessions by default. It
prints each event of the turn as one JSON object per line, and exits 0 when the turn ends in success. SIGTERM cancels
the turn as Ctrl+C would, and its events are read on to its end.
"""

import argparse
import asyncio
import dataclasses
from datetime import UTC, datetime
import json
from pathlib import Path
import signal
import sys
from typing import Any

import amplifier_agent
from amplifier_agent import AgentError, AgentOptions, SessionOptions, TextPart, TurnInput, TurnResult, create_agent

# Where a user keeps the skills every agent of theirs loads, as Copilot and Codex do; Amplifier Agent fails on a skill
# source with no skill in it.
SKILLS = Path.home() / ".agents" / "skills"


async def run(prompt: str, model: str, reasoning_effort: str, session_id: str) -> int:
    """Run one turn and print its events; the exit code is 0 when it ends in success."""
    provider, _, name = model.partition("/")
    options = AgentOptions(
        provider=provider,
        model=name,
        skills=[str(SKILLS)] if any(SKILLS.glob("*/SKILL.md")) else None,
        approvals="allow",
        reasoning_effort=reasoning_effort,
    )
    async with await create_agent(options) as agent:
        session = await agent.create_session(SessionOptions(session_id=session_id))
        async with session:
            turn = await session.start_turn(TurnInput(content=[TextPart(prompt)]))
            asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, lambda: asyncio.ensure_future(turn.cancel()))
            async for event in turn.events():
                # The binding leaves an event's optional time unset, so it is the time the event arrived.
                timed = dataclasses.replace(event, at=event.at or datetime.now(UTC))
                print(json.dumps(dataclasses.asdict(timed), default=_plain), flush=True)
                if isinstance(event.payload, TurnResult):
                    return 0 if event.payload.state == "success" else 1
    return 1


def _plain(value: Any) -> dict[str, str] | str:
    """A value JSON has no form for: a failure as its code, message, and remedy, and a time or a decimal as text."""
    if isinstance(value, AgentError):
        return {"code": value.code, "message": value.message, "remedy": value.remedy}
    return value.isoformat() if isinstance(value, datetime) else str(value)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run one Amplifier Agent turn and print its events as JSON lines.")
    parser.add_argument("--version", action="version", version=f"amplifier-agent {amplifier_agent.__version__}")
    parser.add_argument("-p", "--prompt", required=True)
    parser.add_argument("--model", required=True, help="<provider>/<model>, such as openai/gpt-6.2-sol")
    parser.add_argument("--reasoning-effort", required=True)
    parser.add_argument("--session-id", required=True)
    arguments = parser.parse_args()
    try:
        code = asyncio.run(run(arguments.prompt, arguments.model, arguments.reasoning_effort, arguments.session_id))
    except AgentError as error:
        sys.exit(f"{error.code}: {error.message} {error.remedy}")
    sys.exit(code)


if __name__ == "__main__":
    main()
