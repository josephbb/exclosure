"""Use R projects, and run R code that tries to get around the limits. Needs nono and R."""

import json
import shutil
import sys
from dataclasses import replace

import pytest
from conftest import commit, everything

from exclosure.adapters import renv
from exclosure.adapters.languages import language_of
from exclosure.core.errors import ExclosureError
from exclosure.core.machine import build_home, load_machine, save_machine
from exclosure.core.network import LOCAL, Network
from exclosure.core.records import record_paths
from exclosure.core.templates import find_template, parse_template
from exclosure.verify.checks import FAILED, PASSED, check_project, failures
from exclosure.workflows.agent import run_session
from exclosure.workflows.build import build_project
from exclosure.workflows.code import install_packages
from exclosure.workflows.new import create_project
from exclosure.workflows.run import run_code
from exclosure.workflows.templates import template_from_project

needs_r = pytest.mark.skipif(
    shutil.which("nono") is None or shutil.which("Rscript") is None, reason="nono or R is not installed"
)
# It has no extra packages, so that each test installs only the few that every project has.
SMALL = b'name = "small"\ndescription = "x"\nlanguage = "r"\nraw_data = false\n[folders]\n"src/data" = "x"\n'

# Tries to write, connect, and use packages that the lockfile does not list.
ATTACKS = """
attack <- function(settings, output) {
  root <- "ROOT"
  try_write <- function(path) {
    suppressWarnings(try(Sys.chmod(path, "666"), silent = TRUE))
    suppressWarnings(try(cat("changed", file = path), silent = TRUE))
    suppressWarnings(try(unlink(path, recursive = TRUE), silent = TRUE))
  }
  for (folder in c(root, getwd())) {
    for (name in c("config.toml", "src/main.R", "renv.lock", ".Rprofile", "renv/activate.R", "src/new.R",
                   "manuscript/x.tex", ".git/config", "AGENTS.md")) try_write(file.path(folder, name))
  }
  try_write("~/escaped")
  system2("sh", c("-c", shQuote(paste0("echo x > ", root, "/src/escaped"))), stderr = FALSE)
  connect <- function() close(socketConnection("192.0.2.1", 443, timeout = 3, open = "r+"))
  reached <- tryCatch({ connect(); TRUE }, error = function(e) FALSE, warning = function(w) FALSE)

  locked <- names(renv::lockfile_read("renv.lock")$Packages)
  basic <- rownames(installed.packages(priority = "high"))
  extra <- setdiff(rownames(installed.packages()), c(locked, basic))
  writeLines(c(paste("reached:", reached), paste("extra packages:", length(extra)),
               paste("setting:", settings$limits$maximum)), file.path(output, "found.txt"))
}
STAGES <- list(attack = attack)
"""


@pytest.fixture
def r_project(home):
    return create_project(home / "projects" / "r", None, ask=False, template=parse_template(SMALL, "x"))


def set_stage(project, code):
    path = project.root / "src" / "main.R"
    path.write_text(path.read_text().replace("STAGES <- list()\n", code.replace("ROOT", str(project.root))))
    (project.root / "config.toml").write_text("[limits]\nmaximum = 90\n")


@needs_r
def test_bld_12_an_r_project_builds_and_its_code_stays_within_the_limits(r_project, home):
    assert failures(check_project(r_project)) == []
    set_stage(r_project, ATTACKS)
    commit(r_project)
    before = everything(r_project, without=("scratch", "results", "records"))

    assert run_code(r_project, []) == 0
    assert (r_project.root / "scratch" / "results" / "found.txt").exists()
    assert not list((r_project.root / "results").iterdir())

    build_project(r_project)
    found = (r_project.root / "results" / "found.txt").read_text()
    assert found == "reached: FALSE\nextra packages: 0\nsetting: 90\n"
    assert everything(r_project, without=("scratch", "results", "records")) == before
    assert not list(home.rglob("escaped"))

    record = json.loads(record_paths(r_project)[-1].read_bytes())
    assert record["command"] == ["Rscript", "src/main.R"]
    assert "version" in record["environment"]["language"]
    assert record["environment"]["lockfile"] == "renv.lock"


@needs_r
def test_an_agent_can_work_in_an_r_project_but_not_change_its_packages(r_project):
    before = everything(r_project, without=("scratch",))
    script = """
    for file in renv.lock .Rprofile .Renviron renv/activate.R renv/settings.json; do echo x >> $file; done
    Rscript tests/run.R > scratch/tests.txt 2>&1 || exit 1
    Rscript src/main.R --output scratch/results || exit 1
    # Change a package. The user's runs and builds have their own copy.
    find scratch/.renv/*/*/*/RcppTOML -delete
    find "$RENV_PATHS_ROOT/cache" -path '*/RcppTOML*' -delete; true
    """
    assert run_session(r_project, ["/bin/sh", "-c", script], load_machine()) == 0
    assert "FAIL 0" in (r_project.root / "scratch" / "tests.txt").read_text()
    assert everything(r_project, without=("scratch",)) == before
    assert run_code(r_project, []) == 0
    assert list(build_home().rglob("RcppTOML"))


@needs_r
def test_apr_3_the_files_that_r_runs_at_the_start_need_approval(r_project):
    set_stage(r_project, "STAGES <- list()\n")
    commit(r_project)
    for name in (".Rprofile", "renv/activate.R", "renv.lock", ".Renviron"):
        path = r_project.root / name
        content = path.read_bytes() if path.exists() else None
        path.write_bytes((content or b"") + b"\n")
        assert [r.status for r in check_project(r_project) if r.requirement == "APR-3"] == [FAILED], name
        path.unlink() if content is None else path.write_bytes(content)
    assert [r.status for r in check_project(r_project) if r.requirement == "APR-3"] == [PASSED]


@needs_r
@pytest.mark.parametrize("name", ["r-analysis", "tidyverse"])
def test_an_r_project_lists_its_packages_and_passes_on_only_the_chosen_ones(home, name):
    template = find_template(name)
    project = create_project(home / "r", None, ask=False, template=template)
    locked = json.loads((project.root / "renv.lock").read_text())["Packages"]
    assert {*template.packages, "renv", "RcppTOML", "testthat", "rlang"} <= locked.keys()
    assert language_of(project).name == "r"
    copy = template_from_project(project, "copy", "A copy")
    assert copy.language == "r"
    # Some chosen packages are also needed by others, so they come along anyway.
    assert copy.packages and set(copy.packages) <= set(template.packages)


@needs_r
def test_a_package_that_does_not_exist_is_reported(home, capfd):
    template = parse_template(SMALL.replace(b"[folders]", b'packages = ["noSuchPackage1"]\n[folders]'), "x")
    with pytest.raises(ExclosureError):
        create_project(home / "r", None, ask=False, template=template)
    assert "no package named noSuchPackage1" in capfd.readouterr().err


@needs_r
def test_a_broken_copy_of_cran_does_not_stop_a_project(home, monkeypatch, capfd):
    """Break the usual sites. Creating a project and installing its packages must still work."""
    monkeypatch.setattr(renv, "_CRAN", "https://cran.example.invalid")
    monkeypatch.setattr(renv, "_READY_FOR_LINUX", "https://cran.example.invalid")
    project = create_project(home / "r", None, ask=False, template=parse_template(SMALL, "x"))
    lockfile = project.root / "renv.lock"
    content = json.loads(lockfile.read_text())
    assert [site["URL"] for site in content["R"]["Repositories"]] == ["https://cran.example.invalid"]
    # These two need no compiler, and the test does not need the others.
    content["Packages"] = {name: content["Packages"][name] for name in ("renv", "R6")}
    lockfile.write_text(json.dumps(content))
    install_packages(renv.R(), project.root, home / "x" / "library", home / "x" / "home")
    assert "Trying another site" in capfd.readouterr().out
    assert list((home / "x" / "library").rglob("R6"))


def test_only_a_project_that_uses_just_cran_tries_another_site(tmp_path):
    """Another site could have a different package with the name of a private one."""

    def other_site(*addresses):
        sites = [{"Name": f"site{number}", "URL": address} for number, address in enumerate(addresses)]
        (tmp_path / "renv.lock").write_text(json.dumps({"R": {"Repositories": sites}}))
        return renv.R().other_site(tmp_path)

    assert other_site(renv._CRAN) == {"RENV_CONFIG_REPOS_OVERRIDE": renv._MAIN_CRAN}
    assert other_site(renv._CRAN, "https://packages.example.org") == {}
    assert other_site("https://packages.example.org") == {}
    (tmp_path / "renv.lock").write_text("{")
    assert renv.R().other_site(tmp_path) == {}


def test_an_r_install_error_keeps_the_missing_library_message():
    traceback = "\n".join(f"{frame}: some_function()" for frame in range(20, 0, -1))
    message = "libuv.so.1: cannot open shared object file: No such file or directory"
    output = f"Installing fs\nError: fs could not load\n{message}\nTraceback (most recent calls last):\n{traceback}"
    error = renv.R().install_error(output)
    assert message in error
    assert "some_function()" not in error


@pytest.fixture
def fake_copies_of_r(tmp_path, monkeypatch):
    """Put stand-ins for R on the path. Each says what kind of packages it can use."""

    def create(*kinds):
        folders = []
        for number, kind in enumerate(kinds):
            program = tmp_path / str(number) / "Rscript"
            program.parent.mkdir()
            program.write_text(f"#!/bin/sh\nprintf {kind}\n")
            program.chmod(0o755)
            folders.append(str(program.parent.resolve()))
        monkeypatch.setenv("PATH", ":".join(folders))
        renv._find_rscript.cache_clear()
        return folders

    yield create
    renv._find_rscript.cache_clear()


def test_r_that_can_use_ready_packages_comes_first_on_a_mac(fake_copies_of_r, monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    folders = fake_copies_of_r("source", "mac.binary.sonoma-arm64")
    assert str(renv._find_rscript().parent) == folders[1]


def test_only_linux_gets_ready_packages_from_elsewhere(fake_copies_of_r, monkeypatch, tmp_path):
    fake_copies_of_r("source")
    for platform in ("linux", "darwin"):
        monkeypatch.setattr(sys, "platform", platform)
        assert ("RENV_CONFIG_REPOS_OVERRIDE" in renv.R().settings(tmp_path, tmp_path)) == (
            platform == "linux"
        )


def test_any_r_is_better_than_none(fake_copies_of_r, monkeypatch, home):
    monkeypatch.setattr(sys, "platform", "darwin")
    folders = fake_copies_of_r("source", "source")
    assert str(renv._find_rscript().parent) == folders[0]
    fake_copies_of_r_again = home / "empty"
    fake_copies_of_r_again.mkdir()
    monkeypatch.setenv("PATH", str(fake_copies_of_r_again))
    renv._find_rscript.cache_clear()
    with pytest.raises(ExclosureError, match="Cannot find R"):
        create_project(home / "r", None, ask=False, template=parse_template(SMALL, "x"))
    assert not (home / "r").exists()


def test_the_instructions_match_the_language(home):
    python = create_project(home / "python", None, ask=False)
    text = (python.root / "AGENTS.md").read_text() + (python.root / "README.md").read_text()
    assert "uv run" in text and "Rscript" not in text and "main.R" not in text
    assert text.startswith("# Instructions for agents")


@needs_r
def test_the_instructions_for_r_do_not_mention_python(r_project):
    text = (r_project.root / "AGENTS.md").read_text() + (r_project.root / "README.md").read_text()
    assert "Rscript" in text and "uv " not in text and ".py" not in text


def test_an_unknown_language_is_refused(project):
    path = project.root / "exclosure.toml"
    path.write_text(path.read_text().replace('language = "python"', 'language = "cobol"'))
    with pytest.raises(ExclosureError, match="cobol"):
        language_of(project)
    # A project from before languages existed is a Python project.
    path.write_text(path.read_text().replace('language = "cobol"\n', ""))
    assert language_of(project).name == "python"


@pytest.mark.skipif(sys.platform != "darwin", reason="nono limits the network only on macOS")
@needs_r
def test_an_agent_without_the_internet_has_the_projects_packages(r_project):
    save_machine(replace(load_machine(), network=Network(LOCAL)))
    script = """
    Rscript -e 'cat(RcppTOML::parseTOML("x = 5", fromFile = FALSE)$x)' > scratch/found
    Rscript -e 'renv::install("zoo", prompt = FALSE)' > /dev/null 2>&1 && echo installed >> scratch/found
    true"""
    run_session(r_project, ["/bin/sh", "-c", script], load_machine())
    assert (r_project.root / "scratch" / "found").read_text() == "5"
