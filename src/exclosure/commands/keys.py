"""The commands that set up API keys for downloads."""

import argparse
import subprocess
from dataclasses import replace

from exclosure.core.api_key import ApiKey
from exclosure.core.errors import ExclosureError
from exclosure.core.machine import require_machine, save_machine
from exclosure.workflows.sandbox import refuse_inside_session


def add_key_commands(commands: argparse._SubParsersAction) -> None:
    key = commands.add_parser("key", help="set up API keys for downloads")
    actions = key.add_subparsers(required=True, metavar="ACTION")
    actions.add_parser("list", help="show the keys that are set up").set_defaults(run=_key_list)
    add = actions.add_parser("add", help="say which site a key is for, and how to get it")
    add.add_argument("name", help="a short name, such as openalex")
    add.add_argument("site", help="the only site that receives the key, such as api.openalex.org")
    add.add_argument("--command", required=True, help="a command that prints the key")
    place = add.add_mutually_exclusive_group(required=True)
    place.add_argument("--parameter", default="", help="where the key goes in an address, such as api_key")
    place.add_argument("--header", default="", help="the header that the key goes in, such as Authorization")
    add.set_defaults(run=_key_add)
    remove = actions.add_parser("remove", help="forget how to get a key")
    remove.add_argument("name")
    remove.set_defaults(run=_key_remove)


def _key_add(arguments: argparse.Namespace) -> int:
    refuse_inside_session("set up an API key")
    machine = require_machine()
    key = ApiKey(arguments.name, arguments.site, arguments.command, arguments.parameter, arguments.header)
    _require_one_line(key.command)
    save_machine(replace(machine, keys={**machine.keys, key.name: key}))
    print(f"The command works. The key goes only to {key.site}.")
    print(f'To use it in a project, set key = "{key.name}" under [download] in exclosure.toml.')
    return 0


def _require_one_line(command: str) -> None:
    """Check that a command prints something like a key, without showing what it prints."""
    result = subprocess.run(
        ["/bin/sh", "-c", command], capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False
    )
    if result.returncode != 0 or len(result.stdout.split()) != 1:
        raise ExclosureError(
            "The command did not print a key.",
            "Run it yourself. It must print only the key, on one line.",
        )


def _key_list(arguments: argparse.Namespace) -> int:
    refuse_inside_session("list the API keys")
    keys = require_machine().keys
    for key in keys.values():
        print(f"{key.name:<16} {key.site:<28} {key.command}")
    if not keys:
        print("You have not set up any API keys.")
    return 0


def _key_remove(arguments: argparse.Namespace) -> int:
    refuse_inside_session("remove an API key")
    machine = require_machine()
    if arguments.name not in machine.keys:
        raise ExclosureError(f"There is no API key named {arguments.name}.", "Run 'exclosure key list'.")
    remaining = {name: key for name, key in machine.keys.items() if name != arguments.name}
    save_machine(replace(machine, keys=remaining))
    print(f"Removed {arguments.name}. The key itself is still where you keep it.")
    return 0
