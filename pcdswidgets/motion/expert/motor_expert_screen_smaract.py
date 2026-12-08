"""Module for MotorExpertScreenSmaract"""
# Originally generated from jinja template ui_main_widget.j2
# This file can be safely edited to change the runtime behavior of the widget.

from pcdswidgets.builder.designer_options import DesignerOptions
from pcdswidgets.builder.icon_options import IconOptions
from pcdswidgets.generated.motion.expert.motor_expert_screen_smaract_base import MotorExpertScreenSmaractBase


class MotorExpertScreenSmaract(MotorExpertScreenSmaractBase):
    designer_options = DesignerOptions(
        group="ECS Motion Expert",
        is_container=False,
        icon=IconOptions.NONE,
    )
