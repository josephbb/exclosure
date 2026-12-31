"""Read a project's history, and share templates. Only this file knows Git's commands."""

import os
import subprocess
import tempfile
from collections.abc import Collection, Iterable, Iterator
from pathlib import Path

from exclosure.core.errors import ExclosureError

# A commit can come from a record that someone else wrote. Without this, Git would follow one
# that looks like an option, such as --output=FILE, which overwrites that file (VER-12).
_NO_MORE_OPTIONS = "--end-of-options"

# A project's .git folder can come from someone else, too. Its settings can name programs that
# Git starts to watch files or to fetch a missing one, and can swap one commit for another.
_NO_WATCHER = ("-c", "core.fsmonitor=false")
_NO_SURPRISES = {"GIT_NO_LAZY_FETCH": "1", "GIT_NO_REPLACE_OBJECTS": "1"}


def current_commit(root: Path) -> str | None:
    """Return the ID of the current commit, or None if there is none."""
    result = _git(root, "rev-parse", "--verify", "--quiet", "HEAD")
    return result.stdout.decode().strip() or None


def uncommitted_files(root: Path, paths: Iterable[str]) -> list[str]:
    """Return the files that differ from the last commit, including those that Git does not track.

    Only for the user's own project or a fresh download. Git can start programs that the settings
    in .git name, and trusts its notes there about which files changed. So 'exclosure verify',
    which may check a folder from someone else, must not use this.
    """
    paths = [f":(literal){path}" for path in paths]
    changed = _require(root, "diff", "--name-only", "--relative", "-z", "HEAD", "--", *paths)
    new = _require(root, "ls-files", "--others", "--exclude-standard", "-z", "--", *paths)
    return sorted(name for name in (changed + new).decode().split("\0") if name)


def list_files(root: Path, paths: Iterable[str]) -> list[str]:
    """Return the files that Git tracks or could add, leaving out those that it ignores."""
    paths = [f":(literal){path}" for path in paths]
    names = _require(root, "ls-files", "--cached", "--others", "--exclude-standard", "-z", "--", *paths)
    return [name for name in names.decode(errors="surrogateescape").split("\0") if name]


def read_commit(root: Path, commit: str, paths: Collection[str]) -> Iterator[tuple[Path, bool, bytes]]:
    """Yield the path of each file, whether it is a program, and its content as Git stored it.

    Git archive can omit or rewrite files according to .gitattributes, which is outside
    the approval. Read the regular files by object ID so those rules cannot affect a build.
    """
    entries = _require(root, "ls-tree", "-r", "-z", commit, "--", *paths)
    for entry in entries.split(b"\0"):
        if not entry:
            continue
        metadata, name = entry.split(b"\t", 1)
        mode, _, object_id = metadata.split()
        relative = Path(name.decode(errors="surrogateescape"))
        if mode not in (b"100644", b"100755") or relative.parts[0] not in paths or ".." in relative.parts:
            raise ExclosureError(
                f"Cannot copy {relative} as an ordinary approved file.",
                "Replace links and submodules with regular files, then commit and approve the change.",
                "BLD-14",
            )
        yield relative, mode == b"100755", _require(root, "cat-file", "blob", object_id.decode())


def copy_commit(root: Path, commit: str, destination: Path, paths: Collection[str]) -> None:
    """Copy only the approved paths, exactly as Git stored them (BLD-14)."""
    for relative, is_program, content in read_commit(root, commit, paths):
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as file:
            file.write(content)
        if is_program:
            target.chmod(0o755)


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


def read_fetched_tag(root: Path) -> bytes:
    """Return the tag that fetch_version got last, or nothing if the version has no tag of its own."""
    result = _git(root, "cat-file", "tag", "FETCH_HEAD")
    return result.stdout if result.returncode == 0 else b""


def remote_tag_names(address: str) -> list[str]:
    """Return the names of a repository's tags, without downloading it."""
    _check_address(address)
    with tempfile.TemporaryDirectory() as folder:  # A project's Git settings could name another address.
        listed = _require(Path(folder), "ls-remote", "--tags", "--refs", "--", address)
    return [line.partition("refs/tags/")[2] for line in listed.decode(errors="replace").splitlines()]


def sign_tag(root: Path, name: str, commit: str, message: str, private_key: Path) -> None:
    """Add a signed tag. ssh-keygen asks for the passphrase if the key has one."""
    settings = ("gpg.format=ssh", "gpg.ssh.program=ssh-keygen")
    options = [part for setting in settings for part in ("-c", setting)]
    with tempfile.NamedTemporaryFile("w", encoding="utf-8") as file:
        file.write(message)  # A list of files can be too long for a command.
        file.flush()
        _require(root, *options, "tag", "--local-user", str(private_key), "--file", file.name, name, commit)


def describe_commits(root: Path, after: str | None, until: str, paths: Iterable[str]) -> str:
    """List the commits that changed some files, each with the files that it changed."""
    commits = f"{after}..{until}" if after else until
    style = "--format=%n  %h  %ad  %an: %s"
    log = _require(root, "log", "--date=short", "--stat=100", style, _NO_MORE_OPTIONS, commits, "--", *paths)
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
    return subprocess.run(
        ["git", *_NO_WATCHER, *arguments],
        cwd=root, env={**os.environ, **_NO_SURPRISES}, capture_output=True, stdin=subprocess.DEVNULL, check=False,
    )  # fmt: skip
