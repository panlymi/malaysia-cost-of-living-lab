"""Schema contract tests validating all generated v2.0 JSON, GeoJSON, and RSS XML artifacts."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

import pytest

from mycol.config import PROJECT_ROOT, WEB_DATA_DIR

ALERTS_XML_PATH = PROJECT_ROOT / "web" / "alerts.xml"


def _load_strict_json(path: Path) -> Any:
    def _reject_constant(val: str) -> None:
        raise ValueError(f"Illegal JSON constant {val!r} in {path}")

    assert path.exists(), f"Missing snapshot artifact: {path}"
    return json.loads(path.read_text(encoding="utf-8"), parse_constant=_reject_constant)


def _assert_no_duplicate_location(label: str) -> None:
    if ", " in label:
        left, right = label.split(", ", 1)
        assert left.strip() != right.strip(), f"Duplicate location label: {label!r}"


def _max_coord_decimals(coords: Any) -> int:
    if isinstance(coords, list):
        if coords and isinstance(coords[0], (int, float)) and not isinstance(coords[0], bool):
            best = 0
            for v in coords:
                s = f"{v:.10f}".rstrip("0").rstrip(".")
                if "." in s:
                    best = max(best, len(s.split(".", 1)[1]))
            return best
        return max((_max_coord_decimals(c) for c in coords), default=0)
    return 0


def test_metadata_contract() -> None:
    meta = _load_strict_json(WEB_DATA_DIR / "metadata.json")
    required_top = {
        "generated_at",
        "pricecatcher_months",
        "pricecatcher_rows_raw",
        "pricecatcher_rows_clean",
        "quarantined_rows",
        "pricecatcher_date_min",
        "pricecatcher_date_max",
        "recent_window",
        "baseline_window",
        "basket_item_count",
        "cross_store_item_count",
        "anomaly_item_count",
        "districts_covered",
        "premises_covered",
        "crosswalk_coverage_pct",
        "vintages",
        "headline_kpis",
        "v2_features",
        "methodological_note",
    }
    assert required_top.issubset(meta.keys())

    required_kpis = {
        "latest_cpi_yoy_pct",
        "latest_core_cpi_yoy_pct",
        "latest_food_cpi_yoy_pct",
        "national_basket_rm",
        "ron95_market_rm",
        "ron95_budi95_rm",
        "ron95_savings_300l_rm",
        "diesel_eastmsia_rm",
        "diesel_budi_rm",
        "anomaly_critical_count",
        "anomaly_high_count",
        "anomaly_watch_count",
        "anomaly_abnormal_shock_count",
        "sabah_transport_peak_yoy_pct",
    }
    assert required_kpis.issubset(meta["headline_kpis"].keys())

    v2 = meta["v2_features"]
    assert {
        "geojson_districts_matched",
        "multivariate_ols_r2",
        "store_optimizer_stores",
        "prior_year_seasonality_enabled",
        "rss_feed_path",
    }.issubset(v2.keys())
    assert v2["geojson_districts_matched"] == meta["districts_covered"] == 135
    assert v2["rss_feed_path"] == "alerts.xml"
    assert v2["store_optimizer_stores"] > 0


def test_district_macro_and_geojson_contract() -> None:
    dm = _load_strict_json(WEB_DATA_DIR / "district_macro.json")
    gj = _load_strict_json(WEB_DATA_DIR / "malaysia_districts.geojson")
    an = _load_strict_json(WEB_DATA_DIR / "anomalies.json")

    assert {"window", "national_basket_total_rm", "basket_items", "districts", "correlations", "multivariate_ols"}.issubset(dm.keys())
    assert len(dm["basket_items"]) == 15
    assert len(dm["districts"]) == 135

    assert gj["type"] == "FeatureCollection"
    gj_keys: set[str] = set()
    for feat in gj["features"]:
        props = feat["properties"]
        assert set(props.keys()) == {"name", "state", "district", "display_name"}
        assert props["name"] == f"{props['state']}::{props['district']}"
        _assert_no_duplicate_location(props["display_name"])
        gj_keys.add(props["name"])
        if feat.get("geometry") and "coordinates" in feat["geometry"]:
            assert _max_coord_decimals(feat["geometry"]["coordinates"]) <= 3

    required_dist_keys = {
        "map_key",
        "state",
        "district",
        "display_name",
        "is_east_malaysia",
        "macro_fallback_level",
        "n_basket_items_obs",
        "n_premises",
        "n_obs",
        "basket_index",
        "basket_cost_rm",
        "cheapest_store_savings_pct",
        "income_median_2024",
        "income_mean_2024",
        "gini_2024",
        "poverty_abs_2024",
        "poverty_rel_2024",
        "gdp_real_2020_rm_m",
        "gdp_per_capita_2020_rm",
        "state_gdp_real_2025_rm_m",
        "population_2026_k",
        "basket_to_income_pct",
        "predicted_basket_index",
        "residual_basket_index",
        "active_alert_count",
    }
    dm_keys: set[str] = set()
    alert_counts: dict[str, int] = {}
    for a in an["alerts"]:
        mk = f"{a['state']}::{a['district']}"
        alert_counts[mk] = alert_counts.get(mk, 0) + 1

    for d in dm["districts"]:
        assert required_dist_keys.issubset(d.keys())
        assert d["map_key"] == f"{d['state']}::{d['district']}"
        _assert_no_duplicate_location(d["display_name"])
        assert isinstance(d["is_east_malaysia"], bool)
        assert isinstance(d["active_alert_count"], int) and d["active_alert_count"] == alert_counts.get(d["map_key"], 0)
        dm_keys.add(d["map_key"])

    assert dm_keys.issubset(gj_keys), f"Unmatched GeoJSON districts: {sorted(dm_keys - gj_keys)}"
    assert len(dm_keys & gj_keys) == 135

    ols = dm["multivariate_ols"]
    assert {
        "formula",
        "se_type",
        "n",
        "r_squared",
        "adj_r_squared",
        "f_stat",
        "f_pvalue",
        "coefficients",
        "simpson_paradox_note",
        "top_overpriced_residuals",
        "top_underpriced_residuals",
    }.issubset(ols.keys())
    assert ols["se_type"] == "HC3"
    assert len(ols["coefficients"]) == 5
    for c in ols["coefficients"]:
        assert {"term", "label", "beta", "se_hc3", "t_stat", "p_value", "sig"}.issubset(c.keys())
        assert c["sig"] in {"***", "**", "*", ""}
    assert len(ols["top_overpriced_residuals"]) == 5
    assert len(ols["top_underpriced_residuals"]) == 5
    for r in ols["top_overpriced_residuals"] + ols["top_underpriced_residuals"]:
        assert {
            "map_key",
            "display_name",
            "state",
            "district",
            "basket_index",
            "predicted_basket_index",
            "residual_basket_index",
        }.issubset(r.keys())
        _assert_no_duplicate_location(r["display_name"])


def test_cpi_macro_and_event_study_contract() -> None:
    cpi = _load_strict_json(WEB_DATA_DIR / "cpi_macro.json")
    assert {
        "latest_date",
        "division_labels",
        "monthly_series",
        "divisions_latest",
        "state_inflation_latest",
        "state_inflation_history",
        "event_study_diesel_transport",
    }.issubset(cpi.keys())

    es = cpi["event_study_diesel_transport"]
    assert es["reform_date"] == "2026-07-01"
    assert es["peninsular_reform_date"] == "2024-06-10"
    assert {
        "pre_window",
        "post_window",
        "sabah_pre_mean_yoy",
        "sabah_post_mean_yoy",
        "sabah_peak_yoy",
        "sabah_peak_date",
        "sarawak_post_mean_yoy",
        "labuan_post_mean_yoy",
        "peninsular_pre_mean_yoy",
        "peninsular_post_mean_yoy",
        "did_sabah_vs_peninsular_pp",
        "did_east_vs_peninsular_pp",
    }.issubset(es["summary"].keys())
    assert len(es["monthly"]) > 0
    for row in es["monthly"]:
        assert {
            "date",
            "sabah_transport_yoy",
            "sarawak_transport_yoy",
            "labuan_transport_yoy",
            "east_my_transport_yoy",
            "peninsular_transport_yoy",
            "sabah_minus_peninsular_pp",
            "east_minus_peninsular_pp",
            "diesel_pen_rm",
            "diesel_em_rm",
        }.issubset(row.keys())


def test_anomalies_and_rss_xml_contract() -> None:
    an = _load_strict_json(WEB_DATA_DIR / "anomalies.json")
    assert {
        "generated_at",
        "recent_window",
        "baseline_window",
        "prior_year_window",
        "summary",
        "alerts",
        "quarantined_samples",
    }.issubset(an.keys())
    assert {"recent_start", "recent_end", "baseline_start", "baseline_end", "available"}.issubset(
        an["prior_year_window"].keys()
    )
    s = an["summary"]
    assert {
        "total_alerts",
        "critical",
        "high",
        "watch",
        "items_scanned",
        "districts_scanned",
        "quarantined_count",
        "monsoon_seasonal",
        "abnormal_shock",
        "no_prior_benchmark",
    }.issubset(s.keys())
    assert s["monsoon_seasonal"] + s["abnormal_shock"] + s["no_prior_benchmark"] == s["total_alerts"] == len(an["alerts"])

    valid_flags = {"MONSOON_SEASONAL", "ABNORMAL_SHOCK", "NO_PRIOR_BENCHMARK"}
    for a in an["alerts"]:
        assert {
            "display_location",
            "prior_year_recent_median_rm",
            "prior_year_seasonal_pct",
            "pct_vs_prior_year",
            "excess_above_seasonal_pct",
            "seasonality_flag",
        }.issubset(a.keys())
        _assert_no_duplicate_location(a["display_location"])
        assert a["seasonality_flag"] in valid_flags

    assert ALERTS_XML_PATH.exists(), f"Missing RSS feed: {ALERTS_XML_PATH}"
    root = ET.fromstring(ALERTS_XML_PATH.read_text(encoding="utf-8"))
    assert root.tag == "rss" and root.attrib.get("version") == "2.0"
    channel = root.find("channel")
    assert channel is not None
    items = channel.findall("item")
    assert len(items) <= 50
    expected_ch = sum(1 for a in an["alerts"] if a["severity"] in {"CRITICAL", "HIGH"})
    assert len(items) == min(50, expected_ch)
    guids = set()
    for it in items:
        guid = it.find("guid")
        assert guid is not None and guid.attrib.get("isPermaLink") == "false" and guid.text
        assert guid.text not in guids
        guids.add(guid.text)
        pub = it.findtext("pubDate")
        assert pub and parsedate_to_datetime(pub) is not None
        link = it.findtext("link")
        assert link and "?tab=alerts&state=" in link


def test_store_optimizer_and_v1_snapshots_contract() -> None:
    so = _load_strict_json(WEB_DATA_DIR / "store_optimizer.json")
    dm = _load_strict_json(WEB_DATA_DIR / "district_macro.json")
    assert {"window", "basket_items", "districts"}.issubset(so.keys())
    assert len(so["basket_items"]) == 15
    assert len(so["districts"]) == len(dm["districts"]) == 135

    for dist in so["districts"]:
        assert {"map_key", "state", "district", "display_name", "item_medians", "item_maxes", "stores"}.issubset(
            dist.keys()
        )
        _assert_no_duplicate_location(dist["display_name"])
        assert len(dist["stores"]) <= 12
        for st in dist["stores"]:
            assert {"premise_code", "premise", "premise_type", "address", "items_covered", "prices"}.issubset(
                st.keys()
            )
            assert st["items_covered"] >= 4
            assert st["items_covered"] == len(st["prices"])
            assert st["address"] == st["address"].strip()
            assert all(isinstance(k, str) and v > 0 for k, v in st["prices"].items())

    cs = _load_strict_json(WEB_DATA_DIR / "cross_store.json")
    assert {"window", "format_summary", "items"}.issubset(cs.keys())
    assert len(cs["items"]) >= 15

    fs = _load_strict_json(WEB_DATA_DIR / "fuel_subsidy.json")
    assert {
        "latest_date",
        "launch_date",
        "eastmsia_transition_date",
        "latest_prices",
        "launch_prices",
        "parameters",
        "milestones",
        "weekly_series",
        "archetypes",
    }.issubset(fs.keys())
    assert len(fs["archetypes"]) == 6
