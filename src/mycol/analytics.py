"""Core analytics for PriceCatcher hygiene, spatial basket gaps, cross-store dispersion, and official DOSM CPI."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from mycol.config import (
    BASKET_ITEM_CODES,
    COICOP_DIVISIONS,
    OUTLIER_MAX_RATIO,
    OUTLIER_MIN_RATIO,
    STATE_MACRO_FALLBACK,
)

STAPLE_GROUPS: tuple[str, ...] = (
    "BARANGAN SEGAR",
    "BARANGAN KERING",
    "BARANGAN BERBUNGKUS",
)

# Six district names spelled differently between HIES 2024 and GDP/Population tables.
GDP_POP_DISTRICT_ALIASES: dict[tuple[str, str], tuple[str, str]] = {
    ("Perak", "Larut Dan Matang"): ("Perak", "Larut & Matang"),
    ("Terengganu", "Hulu Terengganu"): ("Terengganu", "Hulu"),
    ("Pulau Pinang", "Seberang Perai Selatan"): ("Pulau Pinang", "S.P. Selatan"),
    ("Pulau Pinang", "Seberang Perai Tengah"): ("Pulau Pinang", "S.P.Tengah"),
    ("Pulau Pinang", "Seberang Perai Utara"): ("Pulau Pinang", "S.P.Utara"),
    ("Sarawak", "Lubok Antu"): ("Sarawak", "Lubok antu"),
}

CORRELATION_SPECS: list[tuple[str, str, str]] = [
    ("income_median_2024", "Median Household Income (HIES 2024)", "RM / month"),
    ("gini_2024", "Gini Coefficient (HIES 2024)", "index (0–1)"),
    ("gdp_per_capita_2020_rm", "Real GDP per Capita (2020 benchmark)", "RM (const. 2015)"),
    ("poverty_abs_2024", "Absolute Poverty Rate (HIES 2024)", "%"),
]


def _clean_float(value: Any, ndigits: int = 2) -> float | None:
    """Convert a scalar to a finite rounded Python float, or None."""
    if value is None:
        return None
    try:
        fval = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(fval):
        return None
    return round(fval, ndigits)


def _clean_str(value: Any) -> str:
    if value is None or pd.isna(value):
        return ""
    return str(value).strip()


def _normalize_gdp_pop_key(state: Any, district: Any) -> tuple[str, str]:
    pair = (_clean_str(state), _clean_str(district))
    return GDP_POP_DISTRICT_ALIASES.get(pair, pair)


def quarantine_outliers(
    prices_df: pd.DataFrame,
    items_df: pd.DataFrame,
    premises_df: pd.DataFrame,
    min_ratio: float = OUTLIER_MIN_RATIO,
    max_ratio: float = OUTLIER_MAX_RATIO,
    max_samples: int = 40,
) -> tuple[pd.DataFrame, list[dict[str, Any]], int]:
    """Quarantine extreme PriceCatcher observations relative to each item's national median.

    Rows satisfying ``price > max_ratio * med`` or ``price < min_ratio * med`` are removed
    from the returned clean frame and summarized in ``quarantined_samples``.
    """
    if prices_df.empty:
        return prices_df.copy(), [], 0

    item_medians = prices_df.groupby("item_code", observed=True)["price"].median()
    med_series = prices_df["item_code"].map(item_medians)

    valid_med = med_series.notna() & (med_series > 0)
    high_mask = valid_med & (prices_df["price"] > max_ratio * med_series)
    low_mask = valid_med & (prices_df["price"] < min_ratio * med_series)
    outlier_mask = high_mask | low_mask

    quarantined_count = int(outlier_mask.sum())
    clean_prices_df = prices_df.loc[~outlier_mask].reset_index(drop=True)

    if quarantined_count == 0:
        return clean_prices_df, [], 0

    q_df = prices_df.loc[outlier_mask, ["date", "premise_code", "item_code", "price"]].copy()
    q_df["national_median_rm"] = med_series.loc[outlier_mask].astype("float64")
    q_df["ratio_to_median"] = q_df["price"] / q_df["national_median_rm"]
    q_df["reason"] = np.where(
        high_mask.loc[outlier_mask],
        f"above_{max_ratio:g}x_median",
        f"below_{min_ratio:g}x_median",
    )
    # Severity score handles both extreme highs and extreme lows symmetrically.
    q_df["extremeness"] = np.maximum(
        q_df["ratio_to_median"],
        1.0 / np.maximum(q_df["ratio_to_median"], 1e-12),
    )

    top_q = (
        q_df.sort_values(
            ["extremeness", "date", "item_code", "premise_code"],
            ascending=[False, False, True, True],
        )
        .head(max_samples)
        .copy()
    )

    item_cols = [c for c in ["item_code", "item", "unit"] if c in items_df.columns]
    prem_cols = [
        c
        for c in ["premise_code", "premise", "premise_type", "state", "district"]
        if c in premises_df.columns
    ]
    top_q = top_q.merge(items_df[item_cols].drop_duplicates("item_code"), on="item_code", how="left")
    top_q = top_q.merge(
        premises_df[prem_cols].drop_duplicates("premise_code"), on="premise_code", how="left"
    )

    samples: list[dict[str, Any]] = []
    for row in top_q.itertuples(index=False):
        date_val = pd.Timestamp(row.date).strftime("%Y-%m-%d") if pd.notna(row.date) else ""
        samples.append(
            {
                "date": date_val,
                "item_code": int(row.item_code),
                "item": _clean_str(getattr(row, "item", "")),
                "unit": _clean_str(getattr(row, "unit", "")),
                "premise": _clean_str(getattr(row, "premise", "")),
                "premise_type": _clean_str(getattr(row, "premise_type", "")),
                "state": _clean_str(getattr(row, "state", "")),
                "district": _clean_str(getattr(row, "district", "")),
                "price_rm": _clean_float(row.price, 2),
                "national_median_rm": _clean_float(row.national_median_rm, 2),
                "ratio_to_median": _clean_float(row.ratio_to_median, 2),
                "reason": str(row.reason),
            }
        )

    return clean_prices_df, samples, quarantined_count


def _build_macro_lookup(
    data: dict[str, Any],
) -> tuple[dict[tuple[str, str], dict[str, Any]], dict[str, float], dict[str, str]]:
    """Build latest district/state macro lookups normalized to canonical ``(od_state, od_district)``."""
    # HIES district tables (latest date, e.g. 2024-01-01)
    hies_inc_d = data["hies_income_district"]
    hies_ineq_d = data["hies_inequality_district"]
    hies_pov_d = data["hies_poverty_district"]
    hies_inc_s = data["hies_income_state"]
    hies_ineq_s = data["hies_inequality_state"]

    inc_d_latest = hies_inc_d[hies_inc_d["date"] == hies_inc_d["date"].max()] if not hies_inc_d.empty else hies_inc_d
    ineq_d_latest = hies_ineq_d[hies_ineq_d["date"] == hies_ineq_d["date"].max()] if not hies_ineq_d.empty else hies_ineq_d
    pov_d_latest = hies_pov_d[hies_pov_d["date"] == hies_pov_d["date"].max()] if not hies_pov_d.empty else hies_pov_d
    inc_s_latest = hies_inc_s[hies_inc_s["date"] == hies_inc_s["date"].max()] if not hies_inc_s.empty else hies_inc_s
    ineq_s_latest = hies_ineq_s[hies_ineq_s["date"] == hies_ineq_s["date"].max()] if not hies_ineq_s.empty else hies_ineq_s

    inc_d_map = {
        (_clean_str(r.state), _clean_str(r.district)): (r.income_median, r.income_mean)
        for r in inc_d_latest.itertuples(index=False)
    }
    ineq_d_map = {
        (_clean_str(r.state), _clean_str(r.district)): r.gini
        for r in ineq_d_latest.itertuples(index=False)
    }
    pov_d_map = {
        (_clean_str(r.state), _clean_str(r.district)): (r.poverty_absolute, r.poverty_relative)
        for r in pov_d_latest.itertuples(index=False)
    }
    inc_s_map = {
        _clean_str(r.state): (r.income_median, r.income_mean)
        for r in inc_s_latest.itertuples(index=False)
    }
    ineq_s_map = {
        _clean_str(r.state): r.gini
        for r in ineq_s_latest.itertuples(index=False)
    }

    # District real GDP (2020 benchmark, RM million constant 2015)
    gdp_d = data["gdp_district"]
    gdp_d_latest = gdp_d[gdp_d["date"] == gdp_d["date"].max()] if not gdp_d.empty else gdp_d
    gdp_d_map = {
        _normalize_gdp_pop_key(r.state, r.district): r.value
        for r in gdp_d_latest.itertuples(index=False)
    }

    # District population (2020 for GDP/capita denominator, latest year e.g. 2026 for display)
    pop_d = data["population_district"]
    pop_2020_map: dict[tuple[str, str], float] = {}
    pop_latest_map: dict[tuple[str, str], float] = {}
    pop_latest_year = ""
    if not pop_d.empty:
        pop_2020 = pop_d[pop_d["date"].dt.year == 2020]
        pop_2020_map = {
            _normalize_gdp_pop_key(r.state, r.district): r.population
            for r in pop_2020.itertuples(index=False)
        }
        pop_max_date = pop_d["date"].max()
        pop_latest_year = str(pop_max_date.year)
        pop_latest = pop_d[pop_d["date"] == pop_max_date]
        pop_latest_map = {
            _normalize_gdp_pop_key(r.state, r.district): r.population
            for r in pop_latest.itertuples(index=False)
        }

    # State real GDP (latest year, e.g. 2025)
    gdp_s = data["gdp_state"]
    gdp_s_map: dict[str, float] = {}
    gdp_s_latest_year = ""
    if not gdp_s.empty:
        gdp_s_max_date = gdp_s["date"].max()
        gdp_s_latest_year = str(gdp_s_max_date.year)
        gdp_s_latest = gdp_s[gdp_s["date"] == gdp_s_max_date]
        gdp_s_map = {
            _clean_str(r.state): r.value
            for r in gdp_s_latest.itertuples(index=False)
        }

    # Assemble canonical key lookup for every district seen across HIES/GDP/POP/state-fallbacks.
    all_keys = (
        set(inc_d_map)
        | set(ineq_d_map)
        | set(pov_d_map)
        | set(gdp_d_map)
        | set(pop_latest_map)
        | {(s, s) for s in STATE_MACRO_FALLBACK}
    )
    macro_map: dict[tuple[str, str], dict[str, Any]] = {}
    for key in all_keys:
        st, dist = key
        is_state_fallback = (st in STATE_MACRO_FALLBACK) or (dist == st)

        if is_state_fallback and st in inc_s_map:
            inc_med, inc_mean = inc_s_map[st]
        elif key in inc_d_map:
            inc_med, inc_mean = inc_d_map[key]
        else:
            inc_med, inc_mean = None, None

        if is_state_fallback and st in ineq_s_map:
            gini = ineq_s_map[st]
        elif key in ineq_d_map:
            gini = ineq_d_map[key]
        else:
            gini = None

        pov_abs, pov_rel = pov_d_map.get(key, (None, None))
        gdp_2020 = gdp_d_map.get(key)
        pop_2020 = pop_2020_map.get(key)
        pop_latest = pop_latest_map.get(key)

        gdp_pc_2020: float | None = None
        gdp_f = _clean_float(gdp_2020, 6)
        pop20_f = _clean_float(pop_2020, 6)
        if gdp_f is not None and pop20_f is not None and pop20_f > 0:
            # value is RM million, population is thousands -> RM million * 1000 / thousands = RM/person
            gdp_pc_2020 = (gdp_f * 1000.0) / pop20_f

        macro_map[key] = {
            "income_median_2024": _clean_float(inc_med, 2),
            "income_mean_2024": _clean_float(inc_mean, 2),
            "gini_2024": _clean_float(gini, 3),
            "poverty_abs_2024": _clean_float(pov_abs, 2),
            "poverty_rel_2024": _clean_float(pov_rel, 2),
            "gdp_real_2020_rm_m": _clean_float(gdp_2020, 2),
            "gdp_per_capita_2020_rm": _clean_float(gdp_pc_2020, 2),
            "state_gdp_real_2025_rm_m": _clean_float(gdp_s_map.get(st), 2),
            "population_2026_k": _clean_float(pop_latest, 2),
            "_has_hies": (inc_med is not None and pd.notna(inc_med)) or (gini is not None and pd.notna(gini)),
            "_has_pop": pop_latest is not None and pd.notna(pop_latest),
            "_has_gdp": gdp_2020 is not None and pd.notna(gdp_2020),
        }

    vintages = {
        "hies_income_gini": str(inc_d_latest["date"].max().year) if not inc_d_latest.empty else "",
        "district_gdp": str(gdp_d_latest["date"].max().year) if not gdp_d_latest.empty else "",
        "state_gdp": gdp_s_latest_year,
        "population": pop_latest_year,
    }
    return macro_map, gdp_s_map, vintages


def compute_crosswalk_coverage(
    premises_df: pd.DataFrame,
    data: dict[str, Any],
) -> dict[str, float]:
    """Compute exact premise-level join coverage percentages across HIES, Population, and 2020 GDP."""
    if premises_df.empty:
        return {"hies_pct": 0.0, "population_pct": 0.0, "gdp_2020_pct": 0.0}

    macro_map, _, _ = _build_macro_lookup(data)
    total = len(premises_df)
    hies_hits = 0
    pop_hits = 0
    gdp_hits = 0

    for row in premises_df[["od_state", "od_district"]].itertuples(index=False):
        key = (_clean_str(row.od_state), _clean_str(row.od_district))
        entry = macro_map.get(key)
        if entry:
            if entry["_has_hies"]:
                hies_hits += 1
            if entry["_has_pop"]:
                pop_hits += 1
            if entry["_has_gdp"]:
                gdp_hits += 1

    return {
        "hies_pct": round(100.0 * hies_hits / total, 2),
        "population_pct": round(100.0 * pop_hits / total, 2),
        "gdp_2020_pct": round(100.0 * gdp_hits / total, 2),
    }


def _compute_correlation(
    df: pd.DataFrame,
    x_col: str,
    y_col: str,
    label: str,
    x_unit: str,
) -> dict[str, Any]:
    """Compute Pearson, Spearman, and OLS regression statistics safely."""
    pair = df[[x_col, y_col]].dropna()
    pair = pair[np.isfinite(pair[x_col].astype("float64")) & np.isfinite(pair[y_col].astype("float64"))]
    n = int(len(pair))

    empty = {
        "label": label,
        "x_unit": x_unit,
        "n": n,
        "pearson_r": None,
        "pearson_p": None,
        "spearman_r": None,
        "spearman_p": None,
        "ols_slope": None,
        "ols_intercept": None,
        "r_squared": None,
    }
    if n < 3:
        return empty

    x = pair[x_col].astype("float64").to_numpy()
    y = pair[y_col].astype("float64").to_numpy()
    if np.std(x) == 0 or np.std(y) == 0:
        return empty

    pr, pp = stats.pearsonr(x, y)
    sr, sp = stats.spearmanr(x, y)
    lr = stats.linregress(x, y)

    return {
        "label": label,
        "x_unit": x_unit,
        "n": n,
        "pearson_r": _clean_float(pr, 4),
        "pearson_p": _clean_float(pp, 6),
        "spearman_r": _clean_float(sr, 4),
        "spearman_p": _clean_float(sp, 6),
        "ols_slope": _clean_float(lr.slope, 6),
        "ols_intercept": _clean_float(lr.intercept, 4),
        "r_squared": _clean_float(lr.rvalue**2, 4),
    }


def compute_district_macro(
    clean_prices_df: pd.DataFrame,
    items_df: pd.DataFrame,
    premises_df: pd.DataFrame,
    data: dict[str, Any],
    *,
    window_days: int = 30,
    min_items: int = 10,
    basket_item_codes: list[int] | None = None,
) -> dict[str, Any]:
    """Compute matched-item spatial basket index by district joined to official macro indicators."""
    codes = list(basket_item_codes) if basket_item_codes is not None else list(BASKET_ITEM_CODES)

    if clean_prices_df.empty:
        return {
            "window": {"start": "", "end": ""},
            "national_basket_total_rm": 0.0,
            "basket_items": [],
            "districts": [],
            "correlations": {
                col: _compute_correlation(pd.DataFrame(columns=[col, "basket_index"]), col, "basket_index", lbl, unit)
                for col, lbl, unit in CORRELATION_SPECS
            },
        }

    max_date = pd.Timestamp(clean_prices_df["date"].max()).normalize()
    start_date = max_date - pd.Timedelta(days=window_days - 1)

    win = clean_prices_df[
        (clean_prices_df["date"] >= start_date)
        & (clean_prices_df["date"] <= max_date)
        & (clean_prices_df["item_code"].isin(codes))
    ].copy()

    # National median per basket item over the 30-day window.
    nat_med_series = win.groupby("item_code", observed=True)["price"].median()
    nat_med_map: dict[int, float] = {
        int(k): float(v) for k, v in nat_med_series.items() if pd.notna(v) and float(v) > 0
    }
    national_basket_total = float(sum(nat_med_map.values()))

    item_lookup = items_df.drop_duplicates("item_code").set_index("item_code")
    basket_items: list[dict[str, Any]] = []
    for code in codes:
        if code not in nat_med_map:
            continue
        meta = item_lookup.loc[code] if code in item_lookup.index else None
        basket_items.append(
            {
                "item_code": int(code),
                "item": _clean_str(meta["item"]) if meta is not None else f"Item {code}",
                "unit": _clean_str(meta["unit"]) if meta is not None else "",
                "item_group": _clean_str(meta["item_group"]) if meta is not None else "",
                "item_category": _clean_str(meta["item_category"]) if meta is not None else "",
                "national_median_rm": _clean_float(nat_med_map[code], 2),
            }
        )

    prem_cols = ["premise_code", "od_state", "od_district", "macro_fallback_level"]
    joined = win.merge(
        premises_df[prem_cols].drop_duplicates("premise_code"),
        on="premise_code",
        how="inner",
    )

    # District-level premise/obs counts and per-item medians.
    dist_counts = (
        joined.groupby(["od_state", "od_district"], observed=True)
        .agg(
            n_premises=("premise_code", "nunique"),
            n_obs=("price", "size"),
            macro_fallback_level=(
                "macro_fallback_level",
                lambda s: "state" if (s == "state").any() else "district",
            ),
        )
        .reset_index()
    )

    dist_item_med = (
        joined.groupby(["od_state", "od_district", "item_code"], observed=True)["price"]
        .median()
        .reset_index(name="district_median")
    )

    # Per-premise medians within each district and item for cheapest-store switching savings.
    prem_item_med = (
        joined.groupby(["od_state", "od_district", "item_code", "premise_code"], observed=True)["price"]
        .median()
        .reset_index(name="premise_median")
    )
    prem_spread = (
        prem_item_med.groupby(["od_state", "od_district", "item_code"], observed=True)["premise_median"]
        .agg(
            n_prem="size",
            min_p="min",
            p75_p=lambda s: float(np.percentile(s.to_numpy(dtype="float64"), 75)),
        )
        .reset_index()
    )
    prem_spread = prem_spread[(prem_spread["n_prem"] >= 2) & (prem_spread["p75_p"] > 0)].copy()
    prem_spread["savings_pct"] = 100.0 * (prem_spread["p75_p"] - prem_spread["min_p"]) / prem_spread["p75_p"]
    dist_savings_map: dict[tuple[str, str], float] = {
        (_clean_str(r.od_state), _clean_str(r.od_district)): float(r.med_savings)
        for r in prem_spread.groupby(["od_state", "od_district"], observed=True)["savings_pct"]
        .median()
        .reset_index(name="med_savings")
        .itertuples(index=False)
    }

    macro_map, _, _ = _build_macro_lookup(data)
    counts_map = {
        (_clean_str(r.od_state), _clean_str(r.od_district)): (
            int(r.n_premises),
            int(r.n_obs),
            _clean_str(r.macro_fallback_level),
        )
        for r in dist_counts.itertuples(index=False)
    }

    districts: list[dict[str, Any]] = []
    for (od_state, od_district), grp in dist_item_med.groupby(["od_state", "od_district"], observed=True):
        st = _clean_str(od_state)
        dist = _clean_str(od_district)
        obs_codes = [int(c) for c in grp["item_code"].tolist() if int(c) in nat_med_map]
        if len(obs_codes) < min_items:
            continue

        grp_valid = grp[grp["item_code"].isin(nat_med_map)]
        dist_sum = float(grp_valid["district_median"].sum())
        nat_sum = float(sum(nat_med_map[int(c)] for c in grp_valid["item_code"].tolist()))
        if nat_sum <= 0:
            continue

        basket_index = 100.0 * dist_sum / nat_sum
        basket_cost_rm = national_basket_total * (basket_index / 100.0)
        n_premises, n_obs, fallback_level = counts_map.get((st, dist), (0, 0, "district"))
        macro = macro_map.get((st, dist), {})

        inc_med = macro.get("income_median_2024")
        basket_to_income_pct = (
            _clean_float(100.0 * basket_cost_rm / inc_med, 2)
            if inc_med is not None and inc_med > 0
            else None
        )

        districts.append(
            {
                "state": st,
                "district": dist,
                "macro_fallback_level": "state" if st in STATE_MACRO_FALLBACK else fallback_level,
                "n_basket_items_obs": int(len(obs_codes)),
                "n_premises": n_premises,
                "n_obs": n_obs,
                "basket_index": _clean_float(basket_index, 2),
                "basket_cost_rm": _clean_float(basket_cost_rm, 2),
                "cheapest_store_savings_pct": _clean_float(dist_savings_map.get((st, dist)), 2),
                "income_median_2024": inc_med,
                "income_mean_2024": macro.get("income_mean_2024"),
                "gini_2024": macro.get("gini_2024"),
                "poverty_abs_2024": macro.get("poverty_abs_2024"),
                "poverty_rel_2024": macro.get("poverty_rel_2024"),
                "gdp_real_2020_rm_m": macro.get("gdp_real_2020_rm_m"),
                "gdp_per_capita_2020_rm": macro.get("gdp_per_capita_2020_rm"),
                "state_gdp_real_2025_rm_m": macro.get("state_gdp_real_2025_rm_m"),
                "population_2026_k": macro.get("population_2026_k"),
                "basket_to_income_pct": basket_to_income_pct,
            }
        )

    districts.sort(key=lambda d: (-(d["basket_index"] or 0.0), d["state"], d["district"]))

    corr_df = pd.DataFrame(districts)
    correlations: dict[str, dict[str, Any]] = {}
    for col, label, x_unit in CORRELATION_SPECS:
        if corr_df.empty:
            correlations[col] = _compute_correlation(
                pd.DataFrame(columns=[col, "basket_index"]), col, "basket_index", label, x_unit
            )
        else:
            correlations[col] = _compute_correlation(corr_df, col, "basket_index", label, x_unit)

    return {
        "window": {
            "start": start_date.strftime("%Y-%m-%d"),
            "end": max_date.strftime("%Y-%m-%d"),
        },
        "national_basket_total_rm": _clean_float(national_basket_total, 2),
        "basket_items": basket_items,
        "districts": districts,
        "correlations": correlations,
    }


def compute_cross_store(
    clean_prices_df: pd.DataFrame,
    items_df: pd.DataFrame,
    premises_df: pd.DataFrame,
    *,
    window_days: int = 30,
    extra_items_count: int = 15,
    min_format_items: int = 5,
    basket_item_codes: list[int] | None = None,
) -> dict[str, Any]:
    """Compare retail prices across premise formats and states for 30 widely observed staples."""
    basket_codes = list(basket_item_codes) if basket_item_codes is not None else list(BASKET_ITEM_CODES)
    basket_set = set(basket_codes)

    if clean_prices_df.empty:
        return {"window": {"start": "", "end": ""}, "format_summary": [], "items": []}

    max_date = pd.Timestamp(clean_prices_df["date"].max()).normalize()
    start_date = max_date - pd.Timedelta(days=window_days - 1)
    win = clean_prices_df[
        (clean_prices_df["date"] >= start_date) & (clean_prices_df["date"] <= max_date)
    ].copy()

    # Select 15 core basket items + top 15 additional most widely observed staple items.
    staple_codes = set(
        items_df.loc[items_df["item_group"].isin(STAPLE_GROUPS), "item_code"].astype("int64").tolist()
    )
    prem_coverage = (
        win.loc[win["item_code"].isin(staple_codes - basket_set)]
        .groupby("item_code", observed=True)["premise_code"]
        .nunique()
        .sort_values(ascending=False)
    )
    extra_codes = [int(c) for c in prem_coverage.head(extra_items_count).index.tolist()]
    # Keep deterministic ordering: core basket first, then top extra items by coverage.
    selected_codes = [int(c) for c in basket_codes if c in set(win["item_code"].unique())] + extra_codes

    win_sel = win[win["item_code"].isin(selected_codes)].merge(
        premises_df[["premise_code", "premise", "premise_type", "od_state", "od_district"]].drop_duplicates(
            "premise_code"
        ),
        on="premise_code",
        how="inner",
    )
    item_lookup = items_df.drop_duplicates("item_code").set_index("item_code")

    # Per-premise medians prevent single-day typos from dominating cheapest/priciest stores.
    prem_medians = (
        win_sel.groupby(
            ["item_code", "premise_code", "premise", "premise_type", "od_state", "od_district"],
            observed=True,
        )["price"]
        .median()
        .reset_index(name="premise_median")
    )

    items_out: list[dict[str, Any]] = []
    format_item_indices: dict[str, list[float]] = {}
    format_premises: dict[str, set[int]] = {}

    for code in selected_codes:
        sub_obs = win_sel[win_sel["item_code"] == code]
        sub_prem = prem_medians[prem_medians["item_code"] == code]
        if sub_obs.empty or sub_prem.empty:
            continue

        arr = sub_obs["price"].to_numpy(dtype="float64")
        nat_med = float(np.median(arr))
        p25 = float(np.percentile(arr, 25))
        p75 = float(np.percentile(arr, 75))
        iqr_pct = (100.0 * (p75 - p25) / nat_med) if nat_med > 0 else 0.0

        prem_sorted_low = sub_prem.sort_values(["premise_median", "premise_code"], ascending=[True, True])
        prem_sorted_high = sub_prem.sort_values(["premise_median", "premise_code"], ascending=[False, True])
        cheap_row = prem_sorted_low.iloc[0]
        pricey_row = prem_sorted_high.iloc[0]

        by_format: list[dict[str, Any]] = []
        for ptype, grp in sub_obs.groupby("premise_type", observed=True):
            pt_name = _clean_str(ptype)
            if not pt_name:
                continue
            garr = grp["price"].to_numpy(dtype="float64")
            f_med = float(np.median(garr))
            f_p25 = float(np.percentile(garr, 25))
            f_p75 = float(np.percentile(garr, 75))
            f_n_prem = int(grp["premise_code"].nunique())
            idx = (100.0 * f_med / nat_med) if nat_med > 0 else None

            by_format.append(
                {
                    "premise_type": pt_name,
                    "median_rm": _clean_float(f_med, 2),
                    "p25_rm": _clean_float(f_p25, 2),
                    "p75_rm": _clean_float(f_p75, 2),
                    "n_premises": f_n_prem,
                    "index_vs_national": _clean_float(idx, 2),
                }
            )
            if idx is not None:
                format_item_indices.setdefault(pt_name, []).append(idx)
                format_premises.setdefault(pt_name, set()).update(grp["premise_code"].astype("int64").tolist())

        by_format.sort(key=lambda r: (r["index_vs_national"] or 9999.0, r["premise_type"]))

        by_state: list[dict[str, Any]] = []
        for st_name, grp in sub_obs.groupby("od_state", observed=True):
            st_clean = _clean_str(st_name)
            st_prem = sub_prem[sub_prem["od_state"] == st_name]
            garr = grp["price"].to_numpy(dtype="float64")
            by_state.append(
                {
                    "state": st_clean,
                    "median_rm": _clean_float(np.median(garr), 2),
                    "min_rm": _clean_float(st_prem["premise_median"].min(), 2),
                    "max_rm": _clean_float(st_prem["premise_median"].max(), 2),
                    "n_premises": int(grp["premise_code"].nunique()),
                }
            )
        by_state.sort(key=lambda r: (-(r["median_rm"] or 0.0), r["state"]))

        meta = item_lookup.loc[code] if code in item_lookup.index else None
        items_out.append(
            {
                "item_code": int(code),
                "item": _clean_str(meta["item"]) if meta is not None else f"Item {code}",
                "unit": _clean_str(meta["unit"]) if meta is not None else "",
                "item_group": _clean_str(meta["item_group"]) if meta is not None else "",
                "item_category": _clean_str(meta["item_category"]) if meta is not None else "",
                "is_core_basket": code in basket_set,
                "national_median_rm": _clean_float(nat_med, 2),
                "p25_rm": _clean_float(p25, 2),
                "p75_rm": _clean_float(p75, 2),
                "min_rm": _clean_float(cheap_row["premise_median"], 2),
                "max_rm": _clean_float(pricey_row["premise_median"], 2),
                "iqr_pct": _clean_float(iqr_pct, 2),
                "n_premises": int(sub_obs["premise_code"].nunique()),
                "n_obs": int(len(sub_obs)),
                "by_format": by_format,
                "by_state": by_state,
                "cheapest_premise": {
                    "premise": _clean_str(cheap_row["premise"]),
                    "premise_type": _clean_str(cheap_row["premise_type"]),
                    "district": _clean_str(cheap_row["od_district"]),
                    "state": _clean_str(cheap_row["od_state"]),
                    "price_rm": _clean_float(cheap_row["premise_median"], 2),
                },
                "priciest_premise": {
                    "premise": _clean_str(pricey_row["premise"]),
                    "premise_type": _clean_str(pricey_row["premise_type"]),
                    "district": _clean_str(pricey_row["od_district"]),
                    "state": _clean_str(pricey_row["od_state"]),
                    "price_rm": _clean_float(pricey_row["premise_median"], 2),
                },
            }
        )

    format_summary: list[dict[str, Any]] = []
    for pt_name, indices in format_item_indices.items():
        if len(indices) < min_format_items:
            continue
        arr = np.asarray(indices, dtype="float64")
        format_summary.append(
            {
                "premise_type": pt_name,
                "n_premises": int(len(format_premises.get(pt_name, set()))),
                "n_items_covered": int(len(indices)),
                "avg_relative_price_index": _clean_float(np.mean(arr), 2),
                "median_delta_vs_national_pct": _clean_float(np.median(arr - 100.0), 2),
            }
        )
    format_summary.sort(key=lambda r: (r["avg_relative_price_index"] or 9999.0, r["premise_type"]))

    return {
        "window": {
            "start": start_date.strftime("%Y-%m-%d"),
            "end": max_date.strftime("%Y-%m-%d"),
        },
        "format_summary": format_summary,
        "items": items_out,
    }


def _add_cpi_rates(df: pd.DataFrame) -> pd.DataFrame:
    """Compute exact calendar-lag YoY (%) and MoM (%) inflation rates per COICOP division."""
    if df.empty:
        out = df.copy()
        out["yoy"] = pd.Series(dtype="float64")
        out["mom"] = pd.Series(dtype="float64")
        return out

    base = df[["date", "division", "index"]].copy()
    base["date"] = pd.to_datetime(base["date"]).dt.to_period("M").dt.to_timestamp()
    base["division"] = base["division"].astype(str).str.strip()
    base["index"] = pd.to_numeric(base["index"], errors="coerce")
    base = base.sort_values(["division", "date"]).drop_duplicates(["division", "date"]).reset_index(drop=True)

    lag_ref = base[["date", "division", "index"]].copy()
    lag12 = lag_ref.copy()
    lag12["date"] = lag12["date"] + pd.DateOffset(months=12)
    lag12 = lag12.rename(columns={"index": "index_lag12"})

    lag1 = lag_ref.copy()
    lag1["date"] = lag1["date"] + pd.DateOffset(months=1)
    lag1 = lag1.rename(columns={"index": "index_lag1"})

    merged = base.merge(lag12, on=["date", "division"], how="left").merge(
        lag1, on=["date", "division"], how="left"
    )
    merged["yoy"] = np.where(
        merged["index"].notna() & merged["index_lag12"].notna() & (merged["index_lag12"] > 0),
        100.0 * (merged["index"] / merged["index_lag12"] - 1.0),
        np.nan,
    )
    merged["mom"] = np.where(
        merged["index"].notna() & merged["index_lag1"].notna() & (merged["index_lag1"] > 0),
        100.0 * (merged["index"] / merged["index_lag1"] - 1.0),
        np.nan,
    )
    return merged


def compute_cpi_macro(
    cpi_headline_df: pd.DataFrame,
    cpi_core_df: pd.DataFrame,
    cpi_state_df: pd.DataFrame,
    *,
    state_history_months: int = 36,
) -> dict[str, Any]:
    """Process strictly official DOSM CPI datasets into macro inflation snapshots."""
    head = _add_cpi_rates(cpi_headline_df)
    core = _add_cpi_rates(cpi_core_df)

    latest_ts = head["date"].max() if not head.empty else pd.NaT
    latest_date = pd.Timestamp(latest_ts).strftime("%Y-%m-%d") if pd.notna(latest_ts) else ""

    # Build monthly series starting from 2018-01-01 (so YoY is populated for headline from start).
    def _div_series(df: pd.DataFrame, div: str, prefix: str) -> pd.DataFrame:
        sub = df[df["division"] == div][["date", "index", "yoy"]].copy()
        return sub.rename(columns={"index": f"{prefix}_idx", "yoy": f"{prefix}_yoy"})

    series_df = _div_series(head, "overall", "headline_overall")
    series_df = series_df.merge(_div_series(core, "overall", "core_overall"), on="date", how="outer")
    series_df = series_df.merge(_div_series(head, "01", "headline_food"), on="date", how="outer")
    series_df = series_df.merge(_div_series(head, "07", "headline_transport"), on="date", how="outer")
    series_df = series_df[series_df["date"] >= pd.Timestamp("2018-01-01")].sort_values("date")

    monthly_series: list[dict[str, Any]] = []
    for row in series_df.itertuples(index=False):
        monthly_series.append(
            {
                "date": pd.Timestamp(row.date).strftime("%Y-%m-%d"),
                "headline_overall_idx": _clean_float(row.headline_overall_idx, 2),
                "core_overall_idx": _clean_float(row.core_overall_idx, 2),
                "headline_food_idx": _clean_float(row.headline_food_idx, 2),
                "headline_transport_idx": _clean_float(row.headline_transport_idx, 2),
                "headline_overall_yoy": _clean_float(row.headline_overall_yoy, 2),
                "core_overall_yoy": _clean_float(row.core_overall_yoy, 2),
                "headline_food_yoy": _clean_float(row.headline_food_yoy, 2),
                "headline_transport_yoy": _clean_float(row.headline_transport_yoy, 2),
            }
        )

    # Latest COICOP division breakdown (overall + 01..13)
    head_latest = head[head["date"] == latest_ts].set_index("division") if pd.notna(latest_ts) else pd.DataFrame()
    core_latest = core[core["date"] == latest_ts].set_index("division") if pd.notna(latest_ts) else pd.DataFrame()

    divisions_latest: list[dict[str, Any]] = []
    for div_code, div_label in COICOP_DIVISIONS.items():
        h_row = head_latest.loc[div_code] if not head_latest.empty and div_code in head_latest.index else None
        c_row = core_latest.loc[div_code] if not core_latest.empty and div_code in core_latest.index else None
        divisions_latest.append(
            {
                "division": div_code,
                "label": div_label,
                "headline_idx": _clean_float(h_row["index"], 2) if h_row is not None else None,
                "headline_yoy": _clean_float(h_row["yoy"], 2) if h_row is not None else None,
                "headline_mom": _clean_float(h_row["mom"], 2) if h_row is not None else None,
                "core_idx": _clean_float(c_row["index"], 2) if c_row is not None else None,
                "core_yoy": _clean_float(c_row["yoy"], 2) if c_row is not None else None,
            }
        )

    # State inflation latest & trailing 36-month history
    state_inflation_latest: list[dict[str, Any]] = []
    state_inflation_history: dict[str, list[dict[str, Any]]] = {}

    if not cpi_state_df.empty:
        st_df = cpi_state_df.copy()
        st_df["date"] = pd.to_datetime(st_df["date"]).dt.to_period("M").dt.to_timestamp()
        st_df["division"] = st_df["division"].astype(str).str.strip()
        st_df["state"] = st_df["state"].astype(str).str.strip()

        piv_yoy = st_df.pivot_table(index=["state", "date"], columns="division", values="inflation_yoy", aggfunc="first")
        piv_mom = st_df.pivot_table(index=["state", "date"], columns="division", values="inflation_mom", aggfunc="first")
        combined = pd.DataFrame(index=piv_yoy.index)
        combined["overall_yoy"] = piv_yoy["overall"] if "overall" in piv_yoy.columns else np.nan
        combined["overall_mom"] = piv_mom["overall"] if "overall" in piv_mom.columns else np.nan
        combined["food_yoy"] = piv_yoy["01"] if "01" in piv_yoy.columns else np.nan
        combined["transport_yoy"] = piv_yoy["07"] if "07" in piv_yoy.columns else np.nan
        combined = combined.reset_index().sort_values(["state", "date"])

        for state_name, grp in combined.groupby("state", observed=True):
            st_key = _clean_str(state_name)
            grp_sorted = grp.sort_values("date")
            tail_grp = grp_sorted.tail(state_history_months)
            state_inflation_history[st_key] = [
                {
                    "date": pd.Timestamp(r.date).strftime("%Y-%m-%d"),
                    "overall_yoy": _clean_float(r.overall_yoy, 2),
                    "food_yoy": _clean_float(r.food_yoy, 2),
                    "transport_yoy": _clean_float(r.transport_yoy, 2),
                }
                for r in tail_grp.itertuples(index=False)
            ]
            last = grp_sorted.iloc[-1]
            state_inflation_latest.append(
                {
                    "state": st_key,
                    "date": pd.Timestamp(last["date"]).strftime("%Y-%m-%d"),
                    "overall_yoy": _clean_float(last["overall_yoy"], 2),
                    "overall_mom": _clean_float(last["overall_mom"], 2),
                    "food_yoy": _clean_float(last["food_yoy"], 2),
                    "transport_yoy": _clean_float(last["transport_yoy"], 2),
                }
            )

        state_inflation_latest.sort(key=lambda r: (-(r["overall_yoy"] if r["overall_yoy"] is not None else -999.0), r["state"]))

    return {
        "latest_date": latest_date,
        "division_labels": dict(COICOP_DIVISIONS),
        "monthly_series": monthly_series,
        "divisions_latest": divisions_latest,
        "state_inflation_latest": state_inflation_latest,
        "state_inflation_history": state_inflation_history,
    }
