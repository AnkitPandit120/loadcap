"""Paths in public text when the account or the machine is called like a folder that paths begin with."""
import pytest

from loadcap.core import scrub
from loadcap.core.snapshot import SnapshotMixin


class NoTokens:
    def q(self, sql):
        return []


class Snapshot(SnapshotMixin):
    hostname = "mac.local"
    rdb = NoTokens()

    def __init__(self):
        self._lit, self.secrets = None, {"publish-token"}


@pytest.fixture
def snapshot(monkeypatch):
    def make(**names):
        monkeypatch.setattr(scrub, "_names", dict({"": ""}, **names))
        return Snapshot()
    return make


@pytest.mark.parametrize("name, path", [
    ("root", "/root/project/secret.csv"), ("home", "/home/project/secret.csv"), ("data", "/data/secret run/a.csv"),
    ("users", "/Users/project/secret.csv"), ("tmp", "/private/tmp/secret.csv"), ("d", "D:\\data\\secret.csv")])
@pytest.mark.parametrize("what", ["[user]", "[host]"])
def test_a_name_from_a_path_does_not_hide_the_path(snapshot, name, path, what):
    s = snapshot(**{name: what})
    assert s.scrub("wrote %s now" % path) == "wrote [path] now"
    assert s.scrub("wrote '%s' now" % path) == "wrote '[path]' now"


def test_names_and_tokens_outside_a_path(snapshot):
    s = snapshot(root="[user]", studio="[host]")
    assert s.scrub("Root on studio, /root/a and roots, token publish-token") == \
        "[user] on [host], [path] and roots, token [secret]"
    assert s.scrub("mail root@studio.example.com") == "mail [email]"
    assert s.scrub("https://studio:7777/x?token=publish-token") == "https://[host]:7777/x?token=[secret]"
