# Malaysian Cost-of-Living & Fuel Subsidy Analytics Lab

[![Live Dashboard](https://img.shields.io/badge/Live%20Dashboard-GitHub%20Pages-0f766e?style=flat-square&logo=githubpages)](https://panlymi.github.io/malaysia-cost-of-living-lab/)
[![Policy Brief PDF](https://img.shields.io/badge/Policy%20Brief-2--Page%20PDF-B22222?style=flat-square&logo=adobeacrobatreader&logoColor=white)](report/policy_brief.pdf)
[![LaTeX Source](https://img.shields.io/badge/LaTeX-Overleaf%20Source-008080?style=flat-square&logo=latex&logoColor=white)](report/policy_brief.tex)
[![RSS Alert Feed](https://img.shields.io/badge/RSS%20Feed-Spike%20Alerts-ea580c?style=flat-square&logo=rss&logoColor=white)](https://panlymi.github.io/malaysia-cost-of-living-lab/alerts.xml)
[![Refresh Data](https://github.com/panlymi/malaysia-cost-of-living-lab/actions/workflows/refresh-data.yml/badge.svg)](https://github.com/panlymi/malaysia-cost-of-living-lab/actions/workflows/refresh-data.yml)
[![Deploy Pages](https://github.com/panlymi/malaysia-cost-of-living-lab/actions/workflows/deploy-pages.yml/badge.svg)](https://github.com/panlymi/malaysia-cost-of-living-lab/actions/workflows/deploy-pages.yml)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-2563eb?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-64748b?style=flat-square)](LICENSE)

An automated, open-data policy & retail analytics platform examining **spatial grocery cost disparities**, **multivariate HC3-robust price determinants**, **official DOSM inflation & East Malaysia diesel event-study dynamics**, **targeted fuel subsidy reforms (BUDI 95 & East Malaysia BUDI Diesel)**, and **monsoon-adjusted local staple price-spike surveillance** across Malaysia.

Built by **Muhammad Fadzly Haqimi Eliyas** (Management Mathematics & Business Economics, Universiti Teknologi MARA — UiTM) using live public datasets from **DOSM / OpenDOSM**, **KPDN PriceCatcher**, and **data.gov.my**.

> **Live Dashboard:** <https://panlymi.github.io/malaysia-cost-of-living-lab/> · **2-Page Research Brief:** [report/policy_brief.pdf](report/policy_brief.pdf) · **RSS Alerts:** <https://panlymi.github.io/malaysia-cost-of-living-lab/alerts.xml>

---

## Live Snapshot Highlights (v2.0)

<!-- LIVE_METRICS_START -->
*Verified live snapshot generated **`2026-12-20T18:29:55Z`** (PriceCatcher `2026-11` + `2026-12`, YoY benchmark `2025-11` + `2025-12`; DOSM CPI `2026-11-01`; Fuel `2026-12-17`).*

| Metric | Verified Live Value |
| --- | --- |
| **PriceCatcher Panel** | **2,930,477** raw rows → **2,930,028** clean (**449** quarantined outliers; e.g., Halia Basah Tua RM 6,049.00 vs RM 7.90 = `765.7×`) |
| **Spatial, GeoJSON & Macro Coverage** | **135** qualifying districts (`≥10/15` basket items), **2,139** active premises · GeoJSON **135/135 (100.0%)** matched (160 polygons, 6 aliases normalized, 3-dp coords, `620.4 KB`) · HIES **100.00%** · Pop 2026 **100.00%** · GDP 2020 **98.91%** |
| **15-Staple Matched Basket** | National median **RM 156.22** — Priciest: Nabawan, Sabah (`130.98`, RM 204.61), Limbang, Sarawak (`130.83`, RM 204.38), Subis, Sarawak (`122.60`, RM 191.53); Cheapest: Pendang, Kedah (`89.76`, RM 140.22), Perak Tengah, Perak (`91.24`, RM 142.54), Bagan Datuk, Perak (`91.71`, RM 143.28) |
| **Local Store Basket Optimizer** | **1,233** ranked stores across **135** districts (up to 12/district, `items_covered ≥ 4`, coverage-aware `≥60%` client-side ranking) |
| **Bivariate Macro Correlations** | Real GDP/capita 2020 `ρ = -0.207` (`p = 0.016`, `n = 134`) · Poverty 2024 `r = +0.162` (`p = 0.064`, `n = 131`) · Median Income 2024 `r = -0.110` (`p = 0.206`, `n = 135`) · Gini 2024 `r = +0.059` (`p = 0.496`, `n = 135`) |
| **Cross-Store Format Index** *(30 staples)* | Hypermarket **`90.44`** (`-6.01%`) · Supermarket **`97.30`** (`-1.89%`) · Pasar Mini **`103.50`** (`+1.11%`) · Kedai Runcit **`108.38`** (`+4.60%`) · Pasar Basah **`109.29`** (`+3.82%`) |
| **Official DOSM CPI** *(standalone, Nov 2026)* | Headline **+1.85% YoY** · Core **+1.63%** · Food **+1.76%** · Transport **+2.96%** · State YoY: Johor **+2.7%** to Sarawak **+0.4%** (Sabah Transport **+5.1%**) |
| **East MY Diesel → Transport CPI DiD** | `pre`: `2026-01`–`2026-06` vs `post`: `2026-07`–`2026-11` — Sabah **2.78%** → **5.04%** (**peak +6.70%** in Oct 2026); Sarawak post **2.00%**; Labuan post **2.22%**; Peninsular **1.70%** → **2.18%** · **DiD Sabah vs Pen `+1.78 pp`** · **DiD East MY vs Pen `+1.22 pp`** |
| **Fuel Subsidy Policy** *(17 Dec 2026)* | RON95 market **RM 3.37** vs BUDI 95 **RM 1.99** (**RM 414.00/mo** saved at 300 L; vs **RM 183.00/mo** at Sep 30, 2025 RM 2.60 launch) · Diesel Pen/EM **RM 4.22** vs BUDI Diesel **RM 2.10** (SKDS **RM 2.15**) · Cash-aid vs pump breakeven **94.34 L/mo** |
| **Monsoon-Adjusted Spike Alerts** *(`2026-12-14`–`2026-12-20`)* | **345** alerts (**56 CRITICAL**, **79 HIGH**, **210 WATCH**) across 60 staples × 113 districts → **216 `ABNORMAL_SHOCK`**, **124 `MONSOON_SEASONAL`**, **5 `NO_PRIOR_BENCHMARK`** (vs Dec 2025) · **50** CRITICAL/HIGH items in `web/alerts.xml` |
| **Automated Verification** | **74/74 passed** offline `pytest` suite (`test_ingest.py` + `test_analytics.py` + `test_schema_contract.py`) · strict JSON (`allow_nan=False`) · zero `innerHTML` · 2-page A4 PDF compiled cleanly |
<!-- LIVE_METRICS_END -->

### Multivariate Spatial OLS (HC3-Robust, `n = 135`)

Model: `basket_index ~ is_east_malaysia + ln(population_2026_k) + ln(income_median_2024) + gini_2024`  
Fit: **`R² = 0.3366`** · **`Adj R² = 0.3161`** · **`F = 16.49`** (`p < 0.0001`) · **MacKinnon & White (1985) HC3 SEs**

| Term | β | SE (HC3) | t-stat | p-value | Sig. |
| --- | ---: | ---: | ---: | ---: | :---: |
| Intercept | `+51.1965` | `14.0846` | `3.635` | `0.000399` | `***` |
| `is_east_malaysia` (Sabah/Sarawak/Labuan) | `+5.7231` | `1.4025` | `4.081` | `0.000078` | `***` |
| `ln(population_2026_k)` | `-2.7080` | `0.7839` | `-3.455` | `0.000744` | `***` |
| `ln(income_median_2024)` | `+6.9090` | `1.7169` | `4.024` | `0.000097` | `***` |
| `gini_2024` | `+13.2327` | `12.9702` | `1.020` | `0.309512` | n.s. |

> **Simpson's Paradox flip:** Raw bivariate median income correlates *negatively* with basket cost (`r = -0.110, p = 0.2062`). Controlling for East Malaysia freight/geography (`+5.72***`) and district population scale (`-2.71***`) flips median income to strongly *positive* (`+6.91***`, `p = 0.000097`).
>
> - **Top 5 overpriced residuals** *(actual vs. predicted)*: Limbang, Sarawak (`+21.82`; 130.83 vs 109.01), Nabawan, Sabah (`+21.34`; 130.98 vs 109.64), Subis, Sarawak (`+13.40`; 122.60 vs 109.20), Jelebu, Negeri Sembilan (`+13.32`; 114.94 vs 101.62), Sebauh, Sarawak (`+12.60`; 122.40 vs 109.80).
> - **Top 5 underpriced residuals** *(actual vs. predicted)*: Tanjung Manis, Sarawak (`-14.61`; 97.70 vs 112.31), Maradong, Sarawak (`-13.61`; 95.41 vs 109.02), Sarikei, Sarawak (`-12.06`; 97.61 vs 109.67), Pendang, Kedah (`-11.75`; 89.76 vs 101.51), Kota Kinabalu, Sabah (`-10.84`; 94.58 vs 105.42).

---

## Key Visuals

*All charts below are generated reproducibly from `web/data/*.json` via `src/mycol/generate_policy_brief.py` (300 DPI Matplotlib) and compiled into the [2-page Policy Brief PDF](report/policy_brief.pdf).*

![HC3 Multivariate Spatial OLS Coefficients and Top Residuals](figures/fig1_spatial_ols.png)
*Figure 1 — (A) HC3-robust multivariate OLS 95% confidence intervals showing East Malaysia freight premium and Simpson's Paradox reversal on median income; (B) Top 5 overpriced and underpriced district residuals relative to model predictions.*

![East Malaysia Diesel to Transport CPI Event Study and Cross-Store Format Index](figures/fig3_eastmy_transport_event.png)
*Figure 3 — (A) Post-July 2026 Transport CPI (COICOP 07) YoY event study highlighting Sabah's +6.70% peak (Oct 2026) and +1.78 pp DiD vs. Peninsular Malaysia; (B) 30-staple cross-store format price index from Hypermarket (90.44) to Pasar Basah (109.29).*

*Also included in the PDF brief:* [Figure 2 — Weekly Fuel Pump Prices & Household Spend Curves (`figures/fig2_fuel_subsidy_policy.png`)](figures/fig2_fuel_subsidy_policy.png).

---

## Interactive Dashboard Tools (v2.0)

| Tab | Analytical Focus | Interactive Features |
| --- | --- | --- |
| **1. Grocery Gaps & Macro** | Spatial cost-of-living, regression & local shopping | **District Choropleth Map** (6 metrics, `All Malaysia`/`Peninsular`/`Sabah & Sarawak` bounds, click-to-store-finder); **Cheapest Store in My District** Basket Optimizer (custom 15-staple toggles, `All 15`/`Fresh Market`/`Dry & Pantry` presets, coverage-aware Top 5 ranking); **HC3 Multivariate OLS** panel & clickable residual leaders; Cross-Store Format Index & 30-item explorer; sortable **District CSV Export** |
| **2. Official CPI Trends** | Macroeconomic inflation *(strictly separated from PriceCatcher)* | Headline, Core, Food & Beverages, and Transport time series (2018–present, YoY % or `2010=100` Index); **East MY Diesel → Transport CPI Event Study** dual-axis chart & DiD summary strip; COICOP 13-division breakdown; 16-state YoY bar & 36-month trend viewer |
| **3. Fuel Subsidy Lab** | Interactive household policy simulator | **Commute-to-Liters Helper** (7 vehicle presets incl. Bezza/Myvi/City/X50/Hilux/D-Max/Custom, `km/day` → `L/mo` with cap/breakeven guidance & one-click apply); RON95 **BUDI 95** (300 L/mo cap, RM 1.99 vs. market) and East MY **BUDI Diesel** (RM 2.10 pump tier vs. RM 200/mo cash aid vs. RM 2.15 SKDS); kinked 0–600 L/mo spend curve; live weekly pump history; district income burden linker |
| **4. Local Spike Alerts** | High-frequency monsoon-adjusted surveillance | Rolling 7d vs. 30d Modified Z-score alerts (`CRITICAL` / `HIGH` / `WATCH`) with **YoY Seasonality badges & filter pills** (`ABNORMAL_SHOCK`, `MONSOON_SEASONAL`, `NO_PRIOR_BENCHMARK`); **RSS 2.0 Feed** pill (`alerts.xml`); **Alert CSV Export**; cheapest-local-premise switching savings; collapsible **Quarantined Outliers Audit Log** |

*Cross-cutting UX:* **Shareable URL State** (`Share View` button persists active `tab`, `metric`, `district`, `state`, `fuel`, `region`, `liters`, `scenario`, `severity`, and `seasonality` via query params), RFC-4180 UTF-8 BOM CSV exports respecting active filters/sort order, and light/dark theme support.

---

## Architecture

```mermaid
flowchart LR
    subgraph Sources["Public Malaysian Open Data"]
        A1["OpenDOSM API (CPI, HIES, GDP)"]
        A2["DOSM Storage & GitHub (Pop Parquet, District GeoJSON)"]
        A3["data.gov.my (Fuel Prices API)"]
        A4["KPDN PriceCatcher (Live 2m + Prior-Year 2m Parquet)"]
    end

    subgraph Pipeline["Python ETL, Analytics & Report (src/mycol)"]
        B1["ingest.py (Retry, Hygiene, Fallback)"]
        B2["crosswalk.py (50-Entry Map + 6 GeoJSON Aliases)"]
        B3["build_snapshots.py (OLS, DiD, Store Opt, YoY Alerts, RSS)"]
        B4["generate_policy_brief.py (300 DPI Figures)"]
    end

    subgraph Outputs["Generated Artifacts"]
        C1["web/data/*.json + malaysia_districts.geojson"]
        C2["web/alerts.xml + reports/anomaly_digest.md"]
        C3["figures/*.png + report/policy_brief.pdf"]
    end

    subgraph Delivery["GitHub Actions & Pages"]
        D1["refresh-data.yml (Daily 06:00 UTC + Optional Webhook)"]
        D2["deploy-pages.yml (Zero-Build Static)"]
        D3["Interactive Dashboard (Apache ECharts 5)"]
    end

    A1 --> B1
    A2 --> B1
    A3 --> B1
    A4 --> B1
    B1 --> B2
    B2 --> B3
    B3 --> C1
    B3 --> C2
    C1 --> B4
    B4 --> C3
    D1 --> B1
    C1 --> D2
    C2 --> D2
    D2 --> D3
```

---

## Methodological Separation (DOSM Guidance)

This lab **never blends raw KPDN PriceCatcher retail prices into official DOSM CPI inflation rates**. See [METHODOLOGY.md](METHODOLOGY.md) for full equations (including HC3 OLS, DiD event study, YoY seasonality rules, store optimizer scoring, 50-entry crosswalk, and GeoJSON alias table).

| Dimension | Official DOSM CPI | KPDN PriceCatcher |
| --- | --- | --- |
| **Purpose** | Expenditure-weighted inflation over time | High-frequency spatial dispersion, store ranking & spike monitoring |
| **Weighting** | Official COICOP 2018 weights (`2010=100`) | Unweighted spot shelf prices across SKUs |
| **Coverage** | National & 16 states/federal territories | Premise-level observations across 135 qualifying districts |
| **Dashboard Scope** | Tab 2 (*Official CPI Trends* & DiD Event Study) | Tab 1 (*Grocery Gaps, Map & Store Finder*) & Tab 4 (*Alerts & RSS*) |

---

## Quickstart (Local Development)

Requires **Python 3.11+**, [`uv`](https://docs.astral.sh/uv/), and optionally [Tectonic](https://tectonic-typesetting.github.io/) (or Overleaf) to recompile the LaTeX PDF.

```bash
# 1. Clone the repository
git clone https://github.com/panlymi/malaysia-cost-of-living-lab.git
cd malaysia-cost-of-living-lab

# 2. Install runtime and dev dependencies (add --extra report for Matplotlib figures)
uv sync --extra dev --extra report

# 3. Run the offline unit & schema-contract test suite (74 tests)
uv run pytest -v

# 4. Fetch live data & rebuild web/data/*.json, GeoJSON, web/alerts.xml & anomaly digest
uv run python -m mycol.build_snapshots

# 5. (Optional) Regenerate 300 DPI brief figures & compile the 2-page A4 PDF
uv run python -m mycol.generate_policy_brief
cd report && tectonic policy_brief.tex && cd ..

# 6. Serve the static dashboard locally
python -m http.server 8765 --directory web
```

Open `http://127.0.0.1:8765` in your browser. All JSON, GeoJSON, and RSS paths are relative so the exact same static bundle runs locally and on GitHub Pages.

---

## Automated Daily Refresh, Deployment & Optional Webhook Alerts

- **[`refresh-data.yml`](.github/workflows/refresh-data.yml)**: Runs daily at **06:00 UTC (14:00 MYT)** and on manual `workflow_dispatch`. It runs `uv run pytest -v`, executes `uv run python -m mycol.build_snapshots`, optionally dispatches a Discord/Slack webhook summary, appends `reports/anomaly_digest.md` to the GitHub Actions Step Summary, and commits changed artifacts (`web/data/*.json`, `web/data/malaysia_districts.geojson`, `web/alerts.xml`, and `reports/anomaly_digest.md`).
- **[`deploy-pages.yml`](.github/workflows/deploy-pages.yml)**: Deploys `web/` (including `index.html`, `alerts.xml`, `web/data/*.json`, and `malaysia_districts.geojson`) to GitHub Pages whenever `web/**` changes on `main`, on manual dispatch, or automatically after `Refresh Data` succeeds via `workflow_run`.
- **Optional Discord / Slack Webhook Setup (`ALERT_WEBHOOK_URL`):**
  1. Go to **GitHub Repository → Settings → Secrets and variables → Actions → New repository secret**.
  2. Name: `ALERT_WEBHOOK_URL`; Value: your Discord or Slack incoming webhook URL.
  3. On every daily run, the workflow posts a concise digest (total/CRITICAL/HIGH/WATCH/abnormal-shock/monsoon-seasonal counts, top 5 spikes, live `?tab=alerts` link, and `alerts.xml` link) using both `content` (Discord) and `text` (Slack). When unset, the step skips cleanly; HTTP/network hiccups emit a warning without failing data refresh.

---

## Repository Structure

```text
malaysia-cost-of-living-lab/
├── .github/workflows/
│   ├── refresh-data.yml            # Daily ETL, tests, webhook, digest & auto-commit
│   └── deploy-pages.yml            # Zero-build GitHub Pages static deployment
├── src/mycol/
│   ├── config.py                   # API URLs, basket SKUs, COICOP & fuel parameters
│   ├── crosswalk.py                # 50-entry PriceCatcher → OpenDOSM district map
│   ├── ingest.py                   # OpenDOSM/KPDN/GeoJSON/prior-year ETL with fallbacks
│   ├── analytics.py                # Basket index, HC3 OLS, DiD event study, GeoJSON & store optimizer
│   ├── anomalies.py                # Modified Z-score spikes, YoY seasonality, digest & RSS 2.0
│   ├── build_snapshots.py          # End-to-end snapshot & feed builder
│   └── generate_policy_brief.py    # 300 DPI Matplotlib figure generator (reads web/data/*.json)
├── tests/                          # 74 offline pytest unit & schema-contract tests
├── web/                            # Zero-build static dashboard (HTML/CSS/JS + ECharts 5)
│   ├── alerts.xml                  # Static RSS 2.0 feed (top 50 CRITICAL/HIGH alerts)
│   ├── store-finder.js             # Client-side Cheapest Store Basket Optimizer
│   └── data/                       # 7 committed JSON snapshots + malaysia_districts.geojson
├── figures/                        # 300 DPI policy brief figures (PNG)
├── report/
│   ├── policy_brief.tex            # Overleaf- & Tectonic-compatible 2-page A4 LaTeX source
│   └── policy_brief.pdf            # Compiled 2-page research brief (968.1 KB)
├── reports/
│   └── anomaly_digest.md           # Latest automated staple spike summary
├── METHODOLOGY.md                  # Equations, crosswalk, GeoJSON aliases & hygiene rules
├── pyproject.toml                  # uv / Python package config (dev & report extras)
├── LICENSE                         # MIT License
└── README.md
```

---

## Data Attribution & License

Open public datasets are sourced with attribution from:

- **Department of Statistics Malaysia (DOSM) / OpenDOSM** — CPI (`cpi_headline`, `cpi_core`, `cpi_state_inflation`), HIES (`hh_income_*`, `hh_inequality_*`, `hh_poverty_district`), Real GDP (`gdp_*_real_supply`), District Population (`population_district.parquet`), and District Boundaries (`dosm-malaysia/data-open` `administrative_2_district.geojson`).
- **Ministry of Domestic Trade and Cost of Living (KPDN)** — PriceCatcher daily retail monitoring files (current and prior-year mirrors) and premise/item lookups via `storage.data.gov.my/pricecatcher/`.
- **data.gov.my** — Weekly retail fuel price series (`fuelprice`).

Code and documentation are released under the [MIT License](LICENSE) © 2026 **Muhammad Fadzly Haqimi Eliyas**. Underlying public datasets remain subject to Malaysia's Open Government Data terms.
