"""
discoveryFile handling. A missing file is only explained: the read-only discovery runs
when the user presses Scan IO, never on its own. A directory or a not-yet-existing
file is then created. Uses a fake ``ads`` script (via ADS_ACTIONS_BIN) that only
answers ``read-ecat-topology``: no PLC, no ads-actions.
"""

import json
import os
import stat

import pytest

from pcdswidgets.common.ethercat import discover
from pcdswidgets.common.ethercat import ethercat_terminal_states_stretch as stretch_module
from pcdswidgets.common.ethercat.ethercat_terminal_states_stretch import EthercatTerminalStatesStretch

from .conftest import DISCOVERY, PREFIX, wait_until

TOPOLOGY = {
    "slaves": [
        {"port": 1001, "device_name": "Term 1 (EK1100)", "terminal_type": "EK1100", "state": "OP",
         "link_flags": ["OK"], "port_neighbors": {"A": 0, "B": 1002, "C": 0, "D": 0}},
        {"port": 1002, "device_name": "Term 2 (EL1004)", "terminal_type": "EL1004", "state": "OP",
         "link_flags": ["OK"], "port_neighbors": {"A": 1001, "B": 0, "C": 0, "D": 0}},
    ]
}  # fmt: skip


@pytest.fixture
def fake_ads(tmp_path, monkeypatch):
    """A fake ads-actions CLI (read-ecat-topology only) and a private user cache."""
    script = tmp_path / "bin" / "ads"
    script.parent.mkdir()
    script.write_text(f"#!/bin/sh\n[ \"$1\" = read-ecat-topology ] || exit 9\necho '{json.dumps(TOPOLOGY)}'\n")
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("ADS_ACTIONS_BIN", str(script))
    cache = tmp_path / "cache"
    monkeypatch.setattr(discover, "CACHE_DIR", cache)
    return script


def make(qtbot, discovery_file: str) -> EthercatTerminalStatesStretch:
    states = EthercatTerminalStatesStretch()
    qtbot.addWidget(states)
    states.setProperty("plc", "plc-test")
    states.setProperty("prefix", PREFIX)
    states.setProperty("discoveryFile", discovery_file)
    states.reload()
    return states


# --------------------------------------------------------------- resolution
@pytest.mark.parametrize(
    "given, expected",
    [
        ("", "CACHE/plc.json"),
        ("TMP/existing_dir", "TMP/existing_dir/plc.json"),
        ("TMP/new_dir/", "TMP/new_dir/plc.json"),
        ("TMP/no_suffix", "TMP/no_suffix/plc.json"),
        ("TMP/a/b/snap.json", "TMP/a/b/snap.json"),
    ],
)
def test_resolve_output(tmp_path, monkeypatch, given, expected):
    monkeypatch.setattr(discover, "CACHE_DIR", tmp_path / "cache")
    (tmp_path / "existing_dir").mkdir()
    sub = {"TMP": str(tmp_path), "CACHE": str(tmp_path / "cache")}
    for key, value in sub.items():
        given, expected = given.replace(key, value), expected.replace(key, value)
    assert discover.resolve_output(given, "plc") == discover.Path(expected)


def test_can_create(tmp_path):
    assert discover.can_create(tmp_path / "x" / "y" / "z.json")  # parents get created
    locked = tmp_path / "locked"
    locked.mkdir()
    locked.chmod(stat.S_IRUSR | stat.S_IXUSR)
    try:
        if os.access(locked, os.W_OK):
            pytest.skip("running as a user that can write read-only directories")
        assert not discover.can_create(locked / "new" / "z.json")
    finally:
        locked.chmod(stat.S_IRWXU)


# ------------------------------------------------- discovery is a user action
def press_rediscover(states):
    assert states.rediscoverButton.isEnabled()
    assert states.rediscoverButton.text() == "Scan IO"
    states.rediscoverButton.click()
    assert states.rediscoverButton.text() == "Scanning IO..."
    assert not states.rediscoverButton.isEnabled()


def test_missing_file_starts_nothing(qtbot, fake_ads, tmp_path):
    states = make(qtbot, str(tmp_path / "out"))
    qtbot.wait(500)
    assert not states.runner.running and states.monitors == {}
    assert not (tmp_path / "out").exists()
    text = states.terminalTree.topLevelItem(0).text(0)
    assert text.startswith("No discovery file") and "Press Scan IO" in text
    assert "pcdswidgets.common.ethercat.discover" in text  # the command-line alternative


def test_reload_never_discovers(qtbot, fake_ads, tmp_path):
    states = make(qtbot, str(tmp_path / "out"))
    for _ in range(3):
        states.reload()
    assert not states.runner.running and not (tmp_path / "out").exists()


def test_rediscover_creates_the_file(qtbot, fake_ads, tmp_path):
    """End to end once (the path variants are covered by test_resolve_output)."""
    created = tmp_path / "a" / "b" / "snap.json"  # missing parent directories too
    states = make(qtbot, str(created))
    assert not created.exists()
    assert states.lastScanLabel.text() == "Last scanned: not available"
    press_rediscover(states)
    assert states.terminalTree.topLevelItem(0).text(0).startswith(f"Creating {created}")
    wait_until(lambda: len(states.monitors) == 2, timeout=30)
    assert created.is_file() and states.meta["_path"] == str(created)
    assert states.lastScanLabel.text() == "Last scanned: " + states.meta["generated"].replace("T", " ")
    assert states.rediscoverButton.text() == "Scan IO"
    assert states.rediscoverButton.isEnabled()
    assert not (tmp_path / "cache").exists()  # written where asked, not to the cache
    states.teardown()


def test_unwritable_location_falls_back_to_cache(qtbot, fake_ads, tmp_path):
    locked = tmp_path / "locked"
    locked.mkdir()
    locked.chmod(stat.S_IRUSR | stat.S_IXUSR)
    try:
        if os.access(locked, os.W_OK):
            pytest.skip("running as a user that can write read-only directories")
        states = make(qtbot, str(locked / "snap.json"))
        assert "is not writable" in states.terminalTree.topLevelItem(0).text(0)
        press_rediscover(states)
        wait_until(lambda: len(states.monitors) == 2, timeout=30)
        assert states.meta["_path"] == str(tmp_path / "cache" / "plc-test.json")
        states.teardown()
    finally:
        locked.chmod(stat.S_IRWXU)


@pytest.fixture
def scan_failure_dialogs(monkeypatch):
    """Inspect real message boxes without blocking on their modal event loop."""
    dialogs = []

    def capture(dialog):
        dialogs.append(
            {
                "title": dialog.windowTitle(),
                "icon": dialog.icon(),
                "format": dialog.textFormat(),
                "text": dialog.text(),
                "help": dialog.informativeText(),
                "details": dialog.detailedText(),
                "interaction": dialog.textInteractionFlags(),
                "buttons": dialog.standardButtons(),
            }
        )
        return stretch_module.QtWidgets.QMessageBox.Ok

    monkeypatch.setattr(stretch_module.QtWidgets.QMessageBox, "exec_", capture)
    return dialogs


@pytest.mark.parametrize("with_cached_results", [False, True])
def test_failed_discovery_is_reported(qtbot, fake_ads, tmp_path, scan_failure_dialogs, with_cached_results):
    fake_ads.write_text("#!/bin/sh\necho 'route to plc-test missing' >&2\nexit 3\n")
    target = tmp_path / "scan.json"
    if with_cached_results:
        target.write_text(DISCOVERY.read_text())
    states = make(qtbot, str(target))
    previous_monitors = dict(states.monitors)
    previous_timestamp = states.lastScanLabel.text()
    press_rediscover(states)
    wait_until(lambda: not states.runner.running, timeout=30)
    assert len(scan_failure_dialogs) == 1
    assert "route to plc-test missing" in scan_failure_dialogs[0]["details"]
    assert states.monitors == previous_monitors  # preserve any previously loaded terminal list
    assert states.lastScanLabel.text() == previous_timestamp  # a failed scan must not advance the timestamp
    if not with_cached_results:
        assert states.terminalTree.topLevelItem(0).text(0).startswith("No discovery file")
    assert states.rediscoverButton.isEnabled()  # the user can retry
    assert states.rediscoverButton.text() == "Scan IO"
    states.reload()
    assert not states.runner.running  # never retried on its own
    states.teardown()


def test_scan_failure_dialog_formatting(qtbot, fake_ads, tmp_path, scan_failure_dialogs):
    states = make(qtbot, str(tmp_path / "scan.json"))
    states.setProperty("plc", "plc-<test>&host")
    detail = "route <missing> & unavailable\nCommand failed (rc=3)."
    states._on_discovery_failed(detail)
    assert len(scan_failure_dialogs) == 1
    dialog = scan_failure_dialogs[0]
    assert dialog["title"] == "Scan IO failed"
    assert dialog["icon"] == stretch_module.QtWidgets.QMessageBox.Warning
    assert dialog["format"] == stretch_module.Qt.RichText
    assert stretch_module.FAULT_RED.name() in dialog["text"]
    assert "<b>plc-&lt;test&gt;&amp;host</b>" in dialog["text"]
    assert dialog["help"].count("<li>") == 3
    for text in ("PLC is online", "ADS route", "ads-actions", "Show Details", "TwinCAT SME"):
        assert text in dialog["help"]
    assert dialog["details"] == detail  # command output is not interpreted as rich text
    assert dialog["interaction"] & stretch_module.Qt.TextSelectableByMouse
    assert dialog["buttons"] == stretch_module.QtWidgets.QMessageBox.Ok


def test_writable_output(tmp_path):
    """The discovery target if it can be written, else the user cache."""
    target = tmp_path / "a" / "snap.json"
    assert discover.writable_output(target, "plc-test") == target
    locked = tmp_path / "locked"
    locked.mkdir()
    locked.chmod(stat.S_IRUSR | stat.S_IXUSR)
    try:
        if os.access(locked, os.W_OK):
            pytest.skip("running as a user that can write read-only directories")
        assert discover.writable_output(locked / "snap.json", "plc-test") == discover.resolve_output(None, "plc-test")
    finally:
        locked.chmod(stat.S_IRWXU)
