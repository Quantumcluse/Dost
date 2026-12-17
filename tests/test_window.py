"""Starting the program: the window's page while it starts, and not starting twice."""

import sys
from types import SimpleNamespace

import pytest

from app import window


class FakeWindow:
    def __init__(self):
        self.shown = []

    def load_url(self, url):
        self.shown.append(url)

    def load_html(self, html):
        self.shown.append(html)


@pytest.fixture
def fake(monkeypatch):
    w = FakeWindow()

    def create_window(title, html, **_):
        w.shown.append(html)
        return w

    def start(**_):
        import threading
        for t in threading.enumerate():
            if t.name == "dost-start":
                t.join(5)

    monkeypatch.setitem(sys.modules, "webview", SimpleNamespace(
        settings={}, create_window=create_window, start=start))
    return w


def test_window_is_there_first_and_then_the_page(fake, tmp_path):
    order = []
    window.show("http://x/", lambda: order.append(len(fake.shown)), tmp_path)
    assert order == [1] and "waking up" in fake.shown[0] and fake.shown[1] == "http://x/"


def test_a_failed_start_is_said(fake, tmp_path):
    def broken():
        raise RuntimeError("port is used")
    window.show("http://x/", broken, tmp_path)
    assert "couldn't start" in fake.shown[-1] and "http://x/" not in fake.shown


def test_running_means_dost_and_not_any_server(monkeypatch):
    assert not window.running("http://127.0.0.1:9/")
    monkeypatch.setattr(window.socket, "create_connection", lambda *a, **k: SimpleNamespace(close=lambda: None))
    for reply, yes in ({"device": {}}, True), ({"hello": 1}, False):
        monkeypatch.setattr(window.requests, "get", lambda *a, **k: SimpleNamespace(json=lambda: reply))
        assert window.running("http://x/") is yes


def test_a_second_start_only_says_so(monkeypatch, capsys):
    from app import main
    monkeypatch.setattr(window, "running", lambda url: True)
    monkeypatch.setattr(main, "Core", lambda *a, **k: pytest.fail("started twice"))
    main.main(["--sim", "--mute", "--no-prompt"])
    assert "running already" in capsys.readouterr().out
