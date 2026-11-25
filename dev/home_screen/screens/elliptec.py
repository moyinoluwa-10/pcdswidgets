"""
Thorlabs Elliptec stage screen from the IOC's own expert screen (common/thorlabs-ell R1.3.1 ellScreens).

This is ``ellExpert.py`` from that release: ``ellExpert.ui``, minus the sections the stage type's IOC records
don't have (the release's own ``REMOVE`` table). It isn't opened directly because, after loading, ``ellExpert.py``
resizes the window it's in to fit, which in the dock is the whole home screen.

Macros:
    BASE   stage PV base, {prefix}:M{channel}, e.g. LM2K4:EJX:ELL:2:M1
    STAGE  continuous (rotation and linear stages, the default), ell6 (2-position slider) or ell9 (4-position
           slider)
    TYPE   stage type in the heading, e.g. ELL9
    NAME   window title (default: BASE)
"""

import importlib.util
import sys

from pydm import Display
from qtpy.QtWidgets import QWidget

ELL_SCREENS = "/cds/group/pcds/epics/ioc/common/thorlabs-ell/R1.3.1/ellScreens"
MODULE = "thorlabs_ell_expert"


def release_remove() -> dict[str, list[str]]:
    """The release's REMOVE table: widgets in ellExpert.ui that each stage type doesn't have."""
    if MODULE not in sys.modules:
        spec = importlib.util.spec_from_file_location(MODULE, f"{ELL_SCREENS}/ellExpert.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules[MODULE] = module
        spec.loader.exec_module(module)
    return sys.modules[MODULE].REMOVE


class ElliptecScreen(Display):
    def __init__(self, parent=None, args=None, macros=None):
        super().__init__(parent=parent, args=args, macros=macros, ui_filename=f"{ELL_SCREENS}/ellExpert.ui")
        macros = macros or {}
        self.setWindowTitle(macros.get("NAME") or macros.get("BASE", "Elliptec"))
        for name in release_remove()[macros.get("STAGE", "continuous").lower()]:
            widget = self.findChild(QWidget, name)
            # Deferred delete (disconnects its PV): freeing it now can crash pydm's rules thread
            widget.hide()
            widget.deleteLater()


intelclass = ElliptecScreen
