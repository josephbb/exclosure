"""The 'exclosure package' command."""

import argparse
from pathlib import Path

from exclosure.colors import visible
from exclosure.core.project import find_project
from exclosure.questions import ask_yes_or_no
from exclosure.workflows.packages import CodeNeededError, PackageChange, choose_versions, save_change
from exclosure.workflows.sandbox import refuse_inside_session


def add_package_commands(commands: argparse._SubParsersAction) -> None:
    package = commands.add_parser("package", help="add packages to the project")
    actions = package.add_subparsers(required=True, metavar="ACTION")
    add = actions.add_parser("add", help="choose a version of a package, without running its code")
    add.add_argument("names", nargs="+", metavar="NAME", help="the name of a package")
    add.set_defaults(run=_add)


def _add(arguments: argparse.Namespace) -> int:
    refuse_inside_session("add a package")
    project = find_project(Path.cwd())
    print("Choosing versions in the sandbox. This installs nothing.", flush=True)
    try:
        change = choose_versions(project, arguments.names)
    except CodeNeededError as error:
        print("\n".join(visible(line) for line in str(error).split("\n")))
        if not ask_yes_or_no("\nRun its code in the sandbox?", default="no"):
            print("Nothing was added.")
            return 1
        change = choose_versions(project, arguments.names, run_code=True)
    if not change.files:
        print(f"Nothing to add. The project already has {', '.join(arguments.names)}.")
        return 0

    _print(change)
    if not ask_yes_or_no("\nAdd to the project?", default="no"):
        print("Nothing was added.")
        return 1
    save_change(project, change)
    print(f"Added. Next: commit {' and '.join(change.files)}.")
    print("Agents have the packages from their next session. Runs and builds install them in the sandbox.")
    return 0


def _print(change: PackageChange) -> None:
    # A package's code may have changed the lockfile, so show any hidden characters.
    print("\nTo add:")
    for name, package in change.named.items():
        print(visible(f"  {name} {package.version}  {package.page}"))
    if change.others:
        others = ", ".join(f"{name} {package.version}" for name, package in change.others.items())
        print(visible(f"Also needed: {others}."))
    if change.updated:
        updated = ", ".join(f"{name} {old} to {new}" for name, (old, new) in change.updated.items())
        print(visible(f"New versions: {updated}."))
    print("\nFollow each link, to check that it is the package you mean. An agent can suggest one that")
    print("does not exist, or one whose name is almost the same as a well-known one.")
