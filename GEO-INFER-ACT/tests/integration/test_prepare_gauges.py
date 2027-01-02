"""Offline CLI contracts for the pinned three-station USGS archive."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import subprocess
import sys
from uuid import UUID

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "examples" / "prepare_gauges.py"


@pytest.fixture(scope="module")
def gauges():
    spec = importlib.util.spec_from_file_location("prepare_gauges", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def responses(tmp_path, gauges):
    archive = tmp_path / "responses"
    archive.mkdir()
    archives = []
    for index, station in enumerate(gauges.STATIONS):
        payload = {
            "type": "FeatureCollection",
            "numberReturned": 1096,
            "timeStamp": "2027-01-02T01:52:27.914120Z",
            "links": [
                {
                    "href": station.url.replace("/v0/", "/v1/"),
                    "type": "application/geo+json",
                    "rel": "self",
                    "title": "This document as GeoJSON",
                }
            ],
            "features": [
                {
                    "type": "Feature",
                    "id": str(UUID(int=index * 1096 + offset + 1)),
                    "geometry": {
                        "type": "Point",
                        "coordinates": [station.lon, station.lat],
                    },
                    "properties": {
                        "time_series_id": station.series_id,
                        "monitoring_location_id": station.id,
                        "parameter_code": "00060",
                        "statistic_id": "00003",
                        "time": day,
                        "value": str(10 * (index + 1) + offset),
                        "unit_of_measure": "ft^3/s",
                        "approval_status": "Approved",
                        "qualifier": ["ESTIMATED"]
                        if index == 1 and offset == 0
                        else None,
                        "last_modified": "2025-03-10T22:00:17.132853+00:00",
                    },
                }
                for offset, day in enumerate(gauges.DAYS)
            ],
        }
        archives.append((archive / f"{station.site}.json", payload))

    def write():
        for path, value in archives:
            path.write_text(json.dumps(value), encoding="utf-8")

    write()
    return archive, archives, write


def test_cli_writes_canonical_ordered_data_without_overwriting(
    tmp_path, gauges, responses
):
    archive, archives, write = responses
    output = tmp_path / "normalized.json"
    command = [sys.executable, str(SCRIPT), str(archive), str(output)]
    subprocess.run(command, cwd=tmp_path, check=True, timeout=30)
    original = output.read_bytes()
    data = json.loads(original)
    assert set(data) == {"stations", "days"}
    assert [station["id"] for station in data["stations"]] == [
        "USGS-11532500",
        "USGS-11482500",
        "USGS-14400000",
    ]
    assert len(data["days"]) == 1096
    assert data["days"][0] == {
        "date": "2021-10-01",
        "cfs": [10.0, 20.0, 30.0],
        "estimated": [False, True, False],
    }
    assert data["days"][-1]["date"] == "2024-09-30"
    assert original == (
        json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode("utf-8")

    for _, payload in archives:
        payload["features"].reverse()
    write()
    reordered = tmp_path / "reordered.json"
    gauges.prepare_gauges(archive, reordered)
    assert reordered.read_bytes() == original

    attempt = subprocess.run(
        command, cwd=tmp_path, capture_output=True, check=False, timeout=30
    )
    assert attempt.returncode == 1
    assert output.read_bytes() == original


@pytest.mark.parametrize(
    ("change", "diagnostic"),
    [
        ("duplicate_day", "duplicate day"),
        ("duplicate_id", "duplicate feature ID"),
        ("wrong_id", "invalid or duplicate feature ID"),
        ("wrong_series", "time_series_id"),
        ("wrong_station", "monitoring_location_id"),
        ("wrong_coordinate", "coordinates"),
        ("wrong_parameter", "parameter_code"),
        ("wrong_statistic", "statistic_id"),
        ("wrong_unit", "unit_of_measure"),
        ("wrong_approval", "approval_status"),
        ("bad_qualifier", "unexpected qualifier"),
        ("estimated_test", "held-out period"),
        ("bad_value", "invalid discharge"),
        ("next_link", "unexpected response link: next"),
        ("wrong_match_count", "unexpected row count"),
        ("missing_feature", "unexpected row count"),
        ("unknown_property", "invalid object fields"),
    ],
)
def test_invalid_archive_leaves_no_output(
    tmp_path, gauges, responses, change, diagnostic
):
    archive, archives, write = responses
    payload = archives[0][1]
    first, second, *rest = payload["features"]
    properties = first["properties"]
    property_changes = {
        "duplicate_day": ("time", second["properties"]["time"]),
        "wrong_series": ("time_series_id", "another-series"),
        "wrong_station": ("monitoring_location_id", "USGS-14400000"),
        "wrong_parameter": ("parameter_code", "00065"),
        "wrong_statistic": ("statistic_id", "00001"),
        "wrong_unit": ("unit_of_measure", "m^3/s"),
        "wrong_approval": ("approval_status", "Provisional"),
        "bad_qualifier": ("qualifier", ["UNKNOWN"]),
        "bad_value": ("value", "NaN"),
        "unknown_property": ("surprise", True),
    }
    if change in property_changes:
        key, value = property_changes[change]
        properties[key] = value
    elif change == "duplicate_id":
        first["id"] = second["id"]
    elif change == "wrong_id":
        first["id"] = "not-a-uuid"
    elif change == "wrong_coordinate":
        first["geometry"]["coordinates"].reverse()
    elif change == "estimated_test":
        rest[-1]["properties"]["qualifier"] = ["ESTIMATED"]
    elif change == "next_link":
        payload["links"].append(payload["links"][0] | {"rel": "next"})
    elif change == "wrong_match_count":
        payload["numberMatched"] = 1097
    elif change == "missing_feature":
        payload["features"].pop()
    write()

    output = tmp_path / "invalid.json"
    with pytest.raises(ValueError, match=diagnostic):
        gauges.prepare_gauges(archive, output)
    assert not output.exists()


def test_recorded_usgs_archives_reproduce_discharge_table(gauges, tmp_path):
    source = SCRIPT.parent / "gauges"
    normalized = tmp_path / "discharge.json"
    gauges.prepare_gauges(source, normalized)
    assert normalized.read_bytes() == (source / "discharge.json").read_bytes()
