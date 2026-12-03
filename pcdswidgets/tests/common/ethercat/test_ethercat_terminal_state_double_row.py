"""Terminal values, access gates, PV wiring, and safe state requests; all writes are recorded offline."""

import pytest
from qtpy import QtWidgets

from pcdswidgets.common.ethercat.ethercat_terminal_state_double_row import EthercatTerminalStateDoubleRow

from .conftest import PREFIX, record_writes, select


def request(widget, state):
    combo = widget.PyDMEnumComboBox_state
    index = combo.findText(state)
    assert index >= 0
    combo.setCurrentIndex(index)
    combo.activated[int].emit(index)


def test_editable_terminal_panel(states):
    panel = select(states, 1020)
    assert panel.PyDMLabel_name.text() == "RCC-E6"
    assert panel.typeLabel.text() == "EL3314"
    assert panel.pvLabel.text() == f"{states.get_prefix()}ECAT:1020"
    assert panel.PyDMLabel_rbv.text() == "SAFEOP"
    assert panel.flagsLabel.text() == "ERROR"
    assert panel.linkLabel.text() == "OK"
    assert panel.accessLabel.text() == "EDITABLE" and panel.requestFrame.isEnabled()
    combo = panel.PyDMEnumComboBox_state
    assert [combo.itemText(i) for i in range(combo.count())] == ["INIT", "PREOP", "BOOTSTRAP", "SAFEOP", "OP"]
    assert combo.currentText() == "SAFEOP"


@pytest.mark.parametrize("port", [1001, 1024, 1028])
def test_locked_terminal_panel(states, port):
    panel = select(states, port)
    assert panel.accessLabel.text() == "LOCKED"
    assert not panel.requestFrame.isEnabled()


def test_request_cancelled_writes_nothing(fresh_states, answer):
    panel = select(fresh_states, 1020)
    writes = record_writes(panel)
    calls = answer("no")
    request(panel, "OP")
    assert len(calls) == 1 and "OP" in calls[0] and "RCC-E6" in calls[0]
    assert writes == []
    assert panel.PyDMEnumComboBox_state.currentText() == "SAFEOP"


def test_request_confirmed_writes_state_sp(fresh_states, answer):
    panel = select(fresh_states, 1020)
    writes = record_writes(panel)
    calls = answer("yes")
    request(panel, "OP")
    assert len(calls) == 1 and f"{fresh_states.get_prefix()}ECAT:1020:State_SP" in calls[0]
    assert writes == [4]


def test_same_state_request_asks_nothing(fresh_states, answer):
    panel = select(fresh_states, 1020)
    writes = record_writes(panel)
    calls = answer("yes")
    request(panel, "SAFEOP")
    assert calls == [] and writes == []


def test_confirmation_can_be_disabled(fresh_states, answer):
    fresh_states.setProperty("confirmRequests", False)
    panel = select(fresh_states, 1020)
    writes = record_writes(panel)
    calls = answer("no")
    request(panel, "PREOP")
    assert calls == [] and writes == [1]


def test_request_not_sent_if_locked_while_confirming(fresh_states, monkeypatch):
    panel = select(fresh_states, 1020)
    writes = record_writes(panel)
    warnings = []

    def question(*args):
        panel.monitor._on_value("disp", 1)
        return QtWidgets.QMessageBox.Yes

    monkeypatch.setattr(QtWidgets.QMessageBox, "question", question)
    monkeypatch.setattr(QtWidgets.QMessageBox, "warning", lambda *args: warnings.append(args[2]))
    request(panel, "OP")
    assert writes == [] and len(warnings) == 1
    assert panel.PyDMEnumComboBox_state.currentText() == "SAFEOP"
    assert panel.accessLabel.text() == "LOCKED" and not panel.requestFrame.isEnabled()


def test_standalone_monitor_uses_channel_access(qtbot):
    panel = EthercatTerminalStateDoubleRow()
    qtbot.addWidget(panel)
    panel.setProperty("prefix", PREFIX)
    panel.setProperty("port", "1")
    assert panel.PyDMLabel_rbv.channel == f"ca://{PREFIX}ECAT:1:State_RBV"
    assert panel.PyDMEnumComboBox_state.channel == f"ca://{PREFIX}ECAT:1:State_SP"
    assert [channel.address for channel in panel.monitor.channels] == [
        f"ca://{PREFIX}ECAT:1:{suffix}" for _, suffix in type(panel.monitor).FIELDS
    ]
