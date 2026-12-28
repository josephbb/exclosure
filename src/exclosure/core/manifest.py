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
    return sorted(project.manifests.glob("[0-9]*.json"), key=lambda path: int(path.stem))


def signature_path(manifest: Path) -> Path:
    return manifest.with_name(manifest.name + ".sig")


def sealed_files(project: Project) -> list[dict]:
    """Return the file entries from the newest manifest."""
    paths = manifest_paths(project)
    return json.loads(paths[-1].read_bytes())["files"] if paths else []


def write_manifest(project: Project, files: list[dict], name: str, private_key: Path) -> Path:
    """Sign a new manifest and add it to the history."""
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
    path = project.manifests / f"{number:04d}.json"
    if not project.signer_file.exists():
        project.signer_file.write_text(public_key + "\n")
    signature_path(path).write_bytes(signature)
    path.write_bytes(content)
    return path
