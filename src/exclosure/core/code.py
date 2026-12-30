"""Compare the project code with SHA-256 hashes that the signer approved.

Git names each version by a SHA-1 hash, which two different files can share. Git can also
be told to overlook a changed file. So these checks read every file themselves (APR-8).
"""

import hashlib
import os

from exclosure.adapters import git
from exclosure.core.manifest import hash_file
from exclosure.core.project import PROJECT_CODE, Project


def hash_commit(project: Project, commit: str) -> dict[str, str]:
    """Return the path and hash of each project code file in a commit."""
    files = git.read_commit(project.root, commit, PROJECT_CODE)
    return {str(path): hashlib.sha256(content).hexdigest() for path, _, content in files}


def changed_code(project: Project, expected: dict[str, str]) -> list[str]:
    """Return the project code files that do not match these hashes, including new files."""
    changed = {name for name, digest in expected.items() if not _matches(project, name, digest)}
    present = {
        name for name in git.list_files(project.root, PROJECT_CODE) if os.path.lexists(project.root / name)
    }
    return sorted(changed | (present - expected.keys()))


def _matches(project: Project, name: str, digest: str) -> bool:
    path = project.root / name
    return path.is_file() and not path.is_symlink() and hash_file(path) == digest
