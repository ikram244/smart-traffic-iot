"""Teste le CLIENT Python contre le FAUX ESP32 (pas le firmware réel)."""
import time
import pytest
from config.settings import Esp32Config
from esp32.esp32_client import Esp32Client, Esp32Error, Esp32Worker
from esp32.mock_esp32_server import MockEsp32


@pytest.fixture()
def mock():
    m = MockEsp32().start()
    yield m
    m.stop()


def test_status_and_mode(mock):
    c = Esp32Client(mock.url)
    assert c.status()["road1"] == "red"
    c.set_mode("remote")
    assert mock.mode == "remote"


def test_signal_requires_remote_mode(mock):
    with pytest.raises(Esp32Error, match="409"):
        Esp32Client(mock.url).set_signal("green", "red")


def test_interlock_rejects_conflicting_green(mock):
    c = Esp32Client(mock.url); c.set_mode("remote")
    c.set_signal("green", "red")
    with pytest.raises(Esp32Error, match="409"):
        c.set_signal("red", "green")          # green_1 -> green_2 direct : refusé
    assert (mock.road1, mock.road2) == ("red", "red")
    c.set_signal("red", "green")              # puis accepté depuis tout-rouge
    assert mock.road2 == "green"


def test_ttl_watchdog_goes_all_red(mock):
    c = Esp32Client(mock.url); c.set_mode("remote")
    c.set_signal("green", "red", ttl_ms=500)
    assert c.status()["road1"] == "green"
    time.sleep(0.7)
    assert c.status()["road1"] == "red"


def test_unreachable_raises():
    with pytest.raises(Esp32Error):
        Esp32Client("http://127.0.0.1:1", timeout=0.2).status()


def test_worker_syncs_and_stops_all_red(mock):
    w = Esp32Worker(Esp32Config(enabled=True, base_url=mock.url, heartbeat=0.3, ttl_ms=1500)); w.start()
    w.send("green", "red")
    time.sleep(0.8)
    assert (mock.road1, mock.road2) == ("green", "red") and mock.mode == "remote"
    for pair in [("yellow", "red"), ("red", "red"), ("red", "green"), ("red", "yellow"), ("red", "red")]:
        w.send(*pair); time.sleep(0.45)
    w.stop(); time.sleep(0.3)
    assert (mock.road1, mock.road2) == ("red", "red")
    assert not any(a == "green" and b == "green" for _, a, b in mock.log)


def test_worker_reconnects_after_outage(mock):
    w = Esp32Worker(Esp32Config(enabled=True, base_url=mock.url, heartbeat=0.2, ttl_ms=1000)); w.start()
    w.send("green", "red"); time.sleep(0.6)
    mock.mode = "fixed"                       # simule un reboot / perte du mode remote
    time.sleep(2.8)
    assert mock.mode == "remote" and w.snapshot().connected
    w.stop()


def test_worker_reports_disconnected():
    w = Esp32Worker(Esp32Config(enabled=True, base_url="http://127.0.0.1:1", timeout=0.2)); w.start()
    w.send("green", "red"); time.sleep(2.5)
    s = w.snapshot()
    assert not s.connected and s.last_error
    w._stop.set()
