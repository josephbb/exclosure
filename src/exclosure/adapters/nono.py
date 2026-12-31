"""Run a command in the nono sandbox. Only the files named nono*.py know how nono works."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Mapping, Sequence
from functools import cache
from pathlib import Path
from types import MappingProxyType
from urllib.parse import urlsplit

from exclosure.core.api_key import ApiKey, ModelKey
from exclosure.core.errors import ExclosureError
from exclosure.core.limits import Limits
from exclosure.core.network import ASK, LOCAL, NONE, OPEN, Network

# The oldest version that we have tested. 0.68.0 is too old: if an agent makes a link to one of
# the user's private files, a snapshot copies what is in that file.
MINIMUM_VERSION = (0, 84, 0)
# How many sessions nono keeps, for all projects together. It would otherwise keep about ten.
_SESSIONS_KEPT = 100
# Restoring never looks in folders with these names, so a snapshot must not either. Otherwise,
# their files would seem to be missing. Programs fill all of them.
_NOT_RESTORED = [".venv", "node_modules", "target", "__pycache__", ".DS_Store"]


# Read-only access to language tools. Without these, an agent could not run code.
_TOOL_GROUPS = ["python_runtime", "node_runtime", "nix_runtime", "git_config", "user_tools"]
# What languages need on Linux, but nono's groups leave out. R cannot start without its settings,
# which Ubuntu and Debian keep in /etc/R. The other two hold what a compiler needs. Many
# packages are compiled when they are installed.
_LINUX_TOOLS = [Path("/etc/R"), Path("/usr/include"), Path("/usr/libexec")]

# Where agenix and sops-nix put decrypted secrets on a Mac, in the user's temporary folder
# or in /run. nono lets every program read both, and does not know about these.
_DECRYPTED = ("agenix", "agenix.d", "secrets", "secrets.d")
# nono lets a program open every terminal of the user, and so read what they type in another
# window, such as a passphrase (AGT-27). It has no setting for this. The exception is for
# terminals that the program opens itself. It reaches its own through /dev/tty.
_OTHER_TERMINALS = (
    '(deny file-read-data file-write* (require-all (regex #"^/dev/ttys[0-9]+$") '
    '(require-not (extension "com.apple.sandbox.pty"))))'
)
# On Linux, a rule can only allow. These two groups of nono's allow the folder of terminals, among
# the basic files that every program needs. Exclosure allows the rest of them itself.
_BASIC_GROUPS = ["system_read_linux_core", "system_write_linux"]
# The last three are other names for the terminal where Exclosure runs. nono gives a session a
# terminal of its own, so a program that is left running must not reach the user's.
_TERMINALS = [Path("/dev/pts"), Path("/dev/stdin"), Path("/dev/stdout"), Path("/dev/stderr")]
# Linux keeps the memory that programs share here, for all of the user's programs at once.
_SHARED_MEMORY = Path("/dev/shm")  # noqa: S108  # nosec B108
# Any site, but through nono. With direct access, nono would also let a program use the local
# sockets of others. One is ssh-agent, which signs with the user's keys. Another is tmux, which
# runs any program outside the sandbox (AGT-28).
_ANY_SITE = ["*"]
# Port 0 stands for every port on this computer. OpenCode talks to itself through one that
# changes each time, so a limit cannot be the model's port alone. Only macOS accepts this.
_THIS_COMPUTER = {"open_port": [0]}
# nono asks the user in the terminal before it connects to a site that is not listed. Without an
# answer, it refuses. An agent waits about this long for a command.
_QUESTIONS = {
    "approval_backends": {"user": {"type": "terminal", "timeout_secs": 120}},
    "approval_defaults": {"backend": "user"},
}
# How to let nono use the parts of Linux that some distributions restrict.
ONE_TIME_SETUP = "https://exclosure.dev/explanation/limitations.html#advanced"
# The number of the setting that names the temporary folder. Python has no name for it.
_DARWIN_USER_TEMP_DIR = 65537


def require_nono() -> str:
    """Return nono's version, or stop unless it is one that works (AGT-5)."""
    path = shutil.which("nono")
    output = run_nono([path, "--version"]).stdout if path else ""
    version = re.search(r"(\d+)\.(\d+)\.(\d+)", output)
    if version is None or tuple(map(int, version.groups())) < MINIMUM_VERSION:
        needed = ".".join(map(str, MINIMUM_VERSION))
        raise ExclosureError(
            f"The agent needs nono {needed} or later, and this computer has {output.strip() or 'none'}.",
            "Install or update nono: https://nono.sh/docs",
            "AGT-5",
        )
    if sys.platform == "linux":
        _require_recent_linux()
    return f"nono {version[0]}"


def _require_recent_linux() -> None:
    """Stop if a program in the sandbox could empty files that it may only read (AGT-5).

    Linux can prevent this since version 6.2. The number alone does not settle it, because some
    distributions add newer abilities to an older Linux. nono lists what this one can do.
    """
    if "File truncation" not in run_nono(["nono", "setup", "--check-only"]).stdout:
        raise ExclosureError(
            "On this version of Linux, an agent could empty your sealed files.",
            "Use Linux 6.2 or later. To see what yours can do, run 'nono setup --check-only'.",
            "AGT-5",
        )


def write_profile(
    path: Path,
    readable: list[Path],
    writable: list[Path],
    program: Path,
    network: Network,
    keys: Sequence[ApiKey | ModelKey] = (),
    in_snapshot: Sequence[Path] = (),
    passed_on: Sequence[str] = (),
    settings: Mapping[str, str] = MappingProxyType({}),
    sockets: Sequence[Path] = (),
) -> None:
    """Describe what a sandboxed program can reach, and the variables that it receives.

    nono blocks everything in the home folder that is not listed here. That
    includes SSH keys, the login keychain, other projects and Exclosure's own
    settings. Of the user's variables, it passes on only those named here. A program can
    use local sockets only in the folders named for them.
    """
    # The program's temporary files are in the folders for sockets, and end with the session.
    not_in_snapshot = [str(path) for path in (*writable, *sockets) if path not in in_snapshot]
    profile = {
        "extends": "default",
        "meta": {"name": "exclosure", "version": "1.0.0"},
        "groups": {"include": _TOOL_GROUPS},
        # Python needs semaphores to work on several processor cores at once. This allows them
        # on macOS. For Linux, see _separate_shared_memory.
        "security": {"capability_elevation": False, "ipc_mode": "full"},
        "network": _key_rules(network, keys) if keys else _network_rules(network),
        "filesystem": {
            "read": [str(folder) for folder in (*readable, *_linux_tools())],
            "read_file": [str(program)],
            "allow": [str(folder) for folder in writable],
            "unix_socket_subtree_bind": [str(folder) for folder in sockets],
        },
        "workdir": {"access": "none"},
        "environment": {"allow_vars": list(passed_on), "set_vars": dict(settings)},
        "rollback": {"exclude_patterns": [*_NOT_RESTORED, *not_in_snapshot]},
    }
    if sys.platform == "darwin":
        profile["unsafe_macos_seatbelt_rules"] = [_OTHER_TERMINALS]
        _hide_decrypted_secrets(profile)
    else:
        # On Linux, a limit on network access does not cover local sockets.
        profile["linux"] = {"af_unix_mediation": "pathname"}
        if _isolates_network(network, keys):
            # A network namespace enforces the limit in the kernel, so a program cannot reach a
            # blocked address even by racing nono's own check (AGT-16). Its loopback keeps
            # OpenCode's own server reachable without opening a port to the computer. Without it,
            # nono could not hold a model's key, because it would refuse that server (KEY-5).
            profile["linux"]["isolate"] = {"network": True, "loopback": True}
        _close_terminals_on_linux(profile)
        if can_use_several_processes():
            _separate_shared_memory(profile)
    if keys:
        profile["credential_capture"] = {
            key.name: {"command": ["/bin/sh", "-c", key.command]} for key in keys
        }
    path.write_text(json.dumps(profile, indent=2) + "\n")


def _linux_tools() -> list[Path]:
    return [path for path in _LINUX_TOOLS if path.is_dir()] if sys.platform == "linux" else []


def _close_terminals_on_linux(profile: dict) -> None:
    """Allow what nono's basic groups do, except the user's terminals (AGT-27).

    A program still uses the terminal of its session, because it receives that one already open.
    Folders that a program could write to, such as /tmp, are left out too. nono would add them to
    each snapshot, and restoring one could then change files of other programs.
    """
    profile["groups"]["exclude"] = _BASIC_GROUPS
    for group in _BASIC_GROUPS:
        for access, paths in _paths_in_group(group).items():
            for path in paths:
                if path in _TERMINALS or not path.exists() or (path.is_dir() and access == "write"):
                    continue
                kind = access if path.is_dir() else f"{access}_file"
                profile["filesystem"].setdefault(kind, []).append(str(path))


def _separate_shared_memory(profile: dict) -> None:
    """Give the program shared memory of its own, which is empty and ends with it (AGT-29).

    Python keeps its semaphores there. In the real folder, a program could read and change the
    memory of others. nono also gives the program a /tmp of its own, and hides more local sockets.
    """
    profile["linux"].setdefault("isolate", {}).update(mounts=True, extra_masks=[str(_SHARED_MEMORY)])
    profile["filesystem"]["allow"].append(str(_SHARED_MEMORY))
    # A snapshot looks at the real folder, because nono makes it outside the sandbox.
    profile["rollback"]["exclude_patterns"].append(str(_SHARED_MEMORY))


def _paths_in_group(group: str) -> dict[str, list[Path]]:
    """Return the paths that one of nono's groups allows, for each kind of access."""
    answer = run_nono(["nono", "profile", "groups", group, "--json"]).stdout
    try:
        allowed = json.loads(answer)["allow"]
        paths = {access: [Path(item["expanded"]) for item in allowed[access]] for access in allowed}
    except (ValueError, KeyError, TypeError):
        paths = {}
    # Stop if nono's answer has changed. An unknown kind of access could allow the terminals.
    if not paths or not set(paths) <= {"read", "write"}:
        raise ExclosureError(
            f"Exclosure cannot tell what nono's group {group} allows.",
            "Update Exclosure. If that does not help, install nono 0.84.0.",
            "AGT-27",
        )
    return paths


def _hide_decrypted_secrets(profile: dict) -> None:
    """Block the folders that hold decrypted secrets (AGT-19).

    Only macOS needs this, because nono shares no folder that holds them on Linux.
    """
    temporary = Path(os.confstr(_DARWIN_USER_TEMP_DIR)).resolve()
    profile["filesystem"]["deny"] = [
        str(folder / name) for folder in (temporary, Path("/private/var/run")) for name in _DECRYPTED
    ]
    # The block goes by path, so renaming the folder above would get around it.
    profile["unsafe_macos_seatbelt_rules"].append(
        f"(deny file-write-unlink (literal {json.dumps(str(temporary))}))"
    )


def _key_rules(network: Network, keys: Sequence[ApiKey | ModelKey]) -> dict:
    """Have nono add each key to the requests to its address (KEY-1, KEY-2, KEY-5).

    nono runs the key's command and changes the requests outside the sandbox, so the program
    never holds the key. The key must not be in a variable, because on macOS a program can
    read the variables that any other program started with.
    """
    rules = _network_rules(network, keys)
    if network.access != OPEN:
        # nono cannot block the whole network and also hold a key. This list allows no more
        # than the limit does, because the caller leaves out any key that the limit excludes.
        sites = [*network.sites, *(urlsplit(key.address).hostname for key in keys)]
        rules |= {"block": False, "allow_domain": list(dict.fromkeys(sites))}
    return rules | {
        "credentials": [key.name for key in keys],
        "custom_credentials": {key.name: _credential(key) for key in keys},
    }


def _credential(key: ApiKey | ModelKey) -> dict:
    place = (
        {"inject_mode": "query_param", "query_param_name": key.parameter}
        if key.parameter
        else {
            "inject_mode": "header",
            "inject_header": key.header,
            "credential_format": "Bearer {}" if key.header.lower() == "authorization" else "{}",
        }
    )
    return {
        "upstream": key.address,
        "credential_key": f"cmd://{key.name}",
        # The program sees a stand-in here, which nono replaces.
        "env_var": key_variables(key)[1],
        **place,
    }


def key_variables(key: ApiKey | ModelKey) -> tuple[str, str]:
    """Return the variables that hold a local address for the key's site, and a stand-in for the key."""
    return f"{key.name.upper()}_BASE_URL", f"{key.name.upper()}_API_KEY"


def checks_connections(network: Network, keys: Sequence[ApiKey | ModelKey] = ()) -> bool:
    """Return whether every connection goes through nono, which then refuses direct ones."""
    return network.access != OPEN or sys.platform == "darwin" or _isolates_network(network, keys)


def _network_rules(network: Network, keys: Sequence[ApiKey | ModelKey] = ()) -> dict:
    """Describe what a program can reach through nono's proxy (AGT-16).

    On macOS the program keeps every local port, so OpenCode can reach its own server. On Linux a
    network namespace gives it a private loopback instead (see write_profile), so no host port is
    opened. On both, a program with a limit can still look up any address.
    """
    if network.access == NONE or not checks_connections(network, keys):
        return {"block": network.access == NONE}
    this_computer = _THIS_COMPUTER if sys.platform == "darwin" else {}
    if network.access == LOCAL:
        return {"block": True, **this_computer}
    sites = _ANY_SITE if network.access == OPEN else list(network.sites)
    questions = _QUESTIONS if network.access == ASK else {}
    return {"block": False, "allow_domain": sites, **this_computer, **questions}


def _isolates_network(network: Network, keys: Sequence[ApiKey | ModelKey] = ()) -> bool:
    """Return whether a program runs in a Linux network namespace (AGT-16, KEY-5).

    A limit needs one, and so does a session whose model's key nono holds. Otherwise, open access
    stays direct. A build (none) blocks every address without a namespace, because it opens no
    port to race against.
    """
    if sys.platform != "linux" or network.access == NONE:
        return False
    return network.access != OPEN or any(isinstance(key, ModelKey) for key in keys)


def can_isolate_network() -> bool:
    """Return whether this Linux lets nono create a network namespace.

    Ubuntu refuses until an administrator allows it. Trying it is more reliable than predicting it.
    """
    return _can_isolate("net")


@cache
def can_use_several_processes() -> bool:
    """Return whether code in the sandbox can use several processes that work together.

    On Linux, that takes shared memory of their own, which needs the same permission as a
    network namespace.
    """
    return sys.platform != "linux" or (_SHARED_MEMORY.is_dir() and _can_isolate("mounts"))


def _can_isolate(part: str) -> bool:
    command = ["nono", "--silent", "run", "--isolate", part, "--block-net", "--allow-cwd", "--", "true"]
    # An empty folder, because nono refuses to allow one that contains its own files.
    with tempfile.TemporaryDirectory() as folder:
        return run_nono(command, folder=Path(folder)).returncode == 0


def can_limit_resources() -> bool:
    """Return whether nono can limit memory and processes here. It relies on the Linux kernel."""
    return sys.platform == "linux"


def sandboxed(
    profile: Path, command: list[str], snapshot: bool = False, limits: Limits = Limits()
) -> list[str]:
    """Return the command line that runs a command inside the sandbox."""
    # Without --rollback-all, nono leaves out folders with common names, such as build.
    options = ["--rollback", "--rollback-all", "--no-rollback-prompt"] if snapshot else []
    options += ["--memory", limits.memory] if limits.memory else []
    options += ["--max-processes", str(limits.processes)] if limits.processes else []
    return [
        *(_through_systemd() if limits else []),
        "nono", "--silent", "run", "--profile", str(profile), "--no-diagnostics", *options, "--", *command,
    ]  # fmt: skip


def _through_systemd() -> list[str]:
    """Return the start of a command that Linux lets nono limit.

    nono can set a limit only in a part of the system that systemd manages for the user. A login
    over SSH is outside it. systemd-run starts the command inside, in the same terminal.
    """
    if sys.platform != "linux" or shutil.which("systemd-run") is None:
        return []
    # systemd-run needs this folder to find the user's systemd. nono must not see the variable.
    runtime = f"XDG_RUNTIME_DIR=/run/user/{os.getuid()}"
    options = ["--user", "--scope", "--quiet", "--property=Delegate=yes"]
    return ["/usr/bin/env", runtime, "systemd-run", *options, "/usr/bin/env", "-u", "XDG_RUNTIME_DIR"]


def store_settings(store: Path) -> dict[str, str]:
    """Return the variables that make nono keep its records and snapshots in this folder."""
    return {"XDG_STATE_HOME": str(store)}


def session_settings(trust: Path) -> dict[str, str]:
    """Return the variables that make nono check signatures with the key in this folder.

    nono then refuses to start unless the signed file matches. The settings are Exclosure's own,
    so this does not affect the user's other uses of nono.
    """
    settings = trust / "nono" / "config.toml"
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(f"[rollback]\nmax_sessions = {_SESSIONS_KEPT}\n")
    return {"XDG_CONFIG_HOME": str(trust)}


def run_nono(
    command: list[str], settings: Mapping[str, str] = MappingProxyType({}), folder: Path | None = None
) -> subprocess.CompletedProcess:
    """Run one of nono's commands outside a sandbox, and return what it said.

    A sandbox starts without the user's own settings for nono, so this leaves them out too.
    Otherwise, nono would look for its records of sandboxes in another place.
    """
    kept = {name: value for name, value in os.environ.items() if not name.startswith(("NONO_", "XDG_"))}
    return subprocess.run(
        command, cwd=folder, env={**kept, **settings}, capture_output=True, text=True,
        stdin=subprocess.DEVNULL, check=False,
    )  # fmt: skip
