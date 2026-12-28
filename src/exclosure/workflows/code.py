"""Run a project's code in the sandbox, with the packages in its lockfile."""

import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from exclosure.adapters.processes import run_in_terminal
from exclosure.core.errors import ExclosureError
from exclosure.core.language import Language
from exclosure.core.machine import build_home
from exclosure.core.network import Network
from exclosure.workflows.sandbox import Sandbox, find_program, open_sandbox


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
    program, *arguments = language.install_command()
    settings, writable = language.settings(library, home), [library.parent]
    with open_sandbox([code], writable, find_program(program), home, settings, network=network) as sandbox:
        result = subprocess.run(
            sandbox.command(arguments), cwd=code, env=sandbox.environment,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, stdin=subprocess.DEVNULL,
        )  # fmt: skip
    if result.returncode != 0:
        # The end says what went wrong. Before that comes a report on every package.
        reason = "\n".join(result.stdout.strip().splitlines()[-15:])
        raise ExclosureError(
            f"The packages could not be installed:\n{reason}",
            f"Correct {language.lockfile}, or check your internet connection.",
        )


@contextmanager
def open_code(
    language: Language,
    library: Path,
    readable: list[Path],
    writable: list[Path],
    home: Path,
    network: Network,
) -> Iterator[Sandbox]:
    """Prepare a sandbox for the project's code, once its packages are installed."""
    shared = language.shared_files(build_home())
    for folder in shared:
        folder.mkdir(parents=True, exist_ok=True)
    program, settings = language.interpreter(library), language.settings(library, home)
    with open_sandbox(
        [*readable, library, *shared], writable, program, home, settings, network=network
    ) as box:
        yield box


def run_script(sandbox: Sandbox, arguments: list[str], folder: Path) -> int:
    print(f"Running {' '.join(arguments)}\n", flush=True)
    return run_in_terminal(sandbox.command(arguments), folder, sandbox.environment)
