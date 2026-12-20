"""Core analytics for PriceCatcher hygiene, spatial basket gaps, cross-store dispersion, and official DOSM CPI."""

from __future__ import annotations

import math
import re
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


EAST_MALAYSIA_STATES: frozenset[str] = frozenset({"Sabah", "Sarawak", "W.P. Labuan"})

OLS_TERM_SPECS: tuple[tuple[str, str], ...] = (
    ("intercept", "Intercept"),
    ("is_east_malaysia", "East Malaysia (Sabah/Sarawak/Labuan)"),
    ("ln_population_2026_k", "ln(Population 2026, thousands)"),
    ("ln_income_median_2024", "ln(Median Income 2024, RM)"),
    ("gini_2024", "Gini Coefficient 2024"),
)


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


def format_location(state: str, district: str) -> str:
    """Format a district and state cleanly without duplicating city-state names."""
    st = _clean_str(state)
    dist = _clean_str(district)
    if not dist or dist == st:
        return st
    if not st:
        return dist
    return f"{dist}, {st}"


def _round_coords(coords: Any, ndigits: int = 3) -> Any:
    if isinstance(coords, (list, tuple)):
        if coords and isinstance(coords[0], (int, float)) and not isinstance(coords[0], bool):
            return [round(float(v), ndigits) for v in coords]
        return [_round_coords(item, ndigits) for item in coords]
    return coords


def build_district_geojson_asset(
    raw_geojson: dict[str, Any],
    *,
    ndigits: int = 3,
) -> dict[str, Any]:
    """Normalize DOSM district GeoJSON aliases, simplify properties, and round coordinates."""
    out_features: list[dict[str, Any]] = []
    for feat in raw_geojson.get("features", []):
        props = feat.get("properties") or {}
        s, d = _normalize_gdp_pop_key(props.get("state"), props.get("district"))
        geom = feat.get("geometry")
        if isinstance(geom, dict) and "coordinates" in geom:
            clean_geom: dict[str, Any] | None = {
                **geom,
                "coordinates": _round_coords(geom["coordinates"], ndigits),
            }
        else:
            clean_geom = geom
        out_features.append(
            {
                "type": "Feature",
                "properties": {
                    "name": f"{s}::{d}",
                    "state": s,
                    "district": d,
                    "display_name": format_location(s, d),
                },
                "geometry": clean_geom,
            }
        )
    return {"type": "FeatureCollection", "features": out_features}


def _sig_stars(p_value: float | None) -> str:
    if p_value is None or not math.isfinite(p_value):
        return ""
    if p_value < 0.001:
        return "***"
    if p_value < 0.01:
        return "**"
    if p_value < 0.05:
        return "*"
    return ""


def compute_multivariate_spatial_ols(districts: list[dict[str, Any]]) -> dict[str, Any]:
    """Fit HC3-robust multivariate OLS for district basket price levels and populate residuals.

    Model: ``basket_index ~ is_east_malaysia + ln(population_2026_k) + ln(income_median_2024) + gini_2024``.
    Mutates each district dict in place to set ``predicted_basket_index`` and ``residual_basket_index``.
    """
    formula = "basket_index ~ is_east_malaysia + ln(population_2026_k) + ln(income_median_2024) + gini_2024"
    for d in districts:
        d["predicted_basket_index"] = None
        d["residual_basket_index"] = None

    valid_rows: list[tuple[dict[str, Any], list[float], float]] = []
    for d in districts:
        y_val = d.get("basket_index")
        pop_val = d.get("population_2026_k")
        inc_val = d.get("income_median_2024")
        gini_val = d.get("gini_2024")
        is_em = 1.0 if bool(d.get("is_east_malaysia", d.get("state") in EAST_MALAYSIA_STATES)) else 0.0
        if y_val is None or pop_val is None or inc_val is None or gini_val is None:
            continue
        try:
            yf = float(y_val)
            pf = float(pop_val)
            inf = float(inc_val)
            gf = float(gini_val)
        except (TypeError, ValueError):
            continue
        if not (math.isfinite(yf) and math.isfinite(pf) and math.isfinite(inf) and math.isfinite(gf)):
            continue
        if pf <= 0 or inf <= 0:
            continue
        valid_rows.append((d, [1.0, is_em, math.log(pf), math.log(inf), gf], yf))

    n = len(valid_rows)
    k = len(OLS_TERM_SPECS)
    if n <= k:
        return {
            "formula": formula,
            "se_type": "HC3",
            "n": n,
            "r_squared": None,
            "adj_r_squared": None,
            "f_stat": None,
            "f_pvalue": None,
            "coefficients": [],
            "simpson_paradox_note": "Insufficient qualifying districts with complete covariates to estimate multivariate OLS.",
            "top_overpriced_residuals": [],
            "top_underpriced_residuals": [],
        }

    X = np.asarray([row[1] for row in valid_rows], dtype="float64")
    y = np.asarray([row[2] for row in valid_rows], dtype="float64")
    df_resid = n - k
    df_model = k - 1

    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    yhat = X @ beta
    resid = y - yhat

    ss_res = float(np.sum(resid**2))
    ss_tot = float(np.sum((y - np.mean(y)) ** 2))
    r2 = (1.0 - ss_res / ss_tot) if ss_tot > 0 else 0.0
    adj_r2 = 1.0 - (1.0 - r2) * (n - 1) / df_resid

    if ss_tot > 0 and ss_res > 0:
        ss_reg = max(ss_tot - ss_res, 0.0)
        f_stat: float | None = (ss_reg / df_model) / (ss_res / df_resid)
        f_pvalue: float | None = float(stats.f.sf(f_stat, df_model, df_resid))
    else:
        f_stat = None
        f_pvalue = None

    # MacKinnon & White (1985) HC3 heteroskedasticity-consistent covariance estimator.
    xtx_inv = np.linalg.pinv(X.T @ X)
    leverage = np.einsum("ij,jk,ik->i", X, xtx_inv, X)
    denom = np.maximum(1.0 - leverage, 1e-8)
    omega = (resid / denom) ** 2
    cov_hc3 = xtx_inv @ ((X * omega[:, None]).T @ X) @ xtx_inv
    se_hc3 = np.sqrt(np.maximum(np.diag(cov_hc3), 0.0))

    coefficients: list[dict[str, Any]] = []
    coef_by_term: dict[str, dict[str, Any]] = {}
    for idx, (term, label) in enumerate(OLS_TERM_SPECS):
        b_i = float(beta[idx])
        se_i = float(se_hc3[idx])
        if se_i > 0 and math.isfinite(se_i):
            t_i: float | None = b_i / se_i
            p_i: float | None = float(2.0 * stats.t.sf(abs(t_i), df=df_resid))
        else:
            t_i = None
            p_i = None
        entry = {
            "term": term,
            "label": label,
            "beta": _clean_float(b_i, 4),
            "se_hc3": _clean_float(se_i, 4),
            "t_stat": _clean_float(t_i, 3),
            "p_value": _clean_float(p_i, 6),
            "sig": _sig_stars(p_i),
        }
        coefficients.append(entry)
        coef_by_term[term] = {"beta": b_i, "p": p_i, "sig": entry["sig"]}

    # Populate predicted and residual values on qualifying districts.
    residual_entries: list[tuple[float, dict[str, Any]]] = []
    for i, (d, _, _) in enumerate(valid_rows):
        pred_val = float(yhat[i])
        res_val = float(resid[i])
        d["predicted_basket_index"] = _clean_float(pred_val, 2)
        d["residual_basket_index"] = _clean_float(res_val, 2)
        st = _clean_str(d.get("state"))
        dist = _clean_str(d.get("district"))
        residual_entries.append(
            (
                res_val,
                {
                    "map_key": d.get("map_key") or f"{st}::{dist}",
                    "display_name": d.get("display_name") or format_location(st, dist),
                    "state": st,
                    "district": dist,
                    "basket_index": _clean_float(d.get("basket_index"), 2),
                    "predicted_basket_index": d["predicted_basket_index"],
                    "residual_basket_index": d["residual_basket_index"],
                },
            )
        )

    over_sorted = sorted(residual_entries, key=lambda x: (-x[0], x[1]["state"], x[1]["district"]))
    under_sorted = sorted(residual_entries, key=lambda x: (x[0], x[1]["state"], x[1]["district"]))

    # Data-driven Simpson's paradox narrative comparing raw income r vs multivariate controls.
    raw_inc = np.asarray([float(row[0]["income_median_2024"]) for row in valid_rows], dtype="float64")
    if np.std(raw_inc) > 0 and np.std(y) > 0:
        biv_r, biv_p = stats.pearsonr(raw_inc, y)
        biv_phrase = f"r = {biv_r:+.2f}, p = {biv_p:.4f}"
    else:
        biv_r = 0.0
        biv_phrase = "r = n/a"

    em_b = coef_by_term["is_east_malaysia"]["beta"]
    em_sig = coef_by_term["is_east_malaysia"]["sig"] or "n.s."
    pop_b = coef_by_term["ln_population_2026_k"]["beta"]
    pop_sig = coef_by_term["ln_population_2026_k"]["sig"] or "n.s."
    inc_b = coef_by_term["ln_income_median_2024"]["beta"]
    inc_p = coef_by_term["ln_income_median_2024"]["p"]
    inc_sig = coef_by_term["ln_income_median_2024"]["sig"] or "n.s."
    gini_b = coef_by_term["gini_2024"]["beta"]
    gini_p = coef_by_term["gini_2024"]["p"]

    if inc_p is not None and inc_p >= 0.05:
        inc_effect_note = f"median income turns statistically non-significant (β = {inc_b:+.2f}, p = {inc_p:.3f})"
    elif inc_p is not None and biv_r < 0 < inc_b:
        inc_effect_note = f"median income flips from negative to positive (β = {inc_b:+.2f}, {inc_sig}, p = {inc_p:.4f})"
    elif inc_p is not None:
        inc_effect_note = f"median income shifts to β = {inc_b:+.2f} ({inc_sig}, p = {inc_p:.4f})"
    else:
        inc_effect_note = f"median income shifts to β = {inc_b:+.2f}"
    if gini_p is not None and gini_p < 0.05:
        gini_note = f"higher Gini inequality aligns with β = {gini_b:+.2f} index pts (p = {gini_p:.4f})"
    else:
        gini_note = f"Gini inequality is not statistically significant (β = {gini_b:+.2f}, p = {gini_p:.3f})" if gini_p is not None else ""

    simpson_note = (
        f"Raw bivariate correlation between district median income and basket price appears negative ({biv_phrase}). "
        f"Once East Malaysia geography (β = {em_b:+.2f} pts, {em_sig}) and district population scale "
        f"(ln pop β = {pop_b:+.2f}, {pop_sig}) are controlled in HC3-robust OLS (n = {n}, R² = {r2:.2f}), "
        f"{inc_effect_note}{f'; {gini_note}' if gini_note else ''}. "
        "Lower-income rural East Malaysia districts face structural freight/logistics surcharges while larger urban districts benefit from retail competition."
    )

    return {
        "formula": formula,
        "se_type": "HC3",
        "n": n,
        "r_squared": _clean_float(r2, 4),
        "adj_r_squared": _clean_float(adj_r2, 4),
        "f_stat": _clean_float(f_stat, 2),
        "f_pvalue": _clean_float(f_pvalue, 6),
        "coefficients": coefficients,
        "simpson_paradox_note": simpson_note,
        "top_overpriced_residuals": [item for _, item in over_sorted[:5]],
        "top_underpriced_residuals": [item for _, item in under_sorted[:5]],
    }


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
                "map_key": f"{st}::{dist}",
                "state": st,
                "district": dist,
                "display_name": format_location(st, dist),
                "is_east_malaysia": st in EAST_MALAYSIA_STATES,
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
                "predicted_basket_index": None,
                "residual_basket_index": None,
                "active_alert_count": 0,
            }
        )

    districts.sort(key=lambda d: (-(d["basket_index"] or 0.0), d["state"], d["district"]))
    multivariate_ols = compute_multivariate_spatial_ols(districts)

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
        "multivariate_ols": multivariate_ols,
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


def compute_diesel_transport_event_study(
    cpi_state_df: pd.DataFrame,
    fuelprice_df: pd.DataFrame,
) -> dict[str, Any]:
    """Compute monthly East Malaysia vs Peninsular Transport CPI (div 07) diesel event study."""
    empty_summary = {
        "pre_window": "2026-01 to 2026-06",
        "post_window": "2026-07 to latest",
        "sabah_pre_mean_yoy": None,
        "sabah_post_mean_yoy": None,
        "sabah_peak_yoy": None,
        "sabah_peak_date": "",
        "sarawak_post_mean_yoy": None,
        "labuan_post_mean_yoy": None,
        "peninsular_pre_mean_yoy": None,
        "peninsular_post_mean_yoy": None,
        "did_sabah_vs_peninsular_pp": None,
        "did_east_vs_peninsular_pp": None,
    }
    if cpi_state_df.empty:
        return {
            "reform_date": "2026-07-01",
            "peninsular_reform_date": "2024-06-10",
            "summary": empty_summary,
            "monthly": [],
        }

    st = cpi_state_df.copy()
    st["date"] = pd.to_datetime(st["date"]).dt.to_period("M").dt.to_timestamp()
    st["division"] = st["division"].astype(str).str.strip()
    st["state"] = st["state"].astype(str).str.strip()
    st["inflation_yoy"] = pd.to_numeric(st["inflation_yoy"], errors="coerce")

    div07 = st[(st["division"] == "07") & (st["date"] >= pd.Timestamp("2024-01-01"))].copy()
    if div07.empty:
        return {
            "reform_date": "2026-07-01",
            "peninsular_reform_date": "2024-06-10",
            "summary": empty_summary,
            "monthly": [],
        }

    piv = div07.pivot_table(index="date", columns="state", values="inflation_yoy", aggfunc="first").sort_index()
    east_cols = [c for c in ["Sabah", "Sarawak", "W.P. Labuan"] if c in piv.columns]
    pen_cols = [c for c in piv.columns if c not in EAST_MALAYSIA_STATES]

    fuel_monthly = pd.DataFrame(columns=["date", "diesel_pen_rm", "diesel_em_rm"])
    if not fuelprice_df.empty:
        fp = fuelprice_df.copy()
        fp["date"] = pd.to_datetime(fp["date"]).dt.to_period("M").dt.to_timestamp()
        for col in ("diesel", "diesel_eastmsia"):
            if col not in fp.columns:
                fp[col] = np.nan
            fp[col] = pd.to_numeric(fp[col], errors="coerce")
        fuel_monthly = (
            fp.groupby("date", observed=True)
            .agg(diesel_pen_rm=("diesel", "mean"), diesel_em_rm=("diesel_eastmsia", "mean"))
            .reset_index()
        )

    fuel_map = {
        pd.Timestamp(r.date): (r.diesel_pen_rm, r.diesel_em_rm)
        for r in fuel_monthly.itertuples(index=False)
    }

    raw_rows: list[dict[str, Any]] = []
    monthly: list[dict[str, Any]] = []
    for dt in piv.index:
        dt_ts = pd.Timestamp(dt)
        sabah = float(piv.loc[dt, "Sabah"]) if "Sabah" in piv.columns and pd.notna(piv.loc[dt, "Sabah"]) else np.nan
        sarawak = float(piv.loc[dt, "Sarawak"]) if "Sarawak" in piv.columns and pd.notna(piv.loc[dt, "Sarawak"]) else np.nan
        labuan = float(piv.loc[dt, "W.P. Labuan"]) if "W.P. Labuan" in piv.columns and pd.notna(piv.loc[dt, "W.P. Labuan"]) else np.nan

        east_vals = [float(piv.loc[dt, c]) for c in east_cols if pd.notna(piv.loc[dt, c])]
        pen_vals = [float(piv.loc[dt, c]) for c in pen_cols if pd.notna(piv.loc[dt, c])]
        east_mean = float(np.mean(east_vals)) if east_vals else np.nan
        pen_mean = float(np.mean(pen_vals)) if pen_vals else np.nan

        sab_gap = (sabah - pen_mean) if (math.isfinite(sabah) and math.isfinite(pen_mean)) else np.nan
        east_gap = (east_mean - pen_mean) if (math.isfinite(east_mean) and math.isfinite(pen_mean)) else np.nan
        d_pen, d_em = fuel_map.get(dt_ts, (np.nan, np.nan))

        raw_rows.append(
            {
                "date": dt_ts,
                "sabah": sabah,
                "sarawak": sarawak,
                "labuan": labuan,
                "east": east_mean,
                "pen": pen_mean,
            }
        )
        monthly.append(
            {
                "date": dt_ts.strftime("%Y-%m-%d"),
                "sabah_transport_yoy": _clean_float(sabah, 2),
                "sarawak_transport_yoy": _clean_float(sarawak, 2),
                "labuan_transport_yoy": _clean_float(labuan, 2),
                "east_my_transport_yoy": _clean_float(east_mean, 2),
                "peninsular_transport_yoy": _clean_float(pen_mean, 2),
                "sabah_minus_peninsular_pp": _clean_float(sab_gap, 2),
                "east_minus_peninsular_pp": _clean_float(east_gap, 2),
                "diesel_pen_rm": _clean_float(d_pen, 2),
                "diesel_em_rm": _clean_float(d_em, 2),
            }
        )

    rdf = pd.DataFrame(raw_rows)
    pre = rdf[(rdf["date"] >= pd.Timestamp("2026-01-01")) & (rdf["date"] <= pd.Timestamp("2026-06-01"))]
    post = rdf[rdf["date"] >= pd.Timestamp("2026-07-01")]

    def _mean_or_none(series: pd.Series) -> float | None:
        valid = series.dropna()
        return float(valid.mean()) if not valid.empty else None

    sab_pre = _mean_or_none(pre["sabah"]) if not pre.empty else None
    sab_post = _mean_or_none(post["sabah"]) if not post.empty else None
    sar_post = _mean_or_none(post["sarawak"]) if not post.empty else None
    lab_post = _mean_or_none(post["labuan"]) if not post.empty else None
    east_pre = _mean_or_none(pre["east"]) if not pre.empty else None
    east_post = _mean_or_none(post["east"]) if not post.empty else None
    pen_pre = _mean_or_none(pre["pen"]) if not pre.empty else None
    pen_post = _mean_or_none(post["pen"]) if not post.empty else None

    did_sabah = (
        (sab_post - sab_pre) - (pen_post - pen_pre)
        if all(v is not None for v in (sab_post, sab_pre, pen_post, pen_pre))
        else None
    )
    did_east = (
        (east_post - east_pre) - (pen_post - pen_pre)
        if all(v is not None for v in (east_post, east_pre, pen_post, pen_pre))
        else None
    )

    peak_source = post[post["sabah"].notna()] if not post.empty and post["sabah"].notna().any() else rdf[rdf["sabah"].notna()]
    if not peak_source.empty:
        peak_idx = peak_source["sabah"].idxmax()
        sab_peak_yoy: float | None = float(peak_source.loc[peak_idx, "sabah"])
        sab_peak_date = pd.Timestamp(peak_source.loc[peak_idx, "date"]).strftime("%Y-%m-%d")
    else:
        sab_peak_yoy = None
        sab_peak_date = ""

    post_window_label = (
        f"2026-07 to {pd.Timestamp(post['date'].max()).strftime('%Y-%m')}"
        if not post.empty
        else "2026-07 to latest"
    )

    return {
        "reform_date": "2026-07-01",
        "peninsular_reform_date": "2024-06-10",
        "summary": {
            "pre_window": "2026-01 to 2026-06",
            "post_window": post_window_label,
            "sabah_pre_mean_yoy": _clean_float(sab_pre, 2),
            "sabah_post_mean_yoy": _clean_float(sab_post, 2),
            "sabah_peak_yoy": _clean_float(sab_peak_yoy, 2),
            "sabah_peak_date": sab_peak_date,
            "sarawak_post_mean_yoy": _clean_float(sar_post, 2),
            "labuan_post_mean_yoy": _clean_float(lab_post, 2),
            "peninsular_pre_mean_yoy": _clean_float(pen_pre, 2),
            "peninsular_post_mean_yoy": _clean_float(pen_post, 2),
            "did_sabah_vs_peninsular_pp": _clean_float(did_sabah, 2),
            "did_east_vs_peninsular_pp": _clean_float(did_east, 2),
        },
        "monthly": monthly,
    }


def _clean_address(value: Any) -> str:
    raw = _clean_str(value)
    return re.sub(r"\s+", " ", raw).strip() if raw else ""


def compute_store_optimizer(
    clean_prices: pd.DataFrame,
    items_df: pd.DataFrame,
    premises_df: pd.DataFrame,
    qualifying_district_keys: set[tuple[str, str]],
    *,
    window_days: int = 30,
    min_items_covered: int = 4,
    max_stores_per_district: int = 12,
    basket_item_codes: list[int] | None = None,
) -> dict[str, Any]:
    """Build compact per-district store price matrix for the 15-item basket optimizer."""
    codes = list(basket_item_codes) if basket_item_codes is not None else list(BASKET_ITEM_CODES)
    if clean_prices.empty or not qualifying_district_keys:
        return {"window": {"start": "", "end": ""}, "basket_items": [], "districts": []}

    max_date = pd.Timestamp(clean_prices["date"].max()).normalize()
    start_date = max_date - pd.Timedelta(days=window_days - 1)
    win = clean_prices[
        (clean_prices["date"] >= start_date)
        & (clean_prices["date"] <= max_date)
        & (clean_prices["item_code"].isin(codes))
    ].copy()

    nat_med_series = win.groupby("item_code", observed=True)["price"].median()
    nat_med_map = {
        int(k): float(v) for k, v in nat_med_series.items() if pd.notna(v) and float(v) > 0
    }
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

    prem_cols = [
        c
        for c in ["premise_code", "premise", "premise_type", "address", "od_state", "od_district"]
        if c in premises_df.columns
    ]
    prem_dedup = premises_df[prem_cols].drop_duplicates("premise_code")
    if "address" not in prem_dedup.columns:
        prem_dedup = prem_dedup.copy()
        prem_dedup["address"] = ""

    joined = win.merge(prem_dedup, on="premise_code", how="inner")
    if joined.empty:
        return {
            "window": {
                "start": start_date.strftime("%Y-%m-%d"),
                "end": max_date.strftime("%Y-%m-%d"),
            },
            "basket_items": basket_items,
            "districts": [],
        }

    prem_item_med = (
        joined.groupby(["od_state", "od_district", "premise_code", "item_code"], observed=True)["price"]
        .median()
        .reset_index(name="premise_median")
    )
    prem_meta = prem_dedup.set_index("premise_code")

    districts_out: list[dict[str, Any]] = []
    for (od_state, od_district), dgrp in prem_item_med.groupby(["od_state", "od_district"], observed=True):
        st = _clean_str(od_state)
        dist = _clean_str(od_district)
        if (st, dist) not in qualifying_district_keys:
            continue

        item_med_raw: dict[int, float] = {}
        item_medians: dict[str, float] = {}
        item_maxes: dict[str, float] = {}
        for code, igrp in dgrp.groupby("item_code", observed=True):
            code_i = int(code)
            vals = igrp["premise_median"].to_numpy(dtype="float64")
            if len(vals) == 0:
                continue
            med_v = float(np.median(vals))
            max_v = float(np.max(vals))
            if med_v > 0:
                item_med_raw[code_i] = med_v
                item_medians[str(code_i)] = round(med_v, 2)
                item_maxes[str(code_i)] = round(max_v, 2)

        ranked_stores: list[tuple[int, float, int, dict[str, Any]]] = []
        for pcode, pgrp in dgrp.groupby("premise_code", observed=True):
            pcode_i = int(pcode)
            prices_dict: dict[str, float] = {}
            store_sum = 0.0
            bench_sum = 0.0
            for row in pgrp.itertuples(index=False):
                c_i = int(row.item_code)
                p_val = float(row.premise_median)
                if not math.isfinite(p_val) or p_val <= 0:
                    continue
                prices_dict[str(c_i)] = round(p_val, 2)
                if c_i in item_med_raw:
                    store_sum += p_val
                    bench_sum += item_med_raw[c_i]

            covered = len(prices_dict)
            if covered < min_items_covered or bench_sum <= 0:
                continue

            rel_cost = store_sum / bench_sum
            meta = prem_meta.loc[pcode_i] if pcode_i in prem_meta.index else None
            store_obj = {
                "premise_code": pcode_i,
                "premise": _clean_str(meta["premise"]) if meta is not None else f"Premise {pcode_i}",
                "premise_type": _clean_str(meta["premise_type"]) if meta is not None else "",
                "address": _clean_address(meta["address"]) if meta is not None else "",
                "items_covered": covered,
                "prices": prices_dict,
            }
            ranked_stores.append((-covered, rel_cost, pcode_i, store_obj))

        ranked_stores.sort(key=lambda t: (t[0], t[1], t[2]))
        districts_out.append(
            {
                "map_key": f"{st}::{dist}",
                "state": st,
                "district": dist,
                "display_name": format_location(st, dist),
                "item_medians": item_medians,
                "item_maxes": item_maxes,
                "stores": [t[3] for t in ranked_stores[:max_stores_per_district]],
            }
        )

    districts_out.sort(key=lambda d: (d["state"], d["district"]))
    return {
        "window": {
            "start": start_date.strftime("%Y-%m-%d"),
            "end": max_date.strftime("%Y-%m-%d"),
        },
        "basket_items": basket_items,
        "districts": districts_out,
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
