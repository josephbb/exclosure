"""Set up a throwaway home folder, signing key and project for each test."""

import json
import os
import pty
import shutil
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from exclosure.core.machine import Machine, load_machine, save_machine
from exclosure.core.manifest import manifest_paths, signature_path
from exclosure.core.project import Project
from exclosure.core.signing import sign
from exclosure.workflows.approve import approve_code
from exclosure.workflows.data import Description, add_files
from exclosure.workflows.new import create_project

REAL_HOME = Path.home()
DESCRIPTION = Description(source="https://example.org", received="2026-01-02", license="CC0")


class Site:
    """A website on this computer that remembers what it was asked."""

    def __init__(self):
        self.requests = requests = []

        class Answer(BaseHTTPRequestHandler):
            def do_GET(self):
                requests.append((self.path, {name.lower(): value for name, value in self.headers.items()}))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"id\n1\n")

            def log_message(self, *arguments):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Answer)
        self.address = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def make_key(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", path], check=True)
    return path


def in_terminal(command, folder, settings):
    """Run a command in a real terminal, and return what it prints."""
    parent, child = pty.openpty()
    environment = {name: value for name, value in os.environ.items() if name != "NO_COLOR"} | settings
    program = subprocess.Popen(command, cwd=folder, env=environment, stdout=child, stdin=child)
    os.close(child)
    output = b""
    while True:
        try:
            part = os.read(parent, 65536)
        except OSError:  # Linux reports the end of the output as an error.
            break
        if not part:
            break
        output += part
    os.close(parent)
    program.wait()
    return output.decode()


def stand_in(folder, script, name="opencode"):
    """Put a script in this folder in place of a program, and return its path."""
    program = folder / name
    program.write_text(f"#!/bin/sh\n{script}\n")
    program.chmod(0o755)
    return str(program)


def was_refused(message):
    """Return whether a program was kept from a file. macOS and Linux say so in different words."""
    return "not permitted" in message or "Permission denied" in message


def set_writable(project: Project, names: list[str]) -> None:
    """Change where agents can write in a project."""
    path = project.root / "exclosure.toml"
    old = f"agents_can_write = {json.dumps(list(project.agent_writable))}"
    assert old in path.read_text()
    path.write_text(path.read_text().replace(old, f"agents_can_write = {json.dumps(names)}"))


def replace_manifest(project, content: bytes) -> None:
    """Change the newest manifest and sign it. The key travels with a project, so a stranger can too."""
    path = manifest_paths(project)[-1]
    for file, new in ((path, content), (signature_path(path), sign(content, load_machine().signing_key))):
        file.chmod(0o644)
        file.write_bytes(new)


def git(project, *arguments):
    """Run Git in a project, as a user who is not real."""
    identity = ["-c", "user.name=T", "-c", "user.email=t@example.org"]
    subprocess.run(["git", *identity, *arguments], cwd=project.root, check=True, capture_output=True)


def commit(project, code=None):
    """Commit everything, and approve it if the settings are decided."""
    if code is not None:
        (project.root / "src" / "main.py").write_text(code)
    git(project, "add", ".")
    git(project, "commit", "--allow-empty", "-m", "change")
    if "DECIDE" not in (project.root / "config.toml").read_text():
        approve_code(project, lambda changes: "test")


def everything(project, without=("scratch",)):
    """Return the contents of every file in a project, except in some folders."""
    return {
        path: path.read_bytes()
        for path in project.root.rglob("*")
        if path.is_file() and path.relative_to(project.root).parts[0] not in {*without, ".git"}
    }


def _share_uv(home, monkeypatch):
    """Put uv in the temporary home too, if it is in the real one, which a sandbox does not share."""
    uv = Path(shutil.which("uv")).resolve()
    if uv.is_relative_to(REAL_HOME):
        programs = home / ".local" / "bin"
        programs.mkdir(parents=True)
        os.link(uv, programs / "uv")
        monkeypatch.setenv("PATH", str(programs), prepend=os.pathsep)


@pytest.fixture
def home(monkeypatch):
    """Use a temporary home. It cannot be in /tmp, where nono allows writing."""
    folder = Path(tempfile.mkdtemp(prefix=".exclosure-test-", dir=REAL_HOME)).resolve()
    monkeypatch.setenv("HOME", str(folder))
    monkeypatch.delenv("EXCLOSURE_SESSION", raising=False)
    # Git needs an identity for signed tags, even when the test passed one to git commit.
    git_settings = folder / ".gitconfig"
    git_settings.write_text("[user]\n\tname = T\n\temail = t@example.org\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(git_settings))
    _share_uv(folder, monkeypatch)
    save_machine(Machine("Test Signer", make_key(folder / ".ssh" / "exclosure_ed25519")))
    yield folder
    shutil.rmtree(folder)


@pytest.fixture
def project(home):
    """Return a project with one sealed file."""
    project = create_project(home / "projects" / "cats", None, ask=False)
    original = home / "cats.csv"
    original.write_text("id,days\n1,10\n2,20\n")
    add_files(project, [original], DESCRIPTION)
    return project
