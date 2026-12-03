"""PV subscriptions are opened, shared, and released without real Channel Access."""

from qtpy import QtCore

from pcdswidgets.common.ethercat.ethercat_terminal_state_double_row import EthercatTerminalStateDoubleRow

from .conftest import OFFLINE, PREFIX, make_states, select


def delete_now(widget):
    widget.deleteLater()
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)


def test_panel_shares_the_tree_monitor(states):
    panel = select(states, 1020)
    assert panel.monitor is states.monitors[1020] and panel._owned == []
    select(states, 1001)
    assert panel.monitor is states.monitors[1001]
    assert all(OFFLINE.is_open(channel) for channel in states.monitors[1020].channels)


def test_every_monitor_channel_is_opened(states):
    channels = [channel for monitor in states.monitors.values() for channel in monitor.channels]
    assert len(channels) == 85 * 8
    assert all(OFFLINE.is_open(channel) for channel in channels)


def test_tree_releases_channels_when_deleted_without_close(qapp):
    states = make_states()
    panel = select(states, 1020)
    channels = [channel for monitor in states.monitors.values() for channel in monitor.channels]
    channels += panel.PyDMLabel_rbv.channels() + panel.PyDMEnumComboBox_state.channels()
    assert len(channels) == 85 * 8 + 2 and all(OFFLINE.is_open(channel) for channel in channels)
    delete_now(states)
    assert not any(OFFLINE.is_open(channel) for channel in channels)


def test_standalone_panel_releases_its_own_monitor(qapp):
    panel = EthercatTerminalStateDoubleRow()
    panel.setProperty("prefix", PREFIX)
    panel.setProperty("port", "7")
    channels = list(panel.monitor.channels)
    assert panel._owned == [panel.monitor] and all(OFFLINE.is_open(channel) for channel in channels)
    panel.setProperty("port", "8")
    assert not any(OFFLINE.is_open(channel) for channel in channels)
    channels = list(panel.monitor.channels)
    delete_now(panel)
    assert not any(OFFLINE.is_open(channel) for channel in channels)
