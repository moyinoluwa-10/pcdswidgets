"""
Qt-free model of the ``common.ethercat`` widgets: decoding, rules, tree and roll-ups.

Each terminal is followed through the PVs pytmc generates for it, ``{prefix}ECAT:{port}:...``
(``State_RBV``, ``Link_RBV``, ``State_SP`` and its ``DISP`` / ``DISA`` / ``DISV`` fields, and
the helper records ``StateRaw`` / ``LinkCode``): see the "Status: PVs" table in
``docs/source/widgets/common/ethercat/ethercat.rst`` and ``TerminalMonitor.FIELDS``.

A terminal is EDITABLE when ``DISP == 0`` and ``DISA != DISV`` and Channel Access
grants write access (the record semantics, as in pytmc ``effective_access()``).

Nothing here imports Qt or PyDM: the status of a terminal comes from any object with
the :class:`TerminalStatus` attributes (the live :class:`~.monitor.TerminalMonitor`).
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from os import PathLike
from pathlib import Path
from typing import Any, Literal, Protocol, SupportsInt

from pcdswidgets.common.ethercat.constants import (
    DOWNSTREAM_PORTS,
    GOOD_LINK,
    GOOD_STATE,
    LINK_CONDITION_BITS,
    LINK_PORT_BITS,
    STATE_FLAG_BITS,
    UPSTREAM_PORT,
)

# Health, ordered like EPICS severities: OK < FAULT (MAJOR) < DISCONNECTED (INVALID)
H_OK, H_FAULT, H_DISCONNECTED = 0, 1, 2
HEALTHS = (H_OK, H_FAULT, H_DISCONNECTED)

# Access of a terminal (see access_rule)
EDITABLE, LOCKED, UNKNOWN = "EDITABLE", "LOCKED", "UNKNOWN"
ACCESSES = (EDITABLE, LOCKED, UNKNOWN)

ACCESS_GRANTED = "State requests accepted (DISP == 0, DISA != DISV)"
READ_ONLY_NOTE = (
    "This PyDM session is read-only (Qt Designer or pydm --read-only): Channel Access write "
    "permission is not checked and state requests are disabled here."
)

# Tree filter modes, in the order of the "Show" combo box of the .ui
SHOW_ALL, SHOW_FAULTS, SHOW_NOT_OP, SHOW_LINK, SHOW_EDITABLE, SHOW_DISCONNECTED = range(6)

# A numeric PV value as delivered by PyDM (int, float, numpy scalar or numeric string).
type PVNumber = SupportsInt | str
# Kind of a tree node (see Node).
type NodeKind = Literal["group", "branch", "terminal"]


# ------------------------------------------------------------------ decoding
def decode_state_flags(raw: PVNumber | None) -> list[str] | None:
    """State flag names from ``StateRaw`` (bits 4-7), ``None`` if unavailable."""
    if raw is None:
        return None
    value = int(raw)
    return [name for name, bit in STATE_FLAG_BITS.items() if value & bit]


def decode_link_text(code: PVNumber | None) -> str | None:
    """Readable link text from ``LinkCode``, e.g. ``'ADDITIONAL_LINK · port D'``."""
    if code is None:
        return None
    value = int(code)
    conditions = [name for name, bit in LINK_CONDITION_BITS.items() if value & bit]
    ports = [name[-1] for name, bit in LINK_PORT_BITS.items() if value & bit]
    if not conditions and not ports:
        return GOOD_LINK
    where = f"port{'s' if len(ports) > 1 else ''} {', '.join(ports)}" if ports else ""
    what = " + ".join(conditions)
    return f"{what} \u00b7 {where}" if what and where else (what or where)


def flags_text(flags: list[str] | None) -> str | None:
    """State flags as shown to the user: ``'ERROR + DISABLED'``, ``'none'``, or ``None`` if unknown."""
    if flags is None:
        return None
    return " + ".join(flags) if flags else "none"


def pv_base(prefix: str, port: int | str) -> str:
    """PV base of one terminal, ``{prefix}ECAT:{port}`` (pytmc), e.g. ``PLC:ICL:IOC:ECAT:1015``."""
    return f"{prefix}ECAT:{port}"


# -------------------------------------------------------------------- access
def access_rule(
    disp: PVNumber | None,
    disa: PVNumber | None,
    disv: PVNumber | None,
    write_access: bool | None = None,
    read_only: bool = False,
) -> tuple[str, list[str]]:
    """
    EDITABLE / LOCKED / UNKNOWN for one terminal, with the reasons when locked.

    EDITABLE when ``DISP == 0`` and ``DISA != DISV`` and write access is not denied.
    In a read-only PyDM session (``read_only``: Qt Designer, ``pydm --read-only``) every
    channel reports no write access regardless of the IOC, so write access is ignored
    there: the answer then comes from the record fields only.
    """
    if read_only:
        write_access = None
    if disp is None or disa is None or disv is None:
        return UNKNOWN, ["State_SP access fields not connected"]
    try:
        put_disabled, disable_value, disable_match = int(disp), int(disa), int(disv)
    except (TypeError, ValueError):
        return UNKNOWN, ["unreadable access fields"]
    reasons: list[str] = []
    if put_disabled != 0:
        reasons.append("DISP: channel-access puts disabled")
    if disable_value == disable_match:
        reasons.append("DISA = DISV: record processing disabled")
    if write_access is False:
        reasons.append("no channel-access write permission (ASG)")
    return (LOCKED, reasons) if reasons else (EDITABLE, [])


def access_tooltip(access: str, reasons: list[str], read_only: bool = False) -> str:
    """Tooltip for an access value: the lock reasons, plus a note in read-only PyDM sessions."""
    text = f"{access}\n" + ("\n".join(reasons) if reasons else ACCESS_GRANTED)
    if read_only:
        text += f"\n\n{READ_ONLY_NOTE}"
    return text


# ----------------------------------------------------------------- discovery
class Terminal:
    """One discovered terminal."""

    def __init__(self, port: int | str, name: str, type: str, neighbors: Mapping[str, int] | None = None):
        self.port = int(port)
        self.name = name
        self.type = type
        self.neighbors: dict[str, int] = dict(neighbors or {})

    @property
    def display_name(self) -> str:
        """TwinCAT name without a trailing '(<type>)' (ADS cuts names at 31 chars)."""
        match = re.match(r"^(.*?)\s*\(([^()]+)\)?$", self.name)
        if match and match.group(1) and self.type.startswith(match.group(2)):
            return match.group(1)
        return self.name


class Node:
    """Tree node: kind is "group", "branch" or "terminal"."""

    def __init__(
        self,
        kind: NodeKind,
        label: str,
        terminal: Terminal | None = None,
        children: Iterable[Node] | None = None,
        tooltip: str = "",
    ):
        self.kind = kind
        self.label = label
        self.terminal = terminal
        self.children: list[Node] = list(children or [])
        self.tooltip = tooltip

    def count_terminals(self) -> int:
        return (self.kind == "terminal") + sum(child.count_terminals() for child in self.children)


def load_discovery(path: str | PathLike[str]) -> tuple[dict[str, Any], list[Terminal]]:
    """Read a discovery JSON written by :mod:`pcdswidgets.common.ethercat.discover`."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    terminals: list[Terminal] = []
    for row in data.get("terminals", []):
        terminals.append(
            Terminal(
                port=int(row["port"]),
                name=str(row.get("name") or f"Port {row['port']}"),
                type=str(row.get("type") or ""),
                neighbors={k: int(v or 0) for k, v in (row.get("neighbors") or {}).items()},
            )
        )
    terminals.sort(key=lambda t: t.port)
    return data, terminals


def build_tree(terminals: list[Terminal]) -> list[Node]:
    """
    Turn port A-D neighbours into a readable tree.

    A straight run of terminals (one downstream neighbour each) is listed flat;
    a terminal with several downstream neighbours (junction, EK1122, EP9128...)
    gets one "Port X" branch per neighbour. The first configured slave starts
    the master line; other segments with an open port A (typically Hot Connect
    groups) become their own groups. Without any neighbour the list stays flat.
    """
    if not terminals:
        return []
    if not any(any(t.neighbors.values()) for t in terminals):
        return [
            Node(
                "group",
                "Configured terminals",
                children=[_leaf(t) for t in terminals],
                tooltip="No topology available: terminals listed in configuration order",
            )
        ]
    return _TreeBuilder(terminals).groups()


def _leaf(t: Terminal) -> Node:
    """The tree node of one terminal, labelled with its TwinCAT name as read (e.g. ``RCC-E6 (EL3314)``)."""
    return Node("terminal", t.name, t)


class _TreeBuilder:
    """Walks the port A-D neighbour graph once (helper for :func:`build_tree`)."""

    def __init__(self, terminals: list[Terminal]):
        self.terminals = terminals
        self.by_port = {t.port: t for t in terminals}
        self.visited: set[int] = set()

    def upstream(self, t: Terminal) -> int | None:
        port = t.neighbors.get(UPSTREAM_PORT, 0)
        return port if port in self.by_port and port != t.port else None

    def downstream(self, t: Terminal) -> list[tuple[str, Terminal]]:
        kids: list[tuple[str, Terminal]] = []
        for side in DOWNSTREAM_PORTS:
            port = t.neighbors.get(side, 0)
            if port in self.by_port and port not in self.visited and self.upstream(self.by_port[port]) == t.port:
                kids.append((side, self.by_port[port]))
        return kids

    def chain(self, start: Terminal) -> list[Node]:
        """Nodes from ``start`` downstream: flat while linear, Port branches at junctions."""
        nodes: list[Node] = []
        current: Terminal | None = start
        while current is not None and current.port not in self.visited:
            self.visited.add(current.port)
            node = _leaf(current)
            nodes.append(node)
            kids = self.downstream(current)
            if len(kids) == 1:
                current = kids[0][1]
                continue
            for side, kid in kids:
                node.children.append(
                    Node(
                        "branch",
                        f"Port {side}",
                        children=self.chain(kid),
                        tooltip=f"Terminals connected to EtherCAT port {side} of {current.name}",
                    )
                )
            current = None
        return nodes

    def groups(self) -> list[Node]:
        groups: list[Node] = []
        standalone: list[Node] = []
        roots = [t for t in self.terminals if self.upstream(t) is None]
        for index, root in enumerate(roots):
            if root.port in self.visited:
                continue
            members = self.chain(root)
            if index == 0:
                groups.append(
                    Node("group", "Master line", children=members, tooltip="Terminals reached from the EtherCAT master")
                )
            elif len(members) == 1 and not members[0].children:
                standalone.extend(members)
            else:
                groups.append(
                    Node(
                        "group",
                        f"{root.display_name} group",
                        children=members,
                        tooltip="Segment with an open port A in the configured topology "
                        "(typically a Hot Connect group)",
                    )
                )
        if standalone:
            groups.append(
                Node(
                    "group",
                    "Standalone terminals",
                    children=standalone,
                    tooltip="Terminals without configured neighbours",
                )
            )
        leftover = [t for t in self.terminals if t.port not in self.visited]
        if leftover:
            groups.append(Node("group", "Unplaced terminals", children=[_leaf(t) for t in leftover]))
        return groups


# ------------------------------------------------------ roll-up and filtering
class TerminalStatus(Protocol):
    """What the roll-up and the filter read from a terminal (a TerminalMonitor provides it). Read-only."""

    @property
    def terminal(self) -> Terminal: ...

    @property
    def state_text(self) -> str | None: ...

    @property
    def link_text(self) -> str | None: ...

    @property
    def health(self) -> int: ...

    @property
    def access(self) -> tuple[str, list[str]]: ...


def is_not_op(status: TerminalStatus) -> bool:
    """Connected and not in OP. A disconnected terminal is neither OP nor not OP."""
    return status.state_text is not None and status.state_text != GOOD_STATE


def is_bad_link(status: TerminalStatus) -> bool:
    """Connected and the link is not OK. A disconnected terminal has no known link."""
    return status.link_text is not None and status.link_text != GOOD_LINK


@dataclass(frozen=True)
class GroupSummary:
    """The worst status and the counts of a group of terminals (a group / Port row of the tree)."""

    total: int
    worst: int
    not_ok: int
    disconnected: int
    not_op: int
    bad_link: int
    editable: int
    unknown: int

    @classmethod
    def of(cls, terminals: list[TerminalStatus]) -> GroupSummary:
        accesses = [t.access[0] for t in terminals]
        return cls(
            total=len(terminals),
            worst=max((t.health for t in terminals), default=H_OK),
            not_ok=sum(t.health != H_OK for t in terminals),
            disconnected=sum(t.health == H_DISCONNECTED for t in terminals),
            not_op=sum(is_not_op(t) for t in terminals),
            bad_link=sum(is_bad_link(t) for t in terminals),
            editable=accesses.count(EDITABLE),
            unknown=accesses.count(UNKNOWN),
        )

    @property
    def state_text(self) -> str:
        return "DISCONNECTED" if self.disconnected else "ALL OP" if not self.not_op else f"{self.not_op} NOT OP"

    @property
    def link_text(self) -> str:
        return "DISCONNECTED" if self.disconnected else "ALL OK" if not self.bad_link else f"{self.bad_link} NOT OK"

    @property
    def state_tooltip(self) -> str:
        in_op = self.total - self.not_op - self.disconnected
        return f"{in_op} of {self.total} in OP, {self.not_op} not OP, {self.disconnected} disconnected"

    @property
    def access(self) -> str:
        """EDITABLE if any terminal is, UNKNOWN if none is known, else LOCKED."""
        return EDITABLE if self.editable else UNKNOWN if self.unknown == self.total else LOCKED


def matches(status: TerminalStatus, mode: int, text: str = "") -> bool:
    """Whether a terminal passes the tree filter: a ``SHOW_*`` mode and a lower-case text."""
    t = status.terminal
    if text and text not in f"{t.name} {t.type} {t.port}".lower():
        return False
    if mode == SHOW_FAULTS:
        return status.health != H_OK
    if mode == SHOW_NOT_OP:
        return is_not_op(status)
    if mode == SHOW_LINK:
        return is_bad_link(status)
    if mode == SHOW_EDITABLE:
        return status.access[0] == EDITABLE
    if mode == SHOW_DISCONNECTED:
        return status.health == H_DISCONNECTED
    return True
