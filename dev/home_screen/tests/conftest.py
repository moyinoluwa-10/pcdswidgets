"""
Core tests only: config, device data and command parsing. No widget is created or shown, so no Qt
application is needed.
"""

import os
import sys
from pathlib import Path

import pytest
import yaml

# Keep channel access searches on this machine: the tests never need a live IOC.
os.environ["EPICS_CA_AUTO_ADDR_LIST"] = "NO"
os.environ["EPICS_CA_ADDR_LIST"] = "127.0.0.1"

# The home_screen package is imported from its parent directory (dev/); pcdswidgets comes from PYTHONPATH (a
# checkout) or the environment.
PACKAGE_DIR = Path(__file__).resolve().parents[1]
if str(PACKAGE_DIR.parent) not in sys.path:
    sys.path.insert(0, str(PACKAGE_DIR.parent))

# Every location that uses the package: each dev/<location> with a floorplan.yaml
LOCATIONS = sorted(path.parent for path in PACKAGE_DIR.parent.glob("*/floorplan.yaml"))
EXAMPLE = PACKAGE_DIR / "example"
# Dated snapshots of active happi devices (tools/export_happi_devices.py), used instead of happi
SNAPSHOTS = PACKAGE_DIR / "tests" / "snapshots"


def snapshot(location: Path) -> Path:
    return SNAPSHOTS / f"{location.name}.yaml"


def floorplan_config(location: Path) -> dict:
    return yaml.safe_load((location / "floorplan.yaml").read_text())


@pytest.fixture(params=LOCATIONS, ids=lambda path: path.name)
def location(request) -> Path:
    return request.param


@pytest.fixture
def context(location: Path):
    """The location's FloorPlanContext with its snapshot: builds every opener, but no widget."""
    from home_screen.context import FloorPlanContext

    return FloorPlanContext(config_file=location / "floorplan.yaml", device_db=snapshot(location))


@pytest.fixture
def example():
    """The example's FloorPlanContext on the LAS snapshot: builds every opener, but no widget."""
    from home_screen.context import FloorPlanContext

    return FloorPlanContext(config_file=EXAMPLE / "floorplan.yaml", device_db=SNAPSHOTS / "las.yaml")


@pytest.fixture(autouse=True)
def ioc_data(tmp_path, monkeypatch) -> Path:
    """An empty $IOC_DATA, so no test reads the real IOC.pvlist files: no heartbeats unless a test writes one."""
    root = tmp_path / "iocData"
    root.mkdir()
    monkeypatch.setenv("IOC_DATA", str(root))
    return root


@pytest.fixture(autouse=True)
def no_external_commands(monkeypatch):
    """Never launch EDM or other external tools from the tests."""
    from home_screen import openers

    launched = []
    monkeypatch.setattr(openers, "run_command", lambda commands: launched.extend(commands))
    return launched
