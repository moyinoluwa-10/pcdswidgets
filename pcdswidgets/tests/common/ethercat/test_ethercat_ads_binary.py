"""The ADS executable is pinned, with only an explicit environment override."""

import os
from pathlib import Path

import pytest

from pcdswidgets.common.ethercat import discover
from pcdswidgets.common.ethercat.ethercat_terminal_states_stretch import EthercatTerminalStatesStretch

from .conftest import make_states

# Exercise the resolver without disabling the package fixture that blocks real ADS calls.
_FIND_ADS = discover.find_ads


@pytest.fixture
def binaries(tmp_path, monkeypatch):
    paths = {
        "pinned": tmp_path / "v1.0.2" / "bin" / "ads",
        "override": tmp_path / "override" / "ads",
        "path": tmp_path / "path" / "ads",
    }
    for path in paths.values():
        path.parent.mkdir(parents=True)
        path.write_text("#!/bin/sh\nexit 99\n")  # none of these scripts should be executed
        path.chmod(0o755)
    monkeypatch.setattr(discover, "PINNED_ADS", str(paths["pinned"]))
    monkeypatch.delenv("ADS_ACTIONS_BIN", raising=False)
    monkeypatch.setenv("PATH", str(paths["path"].parent))
    return paths


def test_release_path_is_version_pinned():
    assert discover.ADS_ACTIONS_VERSION == "v1.0.2"
    assert discover.PINNED_ADS == "/reg/g/pcds/pyps/apps/ads-actions/v1.0.2/bin/rhel9-x86_64/ads"
    assert "latest-released" not in discover.PINNED_ADS


def test_pinned_binary_wins_over_path(binaries):
    assert _FIND_ADS() == str(binaries["pinned"])


@pytest.mark.parametrize("invalid", ["missing", "nonexecutable", "directory"])
def test_invalid_pin_never_falls_back_to_path(binaries, invalid):
    pinned = binaries["pinned"]
    if invalid == "nonexecutable":
        pinned.chmod(0o644)
    else:
        pinned.unlink()
        if invalid == "directory":
            pinned.mkdir()
    assert os.access(binaries["path"], os.X_OK)
    assert _FIND_ADS() is None


def test_explicit_override_wins_over_pin(binaries, monkeypatch):
    monkeypatch.setenv("ADS_ACTIONS_BIN", str(binaries["override"]))
    assert _FIND_ADS() == str(binaries["override"])


@pytest.mark.parametrize("invalid", ["missing", "nonexecutable", "directory"])
def test_invalid_override_never_falls_back_to_pin(binaries, monkeypatch, invalid):
    override = binaries["override"]
    if invalid == "nonexecutable":
        override.chmod(0o644)
    else:
        override.unlink()
        if invalid == "directory":
            override.mkdir()
    monkeypatch.setenv("ADS_ACTIONS_BIN", str(override))
    assert os.access(binaries["pinned"], os.X_OK)
    assert _FIND_ADS() is None


def test_empty_override_uses_pin(binaries, monkeypatch):
    monkeypatch.setenv("ADS_ACTIONS_BIN", "")
    assert _FIND_ADS() == str(binaries["pinned"])


def test_relative_override_is_an_explicit_path(binaries, monkeypatch):
    monkeypatch.chdir(binaries["override"].parent)
    monkeypatch.setenv("ADS_ACTIONS_BIN", "ads")
    assert _FIND_ADS() == str(binaries["override"])


def test_override_expands_home_directory(binaries, monkeypatch):
    monkeypatch.setenv("HOME", str(binaries["override"].parent))
    monkeypatch.setenv("ADS_ACTIONS_BIN", "~/ads")
    assert _FIND_ADS() == str(binaries["override"])


@pytest.mark.parametrize("override", [False, True])
def test_unavailable_binary_is_reported_without_running_ads(binaries, monkeypatch, tmp_path, capsys, override):
    missing = binaries["override" if override else "pinned"]
    missing.unlink()
    if override:
        monkeypatch.setenv("ADS_ACTIONS_BIN", str(missing))
    monkeypatch.setattr(discover, "find_ads", _FIND_ADS)

    def unexpected_command(*args, **kwargs):
        pytest.fail("No command should run when the selected executable is unavailable")

    monkeypatch.setattr(discover.subprocess, "run", unexpected_command)
    output = tmp_path / "scan.json"
    assert discover.main(["plc-test", "-o", str(output)]) == 1
    error = capsys.readouterr().err
    assert str(missing) in error
    assert discover.ADS_ACTIONS_VERSION in error
    if override:
        assert "Unset ADS_ACTIONS_BIN" in error
    else:
        assert "Pinned ads-actions" in error
    assert "ctrlenv-pathmunge" not in error
    assert not output.exists()


def test_gui_explains_unavailable_pin(qtbot, binaries, monkeypatch, tmp_path):
    binaries["pinned"].unlink()
    monkeypatch.setattr(discover, "find_ads", _FIND_ADS)
    states = EthercatTerminalStatesStretch()
    qtbot.addWidget(states)
    states.setProperty("plc", "plc-test")
    states.setProperty("discoveryFile", str(tmp_path / "missing.json"))
    states.reload()
    assert not states.rediscoverButton.isEnabled()
    assert str(binaries["pinned"]) in states.rediscoverButton.toolTip()
    assert "Pinned ads-actions" in states.terminalTree.topLevelItem(0).text(0)
    assert "ctrlenv-pathmunge" not in states.terminalTree.topLevelItem(0).text(0)
    assert not states.runner.running


def test_cached_results_still_load_without_pinned_binary(qtbot, binaries, monkeypatch):
    binaries["pinned"].unlink()
    monkeypatch.setattr(discover, "find_ads", _FIND_ADS)
    states = make_states(qtbot, fed=False)
    assert states.monitors
    assert not states.rediscoverButton.isEnabled()
    assert str(binaries["pinned"]) in states.rediscoverButton.toolTip()
    assert Path(states.meta["_path"]).is_file()
    assert not states.runner.running
    states.teardown()
