"""Check signed builds and the distinction between invalid and unsigned records."""

import json

import pytest
from conftest import commit, make_key

from exclosure.core import signing
from exclosure.core.errors import ExclosureError
from exclosure.verify.checks import FAILED, NOT_CHECKED, PASSED, check_project
from exclosure.workflows.build import build_project

CODE = "from pathlib import Path\nPath('results/count').write_text('1')"


def status(project, key=None):
    return [(r.requirement, r.status) for r in check_project(project, key) if r.requirement in ("SIG-9", "SIG-10")]


def test_sig_9_and_sig_10_verify_a_build_as_a_reader(project, home):
    commit(project, CODE)
    path = build_project(project)
    key = home / ".ssh/exclosure_ed25519.pub"
    assert status(project, key) == [("SIG-9", PASSED)]
    other = make_key(home / "other").with_suffix(".pub")
    assert status(project, other) == [("SIG-9", FAILED)]
    record = json.loads(path.read_bytes())
    path.chmod(0o644)
    for field, value in [("number", 7), ("approval", "other"), ("environment", {}), ("signature", "")]:
        path.write_text(json.dumps({**record, field: value}))
        assert status(project, key) == [("SIG-9", FAILED)]
    del record["signature"]
    path.write_text(json.dumps(record))
    assert status(project, key) == [("SIG-9", FAILED)]
    del record["signer"]
    path.write_text(json.dumps(record))
    assert status(project, key) == [("SIG-10", NOT_CHECKED)]


def test_a_mistyped_passphrase_does_not_waste_the_analysis(project, monkeypatch, capfd):
    commit(project, CODE + "\nprint('the analysis ran')")
    sign, mistakes = signing.sign, [1, 2]

    def mistype(*arguments):
        if mistakes:
            mistakes.pop()
            raise ExclosureError("Incorrect passphrase.", "Retry.")
        return sign(*arguments)

    monkeypatch.setattr(signing, "sign", mistype)
    build_project(project)
    shown = capfd.readouterr().out
    assert shown.count("Incorrect passphrase.") == 2 and shown.count("the analysis ran") == 1
    assert ("SIG-9", PASSED) in status(project)


def test_sig_9_cancel_before_replacing_results(project, monkeypatch):
    commit(project, CODE)
    earlier = project.root / "results/count"
    earlier.write_text("earlier")

    def cancel(*args):
        raise ExclosureError("Signing cancelled.", "Retry.")

    monkeypatch.setattr(signing, "sign", cancel)
    with pytest.raises(ExclosureError, match="Signing cancelled"):
        build_project(project)
    assert earlier.read_text() == "earlier"
    assert not project.builds.exists() or not list(project.builds.iterdir())
