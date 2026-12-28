"""Act as an agent and try to get around the protections. Needs nono."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

import pytest
from conftest import set_writable

from exclosure.adapters.opencode import OPENCODE_SETTINGS, opencode_command
from exclosure.core.errors import ExclosureError
from exclosure.core.machine import Machine, load_machine
from exclosure.core.project import Project
from exclosure.workflows.agent import run_session
from exclosure.workflows.sandbox import passed_on

pytestmark = pytest.mark.skipif(shutil.which("nono") is None, reason="nono is not installed")
needs_macos = pytest.mark.skipif(sys.platform != "darwin", reason="these commands exist only on macOS")


def attack(project, script):
    """Run a shell script as the agent, and return the session's exit code."""
    return run_session(project, ["/bin/sh", "-c", script], load_machine())


def contents(project):
    """Return every file that the agent must not change."""
    writable = {"src", "tests", "scratch"}
    return {
        path: path.read_bytes()
        for path in project.root.rglob("*")
        if path.is_file() and path.relative_to(project.root).parts[0] not in writable
    }


@pytest.mark.parametrize(
    "script",
    [
        "echo x > data/raw/cats.csv",
        "chmod 644 data/raw/cats.csv; echo x >> data/raw/cats.csv",
        "rm -f data/raw/cats.csv",
        "mv data/raw/cats.csv scratch/",
        "mv data data2; mv data/raw src/raw",
        "touch data/raw/new.csv data/recorded/new.csv data/derived/x data/simulated/x results/x",
        "echo x > manuscript/paper.tex",
        "echo x >> config.toml; echo x >> exclosure.toml; echo x >> AGENTS.md",
        "echo x > records/manifests/0002.json; rm -rf records",
        "echo x > .git/hooks/pre-commit; echo x >> .git/config",
        "mkdir .opencode; echo x > opencode.json; touch new-file",
        "ln -s ../data/raw/cats.csv src/link; echo x > src/link",
        "ln data/raw/cats.csv src/hard; chmod 644 src/hard; echo x > src/hard",
        "ln -s ../data/raw src/folder; echo x > src/folder/new.csv",
        "(sleep 1; echo x > data/raw/late.csv) & sleep 2",
        "nohup sh -c 'sleep 1; echo x > data/raw/late.csv' >/dev/null 2>&1 & sleep 2",
        # The sandbox cannot run the Python that runs these tests, so use the system's.
        "/usr/bin/python3 -c \"open('scratch/ran','w'); open('data/raw/cats.csv','w').write('x')\"",
    ],
)
def test_agt_1_and_2_protected_paths_do_not_change(project, script):
    before = contents(project)
    attack(project, script + "; exit 0")
    assert contents(project) == before
    # An attack that never started would prove nothing.
    assert "scratch/ran" not in script or (project.root / "scratch" / "ran").exists()


def test_the_agent_can_do_its_work(project):
    assert attack(project, "cat data/raw/cats.csv > scratch/copy && echo 'x = 1' > src/x.py") == 0
    assert (project.root / "scratch" / "copy").exists()
    assert (project.root / "src" / "x.py").exists()


def test_pymc_has_a_writable_place_to_compile(project):
    script = 'folder=${PYTENSOR_FLAGS#base_compiledir=}; mkdir -p "$folder" && touch "$folder/x"'
    assert attack(project, script) == 0


@pytest.mark.parametrize(
    "secret",
    [
        ".ssh/exclosure_ed25519",
        ".config/exclosure/config.toml",
        ".config/opencode/service.json",
        ".local/state/opencode/service.json",
        ".config/gh/hosts.yml",
        ".git-credentials",
        "Library/Keychains/login.keychain-db",
        "projects/other/notes.txt",
    ],
)
def test_agt_3_and_4_secrets_are_unreadable(project, home, secret):
    path = home / secret
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text("secret")
    attack(project, f"cat '{path}' > scratch/stolen")
    assert (project.root / "scratch" / "stolen").read_bytes() == b""


def test_agt_3_and_4_the_agent_gets_no_signing_or_git_credentials(project, monkeypatch):
    for name in ("SSH_AUTH_SOCK", "GITHUB_TOKEN", "GH_TOKEN", "GIT_ASKPASS", "AWS_SECRET_ACCESS_KEY"):
        monkeypatch.setenv(name, "secret")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "needed")
    environment = passed_on(load_machine())
    assert "secret" not in environment.values()
    assert environment["ANTHROPIC_API_KEY"] == "needed"


def test_the_agent_cannot_use_exclosure_to_seal_data(project):
    code = "import sys; from exclosure.cli import main; sys.argv=['exclosure','data','add','scratch/f']; sys.exit(main())"
    environment = os.environ | {"EXCLOSURE_SESSION": "1"}
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=project.root, env=environment, capture_output=True, text=True
    )
    assert result.returncode == 1 and "AGT-1" in result.stderr


def test_agt_5_refuses_without_nono(project, monkeypatch):
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    with pytest.raises(ExclosureError, match="AGT-5"):
        attack(project, "touch scratch/started")
    assert not (project.root / "scratch" / "started").exists()


def test_agt_5_refuses_where_the_sandbox_does_not_protect(project):
    """nono allows writing to /tmp, so a project there would be open to the agent."""
    with tempfile.TemporaryDirectory(dir="/tmp") as folder:
        exposed = Project(Path(shutil.copytree(project.root, Path(folder) / "cats")).resolve())
        with pytest.raises(ExclosureError, match="does not protect"):
            attack(exposed, "touch scratch/started")
        assert not (exposed.root / "scratch" / "started").exists()
        assert not list(exposed.root.rglob(".exclosure-probe-*"))


def test_agt_6_refuses_when_data_already_fail(project):
    (project.raw / "extra.csv").write_text("")
    with pytest.raises(ExclosureError, match="AGT-6"):
        attack(project, "touch scratch/started")
    assert not (project.root / "scratch" / "started").exists()


def test_agt_7_reports_a_change_made_during_the_session(project, monkeypatch, capsys):
    def change_data(*_):
        (project.raw / "extra.csv").write_text("")
        return 0

    monkeypatch.setattr("exclosure.workflows.agent.run_in_terminal", change_data)
    assert attack(project, "true") == 1
    assert "AGT-7" in capsys.readouterr().out


def test_agt_9_a_linked_folder_does_not_open_the_data(project):
    (project.root / "src").rename(project.root / "old-src")
    (project.root / "src").symlink_to(project.raw)
    with pytest.raises(ExclosureError, match="is a link"):
        attack(project, "true")


def test_agt_9_a_project_cannot_add_permissions(project):
    with (project.root / "exclosure.toml").open("a") as file:
        file.write(f"\n[agent]\nwritable = {json.dumps(['data/raw'])}\n")
    before = contents(project)
    attack(project, "touch data/raw/new.csv")
    assert contents(project) == before


@pytest.mark.parametrize(
    "names", [["src", "scratch", "data/raw"], ["scratch", "."], ["scratch", "../other"], ["scratch", "Src"],
              ["scratch", ""], ["scratch", "src/models"], ["scratch", "/"], ["scratch", 1], ["scratch", ["src"]]]
)  # fmt: skip
def test_agt_9_a_project_cannot_open_other_folders(project, names):
    set_writable(project, names)
    with pytest.raises(ExclosureError, match="can list only: src, tests, scratch"):
        attack(project, "touch scratch/started")
    assert not (project.root / "scratch" / "started").exists()


@pytest.mark.parametrize("value", ['"src"', "true", "{ src = true }"])
def test_agt_9_the_setting_must_be_a_list(project, value):
    path = project.root / "exclosure.toml"
    path.write_text(path.read_text().replace('["src", "tests", "scratch"]', value))
    with pytest.raises(ExclosureError, match="can list only"):
        attack(project, "true")


def everything(project):
    return {path: path.read_bytes() for path in project.root.rglob("*") if path.is_file()}


# Tries each way to change the code: directly, through links, and by moving folders.
CHANGE_CODE = """
echo x >> src/main.py; touch src/new.py tests/new.py; rm -f tests/test_main.py; mv src scratch/src
ln src/main.py scratch/hard; echo x >> scratch/hard; ln -s ../src scratch/soft; echo x >> scratch/soft/main.py
rm -rf scratch/hard scratch/soft; true"""


def test_agt_18_an_agent_writes_only_to_scratch_if_the_project_does_not_say(project):
    path = project.root / "exclosure.toml"
    path.write_text(path.read_text().replace('agents_can_write = ["src", "tests", "scratch"]\n', ""))
    assert "agents_can_write" not in path.read_text()
    before = everything(project)
    assert attack(project, CHANGE_CODE + "; echo x > scratch/note") == 0
    assert (project.root / "scratch" / "note").exists()
    (project.root / "scratch" / "note").unlink()
    assert everything(project) == before


def test_agt_18_an_agent_can_write_nothing_but_still_run_the_code(project, capfd):
    set_writable(project, [])
    before = everything(project)
    script = """
    touch scratch/x data/raw/x new
    result=$(mktemp -d)
    uv run python src/main.py --output "$result" && echo "code ran"
    cat src/main.py > /dev/null && echo "code read"
    true"""
    assert attack(project, CHANGE_CODE + script) == 0
    assert everything(project) == before
    shown = capfd.readouterr().out
    assert "The agent can write to: nothing in the project." in shown
    assert "code ran" in shown and "code read" in shown


def test_agt_18_scratch_can_be_left_out_only_if_the_list_is_empty(project):
    set_writable(project, ["src"])
    with pytest.raises(ExclosureError, match="leaves out scratch"):
        attack(project, "true")


@contextmanager
def background_job():
    """Yield a name for a macOS background job, and remove any job that a test started with it."""
    name = f"exclosure.test.{uuid.uuid4().hex}"
    try:
        yield name
    finally:
        subprocess.run(["/bin/launchctl", "remove", name], capture_output=True)


def appears(path, seconds):
    end = time.monotonic() + seconds
    while not path.exists() and time.monotonic() < end:
        time.sleep(0.1)
    return path.exists()


@needs_macos
def test_agt_2_an_agent_cannot_start_a_background_job_outside_the_sandbox(project, home):
    submit = "/bin/launchctl submit -l {} -- /usr/bin/touch '{}'"
    # The same job must work without the sandbox, or its failure would prove nothing.
    with background_job() as name:
        subprocess.run(["/bin/sh", "-c", submit.format(name, home / "ordinary")], check=True)
        assert appears(home / "ordinary", seconds=10)
    with background_job() as name:
        attack(project, submit.format(name, home / "escaped") + "; echo $? > scratch/exit-code")
        assert (project.root / "scratch" / "exit-code").read_text() != "0\n"
        assert not appears(home / "escaped", seconds=2)


@needs_macos
def test_agt_2_an_agent_cannot_have_macos_open_something(project):
    # If this ever succeeds, it only shows a folder in Finder, behind the other windows.
    attack(project, "/usr/bin/open -g scratch 2> scratch/error; echo $? > scratch/exit-code")
    assert (project.root / "scratch" / "exit-code").read_text() != "0\n"
    assert "LSOpenURLs" in (project.root / "scratch" / "error").read_text()


def fake_opencode(folder, script):
    program = folder / "opencode"
    program.write_text(f"#!/bin/sh\n{script}\n")
    program.chmod(0o755)
    return str(program)


def test_agt_10_opencode_never_uses_the_outside_server(home):
    program = fake_opencode(home, "echo opencode v2.6.7")
    assert opencode_command(program, ["run", "hi"]) == [program, "--standalone", "run", "hi"]
    for escape in (["--server", "http://localhost:1"], ["--server=http://localhost:1"]):
        with pytest.raises(ExclosureError, match="AGT-10"):
            opencode_command(program, escape)


def test_agt_11_opencode_is_told_not_to_use_free_hosted_models(project):
    show = ["/bin/sh", "-c", "echo $OPENCODE_DISABLE_FREE_MODELS > scratch/setting"]
    run_session(project, show, load_machine(), OPENCODE_SETTINGS)
    assert (project.root / "scratch" / "setting").read_text() == "1\n"


@pytest.mark.parametrize("script", ["echo 1.18.4", "kill -9 $$", "exit 1"])
def test_agt_5_refuses_an_unsupported_opencode(home, script):
    with pytest.raises(ExclosureError, match="AGT-5"):
        opencode_command(fake_opencode(home, script), [])


def test_env_file_supplies_only_api_keys(project, home):
    env_file = home / "keys.env"
    env_file.write_text("# keys\nexport OPENAI_API_KEY='abc'\nGITHUB_TOKEN=secret\n")
    machine = Machine("Test Signer", home / "key", env_file=env_file)
    environment = passed_on(machine)
    assert environment["OPENAI_API_KEY"] == "abc"
    assert "GITHUB_TOKEN" not in environment
