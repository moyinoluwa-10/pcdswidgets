"""Pinned executable selection must not silently fall back to another ADS release."""

import os

import pytest

from pcdswidgets.common.ethercat import discover

# Test the resolver itself; the package fixture still blocks real ADS execution.
_FIND_ADS = discover.find_ads


@pytest.fixture
def binaries(tmp_path, monkeypatch):
    paths = {name: tmp_path / name / "ads" for name in ("pinned", "override", "path")}
    for path in paths.values():
        path.parent.mkdir()
        path.write_text("#!/bin/sh\nexit 99\n")
        path.chmod(0o755)
    monkeypatch.setattr(discover, "PINNED_ADS", str(paths["pinned"]))
    monkeypatch.delenv("ADS_ACTIONS_BIN", raising=False)
    monkeypatch.setenv("PATH", str(paths["path"].parent))
    return paths


def test_release_path_is_version_pinned():
    assert discover.ADS_ACTIONS_VERSION == "v1.0.2"
    assert discover.PINNED_ADS == "/reg/g/pcds/pyps/apps/ads-actions/v1.0.2/bin/rhel9-x86_64/ads"


def test_pinned_binary_wins_over_path(binaries):
    assert _FIND_ADS() == str(binaries["pinned"])


def test_explicit_override_wins_over_pin(binaries, monkeypatch):
    monkeypatch.setenv("ADS_ACTIONS_BIN", str(binaries["override"]))
    assert _FIND_ADS() == str(binaries["override"])


@pytest.mark.parametrize("selected", ["pinned", "override"])
@pytest.mark.parametrize("invalid", ["missing", "nonexecutable", "directory"])
def test_invalid_binary_never_falls_back(binaries, monkeypatch, selected, invalid):
    candidate = binaries[selected]
    if selected == "override":
        monkeypatch.setenv("ADS_ACTIONS_BIN", str(candidate))
    if invalid == "nonexecutable":
        candidate.chmod(0o644)
    else:
        candidate.unlink()
        if invalid == "directory":
            candidate.mkdir()
    assert os.access(binaries["path"], os.X_OK)
    assert _FIND_ADS() is None
