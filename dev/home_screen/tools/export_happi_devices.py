"""
Export a beamline's active happi devices to a YAML snapshot, without importing happi.

The home screens read the live happi JSON database. The tests use these snapshots instead
(tests/snapshots/), to check that config/device_types.yaml covers every device class in use.
The snapshot is taken from happi ($HAPPI_CFG). Runs with any python that has PyYAML.

Usage::

    python dev/home_screen/tools/export_happi_devices.py IP2_MODS dev/home_screen/tests/snapshots/mods_ip2.yaml
"""

import argparse
import sys
from dataclasses import asdict
from datetime import date
from pathlib import Path

import yaml

# This checkout's home_screen package (dev/home_screen)
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from home_screen.devices import happi_database_path, load_devices  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description="Export active happi devices for a beamline to YAML.")
    parser.add_argument("beamline")
    parser.add_argument("output")
    parser.add_argument("--database", default=None, help="happi JSON database (default: the path in $HAPPI_CFG)")
    args = parser.parse_args()
    print(f"Exporting active happi devices for {args.beamline} to {args.output}")

    database = args.database or happi_database_path()
    devices = sorted(load_devices(args.beamline, database), key=lambda dev: dev.name)
    with open(args.output, "w") as fd:
        fd.write(f"# Snapshot of active {args.beamline} devices from {database}, taken {date.today().isoformat()}\n")
        tool = "dev/home_screen/tools/export_happi_devices.py"
        fd.write(f"# Regenerate with: python {tool} {args.beamline} <this file>\n")
        yaml.safe_dump([asdict(dev) for dev in devices], fd, sort_keys=False)


if __name__ == "__main__":
    main()
