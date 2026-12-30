"""Run, list and stop programs. Only this file knows ps and lsof."""

import os
import signal
import subprocess
import threading
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from exclosure.core.errors import ExclosureError

# How long a program has to stop by itself when its window closes.
_SECONDS_TO_STOP = 5


@dataclass(frozen=True)
class Process:
    """A running program."""

    id: int
    parent: int
    started: datetime
    program: str
    command: str


def running_processes() -> dict[int, Process]:
    """Return the running programs by process ID."""
    # The program and the command can both contain spaces, so each needs its own call.
    commands = dict(_split(line, 1) for line in _ps("pid", "command"))
    found = {}
    for line in _ps("pid", "ppid", "lstart", "comm"):
        number, parent, *date, program = _split(line, 7)
        if number in commands:  # It may have ended between the two calls.
            started = datetime.strptime(" ".join(date), "%a %b %d %H:%M:%S %Y")
            found[int(number)] = Process(
                int(number), int(parent), started, Path(program).name, commands[number]
            )
    return found


def with_descendants(number: int, processes: dict[int, Process]) -> list[int]:
    """Return a program's ID, then the IDs of everything that it started."""
    found = [number]
    for parent in found:  # The list grows while we read it.
        found += [process.id for process in processes.values() if process.parent == parent]
    return found


def working_folder(process: Process) -> Path | None:
    """Return the folder that a program works in, if this computer tells us."""
    with suppress(OSError):
        return Path(f"/proc/{process.id}/cwd").readlink()  # Only Linux has this.
    try:
        result = subprocess.run(
            ["lsof", "-a", "-d", "cwd", "-p", str(process.id), "-Fn"],
            capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False,
        )  # fmt: skip
    except OSError:
        return None
    names = [line[1:] for line in result.stdout.splitlines() if line.startswith("n/")]
    return Path(names[0]) if names else None


def _split(line: str, times: int) -> list[str]:
    return line.split(None, times)


def _ps(*columns: str) -> list[str]:
    # Each column needs its own -o. In "pid=,comm=", Linux takes all that follows the first = as a title.
    options = [option for column in columns for option in ("-o", f"{column}=")]
    try:
        result = subprocess.run(
            ["ps", "-axww", *options],
            capture_output=True, text=True, stdin=subprocess.DEVNULL,
            env={**os.environ, "LC_ALL": "C"}, check=False,  # Gives dates in English.
        )  # fmt: skip
    except OSError as error:
        raise ExclosureError("Cannot list the running programs.", "Install ps.", "AGT-13") from error
    if result.returncode != 0:
        raise ExclosureError(
            f"Cannot list the running programs: {result.stderr.strip()}",
            "Run this in an ordinary terminal.",
            "AGT-13",
        )
    # A program that is ending can have no command, and then its line is too short.
    needed = len(columns) + (4 if "lstart" in columns else 0)  # A date has five words.
    return [line for line in result.stdout.splitlines() if len(line.split()) >= needed]


def run_in_terminal(command: list[str], cwd: Path, environment: dict[str, str]) -> int:
    """Run a command in this terminal until it ends or the terminal closes.

    The command handles Ctrl+C itself. Otherwise, Ctrl+C would also stop Exclosure
    before the final check. If the terminal closes, the command must stop too, or the
    program would keep working with nobody watching and no final check.
    """
    process = None
    asked_to_stop = False

    def stop(*_: object) -> None:
        nonlocal asked_to_stop
        asked_to_stop = True
        if process:
            process.terminate()
            timer = threading.Timer(_SECONDS_TO_STOP, _force_stop, [process])
            timer.daemon = True  # Do not make Exclosure wait for it.
            timer.start()

    handlers = {signal.SIGINT: lambda *_: None, signal.SIGHUP: stop, signal.SIGTERM: stop}
    earlier = {number: signal.signal(number, handler) for number, handler in handlers.items()}
    try:
        process = subprocess.Popen(command, cwd=cwd, env=environment)
        if asked_to_stop:  # The signal came before there was a process to stop.
            stop()
        return process.wait()
    finally:
        for number, handler in earlier.items():
            signal.signal(number, handler)


def _force_stop(process: subprocess.Popen) -> None:
    """Stop a command that ignored the request, and everything that it started."""
    if process.poll() is not None:
        return
    for number in with_descendants(process.pid, running_processes()):
        with suppress(ProcessLookupError):
            os.kill(number, signal.SIGKILL)
