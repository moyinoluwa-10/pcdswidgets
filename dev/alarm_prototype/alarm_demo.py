"""
Compare the status dot (colour only) with pcdswidgets' AlarmSummaryLED glyphs (colour and shape) on the same PV groups.

Run with run_demo.sh, which starts the local test IOC. Macros:
    P    test PV prefix (run_demo.sh sets it)
    PVS  optional comma-separated real PVs, shown as one more group
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from indicators import AlarmCircle  # noqa: E402
from pydm import Display  # noqa: E402
from pydm.utilities import IconFont  # noqa: E402
from pydm.widgets import PyDMEnumComboBox  # noqa: E402
from qtpy.QtCore import Qt  # noqa: E402
from qtpy.QtWidgets import QGridLayout, QGroupBox, QHBoxLayout, QLabel, QToolButton, QVBoxLayout, QWidget  # noqa: E402

from pcdswidgets.common.tools.alarm_summary_led import AlarmSummaryLED  # noqa: E402

GLYPH_SIZES = (10, 14, 16, 22)


def make_indicator(
    cls: type[AlarmSummaryLED], pvs: list[str], size: int, parent: QWidget | None = None
) -> AlarmSummaryLED:
    """An AlarmSummaryLED (or AlarmCircle) watching ``pvs`` at a fixed size."""
    indicator = cls(parent)
    indicator.setFixedSize(size, size)
    indicator.alarmChannels = pvs
    return indicator


def in_context(cls: type[AlarmSummaryLED], pvs: list[str], size: int) -> QToolButton:
    """A floor-plan-sized icon with the indicator in its top-right corner, as the home screens place it."""
    button = QToolButton()
    button.setIcon(IconFont().icon("camera"))
    button.setIconSize(button.iconSize() * 1.5)
    button.setFixedSize(48, 40)
    dot = make_indicator(cls, pvs, size, parent=button)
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
            "A + B + C": [test_pvs["A"], test_pvs["B"], test_pvs["C"]],
            "A + B + C + D": list(test_pvs.values()),
            "D + a missing PV": [test_pvs["D"], f"ca://{prefix}MISSING"],
        }
        live = [pv.strip() for pv in macros.get("PVS", "").split(",") if pv.strip()]
        if live:
            groups["Live PVs"] = live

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
        box = QGroupBox("The same PV groups, two ways (hover any indicator for its PVs)")
        grid = QGridLayout(box)
        headers = ["PVs", "Circle 10 px", *(f"Glyph {size} px" for size in GLYPH_SIZES)]
        headers += ["In context: circle", "In context: glyph 16 px", "Level"]
        for col, text in enumerate(headers):
            grid.addWidget(QLabel(f"<b>{text}</b>"), 0, col, alignment=Qt.AlignCenter)
        for row, (title, pvs) in enumerate(groups.items(), start=1):
            grid.addWidget(QLabel(title), row, 0)
            circle = make_indicator(AlarmCircle, pvs, 10)
            grid.addWidget(circle, row, 1, alignment=Qt.AlignCenter)
            for col, size in enumerate(GLYPH_SIZES, start=2):
                grid.addWidget(make_indicator(AlarmSummaryLED, pvs, size), row, col, alignment=Qt.AlignCenter)
            col = 2 + len(GLYPH_SIZES)
            grid.addWidget(in_context(AlarmCircle, pvs, 10), row, col, alignment=Qt.AlignCenter)
            grid.addWidget(in_context(AlarmSummaryLED, pvs, 16), row, col + 1, alignment=Qt.AlignCenter)
            # Every indicator in the row watches the same PVs, so any one of them gives the level.
            level = QLabel(circle.level.name)
            circle.alarmLevelChanged.connect(lambda _, label=level, c=circle: label.setText(c.level.name))
            grid.addWidget(level, row, col + 2)
        return box
