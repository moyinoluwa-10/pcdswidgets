"""
SmarAct MCS2 screen from pcdswidgets: MotorClassicVert (the motor's main controls, with its SmarAct widgets) on
top and MotorExpertScreenSmaract (open loop, closed loop, diagnostics and config tabs) under it.

MotorClassicVert's expert button is hidden: it opens the same expert screen in its own window, and that is already
shown here.

Macros:
    MOTOR  motor PV, e.g. LAS:BTS:MCS2:01:m1
    NAME   window title (default: MOTOR)
"""

from pydm import Display
from qtpy.QtCore import Qt
from qtpy.QtWidgets import QSizePolicy, QVBoxLayout

from pcdswidgets.motion.common.motor_classic_vert import MotorClassicVert, MotorTypes
from pcdswidgets.motion.expert.motor_expert_screen_smaract import MotorExpertScreenSmaract


class SmarActScreen(Display):
    def __init__(self, parent=None, args=None, macros=None):
        super().__init__(parent=parent, args=args, macros=macros)
        macros = macros or {}
        motor = macros["MOTOR"]
        self.setWindowTitle(macros.get("NAME") or motor)

        self.motor = MotorClassicVert()
        self.motor.motor_type = MotorTypes.SMARACT
        self.motor.set_macro("MOTOR", motor)
        self.motor.PyDMShellCommand_expert.hide()
        self.expert = MotorExpertScreenSmaract()
        self.expert.set_macro("motor", motor)

        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        # Panels at natural height so the stretch below gets the spare space
        for panel in (self.motor, self.expert):
            panel.setSizePolicy(panel.sizePolicy().horizontalPolicy(), QSizePolicy.Maximum)
            layout.addWidget(panel, alignment=Qt.AlignLeft)
        layout.addStretch()
        self.setLayout(layout)

    def ui_filename(self):
        return None
