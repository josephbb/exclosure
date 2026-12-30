"""Read approvals and check who signed them.

An approval is a signed Git tag named approved/0001, approved/0002, and so on. It marks
a version of the project code that the signer accepts (APR-1, APR-2). Its message gives the
reason, then the SHA-256 hash of each file, so the signature covers the files too (APR-8).
"""

import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

from exclosure.adapters import git
from exclosure.core import signing
from exclosure.core.errors import ExclosureError
from exclosure.core.project import Project

_NAME = re.compile(r"approved/\d{4,}")
_SIGNATURE_START = b"-----BEGIN SSH SIGNATURE-----"
# Below it, each line has the format of 'shasum -a 256', so people can check it without Exclosure.
_HEADING = "\n\nSHA-256 of each approved file:\n"
_HASH_LINE = re.compile(r"([0-9a-f]{64})  (.+)")


@dataclass(frozen=True)
class Approval:
    name: str
    commit: str
    reason: str
    files: dict[str, str] | None  # Exclosure 0.1.4 and earlier did not list them.


def message(reason: str, files: dict[str, str]) -> str:
    """Return what the signer signs: the reason, then the hash of each file."""
    for name in files:
        # Git trims the ends of lines, and a name with a line break could pass as two files.
        if not name.isprintable() or name != name.strip():
            raise ExclosureError(
                f"An approval cannot list a file named {name!r}.",
                "Rename it without line breaks or spaces at the ends, then commit the change.",
                "APR-8",
            )
    return reason + _HEADING + "\n".join(f"{digest}  {name}" for name, digest in sorted(files.items()))


def newest_name(project: Project) -> str | None:
    names = [name for name in git.tag_names(project.root) if _NAME.fullmatch(name)]
    return max(names, key=_number, default=None)


def next_name(project: Project) -> str:
    newest = newest_name(project)
    return f"approved/{_number(newest) + 1 if newest else 1:04d}"


def newest_approval(project: Project, public_key: str) -> Approval | None:
    """Return the newest approval, or stop if this key did not sign it."""
    name = newest_name(project)
    if name is None:
        return None
    content = git.read_tag(project.root, name)
    start = content.find(_SIGNATURE_START)
    signed, signature = content[:start], content[start:]
    with tempfile.NamedTemporaryFile() as file:
        file.write(signature)
        file.flush()
        valid = start >= 0 and signing.signature_is_valid(signed, Path(file.name), public_key, "git")
    headers, _, text = signed.decode(errors="replace").partition("\n\n")
    fields = dict(line.split(" ", 1) for line in headers.splitlines() if " " in line)
    # The name is part of what was signed, so an old approval cannot pass as a newer one.
    if not valid or fields.get("tag") != name or fields.get("type") != "commit":
        raise ExclosureError(
            f"{name} is not a valid approval, or this key did not sign it.",
            f"Find out who made it with 'git show {name}'. If it is not yours, delete it.",
            "APR-2",
        )
    # Exclosure adds its list last, so a reason that contains the heading changes nothing.
    reason, listed, hashes = text.rpartition(_HEADING)
    if not listed:
        return Approval(name, fields["object"], text.strip(), None)
    return Approval(name, fields["object"], reason.strip(), _read_hashes(name, hashes))


def _read_hashes(name: str, text: str) -> dict[str, str]:
    lines = [_HASH_LINE.fullmatch(line) for line in text.strip("\n").split("\n")]
    if not all(lines):
        raise ExclosureError(
            f"{name} has a damaged list of files.", "Run 'exclosure approve' to approve the code again.", "APR-8"
        )
    return {path: digest for digest, path in (line.groups() for line in lines)}


def _number(name: str) -> int:
    return int(name.rsplit("/", 1)[1])
