"""The example floorplan.yaml against the LAS toolbar and happi snapshot: every option resolves."""

import json
from pathlib import Path

import yaml
from conftest import EXAMPLE
from home_screen.context import FloorPlanContext
from home_screen.laser_hall import rack_names, rack_openers


def area_openers(context: FloorPlanContext) -> dict[str, list]:
    """What every drawn area opens (stations, areas and racks), by area name."""
    config = context.config
    openers = {}
    for column in config["layout"]["columns"]:
        if "station" in column:
            name = column["station"]
            openers[name] = context.station_openers(name, config.get("stations", {}).get(name, {}))
        elif "area" in column:
            name = column["area"]
            openers[name] = context.resolve(config.get("areas", {}).get(name, {}).get("opens", []))
        elif "racks" in column:
            for group in column["racks"]:
                for rack in rack_names(group["range"]):
                    openers[rack] = rack_openers(context, rack, (config.get("racks") or {}).get(rack, {}))
    return openers


def leaves(openers: list) -> list:
    return [leaf for opener in openers for leaf in opener.leaves()]


def test_config_names_beamline_title_and_toolbar(example: FloorPlanContext):
    assert example.beamline == "LAS" and example.title
    assert example.toolbar_file.is_file()


def test_layout_columns_fit_the_drawing(example: FloorPlanContext):
    for column in example.config["layout"]["columns"]:
        if "top" in column and "height" in column:
            assert 0 <= column["top"] and column["top"] + column["height"] <= 100, column


def test_icons_sit_in_known_areas(example: FloorPlanContext):
    areas = area_openers(example)
    for icon in example.config["icons"]:
        assert icon["in"] in areas, icon
        assert all(0 <= value <= 100 for value in icon.get("at", [50, 50])), icon


def test_every_reference_resolves(example: FloorPlanContext):
    """Every device, screen and toolbar button the config names exists ("(missing)" otherwise)."""
    for icon in example.config["icons"]:
        found = leaves(example.resolve(icon["opens"]))
        assert found, icon
        assert all(leaf.dockable or leaf.command for leaf in found), icon
        assert not [leaf.title for leaf in found if "(missing)" in leaf.title], icon
    areas = area_openers(example)
    # Racks without a PDU button are drawn grey; every other area opens something
    assert all(openers for name, openers in areas.items() if name not in rack_names("R01-R05"))
    assert areas["R05"] and areas["R03"]
    for name, openers in areas.items():
        assert not [leaf.title for leaf in leaves(openers) if "(missing)" in leaf.title], name
        for leaf in leaves(openers):
            if leaf.dockable and leaf.tooltip.endswith((".ui", ".py")):
                assert Path(leaf.tooltip).is_file(), (name, leaf.tooltip)


def test_status_pvs_are_filled_in(example: FloorPlanContext):
    """Status dots watch real PVs: every per-device template (prefix, tip_pv, channel, ...) is filled in."""
    for icon in example.config["icons"]:
        channels = [address for opener in example.resolve(icon["opens"]) for address in opener.all_channels()]
        assert not [address for address in channels if "{" in address], icon
        assert all(address.startswith(("ca://", "calc://")) for address in channels), icon


def test_functional_groups_add_to_the_package_s(example: FloorPlanContext):
    """A floorplan.yaml's functional_groups add to config/functional_groups.yaml, which keeps its order."""
    groups = example.functional_groups
    assert list(groups)[:2] == ["cameras", "smaract"] and "BTPS" in groups


def test_context_loads_its_beamline_from_a_happi_database(tmp_path: Path):
    """With a happi JSON database (what the home screens use), only the floorplan.yaml's beamline is loaded."""
    beamline = yaml.safe_load((EXAMPLE / "floorplan.yaml").read_text())["beamline"]
    entries = {
        "here": {"name": "here", "beamline": beamline, "active": True, "device_class": "x.SmarAct"},
        "off": {"name": "off", "beamline": beamline, "active": False, "device_class": "x.SmarAct"},
        "elsewhere": {"name": "elsewhere", "beamline": "OTHER", "active": True, "device_class": "x.SmarAct"},
    }
    database = tmp_path / "db.json"
    database.write_text(json.dumps(entries))
    context = FloorPlanContext(config_file=EXAMPLE / "floorplan.yaml", device_db=database)
    assert context.beamline == beamline
    assert [dev.name for dev in context.devices] == ["here"]


def test_station_menus(example: FloorPlanContext):
    """A station's menu: its devices by functional group (skipping menu_skip_functional_groups), then its LST
    shutters, then its tools. Only the station an LST shutter names gets it."""
    config = example.config
    bay1 = [opener.title for opener in example.station_openers("Bay 1", config["stations"]["Bay 1"])]
    bay4 = [opener.title for opener in example.station_openers("Bay 4", config["stations"]["Bay 4"])]
    assert bay1[-2:] == ["LST Shutters", "Tools"] and "Beam Transport Protection" not in bay1
    assert "LST Shutters" not in bay4 and bay4
