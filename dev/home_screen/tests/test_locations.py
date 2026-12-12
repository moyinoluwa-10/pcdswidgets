"""Each dev location's floorplan.yaml against its toolbar and happi snapshot (every location, through the package)."""

import json
from pathlib import Path

from conftest import EXAMPLE, LOCATIONS, floorplan_config, snapshot
from home_screen.context import FloorPlanContext
from home_screen.devices import load_device_types, load_devices
from test_config import area_openers, leaves


def test_every_location_has_a_snapshot():
    assert {location.name for location in LOCATIONS} >= {
        "las",
        "mods_ip1",
        "mods_ip2",
        "mods_qrix",
        "mods_crix",
        "mods_3rix",
    }
    for location in LOCATIONS:
        assert snapshot(location).is_file(), location.name


def test_config_names_beamline_title_and_toolbar(location: Path):
    config = floorplan_config(location)
    assert config["beamline"] and config["title"]
    assert (location / config["toolbar"]).is_file()


def test_layout_columns_fit_the_drawing(context: FloorPlanContext):
    for column in context.config["layout"]["columns"]:
        if "top" in column and "height" in column:
            assert 0 <= column["top"] and column["top"] + column["height"] <= 100, column


def test_icons_sit_in_known_areas(context: FloorPlanContext):
    areas = area_openers(context)
    for icon in context.config.get("icons", []):
        assert icon["in"] in areas, icon
        assert all(0 <= value <= 100 for value in icon.get("at", [50, 50])), icon


def test_every_reference_resolves(context: FloorPlanContext):
    """Every device, screen and toolbar button the config names exists ("(missing)" otherwise)."""
    for icon in context.config.get("icons", []):
        found = leaves(context.resolve(icon["opens"]))
        assert found, icon
        assert all(leaf.dockable or leaf.command for leaf in found), icon
        assert not [leaf.title for leaf in found if "(missing)" in leaf.title], icon
    for name, openers in area_openers(context).items():
        assert not [leaf.title for leaf in leaves(openers) if "(missing)" in leaf.title], name
        for leaf in leaves(openers):
            if leaf.dockable and leaf.tooltip.endswith((".ui", ".py")):
                assert Path(leaf.tooltip).is_file(), (name, leaf.tooltip)


def test_every_device_is_in_exactly_one_area(context: FloorPlanContext):
    """Every active happi device is in one area's menu, once; the BTPS opens through the LAS toolbar instead."""
    seen = [leaf.device_name for openers in area_openers(context).values() for leaf in leaves(openers)]
    seen = [name for name in seen if name]
    expected = [dev.name for dev in context.devices if not dev.device_class.endswith("BtpsState")]
    assert sorted(seen) == sorted(expected)


def test_status_pvs_are_filled_in(context: FloorPlanContext):
    """Status dots watch real PVs: every per-device template (prefix, tip_pv, channel, ...) is filled in."""
    for icon in context.config.get("icons", []):
        channels = [address for opener in context.resolve(icon["opens"]) for address in opener.all_channels()]
        assert not [address for address in channels if "{" in address], icon
        assert all(address.startswith(("ca://", "calc://")) for address in channels), icon


def test_device_types_cover_every_location(location: Path):
    """device_types.yaml is the one source of truth: every class active at every location has an entry."""
    types = load_device_types()
    devices = load_devices(floorplan_config(location)["beamline"], snapshot(location))
    assert devices, location.name
    # The BTPS opens through the LAS toolbar, so it has no device type
    classes = {dev.device_class for dev in devices if not dev.device_class.endswith("BtpsState")}
    assert not classes - set(types)


def test_context_loads_its_beamline_from_a_happi_database(location: Path, tmp_path: Path):
    """With a happi JSON database (what the launchers use), only the floorplan.yaml's beamline is loaded."""
    beamline = floorplan_config(location)["beamline"]
    entries = {
        "here": {"name": "here", "beamline": beamline, "active": True, "device_class": "x.SmarAct"},
        "off": {"name": "off", "beamline": beamline, "active": False, "device_class": "x.SmarAct"},
        "elsewhere": {"name": "elsewhere", "beamline": "OTHER", "active": True, "device_class": "x.SmarAct"},
    }
    database = tmp_path / "db.json"
    database.write_text(json.dumps(entries))
    context = FloorPlanContext(config_file=location / "floorplan.yaml", device_db=database)
    assert context.beamline == beamline
    assert [dev.name for dev in context.devices] == ["here"]


def test_location_files_are_the_example_s(location: Path):
    """A location is its floorplan.yaml plus the example's <location>_home.py and .sh, renamed."""
    assert (location / f"{location.name}_home.py").read_text() == (EXAMPLE / "example_home.py").read_text()
    launcher = (location / f"{location.name}_home.sh").read_text()
    assert f'"$HERE/{location.name}_home.py"' in launcher
    assert '"$HERE/../home_screen/launch_home.sh"' in launcher
    assert "SUBNET_CHECK=" in launcher
