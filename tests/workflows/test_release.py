"""Publish releases to a folder that stands in for GitHub, with stand-ins for the programs they need."""

import os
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
    *ruff*) [ ! -f mistake ] ;;
    *bandit*) [ ! -f unsafe ] ;;
esac
"""
_GH = """#!/bin/sh
case "$1" in
    auth) [ ! -f "$HOME/../signed-out" ] ;;
    release)
        echo "$*" >"$HOME/../page.txt"
        while [ "$1" != --notes-file ]; do shift; done
        cat "$2" >>"$HOME/../page.txt" ;;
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
    """Someone's copy of the code, and the public repository that it publishes to."""

    def __init__(self, folder: Path) -> None:
        self.folder, self.public, self.programs = folder / "work", folder / "public.git", folder / "programs"
        self.programs.mkdir()
        (folder / "home").mkdir()
        for name, text in (("uv", _UV), ("quarto", _QUARTO), ("gh", _GH)):
            (self.programs / name).write_text(text)
            (self.programs / name).chmod(0o755)
        self.environment = {
            "PATH": f"{self.programs}:{os.environ['PATH']}", "HOME": str(folder / "home"),
            "GIT_CONFIG_GLOBAL": str(folder / "gitconfig"), "GIT_CONFIG_SYSTEM": os.devnull,
        }  # fmt: skip
        (folder / "gitconfig").write_text("[user]\n\temail = owner@private.example\n")
        self.page = folder / "page.txt"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", self.public], check=True)
        subprocess.run(["git", "init", "-q", "-b", "next", self.folder], check=True)
        for name, value in (
            ("user.name", "Owner"), ("user.email", "owner@public.example"),
            ("release.email", "owner@public.example"),
        ):  # fmt: skip
            self.git("config", name, value)
        self.git("remote", "add", "origin", "https://owner@forge.private.example:3000/owner/code.git")
        self.git("remote", "add", "github", str(self.public))
        for name in ("release.sh", "check.sh", "test.sh"):
            shutil.copy(REPOSITORY / name, self.folder)
        self.save("CHANGELOG.md", "# Release notes\n\n## 0.2.0 (January 15, 2027)\n\n- Second.\n\n## 0.1.0\n\n- First.\n")
        self.save("docs/index.html", "First page\n")
        self.save("tests/test_code.py", "The stand-in for uv does not read this.\n")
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
        self.git("commit", "-q", "-m", f"Change {name}")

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


def test_a_release_moves_main_forward_and_replaces_the_website(release):
    assert "Published version 0.1.0" in release.publish("0.1.0").stdout
    release.save("notes.txt", "More\n")
    release.save("VERSION", "0.2.0\n")
    said = release.publish("0.2.0").stdout
    assert "notes.txt" in said and "- Second." in said and "- First." not in said
    head = release.git("rev-parse", "HEAD")
    for name in ("main", "next", "v0.2.0"):
        assert release.git("rev-parse", name, folder=release.public) == head
    shown = release.git("log", "--format=%an <%ae> %cn <%ce> %s", "gh-pages", folder=release.public)
    owner = "Owner <owner@public.example>"
    assert shown.split("\n") == [f"{owner} {owner} Release 0.2.0", f"{owner} {owner} Release 0.1.0"]
    assert release.git("tag", folder=release.public).split() == ["v0.1.0", "v0.2.0"]
    website = release.git("ls-tree", "-r", "--name-only", "gh-pages", folder=release.public).split()
    assert website == [".nojekyll", "_part/x", "index.html"]
    page = release.page.read_text()
    assert "release create v0.2.0" in page and "--prerelease=false" in page
    assert "- Second." in page and "- First." not in page
    assert release.git("status", "--porcelain") == "" and release.git("tag") == ""
    assert not list(Path(release.environment["HOME"]).iterdir())  # The clean copies are gone.


def test_an_early_version_leaves_main_and_the_website_alone(release):
    release.publish("0.1.0")
    before = [release.git("rev-parse", name, folder=release.public) for name in ("main", "gh-pages")]
    release.save("VERSION", "0.2.0rc1\n")
    said = release.publish("0.2.0rc1").stdout
    assert "try it early" in said and "Published version 0.2.0rc1" in said
    assert before == [release.git("rev-parse", name, folder=release.public) for name in ("main", "gh-pages")]
    for name in ("next", "v0.2.0rc1"):
        assert release.git("rev-parse", name, folder=release.public) == release.git("rev-parse", "HEAD")
    page = release.page.read_text()
    assert "--prerelease=true" in page and "- Second." in page


@pytest.mark.parametrize("answer", ["", "no", "y", "YES please"])
def test_only_yes_publishes(release, answer):
    said = release.publish("0.1.0", answer)
    assert said.returncode == 0 and "Nothing was published." in said.stdout and release.branches() == ""


PRIVATE = ["forge.private.example", "owner@private.example", "HOME"]


@pytest.mark.parametrize("private", PRIVATE)
@pytest.mark.parametrize("name", ["code.py", "docs/page.html"])
def test_private_details_stop_a_release(release, private, name):
    private = private.replace("HOME", release.environment["HOME"])
    release.save(name, f"See {private}/x\n")
    said = release.publish("0.1.0")
    assert (
        said.returncode == 1 and private in said.stderr and name in said.stderr and release.branches() == ""
    )


@pytest.mark.parametrize("private", PRIVATE)
@pytest.mark.parametrize("place", ["an earlier commit", "a message", "an address"])
def test_private_details_in_a_commit_stop_a_push_and_a_release(release, private, place):
    """A later commit takes the detail out of the files, but the earlier one would still be public."""
    private = private.replace("HOME", release.environment["HOME"])
    release.git("config", "core.hooksPath", str(REPOSITORY / "hooks"))
    if place == "an earlier commit":
        release.save("code.py", f"See {private}/x\n")
    elif place == "a message":
        release.git("commit", "-q", "--allow-empty", "-m", f"Copy from {private}")
    else:
        release.git("-c", f"user.email={private}", "commit", "-q", "--allow-empty", "-m", "Change")
    commit = release.git("rev-parse", "HEAD")
    release.save("code.py", "Clean\n")
    said = release.publish("0.1.0")
    assert said.returncode == 1 and commit in said.stderr and release.branches() == ""
    with pytest.raises(subprocess.CalledProcessError) as problem:
        release.git("push", "-q", "github", "next")
    assert commit in problem.value.stderr and release.branches() == ""


def test_a_push_of_another_branch_is_checked_too(release):
    release.git("config", "core.hooksPath", str(REPOSITORY / "hooks"))
    release.git("switch", "-q", "-c", "old")
    release.git("commit", "-q", "--allow-empty", "-m", "Copy from forge.private.example")
    release.git("switch", "-q", "next")
    for command in (("github", "old"), ("github", "old:next"), ("--all", "github")):
        with pytest.raises(subprocess.CalledProcessError) as problem:
            release.git("push", "-q", *command)
        assert "looks private" in problem.value.stderr and release.branches() == ""


def test_a_push_without_private_details_works(release, tmp_path):
    release.git("config", "core.hooksPath", str(REPOSITORY / "hooks"))
    release.git("push", "-q", "github", "next", "next:idea")
    assert release.branches().split() == ["idea", "next"]
    release.git("push", "-q", "github", "--delete", "idea")
    assert release.branches() == "next"
    # The private repository may have private details.
    release.git("init", "-q", "--bare", str(tmp_path / "private.git"))
    release.git("remote", "add", "private", str(tmp_path / "private.git"))
    release.git("commit", "-q", "--allow-empty", "-m", "Copy from forge.private.example")
    release.git("push", "-q", "private", "next")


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
    for name, message in (("mistake", "Ruff found"), ("unsafe", "Bandit found")):
        release.save(name, "x")
        assert message in refused("0.1.0")
        release.git("rm", "-q", name)
        release.git("commit", "-qm", "Fix it")
    release.git("switch", "-q", "-c", "idea")
    assert "next branch" in refused("0.1.0")
    release.git("switch", "-q", "next")
    signed_out = release.page.with_name("signed-out")
    signed_out.touch()
    assert "not signed in" in refused("0.1.0")
    signed_out.unlink()
    release.git("config", "--unset", "release.email")
    assert "Which email address" in refused("0.1.0")
    release.git("config", "release.email", "owner@public.example")
    assert release.branches() == ""
    assert release.publish("0.1.0").returncode == 0
    assert "already published" in refused("0.1.0")
    release.save("VERSION", "0.3.0\n")
    assert "does not say what is new in 0.3.0" in refused("0.3.0")


def test_a_release_uses_the_copy_of_quarto_that_the_user_names(release, tmp_path):
    other = (release.programs / "quarto").rename(tmp_path / "another-quarto")
    (release.programs / "quarto").write_text("#!/bin/sh\nexit 1\n")
    (release.programs / "quarto").chmod(0o755)
    assert "could not be built" in release.publish("0.1.0").stderr
    release.git("config", "release.quarto", str(other))
    assert "Published version 0.1.0" in release.publish("0.1.0").stdout


@pytest.mark.parametrize("branch", ["main", "next"])
def test_a_release_never_drops_a_change_made_on_github(release, tmp_path, branch):
    release.publish("0.1.0")
    theirs = tmp_path / "theirs"
    release.git("clone", "-q", "-b", branch, str(release.public), str(theirs))
    (theirs / "fix.txt").write_text("x")
    release.git("add", "--all", folder=theirs)
    person = ("-c", "user.name=Someone", "-c", "user.email=someone@public.example")
    release.git(*person, "commit", "-qm", "Fix\x1b[8m a mistake", folder=theirs)
    release.git("push", "-q", "origin", branch, folder=theirs)
    release.save("VERSION", "0.2.0\n")
    said = release.publish("0.2.0")
    assert said.returncode == 1 and f"git pull github {branch}" in said.stderr
    release.git("pull", "-q", "--no-rebase", "--no-edit", "github", branch)
    said = release.publish("0.2.0").stdout
    assert "Published version 0.2.0" in said and "\x1b" not in said
    shown = release.git("log", "--format=%an <%ae>: %f", "main", folder=release.public)
    assert "Someone <someone@public.example>: Fix-8m-a-mistake" in shown  # They keep the credit.


def test_a_release_holds_only_what_was_tested(release):
    """Someone may commit more while the tests run."""
    tested = release.git("rev-parse", "HEAD")
    program = release.programs / "quarto"
    program.write_text(_QUARTO + f"(cd '{release.folder}' && git commit -q --allow-empty -m Late)\n")
    assert "Published version 0.1.0" in release.publish("0.1.0").stdout
    assert release.git("rev-parse", "HEAD") != tested
    assert release.git("rev-parse", "main", folder=release.public) == tested


def test_the_website_has_one_address():
    address = (REPOSITORY / "docs" / "CNAME").read_text().strip()
    settings = (REPOSITORY / "docs" / "_quarto.yml").read_text()
    assert f"site-url: https://{address}\n" in settings and '"CNAME"' in settings
