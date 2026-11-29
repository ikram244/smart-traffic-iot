from streamlit.testing.v1 import AppTest
from pathlib import Path

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def test_app_renders_without_exception():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception, at.exception
    labels = [b.label for b in at.button]
    assert any("Démarrer" in l for l in labels)
    assert any("réseau de test" in l for l in labels)


def test_fixture_network_then_start_stop():
    at = AppTest.from_file(APP, default_timeout=90).run()
    btn = next(b for b in at.button if "réseau de test" in b.label)
    btn.click().run()
    assert not at.exception, at.exception
    assert at.session_state["network"]["diag"]["ok"]
    start = next(b for b in at.button if "Démarrer" in b.label)
    assert not start.disabled
