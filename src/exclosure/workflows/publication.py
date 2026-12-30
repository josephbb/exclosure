"""Publish the three output folders and their record as one recoverable operation."""

import fcntl
import os
import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from exclosure.core.errors import ExclosureError
from exclosure.core.manifest import hash_file
from exclosure.core.project import OUTPUTS, Project
from exclosure.core.records import output_files


@contextmanager
def publication_lock(project: Project) -> Iterator[None]:
    """Serialize publishers. The caller writes the numbered record last (BLD-15)."""
    root = os.open(project.root, os.O_RDONLY)
    try:
        fcntl.flock(root, fcntl.LOCK_EX)
        yield
    except OSError as error:
        raise ExclosureError(
            f"Could not publish the build: {error}.",
            "Check free space and permissions, then run 'exclosure verify'.",
            "BLD-15",
        ) from error
    finally:
        os.close(root)


@contextmanager
def publish_outputs(
    project: Project, copy: Path, outputs: list[Path], hashes: dict[str, str], aside: Path
) -> Iterator[Path | None]:
    # Stage on the destination filesystem even if the analysis ran on another volume.
    stage = Path(tempfile.mkdtemp(prefix=".build-", dir=project.root))
    old, new = stage / "old", stage / "new"
    preserve = False
    saved = None
    try:
        for name in OUTPUTS:
            target = project.root / name
            if target.is_symlink() or target.parent.is_symlink() or (target.exists() and not target.is_dir()):
                raise ExclosureError(f"Cannot replace {name}.", "Use ordinary output directories.", "BLD-15")
            (new / name).mkdir(parents=True)
        for source in outputs:
            destination = new / source.relative_to(copy)
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
        edited = _save_edits(project, hashes, stage / "edited")
        if edited:
            if aside.parent.resolve() != project.root.resolve() / "scratch/replaced-results":
                raise ExclosureError("The backup folder follows a link.", "Check scratch/replaced-results.", "BLD-15")
            aside.parent.mkdir(parents=True, exist_ok=True)
            saved = aside.with_name(aside.name + "-" + stage.name.removeprefix(".build-"))
        try:
            for name in OUTPUTS:
                target = project.root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                if target.exists():
                    (old / name).parent.mkdir(parents=True, exist_ok=True)
                    target.rename(old / name)
                (new / name).rename(target)
            if saved:
                (stage / "edited").rename(saved)
            yield saved
        except BaseException:
            try:
                for name in reversed(OUTPUTS):
                    target = project.root / name
                    if not (new / name).exists():
                        target.rename(new / name)
                    if (old / name).exists():
                        (old / name).rename(target)
            except OSError as error:
                preserve = True
                raise ExclosureError(
                    "Output recovery was interrupted.", f"Recover the earlier folders from {old}.", "BLD-15"
                ) from error
            raise
    finally:
        if not preserve:
            shutil.rmtree(stage, ignore_errors=True)


def _save_edits(project: Project, hashes: dict[str, str], destination: Path) -> bool:
    """Preserve user edits separately without moving them out of the rollback copy."""
    for path in output_files(project.root):
        name = path.relative_to(project.root)
        if path.is_file() and not path.is_symlink() and hashes.get(str(name)) == hash_file(path):
            continue
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target, follow_symlinks=False)
    return destination.exists()
