"""Find the agents running on this computer, and say which are protected (AGT-13)."""

from dataclasses import dataclass
from pathlib import Path

from exclosure.adapters import nono
from exclosure.adapters.processes import Process, running_processes, with_descendants, working_folder
from exclosure.core.machine import sessions_folder

# Agents that people run in a terminal. An agent with another name is not found.
_AGENT_PROGRAMS = {"opencode", "opencode-cli", "claude", "codex"}


@dataclass(frozen=True)
class Session:
    """A program that is running in the sandbox, or an agent that is not."""

    process: Process
    folder: Path | None
    protected: bool
    # Without Exclosure watching, nothing checks the sealed data when the session ends.
    watched: bool = True
    # The program and everything that it started.
    process_ids: tuple[int, ...] = ()

    def is_in(self, root: Path) -> bool:
        return self.folder is not None and self.folder.is_relative_to(root)


def running_sessions() -> list[Session]:
    """Return the protected sessions, then the agents outside the sandbox."""
    processes = running_processes()
    protected = {
        number for number, process in processes.items() if nono.is_sandbox(process.command, sessions_folder())
    }
    agents = {number for number, process in processes.items() if process.program in _AGENT_PROGRAMS}
    sessions = [
        Session(
            processes[number],
            working_folder(processes[number]),
            protected=True,
            # When Exclosure ends before its session does, process 1 adopts the session.
            watched=processes[number].parent != 1,
            process_ids=tuple(with_descendants(number, processes)),
        )
        for number in sorted(protected)
    ]
    outside = [
        Session(processes[number], working_folder(processes[number]), protected=False)
        for number in sorted(agents)
        if not _ancestors(number, processes) & protected and not _is_helper(processes[number], processes)
    ]
    return sessions + outside


def _is_helper(process: Process, processes: dict[int, Process]) -> bool:
    """Return whether another copy of the same agent started this one."""
    names = {processes[number].program for number in _ancestors(process.id, processes) if number in processes}
    return process.program in names


def _ancestors(number: int, processes: dict[int, Process]) -> set[int]:
    found: set[int] = set()
    while number in processes and processes[number].parent not in found:
        number = processes[number].parent
        found.add(number)
    return found
