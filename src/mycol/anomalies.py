"""Automated district-level staple price-spike detector and Markdown digest generator."""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

import numpy as np
import pandas as pd

STAPLE_GROUPS: tuple[str, ...] = (
    "BARANGAN SEGAR",
    "BARANGAN KERING",
    "BARANGAN BERBUNGKUS",
)

SEVERITY_ORDER: dict[str, int] = {"CRITICAL": 0, "HIGH": 1, "WATCH": 2}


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


def _clean_str(value: Any) -> str:
    if value is None or pd.isna(value):
        return ""
    return str(value).strip()


def _classify_severity(
    pct_vs_baseline: float,
    pct_vs_national: float,
    modified_z: float,
) -> str | None:
    if (pct_vs_baseline >= 15.0 and pct_vs_national >= 20.0) or (
        modified_z >= 4.0 and pct_vs_baseline >= 10.0
    ):
        return "CRITICAL"
    if (pct_vs_baseline >= 10.0 and pct_vs_national >= 12.0) or (
        modified_z >= 3.0 and pct_vs_baseline >= 8.0
    ):
        return "HIGH"
    if (pct_vs_baseline >= 8.0 and pct_vs_national >= 8.0) or (
        modified_z >= 2.5 and pct_vs_national >= 15.0
    ):
        return "WATCH"
    return None


def detect_anomalies(
    clean_prices_df: pd.DataFrame,
    items_df: pd.DataFrame,
    premises_df: pd.DataFrame,
    quarantined_samples: list[dict[str, Any]] | None = None,
    quarantined_count: int = 0,
    *,
    top_n_items: int = 60,
    recent_days: int = 7,
    baseline_days: int = 30,
    min_premises_recent: int = 4,
    min_obs_recent: int = 8,
    min_obs_baseline: int = 1,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Detect upward staple price spikes comparing a rolling 7-day window against prior 30 days.

    Uses a cross-district Modified Z-score with a 5% national-median MAD floor so sticky or
    price-controlled staples never divide by zero or trigger on tiny tick movements.
    """
    ts = generated_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    q_samples = list(quarantined_samples) if quarantined_samples is not None else []

    if clean_prices_df.empty:
        return {
            "generated_at": ts,
            "recent_window": {"start": "", "end": "", "days": recent_days},
            "baseline_window": {"start": "", "end": "", "days": baseline_days},
            "summary": {
                "total_alerts": 0,
                "critical": 0,
                "high": 0,
                "watch": 0,
                "items_scanned": 0,
                "districts_scanned": 0,
                "quarantined_count": int(quarantined_count),
            },
            "alerts": [],
            "quarantined_samples": q_samples,
        }

    max_date = pd.Timestamp(clean_prices_df["date"].max()).normalize()
    recent_start = max_date - pd.Timedelta(days=recent_days - 1)
    baseline_end = recent_start - pd.Timedelta(days=1)
    baseline_start = baseline_end - pd.Timedelta(days=baseline_days - 1)

    # Scope to top N most widely observed staple items.
    staple_codes = set(
        items_df.loc[items_df["item_group"].isin(STAPLE_GROUPS), "item_code"].astype("int64").tolist()
    )
    window_df = clean_prices_df[
        (clean_prices_df["date"] >= baseline_start)
        & (clean_prices_df["date"] <= max_date)
        & (clean_prices_df["item_code"].isin(staple_codes))
    ].copy()

    if window_df.empty:
        return {
            "generated_at": ts,
            "recent_window": {
                "start": recent_start.strftime("%Y-%m-%d"),
                "end": max_date.strftime("%Y-%m-%d"),
                "days": recent_days,
            },
            "baseline_window": {
                "start": baseline_start.strftime("%Y-%m-%d"),
                "end": baseline_end.strftime("%Y-%m-%d"),
                "days": baseline_days,
            },
            "summary": {
                "total_alerts": 0,
                "critical": 0,
                "high": 0,
                "watch": 0,
                "items_scanned": 0,
                "districts_scanned": 0,
                "quarantined_count": int(quarantined_count),
            },
            "alerts": [],
            "quarantined_samples": q_samples,
        }

    top_items = (
        window_df.groupby("item_code", observed=True)["premise_code"]
        .nunique()
        .sort_values(ascending=False)
        .head(top_n_items)
        .index.astype("int64")
        .tolist()
    )
    scoped = window_df[window_df["item_code"].isin(top_items)].merge(
        premises_df[["premise_code", "premise", "od_state", "od_district"]].drop_duplicates("premise_code"),
        on="premise_code",
        how="inner",
    )

    recent_df = scoped[scoped["date"] >= recent_start]
    base_df = scoped[scoped["date"] <= baseline_end]

    recent_stats = (
        recent_df.groupby(["item_code", "od_state", "od_district"], observed=True)
        .agg(
            n_premises_recent=("premise_code", "nunique"),
            n_obs_recent=("price", "size"),
            recent_median_rm=("price", "median"),
        )
        .reset_index()
    )
    recent_stats = recent_stats[
        (recent_stats["n_premises_recent"] >= min_premises_recent)
        & (recent_stats["n_obs_recent"] >= min_obs_recent)
    ].copy()

    base_stats = (
        base_df.groupby(["item_code", "od_state", "od_district"], observed=True)
        .agg(
            n_obs_baseline=("price", "size"),
            baseline_median_rm=("price", "median"),
        )
        .reset_index()
    )
    base_stats = base_stats[
        (base_stats["n_obs_baseline"] >= min_obs_baseline)
        & base_stats["baseline_median_rm"].notna()
        & (base_stats["baseline_median_rm"] > 0)
    ]

    merged = recent_stats.merge(
        base_stats[["item_code", "od_state", "od_district", "baseline_median_rm"]],
        on=["item_code", "od_state", "od_district"],
        how="inner",
    )

    # Compute 7-day national median and cross-district MAD per item (with 5% national median floor).
    nat_7d_map: dict[int, float] = {
        int(k): float(v)
        for k, v in recent_df.groupby("item_code", observed=True)["price"].median().items()
        if pd.notna(v) and float(v) > 0
    }
    mad_map: dict[int, float] = {}
    for code, grp in merged.groupby("item_code", observed=True):
        code_i = int(code)
        nat_med = nat_7d_map.get(code_i)
        if nat_med is None:
            continue
        vals = grp["recent_median_rm"].to_numpy(dtype="float64")
        mad = float(np.median(np.abs(vals - nat_med)))
        mad_map[code_i] = max(mad, 0.05 * nat_med)

    item_lookup = items_df.drop_duplicates("item_code").set_index("item_code")
    districts_scanned = int(
        merged[["od_state", "od_district"]].drop_duplicates().shape[0]
    ) if not merged.empty else 0

    alerts: list[dict[str, Any]] = []
    # Collect triggered keys first so per-premise local spread only aggregates alert rows.
    triggered_rows: list[tuple[str, Any, float, float, float, float]] = []
    for row in merged.itertuples(index=False):
        code_i = int(row.item_code)
        nat_med = nat_7d_map.get(code_i)
        scale = mad_map.get(code_i)
        if nat_med is None or nat_med <= 0 or scale is None or scale <= 0:
            continue

        rec_med = float(row.recent_median_rm)
        base_med = float(row.baseline_median_rm)
        pct_vs_base = 100.0 * (rec_med - base_med) / base_med
        pct_vs_nat = 100.0 * (rec_med - nat_med) / nat_med
        mod_z = 0.6745 * (rec_med - nat_med) / scale

        sev = _classify_severity(pct_vs_base, pct_vs_nat, mod_z)
        if sev is not None:
            triggered_rows.append((sev, row, nat_med, pct_vs_base, pct_vs_nat, mod_z))

    if triggered_rows:
        alert_keys = pd.DataFrame(
            [(int(r.item_code), r.od_state, r.od_district) for _, r, *_ in triggered_rows],
            columns=["item_code", "od_state", "od_district"],
        ).drop_duplicates()
        alert_recent = recent_df.merge(
            alert_keys, on=["item_code", "od_state", "od_district"], how="inner"
        )
        prem_meds = (
            alert_recent.groupby(
                ["item_code", "od_state", "od_district", "premise_code", "premise"],
                observed=True,
            )["price"]
            .median()
            .reset_index(name="premise_median")
        )
        spread_map: dict[tuple[int, str, str], dict[str, Any]] = {}
        for key, grp in prem_meds.groupby(["item_code", "od_state", "od_district"], observed=True):
            low = grp.sort_values(["premise_median", "premise_code"], ascending=[True, True]).iloc[0]
            high = grp.sort_values(["premise_median", "premise_code"], ascending=[False, True]).iloc[0]
            min_p = float(low["premise_median"])
            max_p = float(high["premise_median"])
            local_spread = (100.0 * (max_p - min_p) / max_p) if max_p > 0 else 0.0
            spread_map[(int(key[0]), _clean_str(key[1]), _clean_str(key[2]))] = {
                "cheapest_local_premise": _clean_str(low["premise"]),
                "cheapest_local_price_rm": _clean_float(min_p, 2),
                "priciest_local_premise": _clean_str(high["premise"]),
                "priciest_local_price_rm": _clean_float(max_p, 2),
                "local_spread_pct": _clean_float(local_spread, 2),
            }

        for sev, row, nat_med, pct_vs_base, pct_vs_nat, mod_z in triggered_rows:
            code_i = int(row.item_code)
            st = _clean_str(row.od_state)
            dist = _clean_str(row.od_district)
            meta = item_lookup.loc[code_i] if code_i in item_lookup.index else None
            local_info = spread_map.get(
                (code_i, st, dist),
                {
                    "cheapest_local_premise": "",
                    "cheapest_local_price_rm": None,
                    "priciest_local_premise": "",
                    "priciest_local_price_rm": None,
                    "local_spread_pct": None,
                },
            )
            alerts.append(
                {
                    "severity": sev,
                    "item_code": code_i,
                    "item": _clean_str(meta["item"]) if meta is not None else f"Item {code_i}",
                    "unit": _clean_str(meta["unit"]) if meta is not None else "",
                    "item_group": _clean_str(meta["item_group"]) if meta is not None else "",
                    "item_category": _clean_str(meta["item_category"]) if meta is not None else "",
                    "state": st,
                    "district": dist,
                    "n_premises_recent": int(row.n_premises_recent),
                    "n_obs_recent": int(row.n_obs_recent),
                    "recent_median_rm": _clean_float(row.recent_median_rm, 2),
                    "baseline_median_rm": _clean_float(row.baseline_median_rm, 2),
                    "national_median_rm": _clean_float(nat_med, 2),
                    "pct_vs_baseline": _clean_float(pct_vs_base, 2),
                    "pct_vs_national": _clean_float(pct_vs_nat, 2),
                    "modified_z": _clean_float(mod_z, 2),
                    **local_info,
                }
            )

    alerts.sort(
        key=lambda a: (
            SEVERITY_ORDER.get(a["severity"], 9),
            -(a["pct_vs_baseline"] or 0.0),
            -(a["pct_vs_national"] or 0.0),
            a["item"],
            a["state"],
            a["district"],
        )
    )

    crit_n = sum(1 for a in alerts if a["severity"] == "CRITICAL")
    high_n = sum(1 for a in alerts if a["severity"] == "HIGH")
    watch_n = sum(1 for a in alerts if a["severity"] == "WATCH")

    return {
        "generated_at": ts,
        "recent_window": {
            "start": recent_start.strftime("%Y-%m-%d"),
            "end": max_date.strftime("%Y-%m-%d"),
            "days": recent_days,
        },
        "baseline_window": {
            "start": baseline_start.strftime("%Y-%m-%d"),
            "end": baseline_end.strftime("%Y-%m-%d"),
            "days": baseline_days,
        },
        "summary": {
            "total_alerts": len(alerts),
            "critical": crit_n,
            "high": high_n,
            "watch": watch_n,
            "items_scanned": len(top_items),
            "districts_scanned": districts_scanned,
            "quarantined_count": int(quarantined_count),
        },
        "alerts": alerts,
        "quarantined_samples": q_samples,
    }


def _md_escape(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ").strip()


def format_anomaly_digest(anomalies_payload: dict[str, Any], *, max_rows: int = 30) -> str:
    """Render a concise Markdown anomaly digest suitable for GitHub Actions step summaries."""
    s = anomalies_payload["summary"]
    rw = anomalies_payload["recent_window"]
    bw = anomalies_payload["baseline_window"]
    alerts = anomalies_payload["alerts"]

    lines = [
        "# Staple Price-Spike Anomaly Digest",
        "",
        f"- **Generated:** `{anomalies_payload['generated_at']}`",
        f"- **Recent window ({rw['days']}d):** `{rw['start']}` to `{rw['end']}`",
        f"- **Baseline window ({bw['days']}d):** `{bw['start']}` to `{bw['end']}`",
        f"- **Scope:** {s['items_scanned']} staple items across {s['districts_scanned']} canonical districts",
        f"- **Outliers quarantined (full panel):** {s['quarantined_count']:,}",
        "",
        "| Severity | Count |",
        "| --- | ---: |",
        f"| **CRITICAL** | {s['critical']} |",
        f"| **HIGH** | {s['high']} |",
        f"| **WATCH** | {s['watch']} |",
        f"| **Total Alerts** | **{s['total_alerts']}** |",
        "",
    ]

    if not alerts:
        lines.append("_No district-level staple anomalies met alert thresholds in this window._")
        lines.append("")
        return "\n".join(lines)

    shown = alerts[:max_rows]
    lines.extend(
        [
            f"## Top {len(shown)} Alerts (of {len(alerts)})",
            "",
            "| Severity | Item | Unit | District | Recent (RM) | Base (RM) | vs Base | vs Nat | Mod Z | Local Spread | Cheapest Premise |",
            "| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
        ]
    )
    for a in shown:
        spread = f"{a['local_spread_pct']:.1f}%" if a["local_spread_pct"] is not None else "—"
        cheap_p = (
            f"{_md_escape(a['cheapest_local_premise'])} (RM{a['cheapest_local_price_rm']:.2f})"
            if a["cheapest_local_price_rm"] is not None
            else _md_escape(a["cheapest_local_premise"])
        )
        lines.append(
            f"| **{a['severity']}** "
            f"| {_md_escape(a['item'])} "
            f"| {_md_escape(a['unit'])} "
            f"| {_md_escape(a['district'])}, {_md_escape(a['state'])} "
            f"| {a['recent_median_rm']:.2f} "
            f"| {a['baseline_median_rm']:.2f} "
            f"| +{a['pct_vs_baseline']:.1f}% "
            f"| {a['pct_vs_national']:+.1f}% "
            f"| {a['modified_z']:+.2f} "
            f"| {spread} "
            f"| {cheap_p} |"
        )
    lines.append("")
    lines.append(
        "> *Note: Alerts derive solely from KPDN PriceCatcher retail spot prices and are never blended into official DOSM CPI inflation.*"
    )
    lines.append("")
    return "\n".join(lines)
