"""Start an agent that cannot change protected paths."""

import hashlib
import sys
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager, suppress
from pathlib import Path
from types import MappingProxyType

from exclosure.adapters import nono
from exclosure.adapters.languages import language_of
from exclosure.adapters.processes import run_in_terminal
from exclosure.core.api_key import ModelKey
from exclosure.core.errors import ExclosureError
from exclosure.core.language import Language
from exclosure.core.locking import lock_files
from exclosure.core.machine import Machine, agent_home, history_folder, trust_folder
from exclosure.core.manifest import list_entries
from exclosure.core.network import LISTED, OPEN, Network
from exclosure.core.project import AGENT_WRITABLE, PROTECTED, Project, describe_writable
from exclosure.verify.checks import check_sealed_data, failures
from exclosure.verify.report import print_results, require_sealed_data
from exclosure.workflows.code import install_packages
from exclosure.workflows.local_signatures import (
    require_signed_data,
    require_signed_instructions,
    warn_if_only_one_check,
)
from exclosure.workflows.models import remove_copied_keys
from exclosure.workflows.restore import covered_folders, snapshot_problem
from exclosure.workflows.sandbox import (
    agent_network,
    check_sandbox,
    explain_early_end,
    find_program,
    open_sandbox,
    refuse_inside_session,
    usable_limits,
)


def run_session(
    project: Project,
    command: list[str],
    machine: Machine | None,
    program_settings: Mapping[str, str] = MappingProxyType({}),
    program_files: Sequence[Path] = (),
    keys: Sequence[ModelKey] = (),
) -> int:
    """Check the data, run a command in the sandbox, and check the data again.

    The program settings are environment variables that only this program needs. The
    program files are folders outside the project that it must be able to read. nono adds
    the keys to the program's requests, and the program does not receive them.
    """
    refuse_inside_session("start another agent")
    require_sealed_data(project, "The agent did not start", "AGT-6")
    require_signed_instructions(project)
    require_signed_data(project)
    warn_if_only_one_check(project)
    _lock_files(project)
    remove_copied_keys()
    writable = _writable_folders(project)
    language, network = language_of(project), agent_network(project, machine)
    library = _library_folder(project, language)
    settings = {**language.settings(library, agent_home()), **language.agent_settings, **program_settings}
    if network.access != OPEN or not language.installs_when_needed:
        _install_packages(project, language, library, network)

    readable, covered = [project.root, *program_files], covered_folders(writable)
    program, limits = find_program(command[0]), usable_limits(project)
    with open_sandbox(
        readable, writable, program, agent_home(), settings, network, keys, covered, limits
    ) as sandbox:
        others = [name for name in (*AGENT_WRITABLE, *PROTECTED) if name not in project.agent_writable]
        protected = [project.root, project.root / ".git", *(project.root / name for name in others)]
        allowed = writable[-1] if writable else agent_home()
        check_sandbox(sandbox, project.root, allowed, protected, list_entries(project.raw))
        print(f"Sandbox tested. The agent can write to: {describe_writable(project.agent_writable)}.")
        if project.agent_writable != AGENT_WRITABLE:
            print("To change this, edit agents_can_write in exclosure.toml, then start again.")
        print(f"On the network, it can reach {network}.\n")
        problem = snapshot_problem(sandbox, project.root) if covered else ""
        if problem:
            print(f"Warning: 'exclosure restore' cannot undo this session: {problem}\n")
        undoable = bool(covered) and not problem
        # nono checks the instructions again as it starts, and stops the agent if they changed.
        environment = {
            **sandbox.environment,
            **nono.session_settings(trust_folder()),
            **nono.store_settings(history_folder()),
        }
        with _window_title(f"PROTECTED by Exclosure: {project.root.name}"):
            exit_code = run_in_terminal(
                sandbox.command(command[1:], snapshot=undoable), project.root, environment
            )
    explain_early_end(exit_code)
    # The user may have edited a file during the session.
    lock_files(project)
    passed = _check_after(project)
    if undoable:
        names = " and ".join(f"{folder.name}/" for folder in covered)
        print(f"To undo what it changed in {names}, run 'exclosure restore'.")
    return exit_code if passed else 1


def _library_folder(project: Project, language: Language) -> Path:
    """Return the place for the agent's packages. The user's own stay out of its reach."""
    if "scratch" in project.agent_writable:
        return project.root / "scratch" / language.agent_library
    # The agent can write nothing in this project, but it may still need to run code.
    name = f"{project.root.name}-{hashlib.sha256(str(project.root).encode()).hexdigest()[:8]}"
    return agent_home() / "libraries" / name / language.agent_library


def _install_packages(project: Project, language: Language, library: Path, network: Network) -> None:
    """Install the project's packages, because the agent may be unable to."""
    sites = network if network.access == OPEN else Network(LISTED, language.package_sites)
    try:
        install_packages(language, project.root, library, agent_home(), sites)
    except ExclosureError as error:
        # The agent can still read, write and discuss, so this does not stop the session.
        print(f"Warning: the agent may be unable to run code. {error}\n")


def _lock_files(project: Project) -> None:
    locked = lock_files(project)
    if locked:
        print("Made read-only: " + ", ".join(str(path.relative_to(project.root)) for path in locked) + ".")
    if locked and project.high_security:
        print("To edit one, choose Overwrite when VS Code asks, or run 'chmod u+w FILE'.\n")


@contextmanager
def _window_title(title: str) -> Iterator[None]:
    """Name the terminal window while a session runs (AGT-12)."""
    if not sys.stdout.isatty():
        yield
        return
    try:
        print(f"\033]0;{title}\007", end="", flush=True)
        yield
    finally:
        # The terminal may have closed, and that must not prevent the final check.
        with suppress(OSError):
            print("\033]0;\007", end="", flush=True)


def _check_after(project: Project) -> bool:
    """Report whether the sealed data survived the session (AGT-7)."""
    problems = failures(check_sealed_data(project))
    if problems:
        print("\n[AGT-7] The sealed data failed a check after the session:")
        print_results(problems)
        return False
    print("\nSession over. The sealed data passed its checks.")
    return True


def _writable_folders(project: Project) -> list[Path]:
    """Return the agent's folders, creating any that Git did not keep."""
    folders = [project.root / name for name in project.agent_writable]
    for folder in folders:
        folder.mkdir(exist_ok=True)
        if folder.is_symlink():
            raise ExclosureError(
                f"{folder} is a link, so the agent could write to wherever it leads.",
                "Replace the link with an ordinary folder.",
                "AGT-1",
            )
    return folders
