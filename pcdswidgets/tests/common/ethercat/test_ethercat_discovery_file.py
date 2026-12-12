"""Scan IO is manual, saves results safely, and preserves cached data after failure."""

import json
import os
import stat

import pytest
from qtpy import QtWidgets

from pcdswidgets.common.ethercat import discover

from .conftest import DISCOVERY, make_states

TOPOLOGY = {
    "slaves": [
        {"port": 1001, "device_name": "Term 1", "terminal_type": "EK1100", "port_neighbors": {"B": 1002}},
        {"port": 1002, "device_name": "Term 2", "terminal_type": "EL1004", "port_neighbors": {"A": 1001}},
    ]
}


@pytest.fixture
def fake_ads(tmp_path, monkeypatch):
    script = tmp_path / "ads"
    script.write_text(f"#!/bin/sh\n[ \"$1\" = read-ecat-topology ] || exit 9\necho '{json.dumps(TOPOLOGY)}'\n")
    script.chmod(0o755)
    monkeypatch.setenv("ADS_ACTIONS_BIN", str(script))
    monkeypatch.setattr(discover, "CACHE_DIR", tmp_path / "cache")
    return script


@pytest.fixture
def locked_dir(tmp_path):
    path = tmp_path / "locked"
    path.mkdir()
    path.chmod(stat.S_IRUSR | stat.S_IXUSR)
    if os.access(path, os.W_OK):
        path.chmod(stat.S_IRWXU)
        pytest.skip("this user can write read-only directories")
    yield path
    path.chmod(stat.S_IRWXU)


@pytest.fixture
def scan_errors(monkeypatch):
    errors = []
    monkeypatch.setattr(
        QtWidgets.QMessageBox, "exec_", lambda dialog: errors.append(dialog.detailedText()) or QtWidgets.QMessageBox.Ok
    )
    return errors


def run_scan(states, qtbot):
    assert states.rediscoverButton.isEnabled()
    states.rediscoverButton.click()
    qtbot.waitUntil(lambda: not states.runner.running, timeout=30_000)
    assert states.rediscoverButton.isEnabled()


def test_missing_file_starts_nothing(qtbot, fake_ads, tmp_path):
    path = tmp_path / "missing.json"
    states = make_states(qtbot, fed=False, discoveryFile=str(path))
    qtbot.wait(500)
    assert states.monitors == {} and not states.runner.running
    assert not path.exists()


def test_reload_never_discovers(qtbot, fake_ads, tmp_path):
    path = tmp_path / "missing.json"
    states = make_states(qtbot, fed=False, discoveryFile=str(path))
    for _ in range(3):
        states.reload()
    assert not states.runner.running and not path.exists()


def test_scan_creates_the_file(qtbot, fake_ads, tmp_path, scan_errors):
    path = tmp_path / "new" / "directory" / "scan.json"
    states = make_states(qtbot, fed=False, discoveryFile=str(path))
    run_scan(states, qtbot)
    assert scan_errors == []
    assert path.is_file() and len(states.monitors) == 2
    assert states.meta["_path"] == str(path)
    assert states.lastScanLabel.text() == "Last scanned: " + states.meta["generated"].replace("T", " ")
    assert not (tmp_path / "cache").exists()


def test_unwritable_location_falls_back_to_cache(qtbot, fake_ads, tmp_path, locked_dir, scan_errors):
    states = make_states(qtbot, fed=False, plc="plc-test", discoveryFile=str(locked_dir / "scan.json"))
    run_scan(states, qtbot)
    assert scan_errors == []
    assert len(states.monitors) == 2
    assert states.meta["_path"] == str(tmp_path / "cache" / "plc-test.json")


@pytest.mark.parametrize("cached", [False, True])
def test_failed_scan_preserves_results(qtbot, fake_ads, tmp_path, scan_errors, cached):
    fake_ads.write_text("#!/bin/sh\necho 'ADS route missing' >&2\nexit 3\n")
    path = tmp_path / "scan.json"
    if cached:
        path.write_text(DISCOVERY.read_text())
    states = make_states(qtbot, fed=False, discoveryFile=str(path))
    previous_monitors = dict(states.monitors)
    previous_timestamp = states.lastScanLabel.text()
    run_scan(states, qtbot)
    assert len(scan_errors) == 1 and "ADS route missing" in scan_errors[0]
    assert states.monitors == previous_monitors
    assert states.lastScanLabel.text() == previous_timestamp
    states.reload()
    assert not states.runner.running
