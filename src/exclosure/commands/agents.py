"""The commands that start agents and show what is running."""

import argparse
import re
from collections import Counter
from dataclasses import replace
from pathlib import Path

from exclosure.adapters.nono_records import Change, Record
from exclosure.adapters.opencode import LABEL_FOLDER, opencode_command, session_settings
from exclosure.colors import BLUE, GREEN, RED, colored, visible
from exclosure.core.errors import ExclosureError
from exclosure.core.locking import unlocked_files
from exclosure.core.machine import history_folder, require_machine, save_machine
from exclosure.core.manifest import sealed_files
from exclosure.core.project import INSTRUCTIONS, UNDOABLE, Project, find_project
from exclosure.questions import ask_yes_or_no
from exclosure.verify.report import require_sealed_data
from exclosure.workflows.agent import run_session
from exclosure.workflows.history import PastSession, describe_session, find_session, past_sessions
from exclosure.workflows.local_signatures import (
    data_is_signed,
    describe_edits,
    instructions_are_signed,
    sign_data,
    sign_instructions,
    why_nono_cannot_check,
)
from exclosure.workflows.models import model_keys
from exclosure.workflows.restore import find_undo, undo_session
from exclosure.workflows.sandbox import agent_network, inside_session, refuse_inside_session
from exclosure.workflows.setup import list_models
from exclosure.workflows.status import Session, running_sessions

# The most files that 'exclosure restore' lists.
_MOST_LINES = 40
# The most sessions that 'exclosure history' lists.
_MOST_SESSIONS = 20
_ALTERED = "ALTERED: this record does not match nono's log of the session."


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

    sign = commands.add_parser(
        "sign", help=f"sign {INSTRUCTIONS} and the sealed data, so that agents can start"
    )
    sign.set_defaults(run=_sign)

    restore = commands.add_parser("restore", help="undo what the last agent session changed in the code")
    restore.set_defaults(run=_restore)

    history = commands.add_parser("history", help="show what earlier agent sessions did")
    history.add_argument(
        "number", nargs="?", type=int, help="a session's number in the list, to see all of it"
    )
    history.set_defaults(run=_history)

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
    network = agent_network(project, machine)
    keys, problems = model_keys(machine, network)
    for problem in problems:
        print(f"Warning: {problem}\n")
    settings = session_settings(model, keys, network)
    return run_session(project, command, machine, settings, [LABEL_FOLDER], keys)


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


def _sign(arguments: argparse.Namespace) -> int:
    refuse_inside_session(f"sign {INSTRUCTIONS}")
    project = find_project(Path.cwd())
    if not why_nono_cannot_check(project) and not data_is_signed(project):
        require_sealed_data(project, "Nothing was signed", "AGT-23")
        sign_data(project)
        if sealed_files(project):
            print("Signed the sealed data for nono, because they match the signed manifest.\n")
    if instructions_are_signed(project):
        print(f"You have already signed this version of {INSTRUCTIONS}.")
        return 0
    edits = describe_edits(project)
    if edits is None:
        print(f"{INSTRUCTIONS} is not in Git yet, so its changes cannot be shown.")
    elif edits:
        print("\n".join(visible(line) for line in edits.split("\n")))
    else:
        print(
            f"{INSTRUCTIONS} is the same as in the last commit. To see its earlier changes: git log -p {INSTRUCTIONS}"
        )
    print()
    if not ask_yes_or_no(f"Have you read {INSTRUCTIONS}, and should agents follow it?", default="no"):
        print("Nothing was signed.")
        return 0
    sign_instructions(project)
    print(f"Signed {INSTRUCTIONS}. If anything changes it, agents will not start until you sign it again.")
    return 0


def _restore(arguments: argparse.Namespace) -> int:
    project = find_project(Path.cwd())
    undo = find_undo(project)
    if undo is None:
        print("There is nothing to undo.")
        return 0
    started, ended = undo.snapshot.started.astimezone(), undo.snapshot.ended.astimezone()
    print(f"This undoes the session from {started:%d %b %H:%M} to {ended:%H:%M}, and any later change:\n")
    for change in undo.changes[:_MOST_LINES]:
        note = "  (changed after the session)" if change.path in undo.later else ""
        print(f"  {_describe_change(change, project)}{note}")
    if len(undo.changes) > _MOST_LINES:
        print(f"  and {len(undo.changes) - _MOST_LINES} more files")
    lost = sum(change.path in undo.later for change in undo.changes)
    if lost:
        print(f"\nWarning: {lost} of these changed after the session ended, so you may lose your own work.")
    print()
    if not ask_yes_or_no("Undo it?", default="no"):
        print("Nothing was changed.")
        return 0
    undo_session(project, undo)
    print("Restored. To go back one more session, run 'exclosure restore' again.")
    return 0


def _describe_change(change: Change, project: Project) -> str:
    color = {"change": BLUE, "bring back": GREEN, "delete": RED}[change.action]
    name = visible(change.path.removeprefix(f"{project.root}/"))
    return f"{colored(f'{change.action:<10}', color)}  {name}"


def _history(arguments: argparse.Namespace) -> int:
    project = find_project(Path.cwd())
    if arguments.number is not None:
        print(_describe_past(describe_session(find_session(project, arguments.number)), project))
        return 0
    records = past_sessions(project)
    for number, record in enumerate(records[:_MOST_SESSIONS], start=1):
        print(f"{number:>3}  {_summarize_past(describe_session(record))}")
    if len(records) > _MOST_SESSIONS:
        print(f"     and {len(records) - _MOST_SESSIONS} earlier sessions")
    print(
        "\nTo see one session: exclosure history NUMBER"
        if records
        else "No agent session has been recorded in this project."
    )
    return 0


def _summarize_past(session: PastSession) -> str:
    record = session.record
    if not session.unchanged and record.ended:
        return f"{record.started.astimezone():%d %b %Y %H:%M}  {colored(_ALTERED, RED)}"
    refused = len({visit.site for visit in session.visits or [] if not visit.allowed})
    notes = [
        _duration(record),
        record.program,
        "changes not kept" if session.edits is None else f"{_count(len(session.edits), 'file')} changed",
        *([f"{_count(refused, 'site')} refused"] if refused else []),
        *([f"ended with exit code {record.exit_code}"] if record.exit_code else []),
    ]
    return f"{record.started.astimezone():%d %b %Y %H:%M}  {', '.join(map(visible, notes))}"


def _describe_past(session: PastSession, project: Project) -> str:
    record = session.record
    lines = [f"{record.started.astimezone():%d %b %Y %H:%M}, {_duration(record)}, {visible(record.program)}"]
    if not session.unchanged and record.ended:
        return f"{lines[0]}\n{colored(_ALTERED, RED)}\nDo not rely on what it says. Look at the files in {history_folder()}."
    names = " and ".join(f"{name}/" for name in UNDOABLE)
    if session.edits is None:
        lines += ["", f"Changes in {names}: not kept. nono keeps only the newest sessions' files."]
    else:
        lines += ["", f"Changes in {names}:"] + [
            f"  {change.action:<8}  {visible(change.path.removeprefix(f'{project.root}/'))}"
            for change in session.edits
        ]
        lines += [] if session.edits else ["  none"]
    lines += ["", "Sites:"] + [
        f"  {'reached' if visit.allowed else colored('refused', RED)}  {visible(visit.site)} ({visit.count})"
        for visit in session.visits or []
    ]
    if session.visits is None:
        lines.append("  not recorded. On Linux, nono does not see which sites an agent visits.")
    elif not session.visits:
        lines.append("  none")
    return "\n".join(lines)


def _count(number: int, thing: str) -> str:
    return f"{number} {thing}{'' if number == 1 else 's'}"


def _duration(record: Record) -> str:
    if record.ended is None:
        return "no end recorded"
    minutes, seconds = divmod(round((record.ended - record.started).total_seconds()), 60)
    return f"{minutes} min" if minutes else f"{seconds} s"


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
