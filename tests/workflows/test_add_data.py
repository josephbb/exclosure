"""Add folders and zips, including damaged and hostile ones."""

import stat
import subprocess
import sys
import zipfile

import pytest
from conftest import DESCRIPTION

from exclosure.core.errors import ExclosureError
from exclosure.core.manifest import hash_file, manifest_paths, sealed_files
from exclosure.verify.checks import check_project, failures
from exclosure.workflows import data as data_workflow
from exclosure.workflows.data import add_files, remove_data


def make_zip(path, files):
    """Write a zip. The keys are names, or ZipInfo objects for unusual files."""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return path


def raw(project):
    """Return every file in data/raw/ except the fixture's own."""
    paths = (path for path in project.raw.rglob("*") if path.is_file())
    names = {str(path.relative_to(project.raw)): path.read_text() for path in paths}
    names.pop("cats.csv")
    return names


def refuse(project, path, message=None):
    before = sorted(project.raw.rglob("*")), len(manifest_paths(project))
    with pytest.raises(ExclosureError, match=message) as caught:
        add_files(project, [path], DESCRIPTION)
    assert (sorted(project.raw.rglob("*")), len(manifest_paths(project))) == before
    assert failures(check_project(project)) == []
    return caught.value


def test_a_zip_is_unzipped_sealed_and_read_only(project, home):
    path = make_zip(home / "study.zip", {"a.csv": "1", "deep/er/b.csv": "2"})
    add_files(project, [path], DESCRIPTION)
    assert raw(project) == {"study/a.csv": "1", "study/deep/er/b.csv": "2"}
    assert failures(check_project(project)) == []
    assert not (project.raw / "study" / "a.csv").stat().st_mode & stat.S_IWUSR
    assert path.exists()


def test_raw_8_the_manifest_names_the_zip(project, home):
    path = make_zip(home / "study.zip", {"a.csv": "1"})
    add_files(project, [path], DESCRIPTION)
    entries = {entry["path"]: entry for entry in sealed_files(project)}
    archive = {"name": "study.zip", "sha256": hash_file(path)}
    assert entries["data/raw/study/a.csv"]["archive"] == archive
    assert "archive" not in entries["data/raw/cats.csv"]


def test_a_zip_with_one_folder_of_the_same_name_is_not_nested(project, home):
    files = {"study/a.csv": "1", "study/b/c.csv": "2", "__MACOSX/study/._a.csv": "x", "study/.DS_Store": "x"}
    add_files(project, [make_zip(home / "study.zip", files)], DESCRIPTION)
    assert raw(project) == {"study/a.csv": "1", "study/b/c.csv": "2"}


def test_a_folder_keeps_its_structure(project, home):
    folder = home / "survey"
    (folder / "2020").mkdir(parents=True)
    (folder / "2020" / "a.csv").write_text("1")
    (folder / "a.csv").write_text("2")
    (folder / ".DS_Store").write_text("x")
    add_files(project, [folder], DESCRIPTION)
    assert raw(project) == {"survey/2020/a.csv": "1", "survey/a.csv": "2"}


def test_files_folders_and_zips_share_one_manifest(project, home):
    (home / "folder").mkdir()
    (home / "folder" / "x.csv").write_text("1")
    (home / "y.csv").write_text("2")
    paths = [home / "folder", home / "y.csv", make_zip(home / "z.zip", {"z.csv": "3"})]
    add_files(project, paths, DESCRIPTION)
    assert raw(project) == {"folder/x.csv": "1", "y.csv": "2", "z/z.csv": "3"}
    assert len(manifest_paths(project)) == 2


def test_other_formats_that_are_zips_inside_are_not_unzipped(project, home):
    path = make_zip(home / "book.xlsx", {"sheet.xml": "1"})
    add_files(project, [path], DESCRIPTION)
    assert (project.raw / "book.xlsx").read_bytes() == path.read_bytes()


def test_a_folder_already_in_the_project_is_sealed_in_place(project):
    folder = project.raw / "placed"
    folder.mkdir()
    (folder / "a.csv").write_text("1")
    add_files(project, [folder], DESCRIPTION)
    assert raw(project) == {"placed/a.csv": "1"} and failures(check_project(project)) == []


@pytest.mark.parametrize(
    "name",
    ["../escaped.csv", "a/../../escaped.csv", "/tmp/escaped.csv", "..\\escaped.csv", "a\x07.csv", ".."],
)
def test_raw_9_a_zip_cannot_write_outside_its_folder(project, home, name):
    path = make_zip(home / "bad.zip", {"good.csv": "1", name: "x"})
    assert refuse(project, path).requirement == "RAW-9"
    assert not list(home.rglob("escaped.csv"))


@pytest.mark.parametrize("kind", [stat.S_IFLNK, stat.S_IFIFO])
def test_raw_9_a_zip_cannot_hold_links(project, home, kind):
    link = zipfile.ZipInfo("link.csv")
    link.external_attr = (kind | 0o777) << 16
    assert refuse(project, make_zip(home / "bad.zip", {link: "/etc/hosts"})).requirement == "RAW-9"


def test_an_encrypted_zip_is_refused(project, home):
    path = make_zip(home / "locked.zip", {"a.csv": "1"})
    content = bytearray(path.read_bytes())
    # Set the "encrypted" flag in the file's own header and in the zip's index.
    content[6] |= 1
    content[content.index(b"PK\x01\x02") + 8] |= 1
    path.write_bytes(content)
    refuse(project, path, "encrypted")


def test_a_damaged_zip_adds_nothing(project, home):
    path = home / "damaged.zip"
    with zipfile.ZipFile(path, "w") as archive:  # Not compressed, so the text is easy to find.
        archive.writestr("a.csv", "first")
        archive.writestr("b/c.csv", "second")
    path.write_bytes(path.read_bytes().replace(b"second", b"SECOND"))
    refuse(project, path, "Cannot unzip b/c.csv")


@pytest.mark.parametrize("content", [b"", b"not a zip"])
def test_a_file_that_is_only_named_zip_is_refused(project, home, content):
    (home / "fake.zip").write_bytes(content)
    refuse(project, home / "fake.zip", "Cannot open")


def test_empty_zips_and_folders_are_refused(project, home):
    refuse(project, make_zip(home / "empty.zip", {}), "no files")
    refuse(project, make_zip(home / "hidden.zip", {"__MACOSX/a": "x"}), "no files")
    (home / "nothing").mkdir()
    refuse(project, home / "nothing", "no files")


@pytest.mark.parametrize(
    ("files", "message"),
    [
        ({"a.csv": "1", "A.csv": "2"}, "Two of the files"),
        ({"caf\u00e9.csv": "1", "cafe\u0301.csv": "2"}, "Two of the files"),
        ({"a": "1", "a/b.csv": "2"}, "both a file and a folder"),
    ],
)
def test_names_that_some_computers_confuse_are_refused(project, home, files, message):
    refuse(project, make_zip(home / "x.zip", files), message)


def test_a_zip_cannot_replace_sealed_data(project, home):
    path = make_zip(home / "study.zip", {"a.csv": "1"})
    add_files(project, [path], DESCRIPTION)
    make_zip(path, {"a.csv": "2"})
    refuse(project, path, "already sealed")
    refuse(project, make_zip(home / "cats.csv.zip", {"x.csv": "1"}), "both a file and a folder")


def test_links_in_a_folder_are_refused(project, home):
    (home / "linked").mkdir()
    (home / "linked" / "a.csv").symlink_to(home / "cats.csv")
    refuse(project, home / "linked", "is a link")


def test_a_folder_that_contains_the_project_is_refused(project, home):
    refuse(project, home / "projects", "contains this project")


def test_an_interrupted_copy_leaves_nothing(project, home, monkeypatch):
    path = make_zip(home / "study.zip", {"a/b.csv": "1", "c.csv": "2"})

    def stop(*arguments):
        raise KeyboardInterrupt

    monkeypatch.setattr(data_workflow, "write_manifest", stop)
    with pytest.raises(KeyboardInterrupt):
        add_files(project, [path], DESCRIPTION)
    assert raw(project) == {} and not (project.raw / "study").exists()


def test_a_zip_larger_than_the_disk_is_refused_before_copying(project, home, monkeypatch):
    path = make_zip(home / "big.zip", {"zeros.csv": "0" * 5_000_000})
    usage = type("Usage", (), {"free": 1_000_000})
    monkeypatch.setattr("exclosure.workflows.incoming.shutil.disk_usage", lambda path: usage)
    refuse(project, path, "disk has less")


def test_a_whole_folder_can_be_removed(project, home):
    files = {"a.csv": "1", "deep/b.csv": "2"}
    add_files(project, [make_zip(home / "study.zip", files)], DESCRIPTION)
    (home / "study-two").mkdir()
    (home / "study-two" / "c.csv").write_text("3")
    add_files(project, [home / "study-two"], DESCRIPTION)
    destination, count, _ = remove_data(project, "study/")
    assert count == 2 and (destination / "deep" / "b.csv").read_text() == "2"
    assert raw(project) == {"study-two/c.csv": "3"} and not (project.raw / "study").exists()
    assert failures(check_project(project)) == []


@pytest.mark.parametrize("name", ["", "/", "data/raw", "stu", "../raw"])
def test_a_vague_name_removes_nothing(project, name):
    with pytest.raises(ExclosureError):
        remove_data(project, name)
    assert (project.raw / "cats.csv").exists()


def test_the_commands_summarize_folders(project, home):
    path = make_zip(home / "study.zip", {f"{number}.csv": "1" for number in range(100)})

    def run(*arguments):
        command = [sys.executable, "-m", "exclosure.cli", "data", *arguments]
        result = subprocess.run(
            command, cwd=project.root, capture_output=True, text=True, stdin=subprocess.DEVNULL
        )
        assert result.returncode == 0, result.stderr
        return result.stdout

    added = run("add", str(path), "--source", "s", "--received", "2026-01-01", "--license", "CC0")
    assert "study/  100 files, 100 bytes" in added and "Sealed 100 file(s)" in added
    listed = run("list")
    assert "study/  100 files" in listed and "from study.zip" in listed and len(listed.splitlines()) == 6
    assert "study/99.csv" in run("list", "--all")


def test_a_zip_is_opened_and_hashed_once_not_once_per_file(project, home, monkeypatch):
    path = make_zip(home / "study.zip", {f"{number}.csv": "1" for number in range(100)})
    hashed, opened = [], []
    archive_type = zipfile.ZipFile

    def count_hash(file):
        hashed.append(file)
        return hash_file(file)

    def count_open(file, *arguments):
        opened.append(file)
        return archive_type(file, *arguments)

    monkeypatch.setattr(data_workflow, "hash_file", count_hash)
    monkeypatch.setattr("exclosure.workflows.incoming.zipfile.ZipFile", count_open)
    add_files(project, [path], DESCRIPTION)
    assert hashed.count(path) == 1
    assert len(opened) == 2  # Once to look at the names, and once to unzip.
