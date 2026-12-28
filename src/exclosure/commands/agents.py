"""The commands that start agents and show what is running."""

import argparse
import re
from collections import Counter
from dataclasses import replace
from pathlib import Path

from exclosure.adapters.opencode import LABEL_FOLDER, opencode_command, session_settings
from exclosure.core.errors import ExclosureError
from exclosure.core.locking import unlocked_files
from exclosure.core.machine import require_machine, save_machine
from exclosure.core.project import Project, find_project
from exclosure.workflows.agent import run_session
from exclosure.workflows.sandbox import inside_session, refuse_inside_session
from exclosure.workflows.setup import list_models
from exclosure.workflows.status import Session, running_sessions


def add_agent_commands(commands: argparse._SubParsersAction) -> None:
    start = commands.add_parser("start", help="start a protected agent session")
    start.add_argument(
        "arguments", nargs=argparse.REMAINDER, metavar="AGENT",
        help="an agent from 'exclosure agent list'; anything else is passed on to OpenCode",
    )  # fmt: skip
    start.set_defaults(run=_start)

    agent = commands.add_parser("agent", help="name the models that you use")
    actions = agent.add_subparsers(required=True, metavar="ACTION")
    actions.add_parser("list", help="show your agents and the available models").set_defaults(run=_agent_list)
    add = actions.add_parser("add", help="give a model a short name")
    add.add_argument("name")
    add.add_argument("model")
    add.set_defaults(run=_agent_add)
    remove = actions.add_parser("remove", help="remove a name")
    remove.add_argument("name")
    remove.set_defaults(run=_agent_remove)

    status = commands.add_parser("status", help="show which running agents are protected")
    status.set_defaults(run=_status)

    sandbox = commands.add_parser("sandbox", help="run any command with an agent's permissions")
    sandbox.add_argument("command", nargs=argparse.REMAINDER, help="the command and its arguments")
    sandbox.set_defaults(run=_sandbox)


def _start(arguments: argparse.Namespace) -> int:
    refuse_inside_session("start another agent")
    project, machine = find_project(Path.cwd()), require_machine()
    # The first word may be the name of an agent. OpenCode receives the rest.
    name, *rest = arguments.arguments or [None]
    model = machine.agents.get(name)
    command = opencode_command(machine.opencode, rest if model else arguments.arguments)
    for session in running_sessions():
        if not session.protected and session.is_in(project.root):
            print(f"Warning: {_describe(session)}\n")
    return run_session(project, command, machine, session_settings(model), [LABEL_FOLDER])


def _agent_add(arguments: argparse.Namespace) -> int:
    refuse_inside_session("change the agents")
    machine = require_machine()
    if not re.fullmatch(r"[a-z][a-z0-9-]*", arguments.name):
        raise ExclosureError(
            f"{arguments.name} cannot be a name.", "Use lowercase letters, digits and hyphens."
        )
    models = list_models(machine)
    if arguments.model not in models:
        raise ExclosureError(
            f"{arguments.model} is not available.", f"Choose one of these: {', '.join(models) or 'none'}."
        )
    save_machine(replace(machine, agents={**machine.agents, arguments.name: arguments.model}))
    print(f"To use it: exclosure start {arguments.name}")
    return 0


def _agent_remove(arguments: argparse.Namespace) -> int:
    refuse_inside_session("change the agents")
    machine = require_machine()
    if arguments.name not in machine.agents:
        raise ExclosureError(f"There is no agent named {arguments.name}.", "Run 'exclosure agent list'.")
    remaining = {name: model for name, model in machine.agents.items() if name != arguments.name}
    save_machine(replace(machine, agents=remaining))
    print(f"Removed {arguments.name}.")
    return 0


def _agent_list(arguments: argparse.Namespace) -> int:
    refuse_inside_session("list the agents")
    machine = require_machine()
    models = list_models(machine)
    for name, model in machine.agents.items():
        print(f"{name:<16} {model}{'' if model in models else '  (not available now)'}")
    if not machine.agents:
        print("You have not named any agents.")
    print("\nAvailable models:")
    print("\n".join(f"  {model}" for model in models) or "  none")
    print("\nTo name one: exclosure agent add NAME MODEL")
    return 0


def _status(arguments: argparse.Namespace) -> int:
    if inside_session():
        print("PROTECTED. This is running inside an Exclosure session.")
        return 0
    project, sessions = _project_here(), running_sessions()
    # Outside a project, show every protected session.
    shown = [s for s in sessions if (s.is_in(project.root) if project else s.protected)]
    for session in shown:
        print(_describe(session))
    if not shown:
        print("No agent is running here." if project else "No protected session is running.")
    others = Counter(s.process.program for s in sessions if not s.protected and s not in shown)
    if others:
        names = ", ".join(f"{name} ({count})" for name, count in sorted(others.items()))
        print(f"\nRunning in other folders, NOT PROTECTED: {names}.")
    if project and (unlocked := unlocked_files(project)):
        names = ", ".join(str(path.relative_to(project.root)) for path in unlocked)
        print(f"\nNot read-only: {names}.\nThe next session makes them read-only.")
    return 1 if any(not session.protected for session in shown) else 0


def _describe(session: Session) -> str:
    process = session.process
    lines = [
        f"{'PROTECTED' if session.protected else 'NOT PROTECTED'}  {session.folder or 'unknown folder'}",
        f"  Process {process.id} ({process.program}), since {process.started:%d %b %H:%M}.",
    ]
    if not session.protected:
        lines.append("  It can change any file that you can. For a protected session, use 'exclosure start'.")
    elif not session.watched:
        # It may have frozen, and then it ignores an ordinary kill. Stopping only the
        # sandbox would leave the agent running, so name every process.
        numbers = " ".join(map(str, session.process_ids))
        lines.append(f"  Its window has closed. To stop it, run: kill -9 {numbers}")
    return "\n".join(lines)


def _project_here() -> Project | None:
    try:
        return find_project(Path.cwd())
    except ExclosureError:
        return None


def _sandbox(arguments: argparse.Namespace) -> int:
    command = arguments.command[1:] if arguments.command[:1] == ["--"] else arguments.command
    if not command:
        raise ExclosureError("No command was given.", "For example: exclosure sandbox ls data/raw")
    return run_session(find_project(Path.cwd()), command, require_machine())
