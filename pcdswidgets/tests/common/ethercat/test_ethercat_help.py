"""Toolbar help is available offline and never starts a Scan IO command."""

import pytest
from qtpy import QtCore, QtWidgets

from pcdswidgets.common.ethercat import discover
from pcdswidgets.common.ethercat.ethercat_terminal_states_stretch import EthercatTerminalStatesStretch

from .conftest import make_states


@pytest.mark.parametrize("configured", [False, True])
def test_help_is_non_modal_and_does_not_scan(qtbot, monkeypatch, configured):
    if configured:
        states = make_states(qtbot)
    else:
        states = EthercatTerminalStatesStretch()
        qtbot.addWidget(states)
        states.show()

    def unexpected_scan(*args, **kwargs):
        pytest.fail("Opening help must not start a scan")

    monkeypatch.setattr(states.runner, "start", unexpected_scan)
    monkeypatch.setattr(discover, "run_ads", unexpected_scan)
    previous_monitors = dict(states.monitors)
    assert states._help_dialog is None  # create the dialog only when requested
    assert states.helpButton.text() == "Help"
    assert states.helpButton.accessibleName() == "Scan IO help"
    assert states.helpButton.isEnabled() and not states.helpButton.icon().isNull()
    assert states.toolbarLayout.indexOf(states.helpButton) == states.toolbarLayout.indexOf(states.rediscoverButton) + 1

    states.helpButton.click()
    dialog = states._help_dialog
    assert dialog is not None
    qtbot.waitUntil(dialog.isVisible)
    assert dialog.windowTitle() == "Scan IO help"
    assert dialog.icon() == QtWidgets.QMessageBox.Information
    assert dialog.textFormat() == QtCore.Qt.RichText
    assert not dialog.isModal() and dialog.windowModality() == QtCore.Qt.NonModal
    assert states.isEnabled()  # the operator can still interact with the screen
    assert dialog.standardButtons() == QtWidgets.QMessageBox.Close
    assert dialog.textInteractionFlags() & QtCore.Qt.TextSelectableByMouse
    assert "topology up to date" in dialog.text()
    for text in (
        "saved snapshot",
        "PLC is updated",
        "Scan IO",
        "PLC update procedure",
        "periodic reminders",
        "Planned improvement",
        "automatically",
        "IOC updates",
        "scans must be started manually",
    ):
        assert text in dialog.informativeText()
    assert not states.runner.running
    assert states.monitors == previous_monitors
    dialog.button(QtWidgets.QMessageBox.Close).click()
    qtbot.waitUntil(lambda: not dialog.isVisible())
    states.teardown()


def test_help_reuses_one_dialog(qtbot):
    states = EthercatTerminalStatesStretch()
    qtbot.addWidget(states)
    states.show()
    states.helpButton.click()
    dialog = states._help_dialog
    assert dialog is not None
    qtbot.waitUntil(dialog.isVisible)

    states.helpButton.click()  # repeated clicks must not create duplicate windows
    assert states._help_dialog is dialog
    assert states.findChildren(QtWidgets.QMessageBox) == [dialog]
    dialog.close()
    qtbot.waitUntil(lambda: not dialog.isVisible())

    states.helpButton.click()  # closing it must not prevent reopening it
    qtbot.waitUntil(dialog.isVisible)
    assert states._help_dialog is dialog
    assert states.findChildren(QtWidgets.QMessageBox) == [dialog]
    dialog.close()
