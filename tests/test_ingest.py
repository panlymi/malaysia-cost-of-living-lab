"""Offline unit tests for crosswalk, PriceCatcher hygiene, and ingestion contracts."""

from __future__ import annotations

import pandas as pd
import pytest

from mycol import config, crosswalk, ingest


def test_crosswalk_has_50_entries() -> None:
    assert len(crosswalk.DISTRICT_CROSSWALK) == 50


@pytest.mark.parametrize(
    ("pc_state", "pc_district", "expected"),
    [(s, d, exp) for (s, d), exp in crosswalk.DISTRICT_CROSSWALK.items()],
)
def test_canonicalize_district_all_crosswalk_entries(
    pc_state: str,
    pc_district: str,
    expected: tuple[str, str, str],
) -> None:
    assert crosswalk.canonicalize_district(pc_state, pc_district) == expected
    # Whitespace-padded inputs should resolve identically
    assert crosswalk.canonicalize_district(f" {pc_state} ", f" {pc_district} ") == expected


def test_canonicalize_district_special_cases() -> None:
    # Perlis, KL, Labuan, Putrajaya explicit checks
    assert crosswalk.canonicalize_district("Perlis", "Kangar") == ("Perlis", "Perlis", "state")
    assert crosswalk.canonicalize_district("Perlis", "Arau") == ("Perlis", "Perlis", "state")
    assert crosswalk.canonicalize_district("Perlis", "Padang Besar") == ("Perlis", "Perlis", "state")
    assert crosswalk.canonicalize_district("W.P. Kuala Lumpur", "Bukit Bintang") == (
        "W.P. Kuala Lumpur",
        "W.P. Kuala Lumpur",
        "state",
    )
    assert crosswalk.canonicalize_district("W.P. Labuan", "W.P Labuan") == (
        "W.P. Labuan",
        "W.P. Labuan",
        "state",
    )
    assert crosswalk.canonicalize_district("W.P. Putrajaya", "Wp Putrajaya") == (
        "W.P. Putrajaya",
        "W.P. Putrajaya",
        "state",
    )
    # Cyberjaya maps to Selangor / Sepang district level, NOT Putrajaya state fallback
    assert crosswalk.canonicalize_district("W.P. Putrajaya", "Cyberjaya") == (
        "Selangor",
        "Sepang",
        "district",
    )
    # Unknown district in state fallback territory still falls back to state
    assert crosswalk.canonicalize_district("W.P. Kuala Lumpur", "Other Area") == (
        "W.P. Kuala Lumpur",
        "W.P. Kuala Lumpur",
        "state",
    )
    # Standard matched district passes through unchanged
    assert crosswalk.canonicalize_district("Johor", "Johor Bahru") == (
        "Johor",
        "Johor Bahru",
        "district",
    )


def test_apply_crosswalk_and_missing_cols() -> None:
    df = pd.DataFrame(
        {
            "premise_code": [1, 2, 3],
            "state": ["Johor", "W.P. Putrajaya", "Perlis"],
            "district": ["Ledang", "Cyberjaya", "Kangar"],
        }
    )
    out = crosswalk.apply_crosswalk(df)
    assert list(out["od_state"]) == ["Johor", "Selangor", "Perlis"]
    assert list(out["od_district"]) == ["Tangkak", "Sepang", "Perlis"]
    assert list(out["macro_fallback_level"]) == ["district", "district", "state"]

    # Empty DataFrame preserves expected columns
    empty_out = crosswalk.apply_crosswalk(df.iloc[:0])
    assert {"od_state", "od_district", "macro_fallback_level"}.issubset(empty_out.columns)

    with pytest.raises(ValueError, match="missing required columns"):
        crosswalk.apply_crosswalk(pd.DataFrame({"state": ["Johor"]}))


def test_clean_pricecatcher_tables_hygiene_and_whitespace() -> None:
    raw_prices = pd.DataFrame(
        {
            "date": ["2026-11-01", "2026-11-02", "2026-11-03", "2026-11-04", "2026-11-05", "2026-11-06"],
            "premise_code": [10, -1, 10, 10, 10, 10],
            "item_code": [1, 1, -1, 1, 1, 1],
            "price": [9.50, 8.00, 7.00, None, 0.0, -3.50],
        }
    )
    raw_items = pd.DataFrame(
        {
            "item_code": [-1, 1],
            "item": ["UNKNOWN", "  AYAM BERSIH - STANDARD  "],
            "unit": ["NA", "1kg "],
        }
    )
    raw_premises = pd.DataFrame(
        {
            "premise_code": [-1, 10, 20],
            "premise": ["UNKNOWN", " Pasar A ", "Kedai B"],
            "premise_type": ["NA", "Pasar Basah ", " Pasar Basah"],
            "state": ["NA", "Perak ", "W.P. Putrajaya"],
            "district": ["NA", "Gerik ", "Cyberjaya"],
        }
    )

    prices, items, premises, raw_rows, clean_rows = ingest.clean_pricecatcher_tables(
        raw_prices, raw_items, raw_premises
    )

    assert raw_rows == 6
    assert clean_rows == 1
    assert len(prices) == 1
    assert pd.api.types.is_datetime64_any_dtype(prices["date"])
    assert int(prices.loc[0, "premise_code"]) == 10
    assert int(prices.loc[0, "item_code"]) == 1
    assert float(prices.loc[0, "price"]) == pytest.approx(9.50)

    assert list(items["item_code"]) == [1]
    assert items.loc[0, "item"] == "AYAM BERSIH - STANDARD"
    assert items.loc[0, "unit"] == "1kg"

    assert list(premises["premise_code"]) == [10, 20]
    assert set(premises["premise_type"]) == {"Pasar Basah"}
    assert list(premises["od_state"]) == ["Perak", "Selangor"]
    assert list(premises["od_district"]) == ["Hulu Perak", "Sepang"]
    assert list(premises["macro_fallback_level"]) == ["district", "district"]


def test_load_all_data_contract(monkeypatch: pytest.MonkeyPatch) -> None:
    empty = pd.DataFrame({"date": pd.to_datetime([])})
    pc_payload = {
        "prices": pd.DataFrame({"date": pd.to_datetime([]), "premise_code": [], "item_code": [], "price": []}),
        "items": pd.DataFrame({"item_code": []}),
        "premises": pd.DataFrame({"premise_code": [], "od_state": [], "od_district": [], "macro_fallback_level": []}),
        "months": ["2026-11", "2026-12"],
        "raw_rows": 100,
        "clean_rows": 95,
    }

    monkeypatch.setattr(ingest, "fetch_cpi_core", lambda **kw: empty.copy())
    monkeypatch.setattr(ingest, "fetch_cpi_headline", lambda **kw: empty.copy())
    monkeypatch.setattr(ingest, "fetch_cpi_state_inflation", lambda **kw: empty.copy())
    monkeypatch.setattr(
        ingest,
        "fetch_hies_district",
        lambda **kw: (empty.copy(), empty.copy(), empty.copy()),
    )
    monkeypatch.setattr(
        ingest,
        "fetch_hies_state",
        lambda **kw: (empty.copy(), empty.copy()),
    )
    monkeypatch.setattr(ingest, "fetch_gdp_district", lambda **kw: empty.copy())
    monkeypatch.setattr(ingest, "fetch_gdp_state", lambda **kw: empty.copy())
    monkeypatch.setattr(ingest, "fetch_population_district", lambda **kw: empty.copy())
    monkeypatch.setattr(ingest, "fetch_fuelprice", lambda **kw: empty.copy())
    monkeypatch.setattr(ingest, "fetch_pricecatcher", lambda **kw: pc_payload)

    data = ingest.load_all_data(months=["2026-11", "2026-12"], refresh=False)

    expected_keys = {
        "cpi_core",
        "cpi_headline",
        "cpi_state_inflation",
        "hies_inequality_district",
        "hies_income_district",
        "hies_poverty_district",
        "hies_inequality_state",
        "hies_income_state",
        "gdp_district",
        "gdp_state",
        "population_district",
        "fuelprice",
        "pricecatcher",
    }
    assert set(data.keys()) == expected_keys
    assert data["pricecatcher"]["months"] == ["2026-11", "2026-12"]
    assert data["pricecatcher"]["clean_rows"] == 95


def test_config_constants() -> None:
    assert len(config.BASKET_ITEM_CODES) == 15
    assert "overall" in config.COICOP_DIVISIONS
    assert all(f"{i:02d}" in config.COICOP_DIVISIONS for i in range(1, 14))
    assert config.FUEL_PARAMS["budi95_monthly_cap_l"] == 300
    assert config.OUTLIER_MAX_RATIO == 4.0
    assert config.OUTLIER_MIN_RATIO == 0.2
    assert config.STATE_MACRO_FALLBACK == {
        "Perlis",
        "W.P. Kuala Lumpur",
        "W.P. Labuan",
        "W.P. Putrajaya",
    }
