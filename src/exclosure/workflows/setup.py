"""Prepare this computer, and say which parts are ready."""

import shutil
import subprocess
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

from exclosure.adapters import nono, opencode
from exclosure.core import signing
from exclosure.core.errors import ExclosureError
from exclosure.core.machine import Machine, agent_home, load_machine, save_machine
from exclosure.workflows.sandbox import open_sandbox

Confirm = Callable[[str], bool]


@dataclass(frozen=True)
class Part:
    """One thing that Exclosure needs, and what is wrong with it, if anything."""

    name: str
    detail: str
    next_step: str = ""

    @property
    def ready(self) -> bool:
        return not self.next_step


def set_up_computer(machine: Machine, opencode_path: str | None, confirm: Confirm) -> list[Part]:
    """Set up as much as possible, save the settings, and report on each part."""
    parts = [_check_program("git"), _check_program("uv"), _prepare_key(machine)]
    parts.append(_part("Sandbox", nono.require_nono))

    def find_agent() -> str:
        nonlocal machine
        program = opencode_path or opencode.find_opencode(machine.opencode)
        version = opencode.opencode_version(program)
        machine = replace(machine, opencode=program)
        return f"OpenCode {version} ({program})"

    parts.append(_part("Agent", find_agent))
    save_machine(machine)
    parts.append(_part("Models", lambda: _prepare_models(machine, confirm)))
    return parts


def _part(name: str, prepare: Callable[[], str]) -> Part:
    """Prepare one part, so that a problem with it does not stop the others."""
    try:
        return Part(name, prepare())
    except ExclosureError as error:
        return Part(name, error.message, error.next_step)


def _check_program(name: str) -> Part:
    path = shutil.which(name)
    return Part(name, path) if path else Part(name, "Not installed.", f"Install {name}.")


def _prepare_key(machine: Machine) -> Part:
    """Create the key if needed. Without a key there is nothing to save, so errors stop setup."""
    key, saved = machine.signing_key, load_machine()
    if not key.exists():
        _create_key(key)
    if saved is None or saved.signing_key != key:
        # Signing something now shows any problem before there is data to seal.
        signing.sign(b"Exclosure setup test\n", key)
    return Part("Signing key", str(key))


def _create_key(path: Path) -> None:
    print(f"Creating a signing key at {path}.")
    print("Choose a passphrase. You will type it each time you seal data.")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    result = subprocess.run(
        ["ssh-keygen", "-q", "-t", "ed25519", "-C", "exclosure signing key", "-f", str(path)]
    )
    if result.returncode != 0:
        raise ExclosureError("The key was not created.", "Run 'exclosure setup' again.", "SIG-1")


def _prepare_models(machine: Machine, confirm: Confirm) -> str:
    """Offer the user's OpenCode settings to the agent, then list its models."""
    agent_folder = agent_home() / "config" / "opencode"
    _copy_configuration(Path.home() / ".config" / "opencode", agent_folder, confirm)
    configurations = [
        opencode.read_configuration(path) for path in opencode.configuration_files(agent_folder)
    ]

    models = list_models(machine)
    if not models:
        raise ExclosureError(
            "The agent has no models.", "Sign in to one: in a project, run 'exclosure start auth login'."
        )
    default = next((content["model"] for content in configurations if content.get("model")), None)
    if default and default not in models:
        raise ExclosureError(
            f"The default model, {default}, is not available, so OpenCode would use another one.",
            "Start the model's server if it has one, or change the default in OpenCode's settings.",
        )
    return f"{len(models)} available" + (f", starting with {default}" if default else "")


def _copy_configuration(source: Path, destination: Path, confirm: Confirm) -> None:
    for path in opencode.configuration_files(source):
        opencode.read_configuration(path)  # Stop here if OpenCode could not read the file.
        copy = destination / path.name
        if copy.is_file() and copy.read_bytes() == path.read_bytes():
            continue
        question = "Update the agent's copy of" if copy.exists() else "Give the agent a copy of"
        if confirm(f"{question} {path}? The agent can read any API keys in it."):
            destination.mkdir(parents=True, exist_ok=True)
            shutil.copy(path, copy)


def list_models(machine: Machine) -> list[str]:
    """Ask OpenCode for its models, inside the sandbox as in a real session.

    An agent can change its own settings, so they must not be used outside the sandbox.
    """
    program, *arguments = opencode.opencode_command(machine.opencode, ["models"])
    with (
        tempfile.TemporaryDirectory(dir=Path.home(), prefix=".exclosure-setup-") as folder,
        open_sandbox(
            [Path(folder)],
            [],
            Path(program).resolve(),
            agent_home(),
            opencode.OPENCODE_SETTINGS,
            machine,
            machine.network,
        ) as sandbox,
    ):
        result = subprocess.run(
            sandbox.command(arguments), cwd=folder, env=sandbox.environment,
            capture_output=True, text=True, stdin=subprocess.DEVNULL,
        )  # fmt: skip
    if result.returncode != 0:
        raise ExclosureError(
            "OpenCode could not list its models inside the sandbox.",
            "Run 'nono setup --check-only' to look for a problem with the sandbox.",
        )
    return [line.strip() for line in result.stdout.splitlines() if "/" in line]
