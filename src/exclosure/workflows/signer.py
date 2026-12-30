"""Keep each project to one signing key, and choose a place for a new one."""

import os
from pathlib import Path

from exclosure.core import signing
from exclosure.core.errors import ExclosureError
from exclosure.core.machine import Machine, require_machine
from exclosure.core.manifest import manifest_paths, signature_path
from exclosure.core.project import Project

DEFAULT_KEY = "~/.ssh/exclosure_ed25519"
NEW_KEY_GUIDE = "https://exclosure.dev/how-to/troubleshoot.html"


def require_same_signer(project: Project) -> Machine:
    """Return this computer's settings, or stop if its key did not sign the project (SIG-6).

    Every check uses one key for the whole project, so a record that is signed with a
    second key would make all of them fail. This looks at the signatures, because the
    public key in the project could have been replaced.
    """
    machine = require_machine()
    key = signing.public_key_of(machine.signing_key)
    for manifest in manifest_paths(project):
        if not signing.signature_is_valid(manifest.read_bytes(), signature_path(manifest), key):
            raise ExclosureError(
                "This computer's key did not sign the records in this project, so it cannot add to them.",
                "If it is someone else's project, ask them to do this. To see whether a record was changed, "
                f"run 'exclosure verify'. If you made a new key, follow these steps: {NEW_KEY_GUIDE}",
                "SIG-6",
            )
    return machine


def unused_key_path() -> Path:
    """Return a place for a new key where no file is in the way (SIG-8)."""
    first = Path(DEFAULT_KEY).expanduser()
    path, number = first, 1
    while os.path.lexists(path) or os.path.lexists(f"{path}.pub"):
        number += 1
        path = first.with_name(f"{first.name}_{number}")
    return path
