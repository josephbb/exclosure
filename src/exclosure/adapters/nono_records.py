"""Read what nono recorded about sessions, and undo one. Only the files named nono*.py know how nono works."""

import json
import re
import shutil
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from exclosure.adapters.nono import run_nono, store_settings
from exclosure.core.errors import ExclosureError

# How nono says that it did not connect to a site. Anything else counts as reached, so that a
# word that a later version adds cannot hide a visit.
_REFUSED = {"deny", "approve_denied", "approve_timeout", "approve_error"}


@dataclass(frozen=True)
class Snapshot:
    """The state of a project's code before and after one session."""

    id: str
    started: datetime
    ended: datetime
    # nono numbers the states from 0, which is the one before the session.
    last_state: int


@dataclass(frozen=True)
class Change:
    """What a restore does to one file ("change", "bring back" or "delete"), or what a session did."""

    action: str
    path: str


@dataclass(frozen=True)
class Record:
    """What nono noted about one session."""

    id: str
    started: datetime
    # Unknown if the session is running, or if nono was stopped before it could note this.
    ended: datetime | None
    program: str
    exit_code: int | None


@dataclass(frozen=True)
class Visit:
    """A site that a program tried to reach, and whether nono let it."""

    site: str
    allowed: bool
    count: int


def running_sandboxes(store: Path | None, profiles: Path) -> dict[int, Path]:
    """Return the process ID and folder of each running sandbox with a profile from this folder.

    Without a store, this looks in nono's usual one, which has the builds and trial runs.
    """
    if shutil.which("nono") is None:
        return {}
    entries = _read_list(["nono", "--silent", "ps", "--json"], store)
    return {
        entry["supervisor_pid"]: Path(entry["workdir"])
        for entry in entries
        if entry["status"] == "running" and Path(entry["profile"] or "").is_relative_to(profiles)
    }


def list_snapshots(store: Path, project: Path) -> list[Snapshot]:
    """Return the project's sessions that changed something, with the newest first."""
    found = [
        Snapshot(
            entry["session_id"],
            datetime.fromisoformat(entry["started"]),
            datetime.fromisoformat(entry["ended"]),
            int(entry["snapshot_count"]) - 1,
        )
        for entry in _read_list(["nono", "--silent", "rollback", "list", "--json"], store)
        if entry["ended"] and any(Path(path).parent == project for path in entry["tracked_paths"])
    ]
    return sorted(found, key=lambda snapshot: snapshot.started, reverse=True)


def _read_list(command: list[str], store: Path | None) -> list[dict]:
    result = run_nono(command, store_settings(store) if store else {})
    if result.returncode != 0:
        raise ExclosureError(
            f"nono could not list its sessions: {result.stderr.strip()}", f"Run '{' '.join(command)}'."
        )
    return json.loads(result.stdout or "[]")


def restore_arguments(snapshot: Snapshot, preview: bool = False, to_end: bool = False) -> list[str]:
    """Return what to ask nono, to go back to the start of a session or to its end."""
    state = snapshot.last_state if to_end else 0
    options = ["--dry-run"] if preview else []
    return ["--silent", "rollback", "restore", snapshot.id, "--snapshot", str(state), *options]


def read_changes(output: str) -> list[Change]:
    """Read the files that nono says a restore changes, such as "  ~ /project/src/main.py"."""
    actions = {"~": "change", "+": "bring back", "-": "delete"}
    lines = re.findall(r"^  ([~+-]) (.+)$", output, re.MULTILINE)
    return sorted((Change(actions[mark], path) for mark, path in lines), key=lambda change: change.path)


def list_records(store: Path, project: Path) -> list[Record]:
    """Return nono's records of the project's sessions, with the newest first."""
    found = [
        Record(
            entry["session_id"],
            datetime.fromisoformat(entry["started"]),
            datetime.fromisoformat(entry["ended"]) if entry["ended"] else None,
            _program(entry["command"]),
            entry["exit_code"],
        )
        for entry in _read_list(["nono", "--silent", "audit", "list", "--json"], store)
        if any(project in (Path(path), Path(path).parent) for path in entry["tracked_paths"])
    ]
    return sorted(found, key=lambda record: record.started, reverse=True)


def is_unchanged(record: Record, store: Path) -> bool:
    """Return whether a record still matches the log that nono keeps of it."""
    command = ["nono", "--silent", "audit", "verify", record.id]
    return run_nono(command, store_settings(store)).returncode == 0


def read_visits(record: Record, store: Path) -> list[Visit]:
    """Return each site that a program asked nono for, in order, and how often."""
    events = _read_details(["audit", "show", record.id], store)["network_events"]
    counts = Counter((event["target"], event["decision"] not in _REFUSED) for event in events)
    return [Visit(site, allowed, count) for (site, allowed), count in counts.items()]


def read_edits(record: Record, store: Path) -> list[Change] | None:
    """Return what a session changed, or None if nono has no snapshot of it."""
    try:
        snapshots = _read_details(["rollback", "show", record.id], store)["snapshots"]
    except ExclosureError:
        return None  # nono keeps the newest snapshots only, but every record.
    actions = {"~": "changed", "+": "added", "-": "deleted"}
    last = snapshots[-1]["changes"] if snapshots else []
    return [Change(actions.get(change["type"], "changed"), change["path"]) for change in last]


def _program(command: list[str]) -> str:
    """Return the name of the program that a session ran, without the setting before it."""
    words = command[2:] if command[:1] == ["/usr/bin/env"] else command
    return Path(words[0]).name if words else ""


def _read_details(arguments: list[str], store: Path) -> dict:
    command = ["nono", "--silent", *arguments, "--json"]
    result = run_nono(command, store_settings(store))
    if result.returncode != 0:
        raise ExclosureError(
            f"nono could not read its record: {result.stderr.strip()}", "Run 'exclosure history'."
        )
    return json.loads(result.stdout)
