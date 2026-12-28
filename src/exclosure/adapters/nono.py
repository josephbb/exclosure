"""Run a command in the nono sandbox. Only this file knows how nono works."""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from exclosure.core.errors import ExclosureError
from exclosure.core.network import LISTED, NONE, OPEN, Network

# The oldest version that we have tested.
MINIMUM_VERSION = (0, 68, 0)

# Read-only access to language tools. Without these, an agent could not run code.
_TOOL_GROUPS = ["python_runtime", "node_runtime", "nix_runtime", "git_config", "user_tools"]


def require_nono() -> str:
    """Return nono's version, or stop unless it is one that works (AGT-5)."""
    path = shutil.which("nono")
    output = _run([path, "--version"]).stdout if path else ""
    version = re.search(r"(\d+)\.(\d+)\.(\d+)", output)
    if version is None or tuple(map(int, version.groups())) < MINIMUM_VERSION:
        needed = ".".join(map(str, MINIMUM_VERSION))
        raise ExclosureError(
            f"The agent needs nono {needed} or later, and this computer has {output.strip() or 'none'}.",
            "Install or update nono: https://nono.sh/docs",
            "AGT-5",
        )
    return f"nono {version[0]}"


def write_profile(
    path: Path, readable: list[Path], writable: list[Path], program: Path, network: Network
) -> None:
    """Describe what a sandboxed program can reach.

    nono blocks everything in the home folder that is not listed here. That
    includes SSH keys, the login keychain, other projects and Exclosure's own
    settings.
    """
    profile = {
        "extends": "default",
        "meta": {"name": "exclosure", "version": "1.0.0"},
        "groups": {"include": _TOOL_GROUPS},
        # Python needs semaphores ("full") to work on several processor cores at once.
        "security": {"capability_elevation": False, "ipc_mode": "full"},
        "network": _network_rules(network),
        "filesystem": {
            "read": [str(folder) for folder in readable],
            "read_file": [str(program)],
            "allow": [str(folder) for folder in writable],
        },
        "workdir": {"access": "none"},
    }
    path.write_text(json.dumps(profile, indent=2) + "\n")


def _network_rules(network: Network) -> dict:
    """Describe a limit. On macOS, a program can still look up any address (AGT-16)."""
    if network.access in (OPEN, NONE):
        return {"block": network.access == NONE}
    if sys.platform != "darwin":
        raise ExclosureError(
            "Exclosure can limit network access only on macOS.",
            "Use open access, or run this project on a Mac.",
            "AGT-16",
        )
    # Port 0 stands for every port on this computer. OpenCode talks to itself through
    # one that changes each time, so the limit cannot be the model's port alone.
    this_computer = {"open_port": [0]}
    if network.access == LISTED:
        return {"block": False, "allow_domain": list(network.sites), **this_computer}
    return {"block": True, **this_computer}


def sandboxed(profile: Path, command: list[str]) -> list[str]:
    """Return the command line that runs a command inside the sandbox."""
    return [
        "nono", "--silent", "run", "--profile", str(profile), "--no-diagnostics", "--", *command,
    ]  # fmt: skip


def is_sandbox(command: str, profiles: Path) -> bool:
    """Return whether a running command is a sandbox with a profile from this folder."""
    # The command is one string, and the folder's name may contain spaces.
    return command.startswith(f"{' '.join(sandboxed(profiles, [])[:5])}/")


def _run(command: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(command, capture_output=True, text=True, stdin=subprocess.DEVNULL)
