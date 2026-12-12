"""Offline status, read-only scan output, and pcdswidgets-show configuration."""

import json

import pytest

from pcdswidgets import show_screen
from pcdswidgets.common.ethercat import discover
from pcdswidgets.common.ethercat.ethercat_terminal_states_stretch import EthercatTerminalStatesStretch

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


def test_widget_from_pcdswidgets_show_options(qtbot):
    """pcdswidgets-show exposes the properties as options and sets them as strings."""
    widget = "EthercatTerminalStatesStretch"
    parser, subparsers = show_screen.get_parser()
    show_screen.generate_subparser_on_demand(subparsers=subparsers, screen=widget)
    args = parser.parse_args(
        [widget, "--plc", PLC, "--prefix", PREFIX, "--discoveryFile", str(DISCOVERY), "--confirmRequests", "0"]
    )
    props = {
        key.removeprefix(show_screen.SUBPARSER_PREFIX): value
        for key, value in vars(args).items()
        if key.startswith(show_screen.SUBPARSER_PREFIX)
    }
    states = EthercatTerminalStatesStretch()
    qtbot.addWidget(states)
    for prop, value in props.items():
        assert states.setProperty(prop, value), prop
    states.reload()
    assert (states.get_plc(), states.get_prefix(), states.get_confirm_requests()) == (PLC, PREFIX, False)
    assert len(states.monitors) == 85
    assert states.monitors[1001].base == f"{PREFIX}ECAT:1001"
