"""Produce the results from committed code and sealed data, with no agent."""

import json
import os
import platform
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from exclosure import STANDARD_VERSION
from exclosure.adapters import git
from exclosure.adapters.languages import language_of
from exclosure.colors import GREEN, colored
from exclosure.core.errors import ExclosureError
from exclosure.core.language import Language
from exclosure.core.machine import build_home
from exclosure.core.manifest import hash_file, list_entries, manifest_paths, sealed_files
from exclosure.core.network import NONE, Network
from exclosure.core.project import OUTPUTS, PROTECTED, Project
from exclosure.core.records import describe_files, output_files, record_paths, write_record
from exclosure.verify.report import require_sealed_data
from exclosure.workflows.approve import current_approval, require_committed, require_decided
from exclosure.workflows.code import install_packages, open_code, run_script, temporary_workspace
from exclosure.workflows.sandbox import check_sandbox, refuse_inside_session


def build_project(project: Project) -> Path:
    """Run the committed code in a clean copy, replace the outputs, and return the record.

    If anything goes wrong, the project's earlier outputs stay as they were.
    """
    refuse_inside_session("build the results")
    require_sealed_data(project, "The build did not start", "BLD-1")
    commit = require_committed(project)
    require_decided(project)
    approval = _require_approved(project)

    started = datetime.now(UTC)
    with temporary_workspace() as workspace:
        copy = _copy_project(project, commit, workspace / project.root.name)
        language, library = language_of(Project(copy)), workspace / "installed" / "packages"
        install_packages(language, copy, library, build_home())
        _run(project, copy, language, library, workspace / "home")
        outputs = _checked_outputs(copy, language)
        # The data could have changed while the code was reading them.
        require_sealed_data(project, "The build does not count", "BLD-1")
        content = {
            "standard": STANDARD_VERSION,
            "commit": commit,
            "approval": approval,
            "command": [language.interpreter(library).name, language.main_script],
            "started_at": started.isoformat(timespec="seconds"),
            "finished_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "inputs": _describe_inputs(project),
            "outputs": describe_files(copy, outputs),
            "environment": _describe_environment(copy, language, library),
        }
        moved = _replace_outputs(project, copy, outputs)
    record = write_record(project, content)

    print(colored(f"\nBuilt {len(outputs)} file(s) from commit {commit[:7]}, {approval}.", GREEN))
    if moved:
        print(f"Moved earlier files that no build made to {moved.relative_to(project.root)}/.")
    print(f"The record is {record.relative_to(project.root)}. Commit it together with the results.")
    return record


def _require_approved(project: Project) -> str:
    approval = current_approval(project)
    if approval is None:
        raise ExclosureError(
            "This version of the project code has not been approved.",
            "Read the changes, then run 'exclosure approve'.",
            "BLD-2",
        )
    return approval.name


def _copy_project(project: Project, commit: str, copy: Path) -> Path:
    """Write the committed files to a folder that has the sealed data and no outputs."""
    copy.mkdir()
    git.copy_commit(project.root, commit, copy, without={"scratch", "data", "results"})
    for name in OUTPUTS:
        (copy / name).mkdir(parents=True)
    for folder in (project.raw, project.recorded):
        # A link, because the data may be large. The sandbox keeps them read-only.
        if folder.is_dir():
            (copy / folder.relative_to(project.root)).symlink_to(folder)
    return copy


def _run(project: Project, copy: Path, language: Language, library: Path, home: Path) -> None:
    readable = [copy, *(folder for folder in (project.raw, project.recorded) if folder.is_dir())]
    writable = [copy / name for name in OUTPUTS]
    with open_code(language, library, readable, writable, home, Network(NONE)) as sandbox:
        protected = [copy, copy / "src", *(project.root / name for name in ("", "src", ".git", *PROTECTED))]
        check_sandbox(sandbox, copy, writable[0], protected, list_entries(project.raw))
        exit_code = run_script(sandbox, [language.main_script], copy)
    if exit_code != 0:
        raise ExclosureError(
            f"The code stopped with exit code {exit_code}. The earlier results have not changed.",
            "Correct the code, commit it, and build again. To try it first, use 'exclosure run'.",
        )


def _checked_outputs(copy: Path, language: Language) -> list[Path]:
    outputs = output_files(copy)
    unusual = [str(path.relative_to(copy)) for path in outputs if path.is_symlink() or not path.is_file()]
    if unusual:
        raise ExclosureError(
            f"The code produced links instead of files: {', '.join(unusual)}.", "Write ordinary files."
        )
    if not outputs:
        raise ExclosureError(
            "The code ran but wrote no files. The earlier results have not changed.",
            f"Add your stages to STAGES in {language.main_script}, and write their output to results/.",
        )
    return outputs


def _replace_outputs(project: Project, copy: Path, outputs: list[Path]) -> Path | None:
    """Put the new outputs in place. Return where any files that no build made went."""
    records = record_paths(project)
    built = json.loads(records[-1].read_bytes())["outputs"] if records else []
    hashes = {entry["path"]: entry["sha256"] for entry in built}
    aside = project.root / "scratch" / "replaced-results" / f"{datetime.now():%Y-%m-%d-%H%M%S}"
    moved = False
    for path in output_files(project.root):
        name = path.relative_to(project.root)
        if path.is_file() and not path.is_symlink() and hashes.get(str(name)) == hash_file(path):
            path.unlink()  # The build that made it can make it again.
        else:
            (aside / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.move(path, aside / name)
            moved = True
    for path in outputs:
        target = project.root / path.relative_to(copy)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(path, target)
    return aside if moved else None


def _describe_inputs(project: Project) -> dict:
    manifests = manifest_paths(project)
    return {
        "manifest": manifests[-1].name if manifests else None,
        "manifest_sha256": hash_file(manifests[-1]) if manifests else None,
        "files": [{"path": file["path"], "sha256": file["sha256"]} for file in sealed_files(project)],
    }


def _describe_environment(copy: Path, language: Language, library: Path) -> dict:
    version = subprocess.run(
        [language.interpreter(library), "--version"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, stdin=subprocess.DEVNULL,
    )  # fmt: skip
    return {
        "system": platform.platform(),
        "processor": platform.machine(),
        "threads": os.cpu_count(),
        "language": version.stdout.strip(),
        "lockfile": language.lockfile,
        "lockfile_sha256": hash_file(copy / language.lockfile),
    }
