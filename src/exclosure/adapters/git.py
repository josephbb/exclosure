"""Read a project's history, and share templates. Only this file knows Git's commands."""

import subprocess
import tarfile
import tempfile
from collections.abc import Collection, Iterable
from pathlib import Path

from exclosure.core.errors import ExclosureError


def current_commit(root: Path) -> str | None:
    """Return the ID of the current commit, or None if there is none."""
    result = _git(root, "rev-parse", "--verify", "--quiet", "HEAD")
    return result.stdout.decode().strip() or None


def changed_files(root: Path, paths: Iterable[str], since: str = "HEAD") -> list[str]:
    """Return the files that differ from a commit, including those that Git does not track."""
    paths = [f":(literal){path}" for path in paths]
    changed = _require(root, "diff", "--name-only", "--relative", "-z", since, "--", *paths)
    new = _require(root, "ls-files", "--others", "--exclude-standard", "-z", "--", *paths)
    return sorted(name for name in (changed + new).decode().split("\0") if name)


def copy_commit(root: Path, commit: str, destination: Path, without: Collection[str]) -> None:
    """Write a commit's files to a folder, leaving out some top-level folders."""
    with tempfile.TemporaryFile() as archive:
        archive.write(_require(root, "archive", "--format=tar", commit))
        archive.seek(0)
        with tarfile.open(fileobj=archive) as files:
            members = [file for file in files if file.name.split("/")[0] not in without]
            # The filter refuses files and links that would lead outside the folder.
            files.extractall(destination, members, filter="data")


def describe_edits(root: Path, path: str) -> str | None:
    """Return the changes to a file since the last commit, or None if no commit contains it."""
    if _git(root, "cat-file", "-e", f"HEAD:./{path}").returncode != 0:
        return None
    result = _git(root, "diff", "--no-color", "--no-ext-diff", "--no-textconv", "HEAD", "--", path)
    return result.stdout.decode(errors="replace").strip()


def tag_names(root: Path) -> list[str]:
    return _require(root, "tag", "--list").decode().split()


def read_tag(root: Path, name: str) -> bytes:
    """Return a tag's full contents, including its signature."""
    return _require(root, "cat-file", "tag", f"refs/tags/{name}")


def sign_tag(root: Path, name: str, commit: str, message: str, private_key: Path) -> None:
    """Add a signed tag. ssh-keygen asks for the passphrase if the key has one."""
    settings = ("gpg.format=ssh", "gpg.ssh.program=ssh-keygen")
    options = [part for setting in settings for part in ("-c", setting)]
    _require(root, *options, "tag", "--local-user", str(private_key), "--message", message, name, commit)


def describe_commits(root: Path, after: str | None, until: str, paths: Iterable[str]) -> str:
    """List the commits that changed some files, each with the files that it changed."""
    commits = f"{after}..{until}" if after else until
    style = "--format=%n  %h  %ad  %an: %s"
    log = _require(root, "log", "--date=short", "--stat=100", style, commits, "--", *paths)
    return log.decode(errors="replace").strip("\n")


def clone(address: str, destination: Path) -> Path:
    """Copy a repository's newest files."""
    _check_address(address)
    _require(destination.parent, "clone", "--quiet", "--depth=1", "--", address, str(destination))
    return destination


def fetch_version(address: str, version: str, destination: Path) -> str:
    """Copy the files of a tag, branch or full commit ID, and return the commit's ID."""
    _check_address(address)
    if version.startswith("-") or ":" in version:  # Git would treat these as instructions.
        raise ExclosureError(f"{version} is not a version.", "Give a tag, a branch, or a full commit ID.")
    destination.mkdir()
    _require(destination, "init", "--quiet")
    _require(destination, "remote", "add", "origin", address)
    _require(destination, "fetch", "--quiet", "--depth=1", "origin", version)
    # Keep each file as the authors stored it, and run no program of the user's.
    exact = ("-c", "core.autocrlf=false", "-c", "core.hooksPath=/dev/null")
    _require(destination, *exact, "checkout", "--quiet", "--detach", "FETCH_HEAD")
    return _require(destination, "rev-parse", "HEAD").decode().strip()


def submodules(root: Path) -> list[str]:
    """Return the places where a repository expects the files of another one."""
    entries = _require(root, "ls-files", "--stage", "-z").decode().split("\0")
    return [entry.partition("\t")[2] for entry in entries if entry.startswith("160000 ")]


def _check_address(address: str) -> None:
    if address.startswith("-") or "::" in address:  # Git would treat these as instructions.
        raise ExclosureError(f"{address} is not the address of a Git repository.", "Check the address.")


def commit_and_push(root: Path, path: Path, message: str) -> None:
    """Commit one file with the user's own Git identity, and push it."""
    name = str(path.relative_to(root))
    _require(root, "add", "--force", "--", name)
    _require(root, "commit", "--quiet", "--message", message, "--", name)
    _require(root, "push", "--quiet", "origin", "HEAD")


def _require(root: Path, *arguments: str) -> bytes:
    result = _git(root, *arguments)
    if result.returncode != 0:
        raise ExclosureError(
            f"Git failed: {result.stderr.decode().strip()}",
            "Correct the problem that Git describes, then try again.",
        )
    return result.stdout


def _git(root: Path, *arguments: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *arguments], cwd=root, capture_output=True, stdin=subprocess.DEVNULL)
