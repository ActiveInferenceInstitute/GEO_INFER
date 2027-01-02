"""Regression tests: packaged Del Norte resources (dashboard bounds + intel seed).

GS-023: the Del Norte dashboard and Crescent City intel mapper must resolve
their packaged configs/data via importlib.resources from the
``geo_infer_place`` package tree — never via repo-relative parent climbs. The
only repo-checkout fallbacks are the explicit GEO_INFER_PLACE_DEL_NORTE_CONFIG
and CRESCENT_INTEL_GEO_JSON environment variables.
"""

import importlib.resources
import shutil
from pathlib import Path
from types import SimpleNamespace

import folium
import pytest

from geo_infer_test.testing import assert_packaged_config_loads


def _dashboard_cls():
    from geo_infer_place.locations.del_norte_county.dashboard import AdvancedDashboard

    return AdvancedDashboard


def test_weather_marker_requires_observed_coordinates_and_uses_normalized_speed():
    """Use the provider point and label the converted speed in km/h."""
    weather = {
        "success": True,
        "temperature": 18.0,
        "wind_speed": 10.0,
        "wind_speed_kmh": 36.0,
    }
    layer = folium.FeatureGroup(name="weather")
    dashboard = SimpleNamespace(
        dashboard_data={"weather_data": weather}, layer_groups={"weather": layer}
    )
    view = folium.Map()
    layer.add_to(view)
    _dashboard_cls()._add_weather_layer(dashboard, view)
    assert "Weather (KCEC)" not in view.get_root().render()
    weather.update(lat=41.78, lon=-124.24)
    _dashboard_cls()._add_weather_layer(dashboard, view)
    html = view.get_root().render()
    assert "Wind: 36.0 km/h" in html
    assert "41.78" in html and "-124.24" in html


def test_dashboard_tide_cache_preserves_the_utc_basis(tmp_path) -> None:
    rows = [{"t": "2024-01-01 00:00", "v": "0.0"}]
    dashboard_cls = _dashboard_cls()

    class Harness:
        output_dir = tmp_path
        dashboard_data = {}
        data_integrator = SimpleNamespace(
            calfire_client=SimpleNamespace(
                get_active_incidents=lambda: {},
                get_fire_perimeters=lambda **kwargs: {},
            ),
            noaa_client=SimpleNamespace(
                get_weather_data=lambda: {},
                get_tide_gauge_data=lambda: {
                    "time_zone": "UTC",
                    "stations": ["9419750"],
                    "series": {"9419750": {"data": rows}},
                },
            ),
            usgs_client=SimpleNamespace(get_earthquakes=lambda: {}),
        )
        _persist_json = dashboard_cls._persist_json

    dashboard = Harness()
    dashboard_cls.fetch_real_time_data(dashboard)
    dashboard.dashboard_data.clear()
    dashboard_cls.load_cached_data(dashboard)

    tide = dashboard.dashboard_data["tide_levels"]
    assert tide["time_zone"] == "UTC"
    assert tide["series"]["9419750"]["data"] == rows
    assert tide["latest"] == rows[-1]


@pytest.mark.parametrize("time_zone", ["UTC", None])
def test_dashboard_tide_popup_labels_only_explicit_utc(time_zone) -> None:
    timestamp = "2024-01-01 00:00"
    map_view = folium.Map(location=[41.7456, -124.1844])
    tides = folium.FeatureGroup().add_to(map_view)
    dashboard = SimpleNamespace(
        dashboard_data={
            "tide_levels": {
                "time_zone": time_zone,
                "latest": {"t": timestamp, "v": "0.0"},
            }
        },
        layer_groups={"tides": tides},
    )

    _dashboard_cls()._add_tide_gauge_layer(dashboard, map_view)

    html = map_view.get_root().render()
    assert f"Time: {timestamp}" in html
    assert (f"Time: {timestamp} UTC" in html) == (time_zone == "UTC")


def _bounds_harness():
    """Minimal stand-in exposing only the bounds-loading surface."""
    cls = _dashboard_cls()

    class Harness:
        county_bounds = None
        county_center = None
        _load_location_config_bounds = cls._load_location_config_bounds
        _apply_location_bounds = cls._apply_location_bounds

    return Harness()


def _packaged_analysis_config() -> Path:
    """Assert the packaged Del Norte analysis config parses and return its path."""
    assert_packaged_config_loads(
        "geo_infer_place",
        "locations/del_norte_county/config/analysis_config.yaml",
        required_sections=(
            "location",
            "analyses",
            "data_management",
            "reporting",
            "integrations",
        ),
    )
    return Path(
        str(
            importlib.resources.files(
                "geo_infer_place.locations.del_norte_county"
            ).joinpath("config/analysis_config.yaml")
        )
    )


def _packaged_seed_path() -> Path:
    """Assert the packaged Crescent City intel seed parses and return its path."""
    assert_packaged_config_loads(
        "geo_infer_place",
        "locations/del_norte_county/data/crescent-city-geo-intel.json",
        format="json",
    )
    return Path(
        str(
            importlib.resources.files(
                "geo_infer_place.locations.del_norte_county"
            ).joinpath("data/crescent-city-geo-intel.json")
        )
    )


def test_location_bounds_resolve_from_package_with_empty_cwd(
    tmp_path, monkeypatch
) -> None:
    """Default resolution works even when cwd is an empty directory."""
    monkeypatch.delenv("GEO_INFER_PLACE_DEL_NORTE_CONFIG", raising=False)
    monkeypatch.chdir(tmp_path)

    dummy = _bounds_harness()
    dummy._load_location_config_bounds()

    assert dummy.county_bounds is not None
    assert set(dummy.county_bounds) == {"north", "south", "east", "west"}
    assert dummy.county_center == [
        (dummy.county_bounds["north"] + dummy.county_bounds["south"]) / 2.0,
        (dummy.county_bounds["east"] + dummy.county_bounds["west"]) / 2.0,
    ]
    _packaged_analysis_config()


def test_location_bounds_env_override_honored(tmp_path, monkeypatch) -> None:
    """The explicit env var override is the only repo-checkout path honored."""
    override = tmp_path / "analysis_config.yaml"
    override.write_text(
        "location:\n"
        "  bounds:\n"
        "    north: 43.0\n"
        "    south: 42.0\n"
        "    east: -122.0\n"
        "    west: -123.0\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("GEO_INFER_PLACE_DEL_NORTE_CONFIG", str(override))
    monkeypatch.chdir(tmp_path)

    dummy = _bounds_harness()
    dummy._load_location_config_bounds()

    assert dummy.county_bounds["north"] == 43.0
    assert dummy.county_center == [42.5, -122.5]


def test_crescent_seed_resolves_from_package_with_empty_cwd(
    tmp_path, monkeypatch
) -> None:
    """The mapper loads the packaged seed even when cwd is an empty directory."""
    from geo_infer_place.locations.del_norte_county.crescent_city_intel import (
        CrescentCityIntelMapper,
    )

    monkeypatch.delenv("CRESCENT_INTEL_GEO_JSON", raising=False)
    monkeypatch.chdir(tmp_path)

    mapper = CrescentCityIntelMapper(seed_path=None)

    assert mapper.loaded is True
    assert mapper.source_path == _packaged_seed_path()


def test_crescent_seed_env_override_honored(tmp_path, monkeypatch) -> None:
    """CRESCENT_INTEL_GEO_JSON remains the explicit override for the seed."""
    from geo_infer_place.locations.del_norte_county.crescent_city_intel import (
        CrescentCityIntelMapper,
    )

    packaged = _packaged_seed_path()
    override = tmp_path / "crescent-city-geo-intel-copy.json"
    shutil.copyfile(packaged, override)
    monkeypatch.setenv("CRESCENT_INTEL_GEO_JSON", str(override))
    monkeypatch.chdir(tmp_path)

    mapper = CrescentCityIntelMapper(seed_path=None)

    assert mapper.loaded is True
    assert mapper.source_path == override
