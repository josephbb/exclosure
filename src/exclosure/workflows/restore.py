"""Undo what an agent session changed in the project's code."""

import subprocess
import tempfile
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from exclosure.adapters import nono, nono_records
from exclosure.core.errors import ExclosureError
from exclosure.core.machine import history_folder, sessions_folder
from exclosure.core.network import NONE, Network
from exclosure.core.project import UNDOABLE, Project
from exclosure.workflows.sandbox import Sandbox, find_program, open_sandbox, refuse_inside_session
from exclosure.workflows.status import running_sessions


@dataclass(frozen=True)
class Undo:
    """A session, and what undoing it would do to the files that are there now."""

    snapshot: nono_records.Snapshot
    changes: list[nono_records.Change]
    # Files that changed after the session ended. Undoing it also undoes those changes.
    later: set[str]


def covered_folders(writable: Sequence[Path]) -> list[Path]:
    """Return the agent's folders that a snapshot covers."""
    return [folder for folder in writable if folder.name in UNDOABLE]


def snapshot_problem(sandbox: Sandbox, folder: Path) -> str:
    """Return why this session cannot have a snapshot, or nothing if it can.

    nono would refuse to start the agent, for example if the folders are too large. This
    tries it first, with a store of its own, because nono keeps only the newest snapshots.
    """
    with tempfile.TemporaryDirectory(prefix="trial-", dir=sessions_folder()) as store:
        result = subprocess.run(
            sandbox.around(["/bin/sh", "-c", ":"], snapshot=True),
            cwd=folder, env={**sandbox.environment, **nono.store_settings(Path(store))},
            capture_output=True, text=True, stdin=subprocess.DEVNULL,
        )  # fmt: skip
    return result.stderr.strip() if result.returncode != 0 else ""


def find_undo(project: Project) -> Undo | None:
    """Return the newest session that left something to undo, and was not undone before."""
    _refuse_during_session(project)
    undone = _read_undone()
    with _restorer(project) as restore:
        for snapshot in nono_records.list_snapshots(history_folder(), project.root):
            if snapshot.id in undone:
                continue
            changes = nono_records.read_changes(
                restore(nono_records.restore_arguments(snapshot, preview=True))
            )
            if changes:
                after = nono_records.restore_arguments(snapshot, preview=True, to_end=True)
                return Undo(
                    snapshot, changes, {change.path for change in nono_records.read_changes(restore(after))}
                )
    return None


def undo_session(project: Project, undo: Undo) -> None:
    """Return the code to how it was before the session started, and check that it worked."""
    _refuse_during_session(project)
    with _restorer(project) as restore:
        restore(nono_records.restore_arguments(undo.snapshot))
        left = nono_records.read_changes(restore(nono_records.restore_arguments(undo.snapshot, preview=True)))
    if left:
        raise ExclosureError(
            f"These files could not be restored: {', '.join(change.path for change in left)}.",
            "Check who can change them and the folders that hold them, then try again.",
            "UND-6",
        )
    with _undone_file().open("a") as file:
        file.write(f"{undo.snapshot.id}\n")


def _read_undone() -> set[str]:
    path = _undone_file()
    return set(path.read_text().split()) if path.is_file() else set()


def _undone_file() -> Path:
    """Return the list of sessions that were undone. The next undo goes back further."""
    return history_folder() / "undone.txt"


@contextmanager
def _restorer(project: Project) -> Iterator:
    """Prepare to run nono's restore, in a sandbox that can change only the covered folders.

    nono considers every folder that the agent could write to, and deletes what is not in the
    snapshot. That includes OpenCode's history, for every project. The sandbox prevents this.
    """
    folders = [project.root / name for name in UNDOABLE]
    # A link here would let the restore change whatever it leads to.
    covered = [folder for folder in folders if folder.is_dir() and not folder.is_symlink()]
    store = history_folder()
    for folder in (store, sessions_folder()):
        folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="restore-", dir=sessions_folder()) as home:
        with open_sandbox(
            [store], covered, find_program("nono"), Path(home), nono.store_settings(store), Network(NONE)
        ) as sandbox:

            def run(arguments: list[str]) -> str:
                result = subprocess.run(
                    sandbox.command(arguments),
                    cwd=project.root, env=sandbox.environment,
                    capture_output=True, text=True, stdin=subprocess.DEVNULL,
                )  # fmt: skip
                if result.returncode != 0:
                    raise ExclosureError(
                        f"The session could not be undone: {result.stderr.strip() or 'no reason given'}",
                        "If the message names a link or a file where a folder was, an agent may have put it "
                        "there. Delete it, then try again.",
                        "UND-3",
                    )
                return result.stderr  # nono writes its list of changes here.

            yield run


def _refuse_during_session(project: Project) -> None:
    refuse_inside_session("undo a session")
    if any(session.protected and session.is_in(project.root) for session in running_sessions()):
        raise ExclosureError(
            "An agent is still running in this project.", "End its session, then try again.", "UND-7"
        )
