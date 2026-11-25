"""
AlarmSummary: the worst alarm state across many PVs, with no drawing. Indicators (indicators.py) display it.

Same levels and ordering as typhos.alarm.AlarmLevel; a disconnected PV counts as the worst state.
"""

import enum
from functools import partial

from pydm.widgets.channel import PyDMChannel
from qtpy.QtCore import QObject, Signal


class AlarmLevel(enum.IntEnum):
    NO_ALARM = 0
    MINOR = 1
    MAJOR = 2
    INVALID = 3
    DISCONNECTED = 4


class AlarmSummary(QObject):
    """Watches a list of PV addresses and emits ``alarm_changed`` when their worst level changes."""

    alarm_changed = Signal(int)

    def __init__(self, channels: list[str] | None = None, parent: QObject | None = None):
        super().__init__(parent)
        self._channels: dict[str, PyDMChannel] = {}
        self._connected: dict[str, bool] = {}
        self._severity: dict[str, int] = {}
        self.level = AlarmLevel.DISCONNECTED
        if channels:
            self.set_channels(channels)

    def set_channels(self, addresses: list[str]) -> None:
        for channel in self._channels.values():
            channel.disconnect()
        self._channels.clear()
        self._connected.clear()
        self._severity.clear()
        for address in dict.fromkeys(addresses):
            self._connected[address] = False
            self._severity[address] = AlarmLevel.INVALID
            channel = PyDMChannel(
                address=address,
                connection_slot=partial(self._update_connection, address=address),
                severity_slot=partial(self._update_severity, address=address),
            )
            self._channels[address] = channel
            channel.connect()
        self._update_level()

    def channels(self) -> list[PyDMChannel]:
        return list(self._channels.values())

    def alarm_for(self, address: str) -> AlarmLevel:
        if not self._connected.get(address, False):
            return AlarmLevel.DISCONNECTED
        return AlarmLevel(self._severity.get(address, AlarmLevel.INVALID))

    def tooltip(self, max_lines: int = 12) -> str:
        """Every PV not in NO_ALARM with its level, worst first."""
        bad = sorted(
            ((self.alarm_for(address), address) for address in self._channels),
            key=lambda item: -item[0],
        )
        bad = [(level, address) for level, address in bad if level != AlarmLevel.NO_ALARM]
        if not bad:
            return f"All {len(self._channels)} PVs OK"
        lines = [f"{address.split('://', 1)[-1]}: {level.name}" for level, address in bad[:max_lines]]
        if len(bad) > max_lines:
            lines.append(f"... and {len(bad) - max_lines} more")
        return f"{len(bad)} of {len(self._channels)} PVs not OK:\n" + "\n".join(lines)

    def _update_connection(self, connected: bool, address: str) -> None:
        self._connected[address] = connected
        self._update_level()

    def _update_severity(self, severity: int, address: str) -> None:
        self._severity[address] = severity
        self._update_level()

    def _update_level(self) -> None:
        level = max((self.alarm_for(address) for address in self._channels), default=AlarmLevel.INVALID)
        if level != self.level:
            self.level = level
            self.alarm_changed.emit(int(level))
