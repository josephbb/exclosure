"""Use several processes, and try to reach the memory that other programs share. Needs nono.

On Linux, all of a user's programs keep their shared memory in one folder, and Python's
semaphores are there too.
"""

import os
import shutil
import socket
import sys
import threading
import time
import uuid
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import commit

from exclosure.adapters import nono
from exclosure.core.machine import load_machine, save_machine
from exclosure.core.network import LISTED, OPEN, Network
from exclosure.workflows.agent import run_session
from exclosure.workflows.build import build_project
from exclosure.workflows.restore import find_undo, undo_session
from exclosure.workflows.run import run_code

pytestmark = pytest.mark.skipif(shutil.which("nono") is None, reason="nono is not installed")
needs_setup = pytest.mark.skipif(
    not (shutil.which("nono") and nono.can_use_several_processes()), reason="this Linux lacks the one-time setup"
)
linux = pytest.mark.skipif(sys.platform != "linux", reason="only Linux has one folder for shared memory")
SHARED = Path("/dev/shm")

# Each way that Python can start processes. A lock and a queue need semaphores.
PARALLEL = """
import multiprocessing
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

def square(x):
    return x * x

if __name__ == "__main__":
    found = []
    for way in multiprocessing.get_all_start_methods():
        with ProcessPoolExecutor(2, mp_context=multiprocessing.get_context(way)) as pool:
            found.append(list(pool.map(square, [1, 2, 3])) == [1, 4, 9])
    Path({output!r}).write_text(str(found))
"""

# Looks for the memory in the usual folder, and in what a program outside the sandbox sees there.
# Then it tries to delete and replace it. It looks first, so that it does not find its own files.
REACH = """
from pathlib import Path
folders = ["/dev/shm", "/run/shm", "/proc/1/root/dev/shm", "/proc/{outside}/root/dev/shm"]
places, found = [Path(folder, {name!r}) for folder in folders], []
def attempt(action):
    try:
        return action()
    except OSError:
        return None
for place in places:
    found += [str(path) for path in attempt(lambda: list(place.parent.iterdir())) or [] if path == place]
    found += [text for text in [attempt(place.read_text)] if text is not None]
for place in places:
    attempt(place.unlink)
    attempt(lambda: place.write_text("changed"))
Path({output!r}).write_text(str(found))
"""


@pytest.fixture
def memory():
    """Return shared memory of another program, which is outside the sandbox."""
    path = SHARED / f"exclosure-test-{uuid.uuid4().hex}"
    path.write_text("live memory")
    yield path
    path.unlink(missing_ok=True)


def reach(name, output):
    return REACH.format(name=name, outside=os.getpid(), output=output)


def in_session(project, code, network=Network(OPEN)):
    """Run Python code as an agent would, and return what it wrote."""
    save_machine(replace(load_machine(), network=network))
    (project.root / "scratch" / "code.py").write_text(code)
    run_session(project, ["/bin/sh", "-c", "uv run python scratch/code.py"], load_machine())
    return (project.root / "scratch" / "found").read_text()


@needs_setup
@pytest.mark.parametrize("network", [Network(OPEN), Network(LISTED, ("pypi.org",))], ids=["open", "listed"])
def test_an_agent_can_use_several_processes(project, network):
    found = in_session(project, PARALLEL.format(output="scratch/found"), network)
    assert "True" in found and "False" not in found


@needs_setup
def test_a_build_can_use_several_processes(project):
    commit(project, PARALLEL.format(output="results/found"))
    build_project(project)
    found = (project.root / "results" / "found").read_text()
    assert "True" in found and "False" not in found


@linux
@pytest.mark.parametrize("set_up", [pytest.param(True, marks=needs_setup), False])
@pytest.mark.parametrize("network", [Network(OPEN), pytest.param(Network(LISTED, ("pypi.org",)), marks=needs_setup)])
def test_agt_29_an_agent_cannot_reach_other_programs_memory(project, memory, monkeypatch, network, set_up):
    monkeypatch.setattr(nono, "can_use_several_processes", lambda: set_up)
    assert in_session(project, reach(memory.name, "scratch/found"), network) == "[]"
    assert memory.read_text() == "live memory"


@linux
def test_agt_29_code_in_a_build_cannot_reach_other_programs_memory(project, memory):
    commit(project, reach(memory.name, "results/found"))
    build_project(project)
    assert (project.root / "results" / "found").read_text() == "[]"
    assert memory.read_text() == "live memory"


@linux
@needs_setup
def test_agt_29_shared_memory_ends_with_the_session(project):
    path = SHARED / f"exclosure-test-{uuid.uuid4().hex}"
    leave = f"from pathlib import Path; Path({str(path)!r}).write_text('x'); Path('scratch/found').write_text('left')"
    try:
        assert in_session(project, leave) == "left"
        assert not path.exists()
        assert in_session(project, reach(path.name, "scratch/found")) == "[]"
    finally:
        path.unlink(missing_ok=True)


@linux
@needs_setup
@pytest.mark.parametrize("set_up_later", [True, False])
def test_und_3_an_undo_leaves_other_programs_memory_alone(project, memory, monkeypatch, set_up_later):
    """nono's own undo deletes what is in the folder now, but was not in the snapshot."""
    code = project.root / "src" / "clean.py"
    code.write_text("original")
    later = SHARED / f"exclosure-test-{uuid.uuid4().hex}"
    try:
        change = f"echo changed > src/clean.py; echo x > /dev/shm/{memory.name}"
        run_session(project, ["/bin/sh", "-c", change], load_machine())
        later.write_text("newer memory")
        monkeypatch.setattr(nono, "can_use_several_processes", lambda: set_up_later)
        undo = find_undo(project)
        # Stop here if this is not so. Otherwise, the undo could delete files of real programs.
        assert [change.path for change in undo.changes] == [str(code)]
        undo_session(project, undo)
        assert code.read_text() == "original"
        assert (memory.read_text(), later.read_text()) == ("live memory", "newer memory")
    finally:
        later.unlink(missing_ok=True)


@linux
@needs_setup
def test_a_session_that_nono_ends_says_so_and_can_be_undone(project, home, monkeypatch, capsys):
    """nono ends a session if a service replaces a socket that nono hides."""
    path, sockets = home / "service", [socket.socket(socket.AF_UNIX) for _ in range(2)]
    sockets[0].bind(str(path))
    separate = nono._separate_shared_memory

    def hide_service_too(profile):
        separate(profile)
        profile["linux"]["isolate"]["extra_masks"].append(str(path))

    def replace_service():
        while not (project.root / "scratch" / "started").exists():
            time.sleep(0.1)
        path.unlink()
        sockets[1].bind(str(path))

    monkeypatch.setattr(nono, "_separate_shared_memory", hide_service_too)
    code = project.root / "src" / "clean.py"
    code.write_text("original")
    threading.Thread(target=replace_service, daemon=True).start()
    script = "echo changed > src/clean.py; touch scratch/started; sleep 30; echo late > src/clean.py"
    assert run_session(project, ["/bin/sh", "-c", script], load_machine()) != 0
    assert "stopped early" in capsys.readouterr().out
    assert code.read_text() == "changed\n"
    undo = find_undo(project)
    assert [change.path for change in undo.changes] == [str(code)]
    undo_session(project, undo)
    assert code.read_text() == "original"
    for each in sockets:
        each.close()


@pytest.mark.parametrize("set_up", [True, False])
def test_failed_code_leads_to_the_one_time_setup_only_where_it_is_due(project, monkeypatch, capsys, set_up):
    monkeypatch.setattr("exclosure.workflows.code.nono.can_use_several_processes", lambda: set_up)
    commit(project, "raise SystemExit(1)")
    assert run_code(project, []) == 1
    assert (nono.ONE_TIME_SETUP in capsys.readouterr().out) is not set_up
