"""Offline status, read-only scan output, and screen macro configuration."""

import json

import pytest
from pydm.utilities import import_module_by_filename

import pcdswidgets
from pcdswidgets.common.ethercat import discover
from pcdswidgets.generated.path_defs import SCREEN_PATHS

from .conftest import DISCOVERY, PLC, PREFIX, make_states


def test_unfed_rows_disconnected(qtbot):
    states = make_states(qtbot, fed=False)
    top = states.terminalTree.topLevelItem(0)
    assert (top.text(2), top.text(3)) == ("DISCONNECTED", "DISCONNECTED")
    assert all(monitor.health == 2 for monitor in states.monitors.values())
    assert all(monitor.access[0] == "UNKNOWN" for monitor in states.monitors.values())


def test_discover_refuses_non_read_only_commands():
    with pytest.raises(RuntimeError, match="refusing"):
        discover.run_ads("/bin/true", "request-ecat-state", [], timeout=1)


def test_discover_builds_discovery_json(monkeypatch, tmp_path):
    topology = {
        "slaves": [
            {"port": 1002, "device_name": "Term 2", "terminal_type": "EK1122", "port_neighbors": {"A": 1001}},
            {"port": 1001, "device_name": "Term 1", "terminal_type": "EK1100", "port_neighbors": {"B": 1002}},
        ],
        "summary": {"summary_ports": [1001, 1002]},
    }
    calls = []

    def run_ads(ads, subcommand, args, timeout):
        calls.append((subcommand, args))
        return "diagnostic line\n" + json.dumps(topology)

    monkeypatch.setattr(discover, "find_ads", lambda: "/fake/ads")
    monkeypatch.setattr(discover, "run_ads", run_ads)
    output = tmp_path / "new_dir" / "plc-test.json"
    assert discover.main(["plc-test", "-o", f"{output.parent}/"]) == 0
    assert calls == [("read-ecat-topology", ["plc-test", "--format", "json"])]
    assert not list(tmp_path.glob("**/*.tmp"))
    data = json.loads(output.read_text())
    assert set(data) == {"schema", "plc", "generated", "sources", "terminals"}
    assert data["schema"] == discover.SCHEMA_VERSION and data["plc"] == "plc-test"
    assert [terminal["port"] for terminal in data["terminals"]] == [1001, 1002]
    assert data["terminals"][0] == {"port": 1001, "name": "Term 1", "type": "EK1100", "neighbors": {"B": 1002}}


def test_screen_display_from_macros(qtbot):
    path = f"{pcdswidgets.__path__[0]}/{SCREEN_PATHS['ethercat_terminal_states']}"
    module = import_module_by_filename(path)
    display = module.EthercatTerminalStates(
        macros={"PLC": PLC, "PREFIX": PREFIX, "DISCOVERY": str(DISCOVERY), "CONFIRM": "0"}
    )
    qtbot.addWidget(display)
    states = display.states
    assert (states.get_plc(), states.get_prefix(), states.get_confirm_requests()) == (PLC, PREFIX, False)
    assert len(states.monitors) == 85
    assert states.monitors[1001].base == f"{PREFIX}ECAT:1001"
