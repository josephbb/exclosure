"""Run a project's code in the sandbox, with the packages in its lockfile."""

import subprocess
import tempfile
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from functools import partial
from pathlib import Path

from exclosure.adapters import nono
from exclosure.adapters.processes import run_in_terminal
from exclosure.core.api_key import ApiKey
from exclosure.core.errors import ExclosureError
from exclosure.core.language import Language
from exclosure.core.limits import Limits
from exclosure.core.machine import build_home
from exclosure.core.network import Network
from exclosure.workflows.sandbox import Sandbox, explain_early_end, find_program, open_sandbox


@contextmanager
def temporary_workspace() -> Iterator[Path]:
    """Provide a folder that agents cannot write to, and delete it afterward.

    It is not in /tmp, where the sandbox lets every program write.
    """
    parent = build_home().parent / "workspaces"
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="workspace-", dir=parent) as folder:
        yield Path(folder)


def install_packages(
    language: Language, code: Path, library: Path, home: Path, network: Network = Network()
) -> None:
    """Install the packages in the lockfile into a library.

    Installing can run code from a package, so it happens in the sandbox too. Agents
    have their own library and home. A changed package there must not reach a build.
    The installer can write to the folder that holds the library, so the code that is
    about to run must not be in there.
    """
    if not (code / language.lockfile).is_file():
        raise ExclosureError(
            f"The project has no {language.lockfile}.", f"Create {language.lockfile}, then commit it."
        )
    print(f"Installing the packages in {language.lockfile}. The first time can take minutes.", flush=True)
    library.mkdir(parents=True, exist_ok=True)
    settings = language.settings(library, home)
    install = partial(
        run_package_tool, language.install_command(), code, [code], [library.parent], home, network
    )
    result = install(settings)
    if result.returncode != 0 and (other_site := language.other_site(code)):
        print("That did not work. Trying another site for the packages.", flush=True)
        second = install({**settings, **other_site})
        # If both fail, report the error from the normal installation.
        result = second if second.returncode == 0 else result
    if result.returncode != 0:
        reason = language.install_error(result.stdout)
        raise ExclosureError(
            f"The packages could not be installed:\n{reason}",
            "Check your internet connection, and try again later. If the message above names a problem in "
            f"{language.lockfile}, correct that.",
        )


def run_package_tool(
    command: list[str],
    folder: Path,
    readable: list[Path],
    writable: list[Path],
    home: Path,
    network: Network,
    settings: dict[str, str],
) -> subprocess.CompletedProcess:
    """Run a command that chooses or installs packages in the sandbox, and return what it printed."""
    program, *arguments = command
    with open_sandbox(readable, writable, find_program(program), home, settings, network) as sandbox:
        return subprocess.run(
            sandbox.command(arguments), cwd=folder, env=sandbox.environment,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, stdin=subprocess.DEVNULL, check=False,
        )  # fmt: skip


@contextmanager
def open_code(
    language: Language,
    library: Path,
    readable: list[Path],
    writable: list[Path],
    home: Path,
    network: Network,
    limits: Limits,
    keys: Sequence[ApiKey] = (),
) -> Iterator[Sandbox]:
    """Prepare a sandbox for the project's code, once its packages are installed."""
    shared = language.shared_files(build_home())
    for folder in shared:
        folder.mkdir(parents=True, exist_ok=True)
    program, settings = language.interpreter(library), language.settings(library, home)
    readable = [*readable, library, *shared]
    with open_sandbox(readable, writable, program, home, settings, network, keys, limits=limits) as box:
        yield box


def run_script(sandbox: Sandbox, arguments: list[str], folder: Path) -> int:
    print(f"Running {' '.join(arguments)}\n", flush=True)
    exit_code = run_in_terminal(sandbox.command(arguments), folder, sandbox.environment)
    explain_early_end(exit_code)
    if exit_code != 0 and not nono.can_use_several_processes():
        print(f"\nIf the code uses several processes, do this one-time setup first: {nono.ONE_TIME_SETUP}")
    return exit_code
