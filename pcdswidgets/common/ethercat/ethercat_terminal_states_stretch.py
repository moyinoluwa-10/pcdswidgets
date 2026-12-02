"""Module for EthercatTerminalStatesStretch"""
# Originally generated from jinja template ui_main_widget.j2
# This file can be safely edited to change the runtime behavior of the widget.

from __future__ import annotations

import functools
from datetime import datetime
from html import escape
from pathlib import Path

from qtpy import QtCore, QtGui, QtWidgets
from qtpy.QtCore import Qt

from pcdswidgets.builder.designer_options import DesignerOptions
from pcdswidgets.builder.icon_options import IconOptions
from pcdswidgets.common.ethercat import discover
from pcdswidgets.common.ethercat.constants import LINK_ENUM, STATE_ENUM, to_bool
from pcdswidgets.common.ethercat.discovery_runner import DiscoveryRunner
from pcdswidgets.common.ethercat.model import (
    H_OK,
    HEALTHS,
    LOCKED,
    SHOW_ALL,
    GroupSummary,
    Node,
    access_tooltip,
    build_tree,
    is_bad_link,
    is_not_op,
    load_discovery,
    matches,
)
from pcdswidgets.common.ethercat.monitor import TerminalMonitor, release_monitors, session_read_only
from pcdswidgets.common.ethercat.style import (
    FAULT_RED,
    LOCK_COLORS,
    MUTED_GREY,
    dot_pixmap,
    lock_pixmap,
    status_stylesheet,
)
from pcdswidgets.generated.common.ethercat.ethercat_terminal_states_stretch_base import (
    EthercatTerminalStatesStretchBase,
)

try:
    from qtpy.QtCore import pyqtProperty
except ImportError:
    from qtpy.QtCore import Property as pyqtProperty  # type: ignore

COL_NAME, COL_PORT, COL_STATE, COL_LINK, COL_ACCESS = range(5)
ROLE_PORT = Qt.UserRole + 1


def _set_foreground(item, col, color):
    """Tree text colour; None clears it so the theme's text colour applies."""
    item.setData(col, Qt.ForegroundRole, QtGui.QBrush(color) if color is not None else None)


def _expand_parents(item):
    """Expand every ancestor of a tree item so it is visible."""
    parent = item.parent()
    while parent is not None:
        parent.setExpanded(True)
        parent = parent.parent()


class EthercatTerminalStatesStretch(EthercatTerminalStatesStretchBase):
    """
    Every EtherCAT terminal of one PLC as a tree, with status roll-up and a state panel.

    Designer properties: ``plc`` (host used for discovery, e.g. ``plc-sds-raptor``),
    ``prefix`` (IOC prefix incl. trailing colon, e.g. ``PLC:ICL:IOC:``),
    ``discoveryFile`` (read-only discovery JSON, default ``~/.cache/ecat-states/<plc>.json``)
    and ``confirmRequests``. The terminal list is re-read with the Scan IO button
    (``ads read-ecat-topology``, needs ads-actions; the EtherCAT master's AMS Net ID is
    resolved by ads-actions).

    Every group / Port row and every junction terminal shows the worst status below
    it (grey dot = OK, red = not OP / link not OK / state flag, dashed ring =
    disconnected). Selecting a terminal shows an :class:`EthercatTerminalStateDoubleRow`.
    """

    designer_options = DesignerOptions(
        group="ECS Common Ethercat",
        is_container=False,
        icon=IconOptions.NONE,
    )

    def __init__(self, parent: QtWidgets.QWidget | None = None):
        super().__init__(parent)
        self._plc = ""
        self._prefix = ""
        self._discovery_file = ""
        self._confirm = True
        self._help_dialog: QtWidgets.QMessageBox | None = None

        self.monitors: dict[int, TerminalMonitor] = {}
        self.terminal_items: dict[int, QtWidgets.QTreeWidgetItem] = {}
        self.meta: dict = {}
        self.runner = DiscoveryRunner(self)
        self.runner.finished.connect(self._on_discovery_finished)
        self.runner.failed.connect(self._on_discovery_failed)
        # PV updates arrive through each monitor's ``changed`` signal; a burst of them is
        # repainted once (single shot, started by the first change: no polling).
        self._repaint_timer = QtCore.QTimer(self, singleShot=True, interval=150)
        self._repaint_timer.timeout.connect(self.repaint_status)
        # Properties can arrive in any order (designer, .ui, code): reload once they settle.
        self._reload_timer = QtCore.QTimer(self, singleShot=True, interval=0)
        self._reload_timer.timeout.connect(self.reload)

        self.setStyleSheet(status_stylesheet())  # ecatStatus rules only, never the theme
        self._setup_widgets()
        # Release the PV connections even when the widget is deleted without a closeEvent
        # (embedded in a screen that goes away). ``self.monitors`` is never rebound.
        self.destroyed.connect(functools.partial(release_monitors, self.monitors))
        app = QtWidgets.QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(functools.partial(release_monitors, self.monitors))
        self.reload()

    # ----------------------------------------------------------- properties
    def _prop_changed(self):
        self._reload_timer.start()

    def get_plc(self) -> str:
        """PLC host name used for discovery, e.g. plc-sds-raptor."""
        return self._plc

    def set_plc(self, value: str) -> None:
        if value != self._plc:
            self._plc = str(value).strip()
            self._prop_changed()

    plc = pyqtProperty(str, get_plc, set_plc)

    def get_prefix(self) -> str:
        """IOC PV prefix including the trailing colon, e.g. PLC:ICL:IOC:."""
        return self._prefix

    def set_prefix(self, value: str) -> None:
        if value != self._prefix:
            self._prefix = str(value).strip()
            self._prop_changed()

    prefix = pyqtProperty(str, get_prefix, set_prefix)

    def get_discovery_file(self) -> str:
        """Discovery JSON or a directory for <dir>/<plc>.json (default ~/.cache/ecat-states); written by Scan IO."""
        return self._discovery_file

    def set_discovery_file(self, value: str) -> None:
        if value != self._discovery_file:
            self._discovery_file = str(value).strip()
            self._prop_changed()

    discoveryFile = pyqtProperty(str, get_discovery_file, set_discovery_file)

    def get_confirm_requests(self) -> bool:
        """Ask for confirmation before writing State_SP (default True)."""
        return self._confirm

    def set_confirm_requests(self, value: bool) -> None:
        self._confirm = to_bool(value)
        self.terminalWidget.setProperty("confirmRequests", self._confirm)

    confirmRequests = pyqtProperty(bool, get_confirm_requests, set_confirm_requests)

    # ---------------------------------------------------------------- set up
    def _setup_widgets(self):
        tree = self.terminalTree
        header = tree.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(COL_NAME, QtWidgets.QHeaderView.Stretch)
        for col in (COL_PORT, COL_STATE, COL_LINK, COL_ACCESS):
            header.setSectionResizeMode(col, QtWidgets.QHeaderView.Fixed)
        header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        tree.installEventFilter(self)
        tree.currentItemChanged.connect(self._on_current_item_changed)

        self.showCombo.currentIndexChanged.connect(self._on_filter_changed)
        self.filterEdit.textChanged.connect(self._on_filter_changed)
        self.expandButton.clicked.connect(tree.expandAll)
        self.collapseButton.clicked.connect(lambda: tree.collapseAll())
        self.rediscoverButton.clicked.connect(self.rediscover)
        self.helpButton.setIcon(self.style().standardIcon(QtWidgets.QStyle.SP_DialogHelpButton))
        self.helpButton.clicked.connect(self._show_help)
        self._make_icons()
        self._update_column_widths()

    def eventFilter(self, obj, event):
        if obj is self.terminalTree and event.type() == QtCore.QEvent.FontChange:
            self._make_icons()
            self._update_column_widths()
            self._schedule_repaint()
        return super().eventFilter(obj, event)

    def _make_icons(self):
        size = max(10, int(self.terminalTree.fontMetrics().height() * 0.7))
        self.terminalTree.setIconSize(QtCore.QSize(size, size))
        self._dots = {h: QtGui.QIcon(dot_pixmap(h, size)) for h in HEALTHS}
        self._locks = {access: QtGui.QIcon(lock_pixmap(access, size)) for access in LOCK_COLORS}

    def _update_column_widths(self):
        """Fixed columns sized from the enum strings so zooming never clips them."""
        tree = self.terminalTree
        metrics = QtGui.QFontMetrics(tree.font())
        header_metrics = QtGui.QFontMetrics(tree.header().font())

        def width(strings, header_text):
            text_w = max(metrics.horizontalAdvance(s) for s in strings)
            return max(text_w, header_metrics.horizontalAdvance(header_text)) + 12

        ports = [str(port) for port in self.monitors] or ["0000"]
        tree.setColumnWidth(COL_PORT, width(ports, "Port"))
        tree.setColumnWidth(COL_STATE, width(STATE_ENUM + ("UNKNOWN", "DISCONNECTED", "ALL OP", "88 NOT OP"), "State"))
        tree.setColumnWidth(COL_LINK, width(LINK_ENUM + ("DISCONNECTED", "ALL OK", "88 NOT OK"), "Link"))
        header_item = tree.headerItem()
        header_item.setText(COL_ACCESS, "")
        header_item.setIcon(COL_ACCESS, self._locks[LOCKED])
        header_item.setToolTip(
            COL_ACCESS, "Access: open lock = EDITABLE (State_SP.DISP == 0 and DISA != DISV), closed lock = LOCKED"
        )
        tree.setColumnWidth(COL_ACCESS, tree.iconSize().width() + 22)

    # ------------------------------------------------------------------- help
    @QtCore.Slot()
    def _show_help(self):
        """Show reusable, non-modal guidance; never starts a scan or changes the IOC."""
        if self._help_dialog is None:
            dialog = QtWidgets.QMessageBox(self)
            dialog.setWindowTitle("Scan IO help")
            dialog.setIcon(QtWidgets.QMessageBox.Information)
            dialog.setTextFormat(Qt.RichText)
            dialog.setText("<b>Keep the scanned IO topology up to date</b>")
            dialog.setInformativeText(
                "<p>The scanned IO is a saved snapshot of the PLC topology. "
                "If the PLC is updated without rerunning <b>Scan IO</b> for this GUI, "
                "the displayed topology can become out of date.</p>"
                "<p><b>Recommended practice</b></p>"
                "<ul>"
                "<li>Make rerunning <b>Scan IO</b> for this GUI part of your PLC update procedure.</li>"
                "<li>Consider scheduling periodic reminders to rerun <b>Scan IO</b> "
                "to keep the topology up to date.</li>"
                "</ul>"
                "<p><b>Planned improvement:</b> We plan to refresh the topology automatically "
                "with IOC updates. For now, scans must be started manually.</p>"
            )
            dialog.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
            dialog.setStandardButtons(QtWidgets.QMessageBox.Close)
            dialog.setWindowModality(Qt.NonModal)
            self._help_dialog = dialog
        self._help_dialog.show()
        self._help_dialog.raise_()
        self._help_dialog.activateWindow()

    # -------------------------------------------------------------- discovery
    def _title(self) -> str:
        return f"EtherCAT Terminal States - {self._plc or 'set the plc property'}"

    def discovery_target(self) -> Path:
        """
        Where the discovery file is read from and written to.

        ``discoveryFile`` may be a file or a directory (then ``<dir>/<plc>.json``);
        empty means ``~/.cache/ecat-states/<plc>.json``.
        """
        return discover.resolve_output(self._discovery_file or None, self._plc or "unknown")

    def _write_target(self) -> Path:
        """The discovery target, or the user cache if the target location is not writable."""
        return discover.writable_output(self.discovery_target(), self._plc or "unknown")

    def _update_scan_timestamp(self, path: Path | None = None):
        """Show the saved scan time, or explicitly fall back to the file modification time."""
        self.lastScanLabel.setText("Last scanned: not available")
        self.lastScanLabel.setToolTip("No Scan IO results loaded.")
        if path is None:
            return
        try:
            timestamp = datetime.fromisoformat(self.meta.get("generated", ""))
            caption = "Last scanned"
            source = "Scan time recorded in the loaded results file."
        except (TypeError, ValueError):
            try:
                timestamp = datetime.fromtimestamp(path.stat().st_mtime).astimezone()
            except (OSError, OverflowError, ValueError):
                self.lastScanLabel.setToolTip(f"Scan timestamp and file modification time unavailable.\n{path}")
                return
            caption = "File updated"
            source = "Scan timestamp missing or invalid; showing the file modification time instead."
        self.lastScanLabel.setText(f"{caption}: {timestamp.isoformat(sep=' ', timespec='seconds')}")
        self.lastScanLabel.setToolTip(f"{source}\n{path}")

    def reload(self):
        """(Re)load the discovery file and (re)connect every terminal. Never runs a discovery itself."""
        self._reload_timer.stop()
        self.DeviceName.setText(self._title())
        self._update_scan_timestamp()
        ads = discover.find_ads()
        self.rediscoverButton.setEnabled(bool(self._plc) and ads is not None and not self.runner.running)
        if ads is None:
            self.rediscoverButton.setToolTip(discover.ads_unavailable_message())
        if not self._plc and not self._discovery_file:
            self._show_message("Set the plc and prefix properties (and optionally discoveryFile).")
            return
        target = self.discovery_target()
        candidates = [p for p in {target, self._write_target()} if p.is_file()]
        if not candidates:
            self._explain_missing(target, ads)
            return
        newest = max(candidates, key=lambda f: f.stat().st_mtime)
        try:
            self.meta, terminals = load_discovery(newest)
        except Exception as ex:
            self._show_message(f"Could not read {newest}: {ex}")
            return
        self.meta["_path"] = str(newest)
        self._build(terminals)
        self._update_scan_timestamp(newest)
        if ads is None:  # _build sets the normal scan tooltip; keep the unavailable reason visible.
            self.rediscoverButton.setToolTip(discover.ads_unavailable_message())

    def _explain_missing(self, target: Path, ads: str | None):
        """No discovery file yet: say how to create one. Discovery only ever runs when the user asks."""
        output = self._write_target()
        where = str(output) + ("" if output == target else f" ({target.parent} is not writable)")
        cli = f"python -m pcdswidgets.common.ethercat.discover {self._plc or '<plc>'} -o {target}"
        if self.runner.running:
            self._show_message(f"Creating {where} (read-only discovery)...")
        elif not self._plc:
            self._show_message(f"No discovery file at {target}. Set the plc property to discover the terminals.")
        elif ads is None:
            self._show_message(
                f"No discovery file at {target}. {discover.ads_unavailable_message()} Then press Scan IO, or run: {cli}"
            )
        else:
            self._show_message(f"No discovery file at {target}. Press Scan IO to create {where}, or run: {cli}")

    @QtCore.Slot()  # clicked(bool) calls it without arguments; a bound method, never a lambda over self
    def rediscover(self):
        """Run the read-only discovery (ads read-ecat-topology) in the background. User action only."""
        output = self._write_target()
        if not self.runner.start(self._plc, output):
            return
        self.rediscoverButton.setEnabled(False)
        self.rediscoverButton.setText("Scanning IO...")
        if not self.monitors:  # nothing loaded yet: show progress in the tree
            self._show_message(f"Creating {output} (read-only discovery)...")

    def _discovery_ended(self):
        self.rediscoverButton.setEnabled(True)
        self.rediscoverButton.setText("Scan IO")

    def _on_discovery_finished(self, _output: Path):
        self._discovery_ended()
        self.reload()

    def _on_discovery_failed(self, detail: str):
        self._discovery_ended()
        if not self.monitors:  # still nothing loaded: restore the explanation in the tree
            self.reload()
        dialog = QtWidgets.QMessageBox(self)
        dialog.setWindowTitle("Scan IO failed")
        dialog.setIcon(QtWidgets.QMessageBox.Warning)
        dialog.setTextFormat(Qt.RichText)
        dialog.setText(
            f'<b style="color: {FAULT_RED.name()};">Scan IO failed</b><br>'
            f"Could not read the EtherCAT topology from <b>{escape(self._plc)}</b>."
        )
        dialog.setInformativeText(
            "<p><b>Check the following:</b></p>"
            "<ul>"
            "<li>The PLC is online and reachable on the network.</li>"
            "<li>An ADS route exists between this computer and the target PLC.</li>"
            "<li>The installed <b>ads-actions</b> version is compatible with this screen, "
            "especially if it was recently updated.</li>"
            "</ul>"
            "<p>Open <b>Show Details</b> for the command error. "
            "If you need assistance, contact a <b>TwinCAT SME</b>.</p>"
        )
        # Keep command output literal and copyable, even if it contains HTML-like text.
        dialog.setDetailedText(detail)
        dialog.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        dialog.setStandardButtons(QtWidgets.QMessageBox.Ok)
        dialog.exec_()
        dialog.deleteLater()

    def _show_message(self, text: str):
        self.teardown()
        self.terminalTree.clear()
        item = QtWidgets.QTreeWidgetItem([text])
        _set_foreground(item, COL_NAME, MUTED_GREY)
        self.terminalTree.addTopLevelItem(item)
        self.repaint_status()

    # ------------------------------------------------------------------- build
    def _build(self, terminals):
        self.teardown()
        tree = self.terminalTree
        tree.clear()
        for t in terminals:
            monitor = TerminalMonitor(t, self._prefix, self)
            monitor.changed.connect(self._schedule_repaint)
            self.monitors[t.port] = monitor

        for node in build_tree(terminals):
            tree.addTopLevelItem(self._make_item(node))
        tree.collapseAll()  # default: top-level groups only (each carries its status)
        self._update_column_widths()

        generated = self.meta.get("generated", "")
        try:
            generated = datetime.fromisoformat(generated).strftime("%Y-%m-%d %H:%M")
        except (TypeError, ValueError):
            pass
        sources = " + ".join(s.split()[1] for s in self.meta.get("sources", []) if " " in s)
        info = (
            f"{self.meta.get('plc', self._plc)}: {len(terminals)} terminals, discovered "
            f"{generated} ({sources or 'ads-actions'})\n{self.meta.get('_path', '')}\n"
            f"PVs {self._prefix}ECAT:<port>:State_RBV / Link_RBV / State_SP"
        )
        self.DeviceName.setToolTip(info)
        self.rediscoverButton.setToolTip(
            "Re-run the read-only ads-actions discovery (read-ecat-topology)\n\nLast discovery: " + info
        )
        for monitor in self.monitors.values():
            monitor.connect_channels()
        self.repaint_status()

    def _make_item(self, node: Node) -> QtWidgets.QTreeWidgetItem:
        item = QtWidgets.QTreeWidgetItem()
        if node.kind == "terminal":
            t = node.terminal
            item.setText(COL_NAME, node.label)  # short name; the full TwinCAT name is in the tooltip
            item.setData(COL_NAME, ROLE_PORT, t.port)
            item.setText(COL_PORT, str(t.port))
            self.terminal_items[t.port] = item
        else:
            count = node.count_terminals()
            item.setText(COL_NAME, f"{node.label} ({count})")
            item.setToolTip(COL_NAME, f"{node.tooltip}\n{count} terminal{'s' if count != 1 else ''}")
        for child in node.children:
            item.addChild(self._make_item(child))
        return item

    def teardown(self):
        """Disconnect every PV (the terminal panel first: it shares the monitors' connections)."""
        try:
            self.terminalWidget.disconnect_channels()
        except RuntimeError:  # already deleted
            pass
        monitors = list(self.monitors.values())
        release_monitors(self.monitors)
        for monitor in monitors:
            monitor.deleteLater()
        self.terminal_items.clear()
        self._show_detail(None)

    def closeEvent(self, event):
        self.teardown()
        super().closeEvent(event)

    # ------------------------------------------------------------------ repaint
    def _schedule_repaint(self):
        if not self._repaint_timer.isActive():
            self._repaint_timer.start()

    def repaint_status(self):
        """
        Repaint every row from the monitors' latest PV values (colours, dots, roll-ups),
        then reapply the filter. Reads nothing from the IOC. Not ``repaint``: that is
        QWidget's own paint method.
        """
        tree = self.terminalTree
        bold = QtGui.QFont(tree.font())
        bold.setBold(True)
        for index in range(tree.topLevelItemCount()):
            self._repaint_item(tree.topLevelItem(index), bold)
        self.apply_filter()

    def _repaint_item(self, item, bold) -> list[TerminalMonitor]:
        """Repaint one row (recursively); return the monitors below it."""
        below = []
        for index in range(item.childCount()):
            below += self._repaint_item(item.child(index), bold)
        port = item.data(COL_NAME, ROLE_PORT)
        if port is not None and port in self.monitors:
            monitor = self.monitors[port]
            self._paint_terminal(item, monitor, below)
            return [monitor] + below
        if below:
            self._paint_group(item, GroupSummary.of(below), bold)
        return below

    def _paint_terminal(self, item, monitor, below=()):
        """
        One terminal row. State/Link text = the terminal's own values; the dot of a
        junction terminal (EP9128, EK1122, ...) also rolls up everything downstream of it.
        """
        health = max([monitor.health] + [m.health for m in below])
        item.setIcon(COL_NAME, self._dots[health])
        t = monitor.terminal
        tip = f"{t.name}\nType {t.type or '-'}\n{monitor.base}"
        if below:
            bad = sum(m.health != H_OK for m in below)
            tip += f"\n\nDownstream: {len(below)} terminal{'s' if len(below) != 1 else ''}, " + (
                f"{bad} not OK (dot shows the worst status below)" if bad else "all OK"
            )
        item.setToolTip(COL_NAME, tip)
        for col, text, bad in (
            (COL_STATE, monitor.state_text, is_not_op(monitor) or bool(monitor.state_flags)),  # e.g. OP + ERROR
            (COL_LINK, monitor.link_text, is_bad_link(monitor)),
        ):
            item.setText(col, text if text is not None else "DISCONNECTED")
            _set_foreground(item, col, MUTED_GREY if text is None else FAULT_RED if bad else None)
        access, reasons = monitor.access
        item.setIcon(COL_ACCESS, self._locks[access])
        item.setToolTip(COL_ACCESS, access_tooltip(access, reasons, session_read_only()))
        flags = monitor.state_flags
        flag_text = "flags: " + (" + ".join(flags) if flags else "none") if flags is not None else ""
        item.setToolTip(
            COL_STATE, "\n".join(filter(None, [monitor.state_text, flag_text, f"{monitor.base}:State_RBV"]))
        )
        item.setToolTip(
            COL_LINK, "\n".join(filter(None, [monitor.link_detail or monitor.link_text, f"{monitor.base}:Link_RBV"]))
        )

    def _paint_group(self, item, summary: GroupSummary, bold):
        item.setIcon(COL_NAME, self._dots[summary.worst])
        item.setFont(COL_NAME, bold)
        item.setToolTip(COL_STATE, summary.state_tooltip)
        for col, text, good in (
            (COL_STATE, summary.state_text, not summary.not_op),
            (COL_LINK, summary.link_text, not summary.bad_link),
        ):
            item.setText(col, text)
            _set_foreground(item, col, MUTED_GREY if summary.disconnected else None if good else FAULT_RED)
        item.setIcon(COL_ACCESS, self._locks[summary.access])
        item.setToolTip(COL_ACCESS, f"{summary.editable} of {summary.total} terminals editable")

    # ------------------------------------------------------------------ filter
    def _filter_active(self) -> bool:
        return self.showCombo.currentIndex() != SHOW_ALL or bool(self.filterEdit.text().strip())

    def _on_filter_changed(self, *_args):
        """Expand to reveal matches, or collapse back (keeping the selection visible) when cleared."""
        self.apply_filter()
        tree = self.terminalTree
        if self._filter_active():
            tree.expandAll()  # rows filtered out stay hidden
            return
        tree.collapseAll()
        current = tree.currentItem()
        if current is not None:
            _expand_parents(current)
            tree.scrollToItem(current)

    def apply_filter(self):
        mode = self.showCombo.currentIndex()
        text = self.filterEdit.text().strip().lower()
        tree = self.terminalTree
        for index in range(tree.topLevelItemCount()):
            self._filter_item(tree.topLevelItem(index), mode, text)

    def _filter_item(self, item, mode, text) -> bool:
        child_visible = False
        for index in range(item.childCount()):
            child_visible |= self._filter_item(item.child(index), mode, text)
        port = item.data(COL_NAME, ROLE_PORT)
        if port is not None and port in self.monitors:
            visible = child_visible or matches(self.monitors[port], mode, text)
        elif item.childCount():
            visible = child_visible
        else:
            visible = True  # message rows
        item.setHidden(not visible)
        return visible

    # ------------------------------------------------------------------ detail
    def select_terminal(self, port: int) -> bool:
        """Select a terminal by port (expands its parents); False if it is not in the tree."""
        item = self.terminal_items.get(port)
        if item is None:
            return False
        _expand_parents(item)
        self.terminalTree.setCurrentItem(item)
        self.terminalTree.scrollToItem(item)
        return True

    def _on_current_item_changed(self, current, _previous):
        port = current.data(COL_NAME, ROLE_PORT) if current is not None else None
        self._show_detail(self.monitors.get(port))

    def _show_detail(self, monitor: TerminalMonitor | None):
        """Show the selected terminal in the panel, through its existing monitor (no second subscription)."""
        widget = self.terminalWidget
        if monitor is None:
            widget.disconnect_channels()
            widget.setVisible(False)
            self.detailPlaceholder.setVisible(True)
            return
        widget.setProperty("confirmRequests", self._confirm)
        widget.set_monitor(monitor, self._prefix)
        self.detailPlaceholder.setVisible(False)
        widget.setVisible(True)
