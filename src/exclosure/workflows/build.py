"""Produce the results from committed code and sealed data, with no agent."""

import os
import platform
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from exclosure import STANDARD_VERSION
from exclosure.colors import GREEN, colored
from exclosure.core.build_signature import signed_build
from exclosure.core.errors import ExclosureError
from exclosure.core.machine import Machine
from exclosure.core.manifest import hash_file, manifest_paths, sealed_files
from exclosure.core.network import NONE, Network
from exclosure.core.project import OUTPUTS, Project
from exclosure.core.records import describe_files, latest_build, output_files, write_record
from exclosure.verify.report import require_sealed_data
from exclosure.workflows.approve import require_approved, require_committed, require_decided
from exclosure.workflows.clean_copy import CleanCopy, open_clean_copy
from exclosure.workflows.publication import publication_lock, publish_outputs
from exclosure.workflows.sandbox import refuse_inside_session
from exclosure.workflows.signer import require_same_signer

# How often someone can type the passphrase that signs a build.
_TRIES = 3


def build_project(project: Project) -> Path:
    """Run the committed code in a clean copy, replace the outputs, and return the record.

    If anything goes wrong, the project's earlier outputs stay as they were.
    """
    refuse_inside_session("build the results")
    require_sealed_data(project, "The build did not start", "BLD-1")
    commit = require_committed(project)
    require_decided(project)
    approval = require_approved(project)
    # The analysis can take hours, so find these problems before it starts.
    latest_build(project)
    machine = require_same_signer(project)

    started = datetime.now(UTC)
    with open_clean_copy(project, commit, approval.files) as copy:
        _run(copy)
        outputs = _checked_outputs(copy)
        # The data could have changed while the code was reading them.
        require_sealed_data(project, "The build does not count", "BLD-1")
        content = {
            "standard": STANDARD_VERSION,
            "commit": commit,
            "approval": approval.name,
            "command": [copy.language.interpreter(copy.library).name, copy.language.main_script],
            "started_at": started.isoformat(timespec="seconds"),
            "finished_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "inputs": _describe_inputs(project, approval.files),
            "outputs": describe_files(copy.root, outputs),
            "environment": _describe_environment(copy),
        }
        content = _sign(project, content, machine)
        moved = _replace_outputs(project, copy.root, outputs)
        with publication_lock(project), moved as saved:
            record = write_record(project, content)

    print(colored(f"\nBuilt {len(outputs)} file(s) from commit {commit[:7]}, {approval.name}.", GREEN))
    if saved:
        print(f"Moved earlier files that no build made to {saved.relative_to(project.root)}/.")
    print(f"The record is {record.relative_to(project.root)}. Commit it together with the results.")
    return record


def _sign(project: Project, content: dict, machine: Machine) -> dict:
    """Sign the record. Ask again after a mistyped passphrase, because the analysis is already done."""
    for _ in range(_TRIES - 1):
        try:
            return signed_build(project, content, machine.signer_name, machine.signing_key)
        except ExclosureError as error:
            print(f"{error.message}\nTry again. To stop and keep the earlier results, press Ctrl+C.", flush=True)
    return signed_build(project, content, machine.signer_name, machine.signing_key)


def _run(copy: CleanCopy) -> None:
    writable = [copy.root / name for name in OUTPUTS]
    for folder in writable:
        folder.mkdir(parents=True)
    exit_code = copy.run([copy.language.main_script], writable, Network(NONE))
    if exit_code != 0:
        raise ExclosureError(
            f"The code stopped with exit code {exit_code}. The earlier results have not changed.",
            "Correct the code, commit it, and build again. To try it first, use 'exclosure run'.",
        )


def _checked_outputs(copy: CleanCopy) -> list[Path]:
    outputs = output_files(copy.root)
    unusual = [
        str(path.relative_to(copy.root)) for path in outputs if path.is_symlink() or not path.is_file()
    ]
    if unusual:
        raise ExclosureError(
            f"The code produced links instead of files: {', '.join(unusual)}.", "Write ordinary files."
        )
    if not outputs:
        raise ExclosureError(
            "The code ran but wrote no files. The earlier results have not changed.",
            f"Add your stages to STAGES in {copy.language.main_script}, and write their output to results/.",
        )
    return outputs


@contextmanager
def _replace_outputs(project: Project, copy: Path, outputs: list[Path]) -> Iterator[Path | None]:
    """Put the new outputs in place. Return where any files that no build made went."""
    earlier = latest_build(project)
    hashes = earlier.outputs if earlier else {}
    aside = project.root / "scratch" / "replaced-results" / f"{datetime.now():%Y-%m-%d-%H%M%S}"
    with publish_outputs(project, copy, outputs, hashes, aside) as saved:
        yield saved


def _describe_inputs(project: Project, code: dict[str, str]) -> dict:
    manifests = manifest_paths(project)
    return {
        "manifest": manifests[-1].name if manifests else None,
        "manifest_sha256": hash_file(manifests[-1]) if manifests else None,
        "files": [{"path": file["path"], "sha256": file["sha256"]} for file in sealed_files(project)],
        "code": [{"path": path, "sha256": digest} for path, digest in code.items()],
    }


def _describe_environment(copy: CleanCopy) -> dict:
    language = copy.language
    version = subprocess.run(
        [language.interpreter(copy.library), "--version"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, stdin=subprocess.DEVNULL, check=False,
    )  # fmt: skip
    return {
        "system": platform.platform(),
        "processor": platform.machine(),
        "threads": os.cpu_count(),
        "language": version.stdout.strip(),
        "lockfile": language.lockfile,
        "lockfile_sha256": hash_file(copy.root / language.lockfile),
    }


def reproduce(project: Project, commit: str, code: dict[str, str]) -> tuple[list[dict], dict]:
    """Run the whole analysis from the recorded commit without publishing anything (VER-6, VER-9)."""
    refuse_inside_session("rebuild the results")
    with open_clean_copy(project, commit, code) as copy:
        _run(copy)
        require_sealed_data(project, "The rebuild does not count", "VER-6")
        outputs = describe_files(copy.root, _checked_outputs(copy))
        return outputs, _describe_environment(copy)
