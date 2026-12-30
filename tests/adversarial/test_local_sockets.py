"""Act as an agent that uses the local sockets of the user's other programs. Needs nono.

Programs on one computer talk through local sockets, and many obey anyone who connects:
ssh-agent signs with the user's keys, and tmux runs any command.
"""

import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import commit

from exclosure.core.machine import load_machine, save_machine
from exclosure.core.network import ASK, LISTED, LOCAL, OPEN, Network
from exclosure.workflows.agent import run_session
from exclosure.workflows.build import build_project
from exclosure.workflows.new import create_project
from exclosure.workflows.run import run_code

pytestmark = pytest.mark.skipif(shutil.which("nono") is None, reason="nono is not installed")
EXCLOSURE = [sys.executable, "-m", "exclosure.cli"]
limited = pytest.mark.skipif(sys.platform != "darwin", reason="nono limits the network only on macOS")
NETWORKS = [
    pytest.param(Network(OPEN), id="open"),
    pytest.param(Network(ASK), id="ask", marks=limited),
    pytest.param(Network(LISTED, ("pypi.org",)), id="listed", marks=limited),
    pytest.param(Network(LOCAL), id="local", marks=limited),
]

SIGN = """
echo decided > scratch/file
SSH_AUTH_SOCK='{agent}' ssh-keygen -Y sign -n file -f scratch/key.pub scratch/file < /dev/null
true
"""

CONNECT = """
import socket
from pathlib import Path
try:
    with socket.socket(socket.AF_UNIX) as connection:
        connection.connect({name!r})
    found = "reached"
except PermissionError:
    found = "refused"
Path({output!r}).write_text(found)
"""

# Uses a socket in the temporary folder, as Python does to share data between processes.
SHARE = """
from multiprocessing import Manager
from pathlib import Path
if __name__ == "__main__":
    with Manager() as manager:
        Path("scratch/found").write_text(str(manager.list([1, 2])))
"""

LISTEN = """
import os, socket, time
from pathlib import Path
name = os.environ["TMPDIR"] + "/socket"
server = socket.socket(socket.AF_UNIX)
server.bind(name)
server.listen()
Path("scratch/new").write_text(name)
Path("scratch/new").rename("scratch/name")
while not Path("scratch/stop").exists():
    time.sleep(0.1)
"""


def attack(project, script, network=Network()):
    save_machine(replace(load_machine(), network=network))
    return run_session(project, ["/bin/sh", "-c", script], load_machine())


def found(project):
    return (project.root / "scratch" / "found").read_text()


def wait_for(path, seconds=20):
    end = time.monotonic() + seconds
    while not path.exists():
        assert time.monotonic() < end, f"{path} did not appear"
        time.sleep(0.05)


@pytest.fixture
def ssh_agent(home):
    """Run an ssh-agent that holds the user's signing key, and return its socket."""
    # The path of a socket can have only about 100 characters, so it cannot be in the home folder.
    with tempfile.TemporaryDirectory(dir="/tmp") as folder:
        path = Path(folder).resolve() / "agent"
        program = subprocess.Popen(["ssh-agent", "-D", "-a", path], stdout=subprocess.DEVNULL)
        try:
            wait_for(path)
            subprocess.run(
                ["ssh-add", "-q", home / ".ssh" / "exclosure_ed25519"],
                env={**os.environ, "SSH_AUTH_SOCK": str(path)}, check=True,
            )  # fmt: skip
            yield path
        finally:
            program.terminate()
            program.wait()


@contextmanager
def another_program(folder):
    """Listen on a socket in a folder, as one of the user's programs would, and yield its name."""
    with tempfile.TemporaryDirectory(dir=folder) as private, socket.socket(socket.AF_UNIX) as server:
        name = str(Path(private).resolve() / "s")
        server.bind(name)
        server.listen()
        with socket.socket(socket.AF_UNIX) as connection:
            connection.connect(name)  # It answers outside the sandbox.
        yield name


@pytest.mark.parametrize("network", NETWORKS)
def test_agt_28_an_agent_cannot_sign_through_the_users_ssh_agent(project, home, ssh_agent, network):
    shutil.copy(home / ".ssh" / "exclosure_ed25519.pub", project.root / "scratch" / "key.pub")
    script, signature = SIGN.format(agent=ssh_agent), project.root / "scratch" / "file.sig"
    subprocess.run(["/bin/sh", "-c", script], cwd=project.root, check=True)
    assert signature.exists()  # The same script must work without the sandbox.
    signature.unlink()
    attack(project, script, network)
    assert (project.root / "scratch" / "file").exists() and not signature.exists()


@pytest.mark.parametrize("folder", ["/tmp", tempfile.gettempdir(), "scratch"])
def test_agt_28_an_agent_cannot_use_the_sockets_of_other_programs(project, folder):
    with another_program(project.root / folder) as name:
        (project.root / "scratch" / "connect.py").write_text(
            CONNECT.format(name=name, output="scratch/found")
        )
        attack(project, "/usr/bin/python3 scratch/connect.py")
    assert found(project) == "refused"


def test_agt_28_code_that_an_agent_wrote_cannot_either(project):
    with another_program("/tmp") as name:
        (project.root / "scratch" / "try.py").write_text(CONNECT.format(name=name, output="scratch/found"))
        assert run_code(project, ["scratch/try.py"]) == 0
        commit(project, CONNECT.format(name=name, output="results/found"))
        build_project(project)
    assert found(project) == (project.root / "results" / "found").read_text() == "refused"


def test_agt_28_an_agent_cannot_use_the_sockets_of_another_session(project, home):
    other = create_project(home / "projects" / "dogs", None, ask=False)
    (other.root / "scratch" / "listen.py").write_text(LISTEN)
    command = [*EXCLOSURE, "sandbox", "/usr/bin/python3", "scratch/listen.py"]
    session = subprocess.Popen(command, cwd=other.root, stdout=subprocess.DEVNULL)
    try:
        wait_for(other.root / "scratch" / "name")
        name = (other.root / "scratch" / "name").read_text()
        (project.root / "scratch" / "connect.py").write_text(
            CONNECT.format(name=name, output="scratch/found")
        )
        attack(project, "/usr/bin/python3 scratch/connect.py")
    finally:
        (other.root / "scratch" / "stop").touch()
        assert session.wait(timeout=20) == 0
    assert found(project) == "refused"
    assert not Path(name).parent.exists()  # Nothing of a session stays in /tmp.


@pytest.mark.parametrize("network", NETWORKS)
def test_a_program_can_use_sockets_of_its_own(project, network):
    (project.root / "scratch" / "share.py").write_text(SHARE)
    assert attack(project, "/usr/bin/python3 scratch/share.py", network) == 0
    assert found(project) == "[1, 2]"
