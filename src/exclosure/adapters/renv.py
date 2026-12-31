"""Install packages for R, and run R code. Only this file knows how renv works.

A project's .Rprofile starts renv whenever R starts in the project folder. renv then
makes R use only the packages in the project's own library, and R's basic ones. Without
that, code could use any package that happens to be on the computer.
"""

import json
import os
import re
import shutil
import subprocess
import sys
from functools import cache
from pathlib import Path
from typing import ClassVar
from urllib.parse import urlsplit

from exclosure.core.errors import ExclosureError
from exclosure.core.language import Language, LockedPackage

# Every project has these: renv itself, a reader for config.toml, and a test tool.
_ALWAYS = ("renv", "RcppTOML", "testthat")
# This address leads to a copy of CRAN nearby. If that copy is broken, the main site may still work.
_CRAN = "https://cloud.r-project.org"
_MAIN_CRAN = "https://cran.r-project.org"
# CRAN has no ready-made packages for Linux. This copy of CRAN has them for most distributions.
_READY_FOR_LINUX = "https://packagemanager.posit.co/cran/latest"
_LOCK_PACKAGES = Path(__file__).parent / "lock_packages.R"


class R(Language):
    name = "r"
    title = "R"
    # A name only. CRAN lists just the newest version of each package.
    package_name = re.compile(r"[A-Za-z][A-Za-z0-9.]*[A-Za-z0-9]")
    main_script = "src/main.R"
    package_list = "renv.lock"
    lockfile = "renv.lock"
    lock_scripts = (_LOCK_PACKAGES.parent,)
    package_sites = tuple(urlsplit(address).hostname for address in (_CRAN, _READY_FOR_LINUX, _MAIN_CRAN))
    installs_when_needed = False
    agent_settings: ClassVar = {}
    agent_library = ".renv"

    def choose_command(self, packages: list[str]) -> list[str] | None:
        return None

    def lock_command(self, packages: list[str], run_code: bool = False) -> list[str]:
        # No package has to run its code for this, because CRAN's list says what each one needs.
        # --vanilla ignores the user's own R settings, which could add other packages.
        script = [str(_LOCK_PACKAGES), _CRAN, _MAIN_CRAN]
        return [str(_find_rscript()), "--vanilla", *script, *_ALWAYS, *packages]

    def install_command(self) -> list[str]:
        # renv updates its own files in the project that it restores. Naming an empty folder
        # as that project leaves the real one as it is.
        restore = 'renv::restore(project = tempdir(), lockfile = "renv.lock", prompt = FALSE)'
        return [str(_find_rscript()), "-e", restore]

    def install_error(self, output: str) -> str:
        # renv's call stack comes after the actionable package or system-library error.
        explanation = output.rsplit("\nTraceback (most recent calls last):", 1)[0]
        return super().install_error(explanation)

    def must_run_code(self, output: str) -> list[str]:
        return []

    def other_site(self, project: Path) -> dict[str, str]:
        try:
            sites = json.loads((project / self.lockfile).read_text())["R"]["Repositories"]
            only_cran = [site["URL"] for site in sites] == [_CRAN]
        except (ValueError, KeyError, TypeError):
            return {}  # renv has already said what is wrong with the file.
        # CRAN may have a different package with the same name as one from a private site.
        return {"RENV_CONFIG_REPOS_OVERRIDE": _MAIN_CRAN} if only_cran else {}

    def interpreter(self, library: Path) -> Path:
        return _find_rscript()

    def settings(self, library: Path, home: Path) -> dict[str, str]:
        ready = {"RENV_CONFIG_REPOS_OVERRIDE": _READY_FOR_LINUX} if sys.platform == "linux" else {}
        return {
            **ready,
            "RENV_PATHS_ROOT": str(home / "cache" / "renv"),
            "RENV_PATHS_LIBRARY": str(library),
            # renv calls its list of R's basic packages a sandbox. It is not Exclosure's.
            "RENV_PATHS_SANDBOX": str(home / "cache" / "renv-basic-packages"),
            # Read-only folders would stop the user from deleting the project.
            "RENV_SANDBOX_LOCKING_ENABLED": "FALSE",
            "RENV_CONFIG_SYNCHRONIZED_CHECK": "FALSE",
            # A helper that renv reaches over the network. In a build, which has no network,
            # each start of R would wait ten seconds for it.
            "RENV_WATCHDOG_ENABLED": "FALSE",
            # The computer may have several copies of R, and their packages differ.
            "PATH": f"{_find_rscript().parent}{os.pathsep}{os.environ['PATH']}",
        }

    def shared_files(self, home: Path) -> list[Path]:
        return [home / "cache" / "renv"]  # A library is made of links to this folder.

    def plain_name(self, package: str) -> str:
        return package

    def locked_packages(self, lockfile: bytes) -> dict[str, LockedPackage]:
        return {
            name: LockedPackage(package["Version"], f"https://cran.r-project.org/package={name}")
            for name, package in json.loads(lockfile)["Packages"].items()
        }

    def chosen_packages(self, project: Path) -> list[str]:
        packages = json.loads((project / self.lockfile).read_text())["Packages"]
        needed = {
            entry.split()[0].split("(")[0]
            for package in packages.values()
            for kind in ("Depends", "Imports", "LinkingTo")
            for entry in package.get(kind, [])
        }
        return sorted(set(packages) - needed - set(_ALWAYS))


@cache
def _find_rscript() -> Path:
    """Return the copy of R to use.

    On macOS, R from CRAN can use packages that are ready to run. Other copies, such as
    those from Nix, must build each package, which is slow and often fails.
    """
    folders = os.environ["PATH"].split(os.pathsep)
    found = [Path(path).resolve() for folder in folders if (path := shutil.which("Rscript", path=folder))]
    if not found:
        raise ExclosureError("Cannot find R.", "Install it from https://cran.r-project.org, then try again.")
    if sys.platform == "darwin":
        return next((path for path in found if _uses_ready_packages(path)), found[0])
    return found[0]


def _uses_ready_packages(rscript: Path) -> bool:
    result = subprocess.run(
        [rscript, "--vanilla", "-e", "cat(.Platform$pkgType)"],
        capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False,
    )  # fmt: skip
    return "binary" in result.stdout
