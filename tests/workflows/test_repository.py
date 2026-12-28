"""Seal someone else's Git repository. These use repositories on this computer."""

import json
import subprocess
import sys

import pytest

from exclosure.core.errors import ExclosureError
from exclosure.core.manifest import manifest_paths, sealed_files
from exclosure.verify.checks import check_project, failures
from exclosure.workflows.repository import fetch_repository, is_address


def git(folder, *arguments):
    identity = ["-c", "user.name=T", "-c", "user.email=t@example.org"]
    done = subprocess.run(
        ["git", *identity, *arguments], cwd=folder, check=True, capture_output=True, text=True
    )
    return done.stdout.strip()


@pytest.fixture
def theirs(home):
    """Return a repository with two versions of one script. The first is tagged v1.0."""
    folder = home / "paper-code"
    (folder / "code").mkdir(parents=True)
    git(folder, "init", "--quiet", "--initial-branch=main")
    (folder / "code" / "clean.R").write_text("x <- 1\n")
    (folder / "cats.csv").write_text("id,days\n1,10\n")
    git(folder, "add", ".")
    git(folder, "commit", "--quiet", "--message=one")
    git(folder, "tag", "v1.0")
    (folder / "code" / "clean.R").write_text("x <- 2\n")
    git(folder, "commit", "--quiet", "--all", "--message=two")
    return folder


def data_add(project, *arguments):
    """Run the command as a person would, and return what it prints."""
    terms = ["--received", "2026-01-02", "--license", "unknown"]
    command = [sys.executable, "-m", "exclosure.cli", "data", "add", *arguments, *terms]
    return subprocess.run(command, cwd=project.root, capture_output=True, text=True)


def commit_all(folder):
    git(folder, "add", "--all")
    git(folder, "commit", "--quiet", "--message=more")


@pytest.mark.parametrize("version", ["v1.0", "main", "commit", None])
def test_raw_10_the_manifest_names_the_address_and_commit(project, theirs, version):
    commit = git(theirs, "rev-parse", "v1.0" if version in ("v1.0", "commit") else "main")
    address = f"file://{theirs}"
    chosen = {"commit": ["--version", commit], None: []}.get(version, ["--version", version])
    done = data_add(project, address, *chosen)
    assert done.returncode == 0, done.stderr
    entries = [entry for entry in sealed_files(project) if "paper-code" in entry["path"]]
    assert {entry["path"] for entry in entries} == {
        "data/raw/paper-code/cats.csv", "data/raw/paper-code/code/clean.R"
    }  # fmt: skip
    assert all(entry["repository"] == {"address": address, "commit": commit} for entry in entries)
    assert all(entry["source"] == address for entry in entries)
    script = (project.raw / "paper-code" / "code" / "clean.R").read_text()
    assert script == ("x <- 1\n" if version in ("v1.0", "commit") else "x <- 2\n")
    assert failures(check_project(project)) == []
    assert json.loads(manifest_paths(project)[-1].read_bytes())


def test_raw_11_links_are_copied_or_left_out_and_never_sealed(project, theirs, home):
    (home / "secret.txt").write_text("private")
    for name, target in {
        "good.csv": "cats.csv", "outside.csv": home / "secret.txt", "folder": "code", "broken.csv": "nothing",
        "up.csv": "../secret.txt", "chain.csv": "good.csv", "loop.csv": "loop.csv",
    }.items():  # fmt: skip
        (theirs / name).symlink_to(target)
    commit_all(theirs)
    done = data_add(project, f"file://{theirs}")
    assert done.returncode == 0, done.stderr
    sealed = project.raw / "paper-code"
    assert not [path for path in sealed.rglob("*") if path.is_symlink()]
    assert (sealed / "good.csv").read_text() == (sealed / "chain.csv").read_text() == "id,days\n1,10\n"
    assert {path.name for path in sealed.iterdir()} == {"code", "cats.csv", "good.csv", "chain.csv"}
    for name in ("good.csv", "outside.csv", "folder", "broken.csv", "up.csv", "chain.csv", "loop.csv"):
        assert f"Note: {name} " in done.stdout
    assert "private" not in "".join(path.read_text() for path in sealed.rglob("*.csv"))


def test_nothing_is_missing_without_a_note(project, theirs):
    # Authors can ask Git to leave files out of an export, or to change their line endings.
    (theirs / ".gitattributes").write_text("cats.csv export-ignore\n")
    (theirs / "large.rds").write_text("version https://git-lfs.github.com/spec/v1\noid sha256:0\n")
    git(theirs, "add", "--all")
    commit = git(theirs, "rev-parse", "HEAD")
    git(theirs, "update-index", "--add", "--cacheinfo", f"160000,{commit},other")
    git(theirs, "commit", "--quiet", "--message=more")
    done = data_add(project, f"file://{theirs}")
    assert (project.raw / "paper-code" / "cats.csv").exists()
    assert "large.rds is only a placeholder" in done.stdout
    assert "other is a separate repository" in done.stdout


def test_the_authors_and_the_users_programs_do_not_run(theirs, home, monkeypatch):
    # The user's own hooks would run on a stranger's files.
    hooks = home / "hooks"
    hooks.mkdir()
    (hooks / "post-checkout").write_text(f"#!/bin/sh\ntouch '{home}/ran'\n")
    (hooks / "post-checkout").chmod(0o755)
    (home / ".gitconfig").write_text(f'[core]\n\thooksPath = "{hooks}"\n')
    with fetch_repository(f"file://{theirs}", None) as repository:
        assert (repository.folder / "cats.csv").exists()
    assert not (home / "ran").exists()


@pytest.mark.parametrize(
    ("address", "version"),
    [
        ("file://HERE", "--upload-pack=touch HOME/ran"),
        ("file://HERE", "main:refs/heads/x"),
        ("ext::sh -c 'touch HOME/ran'", None),
        ("--upload-pack=touch HOME/ran", None),
        ("file://HERE", "no-such-version"),
        ("file://HERE/nothing", None),
    ],
)
def test_an_address_or_version_cannot_give_git_instructions(theirs, home, address, version):
    address = address.replace("HERE", str(theirs)).replace("HOME", str(home))
    version = version and version.replace("HOME", str(home))
    with pytest.raises(ExclosureError), fetch_repository(address, version):
        pass
    assert not (home / "ran").exists()


def test_an_ordinary_path_is_not_an_address(project, home):
    for name in ("cats.csv", "/tmp/x", "./a:b", "C:/data", "data/raw"):
        assert not is_address(name)
    for name in ("https://example.org/x", "git@example.org:x/y.git", "ssh://git@example.org/x"):
        assert is_address(name)
    refused = data_add(project, str(home / "cats.csv"), "--version", "v1")
    assert refused.returncode == 1 and "--version needs one Git repository" in refused.stderr


def test_a_cloned_folder_is_sealed_without_its_history(project, theirs):
    done = data_add(project, str(theirs), "--source", "x")
    assert "Not sealed: the Git history" in done.stdout
    assert not (project.raw / "paper-code" / ".git").exists()
    assert failures(check_project(project)) == []


def test_text_from_the_repository_cannot_control_the_terminal(project, theirs):
    (theirs / "a\033[2Jb.csv").symlink_to("cats.csv")
    commit_all(theirs)
    done = data_add(project, f"file://{theirs}")
    assert "\033" not in done.stdout and "\\x1b[2Jb.csv" in done.stdout
