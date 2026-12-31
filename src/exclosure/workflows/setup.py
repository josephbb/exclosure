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
from exclosure.workflows.models import agent_settings, copy_settings, model_keys, needs_copy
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
    parts.append(_part("Sandbox", _check_nono))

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


def _check_nono() -> str:
    version = nono.require_nono()
    if not nono.can_use_several_processes():
        print(
            "Warning: on this computer, code cannot use several processes at once, as PyMC does, until a "
            f"one-time setup: {nono.ONE_TIME_SETUP}"
        )
    return version


def _check_program(name: str) -> Part:
    path = shutil.which(name)
    return Part(name, path) if path else Part(name, "Not installed.", f"Install {name}.")


def _prepare_key(machine: Machine) -> Part:
    """Create the key if needed. Without a key there is nothing to save, so errors stop setup."""
    key, saved = machine.signing_key, load_machine()
    created = not key.exists()
    if created:
        _create_key(key)
        print("Now type it once more, from where you saved it.")
    if created or saved is None or saved.signing_key != key:
        try:
            # Signing something now shows any problem before there is data to seal.
            signing.sign(b"Exclosure setup test\n", key)
        except BaseException:
            if created:  # Nothing uses this key yet, and the user cannot open it.
                key.unlink()
                key.with_name(f"{key.name}.pub").unlink(missing_ok=True)
                print("That did not open the new key, so Exclosure removed it.")
            raise
    signing.public_key_of(key)  # Refuses a weak key that an earlier version accepted.
    return Part("Signing key", str(key))


def _create_key(path: Path) -> None:
    print(f"Creating a signing key at {path}.")
    print("Choose a passphrase. You will type it each time you seal data or approve code.")
    print("Save it somewhere safe now, such as a password manager. Nobody can recover it for you.")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    result = subprocess.run(
        ["ssh-keygen", "-q", "-t", "ed25519", "-C", "exclosure signing key", "-f", str(path)], check=False
    )
    if result.returncode != 0:
        raise ExclosureError("The key was not created.", "Run 'exclosure setup' again.", "SIG-1")


def _prepare_models(machine: Machine, confirm: Confirm) -> str:
    """Offer the user's OpenCode settings to the agent, then list its models."""
    _offer_settings(Path.home() / ".config" / "opencode", confirm)
    configurations = [
        opencode.read_configuration(path) for path in opencode.configuration_files(agent_settings())
    ]
    for problem in model_keys(machine, machine.network)[1]:
        print(f"Warning: {problem}")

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


def _offer_settings(source: Path, confirm: Confirm) -> None:
    for path in opencode.configuration_files(source):
        if not needs_copy(path):
            continue
        question = (
            "Update the agent's copy of"
            if (agent_settings() / path.name).exists()
            else "Give the agent a copy of"
        )
        if confirm(f"{question} {path}? It leaves out your models' keys, but the agent can read the rest."):
            copy_settings(path)


def list_models(machine: Machine) -> list[str]:
    """Ask OpenCode for its models, inside the sandbox as in a real session.

    An agent can change its own settings, so they must not be used outside the sandbox.
    """
    program, *arguments = opencode.opencode_command(machine.opencode, ["models"])
    keys, _ = model_keys(machine, machine.network)
    with (
        tempfile.TemporaryDirectory(dir=Path.home(), prefix=".exclosure-setup-") as folder,
        open_sandbox(
            [Path(folder)],
            [],
            Path(program).resolve(),
            agent_home(),
            opencode.session_settings(None, keys, machine.network),
            machine.network,
            keys,
        ) as sandbox,
    ):
        result = subprocess.run(
            sandbox.command(arguments), cwd=folder, env=sandbox.environment,
            capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False,
        )  # fmt: skip
    if result.returncode != 0:
        raise ExclosureError(
            "OpenCode could not list its models inside the sandbox.",
            "Run 'nono setup --check-only' to look for a problem with the sandbox.",
        )
    return [line.strip() for line in result.stdout.splitlines() if "/" in line]
