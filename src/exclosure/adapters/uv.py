"""Install packages for Python, and run Python code. Only this file knows how uv works."""

import os
import re
import tomllib
from pathlib import Path
from typing import ClassVar

from exclosure.core.language import Language


class Python(Language):
    name = "python"
    title = "Python"
    # A name, then any extras and versions. Web addresses and options do not match.
    package_name = re.compile(
        r"[A-Za-z0-9][A-Za-z0-9._-]*(\[[A-Za-z0-9._,-]+\])?([<>=!~]=?[0-9A-Za-z.*+!,<>=~ ]+)?"
    )
    main_script = "src/main.py"
    lockfile = "uv.lock"
    package_sites = (
        "pypi.org",
        "files.pythonhosted.org",
        # Python itself, which uv downloads if the computer has no suitable version.
        "releases.astral.sh",
        "github.com",
        "release-assets.githubusercontent.com",
    )
    installs_when_needed = True
    # An agent cannot change uv.lock, so uv must not try to.
    agent_settings: ClassVar = {"UV_FROZEN": "1"}
    agent_library = ".venv"

    def lock_command(self, packages: list[str]) -> list[str]:
        return ["uv", "lock", "--quiet"]  # The packages are in pyproject.toml.

    def install_command(self) -> list[str]:
        return ["uv", "sync", "--locked", "--quiet"]

    def other_site(self, project: Path) -> dict[str, str]:
        return {}

    def interpreter(self, library: Path) -> Path:
        return library / "bin" / "python"

    def settings(self, library: Path, home: Path) -> dict[str, str]:
        return {
            "UV_PROJECT_ENVIRONMENT": str(library),
            "UV_CACHE_DIR": str(home / "cache" / "uv"),
            "UV_PYTHON_INSTALL_DIR": str(home / "python"),
            # Lets the code start Python itself, for example to use several processor cores.
            "PATH": os.pathsep.join([str(library / "bin"), *_folders_with_programs()]),
        }

    def shared_files(self, home: Path) -> list[Path]:
        return [home / "python"]

    def chosen_packages(self, project: Path) -> list[str]:
        settings = tomllib.loads((project / "pyproject.toml").read_text())
        return settings.get("project", {}).get("dependencies", [])


def _folders_with_programs() -> list[str]:
    """Return the folders where the user's terminal looks for programs, except virtual environments.

    The user may have activated one for another project. The project must not depend on it. The
    sandbox hides most of it, and since version 0.14, uv stops at a Python that it can only partly read.
    """
    folders = os.environ["PATH"].split(os.pathsep)
    return [folder for folder in folders if not (Path(folder).parent / "pyvenv.cfg").exists()]
