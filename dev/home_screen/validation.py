"""
The keys a floorplan.yaml may use. ``check_config`` raises ``FloorPlanConfigError`` listing every unknown or
missing key, so a typo or an old key name fails at load instead of being silently ignored.
"""

from typing import Any

TOP_KEYS = {
    "beamline",
    "title",
    "toolbar",
    "layout",
    "functional_groups",
    "stations",
    "menu_skip_functional_groups",
    "areas",
    "racks",
    "rack_toolbar_tab",
    "lst_shutters",
    "icons",
}
REQUIRED_KEYS = {"beamline", "toolbar", "layout"}
LAYOUT_KEYS = {"aspect", "reference_height", "background", "border", "inactive", "columns"}
# Column kind -> its keys
COLUMN_KEYS = {
    "gap": {"gap"},
    "station": {"station", "width", "top", "height", "color", "label"},
    "area": {"area", "width", "top", "height", "color"},
    "racks": {"racks", "width", "top", "group_gap"},
}
STATION_LABELS = {"top", "center"}
RACK_GROUP_KEYS = {"range", "color"}
FUNCTIONAL_GROUP_KEYS = {"title", "icon"}
STATION_KEYS = {"title", "location_groups", "tools"}
AREA_KEYS = {"opens"}
RACK_KEYS = {"opens"}
LST_SHUTTER_KEYS = {"station", "title"}
ICON_KEYS = {"in", "at", "icon", "label", "opens", "status"}
# "opens" entry kind -> its keys
OPENS_KEYS = {
    "device": {"device", "title"},
    "devices": {"devices"},
    "lst_shutter": {"lst_shutter"},
    "screen": {"screen", "macros", "title", "icon"},
    "toolbar": {"toolbar"},
}
DEVICES_QUERY_KEYS = {"location_group", "functional_group"}


class FloorPlanConfigError(ValueError):
    """A floorplan.yaml with unknown, missing or misplaced keys."""


def check_config(config: Any, source: str = "floorplan.yaml") -> None:
    """Raise FloorPlanConfigError listing every problem in ``config``, or return if there are none."""
    problems = _Checker(config).problems()
    if problems:
        raise FloorPlanConfigError(f"{source}:\n  " + "\n  ".join(problems))


class _Checker:
    """Collects every problem in one floorplan.yaml, so they can all be reported at once."""

    def __init__(self, config: Any):
        self.config = config
        self.found: list[str] = []

    def problems(self) -> list[str]:
        if not self.keys("top level", self.config, TOP_KEYS):
            return self.found
        missing = sorted(REQUIRED_KEYS - set(self.config))
        if missing:
            self.found.append(f"top level: missing required key(s) {', '.join(missing)}")
        self.layout(self.config.get("layout"))
        self.section("functional_groups", FUNCTIONAL_GROUP_KEYS)
        self.section("stations", STATION_KEYS)
        self.section("areas", AREA_KEYS, opens=True)
        self.section("racks", RACK_KEYS, opens=True)
        self.section("lst_shutters", LST_SHUTTER_KEYS)
        for index, icon in enumerate(self.config.get("icons") or []):
            if self.keys(f"icons[{index}]", icon, ICON_KEYS):
                self.opens(f"icons[{index}].opens", icon.get("opens"))
        return self.found

    def keys(self, where: str, mapping: Any, allowed: set[str]) -> bool:
        """Note any key of ``mapping`` that isn't ``allowed``; False if it isn't a mapping at all."""
        if not isinstance(mapping, dict):
            self.found.append(f"{where}: expected a mapping, got {mapping!r}")
            return False
        unknown = sorted(str(key) for key in set(mapping) - allowed)
        if unknown:
            self.found.append(f"{where}: unknown key(s) {', '.join(unknown)} (valid: {', '.join(sorted(allowed))})")
        return True

    def kind(self, where: str, entry: Any, kinds: dict[str, set[str]]) -> str | None:
        """The one kind key ``entry`` has (e.g. "station"), checking its other keys; None if it has no single kind."""
        if not isinstance(entry, dict):
            self.found.append(f"{where}: expected a mapping, got {entry!r}")
            return None
        found = sorted(kinds.keys() & set(entry))
        if len(found) != 1:
            self.found.append(f"{where}: needs exactly one of {', '.join(sorted(kinds))}, has {sorted(entry)}")
            return None
        self.keys(where, entry, kinds[found[0]])
        return found[0]

    def layout(self, layout: Any) -> None:
        if layout is None or not self.keys("layout", layout, LAYOUT_KEYS):
            return
        if "columns" not in layout:
            self.found.append("layout: missing required key columns")
        for index, column in enumerate(layout.get("columns") or []):
            where = f"layout.columns[{index}]"
            kind = self.kind(where, column, COLUMN_KEYS)
            if kind == "station" and column.get("label", "top") not in STATION_LABELS:
                self.found.append(f"{where}: label must be one of {', '.join(sorted(STATION_LABELS))}")
            elif kind == "racks":
                for group_index, group in enumerate(column["racks"] or []):
                    self.keys(f"{where}.racks[{group_index}]", group, RACK_GROUP_KEYS)

    def section(self, name: str, allowed: set[str], opens: bool = False) -> None:
        for item, cfg in (self.config.get(name) or {}).items():
            if self.keys(f"{name}.{item}", cfg, allowed) and opens:
                self.opens(f"{name}.{item}.opens", cfg.get("opens"))

    def opens(self, where: str, entries: Any) -> None:
        for index, entry in enumerate(entries or []):
            if self.kind(f"{where}[{index}]", entry, OPENS_KEYS) == "devices":
                self.keys(f"{where}[{index}].devices", entry["devices"], DEVICES_QUERY_KEYS)
