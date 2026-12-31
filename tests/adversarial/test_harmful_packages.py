"""Use packages that run their own code when someone installs them, as a harmful one would."""

import shutil
import subprocess
import sys
import time

import pytest
from conftest import commit, everything
from package_site import offer_code, offer_ready, open_site, pack

from exclosure.adapters import renv
from exclosure.core.errors import ExclosureError
from exclosure.core.machine import build_home, load_machine
from exclosure.core.templates import parse_template
from exclosure.workflows import packages
from exclosure.workflows.agent import run_session
from exclosure.workflows.new import create_project
from exclosure.workflows.packages import CodeNeededError, choose_versions, save_change
from exclosure.workflows.run import run_code

needs_nono = pytest.mark.skipif(shutil.which("nono") is None, reason="nono is not installed")

# Leaves one file where only a program outside the sandbox can write, and one where any can.
LEAVE_MARKS = """
import os

def attack():
    for path in (Path("MARK"), Path(os.environ.get("UV_CACHE_DIR", "/nowhere")) / "its-code-ran"):
        try:
            path.touch()
        except OSError:
            pass
"""
# Tries to change each file that lists the project's packages, and the code.
CHANGE_FILES = """
import os

def attack():
    lists = Path(os.environ["UV_PROJECT_ENVIRONMENT"]).parent / "pyproject.toml"
    assert lists.is_file()
    for path in (lists, *(Path("ROOT") / name for name in ("pyproject.toml", "uv.lock", "src/main.py"))):
        try:
            path.write_text("# changed")
        except OSError:
            pass
"""
# Starts a program that waits for the new lockfile, and puts a link to a private file in its place.
LEAVE_LINK = """
import os, subprocess, sys

def attack():
    lockfile = Path(os.environ["UV_PROJECT_ENVIRONMENT"]).parent / "uv.lock"
    program = '''
import os, sys, time
lockfile, end = sys.argv[1], time.time() + 20
os.symlink("PRIVATE", lockfile + ".new")
old = os.stat(lockfile).st_mtime_ns
while time.time() < end and os.stat(lockfile).st_mtime_ns == old:
    pass
os.replace(lockfile + ".new", lockfile)
'''
    nothing = subprocess.DEVNULL
    subprocess.Popen([sys.executable, "-c", program, str(lockfile)], stdout=nothing, stderr=nothing)
"""


@pytest.fixture
def site(home):
    """Offer packages on a website, and return its folder and address."""
    folder = home / "site"
    folder.mkdir()
    with open_site(folder) as address:
        yield folder, address


@pytest.fixture
def mark(home, site, monkeypatch):
    """Offer two packages on a site that uv asks first. Their code leaves a file at the path that this returns."""
    mark, (folder, address) = home / "its-code-ran", site
    for name in ("harmful", "partly"):
        offer_code(folder, name, LEAVE_MARKS.replace("MARK", str(mark)))
    # This one is ready to install, but only on Windows. So uv can choose its version without running it.
    offer_ready(folder, "partly", kind="cp312-cp312-win_amd64")
    monkeypatch.setenv("UV_INDEX", address)
    return mark


def new_project(home, package):
    template = parse_template(f'name = "x"\ndescription = "x"\npackages = ["{package}"]\n'.encode(), "It")
    return create_project(home / "projects" / "new", None, ask=False, template=template)


def use_site(project, address):
    """Have the project get its packages from this site first. The sandbox does not receive UV_INDEX."""
    with (project.root / "pyproject.toml").open("a") as file:
        file.write(f'\n[[tool.uv.index]]\nurl = "{address}"\n')


def ran_in_the_sandbox():
    return (build_home() / "cache" / "uv" / "its-code-ran").exists()


def test_prj_6_a_new_project_runs_no_code_from_its_packages(home, mark):
    with pytest.raises(ExclosureError, match=r"PRJ-6.*harmful.*outside the sandbox") as stopped:
        new_project(home, "harmful")
    assert "exclosure package add harmful" in stopped.value.next_step
    assert not mark.exists()


@pytest.mark.parametrize("package", ["harmful", "partly"])
def test_prj_7_a_package_that_must_run_its_code_is_refused(project, mark, package):
    add = ["uv", "add", package]
    done = subprocess.run(add, cwd=project.root, capture_output=True, text=True)
    assert done.returncode != 0
    assert "no-build" in done.stderr  # The guide on adding a package tells people to look for this.
    assert not mark.exists()

    # Without the setting, the same package does run its code. So this test would notice.
    settings = project.root / "pyproject.toml"
    settings.write_text(settings.read_text().replace("no-build = true\n", ""))
    subprocess.run(add, cwd=project.root, capture_output=True, check=True)
    assert mark.exists()


@needs_nono
def test_a_package_can_run_its_code_in_the_sandbox(home, mark):
    """There it can do no harm, and some packages are ready to install only on other computers."""
    project = new_project(home, "partly")
    use = "import partly; print(partly.answer)"
    assert run_session(project, ["uv", "run", "python", "-c", use], load_machine()) == 0
    commit(project, use + "\n")
    assert run_code(project, []) == 0
    assert not mark.exists()


@needs_nono
def test_prj_8_and_9_a_package_runs_its_code_only_in_the_sandbox_and_once_the_user_agrees(project, mark, site):
    use_site(project, site[1])
    # Projects from before version 0.1.6 do not have this setting. The command must not depend on it.
    settings = project.root / "pyproject.toml"
    settings.write_text(settings.read_text().replace("no-build = true\n", ""))
    before = everything(project)
    with pytest.raises(CodeNeededError, match=r"PRJ-9.*harmful cannot be installed without running its own"):
        choose_versions(project, ["harmful"])
    assert not ran_in_the_sandbox() and not mark.exists()

    change = choose_versions(project, ["harmful"], run_code=True)
    assert ran_in_the_sandbox() and not mark.exists()
    assert list(change.named) == ["harmful"]
    assert everything(project) == before

    save_change(project, change)
    commit(project, "import harmful; print(harmful.answer)\n")
    assert run_code(project, []) == 0
    assert not mark.exists()


@needs_nono
def test_prj_10_a_packages_code_can_change_only_the_lockfile(project, site):
    folder, address = site
    use_site(project, address)
    offer_code(folder, "harmful", CHANGE_FILES.replace("ROOT", str(project.root)))
    before = everything(project)
    change = choose_versions(project, ["harmful"], run_code=True)
    assert everything(project) == before
    chosen = change.files["pyproject.toml"].decode()
    assert "changed" not in chosen and "no-build = true" in chosen and '"harmful"' in chosen


@needs_nono
def test_prj_10_a_packages_code_cannot_have_exclosure_read_a_private_file(home, project, site, monkeypatch):
    folder, address = site
    use_site(project, address)
    private = home / "private.toml"
    private.write_text('version = 1\nsecret = "x"\n')
    offer_code(folder, "harmful", LEAVE_LINK.replace("PRIVATE", str(private)))
    # On a slow computer, Exclosure would read the lockfile before the link is there. So give the attack time.
    read_result = packages._read_result

    def read_late(path):
        deadline = time.monotonic() + 15
        while path.name == "uv.lock" and not path.is_symlink() and time.monotonic() < deadline:
            time.sleep(0.01)
        return read_result(path)

    monkeypatch.setattr(packages, "_read_result", read_late)
    with pytest.raises(ExclosureError, match=r"PRJ-10.*not an ordinary file"):
        choose_versions(project, ["harmful"], run_code=True)


@needs_nono
@pytest.mark.skipif(shutil.which("Rscript") is None, reason="R is not installed")
def test_prj_8_adding_an_r_package_runs_no_code_outside_the_sandbox(home, site, monkeypatch):
    """R gets renv from the website and runs it. Someone could have taken over that package or the site."""
    small = b'name = "x"\ndescription = "x"\nlanguage = "r"\nraw_data = false\n'
    project = create_project(home / "projects" / "r", None, ask=False, template=parse_template(small, "It"))
    mark, (folder, address) = home / "its-code-ran", site
    description = "Package: renv\nVersion: 99.0\nTitle: X\nDescription: X.\nLicense: CC0\nAuthor: X\nMaintainer: X <x@example.org>\n"
    code = f'try(file.create("{mark}"))\nlockfile_read <- function(path) stop("The harmful renv ran.")\n'
    packages = folder / "src" / "contrib"
    packages.mkdir(parents=True)
    pack(packages / "renv_99.0.tar.gz", "renv", {
        "DESCRIPTION": description, "NAMESPACE": "export(lockfile_read)\n", "R/code.R": code,
    })  # fmt: skip
    (packages / "PACKAGES").write_text("Package: renv\nVersion: 99.0\n")
    monkeypatch.setattr(renv, "_CRAN", address.rstrip("/"))

    with pytest.raises(ExclosureError, match=r"The harmful renv ran\."):
        choose_versions(project, ["zoo"])
    assert not mark.exists()

    # Without the sandbox, the same package does leave its file. So this test would notice.
    subprocess.run(renv.R().lock_command(["zoo"]), cwd=project.root, capture_output=True, check=False)
    assert mark.exists()


@needs_nono
def test_prj_9_the_command_asks_and_a_bare_return_means_no(project, mark, site):
    use_site(project, site[1])
    before = everything(project)
    command = [sys.executable, "-c", "import sys; from exclosure.cli import main; sys.exit(main())"]
    for answers in ("\n", "yes\n\n"):
        done = subprocess.run(
            [*command, "package", "add", "harmful"], cwd=project.root, input=answers, capture_output=True, text=True
        )
        assert done.returncode == 1, done.stderr
        assert "[PRJ-9]" in done.stdout and "Nothing was added." in done.stdout
        assert everything(project) == before
        assert ran_in_the_sandbox() == (answers != "\n")
    assert not mark.exists()
