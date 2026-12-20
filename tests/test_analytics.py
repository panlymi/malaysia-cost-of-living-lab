"""Offline unit tests for outlier quarantine, spatial basket index, fuel model, and anomaly detection."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pandas as pd
import pytest

from mycol.analytics import (
    _compute_correlation,
    compute_cpi_macro,
    compute_cross_store,
    compute_district_macro,
    quarantine_outliers,
)
from mycol.anomalies import detect_anomalies, format_anomaly_digest
from mycol.build_snapshots import _write_json
from mycol.config import BASKET_ITEM_CODES
from mycol.fuel_model import (
    build_fuel_subsidy_snapshot,
    calculate_diesel_monthly,
    calculate_ron95_monthly,
)


def _sample_items(codes: list[int] | None = None, group: str = "BARANGAN SEGAR") -> pd.DataFrame:
    target = codes if codes is not None else BASKET_ITEM_CODES
    return pd.DataFrame(
        [
            {
                "item_code": c,
                "item": f"Staple {c}",
                "unit": "1kg",
                "item_group": group,
                "item_category": "TEST",
            }
            for c in target
        ]
    )


def _sample_premises() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "premise_code": 1,
                "premise": "Cheap Mart",
                "premise_type": "Hypermarket",
                "state": "Selangor",
                "district": "Petaling",
                "od_state": "Selangor",
                "od_district": "Petaling",
                "macro_fallback_level": "district",
            },
            {
                "premise_code": 2,
                "premise": "Mid Mart",
                "premise_type": "Pasar Mini",
                "state": "Selangor",
                "district": "Petaling",
                "od_state": "Selangor",
                "od_district": "Petaling",
                "macro_fallback_level": "district",
            },
            {
                "premise_code": 3,
                "premise": "Sabah Store",
                "premise_type": "Kedai Runcit",
                "state": "Sabah",
                "district": "Kota Kinabalu",
                "od_state": "Sabah",
                "od_district": "Kota Kinabalu",
                "macro_fallback_level": "district",
            },
            {
                "premise_code": 4,
                "premise": "Sparse Store",
                "premise_type": "Kedai Runcit",
                "state": "Perlis",
                "district": "Kangar",
                "od_state": "Perlis",
                "od_district": "Perlis",
                "macro_fallback_level": "state",
            },
        ]
    )


def _empty_macro_bundle() -> dict[str, pd.DataFrame]:
    return {
        "hies_income_district": pd.DataFrame(
            [
                {
                    "date": pd.Timestamp("2024-01-01"),
                    "state": "Selangor",
                    "district": "Petaling",
                    "income_median": 9000.0,
                    "income_mean": 11500.0,
                },
                {
                    "date": pd.Timestamp("2024-01-01"),
                    "state": "Sabah",
                    "district": "Kota Kinabalu",
                    "income_median": 6000.0,
                    "income_mean": 7800.0,
                },
            ]
        ),
        "hies_inequality_district": pd.DataFrame(
            [
                {
                    "date": pd.Timestamp("2024-01-01"),
                    "state": "Selangor",
                    "district": "Petaling",
                    "gini": 0.36,
                },
                {
                    "date": pd.Timestamp("2024-01-01"),
                    "state": "Sabah",
                    "district": "Kota Kinabalu",
                    "gini": 0.41,
                },
            ]
        ),
        "hies_poverty_district": pd.DataFrame(
            [
                {
                    "date": pd.Timestamp("2024-01-01"),
                    "state": "Selangor",
                    "district": "Petaling",
                    "poverty_absolute": 1.2,
                    "poverty_relative": 8.5,
                },
                {
                    "date": pd.Timestamp("2024-01-01"),
                    "state": "Sabah",
                    "district": "Kota Kinabalu",
                    "poverty_absolute": 6.4,
                    "poverty_relative": 14.2,
                },
            ]
        ),
        "hies_income_state": pd.DataFrame(
            [
                {
                    "date": pd.Timestamp("2024-01-01"),
                    "state": "Perlis",
                    "income_median": 4950.0,
                    "income_mean": 5996.0,
                }
            ]
        ),
        "hies_inequality_state": pd.DataFrame(
            [{"date": pd.Timestamp("2024-01-01"), "state": "Perlis", "gini": 0.334}]
        ),
        "gdp_district": pd.DataFrame(
            [
                {
                    "date": pd.Timestamp("2020-01-01"),
                    "state": "Selangor",
                    "district": "Petaling",
                    "value": 100000.0,
                },
                # Exercise alias normalization (Seberang Perai Utara -> S.P.Utara)
                {
                    "date": pd.Timestamp("2020-01-01"),
                    "state": "Pulau Pinang",
                    "district": "Seberang Perai Utara",
                    "value": 20000.0,
                },
            ]
        ),
        "gdp_state": pd.DataFrame(
            [
                {"date": pd.Timestamp("2025-01-01"), "state": "Selangor", "value": 400000.0},
                {"date": pd.Timestamp("2025-01-01"), "state": "Sabah", "value": 85000.0},
            ]
        ),
        "population_district": pd.DataFrame(
            [
                {
                    "date": pd.Timestamp("2020-01-01"),
                    "state": "Selangor",
                    "district": "Petaling",
                    "population": 2000.0,
                },
                {
                    "date": pd.Timestamp("2026-01-01"),
                    "state": "Selangor",
                    "district": "Petaling",
                    "population": 2300.0,
                },
                {
                    "date": pd.Timestamp("2026-01-01"),
                    "state": "Sabah",
                    "district": "Kota Kinabalu",
                    "population": 550.0,
                },
            ]
        ),
    }


def test_quarantine_outliers_catches_high_and_low_extremes() -> None:
    items = _sample_items([1])
    premises = _sample_premises()
    rows = [
        {"date": pd.Timestamp("2026-12-10"), "premise_code": 1, "item_code": 1, "price": 10.0},
        {"date": pd.Timestamp("2026-12-11"), "premise_code": 2, "item_code": 1, "price": 10.0},
        {"date": pd.Timestamp("2026-12-12"), "premise_code": 3, "item_code": 1, "price": 10.5},
        {"date": pd.Timestamp("2026-12-13"), "premise_code": 1, "item_code": 1, "price": 9.8},
        {"date": pd.Timestamp("2026-12-14"), "premise_code": 2, "item_code": 1, "price": 40.0},  # exact 4.0x kept
        {"date": pd.Timestamp("2026-12-15"), "premise_code": 3, "item_code": 1, "price": 2.0},   # exact 0.2x kept
        {"date": pd.Timestamp("2026-12-16"), "premise_code": 1, "item_code": 1, "price": 95.0},  # >4.0x quarantined
        {"date": pd.Timestamp("2026-12-17"), "premise_code": 2, "item_code": 1, "price": 0.5},   # <0.2x quarantined
    ]
    clean, samples, count = quarantine_outliers(pd.DataFrame(rows), items, premises)

    assert count == 2
    assert len(clean) == 6
    assert len(samples) == 2
    # Most extreme row is 0.5 vs 10.0 (20x inverse ratio) before 95.0 vs 10.0 (9.5x ratio)
    assert samples[0]["price_rm"] == pytest.approx(0.5)
    assert samples[0]["reason"] == "below_0.2x_median"
    assert samples[1]["price_rm"] == pytest.approx(95.0)
    assert samples[1]["reason"] == "above_4x_median"
    assert set(samples[0].keys()) == {
        "date",
        "item_code",
        "item",
        "unit",
        "premise",
        "premise_type",
        "state",
        "district",
        "price_rm",
        "national_median_rm",
        "ratio_to_median",
        "reason",
    }


def test_matched_item_basket_index_no_missing_bias_and_min_10_guardrail() -> None:
    items = _sample_items(BASKET_ITEM_CODES)
    premises = _sample_premises()
    d = pd.Timestamp("2026-12-15")
    rows: list[dict] = []

    # Petaling observes all 15 items at RM 10.00 (2 premises: RM9.00 and RM11.00).
    for code in BASKET_ITEM_CODES:
        rows.append({"date": d, "premise_code": 1, "item_code": code, "price": 9.0})
        rows.append({"date": d, "premise_code": 2, "item_code": code, "price": 11.0})

    # Kota Kinabalu observes 10 of 15 items, all 20% above national (RM12.00 vs ~RM10.00).
    # Even though 5 items are missing, matched-item index must reflect ~+20%, NOT appear cheaper!
    for code in BASKET_ITEM_CODES[:10]:
        rows.append({"date": d, "premise_code": 3, "item_code": code, "price": 12.0})

    # Perlis observes only 9 items -> MUST be excluded by >=10/15 guardrail.
    for code in BASKET_ITEM_CODES[:9]:
        rows.append({"date": d, "premise_code": 4, "item_code": code, "price": 25.0})

    macro = _empty_macro_bundle()
    result = compute_district_macro(pd.DataFrame(rows), items, premises, macro)

    assert result["national_basket_total_rm"] > 0
    district_names = {(r["state"], r["district"]) for r in result["districts"]}
    assert ("Selangor", "Petaling") in district_names
    assert ("Sabah", "Kota Kinabalu") in district_names
    assert ("Perlis", "Perlis") not in district_names

    kk = next(r for r in result["districts"] if r["district"] == "Kota Kinabalu")
    pet = next(r for r in result["districts"] if r["district"] == "Petaling")
    assert kk["n_basket_items_obs"] == 10
    assert kk["basket_index"] > pet["basket_index"]
    # Exact matched-item ratio: 9 items median=11.5 (prices 9,11,12,25), 1 item median=11.0 (prices 9,11,12)
    expected_kk_idx = 100.0 * (10 * 12.0) / (9 * 11.5 + 11.0)
    assert kk["basket_index"] == pytest.approx(expected_kk_idx, abs=0.05)
    # Verify exact GDP/capita conversion: 100,000 RM million * 1000 / 2,000k = RM 50,000/person
    assert pet["gdp_per_capita_2020_rm"] == pytest.approx(50000.0)
    # Cheapest-store savings uses (p75 - min) / p75 on premise medians (9.0 vs 11.0 -> p75=10.5)
    assert pet["cheapest_store_savings_pct"] == pytest.approx(100.0 * (10.5 - 9.0) / 10.5, abs=0.05)


def test_cross_store_and_cpi_strict_json_null_handling(tmp_path: Path) -> None:
    items = _sample_items(BASKET_ITEM_CODES)
    premises = _sample_premises()
    d = pd.Timestamp("2026-12-18")
    rows = []
    for code in BASKET_ITEM_CODES[:6]:
        rows.append({"date": d, "premise_code": 1, "item_code": code, "price": 8.0})
        rows.append({"date": d, "premise_code": 2, "item_code": code, "price": 10.0})
        rows.append({"date": d, "premise_code": 3, "item_code": code, "price": 12.0})
    cs = compute_cross_store(pd.DataFrame(rows), items, premises, min_format_items=5)
    assert len(cs["format_summary"]) == 3
    assert cs["format_summary"][0]["premise_type"] == "Hypermarket"
    assert cs["items"][0]["cheapest_premise"]["premise"] == "Cheap Mart"
    assert cs["items"][0]["priciest_premise"]["premise"] == "Sabah Store"

    # CPI with NaN division '02' in core must serialize as JSON null (never NaN).
    dates = pd.date_range("2017-01-01", "2019-02-01", freq="MS")
    head_rows = []
    for dt in dates:
        idx = 100.0 + (dt.year - 2017) * 2.0 + (dt.month - 1) * 0.1
        for div in ["overall", "01", "02", "07"]:
            head_rows.append({"date": dt, "division": div, "index": idx})
    core_rows = [
        {
            "date": dt,
            "division": div,
            "index": float("nan") if div == "02" else 100.0 + (dt.year - 2018) * 1.5,
        }
        for dt in dates[dates >= "2018-01-01"]
        for div in ["overall", "01", "02", "07"]
    ]
    state_rows = [
        {
            "date": dt,
            "state": "Selangor",
            "division": div,
            "inflation_yoy": 1.8,
            "inflation_mom": 0.2,
        }
        for dt in dates[-3:]
        for div in ["overall", "01", "07"]
    ]
    cpi = compute_cpi_macro(pd.DataFrame(head_rows), pd.DataFrame(core_rows), pd.DataFrame(state_rows))
    div02 = next(r for r in cpi["divisions_latest"] if r["division"] == "02")
    assert div02["core_idx"] is None
    assert div02["core_yoy"] is None
    # YoY for 2018-01 headline is populated from 2017-01; core 2018-01 is null
    jan_2018 = cpi["monthly_series"][0]
    assert jan_2018["date"] == "2018-01-01"
    assert jan_2018["headline_overall_yoy"] == pytest.approx(2.0, abs=0.05)
    assert jan_2018["core_overall_yoy"] is None

    out_path = tmp_path / "cpi.json"
    _write_json(out_path, cpi)
    text = out_path.read_text(encoding="utf-8")
    parsed = json.loads(
        text,
        parse_constant=lambda c: (_ for _ in ()).throw(ValueError(f"Illegal JSON constant: {c}")),
    )
    assert parsed["latest_date"] == "2019-02-01"


def test_ron95_budi95_exact_kink_and_eligibility() -> None:
    # Zero liters edge case
    zero = calculate_ron95_monthly(0, 3.37, eligible=True)
    assert zero["monthly_spend_subsidized_rm"] == 0.0
    assert zero["monthly_savings_vs_market_rm"] == 0.0

    # Launch scenario: RM 2.60 vs RM 1.99 at exact 300 L cap -> RM 183.00 savings
    launch_300 = calculate_ron95_monthly(300, 2.60, budi95_price=1.99, eligible=True, cap_l=300)
    assert launch_300["monthly_spend_subsidized_rm"] == pytest.approx(597.00)
    assert launch_300["monthly_spend_market_rm"] == pytest.approx(780.00)
    assert launch_300["monthly_savings_vs_market_rm"] == pytest.approx(183.00)
    assert launch_300["monthly_change_vs_legacy_rm"] == pytest.approx(-18.00)

    # Current scenario: RM 3.37 vs RM 1.99 at exact 300 L cap -> RM 414.00 savings
    curr_300 = calculate_ron95_monthly(300, 3.37, budi95_price=1.99, eligible=True, cap_l=300)
    assert curr_300["monthly_savings_vs_market_rm"] == pytest.approx(414.00)

    # Above cap: 400 L pays RM 3.37 on the extra 100 L
    over_400 = calculate_ron95_monthly(400, 3.37, budi95_price=1.99, eligible=True, cap_l=300)
    assert over_400["subsidized_liters"] == pytest.approx(300.0)
    assert over_400["market_liters"] == pytest.approx(100.0)
    assert over_400["monthly_spend_subsidized_rm"] == pytest.approx(300 * 1.99 + 100 * 3.37)
    assert over_400["monthly_savings_vs_market_rm"] == pytest.approx(414.00)

    # Ineligible pays full market price from liter 1
    inelig = calculate_ron95_monthly(200, 3.37, budi95_price=1.99, eligible=False, cap_l=300)
    assert inelig["monthly_spend_subsidized_rm"] == pytest.approx(200 * 3.37)
    assert inelig["monthly_savings_vs_market_rm"] == pytest.approx(0.0)


def test_diesel_east_malaysia_float_vs_budi_pump_vs_cash_aid() -> None:
    em = calculate_diesel_monthly(
        liters=220,
        market_price=4.22,
        budi_price=2.10,
        skds_price=2.15,
        eligible=True,
        region="east_malaysia",
        legacy_em_price=2.15,
        budi_madani_cash=200.0,
    )
    assert em["monthly_spend_subsidized_rm"] == pytest.approx(220 * 2.10)
    assert em["monthly_spend_market_rm"] == pytest.approx(220 * 4.22)
    assert em["budi_madani_cash_spend_rm"] == pytest.approx(220 * 4.22 - 200.0)
    assert em["monthly_savings_vs_market_rm"] == pytest.approx(220 * (4.22 - 2.10))
    assert em["monthly_change_vs_legacy_rm"] == pytest.approx(220 * (2.10 - 2.15))
    assert em["cash_vs_pump_breakeven_l"] == pytest.approx(200.0 / (4.22 - 2.10), abs=0.01)

    # Low volume: cash aid clamps at RM 0.00 (never negative)
    zero_d = calculate_diesel_monthly(0, 4.22, eligible=True, region="east_malaysia")
    assert zero_d["budi_madani_cash_spend_rm"] == 0.0

    # Ineligible pays full market without cash aid
    inelig_d = calculate_diesel_monthly(220, 4.22, eligible=False, region="east_malaysia")
    assert inelig_d["monthly_spend_subsidized_rm"] == pytest.approx(220 * 4.22)
    assert inelig_d["budi_madani_cash_spend_rm"] == pytest.approx(220 * 4.22)

    fp = pd.DataFrame(
        [
            {
                "date": pd.Timestamp("2025-09-30"),
                "ron95": 2.60,
                "ron95_budi95": 1.99,
                "ron95_skps": 2.05,
                "ron97": 3.21,
                "diesel": 2.93,
                "diesel_eastmsia": 2.15,
                "diesel_budi": float("nan"),
                "diesel_skds": 2.15,
            },
            {
                "date": pd.Timestamp("2026-12-17"),
                "ron95": 3.37,
                "ron95_budi95": 1.99,
                "ron95_skps": 2.05,
                "ron97": 3.70,
                "diesel": 4.22,
                "diesel_eastmsia": 4.22,
                "diesel_budi": 2.10,
                "diesel_skds": 2.15,
            },
        ]
    )
    snap = build_fuel_subsidy_snapshot(fp)
    assert len(snap["archetypes"]) == 6
    assert snap["launch_prices"]["diesel_budi"] is None
    assert snap["latest_prices"]["diesel_eastmsia"] == 4.22


def test_detect_anomalies_severity_tiers_thin_filter_and_mad_floor() -> None:
    items = _sample_items([101, 102], group="BARANGAN SEGAR")
    # 7 districts: 4 normal districts, 3 spike districts (CRITICAL/HIGH/WATCH), plus 1 thin district (3 premises)
    prem_rows = []
    pcode = 1
    district_specs = [
        ("Selangor", "D_Norm1", 4),
        ("Selangor", "D_Norm2", 4),
        ("Selangor", "D_Norm3", 4),
        ("Selangor", "D_Norm4", 4),
        ("Sabah", "D_Crit", 4),
        ("Sarawak", "D_High", 4),
        ("Johor", "D_Watch", 4),
        ("Perak", "D_Thin", 3),  # < 4 premises -> MUST be ignored
    ]
    for st, dist, n_p in district_specs:
        for i in range(n_p):
            prem_rows.append(
                {
                    "premise_code": pcode,
                    "premise": f"{dist} Store {i+1}",
                    "premise_type": "Pasar Mini",
                    "state": st,
                    "district": dist,
                    "od_state": st,
                    "od_district": dist,
                    "macro_fallback_level": "district",
                }
            )
            pcode += 1
    premises = pd.DataFrame(prem_rows)

    base_dates = [pd.Timestamp("2026-12-01"), pd.Timestamp("2026-12-05")]
    rec_dates = [pd.Timestamp("2026-12-18"), pd.Timestamp("2026-12-19")]

    # Item 101: baseline = RM 10.00 everywhere; recent = RM 10.00 normal (so MAD == 0, exercises 5% floor!)
    price_map_101 = {
        "D_Norm1": 10.0,
        "D_Norm2": 10.0,
        "D_Norm3": 10.0,
        "D_Norm4": 10.0,
        "D_Crit": 12.2,   # +22% vs base & nat -> CRITICAL
        "D_High": 11.3,   # +13% vs base & nat -> HIGH
        "D_Watch": 10.9,  # +9% vs base & nat -> WATCH
        "D_Thin": 15.0,   # +50% but only 3 premises -> IGNORED
    }
    rows = []
    for p in premises.itertuples(index=False):
        for dt in base_dates:
            rows.append({"date": dt, "premise_code": p.premise_code, "item_code": 101, "price": 10.0})
            rows.append({"date": dt, "premise_code": p.premise_code, "item_code": 102, "price": 5.0})
        for dt in rec_dates:
            # Spread inside D_Crit so cheapest/priciest local premise check is exercised
            rec_p = price_map_101[p.district]
            if p.district == "D_Crit" and p.premise.endswith("Store 1"):
                rec_p = 11.0
            rows.append({"date": dt, "premise_code": p.premise_code, "item_code": 101, "price": rec_p})
            # Item 102: identical RM 5.00 across all districts -> zero MAD, zero alerts, no ZeroDivisionError
            rows.append({"date": dt, "premise_code": p.premise_code, "item_code": 102, "price": 5.0})

    out = detect_anomalies(pd.DataFrame(rows), items, premises, generated_at="2026-12-20T00:00:00Z")
    by_dist = {a["district"]: a for a in out["alerts"]}

    assert "D_Thin" not in by_dist
    assert "D_Norm1" not in by_dist
    assert by_dist["D_Crit"]["severity"] == "CRITICAL"
    assert by_dist["D_High"]["severity"] == "HIGH"
    assert by_dist["D_Watch"]["severity"] == "WATCH"
    assert math.isfinite(by_dist["D_Crit"]["modified_z"])
    assert by_dist["D_Crit"]["cheapest_local_price_rm"] == pytest.approx(11.0)
    assert by_dist["D_Crit"]["priciest_local_price_rm"] == pytest.approx(12.2)
    assert by_dist["D_Crit"]["local_spread_pct"] == pytest.approx(100.0 * (12.2 - 11.0) / 12.2, abs=0.05)

    # Sorted CRITICAL -> HIGH -> WATCH
    assert [a["severity"] for a in out["alerts"]] == ["CRITICAL", "HIGH", "WATCH"]

    digest = format_anomaly_digest(out)
    assert "CRITICAL" in digest and "D_Crit" in digest
    assert out["summary"]["items_scanned"] == 2
