"""SIG-11. Try to sign, and to check signatures, with keys that are too weak."""

import subprocess
from dataclasses import replace

import pytest
from conftest import commit

from exclosure.core import signing
from exclosure.core.errors import ExclosureError
from exclosure.core.machine import load_machine, save_machine
from exclosure.verify.checks import FAILED, PASSED, check_project
from exclosure.workflows.new import create_project
from exclosure.workflows.setup import _prepare_key


@pytest.fixture
def rsa_key(home):
    def make(bits):
        path = home / f"rsa{bits}"
        subprocess.run(["ssh-keygen", "-q", "-t", "rsa", "-b", str(bits), "-N", "", "-f", path], check=True)
        return path

    return make


def test_sig_11_setup_refuses_a_weak_key(home, rsa_key):
    machine = replace(load_machine(), signing_key=rsa_key(1024))
    with pytest.raises(ExclosureError, match=r"SIG-11.*1024 bits"):
        _prepare_key(machine)
    save_machine(machine)  # As an earlier version would have done.
    with pytest.raises(ExclosureError, match="SIG-11"):
        _prepare_key(machine)
    assert _prepare_key(replace(machine, signing_key=rsa_key(2048))).ready


def test_sig_11_a_weak_key_signs_nothing(home, rsa_key):
    with pytest.raises(ExclosureError, match="SIG-11"):
        signing.sign(b"x", rsa_key(1024))


def test_sig_11_verify_does_not_accept_a_weak_key(home, rsa_key, monkeypatch):
    key = rsa_key(1024)
    save_machine(replace(load_machine(), signing_key=key))
    with monkeypatch.context() as earlier:
        earlier.setattr(signing, "_SHORTEST_RSA_KEY", 1024)  # As before Exclosure 0.1.5.
        project = create_project(home / "simulation", None, ask=False)
        commit(project)
        assert {"SIG-1", "APR-3"} <= {r.requirement for r in check_project(project) if r.status == PASSED}
    for trusted in (None, key.with_name("rsa1024.pub")):
        results = check_project(project, trusted)
        assert "SIG-11" in {result.requirement for result in results if result.status == FAILED}
        assert not {"SIG-1", "APR-3"} & {r.requirement for r in results if r.status == PASSED}


def test_a_strong_rsa_key_still_works(home, rsa_key):
    save_machine(replace(load_machine(), signing_key=rsa_key(2048)))
    project = create_project(home / "simulation", None, ask=False)
    commit(project)
    assert "APR-3" in {result.requirement for result in check_project(project) if result.status == PASSED}
