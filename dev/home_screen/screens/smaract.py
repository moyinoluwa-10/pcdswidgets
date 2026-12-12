"""
SmarAct MCS2 screen: pcdswidgets' MotorClassicVert with its SmarAct widgets (status LEDs, amplifier).

Its expert button opens MotorExpertScreenSmaract (open loop, closed loop, diagnostics and config tabs) in its own
window, through ``pcdswidgets-show``.

Macros:
    MOTOR  motor PV, e.g. LAS:BTS:MCS2:01:m1
    NAME   title (default: MOTOR)
"""

from pydm import Display
from qtpy.QtCore import Qt
from qtpy.QtWidgets import QLabel, QVBoxLayout

from pcdswidgets.motion.common.motor_classic_vert import MotorClassicVert, MotorTypes


class SmarActScreen(Display):
    def __init__(self, parent=None, args=None, macros=None):
        super().__init__(parent=parent, args=args, macros=macros)
        macros = macros or {}
        name = macros.get("NAME") or macros["MOTOR"]
        self.setWindowTitle(name)

        self.motor = MotorClassicVert()
        self.motor.motor_type = MotorTypes.SMARACT
        self.motor.set_macro("MOTOR", macros["MOTOR"])

        title = QLabel(name)
        title.setStyleSheet("font-weight: bold")
        layout = QVBoxLayout()
        layout.addWidget(title)
        layout.addWidget(self.motor, alignment=Qt.AlignLeft)
        layout.addStretch()
        layout.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.setLayout(layout)

    def ui_filename(self):
        return None
