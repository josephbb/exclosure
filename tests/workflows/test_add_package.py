"""Add packages to a project with 'exclosure package add'. Needs nono."""

import json
import shutil
import subprocess
import sys
import tomllib

import pytest
from conftest import commit, everything
from package_site import offer_ready, open_site

from exclosure.core.errors import ExclosureError
from exclosure.core.machine import load_machine
from exclosure.core.templates import parse_template
from exclosure.workflows.agent import run_session
from exclosure.workflows.new import create_project
from exclosure.workflows.packages import choose_versions, save_change
from exclosure.workflows.run import run_code

pytestmark = pytest.mark.skipif(shutil.which("nono") is None, reason="nono is not installed")

COMMAND = [sys.executable, "-c", "import sys; from exclosure.cli import main; sys.exit(main())", "package", "add"]


@pytest.fixture
def site(home, project):
    """Offer two packages, on a site that the project asks first."""
    folder = home / "site"
    for name, version in (("first", "1.0"), ("first", "2.0"), ("second", "1.0")):
        offer_ready(folder, name, version)
    with open_site(folder) as address:
        with (project.root / "pyproject.toml").open("a") as file:
            file.write(f'\n[[tool.uv.index]]\nurl = "{address}"\n')
        commit(project)
        yield


def add(project, *names, answers=""):
    return subprocess.run([*COMMAND, *names], cwd=project.root, input=answers, capture_output=True, text=True)


def versions(project):
    locked = tomllib.loads((project.root / "uv.lock").read_text())["package"]
    return {package["name"]: package["version"] for package in locked}


def test_the_command_changes_two_files_once_the_user_agrees(project, site):
    before = everything(project)
    declined = add(project, "first", answers="\n")
    assert declined.returncode == 1 and "Nothing was added." in declined.stdout
    assert everything(project) == before

    done = add(project, "First", answers="yes\n")
    assert done.returncode == 0, done.stderr
    assert "  first 2.0  http://127.0.0.1" in done.stdout
    assert "Next: commit pyproject.toml and uv.lock." in done.stdout
    after = everything(project)
    changed = {path.name for path in before.keys() | after.keys() if before.get(path) != after.get(path)}
    assert changed == {"pyproject.toml", "uv.lock"}
    settings = tomllib.loads((project.root / "pyproject.toml").read_text())
    assert "first" in settings["project"]["dependencies"]
    assert "# Some packages are not ready to install." in (project.root / "pyproject.toml").read_text()

    again = add(project, "first")
    assert again.returncode == 0 and "The project already has first." in again.stdout


def test_other_packages_keep_their_versions(project, site):
    save_change(project, choose_versions(project, ["first==1.0"]))
    settings = project.root / "pyproject.toml"
    settings.write_text(settings.read_text().replace("first==1.0", "first"))
    save_change(project, choose_versions(project, ["second"]))
    assert versions(project)["first"] == "1.0"

    change = choose_versions(project, ["first>=2"])
    assert change.updated == {"first": ("1.0", "2.0")}


def test_the_next_session_and_run_have_the_package(project, site):
    save_change(project, choose_versions(project, ["first"]))
    use = "import first; print(first.answer)"
    assert run_session(project, ["uv", "run", "python", "-c", use], load_machine()) == 0
    commit(project, use + "\n")
    assert run_code(project, []) == 0


@pytest.mark.parametrize("name", ["--index=http://example.org", "https://example.org/x.zip", "../x", "a b", ""])
def test_only_names_are_accepted(project, name):
    before = everything(project)
    with pytest.raises(ExclosureError, match="is not a name of a Python package"):
        choose_versions(project, ["numpy", name])
    assert everything(project) == before


def test_a_package_that_does_not_exist_changes_nothing(project, site):
    before = everything(project)
    done = add(project, "exclosure-has-no-such-package", answers="yes\n")
    assert done.returncode == 1
    assert "exclosure-has-no-such-package" in done.stderr and "Next step: Check the name" in done.stderr
    assert everything(project) == before


def test_an_agent_cannot_use_it(project, monkeypatch):
    monkeypatch.setenv("EXCLOSURE_SESSION", "1")
    done = add(project, "numpy", answers="yes\n")
    assert done.returncode == 1 and "[AGT-1] An agent session cannot add a package." in done.stderr


@pytest.mark.skipif(shutil.which("Rscript") is None, reason="R is not installed")
def test_adding_an_r_package(home):
    small = b'name = "x"\ndescription = "x"\nlanguage = "r"\nraw_data = false\n'
    project = create_project(home / "projects" / "r", None, ask=False, template=parse_template(small, "It"))
    lockfile = project.root / "renv.lock"
    content = json.loads(lockfile.read_text())
    # purrr needs a newer lifecycle than this one, and does not use praise.
    content["Packages"]["lifecycle"]["Version"] = "0.2.0"
    content["Packages"]["praise"] |= {"Version": "0.9.0", "Hash": "abc"}
    lockfile.write_text(json.dumps(content, indent=2) + "\n")
    before = everything(project)

    assert "already has stats, praise" in add(project, "stats", "praise").stdout
    assert everything(project) == before
    done = add(project, "purrr", answers="yes\n")
    assert done.returncode == 0, done.stderr
    assert "https://cran.r-project.org/package=purrr" in done.stdout
    assert "Next: commit renv.lock." in done.stdout
    after = everything(project)
    assert {path for path in before.keys() | after.keys() if before.get(path) != after.get(path)} == {lockfile}

    packages = json.loads(lockfile.read_text())["Packages"]
    assert packages["purrr"]["Version"]
    assert packages["lifecycle"]["Version"] != "0.2.0" and "lifecycle 0.2.0 to " in done.stdout
    assert packages["praise"] == content["Packages"]["praise"]
    missing = add(project, "exclosureHasNoSuchPackage", answers="yes\n")
    assert missing.returncode == 1 and "CRAN has no package named exclosureHasNoSuchPackage" in missing.stderr


@pytest.mark.skipif(shutil.which("Rscript") is None, reason="R is not installed")
def test_an_added_r_package_can_be_used(home):
    small = b'name = "x"\ndescription = "x"\nlanguage = "r"\nraw_data = false\n'
    project = create_project(home / "projects" / "r", None, ask=False, template=parse_template(small, "It"))
    save_change(project, choose_versions(project, ["whisker"]))
    script = project.root / "src" / "main.R"
    script.write_text('stopifnot(whisker::whisker.render("{{a}}", list(a = "42")) == "42")\n' + script.read_text())
    commit(project)
    assert run_code(project, []) == 0
