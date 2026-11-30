from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from tests.forge_fixtures import Project


@pytest.fixture(autouse=True)
def xdg_state_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Redirect XDG_STATE_HOME to a temp dir for all tests."""
    xdg = tmp_path / "state"
    xdg.mkdir()
    monkeypatch.setenv("XDG_STATE_HOME", str(xdg))
    return xdg


@pytest.fixture(autouse=True)
def xdg_config_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Redirect XDG_CONFIG_HOME so tests never read the user's own config."""
    xdg = tmp_path / "config"
    xdg.mkdir()
    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg))
    return xdg


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Project:
    """A git project with a bare remote and a stand-in gh (spec 0002 tests)."""
    from tests.forge_fixtures import make_project

    return make_project(tmp_path, monkeypatch)
