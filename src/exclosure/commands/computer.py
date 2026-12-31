"""The commands that change this computer's settings."""

import argparse
import subprocess
from dataclasses import replace
from pathlib import Path

from exclosure import __version__
from exclosure.colors import RED, colored
from exclosure.core.machine import Machine, load_machine, require_machine, save_machine
from exclosure.core.network import AGENT_CHOICES, ASK, LISTED, LOCAL, Network, parse_network
from exclosure.questions import ask, ask_yes_or_no
from exclosure.workflows.sandbox import refuse_inside_session
from exclosure.workflows.setup import set_up_computer
from exclosure.workflows.signer import DEFAULT_KEY, NEW_KEY_GUIDE, unused_key_path
from exclosure.workflows.update import install_release, newer_release

_NEW_KEY_WARNING = """
A new key makes you a new signer. Nothing shows that you are the same person.

- In every project so far, you have to seal the data again, approve the code
  again, and build the results again.
- The new signature shows only that the data have not changed since you sealed
  them again. It does not show that they are the data that you first sealed.
- Everyone who checks your work needs your new public key.
"""
_OLD_KEY_IS_HERE = """
If you still know your passphrase, you do not need a new key. To change it:
  ssh-keygen -p -f {key}

Your old key stays at {key}, in case you remember its passphrase.
"""
_OLD_KEY_IS_GONE = """
Your old key is missing from {key}.
If you have a backup, copy it there instead, then run 'exclosure setup' again.
"""


def add_setup_command(commands: argparse._SubParsersAction) -> None:
    setup = commands.add_parser("setup", help="prepare this computer, or find out what is wrong")
    setup.add_argument("--name", help="your name, as the signer")
    keys = setup.add_mutually_exclusive_group()
    keys.add_argument("--key", type=Path, help=f"signing key; created if missing ({DEFAULT_KEY})")
    keys.add_argument(
        "--new-key", action="store_true", help="make a new signing key, if you forgot your passphrase"
    )
    setup.add_argument("--opencode", help="path to OpenCode 2, if setup cannot find it")
    setup.add_argument(
        "--copy-models",
        action=argparse.BooleanOptionalAction,
        help="give the agent a copy of your OpenCode settings without asking",
    )
    setup.add_argument("--env-file", type=Path, help="file of NAME=value lines with your models' API keys")
    setup.set_defaults(run=_setup)


def add_update_command(commands: argparse._SubParsersAction) -> None:
    update = commands.add_parser("update", help="install the newest release, once its signature is checked")
    update.set_defaults(run=_update)


def add_network_command(commands: argparse._SubParsersAction) -> None:
    network = commands.add_parser("network", help="show or limit what agents can reach on the network")
    network.add_argument(
        "access", nargs="?", choices=AGENT_CHOICES,
        help="open: any site; ask: nono asks you about each new site; listed: only the sites you name; local: only this computer",
    )  # fmt: skip
    network.add_argument(
        "sites", nargs="*", metavar="SITE", help="with 'listed' or 'ask', such as api.openai.com"
    )
    network.set_defaults(run=_network)


def _update(arguments: argparse.Namespace) -> int:
    refuse_inside_session("update Exclosure")
    release = newer_release()
    if release is None:
        print(f"Exclosure {__version__} is the newest release.")
        return 0
    return install_release(release)


def _network(arguments: argparse.Namespace) -> int:
    refuse_inside_session("change its network access")
    machine = require_machine()
    if arguments.access:
        table = {"access": arguments.access, "sites": arguments.sites}
        machine = replace(machine, network=parse_network(table, "That choice"))
        save_machine(machine)
    print(f"In every project, agents can reach {machine.network}.")
    if machine.network.access == ASK:
        print("nono asks in the terminal, and refuses if you do not answer within two minutes.")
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
    if arguments.new_key:
        key = unused_key_path()
    replaces_key = current is not None and not key.expanduser().exists()
    if replaces_key and not _wants_new_key(current.signing_key):
        return 1
    machine = Machine(
        agents=current.agents if current else {},
        network=current.network if current else Network(),
        keys=current.keys if current else {},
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
    if replaces_key:
        print(f"\nYour new key is {machine.signing_key}. Back up this file and the one that ends in .pub.")
        print(f"What to do in each of your projects: {NEW_KEY_GUIDE}")
    return 0 if ready else 1


def _wants_new_key(old_key: Path) -> bool:
    """Say what a new key changes, and ask the user (SIG-7)."""
    print(colored("Read this before you make a new key.", RED))
    print(_NEW_KEY_WARNING + (_OLD_KEY_IS_HERE if old_key.exists() else _OLD_KEY_IS_GONE).format(key=old_key))
    if ask_yes_or_no("Do you want to make a new key?", "no"):
        return True
    print("Nothing has changed.")
    return False


def _git_name() -> str:
    result = subprocess.run(["git", "config", "user.name"], capture_output=True, text=True, check=False)
    return result.stdout.strip()
