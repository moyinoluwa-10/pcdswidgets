"""SVG status glyph that shows the worst alarm state across a list of PVs."""

import enum
import json
import logging
from functools import partial

from pydm import config as pydm_config
from pydm.utilities import is_qt_designer
from pydm.widgets import PyDMSymbol
from pydm.widgets.channel import PyDMChannel
from qtpy.QtCore import Property, QEvent, QRectF, QSize, QSizeF, Signal
from qtpy.QtSvg import QSvgRenderer
from qtpy.QtWidgets import QStyle, QStyleOption, QToolTip, QWidget

from pcdswidgets.builder.designer_options import DesignerOptions
from pcdswidgets.builder.designer_widget import DesignerWidget
from pcdswidgets.icons.glyphs import DISCONNECTED, ERROR, OK, WARNING

logger = logging.getLogger(__name__)


class AlarmLevel(enum.IntEnum):
    """Same levels and ordering as ``typhos.alarm.AlarmLevel``: higher is worse."""

    NO_ALARM = 0
    MINOR = 1
    MAJOR = 2
    INVALID = 3
    DISCONNECTED = 4


# There is no INVALID glyph yet, so it shares ERROR's; the tooltip tells them apart.
_GLYPHS = {
    AlarmLevel.NO_ALARM: OK,
    AlarmLevel.MINOR: WARNING,
    AlarmLevel.MAJOR: ERROR,
    AlarmLevel.INVALID: ERROR,
    AlarmLevel.DISCONNECTED: DISCONNECTED,
}

_TOOLTIP_MAX_LINES = 12


class AlarmSummaryLED(PyDMSymbol, DesignerWidget):
    """Glyph showing the worst alarm severity across ``alarmChannels``.

    A disconnected PV counts as the worst state, so one missing PV shows the
    disconnected glyph. Hovering lists every PV that is not ``NO_ALARM``,
    worst first.

    ``alarmChannels`` takes PV addresses. Macros like ``${P}:TEMP``
    work as usual in a .ui file.
    """

    # Designer Widget handlers
    _macro_to_widget = {}
    _widget_to_macro = {}
    _widget_to_pre_template = {}

    designer_options = DesignerOptions(
        group="ECS Common Widgets",
        is_container=False,
        icon="multi_state_led_icon.png",
    )

    #: Emitted with the new ``AlarmLevel`` (as an int) when the worst level changes.
    alarmLevelChanged = Signal(int)

    def __init__(self, parent: QWidget | None = None, init_channel: str | None = None):
        self._macro_values = {}
        self._addresses: list[str] = []
        # Our own channels/PVs
        self._alarm_channels: list[PyDMChannel] = []
        self._alarm_connected: dict[str, bool] = {}
        self._alarm_severity: dict[str, int] = {}
        self._level = AlarmLevel.DISCONNECTED

        super().__init__(parent, init_channel=init_channel)

        self.setMinimumSize(QSize(10, 10))
        self.setMaximumSize(QSize(64, 64))
        self.resize(16, 16)

        self.setImageFiles(json.dumps({int(level): path for level, path in _GLYPHS.items()}))
        self.set_current_key(int(self._level))

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------
    def readAlarmChannels(self) -> list[str]:
        return list(self._addresses)

    def setAlarmChannels(self, addresses: list[str]) -> None:
        """PV addresses whose worst alarm severity is shown."""
        # Stripped and de-duplicated, keeping the given order.
        addresses = list(dict.fromkeys(filter(None, (str(a).strip() for a in addresses))))
        if addresses == self._addresses:
            return
        self._addresses = addresses
        self._rebuild_channels()

    alarmChannels = Property("QStringList", readAlarmChannels, setAlarmChannels)

    def readAlarmLevel(self) -> int:
        return int(self._level)

    # Current worst level, read-only.
    alarmLevel = Property(int, readAlarmLevel, notify=alarmLevelChanged, designable=False)

    @property
    def level(self) -> AlarmLevel:
        return self._level

    # ------------------------------------------------------------------
    # Channels
    # ------------------------------------------------------------------
    def _rebuild_channels(self) -> None:
        # Widget is alive here, so a full manual disconnect is correct.
        for channel in self._alarm_channels:
            channel.disconnect()
            self._channels.remove(channel)
        self._alarm_channels.clear()
        self._alarm_connected = dict.fromkeys(self._addresses, False)
        self._alarm_severity = dict.fromkeys(self._addresses, int(AlarmLevel.INVALID))

        # Designer stays offline unless PYDM_DESIGNER_ONLINE is set.
        if not is_qt_designer() or pydm_config.DESIGNER_ONLINE:
            for address in self._addresses:
                # PyDM disconnects partial slots itself on teardown, even when destroying.
                channel = PyDMChannel(
                    address=address,
                    connection_slot=partial(self._alarm_connection_changed, address=address),
                    severity_slot=partial(self._alarm_severity_changed, address=address),
                )
                self._alarm_channels.append(channel)
                self._channels.append(channel)
                channel.connect()

        self._update_level()

    def _alarm_connection_changed(self, connected: bool, address: str) -> None:
        self._alarm_connected[address] = connected
        self._update_level()

    def _alarm_severity_changed(self, severity: int, address: str) -> None:
        self._alarm_severity[address] = severity
        self._update_level()

    def alarm_for(self, address: str) -> AlarmLevel:
        """The level of one tracked PV (DISCONNECTED if it isn't tracked or isn't connected)."""
        address = address.strip()
        if not self._alarm_connected.get(address, False):
            return AlarmLevel.DISCONNECTED
        try:
            return AlarmLevel(self._alarm_severity[address])
        except ValueError:
            return AlarmLevel.INVALID

    def _update_level(self) -> None:
        level = max(map(self.alarm_for, self._addresses), default=AlarmLevel.DISCONNECTED)
        if level == self._level:
            return
        self._level = level
        self.set_current_key(int(level))
        self.alarmLevelChanged.emit(int(level))

    # ------------------------------------------------------------------
    # Tooltip
    # ------------------------------------------------------------------
    def summary_text(self, max_lines: int = _TOOLTIP_MAX_LINES) -> str:
        """Every PV not in NO_ALARM with its level, worst first."""
        total = len(self._addresses)
        if not total:
            return "No PVs configured"
        levels = ((self.alarm_for(address), address) for address in self._addresses)
        bad = sorted(
            ((level, address) for level, address in levels if level != AlarmLevel.NO_ALARM),
            key=lambda item: -item[0],
        )
        if not bad:
            return f"All {total} PVs OK"
        lines = [f"{address.split('://', 1)[-1]}: {level.name}" for level, address in bad[:max_lines]]
        if len(bad) > max_lines:
            lines.append(f"... and {len(bad) - max_lines} more")
        return f"{len(bad)} of {total} PVs not OK:\n" + "\n".join(lines)

    def event(self, event: QEvent) -> bool:
        # Built on hover rather than on every severity update.
        if event.type() == QEvent.ToolTip:
            text = self.summary_text()
            if self.toolTip():
                text = f"{self.toolTip()}\n{text}"
            QToolTip.showText(event.globalPos(), text, self)
            return True
        return super().event(event)

    # ------------------------------------------------------------------
    # Painting
    # ------------------------------------------------------------------
    def paintEvent(self, event) -> None:
        """Draw the current glyph centred and scaled to fit"""
        self._painter.begin(self)
        try:
            opt = QStyleOption()
            opt.initFrom(self)
            self.style().drawPrimitive(QStyle.PE_Widget, opt, self._painter, self)

            renderer = self._state_images.get(self._current_key, (None, None))[1]
            if not isinstance(renderer, QSvgRenderer):
                # Someone set non-SVG imageFiles; fall back to PyDMSymbol's drawing.
                self._painter.end()
                super().paintEvent(event)
                return

            size = QSizeF(renderer.defaultSize())
            size.scale(QSizeF(self.size()), self._aspect_ratio_mode)
            x = (self.width() - size.width()) / 2.0
            y = (self.height() - size.height()) / 2.0
            renderer.render(self._painter, QRectF(x, y, size.width(), size.height()))
        finally:
            if self._painter.isActive():
                self._painter.end()
