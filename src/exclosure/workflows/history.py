"""Show what earlier agent sessions did, from the records that nono keeps."""

from dataclasses import dataclass

from exclosure.adapters import nono, nono_records
from exclosure.core.errors import ExclosureError
from exclosure.core.machine import history_folder
from exclosure.core.network import Network
from exclosure.core.project import Project
from exclosure.workflows.sandbox import refuse_inside_session


@dataclass(frozen=True)
class PastSession:
    """One session in a project."""

    record: nono_records.Record
    # Without this, nothing below can be trusted (HIS-3).
    unchanged: bool
    # What the session changed in the folders that a snapshot covers, if there is one.
    edits: list[nono_records.Change] | None
    # The sites that it tried to reach, or None if nono did not see them.
    visits: list[nono_records.Visit] | None


def past_sessions(project: Project) -> list[nono_records.Record]:
    """Return the records of the project's sessions, with the newest first."""
    refuse_inside_session("read the history")
    nono.require_nono()
    return nono_records.list_records(history_folder(), project.root)


def _network_sites(visits: list[nono_records.Visit]) -> list[nono_records.Visit]:
    """Keep only the network sites.

    On Linux, nono also records local IPC sockets, such as nscd's, that af_unix mediation refused.
    Those are not sites an agent reached over the network, so the history leaves them out.
    """
    return [visit for visit in visits if not visit.site.startswith("unix:")]


def describe_session(record: nono_records.Record) -> PastSession:
    store = history_folder()
    visits = _network_sites(nono_records.read_visits(record, store))
    return PastSession(
        record,
        nono_records.is_unchanged(record, store),
        nono_records.read_edits(record, store),
        visits if visits or nono.checks_connections(Network()) else None,
    )


def find_session(project: Project, number: int) -> nono_records.Record:
    """Return a session by its number in the list, where 1 is the newest."""
    records = past_sessions(project)
    if not 1 <= number <= len(records):
        raise ExclosureError(
            f"There is no session {number} in this project.", "Run 'exclosure history' to see the numbers."
        )
    return records[number - 1]
