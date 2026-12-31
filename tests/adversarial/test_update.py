"""Offer 'exclosure update' releases that someone else made, renamed, or changed."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import make_key

from exclosure.adapters.git import remote_tag_names
from exclosure.core.errors import ExclosureError
from exclosure.workflows import update

_INSTALLER = '#!/bin/sh\npwd >"$HOME/started"\ncd "$(dirname "$0")" && pwd >"$HOME/installed"\nexit 7\n'


class Releases:
    """The public repository, the key that signs its releases, and a key that nobody knows."""

    def __init__(self, folder: Path, keys: Path) -> None:
        self.folder, self.known = folder, keys
        self.key, self.stranger = make_key(folder.parent / "ours"), make_key(folder.parent / "theirs")
        subprocess.run(["git", "init", "-q", "-b", "main", folder], check=True)
        (folder / "install.sh").write_text(_INSTALLER)
        (folder / "install.sh").chmod(0o755)
        self.git("add", "--all")
        self.git("commit", "-q", "-m", "Release")
        keys.mkdir()
        self.trust(self.key)

    def trust(self, key: Path) -> None:
        (self.known / f"{key.name}.pub").write_text(key.with_name(f"{key.name}.pub").read_text())

    def git(self, *command: str) -> str:
        return subprocess.run(
            ["git", "-C", self.folder, *command], check=True, capture_output=True, text=True
        ).stdout.strip()

    def sign(self, name: str, key: Path) -> None:
        self.git("-c", "gpg.format=ssh", "tag", "--local-user", str(key), "-m", "Release", name)


@pytest.fixture
def releases(home, tmp_path, monkeypatch):
    monkeypatch.setattr(update, "ADDRESS", str(tmp_path / "public"))
    monkeypatch.setattr(update, "RELEASE_KEYS", tmp_path / "keys")
    monkeypatch.setattr(update, "__version__", "0.2.0")
    return Releases(tmp_path / "public", tmp_path / "keys")


def refused(home, name):
    with pytest.raises(ExclosureError) as problem:
        update.install_release(name)
    return problem.value.requirement == "SUP-4" and not (home / "installed").exists()


def test_a_signed_release_is_installed(home, releases, capfd):
    releases.sign("v0.3.0", releases.key)
    assert update.newer_release() == "v0.3.0"
    assert update.install_release("v0.3.0") == 7  # The installer's own exit code.
    assert "Updating from 0.2.0" in capfd.readouterr().out


@pytest.mark.parametrize("kind", ["another key", "no signature", "no tag of its own", "an older release"])
def test_sup_4_a_release_without_the_right_signature_is_refused(home, releases, kind):
    if kind == "another key":
        # The download can name the stranger's key, but only the installed version's keys count.
        releases.git("rm", "-q", "--ignore-unmatch", "src")
        (releases.folder / "src/exclosure/release_keys").mkdir(parents=True)
        public = releases.stranger.with_name("theirs.pub").read_text()
        (releases.folder / "src/exclosure/release_keys/theirs.pub").write_text(public)
        releases.git("add", "--all")
        releases.git("commit", "-q", "-m", "Trust me")
        releases.sign("v0.3.0", releases.stranger)
    elif kind == "no signature":
        releases.git("tag", "-a", "-m", "Release", "v0.3.0")
    elif kind == "no tag of its own":
        releases.git("tag", "v0.3.0")
    else:  # Someone who controls the repository gives an old release, with a known flaw, a new number.
        releases.sign("v0.1.0", releases.key)
        releases.git("update-ref", "refs/tags/v0.3.0", releases.git("rev-parse", "v0.1.0"))
    assert update.newer_release() == "v0.3.0"
    assert refused(home, "v0.3.0")


def test_sup_4_a_changed_commit_under_a_real_signature_is_refused(home, releases):
    releases.sign("v0.3.0", releases.key)
    signed = releases.git("cat-file", "tag", "v0.3.0")
    before = releases.git("rev-parse", "HEAD")
    releases.git("commit", "-q", "--allow-empty", "-m", "Harmful")
    forged = subprocess.run(
        ["git", "-C", releases.folder, "hash-object", "-t", "tag", "-w", "--stdin"],
        input=signed.replace(before, releases.git("rev-parse", "HEAD")) + "\n",
        check=True, capture_output=True, text=True,
    ).stdout.strip()  # fmt: skip
    releases.git("update-ref", "refs/tags/v0.3.0", forged)
    assert refused(home, "v0.3.0")


def test_sup_4_without_a_known_key_nothing_is_installed(home, releases):
    releases.sign("v0.3.0", releases.key)
    (releases.known / "ours.pub").unlink()
    assert refused(home, "v0.3.0")
    releases.trust(releases.stranger)
    assert refused(home, "v0.3.0")
    releases.trust(releases.key)  # Two keys: an old one, and the one that takes over.
    assert update.install_release("v0.3.0") == 7


@pytest.mark.parametrize(
    ("installed", "offered", "expected"),
    [
        ("0.2.0", ["v0.1.9", "v0.2.0"], None),
        ("0.2.0", ["v0.10.0", "v0.9.0"], "v0.10.0"),  # Compared as text, 9 would seem newer.
        ("0.2.0", ["v0.3.0rc1", "v0.3", "approved/0001", "v0.3.0-x", "0.3.0", "v0.3.0/x"], None),
        ("0.3.0rc1", ["v0.2.0"], None),
        ("0.3.0rc1", ["v0.3.0"], "v0.3.0"),
        ("0.2.0", [], None),
    ],
)
def test_sup_5_only_a_newer_release_counts(releases, monkeypatch, installed, offered, expected):
    monkeypatch.setattr(update, "__version__", installed)
    for name in offered:
        releases.git("update-ref", f"refs/tags/{name}", "HEAD")
    assert update.newer_release() == expected


def test_sup_8_the_download_is_not_where_agents_can_write(home, releases):
    releases.sign("v0.3.0", releases.key)
    update.install_release("v0.3.0")
    folder = Path((home / "installed").read_text().strip())
    assert folder.is_relative_to(home / ".config" / "exclosure") and not folder.exists()


def test_a_projects_git_settings_cannot_redirect_an_update(releases, tmp_path, monkeypatch):
    releases.git("tag", "v0.3.0")
    project = tmp_path / "project"
    subprocess.run(["git", "init", "-q", project], check=True)
    other = ["git", "-C", project, "config", f"url.{tmp_path}/other.insteadOf", str(releases.folder)]
    subprocess.run(other, check=True)
    monkeypatch.chdir(project)
    assert remote_tag_names(update.ADDRESS) == ["v0.3.0"]


def test_homebrew_updates_its_own_copy(releases, monkeypatch):
    releases.git("tag", "v0.3.0")
    monkeypatch.setattr(sys, "prefix", "/opt/homebrew/Cellar/exclosure/0.2.0/libexec")
    with pytest.raises(ExclosureError, match="brew upgrade"):
        update.newer_release()


def test_agt_1_an_agent_cannot_update_exclosure():
    done = subprocess.run(
        [sys.executable, "-m", "exclosure.cli", "update"],
        env=os.environ | {"EXCLOSURE_SESSION": "x"}, capture_output=True, text=True,
    )  # fmt: skip
    assert done.returncode == 1 and "AGT-1" in done.stderr
