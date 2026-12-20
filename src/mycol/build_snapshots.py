"""CLI pipeline building all 6 strict-JSON dashboard snapshots and anomaly digest."""

from __future__ import annotations

import argparse
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from mycol.analytics import (
    _build_macro_lookup,
    compute_cpi_macro,
    compute_cross_store,
    compute_crosswalk_coverage,
    compute_district_macro,
    quarantine_outliers,
)
from mycol.anomalies import detect_anomalies, format_anomaly_digest
from mycol.config import REPORTS_DIR, WEB_DATA_DIR
from mycol.fuel_model import build_fuel_subsidy_snapshot
from mycol.ingest import load_all_data


def _sanitize_json(obj: Any) -> Any:
    """Recursively replace NaN/Inf/numpy scalars with strict-JSON-safe Python types."""
    if obj is None:
        return None
    if isinstance(obj, bool):
        return obj
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, (int, np.integer)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        fval = float(obj)
        return fval if math.isfinite(fval) else None
    if isinstance(obj, dict):
        return {str(k): _sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize_json(v) for v in obj]
    return obj


def _write_json(path: Path, payload: dict[str, Any]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    clean_payload = _sanitize_json(payload)
    encoded = json.dumps(clean_payload, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    tmp_path = path.with_suffix(path.suffix + ".part")
    tmp_path.write_text(encoded, encoding="utf-8")
    tmp_path.replace(path)
    return len(encoded.encode("utf-8"))


def _date_range_str(df: pd.DataFrame, col: str = "date") -> str:
    if df.empty or col not in df.columns:
        return ""
    dmin = pd.Timestamp(df[col].min()).strftime("%Y-%m")
    dmax = pd.Timestamp(df[col].max()).strftime("%Y-%m")
    return dmin if dmin == dmax else f"{dmin} to {dmax}"


def build_all_snapshots(
    *,
    months: list[str] | None = None,
    refresh: bool = False,
    web_data_dir: Path = WEB_DATA_DIR,
    reports_dir: Path = REPORTS_DIR,
) -> dict[str, Any]:
    """Load data, run all analytics modules, and emit JSON snapshots + Markdown digest."""
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    data = load_all_data(months=months, refresh=refresh)

    pc = data["pricecatcher"]
    raw_prices = pc["prices"]
    items_df = pc["items"]
    premises_df = pc["premises"]

    clean_prices, quarantined_samples, quarantined_count = quarantine_outliers(
        raw_prices, items_df, premises_df
    )
    coverage = compute_crosswalk_coverage(premises_df, data)
    _, _, macro_vintages = _build_macro_lookup(data)

    district_macro = compute_district_macro(clean_prices, items_df, premises_df, data)
    cross_store = compute_cross_store(clean_prices, items_df, premises_df)
    cpi_macro = compute_cpi_macro(
        data["cpi_headline"], data["cpi_core"], data["cpi_state_inflation"]
    )
    fuel_subsidy = build_fuel_subsidy_snapshot(data["fuelprice"])
    anomalies = detect_anomalies(
        clean_prices,
        items_df,
        premises_df,
        quarantined_samples=quarantined_samples,
        quarantined_count=quarantined_count,
        generated_at=generated_at,
    )

    # Extract headline KPIs cleanly.
    latest_cpi_row = cpi_macro["monthly_series"][-1] if cpi_macro["monthly_series"] else {}
    lp = fuel_subsidy["latest_prices"]
    ron95_mkt = lp.get("ron95")
    ron95_budi = lp.get("ron95_budi95")
    cap_l = fuel_subsidy["parameters"]["budi95_monthly_cap_l"]
    ron95_savings_300l = (
        round(cap_l * (ron95_mkt - ron95_budi), 2)
        if ron95_mkt is not None and ron95_budi is not None
        else None
    )

    pc_min = pd.Timestamp(clean_prices["date"].min()).strftime("%Y-%m-%d") if not clean_prices.empty else ""
    pc_max = pd.Timestamp(clean_prices["date"].max()).strftime("%Y-%m-%d") if not clean_prices.empty else ""
    fp = data["fuelprice"]
    fp_range = (
        f"{pd.Timestamp(fp['date'].min()).strftime('%Y-%m-%d')} to {pd.Timestamp(fp['date'].max()).strftime('%Y-%m-%d')}"
        if not fp.empty
        else ""
    )

    metadata: dict[str, Any] = {
        "generated_at": generated_at,
        "pricecatcher_months": list(pc["months"]),
        "pricecatcher_rows_raw": int(pc["raw_rows"]),
        "pricecatcher_rows_clean": int(len(clean_prices)),
        "quarantined_rows": int(quarantined_count),
        "pricecatcher_date_min": pc_min,
        "pricecatcher_date_max": pc_max,
        "recent_window": anomalies["recent_window"],
        "baseline_window": anomalies["baseline_window"],
        "basket_item_count": len(district_macro["basket_items"]),
        "cross_store_item_count": len(cross_store["items"]),
        "anomaly_item_count": anomalies["summary"]["items_scanned"],
        "districts_covered": len(district_macro["districts"]),
        "premises_covered": int(clean_prices["premise_code"].nunique()) if not clean_prices.empty else 0,
        "crosswalk_coverage_pct": coverage["hies_pct"],
        "vintages": {
            "cpi": _date_range_str(data["cpi_headline"]),
            "state_cpi": _date_range_str(data["cpi_state_inflation"]),
            "hies_income_gini": macro_vintages["hies_income_gini"],
            "district_gdp": macro_vintages["district_gdp"],
            "state_gdp": macro_vintages["state_gdp"],
            "population": macro_vintages["population"],
            "fuel": fp_range,
            "pricecatcher": ", ".join(pc["months"]),
        },
        "headline_kpis": {
            "latest_cpi_yoy_pct": latest_cpi_row.get("headline_overall_yoy"),
            "latest_core_cpi_yoy_pct": latest_cpi_row.get("core_overall_yoy"),
            "latest_food_cpi_yoy_pct": latest_cpi_row.get("headline_food_yoy"),
            "national_basket_rm": district_macro["national_basket_total_rm"],
            "ron95_market_rm": ron95_mkt,
            "ron95_budi95_rm": ron95_budi,
            "ron95_savings_300l_rm": ron95_savings_300l,
            "diesel_eastmsia_rm": lp.get("diesel_eastmsia"),
            "diesel_budi_rm": lp.get("diesel_budi"),
            "anomaly_critical_count": anomalies["summary"]["critical"],
            "anomaly_high_count": anomalies["summary"]["high"],
            "anomaly_watch_count": anomalies["summary"]["watch"],
        },
        "methodological_note": (
            "Official DOSM CPI measures expenditure-weighted temporal inflation (COICOP 2018, 2010=100) "
            "and is kept strictly separate from KPDN PriceCatcher unweighted retail spot prices, which "
            "are used solely for cross-sectional basket dispersion and local spike monitoring."
        ),
    }

    outputs = {
        "metadata.json": metadata,
        "district_macro.json": district_macro,
        "cross_store.json": cross_store,
        "cpi_macro.json": cpi_macro,
        "fuel_subsidy.json": fuel_subsidy,
        "anomalies.json": anomalies,
    }
    file_sizes: dict[str, int] = {}
    for fname, payload in outputs.items():
        file_sizes[fname] = _write_json(web_data_dir / fname, payload)

    digest_md = format_anomaly_digest(anomalies)
    reports_dir.mkdir(parents=True, exist_ok=True)
    digest_path = reports_dir / "anomaly_digest.md"
    digest_path.write_text(digest_md, encoding="utf-8")

    return {
        "metadata": metadata,
        "coverage": coverage,
        "district_macro": district_macro,
        "cross_store": cross_store,
        "cpi_macro": cpi_macro,
        "fuel_subsidy": fuel_subsidy,
        "anomalies": anomalies,
        "file_sizes": file_sizes,
        "digest_path": str(digest_path),
    }


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build JSON snapshots and anomaly digest for the Malaysian Cost-of-Living Lab."
    )
    parser.add_argument(
        "--months",
        type=str,
        default=None,
        help="Comma-separated PriceCatcher months (e.g. 2026-11,2026-12). Defaults to latest 2.",
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Force re-download of all upstream datasets into data/raw/.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    months = (
        [m.strip() for m in args.months.split(",") if m.strip()]
        if args.months
        else None
    )
    result = build_all_snapshots(months=months, refresh=args.refresh)
    meta = result["metadata"]
    cov = result["coverage"]
    kpis = meta["headline_kpis"]
    sizes = result["file_sizes"]

    print("=== Malaysian Cost-of-Living Lab Snapshot Build ===")
    print(f"Generated at:        {meta['generated_at']}")
    print(f"PriceCatcher months: {meta['pricecatcher_months']} ({meta['pricecatcher_date_min']} -> {meta['pricecatcher_date_max']})")
    print(
        f"Rows:                raw={meta['pricecatcher_rows_raw']:,}, "
        f"clean={meta['pricecatcher_rows_clean']:,}, quarantined={meta['quarantined_rows']:,}"
    )
    print(
        f"Coverage:            {meta['districts_covered']} districts, {meta['premises_covered']:,} premises | "
        f"HIES={cov['hies_pct']:.2f}%, POP={cov['population_pct']:.2f}%, GDP2020={cov['gdp_2020_pct']:.2f}%"
    )
    print(
        f"CPI YoY ({result['cpi_macro']['latest_date']}): "
        f"headline={kpis['latest_cpi_yoy_pct']}%, core={kpis['latest_core_cpi_yoy_pct']}%, "
        f"food={kpis['latest_food_cpi_yoy_pct']}%"
    )
    print(f"National 15-basket:  RM {kpis['national_basket_rm']:.2f}")
    print(
        f"Fuel ({result['fuel_subsidy']['latest_date']}):       "
        f"RON95 mkt=RM {kpis['ron95_market_rm']}, BUDI95=RM {kpis['ron95_budi95_rm']} "
        f"(300L save RM {kpis['ron95_savings_300l_rm']}), "
        f"Diesel EM=RM {kpis['diesel_eastmsia_rm']}, BUDI Diesel=RM {kpis['diesel_budi_rm']}"
    )
    print(
        f"Anomalies:           CRITICAL={kpis['anomaly_critical_count']}, "
        f"HIGH={kpis['anomaly_high_count']}, WATCH={kpis['anomaly_watch_count']}"
    )
    print("JSON outputs:")
    for fname, nbytes in sizes.items():
        print(f"  - web/data/{fname}: {nbytes / 1024:.1f} KB")
    print(f"Digest:              {result['digest_path']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
