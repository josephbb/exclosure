"""Break a sealed project in each way that verify must notice."""

import json
import shutil

import pytest
from conftest import DESCRIPTION, make_key

from exclosure.core import signing
from exclosure.core.errors import ExclosureError
from exclosure.core.machine import config_path
from exclosure.core.manifest import manifest_paths, signature_path, write_manifest
from exclosure.verify.checks import FAILED, NOT_CHECKED, PASSED, check_project, failures
from exclosure.workflows.data import add_files, remove_data


def failed_ids(project, **options):
    return {result.requirement for result in failures(check_project(project, **options))}


def statuses(project, **options):
    return {result.requirement: result.status for result in check_project(project, **options)}


def overwrite(path, text):
    path.chmod(0o644)
    path.write_text(text)


def add_another(project, home, name="more.csv"):
    path = home / name
    path.write_text("id\n3\n")
    return add_files(project, [path], DESCRIPTION)


def test_an_intact_project_passes(project):
    assert failed_ids(project) == set()


def test_raw_2_changed_file(project):
    overwrite(project.raw / "cats.csv", "id,days\n1,10\n2,21\n")
    assert failed_ids(project) == {"RAW-2"}


def test_raw_2_missing_file(project):
    (project.raw / "cats.csv").unlink()
    assert failed_ids(project) == {"RAW-2"}


def test_raw_2_file_replaced_by_link_to_same_content(project, home):
    (project.raw / "cats.csv").unlink()
    (project.raw / "cats.csv").symlink_to(home / "cats.csv")
    assert "RAW-2" in failed_ids(project)


@pytest.mark.parametrize("name", ["data/raw/extra.csv", "data/raw/.hidden", "data/recorded/labels.csv"])
def test_raw_3_unsealed_file(project, name):
    (project.root / name).write_text("made up")
    assert failed_ids(project) == {"RAW-3"}


def test_raw_3_unsealed_link_to_a_folder(project, home):
    (project.raw / "link").symlink_to(home)
    assert failed_ids(project) == {"RAW-3"}


def test_raw_3_ignores_the_file_that_finder_writes(project):
    (project.raw / ".DS_Store").write_text("")
    assert failed_ids(project) == set()


def test_raw_1_files_without_any_manifest(project):
    shutil.rmtree(project.manifests)
    assert failed_ids(project) == {"RAW-3"}


def test_raw_1_manifests_and_data_both_deleted(project):
    shutil.rmtree(project.manifests)
    (project.raw / "cats.csv").unlink()
    assert failed_ids(project) == {"RAW-1"}


def test_raw_4_missing_license(project, home):
    machine_key = home / ".ssh" / "exclosure_ed25519"
    entry = json.loads(manifest_paths(project)[-1].read_text())["files"][0]
    write_manifest(project, [entry | {"license": ""}], "Test Signer", machine_key)
    assert failed_ids(project) == {"RAW-4"}


def test_raw_6_deleted_earlier_manifest(project, home):
    add_another(project, home)
    manifest_paths(project)[0].unlink()
    assert "RAW-6" in failed_ids(project)


def test_sig_1_edited_manifest(project):
    path = manifest_paths(project)[-1]
    path.write_text(path.read_text().replace("CC0", "MIT"))
    assert failed_ids(project) == {"SIG-1"}


def test_sig_1_data_and_manifest_changed_together(project):
    """The careful version of a cover-up: change the data and fix its hash."""
    overwrite(project.raw / "cats.csv", "changed")
    path = manifest_paths(project)[-1]
    content = json.loads(path.read_text())
    content["files"][0]["sha256"] = "0" * 64
    path.write_text(json.dumps(content))
    assert "SIG-1" in failed_ids(project)


def test_sig_1_missing_signature(project):
    signature_path(manifest_paths(project)[-1]).unlink()
    assert failed_ids(project) == {"SIG-1"}


def test_sig_1_signature_made_for_another_purpose(project, home):
    path = manifest_paths(project)[-1]
    signature_path(path).unlink()
    key = home / ".ssh" / "exclosure_ed25519"
    result = signing.ssh_keygen("-Y", "sign", "-n", "git", "-f", str(key), str(path))
    assert result.returncode == 0
    assert failed_ids(project) == {"SIG-1"}


def test_sig_3_the_wrong_trusted_key_fails(project, home):
    stranger = make_key(home / "stranger")
    assert "SIG-1" in failed_ids(project, trusted_key=stranger.with_suffix(".pub"))


def test_sig_3_the_right_trusted_key_passes_without_any_setup(project, home):
    config_path().unlink()
    key = home / ".ssh" / "exclosure_ed25519.pub"
    assert statuses(project, trusted_key=key)["SIG-3"] == PASSED


def test_sig_4_a_key_from_the_project_is_not_an_identity_check(project):
    config_path().unlink()
    assert statuses(project)["SIG-4"] == NOT_CHECKED


def test_sig_5_private_key_in_the_project(project):
    make_key(project.root / "scratch" / "key")
    assert failed_ids(project) == {"SIG-5"}


def test_prj_1_unknown_standard_version(project):
    (project.root / "exclosure.toml").write_text('standard = "99"\n')
    assert failed_ids(project) == {"PRJ-1"}


def test_ver_4_and_ver_8(project):
    assert statuses(project)["VER-4"] == NOT_CHECKED
    (project.raw / "extra.csv").write_text("")
    assert all(result.next_step for result in check_project(project) if result.status == FAILED)


@pytest.mark.parametrize("damage", ["{}", "not json", '{"files": [{"path": "../x", "sha256": "0"}]}', "[]"])
def test_a_damaged_manifest_is_reported_and_does_not_crash(project, damage):
    manifest_paths(project)[-1].write_text(damage)
    assert "RAW-6" in failed_ids(project)


def test_adding_and_removing_files_keeps_the_history(project, home):
    add_another(project, home)
    moved, _, _ = remove_data(project, "cats.csv")
    assert moved.read_text() == "id,days\n1,10\n2,20\n"
    assert len(manifest_paths(project)) == 3
    assert failed_ids(project) == set()


def test_adding_seals_a_file_that_is_already_in_place(project):
    (project.raw / "placed.csv").write_text("id\n9\n")
    add_files(project, [project.raw / "placed.csv"], DESCRIPTION)
    assert failed_ids(project) == set()


def test_adding_refuses_to_replace_a_file(project, home):
    with pytest.raises(ExclosureError, match="already sealed"):
        add_files(project, [home / "cats.csv"], DESCRIPTION)


def test_adding_refuses_to_sign_over_a_changed_file(project, home):
    overwrite(project.raw / "cats.csv", "changed")
    with pytest.raises(ExclosureError, match="RAW-2"):
        add_another(project, home)


def test_a_failed_signature_leaves_no_copy_behind(project, home):
    (home / ".ssh" / "exclosure_ed25519").write_text("not a key")
    with pytest.raises(ExclosureError, match="SIG-1"):
        add_another(project, home)
    assert not (project.raw / "more.csv").exists()
    assert (home / "more.csv").exists()


def test_adding_refuses_a_hard_link(project):
    source = project.root / "src" / "twin.csv"
    source.write_text("id\n1\n")
    (project.raw / "twin.csv").hardlink_to(source)
    with pytest.raises(ExclosureError, match="hard-linked"):
        add_files(project, [project.raw / "twin.csv"], DESCRIPTION)
