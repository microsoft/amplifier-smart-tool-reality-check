# Changelog

## Unreleased

## 0.11.6 (2026-12-18)

- Updated dependencies.

## 0.11.5 (2026-12-14)

- `gpt-6.3-astra` is now supported on the `copilot` and `codex` agent providers, and `openai/gpt-6.3-astra` on `amplifier-agent`.
- Updated the Codex SDK to 0.177.4.
- Updated Amplifier Agent to 0.31.3.

## 0.11.4 (2026-12-11)

- New `checking-ux` skill, which the checking agent gets and `reality-check checking-ux-skill` prints: what to look at when software has a user interface, beyond whether its features work.
- The checking agent checks a web page's layout at widths devices in use have, 360px and up for a phone, and does not report a problem that shows only below 360px.

## 0.11.3 (2026-12-11)

- The checking agent waits for scrolling, animation, and loading that an action started to finish before it captures a state it judges, so a page caught mid-transition is no longer reported as wrong.
- Updated dependencies.

## 0.11.2 (2026-12-08)

- Updated Amplifier Agent to 0.31.2.

## 0.11.1 (2026-12-07)

- Updated Amplifier Agent to 0.31.1. With the `amplifier-agent` agent provider, the checking agent now sees the screenshots it opens.

## 0.11.0 (2026-12-03)

- Breaking: `check_software` takes images as `Image(name=..., data=...)` instead of paths. `--image PATH` is unchanged.
- Breaking: `list_checks` returns a `CheckList` with `checks` and `unreadable`, the checks it cannot read. `list-checks` prints it as a JSON object instead of a list.
- Breaking: a check that ends without a report fails with `no-report` instead of ending `done`.
- A resumed check uses a new `--target`. Before, it was dropped.
- A timed-out check's report is no longer cut in its `failed` event.
- An unusable checks directory or `app --port` gives a clear error instead of a traceback.
- If Copilot SDK does not start, the error also points to other possible issues.
- With the `codex` agent provider, a check no longer copies its skills into the project's `.agents/skills`. Codex reads them where they are.
- `install` reports `browsers_directory` for the browser: the folder that holds Chrome for Testing when it had to get one.
- Breaking: the `copilot` extra installs `microsoft-copilot-sdk` 2.x. It replaces `github-copilot-sdk` 1.x, which is deprecated. The two SDKs cannot be in one environment: both install with no error, and one of them stops working.
  - Most installs need no action. `uv tool install` replaces the old SDK. Amplifier Agent with OpenAI or Anthropic models uses neither SDK.
  - A project that needs the old SDK, such as one that installs `amplifier-agent[github-copilot]`, has three options:
    - Use reality-check as a tool (`uv tool install`), which keeps it in an environment of its own.
    - Install reality-check without the `copilot` extra, and name the agent provider on each check, for example `--agent-provider amplifier-agent`.
    - Stay on reality-check 0.10.0.
- Updated Amplifier Agent to 0.31.0.
- The default model is `gpt-6.2-sol` for `copilot` and `codex`, and `openai/gpt-6.2-sol` for `amplifier-agent`. `openai/gpt-6.2-sol` and `openai/gpt-6.2-astra` are new in the `amplifier-agent` model list.
- With no agent provider and no model named, a check runs on the first installed agent provider that is signed in. Before, it failed when the first installed one was not signed in. When none is signed in, the error `no-agent-provider-ready` names each one and what to do.
- Updated docs.

## 0.10.0 (2026-11-30)

- A detached check keeps running when its caller stops waiting before the check reports that it started. Before, the check ended as crashed.
- The `check-software` skill says to find a check in `list-checks` by its request and origin before starting it again when its `started` event does not arrive.

## 0.9.6 (2026-11-30)

- Updated dependencies, agent SDKs, and docs.

## 0.9.5 (2026-11-19)

- Updated dependencies, agent SDKs, and docs.

## 0.9.4 (2026-11-18)

- The `amplifier-agent` extra follows amplifier-agent's default branch instead of a release tag, so a new install gets its latest changes.

## 0.9.3 (2026-11-18)

- The `amplifier-agent` extra moves to amplifier-agent v0.30.2, in which the model receives each tool's result again on newer `amplifier-module-loop-streaming` revisions instead of `null`.

## 0.9.2 (2026-11-17)

- `gpt-6.2-sol` and `gpt-6.2-astra` are now supported on the `copilot` and `codex` agent providers, and `claude-fable-5-2` on `claude`.
- Updated dependencies, agent SDKs, and docs.

## 0.9.1 (2026-11-12)

- The checking agent's prompt states the machine's CPUs, free memory, and room for more processes and threads. Also added instructions to be more aware of resource usage, particularly when running in parallel.
- When a check's agent fails, `agent-failed` now gives its last message, its session, its evidence so far, and the command to resume, and writes no `report.md`.
- On the `claude` agent provider, usage counts each model call, including calls made before a crash, which are marked incomplete.
- When a check ends, however it ends, it closes the browser sessions its agent opened and stops the processes its agent left running; with `--keep-running` it only lists the processes. The check's `cleanup.json` records both and anything that could not be cleaned up.
- A checks directory, such as the default `.agents/reality-check`, gets a `.gitignore` that keeps its checks out of git when it has none and holds nothing but checks.

## 0.9.0 (2026-11-09)

- The skill and `--help` tell callers to register `reality-check mcp` on install and update, but only in hosts that render MCP Apps. `reality-check mcp --help` has steps for Codex Desktop and Amplifier Unified.
- The output of `check-software` should include what the check did not cover. Then, next steps are written so the calling agent can either continue with those things that were not covered or ask the user if they want to do them.
- Checks now have no timeout by default. `--timeout-seconds` must be at least 1 when given, and `DEFAULT_TIMEOUT_SECONDS` is removed.
- `check-software` will punt back requests to write, fix, run the project's own tests, to be a release gate, etc.
- `check-software` is encouraged to use what the project already has to start and drive the app, such as its start scripts, seed data, test accounts, Digital Twin Universe profile, and end-to-end tests. `check-software --help` asks callers to name them in the request.

## 0.8.1 (2026-11-06)

- On Linux arm64, `reality-check install --component browser` downloads a pinned Chrome for Testing and installs Chromium's system libraries when running as root or sudo needs no password.
- When agent-browser's default socket path would be too long for its sessions, every agent-browser process gets a private `AGENT_BROWSER_SOCKET_DIR` under `/tmp`.
- An agent-browser daemon that does not start now fails the browser install with `browser-daemon-failed` rather than a browser download that cannot fix it.

## 0.8.0 (2026-11-04)

- Checks run with `medium` reasoning effort when none is given, rather than `high`, on every agent provider.
- A new check's agent gets the five newest checks in its checks directory, each with its state and the start of its request, and starts from one that asked for something similar.
- The checking agent is encouraged to checks independent items in parallel, through sub-agents or within one agent.
- The checking agent is encouraged to writes scripts for flows, keeps them in the check's evidence folder
- `reality-check --help` and `check-software --help` now say how to manage the time and cost of checks
- `gpt-6.1-terra` and Copilot Fusion are now supported for their respective providers.

## 0.7.1 (2026-11-03)

- Initial tag.
