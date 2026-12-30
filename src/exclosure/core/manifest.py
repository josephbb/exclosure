"""Read and write the signed lists of sealed files.

Each change to the raw data adds a manifest: records/manifests/0001.json, then
0002.json, and so on. Each one lists every sealed file and holds the hash of the
manifest before it, so the files form a history that cannot be edited unnoticed.
"""

import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path

from exclosure import STANDARD_VERSION
from exclosure.core import signing
from exclosure.core.errors import ExclosureError
from exclosure.core.project import Project

# Finder writes this file to any folder that a person opens.
IGNORED_NAMES = {".DS_Store"}


def hash_file(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def list_entries(folder: Path) -> list[Path]:
    """Return everything in a folder except subfolders, including links."""
    found = []
    for parent, folders, files in os.walk(folder, onerror=_raise):
        links = [name for name in folders if (Path(parent) / name).is_symlink()]
        found += [Path(parent) / name for name in (*files, *links) if name not in IGNORED_NAMES]
    return sorted(found)


def _raise(error: OSError) -> None:
    if not isinstance(error, FileNotFoundError):
        raise error


def manifest_paths(project: Project) -> list[Path]:
    """Return the manifests from oldest to newest."""
    return numbered_json_paths(project.manifests, "RAW-6")


def numbered_json_paths(folder: Path, requirement: str) -> list[Path]:
    """Return the numbered JSON files, reporting damaged records by name."""
    paths = list(folder.glob("[0-9]*.json"))
    for path in paths:
        if not (path.stem.isascii() and path.stem.isdecimal() and path.is_file()):
            raise ExclosureError(
                f"{folder.name}/{path.name} should be a JSON file named with its record number.",
                "Move any backup copies elsewhere, or restore the original file from Git.",
                requirement,
            )
    return sorted(paths, key=lambda path: int(path.stem))


def signature_path(manifest: Path) -> Path:
    return manifest.with_name(manifest.name + ".sig")


def sealed_files(project: Project) -> list[dict]:
    """Return the file entries from the newest manifest."""
    paths = manifest_paths(project)
    if not paths:
        return []
    content = parse_manifest(paths[-1].read_bytes())
    if content is None:
        raise ExclosureError(
            f"Manifest {paths[-1].name} is damaged.",
            "Restore records/manifests/ from Git or another copy.",
            "RAW-6",
        )
    return content["files"]


def parse_manifest(raw: bytes) -> dict | None:
    """Return what a manifest says, or None if it is damaged. Someone else may have written it."""
    try:
        content = json.loads(raw)
        usable = isinstance(content["signer"], dict) and isinstance(content["files"], list)
        usable = usable and all(map(_is_usable_entry, content["files"]))
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return None
    return content if usable else None


def _is_usable_entry(entry: dict) -> bool:
    origins = [entry.get(name, {}) for name in ("archive", "repository", "script")]
    return (
        _is_safe_path(entry["path"])
        and isinstance(entry["sha256"], str)
        and isinstance(entry["bytes"], int)
        and all(isinstance(origin, dict) for origin in origins)
    )


def _is_safe_path(path: str) -> bool:
    """Return whether a path can exist, and stays inside the project's data folder."""
    path.encode()  # Fails for text that cannot name a file.
    parts = Path(path).parts
    return parts[:1] == ("data",) and ".." not in parts and "\0" not in path


def write_manifest(
    project: Project, files: list[dict], name: str, private_key: Path, *, staging: Path | None = None
) -> Path:
    """Sign a new manifest. A removal stages the pair before changing any sealed data."""
    earlier = manifest_paths(project)
    public_key = signing.public_key_of(private_key)
    number = len(earlier) + 1
    manifest = {
        "standard": STANDARD_VERSION,
        "number": number,
        "previous_manifest_sha256": hash_file(earlier[-1]) if earlier else None,
        "signed_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "signer": {"name": name, "key_id": signing.key_id(public_key)},
        "files": sorted(files, key=lambda entry: entry["path"]),
    }
    content = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode()
    signature = signing.sign(content, private_key)

    project.manifests.mkdir(parents=True, exist_ok=True)
    path = (staging or project.manifests) / f"{number:04d}.json"
    if not project.signer_file.exists():
        project.signer_file.write_text(public_key + "\n")
    signature_path(path).write_bytes(signature)
    path.write_bytes(content)
    return path
