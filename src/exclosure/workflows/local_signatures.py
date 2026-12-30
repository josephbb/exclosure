"""Sign what agents rely on with a key of this computer, so that nono can check it.

The signatures on manifests are for readers, who can check them anywhere. These are for this
computer, and no agent starts if they do not match.
"""

from exclosure.adapters import git, nono, nono_trust
from exclosure.colors import RED, colored
from exclosure.core.errors import ExclosureError
from exclosure.core.machine import trust_folder
from exclosure.core.manifest import sealed_files
from exclosure.core.project import INSTRUCTIONS, RAW, Project
from exclosure.workflows.sandbox import refuse_inside_session


def sign_instructions(project: Project) -> None:
    """Sign the project's AGENTS.md as it is now."""
    refuse_inside_session(f"sign {INSTRUCTIONS}")
    nono.require_nono()
    path = project.root / INSTRUCTIONS
    if path.is_symlink() or not path.is_file():
        raise ExclosureError(
            f"There is no file named {INSTRUCTIONS} in {project.root}.", "Restore it, for example from Git."
        )
    nono_trust.sign_file(path, trust_folder())


def instructions_are_signed(project: Project) -> bool:
    nono.require_nono()
    path = project.root / INSTRUCTIONS
    return path.is_file() and not path.is_symlink() and nono_trust.is_signed(path, trust_folder())


def require_signed_instructions(project: Project) -> None:
    """Stop if AGENTS.md is not the version that the user signed on this computer (AGT-21)."""
    if not instructions_are_signed(project):
        raise ExclosureError(
            f"The agent did not start, because you have not signed this version of {INSTRUCTIONS}.",
            "Something may have changed it. Read it, then run 'exclosure sign'.",
            "AGT-21",
        )


def describe_edits(project: Project) -> str | None:
    """Return how AGENTS.md differs from the last commit, or None if no commit contains it."""
    return git.describe_edits(project.root, INSTRUCTIONS)


def sign_data(project: Project) -> None:
    """Sign the files in the newest manifest. The caller has checked them against it."""
    refuse_inside_session("sign data")
    nono.require_nono()
    if why_nono_cannot_check(project):
        nono_trust.remove_contents_signature(project.raw)
    else:
        nono_trust.sign_contents(project.raw, _sealed_names(project), trust_folder())


def why_nono_cannot_check(project: Project) -> str:
    """Return why nono cannot check the sealed data as well, or nothing if it can."""
    return nono_trust.why_unsignable(_sealed_names(project))


def warn_if_only_one_check(project: Project) -> None:
    """Say so if only Exclosure's own check protects the sealed data (AGT-24)."""
    reason = why_nono_cannot_check(project)
    if reason:
        print(
            f"{colored('Warning:', RED)} nono cannot check this project's sealed data: {reason}.\n"
            "Only Exclosure's own check protects them. Agents still cannot change them.\n"
        )


def data_is_signed(project: Project) -> bool:
    nono.require_nono()
    if not project.raw.exists() and not _sealed_names(project):
        return True  # Some projects have no data.
    return nono_trust.is_contents_signed(project.raw, trust_folder())


def require_signed_data(project: Project) -> None:
    """Stop if nono finds other sealed files than this computer signed (AGT-23)."""
    if not why_nono_cannot_check(project) and not data_is_signed(project):
        raise ExclosureError(
            "The agent did not start, because this computer has not signed these sealed files for nono.",
            "This is normal if you cloned the project, or if someone else sealed new data. Run 'exclosure "
            "sign'.",
            "AGT-23",
        )


def _sealed_names(project: Project) -> list[str]:
    return [entry["path"].removeprefix(f"{RAW}/") for entry in sealed_files(project)]
