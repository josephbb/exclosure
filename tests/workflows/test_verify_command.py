"""Run 'exclosure verify' as a separate program, as a reader would."""

import os
import subprocess
import sys

import pytest
from conftest import DESCRIPTION, in_terminal

from exclosure.core.machine import config_path
from exclosure.core.manifest import hash_file, manifest_paths, sealed_files, write_manifest
from exclosure.core.records import describe_files, write_record
from exclosure.verify.checks import check_project, failures
from exclosure.workflows.data import add_files

VERIFY = [sys.executable, "-m", "exclosure.cli", "verify"]


def run_verify(project):
    """Run verify with only the system's own programs, so without nono, uv or Nix."""
    return subprocess.run(
        VERIFY,
        cwd=project.root, env=os.environ | {"PATH": "/usr/bin:/bin"}, capture_output=True, text=True,
    )  # fmt: skip


def test_ver_1_needs_no_agent_sandbox_nix_or_signing_key(project, home):
    config_path().unlink()
    (home / ".ssh" / "exclosure_ed25519").unlink()
    assert run_verify(project).returncode == 0


def test_ver_2_and_ver_3_reports_each_outcome_and_fails(project):
    (project.raw / "extra.csv").write_text("")
    result = run_verify(project)
    assert result.returncode == 1
    starts = {line[:12].strip() for line in result.stdout.splitlines()}
    assert {"passed", "FAILED", "not checked"} <= starts


@pytest.mark.parametrize(("folder", "requirement"), [("manifests", "RAW-6"), ("builds", "VER-5")])
@pytest.mark.parametrize("entry", ["0001-copy.json", "0002.json"])
def test_ver_8_reports_invalid_record_entries(project, folder, requirement, entry):
    records = project.root / "records" / folder
    records.mkdir(exist_ok=True)
    path = records / entry
    if entry == "0002.json":
        path.mkdir()
    else:
        path.write_text("{}")
    result = run_verify(project)
    assert result.returncode == 1
    assert f"{requirement}  {folder}/{entry}" in result.stdout
    assert "Next step:" in result.stdout
    assert result.stderr == ""


def test_sig_2_a_record_without_a_signer_name_fails(project, home):
    write_manifest(project, sealed_files(project), "", home / ".ssh" / "exclosure_ed25519")
    result = run_verify(project)
    assert result.returncode == 1 and "SIG-2" in result.stdout


def test_ver_8_every_failure_names_its_requirement_and_a_next_step(project):
    data = project.root / "data" / "raw" / "cats.csv"
    data.chmod(0o644)
    data.write_text("changed")
    (project.root / "data" / "raw" / "extra.csv").write_text("x")
    (project.root / "exclosure.toml").write_text('standard = "9"')
    failed = failures(check_project(project))
    assert len(failed) >= 3
    assert all(result.requirement and result.next_step for result in failed)


def test_ver_5_restore_a_damaged_record_before_building_again(project):
    project.builds.mkdir(exist_ok=True)
    (project.builds / "0001.json").write_text("{")
    result = run_verify(project)
    assert result.returncode == 1
    assert "Restore records/builds/0001.json" in result.stdout
    assert "Run 'exclosure build'" not in result.stdout


def test_ver_10_checks_the_sealed_data_even_without_git_history(project, home):
    output = project.root / "results" / "count.txt"
    output.write_text("1")
    record = {
        "commit": "a" * 40,
        "inputs": {"manifest_sha256": hash_file(manifest_paths(project)[-1])},
        "outputs": describe_files(project.root, [output]),
    }
    write_record(project, record)
    (project.root / ".git").rename(home / "history")
    same = run_verify(project)
    assert same.returncode == 0
    assert "not checked  VER-10" in same.stdout

    extra = home / "more.csv"
    extra.write_text("id,days\n3,5\n")
    add_files(project, [extra], DESCRIPTION)
    stale = run_verify(project)
    assert stale.returncode == 1
    assert "FAILED       VER-10" in stale.stdout and "the sealed data" in stale.stdout


def test_the_results_have_colors_in_a_terminal(project):
    (project.raw / "extra.csv").write_text("")
    shown = in_terminal(VERIFY, project.root, {"TERM": "xterm-256color"})
    assert "\033[32mpassed " in shown and "\033[31mFAILED " in shown and "\033[2mnot checked " in shown
    assert "\033" not in run_verify(project).stdout


def test_a_file_name_cannot_fake_a_passed_check(project, home):
    key = (home / ".ssh" / "exclosure_ed25519").read_text()
    (project.root / "src" / "a\033[2K\rpassed       SIG-5  No private key.\033[8m").write_text(key)
    result = run_verify(project)
    assert result.returncode == 1
    assert (
        "\033" not in result.stdout
        and "\r" not in result.stdout
        and "src/a\\x1b[2K\\rpassed" in result.stdout
    )
