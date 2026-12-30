"""Tell protected sessions from unprotected agents, and stop accidental edits."""

import json
import os
import pty
import shutil
import signal
import stat
import subprocess
import sys
import time
from contextlib import suppress
from datetime import UTC, datetime

import pytest

from exclosure.adapters import nono, nono_records
from exclosure.adapters.opencode import LABEL_FOLDER, SESSION_SETTINGS
from exclosure.adapters.processes import Process, running_processes
from exclosure.core.locking import lock_files, unlocked_files
from exclosure.core.machine import load_machine, sessions_folder
from exclosure.workflows import status as status_workflow
from exclosure.workflows.agent import run_session
from exclosure.workflows.sandbox import SESSION_VARIABLE, passed_on
from exclosure.workflows.status import running_sessions

needs_nono = pytest.mark.skipif(shutil.which("nono") is None, reason="nono is not installed")
EXCLOSURE = [sys.executable, "-m", "exclosure.cli"]


def wait_for_session(root, condition=lambda session: True):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        for session in running_sessions():
            if session.is_in(root) and condition(session):
                return session
        time.sleep(0.2)
    return None


def status(folder):
    return subprocess.run(
        [*EXCLOSURE, "status"], cwd=folder, capture_output=True, text=True, stdin=subprocess.DEVNULL
    )


@pytest.fixture
def fake_agent(home):
    """Return the command for a program that has an agent's name and only waits."""
    path = home / "bin" / "codex"
    path.parent.mkdir()
    # A copy, not a script, because a script would appear under the shell's name. Ubuntu's
    # sleep does not work under another name.
    shutil.copy("/bin/bash", path)
    if sys.platform == "darwin":  # macOS refuses to run a copied system program as it is.
        subprocess.run(["codesign", "--force", "--sign", "-", path], check=True, capture_output=True)
    return [path, "-c", "sleep 30; true"]


def test_agt_13_an_agent_outside_the_sandbox_is_reported(project, fake_agent):
    agent = subprocess.Popen(fake_agent, cwd=project.root / "src")
    try:
        assert wait_for_session(project.root, lambda session: not session.protected)
        result = status(project.root)
        assert "NOT PROTECTED" in result.stdout and str(agent.pid) in result.stdout
        assert result.returncode == 1
        # From elsewhere, it is mentioned but is not this folder's problem.
        assert status(project.root.parent).returncode == 0
    finally:
        agent.kill()
        agent.wait()


def test_agt_13_a_project_with_a_similar_name_is_not_confused(project, fake_agent):
    other = project.root.with_name(project.root.name + "-two")
    other.mkdir()
    agent = subprocess.Popen(fake_agent, cwd=other)
    try:
        assert wait_for_session(other)
        assert status(project.root).returncode == 0
    finally:
        agent.kill()
        agent.wait()


@needs_nono
def test_agt_13_status_tells_how_to_stop_a_frozen_session(project):
    frozen = "trap '' HUP TERM INT; sleep 40; true"
    session = subprocess.Popen(
        [*EXCLOSURE, "sandbox", "/bin/sh", "-c", frozen], cwd=project.root, stdout=subprocess.DEVNULL
    )
    found = wait_for_session(project.root, lambda session: len(session.process_ids) >= 3)
    try:
        assert found and found.protected and found.watched
        result = status(project.root)
        assert result.returncode == 0 and "NOT PROTECTED  " not in result.stdout
        session.kill()  # Now nothing watches the session.
        session.wait()
        assert wait_for_session(project.root, lambda session: not session.watched)
        # Run exactly what the user is told to run.
        command = status(project.root).stdout.split("To stop it, run: ")[1].splitlines()[0]
        subprocess.run(command.split(), check=True)
        time.sleep(0.5)
        assert not set(found.process_ids) & set(running_processes())
    finally:
        session.kill()
        for number in set(found.process_ids if found else ()) & set(running_processes()):
            os.kill(number, signal.SIGKILL)


@needs_nono
@pytest.mark.parametrize("moved", [False, True], ids=["usual place", "own XDG_STATE_HOME"])
def test_agt_13_a_trial_run_is_protected(project, home, moved, monkeypatch):
    """nono keeps its list where the user says, and a sandbox does not receive that setting."""
    if moved:
        monkeypatch.setenv("XDG_STATE_HOME", str(home / "elsewhere"))
    (project.root / "scratch" / "wait.py").write_text("import time\ntime.sleep(3)\n")
    trial = subprocess.Popen(
        [*EXCLOSURE, "run", "scratch/wait.py"], cwd=project.root, stdout=subprocess.DEVNULL
    )
    try:
        found = wait_for_session(project.root)
        assert found and found.protected
    finally:
        assert trial.wait(timeout=60) == 0


def test_agt_13_an_agent_can_tell_that_it_is_protected(project, monkeypatch):
    monkeypatch.setenv(SESSION_VARIABLE, "1")
    result = status(project.root)
    assert result.returncode == 0 and result.stdout.startswith("PROTECTED.")


def test_agt_13_helpers_are_not_listed_but_other_agents_are(monkeypatch):
    def process(number, parent, program):
        return Process(number, parent, datetime(2026, 1, 1, tzinfo=UTC), program, program)

    found = [process(2, 1, "claude"), process(3, 2, "zsh"), process(4, 3, "codex"), process(5, 4, "codex")]
    monkeypatch.setattr(status_workflow, "running_processes", lambda: {p.id: p for p in found})
    monkeypatch.setattr(status_workflow, "working_folder", lambda process: None)
    assert [session.process.id for session in running_sessions()] == [2, 4]


@needs_nono
def test_agt_12_opencode_receives_the_label_and_cannot_change_it(project):
    label = LABEL_FOLDER / "tui.tsx"
    assert json.loads(SESSION_SETTINGS["OPENCODE_CLI_CONFIG_CONTENT"])["plugins"] == [str(LABEL_FOLDER)]
    script = f'cat "{label}" > scratch/label; {{ : >> "{label}"; }} 2>/dev/null && touch scratch/changed'
    run_session(project, ["/bin/sh", "-c", script], load_machine(), program_files=[LABEL_FOLDER])
    assert (project.root / "scratch" / "label").read_bytes() == label.read_bytes()
    assert not (project.root / "scratch" / "changed").exists()


@needs_nono
def test_agt_12_the_window_title_names_the_protection(project):
    session, terminal = pty.fork()
    if session == 0:
        os.chdir(project.root)
        os.execv(sys.executable, [*EXCLOSURE, "sandbox", "true"])
    output = b""
    # Linux reports an error, not an empty read, when the session has ended.
    with suppress(OSError):
        while chunk := os.read(terminal, 4096):
            output += chunk
    os.waitpid(session, 0)
    assert b"\033]0;PROTECTED by Exclosure: cats\007" in output
    assert output.rfind(b"\033]0;\007") > output.find(b"PROTECTED by Exclosure")


def test_agt_14_sealing_data_does_not_lock_other_files(project):
    (project.root / "config.toml").open("a").close()


@needs_nono
def test_agt_13_another_nono_profile_is_not_an_exclosure_session(home):
    profile = home / "mine.json"
    profile.write_text('{"extends": "default", "meta": {"name": "mine", "version": "1.0.0"}}')
    running = subprocess.Popen(
        nono.sandboxed(profile, ["/bin/sleep", "20"]), env=passed_on(), stdout=subprocess.DEVNULL
    )
    try:
        deadline = time.monotonic() + 10
        # A folder that holds the profile shows that the session is found, and only then excluded.
        while running.pid not in nono_records.running_sandboxes(None, home) and time.monotonic() < deadline:
            time.sleep(0.1)
        assert running.pid in nono_records.running_sandboxes(None, home)
        assert running.pid not in nono_records.running_sandboxes(None, sessions_folder())
        assert running.pid not in [session.process.id for session in running_sessions()]
    finally:
        running.terminate()
        running.wait()


def test_agt_13_finds_no_protected_session_without_nono(home, monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name: None)
    assert not [session for session in running_sessions() if session.protected]


EDITED_BY_HAND = ("config.toml", "AGENTS.md", "exclosure.toml", "manuscript/main.tex")


def turn_on_high_security(project):
    path = project.root / "exclosure.toml"
    path.write_text(path.read_text().replace("high_security = false", "high_security = true"))
    assert project.high_security


@needs_nono
def test_agt_14_a_session_locks_only_sealed_files(project):
    (project.root / "manuscript" / "main.tex").write_text("text")
    for path in (project.raw / "cats.csv", project.signer_file):
        path.chmod(0o644)
    run_session(project, ["true"], load_machine())
    for path in (project.raw / "cats.csv", project.signer_file):
        with pytest.raises(PermissionError):
            path.open("a")
    for name in EDITED_BY_HAND:
        (project.root / name).open("a").close()


@needs_nono
def test_agt_15_high_security_locks_settings_and_manuscript(project, capfd):
    (project.root / "manuscript" / "main.tex").write_text("text")
    turn_on_high_security(project)
    run_session(project, ["true"], load_machine())
    assert "manuscript/main.tex" in capfd.readouterr().out
    assert unlocked_files(project) == []
    for name in EDITED_BY_HAND:
        with pytest.raises(PermissionError):
            (project.root / name).open("a")


@needs_nono
def test_agt_1_the_sandbox_protects_files_that_are_not_locked(project):
    paper = project.root / "manuscript" / "main.tex"
    paper.write_text("text")
    before = {name: (project.root / name).read_text() for name in EDITED_BY_HAND}
    script = "; ".join(f"echo x >> {name}" for name in EDITED_BY_HAND)
    run_session(project, ["/bin/sh", "-c", script], load_machine())
    assert {name: (project.root / name).read_text() for name in EDITED_BY_HAND} == before


def test_agt_15_files_that_programs_write_stay_writable(project):
    turn_on_high_security(project)
    figure = project.root / "results" / "figure.pdf"
    figure.write_text("1")
    built = project.root / "manuscript" / "main.pdf"
    built.write_text("1")
    lock_files(project)
    figure.write_text("2")
    built.write_text("2")
    (project.root / "src" / "main.py").open("a").close()


def test_agt_15_a_link_does_not_lock_a_file_elsewhere(project, home):
    turn_on_high_security(project)
    outside = home / "outside.tex"
    outside.write_text("text")
    (project.root / "manuscript" / "linked.tex").symlink_to(outside)
    lock_files(project)
    assert outside.stat().st_mode & stat.S_IWUSR


def test_agt_15_git_can_still_replace_read_only_files(project):
    turn_on_high_security(project)

    def git(*arguments):
        identity = ["-c", "user.name=T", "-c", "user.email=t@example.org"]
        subprocess.run(["git", *identity, *arguments], cwd=project.root, check=True, capture_output=True)

    git("add", ".")
    git("commit", "-m", "one")
    settings = project.root / "config.toml"
    first = settings.read_text()
    settings.write_text(first + "# two\n")
    lock_files(project)
    git("commit", "-am", "two")
    git("checkout", "HEAD~1")
    assert settings.read_text() == first
