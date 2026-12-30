"""Add raw files to a project, or remove them, and sign the result."""

import os
import tempfile
from collections.abc import Collection, Sequence
from contextlib import suppress
from dataclasses import asdict, dataclass
from pathlib import Path

from exclosure.core.errors import ExclosureError
from exclosure.core.locking import lock
from exclosure.core.manifest import hash_file, sealed_files, signature_path, write_manifest
from exclosure.core.project import Project
from exclosure.verify.checks import check_sealed_data, failures
from exclosure.workflows.incoming import Incoming, copy_files, find_incoming
from exclosure.workflows.local_signatures import sign_data
from exclosure.workflows.repository import Repository
from exclosure.workflows.signer import require_same_signer


@dataclass(frozen=True)
class Description:
    """What a reader needs to know about where a file came from (RAW-4)."""

    source: str
    received: str
    license: str


@dataclass(frozen=True)
class ScriptVersion:
    """Which version of which script wrote a file (RAW-13)."""

    path: str
    commit: str
    approval: str


def preview_files(project: Project, paths: list[Path]) -> list[Incoming]:
    """Return the files that would be added, without changing anything."""
    return find_incoming(project, paths, {entry["path"] for entry in sealed_files(project)})


def add_files(
    project: Project,
    paths: list[Path],
    description: Description,
    repositories: Sequence[Repository] = (),
    script: ScriptVersion | None = None,
) -> Path:
    """Copy files, folders or unzipped archives into data/raw/, and seal them together.

    Return the new manifest. If anything goes wrong, nothing is added. A path may be the
    folder of a repository that was fetched, which is then given as well. So is the
    script, if one wrote the files.
    """
    machine = require_same_signer(project)
    files = preview_files(project, paths)
    _require_intact(project, ignoring={file.target for file in files if file.in_place})
    zips = {file.source for file in files if file.member}
    archives = {path: _describe_archive(path) for path in zips}

    copied: list[Path] = []
    try:
        copy_files(files, copied)
        entries = [
            _entry(project, file.target, description)
            | archives.get(file.source, {})
            | _describe_repository(file.source, repositories)
            | ({"script": asdict(script)} if script else {})
            for file in files
        ]
        manifest = write_manifest(
            project, sealed_files(project) + entries, machine.signer_name, machine.signing_key
        )
    except BaseException:
        # Leave no unsealed copies behind. The originals are untouched.
        for copy in copied:
            copy.unlink(missing_ok=True)
        _remove_empty_folders(project, [file.target for file in files])
        raise
    for entry in entries:
        lock(project.root / entry["path"])
    _sign_for_nono(project)
    return manifest


def remove_data(project: Project, name: str) -> tuple[Path, int, Path]:
    """Move a sealed file or folder to scratch/ and sign a manifest without it.

    Return its new place, the number of files, and the new manifest. Earlier manifests
    still list the files, so the history shows that they were once part of the project.
    """
    machine = require_same_signer(project)
    relative = name.rstrip("/").removeprefix("data/raw/")
    entries = sealed_files(project)
    removed = [
        entry["path"]
        for entry in entries
        if entry["path"] == f"data/raw/{relative}" or entry["path"].startswith(f"data/raw/{relative}/")
    ]
    if not removed:
        raise ExclosureError(
            f"data/raw/{relative} is not sealed.", "Run 'exclosure data list' to see the names."
        )
    _require_intact(project)
    aside = project.root / "scratch" / "removed-data"
    if os.path.lexists(aside / relative):
        raise ExclosureError(f"{aside / relative} already exists.", "Move or rename it first.")

    excluded = set(removed)
    remaining = [entry for entry in entries if entry["path"] not in excluded]
    source = project.raw / relative
    destination = aside / relative
    try:
        manifest = _publish_removal(project, source, destination, remaining, machine.signer_name, machine.signing_key)
    except OSError as error:
        raise ExclosureError(
            f"Could not remove {relative}: {error}.",
            "Check permissions and free space, then run 'exclosure verify' before trying again.",
            "RAW-19",
        ) from error
    _remove_empty_folders(project, [source])
    _sign_for_nono(project)
    return destination, len(removed), manifest


def _publish_removal(
    project: Project, source: Path, destination: Path, remaining: list[dict], signer: str, key: Path
) -> Path:
    """Add the new manifest and move the data to scratch/, or do neither (RAW-19)."""
    parent = destination.parent
    if parent.resolve() != project.root.resolve() / parent.relative_to(project.root):
        raise ExclosureError("The removal folder follows a link.", "Check scratch/removed-data.", "RAW-19")
    parent.mkdir(parents=True, exist_ok=True)
    published = []
    with tempfile.TemporaryDirectory(prefix=".removal-", dir=project.manifests) as stage:
        pending = write_manifest(project, remaining, signer, key, staging=Path(stage))
        _require_intact(project)
        try:
            for path in (signature_path(pending), pending):
                target = project.manifests / path.name
                os.link(path, target)  # Never replace another writer's record.
                published.append(target)
            if os.path.lexists(destination):
                raise FileExistsError(destination)
            # Last, because this either moves everything or nothing. It copies no data.
            source.rename(destination)
        except BaseException:
            for path in reversed(published):
                path.unlink()
            if not os.path.lexists(source):  # Someone pressed Ctrl+C just after the move.
                destination.rename(source)
            raise
    return project.manifests / pending.name


def _sign_for_nono(project: Project) -> None:
    """Bring nono's signature up to date.

    The data are sealed by now, so a problem here must not look like a failure. The next session
    does not start without this signature, and says what to do.
    """
    with suppress(ExclosureError):
        sign_data(project)


def _remove_empty_folders(project: Project, files: list[Path]) -> None:
    """Remove the folders that held some files, if nothing else is in them."""
    folders = {parent for file in files for parent in file.parents if parent.is_relative_to(project.raw)} - {
        project.raw
    }
    for folder in sorted(folders, reverse=True):  # The deepest folders come first.
        with suppress(OSError):  # The folder is not empty, or was never made.
            folder.rmdir()


def _describe_archive(path: Path) -> dict:
    """Return what the manifest says about the zip that a file came from (RAW-8)."""
    return {"archive": {"name": path.name, "sha256": hash_file(path)}}


def _describe_repository(path: Path, repositories: Sequence[Repository]) -> dict:
    """Return what the manifest says about the repository that a file came from (RAW-10)."""
    for repository in repositories:
        if path.is_relative_to(repository.folder):
            return {"repository": {"address": repository.address, "commit": repository.commit}}
    return {}


def _require_intact(project: Project, ignoring: Collection[Path] = ()) -> None:
    """Refuse to sign over an existing problem, which would hide it."""
    problems = failures(check_sealed_data(project, ignoring=ignoring))
    if problems:
        raise ExclosureError(problems[0].message, problems[0].next_step, problems[0].requirement)


def _entry(project: Project, path: Path, description: Description) -> dict:
    return {
        "path": str(path.relative_to(project.root)),
        "sha256": hash_file(path),
        "bytes": path.stat().st_size,
        "source": description.source,
        "received": description.received,
        "license": description.license,
    }
