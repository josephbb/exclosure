"""Create projects, and use them without Exclosure."""

import os
import shutil
import subprocess
import tomllib

import pytest
from conftest import stand_in

from exclosure.core.errors import ExclosureError
from exclosure.core.project import Project
from exclosure.verify.checks import check_project, failures
from exclosure.workflows.local_signatures import data_is_signed, instructions_are_signed
from exclosure.workflows.new import create_project


def test_a_new_project_passes_and_runs_with_ordinary_commands(home):
    """PRJ-4: the project's own commands must work without Exclosure."""
    project = create_project(home / "My Cats!", None, ask=False)
    assert failures(check_project(project)) == []
    for command in (["src/main.py"], ["-m", "pytest", "-q"]):
        result = subprocess.run(
            ["uv", "run", "python", *command], cwd=project.root, capture_output=True, text=True
        )
        assert result.returncode == 0, result.stderr + result.stdout


def test_answers_with_quotes_survive(home):
    answers = home / "answers.toml"
    answers.write_text("""title = 'Cats "R" Us \\'\nauthor = "José"\n""")
    project = create_project(home / "cats", answers, ask=False)
    read = {name: tomllib.loads((project.root / name).read_text()) for name in
            ("exclosure.toml", "config.toml", "pyproject.toml")}  # fmt: skip
    assert read["exclosure.toml"]["project"] == {
        "title": 'Cats "R" Us \\', "author": "José", "template": "analysis", "language": "python"
    }  # fmt: skip
    assert read["config.toml"] == {}


@pytest.mark.skipif(shutil.which("nono") is None, reason="nono is not installed")
def test_a_project_is_signed_even_if_its_packages_cannot_be_found(home, monkeypatch):
    stand_in(home, "exit 1", "uv")
    monkeypatch.setenv("PATH", str(home), prepend=os.pathsep)
    with pytest.raises(ExclosureError, match="'uv lock --quiet --no-build' failed"):
        create_project(home / "cats", None, ask=False)
    project = Project(home / "cats")
    assert instructions_are_signed(project) and data_is_signed(project)


def test_an_older_nono_stops_before_there_are_any_files(home, monkeypatch):
    stand_in(home, "echo nono 0.68.0", "nono")
    monkeypatch.setenv("PATH", str(home), prepend=os.pathsep)
    with pytest.raises(ExclosureError, match="AGT-5"):
        create_project(home / "cats", None, ask=False)
    assert not (home / "cats").exists()


def test_refuses_a_folder_that_is_in_use(home):
    (home / "cats").mkdir()
    (home / "cats" / "thesis.txt").write_text("precious")
    with pytest.raises(ExclosureError, match="not empty"):
        create_project(home / "cats", None, ask=False)
    assert (home / "cats" / "thesis.txt").read_text() == "precious"
