"""The exclosure command."""

import argparse
import sys

from exclosure import __version__
from exclosure.colors import visible
from exclosure.commands.agents import add_agent_commands
from exclosure.commands.computer import add_network_command, add_setup_command, add_update_command
from exclosure.commands.keys import add_key_commands
from exclosure.commands.packages import add_package_commands
from exclosure.commands.projects import add_project_commands
from exclosure.commands.results import add_result_commands
from exclosure.commands.templates import add_template_commands
from exclosure.core.errors import ExclosureError


def main() -> int:
    arguments = _parser().parse_args()
    try:
        return arguments.run(arguments)
    except ExclosureError as error:
        # An error can name a file, and a name can hold codes that change what a terminal shows.
        print("\n".join(visible(line) for line in str(error).split("\n")), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nStopped.", file=sys.stderr)
        return 130


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="exclosure", description="Keeping Science Safe from Agents")
    parser.add_argument("--version", action="version", version=f"exclosure {__version__}")
    commands = parser.add_subparsers(required=True, metavar="COMMAND")
    # The help lists the commands in this order.
    add_setup_command(commands)
    add_update_command(commands)
    add_project_commands(commands)
    add_package_commands(commands)
    add_agent_commands(commands)
    add_network_command(commands)
    add_key_commands(commands)
    add_result_commands(commands)
    add_template_commands(commands)
    return parser


if __name__ == "__main__":
    sys.exit(main())
