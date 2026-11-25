"""
Compare the status dot (colour only) with SVG glyphs (colour and shape) on the same alarm summaries.

Run with run_demo.sh, which starts the local test IOC. Macros:
    P    test PV prefix (run_demo.sh sets it)
    PVS  optional comma-separated real PVs, shown as one more summary
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from alarm_summary import AlarmSummary  # noqa: E402
from indicators import AlarmCircle, AlarmGlyph  # noqa: E402
from pydm import Display  # noqa: E402
from pydm.utilities import IconFont  # noqa: E402
from pydm.widgets import PyDMEnumComboBox  # noqa: E402
from qtpy.QtCore import Qt  # noqa: E402
from qtpy.QtWidgets import QGridLayout, QGroupBox, QHBoxLayout, QLabel, QToolButton, QVBoxLayout  # noqa: E402

GLYPH_SIZES = (10, 14, 16, 22)


def in_context(summary: AlarmSummary, indicator: type, size: int) -> QToolButton:
    """A floor-plan-sized icon with the indicator in its top-right corner, as the home screens place it."""
    button = QToolButton()
    button.setIcon(IconFont().icon("camera"))
    button.setIconSize(button.iconSize() * 1.5)
    button.setFixedSize(48, 40)
    dot = indicator(summary, size, parent=button)
    dot.move(button.width() - size - 1, 1)
    return button


class AlarmDemo(Display):
    def __init__(self, parent=None, args=None, macros=None):
        super().__init__(parent=parent, args=args, macros=macros)
        macros = macros or {}
        prefix = macros.get("P", "ALMTEST:")
        test_pvs = {name: f"ca://{prefix}{name}" for name in "ABCD"}
        groups = {
            "A": [test_pvs["A"]],
            "A + B": [test_pvs["A"], test_pvs["B"]],
            "A + B + C + D": list(test_pvs.values()),
            "D + a missing PV": [test_pvs["D"], f"ca://{prefix}MISSING"],
        }
        live = [pv.strip() for pv in macros.get("PVS", "").split(",") if pv.strip()]
        if live:
            groups["Live PVs"] = [pv if "://" in pv else f"ca://{pv}" for pv in live]
        self.summaries = [AlarmSummary(pvs, parent=self) for pvs in groups.values()]

        layout = QVBoxLayout(self)
        layout.addWidget(self.controls_box(test_pvs))
        layout.addWidget(self.compare_box(groups))
        layout.addStretch()
        self.setWindowTitle("Alarm indicator prototype")

    def ui_filename(self):
        return None

    def controls_box(self, test_pvs: dict[str, str]) -> QGroupBox:
        box = QGroupBox("Test PVs: set each one's alarm state")
        row = QHBoxLayout(box)
        for name, address in test_pvs.items():
            row.addWidget(QLabel(f"<b>{name}</b>"))
            combo = PyDMEnumComboBox(init_channel=address)
            combo.setToolTip(address.split("://", 1)[-1])
            row.addWidget(combo)
            row.addSpacing(12)
        row.addStretch()
        return box

    def compare_box(self, groups: dict[str, list[str]]) -> QGroupBox:
        box = QGroupBox("The same summaries, two ways (hover any indicator for its PVs)")
        grid = QGridLayout(box)
        headers = ["Summary of", "Circle 10 px", *(f"Glyph {size} px" for size in GLYPH_SIZES)]
        headers += ["In context: circle", "In context: glyph 16 px", "Level"]
        for col, text in enumerate(headers):
            grid.addWidget(QLabel(f"<b>{text}</b>"), 0, col, alignment=Qt.AlignCenter)
        for row, (title, summary) in enumerate(zip(groups, self.summaries, strict=True), start=1):
            grid.addWidget(QLabel(title), row, 0)
            grid.addWidget(AlarmCircle(summary, 10), row, 1, alignment=Qt.AlignCenter)
            for col, size in enumerate(GLYPH_SIZES, start=2):
                grid.addWidget(AlarmGlyph(summary, size), row, col, alignment=Qt.AlignCenter)
            col = 2 + len(GLYPH_SIZES)
            grid.addWidget(in_context(summary, AlarmCircle, 10), row, col, alignment=Qt.AlignCenter)
            grid.addWidget(in_context(summary, AlarmGlyph, 16), row, col + 1, alignment=Qt.AlignCenter)
            level = QLabel()
            summary.alarm_changed.connect(lambda _, label=level, s=summary: label.setText(s.level.name))
            level.setText(summary.level.name)
            grid.addWidget(level, row, col + 2)
        return box


intelclass = AlarmDemo
