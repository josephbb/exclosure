"""The commands that change this computer's settings."""

import argparse
import subprocess
from dataclasses import replace
from pathlib import Path

from exclosure.core.machine import Machine, load_machine, require_machine, save_machine
from exclosure.core.network import AGENT_CHOICES, LISTED, LOCAL, Network, parse_network
from exclosure.questions import ask, ask_yes_or_no
from exclosure.workflows.sandbox import refuse_inside_session
from exclosure.workflows.setup import set_up_computer

DEFAULT_KEY = "~/.ssh/exclosure_ed25519"


def add_setup_command(commands: argparse._SubParsersAction) -> None:
    setup = commands.add_parser("setup", help="prepare this computer, or find out what is wrong")
    setup.add_argument("--name", help="your name, as the signer")
    setup.add_argument("--key", type=Path, help=f"signing key; created if missing ({DEFAULT_KEY})")
    setup.add_argument("--opencode", help="path to OpenCode 2, if setup cannot find it")
    setup.add_argument(
        "--copy-models",
        action=argparse.BooleanOptionalAction,
        help="give the agent a copy of your OpenCode settings without asking",
    )
    setup.add_argument("--env-file", type=Path, help="file of NAME=value lines with the agent's API keys")
    setup.set_defaults(run=_setup)


def add_network_command(commands: argparse._SubParsersAction) -> None:
    network = commands.add_parser("network", help="show or limit what agents can reach on the network")
    network.add_argument(
        "access", nargs="?", choices=AGENT_CHOICES,
        help="open: any site; listed: only the sites you name; local: only this computer",
    )  # fmt: skip
    network.add_argument("sites", nargs="*", metavar="SITE", help="with 'listed', such as api.openai.com")
    network.set_defaults(run=_network)


def _network(arguments: argparse.Namespace) -> int:
    refuse_inside_session("change its network access")
    machine = require_machine()
    if arguments.access:
        table = {"access": arguments.access, "sites": arguments.sites}
        machine = replace(machine, network=parse_network(table, "That choice"))
        save_machine(machine)
    print(f"In every project, agents can reach {machine.network}.")
    if machine.network.access == LISTED:
        print("Include the site of the model that you use, or the agent cannot answer.")
    if machine.network.access == LOCAL:
        print("Only models that run on this computer will work.")
    print("A project can allow less, with [network] in its exclosure.toml.")
    if arguments.access:
        print("This applies to new sessions. It does not change any that are running.")
    return 0


def _setup(arguments: argparse.Namespace) -> int:
    refuse_inside_session("change this computer's setup")
    current = load_machine()
    name = arguments.name or (current.signer_name if current else None)
    key = arguments.key or (current.signing_key if current else None)
    machine = Machine(
        agents=current.agents if current else {},
        network=current.network if current else Network(),
        signer_name=name or ask("Your name, as the signer", _git_name()),
        signing_key=Path(key or ask("Signing key", DEFAULT_KEY)).expanduser().absolute(),
        opencode=current.opencode if current else "opencode",
        env_file=arguments.env_file or (current.env_file if current else None),
    )

    def confirm(question: str) -> bool:
        if arguments.copy_models is not None:
            return arguments.copy_models
        return ask_yes_or_no(question)

    parts = set_up_computer(machine, arguments.opencode, confirm)
    print()
    for part in parts:
        print(f"{'ready' if part.ready else 'NOT READY':<10} {part.name:<12} {part.detail}")
        if not part.ready:
            print(f"{'':<23} Next step: {part.next_step}")
    ready = all(part.ready for part in parts)
    print(
        "\nThis computer is ready." if ready else "\nFix the parts above, then run 'exclosure setup' again."
    )
    return 0 if ready else 1


def _git_name() -> str:
    result = subprocess.run(["git", "config", "user.name"], capture_output=True, text=True)
    return result.stdout.strip()
