"""`loadcap check`: it must not say "ok" about something that does not work, and must not get in the way of real jobs."""
import json
import os
import stat
import subprocess
import sys
import urllib.request

import pytest

from loadcap import agent_hooks, agents, check, cli, service

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from instance import Instance  # noqa: E402

quiet = {"say": lambda *_: None}


@pytest.fixture(autouse=True)
def _env(home, monkeypatch):
    for k in ("CODEX_HOME", "CLAUDE_CONFIG_DIR", "LOADCAP_HOOK") + check.NOT_OURS:
        monkeypatch.delenv(k, raising=False)


@pytest.fixture
def hook_works(monkeypatch):
    monkeypatch.setattr(check, "try_hook", lambda command: ("loadcap run -- x", ""))


def trust(home, text):
    (home / ".codex" / "config.toml").write_text(text)


def codex_hash():
    """What check works out for the installed hook: seen by trying what it accepts."""
    seen = []

    class Config(str):
        def __contains__(self, x):
            seen.append(x)
            return False
    check.codex_trust(agent_hooks.installed("codex"), Config(""))
    return seen[-1]


# ------------------------------------------------------------------------------------------- Codex's trust
REAL = {"group": 0, "index": 0, "matcher": "Bash", "handler": {
    "type": "command", "timeout": 10, "command": "test -f /opt/x/pre_tool_use.py && /usr/bin/python3 /opt/x/pre_tool_use.py codex "
                                                 "2>/dev/null || exit 0 # loadcap:hook:3"}}
REAL_HASH = "sha256:01773c1d732a387d57ad0538b02eaf1c04af35a0b25a1ecbdbc533458e831e65"        # (what Codex CLI 0.180.0 says about this hook: hooks/list)
STATE = '[hooks.state]\n\n[hooks.state."/home/me/.codex/hooks.json:pre_tool_use:0:0"]\n'


@pytest.mark.parametrize("config,what", [
    ("", "untrusted"),
    (STATE + 'trusted_hash = "%s"\n' % REAL_HASH, "trusted"),
    (STATE + 'trusted_hash = "sha256:00"\n', "unsure"),
    (STATE + 'enabled = false\ntrusted_hash = "%s"\n' % REAL_HASH, "off"),
    ('[hooks.state."/x/hooks.json:pre_tool_use:1:0"]\ntrusted_hash = "sha256:00"\n', "untrusted"),       # (another hook)
    ('[features]\nhooks = false # no\n' + STATE + 'trusted_hash = "%s"\n' % REAL_HASH, "off"),
    ('model = "x"\nfeatures.hooks = false\n', "off"),
    ('[features]\nother = false\n[tui]\nhooks = false\n', "untrusted"),
])
def test_codex_trust(config, what):
    assert check.codex_trust(REAL, config) == what


def test_a_hook_beside_ours_and_a_new_setting_do_not_confuse_it(home):
    p = home / ".codex" / "hooks.json"
    p.parent.mkdir()
    p.write_text('{"hooks": {"PreToolUse": [{"hooks": [{"type": "command", "command": "mine"}]}]}}')
    agent_hooks.install("codex", **quiet)
    hook = agent_hooks.installed("codex")
    assert (hook["group"], hook["index"], hook["matcher"]) == (1, 0, "Bash") and agent_hooks.MARKER in hook["handler"]["command"]
    assert agent_hooks.installed("claude") is None


# ------------------------------------------------------------------------------------------- one agent
def test_an_agent_that_is_not_there_or_not_set_up(home):
    assert [check.agent(n) for n in agents.TARGETS] == [None] * 3
    (home / ".codex").mkdir()
    (home / ".gemini").mkdir()
    assert check.agent("codex") == (check.NOTE, "does not know about loadcap yet: loadcap agents install --codex --hooks")
    assert check.agent("gemini")[1].endswith("loadcap agents install --gemini")


def test_codex_is_not_ready_until_its_hook_is_trusted(home, hook_works):
    agents.install(["codex"], **quiet)
    agent_hooks.install("codex", **quiet)
    level, words = check.agent("codex")
    assert level == check.TODO and "Codex skips it until you trust it: start codex" in words
    trust(home, STATE + 'trusted_hash = "%s"' % codex_hash())
    assert check.agent("codex") == (check.OK, "ready: it has the rules, the hook works and is trusted")
    trust(home, STATE + 'trusted_hash = "sha256:00"')
    level, words = check.agent("codex")         # (the hook changed, or Codex works the hash out differently: nobody can tell)
    assert level == check.TODO and "can't confirm that Codex trusts it" in words and "/hooks in Codex" in words
    assert "Codex skips it" not in words


def test_rules_without_the_hook(home):
    agents.install(["claude", "gemini"], **quiet)
    level, words = check.agent("claude")
    assert level == check.OK and "is not installed (loadcap agents install --claude --hooks)" in words
    assert check.agent("gemini") == (check.OK, "has the rules")


def test_what_keeps_the_hook_from_working(home, hook_works, monkeypatch):
    agents.install(["claude"], **quiet)
    agent_hooks.install("claude", **quiet)
    p = home / ".claude" / "settings.json"
    good = p.read_text()
    assert check.agent("claude") == (check.OK, "ready: it has the rules, the hook works")

    def todo(words):
        level, said = check.agent("claude")
        return level == check.TODO and words in said
    p.write_text(json.dumps(dict(json.loads(good), disableAllHooks=True)))
    assert todo('"disableAllHooks"')
    p.write_text(good.replace("pre_tool_use.py", "gone/pre_tool_use.py"))
    assert todo("another loadcap installation: loadcap agents install --claude --hooks")
    p.write_text("{")
    assert todo("not valid JSON")
    p.write_text(good)
    monkeypatch.setenv("LOADCAP_HOOK", "off")
    assert todo("LOADCAP_HOOK=off")
    monkeypatch.delenv("LOADCAP_HOOK")
    monkeypatch.setattr(check, "try_hook", lambda command: ("", "reason"))
    assert todo("the hook does nothing: reason")
    rules = home / ".claude" / "CLAUDE.md"
    rules.write_text(rules.read_text().replace("Estimate high", "Guess"))
    assert todo("another loadcap version or port")


def test_the_plugin_is_not_called_missing(home):
    for d in (".claude", ".codex"):
        (home / d).mkdir()
    (home / ".claude" / "settings.json").write_text('{"enabledPlugins": {"loadcap@loadcap": true}}')
    trust(home, '[plugins."loadcap@loadcap"]\nenabled = true\n')
    assert all(check.agent(n)[0] == check.NOTE and "has the loadcap plugin" in check.agent(n)[1] for n in ("claude", "codex"))


# ------------------------------------------------------------------------------------------- with a coordinator
@pytest.fixture
def inst(monkeypatch):
    with Instance() as i:
        for k, v in (("LOADCAP_PORT", str(i.port)), ("LOADCAP_HOME", i.home)):
            monkeypatch.setenv(k, v)
        yield i


def jobs(inst):
    with urllib.request.urlopen(inst.url + "/state", timeout=10) as r:
        return json.load(r)["jobs"]


def test_two_jobs_take_turns_and_real_jobs_come_first(inst, monkeypatch):
    said = []
    assert check.queue(said.append)[0] == check.OK
    assert any("queued, number 1 in the queue" in x and "held by 'check 1'" in x for x in said)
    assert said[-1].strip() == "the second job runs"
    assert sorted((j["label"], j["end_reason"]) for j in jobs(inst)) == [("check 1", "done"), ("check 2", "done")]

    hold = subprocess.Popen([sys.executable, "-m", "loadcap", "run", "-q", "--cpu", "1", "--ram", "0", "--", "sleep", "60"], env=inst.env())
    try:
        while not any(j["pid"] and j["state"] == "running" for j in jobs(inst)):
            subprocess.run(["sleep", "0.1"])
        level, words = check.queue(said.append)
        assert level == check.NOTE and "1 running, 0 waiting" in words and len(jobs(inst)) == 3     # (none was started)
    finally:
        hold.terminate()
        hold.wait(20)
    monkeypatch.setattr(check, "__version__", "99.0")
    level, words = check.queue(said.append)
    assert level == check.TODO and "run `loadcap init`" in words


def test_a_second_job_that_never_gets_its_turn(inst, monkeypatch):
    real, said = check._run, []

    def run(cores, label, *cmd, **kw):
        return real(cores, label, *(("sleep", "120") if label == "check 1" else cmd), **kw)
    monkeypatch.setattr(check, "_run", run)
    monkeypatch.setattr(check, "SECOND_WAIT_S", 3.0)
    level, words = check.queue(said.append)
    assert level == check.NOTE and "could not start within 3 s" in words and "waiting for CPU cores" in words
    assert "--max-wait 3" in said[2] and not any("run the same command again" in x or "NOT started" in x for x in said)
    assert all(j["ended_at"] for j in jobs(inst))


@pytest.mark.parametrize("leases,level,words", [
    ([{"cpu_cores": 4, "ram_gb": 0.1, "status": "queued", "backend": "mac", "reason": "RAM is short"}], check.NOTE,
     "nothing can start at this moment, a build would wait too: RAM is short"),
    ([], check.TODO, "did not ask for its turn"),
])
def test_a_first_job_that_does_not_start(monkeypatch, leases, level, words):
    started, asked = [], []

    def run(*_):
        started.append(subprocess.Popen(["sleep", "60"], stdout=subprocess.PIPE, text=True))
        return started[-1], ""

    def get(path):
        if path == "/state":
            return {"server": {"version": check.__version__}, "mac": {"cores": 8}, "settings": {"max_cpu_cores": 4}}
        asked.append(1)
        return leases if len(asked) > 3 else []        # (`loadcap run` takes its time to start)
    monkeypatch.setattr(check, "_run", run)
    monkeypatch.setattr(check, "_get", get)
    monkeypatch.setattr(check, "ASK_WAIT_S", 1.0)
    monkeypatch.setattr(check, "GRANT_WAIT_S", 0.3)
    result = check.queue(lambda *_: None)
    assert result[0] == level and words in result[1]
    assert len(started) == 1 and started[0].returncode is not None


def test_the_hook_is_really_started(inst, home, monkeypatch):
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    monkeypatch.setenv("CLAUDE_CODE_ENTRYPOINT", "sdk-cli")     # (run by an agent that nobody watches)
    agents.install(["claude"], **quiet)
    agent_hooks.install("claude", **quiet)
    exe = home / ".local" / "bin" / "loadcap"
    exe.parent.mkdir(parents=True)
    exe.write_text("#!/bin/sh\necho loadcap\n")
    exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
    command = agent_hooks.installed("claude")["handler"]["command"]
    new, why = check.try_hook(command)
    assert " run " in new and new.endswith("-- " + check.SAMPLE) and why == ""
    exe.write_text("#!/bin/sh\nexit 1\n")
    assert "which does not start" in check.try_hook(command)[1]
    assert "it left a heavy command" in check.try_hook("exit 0")[1]
    assert "it failed" in check.try_hook("echo nonsense")[1]


def test_the_command(inst, home, monkeypatch, capsys):
    (home / ".codex").mkdir()
    assert cli.cmd_check(None) == 0
    out = capsys.readouterr().out
    assert "ok     queue        works" in out and "note   Codex        does not know about loadcap yet" in out
    agents.install(["codex"], **quiet)
    agent_hooks.install("codex", **quiet)
    monkeypatch.setattr(check, "queue", lambda say: (check.OK, "works"))
    monkeypatch.setattr(check, "try_hook", lambda command: ("x", ""))
    assert cli.cmd_check(None) == 1
    capsys.readouterr()
    # the one step for a new user: `init` shows the proof, and what is left to do is no failure of init
    args = ["init", "--no-helpers", "--agents", "codex", "--hooks"]
    assert cli.cmd_init(cli.build_parser().parse_args(args)) == 0
    out = capsys.readouterr().out
    assert "ok     queue        works" in out and "TO DO  Codex        the hook works, but Codex skips it" in out


def test_without_a_coordinator(monkeypatch, capsys):
    monkeypatch.setattr(service, "start", lambda **k: False)
    monkeypatch.setattr(service, "problem", "port 1 is taken")
    assert cli.cmd_check(None) == 1 and "port 1 is taken" in capsys.readouterr().err
