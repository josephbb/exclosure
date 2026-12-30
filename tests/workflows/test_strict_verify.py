"""VER-11. Use the real CLI as both a signer and a reader."""

import subprocess
import sys

from conftest import commit, everything

from exclosure.core.machine import config_path
from exclosure.workflows.build import build_project


def verify(project, *options):
    return subprocess.run(
        [sys.executable, "-m", "exclosure.cli", "verify", *options],
        cwd=project.root, capture_output=True, text=True, stdin=subprocess.DEVNULL,
    )


def test_ver_11_missing_evidence_is_optional_only_in_normal_mode(project):
    assert verify(project).returncode == 0
    strict = verify(project, "--strict")
    assert strict.returncode == 1
    assert "VER-11" in strict.stdout and "VER-5" in strict.stdout
    assert "No check failed" not in strict.stdout


def test_ver_11_reader_needs_trust_and_history(project, home):
    commit(project, "from pathlib import Path\nPath('results/count').write_text('1')")
    build_project(project)
    assert verify(project, "--strict").returncode == 0
    config_path().unlink()
    assert verify(project, "--strict").returncode == 1
    key = home / ".ssh/exclosure_ed25519.pub"
    before = everything(project, without=())
    assert verify(project, "--strict", "--trusted-key", key).returncode == 0
    assert everything(project, without=()) == before
    (project.root / ".git").rename(home / "history")
    assert verify(project, "--strict", "--trusted-key", key).returncode == 1
