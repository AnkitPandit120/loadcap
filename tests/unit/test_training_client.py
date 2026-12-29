"""The training client (loadcap/client.py): which checkpoints it keeps and which it goes on from."""
import json
import os

import pytest

from loadcap import client


@pytest.fixture
def training(tmp_path, monkeypatch):
    """A training in one folder. Each call is the command entered once more."""
    for k in [k for k in os.environ if k.startswith("LOADCAP_")]:
        monkeypatch.delenv(k)
    started = []

    def start(**kw):
        ctl = client.Controller(**dict({"label": "demo", "checkpoint_dir": str(tmp_path / "ckpt"), "offline": True}, **kw))
        started.append(ctl)
        return ctl
    yield start
    for ctl in started:
        ctl._stop.set()
        ctl._restore_sigterm()


def train(ctl, state, epochs, metric=None):
    for _ in range(epochs):
        for _ in range(10):
            ctl.step(state)
        ctl.epoch_end(state, metric=metric)


def names(ctl):
    return [os.path.basename(p) for p in ctl.checkpoints()]


def best_step(ctl):
    with open(os.path.join(ctl.dir, "best.pt.json")) as f:
        return json.load(f)["step"]


def test_a_validation_value_that_is_no_number_is_never_the_best(training):
    ctl, state = training(), {"step": 0}
    train(ctl, state, 1, metric=float("nan"))
    assert ctl.best is None
    train(ctl, state, 1, metric=0.5)
    assert best_step(ctl) == 20
    train(ctl, state, 1, metric=float("nan"))
    assert (ctl.best, best_step(ctl)) == (0.5, 20)


def test_a_best_that_is_no_number_in_an_older_checkpoint_is_replaced(training):
    ctl, state = training(), {"step": 0}
    ctl.best = float("nan")
    train(ctl, state, 1)
    again, state = training(), {"step": 0}
    assert again.restore(state)
    train(again, state, 1, metric=0.5)
    assert (again.best, best_step(again)) == (0.5, 20)
