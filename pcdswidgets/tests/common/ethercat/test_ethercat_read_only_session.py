"""Read-only PyDM sessions show record access correctly but never enable requests."""

import pytest
from pydm.data_plugins import is_read_only, set_read_only

from pcdswidgets.common.ethercat.model import access_rule

from .conftest import make_states, select


@pytest.fixture
def read_only_session():
    previous = is_read_only()
    set_read_only(True)
    yield
    set_read_only(previous)


def test_rule_ignores_write_access_only_in_read_only_sessions():
    assert access_rule(0, 0, 1, write_access=False, read_only=True) == ("EDITABLE", [])
    assert access_rule(1, 1, 1, write_access=False, read_only=True)[0] == "LOCKED"
    assert access_rule(0, 0, 1, write_access=False)[0] == "LOCKED"


def test_panel_disables_requests_in_read_only_session(qtbot, read_only_session):
    states = make_states(qtbot)
    panel = select(states, 1020)
    panel.monitor.write_access = False
    panel._repaint_status()
    assert panel.accessLabel.text() == "EDITABLE"
    assert not panel.requestFrame.isEnabled()
    assert select(states, 1001).accessLabel.text() == "LOCKED"
