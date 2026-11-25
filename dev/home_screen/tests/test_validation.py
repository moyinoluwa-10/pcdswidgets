"""validation.py: unknown, missing and misplaced floorplan.yaml keys fail at load, with a message naming them."""

import copy

import pytest
import yaml
from conftest import EXAMPLE, SNAPSHOTS
from home_screen.context import FloorPlanContext
from home_screen.validation import FloorPlanConfigError, check_config


@pytest.fixture
def config() -> dict:
    return yaml.safe_load((EXAMPLE / "floorplan.yaml").read_text())


def problems(config: dict) -> str:
    with pytest.raises(FloorPlanConfigError) as error:
        check_config(config, "test.yaml")
    return str(error.value)


def test_the_example_is_valid(config: dict):
    check_config(config)


@pytest.mark.parametrize(
    "old,new",
    [
        ("functions", "functional_groups"),
        ("hall", "layout"),
        ("bays", "stations"),
        ("shutters", "lst_shutters"),
        ("bay_menu_skip_functional_groups", "menu_skip_functional_groups"),
    ],
)
def test_old_top_level_names_are_rejected(config: dict, old: str, new: str):
    config[old] = config.pop(new)
    message = problems(config)
    assert f"unknown key(s) {old}" in message and new in message


def test_every_problem_is_listed(config: dict):
    broken = copy.deepcopy(config)
    del broken["toolbar"]
    broken["layout"]["columns"].append({"bay": "Bay 9", "width": 5})
    bay = len(broken["layout"]["columns"]) - 1
    broken["layout"]["columns"][1]["label"] = "left"
    broken["stations"]["Bay 4"]["locations"] = ["Bay 4"]
    broken["icons"][2]["opens"] = [{"shutter": "LS1"}]
    broken["areas"]["BTS"]["opens"][0]["devices"]["function"] = ["cameras"]
    message = problems(broken)
    for expected in [
        "missing required key(s) toolbar",
        f"layout.columns[{bay}]: needs exactly one of area, gap, racks, station",
        "layout.columns[1]: label must be one of center, top",
        "stations.Bay 4: unknown key(s) locations",
        "icons[2].opens[0]: needs exactly one of",
        "areas.BTS.opens[0].devices: unknown key(s) function",
    ]:
        assert expected in message, expected


def test_context_refuses_an_invalid_file(tmp_path, config: dict):
    config["functions"] = config.pop("functional_groups")
    path = tmp_path / "floorplan.yaml"
    path.write_text(yaml.safe_dump(config))
    with pytest.raises(FloorPlanConfigError, match="functions"):
        FloorPlanContext(config_file=path, device_db=SNAPSHOTS / "las.yaml")
