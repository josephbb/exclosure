"""Create projects, and use them without Exclosure."""

import os
import shutil
import subprocess
import tomllib

import pytest
from conftest import stand_in
from package_site import offer_ready, open_site

from exclosure.core.errors import ExclosureError
from exclosure.core.project import Project
from exclosure.core.templates import parse_template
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


@pytest.fixture
def versions(home, monkeypatch):
    """Return a function that makes a project with some packages, and returns the versions that it got."""
    folder = home / "site"
    # In December 2026, only an old beta of Numba did not say that it cannot use the newest NumPy. uv chose
    # that beta for PyMC, which then did not start.
    for name, version, needs in (
        ("arrays", "2.5", ()),
        ("arrays", "2.6", ()),
        ("compiler", "0.63.0b1", ("arrays",)),
        ("compiler", "0.68.1", ("arrays<2.6",)),
        ("models", "6.5", ("arrays", "compiler>=0.58")),
        ("unfinished", "1.0b1", ()),
    ):
        offer_ready(folder, name, version, needs=needs)

    def make_project(*packages):
        template = parse_template(f'name = "x"\ndescription = "x"\npackages = {list(packages)}\n'.encode(), "It")
        project = create_project(home / f"project-{len(list(home.iterdir()))}", None, ask=False, template=template)
        locked = tomllib.loads((project.root / "uv.lock").read_text())["package"]
        return {package["name"]: package["version"] for package in locked}

    with open_site(folder) as address:
        monkeypatch.setenv("UV_INDEX", address)
        yield make_project


def test_prj_11_a_new_project_does_not_get_a_beta(versions, capfd):
    found = versions("arrays", "models")
    assert (found["arrays"], found["compiler"]) == ("2.5", "0.68.1")
    with pytest.raises(ExclosureError, match="'uv lock --quiet --no-build' failed"):
        versions("unfinished")
    assert "unfinished" in capfd.readouterr().err  # uv says which package it is.


def test_prj_11_a_project_can_ask_for_a_beta(versions):
    assert versions("compiler==0.63.0b1")["compiler"] == "0.63.0b1"
    assert versions("unfinished>=1.0b1")["unfinished"] == "1.0b1"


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
