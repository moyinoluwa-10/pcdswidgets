"""
What only the laser hall has: its racks' PDUs and its LST shutters.

A floorplan.yaml uses these only through ``racks`` columns, ``lst_shutters:`` and ``lst_shutter:`` entries; the
MODS tables have neither.

- Racks open the toolbar buttons labelled with them ("... (R07)") in the "PDUs" tab. A TrippLite PDU button opens
  screens/pdu_tripplite.py, with the PV prefix and outlet count from the button's EDM launch.
- LST shutters are the laser hall's own system, spread over two PLCs (the shutter state and the BTPS), with PVs
  under ``LST_PREFIX``. They are not the hutches' relay-driven shutters, which open through toolbar buttons.
"""

import logging
import os
import re
import shlex
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .openers import Opener

if TYPE_CHECKING:
    from .context import FloorPlanContext

logger = logging.getLogger(__name__)

# Racks

PDU_SCREEN = "pdu_tripplite.py"
# "Zone 1 TiSaph PSU/Chiller PDU (R07)" -> R07
RACK_IN_NAME = re.compile(r"\((R\d+)\)")
# A TrippLite PDU's EDM launch: its PV prefix and outlet count, from the toolbar command or the .cmd script it runs
PDU_PRE = re.compile(r"PRE=([A-Za-z0-9:_-]+)")
PDU_EDL = re.compile(r"TrippLite_(\d+)\.edl")


def rack_names(spec: str) -> list[str]:
    """ "R01-R05" -> ["R01", ..., "R05"]"""
    first, last = (int(part.strip().lstrip("R")) for part in spec.split("-"))
    return [f"R{n:02d}" for n in range(first, last + 1)]


def pdu_macros(commands: list[str]) -> dict[str, str] | None:
    """{"PRE": ..., "N_CHAN": ...} for a TrippLite PDU's EDM launch commands, or None if they aren't one."""
    for command in commands:
        texts = [command]
        script = Path(os.path.expanduser(shlex.split(command)[0])) if command.strip() else None
        if script is not None and script.suffix == ".cmd" and script.is_file():
            try:
                texts.append(script.read_text(errors="replace"))
            except OSError:
                logger.debug(f"Could not read {script}", exc_info=True)
        for text in texts:
            # Only lines that aren't comments: the toolbar and the .cmd scripts keep old launches commented out
            text = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
            pre, edl = PDU_PRE.search(text), PDU_EDL.search(text)
            if pre and edl:
                return {"PRE": pre.group(1), "N_CHAN": edl.group(1)}
    return None


def rack_openers(context: "FloorPlanContext", rack: str, cfg: dict[str, Any]) -> list[Opener]:
    """
    What a rack opens: its own ``opens`` list if it has one, otherwise every button in the toolbar's rack tab
    (``rack_toolbar_tab``, default "PDUs") whose name ends with the rack in parentheses, e.g. "... (R07)".
    """
    if "opens" in cfg:
        return context.resolve(cfg["opens"])
    tab = context.config.get("rack_toolbar_tab", "PDUs")
    buttons = context.toolbar.get(tab, {}).get("buttons", {})
    return [
        pdu_opener(context, tab, name)
        for name in buttons
        if (match := RACK_IN_NAME.search(name)) is not None and match.group(1) == rack
    ]


def pdu_opener(context: "FloorPlanContext", tab: str, button: str) -> Opener:
    """
    The pdu_tripplite.py screen for a toolbar PDU button, with the PV prefix and outlet count that its EDM launch
    uses (``-m PRE=...`` and ``TrippLite_N.edl``, in the command or in the .cmd script it runs). Falls back to the
    toolbar button itself (the EDM screen) when they can't be found.
    """
    commands = (context.toolbar.get(tab, {}).get("buttons", {}).get(button) or {}).get("commands") or []
    pdu = pdu_macros(commands)
    if pdu is None:
        return context.toolbar_opener(tab, button)
    entry = {"screen": PDU_SCREEN, "macros": {**pdu, "TITLE": button}, "title": button, "icon": "pdu"}
    return context.screen_opener(entry)


# LST shutters

# The laser hall's LST PVs: {LST_PREFIX}:<LS name>:LST:... (shutter) and :BTPS:... (beam transport protection)
LST_PREFIX = "LTLHN"


def lst_shutter_opener(context: "FloorPlanContext", source: str) -> Opener:
    """One LST shutter's screen (laser_shutter.ui); its status dot watches the shutter state and BTPS error."""
    cfg = context.config.get("lst_shutters", {}).get(source, {})
    title = cfg.get("title", source)
    opener = context.screen_opener(
        {"screen": "laser_shutter.ui", "macros": {"LS": source, "TITLE": title}, "title": f"{title} Shutter"},
        icon="shutter",
    )
    opener.channels = [
        f"ca://{LST_PREFIX}:{source}:LST:OPN_RBV",
        f"ca://{LST_PREFIX}:{source}:LST:CLS_RBV",
        f"ca://{LST_PREFIX}:{source}:BTPS:Error_RBV",
    ]
    return opener


def lst_shutter_menu(context: "FloorPlanContext", station: str) -> list[Opener]:
    """The "LST Shutters" group for a station's menu, or [] when no LST shutter is in it."""
    shutters = [
        lst_shutter_opener(context, source)
        for source, cfg in context.config.get("lst_shutters", {}).items()
        if cfg.get("station") == station
    ]
    return [Opener(title="LST Shutters", icon="shutter", children=shutters)] if shutters else []
