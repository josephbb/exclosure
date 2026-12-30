"""Create a project from a template."""

import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

from exclosure import STANDARD_VERSION
from exclosure.adapters import nono
from exclosure.adapters.languages import LANGUAGES
from exclosure.core.errors import ExclosureError
from exclosure.core.language import Language
from exclosure.core.project import AGENT_WRITABLE, PROTECTED, Project
from exclosure.core.templates import DEFAULT_TEMPLATE, Template, find_template
from exclosure.workflows.local_signatures import sign_data, sign_instructions


def template_folder() -> Path:
    """Return the folder that holds copier.yml and the templates."""
    installed = Path(__file__).parents[1] / "_template"
    checkout = Path(__file__).parents[3]
    return installed if installed.is_dir() else checkout


def create_project(
    destination: Path,
    answers_file: Path | None,
    ask: bool,
    author: str = "",
    template: Template | None = None,
) -> Project:
    """Create a project, asking only what is not yet known.

    The answers file has priority over the author given here.
    """
    # Only this function needs copier and its packages. Without them, less can go wrong in a command that signs.
    import copier  # noqa: PLC0415

    destination = destination.expanduser().resolve()
    if destination.exists() and any(destination.iterdir()):
        raise ExclosureError(f"{destination} is not empty.", "Choose a new folder.")
    template = template or find_template(DEFAULT_TEMPLATE)
    # Look for these first, so that a problem with one stops here, before there are any files.
    language = LANGUAGES[template.language]
    lock_command = language.lock_command(list(template.packages))
    has_nono = shutil.which("nono") is not None
    if has_nono:
        nono.require_nono()
    answers = {"author": author} if author else {}
    if answers_file:
        answers |= _read_answers(answers_file)

    with tempfile.TemporaryDirectory() as folder:
        # Copy the template first. Copier treats a Git checkout differently, and would
        # use the last commit instead of the files that are here.
        source = Path(folder) / "exclosure"
        starters = template_folder() / "template"
        for part in ("shared", template.language):
            shutil.copytree(starters / part, source / "template", dirs_exist_ok=True)
        shutil.copy(template_folder() / "copier.yml", source)
        try:
            copier.run_copy(
                str(source), destination,
                data={
                    **answers,
                    "standard_version": STANDARD_VERSION,
                    "folder_name": destination.name,
                    "template": template.name,
                    "folders": template.folders,
                    "packages": list(template.packages),
                    "raw_data": template.raw_data,
                    "high_security": template.high_security,
                    "network_access": template.network.access,
                    "network_sites": list(template.network.sites),
                    "limits_memory": template.limits.memory,
                    "limits_processes": template.limits.processes,
                    "instructions": template.instructions,
                    "settings": template.settings,
                    "language": template.language,
                    "agents_can_write": list(template.agents_can_write),
                    "template_restructure": template.restructure,
                },
                defaults=not ask, quiet=True,
            )  # fmt: skip
        except ValueError as error:  # Copier's word for an answer that is not one of the choices.
            raise ExclosureError(f"An answer cannot be used. {error}", "Correct the answers file.") from error

    # Git does not keep empty folders, so the template cannot contain them.
    unused = () if template.raw_data else ("data/raw", "data/recorded")
    for name in (*AGENT_WRITABLE, *PROTECTED, *template.folders):
        if name not in unused:
            (destination / name).mkdir(parents=True, exist_ok=True)
    for name in template.folders:
        (destination / name / ".gitkeep").touch()
    _run(["git", "init", "--quiet"], destination)
    project = Project(destination)
    if has_nono:  # Without it, no agent can start, so this can wait.
        sign_instructions(project)
        sign_data(project)  # There are none yet, but nono then notices if some appear.
    # This comes last, because it can fail without a connection. The user can then run it alone.
    _run(lock_command, destination, language)
    return project


def _read_answers(path: Path) -> dict:
    try:
        with path.open("rb") as file:
            return tomllib.load(file)
    except (OSError, ValueError, RecursionError) as error:
        raise ExclosureError(f"Cannot read the answers in {path}: {error}", "Correct the file.") from error


def _run(command: list[str], folder: Path, language: Language | None = None) -> None:
    failed = ExclosureError(
        f"The files were created, but '{' '.join(command)}' failed.",
        f"Correct the problem named above, or install {command[0]} if it is missing. Then run that "
        f"command in {folder}.",
    )
    try:
        done = subprocess.run(command, cwd=folder, stderr=subprocess.PIPE, text=True, check=False)
    except OSError as error:
        raise failed from error
    print(done.stderr, end="", file=sys.stderr)
    if done.returncode == 0:
        return
    if language and (names := language.must_run_code(done.stderr)):
        name = names[0]
        raise ExclosureError(
            f"The files were created, but not {language.lockfile}. {name} is not ready to install. Its own "
            "code would have to run on your computer, outside the sandbox.",
            f"Look up {name}, then go to {folder}. If you trust the people who made it, run 'exclosure package "
            f"add {name}', which runs its code only in the sandbox. Otherwise, remove it from "
            f"{language.package_list}, and run '{' '.join(command)}'.",
            "PRJ-6",
        )
    raise failed
