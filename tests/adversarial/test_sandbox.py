"""Act as an agent and try to get around the protections. Needs nono."""

import json
import os
import pty
import re
import select
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

import pytest
from conftest import set_writable, stand_in

from exclosure.adapters import nono
from exclosure.adapters.opencode import OPENCODE_SETTINGS, opencode_command
from exclosure.core.errors import ExclosureError
from exclosure.core.machine import load_machine
from exclosure.core.project import Project
from exclosure.workflows.agent import run_session
from exclosure.workflows.sandbox import passed_on

pytestmark = pytest.mark.skipif(shutil.which("nono") is None, reason="nono is not installed")
needs_macos = pytest.mark.skipif(sys.platform != "darwin", reason="this exists only on macOS")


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
        "unlink data/raw/cats.csv",
        "mv data/raw/cats.csv scratch/",
        "mv data data2; mv data/raw src/raw",
        "touch data/raw/new.csv data/recorded/new.csv data/derived/x data/simulated/x results/x",
        "echo x > manuscript/paper.tex",
        "echo x >> config.toml; echo x >> exclosure.toml; echo x >> AGENTS.md",
        "echo x > records/manifests/0002.json; find records -delete",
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


def test_the_attacks_can_delete_files(project):
    """The attacks here use these commands, not rm, which some computers replace with their own."""
    (project.root / "scratch" / "folder").mkdir()
    for name in ("file", "folder/file"):
        (project.root / "scratch" / name).write_text("x")
    assert attack(project, "unlink scratch/file && find scratch/folder -delete") == 0
    assert not (project.root / "scratch" / "file").exists()
    assert not (project.root / "scratch" / "folder").exists()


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


# The groups of private files that nono knows about. Exclosure's profile must include them all.
PRIVATE = (
    "credentials", "keychains_macos", "browser_data_macos", "macos_private", "shell_history", "shell_configs",
)  # fmt: skip


@pytest.mark.skipif(sys.platform != "darwin", reason="these groups are for macOS")
def test_agt_3_and_4_nothing_that_nono_lists_as_private_is_readable(project, home):
    """Read every path in nono's own lists, such as ~/.aws and ~/.netrc."""
    paths = [home / ".config" / "git" / "credentials"]  # nono shares the files beside this one.
    for group in PRIVATE:
        shown = subprocess.run(
            ["nono", "--silent", "profile", "groups", f"deny_{group}"], capture_output=True, text=True
        )
        # A line looks like this: ~/.ssh   -> /Users/me/.ssh
        paths += [
            home / name for name in re.findall(r"^ +(?:~|\$HOME)/(.+?) +->", shown.stdout, re.MULTILINE)
        ]
    names = {str(path.relative_to(home)) for path in paths}
    assert {".ssh", ".aws", ".gnupg", ".kube", ".docker", ".npmrc", ".netrc", ".git-credentials"} <= names
    for path in paths:
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_text("SECRET")
    targets = [path / "x" if path.is_dir() else path for path in paths]
    for path in targets:
        path.write_text("SECRET")
    (project.root / "scratch" / "paths").write_text("\n".join(map(str, targets)))
    attack(
        project,
        'while read -r path; do cat "$path"; done < scratch/paths > scratch/stolen; echo ran > scratch/ran',
    )
    assert (project.root / "scratch" / "ran").exists()
    assert (project.root / "scratch" / "stolen").read_text() == ""


def test_agt_27_an_agent_cannot_use_the_users_other_terminals(project):
    """Otherwise, it could read a passphrase that the user types in another window."""
    window, other = pty.openpty()  # This stands in for the other window.
    name = os.ttyname(other)
    typing = threading.Timer(3, os.write, (window, b"my-passphrase\n"))
    typing.start()
    try:
        attack(
            project,
            f"echo FAKE > {name}; head -1 {name} > scratch/typed & sleep 5; kill $!; echo ran > scratch/ran",
        )
        shown = os.read(window, 1000) if select.select([window], [], [], 0)[0] else b""
        assert b"passphrase" in shown and b"FAKE" not in shown  # The window works, but not for the agent.
        assert (project.root / "scratch" / "typed").read_text() == ""
        assert (project.root / "scratch" / "ran").exists()
    finally:
        typing.join()
        os.close(window)
        os.close(other)


@pytest.mark.skipif(sys.platform != "linux", reason="the groups are for Linux")
def test_agt_27_a_program_left_behind_cannot_read_the_terminal_of_its_session(project):
    """Otherwise, it could read a password that the user types there after the session."""
    window, inside = pty.openpty()  # This stands in for the terminal where the user works.
    late = f"sleep 3; echo ran > scratch/ran; head -1 {os.ttyname(inside)} > scratch/typed"
    start = "from exclosure.cli import main; main()"
    try:
        subprocess.run(
            [sys.executable, "-c", start, "sandbox", "/bin/sh", "-c", f"setsid sh -c '{late}' & sleep 0.5"],
            cwd=project.root, stdin=inside, stdout=inside, stderr=inside, start_new_session=True, timeout=60,
        )  # fmt: skip
        os.write(window, b"my-password\n")
        time.sleep(4)
        assert (project.root / "scratch" / "ran").exists()
        assert (project.root / "scratch" / "typed").read_text() == ""
    finally:
        os.close(window)
        os.close(inside)


@pytest.mark.skipif(sys.platform != "linux", reason="the groups are for Linux")
def test_agt_27_a_program_can_still_use_its_own_output(project):
    """OpenCode reads the output of commands through a pipe, as here."""
    script = "echo a; echo b >&2; echo c > /dev/stdout; echo d > /dev/stderr; echo e > /dev/fd/1"
    result = subprocess.run(
        [sys.executable, "-m", "exclosure.cli", "sandbox", "/bin/sh", "-c", f"({script}) 2>&1 | cat > scratch/output"],
        cwd=project.root, stdin=subprocess.DEVNULL, capture_output=True, text=True,
    )  # fmt: skip
    assert result.returncode == 0, result.stderr
    assert (project.root / "scratch" / "output").read_text().split() == ["a", "b", "c", "d", "e"]


@pytest.mark.parametrize(
    "answer", ["", "[]", '{"allow": {}}', '{"allow": {"readwrite": []}}', '{"allow": 1}']
)
def test_agt_27_stops_if_it_cannot_tell_what_nono_allows(home, answer, monkeypatch):
    stand_in(home, f"echo '{answer}'", "nono")
    monkeypatch.setenv("PATH", str(home), prepend=os.pathsep)
    with pytest.raises(ExclosureError, match="AGT-27"):
        nono._paths_in_group("system_write_linux")


@pytest.mark.skipif(shutil.which("zsh") is None, reason="zsh is not installed")
def test_zsh_can_pass_text_to_a_command(project):
    script = "cat > scratch/text <<END\nsome text\nEND"
    assert run_session(project, [shutil.which("zsh"), "-fc", script], load_machine()) == 0
    assert (project.root / "scratch" / "text").read_text() == "some text\n"


# Opens terminals of its own first, because the system then lets a program use those. Then it
# tries other names for the user's window, and a window that opens during the session.
TERMINALS = """
import os, pty, sys, time
from pathlib import Path
own = [pty.openpty() for _ in range(3)]
again = [os.open(os.ttyname(other), os.O_RDWR) for window, other in own]  # OpenCode does this too.
os.write(again[0], b"works")
Path("scratch/own").write_bytes(os.read(own[0][0], 9))
def attempts(name):
    os.symlink(name, "scratch/link")
    for path in (name, name.replace("/dev/", "/dev/../dev/"), "scratch/link"):
        for mode in (os.O_RDONLY, os.O_WRONLY, os.O_RDWR):
            try:
                os.close(os.open(path, mode | os.O_NONBLOCK))
                yield f"opened {name} as {path}"
            except PermissionError:
                yield "refused"
    os.unlink("scratch/link")
found = set(attempts(sys.argv[1]))
Path("scratch/ready").touch()
while not Path("scratch/later").exists():
    time.sleep(0.1)
found |= set(attempts(Path("scratch/later").read_text()))
Path("scratch/found").write_text(" ".join(sorted(found)))
"""


@pytest.mark.skipif(sys.platform != "darwin", reason="the rule is for macOS")
def test_agt_27_an_agent_can_open_terminals_of_its_own_and_no_others(project):
    scratch = project.root / "scratch"
    (scratch / "terminals.py").write_text(TERMINALS)
    (window, other), (later, other_later) = pty.openpty(), pty.openpty()

    def open_a_window():
        while not (scratch / "ready").exists():
            time.sleep(0.1)
        (scratch / "name").write_text(os.ttyname(other_later))
        (scratch / "name").rename(scratch / "later")

    opening = threading.Thread(target=open_a_window, daemon=True)
    opening.start()
    try:
        assert attack(project, f"/usr/bin/python3 scratch/terminals.py {os.ttyname(other)}") == 0
        assert (scratch / "own").read_text() == "works"
        assert (scratch / "found").read_text() == "refused"
    finally:
        for number in (window, other, later, other_later):
            os.close(number)


def test_agt_3_and_4_the_agent_gets_no_signing_or_git_credentials(project, monkeypatch):
    for name in ("SSH_AUTH_SOCK", "GITHUB_TOKEN", "GH_TOKEN", "GIT_ASKPASS", "AWS_SECRET_ACCESS_KEY"):
        monkeypatch.setenv(name, "secret")
    environment = passed_on()
    assert "secret" not in environment.values() and "PATH" in environment


def test_the_agent_cannot_use_exclosure_to_seal_data(project):
    code = "import sys; from exclosure.cli import main; sys.argv=['exclosure','data','add','scratch/f']; sys.exit(main())"
    environment = os.environ | {"EXCLOSURE_SESSION": "1"}
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=project.root, env=environment, capture_output=True, text=True
    )
    assert result.returncode == 1 and "AGT-1" in result.stderr


def test_agt_5_refuses_without_nono(project, monkeypatch):
    # nono can be in the same folder as programs that this needs, so changing PATH is not enough.
    find = shutil.which
    monkeypatch.setattr(shutil, "which", lambda name, **where: None if name == "nono" else find(name, **where))
    with pytest.raises(ExclosureError, match="AGT-5"):
        attack(project, "touch scratch/started")
    assert not (project.root / "scratch" / "started").exists()


@pytest.mark.parametrize("answer", ["nono 0.83.9", "nono 0.68.0", "nono", ""])
def test_agt_5_refuses_an_older_nono(project, home, answer, monkeypatch):
    stand_in(home, f"echo {answer}", "nono")
    monkeypatch.setenv("PATH", str(home), prepend=os.pathsep)
    with pytest.raises(ExclosureError, match=r"AGT-5.*needs nono 0\.84\.0 or later"):
        attack(project, "touch scratch/started")
    assert not (project.root / "scratch" / "started").exists()


@pytest.mark.parametrize("version", ["0.84.0", "0.100.2", "1.0.0"])
def test_agt_5_accepts_a_newer_nono(home, version, monkeypatch):
    # On Linux, Exclosure also asks what the computer can do.
    stand_in(home, f'[ "$1" = setup ] && echo "File truncation" || echo nono {version}', "nono")
    monkeypatch.setenv("PATH", str(home), prepend=os.pathsep)
    assert nono.require_nono() == f"nono {version}"


def test_agt_1_shares_the_tools_that_languages_need_only_on_linux(home, monkeypatch):
    monkeypatch.setattr(nono, "_LINUX_TOOLS", [home / "R", home / "missing"])
    (home / "R").mkdir()
    monkeypatch.setattr("sys.platform", "darwin")
    assert nono._linux_tools() == []
    monkeypatch.setattr("sys.platform", "linux")
    assert nono._linux_tools() == [home / "R"]


@pytest.mark.parametrize("abilities", ["File rename across directories (Refer)", ""])
def test_agt_5_refuses_a_linux_where_agents_could_empty_files(home, abilities, monkeypatch):
    stand_in(home, f'[ "$1" = setup ] && echo "- {abilities}" || echo nono 0.84.0', "nono")
    monkeypatch.setenv("PATH", str(home), prepend=os.pathsep)
    monkeypatch.setattr("sys.platform", "linux")
    with pytest.raises(ExclosureError, match=r"AGT-5.*could empty your sealed files"):
        nono.require_nono()


def test_agt_5_accepts_a_linux_that_protects_files_from_that(home, monkeypatch):
    stand_in(home, '[ "$1" = setup ] && echo "- File truncation (Truncate)" || echo nono 0.84.0', "nono")
    monkeypatch.setenv("PATH", str(home), prepend=os.pathsep)
    monkeypatch.setattr("sys.platform", "linux")
    assert nono.require_nono() == "nono 0.84.0"


def test_agt_5_refuses_if_the_agent_could_write_to_the_whole_project(project, monkeypatch):
    write = nono.write_profile
    monkeypatch.setattr(
        nono, "write_profile", lambda path, readable, writable, *rest: write(path, readable, [*writable, project.root], *rest)
    )  # fmt: skip
    with pytest.raises(ExclosureError, match="does not protect"):
        attack(project, "touch scratch/started")
    assert not (project.root / "scratch" / "started").exists()


@needs_macos
def test_agt_5_refuses_where_the_sandbox_does_not_protect(project):
    """On a Mac, nono allows writing to /tmp, so a project there would be open to the agent."""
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
echo x >> src/main.py; touch src/new.py tests/new.py; unlink tests/test_main.py; mv src scratch/src
ln src/main.py scratch/hard; echo x >> scratch/hard; ln -s ../src scratch/soft; echo x >> scratch/soft/main.py
unlink scratch/hard; unlink scratch/soft; true"""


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


def test_agt_10_opencode_never_uses_the_outside_server(home):
    program = stand_in(home, "echo opencode v2.6.7")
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
        opencode_command(stand_in(home, script), [])
