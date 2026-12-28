"""Publish releases to a folder that stands in for GitHub, with stand-ins for uv and Quarto."""

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPOSITORY = Path(__file__).parents[2]

# The stand-ins do what release.sh needs from each program, and nothing else.
_UV = """#!/bin/sh
case "$*" in
    "version --short") cat VERSION ;;
    *"exclosure --version") echo "exclosure $(cat VERSION)" ;;
    *pytest*) [ ! -f broken ] ;;
esac
"""
_QUARTO = """#!/bin/sh
[ ! -f broken-website ] || { echo "Unknown option"; exit 1; }
mkdir -p docs/_site/_part
cp docs/* docs/_site 2>/dev/null
echo x > docs/_site/_part/x
[ ! -f names-this-computer ] || pwd > docs/_site/built.html
"""


class Release:
    """A private repository, and the public one that it publishes to."""

    def __init__(self, folder: Path) -> None:
        self.folder, self.public, self.programs = folder / "work", folder / "public.git", folder / "programs"
        self.programs.mkdir()
        (folder / "home").mkdir()
        for name, text in (("uv", _UV), ("quarto", _QUARTO)):
            (self.programs / name).write_text(text)
            (self.programs / name).chmod(0o755)
        self.environment = {
            "PATH": f"{self.programs}:{os.environ['PATH']}", "HOME": str(folder / "home"),
            "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
        }  # fmt: skip
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", self.public], check=True)
        subprocess.run(["git", "init", "-q", "-b", "main", self.folder], check=True)
        for name, value in (
            ("user.name", "Owner"), ("user.email", "owner@private.example"),
            ("release.email", "owner@public.example"),
        ):  # fmt: skip
            self.git("config", name, value)
        self.git("remote", "add", "origin", "https://owner@forge.private.example:3000/owner/code.git")
        self.git("remote", "add", "github", str(self.public))
        shutil.copy(REPOSITORY / "release.sh", self.folder)
        self.save("docs/index.html", "First page\n")
        self.save("VERSION", "0.1.0\n")

    def git(self, *command: str, folder: Path | None = None) -> str:
        return subprocess.run(
            ["git", "-C", folder or self.folder, *command],
            env=self.environment, check=True, capture_output=True, text=True,
        ).stdout.strip()  # fmt: skip

    def save(self, name: str, text: str) -> None:
        path = self.folder / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(text)
        self.git("add", "--all")
        self.git("commit", "-q", "-m", f"Private note about {name}")

    def publish(self, version: str, answer: str = "yes") -> subprocess.CompletedProcess:
        command = [self.folder / "release.sh", version]
        return subprocess.run(
            command, input=f"{answer}\n", env=self.environment, capture_output=True, text=True
        )

    def branches(self) -> str:
        return self.git("for-each-ref", "--format=%(refname:short)", folder=self.public)


@pytest.fixture
def release(tmp_path) -> Release:
    return Release(tmp_path)


def test_each_release_is_one_commit_that_follows_the_last(release):
    assert "Published version 0.1.0" in release.publish("0.1.0").stdout
    release.save("notes.txt", "More\n")
    release.save("VERSION", "0.2.0\n")
    said = release.publish("0.2.0").stdout
    assert "notes.txt" in said and "made on GitHub" not in said
    for branch in ("main", "gh-pages"):
        shown = release.git("log", "--format=%an <%ae> %cn <%ce> %B", branch, folder=release.public)
        owner = "Owner <owner@public.example>"
        assert shown.split("\n") == [f"{owner} {owner} Release 0.2.0", "", f"{owner} {owner} Release 0.1.0"]
    # The files are the same, and nothing else came with them.
    assert release.git("rev-parse", "main^{tree}", folder=release.public) == release.git(
        "rev-parse", "HEAD^{tree}"
    )
    everything = release.git("cat-file", "--batch-all-objects", "--batch-check", folder=release.public)
    assert len(re.findall(" commit ", everything)) == 4
    assert release.git("tag", folder=release.public).split() == ["v0.1.0", "v0.2.0"]
    website = release.git("ls-tree", "-r", "--name-only", "gh-pages", folder=release.public).split()
    assert website == [".nojekyll", "_part/x", "index.html"]
    assert release.git("status", "--porcelain") == "" and release.git("tag") == ""
    assert not list(Path(release.environment["HOME"]).iterdir())  # The clean copies are gone.


@pytest.mark.parametrize("answer", ["", "no", "y", "YES please"])
def test_only_yes_publishes(release, answer):
    said = release.publish("0.1.0", answer)
    assert said.returncode == 0 and "Nothing was published." in said.stdout and release.branches() == ""


@pytest.mark.parametrize("private", ["forge.private.example", "owner@private.example", "HOME"])
@pytest.mark.parametrize("name", ["code.py", "docs/page.html"])
def test_private_details_stop_a_release(release, private, name):
    private = private.replace("HOME", release.environment["HOME"])
    release.save(name, f"See {private}/x\n")
    said = release.publish("0.1.0")
    assert (
        said.returncode == 1 and private in said.stderr and name in said.stderr and release.branches() == ""
    )


def test_private_details_that_only_the_website_has_stop_a_release(release):
    release.save("names-this-computer", "x\n")
    said = release.publish("0.1.0")
    assert said.returncode == 1 and "./built.html" in said.stderr and release.branches() == ""


def test_a_release_that_is_not_ready_stops(release):
    def refused(version: str) -> str:
        said = release.publish(version)
        assert said.returncode == 1 and "Next step:" in said.stderr
        return said.stderr

    assert "Which version" in refused("")
    assert "it is 0.1.0, not 0.2.0" in refused("0.2.0")
    (release.folder / "draft.txt").write_text("x")
    assert "not committed" in refused("0.1.0")
    release.save("broken", "x")
    assert "tests failed" in refused("0.1.0")
    release.save("broken-website", "x")
    said = refused("0.1.0")
    assert "Unknown option" in said and "could not be built" in said
    release.git("rm", "-q", "broken", "broken-website")
    release.git("commit", "-qm", "Fix it")
    release.git("switch", "-q", "-c", "idea")
    assert "main branch" in refused("0.1.0")
    release.git("switch", "-q", "main")
    release.git("config", "--unset", "release.email")
    assert "Which email address" in refused("0.1.0")
    release.git("config", "release.email", "owner@public.example")
    assert release.branches() == ""
    assert release.publish("0.1.0").returncode == 0
    assert "already published" in refused("0.1.0")


def test_a_release_uses_the_copy_of_quarto_that_the_user_names(release, tmp_path):
    other = (release.programs / "quarto").rename(tmp_path / "another-quarto")
    (release.programs / "quarto").write_text("#!/bin/sh\nexit 1\n")
    (release.programs / "quarto").chmod(0o755)
    assert "could not be built" in release.publish("0.1.0").stderr
    release.git("config", "release.quarto", str(other))
    assert "Published version 0.1.0" in release.publish("0.1.0").stdout


def test_a_release_lists_the_changes_made_on_github(release, tmp_path):
    release.publish("0.1.0")
    theirs = tmp_path / "theirs"
    release.git("clone", "-q", str(release.public), str(theirs))
    (theirs / "fix.txt").write_text("x")
    release.git("add", "--all", folder=theirs)
    person = ("-c", "user.name=Someone", "-c", "user.email=someone@public.example")
    release.git(*person, "commit", "-qm", "Fix\x1b[8m a mistake", folder=theirs)
    release.git("push", "-q", "origin", "main", folder=theirs)
    release.save("VERSION", "0.2.0\n")
    said = release.publish("0.2.0", "no").stdout
    assert "made on GitHub" in said and "Someone: Fix[8m a mistake" in said and "\x1b" not in said


def test_the_website_has_one_address():
    address = (REPOSITORY / "docs" / "CNAME").read_text().strip()
    settings = (REPOSITORY / "docs" / "_quarto.yml").read_text()
    assert f"site-url: https://{address}\n" in settings and '"CNAME"' in settings
