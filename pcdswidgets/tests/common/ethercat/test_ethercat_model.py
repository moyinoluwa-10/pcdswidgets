"""Core decoding, access rules, topology, status roll-ups, and filtering."""

from types import SimpleNamespace

import pytest

from pcdswidgets.common.ethercat import model

from .conftest import DISCOVERY, PLC


@pytest.mark.parametrize(
    "code, text",
    [
        (None, None),
        (0x00, "OK"),
        (0x08 | 0x80, "ADDITIONAL_LINK \u00b7 port D"),
        (0x02 | 0x04 | 0x10 | 0x20, "LINK_WITHOUT_COMM + MISSING_LINK \u00b7 ports A, B"),
        (0x01, "NOT_PRESENT"),
        (0x10 | 0x40, "ports A, C"),
    ],
)
def test_decode_link_text(code, text):
    assert model.decode_link_text(code) == text


@pytest.mark.parametrize(
    "raw, flags",
    [
        (None, None),
        (0x08, []),
        (0x04 | 0x10, ["ERROR"]),
        (0x02 | 0x10 | 0x40, ["ERROR", "INITCMD_ERROR"]),
        (0xF1, ["ERROR", "INVALID_VPRS", "INITCMD_ERROR", "DISABLED"]),
    ],
)
def test_decode_state_flags(raw, flags):
    assert model.decode_state_flags(raw) == flags


def test_pv_base():
    assert model.pv_base("PLC:ICL:IOC:", 1015) == "PLC:ICL:IOC:ECAT:1015"


@pytest.mark.parametrize(
    "disp, disa, disv, write, access, reasons",
    [
        (0, 0, 1, True, "EDITABLE", []),
        (1, 0, 1, True, "LOCKED", ["DISP"]),
        (0, 1, 1, True, "LOCKED", ["DISA = DISV"]),
        (1, 1, 1, None, "LOCKED", ["DISP", "DISA = DISV"]),
        (0, 0, 1, False, "LOCKED", ["write permission"]),
        (None, 0, 1, True, "UNKNOWN", ["not connected"]),
    ],
)
def test_access_rule(disp, disa, disv, write, access, reasons):
    got, why = model.access_rule(disp, disa, disv, write)
    assert got == access
    assert len(why) == len(reasons) and all(r in w for r, w in zip(reasons, why, strict=True))


def terminal(port, a=0, b=0, c=0, name=None):
    return model.Terminal(port, name or f"T{port}", "EL1004", neighbors={"A": a, "B": b, "C": c})


def test_build_tree_junction_gets_port_branches():
    terminals = [terminal(1, b=2, c=3), terminal(2, a=1), terminal(3, a=1, b=4), terminal(4, a=3)]
    junction = model.build_tree(terminals)[0].children[0]
    assert junction.terminal.port == 1
    assert [(branch.label, [n.terminal.port for n in branch.children]) for branch in junction.children] == [
        ("Port B", [2]),
        ("Port C", [3, 4]),
    ]


def test_real_discovery_tree():
    meta, terminals = model.load_discovery(DISCOVERY)
    assert meta["plc"] == PLC and len(terminals) == 85
    groups = model.build_tree(terminals)
    assert groups[0].label == "Master line"
    assert sum(group.count_terminals() for group in groups) == 85
    assert "Unplaced terminals" not in [group.label for group in groups]


def status(port, state="OP", link="OK", health=model.H_OK, access="LOCKED", name=None):
    return SimpleNamespace(
        terminal=terminal(port, name=name), state_text=state, link_text=link, health=health, access=(access, [])
    )


def test_group_summary_counts_faults_and_editable():
    summary = model.GroupSummary.of(
        [
            status(1, state="SAFEOP", health=model.H_FAULT, access="EDITABLE"),
            status(2, link="MISSING_LINK", health=model.H_FAULT),
            status(3, state="PREOP", link="NOT_PRESENT", health=model.H_FAULT),
        ]
    )
    assert (summary.state_text, summary.link_text, summary.access) == ("2 NOT OP", "2 NOT OK", "EDITABLE")
    assert summary.worst == model.H_FAULT and summary.not_ok == 3


def test_group_summary_disconnected_wins():
    summary = model.GroupSummary.of(
        [status(1), status(2, state=None, link=None, health=model.H_DISCONNECTED, access="UNKNOWN")]
    )
    assert (summary.state_text, summary.link_text, summary.worst) == (
        "DISCONNECTED",
        "DISCONNECTED",
        model.H_DISCONNECTED,
    )
    assert model.GroupSummary.of([status(1, access="UNKNOWN")]).access == "UNKNOWN"


@pytest.mark.parametrize(
    "mode, text, expected",
    [
        (model.SHOW_ALL, "", [1, 2, 3, 4]),
        (model.SHOW_FAULTS, "", [2, 3, 4]),
        (model.SHOW_NOT_OP, "", [2]),
        (model.SHOW_LINK, "", [3]),
        (model.SHOW_EDITABLE, "", [2]),
        (model.SHOW_DISCONNECTED, "", [4]),
        (model.SHOW_ALL, "rcc", [2, 3]),
        (model.SHOW_FAULTS, "term", [4]),
        (model.SHOW_ALL, "3", [3]),
        (model.SHOW_ALL, "el1004", [1, 2, 3, 4]),
    ],
)
def test_matches(mode, text, expected):
    terminals = [
        status(1, name="Coupler"),
        status(2, state="SAFEOP", health=model.H_FAULT, access="EDITABLE", name="RCC-E6"),
        status(3, link="MISSING_LINK", health=model.H_FAULT, name="RCC-E7"),
        status(4, state=None, link=None, health=model.H_DISCONNECTED, access="UNKNOWN", name="Term 1004"),
    ]
    assert [s.terminal.port for s in terminals if model.matches(s, mode, text)] == expected
