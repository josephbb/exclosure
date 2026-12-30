"""Check a project. These checks need no agent, sandbox or signing key (VER-1)."""

import json
import re
from collections.abc import Collection, Iterator
from dataclasses import dataclass
from pathlib import Path

from exclosure import STANDARD_VERSION
from exclosure.adapters import git
from exclosure.core import signing
from exclosure.core.approvals import newest_approval, newest_name
from exclosure.core.build_signature import check_build_signature
from exclosure.core.errors import ExclosureError
from exclosure.core.machine import load_machine
from exclosure.core.manifest import hash_file, list_entries, manifest_paths, signature_path
from exclosure.core.project import PROJECT_CODE, Project
from exclosure.core.records import latest_build, output_files, record_paths

PASSED, FAILED, NOT_CHECKED = "passed", "FAILED", "not checked"


@dataclass(frozen=True)
class Result:
    """The outcome of one check (VER-2)."""

    requirement: str
    status: str
    message: str
    next_step: str = ""


@dataclass(frozen=True)
class Manifest:
    """One manifest as read from disk. Content is None if it is not usable."""

    path: Path
    raw: bytes
    content: dict | None


def check_sealed_data(
    project: Project, trusted_key: Path | None = None, ignoring: Collection[Path] = ()
) -> list[Result]:
    """Check the manifests, the signatures and every sealed file.

    Files in ignoring do not count as unsealed, because they are about to be sealed.
    """
    present = [*list_entries(project.raw), *list_entries(project.recorded)]
    present = [path for path in present if path not in ignoring]
    try:
        manifests = [_read(path) for path in manifest_paths(project)]
    except ExclosureError as error:
        return [Result("RAW-6", FAILED, error.message, error.next_step)]
    if not manifests:
        return list(_check_nothing_sealed(project, present))
    results = [*_check_history(manifests), *_check_signatures(project, manifests, trusted_key)]
    newest = manifests[-1].content
    if newest is not None:
        results += [*_check_descriptions(newest), *_check_files(project, newest, present)]
    return results


def check_project(project: Project, trusted_key: Path | None = None) -> list[Result]:
    """Run every check, and list what this release does not check."""
    return [
        _check_standard_version(project),
        *check_sealed_data(project, trusted_key),
        _check_no_private_key(project),
        *_check_approval(project, trusted_key),
        *_check_build_signer(project, trusted_key),
        *_check_outputs(project),
        *_not_yet_checked(),
    ]


def failures(results: list[Result]) -> list[Result]:
    return [result for result in results if result.status == FAILED]


def _read(path: Path) -> Manifest:
    raw = path.read_bytes()
    try:
        content = json.loads(raw)
        usable = (
            isinstance(content["files"], list)
            and all(_is_safe_path(entry["path"]) and entry["sha256"] for entry in content["files"])
            and isinstance(content["signer"], dict)
        )
    except (ValueError, KeyError, TypeError):
        usable = False
    return Manifest(path, raw, content if usable else None)


def _is_safe_path(path: str) -> bool:
    """Return whether a path stays inside the project's data folder."""
    parts = Path(path).parts
    return parts[:1] == ("data",) and ".." not in parts


def _check_nothing_sealed(project: Project, present: list[Path]) -> Iterator[Result]:
    if present:
        yield _unsealed(project, present)
    elif project.signer_file.exists():
        yield Result(
            "RAW-1", FAILED, "The project names a signer, but its manifests are missing.",
            "Restore records/manifests/ from Git or another copy.",
        )  # fmt: skip
    else:
        yield Result("RAW-1", NOT_CHECKED, "No data has been sealed yet.")


def _check_history(manifests: list[Manifest]) -> Iterator[Result]:
    restore = "Restore records/manifests/ from Git or another copy."
    previous = None
    for number, manifest in enumerate(manifests, start=1):
        name = manifest.path.name
        if manifest.content is None:
            yield Result("RAW-6", FAILED, f"Manifest {name} is damaged.", restore)
            return
        if (
            int(manifest.path.stem) != number
            or manifest.content.get("number") != number
            or manifest.content.get("previous_manifest_sha256") != previous
        ):
            yield Result("RAW-6", FAILED, f"Manifest {name} does not follow from the one before it.", restore)
            return
        previous = hash_file(manifest.path)
    yield Result("RAW-6", PASSED, f"The manifest history is unbroken ({len(manifests)} in all).")


def _check_signatures(
    project: Project, manifests: list[Manifest], trusted_key: Path | None
) -> Iterator[Result]:
    try:
        public_key, outside = _choose_key(project, trusted_key)
        expected_id = signing.key_id(public_key)
    except ExclosureError as error:
        yield Result(error.requirement or "SIG-3", FAILED, error.message, error.next_step)
        return

    for manifest in manifests:
        name, signature = manifest.path.name, signature_path(manifest.path)
        valid = signature.is_file() and signing.signature_is_valid(manifest.raw, signature, public_key)
        if not valid:
            yield Result(
                "SIG-1", FAILED, f"Manifest {name} was changed, or this key did not sign it.",
                "Restore records/ from Git or another copy, and check that you trust this key.",
            )  # fmt: skip
            return
        signer = (manifest.content or {}).get("signer", {})
        if not signer.get("name") or signer.get("key_id") != expected_id:
            yield Result(
                "SIG-2", FAILED, f"Manifest {name} does not name the signer and key correctly.",
                "Ask the signer to seal the data again.",
            )  # fmt: skip
            return

    newest = manifests[-1].content
    signer_name = newest["signer"]["name"] if newest else "unknown"
    yield Result("SIG-1", PASSED, "Every manifest has a valid signature.")
    if outside:
        yield Result("SIG-3", PASSED, f"The signer is {signer_name}, checked with {outside}.")
    else:
        yield Result(
            "SIG-4", NOT_CHECKED,
            f"The signer's identity ({signer_name}) was not independently checked, because the "
            "key came from the project itself. To check it, pass a key you trust: --trusted-key.",
        )  # fmt: skip


def _choose_key(project: Project, trusted_key: Path | None) -> tuple[str, str]:
    """Return the public key to use and, if it is from outside, where it is from."""
    if trusted_key:
        return signing.read_public_key(trusted_key), f"the key you gave ({trusted_key})"
    project_key = signing.read_public_key(project.signer_file)
    try:
        machine = load_machine()
        if machine and signing.public_key_of(machine.signing_key) == project_key:
            return project_key, "this computer's own key"
    except ExclosureError:
        pass  # A reader's own setup must not decide whether a project is valid.
    return project_key, ""


def _check_descriptions(newest: dict) -> Iterator[Result]:
    missing = [
        f"{entry['path']} ({field})"
        for entry in newest["files"]
        for field in ("source", "received", "license")
        if not entry.get(field)
    ]
    if missing:
        yield Result(
            "RAW-4", FAILED, f"Some raw files lack a description: {_shorten(missing)}.",
            "Remove each file with 'exclosure data remove', then add it again.",
        )  # fmt: skip
    else:
        yield Result("RAW-4", PASSED, "Every raw file has a source, date and license or terms.")


def _check_files(project: Project, newest: dict, present: list[Path]) -> Iterator[Result]:
    changed, missing = [], []
    for entry in newest["files"]:
        path = project.root / entry["path"]
        if path.is_symlink() or (path.exists() and not path.is_file()):
            changed.append(entry["path"])
        elif not path.exists():
            missing.append(entry["path"])
        elif hash_file(path) != entry["sha256"]:
            changed.append(entry["path"])
    restore = "Restore the original from its source or a backup. Do not edit it by hand."
    if changed:
        yield Result("RAW-2", FAILED, f"Changed since sealing: {_shorten(changed)}.", restore)
    if missing:
        yield Result("RAW-2", FAILED, f"Sealed but missing: {_shorten(missing)}.", restore)
    if not changed and not missing:
        count = len(newest["files"])
        yield Result("RAW-2", PASSED, f"No sealed file has changed ({count} checked).")

    listed = {entry["path"] for entry in newest["files"]}
    unsealed = [path for path in present if str(path.relative_to(project.root)) not in listed]
    if unsealed:
        yield _unsealed(project, unsealed)
    else:
        yield Result("RAW-3", PASSED, "The data folders contain no unsealed files.")


def _unsealed(project: Project, paths: list[Path]) -> Result:
    names = [str(path.relative_to(project.root)) for path in paths]
    return Result(
        "RAW-3", FAILED, f"Not sealed: {_shorten(names)}.",
        "Seal each raw file with 'exclosure data add FILE', or move it out of data/.",
    )  # fmt: skip


def _check_standard_version(project: Project) -> Result:
    try:
        version = project.description().get("standard")
    except ExclosureError as error:
        return Result("PRJ-1", FAILED, error.message, error.next_step)
    if version == STANDARD_VERSION:
        return Result("PRJ-1", PASSED, f"The project follows version {version} of the standard.")
    return Result(
        "PRJ-1", FAILED,
        f"exclosure.toml gives the standard's version as {version!r}, not {STANDARD_VERSION!r}.",
        f"Set standard = {STANDARD_VERSION!r}, or use a matching version of exclosure.",
    )  # fmt: skip


def _check_no_private_key(project: Project) -> Result:
    marker = re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----")
    skipped = {".git", ".venv", "renv", ".renv", "node_modules"}
    found = []
    for path in list_entries(project.root):
        relative = path.relative_to(project.root)
        if skipped.intersection(relative.parts) or path.is_symlink() or not path.is_file():
            continue
        # Private keys are small text files.
        if path.stat().st_size < 20_000 and marker.search(path.read_bytes()):
            found.append(str(relative))
    if found:
        return Result(
            "SIG-5", FAILED, f"The project contains a private key: {_shorten(found)}.",
            "Move the key out of the project, and replace it if anyone else could have read it.",
        )  # fmt: skip
    return Result("SIG-5", PASSED, "The project contains no private key.")


def _check_approval(project: Project, trusted_key: Path | None) -> Iterator[Result]:
    """Check that the project code is the version that the signer approved."""
    try:
        if newest_name(project) is None:
            yield Result("APR-3", NOT_CHECKED, "No version of the project code has been approved.")
            return
    except ExclosureError:
        yield Result("APR-7", NOT_CHECKED, "The project has no Git history, so approvals were not checked.")
        return
    try:
        approval = newest_approval(project, _choose_key(project, trusted_key)[0])
        changed = git.changed_files(project.root, PROJECT_CODE, since=approval.commit)
    except ExclosureError as error:
        yield Result(error.requirement or "APR-2", FAILED, error.message, error.next_step)
        return
    if changed:
        yield Result(
            "APR-3", FAILED, f"Changed since {approval.name}: {_shorten(changed)}.",
            "Read the changes, commit them, then run 'exclosure approve'.",
        )  # fmt: skip
    else:
        yield Result("APR-3", PASSED, f"The project code is the version in {approval.name}.")


def _check_build_signer(project: Project, trusted_key: Path | None) -> Iterator[Result]:
    """SIG-10. Check the newest record, using the same public key as the manifests."""
    try:
        paths = record_paths(project)
        if not paths:
            return
        key, _ = _choose_key(project, trusted_key)
        signed = check_build_signature(paths[-1], key)
    except ExclosureError as error:
        if error.requirement == "SIG-9":
            yield Result("SIG-9", FAILED, error.message, error.next_step)
        return  # The manifest and output checks report missing keys and invalid record paths.
    if signed:
        yield Result("SIG-9", PASSED, f"Build record {paths[-1].name} has a valid signature.")
    else:
        yield Result("SIG-10", NOT_CHECKED, "The latest build record is unsigned. Ask for a signed build.")


def _check_outputs(project: Project) -> Iterator[Result]:
    """Compare the results with the newest build record."""
    present = {str(path.relative_to(project.root)): path for path in output_files(project.root)}
    try:
        record = latest_build(project)
    except ExclosureError as error:
        yield Result("VER-5", FAILED, error.message, error.next_step)
        return
    if record is None:
        # Not a failure, so that a project can still be checked before its first build.
        message = (
            f"No build made the {len(present)} file(s) in the output folders."
            if present
            else "Nothing has been built yet."
        )
        yield Result("VER-5", NOT_CHECKED, message)
        return
    rebuild = "Run 'exclosure build', or restore the files from Git."
    built = record.outputs
    problems = {
        "Changed since the build": [
            path
            for path in built.keys() & present.keys()
            if not present[path].is_file()
            or present[path].is_symlink()
            or hash_file(present[path]) != built[path]
        ],
        "Built but missing": built.keys() - present.keys(),
        "Not made by the build": present.keys() - built.keys(),
    }
    for problem, paths in problems.items():
        if paths:
            yield Result("VER-5", FAILED, f"{problem}: {_shorten(sorted(paths))}.", rebuild)
    if not any(problems.values()):
        message = f"The results match build record {record.name} (commit {record.commit[:7]})."
        yield Result("VER-5", PASSED, message)
        yield from _check_up_to_date(project, record.commit, record.manifest)


def _check_up_to_date(project: Project, commit: str, manifest: str | None) -> Iterator[Result]:
    """Fail if the code or data have changed since the build."""
    rebuild = "Commit the changes, then run 'exclosure build'."
    try:
        changed = git.changed_files(project.root, PROJECT_CODE, since=commit)
        checked_code = True
    except ExclosureError:
        # A reader may have a zip without Git history. The manifest still travels with it.
        changed = []
        checked_code = False
    try:
        manifests = manifest_paths(project)
    except ExclosureError:
        yield Result("VER-10", NOT_CHECKED, "The manifest history could not be read.")
        return
    if (hash_file(manifests[-1]) if manifests else None) != manifest:
        changed.append("the sealed data")
    if changed:
        yield Result("VER-10", FAILED, f"Changed since the results were built: {_shorten(changed)}.", rebuild)
    elif not checked_code:
        yield Result("VER-10", NOT_CHECKED, "The manifest matches, but Git could not compare the code.")
    else:
        yield Result("VER-10", PASSED, "The code and data have not changed since the build.")


def _not_yet_checked() -> list[Result]:
    return [
        Result("RAW-7", NOT_CHECKED, "Whether a copy of the manifests is kept outside the project."),
        Result("VER-4", NOT_CHECKED, "Results were not reproduced."),
    ]


def _shorten(names: list[str], limit: int = 5) -> str:
    more = f" and {len(names) - limit} more" if len(names) > limit else ""
    return ", ".join(names[:limit]) + more
