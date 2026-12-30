"""Compare a fresh analysis with a build record. Only an explicit request runs code."""

import json
import re
from pathlib import Path

from exclosure.core.code import hash_commit
from exclosure.core.errors import ExclosureError
from exclosure.core.manifest import hash_file, manifest_paths
from exclosure.core.project import Project
from exclosure.core.records import record_paths, recorded_code
from exclosure.verify.checks import FAILED, PASSED, Result, check_project, failures
from exclosure.workflows.build import reproduce


def check_rebuild(project: Project, trusted_key: Path | None = None) -> list[Result]:
    """Require checked inputs and independent trust before starting the installer."""
    # Keep the same bytes across preflight, execution and comparison.
    try:
        path = record_paths(project)[-1]
        raw = path.read_bytes()
    except (IndexError, OSError, ExclosureError, ValueError):
        return [Result("VER-6", FAILED, "No readable build record.", "Restore the original build record.")]
    results = check_project(project, trusted_key)
    passed = {item.requirement for item in results if item.status == PASSED}
    required = {"SIG-1", "SIG-3", "RAW-2", "APR-3", "VER-5", "VER-10"}
    if failures(results) or not required <= passed:
        return [*results, Result(
            "VER-6", FAILED, "The rebuild did not start. Check the signed inputs, approval and existing results.",
            "Use the full repository with tags and a trusted public key. Resolve the checks above.",
        )]
    try:
        if path.read_bytes() != raw or record_paths(project)[-1] != path:
            raise ValueError
        record = json.loads(raw)
        commit = record["commit"]
        if not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", commit):
            raise ValueError
        code = recorded_code(record) or hash_commit(project, commit)
        environment = record["environment"]
        if not isinstance(environment, dict):
            raise ValueError
        expected = {item["path"]: item["sha256"] for item in record["outputs"]}
        if not expected or len(expected) != len(record["outputs"]):
            raise ValueError
    except (OSError, ValueError, TypeError, KeyError, IndexError, ExclosureError):
        return [*results, Result("VER-6", FAILED, "Incomplete build record.", "Restore it from a trusted copy.")]

    try:
        outputs, current = reproduce(project, commit, code)
        if path.read_bytes() != raw or record_paths(project)[-1] != path:
            raise ExclosureError("The build record changed.", "Check it and try again.")
        manifests = manifest_paths(project)
        if not manifests or hash_file(manifests[-1]) != record["inputs"]["manifest_sha256"]:
            raise ExclosureError("The input manifest changed.", "Check the data before rebuilding.")
    except (ExclosureError, OSError, IndexError, ValueError) as error:
        return [*results, Result("VER-6", FAILED, str(error), "Check the analysis and its dependencies.")]

    report = [item for item in results if item.requirement != "VER-4"]
    report.append(Result("VER-6", PASSED, f"Ran the whole analysis from {commit[:7]} in a clean copy."))
    differences = sorted(key for key in current.keys() | environment.keys() if current.get(key) != environment.get(key))
    comparison = "Recorded environment fields match." if not differences else (
        "The environment differs from the recorded build in " + ", ".join(differences) + "."
    )
    report.append(Result("VER-7", PASSED, comparison))
    actual = {item["path"]: item["sha256"] for item in outputs}
    different = sorted(name for name in expected.keys() | actual.keys() if actual.get(name) != expected.get(name))
    if different:
        report.append(Result(
            "CMP-1", FAILED, "Rebuilt outputs differ or are missing or extra: " + ", ".join(different[:10]),
            "Check random seeds, dependencies and the recorded environment. The original results are unchanged.",
        ))
    else:
        report.append(Result("CMP-1", PASSED, f"Reproduced {len(expected)} file(s) byte for byte."))
    return report
