"""The last-scan timestamp reflects the saved results, not the file copy time."""

import json
import os

from .conftest import make_states


def test_reload_updates_scan_timestamp(qtbot, tmp_path):
    path = tmp_path / "scan.json"
    data = {
        "schema": 1,
        "plc": "plc-test",
        "generated": "2026-12-01T10:36:21-08:00",
        "terminals": [{"port": 1001, "name": "Term 1", "type": "EK1122"}],
    }
    path.write_text(json.dumps(data))
    os.utime(path, (1_700_000_000, 1_700_000_000))
    states = make_states(qtbot, fed=False, discoveryFile=str(path))
    assert states.lastScanLabel.text() == "Last scanned: 2026-12-01 10:36:21-08:00"
    data["generated"] = "2026-12-02T12:00:00-08:00"
    path.write_text(json.dumps(data))
    states.reload()
    assert states.lastScanLabel.text() == "Last scanned: 2026-12-02 12:00:00-08:00"
    assert not states.runner.running
