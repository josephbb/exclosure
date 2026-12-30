"""Fetch someone else's Git repository, ready to be sealed."""

import re
import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from exclosure.adapters import git
from exclosure.core.manifest import list_entries

_ADDRESS = re.compile(r"(https?|ssh|git|file)://|[\w.-]+@[\w.-]+:")
_FOLDER_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*")
# Git LFS leaves a small text file like this in place of a large file that it did not fetch.
_PLACEHOLDER = b"version https://git-lfs.github.com/spec/"


@dataclass(frozen=True)
class Repository:
    """The files of one commit, without their history."""

    folder: Path
    address: str
    commit: str
    # What a person should know about files that are not exactly as the authors have them.
    notes: tuple[str, ...]


def is_address(text: str) -> bool:
    return bool(_ADDRESS.match(text))


@contextmanager
def fetch_repository(address: str, version: str | None) -> Iterator[Repository]:
    """Fetch one version: a tag, a branch, a full commit ID, or the newest files."""
    name = re.split(r"[/:]", address.rstrip("/").removesuffix(".git"))[-1]
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary).resolve() / (name if _FOLDER_NAME.fullmatch(name) else "repository")
        commit = git.fetch_version(address, version or "HEAD", folder)
        notes = [
            *(f"{name} differs from the commit." for name in git.uncommitted_files(folder, ["."])),
            *(
                f"{name} is a separate repository, so its files are missing."
                for name in git.submodules(folder)
            ),
        ]
        shutil.rmtree(folder / ".git")
        notes += [*_settle_links(folder), *_find_placeholders(folder)]
        yield Repository(folder, address, commit, tuple(notes))


def _settle_links(folder: Path) -> Iterator[str]:
    """Replace each link to a file in the repository with a copy, and remove the others (RAW-11).

    A sealed link would prove nothing, because the file that it leads to could change.
    """
    links = {path: path.resolve() for path in list_entries(folder) if path.is_symlink()}
    for path, target in links.items():
        name = path.relative_to(folder)
        path.unlink()
        if target.is_relative_to(folder) and target.is_file() and target not in links:
            shutil.copyfile(target, path)
            yield f"{name} was a link, and is now a copy of {target.relative_to(folder)}."
        else:
            yield f"{name} is left out, because it is a link to a folder, or to something that is not here."


def _find_placeholders(folder: Path) -> Iterator[str]:
    for path in list_entries(folder):
        with path.open("rb") as file:
            if file.read(len(_PLACEHOLDER)) == _PLACEHOLDER:
                yield f"{path.relative_to(folder)} is only a placeholder for a large file. Install Git LFS."
