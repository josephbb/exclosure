"""Find the files in what the user wants to add: files, folders and zip archives.

This only looks. Nothing is copied until every file has a safe place to go.
"""

import shutil
import stat
import unicodedata
import zipfile
import zlib
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path, PurePosixPath
from typing import BinaryIO

from exclosure.core.errors import ExclosureError
from exclosure.core.manifest import IGNORED_NAMES
from exclosure.core.project import Project

# macOS adds this folder to the zips that it makes. It holds no data.
_IGNORED_FOLDER = "__MACOSX"


@dataclass(frozen=True)
class Incoming:
    """A file to add, and its place in the project."""

    source: Path
    target: Path
    size: int
    # The file's name inside the source, if the source is a zip.
    member: str | None = None

    @property
    def in_place(self) -> bool:
        """Return whether the file is already in data/raw/ and only needs a seal."""
        return self.source == self.target


def find_incoming(project: Project, paths: list[Path], sealed: set[str]) -> list[Incoming]:
    """Return every file to add, or stop if any of them has no safe place."""
    found = [file for path in paths for file in _expand(project, path)]
    _require_free_places(project, found, sealed)
    needed = sum(file.size for file in found if not file.in_place)
    if needed > shutil.disk_usage(project.root).free:
        raise ExclosureError(f"The files need {needed:,} bytes, and the disk has less.", "Free some space.")
    return found


def copy_files(files: list[Incoming], copied: list[Path]) -> None:
    """Write files to their places, but never over another file.

    Each new file is added to 'copied' at once, so that the caller can undo a failure.
    """
    # Open each zip only once, because reading its index again for every file is slow.
    for source, group in groupby(files, key=lambda file: file.source):
        members = [file for file in group if file.member]
        if not members:
            continue
        with zipfile.ZipFile(source) as archive:
            for file in members:
                _unzip(archive, file, copied)
    for file in files:
        if file.member is None and not file.in_place:
            with file.source.open("rb") as reader:
                _write(reader, file.target, copied)


def _unzip(archive: zipfile.ZipFile, file: Incoming, copied: list[Path]) -> None:
    try:
        with archive.open(file.member) as reader:
            _write(reader, file.target, copied)
    # Python reports a damaged zip in all of these ways.
    except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, RuntimeError) as error:
        raise ExclosureError(
            f"Cannot unzip {file.member} from {file.source.name}: {error}",
            "Download the zip again, or unzip it yourself and add the folder.",
        ) from error


def _write(reader: BinaryIO, target: Path, copied: list[Path]) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("xb") as writer:
        copied.append(target)
        shutil.copyfileobj(reader, writer)


def _expand(project: Project, path: Path) -> list[Incoming]:
    if path.is_symlink() or not path.exists():
        raise ExclosureError(f"{path} is a link or does not exist.", "Give the path to the data themselves.")
    path = path.resolve()
    if path.is_dir():
        files = _from_folder(project, path)
    elif path.suffix.lower() == ".zip":
        # By name only, because some data formats, such as .xlsx, are also zips inside.
        files = _from_zip(project, path)
    elif path.is_file():
        files = [_from_file(project, path, path.name)]
    else:
        raise ExclosureError(f"{path} is not an ordinary file.", "Give the path to a file, folder or zip.")
    if not files:
        raise ExclosureError(f"{path} contains no files.", "Check that this is the right one.")
    return files


def _from_file(project: Project, path: Path, name: str) -> Incoming:
    status = path.stat()
    if not path.is_relative_to(project.raw):
        return Incoming(path, project.raw / name, status.st_size)
    # A second name for the same file would let an agent change it from elsewhere.
    if status.st_nlink > 1:
        raise ExclosureError(
            f"{path} is hard-linked to another file.", "Replace it with a separate copy.", "AGT-1"
        )
    return Incoming(path, path, status.st_size)


def _from_folder(project: Project, folder: Path) -> list[Incoming]:
    if project.root.is_relative_to(folder) and folder != project.raw:
        raise ExclosureError(f"{folder} contains this project.", "Give the folder that holds only the data.")
    files = []
    for path in sorted(folder.rglob("*")):
        # Git's history is large and changes on its own. In data/raw/, a person put it
        # there, and leaving it unsealed would fail a check.
        if ".git" in path.relative_to(folder).parts and not path.is_relative_to(project.raw):
            continue
        if path.is_symlink():
            raise ExclosureError(
                f"{path} is a link, so the data may be somewhere else.", "Replace it with the file itself."
            )
        if path.is_file() and path.name not in IGNORED_NAMES:
            files.append(_from_file(project, path, f"{folder.name}/{path.relative_to(folder)}"))
        elif not path.is_dir() and not path.is_file():
            raise ExclosureError(f"{path} is not an ordinary file.", "Remove it from the folder.")
    return files


def _from_zip(project: Project, path: Path) -> list[Incoming]:
    try:
        with zipfile.ZipFile(path) as archive:
            members = [member for member in archive.infolist() if not member.is_dir()]
    except (zipfile.BadZipFile, NotImplementedError, OSError) as error:
        raise ExclosureError(f"Cannot open {path.name}: {error}", "Download the zip again.") from error

    names = {}
    for member in members:
        name = _safe_name(path, member)
        if name.parts[0] != _IGNORED_FOLDER and name.name not in IGNORED_NAMES:
            names[name] = member
    # Many zips hold one folder with the zip's own name. Do not nest it in another.
    nested = all(len(name.parts) > 1 and name.parts[0] == path.stem for name in names)
    folder = project.raw if nested else project.raw / path.stem
    return [
        Incoming(path, folder / name, member.file_size, member.filename) for name, member in names.items()
    ]


def _safe_name(path: Path, member: zipfile.ZipInfo) -> PurePosixPath:
    """Return a file's name inside a zip, or stop if it could lead anywhere else (RAW-9)."""
    # Some Windows programs separate folders with a backslash.
    text = member.filename.replace("\\", "/")
    name = PurePosixPath(text)
    # The upper half of these attributes holds the file's type on macOS and Linux.
    kind = stat.S_IFMT(member.external_attr >> 16)
    if not name.parts or name.is_absolute() or ".." in name.parts or not text.isprintable():
        problem = "would be written outside its folder, or has an unusable name"
    elif kind not in (0, stat.S_IFREG):
        problem = "is a link or another special file"
    elif member.flag_bits & 0x1:
        problem = "is encrypted"
    else:
        return name
    raise ExclosureError(
        f"{path.name} cannot be used, because {member.filename!r} {problem}.",
        "Check where the zip came from. If you trust it, unzip it yourself and add the folder.",
        "RAW-9",
    )


def _require_free_places(project: Project, files: list[Incoming], sealed: set[str]) -> None:
    """Stop if two files would share a place, or if one is already there."""
    taken = {_key(Path(path)) for path in sealed}
    new: dict[str, Incoming] = {}
    for file in files:
        name = file.target.relative_to(project.root)
        key = _key(name)
        if key in new:
            raise ExclosureError(f"Two of the files would both be {name}.", "Rename one of them.")
        if key in taken:
            raise ExclosureError(
                f"{name} is already sealed.", "Rename the new file, or remove the old one first."
            )
        if not file.in_place and file.target.exists():
            raise ExclosureError(
                f"{name} already exists.",
                "Rename the new file, or remove the old one with 'exclosure data remove'.",
            )
        new[key] = file
    for file in files:
        name = file.target.relative_to(project.root)
        for parent in name.parents:
            if _key(parent) in new or (project.root / parent).is_file():
                raise ExclosureError(f"{parent} would be both a file and a folder.", "Rename one of them.")


def _key(path: Path) -> str:
    """Return a name that is equal for files that some computers cannot tell apart."""
    return unicodedata.normalize("NFC", str(path)).casefold()
