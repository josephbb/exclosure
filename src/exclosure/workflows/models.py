"""Let agents use the user's models without being able to read their keys (KEY-5).

The keys stay in the user's own OpenCode settings, or in the environment file. nono asks
for one when the agent contacts its model, by running this file outside the sandbox.
"""

import shlex
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

from exclosure.adapters import nono, opencode
from exclosure.core.api_key import ModelKey
from exclosure.core.errors import ExclosureError
from exclosure.core.machine import Machine, agent_home, config_path, require_machine
from exclosure.core.network import OPEN, Network
from exclosure.workflows.sandbox import find_program, open_sandbox

# nono sends a key without encryption only to these.
_THIS_COMPUTER = ("127.0.0.1", "localhost")


def model_keys(machine: Machine, network: Network) -> tuple[list[ModelKey], list[str]]:
    """Return the keys that nono can hold in a session, and what is wrong with any others."""
    keys, problems = [], []
    variables = _read_env_file(machine.env_file) if machine.env_file else {}
    for provider in opencode.providers_with_keys(_user_settings(), variables):
        problem = _problem(provider, network)
        if problem:
            problems.append(f"The agent cannot use the models of {provider.name}. {problem}")
            continue
        # A number, because two providers must never share a name in nono's settings.
        name, module = f"model_{len(keys) + 1}", "exclosure.workflows.models"
        # With -I, Python ignores any code in the folder where the session runs.
        command = shlex.join([sys.executable, "-I", "-m", module, provider.name])
        keys.append(ModelKey(name, provider.name, provider.address, provider.header, command))
    for name in opencode.unused_keys(_user_settings(), variables):
        problems.append(
            f"{name} in {machine.env_file} is not used. Add its provider to OpenCode's settings, "
            f'with a "baseURL" and "apiKey": "{{env:{name}}}".'
        )
    return keys, [*problems, *_out_of_reach(network, keys)]


def _out_of_reach(network: Network, keys: list[ModelKey]) -> list[str]:
    """Explain which models on this computer a session on Linux cannot use.

    A session with a limit or a key has a network of its own there. It reaches this computer
    only through nono, which passes on requests only for a provider that has a key.
    """
    if sys.platform != "linux" or (network.access == OPEN and not keys):
        return []
    return [
        f"The agent cannot use the models of {name}. In OpenCode's settings, add \"apiKey\": \"none\" next "
        "to its address, so that nono passes on requests to it."
        for name, address in opencode.addresses_without_keys(_user_settings()).items()
        if urlsplit(address).hostname in _THIS_COMPUTER
    ]


def _problem(provider: opencode.Provider, network: Network) -> str:
    address = urlsplit(provider.address)
    local = address.hostname in _THIS_COMPUTER
    if not provider.key:
        return (
            "Its key was not found. Exclosure does not take keys from your shell's variables, because "
            'agents can read those. Put the key in a file, and use "apiKey": "{file:~/PATH}".'
        )
    if not provider.address:
        return 'Add its address to OpenCode\'s settings, as "baseURL".'
    if not local and address.scheme != "https":
        return "Its address must start with https:// or be on this computer, so that nobody can read the key."
    if not local and not network.allows(address.hostname or ""):
        return f"The network limit does not include {address.hostname}."
    if sys.platform == "linux" and not nono.can_isolate_network():
        return (
            "To keep its key from agents, this computer needs a one-time setup. See 'Isolating network "
            "access' at https://exclosure.dev/explanation/limitations.html. If you cannot do it, run "
            "'exclosure start auth login'. The agent can then read the key that you type there."
        )
    return ""


def print_model_key(name: str) -> None:
    """Print one key for nono, which reads it outside the sandbox."""
    machine = require_machine()
    variables = _read_env_file(machine.env_file) if machine.env_file else {}
    for provider in opencode.providers_with_keys(_user_settings(), variables):
        if provider.name == name:
            print(provider.key)


def agent_settings() -> Path:
    """Return the folder with the agent's copy of the user's OpenCode settings."""
    return agent_home() / "config" / "opencode"


def copy_settings(source: Path) -> None:
    """Give the agent a copy of a settings file, without the keys in it (KEY-4)."""
    _use_agent_home('mkdir -p "${1%/*}" && cat > "$1"', agent_settings() / source.name, _without_keys(source))


def needs_copy(source: Path) -> bool:
    copy = agent_settings() / source.name
    return not copy.is_file() or copy.read_text() != _without_keys(source)


def remove_copied_keys() -> None:
    """Take out any key that is in the agent's copy.

    Earlier versions of Exclosure copied the keys too.
    """
    for path in opencode.configuration_files(agent_settings()):
        if opencode.without_keys(path.read_text()) != path.read_text():
            text = opencode.without_keys(_use_agent_home('cat "$1"', path))
            _use_agent_home('cat > "$1"', path, text)
            print(f"Removed the models' keys from the agent's copy of {path.name}.")


def _without_keys(source: Path) -> str:
    opencode.read_configuration(source)  # Stop here if OpenCode could not read the file.
    return opencode.without_keys(source.read_text())


def _use_agent_home(script: str, path: Path, text: str = "") -> str:
    """Run a shell script on a file in the agent's home, and return what it prints.

    The sandbox does this, because an agent can put a link there that leads to one of the
    user's own files. From inside, such a file cannot be read or changed.
    """
    with open_sandbox([], [], find_program("sh"), agent_home(), {}) as sandbox:
        result = subprocess.run(
            sandbox.command(["-c", script, "sh", str(path)]),
            cwd=agent_home(), env=sandbox.environment, input=text, capture_output=True, text=True,
        )  # fmt: skip
    if result.returncode != 0:
        raise ExclosureError(
            f"The agent's settings could not be updated: {result.stderr.strip()}",
            f"If {path} is a link, an agent made it. Delete the link, then try again.",
            "AGT-20",
        )
    return result.stdout


def _user_settings() -> Path:
    return Path.home() / ".config" / "opencode"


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


if __name__ == "__main__":
    print_model_key(sys.argv[1])
