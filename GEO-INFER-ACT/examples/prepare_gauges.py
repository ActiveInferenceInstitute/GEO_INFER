"""Normalize the archived USGS Water Data for the Nation daily discharge responses.

These public USGS observations were fetched on 2027-01-02 UTC from the
OGC API daily collection (https://api.waterdata.usgs.gov/ogcapi/v0/collections/daily).
The saved response links identify the canonical v1 collection. Run
`python prepare_gauges.py DOWNLOAD_DIRECTORY OUTPUT.json` offline. Dates are
USGS daily observation labels. Estimated measurements are retained with flags
in the first two water years and rejected in the final held-out water year.
"""

from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta
import gzip
import json
import math
from pathlib import Path
import re
from typing import NamedTuple
from urllib.parse import parse_qsl, urlsplit


class Station(NamedTuple):
    site: str
    name: str
    lat: float
    lon: float
    series_id: str

    @property
    def id(self) -> str:
        return f"USGS-{self.site}"

    @property
    def url(self) -> str:
        return (
            "https://api.waterdata.usgs.gov/ogcapi/v0/collections/daily/items"
            f"?monitoring_location_id={self.id}&parameter_code={PARAMETER}"
            f"&statistic_id={STATISTIC}&datetime={START}/{END}&limit=2000&f=json"
        )


STATIONS = (
    Station(
        "11532500",
        "Smith River",
        41.791476896737954,
        -124.07615146764506,
        "581316b213d34050978dad6f2ca2eb25",
    ),
    Station(
        "11482500",
        "Redwood Creek",
        41.2992896009573,
        -124.051182485208,
        "3e00985e218f429da2872f0416d37ea5",
    ),
    Station(
        "14400000",
        "Chetco River",
        42.1234427753382,
        -124.187310699326,
        "6a76134dfea04ab9ba241d72972af488",
    ),
)
START = date(2021, 10, 1)
END = date(2024, 9, 30)
TEST_START = "2023-10-01"
ACQUISITION_DATE = date(2027, 1, 2)
PARAMETER = "00060"
STATISTIC = "00003"
UNITS = "ft^3/s"
DAYS = tuple(
    (START + timedelta(days=offset)).isoformat()
    for offset in range((END - START).days + 1)
)
DAY_SET = frozenset(DAYS)
VALUE_PATTERN = re.compile(r"[0-9]+(?:\.[0-9]+)?")
FEATURE_ID_PATTERN = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate JSON member")
    return fields


def _object(
    value: object, required: set[str], *, optional: frozenset[str] = frozenset()
) -> dict:
    if (
        not isinstance(value, dict)
        or not required <= value.keys() <= required | optional
    ):
        raise ValueError(f"invalid object fields; expected {sorted(required)}")
    return value


def _utc_timestamp(value: object) -> datetime:
    if not isinstance(value, str):
        raise ValueError("expected a UTC timestamp")
    stamp = datetime.fromisoformat(value)
    if stamp.utcoffset() != timedelta(0):
        raise ValueError("expected a UTC timestamp")
    return stamp


def _check_collection(raw: object, station: Station) -> list:
    payload = _object(
        raw,
        {"type", "features", "numberReturned", "links", "timeStamp"},
        optional=frozenset({"numberMatched"}),
    )
    if payload["type"] != "FeatureCollection" or not isinstance(
        payload["features"], list
    ):
        raise ValueError("expected a GeoJSON FeatureCollection")
    if _utc_timestamp(payload["timeStamp"]).date() != ACQUISITION_DATE:
        raise ValueError("unexpected acquisition date")
    features = payload["features"]
    counts = [payload["numberReturned"], payload.get("numberMatched", len(features))]
    if len(features) != len(DAYS) or any(
        type(count) is not int or count != len(features) for count in counts
    ):
        raise ValueError("unexpected row count or incomplete USGS response")
    if not isinstance(payload["links"], list):
        raise ValueError("expected response links")
    self_links = []
    for value in payload["links"]:
        link = _object(value, {"href", "rel", "title", "type"})
        if not all(isinstance(field, str) for field in link.values()):
            raise ValueError("invalid response link")
        if link["rel"] not in {"self", "alternate", "collection"}:
            raise ValueError(f"unexpected response link: {link['rel']}")
        if link["rel"] == "self":
            self_links.append(link)
    if len(self_links) != 1 or self_links[0]["type"] != "application/geo+json":
        raise ValueError("expected one GeoJSON response self link")
    actual = urlsplit(self_links[0]["href"])
    expected = urlsplit(station.url)
    if (
        actual.scheme != expected.scheme
        or actual.netloc != expected.netloc
        or actual.path != "/ogcapi/v1/collections/daily/items"
        or actual.fragment
        or sorted(parse_qsl(actual.query, strict_parsing=True))
        != sorted(parse_qsl(expected.query, strict_parsing=True))
    ):
        raise ValueError("response self link does not match the station request")
    return features


def _read_station(
    directory: Path, station: Station, feature_ids: set[str]
) -> dict[str, tuple[float, bool]]:
    source = directory / f"{station.site}.json"
    compressed = source.with_suffix(".json.gz")
    if source.exists() and compressed.exists():
        raise ValueError(f"Ambiguous inputs for {station.site}")
    try:
        opener = gzip.open if compressed.exists() else open
        with opener(compressed if compressed.exists() else source, "rb") as stream:
            data = stream.read(1_048_577)
        if len(data) > 1_048_576:
            raise ValueError("station response exceeds one MiB")
        raw = json.loads(data, object_pairs_hook=_unique_object)
        features = _check_collection(raw, station)
        rows = {}
        for raw_feature in features:
            feature = _object(raw_feature, {"type", "id", "properties", "geometry"})
            feature_id = feature["id"]
            if (
                feature["type"] != "Feature"
                or not isinstance(feature_id, str)
                or not FEATURE_ID_PATTERN.fullmatch(feature_id)
                or feature_id in feature_ids
            ):
                raise ValueError("invalid or duplicate feature ID")
            feature_ids.add(feature_id)
            point = _object(feature["geometry"], {"type", "coordinates"})
            if point["type"] != "Point" or point["coordinates"] != [
                station.lon,
                station.lat,
            ]:
                raise ValueError("unexpected station coordinates")
            properties = _object(
                feature["properties"],
                {
                    "time_series_id",
                    "monitoring_location_id",
                    "parameter_code",
                    "statistic_id",
                    "time",
                    "value",
                    "unit_of_measure",
                    "approval_status",
                    "qualifier",
                    "last_modified",
                },
            )
            expected = {
                "time_series_id": station.series_id,
                "monitoring_location_id": station.id,
                "parameter_code": PARAMETER,
                "statistic_id": STATISTIC,
                "unit_of_measure": UNITS,
                "approval_status": "Approved",
            }
            for key, value in expected.items():
                if properties[key] != value:
                    raise ValueError(f"unexpected {key}")
            day = properties["time"]
            if not isinstance(day, str) or day not in DAY_SET or day in rows:
                raise ValueError(f"unexpected or duplicate day: {day!r}")
            if _utc_timestamp(properties["last_modified"]).date() > ACQUISITION_DATE:
                raise ValueError("last modification is later than acquisition")
            qualifier = properties["qualifier"]
            if qualifier not in (None, ["ESTIMATED"]):
                raise ValueError(f"unexpected qualifier on {day}: {qualifier!r}")
            estimated = qualifier is not None
            if estimated and day >= TEST_START:
                raise ValueError(f"estimated value in held-out period on {day}")
            value = properties["value"]
            if not isinstance(value, str) or not VALUE_PATTERN.fullmatch(value):
                raise ValueError(f"invalid discharge on {day}: {value!r}")
            cfs = float(value)
            if not math.isfinite(cfs):
                raise ValueError(f"nonfinite discharge on {day}")
            rows[day] = cfs, estimated
        return rows
    except (OSError, ValueError, EOFError) as exc:
        raise ValueError(f"{source.name}: {exc}") from exc


def prepare_gauges(directory: Path, output: Path) -> None:
    """Validate all three archives and create a canonical JSON file."""
    feature_ids: set[str] = set()
    series = [_read_station(directory, station, feature_ids) for station in STATIONS]
    result = {
        "stations": [
            {
                "id": station.id,
                "name": station.name,
                "lat": station.lat,
                "lon": station.lon,
                "series_id": station.series_id,
                "url": station.url,
                "parameter_code": PARAMETER,
                "statistic_id": STATISTIC,
                "unit_of_measure": UNITS,
                "approval_status": "Approved",
                "acquired_utc_date": ACQUISITION_DATE.isoformat(),
            }
            for station in STATIONS
        ],
        "days": [
            {
                "date": day,
                "cfs": [station[day][0] for station in series],
                "estimated": [station[day][1] for station in series],
            }
            for day in DAYS
        ],
    }
    data = json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False)
    with output.open("xb") as stream:
        stream.write((data + "\n").encode("utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Normalize three saved USGS gauge responses."
    )
    parser.add_argument(
        "input", type=Path, help="directory containing station JSON responses"
    )
    parser.add_argument("output", type=Path, help="new normalized JSON path")
    args = parser.parse_args()
    try:
        prepare_gauges(args.input, args.output)
    except (OSError, ValueError, EOFError) as exc:
        parser.exit(1, f"{parser.prog}: {exc}\n")


if __name__ == "__main__":
    main()
