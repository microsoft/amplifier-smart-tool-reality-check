<h1 align="center">Reality Check Smart Tool</h1>

<p align="center">
  <a href="https://microsoft.github.io/amplifier-smart-tool-reality-check/">Website</a> |
  <a href="https://microsoft.github.io/amplifier-smart-tools/blog/optimized-sub-agents/">Blog</a> |
  <a href="https://microsoft.github.io/amplifier-smart-tools/">Smart Tools</a>
</p>

<p align="center">The most thorough tester you have worked with. It finds what your agent missed, and proves it.</p>

<img width="1280" height="720" alt="2026-10-30-reality-check-readme" src="https://github.com/user-attachments/assets/81ef7c5b-cd87-4496-ac88-40d0b02f3ec7" />

Has your agent ever finished a feature or a bug fix, said it works, and it was still broken?
Reality Check is a [Smart Tool](https://github.com/microsoft/amplifier-smart-tools) that tests your app by using it: in a browser, on the desktop, or in a [Digital Twin Universe](https://github.com/microsoft/amplifier-smart-tool-digital-twin-universe) that it sets up for you. Then it reports what works and what does not, with evidence for each finding.

Use it from the agent you already work in, such as Amplifier, Copilot, Codex, or Claude Code.

## Quickstart

1. Ask your agent:

   > Go to https://github.com/microsoft/amplifier-smart-tool-reality-check and install it.

   If your agent shows MCP Apps, it also sets up the app that shows your checks in the chat. See [Reality Check App](#reality-check-app).

1. Work as usual. When your agent finishes something, it can call Reality Check itself, or you can ask:

   > My app is running locally. Check that a new user can sign up and send a message.

   > I fixed the bug in issue #412 where saving a draft loses the attachments. Check that it is fixed and that nothing near it broke.

   > Set up this repository as if it were deployed, and check that the dashboard loads in under three seconds with no console errors.

   > Click through every settings page and list where the spacing, icons, or wording are not consistent.

1. Get back a report that says what was checked, what passed, what failed, and what was not checked, with screenshots and other evidence for each finding.
   Your agent reads it and suggests what to do next, such as a broader check. Ask it before it makes changes. Each check is saved in `.agents/reality-check` by default, so you can come back to it later.

Use it after your agent builds a feature or fixes a bug, or when a scripted test fails and you cannot tell why. It does not replace unit tests, and it is not a release gate or a CI step: a check takes minutes, so keep scripted tests for those.

For manual setup, see [Installation](#installation).

## Reality Check App

The Reality Check app shows checks from all of your projects. 
In an agent that shows [MCP Apps](https://github.com/modelcontextprotocol/ext-apps), such as VS Code, Amplifier Unified, or Codex Desktop the app opens in the agent itself.
Your agent registers `reality-check mcp` as an MCP server when it installs Reality Check. `reality-check mcp --help` has the details.

Otherwise, the app can be opened in browser:

```bash
reality-check app
```

## Command line

```bash
# Start a check and let it run in the background
reality-check check-software --request "Check that a new user can sign up" --target http://localhost:3000 --detach

# Follow what it does, steer it, or stop it
reality-check read-check-activity --check-id CHECK_ID
reality-check steer-check --check-id CHECK_ID --message "Skip the settings pages"
reality-check cancel-check --check-id CHECK_ID

# Continue a previous check, for instance after a new fix
reality-check check-software --request "Check it again" --resume CHECK_ID

# Find earlier checks, from every project, and read one
reality-check list-checks
reality-check read-check --check-id CHECK_ID

# Other
reality-check app   # or mcp, to serve it to an MCP client
reality-check list-intelligence-models
reality-check reaching-software-skill # or using-software-skill, using-computer-use-skill, using-browser-skill, gathering-evidence-skill, checking-ux-skill
reality-check install
```

See the [CLI reference](docs/02-cli.md) for every flag and the [library reference](docs/01-library.md) for the Python surface.

## Choose defaults for all projects

Create `~/.agents/reality-check/config.toml` in your home directory. For example, to use Amplifier Agent with GitHub Copilot:

```toml
[intelligence]
agent_provider = "amplifier-agent"
model_provider = "github-copilot"
model = "gemini-4-neon"
reasoning_effort = "medium"
```

Install the agent and its provider first. For this example, include Amplifier Agent's `github-copilot` extra and sign in to Copilot. Keep credentials out of this file.

Only `agent_provider` is required. For Amplifier Agent, use `model_provider` with a model name or give the full `provider/model` as `model`. Other agents take their own model IDs. Run `reality-check list-intelligence-models` to see the effective default and supported models.

An explicit agent selection takes precedence. Switching agents drops the configured model and effort. Naming a model uses that model's default effort unless you specify one. A resumed check defaults to its recorded model and effort. A configured agent that cannot run raises an error. Remove the table to restore automatic selection.

## Installation

Prerequisites:
- [uv](https://docs.astral.sh/uv/getting-started/installation/)
- At least one agent provider to run checks. A check uses the first one below that is installed and signed in, or the one `--agent-provider` names:
  - `copilot`: [GitHub CLI](https://cli.github.com/) signed in to an account with a [GitHub Copilot subscription](https://github.com/github/copilot-cli#prerequisites).
  - `amplifier-agent`: the model provider's credentials, for instance `OPENAI_API_KEY` for the default `openai/...` models. See [providers](https://github.com/microsoft/amplifier-agent/blob/main/docs/providers.md).
  - `codex`: the [Codex CLI](https://github.com/openai/codex) signed in with ChatGPT or an API key. See [authentication](https://developers.openai.com/codex/auth).
  - `claude`: `ANTHROPIC_API_KEY`, or any of its other supported modes of [authentication](https://code.claude.com/docs/en/agent-sdk/quickstart).
- [Docker](https://docs.docker.com/get-started/get-docker/), to check software in a Digital Twin Universe.
- [Node.js](https://nodejs.org/) 22.20 or later, for the `npx skills` commands.

(Optional) Install the Smart Tools skill so your agent knows about Smart Tools: `npx skills add microsoft/amplifier-smart-tools`

Install the agent skill and the tool:

```bash
# Install the Agent Skill so your agent knows about it.
npx skills add microsoft/amplifier-smart-tool-reality-check#v0.11.6
# If that fails, copy this repository's skills/reality-check folder into your agent's skills folder.
# Choose the provider(s) you want: [all], [copilot], [amplifier-agent], [codex], or [claude]
uv tool install "reality-check[all] @ git+https://github.com/microsoft/amplifier-smart-tool-reality-check@v0.11.6"
# Once, to give checks everything they can use
reality-check install
# If your agent shows MCP Apps, register `reality-check mcp` as its MCP server to see checks in the chat.
# `reality-check mcp --help` has the details.
```

To use it as a library:

```bash
uv add "reality-check[all] @ git+https://github.com/microsoft/amplifier-smart-tool-reality-check@v0.11.6"
```

To uninstall:

```bash
npx skills remove reality-check   # add -g for global installs
uv tool uninstall reality-check
```

### Computer use

Checks drive desktop apps through [cua-driver](https://github.com/trycua/cua/tree/main/libs/cua-driver). `reality-check install` installs a pinned, hash-checked release once, into reality-check's own folder, with its telemetry and update checks off. Under WSL it installs the Windows build, and checks drive the Windows desktop. Linux needs a desktop session; macOS needs the Accessibility and Screen Recording permissions, which `cua-driver permissions grant` asks for.

### Browser

Checks drive web apps' UIs headlessly through [agent-browser](https://github.com/vercel-labs/agent-browser). `reality-check install` installs a pinned, hash-checked release and its skills once, into reality-check's own folder, with its update check off, and makes sure a headless browser launches: when none does, it downloads Chrome for Testing, and on Linux the system libraries Chromium needs, through sudo when that needs no password. Alpine needs the distribution's Chromium.

## Contributing

See [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) for details on how to set up your development environment.

> [!NOTE]
> This project is not currently accepting external contributions, but we're actively working toward opening this up. We value community input and look forward to collaborating in the future. For now, feel free to fork and experiment!

Most contributions require you to agree to a
Contributor License Agreement (CLA) declaring that you have the right to, and actually do, grant us
the rights to use your contribution. For details, visit [Contributor License Agreements](https://cla.opensource.microsoft.com).

When you submit a pull request, a CLA bot will automatically determine whether you need to provide
a CLA and decorate the PR appropriately (e.g., status check, comment). Simply follow the instructions
provided by the bot. You will only need to do this once across all repos using our CLA.

This project has adopted the [Microsoft Open Source Code of Conduct](https://opensource.microsoft.com/codeofconduct/).
For more information see the [Code of Conduct FAQ](https://opensource.microsoft.com/codeofconduct/faq/) or
contact [opencode@microsoft.com](mailto:opencode@microsoft.com) with any additional questions or comments.

## Trademarks

This project may contain trademarks or logos for projects, products, or services. Authorized use of Microsoft
trademarks or logos is subject to and must follow
[Microsoft's Trademark & Brand Guidelines](https://www.microsoft.com/legal/intellectualproperty/trademarks/usage/general).
Use of Microsoft trademarks or logos in modified versions of this project must not cause confusion or imply Microsoft sponsorship.
Any use of third-party trademarks or logos are subject to those third-party's policies.
