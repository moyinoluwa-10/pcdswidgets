"""
The two views to compare, both driven by pcdswidgets' AlarmSummaryLED:

- AlarmSummaryLED itself: the glyphs, so each level also has its own shape (ISA-101).
- AlarmCircle: today's status dot (typhos colours): severity by colour only.

AlarmCircle only changes the drawing; the PVs, level and tooltip all come from AlarmSummaryLED.
"""

from qtpy.QtCore import QRectF
from qtpy.QtGui import QColor, QPainter, QPen

from pcdswidgets.common.tools.alarm_summary_led import AlarmLevel, AlarmSummaryLED

# Same colours as typhos.alarm.indicator_stylesheet
CIRCLE_COLORS = {
    AlarmLevel.NO_ALARM: QColor(0, 255, 0),
    AlarmLevel.MINOR: QColor(255, 255, 0),
    AlarmLevel.MAJOR: QColor(255, 0, 0),
    AlarmLevel.INVALID: QColor(255, 0, 255),
    AlarmLevel.DISCONNECTED: QColor(255, 255, 255),
}


class AlarmCircle(AlarmSummaryLED):
    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor(0, 0, 0), 1))
        painter.setBrush(CIRCLE_COLORS[self.level])
        painter.drawEllipse(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5))
