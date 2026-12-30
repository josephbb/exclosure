"""Try the project's code. It can read the project but write only to scratch/."""

from exclosure.adapters.languages import language_of
from exclosure.core.language import Language
from exclosure.core.machine import build_home, load_machine
from exclosure.core.manifest import list_entries
from exclosure.core.project import PROTECTED, Project
from exclosure.workflows.code import install_packages, open_code, run_script, temporary_workspace
from exclosure.workflows.sandbox import agent_network, check_sandbox, refuse_inside_session, usable_limits

# What the main script uses here, so that trying things out never touches the real files.
_OUTPUT = "scratch/results"
_PROPOSED_SETTINGS = "scratch/config.toml"


def run_code(project: Project, arguments: list[str]) -> int:
    """Run a script, or the main script, and return its exit code."""
    refuse_inside_session("use 'exclosure run', because it is already in the sandbox")
    language = language_of(project)
    root, scratch = project.root, project.root / "scratch"
    scratch.mkdir(exist_ok=True)
    # An agent may have written this code, so it can reach no more than the agent can.
    network = agent_network(project, load_machine())
    with temporary_workspace() as workspace:
        library, home = workspace / "installed" / "packages", scratch / ".run-cache"
        install_packages(language, root, library, build_home())
        with open_code(
            language, library, [root], [scratch], home, network, usable_limits(project)
        ) as sandbox:
            protected = [root, *(root / name for name in (*PROTECTED, "src", "tests", ".git"))]
            check_sandbox(sandbox, root, scratch, protected, list_entries(project.raw))
            exit_code = run_script(sandbox, arguments or _main_command(project, language), root)
    if exit_code == 0 and not arguments:
        print(f"\nDone. The output is in {_OUTPUT}/. For the real results, use 'exclosure build'.")
    return exit_code


def _main_command(project: Project, language: Language) -> list[str]:
    command = [language.main_script, "--output", _OUTPUT]
    if not (project.root / _PROPOSED_SETTINGS).is_file():
        return command
    print(f"Using the settings that are being tried in {_PROPOSED_SETTINGS}, not config.toml.")
    return [*command, "--config", _PROPOSED_SETTINGS]
