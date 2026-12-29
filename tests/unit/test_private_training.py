"""private=True of the training client under `loadcap run`, which has registered the job before as a public one."""
import json

import pytest

from loadcap import client
from loadcap.core import Core
from loadcap.db import DB

LABEL = "acme-nightly " + "x" * 200         # (a job keeps 200 characters of it, a session more)


@pytest.fixture
def core(tmp_path, monkeypatch):
    c = Core(DB(str(tmp_path / "t.db")))

    def http(method, url, body=None, **_):
        what = url.split("//", 1)[1].split("/")[1:]
        if method == "POST" and what[0] == "jobs" and what[2] == "state":
            return c.report_state(what[1], body)
        raise OSError("not needed here: %s %s" % (method, url))
    monkeypatch.setattr(client, "_http", http)
    return c


def train(core, tmp_path, session, **kw):
    """`loadcap run` in this session, and in it a script with the client. -> the public snapshot"""
    jid = core.create_job({"session_id": session, "backend": "mac", "label": LABEL})["job_id"]
    core.request_lease({"session_id": session, "job_id": jid, "cpu_cores": 1, "ram_gb": 0})
    core.heartbeat(session, {"keepalive": True, "holding": LABEL})
    ctl = client.Controller(label="acme-model", checkpoint_dir=str(tmp_path / "ck"), url="http://127.0.0.1:1", job_id=jid, **kw)
    ctl._stop.set()
    for i in range(3):
        core.progress(jid, {"step": i, "metrics": {"merger_loss": i}, "run": "acme-model"})
    return core.public_snapshot()


def test_private_covers_the_job_its_metrics_and_the_session_made_for_it(core, tmp_path):
    sid = core.register_session({"name": "project", "task": LABEL})["session_id"]
    snap = train(core, tmp_path, sid, private=True)
    assert "acme" not in json.dumps(snap) and not snap["sessions"]


def test_an_agents_own_session_stays_public_without_the_private_job(core, tmp_path):
    sid = core.register_session({"name": "agent", "task": "the week's work"})["session_id"]
    snap = train(core, tmp_path, sid, private=True)
    assert [s["name"] for s in snap["sessions"]] == ["agent"]
    assert "acme" not in json.dumps(snap)


def test_without_private_it_stays_public(core, tmp_path):
    sid = core.register_session({"name": "project", "task": LABEL})["session_id"]
    snap = train(core, tmp_path, sid)
    assert snap["sessions"] and snap["jobs"] and "acme-model|merger_loss" in snap["metrics"]
