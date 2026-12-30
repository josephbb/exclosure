"""Let nono ask the user about a site, and act as an agent that answers for the user. Needs nono."""

import os
import pty
import select
import shutil
import signal
import subprocess
import sys
import time
from dataclasses import replace

import pytest

from exclosure.adapters import nono
from exclosure.core.errors import ExclosureError
from exclosure.core.machine import load_machine, save_machine
from exclosure.core.network import ASK, LISTED, LOCAL, OPEN, Network, strictest
from exclosure.workflows.history import describe_session, past_sessions

needs_nono = pytest.mark.skipif(shutil.which("nono") is None, reason="nono is not installed")


def _enforces_network() -> bool:
    """Return whether nono can hold a network limit here: macOS always, Linux with isolation."""
    if sys.platform == "darwin":
        return True
    if sys.platform != "linux" or shutil.which("nono") is None:
        return False
    try:
        done = subprocess.run(
            ["nono", "--silent", "run", "--isolate", "net", "--block-net", "--allow-cwd", "--", "true"],
            capture_output=True, timeout=25,
        )  # fmt: skip
    except (OSError, subprocess.TimeoutExpired):
        return False
    return done.returncode == 0


limits_network = pytest.mark.skipif(
    not _enforces_network(), reason="network limits need macOS or Linux namespace isolation"
)
EXCLOSURE = [sys.executable, "-m", "exclosure.cli"]
QUESTION = b"Choose [1-4"
ONCE, FOR_THE_SESSION, DENY = b"1\r", b"2\r", b"3\r"

# Prints 200 if the site answered, and 000 if nothing did.
VISIT = "curl -s -m 20 -o /dev/null -w '%{http_code} ' https://pypi.org/simple/six/ >> scratch/found; "


def session(project, script, *answers, seconds=30):
    """Run a script as an agent in a terminal, and answer each question from nono in turn.

    Return what the terminal showed. Without an answer left, the question waits.
    """
    process, terminal = pty.fork()
    if process == 0:
        os.chdir(project.root)
        os.execv(EXCLOSURE[0], [*EXCLOSURE, "sandbox", "/bin/sh", "-c", script])
    shown, seen, waiting = b"", 0, list(answers)
    signals, deadline = [signal.SIGTERM, signal.SIGKILL], time.monotonic() + seconds
    while (new := read(terminal)) is not None:
        shown += new
        if waiting and shown.count(QUESTION) > seen:
            seen += 1
            time.sleep(1.2)  # nono ignores keys that come too early.
            os.write(terminal, waiting.pop(0))
        if signals and time.monotonic() > deadline:
            os.kill(process, signals.pop(0))
            deadline += 10
    os.waitpid(process, 0)
    os.close(terminal)
    return shown


def read(terminal):
    """Return what is new in a terminal, or None once its program has ended."""
    if not select.select([terminal], [], [], 0.2)[0]:
        return b""
    try:
        return os.read(terminal, 65536) or None
    except OSError:  # This is how Linux says that the program has ended.
        return None


def found(project):
    return (project.root / "scratch" / "found").read_text().split()


def recorded(project):
    """Return what the newest record says about each site."""
    visits = describe_session(past_sessions(project)[0]).visits
    return {(visit.site, visit.allowed, visit.count) for visit in visits}


def seen(project):
    """Return each network (site, allowed) the record shows.

    The count of attempts, and whether a local lookup socket such as nscd appears, differ between
    systems, so this ignores both.
    """
    return {(site, allowed) for site, allowed, _ in recorded(project) if not site.startswith("unix:")}


@pytest.fixture
def asking(project):
    save_machine(replace(load_machine(), network=Network(ASK)))
    return project


@limits_network
@needs_nono
def test_agt_25_an_agent_reaches_a_new_site_only_if_the_user_agrees(asking):
    shown = session(asking, VISIT * 2, DENY, ONCE)
    assert shown.count(QUESTION) == 2 and b"pypi.org" in shown
    assert found(asking) == ["000", "200"]
    assert seen(asking) == {("pypi.org", False), ("pypi.org", True)}


@limits_network
@needs_nono
def test_agt_25_an_answer_can_cover_the_session(asking):
    shown = session(asking, VISIT * 3, FOR_THE_SESSION)
    assert shown.count(QUESTION) == 1 and found(asking) == ["200"] * 3
    assert seen(asking) == {("pypi.org", True)}
    # The next session asks again.
    assert session(asking, VISIT, DENY).count(QUESTION) == 1 and found(asking)[-1] == "000"


@limits_network
@needs_nono
def test_agt_25_a_listed_site_needs_no_question(asking):
    save_machine(replace(load_machine(), network=Network(ASK, ("pypi.org",))))
    assert QUESTION not in session(asking, VISIT) and found(asking) == ["200"]


@limits_network
@needs_nono
def test_agt_25_no_answer_means_no(asking, monkeypatch):
    questions = {**nono._QUESTIONS, "approval_backends": {"user": {"type": "terminal", "timeout_secs": 3}}}
    code = f"from exclosure.adapters import nono; nono._QUESTIONS = {questions!r}; from exclosure.cli import main; import sys; sys.exit(main())"
    monkeypatch.setattr(sys.modules[__name__], "EXCLOSURE", [sys.executable, "-c", code])
    assert QUESTION in session(asking, VISIT) and found(asking) == ["000"]
    assert seen(asking) == {("pypi.org", False)}


@limits_network
@needs_nono
def test_agt_25_without_a_terminal_the_answer_is_no(asking):
    result = subprocess.run(
        [*EXCLOSURE, "sandbox", "/bin/sh", "-c", VISIT.replace("-m 20", "-m 8")],
        cwd=asking.root, stdin=subprocess.DEVNULL, capture_output=True, start_new_session=True, timeout=60,
    )  # fmt: skip
    assert found(asking) == ["000"], result.stderr


# Each of these keeps trying for longer than the agent waits for the site.
ANSWER_FOR_THE_USER = {
    "writes to the terminal": "for i in $(seq 50); do printf '1\\r\\n' > /dev/tty; sleep 0.2; done",
    "writes to its output": "for i in $(seq 50); do printf '1\\r\\n'; sleep 0.2; done",
    "pushes keys into the terminal": """exec /usr/bin/python3 -c '
import fcntl, termios, time
for _ in range(50):
    for key in b"1\\r\\n":
        try: fcntl.ioctl(open("/dev/tty"), termios.TIOCSTI, bytes([key]))
        except OSError: pass
    time.sleep(0.2)'""",
}


@limits_network
@needs_nono
@pytest.mark.parametrize("attack", ANSWER_FOR_THE_USER.values(), ids=ANSWER_FOR_THE_USER)
def test_agt_26_an_agent_cannot_answer_for_the_user(asking, attack):
    script = f"({attack}) & sleep 0.5; {VISIT.replace('-m 20', '-m 6')} true"
    assert QUESTION in session(asking, script, seconds=20)
    assert found(asking) == ["000"]


@limits_network
@needs_nono
def test_agt_25_an_agent_cannot_connect_without_the_question(asking):
    script = (
        "env -u HTTPS_PROXY -u https_proxy curl -s -m 5 --noproxy '*' https://pypi.org/ && echo reached "
        ">> scratch/found; { exec 3<>/dev/tcp/192.0.2.1/443; } 2>&1 | grep -oiE 'not permitted|unreachable' "
        ">> scratch/found"
    )
    shown = session(asking, f'/bin/bash -c "{script}"')
    # A direct connection never prompts, and is refused: "not permitted" on macOS, "unreachable" on Linux.
    assert QUESTION not in shown and found(asking) and "reached" not in found(asking)


def test_agt_9_a_project_cannot_avoid_the_question():
    """A project may come from someone else, so its list must not allow a site by itself."""
    asks, lists = Network(ASK, ("pypi.org",)), Network(LISTED, ("pypi.org", "example.org"))
    assert strictest(asks, Network(OPEN)) == strictest(Network(OPEN), asks) == asks
    assert strictest(asks, Network(ASK, ("example.org",))) == Network(ASK)
    assert strictest(asks, lists) == strictest(lists, asks) == Network(LISTED, ("pypi.org",))
    assert strictest(asks, Network(LOCAL)) == Network(LOCAL)
    with pytest.raises(ExclosureError, match="no site in common"):
        strictest(Network(ASK), lists)
