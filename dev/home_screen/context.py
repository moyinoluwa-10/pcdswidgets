"""
``FloorPlanContext``: a location's floorplan.yaml, toolbar and happi devices, turned into Openers. What only the
laser hall has (rack PDUs, LST shutters) is in laser_hall.py.
"""

import logging
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml
from qtpy.QtWidgets import QWidget

from . import laser_hall
from .devices import (
    CONFIG_DIR,
    SCREENS_DIR,
    DeviceInfo,
    DeviceScreenCache,
    DeviceType,
    ioc_heartbeats,
    load_device_types,
    load_devices,
    load_screen,
)
from .openers import DockScreen, Opener
from .validation import check_config

logger = logging.getLogger(__name__)

# happi functional_group -> menu title and icon, for every location
FUNCTIONAL_GROUPS_FILE = CONFIG_DIR / "functional_groups.yaml"


class FloorPlanContext:
    """Loads the configs once and turns ``opens`` entries into Openers."""

    def __init__(
        self,
        config_file: str | os.PathLike,
        toolbar_file: str | os.PathLike | None = None,
        device_db: str | os.PathLike | None = None,
        beamline: str | None = None,
    ):
        """
        ``config_file``: the location's floorplan.yaml. The toolbar and beamline default to its ``toolbar``
        (absolute, or relative to it) and ``beamline`` entries. Raises FloorPlanConfigError if the file has unknown
        or missing keys.
        """
        self.config_file = Path(config_file).resolve()
        with open(self.config_file) as fd:
            self.config: dict[str, Any] = yaml.safe_load(fd)
        check_config(self.config, str(self.config_file))
        self.beamline = beamline or self.config["beamline"]
        self.title = self.config.get("title") or f"{self.beamline} Home"
        self.toolbar_file = Path(toolbar_file) if toolbar_file else self.config_file.parent / self.config["toolbar"]
        # A location's own screens (next to its floorplan.yaml), for screens only it uses
        self.location_screens = self.config_file.parent / "screens"
        with open(self.toolbar_file) as fd:
            self.toolbar: dict[str, Any] = yaml.safe_load(fd) or {}
        self.devices = load_devices(self.beamline, device_db)
        self.devices_by_name = {dev.name: dev for dev in self.devices}
        # ioc_name -> heartbeat PV: one IOC.pvlist read per IOC, added to each of its devices' status PVs
        self.heartbeats = ioc_heartbeats(self.devices)
        self.types = load_device_types()
        self.screens = DeviceScreenCache(self.types)
        self._screen_cache: dict[str, QWidget] = {}
        self._dock_screens: dict[str, DockScreen] = {}
        # happi functional_group -> menu title and icon: the package's, plus or overridden by the location's
        with open(FUNCTIONAL_GROUPS_FILE) as fd:
            self.functional_groups: dict[str, dict[str, str]] = {
                **yaml.safe_load(fd),
                **self.config.get("functional_groups", {}),
            }

    def dock_screen(self, key: str, make: Callable[[], QWidget]) -> DockScreen:
        """The screen for ``key`` in its DockScreen, built once and shared by every opener of it."""
        if key not in self._dock_screens:
            self._dock_screens[key] = DockScreen(make())
        return self._dock_screens[key]

    # Openers for each kind of entry

    def device_opener(self, device: DeviceInfo, title: str = "") -> Opener:
        dtype = self.types.get(device.device_class)
        group = self.functional_groups.get(device.functional_group, {})
        return Opener(
            title=title or device.name,
            icon=group.get("icon", "cube"),
            build=lambda: self.dock_screen(f"device|{device.name}", lambda: self.screens.display_for_device(device)),
            channels=self.status_channels(device, dtype),
            tooltip=f"{device.name}\n{device.device_class}\n{device.prefix}",
            device_name=device.name,
        )

    def status_channels(self, device: DeviceInfo, dtype: DeviceType | None) -> list[str]:
        """What a device's status dot watches: its class's status PVs, then its IOC's heartbeat."""
        channels = dtype.indicator_channels_for(device) if dtype is not None else []
        heartbeat = self.heartbeats.get(device.ioc_name)
        return [*channels, f"ca://{heartbeat}"] if heartbeat else channels

    def devices_matching(
        self, location_groups: list[str], functional_groups: list[str] | None = None
    ) -> list[DeviceInfo]:
        return [
            dev
            for dev in self.devices
            if dev.location_group in location_groups
            and (functional_groups is None or dev.functional_group in functional_groups)
        ]

    def functional_group_menus(self, devices: list[DeviceInfo]) -> list[Opener]:
        """One sub-menu per functional_group, in the order of the ``functional_groups`` config."""
        order = list(self.functional_groups)
        groups: dict[str, list[DeviceInfo]] = {}
        for dev in devices:
            groups.setdefault(dev.functional_group, []).append(dev)
        openers = []
        for group in sorted(groups, key=lambda g: (order.index(g) if g in order else len(order), g)):
            cfg = self.functional_groups.get(group, {})
            openers.append(
                Opener(
                    title=cfg.get("title", group),
                    icon=cfg.get("icon", "cube"),
                    children=[self.device_opener(dev) for dev in sorted(groups[group], key=lambda d: d.name)],
                )
            )
        return openers

    def find_screen(self, screen: str) -> Path:
        """A screen named in floorplan.yaml: absolute, in the location's own screens/, or in this package's."""
        path = Path(screen)
        if path.is_absolute():
            return path
        if (self.location_screens / path).is_file():
            return self.location_screens / path
        return SCREENS_DIR / path

    def screen_opener(self, entry: dict[str, Any], icon: str = "window-maximize") -> Opener:
        path = self.find_screen(entry["screen"])
        macros = {key: str(val) for key, val in (entry.get("macros") or {}).items()}
        title = entry.get("title") or path.stem
        key = f"{path}|{sorted(macros.items())}"

        def build() -> QWidget:
            if key not in self._screen_cache:
                self._screen_cache[key] = load_screen(path, macros, title)
            return self.dock_screen(f"screen|{key}", lambda: self._screen_cache[key])

        return Opener(title=title, icon=entry.get("icon", icon), build=build, tooltip=str(path))

    def toolbar_opener(self, tab: str, button: str, title: str = "") -> Opener:
        """
        A LUCID-style toolbar button. A button with several ``commands`` and ``titles`` is a menu in the
        toolbar: pass ``title`` to pick one of them, or get a group with one opener per command.
        """
        try:
            cfg = self.toolbar[tab]["buttons"][button]
            commands = list(cfg["commands"])
            titles = list(cfg.get("titles") or [])
            if title:
                commands = [commands[titles.index(title)]]
        except (KeyError, ValueError):
            logger.error(f"No toolbar button {button!r} {title!r} in tab {tab!r}")
            return Opener(title=f"{title or button} (missing)", icon="exclamation-triangle")
        external = {"icon": "external", "tooltip": "Opens in its own window"}
        # A button with several commands, each with its own title, is a menu: one entry per command
        is_menu = not title and len(commands) > 1 and len(titles) == len(commands)
        if is_menu:
            children = [
                Opener(title=name, command=[command], **external)
                for name, command in zip(titles, commands, strict=True)
            ]
            return Opener(title=button, icon="external", children=children)
        return Opener(title=title or button, command=commands, **external)

    def resolve(self, entries: list[dict[str, Any]]) -> list[Opener]:
        """Turn an ``opens`` list from the config into Openers."""
        openers = []
        for entry in entries:
            if "device" in entry:
                device = self.devices_by_name.get(entry["device"])
                if device is None:
                    logger.error(f"Device {entry['device']} is not an active {self.beamline} device")
                    continue
                openers.append(self.device_opener(device, entry.get("title", "")))
            elif "devices" in entry:
                query = entry["devices"]
                devices = self.devices_matching(query.get("location_group", []), query.get("functional_group"))
                openers.extend(self.functional_group_menus(devices))
            elif "lst_shutter" in entry:
                openers.append(laser_hall.lst_shutter_opener(self, entry["lst_shutter"]))
            elif "screen" in entry:
                openers.append(self.screen_opener(entry))
            elif "toolbar" in entry:
                openers.append(self.toolbar_opener(*entry["toolbar"]))
            else:
                logger.error(f"Unknown opens entry {entry}")
        return openers

    def station_openers(self, station: str, cfg: dict[str, Any]) -> list[Opener]:
        """
        Every control in a station (a MODS station or a laser hall bay): its devices by functional group, then its
        LST shutters (laser hall), then its tools (toolbar buttons).
        """
        skip = set(self.config.get("menu_skip_functional_groups", []))
        devices = [
            dev
            for dev in self.devices_matching(cfg.get("location_groups", [station]))
            if dev.functional_group not in skip
        ]
        openers = self.functional_group_menus(devices)
        openers.extend(laser_hall.lst_shutter_menu(self, station))
        tools = [self.toolbar_opener(*tool) for tool in cfg.get("tools", [])]
        if tools:
            openers.append(Opener(title="Tools", icon="tools", children=tools))
        return openers
