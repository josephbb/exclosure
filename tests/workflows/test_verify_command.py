"""Run 'exclosure verify' as a separate program, as a reader would."""

import os
import subprocess
import sys

from conftest import in_terminal

from exclosure.core.machine import config_path
from exclosure.core.manifest import sealed_files, write_manifest
from exclosure.verify.checks import check_project, failures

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
