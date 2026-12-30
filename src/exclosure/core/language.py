"""What Exclosure needs to know about a programming language.

Each language has a file in adapters/ that answers these questions. The rest of
Exclosure does not know which language a project uses.
"""

import re
from abc import ABC, abstractmethod
from pathlib import Path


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
    # Lists the exact version of every package.
    lockfile: str
    # Where packages come from.
    package_sites: tuple[str, ...]
    # Whether an agent can install the project's packages itself, when it needs them.
    installs_when_needed: bool
    # Settings that only an agent needs, and the name of its own library in scratch/.
    agent_settings: dict[str, str]
    agent_library: str

    @abstractmethod
    def lock_command(self, packages: list[str]) -> list[str]:
        """Return the command that writes a new project's lockfile."""

    @abstractmethod
    def install_command(self) -> list[str]:
        """Return the command that installs the packages in the lockfile."""

    def install_error(self, output: str) -> str:
        """Return the part of a failed installation's output that explains the problem."""
        return "\n".join(output.strip().splitlines()[-15:])

    @abstractmethod
    def refused_code(self, output: str) -> str | None:
        """Return the next step, if the output says that a package can be used only by running its code."""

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
    def chosen_packages(self, project: Path) -> list[str]:
        """Return the packages that the user chose, without those that they depend on."""
