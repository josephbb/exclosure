"""What Exclosure needs to know about a programming language.

Each language has a file in adapters/ that answers these questions. The rest of
Exclosure does not know which language a project uses.
"""

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class LockedPackage:
    """A package in a lockfile."""

    version: str
    # A web page about it, or the site that it comes from.
    page: str


class Language(ABC):
    """How one language installs packages and runs code.

    A library is a folder of installed packages. A home is a folder for files that a
    program keeps between runs, such as downloads.
    """

    name: str
    # Its name in a sentence, and what the name of a package looks like.
    title: str
    package_name: re.Pattern
    # Runs every stage of the project.
    main_script: str
    # Lists the packages that the user chose. In some languages, this is the lockfile.
    package_list: str
    # Lists the exact version of every package.
    lockfile: str
    # Folders with Exclosure's own scripts that the lock command runs.
    lock_scripts: tuple[Path, ...]
    # Where packages come from.
    package_sites: tuple[str, ...]
    # Whether an agent can install the project's packages itself, when it needs them.
    installs_when_needed: bool
    # Settings that only an agent needs, and the name of its own library in scratch/.
    agent_settings: dict[str, str]
    agent_library: str

    @abstractmethod
    def choose_command(self, packages: list[str]) -> list[str] | None:
        """Return the command that adds names to the package list, if the lock command does not."""

    @abstractmethod
    def lock_command(self, packages: list[str], run_code: bool = False) -> list[str]:
        """Return the command that adds packages to the lockfile, or writes the first one.

        It installs none of them. If one must run its own code to say what it needs, the command
        fails, unless it is told to run that code.
        """

    @abstractmethod
    def install_command(self) -> list[str]:
        """Return the command that installs the packages in the lockfile."""

    def install_error(self, output: str) -> str:
        """Return the part of a failed installation's output that explains the problem."""
        return "\n".join(output.strip().splitlines()[-15:])

    @abstractmethod
    def must_run_code(self, output: str) -> list[str]:
        """Return the packages whose own code would have to run, if the lock command failed because of that."""

    @abstractmethod
    def other_site(self, project: Path) -> dict[str, str]:
        """Return variables that make the installer use another site, if the usual one fails.

        There are none if no other site has the same packages.
        """

    @abstractmethod
    def interpreter(self, library: Path) -> Path:
        """Return the program that runs the code."""

    @abstractmethod
    def settings(self, library: Path, home: Path) -> dict[str, str]:
        """Return the variables that make programs use this library and home."""

    @abstractmethod
    def shared_files(self, home: Path) -> list[Path]:
        """Return the folders in the installer's home that a library depends on."""

    @abstractmethod
    def plain_name(self, package: str) -> str:
        """Return a package's name as the lockfile writes it, without a version."""

    @abstractmethod
    def locked_packages(self, lockfile: bytes) -> dict[str, LockedPackage]:
        """Return the packages in a lockfile by name."""

    @abstractmethod
    def chosen_packages(self, project: Path) -> list[str]:
        """Return the packages that the user chose, without those that they depend on."""
