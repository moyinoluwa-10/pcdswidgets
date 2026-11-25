"""devices.py and device_types.yaml: loading happi entries, happi kwargs, templates, and the device types."""

import json
from pathlib import Path

import pytest
from conftest import EXAMPLE, PACKAGE_DIR, SNAPSHOTS
from home_screen.context import FloorPlanContext
from home_screen.devices import (
    DeviceInfo,
    _entry_to_info,
    ioc_heartbeats,
    load_device_types,
    load_devices,
)


def test_json_database_filters_like_happi_search(tmp_path: Path):
    db = {
        "a": {"name": "a", "beamline": "LAS", "active": True, "device_class": "x.A", "location_group": "L"},
        "b": {"name": "b", "beamline": "LAS", "active": False, "device_class": "x.A"},
        "c": {"name": "c", "beamline": "TMO", "active": True, "device_class": "x.A"},
        "d": {"name": "d", "beamline": "las", "active": True, "device_class": "x.A", "prefix": None},
    }
    path = tmp_path / "db.json"
    path.write_text(json.dumps(db))
    devices = load_devices("LAS", path)
    assert [dev.name for dev in devices] == ["a", "d"]
    assert devices[1].prefix == ""


def test_happi_kwargs_are_filled_in_from_the_entry():
    entry = {
        "name": "tt",
        "device_class": "pcdsdevices.epics_motor.SmarActTipTilt",
        "prefix": "LM1K4:X",
        "ioc_tip_suffix": "_TIP1",
        "kwargs": {"name": "{{name}}", "tip_pv": "{{ioc_tip_suffix}}", "port": "15"},
    }
    info = _entry_to_info(entry)
    assert info.kwargs == {"tip_pv": "_TIP1", "port": "15"}
    assert info.template_values()["tip_pv"] == "_TIP1"


def test_templates_fill_macros_and_status_pvs():
    types = load_device_types()
    camera = DeviceInfo(name="cam", device_class="x.LasBasler", prefix="LAS:CAM:01:")
    dtype = types["pcdsdevices.areadetector.detectors.LasBasler"]
    assert dtype.macros_for(camera)["CAM"] == "LAS:CAM:01"
    assert "ca://LAS:CAM:01:DetectorState_RBV" in dtype.indicator_channels_for(camera)
    tip_tilt = DeviceInfo(
        name="mr1",
        device_class="pcdsdevices.epics_motor.SmarActTipTilt",
        prefix="LM1K4:OPA_MP1_MR1",
        kwargs={"tip_pv": "_TIP1", "tilt_pv": "_TILT1"},
    )
    dtype = types["pcdsdevices.epics_motor.SmarActTipTilt"]
    assert dtype.macros_for(tip_tilt)["TIP"] == "LM1K4:OPA_MP1_MR1_TIP1"
    assert "ca://LM1K4:OPA_MP1_MR1_TILT1.RBV" in dtype.indicator_channels_for(tip_tilt)
    elliptec = DeviceInfo(
        name="wp1", device_class="pcdsdevices.device_types.Ell9", prefix="LM1K4:EJX:ELL:1", kwargs={"channel": "3"}
    )
    dtype = types["pcdsdevices.device_types.Ell9"]
    assert dtype.macros_for(elliptec) == {"BASE": "LM1K4:EJX:ELL:1:M3", "NAME": "wp1", "TYPE": "ELL9", "STAGE": "ell9"}


def test_every_device_type_screen_is_in_the_package():
    types = load_device_types()
    assert types["pcdsdevices.epics_motor.SmarAct"].screen_path() == str(PACKAGE_DIR / "screens" / "smaract.py")
    # The BTPS opens through the LAS toolbar and has no status dot, so it has no device type
    assert "pcdsdevices.lasers.btps.BtpsState" not in types
    for dtype in types.values():
        assert dtype.indicator_pvs, dtype.device_class
        if dtype.screen_path():
            path = Path(dtype.screen_path())
            assert path.is_file() and path.is_relative_to(PACKAGE_DIR / "screens"), dtype.device_class


@pytest.mark.parametrize("snapshot", sorted(SNAPSHOTS.glob("*.yaml")), ids=lambda path: path.stem)
def test_device_types_cover_every_snapshot(snapshot: Path):
    """device_types.yaml is the one source of truth: every class in each location's snapshot has an entry."""
    types = load_device_types()
    # A YAML snapshot is used as-is: it already holds only that beamline's active devices
    devices = load_devices("", snapshot)
    assert devices, snapshot.stem
    # The BTPS opens through the LAS toolbar, so it has no device type
    classes = {dev.device_class for dev in devices if not dev.device_class.endswith("BtpsState")}
    missing = classes - set(types)
    assert not missing, missing


def write_pvlist(ioc_data: Path, ioc: str, pvs: list[str]) -> None:
    path = ioc_data / ioc / "iocInfo" / "IOC.pvlist"
    path.parent.mkdir(parents=True)
    path.write_text("".join(f'{pv}, "calc"\n' for pv in pvs))


def test_ioc_heartbeats_reads_each_ioc_once(ioc_data: Path, monkeypatch, caplog):
    """Devices are grouped by IOC: one IOC.pvlist read per IOC; the IOC's own heartbeat wins over another one."""
    write_pvlist(ioc_data, "ioc-a", ["LAS:A:m1.VAL", "IOC:LAS:A:HEARTBEAT", "LAS:A:m2.VAL"])
    write_pvlist(ioc_data, "ioc-b", ["LAS:B:DEV:HEARTBEAT", "IOC:LAS:B:HEARTBEAT"])
    write_pvlist(ioc_data, "ioc-c", ["LAS:C:m1.VAL"])
    devices = [
        DeviceInfo(name="a1", device_class="x", ioc_name="ioc-a"),
        DeviceInfo(name="a2", device_class="x", ioc_name="ioc-a"),
        DeviceInfo(name="b1", device_class="x", ioc_name="ioc-b"),
        DeviceInfo(name="c1", device_class="x", ioc_name="ioc-c"),
        DeviceInfo(name="typo", device_class="x", ioc_name="ioc-nope"),
        DeviceInfo(name="none", device_class="x"),
    ]
    reads = []
    read_text = Path.read_text
    monkeypatch.setattr(Path, "read_text", lambda self, *a, **k: reads.append(self) or read_text(self, *a, **k))
    assert ioc_heartbeats(devices) == {"ioc-a": "IOC:LAS:A:HEARTBEAT", "ioc-b": "IOC:LAS:B:HEARTBEAT"}
    assert len(reads) == 4  # ioc-a once for both its devices, b, c, and the missing one's attempt
    assert "No heartbeat for c1: no HEARTBEAT PV" in caplog.text
    assert "No heartbeat for typo: IOC 'ioc-nope' has no" in caplog.text


def test_status_dots_watch_the_ioc_heartbeat(ioc_data: Path):
    """A device's status PVs end with its IOC's heartbeat; a device on an IOC without one is unchanged."""
    write_pvlist(ioc_data, "ioc-las-bts-mcs1", ["IOC:LAS:BTS:MCS2:01:HEARTBEAT"])
    context = FloorPlanContext(config_file=EXAMPLE / "floorplan.yaml", device_db=SNAPSHOTS / "las.yaml")
    smaract = context.device_opener(context.devices_by_name["las_bts_mcs2_01_m1"])
    assert smaract.channels[-1] == "ca://IOC:LAS:BTS:MCS2:01:HEARTBEAT"
    assert smaract.channels[:-1] == [
        "ca://LAS:BTS:MCS2:01:m1.RBV",
        "ca://LAS:BTS:MCS2:01:m1.MSTA",
        "ca://LAS:BTS:MCS2:01:m1:STATE_RBV",
    ]
    other = next(dev for dev in context.devices if dev.ioc_name and dev.ioc_name != "ioc-las-bts-mcs1")
    assert not any("HEARTBEAT" in channel for channel in context.device_opener(other).channels)


@pytest.mark.parametrize("snapshot", sorted(SNAPSHOTS.glob("*.yaml")), ids=lambda path: path.stem)
def test_snapshot_devices_name_their_ioc(snapshot: Path):
    """Every device but the BTPS (opened through the toolbar) names the IOC its heartbeat comes from."""
    devices = load_devices("", snapshot)
    assert all(dev.ioc_name for dev in devices if not dev.device_class.endswith("BtpsState"))
