"""Mark a version of the project code as accepted by the signer."""

import tomllib
from collections.abc import Callable

from exclosure.adapters import git
from exclosure.core import signing
from exclosure.core.approvals import Approval, message, newest_approval, next_name
from exclosure.core.code import hash_commit
from exclosure.core.errors import ExclosureError
from exclosure.core.manifest import manifest_paths, write_manifest
from exclosure.core.project import PROJECT_CODE, Project
from exclosure.workflows.sandbox import refuse_inside_session
from exclosure.workflows.signer import require_same_signer


def current_approval(project: Project) -> Approval | None:
    """Return the newest approval, if it covers the committed project code.

    An approval without hashes does not count. The signer has to approve the code again (APR-8).
    """
    approval = _newest(project)
    if approval and approval.files == hash_commit(project, "HEAD"):
        return approval
    return None


def require_approved(project: Project, requirement: str = "BLD-2") -> Approval:
    """Return the current approval, or stop if the code has changed since."""
    approval = current_approval(project)
    if approval is None:
        raise ExclosureError(
            "This version of the project code has not been approved.",
            "Read the changes, then run 'exclosure approve'.",
            requirement,
        )
    return approval


def approve_code(project: Project, ask_reason: Callable[[str], str | None]) -> Approval | None:
    """Show what is new, ask for the reason, and sign an approval of the current commit.

    The question receives a summary. If the answer is None, nothing is approved.
    """
    refuse_inside_session("approve code")
    commit = require_committed(project)
    require_decided(project)
    files = hash_commit(project, commit)
    message("", files)  # Find a file name that cannot be signed before asking anything.
    reason = ask_reason(_describe_changes(project, commit))
    if not reason:
        return None
    machine = require_same_signer(project)
    if not manifest_paths(project):
        # Records the signer's public key, and that there are no raw data so far.
        print("Signing an empty list of raw data first, because nothing has been sealed.")
        write_manifest(project, [], machine.signer_name, machine.signing_key)
    git.sign_tag(project.root, next_name(project), commit, message(reason, files), machine.signing_key)
    return _newest(project)


def require_committed(project: Project) -> str:
    """Return the current commit, or stop if it does not hold all the project code."""
    commit = git.current_commit(project.root)
    next_step = "Review and commit the project, then try again."
    if commit is None:
        raise ExclosureError("The project has no commits.", next_step, "BLD-3")
    changed = git.uncommitted_files(project.root, PROJECT_CODE)
    if changed:
        raise ExclosureError(
            f"These files have uncommitted changes: {', '.join(changed)}.", next_step, "BLD-3"
        )
    return commit


def require_decided(project: Project) -> None:
    """Stop if config.toml still has a choice that is marked DECIDE."""
    path = project.root / "config.toml"
    if not path.is_file():
        return
    try:
        text = path.read_text()
        tomllib.loads(text)
    except (ValueError, RecursionError) as error:
        raise ExclosureError(f"config.toml is not valid TOML: {error}", "Correct the file.") from error
    # The mark can be a value or part of a comment, so look at the text, not the settings.
    undecided = [line.strip() for line in text.splitlines() if "DECIDE" in line]
    if undecided:
        raise ExclosureError(
            "config.toml still has choices for you to make:\n    " + "\n    ".join(undecided),
            "Choose each value, replace its DECIDE note with your reason, then commit the file.",
            "CFG-6",
        )


def _newest(project: Project) -> Approval | None:
    return newest_approval(project, signing.public_key_of(require_same_signer(project).signing_key))


def _describe_changes(project: Project, commit: str) -> str:
    """List the commits and files that the signer has not approved yet (APR-4)."""
    earlier = _newest(project)
    commits = git.describe_commits(project.root, earlier.commit if earlier else None, commit, PROJECT_CODE)
    heading = f"Since {earlier.name}" if earlier else "Nothing has been approved before"
    look = f"git diff {earlier.name} -- {' '.join(PROJECT_CODE)}" if earlier else "git log -p"
    if earlier and earlier.files is None:
        heading = f"{earlier.name} does not list a SHA-256 hash of each file, so it no longer counts.\n{heading}"
    return f"{heading}:\n{commits or '  no commit changed the project code'}\n\nTo read the changes: {look}"
