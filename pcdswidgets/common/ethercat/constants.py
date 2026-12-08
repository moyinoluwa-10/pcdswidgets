"""
Constants shared by the EtherCAT terminal-state widgets and the discovery CLI.

Kept free of Qt / PyDM imports so :mod:`pcdswidgets.common.ethercat.discover`
(run as a subprocess) stays lightweight.
"""

from __future__ import annotations

import os
from pathlib import Path

# Default location of the discovery files: ``~/.cache/ecat-states/<plc>.json``.
CACHE_DIR = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "ecat-states"

# Enum strings in record order (pytmc/ethercat.py). Live mode uses the strings
# reported by Channel Access; these are the fallback.
STATE_ENUM = ("INIT", "PREOP", "BOOTSTRAP", "SAFEOP", "OP")
LINK_ENUM = (
    "OK",
    "NOT_PRESENT",
    "LINK_WITHOUT_COMM",
    "MISSING_LINK",
    "ADDITIONAL_LINK",
    "PORT_A",
    "PORT_B",
    "PORT_C",
    "PORT_D",
    "MULTIPLE_FLAGS",
)

# Healthy values of State_RBV / Link_RBV.
GOOD_STATE, GOOD_LINK = "OP", "OK"

# Raw EtherCAT state word (pytmc helper records StateRaw / LinkCode):
#   bits 0-3 state code, bits 4-7 state flags, bits 8-15 link byte (conditions 0-3, ports 4-7)
STATE_FLAG_BITS = {"ERROR": 0x10, "INVALID_VPRS": 0x20, "INITCMD_ERROR": 0x40, "DISABLED": 0x80}
# Link byte (LinkCode): bits 0-3 are link conditions, bits 4-7 the ports they apply to.
LINK_CONDITION_BITS = {
    "NOT_PRESENT": 0x01,
    "LINK_WITHOUT_COMM": 0x02,
    "MISSING_LINK": 0x04,
    "ADDITIONAL_LINK": 0x08,
}
LINK_PORT_BITS = {
    "PORT_A": 0x10,
    "PORT_B": 0x20,
    "PORT_C": 0x40,
    "PORT_D": 0x80,
}
LINK_FLAG_BITS = {**LINK_CONDITION_BITS, **LINK_PORT_BITS}

# EtherCAT ports of a terminal: frames enter on port A and leave on ports B-D.
UPSTREAM_PORT = "A"
DOWNSTREAM_PORTS = ("B", "C", "D")

TRUTHY = frozenset({"1", "true", "yes", "on"})


def to_bool(value) -> bool:
    """Property / macro value as a bool: strings are truthy if in :data:`TRUTHY`."""
    if isinstance(value, str):
        return value.strip().lower() in TRUTHY
    return bool(value)
