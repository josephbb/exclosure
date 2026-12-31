"""Update Exclosure to its newest release, once the release's signature is checked.

The check uses the keys that came with the version already on this computer. A download could
bring keys of its own, so its install.sh runs only after the check (SUP-4).
"""

import re
import subprocess
import sys
import tempfile
from pathlib import Path

from exclosure import __version__
from exclosure.adapters import git
from exclosure.core.errors import ExclosureError
from exclosure.core.machine import config_path
from exclosure.core.signing import read_public_key, read_signed_tag

ADDRESS = "https://github.com/josephbb/exclosure.git"
# Each file is one public key. A second one lets a new key take over from an old one.
RELEASE_KEYS = Path(__file__).parents[1] / "release_keys"
_VERSION = re.compile(r"v?(\d+)\.(\d+)\.(\d+)(.*)")


def newer_release() -> str | None:
    """Return the tag of the newest release, or None if this version is as new (SUP-5).

    Early versions, such as 0.2.0rc1, are only for people who choose them.
    """
    if "Cellar" in Path(sys.prefix).parts:
        raise ExclosureError(
            "Homebrew installed this copy of Exclosure, so Homebrew has to update it.",
            "Run 'brew update', then 'brew upgrade josephbb/tap/exclosure'.",
        )
    releases = [name for name in git.remote_tag_names(ADDRESS) if re.fullmatch(r"v\d+\.\d+\.\d+", name)]
    newest = max(releases, key=_order, default=None)
    return newest if newest and _order(newest) > _order(__version__) else None


def install_release(name: str) -> int:
    """Download a release, check who signed it, and run its installer. Return the installer's exit code."""
    # Agents can write to the temporary folder, so one could change the files after the check.
    safe = config_path().parent
    safe.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=safe, prefix="update-") as folder:
        copy = Path(folder) / "exclosure"
        commit = git.fetch_version(ADDRESS, f"refs/tags/{name}", copy)
        tag = git.read_fetched_tag(copy)
        keys = [read_public_key(path) for path in RELEASE_KEYS.glob("*.pub")]
        signed = [read_signed_tag(tag, name, key) for key in keys]
        if commit not in [release[0] for release in signed if release]:
            raise ExclosureError(
                f"Nothing was installed, because no key that Exclosure {__version__} knows signed {name}.",
                "Do not install it another way. Tell us: https://github.com/josephbb/exclosure/blob/main/SECURITY.md",
                "SUP-4",
            )
        print(f"The signature of {name} is right. Updating from {__version__}.", flush=True)
        return subprocess.run([copy / "install.sh"], check=False).returncode


def _order(version: str) -> tuple[int, int, int, bool]:
    """Return what to sort versions by. An early one comes before the version that it leads to."""
    major, minor, patch, early = _VERSION.fullmatch(version).groups()
    return int(major), int(minor), int(patch), not early
