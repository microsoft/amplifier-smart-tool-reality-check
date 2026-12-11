"""Skill: what the tool tells an agent that has decided to drive it."""

from importlib.metadata import metadata
from importlib.metadata import version as distribution_version
from pathlib import Path

from reality_check.core.manifest import MANIFEST_PATH, load_manifest
from reality_check.schemas import Capability, RealityCheckError

DISTRIBUTION = "reality-check"

# One table drives the skill's capability list, so it cannot drift from what the CLI exposes.
# Every capability added to the library gets a row here, naming the capability's own skill:
# the Markdown beside its code, at `capabilities/<name>/skill_<capability>.md`. A skill for checking software is
# its own capability's skill: `skills/<name>/SKILL.md`, in the Agent Skills format.
CAPABILITIES = (
    Capability("manifest", "Print the tool's manifest as JSON.", model_backed=False, skill="core/skill_manifest.md"),
    Capability(
        "check-software",
        "Check software as a user would, streaming events, and end with a report and its evidence.",
        model_backed=True,
        skill="capabilities/check_software/skill_check_software.md",
    ),
    Capability(
        "steer-check",
        "Send a message to a running check's agent, from any process.",
        model_backed=False,
        skill="capabilities/check_software/skill_steer_check.md",
    ),
    Capability(
        "cancel-check",
        "Cancel a running check, from any process; its session can still be resumed.",
        model_backed=False,
        skill="capabilities/check_software/skill_cancel_check.md",
    ),
    Capability(
        "read-check-activity",
        "Read a check's state and what its agent said, thought, and did, from any process; one tool call in full.",
        model_backed=False,
        skill="capabilities/check_software/skill_read_check_activity.md",
    ),
    Capability(
        "list-checks",
        "List every check on this machine, newest first, from every project checks were started from.",
        model_backed=False,
        skill="capabilities/check_software/skill_list_checks.md",
    ),
    Capability(
        "read-check",
        "Read a check as it stands: its record, its report with portable evidence links, and its evidence files.",
        model_backed=False,
        skill="capabilities/check_software/skill_read_check.md",
    ),
    Capability(
        "app",
        "Serve the app in a browser page on this machine, where the person sees every check, its report, and evidence.",
        model_backed=False,
        skill="capabilities/app/skill_app.md",
    ),
    Capability(
        "mcp",
        "Serve the app over stdio as an MCP App, so a session can show it to the person in the host or in a browser.",
        model_backed=False,
        skill="adapters/skill_mcp.md",
        resources=("adapters/hosts/codex-desktop.md", "adapters/hosts/amplifier-unified.md"),
    ),
    Capability(
        "list-intelligence-models",
        "List the models a check runs on and the reasoning efforts each takes.",
        model_backed=False,
        skill="capabilities/check_software/skill_list_intelligence_models.md",
    ),
    Capability(
        "install",
        "Install, once, what checks use beyond the agent, such as cua-driver for desktop apps; everything this "
        "machine supports by default.",
        model_backed=False,
        skill="capabilities/install/skill_install.md",
    ),
    Capability(
        "reaching-software-skill",
        "Print the skill for reaching software where it runs: LAN URLs, SSH and Tailscale, remote universes.",
        model_backed=False,
        skill="skills/reaching-software/SKILL.md",
    ),
    Capability(
        "using-software-skill",
        "Print the skill for seeing and using software as a user: browsers, computer use, terminals, testers.",
        model_backed=False,
        skill="skills/using-software/SKILL.md",
    ),
    Capability(
        "using-computer-use-skill",
        "Print the skill for driving a desktop app's real UI through cua-driver: screenshots, the accessibility tree, input.",
        model_backed=False,
        skill="skills/using-computer-use/SKILL.md",
    ),
    Capability(
        "using-browser-skill",
        "Print the skill for driving a web app's real UI in a headless browser through agent-browser: pages, input, screenshots.",
        model_backed=False,
        skill="skills/using-browser/SKILL.md",
    ),
    Capability(
        "gathering-evidence-skill",
        "Print the skill for what evidence to gather for each kind of software, and where to put it.",
        model_backed=False,
        skill="skills/gathering-evidence/SKILL.md",
    ),
    Capability(
        "checking-ux-skill",
        "Print the skill for checking how software with a user interface looks and behaves to a person.",
        model_backed=False,
        skill="skills/checking-ux/SKILL.md",
    ),
)

# Paths relative to the skill directory. Both ship inside the package, so both resolve after installation.
SKILL_RESOURCES = ("SMART_TOOL.md", "lib.py")


def skill_directory() -> Path:
    """The installed package root, resolved at runtime, where the tool's own files live."""
    return MANIFEST_PATH.parent.resolve()


def version() -> str:
    """The installed package's version, from its metadata."""
    return distribution_version(DISTRIBUTION)


def repository_url() -> str | None:
    """The tool's canonical source, from the package metadata, or None when the package declares none."""
    for entry in metadata(DISTRIBUTION).get_all("Project-URL") or []:
        label, _, url = str(entry).partition(",")
        if label.strip().lower() == "repository":
            return url.strip()
    return None


def capability(name: str) -> Capability:
    """The capability that answers to `name`, as the skill and the CLI both present it."""
    for entry in CAPABILITIES:
        if entry.name == name:
            return entry
    known = ", ".join(entry.name for entry in CAPABILITIES)
    raise RealityCheckError(
        code="not-a-capability",
        message=f"'{name}' is not a capability of this tool.",
        remedy=f"Name one of the capabilities: {known}.",
    )


def skill_resources() -> list[str]:
    """The files the skill lists, as paths relative to the skill directory."""
    return _installed(SKILL_RESOURCES)


def skill(capability: str | None = None, machine: str | None = None) -> str:
    """The tool's skill, or one capability's skill when named, ending with `machine` when given.

    Args:
        capability: The capability whose skill to return; the tool's skill when None.
        machine: Markdown on what the capability does on this machine, computed by the caller and appended.
    """
    if capability is None:
        return _tool_skill()
    return _capability_skill(capability, machine)


def _tool_skill() -> str:
    """The tool's skill: the manifest body, the capability list, and where the tool's files are."""
    manifest = load_manifest()
    body = [
        manifest.body,
        "",
        "## Capabilities",
        "",
        f"Each has its own skill: `{manifest.name} <capability> --help`.",
        "",
    ]
    for entry in CAPABILITIES:
        kind = "model-backed" if entry.model_backed else "deterministic"
        body.append(f"- `{entry.name}` [{kind}] -- {entry.summary}")
    return _document(manifest.name, [], manifest.name, body, skill_resources())


def _capability_skill(name: str, machine: str | None) -> str:
    """One capability's skill: the same shape as the tool's, scoped to what it takes, returns, and fails on."""
    entry = capability(name)
    tool = load_manifest().name
    # The body and the resources are checked together, so neither can name a file the package does not ship.
    body_path, *resources = _installed((entry.skill, *entry.resources))
    kind = "Model-backed." if entry.model_backed else "Deterministic."
    body = [kind, "", skill_body(body_path)]
    if machine:
        body += ["", machine]
    return _document(
        f"{tool} {entry.name}",
        [f"Part of `{tool}`; `{tool} --help` is the tool's skill."],
        f"{tool} {entry.name}",
        body,
        resources,
    )


def skill_body(path: str) -> str:
    """A capability's skill Markdown, without the Agent Skills frontmatter, since the renderer supplies the heading."""
    text = (skill_directory() / path).read_text(encoding="utf-8").strip()
    if text.startswith("---"):
        text = text.split("---", 2)[2].strip()
    return text


def _document(name: str, header: list[str], heading: str, body: list[str], resources: list[str]) -> str:
    """Render one skill, so the tool's and a capability's cannot drift apart in shape."""
    repository = repository_url()
    lines = [f'<skill_content name="{name}">', f"Skill directory: {skill_directory()}"]
    # A caller that can run the tool cannot always read its files, so the canonical source stands in for them.
    if repository:
        lines.append(f"Repository: {repository}")
    lines.append("Relative paths in this skill are relative to the skill directory.")
    lines += header
    lines += ["", f"# {heading}", "", *body]
    if resources:
        lines += ["", "<skill_resources>"]
        lines += [f"  <file>{path}</file>" for path in resources]
        lines.append("</skill_resources>")
    lines.append("</skill_content>")
    return "\n".join(lines)


def _installed(paths: tuple[str, ...]) -> list[str]:
    """The given paths, checked against the installed package so a skill can never name a file that is not there."""
    root = skill_directory()
    missing = [path for path in paths if not (root / path).is_file()]
    if missing:
        raise RealityCheckError(
            code="skill-file-missing",
            message=f"The skill names files that are not in the installed package: {', '.join(missing)}.",
            remedy=f"Ship them under {root} or drop them from the skill.",
        )
    return list(paths)
