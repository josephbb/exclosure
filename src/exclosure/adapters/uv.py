"""Install packages for Python, and run Python code. Only this file knows how uv works."""

import os
import re
import tomllib
from pathlib import Path
from typing import ClassVar

from exclosure.core.language import Language, LockedPackage

_PYPI = "https://pypi.org/simple"


class Python(Language):
    name = "python"
    title = "Python"
    # A name, then any extras and versions. Web addresses and options do not match.
    package_name = re.compile(
        r"[A-Za-z0-9][A-Za-z0-9._-]*(\[[A-Za-z0-9._,-]+\])?([<>=!~]=?[0-9A-Za-z.*+!,<>=~ ]+)?"
    )
    main_script = "src/main.py"
    package_list = "pyproject.toml"
    lockfile = "uv.lock"
    lock_scripts = ()
    package_sites = (
        "pypi.org",
        "files.pythonhosted.org",
        # Python itself, which uv downloads if the computer has no suitable version.
        "releases.astral.sh",
        "github.com",
        "release-assets.githubusercontent.com",
    )
    installs_when_needed = True
    # An agent cannot change uv.lock, so uv must not try to. A project's own settings for uv are there to
    # protect the user's computer (PRJ-7). In the sandbox, they would only keep an agent from its packages.
    agent_settings: ClassVar = {"UV_FROZEN": "1", "UV_NO_CONFIG": "1"}
    agent_library = ".venv"

    def choose_command(self, packages: list[str]) -> list[str] | None:
        # With --frozen, uv writes the names down and does nothing else.
        return ["uv", "add", "--quiet", "--frozen", "--", *packages]

    def lock_command(self, packages: list[str], run_code: bool = False) -> list[str]:
        # The packages are in pyproject.toml. These options apply whatever that file says.
        return ["uv", "lock", "--quiet", "--build" if run_code else "--no-build"]

    def install_command(self) -> list[str]:
        # A package may have to run its own code to be installed. In the sandbox it can, whatever the
        # project's settings say.
        return ["uv", "sync", "--locked", "--quiet", "--build"]

    def must_run_code(self, output: str) -> list[str]:
        return re.findall(r"`([^`]+)` because building from source is disabled", output)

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

    def plain_name(self, package: str) -> str:
        name = re.split(r"[\[<>=!~ ]", package)[0]
        return re.sub(r"[-_.]+", "-", name).lower()

    def locked_packages(self, lockfile: bytes) -> dict[str, LockedPackage]:
        found: dict[str, LockedPackage] = {}
        for package in tomllib.loads(lockfile.decode()).get("package", []):
            name, source = package["name"], package["source"]
            if "virtual" in source or "editable" in source:
                continue  # This is the project itself.
            site = str(next(iter(source.values()), ""))
            page = f"https://pypi.org/project/{name}/" if site == _PYPI else site
            # A project can need one version for some computers, and another for others.
            earlier = f"{found[name].version} or " if name in found else ""
            found[name] = LockedPackage(earlier + package["version"], page)
        return found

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
