"""Settings for this computer, kept outside every project.

The file is ~/.config/exclosure/config.toml. Agents cannot read or change it.
"""

import json
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from exclosure.core.api_key import ApiKey
from exclosure.core.errors import ExclosureError
from exclosure.core.network import Network, parse_network


@dataclass(frozen=True)
class Machine:
    """Who signs on this computer, and how to start the agent."""

    signer_name: str
    signing_key: Path
    opencode: str = "opencode"
    env_file: Path | None = None
    # The user's names for models, such as strata = "strata/some-model".
    agents: dict[str, str] = field(default_factory=dict)
    # The most that any agent can reach. A project can only ask for less.
    network: Network = Network()
    # The API keys that a download can use.
    keys: dict[str, ApiKey] = field(default_factory=dict)


def config_path() -> Path:
    return Path.home() / ".config" / "exclosure" / "config.toml"


def agent_home() -> Path:
    """Return the one folder outside the project that agents can write to."""
    return Path.home() / ".local" / "share" / "exclosure" / "agent-home"


def build_home() -> Path:
    """Return the folder for builds' packages. Agents cannot write to it."""
    return Path.home() / ".local" / "share" / "exclosure" / "build-home"


def trust_folder() -> Path:
    """Return the folder for the key that nono signs with. Agents cannot read it."""
    return config_path().parent / "trust"


def history_folder() -> Path:
    """Return the place for nono's records and snapshots of agents' sessions, in all projects.

    Agents cannot read or change it.
    """
    return Path.home() / ".local" / "share" / "exclosure" / "history"


def sessions_folder() -> Path:
    """Return the folder for running sessions' files. Agents cannot change it."""
    return config_path().parent / "sessions"


def load_machine() -> Machine | None:
    """Return this computer's settings, or None before 'exclosure setup'."""
    path = config_path()
    if not path.is_file():
        return None
    try:
        with path.open("rb") as file:
            content = tomllib.load(file)
        signer, agent = content["signer"], content.get("agent", {})
        env_file = agent.get("env_file")
        return Machine(
            signer_name=signer["name"],
            signing_key=Path(signer["key"]).expanduser(),
            opencode=agent.get("opencode", "opencode"),
            env_file=Path(env_file).expanduser() if env_file else None,
            agents=dict(content.get("agents", {})),
            network=parse_network(content.get("network"), str(path)),
            keys={name: ApiKey(name, **table) for name, table in content.get("keys", {}).items()},
        )
    except (tomllib.TOMLDecodeError, KeyError, TypeError, AttributeError) as error:
        raise ExclosureError(
            f"{path} is not valid ({error}).",
            "Correct the file, or run 'exclosure setup' again.",
        ) from error


def require_machine() -> Machine:
    machine = load_machine()
    if machine is None:
        raise ExclosureError("This computer is not set up for Exclosure yet.", "Run 'exclosure setup'.")
    return machine


def require_key(name: str) -> ApiKey:
    keys = require_machine().keys
    if name not in keys:
        raise ExclosureError(
            f"There is no API key named {name}.",
            f"Set it up first: exclosure key add {name} SITE --command COMMAND --parameter NAME",
        )
    return keys[name]


def save_machine(machine: Machine) -> Path:
    """Write the settings. JSON strings are also valid TOML strings."""
    lines = [
        "# Exclosure settings for this computer. Agents cannot read this file.",
        "",
        "[signer]",
        f"name = {json.dumps(machine.signer_name)}",
        f"key = {json.dumps(str(machine.signing_key))}",
        "",
        "[agent]",
        f"opencode = {json.dumps(machine.opencode)}",
    ]
    if machine.env_file:
        lines.append(f"env_file = {json.dumps(str(machine.env_file))}")
    if machine.agents:
        lines += ["", "[agents]"]
        lines += [f"{json.dumps(name)} = {json.dumps(model)}" for name, model in machine.agents.items()]
    lines += ["", *machine.network.to_toml()]
    for key in machine.keys.values():
        lines += ["", *key.to_toml()]
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n")
    path.chmod(0o600)
    return path
