"""Make files read-only, so that a program outside the sandbox cannot change them by
accident (AGT-14, AGT-15).

This is a safety catch, not a lock: any program with the user's permissions can
remove it. The sandbox is what stops an agent.
"""

import stat
from pathlib import Path

from exclosure.core.project import PROJECT_FILE, Project

# Files that never change once written.
_SEALED = ("data/raw/**/*", "data/recorded/**/*", "records/**/*")
# Files that people edit by hand, so locking them is a nuisance unless they ask for it.
# Results are left out, because the project's own code must replace them.
_EDITED_BY_HAND = (PROJECT_FILE, "AGENTS.md", "config.toml", "manuscript/**/*.tex", "manuscript/**/*.bib")
_WRITE = stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH


def unlocked_files(project: Project) -> list[Path]:
    """Return the files that should be read-only but are not."""
    patterns = _SEALED + _EDITED_BY_HAND if project.high_security else _SEALED
    found = {path for pattern in patterns for path in project.root.glob(pattern)}
    # Changing a link's permissions would change the file it leads to, wherever that is.
    files = [path for path in found if path.is_file() and not path.is_symlink()]
    return sorted(path for path in files if path.stat().st_mode & _WRITE)


def lock_files(project: Project) -> list[Path]:
    """Make those files read-only, and return them."""
    files = unlocked_files(project)
    for path in files:
        lock(path)
    return files


def lock(path: Path) -> None:
    path.chmod(stat.S_IMODE(path.stat().st_mode) & ~_WRITE)
