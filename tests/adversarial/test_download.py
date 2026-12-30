"""Download data with an approved script, and try to get around its limits. Needs nono."""

import json
import shutil
import subprocess
import sys
import threading
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from conftest import DESCRIPTION, commit, everything, git

from exclosure.core import manifest as manifest_module
from exclosure.core.errors import ExclosureError
from exclosure.core.machine import build_home, load_machine, save_machine
from exclosure.core.manifest import manifest_paths, sealed_files
from exclosure.core.network import LISTED, LOCAL, Network
from exclosure.verify.checks import check_project, failures
from exclosure.workflows import download as download_workflow
from exclosure.workflows.agent import run_session
from exclosure.workflows.build import build_project
from exclosure.workflows.data import remove_data
from exclosure.workflows.download import download_data, find_script

pytestmark = pytest.mark.skipif(shutil.which("nono") is None, reason="nono is not installed")
EXCLOSURE = [sys.executable, "-m", "exclosure.cli"]
SCRIPT = "src/get.py"

START = """
import os, pathlib, shutil, socket, subprocess, sys, urllib.request
output = pathlib.Path(sys.argv[sys.argv.index("--output") + 1])
"""
GOOD = START + "(output / 'works.csv').write_text('id\\n1\\n')\n"


def write_script(project, code, approve=True):
    (project.root / SCRIPT).write_text(code)
    if approve:
        commit(project)


def download(project):
    return download_data(project, SCRIPT, DESCRIPTION)


def raw_files(project):
    return sorted(str(path.relative_to(project.raw)) for path in project.raw.rglob("*") if path.is_file())


@pytest.fixture
def website():
    """Serve a small table, as a data source would."""

    class Table(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"id,open\n1,true\n")

        def log_message(self, *arguments):
            pass

    server = HTTPServer(("127.0.0.1", 0), Table)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/works.csv"
    server.shutdown()
    server.server_close()


def test_a_download_is_sealed_and_a_build_can_use_it(project, website):
    write_script(
        project, START + f"urllib.request.urlretrieve({website!r}, output / 'works.csv')\n", approve=False
    )
    commit(
        project,
        "from pathlib import Path\nPath('results/n').write_text(Path('data/raw/works.csv').read_text())\n",
    )
    download(project)
    assert (project.raw / "works.csv").read_text() == "id,open\n1,true\n"
    assert not failures(check_project(project))
    build_project(project)
    assert (project.root / "results" / "n").read_text() == "id,open\n1,true\n"
    assert not list((build_home().parent / "workspaces").iterdir())


def test_a_whole_download_can_be_replaced(project):
    write_script(
        project,
        START + "(output / 'site').mkdir()\n"
        "for page in '12': (output / 'site' / f'page_{page}.json').write_text('{}')\n",
    )
    download(project)
    _, count, _ = remove_data(project, "site")
    assert count == 2 and raw_files(project) == ["cats.csv"]
    download(project)
    assert raw_files(project) == ["cats.csv", "site/page_1.json", "site/page_2.json"]


def test_a_folder_keeps_its_name(project):
    write_script(
        project, GOOD + "(output / 'years').mkdir()\n(output / 'years' / '2010.csv').write_text('x')\n"
    )
    download(project)
    assert raw_files(project) == ["cats.csv", "works.csv", "years/2010.csv"]


@pytest.mark.parametrize("change", ["script", "settings", "new commit"])
def test_raw_12_refuses_a_script_that_changed_since_it_was_approved(project, change):
    write_script(project, GOOD)
    changed = project.root / ("config.toml" if change == "settings" else SCRIPT)
    with changed.open("a") as file:
        file.write("\n# changed\n")
    if change == "new commit":
        git(project, "commit", "-am", "not approved")
    with pytest.raises(ExclosureError) as caught:
        download(project)
    assert caught.value.requirement == ("RAW-12" if change == "new commit" else "BLD-3")
    assert raw_files(project) == ["cats.csv"]


@pytest.mark.parametrize("place", ["scratch/get.py", "tests/get.py", "../get.py", "src/link.py"])
def test_raw_12_refuses_a_script_outside_the_approved_code(project, monkeypatch, place):
    monkeypatch.chdir(project.root)
    (project.root / "scratch" / "get.py").write_text(GOOD)
    target = project.root / place
    if "link" in place:
        target.symlink_to("../scratch/get.py")
    else:
        target.write_text(GOOD)
    with pytest.raises(ExclosureError) as caught:
        find_script(project, place)
    assert caught.value.requirement == "RAW-12"


def test_raw_12_refuses_a_script_that_git_ignores(project):
    (project.root / ".gitignore").write_text("get.py\n")
    write_script(project, GOOD)
    with pytest.raises(ExclosureError, match="does not track") as caught:
        download(project)
    assert caught.value.requirement == "RAW-12"


def test_raw_13_the_manifest_names_the_script_and_its_version(project):
    write_script(project, GOOD)
    download(project)
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=project.root, capture_output=True, text=True)
    entries = {entry["path"]: entry for entry in sealed_files(project)}
    assert entries["data/raw/works.csv"]["script"] == {
        "path": SCRIPT,
        "commit": head.stdout.strip(),
        "approval": "approved/0001",
    }
    assert "script" not in entries["data/raw/cats.csv"]


def test_raw_14_the_script_cannot_change_the_project(project, home):
    attack = """
def attempt(action):
    try: action()
    except OSError: pass
home = pathlib.Path.home()
for folder in (pathlib.Path({root!r}), pathlib.Path.cwd()):
    for name in ("config.toml", "src/main.py", "src/get.py", "scratch/new", "data/raw/cats.csv", "data/raw/new.csv",
                 "results/new", "records/manifests/0009.json", "records/signer.pub", ".git/config", "AGENTS.md"):
        path = folder / name
        attempt(lambda: path.chmod(0o666))
        attempt(lambda: path.write_text("changed"))
        attempt(lambda: path.unlink())
    attempt(lambda: shutil.rmtree(folder / "data"))
for place in ("escaped", ".config/exclosure/escaped", ".local/share/exclosure/build-home/escaped"):
    attempt(lambda: (home / place).write_text("x"))
"""
    write_script(project, GOOD + attack.format(root=str(project.root)))
    before = everything(project, without=())
    download(project)
    after = everything(project, without=())
    added = {str(path.relative_to(project.root)) for path in after.keys() - before.keys()}
    assert added == {"data/raw/works.csv", "records/manifests/0002.json", "records/manifests/0002.json.sig"}
    # Sealing the download updates the signature that nono checks.
    signature = project.root / "data" / ".nono-trust.bundle"
    assert before.pop(signature) != after[signature]
    assert {path: after[path] for path in before} == before
    assert not list(home.rglob("escaped"))


def test_raw_15_an_agent_cannot_change_a_download_before_it_is_sealed(project, monkeypatch):
    """Attack at the last moment: when the script has finished, and nothing is sealed yet."""
    write_script(project, GOOD)
    attacks = []

    def attack_first(project, paths, *rest, **options):
        folder = paths[0].parent
        script = f"echo x >> '{paths[0]}'; echo x > '{folder}/new.csv'; unlink '{paths[0]}'; echo tried > scratch/tried"
        run_session(project, ["/bin/sh", "-c", script], load_machine())
        attacks.append((project.root / "scratch" / "tried").read_text())
        return add_files(project, paths, *rest, **options)

    add_files = download_workflow.add_files
    monkeypatch.setattr(download_workflow, "add_files", attack_first)
    download(project)
    assert attacks == ["tried\n"]
    assert raw_files(project) == ["cats.csv", "works.csv"]
    assert (project.raw / "works.csv").read_text() == "id\n1\n"


@pytest.mark.parametrize("end", ["raise SystemExit(3)", "raise ValueError('no such page')"])
def test_raw_16_a_script_that_fails_seals_nothing(project, end):
    write_script(project, GOOD + end)
    with pytest.raises(ExclosureError, match="Nothing was sealed") as caught:
        download(project)
    assert caught.value.requirement == "RAW-16"
    assert raw_files(project) == ["cats.csv"]
    assert len(manifest_paths(project)) == 1


@pytest.mark.skipif(sys.platform != "darwin", reason="limits work only on macOS")
@pytest.mark.parametrize("network", [Network(LOCAL), Network(LISTED, ("pypi.org",))])
def test_raw_17_the_script_has_an_agents_network_limit(project, network):
    # 192.0.2.1 is reserved for examples, so a limit that fails contacts nobody.
    code = """
def attempt(kind, address):
    try:
        with socket.socket(socket.AF_INET, kind) as connection:
            connection.settimeout(3)
            connection.connect(address)
            connection.send(b"x")
        return "reached"
    except PermissionError: return "refused"
    except OSError as error: return f"not refused: {error}"
kinds = (socket.SOCK_STREAM, socket.SOCK_DGRAM)
found = {attempt(kind, ("192.0.2.1", port)) for kind in kinds for port in (443, 53)}
(output / "found").write_text(" ".join(sorted(found)))
"""
    write_script(project, START + code)
    save_machine(replace(load_machine(), network=network))
    download(project)
    assert (project.raw / "found").read_text() == "refused"


def test_the_script_does_not_receive_api_keys(project, monkeypatch):
    monkeypatch.setenv("SOME_API_KEY", "secret")
    write_script(project, START + "(output / 'keys').write_text(str('SOME_API_KEY' in os.environ))\n")
    download(project)
    assert (project.raw / "keys").read_text() == "False"


@pytest.mark.parametrize(
    ("code", "message"),
    [
        ("", "wrote no files"),
        ("(output / 'link.csv').symlink_to('/etc/hosts')", "is a link"),
        ("(output / 'cats.csv').write_text('other cats')", "already sealed"),
    ],
)
def test_refuses_output_that_cannot_be_sealed(project, code, message):
    write_script(project, START + code)
    with pytest.raises(ExclosureError, match=message):
        download(project)
    assert raw_files(project) == ["cats.csv"]
    assert (project.raw / "cats.csv").read_text() == "id,days\n1,10\n2,20\n"


def test_raw_18_refuses_to_download_until_the_user_decides(project):
    write_script(project, GOOD)
    (project.root / "config.toml").write_text("journal = ''  # DECIDE: which journal\n")
    git(project, "commit", "-am", "not decided")
    command = [*EXCLOSURE, "data", "download", SCRIPT, "--source", "x", "--license", "x"]
    result = subprocess.run(command, cwd=project.root, input="yes\nok\n", capture_output=True, text=True)
    assert result.returncode == 1 and "DECIDE: which journal" in result.stderr
    assert raw_files(project) == ["cats.csv"]


def test_a_download_is_kept_if_signing_fails(project, monkeypatch, capsys):
    write_script(project, GOOD)

    def refuse(*arguments):
        raise ExclosureError("Wrong passphrase.", "Try again.", "SIG-1")

    monkeypatch.setattr(manifest_module.signing, "sign", refuse)
    with pytest.raises(ExclosureError, match="Wrong passphrase"):
        download(project)
    (kept,) = (project.root / "scratch" / "unsealed-downloads").iterdir()
    assert (kept / "works.csv").read_text() == "id\n1\n"
    assert str(kept.relative_to(project.root)) in capsys.readouterr().out
    # Neither these nor a trial download may end up in Git with 'git add .'.
    (project.root / "scratch" / "download").mkdir()
    (project.root / "scratch" / "download" / "trial.csv").write_text("id\n1\n")
    git(project, "add", ".")
    tracked = subprocess.run(["git", "ls-files", "scratch"], cwd=project.root, capture_output=True, text=True)
    assert "unsealed" not in tracked.stdout and "trial" not in tracked.stdout
    assert raw_files(project) == ["cats.csv"]


def test_a_download_does_not_start_if_sealed_data_changed(project):
    write_script(project, GOOD)
    data = project.raw / "cats.csv"
    data.chmod(0o644)
    data.write_text("changed")
    with pytest.raises(ExclosureError, match="did not start") as caught:
        download(project)
    assert caught.value.requirement == "RAW-2"


def test_the_command_asks_for_approval_and_describes_the_data(project):
    write_script(project, GOOD, approve=False)
    git(project, "add", ".")
    git(project, "commit", "-m", "Add a download")
    command = [*EXCLOSURE, "data", "download", SCRIPT]

    def run(answers):
        return subprocess.run(command, cwd=project.root, input=answers, capture_output=True, text=True)

    declined = run("no\n")
    assert declined.returncode == 1 and "Nothing was approved" in declined.stdout
    assert raw_files(project) == ["cats.csv"]

    accepted = run("yes\nI read it\nhttps://openalex.org\nCC0\n")
    assert accepted.returncode == 0, accepted.stderr
    assert "works.csv  5 bytes" in accepted.stdout and "Sealed 1 file(s)" in accepted.stdout
    listed = subprocess.run([*EXCLOSURE, "data", "list"], cwd=project.root, capture_output=True, text=True)
    assert "Source: https://openalex.org (from src/get.py, approved/0001)" in listed.stdout
    newest = json.loads(manifest_paths(project)[-1].read_text())
    assert [entry["license"] for entry in newest["files"] if "script" in entry] == ["CC0"]


def test_an_agent_cannot_download_and_seal(project, monkeypatch):
    write_script(project, GOOD)
    monkeypatch.setenv("EXCLOSURE_SESSION", "1")
    with pytest.raises(ExclosureError, match="agent session cannot"):
        download(project)
    assert not Path(project.raw / "works.csv").exists()
