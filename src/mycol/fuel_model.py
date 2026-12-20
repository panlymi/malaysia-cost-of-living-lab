"""Targeted fuel subsidy policy model for BUDI 95 (RON95) and East Malaysia BUDI Diesel."""

from __future__ import annotations

import math
from typing import Any

import pandas as pd

from mycol.config import FUEL_PARAMS

FUEL_PRICE_COLS: tuple[str, ...] = (
    "ron95",
    "ron95_budi95",
    "ron95_skps",
    "ron97",
    "diesel",
    "diesel_eastmsia",
    "diesel_budi",
    "diesel_skds",
)

POLICY_MILESTONES: list[dict[str, str]] = [
    {
        "date": "2024-06-10",
        "label": "Peninsular Diesel Rationalization",
        "detail": (
            "Peninsular retail diesel floated from RM2.15/L to RM3.35/L; "
            "targeted RM200/month BUDI MADANI cash aid launched alongside SKDS RM2.15/L fleet tier."
        ),
    },
    {
        "date": "2025-09-30",
        "label": "RON95 BUDI 95 Launch",
        "detail": (
            "RON95 market price raised to RM2.60/L (from legacy RM2.05/L); "
            "eligible citizens pay RM1.99/L up to 300 L/month (SKPS RM2.05/L)."
        ),
    },
    {
        "date": "2026-07-01",
        "label": "East Malaysia BUDI Diesel Transition",
        "detail": (
            "Sabah, Sarawak & Labuan diesel transitioned from legacy RM2.15/L to market float "
            "(matching Peninsular retail), paired with RM2.10/L BUDI Diesel pump tier."
        ),
    },
]

HOUSEHOLD_ARCHETYPES: list[dict[str, Any]] = [
    {
        "id": "b40_commuter",
        "label": "B40 Single-Car Commuter",
        "description": "Single compact sedan commuting ~35 km/day in Peninsular Malaysia.",
        "fuel_type": "ron95",
        "region": "peninsular",
        "eligible": True,
        "monthly_liters": 140,
        "reference_income_rm": 3800,
    },
    {
        "id": "m40_dual_car",
        "label": "M40 Dual-Car Household",
        "description": "Two suburban commuters exceeding the 300 L/month BUDI 95 cap by 80 L.",
        "fuel_type": "ron95",
        "region": "peninsular",
        "eligible": True,
        "monthly_liters": 380,
        "reference_income_rm": 8200,
    },
    {
        "id": "ehailing_driver",
        "label": "E-Hailing Full-Time Driver",
        "description": "High-mileage urban driver paying market price on 250 L above the 300 L cap.",
        "fuel_type": "ron95",
        "region": "peninsular",
        "eligible": True,
        "monthly_liters": 550,
        "reference_income_rm": 4500,
    },
    {
        "id": "eastmsia_diesel_4x4",
        "label": "Sabah / Sarawak 4×4 Diesel Household",
        "description": "East Malaysia household post-July 2026 float comparing RM2.10/L BUDI Diesel vs RM200 cash aid.",
        "fuel_type": "diesel",
        "region": "east_malaysia",
        "eligible": True,
        "monthly_liters": 220,
        "reference_income_rm": 5400,
    },
    {
        "id": "rural_kelantan",
        "label": "Rural Kelantan Commuter",
        "description": "Longer rural driving distances in a lower-median-income Peninsular district.",
        "fuel_type": "ron95",
        "region": "peninsular",
        "eligible": True,
        "monthly_liters": 180,
        "reference_income_rm": 3600,
    },
    {
        "id": "non_citizen_unsubsidized",
        "label": "Non-Citizen / Unsubsidized Driver",
        "description": "Pays full unsubsidized RON95 market pump price from the first liter.",
        "fuel_type": "ron95",
        "region": "peninsular",
        "eligible": False,
        "monthly_liters": 200,
        "reference_income_rm": 9500,
    },
]


def _clean_float(value: Any, ndigits: int = 2) -> float | None:
    if value is None:
        return None
    try:
        fval = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(fval):
        return None
    return round(fval, ndigits)


def calculate_ron95_monthly(
    liters: float,
    market_price: float,
    budi95_price: float = 1.99,
    eligible: bool = True,
    cap_l: float = 300,
    legacy_price: float = 2.05,
    skps_price: float = 2.05,
) -> dict[str, float | None]:
    """Compute monthly RON95 expenditure under BUDI 95 with exact kink at ``cap_l``."""
    v = max(0.0, float(liters))
    mkt = float(market_price)
    budi = float(budi95_price)
    cap = max(0.0, float(cap_l))
    legacy = float(legacy_price)
    skps = float(skps_price)

    market_spend = v * mkt
    legacy_spend = v * legacy
    skps_spend = v * skps

    if eligible:
        subsidized_liters = min(v, cap)
        market_liters = max(v - cap, 0.0)
        sub_spend = subsidized_liters * budi + market_liters * mkt
    else:
        subsidized_liters = 0.0
        market_liters = v
        sub_spend = market_spend

    return {
        "subsidized_liters": round(subsidized_liters, 2),
        "market_liters": round(market_liters, 2),
        "monthly_spend_subsidized_rm": round(sub_spend, 2),
        "monthly_spend_market_rm": round(market_spend, 2),
        "monthly_spend_legacy_rm": round(legacy_spend, 2),
        "monthly_spend_skps_rm": round(skps_spend, 2),
        "monthly_savings_vs_market_rm": round(market_spend - sub_spend, 2),
        "monthly_change_vs_legacy_rm": round(sub_spend - legacy_spend, 2),
        "budi_madani_cash_spend_rm": None,
    }


def calculate_diesel_monthly(
    liters: float,
    market_price: float,
    budi_price: float = 2.10,
    skds_price: float = 2.15,
    eligible: bool = True,
    region: str = "peninsular",
    legacy_em_price: float = 2.15,
    budi_madani_cash: float = 200.0,
) -> dict[str, float | str | None]:
    """Compute monthly diesel spend across BUDI Diesel pump tier, SKDS, and BUDI MADANI cash aid."""
    v = max(0.0, float(liters))
    mkt = float(market_price)
    budi = float(budi_price)
    skds = float(skds_price)
    leg_em = float(legacy_em_price)
    cash = max(0.0, float(budi_madani_cash))

    region_norm = str(region).strip().lower()
    legacy_unit_price = leg_em if region_norm in {"east_malaysia", "eastmsia", "em"} else skds

    market_spend = v * mkt
    legacy_spend = v * legacy_unit_price
    skds_spend = v * skds

    if eligible:
        sub_spend = v * budi
        cash_spend = max(0.0, market_spend - cash)
    else:
        sub_spend = market_spend
        cash_spend = market_spend

    breakeven_l = (cash / (mkt - budi)) if mkt > budi else None

    return {
        "region": region_norm,
        "monthly_spend_subsidized_rm": round(sub_spend, 2),
        "monthly_spend_market_rm": round(market_spend, 2),
        "monthly_spend_legacy_rm": round(legacy_spend, 2),
        "monthly_spend_skds_rm": round(skds_spend, 2),
        "monthly_savings_vs_market_rm": round(market_spend - sub_spend, 2),
        "monthly_change_vs_legacy_rm": round(sub_spend - legacy_spend, 2),
        "budi_madani_cash_spend_rm": round(cash_spend, 2),
        "cash_vs_pump_breakeven_l": round(breakeven_l, 2) if breakeven_l is not None else None,
    }


def _extract_price_row(row: pd.Series) -> dict[str, float | None]:
    return {col: _clean_float(row[col], 2) if col in row.index else None for col in FUEL_PRICE_COLS}


def build_fuel_subsidy_snapshot(fuelprice_df: pd.DataFrame) -> dict[str, Any]:
    """Build ``fuel_subsidy.json`` payload from weekly data.gov.my fuel price observations."""
    launch_date_str = str(FUEL_PARAMS["budi95_launch_date"])
    em_transition_str = str(FUEL_PARAMS["eastmsia_transition_date"])
    cap_l = int(FUEL_PARAMS["budi95_monthly_cap_l"])
    pre_ron95 = float(FUEL_PARAMS["pre_sep2025_ron95_rm"])
    pre_diesel_em = float(FUEL_PARAMS["pre_jul2026_diesel_em_rm"])
    budi_cash = float(FUEL_PARAMS["budi_madani_cash_rm"])

    if fuelprice_df.empty:
        return {
            "latest_date": "",
            "launch_date": launch_date_str,
            "eastmsia_transition_date": em_transition_str,
            "latest_prices": {col: None for col in FUEL_PRICE_COLS},
            "launch_prices": {col: None for col in FUEL_PRICE_COLS},
            "parameters": {
                "budi95_monthly_cap_l": cap_l,
                "pre_sep2025_ron95_rm": pre_ron95,
                "pre_jul2026_diesel_em_rm": pre_diesel_em,
                "budi_madani_cash_rm": budi_cash,
            },
            "milestones": list(POLICY_MILESTONES),
            "weekly_series": [],
            "archetypes": [],
        }

    fp = fuelprice_df.copy()
    fp["date"] = pd.to_datetime(fp["date"])
    fp = fp[fp["date"] >= pd.Timestamp("2024-01-01")].sort_values("date").reset_index(drop=True)

    latest_row = fp.iloc[-1]
    latest_date_str = pd.Timestamp(latest_row["date"]).strftime("%Y-%m-%d")
    latest_prices = _extract_price_row(latest_row)

    launch_match = fp[fp["date"] == pd.Timestamp(launch_date_str)]
    if not launch_match.empty:
        launch_prices = _extract_price_row(launch_match.iloc[0])
    else:
        after_launch = fp[fp["date"] >= pd.Timestamp(launch_date_str)]
        launch_prices = _extract_price_row(after_launch.iloc[0]) if not after_launch.empty else {col: None for col in FUEL_PRICE_COLS}

    weekly_series: list[dict[str, Any]] = []
    for _, row in fp.iterrows():
        entry: dict[str, Any] = {"date": pd.Timestamp(row["date"]).strftime("%Y-%m-%d")}
        entry.update(_extract_price_row(row))
        weekly_series.append(entry)

    ron95_mkt = latest_prices["ron95"] if latest_prices["ron95"] is not None else 0.0
    ron95_budi = latest_prices["ron95_budi95"] if latest_prices["ron95_budi95"] is not None else 1.99
    ron95_skps = latest_prices["ron95_skps"] if latest_prices["ron95_skps"] is not None else pre_ron95
    diesel_em_mkt = latest_prices["diesel_eastmsia"] if latest_prices["diesel_eastmsia"] is not None else (
        latest_prices["diesel"] if latest_prices["diesel"] is not None else 0.0
    )
    diesel_pen_mkt = latest_prices["diesel"] if latest_prices["diesel"] is not None else diesel_em_mkt
    diesel_budi = latest_prices["diesel_budi"] if latest_prices["diesel_budi"] is not None else 2.10
    diesel_skds = latest_prices["diesel_skds"] if latest_prices["diesel_skds"] is not None else pre_diesel_em

    archetypes_out: list[dict[str, Any]] = []
    for arch in HOUSEHOLD_ARCHETYPES:
        if arch["fuel_type"] == "ron95":
            calc = calculate_ron95_monthly(
                liters=arch["monthly_liters"],
                market_price=ron95_mkt,
                budi95_price=ron95_budi,
                eligible=arch["eligible"],
                cap_l=cap_l,
                legacy_price=pre_ron95,
                skps_price=ron95_skps,
            )
        else:
            mkt = diesel_em_mkt if arch["region"] == "east_malaysia" else diesel_pen_mkt
            calc = calculate_diesel_monthly(
                liters=arch["monthly_liters"],
                market_price=mkt,
                budi_price=diesel_budi,
                skds_price=diesel_skds,
                eligible=arch["eligible"],
                region=arch["region"],
                legacy_em_price=pre_diesel_em,
                budi_madani_cash=budi_cash,
            )

        archetypes_out.append(
            {
                "id": arch["id"],
                "label": arch["label"],
                "description": arch["description"],
                "fuel_type": arch["fuel_type"],
                "region": arch["region"],
                "eligible": arch["eligible"],
                "monthly_liters": arch["monthly_liters"],
                "reference_income_rm": arch["reference_income_rm"],
                "monthly_spend_subsidized_rm": calc["monthly_spend_subsidized_rm"],
                "monthly_spend_market_rm": calc["monthly_spend_market_rm"],
                "monthly_savings_vs_market_rm": calc["monthly_savings_vs_market_rm"],
                "monthly_change_vs_legacy_rm": calc["monthly_change_vs_legacy_rm"],
                "budi_madani_cash_spend_rm": calc["budi_madani_cash_spend_rm"],
            }
        )

    return {
        "latest_date": latest_date_str,
        "launch_date": launch_date_str,
        "eastmsia_transition_date": em_transition_str,
        "latest_prices": latest_prices,
        "launch_prices": launch_prices,
        "parameters": {
            "budi95_monthly_cap_l": cap_l,
            "pre_sep2025_ron95_rm": pre_ron95,
            "pre_jul2026_diesel_em_rm": pre_diesel_em,
            "budi_madani_cash_rm": budi_cash,
        },
        "milestones": list(POLICY_MILESTONES),
        "weekly_series": weekly_series,
        "archetypes": archetypes_out,
    }
