"""Compare a real clean rebuild and check that a reader never replaces the original."""

import subprocess
import sys

import pytest
from conftest import commit, everything

from exclosure.core.machine import config_path
from exclosure.verify.checks import FAILED
from exclosure.verify.rebuild import check_rebuild
from exclosure.workflows.build import build_project

CODE = """from pathlib import Path
assert not Path("results/count").exists()
assert not Path("scratch/trial").exists()
Path("results/count").write_text("1")
"""


def test_ver_6_ver_7_ver_9_rebuild_as_a_reader(project, home):
    commit(project, CODE)
    build_project(project)
    (project.root / "scratch/trial").write_text("old")
    config_path().unlink()
    (home / ".ssh/exclosure_ed25519").unlink()
    before = everything(project, without=())
    command = [sys.executable, "-m", "exclosure.cli", "verify", "--rebuild"]
    refused = subprocess.run(command, cwd=project.root, capture_output=True, text=True)
    assert refused.returncode == 1 and "did not start" in refused.stdout
    answer = subprocess.run(
        [*command, "--trusted-key", home / ".ssh/exclosure_ed25519.pub"],
        cwd=project.root, capture_output=True, text=True,
    )
    assert answer.returncode == 0, answer.stdout + answer.stderr
    assert "VER-7" in answer.stdout and "Reproduced 1 file" in answer.stdout
    assert "Results were not reproduced" not in answer.stdout
    assert everything(project, without=()) == before


@pytest.mark.parametrize("change", ["missing", "extra", "different"])
def test_cmp_1_rebuild_detects_every_output_change(project, monkeypatch, change):
    commit(project, CODE)
    build_project(project)
    before = everything(project)

    def rerun(project, commit):
        output = {"path": "results/count", "sha256": "changed"}
        return {"missing": [], "extra": [output, {"path": "results/new", "sha256": "x"}],
                "different": [output]}[change], {"system": "other"}

    monkeypatch.setattr("exclosure.verify.rebuild.reproduce", rerun)
    results = check_rebuild(project)
    assert any(r.requirement == "CMP-1" and r.status == FAILED for r in results)
    assert any(r.requirement == "VER-7" and "differs" in r.message for r in results)
    assert everything(project) == before


def test_ver_6_refuses_changed_code_before_running(project, monkeypatch):
    commit(project, CODE)
    build_project(project)
    (project.root / "src/main.py").write_text("print('changed')")
    monkeypatch.setattr("exclosure.verify.rebuild.reproduce", lambda *_: pytest.fail("code ran"))
    assert check_rebuild(project)[-1].status == FAILED


def test_ver_6_rejects_record_changed_during_checks(project, monkeypatch):
    from exclosure.verify.checks import check_project

    commit(project, CODE)
    record = build_project(project)

    def replace_record(project, key):
        results = check_project(project, key)
        record.chmod(0o644)
        record.write_bytes(record.read_bytes() + b" ")
        return results

    monkeypatch.setattr("exclosure.verify.rebuild.check_project", replace_record)
    monkeypatch.setattr("exclosure.verify.rebuild.reproduce", lambda *_: pytest.fail("code ran"))
    assert check_rebuild(project)[-1].status == FAILED
