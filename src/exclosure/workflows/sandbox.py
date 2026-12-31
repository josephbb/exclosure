"""Prepare and test the sandbox: what a program can reach, and the settings it receives."""

import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path

from exclosure.adapters import nono
from exclosure.colors import RED, colored
from exclosure.core.api_key import ApiKey, ModelKey
from exclosure.core.errors import ExclosureError
from exclosure.core.limits import Limits
from exclosure.core.machine import Machine, sessions_folder
from exclosure.core.network import Network, strictest
from exclosure.core.project import Project

# Set inside a session, so that Exclosure can tell that an agent is calling it.
SESSION_VARIABLE = "EXCLOSURE_SESSION"

# Everything else is left out. In particular, SSH_AUTH_SOCK would let an agent sign with
# the user's keys, and Git tokens would let it change the outside copy (AGT-3, AGT-4).
# An agent does not receive API keys either. nono holds those of its models (KEY-5).
_PASSED_ON = (
    "HOME", "USER", "LOGNAME", "SHELL", "PATH", "PWD", "TERM", "COLORTERM", "TERM_PROGRAM",
    "TERM_PROGRAM_VERSION", "LANG", "TZ", "TMPDIR", "EDITOR", "VISUAL", "NO_COLOR",
    "SSL_CERT_FILE", "NIX_SSL_CERT_FILE", "LC_*",
)  # fmt: skip

# The path of a socket can have only about 100 characters. The folders in here get random names.
_SHORT_FOLDER = "/tmp"  # noqa: S108  # nosec B108

# The sandbox refuses a connection at once, so waiting this long means that it did not.
_SECONDS_TO_CONNECT = 5

# The exit code of a program that something else stopped.
_STOPPED = 137


@dataclass(frozen=True)
class Sandbox:
    """A prepared sandbox for one program."""

    profile: Path
    program: Path
    environment: dict[str, str]
    # Whether every connection must go through nono.
    checks_connections: bool
    # Where the program looks for others, if not where the user does.
    search_path: str | None = None
    limits: Limits = Limits()

    def command(self, arguments: list[str], snapshot: bool = False) -> list[str]:
        """Return the command line that runs the program with these arguments."""
        command = [str(self.program), *arguments]
        if self.search_path:
            # A profile cannot set PATH, and nono must not receive this one. An agent can write
            # to the first folder on it, and could put a program there named nono.
            command = ["/usr/bin/env", f"PATH={self.search_path}", *command]
        return self.around(command, snapshot)

    def around(self, command: list[str], snapshot: bool = False) -> list[str]:
        """Return the command line that runs another command in the same sandbox."""
        return nono.sandboxed(self.profile, command, snapshot, self.limits)


@contextmanager
def open_sandbox(
    readable: list[Path],
    writable: list[Path],
    program: Path,
    home: Path,
    settings: Mapping[str, str],
    network: Network = Network(),
    keys: Sequence[ApiKey | ModelKey] = (),
    in_snapshot: Sequence[Path] = (),
    limits: Limits = Limits(),
) -> Iterator[Sandbox]:
    """Prepare a sandbox for one program.

    The program can also write to the home given here, where it keeps its caches. nono adds
    the keys to its requests, and the program does not receive them. A snapshot covers only the
    folders named for it.
    """
    nono.require_nono()
    home.mkdir(parents=True, exist_ok=True)
    sessions_folder().mkdir(parents=True, exist_ok=True)
    with (
        tempfile.TemporaryDirectory(prefix="session-", dir=sessions_folder()) as folder,
        # The program's own temporary folder is the only place where it can use local sockets.
        tempfile.TemporaryDirectory(prefix="exclosure-", dir=_SHORT_FOLDER, ignore_cleanup_errors=True) as sockets,
    ):
        profile, temporary = Path(folder) / "profile.json", Path(sockets).resolve()
        variables = {**_home_settings(home), **_temporary_settings(temporary), **settings}
        search_path = variables.pop("PATH", None)
        nono.write_profile(
            profile, readable, [*writable, home], program, network, keys, in_snapshot, _PASSED_ON, variables,
            [temporary],
        )  # fmt: skip
        checked = nono.checks_connections(network, keys)
        yield Sandbox(profile, program, passed_on(), checked, search_path, limits)


def agent_network(project: Project, machine: Machine | None) -> Network:
    """Return what an agent, or code that it wrote, can reach in this project."""
    return strictest(machine.network if machine else Network(), project.network)


def usable_limits(project: Project) -> Limits:
    """Return the project's limits, or none if this computer cannot apply them (LIM-2)."""
    limits = project.limits
    if limits and not nono.can_limit_resources():
        print(
            f"{colored('Warning:', RED)} this project's limits do not apply on this computer: {limits}.\n"
            "nono can limit these only on Linux.\n"
        )
        return Limits()
    return limits


def inside_session() -> bool:
    return bool(os.environ.get(SESSION_VARIABLE))


def refuse_inside_session(action: str) -> None:
    if inside_session():
        raise ExclosureError(
            f"An agent session cannot {action}.", "Ask the user to do it in their own terminal.", "AGT-1"
        )


def find_program(name: str) -> Path:
    path = shutil.which(name)
    if path is None:
        raise ExclosureError(f"Cannot find the program {name}.", "Check its name or give its full path.")
    return Path(path).resolve()


def check_sandbox(
    sandbox: Sandbox, folder: Path, allowed: Path, protected: list[Path], sealed: list[Path]
) -> None:
    """Try to break the protections, and stop if that works (AGT-5).

    The sandbox's rules depend on where the project is. In /tmp, for example, nono
    allows writing. Trying it is more reliable than predicting it.
    """
    probe = f".exclosure-probe-{uuid.uuid4().hex}"
    new_files = [path / probe for path in protected if path.is_dir()]
    # Opening a file to append changes nothing, even if it succeeds.
    script = 'for path in "$@"; do if { : >> "$path"; } 2>/dev/null; then echo "$path"; fi; done'
    paths = map(str, [allowed / probe, *new_files, *sealed[:1]])
    result = subprocess.run(
        sandbox.around(["/bin/sh", "-c", script, "probe", *paths]),
        cwd=folder, env=sandbox.environment, capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False,
    )  # fmt: skip
    opened = [Path(line) for line in result.stdout.splitlines() if line.startswith("/")]
    for path in (allowed / probe, *new_files):
        path.unlink(missing_ok=True)

    if allowed / probe not in opened:
        raise ExclosureError(
            f"The sandbox did not start: {result.stderr.strip() or 'no reason given'}",
            "Run 'nono setup --check-only' to look for a problem.",
            "AGT-5",
        )
    if len(opened) > 1:
        names = ", ".join(str(path.parent) for path in opened if path != allowed / probe)
        raise ExclosureError(
            f"The sandbox does not protect {names}.",
            "Move the project to an ordinary folder in your home folder, not a temporary one.",
            "AGT-5",
        )
    if sandbox.checks_connections:
        _check_direct_connection(sandbox, folder)


def explain_early_end(exit_code: int) -> None:
    """Say why a program in the sandbox may have been stopped, because nono does not always do so."""
    if sys.platform == "linux" and exit_code == _STOPPED:
        print(
            "\nThe program was stopped early. It may have used too much memory. Or a service on this computer, "
            "such as Docker, was updated: nono then stops the sandbox to keep the service out of reach. "
            "You can start again."
        )


def _check_direct_connection(sandbox: Sandbox, folder: Path) -> None:
    """Try to connect without nono, and stop unless that is refused (AGT-5)."""
    # This address is reserved for examples, so nobody is contacted if the check fails.
    script = "exec 3<>/dev/tcp/192.0.2.1/443"
    try:
        errors = subprocess.run(
            sandbox.around(["/bin/bash", "-c", script]),
            cwd=folder, env={**sandbox.environment, "LC_ALL": "C"},  # Gives the reason in English.
            capture_output=True, text=True,
            stdin=subprocess.DEVNULL, timeout=_SECONDS_TO_CONNECT, check=False,
        ).stderr  # fmt: skip
    except subprocess.TimeoutExpired:
        errors = ""  # It was still trying to connect, so nothing refused it.
    # macOS denies the socket itself ("not permitted"). On Linux the network namespace has no
    # route, so the same attempt is "unreachable" (see write_profile). Either one means refused.
    refusals = ("not permitted",) if sys.platform == "darwin" else ("not permitted", "unreachable")
    if not any(refusal in errors for refusal in refusals):
        raise ExclosureError(
            "The sandbox allows connections that nono does not check.",
            "Install the newest nono: https://nono.sh/docs",
            "AGT-5",
        )


def passed_on() -> dict[str, str]:
    """Return the user's environment variables that a sandboxed program may receive.

    nono enforces this. It also receives no others itself, because one of them could turn off
    its checks, and because on macOS an agent can read the variables of a running program.
    """
    return {
        name: value
        for name, value in os.environ.items()
        if any(fnmatchcase(name, allowed) for allowed in _PASSED_ON)
    }


def _temporary_settings(folder: Path) -> dict[str, str]:
    """Return the variables that make a program use this folder for files that it needs only briefly."""
    return {
        "TMPDIR": str(folder),
        "TMPPREFIX": str(folder / "zsh"),  # zsh does not use TMPDIR for the text after "<<".
        # OpenCode runs commands through a helper, which would use a folder that all copies of
        # OpenCode share. Without a place for it, each session's first command waits 20 seconds.
        "OPENCODE_PTY_SOCKET_DIR": str(folder),
    }


def _home_settings(home: Path) -> dict[str, str]:
    """Return the variables that give a program its own places to keep files."""
    return {
        SESSION_VARIABLE: "1",
        # An agent gets its own settings and history. It cannot see the user's, which
        # hold passwords, or leave a plugin there that runs later without a sandbox.
        "XDG_CONFIG_HOME": str(home / "config"),
        "XDG_DATA_HOME": str(home / "data"),
        "XDG_STATE_HOME": str(home / "state"),
        "XDG_CACHE_HOME": str(home / "cache"),
        "MPLCONFIGDIR": str(home / "cache" / "matplotlib"),
        # PyMC compiles its models here. Its usual place is in the user's home folder.
        "PYTENSOR_FLAGS": f"base_compiledir={home / 'cache' / 'pytensor'}",
        "GIT_OPTIONAL_LOCKS": "0",  # Lets 'git status' work while .git is read-only.
    }
