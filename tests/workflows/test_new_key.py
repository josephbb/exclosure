"""Replace the signing key, and keep each project to one key."""

import dataclasses
import os
import pty
import re
import select
import subprocess
import sys
import time

import pytest
from conftest import DESCRIPTION, commit, everything, make_key

from exclosure.core import signing
from exclosure.core.errors import ExclosureError
from exclosure.core.machine import config_path, load_machine, save_machine
from exclosure.verify.checks import check_sealed_data, failures
from exclosure.workflows.approve import approve_code, current_approval
from exclosure.workflows.data import add_files, remove_data

PASSPHRASE = "made up for this test"
CHOOSE, AGAIN, OPEN = (
    r"\(empty for no passphrase\): $",
    r"same passphrase again: $",
    r"passphrase for [^(]*: $",
)
AGREE = (r"make a new key\? .*: $", "yes")


def use_another_key(home):
    save_machine(dataclasses.replace(load_machine(), signing_key=make_key(home / "another")))


def set_up(home, *options, answers=()):
    """Run 'exclosure setup' in a terminal of its own, and type each answer once its question appears."""
    command = [sys.executable, "-m", "exclosure.cli", "setup", "--opencode", str(home / "none"), *options]
    environment = {
        name: value for name, value in os.environ.items() if name not in ("SSH_ASKPASS", "SSH_AUTH_SOCK")
    }
    process, terminal = pty.fork()
    if process == 0:
        os.execvpe(command[0], command, environment | {"NO_COLOR": "1"})
    shown, unread, waiting, end = "", "", list(answers), time.monotonic() + 20
    while time.monotonic() < end:
        if not select.select([terminal], [], [], 1)[0]:
            continue
        try:
            part = os.read(terminal, 65536).decode()
        except OSError:  # Linux reports the end of the output as an error.
            break
        if not part:
            break
        shown, unread = shown + part, unread + part
        if waiting and re.search(waiting[0][0], unread):
            os.write(terminal, f"{waiting.pop(0)[1]}\n".encode())
            unread = ""
    os.close(terminal)  # This also ends a command that still waits for an answer.
    os.waitpid(process, 0)
    assert not waiting, shown
    return " ".join(shown.split())


def can_open(key, passphrase):
    command = ["ssh-keygen", "-y", "-P", passphrase, "-f", str(key)]
    return subprocess.run(command, capture_output=True).returncode == 0


@pytest.fixture
def signed(project, home):
    """A project with sealed data and an approval, on a computer that now uses another key."""
    (home / "a.csv").write_text("1\n")
    (home / "b.csv").write_text("2\n")
    add_files(project, [home / "a.csv"], DESCRIPTION)
    commit(project)
    use_another_key(home)
    return project


def attempts(project, home):
    return [
        lambda: add_files(project, [home / "b.csv"], DESCRIPTION),
        lambda: remove_data(project, "a.csv"),
        lambda: approve_code(project, lambda changes: "ready"),
        lambda: current_approval(project),
    ]


def test_sig_6_another_key_cannot_sign_in_a_project(signed, home):
    before = everything(signed)
    for attempt in attempts(signed, home):
        with pytest.raises(ExclosureError, match="did not sign") as error:
            attempt()
        assert error.value.requirement == "SIG-6"
    assert everything(signed) == before
    assert not failures(check_sealed_data(signed))


def test_sig_6_replacing_the_public_key_in_the_project_does_not_help(signed, home):
    signed.signer_file.write_text(signing.public_key_of(load_machine().signing_key) + "\n")
    for attempt in attempts(signed, home):
        with pytest.raises(ExclosureError) as error:
            attempt()
        assert error.value.requirement == "SIG-6"


def test_sig_6_the_user_is_told_before_any_question(signed, home):
    result = subprocess.run(
        [sys.executable, "-m", "exclosure.cli", "data", "add", str(home / "b.csv")],
        cwd=signed.root, capture_output=True, text=True, stdin=subprocess.DEVNULL,
    )  # fmt: skip
    assert result.returncode == 1 and "[SIG-6]" in result.stderr
    assert "Source" not in result.stdout + result.stderr


def test_sig_6_the_first_key_still_works(signed, home):
    save_machine(dataclasses.replace(load_machine(), signing_key=home / ".ssh" / "exclosure_ed25519"))
    assert current_approval(signed)
    add_files(signed, [home / "b.csv"], DESCRIPTION)
    assert not failures(check_sealed_data(signed))


@pytest.mark.parametrize("missing", [False, True])
def test_sig_7_a_new_key_needs_a_yes_after_the_warning(home, missing):
    old = load_machine().signing_key
    if missing:
        old.unlink()  # Setup would otherwise make a key in its place without a word.
    before, files = config_path().read_bytes(), sorted(old.parent.iterdir())
    options = [] if missing else ["--new-key"]
    shown = set_up(home, *options, answers=[(AGREE[0], "")])  # The answer to Enter alone is no.
    for change in ("a new signer", "seal the data again", "new public key"):
        assert change in shown
    assert ("If you have a backup" if missing else "ssh-keygen -p -f") in shown
    assert "Nothing has changed." in shown and "Creating a signing key" not in shown
    assert config_path().read_bytes() == before and sorted(old.parent.iterdir()) == files


def test_sig_7_without_a_terminal_there_is_no_new_key(home):
    before = config_path().read_bytes()
    result = subprocess.run(
        [sys.executable, "-m", "exclosure.cli", "setup", "--new-key"],
        capture_output=True, text=True, stdin=subprocess.DEVNULL,
    )  # fmt: skip
    assert result.returncode == 1 and "a new signer" in result.stdout
    assert config_path().read_bytes() == before


def test_sig_8_a_new_key_leaves_every_other_key_alone(home):
    """The names that Exclosure would choose first are taken, one by a public key alone."""
    folder = home / ".ssh"
    assert load_machine().signing_key == folder / "exclosure_ed25519"
    (folder / "exclosure_ed25519_2.pub").write_text("mine")
    before = {path: path.read_bytes() for path in folder.iterdir()}
    shown = set_up(
        home, "--new-key", answers=[AGREE, (CHOOSE, PASSPHRASE), (AGAIN, PASSPHRASE), (OPEN, PASSPHRASE)]
    )
    new = folder / "exclosure_ed25519_3"
    assert load_machine().signing_key == new and f"Your new key is {new}." in shown
    assert can_open(new, PASSPHRASE) and not can_open(new, "")
    assert {path: path.read_bytes() for path in before} == before


def test_sig_8_a_mistyped_passphrase_leaves_the_old_key_in_use(home):
    before, files = config_path().read_bytes(), sorted((home / ".ssh").iterdir())
    shown = set_up(
        home,
        "--new-key",
        answers=[AGREE, (CHOOSE, PASSPHRASE), (AGAIN, PASSPHRASE), (OPEN, "something else")],
    )
    assert "Exclosure removed it" in shown
    assert config_path().read_bytes() == before and sorted((home / ".ssh").iterdir()) == files
