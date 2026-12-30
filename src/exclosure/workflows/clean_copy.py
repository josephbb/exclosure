"""Run committed code in a clean copy of the project, where agents cannot reach it."""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from exclosure.adapters import git
from exclosure.adapters.languages import language_of
from exclosure.core.api_key import ApiKey
from exclosure.core.code import hash_commit
from exclosure.core.errors import ExclosureError
from exclosure.core.language import Language
from exclosure.core.machine import build_home
from exclosure.core.manifest import list_entries
from exclosure.core.network import Network
from exclosure.core.project import PROJECT_CODE, PROTECTED, Project
from exclosure.workflows.code import install_packages, open_code, run_script, temporary_workspace
from exclosure.workflows.sandbox import check_sandbox, usable_limits


@dataclass(frozen=True)
class CleanCopy:
    """A commit's files, with the sealed data and the packages that the code needs."""

    project: Project
    root: Path
    language: Language
    library: Path
    home: Path

    def run(
        self, arguments: list[str], writable: list[Path], network: Network, keys: Sequence[ApiKey] = ()
    ) -> int:
        """Run a script that can write only to some folders of the copy. Return its exit code."""
        readable = [self.root, *_data_folders(self.project)]
        limits = usable_limits(self.project)
        with open_code(
            self.language, self.library, readable, writable, self.home, network, limits, keys
        ) as sandbox:
            original = (self.project.root / name for name in ("", "src", ".git", *PROTECTED))
            protected = [self.root, self.root / "src", *original]
            check_sandbox(sandbox, self.root, writable[0], protected, list_entries(self.project.raw))
            return run_script(sandbox, arguments, self.root)


@contextmanager
def open_clean_copy(project: Project, commit: str, code: dict[str, str]) -> Iterator[CleanCopy]:
    """Copy a commit and install its packages. Delete the copy afterward.

    Stop if the commit's files do not have these hashes, before anything runs (APR-9).
    """
    if hash_commit(project, commit) != code:
        raise ExclosureError(
            f"The files in commit {commit[:7]} are not the ones that were approved.",
            "Get a new copy of the project from a source that you trust.",
            "APR-9",
        )
    with temporary_workspace() as workspace:
        root, library = workspace / project.root.name, workspace / "installed" / "packages"
        root.mkdir()
        git.copy_commit(project.root, commit, root, PROJECT_CODE)
        (root / "data").mkdir()
        for folder in _data_folders(project):
            # A link, because the data may be large. The sandbox keeps them read-only.
            (root / folder.relative_to(project.root)).symlink_to(folder)
        language = language_of(Project(root))
        install_packages(language, root, library, build_home())
        yield CleanCopy(project, root, language, library, workspace / "home")


def _data_folders(project: Project) -> list[Path]:
    return [folder for folder in (project.raw, project.recorded) if folder.is_dir()]
