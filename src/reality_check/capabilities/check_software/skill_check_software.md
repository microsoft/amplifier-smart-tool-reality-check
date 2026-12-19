`check-software` checks software the way a real user would.
An agent investigates the request, reaches and uses the software, gathers evidence such as screenshots, requests, console messages, and timings, and ends with a Markdown report.
A check runs for minutes, often longer than an agent's shell timeout, and prints its events as it goes.

Use it to check a feature or fix as a user would, or to find out why a scripted test fails.
Do not use it as a release gate or a CI step, or to run the same assertions again on each change.
Scripted tests are faster and cheaper there. Say that to the caller instead of starting a check.

Start it with `--detach`: the check runs in a process of its own that outlives yours, and the command prints the `started` event and exits.
Follow it with `read-check-activity`, whose `--help` says how to read only what you need, and steer or cancel it from any process:

```bash
reality-check check-software --request "Check that a new user can sign up and send a message" \
  --target http://localhost:3000 --detach --origin "claude-code:<session id>"
reality-check read-check-activity --check-id 20261013-142501-3f9a1c --tail-events 3
reality-check read-check-activity --check-id 20261013-142501-3f9a1c --after-event 48   # again until it ends
reality-check steer-check --check-id 20261013-142501-3f9a1c --message "Use the test account in notes.md"
reality-check cancel-check --check-id 20261013-142501-3f9a1c
```

When you do not get its `started` event, find the check in `list-checks` by its request and origin before you start it again, since each start runs another agent.

Leave out `--detach` when the check should stop when your process does, or when a script needs the exit code to say how the check ended.
Its stdout streams the events, tens of kilobytes for a short check and far more for a long one.
That is why it is best to run it in the background with its output in a file:

```bash
reality-check check-software --request "Check that a new user can sign up" --target http://localhost:3000 \
  > check.jsonl 2> check.log &
```

A script gets the exit code with `wait $!`.

The file's first line has the `check_id`: follow the check with `read-check-activity` as above, or read only the file's new lines.
Either way, read the end: the last line is `finished`, carrying the whole report and the result, or `failed`.
A file that ends without one means the process was killed.

```python
from reality_check.lib import check_software

run = await check_software("Check that a new user can sign up", target="http://localhost:3000")
async for event in run.events():
    print(event.kind, event.text)
result = await run.result()
result.status, result.report, result.next
```

Desktop apps need computer use. When it is not installed, the check's agent installs it with
`reality-check install --component computer-use` and goes on; when the install fails, the agent says why.

## Managing Quality and Speed/Cost of Checks

Checks take at least a few minutes, with more complex or generic asks possibly taking much longer. Here are some suggestions to optimize your usage:

- Check once a major change is done. Skip minor refactors, small adjustments to features, tweaks that are obvious, etc.
- Name in the check request what changed and what a user does with it. A broad request such as "validate my app" is fine when the user wants it, and takes much longer.
- Name also what the project already has that a check can use, such as how to start it, test accounts, seed data, or end-to-end tests that drive the same flow.
- Start checks that do not depend on each other at the same time, and follow each one. Each check runs its own agent, which may start several browsers, so before starting three or more, check that this machine has the memory and process room for them, and start them in batches when it does not:

  ```bash
  reality-check check-software --request "Check the new export button on /reports" \
    --target http://localhost:3000 --detach --origin "claude-code:<session id>"
  reality-check check-software --request "Check that a new user gets the welcome page after sign-up" \
    --target http://localhost:3000 --detach --origin "claude-code:<session id>"
  ```
- Set the app up once for many checks: `--keep-running` on the first, then what it left running as the `--target` of the next ones.
- After a fix, recheck with `--resume`: the agent already knows the app and runs its scripts again.
- When a check runs longer than it should, steer it to finish:
  `reality-check steer-check --check-id <check id> --message "Finish up and report what you checked"`.
- The model and reasoning effort are a way to trade off quality for time and cost. A faster model or a lower
  effort suits a narrow check, such as `gpt-6.1-terra` rather than `gpt-6.2-sol`,
  `claude-sonnet-5-5` rather than `claude-opus-5-5`, or `--reasoning-effort low`.
  On copilot, `balance`, `hydrafusion`, and `hydrafusion-max` run Copilot Fusion Standard, High, and
  Max, which pick the models for each turn and whether others review it; they take no reasoning
  effort. High and Max need a Copilot Pro+, Max, Business, or Enterprise plan.
  `reality-check list-intelligence-models` lists the IDs each agent provider takes.

## Arguments

- `--request TEXT`: what to check, in plain words. Required. It may name files, read relative to
  the working directory; a Markdown file is ordinary context. On `--resume`, the next message.
- `--target TARGET`: where the software is: a URL, a universe id, a profile, a path, or a
  description. Leave it out when the request says. On `--resume`, only to move the check somewhere
  new.
- `--resume CHECK_ID`: an earlier check to continue, in the same agent session on the same agent
  provider. Any check that is not running and kept its session: `done`, `cancelled`, `timed-out`,
  `failed`, or `crashed`.
- `--previous-checks PATH`: an earlier check's directory, repeatable. The agent gets the paths,
  also on `--resume`; the request says what to do with them, such as "compare against the earlier
  check".
- `--ask-first when-off|always|never`: when the agent stops to ask before the work. `when-off`,
  the default, stops only when something seems off, such as computer use not enabled or a tester
  not installed. `always` stops and shows what it will check and how. `never` goes on as far as it
  can and notes what was off in the report.
- `--keep-running`: leave running what the check started, such as a universe, for later checks.
  Without it, the agent destroys what it launched. It never destroys what it did not start.
- `--checks-directory PATH`: where checks are kept, default `.agents/reality-check` relative to
  the working directory.
- `--agent-provider copilot|amplifier-agent|codex|claude`: the agent in the `[intelligence]` table
  of `~/.agents/reality-check/config.toml` or the first installed one that is signed
  in when omitted, `copilot` first; on `--resume`, the resumed check's.
- `--model MODEL`: the configured model for that agent or the agent provider's default. Only the models
  `reality-check list-intelligence-models` lists run. Name `--agent-provider` with it; without one,
  the model runs on the configured or first installed agent provider.
- `--reasoning-effort low|medium|high|xhigh|max`: the configured effort for the default model,
  otherwise `medium` when omitted, and none for a model that
  takes none, such as `auto`.
- `--timeout-seconds N`: how long the check may run; no limit when omitted.
- `--image PATH`: an image file shown to the agent with the request, such as a screenshot of the
  bug; repeatable. PNG, JPEG, GIF, or WebP, on a model with `vision`.
- `--origin TEXT`: who starts the check, such as `app` or `claude-code:<session id>`, kept in
  `check.json` and on its events; default `unknown`.
- `--detach`: run the check in a process of its own that outlives this one; print the `started`
  event and exit 0, or exit 1 with why it did not start.
- Library: `check_software` takes the same arguments in snake_case, with the same defaults, and
  returns a `CheckRun` with `check_id`, `directory`, `events()`, `steer(message)`, `cancel()`, and
  `result()`. `images` takes each image itself, as `Image(name="signup-error.png", data=...)`, so the
  caller need not share a filesystem with the check. `intelligence` runs the agent through the
  `Intelligence` given in place of an agent provider, such as a fake in tests; not with `detach`.

## Result

Each event is one JSON line: `id`, `check_id`, `time`, `kind`, `text`, and `data`.
The `id` is its line in the check's `events.jsonl`, which keeps every event whole and adds a `usage` event per model call.
Stdout has the short form: a string longer than 500 characters is cut and says where it is whole, such as `...[cut at 500 of 3,319 chars; full: line 64 of events.jsonl]`.
The kinds:

- `started`: always first; `data` has the check's `directory`, its request, and `files`, each path with when to read it.
- `progress`: what the agent is doing, in its words.
- `reasoning`: what the agent thought, when the model thinks.
- `tool`: a tool call (`data.phase` `call`) or its result (`result`), paired by `data.tool_call_id`; the full arguments and result are in `events.jsonl`.
- `steered`: a steering message was delivered.
- `finished`: always last when the check ends; `data` is the result.
- `failed`: always last when the check fails; `data` has `code`, `message`, and `remedy`. A timeout is `check-timeout`, with the result in `data.result`; an agent that ended without a report is `no-report`.

The result: `check_id`, `status` (`done`, `cancelled`, or `timed-out`), `session_id`, `agent_provider`, `report` (Markdown, never cut), `directory`, `next` (the exact command that resumes the check), `timeout_seconds`, `elapsed_seconds`, and `usage` (tokens and billing, summed over model calls).

Exits 0 on `done`, even when the report says the software failed, and 1 on `cancelled`, `timed-out`, or a failure.
Without `--detach`, Ctrl+C, SIGTERM, and closing the console cancel the check; its session can still be resumed.
A detached check does not get them: stop it with `cancel-check`.

## After the check

The report starts with a short summary, then Needs attention, Observations, What was checked, Next steps, and Run details.
It gives a verdict per item asked about, pass, fail, or not checked, with the evidence files each stands on, relative to the check's directory.
Not checked is never a pass. What was checked also names the parts next to those items that the check did not cover.
Tell the user, in plain words, what the check found, not only what you changed: the verdicts, each failure's step, action, and what was recorded, what was not checked, and the report's path.
Show them the check too, as `reality-check app --help` says.
Next steps suggest investigations, fixes, and rechecks; act on them within the caller's authorized scope, and ask before anything that needs further approval.
When they offer a broader check, pass the offer on to the user with the parts it would cover. Start it only when the user asks or the caller's instructions already call for it.

When the check stopped to ask, its report says what it needs.
Answer it, or check again after a fix, with the command the result's `next` names; it continues the same agent session:

```bash
reality-check check-software --resume 20261013-142501-3f9a1c --request "I signed in; go on" --detach
```

`list-checks` finds an earlier check without its ID.
