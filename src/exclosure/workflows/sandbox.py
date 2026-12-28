"""Prepare and test the sandbox: what a program can reach, and the settings it receives."""

import os
import shutil
import subprocess
import tempfile
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from exclosure.adapters import nono
from exclosure.core.errors import ExclosureError
from exclosure.core.machine import Machine, config_path, sessions_folder
from exclosure.core.network import OPEN, Network, strictest
from exclosure.core.project import Project

# Set inside a session, so that Exclosure can tell that an agent is calling it.
SESSION_VARIABLE = "EXCLOSURE_SESSION"

# Everything else is left out. In particular, SSH_AUTH_SOCK would let an agent sign
# with the user's keys, and Git tokens would let it change the outside copy (AGT-3, AGT-4).
_PASSED_ON = {
    "HOME", "USER", "LOGNAME", "SHELL", "PATH", "PWD", "TERM", "COLORTERM", "TERM_PROGRAM",
    "TERM_PROGRAM_VERSION", "LANG", "TZ", "TMPDIR", "EDITOR", "VISUAL", "NO_COLOR",
    "SSL_CERT_FILE", "NIX_SSL_CERT_FILE",
}  # fmt: skip

# The sandbox refuses a connection at once, so waiting this long means that it did not.
_SECONDS_TO_CONNECT = 5


@dataclass(frozen=True)
class Sandbox:
    """A prepared sandbox for one program."""

    profile: Path
    program: Path
    environment: dict[str, str]
    settings: Mapping[str, str]
    network: Network

    def command(self, arguments: list[str]) -> list[str]:
        """Return the command line that runs the program with these arguments."""
        # The settings are applied inside the sandbox, because nono reads some of the
        # same variables.
        settings = [f"{name}={value}" for name, value in self.settings.items()]
        return nono.sandboxed(self.profile, ["/usr/bin/env", *settings, str(self.program), *arguments])


@contextmanager
def open_sandbox(
    readable: list[Path],
    writable: list[Path],
    program: Path,
    home: Path,
    settings: Mapping[str, str],
    machine: Machine | None = None,
    network: Network = Network(),
) -> Iterator[Sandbox]:
    """Prepare a sandbox for one program.

    The program can also write to the home given here, where it keeps its caches. It
    receives API keys only if it is given the machine's settings.
    """
    nono.require_nono()
    home.mkdir(parents=True, exist_ok=True)
    sessions_folder().mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="session-", dir=sessions_folder()) as folder:
        profile = Path(folder) / "profile.json"
        nono.write_profile(profile, readable, [*writable, home], program, network)
        yield Sandbox(profile, program, passed_on(machine), {**_home_settings(home), **settings}, network)


def agent_network(project: Project, machine: Machine | None) -> Network:
    """Return what an agent, or code that it wrote, can reach in this project."""
    return strictest(machine.network if machine else Network(), project.network)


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
        nono.sandboxed(sandbox.profile, ["/bin/sh", "-c", script, "probe", *paths]),
        cwd=folder, env=sandbox.environment, capture_output=True, text=True, stdin=subprocess.DEVNULL,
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
    if sandbox.network.access != OPEN:
        _check_network_limit(sandbox, folder)


def _check_network_limit(sandbox: Sandbox, folder: Path) -> None:
    """Try to get past the limit on network access, and stop unless that is refused (AGT-5)."""
    # This address is reserved for examples, so nobody is contacted if the limit fails.
    script = "exec 3<>/dev/tcp/192.0.2.1/443"
    try:
        errors = subprocess.run(
            nono.sandboxed(sandbox.profile, ["/bin/bash", "-c", script]),
            cwd=folder, env=sandbox.environment, capture_output=True, text=True,
            stdin=subprocess.DEVNULL, timeout=_SECONDS_TO_CONNECT,
        ).stderr  # fmt: skip
    except subprocess.TimeoutExpired:
        errors = ""  # It was still trying to connect, so nothing refused it.
    if "not permitted" not in errors:
        raise ExclosureError(
            "The sandbox does not limit network access.",
            "Update nono, or allow open access with 'exclosure network open'.",
            "AGT-5",
        )


def passed_on(machine: Machine | None) -> dict[str, str]:
    """Return the user's environment variables that a sandboxed program may receive."""
    available = dict(os.environ)
    if machine and machine.env_file:
        available |= _read_env_file(machine.env_file)
    return {
        name: value
        for name, value in available.items()
        if name in _PASSED_ON or name.startswith("LC_") or (machine and name.endswith("_API_KEY"))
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


def _read_env_file(path: Path) -> dict[str, str]:
    """Read lines such as NAME=value or export NAME="value"."""
    try:
        lines = path.read_text().splitlines()
    except OSError as error:
        raise ExclosureError(
            f"Cannot read the agent's environment file {path}.", f"Correct env_file in {config_path()}."
        ) from error
    pairs = (line.strip().removeprefix("export ").split("=", 1) for line in lines if "=" in line)
    return {
        name.strip(): value.strip().strip("\"'") for name, value in pairs if not name.lstrip().startswith("#")
    }
