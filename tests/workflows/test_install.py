"""Check which packages come with Exclosure, because each one could contain someone else's harmful code."""

import os
import pty
import re
import shutil
import signal
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import stand_in

REPOSITORY = Path(__file__).parents[2]
NEEDED = ("copier.yml", "install.sh", "LICENSE", "pyproject.toml", "README.md", "uv.lock")


@pytest.fixture
def copy(tmp_path):
    """Return a copy of the files that install.sh needs."""
    folder = tmp_path / "copy"
    for name in ("src", "template"):
        shutil.copytree(REPOSITORY / name, folder / name, ignore=shutil.ignore_patterns("__pycache__"))
    for name in NEEDED:
        shutil.copy(REPOSITORY / name, folder)
    return folder


def settings(copy, path=None):
    """Have uv put everything in a temporary folder."""
    tools, programs = copy.parent / "tools", copy.parent / "bin"
    # With its folder in PATH, install.sh has no reason to change the startup file of the user's shell.
    path = f"{programs}{os.pathsep}{path or os.environ['PATH']}"
    return os.environ | {"UV_TOOL_DIR": str(tools), "UV_TOOL_BIN_DIR": str(programs), "PATH": path}


def install(copy, path=None):
    return subprocess.run([copy / "install.sh"], env=settings(copy, path), capture_output=True, text=True)


def only(folder, *names):
    """Return a folder with these programs and the basic ones, for a computer that has no others."""
    folder.mkdir()
    for name in ("sh", "dirname", "mktemp", "rm", *names):
        (folder / name).symlink_to(shutil.which(name))
    return folder


def change_a_hash(copy):
    lock = copy / "uv.lock"
    before, name, after = lock.read_text().partition('name = "funcy"\nversion')
    changed, end, rest = after.partition("[[package]]")
    lock.write_text(before + name + re.sub(r"sha256:.{4}", "sha256:0000", changed) + end + rest)


def versions_in_lock(copy, *groups):
    """Return the name and version of each package that uv.lock names."""
    export = ["uv", "export", "--quiet", "--frozen", "--no-dev", *groups, "--no-hashes", "--no-emit-project"]
    listed = subprocess.run(export, cwd=copy, check=True, capture_output=True, text=True).stdout
    return set(re.findall(r"^([a-z0-9-]+)==([^\s;]+)", listed, re.MULTILINE))


def installed(copy):
    """Return the name and version of each installed package."""
    folders = (copy.parent / "tools").glob("exclosure/lib/python*/site-packages/*.dist-info")
    return {tuple(folder.stem.replace("_", "-").rsplit("-", 1)) for folder in folders}


def test_sup_1_only_the_tested_versions_are_installed(copy):
    """The newest ones may have changed since the tests, for better or worse."""
    older = {("packaging", "25.0"), ("pathspec", "0.12.1")}
    choices = [part for name, version in older for part in ("--upgrade-package", f"{name}=={version}")]
    subprocess.run(["uv", "lock", "--quiet", *choices], cwd=copy, check=True)
    tested = versions_in_lock(copy)

    done = install(copy)
    assert done.returncode == 0, done.stderr
    assert older < tested
    assert {package for package in installed(copy) if package[0] != "exclosure"} == tested


def test_sup_2_a_package_that_changed_since_the_tests_is_refused(copy):
    change_a_hash(copy)

    done = install(copy)
    assert done.returncode == 1
    assert "Hash mismatch" in done.stderr
    assert "SUP-2" in done.stderr
    assert not installed(copy)


def install_as_homebrew_does(copy):
    """Run the command in the formula, without Homebrew. Return what it says, and where the packages are."""
    formula = (REPOSITORY / "packaging" / "exclosure.rb").read_text()
    command = re.findall(r'"([^"]+)"', re.search(r"\n    system (.+?)\n    bin", formula, re.DOTALL)[1])
    place = copy.parent / "cellar"
    given = {"UV_PROJECT_ENVIRONMENT": str(place), "UV_PYTHON": sys.executable, "UV_PYTHON_DOWNLOADS": "never"}
    assert set(given) == set(re.findall(r'ENV\["(\w+)"\]', formula))
    return subprocess.run(command, cwd=copy, env=os.environ | given, capture_output=True, text=True), place


def test_sup_7_homebrew_installs_only_the_versions_in_lock(copy):
    done, place = install_as_homebrew_does(copy)
    assert done.returncode == 0, done.stderr
    folders = place.glob("lib/python*/site-packages/*.dist-info")
    packages = {tuple(folder.stem.replace("_", "-").rsplit("-", 1)) for folder in folders}
    assert {package for package in packages if package[0] != "exclosure"} == versions_in_lock(copy, "--group", "build")
    said = subprocess.run([place / "bin" / "exclosure", "--version"], capture_output=True, text=True).stdout
    assert said.startswith("exclosure ")
    shutil.rmtree(copy)  # Homebrew deletes the download, so the command must work without it.
    assert subprocess.run([place / "bin" / "exclosure", "--version"], capture_output=True).returncode == 0


def test_sup_7_homebrew_refuses_a_package_that_changed_since_the_tests(copy):
    change_a_hash(copy)
    done, place = install_as_homebrew_does(copy)
    assert done.returncode != 0 and "Hash mismatch" in done.stderr
    assert not (place / "bin" / "exclosure").exists()


def test_sup_8_the_packages_are_not_where_agents_can_write(copy, home, tmp_path):
    programs = only(tmp_path / "programs", "git")
    stand_in(programs, 'echo "$UV_PROJECT_ENVIRONMENT"; exit 1', "uv")
    done = install(copy, programs)
    assert done.returncode == 1 and "SUP-2" in done.stderr
    assert Path(done.stdout.strip()).is_relative_to(home) and not list(home.glob(".exclosure-install*"))


@pytest.mark.parametrize("homebrew", [True, False])
def test_without_uv_it_names_the_commands_that_install_what_is_missing(copy, tmp_path, homebrew):
    programs = only(tmp_path / "programs", "git")
    if homebrew:
        stand_in(programs, "exit 1", "brew")
    done = install(copy, programs)
    assert done.returncode == 1 and "Nothing was installed" in done.stderr
    readme = (REPOSITORY / "README.md").read_text()
    expected = ["brew install uv nono"] if homebrew else [
        "curl -LsSf https://astral.sh/uv/install.sh | sh", "curl -fsSL https://nono.sh/install.sh | sh"
    ]  # fmt: skip
    assert all(f"  {command}\n" in done.stderr for command in expected)
    assert homebrew or all(command in readme for command in expected)


def test_someone_who_only_checks_projects_can_install_it_without_nono(copy, home, tmp_path):
    done = install(copy, only(tmp_path / "programs", "git", "uv"))
    assert done.returncode == 0, done.stderr
    assert installed(copy) and "Still needed: nono" in done.stdout


@pytest.mark.skipif(shutil.which("nono") is None, reason="nono is not installed")
def test_it_starts_the_setup_only_the_first_time_and_only_in_a_terminal(copy, home):
    after_an_update = install(copy).stdout
    assert "What to do after an update" in after_an_update and "exclosure setup" not in after_an_update
    (home / ".config" / "exclosure" / "config.toml").unlink()
    assert install(copy).stdout.endswith("Next step: exclosure setup\n")

    process, terminal = pty.fork()
    if process == 0:
        os.execve(copy / "install.sh", ["install.sh"], settings(copy))
    shown = b""
    while b"Your name, as the signer" not in shown:
        shown += os.read(terminal, 65536)  # Fails when the program ends without asking.
    os.kill(process, signal.SIGKILL)
    os.close(terminal)
    os.waitpid(process, 0)
    assert b"Now Exclosure sets up this computer" in shown


def test_sup_3_most_commands_run_no_code_from_other_packages(project):
    """Those that sign or check something are the ones to protect. -S hides every package from Python."""
    settings = {"PYTHONPATH": str(REPOSITORY / "src")}
    for command in (["verify"], ["show"], ["data", "list"], ["approve", "--help"], ["--version"]):
        done = subprocess.run(
            [sys.executable, "-S", "-m", "exclosure.cli", *command],
            cwd=project.root, env=os.environ | settings, capture_output=True, text=True,
        )  # fmt: skip
        assert "ModuleNotFoundError" not in done.stderr, done.stderr
        assert done.stdout, command
