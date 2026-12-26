"""The one question of `loadcap init`: set up the agents that are here too?

Only a person at a terminal is asked. Agent files are the user's: No is the default, the files are named first, and an agent
that already has something of loadcap is not brought up again."""
import os
import select
import sys

from . import agent_hooks, agents, run_max_wait, system
from .check import NAMES, _read

# set where nobody answers, or where an agent would answer for the user
NOBODY = ("CI", "CLAUDECODE") + run_max_wait.AGENT_IDS


def _has(path, *words):
    text = _read(path)
    return any(w in text for w in words)


def new_agents():
    """Agents with a folder here and nothing of loadcap in it: no rules, no hook, no plugin."""
    out = []
    for n in agents.detected():
        folder = agents.config_dir(n)
        if not _has(agents.target_path(n), agents.BEGIN) and not (n in agent_hooks.AGENTS and (
                _has(agent_hooks.hook_path(n), agent_hooks.MARKER, "loadcap@loadcap") or
                _has(os.path.join(folder, "config.toml"), "loadcap@loadcap"))):
            out.append(n)
    return out


def files(name):
    """[(path, what goes there)] that agents.install and agent_hooks.install write for one agent."""
    out = [(agents.target_path(name), "rules")]
    if name == "claude":
        out.append((os.path.join(agents.skill_dir(), "SKILL.md"), "skill"))
    if name in agent_hooks.AGENTS:
        out.append((agent_hooks.hook_path(name), "hook"))
    return out


def somebody_there():
    if system.refuse("hooks"):      # Windows: the hook that the question is about does not work there yet
        return False
    if not (sys.stdin and sys.stdout and sys.stdin.isatty() and sys.stdout.isatty()):
        return False
    if any(os.environ.get(k, "").lower() not in ("", "0", "false") for k in NOBODY):
        return False
    # a line that is already typed is the next of several pasted commands: it is for the shell, not an answer
    return not select.select([sys.stdin], [], [], 0)[0]


def ask(say=print):
    """-> the agents to set up, with rules and hook; [] when the answer is no or nobody is asked."""
    names = new_agents()
    if not names or not somebody_there():
        return []
    called = [NAMES[n] for n in names]
    called = " and ".join([", ".join(called[:-1])] * (len(called) > 1) + called[-1:])
    hooks = [n for n in names if n in agent_hooks.AGENTS]
    say("loadcap can also set up %s, so that heavy commands go through the queue: a short block of rules%s."
        % (called, ", and a hook that queues the commands an agent forgets" if hooks else ""))
    say("This changes or creates (a file that is there is backed up first):")
    for n in names:
        for path, what in files(n):
            say("  %-6s %s" % (what, path))
    say("To undo it: loadcap agents uninstall %s" % " ".join("--" + n for n in names))
    try:
        answer = input("Set up %s too? [y/N] " % called)
    except EOFError:        # (Ctrl-D)
        say("")
        answer = ""
    say("")
    return names if answer.strip().lower() in ("y", "yes") else []
