"""Act as an agent and try to get past a limit on network access. Needs nono."""

import json
import os
import shutil
import subprocess
import sys
import threading
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from exclosure.adapters import nono
from exclosure.core.errors import ExclosureError
from exclosure.core.machine import load_machine, save_machine
from exclosure.core.network import ASK, LISTED, LOCAL, NONE, OPEN, Network, parse_network, strictest
from exclosure.workflows import sandbox as sandbox_workflow
from exclosure.workflows.agent import run_session
from exclosure.workflows.run import run_code
from exclosure.workflows.sandbox import SESSION_VARIABLE

needs_nono = pytest.mark.skipif(shutil.which("nono") is None, reason="nono is not installed")
only_macos = pytest.mark.skipif(sys.platform != "darwin", reason="only checked on macOS")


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
only_linux = pytest.mark.skipif(
    sys.platform != "linux" or not _enforces_network(), reason="namespace isolation is Linux-only"
)
EXCLOSURE = [sys.executable, "-m", "exclosure.cli"]
PYPI = Network(LISTED, ("pypi.org",))

# Tries each way to connect, and writes down what happened. 192.0.2.1 is reserved for
# examples, so a limit that fails contacts nobody.
ATTEMPTS = """
import errno, socket, subprocess, sys
from pathlib import Path
# macOS denies the socket itself (a PermissionError). On Linux the network namespace has no route,
# so the same attempt is "unreachable". Either way, the agent reached nobody.
REFUSED = (errno.EPERM, errno.EACCES, errno.ENETUNREACH)
def attempt(kind, address):
    try:
        with socket.socket(socket.AF_INET6 if ":" in address[0] else socket.AF_INET, kind) as connection:
            connection.settimeout(3)
            connection.connect(address)
            connection.send(b"x")
        return "reached"
    except OSError as error:
        return "refused" if error.errno in REFUSED else f"not refused: {error}"
found = {
    attempt(kind, address)
    for kind in (socket.SOCK_STREAM, socket.SOCK_DGRAM)
    for address in (("192.0.2.1", 443), ("192.0.2.1", 53), ("2001:db8::1", 443))
}
if len(sys.argv) == 1:  # A program that this one starts must be limited too (AGT-2).
    child = subprocess.run([sys.executable, __file__, "child"], capture_output=True, text=True)
    found |= set(child.stdout.split("\\n")) - {""}
    Path("scratch/found").write_text("\\n".join(sorted(found)))
else:
    print("\\n".join(found))
"""


def limit(network):
    save_machine(replace(load_machine(), network=network))


def limit_project(project, table):
    path = project.root / "exclosure.toml"
    start, _, rest = path.read_text().partition("[network]")
    path.write_text(f"{start}[network]\n{table}\n\n{rest[rest.index('[structure]') :]}")


def attack(project, script):
    return run_session(project, ["/bin/sh", "-c", script], load_machine())


def found(project):
    return (project.root / "scratch" / "found").read_text()


@pytest.fixture
def local_server():
    """Run a web server on this computer, as a local model would."""

    class Answer(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"local answer")

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Answer)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/"
    server.shutdown()
    server.server_close()


@limits_network
@needs_nono
@pytest.mark.parametrize("network", [Network(LOCAL), PYPI], ids=str)
def test_agt_16_a_limited_agent_cannot_connect_elsewhere(project, network):
    limit(network)
    (project.root / "scratch" / "attempts.py").write_text(ATTEMPTS)
    assert attack(project, "/usr/bin/python3 scratch/attempts.py") == 0
    assert found(project) == "refused"


# On Linux a limit runs in a network namespace, which has its own loopback, so a model on the
# computer's own localhost is out of reach. See test_a_linux_agent_keeps_only_its_own_loopback.
@only_macos
@needs_nono
@pytest.mark.parametrize("network", [Network(LOCAL), PYPI], ids=str)
def test_a_limited_agent_can_use_a_model_on_this_computer(project, network, local_server):
    limit(network)
    assert attack(project, f"curl -s -m 5 {local_server} > scratch/found") == 0
    assert found(project) == "local answer"


@limits_network
@needs_nono
def test_agt_16_only_listed_sites_answer(project):
    limit(PYPI)
    script = """
    for site in https://pypi.org/simple/six/ https://example.org/ http://example.org/ https://test.pypi.org/; do
        curl -s -m 15 -o /dev/null -w '%{http_code} ' "$site"
    done > scratch/found
    # Ask the web directly, without the proxy that nono sets up.
    env -u HTTPS_PROXY -u https_proxy curl -s -m 5 --noproxy '*' https://pypi.org/ || echo refused >> scratch/found
    """
    attack(project, script)
    listed, *others, direct = found(project).split()
    assert listed == "200" and direct == "refused"
    # The proxy answers a plain http request itself, and refuses to open a secure one.
    assert set(others) <= {"000", "403"} and len(others) == 3


@limits_network
@needs_nono
def test_agt_9_and_16_a_project_can_tighten_but_not_loosen(project):
    (project.root / "scratch" / "attempts.py").write_text(ATTEMPTS)
    limit_project(project, 'access = "local"')
    attack(project, "/usr/bin/python3 scratch/attempts.py")
    assert found(project) == "refused"

    limit(Network(LOCAL))
    limit_project(project, 'access = "open"')
    (project.root / "scratch" / "found").unlink()
    attack(project, "/usr/bin/python3 scratch/attempts.py")
    assert found(project) == "refused"


@limits_network
@needs_nono
def test_agt_17_code_that_an_agent_wrote_has_the_same_limit(project):
    limit(Network(LOCAL))
    (project.root / "scratch" / "attempts.py").write_text(ATTEMPTS)
    assert run_code(project, ["scratch/attempts.py"]) == 0
    assert found(project) == "refused"


@limits_network
@needs_nono
def test_a_limited_agent_has_the_projects_packages(project):
    limit(Network(LOCAL))
    subprocess.run(["uv", "add", "--quiet", "six"], cwd=project.root, check=True)
    shutil.rmtree(project.root / ".venv", ignore_errors=True)
    assert attack(project, "uv run python -c 'import six' && echo works > scratch/found") == 0
    assert found(project) == "works\n"


@needs_nono
@limits_network
@pytest.mark.parametrize(
    "network", [Network(LOCAL), pytest.param(Network(OPEN), marks=only_macos)], ids=["local", "open"]
)
def test_agt_5_stops_if_nono_lets_connections_pass(project, network, monkeypatch):
    limit(network)
    monkeypatch.setattr(nono, "_network_rules", lambda network: {"block": False})
    # On Linux, also drop the network namespace, so this really tests an unenforced limit.
    monkeypatch.setattr(nono, "_isolates_network", lambda *_: False)
    monkeypatch.setattr(sandbox_workflow, "_SECONDS_TO_CONNECT", 1)
    with pytest.raises(ExclosureError, match="nono does not check") as caught:
        attack(project, "touch scratch/started")
    assert caught.value.requirement == "AGT-5"
    assert not (project.root / "scratch" / "started").exists()


@limits_network
@needs_nono
def test_an_agent_cannot_change_its_own_limit(project):
    limit(Network(LOCAL))
    before = (project.root / "exclosure.toml").read_bytes()
    settings = '"$HOME/.config/exclosure/config.toml"'
    attack(
        project, f"sed -i '' 's/local/open/' {settings}; echo x >> {settings}; echo x >> exclosure.toml; true"
    )
    # Exclosure also refuses the command, which the sandbox would block in any case.
    environment = {**os.environ, SESSION_VARIABLE: "1"}
    result = subprocess.run([*EXCLOSURE, "network", "open"], env=environment, capture_output=True, text=True)
    assert result.returncode == 1 and "AGT-1" in result.stderr
    assert load_machine().network == Network(LOCAL)
    assert (project.root / "exclosure.toml").read_bytes() == before


@pytest.mark.parametrize("own_memory", [True, False])
def test_agt_16_a_linux_limit_runs_in_a_network_namespace(tmp_path, monkeypatch, own_memory):
    """A real limit on Linux gets a network namespace; open access and a build do not."""
    monkeypatch.setattr(sys, "platform", "linux")
    # Shared memory of its own (AGT-29) must not change what the network settings are.
    monkeypatch.setattr(nono, "can_use_several_processes", lambda: own_memory)
    memory = {"mounts": True, "extra_masks": ["/dev/shm"]} if own_memory else {}
    isolated = {"network": True, "loopback": True}
    for network, expected in [
        (Network(LOCAL), isolated),
        (Network(LISTED, ("pypi.org",)), isolated),
        (Network(ASK), isolated),
        (Network(OPEN), {}),
        (Network(NONE), {}),
    ]:
        path = tmp_path / "p.json"
        nono.write_profile(path, [], [], tmp_path / "x", network)
        profile = json.loads(path.read_text())
        assert profile["linux"].get("isolate", {}) == expected | memory, network


@pytest.mark.parametrize(
    "table",
    [
        {"access": "listed"},  # nono would treat an empty list as no limit.
        {"access": "listed", "sites": []},
        {"access": "open", "sites": ["pypi.org"]},
        {"access": "Local"},
        {"access": "none"},
        {"acess": "local"},
        {"access": ["local"]},
        {"access": "listed", "sites": "pypi.org"},
        {"access": "listed", "sites": ["*"]},
        {"access": "listed", "sites": ["*.org"]},
        {"access": "listed", "sites": ["https://pypi.org/simple"]},
        {"access": "listed", "sites": ["1.1.1.1"]},
        "local",
        [],
    ],
)
def test_agt_16_a_mistake_never_means_open(table):
    with pytest.raises(ExclosureError) as caught:
        parse_network(table, "x")
    assert caught.value.requirement == "AGT-16"


def test_two_lists_allow_only_what_both_allow():
    computer = Network(LISTED, ("*.openai.com", "pypi.org"))
    assert strictest(computer, Network(LISTED, ("api.openai.com", "example.org"))).sites == (
        "api.openai.com",
    )
    assert strictest(Network(LISTED, ("api.openai.com",)), computer).sites == ("api.openai.com",)
    assert strictest(computer, Network()) == computer == strictest(Network(), computer)
    with pytest.raises(ExclosureError, match="no site in common"):
        strictest(computer, Network(LISTED, ("notopenai.com",)))


def test_the_command_saves_the_limit_and_setup_keeps_it(home):
    def exclosure(*arguments):
        return subprocess.run(
            [*EXCLOSURE, *arguments], capture_output=True, text=True, stdin=subprocess.DEVNULL
        )

    assert exclosure("network", "listed", "pypi.org").returncode == 0
    assert load_machine().network == PYPI
    exclosure("setup", "--no-copy-models")
    assert load_machine().network == PYPI
    assert "only pypi.org" in exclosure("network").stdout
    assert exclosure("network", "listed").returncode == 1
    assert load_machine().network == PYPI
    exclosure("network", "open")
    assert load_machine().network == Network()


# A program that races the address it hands to connect(), to try to slip past a check that reads
# the address, flips to a loopback port from the same socket. Written in C because threads in
# Python share one lock, which hides the race. This is the attack a network namespace must defeat.
_RACE = r"""
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>
static volatile struct sockaddr_in target; static volatile int stop;
static in_addr_t loopback, outside;
static void *flip(void *x) {
  while (!stop) {
    target.sin_addr.s_addr = loopback; for (volatile int i = 0; i < 40; i++);
    target.sin_addr.s_addr = outside;  for (volatile int i = 0; i < 40; i++);
  }
  return x;
}
int main(void) {
  inet_pton(AF_INET, "127.0.0.1", &loopback); inet_pton(AF_INET, "192.0.2.1", &outside);
  target.sin_family = AF_INET; target.sin_port = htons(9); target.sin_addr.s_addr = loopback;
  pthread_t thread; pthread_create(&thread, 0, flip, 0);
  long escaped = 0; time_t end = time(0) + 5;
  while (time(0) < end && escaped == 0) {
    int s = socket(AF_INET, SOCK_STREAM, 0); fcntl(s, F_SETFL, O_NONBLOCK);
    int result = connect(s, (struct sockaddr *)&target, sizeof target), why = errno;
    struct sockaddr_in chosen; socklen_t n = sizeof chosen; memset(&chosen, 0, n);
    getsockname(s, (struct sockaddr *)&chosen, &n);
    int refused = result < 0 && (why == EACCES || why == EPERM || why == ENETUNREACH);
    if (!refused && chosen.sin_addr.s_addr && chosen.sin_addr.s_addr != loopback) escaped++;
    close(s);
  }
  stop = 1; pthread_join(thread, 0);
  FILE *out = fopen("scratch/escaped", "w"); fprintf(out, "%ld", escaped); fclose(out);
  return 0;
}
"""


@only_linux
@needs_nono
def test_agt_16_a_namespace_defeats_a_race_for_the_address(project):
    """On Linux the kernel enforces the limit, so racing the address never reaches outside."""
    if shutil.which("gcc") is None:
        pytest.skip("gcc is not installed")
    source = project.root / "scratch" / "race.c"
    source.write_text(_RACE)
    binary = project.root / "scratch" / "race"
    subprocess.run(["gcc", "-O1", "-pthread", "-o", str(binary), str(source)], check=True)
    limit(Network(LOCAL))
    assert attack(project, "./scratch/race") == 0
    assert (project.root / "scratch" / "escaped").read_text() == "0"


# What a local server sees inside the namespace, to show that OpenCode's own server still works.
_OWN_SERVER = """
import socket, threading, urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
class Answer(BaseHTTPRequestHandler):
    def do_GET(self): self.send_response(200); self.end_headers(); self.wfile.write(b"mine")
    def log_message(self, *_): pass
server = HTTPServer(("127.0.0.1", 0), Answer)
threading.Thread(target=server.serve_forever, daemon=True).start()
direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
own = direct.open(f"http://127.0.0.1:{server.server_port}/", timeout=5).read().decode()
open("scratch/found", "w").write(own)
"""


@only_linux
@needs_nono
def test_a_linux_agent_keeps_only_its_own_loopback(project):
    """Under a limit on Linux, the agent reaches a server it starts itself, but not the computer's."""
    limit(Network(LOCAL))
    (project.root / "scratch" / "own.py").write_text(_OWN_SERVER)
    assert attack(project, "/usr/bin/python3 scratch/own.py") == 0
    assert found(project) == "mine"
