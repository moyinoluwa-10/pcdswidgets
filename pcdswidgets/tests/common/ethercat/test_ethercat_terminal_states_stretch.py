"""Core tree status display, roll-ups, and filtering on offline terminal data."""

import pytest

from .conftest import TERMINALS, ports_below, top_level, visible_ports


def test_states_use_enum_strings(states):
    texts = [monitor.state_text for monitor in states.monitors.values()]
    assert texts.count("OP") == 27 and texts.count("INIT") == 56
    assert {"SAFEOP", "PREOP"} <= set(texts)


@pytest.mark.parametrize(
    "group, state, link",
    [
        ("Master line", "2 NOT OP", "1 NOT OK"),
        ("ALI group", "9 NOT OP", "9 NOT OK"),
        ("Standalone terminals", "4 NOT OP", "4 NOT OK"),
    ],
)
def test_group_rollup_text(states, group, state, link):
    item = top_level(states.terminalTree, group)
    assert (item.text(2), item.text(3)) == (state, link)


@pytest.mark.parametrize(
    "mode, expected",
    [
        (1, lambda monitor: monitor.health != 0),
        (2, lambda monitor: monitor.state_text is not None and monitor.state_text != "OP"),
        (3, lambda monitor: monitor.link_text is not None and monitor.link_text != "OK"),
        (4, lambda monitor: monitor.access[0] == "EDITABLE"),
    ],
)
def test_show_filter(states, mode, expected):
    states.showCombo.setCurrentIndex(mode)
    matches = {port for port, monitor in states.monitors.items() if expected(monitor)}
    visible = set(visible_ports(states))
    assert matches and matches <= visible
    for port in visible - matches:  # ancestors of matches remain visible as context
        assert set(ports_below(states.terminal_items[port])) & matches


def test_text_filter_and_clear(states):
    states.filterEdit.setText("pcm")
    matches = [port for port in visible_ports(states) if "pcm" in states.monitors[port].terminal.name.lower()]
    assert len(matches) == 18
    states.filterEdit.setText("")
    assert len(visible_ports(states)) == TERMINALS
