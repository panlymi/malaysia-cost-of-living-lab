"""Generate publication-grade figures for the 2-page policy brief.

Reads all data directly from ``web/data/*.json`` (zero hardcoded statistics)
and writes 300 DPI Matplotlib figures into ``figures/``.

Usage:
    uv run python -m mycol.generate_policy_brief
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np

from mycol.config import PROJECT_ROOT, WEB_DATA_DIR

FIGURES_DIR = PROJECT_ROOT / "figures"

# Bank Negara Malaysia / central-bank brief palette
NAVY = "#0B2E59"
TEAL = "#008080"
CRIMSON = "#B22222"
AMBER = "#B45309"
SLATE = "#475569"
CHARCOAL = "#334155"
MUTED = "#64748B"
GRID = "#E2E8F0"
RULE = "#CBD5E1"
LIGHT_BG = "#F8FAFC"


def _load_json(filename: str) -> dict[str, Any]:
    path = WEB_DATA_DIR / filename
    return json.loads(path.read_text(encoding="utf-8"))


def _apply_style() -> None:
    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["DejaVu Sans", "Arial", "Helvetica"],
            "axes.edgecolor": "#94A3B8",
            "axes.linewidth": 0.75,
            "axes.titlecolor": NAVY,
            "axes.titlesize": 9.8,
            "axes.titleweight": "bold",
            "axes.labelsize": 8.4,
            "axes.labelcolor": CHARCOAL,
            "xtick.color": SLATE,
            "ytick.color": CHARCOAL,
            "xtick.labelsize": 7.8,
            "ytick.labelsize": 7.8,
            "grid.color": GRID,
            "grid.linewidth": 0.65,
            "legend.frameon": True,
            "legend.facecolor": "white",
            "legend.edgecolor": RULE,
            "legend.framealpha": 0.94,
            "legend.fontsize": 7.1,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "savefig.facecolor": "white",
        }
    )


def _clean_axes(ax: plt.Axes, grid_axis: str = "y") -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(True, axis=grid_axis, linestyle="-", linewidth=0.6, color=GRID, zorder=0)
    ax.set_axisbelow(True)


def _short_term_label(term: str) -> str:
    mapping = {
        "is_east_malaysia": "East Malaysia FE\n(Sabah/SWK/Labuan)",
        "ln_income_median_2024": "ln(Median Income)\n(HIES 2024, RM)",
        "ln_population_2026_k": "ln(Population)\n(DOSM 2026, '000)",
        "gini_2024": "Gini Coefficient\n(HIES 2024, 0–1)",
    }
    return mapping.get(term, term)


def build_fig1_spatial_ols(district_macro: dict[str, Any], out_path: Path) -> None:
    """Figure 1: HC3 multivariate OLS forest plot and top/bottom residuals."""
    ols = district_macro["multivariate_ols"]
    corrs = district_macro["correlations"]
    biv_inc_r = corrs["income_median_2024"]["pearson_r"]

    term_order = [
        "is_east_malaysia",
        "ln_income_median_2024",
        "ln_population_2026_k",
        "gini_2024",
    ]
    coef_map = {c["term"]: c for c in ols["coefficients"]}
    coefs = [coef_map[t] for t in term_order if t in coef_map]

    fig, (ax1, ax2) = plt.subplots(
        1,
        2,
        figsize=(10.2, 3.35),
        gridspec_kw={"width_ratios": [1.05, 1.18], "wspace": 0.46},
    )

    # Panel (A): HC3 OLS Forest Plot
    _clean_axes(ax1, grid_axis="x")
    y_pos = np.arange(len(coefs))[::-1]
    ax1.axvline(0.0, color=SLATE, linestyle="--", linewidth=1.0, zorder=1)

    color_map = {
        "is_east_malaysia": CRIMSON,
        "ln_income_median_2024": NAVY,
        "ln_population_2026_k": TEAL,
        "gini_2024": MUTED,
    }

    for y, c in zip(y_pos, coefs):
        beta = float(c["beta"])
        se = float(c["se_hc3"])
        ci = 1.96 * se
        sig = c["sig"] or "n.s."
        col = color_map.get(c["term"], NAVY)
        is_sig = bool(c["sig"])

        ax1.errorbar(
            beta,
            y,
            xerr=ci,
            fmt="o",
            color=col,
            ecolor=col,
            elinewidth=1.8,
            capsize=3.8,
            capthick=1.3,
            markersize=6.2,
            markerfacecolor=col if is_sig else "white",
            markeredgewidth=1.6,
            zorder=3,
        )

        if c["term"] == "ln_income_median_2024":
            label_txt = f"{beta:+.2f}{c['sig']}  (biv. r = {biv_inc_r:+.2f})"
            x_txt = beta
            ha = "left"
            x_off = -3.0
        elif c["term"] == "gini_2024":
            label_txt = f"{beta:+.2f} (n.s., p = {c['p_value']:.2f})"
            x_txt = beta
            ha = "center"
            x_off = 0.0
        elif c["term"] == "is_east_malaysia":
            label_txt = f"{beta:+.2f}{sig}"
            x_txt = beta
            ha = "center"
            x_off = 0.0
        else:
            label_txt = f"{beta:+.2f}{sig}"
            x_txt = beta
            ha = "center"
            x_off = 0.0

        ax1.text(
            x_txt + x_off,
            y + 0.23,
            label_txt,
            ha=ha,
            va="bottom",
            fontsize=7.3,
            fontweight="bold" if is_sig else "normal",
            color=col if is_sig else SLATE,
        )

    ax1.set_yticks(y_pos)
    ax1.set_yticklabels([_short_term_label(c["term"]) for c in coefs], fontsize=7.6)
    ax1.set_xlim(-17.0, 45.0)
    ax1.set_ylim(-0.55, len(coefs) - 0.25)
    ax1.set_xlabel("Coefficient β (Basket Index Points, 95% HC3 CI)")
    ax1.set_title(
        "(A) Multivariate Spatial OLS (HC3 Robust SE)", loc="left", pad=13
    )
    ax1.text(
        0.0,
        1.015,
        f"n = {ols['n']} districts  |  R² = {ols['r_squared']:.2f} "
        f"(Adj. {ols['adj_r_squared']:.2f})  |  F = {ols['f_stat']:.2f}***  |  Intercept omitted",
        transform=ax1.transAxes,
        fontsize=6.9,
        color=SLATE,
        style="italic",
    )

    # Subtle callout box highlighting Simpson's paradox flip (open space right of ln(Pop))
    ax1.text(
        0.985,
        0.37,
        "Simpson's paradox flip:\nIncome shifts − → +***\nafter geography & scale\ncontrols",
        transform=ax1.transAxes,
        ha="right",
        va="center",
        fontsize=6.4,
        color=NAVY,
        bbox=dict(
            boxstyle="round,pad=0.32",
            facecolor="#EEF4FA",
            edgecolor=RULE,
            linewidth=0.7,
        ),
    )

    # Panel (B): Top 5 Overpriced vs Underpriced Residuals
    _clean_axes(ax2, grid_axis="x")
    over = sorted(
        ols["top_overpriced_residuals"],
        key=lambda r: r["residual_basket_index"],
        reverse=True,
    )
    under = sorted(
        ols["top_underpriced_residuals"],
        key=lambda r: r["residual_basket_index"],
        reverse=True,
    )
    rows = over + under
    y2 = np.arange(len(rows))[::-1]
    vals = np.array([float(r["residual_basket_index"]) for r in rows])
    colors = [CRIMSON if v >= 0 else TEAL for v in vals]

    # Add subtle visual divider gap between overpriced and underpriced groups
    y2_spaced = np.array([y + (0.28 if i < len(over) else -0.28) for i, y in enumerate(y2)])

    ax2.barh(y2_spaced, vals, height=0.68, color=colors, edgecolor="none", alpha=0.92, zorder=3)
    ax2.axvline(0.0, color=SLATE, linestyle="--", linewidth=0.95, zorder=2)
    mid_y = (y2_spaced[len(over) - 1] + y2_spaced[len(over)]) / 2.0
    ax2.axhline(mid_y, color=RULE, linestyle=":", linewidth=0.85, zorder=1)

    for yv, r in zip(y2_spaced, rows):
        res = float(r["residual_basket_index"])
        act = float(r["basket_index"])
        pred = float(r["predicted_basket_index"])
        if res >= 0:
            ax2.text(
                res + 0.7,
                yv,
                f"{res:+.1f}  ({act:.1f} vs {pred:.1f})",
                va="center",
                ha="left",
                fontsize=6.6,
                color=CRIMSON,
                fontweight="bold",
            )
        else:
            ax2.text(
                res - 0.7,
                yv,
                f"{res:+.1f}  ({act:.1f} vs {pred:.1f})",
                va="center",
                ha="right",
                fontsize=6.6,
                color=TEAL,
                fontweight="bold",
            )

    ax2.set_yticks(y2_spaced)
    ax2.set_yticklabels([r["display_name"] for r in rows], fontsize=7.2)
    ax2.set_xlim(-44.5, 44.5)
    ax2.set_ylim(y2_spaced[-1] - 0.65, y2_spaced[0] + 0.65)
    ax2.set_xlabel("OLS Residual: Actual − Predicted (Index Points)")
    ax2.set_title(
        "(B) Top 5 Overpriced vs. Underpriced Districts", loc="left", pad=13
    )
    ax2.text(
        0.0,
        1.015,
        "Positive = costlier than geography/scale/income predict  |  (actual vs. predicted)",
        transform=ax2.transAxes,
        fontsize=6.9,
        color=SLATE,
        style="italic",
    )

    fig.subplots_adjust(left=0.145, right=0.985, bottom=0.165, top=0.84)
    fig.savefig(out_path, dpi=300, bbox_inches="tight", pad_inches=0.06)
    plt.close(fig)


def build_fig2_fuel_subsidy(fuel_data: dict[str, Any], out_path: Path) -> None:
    """Figure 2: Weekly pump prices (2024-2026) and household spend curves."""
    weekly = fuel_data["weekly_series"]
    dates = [datetime.strptime(r["date"], "%Y-%m-%d") for r in weekly]

    def _series(key: str) -> np.ndarray:
        return np.array(
            [np.nan if r.get(key) is None else float(r[key]) for r in weekly],
            dtype=float,
        )

    latest = fuel_data["latest_prices"]
    params = fuel_data["parameters"]
    latest_dt = datetime.strptime(fuel_data["latest_date"], "%Y-%m-%d")
    latest_lbl = latest_dt.strftime("%b %Y")

    fig, (ax1, ax2) = plt.subplots(
        1,
        2,
        figsize=(10.2, 3.2),
        gridspec_kw={"width_ratios": [1.16, 1.0], "wspace": 0.25},
    )

    # Panel (A): Weekly Pump Prices
    _clean_axes(ax1, grid_axis="y")
    s_diesel = _series("diesel")
    s_diesel_em = _series("diesel_eastmsia")
    s_diesel_budi = _series("diesel_budi")
    s_ron95 = _series("ron95")
    s_budi95 = _series("ron95_budi95")

    ax1.plot(dates, s_diesel, color=CRIMSON, lw=1.45, label="Diesel Mkt (Pen.)", zorder=3)
    ax1.plot(
        dates,
        s_diesel_em,
        color=AMBER,
        lw=1.45,
        linestyle="--",
        label="Diesel Mkt (East MY)",
        zorder=4,
    )
    ax1.plot(
        dates,
        s_diesel_budi,
        color=CHARCOAL,
        lw=1.65,
        linestyle="-.",
        label=f"BUDI Diesel (RM{latest['diesel_budi']:.2f})",
        zorder=4,
    )
    ax1.plot(dates, s_ron95, color=NAVY, lw=1.55, label="RON95 Mkt", zorder=3)
    ax1.plot(
        dates,
        s_budi95,
        color=TEAL,
        lw=1.75,
        label=f"BUDI 95 (RM{latest['ron95_budi95']:.2f})",
        zorder=5,
    )

    milestone_labels = {
        "2024-06-10": ("Jun '24\nPen. Diesel", 0, "center"),
        "2025-09-30": ("Sep '25\nBUDI 95", 0, "center"),
        "2026-07-01": ("Jul '26\nEM Diesel", 4, "left"),
    }
    for m in fuel_data["milestones"]:
        mdt = datetime.strptime(m["date"], "%Y-%m-%d")
        ax1.axvline(mdt, color="#64748B", linestyle=":", linewidth=1.0, zorder=2)
        if m["date"] in milestone_labels:
            txt, dx, ha = milestone_labels[m["date"]]
            ax1.annotate(
                txt,
                xy=(mdt, 7.66),
                xytext=(dx, 0),
                textcoords="offset points",
                fontsize=6.3,
                color=SLATE,
                ha=ha,
                va="top",
                fontweight="bold",
                bbox=dict(
                    boxstyle="round,pad=0.15",
                    facecolor="white",
                    edgecolor="none",
                    alpha=0.90,
                ),
            )

    # Highlight peak Peninsular diesel price dynamically
    valid_d = np.where(~np.isnan(s_diesel))[0]
    peak_idx = int(valid_d[np.argmax(s_diesel[valid_d])])
    peak_dt = dates[peak_idx]
    peak_val = float(s_diesel[peak_idx])
    ax1.scatter([peak_dt], [peak_val], color=CRIMSON, s=22, zorder=6)
    ax1.annotate(
        f"Peak RM{peak_val:.2f}\n({peak_dt.strftime('%b %y')})",
        xy=(peak_dt, peak_val),
        xytext=(10, -14),
        textcoords="offset points",
        fontsize=6.1,
        color=CRIMSON,
        fontweight="bold",
        ha="left",
        va="top",
        arrowprops=dict(arrowstyle="-", color=CRIMSON, lw=0.75),
        bbox=dict(boxstyle="round,pad=0.14", facecolor="white", edgecolor="#FCA5A5", lw=0.55, alpha=0.92),
    )

    ax1.set_ylim(1.55, 7.85)
    ax1.set_xlim(dates[0], datetime(2027, 1, 15))
    ax1.xaxis.set_major_locator(mdates.MonthLocator(bymonth=[1, 7]))
    ax1.xaxis.set_major_formatter(mdates.DateFormatter("%b '%y"))
    ax1.yaxis.set_major_formatter(mticker.FormatStrFormatter("RM%.0f"))
    ax1.set_ylabel("Pump Price (RM / liter)")
    ax1.set_title("(A) Weekly Retail Pump Prices (2024–Dec 2026)", loc="left", pad=12)
    ax1.text(
        0.0,
        1.015,
        f"Latest ({fuel_data['latest_date']}): RON95 RM{latest['ron95']:.2f}  |  "
        f"Diesel RM{latest['diesel']:.2f}  |  BUDI 95 RM{latest['ron95_budi95']:.2f}",
        transform=ax1.transAxes,
        fontsize=6.8,
        color=SLATE,
        style="italic",
    )
    ax1.legend(loc="upper left", bbox_to_anchor=(0.01, 0.80), ncol=2, columnspacing=0.8, handlelength=1.6, fontsize=6.6)

    # Panel (B): Monthly Household Spend Curve (0–600 L/mo)
    _clean_axes(ax2, grid_axis="y")
    liters = np.linspace(0, 600, 601)
    cap = float(params["budi95_monthly_cap_l"])
    cash_aid = float(params["budi_madani_cash_rm"])
    ron95_mkt = float(latest["ron95"])
    budi95_p = float(latest["ron95_budi95"])
    diesel_em = float(latest["diesel_eastmsia"])
    diesel_budi = float(latest["diesel_budi"])

    spend_ron_mkt = ron95_mkt * liters
    spend_budi95 = np.where(
        liters <= cap,
        budi95_p * liters,
        budi95_p * cap + ron95_mkt * (liters - cap),
    )
    spend_diesel_mkt = diesel_em * liters
    spend_diesel_budi = diesel_budi * liters
    spend_diesel_cash = np.maximum(0.0, spend_diesel_mkt - cash_aid)

    ax2.plot(
        liters,
        spend_diesel_mkt,
        color=CRIMSON,
        lw=1.25,
        linestyle="--",
        alpha=0.82,
        label=f"Diesel Mkt (RM{diesel_em:.2f}/L)",
    )
    ax2.plot(
        liters,
        spend_diesel_cash,
        color=AMBER,
        lw=1.55,
        linestyle="-.",
        label=f"BUDI MADANI (−RM{cash_aid:.0f} cash)",
    )
    ax2.plot(
        liters,
        spend_ron_mkt,
        color=NAVY,
        lw=1.35,
        linestyle="--",
        label=f"RON95 Mkt (RM{ron95_mkt:.2f}/L)",
    )
    ax2.plot(
        liters,
        spend_diesel_budi,
        color=CHARCOAL,
        lw=1.7,
        label=f"EM BUDI Diesel (RM{diesel_budi:.2f}/L)",
    )
    ax2.plot(
        liters,
        spend_budi95,
        color=TEAL,
        lw=1.9,
        label=f"BUDI 95 (RM{budi95_p:.2f}, {cap:.0f} L cap)",
    )

    # Cap marker & savings bracket at 300 L
    cap_mkt_y = ron95_mkt * cap
    cap_budi_y = budi95_p * cap
    max_save = cap_mkt_y - cap_budi_y
    ax2.axvline(cap, color=TEAL, linestyle=":", linewidth=1.0, alpha=0.8, zorder=1)
    ax2.scatter([cap], [cap_budi_y], color=TEAL, s=26, zorder=6)
    ax2.annotate(
        "",
        xy=(cap, cap_budi_y),
        xytext=(cap, cap_mkt_y),
        arrowprops=dict(arrowstyle="<->", color=TEAL, lw=1.25),
    )
    ax2.annotate(
        f"{cap:.0f} L kink: RM{max_save:.0f}/mo cap",
        xy=(cap, cap_budi_y),
        xytext=(332, 345),
        fontsize=6.5,
        color=TEAL,
        fontweight="bold",
        va="center",
        ha="left",
        bbox=dict(boxstyle="round,pad=0.22", facecolor="#F0FDFA", edgecolor="#99F6E4", lw=0.7),
        arrowprops=dict(arrowstyle="->", color=TEAL, lw=0.95, connectionstyle="arc3,rad=-0.12"),
    )

    # East MY BUDI Diesel vs RM200/mo cash aid breakeven
    be_l = cash_aid / (diesel_em - diesel_budi)
    be_y = diesel_budi * be_l
    ax2.scatter([be_l], [be_y], color=AMBER, s=30, zorder=6, edgecolor="white", linewidth=0.6)
    ax2.annotate(
        f"{be_l:.1f} L breakeven\n(BUDI Diesel < RM{cash_aid:.0f} aid)",
        xy=(be_l, be_y),
        xytext=(138, 120),
        fontsize=6.4,
        color=AMBER,
        fontweight="bold",
        va="center",
        ha="left",
        bbox=dict(boxstyle="round,pad=0.22", facecolor="#FFFBEB", edgecolor="#FDE68A", lw=0.7),
        arrowprops=dict(arrowstyle="->", color=AMBER, lw=0.95, connectionstyle="arc3,rad=-0.18"),
    )

    ax2.set_xlim(0, 605)
    ax2.set_ylim(0, 2720)
    ax2.yaxis.set_major_formatter(mticker.StrMethodFormatter("RM{x:,.0f}"))
    ax2.set_xlabel("Monthly Fuel Volume (Liters / month)")
    ax2.set_ylabel("Monthly Household Spend (RM)")
    ax2.set_title(f"(B) Monthly Spend Curves ({latest_lbl} Prices)", loc="left", pad=12)
    ax2.text(
        0.0,
        1.015,
        "Exact piecewise spend under targeted pump tiers vs. float & RM200 cash aid",
        transform=ax2.transAxes,
        fontsize=6.8,
        color=SLATE,
        style="italic",
    )
    ax2.legend(loc="upper left", fontsize=6.6, handlelength=1.8, borderpad=0.35)

    fig.subplots_adjust(left=0.068, right=0.985, bottom=0.165, top=0.84)
    fig.savefig(out_path, dpi=300, bbox_inches="tight", pad_inches=0.06)
    plt.close(fig)


def build_fig3_eastmy_transport_event(
    cpi_macro: dict[str, Any], cross_store: dict[str, Any], out_path: Path
) -> None:
    """Figure 3: Post-July 2026 Transport CPI event study and cross-store index."""
    ev = cpi_macro["event_study_diesel_transport"]
    summary = ev["summary"]
    reform_dt = datetime.strptime(ev["reform_date"], "%Y-%m-%d")

    monthly = [r for r in ev["monthly"] if r["date"] >= "2025-01-01"]
    dates = [datetime.strptime(r["date"], "%Y-%m-%d") for r in monthly]
    sbh = np.array([float(r["sabah_transport_yoy"]) for r in monthly])
    swk = np.array([float(r["sarawak_transport_yoy"]) for r in monthly])
    lbn = np.array([float(r["labuan_transport_yoy"]) for r in monthly])
    pen = np.array([float(r["peninsular_transport_yoy"]) for r in monthly])

    fig, (ax1, ax2) = plt.subplots(
        1,
        2,
        figsize=(10.2, 3.2),
        gridspec_kw={"width_ratios": [1.24, 0.92], "wspace": 0.36},
    )

    # Panel (A): Transport CPI YoY Event Study
    _clean_axes(ax1, grid_axis="y")
    post_end = datetime(2026, 11, 20)
    ax1.axvspan(reform_dt, post_end, color="#FEF3C7", alpha=0.58, zorder=0, label="_nolegend_")
    ax1.axvline(reform_dt, color=CRIMSON, linestyle="--", linewidth=1.1, zorder=2)
    ax1.axhline(0.0, color="#94A3B8", linestyle="-", linewidth=0.75, zorder=1)

    ax1.plot(dates, sbh, color=CRIMSON, lw=2.0, marker="o", ms=3.4, label="Sabah", zorder=5)
    ax1.plot(dates, lbn, color=AMBER, lw=1.4, linestyle="--", label="W.P. Labuan", zorder=4)
    ax1.plot(dates, swk, color=TEAL, lw=1.45, linestyle="-.", label="Sarawak", zorder=4)
    ax1.plot(dates, pen, color=NAVY, lw=1.55, label="Peninsular Avg", zorder=3)

    peak_dt = datetime.strptime(summary["sabah_peak_date"], "%Y-%m-%d")
    peak_y = float(summary["sabah_peak_yoy"])
    ax1.scatter([peak_dt], [peak_y], color=CRIMSON, s=42, edgecolor="white", linewidth=0.9, zorder=6)
    ax1.annotate(
        f"Sabah Peak\n+{peak_y:.1f}% ({peak_dt.strftime('%b %y')})",
        xy=(peak_dt, peak_y),
        xytext=(-68, 4),
        textcoords="offset points",
        fontsize=6.6,
        color=CRIMSON,
        fontweight="bold",
        ha="right",
        va="center",
        arrowprops=dict(arrowstyle="->", color=CRIMSON, lw=0.9),
        bbox=dict(boxstyle="round,pad=0.2", facecolor="white", edgecolor="#FCA5A5", lw=0.65),
    )

    ax1.text(
        reform_dt,
        7.85,
        " Jul 2026\n EM Reform",
        fontsize=6.2,
        color=CRIMSON,
        fontweight="bold",
        va="top",
        ha="left",
    )

    # DiD summary pill in open bottom-right space (below post-reform lines)
    did_sbh = float(summary["did_sabah_vs_peninsular_pp"])
    did_em = float(summary["did_east_vs_peninsular_pp"])
    ax1.text(
        0.985,
        0.045,
        f"DiD (Jul–Nov vs. Jan–Jun '26)\n"
        f"Sabah vs. Pen.: {did_sbh:+.2f} pp\n"
        f"East MY vs. Pen.: {did_em:+.2f} pp",
        transform=ax1.transAxes,
        fontsize=6.2,
        color=NAVY,
        va="bottom",
        ha="right",
        bbox=dict(boxstyle="round,pad=0.28", facecolor="#EEF4FA", edgecolor=RULE, lw=0.7, alpha=0.96),
    )

    ax1.set_ylim(-2.6, 8.2)
    ax1.set_xlim(datetime(2024, 12, 20), post_end)
    ax1.xaxis.set_major_locator(mdates.MonthLocator(interval=3))
    ax1.xaxis.set_major_formatter(mdates.DateFormatter("%b '%y"))
    ax1.yaxis.set_major_formatter(mticker.FormatStrFormatter("%+.0f%%"))
    ax1.set_ylabel("Transport CPI YoY (Div. 07, %)")
    ax1.set_title("(A) Transport CPI YoY Event Study (2025–Nov 2026)", loc="left", pad=12)
    ax1.text(
        0.0,
        1.015,
        f"Post-reform mean: Sabah +{summary['sabah_post_mean_yoy']:.2f}% vs. "
        f"Pen. +{summary['peninsular_post_mean_yoy']:.2f}%  |  Shaded = post-July 2026",
        transform=ax1.transAxes,
        fontsize=6.7,
        color=SLATE,
        style="italic",
    )
    ax1.legend(loc="upper left", ncol=2, columnspacing=0.9, handlelength=1.8, fontsize=6.9)

    # Panel (B): Cross-Store Format Price Index (diverging around 100.0)
    _clean_axes(ax2, grid_axis="x")
    formats = sorted(
        cross_store["format_summary"], key=lambda r: float(r["avg_relative_price_index"])
    )
    y2 = np.arange(len(formats))
    indices = np.array([float(r["avg_relative_price_index"]) for r in formats])
    diffs = indices - 100.0

    def _bar_color(idx_val: float) -> str:
        if idx_val < 98.0:
            return TEAL
        if idx_val < 100.0:
            return NAVY
        if idx_val < 105.0:
            return AMBER
        return CRIMSON

    bar_colors = [_bar_color(v) for v in indices]
    ax2.barh(y2, diffs, left=100.0, height=0.58, color=bar_colors, alpha=0.92, zorder=3)
    ax2.axvline(100.0, color=NAVY, linestyle="--", linewidth=1.1, zorder=4)

    for yv, r, idx_val, diff in zip(y2, formats, indices, diffs):
        n_prem = int(r["n_premises"])
        col = _bar_color(idx_val)
        if diff < 0:
            ax2.text(
                idx_val - 0.55,
                yv,
                f"{idx_val:.1f}  ({diff:+.1f}%)",
                va="center",
                ha="right",
                fontsize=6.9,
                fontweight="bold",
                color=col,
            )
            ax2.text(
                100.65,
                yv,
                f"n={n_prem:,}",
                va="center",
                ha="left",
                fontsize=6.3,
                color=MUTED,
            )
        else:
            ax2.text(
                idx_val + 0.55,
                yv,
                f"{idx_val:.1f}  ({diff:+.1f}%)",
                va="center",
                ha="left",
                fontsize=6.9,
                fontweight="bold",
                color=col,
            )
            ax2.text(
                99.35,
                yv,
                f"n={n_prem:,}",
                va="center",
                ha="right",
                fontsize=6.3,
                color=MUTED,
            )

    label_clean = {
        "Pasar Raya / Supermarket": "Supermarket",
        "Hypermarket": "Hypermarket",
        "Pasar Mini": "Pasar Mini",
        "Kedai Runcit": "Kedai Runcit",
        "Pasar Basah": "Pasar Basah",
    }
    ax2.set_yticks(y2)
    ax2.set_yticklabels([label_clean.get(r["premise_type"], r["premise_type"]) for r in formats], fontsize=7.8)
    ax2.set_ylim(len(formats) - 0.38, -0.78)
    ax2.set_xlim(79.5, 121.0)
    ax2.set_xticks([85, 90, 95, 100, 105, 110, 115])
    ax2.text(
        100.0,
        -0.46,
        "Nat. Median = 100",
        ha="center",
        va="bottom",
        fontsize=6.2,
        color=NAVY,
        fontweight="bold",
        bbox=dict(boxstyle="round,pad=0.12", facecolor="white", edgecolor="none", alpha=0.9),
    )
    ax2.set_xlabel("Avg. Relative Price Index (Anchored at 100.0)")
    ax2.set_title("(B) Cross-Store Format Index (30 Staples)", loc="left", pad=12)
    n_items = formats[0]["n_items_covered"]
    spread = indices[-1] - indices[0]
    ax2.text(
        0.0,
        1.015,
        f"Spread: {spread:.1f} pts ({n_items} items, PriceCatcher 30-day window)",
        transform=ax2.transAxes,
        fontsize=6.7,
        color=SLATE,
        style="italic",
    )

    fig.subplots_adjust(left=0.068, right=0.985, bottom=0.165, top=0.84)
    fig.savefig(out_path, dpi=300, bbox_inches="tight", pad_inches=0.06)
    plt.close(fig)


def generate_all_figures() -> list[Path]:
    _apply_style()
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)

    district_macro = _load_json("district_macro.json")
    fuel_subsidy = _load_json("fuel_subsidy.json")
    cpi_macro = _load_json("cpi_macro.json")
    cross_store = _load_json("cross_store.json")

    outputs = [
        FIGURES_DIR / "fig1_spatial_ols.png",
        FIGURES_DIR / "fig2_fuel_subsidy_policy.png",
        FIGURES_DIR / "fig3_eastmy_transport_event.png",
    ]
    build_fig1_spatial_ols(district_macro, outputs[0])
    build_fig2_fuel_subsidy(fuel_subsidy, outputs[1])
    build_fig3_eastmy_transport_event(cpi_macro, cross_store, outputs[2])
    return outputs


def main() -> None:
    outputs = generate_all_figures()
    for p in outputs:
        print(f"Wrote {p.relative_to(PROJECT_ROOT)} ({p.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
