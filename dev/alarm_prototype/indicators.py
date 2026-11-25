"""
Two views of one AlarmSummary, to compare:

- AlarmCircle: today's status dot (typhos colours): severity by colour only.
- AlarmGlyph: pcdswidgets' SvgMultiStateLED glyphs, so each level also has its own shape (ISA-101).

Hovering either shows the summary's tooltip.
"""

from alarm_summary import AlarmLevel, AlarmSummary
from qtpy.QtCore import QEvent, QRectF, QSizeF, Qt
from qtpy.QtGui import QColor, QPainter, QPen
from qtpy.QtSvg import QSvgRenderer
from qtpy.QtWidgets import QToolTip, QWidget

from pcdswidgets.icons.glyphs import DISCONNECTED, ERROR, OK, WARNING

# Same colours as typhos.alarm.indicator_stylesheet
CIRCLE_COLORS = {
    AlarmLevel.NO_ALARM: QColor(0, 255, 0),
    AlarmLevel.MINOR: QColor(255, 255, 0),
    AlarmLevel.MAJOR: QColor(255, 0, 0),
    AlarmLevel.INVALID: QColor(255, 0, 255),
    AlarmLevel.DISCONNECTED: QColor(255, 255, 255),
}

# There is no INVALID glyph yet: it shares ERROR's (open question)
GLYPHS = {
    AlarmLevel.NO_ALARM: OK,
    AlarmLevel.MINOR: WARNING,
    AlarmLevel.MAJOR: ERROR,
    AlarmLevel.INVALID: ERROR,
    AlarmLevel.DISCONNECTED: DISCONNECTED,
}


class AlarmIndicator(QWidget):
    """Repaints when the summary changes and shows its tooltip on hover."""

    def __init__(self, summary: AlarmSummary, size: int = 10, parent: QWidget | None = None):
        super().__init__(parent)
        self.summary = summary
        self.setFixedSize(size, size)
        summary.alarm_changed.connect(self.update)

    def event(self, event) -> bool:
        if event.type() == QEvent.ToolTip:
            QToolTip.showText(event.globalPos(), self.summary.tooltip(), self)
            return True
        return super().event(event)


class AlarmCircle(AlarmIndicator):
    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor(0, 0, 0), 1))
        painter.setBrush(CIRCLE_COLORS[self.summary.level])
        painter.drawEllipse(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5))


class AlarmGlyph(AlarmIndicator):
    _renderers: dict[str, QSvgRenderer] = {}

    @classmethod
    def renderer(cls, path: str) -> QSvgRenderer:
        """One renderer per glyph file, shared by every indicator (made after the QApplication)."""
        if path not in cls._renderers:
            cls._renderers[path] = QSvgRenderer(path)
        return cls._renderers[path]

    def paintEvent(self, event) -> None:
        renderer = self.renderer(GLYPHS[self.summary.level])
        # Centred and scaled to fit, keeping the glyph's aspect ratio (as SvgMultiStateLED does)
        size = QSizeF(renderer.defaultSize())
        size.scale(QSizeF(self.size()), Qt.KeepAspectRatio)
        x = (self.width() - size.width()) / 2
        y = (self.height() - size.height()) / 2
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        renderer.render(painter, QRectF(x, y, size.width(), size.height()))
