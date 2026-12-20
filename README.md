# Malaysian Cost-of-Living & Fuel Subsidy Analytics Lab

[![Live Dashboard](https://img.shields.io/badge/Live%20Dashboard-GitHub%20Pages-0f766e?style=flat-square&logo=githubpages)](https://panlymi.github.io/malaysia-cost-of-living-lab/)
[![Refresh Data](https://github.com/panlymi/malaysia-cost-of-living-lab/actions/workflows/refresh-data.yml/badge.svg)](https://github.com/panlymi/malaysia-cost-of-living-lab/actions/workflows/refresh-data.yml)
[![Deploy Pages](https://github.com/panlymi/malaysia-cost-of-living-lab/actions/workflows/deploy-pages.yml/badge.svg)](https://github.com/panlymi/malaysia-cost-of-living-lab/actions/workflows/deploy-pages.yml)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-2563eb?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-64748b?style=flat-square)](LICENSE)

An automated, open-data policy & retail analytics platform examining **spatial grocery cost disparities**, **official DOSM inflation trends**, **targeted fuel subsidy reforms (BUDI 95 & East Malaysia BUDI Diesel)**, and **automated local staple price-spike surveillance** across Malaysia.

Built by **Muhammad Fadzly Haqimi Eliyas** (Universiti Teknologi MARA — UiTM) using live public datasets from **DOSM / OpenDOSM**, **KPDN PriceCatcher**, and **data.gov.my**.

> **Live Dashboard:** <https://panlymi.github.io/malaysia-cost-of-living-lab/>

---

## Live Snapshot Highlights

<!-- LIVE_METRICS_START -->
*Verified live snapshot as of **20 Dec 2026** (PriceCatcher `2026-11` + `2026-12`; DOSM CPI `2026-11-01`; Fuel `2026-12-17`).*

| Metric | Verified Live Value |
| --- | --- |
| **PriceCatcher Panel** | **2,930,477** raw rows → **2,930,028** clean (**449** quarantined outliers; e.g., Halia Basah Tua RM 6,049.00 vs RM 7.90 = 765.7×) |
| **Spatial & Macro Coverage** | **135** qualifying districts (`≥10/15` basket items), **2,139** active premises · HIES **100.00%** · Pop 2026 **100.00%** · GDP 2020 **98.91%** (`W.P. Putrajaya` & `Sabah/Membakut` null in DOSM) |
| **15-Staple Matched Basket** | National median **RM 156.22** — Priciest: Sabah/Nabawan (`130.98`, RM 204.61), Sarawak/Limbang (`130.83`, RM 204.38), Sarawak/Subis (`122.60`); Cheapest: Kedah/Pendang (`89.76`, RM 140.22), Perak/Perak Tengah (`91.24`), Perak/Bagan Datuk (`91.71`) |
| **Macro Correlations vs. Index** | Real GDP/capita 2020 `ρ = -0.207` (`p = 0.016`, `n = 134`) · Poverty 2024 `r = +0.162` (`p = 0.064`, `n = 131`) · Median Income 2024 `r = -0.110` (`p = 0.206`, `n = 135`) · Gini 2024 `r = +0.059` (`p = 0.496`, `n = 135`) |
| **Cross-Store Format Index** *(30 staples, 30/30 formats)* | Hypermarket **`90.44`** (-6.01% median) · Supermarket **`97.30`** (-1.89%) · Pasar Mini **`103.50`** (+1.11%) · Kedai Runcit **`108.38`** (+4.60%) · Pasar Basah **`109.29`** (+3.82%) |
| **Official DOSM CPI** *(standalone, Nov 2026)* | Headline **+1.85% YoY** · Core **+1.63%** · Food **+1.76%** · Transport **+2.96%** · State YoY: Johor **+2.7%** to Sarawak **+0.4%** (Sabah Transport **+5.1%**) |
| **Fuel Subsidy Policy** *(17 Dec 2026)* | RON95 market **RM 3.37** vs BUDI 95 **RM 1.99** (**RM 414.00/mo** saved at 300 L; up from **RM 183.00/mo** at Sep 30, 2025 RM 2.60 launch) · Diesel Pen/EM **RM 4.22** vs BUDI Diesel **RM 2.10** (SKDS **RM 2.15**) · East MY 4×4 (220 L): **RM 462.00** pump tier vs **RM 728.40** cash aid (breakeven **94.34 L/mo**) |
| **Local Staple Spike Alerts** *(`2026-12-14`–`2026-12-20` vs prior 30d)* | **345** alerts (**56 CRITICAL**, **79 HIGH**, **210 WATCH**) across 60 staples × 113 districts (e.g., Putrajaya & Hulu Terengganu Kangkung RM 10.00; Kunak Halia Basah Tua RM 11.60 vs RM 6.50 cheapest local store) |
| **Verification** | **62 passed** offline `pytest` unit tests (`test_ingest.py` + `test_analytics.py`) · strict JSON (`allow_nan=False`) · zero `innerHTML` |
<!-- LIVE_METRICS_END -->

---

## What the Dashboard Covers

| Tab | Analytical Focus | Key Features |
| --- | --- | --- |
| **1. Grocery Gaps & Macro** | Spatial cost-of-living & socio-economic dispersion | Matched-item 15-staple spatial basket index across districts paired with HIES 2024 median income, Gini inequality, absolute poverty, and 2020 real GDP/capita; OLS regression & Spearman ρ; Cross-Store Format Index & 30-item explorer; sortable/responsive district table |
| **2. Official CPI Trends** | Macroeconomic inflation (strictly separated from PriceCatcher) | Headline, Core, Food & Beverages, and Transport time series (2018–present) in YoY % or Index (`2010=100`); Sep 2025 BUDI 95 & Jul 2026 East MY Diesel markers; COICOP 13-division comparison; 16-state YoY bar & 36-month trend viewer |
| **3. Fuel Subsidy Lab** | Interactive household policy simulator | Post-Sep 2025 **RON95 BUDI 95** (300 L/mo cap, RM 1.99 vs. market) and Jul 2026 **East Malaysia BUDI Diesel** (RM 2.10 pump tier vs. RM 200/mo BUDI MADANI cash aid vs. RM 2.15 SKDS); kinked 0–600 L/mo spend curve; live weekly pump history; 6 household archetypes; district income burden linker |
| **4. Local Spike Alerts** | High-frequency staple anomaly monitoring | Rolling 7-day vs. 30-day district baseline detector using Modified Z-score with a 5% national-median scale floor (`CRITICAL` / `HIGH` / `WATCH`), cheapest-nearby premise switching savings, and a collapsible **Quarantined Outliers Audit Log** |

---

## Architecture

```mermaid
flowchart LR
    subgraph Sources["Public Malaysian Open Data"]
        A1["OpenDOSM API (CPI, HIES, GDP)"]
        A2["DOSM Storage (Population Parquet)"]
        A3["data.gov.my (Fuel Prices API)"]
        A4["KPDN PriceCatcher (Monthly Parquet)"]
    end

    subgraph Pipeline["Python ETL & Analytics (src/mycol)"]
        B1["ingest.py (Retry, Hygiene, Fallback)"]
        B2["crosswalk.py (50-Entry District Map)"]
        B3["build_snapshots.py (Indices, Correlations, Anomalies)"]
    end

    subgraph Outputs["Committed Artifacts"]
        C1["web/data/*.json (Live Snapshots)"]
        C2["reports/anomaly_digest.md"]
    end

    subgraph Delivery["GitHub Actions & Pages"]
        D1["refresh-data.yml (Daily 06:00 UTC)"]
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
    D1 --> B1
    C1 --> D2
    D2 --> D3
```

---

## Methodological Separation (DOSM Guidance)

This lab **never blends raw KPDN PriceCatcher retail prices into official DOSM CPI inflation rates**. See [METHODOLOGY.md](METHODOLOGY.md) for complete equations, the 50-entry district crosswalk, outlier quarantine rules, and fuel subsidy policy math.

| Dimension | Official DOSM CPI | KPDN PriceCatcher |
| --- | --- | --- |
| **Purpose** | Expenditure-weighted inflation over time | High-frequency spatial dispersion & spike monitoring |
| **Weighting** | Official COICOP 2018 weights (`2010=100`) | Unweighted spot shelf prices across SKUs |
| **Coverage** | National & 16 states/federal territories | Premise-level observations mapped to districts |
| **Dashboard Scope** | Tab 2 (*Official CPI Trends*) | Tab 1 (*Grocery Gaps*) & Tab 4 (*Local Spike Alerts*) |

---

## Quickstart (Local Development)

Requires **Python 3.11+** and [`uv`](https://docs.astral.sh/uv/).

```bash
# 1. Clone the repository
git clone https://github.com/panlymi/malaysia-cost-of-living-lab.git
cd malaysia-cost-of-living-lab

# 2. Install runtime and dev dependencies
uv sync --extra dev

# 3. Run the unit test suite (offline, fast)
uv run pytest -v

# 4. Fetch live data & rebuild web/data/*.json + reports/anomaly_digest.md
uv run python -m mycol.build_snapshots

# 5. Serve the static dashboard locally
python -m http.server 8765 --directory web
```

Open `http://127.0.0.1:8765` in your browser. All JSON fetches use relative `./data/*.json` paths so the exact same static bundle runs locally and on GitHub Pages.

---

## Automated Daily Refresh & Deployment

- **[`refresh-data.yml`](.github/workflows/refresh-data.yml)**: Runs daily at **06:00 UTC (14:00 MYT)** (after KPDN/DOSM 12:00 UTC updates) and on manual `workflow_dispatch`. It runs `uv run pytest -v`, executes `uv run python -m mycol.build_snapshots`, appends `reports/anomaly_digest.md` to the GitHub Actions Step Summary, and commits refreshed `web/data/*.json` and `reports/anomaly_digest.md` only when changes exist.
- **[`deploy-pages.yml`](.github/workflows/deploy-pages.yml)**: Deploys `web/` to GitHub Pages whenever `web/**` changes on `main`, on manual dispatch, or automatically after `Refresh Data` succeeds via `workflow_run`. Because pushes made with `GITHUB_TOKEN` do not trigger `push` workflows, the `workflow_run` trigger checks out `main` explicitly so freshly committed snapshots go live immediately.

---

## Repository Structure

```text
malaysia-cost-of-living-lab/
├── .github/workflows/
│   ├── refresh-data.yml       # Daily ETL, tests, digest & auto-commit
│   └── deploy-pages.yml       # GitHub Pages static deployment
├── src/mycol/                 # Data ingestion, crosswalk & analytics engine
├── tests/                     # Offline pytest suite
├── web/                       # Zero-build static dashboard (HTML/CSS/JS + ECharts 5)
│   └── data/                  # Committed live JSON snapshots served by Pages
├── reports/
│   └── anomaly_digest.md      # Latest automated staple spike summary
├── METHODOLOGY.md             # Equations, crosswalk table & data hygiene rules
├── pyproject.toml             # uv / Python package configuration
├── LICENSE                    # MIT License
└── README.md
```

---

## Data Attribution & License

Open public datasets are sourced with attribution from:

- **Department of Statistics Malaysia (DOSM) / OpenDOSM** — CPI (`cpi_headline`, `cpi_core`, `cpi_state_inflation`), HIES (`hh_income_*`, `hh_inequality_*`, `hh_poverty_district`), Real GDP (`gdp_*_real_supply`), and District Population (`population_district.parquet`).
- **Ministry of Domestic Trade and Cost of Living (KPDN)** — PriceCatcher daily retail monitoring files and premise/item lookups via `storage.data.gov.my/pricecatcher/`.
- **data.gov.my** — Weekly retail fuel price series (`fuelprice`).

Code and documentation are released under the [MIT License](LICENSE) © 2026 **Muhammad Fadzly Haqimi Eliyas**. Underlying public datasets remain subject to Malaysia's Open Government Data terms.
