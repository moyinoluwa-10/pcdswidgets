"""The scan timestamp is always shown and reflects the loaded topology snapshot."""

import json
import os
from datetime import datetime

import pytest
from qtpy import QtCore

from pcdswidgets.common.ethercat.ethercat_terminal_states_stretch import EthercatTerminalStatesStretch

from .conftest import make_states


@pytest.fixture
def scan_file(tmp_path):
    path = tmp_path / "scan.json"
    path.write_text(
        json.dumps(
            {
                "schema": 1,
                "plc": "plc-test",
                "generated": "2026-12-01T10:36:21-08:00",
                "sources": [],
                "terminals": [{"port": 1001, "name": "Term 1 (EK1122)", "type": "EK1122"}],
            }
        )
    )
    return path


def test_timestamp_shown_by_default_without_results(qtbot):
    states = EthercatTerminalStatesStretch()
    qtbot.addWidget(states)
    states.show()
    assert states.lastScanLabel.isVisible()
    assert states.lastScanLabel.text() == "Last scanned: not available"
    assert states.lastScanLabel.accessibleName() == "Last Scan IO timestamp"
    assert states.lastScanLabel.alignment() & QtCore.Qt.AlignRight
    assert states.lastScanLabel.font().pointSize() == 10
    assert states.lastScanLabel.textInteractionFlags() & QtCore.Qt.TextSelectableByMouse
    assert states.mainLayout.indexOf(states.lastScanLabel) == states.mainLayout.count() - 1
    assert states.mainLayout.indexOf(states.lastScanLabel) == states.mainLayout.indexOf(states.detailPanel) + 1
    assert not states.runner.running


@pytest.mark.parametrize(
    "generated, expected",
    [
        ("2026-12-01T10:36:21-08:00", "2026-12-01 10:36:21-08:00"),
        ("2026-12-01T18:36:21Z", "2026-12-01 18:36:21+00:00"),
        ("2026-12-01T10:36:21", "2026-12-01 10:36:21"),
        ("2026-12-01T10:36:21.123456-08:00", "2026-12-01 10:36:21-08:00"),
    ],
)
def test_uses_recorded_scan_time_not_file_copy_time(qtbot, scan_file, generated, expected):
    data = json.loads(scan_file.read_text())
    data["generated"] = generated
    scan_file.write_text(json.dumps(data))
    os.utime(scan_file, (1_700_000_000, 1_700_000_000))  # deliberately different from the scan time
    states = make_states(qtbot, fed=False, discoveryFile=str(scan_file))
    assert states.lastScanLabel.isVisible()
    assert states.lastScanLabel.text() == f"Last scanned: {expected}"
    assert "Scan time recorded" in states.lastScanLabel.toolTip()
    assert str(scan_file) in states.lastScanLabel.toolTip()
    assert not states.runner.running
    states.teardown()


@pytest.mark.parametrize(
    "metadata", [{}, {"generated": None}, {"generated": ""}, {"generated": "invalid"}, {"generated": 123}]
)
def test_missing_or_invalid_scan_time_uses_file_timestamp(qtbot, scan_file, metadata):
    data = json.loads(scan_file.read_text())
    data.pop("generated")
    data.update(metadata)
    scan_file.write_text(json.dumps(data))
    mtime = 1_700_000_000
    os.utime(scan_file, (mtime, mtime))
    expected = datetime.fromtimestamp(mtime).astimezone().isoformat(sep=" ", timespec="seconds")
    states = make_states(qtbot, fed=False, discoveryFile=str(scan_file))
    assert states.lastScanLabel.text() == f"File updated: {expected}"
    assert "file modification time instead" in states.lastScanLabel.toolTip()
    assert str(scan_file) in states.lastScanLabel.toolTip()
    states.teardown()


def test_reload_updates_scan_timestamp(qtbot, scan_file):
    states = make_states(qtbot, fed=False, discoveryFile=str(scan_file))
    assert states.lastScanLabel.text() == "Last scanned: 2026-12-01 10:36:21-08:00"
    data = json.loads(scan_file.read_text())
    data["generated"] = "2026-12-02T12:00:00-08:00"
    scan_file.write_text(json.dumps(data))
    states.reload()
    assert states.lastScanLabel.text() == "Last scanned: 2026-12-02 12:00:00-08:00"
    assert not states.runner.running
    states.teardown()


@pytest.mark.parametrize("missing", [False, True])
def test_unreadable_results_clear_previous_timestamp(qtbot, scan_file, missing):
    states = make_states(qtbot, fed=False, discoveryFile=str(scan_file))
    assert states.lastScanLabel.text() == "Last scanned: 2026-12-01 10:36:21-08:00"
    if missing:
        scan_file.unlink()
    else:
        scan_file.write_text("invalid JSON")
    states.reload()
    assert states.lastScanLabel.isVisible()
    assert states.lastScanLabel.text() == "Last scanned: not available"
    assert str(scan_file) not in states.lastScanLabel.toolTip()
    assert not states.runner.running
    states.teardown()
