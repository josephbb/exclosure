"""Add packages to a project. Their versions are chosen in the sandbox, and nothing is installed."""

import os
from dataclasses import dataclass
from pathlib import Path

from exclosure.adapters.languages import language_of
from exclosure.core.errors import ExclosureError
from exclosure.core.language import Language, LockedPackage
from exclosure.core.machine import build_home
from exclosure.core.network import Network
from exclosure.core.project import Project
from exclosure.workflows.code import run_package_tool, temporary_workspace


@dataclass(frozen=True)
class PackageChange:
    """What adding packages would do to a project."""

    # The new contents of each file that would change, by its name in the project.
    files: dict[str, bytes]
    # The packages that the user named, and the others that come with them.
    named: dict[str, LockedPackage]
    others: dict[str, LockedPackage]
    # The old and new version of each package that the project already has, if they differ.
    updated: dict[str, tuple[str, str]]


class CodeNeededError(ExclosureError):
    """A package must run its own code before anyone can tell what it needs."""


def choose_versions(project: Project, packages: list[str], run_code: bool = False) -> PackageChange:
    """Find versions that work with the project's other packages. This leaves the project as it is.

    Only the lockfile comes back from the sandbox after code from a package could run there (PRJ-10).
    """
    language = language_of(project)
    for package in packages:
        if not language.package_name.fullmatch(package):
            raise ExclosureError(
                f"{package} is not a name of a {language.title} package.",
                "Give the name that its web page shows.",
            )
    if not (project.root / language.package_list).is_file():
        raise ExclosureError(f"The project has no {language.package_list}.", "Restore it from Git.")
    names = {language.package_list, language.lockfile}
    before = {name: (project.root / name).read_bytes() for name in names if (project.root / name).is_file()}

    with temporary_workspace() as workspace:
        folder = workspace / "project"
        folder.mkdir()
        for name, content in before.items():
            (folder / name).write_bytes(content)
        if command := language.choose_command(packages):
            _run(language, command, folder, run_code)
        after = {language.package_list: _read_result(folder / language.package_list)}
        _run(language, language.lock_command(packages, run_code), folder, run_code)
        after[language.lockfile] = _read_result(folder / language.lockfile)

    old = _read(language, before[language.lockfile]) if language.lockfile in before else {}
    new = _read(language, after[language.lockfile])
    wanted = {language.plain_name(package) for package in packages}
    return PackageChange(
        files={name: content for name, content in after.items() if content != before.get(name)},
        named={name: package for name, package in new.items() if name in wanted},
        others={name: package for name, package in new.items() if name not in wanted | set(old)},
        updated={
            name: (old[name].version, package.version)
            for name, package in new.items()
            if name in old and old[name].version != package.version
        },
    )


def save_change(project: Project, change: PackageChange) -> None:
    for name, content in change.files.items():
        (project.root / name).write_bytes(content)


def _run(language: Language, command: list[str], folder: Path, run_code: bool) -> None:
    home = build_home()
    settings = language.settings(folder / "library", home)
    readable = [folder, *language.lock_scripts]
    result = run_package_tool(command, folder, readable, [folder], home, Network(), settings)
    if result.returncode == 0:
        return
    names = language.must_run_code(result.stdout)
    if names and not run_code:
        raise CodeNeededError(
            f"{' and '.join(names)} cannot be installed without running its own code first. That code could try "
            "to do harm. In the sandbox it cannot reach your files, but it can use the network. If it needs other "
            "packages like this, their code runs too.",
            f"Look up {' and '.join(names)}. Agree only if you trust the people who made it.",
            "PRJ-9",
        )
    raise ExclosureError(
        f"No versions could be chosen, so the project has not changed:\n{language.install_error(result.stdout)}",
        "Check the name and your internet connection, then try again.",
    )


def _read_result(path: Path) -> bytes:
    """Read a file from the sandbox, unless it is a link, which could lead to one of the user's private files."""
    try:
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as file:
            return file.read()
    except OSError as error:
        raise ExclosureError(
            f"The new {path.name} is not an ordinary file, so the project has not changed.",
            "Do not add this package. Its code may have done this on purpose.",
            "PRJ-10",
        ) from error


def _read(language: Language, lockfile: bytes) -> dict[str, LockedPackage]:
    try:
        return language.locked_packages(lockfile)
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError) as error:
        raise ExclosureError(
            f"{language.lockfile} cannot be read: {error}", "Restore the project's own copy from Git."
        ) from error
