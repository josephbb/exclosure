"""Read which original file each file in a project came from.

An agent writes this list, so it is a claim. 'exclosure audit' checks it.
"""

import tomllib
from pathlib import PurePosixPath

from exclosure.core.errors import ExclosureError
from exclosure.core.project import OUTPUTS, Project

ORIGINS_FILE = "src/audit/origins.toml"
PROBLEMS_FILE = "src/audit/stumbling-blocks.md"

_PLACES = ("src", "tests", *OUTPUTS)


def read_origins(project: Project) -> dict[str, tuple[str, ...]]:
    """Return the stated originals of each file. Their paths start in data/raw/."""
    path = project.root / ORIGINS_FILE
    if path.is_symlink() or not path.is_file():
        return {}
    try:
        content = tomllib.loads(path.read_text())
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise _unusable(f"it is not valid TOML ({error})") from error
    origins = {}
    for name, stated in content.items():
        originals = [stated] if isinstance(stated, str) else stated
        # Without quotes, TOML reads the dot in src/clean.R as the start of a table.
        if not isinstance(originals, list) or not all(isinstance(item, str) for item in originals):
            raise _unusable(f"{name!r} must be a path in quotes, followed by a path or a list of paths")
        parts = PurePosixPath(name).parts
        if ".." in parts or not any(PurePosixPath(name).is_relative_to(place) for place in _PLACES):
            raise _unusable(f"{name!r} is not in one of: {', '.join(_PLACES)}")
        # People may write the whole path, and that is just as clear.
        origins[name] = tuple(item.removeprefix("data/raw/") for item in originals)
    return origins


def _unusable(reason: str) -> ExclosureError:
    return ExclosureError(f"Cannot use {ORIGINS_FILE}: {reason}.", "Correct the file.")
