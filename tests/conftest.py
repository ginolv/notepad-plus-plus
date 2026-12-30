"""Shared pytest fixtures.

Forces the offscreen Qt platform so GUI tests run headless in CI, and gives
every test an isolated config directory (so `session.json` / settings do not
leak between tests).
"""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(autouse=True)
def _isolated_config_dir(tmp_path):
    os.environ["NPP_CONFIG_DIR"] = str(tmp_path / "config")
    yield
