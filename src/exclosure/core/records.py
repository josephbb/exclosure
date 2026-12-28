"""Read and write build records.

Each build adds records/builds/0001.json, then 0002.json, and so on. A record says
which code, data and packages produced the outputs. Records are not signed yet.
"""

import json
from pathlib import Path

from exclosure.core.locking import lock
from exclosure.core.manifest import hash_file, list_entries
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
    return sorted(project.builds.glob("[0-9]*.json"), key=lambda path: int(path.stem))


def write_record(project: Project, content: dict) -> Path:
    """Add a build record to the history."""
    earlier = record_paths(project)
    number = int(earlier[-1].stem) + 1 if earlier else 1
    project.builds.mkdir(parents=True, exist_ok=True)
    path = project.builds / f"{number:04d}.json"
    path.write_text(json.dumps({"number": number, **content}, indent=2, ensure_ascii=False) + "\n")
    lock(path)
    return path
