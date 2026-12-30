"""Read and write build records.

Each build adds records/builds/0001.json, then 0002.json, and so on. A record says
which code, data and packages produced the outputs. New builds carry an OpenSSH signature.
"""

import json
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

from exclosure.core.errors import ExclosureError
from exclosure.core.locking import lock
from exclosure.core.manifest import hash_file, list_entries, numbered_json_paths
from exclosure.core.project import OUTPUTS, Project


def output_files(root: Path) -> list[Path]:
    """Return everything in the folders that a build fills."""
    return [path for name in OUTPUTS for path in list_entries(root / name)]


def describe_files(root: Path, paths: list[Path]) -> list[dict]:
    return [
        {"path": str(path.relative_to(root)), "sha256": hash_file(path), "bytes": path.stat().st_size}
        for path in paths
    ]


def record_paths(project: Project) -> list[Path]:
    """Return the build records from oldest to newest."""
    return numbered_json_paths(project.builds, "VER-5")


@dataclass(frozen=True)
class BuildRecord:
    """The parts needed to check or replace a build's outputs."""

    name: str
    commit: str
    manifest: str | None
    outputs: dict[str, str]
    code: dict[str, str] | None  # Exclosure 0.1.4 and earlier recorded only the commit.


def recorded_code(record: dict) -> dict[str, str] | None:
    """Return the hash of each code file that a build ran, if its record lists them."""
    if "code" not in record["inputs"]:
        return None
    code = {entry["path"]: entry["sha256"] for entry in record["inputs"]["code"]}
    if not code or any(not isinstance(text, str) for item in code.items() for text in item):
        raise ValueError("The list of code files is damaged.")
    return code


def latest_build(project: Project) -> BuildRecord | None:
    """Read the same record before verifying the results or replacing them."""
    paths = record_paths(project)
    if not paths:
        return None
    path = paths[-1]
    try:
        record = json.loads(path.read_bytes())
        commit, manifest = record["commit"], record["inputs"]["manifest_sha256"]
        outputs = {entry["path"]: entry["sha256"] for entry in record["outputs"]}
        code = recorded_code(record)
        if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", commit):  # Git gets this (VER-12).
            raise ValueError
        if manifest is not None and not isinstance(manifest, str):
            raise ValueError
        if not outputs or len(outputs) != len(record["outputs"]):
            raise ValueError
        if any(not isinstance(name, str) or not isinstance(digest, str) for name, digest in outputs.items()):
            raise ValueError
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as error:
        raise ExclosureError(
            f"Build record {path.name} is damaged or unreadable.",
            f"Restore records/builds/{path.name} from Git or another copy before building again.",
            "VER-5",
        ) from error
    return BuildRecord(path.name, commit, manifest, outputs, code)


def write_record(project: Project, content: dict) -> Path:
    """Add a build record to the history."""
    earlier = record_paths(project)
    number = int(earlier[-1].stem) + 1 if earlier else 1
    if content.get("number", number) != number:
        raise ExclosureError("Another build published first.", "Run the build again.", "SIG-9")
    project.builds.mkdir(parents=True, exist_ok=True)
    path = project.builds / f"{number:04d}.json"
    with tempfile.TemporaryDirectory(dir=project.builds, ignore_cleanup_errors=True) as folder:
        pending = Path(folder) / "record"
        pending.write_text(json.dumps({"number": number, **content}, indent=2, ensure_ascii=False) + "\n")
        lock(pending)
        os.link(pending, path)  # Publish complete bytes and never overwrite another record.
    return path
