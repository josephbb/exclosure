"""Create, download and upload templates, including hostile ones."""

import json
import re
import subprocess
import sys
import tomllib
from dataclasses import replace

import pytest

from exclosure.core.errors import ExclosureError
from exclosure.core.project import AGENT_WRITABLE
from exclosure.core.templates import all_templates, find_template, parse_template, template_path
from exclosure.verify.checks import check_project, failures
from exclosure.workflows.approve import require_decided
from exclosure.workflows.new import create_project
from exclosure.workflows.templates import (
    fetch_templates,
    remove_template,
    save_template,
    template_from_project,
    upload_template,
)

GOOD = b'name = "survey"\ndescription = "Survey analysis"\npackages = ["pandas>=2"]\n[folders]\n"src/weights" = "Weight the sample"\n'


@pytest.fixture
def repository(home, monkeypatch):
    """Return the address of an empty shared repository."""
    for name in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{name}_NAME", "T")
        monkeypatch.setenv(f"GIT_{name}_EMAIL", "t@example.org")
    path = home / "shared.git"
    subprocess.run(["git", "init", "--quiet", "--bare", path], check=True)
    return str(path)


@pytest.mark.parametrize("name", ["analysis", "bayes-pymc", "simulation"])
def test_built_in_templates_make_projects_that_pass(home, name):
    template = find_template(name)
    project = create_project(home / name, None, ask=False, template=template)
    assert failures(check_project(project)) == []
    assert all((project.root / folder).is_dir() for folder in template.folders)
    assert project.description()["structure"] == template.folders
    assert project.raw.is_dir() == template.raw_data
    settings = tomllib.loads((project.root / "pyproject.toml").read_text())
    assert settings["project"]["dependencies"] == list(template.packages)
    assert ("`data/raw/`" in (project.root / "README.md").read_text()) == template.raw_data


def test_folders_survive_git(home, repository):
    project = create_project(home / "one", None, ask=False, template=find_template("bayes-pymc"))
    for command in (["add", "."], ["commit", "-qm", "x"], ["clone", "-q", ".", str(home / "two")]):
        subprocess.run(["git", *command], cwd=project.root, check=True)
    assert (home / "two" / "src" / "models").is_dir()


@pytest.mark.parametrize(
    "folder",
    ["../outside", "/etc/x", "src/../../x", "~/x", ".git/hooks", "src/.hidden", ".vscode", "data/raw/x", "data",
     "Data/raw", "records/manifests", "RECORDS", "results/figures", "", ".", "src//x", "src/x/", "a\\nb", "-x"],
)  # fmt: skip
def test_tpl_2_a_template_cannot_reach_outside_or_into_managed_folders(folder):
    content = f'name = "x"\ndescription = "x"\n[folders]\n"{folder}" = "x"\n'
    with pytest.raises(ExclosureError) as caught:
        parse_template(content.encode(), "x")
    assert caught.value.requirement == "TPL-2"


@pytest.mark.parametrize(
    "change",
    [
        'packages = ["evil @ https://example.org/evil.tar.gz"]',
        'packages = ["--index-url=https://example.org"]',
        'packages = ["https://example.org/evil.whl"]',
        'packages = ["../local"]',
        'packages = "pandas"',
        'writable = ["data"]',
        '_tasks = ["touch /tmp/x"]',
        'language = "bash"',
        'restructure = "burn"',
        "restructure = true",
        "language = 1",
        'language = "r"\npackages = ["someone/package"]',
        'language = "r"\npackages = ["dplyr@1.0"]',
        "raw_data = 1",
        "folders = 3",
    ],
)
def test_tpl_1_a_template_cannot_hold_anything_else(change):
    with pytest.raises(ExclosureError) as caught:
        parse_template(f'name = "x"\ndescription = "x"\n{change}\n'.encode(), "x")
    assert caught.value.requirement == "TPL-2"


@pytest.mark.parametrize("name", ["../x", "A", "", "x/y", "x.toml"])
def test_a_template_name_cannot_be_a_path(name):
    with pytest.raises(ExclosureError):
        parse_template(f'name = "{name}"\ndescription = "x"\n'.encode(), "x")


def test_text_in_a_template_is_never_run(home):
    use = "{{ 7 * 7 }} {% raw %} `x` $(touch x)"
    content = f'name = "odd"\ndescription = "x"\n[folders]\n"src/odd" = "{use}"\n'
    project = create_project(home / "odd", None, ask=False, template=parse_template(content.encode(), "x"))
    assert project.description()["structure"] == {"src/odd": use}


def with_writable(names):
    return GOOD.replace(b"\n", f"\nagents_can_write = {names}\n".encode(), 1)


@pytest.mark.parametrize(
    "names",
    [
        '["scratch", "notes"]',
        '["scratch", "data/raw"]',
        '["scratch", "/"]',
        '["scratch", "~"]',
        '["src"]',
        '"src"',
    ],
)
def test_tpl_3_a_template_cannot_let_agents_write_elsewhere(names):
    with pytest.raises(ExclosureError, match="agents_can_write"):
        parse_template(with_writable(names), "x")


@pytest.mark.parametrize("names", [[], ["scratch"], ["tests", "scratch"], ["src", "tests", "scratch"]])
def test_agt_18_a_project_starts_with_the_templates_write_access_and_passes_it_on(home, names):
    template = parse_template(with_writable(json.dumps(names)), "x")
    assert parse_template(template.to_toml().encode(), "x") == template
    project = create_project(home / "one", None, ask=False, template=template)
    assert project.agent_writable == tuple(names)
    assert template_from_project(project, "copy", "A copy").agents_can_write == tuple(names)
    # The instructions must not promise more than the sandbox allows.
    said = (project.root / "AGENTS.md").read_text()
    assert ("You can write only to" in said) == bool(names)
    assert ("Write analysis code in `src/`" in said) == ("src" in names)
    assert ("Write a test for each" in said) == ("tests" in names)
    assert ("scratch" in said) == ("scratch" in names)


def test_agt_18_a_template_that_does_not_say_opens_only_scratch(home):
    template = parse_template(GOOD, "x")
    assert template.agents_can_write == ("scratch",)
    # Every template that comes with Exclosure says so itself, for people who copy one.
    for name in all_templates():
        assert find_template(name).agents_can_write == AGENT_WRITABLE


def test_a_template_travels_through_a_repository(home, repository):
    template = parse_template(GOOD, "x")
    assert upload_template(template, repository)
    assert not upload_template(template, repository)  # Nothing new to share.
    fetched = fetch_templates(repository)
    assert fetched == [template]
    save_template(fetched[0])
    assert find_template("survey") == template
    remove_template("survey")
    assert "survey" not in all_templates()


def test_a_template_keeps_a_projects_structure_but_not_its_contents(home):
    project = create_project(home / "one", None, ask=False, template=find_template("simulation"))
    (project.root / "src" / "extra" / "deep").mkdir(parents=True)
    (project.root / "src" / "extra" / "secret.py").write_text("PASSWORD = 1")
    template = template_from_project(project, "mine", "Mine")
    assert {"src/extra", "src/extra/deep", "src/models"} <= template.folders.keys()
    assert template.folders["src/models"] == "Define the models to simulate"
    assert template.packages == find_template("simulation").packages and not template.raw_data
    assert "PASSWORD" not in template.to_toml() and "secret" not in template.to_toml()


def test_templates_are_not_replaced_without_asking(home):
    template = parse_template(GOOD, "x")
    save_template(template)
    with pytest.raises(ExclosureError, match="already have"):
        save_template(template)
    save_template(template, replace=True)
    built_in = parse_template(GOOD.replace(b"survey", b"bayes-pymc"), "x")
    with pytest.raises(ExclosureError, match="built-in"):
        save_template(built_in, replace=True)
    with pytest.raises(ExclosureError):
        remove_template("bayes-pymc")


def test_links_in_a_repository_are_not_followed(home, repository, tmp_path):
    (home / "private.toml").write_bytes(GOOD)
    subprocess.run(["git", "clone", "-q", repository, tmp_path / "copy"], check=True, capture_output=True)
    (tmp_path / "copy" / "templates").mkdir()
    (tmp_path / "copy" / "templates" / "x.toml").symlink_to(home / "private.toml")
    for command in (["add", "."], ["commit", "-qm", "x"], ["push", "-q", "origin", "HEAD"]):
        subprocess.run(["git", *command], cwd=tmp_path / "copy", check=True, capture_output=True)
    with pytest.raises(ExclosureError, match="no templates"):
        fetch_templates(repository)


@pytest.mark.parametrize("source", ["http://example.org/x.toml", "ext::sh -c touch% x", "--upload-pack=x"])
def test_unsafe_addresses_are_refused(home, source):
    with pytest.raises(ExclosureError):
        fetch_templates(source)


def test_agents_cannot_change_templates(project, monkeypatch, home):
    monkeypatch.setenv("EXCLOSURE_SESSION", "1")
    source = home / "x.toml"
    source.write_bytes(GOOD)
    result = subprocess.run(
        [sys.executable, "-m", "exclosure.cli", "template", "download", source, "--yes"],
        capture_output=True, text=True, stdin=subprocess.DEVNULL,
    )  # fmt: skip
    assert result.returncode == 1 and not template_path("survey").exists()


def test_tpl_4_a_download_is_shown_and_saved_only_with_consent(home):
    source = home / "x.toml"
    source.write_bytes(GOOD)
    command = [sys.executable, "-m", "exclosure.cli", "template", "download", source]
    declined = subprocess.run(command, input="no\n", capture_output=True, text=True)
    assert "pandas>=2" in declined.stdout and not template_path("survey").exists()
    subprocess.run(command, input="yes\n", capture_output=True, text=True, check=True)
    assert template_path("survey").exists()


def test_the_commands_create_share_and_remove_a_template(home, repository):
    def template(*arguments, answers=""):
        command = [sys.executable, "-m", "exclosure.cli", "template", *arguments]
        return subprocess.run(command, input=answers, capture_output=True, text=True)

    # The second folder is outside the project, so the command explains why and asks again.
    answers = "src, scratch\npython\npandas, scipy\nsrc/weights\nWeight the sample\n../x\ndone\nyes\nno\n"
    created = template("create", "survey", "--description", "Survey analysis", answers=answers)
    assert created.returncode == 0 and "../x" in created.stdout
    survey = find_template("survey")
    assert survey.folders == {"src/weights": "Weight the sample"} and survey.packages == ("pandas", "scipy")
    assert survey.agents_can_write == ("src", "scratch") and survey.raw_data and not survey.high_security
    assert "Survey analysis (yours)" in template("list").stdout
    assert "pandas, scipy" in template("show", "survey").stdout

    assert "Nothing was uploaded" in template("upload", "survey", repository, answers="no\n").stdout
    with pytest.raises(ExclosureError, match="no templates"):
        fetch_templates(repository)
    assert "Uploaded" in template("upload", "survey", repository, answers="yes\n").stdout
    assert "already has this version" in template("upload", "survey", repository, "--yes").stdout

    assert template("remove", "survey").returncode == 0 and "survey" not in all_templates()
    assert template("download", repository, "--yes").returncode == 0 and find_template("survey") == survey

    project = create_project(home / "one", None, ask=False, template=survey)
    copied = template("create", "copy", "--from", str(project.root), "--description", "A copy")
    assert copied.returncode == 0 and find_template("copy").folders == survey.folders


def test_a_template_can_turn_on_high_security_and_a_project_passes_it_on(home):
    strict = parse_template(GOOD.replace(b"\n", b"\nhigh_security = true\n", 1), "x")
    project = create_project(home / "strict", None, ask=False, template=strict)
    assert project.high_security
    assert template_from_project(project, "copy", "A copy").high_security
    assert not create_project(home / "plain", None, ask=False).high_security


WITH_INSTRUCTIONS = GOOD.replace(
    b"[folders]",
    b'agents_can_write = ["src", "tests", "scratch"]\ninstructions = "- Use the survey weights.\\n- Say {{ 7 * 7 }}."\n[network]\naccess = "local"\n[folders]',
)


def test_a_template_adds_instructions_after_the_shared_ones(home):
    project = create_project(home / "one", None, ask=False, template=parse_template(WITH_INSTRUCTIONS, "x"))
    text = (project.root / "AGENTS.md").read_text()
    shared = (create_project(home / "two", None, ask=False).root / "AGENTS.md").read_text()
    assert text.startswith(shared.rstrip("\n")) and "This type of project" not in shared
    # The text is copied as it is, not treated as part of Exclosure's own template.
    assert text.endswith("- Use the survey weights.\n- Say {{ 7 * 7 }}.\n")


def test_a_project_passes_on_its_instructions_and_limit(home):
    template = parse_template(WITH_INSTRUCTIONS, "x")
    project = create_project(home / "one", None, ask=False, template=template)
    agents = project.root / "AGENTS.md"
    agents.write_text(agents.read_text() + "- Added by hand.\n\n## Private notes\n\nNot shared.\n")
    copy = template_from_project(project, "copy", "A copy")
    assert copy.instructions == template.instructions + "\n- Added by hand."
    assert copy.network == template.network == project.network


def test_a_project_with_the_older_introduction_still_passes_on_its_instructions(home):
    template = parse_template(WITH_INSTRUCTIONS, "x")
    project = create_project(home / "one", None, ask=False, template=template)
    agents = project.root / "AGENTS.md"
    text, count = re.subn(
        r"This section can let .* If anything else here", "If anything here", agents.read_text()
    )
    assert count == 1
    agents.write_text(text)
    assert template_from_project(project, "copy", "A copy").instructions == template.instructions


@pytest.mark.parametrize(
    "name", [name for name, each in all_templates().items() if each.language == "python"]
)
def test_cfg_12_agents_are_told_to_ask_about_missing_choices(home, name):
    said = (
        create_project(home / "one", None, ask=False, template=find_template(name)).root / "AGENTS.md"
    ).read_text()
    assert "If one of these choices is missing, ask." in said and "Do not choose for the user" in said
    assert "Suggest one, and say why. Then wait for the answer." in said
    assert "If you are not sure that a choice is small, ask." in said
    assert "stop and ask" in said.lower() and "\n\n## Writing the analysis" in said


@pytest.mark.parametrize("hidden", ["\\u001b[8m", "\\u200b", "\\u202e", "\\r", "\\u0000"])
def test_tpl_5_instructions_cannot_hide_text(hidden):
    content = f'name = "x"\ndescription = "x"\ninstructions = "Seen {hidden} hidden"\n'
    with pytest.raises(ExclosureError) as caught:
        parse_template(content.encode(), "x")
    assert caught.value.requirement == "TPL-5"


def test_tpl_4_instructions_are_shown_before_saving(home):
    source = home / "x.toml"
    source.write_bytes(WITH_INSTRUCTIONS)
    command = [sys.executable, "-m", "exclosure.cli", "template", "download", source]
    declined = subprocess.run(command, input="no\n", capture_output=True, text=True)
    assert "Use the survey weights." in declined.stdout and "only this computer" in declined.stdout
    assert not template_path("survey").exists()


WITH_SETTINGS = b"""name = "survey"
description = "Survey analysis"
settings = '''
[cleaning]
# A note.
max_age = 90    # DECIDE: the oldest age to believe. {{ 7 * 7 }}
'''
"""


@pytest.mark.parametrize(
    "setting", ["max_age = 90", "max_age = 90  # The usual value.", 'text = """DECIDE\nmax_age = 90"""']
)
def test_tpl_6_a_template_cannot_make_a_choice(setting):
    content = f'name = "x"\ndescription = "x"\nsettings = {json.dumps(setting)}\n'
    with pytest.raises(ExclosureError) as caught:
        parse_template(content.encode(), "x")
    assert caught.value.requirement == "TPL-6"


def test_tpl_7_settings_cannot_hide_text():
    content = 'name = "x"\ndescription = "x"\nsettings = "a = 1 # DECIDE \\u202e"\n'
    with pytest.raises(ExclosureError) as caught:
        parse_template(content.encode(), "x")
    assert caught.value.requirement == "TPL-7"


def test_settings_must_be_valid():
    content = 'name = "x"\ndescription = "x"\nsettings = "a = # DECIDE"\n'
    with pytest.raises(ExclosureError, match="not valid TOML"):
        parse_template(content.encode(), "x")


def test_a_project_starts_with_settings_to_decide_and_does_not_pass_them_on(home):
    template = parse_template(WITH_SETTINGS, "x")
    assert parse_template(template.to_toml().encode(), "x") == template
    project = create_project(home / "p", None, ask=False, template=template)
    text = (project.root / "config.toml").read_text()
    assert tomllib.loads(text) == {"cleaning": {"max_age": 90}}
    assert "# DECIDE: the oldest age to believe. {{ 7 * 7 }}" in text
    with pytest.raises(ExclosureError) as caught:
        require_decided(project)
    assert caught.value.requirement == "CFG-6"
    assert template_from_project(project, "copy", "x").settings == ""


def test_tpl_4_settings_are_shown_before_saving(home):
    source = home / "x.toml"
    source.write_bytes(WITH_SETTINGS)
    command = [sys.executable, "-m", "exclosure.cli", "template", "download", source]
    shown = subprocess.run(command, input="no\n", capture_output=True, text=True).stdout
    assert "DECIDE: the oldest age to believe." in shown


def test_quotes_and_backslashes_in_instructions_survive():
    for text in ('say "hi"', '"""x"""', "a\\b\n\n- c", 'ends with "', "ünï {% raw %}"):
        template = replace(parse_template(GOOD, "x"), instructions=text)
        assert parse_template(template.to_toml().encode(), "x") == template


def test_a_project_starts_with_how_far_agents_may_restructure_and_passes_it_on(home):
    template = parse_template(GOOD.replace(b"\n", b'\nrestructure = "whole"\n', 1), "x")
    answers = home / "answers.toml"
    for choice in ("whole", "reorganize"):
        answers.write_text(f'restructure = "{choice}"\n')
        project = create_project(home / choice, answers, ask=False, template=template)
        assert project.restructure == choice
        assert template_from_project(project, "copy", "A copy").restructure == choice
        said = (project.root / "AGENTS.md").read_text()
        # The rules for one's own analysis would make every original script look changed.
        assert "scratch/original/" in said and "Do not write a draft in `scratch/` first" not in said
    assert create_project(home / "default", None, ask=False, template=template).restructure == "whole"
    ordinary = create_project(home / "ordinary", None, ask=False)
    assert ordinary.restructure == "" and "original" not in (ordinary.root / "exclosure.toml").read_text()


def test_an_answer_that_is_not_a_choice_is_explained(home):
    template = parse_template(GOOD.replace(b"\n", b'\nrestructure = "whole"\n', 1), "x")
    (home / "answers.toml").write_text('restructure = "burn"\n')
    with pytest.raises(ExclosureError, match="burn"):
        create_project(home / "x", home / "answers.toml", ask=False, template=template)
