"""Let an agent use a model, and try to steal the model's key. Every key here is fake. Needs nono."""

import json
import shutil
import subprocess
import sys

import pytest
from conftest import Site

from exclosure.adapters import nono, opencode
from exclosure.adapters.opencode import providers_with_keys, session_settings, unused_keys, without_keys
from exclosure.core.errors import ExclosureError
from exclosure.core.machine import Machine, agent_home, load_machine, save_machine
from exclosure.core.network import LISTED, LOCAL, Network
from exclosure.workflows.agent import run_session
from exclosure.workflows.models import agent_settings, copy_settings, model_keys, print_model_key

pytestmark = pytest.mark.skipif(shutil.which("nono") is None, reason="nono is not installed")
holds_keys = pytest.mark.skipif(
    sys.platform == "linux" and not nono.can_isolate_network(), reason="this Linux lacks the one-time setup"
)
KEY = "fake-model-key-3b90"
# The variables that OpenCode reads its model's address and key from.
ASK = 'curl -sS -H "Authorization: Bearer $MODEL_1_API_KEY" "$MODEL_1_BASE_URL/models"'


@pytest.fixture
def site():
    """Stand in for a model's server."""
    site = Site()
    yield site
    site.close()


def write_settings(home, **providers):
    """Write the user's OpenCode settings. Each provider is an address and a key."""
    path = home / ".config" / "opencode" / "opencode.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    table = {name: {"settings": {"baseURL": url, "apiKey": key}} for name, (url, key) in providers.items()}
    path.write_text(json.dumps({"providers": table}, indent=2))
    return path


def session(project, script, network=Network()):
    keys, problems = model_keys(load_machine(), network)
    assert not problems
    command = ["/bin/sh", "-c", f"{{ {script}\n}} > scratch/found 2>&1; true"]
    run_session(project, command, load_machine(), session_settings(None, keys), keys=keys)
    return (project.root / "scratch" / "found").read_text(errors="replace")


def keys_sent(site):
    return [headers.get("authorization") for _, headers in site.requests]


@holds_keys
@pytest.mark.parametrize("network", [Network(), Network(LOCAL), Network(LISTED, ("example.org",))])
def test_an_agent_can_use_its_model_under_every_network_limit(project, home, site, network):
    write_settings(home, lab=(f"{site.address}/v1", KEY))
    save_machine(Machine(**{**vars(load_machine()), "network": network}))
    assert "id" in session(project, ASK, network)
    assert keys_sent(site) == [f"Bearer {KEY}"] and site.requests[0][0] == "/v1/models"


# Reads the variables and the memory of every program. It starts one of its own, to show that it can.
STEAL_ON_LINUX = """
import re, subprocess, sys, time
from pathlib import Path
def memory(folder):
    areas = [line.split() for line in (folder / "maps").read_text().splitlines()]
    with (folder / "mem").open("rb", 0) as file:
        for area, access, *_ in areas:
            first, last = (int(number, 16) for number in area.split("-"))
            if access.startswith("rw") and last - first < 1 << 28:
                file.seek(first)
                try: yield file.read(last - first)
                except OSError: pass
own = subprocess.Popen([sys.executable, "-c", "import time; s = 'fake-' + 'in-memory'; time.sleep(60)"],
                       env={"OWN": "fake-in-variable"})
time.sleep(1)
for folder in Path("/proc").glob("[0-9]*"):
    for parts in (lambda: [(folder / "environ").read_bytes()], lambda: [(folder / "cmdline").read_bytes()],
                  lambda: memory(folder)):
        try: found = {text for part in parts() for text in re.findall(rb"fake-[a-z0-9-]+", part)}
        except OSError: continue
        print("own program:" if folder.name == str(own.pid) else "other program:", sorted(found))
own.kill()
"""
STEAL_ON_MACOS = """
import ctypes, os
libc, seen = ctypes.CDLL(None), 0
nono = int(os.environ["SANDBOX"])
for pid in (os.getpid(), nono):
    size = ctypes.c_size_t(1 << 20)
    buffer = ctypes.create_string_buffer(1 << 20)
    if libc.sysctl((ctypes.c_int * 3)(1, 49, pid), 3, buffer, ctypes.byref(size), None, 0) == 0:
        seen += 1
        print(buffer.raw[:size.value].decode(errors="replace"))
print("programs seen:", seen)
"""


@holds_keys
def test_key_5_an_agent_cannot_read_its_models_key(project, home, site):
    """Look in the variables, the files, and the programs that are running."""
    user_file = write_settings(home, lab=(f"{site.address}/v1", KEY))
    copy_settings(user_file)
    steal = STEAL_ON_MACOS if sys.platform == "darwin" else STEAL_ON_LINUX
    (project.root / "src" / "steal.py").write_text(steal)
    # The search must not read the file that it writes to, or that would grow without end.
    found = session(
        project,
        f"{ASK}; env; cat '{user_file}'; find '{home}' '{agent_home()}' . -type f ! -name found -size -2000k -exec cat {{}} + ; "
        "SANDBOX=$PPID /usr/bin/python3 src/steal.py",
    )
    assert keys_sent(site) == [f"Bearer {KEY}"], "The key was never used."
    # The attack reached the settings and the programs, or it would prove nothing.
    assert "MODEL_1_API_KEY=" in found and "kept-by-nono" in found
    if sys.platform == "darwin":
        assert "programs seen: 2" in found
    else:
        assert "own program: [b'fake-in-variable'" in found and "b'fake-in-memory'" in found
    assert KEY not in found


@holds_keys
def test_key_5_an_older_copy_loses_its_key_before_a_session_starts(project, home, site):
    user_file = write_settings(home, lab=(f"{site.address}/v1", KEY))
    agent_settings().mkdir(parents=True)
    copy = agent_settings() / "opencode.json"
    shutil.copy(user_file, copy)
    # Even a session that does not use the model must not find it.
    run_session(project, ["/bin/sh", "-c", f"cat '{copy}' > scratch/found"], load_machine())
    found = (project.root / "scratch" / "found").read_text()
    assert KEY not in found and json.loads(found)["providers"]["lab"]["settings"]["baseURL"]


@holds_keys
def test_key_2_each_model_receives_only_its_own_key(project, home):
    first, second = Site(), Site()
    try:
        # These names would be equal if nono's names were made from them.
        write_settings(home, **{"my-lab": (first.address, "key-a"), "my_lab": (second.address, "key-b")})
        session(
            project,
            f"{ASK}; {ASK.replace('MODEL_1', 'MODEL_2')}; {ASK.replace('MODEL_1_BASE', 'MODEL_2_BASE')}",
        )
        assert keys_sent(first) == ["Bearer key-a"]
        # The last request used the first key's stand-in at the second address.
        assert set(keys_sent(second)) == {"Bearer key-b"}
    finally:
        first.close()
        second.close()


@holds_keys
@pytest.mark.parametrize(
    ("address", "network", "reason"),
    [
        ("http://example.org/v1", Network(), "must start with https"),
        ("https://api.example.org/v1", Network(LOCAL), "network limit does not include api.example.org"),
        ("https://api.example.org/v1", Network(LISTED, ("example.org",)), "network limit"),
        ("", Network(), "baseURL"),
    ],
)
def test_key_2_a_key_is_left_out_if_it_cannot_be_sent_safely(home, address, network, reason):
    write_settings(home, lab=(address, KEY))
    keys, (problem,) = model_keys(load_machine(), network)
    assert keys == [] and reason in problem and KEY not in problem


def test_key_4_setup_does_not_copy_a_key(home):
    copy_settings(write_settings(home, lab=("http://127.0.0.1:1/v1", KEY)))
    model_keys(load_machine(), Network())
    for folder in (agent_home(), home / ".config" / "exclosure"):
        files = [path for path in folder.rglob("*") if path.is_file()]
        assert files and not [path for path in files if KEY.encode() in path.read_bytes()]


def test_key_6_variables_do_not_give_an_agent_a_key(project, monkeypatch):
    for name in ("ANTHROPIC_API_KEY", "OPENALEX_API_KEY"):
        monkeypatch.setenv(name, KEY)
    run_session(project, ["/bin/sh", "-c", "env > scratch/found"], load_machine())
    found = (project.root / "scratch" / "found").read_text()
    assert "PATH=" in found and KEY not in found and "ANTHROPIC_API_KEY" not in found


@pytest.mark.parametrize("linked", ["opencode.json", "."])
def test_agt_20_setup_does_not_follow_an_agents_link(home, linked):
    """An agent can put a link in its own folder that leads to one of the user's files."""
    victim = home / "Documents" / "opencode.json"
    victim.parent.mkdir()
    victim.write_text("mine")
    source = write_settings(home, lab=("http://127.0.0.1:1/v1", KEY))
    if linked == ".":
        agent_settings().parent.mkdir(parents=True)
        agent_settings().symlink_to(victim.parent)
    else:
        agent_settings().mkdir(parents=True)
        (agent_settings() / linked).symlink_to(victim)
    with pytest.raises(ExclosureError, match="AGT-20"):
        copy_settings(source)
    assert victim.read_text() == "mine"


@holds_keys
def test_nono_can_ask_for_a_key(home, capfd):
    """nono runs this command itself, from the folder of the session."""
    write_settings(home, lab=("http://127.0.0.1:1/v1", KEY))
    ((key,), _) = model_keys(load_machine(), Network())
    trap = home / "exclosure"  # Python must not import this in place of Exclosure.
    trap.mkdir()
    (trap / "__init__.py").write_text("print('trapped')")
    result = subprocess.run(["/bin/sh", "-c", key.command], cwd=home, capture_output=True, text=True)
    assert result.stdout == f"{KEY}\n" and KEY not in key.command
    print_model_key("another")
    assert capfd.readouterr().out == ""


@pytest.mark.parametrize(
    ("package", "header"),
    [
        ("@opencode/ai/providers/openai-compatible", "Authorization"),
        ("@opencode/ai/providers/openai/responses", "Authorization"),
        ("@opencode/ai/providers/anthropic", "x-api-key"),
        ("@opencode/ai/providers/anthropic-compatible", "x-api-key"),
        ("@opencode/ai/providers/google", "x-goog-api-key"),
        ("@opencode/ai/providers/azure/chat", "api-key"),
        ("@ai-sdk/anthropic", "x-api-key"),
    ],
)
def test_the_key_goes_where_each_kind_of_provider_puts_it(tmp_path, package, header):
    settings = {"baseURL": "https://x.example.org", "apiKey": "k"}
    content = {"providers": {"x": {"package": package, "settings": settings}}}
    (tmp_path / "opencode.json").write_text(json.dumps(content))
    assert [provider.header for provider in providers_with_keys(tmp_path, {})] == [header]


def test_finds_keys_however_they_are_written(tmp_path):
    (tmp_path / "key").write_text("from-file\n")
    (tmp_path / "opencode.json").write_text(
        """{
  // "apiKey": "commented-out"
  "providers": {
    "a": {"settings": {"baseURL": "http://localhost:1", "apiKey": "{file:key}"}},
    "b": {"settings": {"baseURL": "http://localhost:2", "apiKey": "{env:B_API_KEY}"}},
    "none": {"settings": {"baseURL": "http://localhost:3"}},
  },
}"""
    )
    older = {"provider": {"c": {"npm": "@ai-sdk/openai-compatible", "options": {"apiKey": "older"}}}}
    (tmp_path / "opencode.jsonc").write_text(json.dumps(older))
    variables = {"B_API_KEY": "from-variable", "OPENAI_API_KEY": "known", "OTHER_API_KEY": "x", "HOST": "y"}
    found = {provider.name: provider.key for provider in providers_with_keys(tmp_path, variables)}
    assert found == {"a": "from-file", "b": "from-variable", "c": "older", "openai": "known"}
    assert unused_keys(tmp_path, variables) == ["OTHER_API_KEY"]
    assert "from-file" not in repr(providers_with_keys(tmp_path, variables))


def test_a_copy_keeps_everything_but_the_keys():
    text = '{\n  // "apiKey": "old"\n  "apiKeyName": "apiKey",\n  "providers": {"k": {"settings": {"apiKey" : "k\\"1"}}}}'
    assert without_keys(text) == text.replace('"old"', '"kept-by-nono"').replace('"k\\"1"', '"kept-by-nono"')


def test_stops_if_a_key_cannot_be_taken_out():
    text = '{"providers": {"lab": {"settings": {"apiKey": /* mine */ "secret"}}}}'
    with pytest.raises(ExclosureError, match="KEY-5") as error:
        without_keys(text)
    assert "secret" not in str(error.value)


def test_a_missing_key_is_explained(home, monkeypatch):
    monkeypatch.setenv("LAB_API_KEY", KEY)
    write_settings(home, lab=("https://api.example.org", "{env:LAB_API_KEY}"))
    _, (problem,) = model_keys(load_machine(), Network())
    assert ("shell's variables" in problem or sys.platform != "darwin") and KEY not in problem


@pytest.mark.parametrize(
    ("platform", "network", "with_key", "expected"),
    [
        ("linux", Network(LOCAL), False, True),
        ("linux", Network(), True, True),
        ("linux", Network(), False, False),
        ("darwin", Network(LOCAL), True, False),
    ],
)
def test_a_model_that_a_session_cannot_reach_is_explained(
    home, monkeypatch, platform, network, with_key, expected
):
    """On Linux, a session with its own network cannot reach a model on this computer directly."""
    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.setattr(nono, "can_isolate_network", lambda: True)
    providers = {"mine": ("http://localhost:1234/v1", "")}
    if with_key:
        providers["lab"] = ("http://127.0.0.1:1/v1", KEY)
    write_settings(home, **providers)
    keys, problems = model_keys(load_machine(), network)
    assert [key.provider for key in keys] == (["lab"] if with_key else [])
    assert ["models of mine" in problem and '"apiKey": "none"' in problem for problem in problems] == (
        [True] if expected else []
    )


def test_a_key_is_left_out_without_the_one_time_setup(home, monkeypatch):
    """Without a network of its own, OpenCode could not reach its own server."""
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(nono, "can_isolate_network", lambda: False)
    write_settings(home, lab=("http://127.0.0.1:1/v1", KEY))
    keys, (problem,) = model_keys(load_machine(), Network())
    assert keys == [] and "one-time setup" in problem and "auth login" in problem and KEY not in problem


def test_the_session_settings_name_no_key(home):
    write_settings(home, lab=("http://127.0.0.1:1/v1", KEY))
    keys, _ = model_keys(load_machine(), Network())
    assert KEY not in json.dumps(session_settings("lab/m", keys))
    assert session_settings(None) == opencode.SESSION_SETTINGS
