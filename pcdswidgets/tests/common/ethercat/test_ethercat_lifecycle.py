"""PV subscriptions are opened, shared, and released without real Channel Access."""

from qtpy import QtCore

from pcdswidgets.common.ethercat.ethercat_terminal_state_double_row import EthercatTerminalStateDoubleRow

from .conftest import OFFLINE, PREFIX, delete_pending, make_states, select


def delete_now(widget):
    widget.deleteLater()
    delete_pending()


def panel_channels(panel):
    """Channels of the panel's own PyDM widgets (State_RBV label, State_SP combo box)."""
    return panel.PyDMLabel_rbv.channels() + panel.PyDMEnumComboBox_state.channels()


def make_panel(port):
    panel = EthercatTerminalStateDoubleRow()
    panel.setProperty("prefix", PREFIX)
    panel.setProperty("port", port)
    return panel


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


def test_tree_releases_channels_when_deleted_without_close(deleted_by_test):
    states = make_states()
    deleted_by_test(states)
    panel = select(states, 1020)
    channels = [channel for monitor in states.monitors.values() for channel in monitor.channels]
    channels += panel_channels(panel)
    assert len(channels) == 85 * 8 + 2 and all(OFFLINE.is_open(channel) for channel in channels)
    delete_now(states)
    assert not any(OFFLINE.is_open(channel) for channel in channels)


def test_tree_releases_panel_channels_and_reopens_them(fresh_states):
    panel = select(fresh_states, 1020)
    channels = panel_channels(panel)
    assert len(channels) == 2 and all(OFFLINE.is_open(channel) for channel in channels)
    fresh_states.terminalTree.setCurrentItem(None)  # nothing selected: the panel is released
    assert not any(OFFLINE.is_open(channel) for channel in channels)
    select(fresh_states, 1020)  # the same terminal again: same addresses, reopened
    assert panel_channels(panel) == channels and all(OFFLINE.is_open(channel) for channel in channels)
    fresh_states.teardown()
    assert not any(OFFLINE.is_open(channel) for channel in channels)


def test_standalone_panel_releases_its_own_monitor(deleted_by_test):
    panel = make_panel("7")
    deleted_by_test(panel)
    channels = list(panel.monitor.channels) + panel_channels(panel)
    assert panel._owned == [panel.monitor] and all(OFFLINE.is_open(channel) for channel in channels)
    panel.setProperty("port", "8")
    assert not any(OFFLINE.is_open(channel) for channel in channels)
    channels = list(panel.monitor.channels) + panel_channels(panel)
    assert len(channels) == 8 + 2 and all(OFFLINE.is_open(channel) for channel in channels)
    delete_now(panel)
    assert not any(OFFLINE.is_open(channel) for channel in channels)


def test_closing_a_standalone_panel_releases_and_showing_reopens(qtbot):
    panel = make_panel("7")
    qtbot.addWidget(panel)
    panel.show()
    channels = list(panel.monitor.channels) + panel_channels(panel)
    panel.close()  # before any deletion
    assert panel.monitor is None and panel._owned == []
    assert not any(OFFLINE.is_open(channel) for channel in channels)
    panel.show()
    reopened = list(panel.monitor.channels) + panel_channels(panel)
    assert len(reopened) == 8 + 2 and all(OFFLINE.is_open(channel) for channel in reopened)


def test_deleted_widgets_do_not_accumulate_quit_handlers(deleted_by_test):
    app = QtCore.QCoreApplication.instance()
    before = app.receivers(app.aboutToQuit)
    for port in ("7", "8", "9"):
        delete_now(make_panel(port))
    states = make_states(fed=False)
    deleted_by_test(states)
    delete_now(states)
    assert app.receivers(app.aboutToQuit) == before
