from pathlib import Path

import pytest

from reality_check.capabilities.browser.target import Unavailable as BrowserUnavailable
from reality_check.capabilities.check_software import check, intelligence_models, registry
from reality_check.capabilities.computer_use.target import Unavailable


@pytest.fixture(autouse=True)
def user_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "config.toml"
    monkeypatch.setattr(intelligence_models, "CONFIG", path)
    return path


def computer_use_off(check_id: str, cache_directory: Path) -> Unavailable:
    return Unavailable("cua-driver 0.36.0 is not installed.", "Run `reality-check install --component computer-use`.")


@pytest.fixture(autouse=True)
def no_computer_use(monkeypatch: pytest.MonkeyPatch) -> None:
    """Checks in tests never touch the machine's own cua-driver."""
    monkeypatch.setattr(check, "prepare_computer_use", computer_use_off)


def browser_unsupported(check_id: str, cache_directory: Path) -> BrowserUnavailable:
    return BrowserUnavailable("agent-browser has no build for the riscv64 architecture.", None)


@pytest.fixture(autouse=True)
def no_browser(monkeypatch: pytest.MonkeyPatch) -> None:
    """Checks in tests never touch the machine's own agent-browser."""
    monkeypatch.setattr(check, "prepare_browser", browser_unsupported)


@pytest.fixture(autouse=True)
def own_registry(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Checks in tests never add their projects to the machine's own registry."""
    path = tmp_path_factory.mktemp("home") / "projects.json"
    monkeypatch.setattr(registry, "REGISTRY", path)
    return path
