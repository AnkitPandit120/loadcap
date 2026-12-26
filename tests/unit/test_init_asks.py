"""`loadcap init` asks before it touches agent files, and asks only a person: with a real pseudo terminal."""
import os
import pty
import re
import select
import subprocess
import sys
import time

import pytest

from loadcap import agent_hooks, agents, init_asks

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# the real command, without a service and without the check at the end
INIT = ("import sys; from loadcap import check, cli, install; install.install = lambda **k: True; "
        "check.show = lambda *a: print('CHECKED'); sys.argv = ['loadcap', 'init'] + sys.argv[1:]; sys.exit(cli.main())")
QUESTION = "too? [y/N] "
OLD_TEXT = "Agents use loadcap when their instructions say so"


@pytest.fixture(autouse=True)
def _env(home, monkeypatch):
    for k in init_asks.NOBODY:          # (the tests themselves run in CI, or are started by an agent)
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("PYTHONPATH", ROOT)
    monkeypatch.setenv("PYTHONDONTWRITEBYTECODE", "1")      # (Apple's Python would write it into the home folder)


def tree(home):
    return {str(p.relative_to(home)): p.read_text() for p in home.rglob("*") if p.is_file()}


def init(answer=None, args=(), before=b"", piped=()):
    """-> (output, exit code). answer: typed when the question is there. piped: which of 0 and 1 are no terminal."""
    master, slave = pty.openpty()
    try:
        if before:
            os.write(master, before)
        out_pipe = subprocess.PIPE if 1 in piped else slave
        p = subprocess.Popen([sys.executable, "-c", INIT] + list(args), stdin=subprocess.DEVNULL if 0 in piped else slave,
                             stdout=out_pipe, stderr=slave, start_new_session=True)
        os.close(slave)
        slave = None
        text, end = b"", time.monotonic() + 30
        fds = [master] + ([p.stdout.fileno()] if 1 in piped else [])
        while fds:
            assert time.monotonic() < end, "it hangs: %r" % text
            for fd in select.select(fds, [], [], 0.2)[0]:
                try:
                    new = os.read(fd, 4096)
                except OSError:         # (Linux: the other end is closed)
                    new = b""
                if not new:
                    fds.remove(fd)
                text += new
            if answer is not None and QUESTION.encode() in text:
                os.write(master, answer)
                answer = None
        if p.stdout:
            p.stdout.close()
        return text.decode().replace("\r\n", "\n"), p.wait(10)
    finally:
        if slave is not None:
            os.close(slave)
        os.close(master)
        if "p" in locals() and p.poll() is None:
            p.kill()
            p.wait()


@pytest.mark.parametrize("answer", [b"\n", b"n\n", b"yellow\n", b"\x04"])
def test_anything_but_yes_changes_nothing(home, answer):
    (home / ".codex").mkdir()
    (home / ".codex" / "AGENTS.md").write_text("mine\n")
    old = tree(home)
    out, rc = init(answer)
    assert QUESTION in out and rc == 0 and tree(home) == old
    assert OLD_TEXT in out and "CHECKED" in out


@pytest.mark.parametrize("answer", [b"y\n", b"YES\n"])
def test_yes_sets_up_the_agents_that_are_here(home, answer):
    for d in (".codex", ".claude"):
        (home / d).mkdir()
    (home / ".codex" / "AGENTS.md").write_text("mine\n")
    out, rc = init(answer)
    assert "Set up Codex and Claude Code too? [y/N]" in out and rc == 0 and "CHECKED" in out and OLD_TEXT not in out
    assert agents.BEGIN in (home / ".codex" / "AGENTS.md").read_text() and agents.BEGIN in (home / ".claude" / "CLAUDE.md").read_text()
    assert agent_hooks.installed("codex") and agent_hooks.installed("claude") and not (home / ".gemini").exists()
    # the files it named before the question are the ones it wrote (and the backup)
    named = set(re.findall(r"^  (?:rules|skill|hook) +(\S+)$", out.split("Set up Codex")[0], re.M))
    assert named == {str(home / f) for f in tree(home) if ".loadcap-backup-" not in f}
    # set up now: the next `init`, after an upgrade, has nothing to ask
    out, rc = init()
    assert QUESTION not in out and rc == 0


def test_only_new_agents_are_asked_about(home):
    assert init_asks.new_agents() == []
    for d in (".codex", ".claude", ".gemini"):
        (home / d).mkdir()
    assert init_asks.new_agents() == ["codex", "claude", "gemini"]
    assert [w for _, w in init_asks.files("gemini")] == ["rules"]
    (home / ".codex" / "config.toml").write_text('[plugins."loadcap@loadcap"]\nenabled = true\n')
    (home / ".claude" / "settings.json").write_text('{"enabledPlugins": {"loadcap@loadcap": true}}')
    assert init_asks.new_agents() == ["gemini"]
    (home / ".claude" / "settings.json").unlink()
    agent_hooks.install("claude", say=lambda *_: None)
    agents.install(["gemini"], say=lambda *_: None)
    assert init_asks.new_agents() == []


@pytest.mark.parametrize("how", [
    {"piped": (0,)}, {"piped": (1,)}, {"piped": (0, 1)}, {"before": b"echo next\n"}, {"args": ["--no-load"]},
    {"env": "CI"}, {"env": "CLAUDECODE"}, {"env": "CODEX_THREAD_ID"}, {"folder": False}])
def test_nobody_is_asked(home, monkeypatch, how):
    if how.pop("folder", True):
        (home / ".codex").mkdir()
    if "env" in how:
        monkeypatch.setenv(how.pop("env"), "1")
    out, rc = init(**how)
    assert QUESTION not in out and OLD_TEXT in out and rc == 0 and tree(home) == {}


def test_a_file_that_is_not_utf8_does_not_stop_init(home):
    (home / ".codex").mkdir()
    (home / ".codex" / "AGENTS.md").write_bytes(b"caf\xe9\n")
    out, rc = init(b"\n")
    assert QUESTION in out and rc == 0 and (home / ".codex" / "AGENTS.md").read_bytes() == b"caf\xe9\n"


def test_agents_named_on_the_command_line_need_no_question(home):
    (home / ".claude").mkdir()
    (home / ".codex").mkdir()
    out, rc = init(args=["--agents", "codex"])
    assert QUESTION not in out and rc == 0
    assert (home / ".codex" / "AGENTS.md").exists() and agent_hooks.installed("codex") is None and not os.listdir(str(home / ".claude"))
