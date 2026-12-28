"""Close the terminal during a session, as closing a VS Code window does."""

import os
import pty
import shutil
import signal
import sys
import time

import pytest

pytestmark = pytest.mark.skipif(shutil.which("nono") is None, reason="nono is not installed")


def wait_until(condition, seconds=15):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.1)
    return False


def is_running(process_id):
    try:
        os.kill(process_id, 0)
    except ProcessLookupError:
        return False
    return True


def read_all(terminal):
    """Return everything that the session printed."""
    output = b""
    try:
        while chunk := os.read(terminal, 4096):
            output += chunk
    except OSError:
        pass  # Linux reports an error, not an empty read, when the session has ended.
    return output.decode()


@pytest.mark.parametrize("how", ["close the terminal", signal.SIGHUP, signal.SIGTERM])
@pytest.mark.parametrize("frozen", [False, True])
def test_agt_7_the_agent_does_not_outlive_its_session(project, how, frozen):
    note = project.root / "scratch" / "agent-pid"
    session, terminal = pty.fork()
    if session == 0:
        os.chdir(project.root)
        # A frozen agent ignores every request to stop.
        agent = "trap '' HUP TERM INT; " if frozen else ""
        agent += "echo $$ > scratch/agent-pid.new; mv scratch/agent-pid.new scratch/agent-pid; exec sleep 40"
        command = [sys.executable, "-m", "exclosure.cli", "sandbox", "/bin/sh", "-c", agent]
        os.execv(sys.executable, command)

    assert wait_until(note.exists), "the session did not start"
    agent_id = int(note.read_text())
    if how == "close the terminal":
        os.close(terminal)
    else:
        os.kill(session, how)

    try:
        assert wait_until(lambda: not is_running(agent_id)), "the agent is still running"
    finally:
        if is_running(agent_id):
            os.kill(agent_id, signal.SIGKILL)
    if how != "close the terminal":
        # macOS does not let a program exit while its terminal holds unread output.
        assert "Session over" in read_all(terminal)
    assert wait_until(lambda: os.waitpid(session, os.WNOHANG)[0] == session)
    assert not list((project.root.parents[1] / ".config" / "exclosure" / "sessions").iterdir())
