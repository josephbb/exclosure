"""Check which packages come with Exclosure, because each one could contain someone else's harmful code."""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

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


def install(copy):
    """Run install.sh, and have uv put everything in a temporary folder."""
    tools, programs = copy.parent / "tools", copy.parent / "bin"
    # With its folder in PATH, install.sh has no reason to change the startup file of the user's shell.
    path = f"{programs}{os.pathsep}{os.environ['PATH']}"
    settings = {"UV_TOOL_DIR": str(tools), "UV_TOOL_BIN_DIR": str(programs), "PATH": path}
    return subprocess.run([copy / "install.sh"], env=os.environ | settings, capture_output=True, text=True)


def installed(copy):
    """Return the name and version of each installed package."""
    folders = (copy.parent / "tools").glob("exclosure/lib/python*/site-packages/*.dist-info")
    return {tuple(folder.stem.replace("_", "-").rsplit("-", 1)) for folder in folders}


def test_sup_1_only_the_tested_versions_are_installed(copy):
    """The newest ones may have changed since the tests, for better or worse."""
    older = {("packaging", "25.0"), ("pathspec", "0.12.1")}
    choices = [part for name, version in older for part in ("--upgrade-package", f"{name}=={version}")]
    subprocess.run(["uv", "lock", "--quiet", *choices], cwd=copy, check=True)
    export = ["uv", "export", "--quiet", "--frozen", "--no-dev", "--no-hashes", "--no-emit-project"]
    listed = subprocess.run(export, cwd=copy, check=True, capture_output=True, text=True).stdout
    tested = set(re.findall(r"^([a-z0-9-]+)==([^\s;]+)", listed, re.MULTILINE))

    done = install(copy)
    assert done.returncode == 0, done.stderr
    assert older < tested
    assert {package for package in installed(copy) if package[0] != "exclosure"} == tested


def test_sup_2_a_package_that_changed_since_the_tests_is_refused(copy):
    lock = copy / "uv.lock"
    before, name, after = lock.read_text().partition('name = "funcy"\nversion')
    changed, end, rest = after.partition("[[package]]")
    lock.write_text(before + name + re.sub(r"sha256:.{4}", "sha256:0000", changed) + end + rest)

    done = install(copy)
    assert done.returncode == 1
    assert "Hash mismatch" in done.stderr
    assert "SUP-2" in done.stderr
    assert not installed(copy)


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
