# Methodology — Malaysian Cost-of-Living & Fuel Subsidy Analytics Lab

This document details the econometric design, statistical hygiene, spatial crosswalk rules, GeoJSON normalization, anomaly-detection and monsoon-seasonality equations, local store optimizer, and fuel subsidy policy models used across the **Malaysian Cost-of-Living & Fuel Subsidy Analytics Lab** (`mycol`, v2.0).

---

## 1. Methodological Separation: Official DOSM CPI vs. KPDN PriceCatcher

Following guidance from the **Department of Statistics Malaysia (DOSM)**, this project **never blends, merges, or compares raw KPDN PriceCatcher retail prices directly against official Consumer Price Index (CPI) inflation rates**. The two datasets measure fundamentally different statistical objects:

| Dimension | Official DOSM CPI (`cpi_headline`, `cpi_core`, `cpi_state_inflation`) | KPDN PriceCatcher (`pricecatcher`) |
| --- | --- | --- |
| **Primary Purpose** | Official macroeconomic inflation measurement over time | High-frequency retail price transparency, spatial dispersion, and spike surveillance |
| **Classification & Weights** | COICOP 2018 expenditure-weighted across 13 divisions (`01`–`13`, base `2010 = 100`) derived from the Household Expenditure Survey (HES) | Unweighted item-level spot shelf prices for selected consumer SKUs |
| **Formula Type** | Official temporal index (Laspeyres-type fixed-weight aggregation) | Experimental cross-sectional matched-basket spatial ratio, premise-format dispersion, and store basket ranking |
| **Quality & Outlet Adjustment** | Controlled matched-model substitution, outlet sampling frame, seasonal/quality treatment | Raw voluntary/inspected premise listings; promotional pricing, stockouts, and brand packaging vary |
| **Geographic Granularity** | National and 16 states/federal territories | Individual retail premises mapped to districts (135 qualifying districts in the latest snapshot) |
| **Use in This Lab** | Tab 2 (*Official CPI Trends*, incl. East MY Transport CPI event study) — strictly standalone time series | Tab 1 (*Grocery Gaps, Map & Store Finder*) and Tab 4 (*Local Spike Alerts & RSS Feed*) |

> **Analytical Rule:** Spatial PriceCatcher basket indices answer *"where is a comparable basket of staples more expensive today?"*, whereas official DOSM CPI answers *"how fast is Malaysia's weighted consumer price level rising over time?"*.

---

## 2. Data Sources & Vintage Table

All datasets are retrieved programmatically from public Malaysian open-data endpoints operated by **DOSM / OpenDOSM**, **KPDN**, and **data.gov.my**.

| Dataset | Source / Endpoint | Key Filter & API Strategy | Units & Vintage |
| --- | --- | --- | --- |
| **CPI Core** | `https://api.data.gov.my/opendosm?id=cpi_core` | `date_start=2018-01-01@date`, `limit=5000`; `index: null` in division `02` handled as `NaN` | Index (`2010=100`) & YoY %; 2018–`2026-11` |
| **CPI Headline** | `https://api.data.gov.my/opendosm?id=cpi_headline` | `date_start=2017-01-01@date`, `limit=5000` | Index (`2010=100`) & YoY %; 2017–`2026-11` |
| **CPI State Inflation** | `https://api.data.gov.my/opendosm?id=cpi_state_inflation` | Three separate calls (`filter=overall@division`, `filter=01@division`, `filter=07@division`, `date_start=2023-01-01@date`, `limit=5000`) concatenated | YoY % & MoM % by state & division; `2023-01`–`2026-11` |
| **HIES District** | `hh_inequality_district`, `hh_income_district`, `hh_poverty_district` (OpenDOSM) | `limit=2000` each; Parquet mirror fallback on HTTP 429/5xx | Gini, median/mean monthly income (RM), absolute/relative poverty %; HIES `2024` |
| **HIES State** | `hh_inequality_state`, `hh_income_state` (OpenDOSM) | `limit=500` each; fills state-level fallback for Perlis & Federal Territories | Gini & median income (RM); HIES `2024` |
| **Real GDP (District)** | `gdp_district_real_supply` (OpenDOSM) | `date_start=2020-01-01@date`, `filter=p0@sector`, `limit=2000`; filter `series == 'abs'` in pandas | RM million (constant 2015 prices); `2020` census benchmark |
| **Real GDP (State)** | `gdp_state_real_supply` (OpenDOSM) | `date_start=2015-01-01@date`, `filter=p0@sector`, `limit=1000`; filter `series == 'abs'` in pandas | RM million (constant 2015 prices); `2015`–`2025` |
| **District Population** | `https://storage.dosm.gov.my/population/population_district.parquet` | Filter `sex == 'both'`, `age == 'overall'`, `ethnicity == 'overall'` | Thousands of persons; `2026` |
| **District Boundaries (GeoJSON)** | `https://raw.githubusercontent.com/dosm-malaysia/data-open/main/datasets/geodata/administrative_2_district.geojson` | Cached locally in `data/raw/`; 6 aliases normalized to HIES keys, properties simplified, coordinates rounded to 3 dp | 160 district polygons (`web/data/malaysia_districts.geojson`, 620.4 KB) |
| **Retail Fuel Prices** | `https://api.data.gov.my/data-catalogue?id=fuelprice` | `filter=level@series_type`, `date_start=2024-01-01@date`, `limit=2000` | RM/L (weekly); `2024-01-04`–`2026-12-17` |
| **KPDN PriceCatcher (Live)** | `https://storage.data.gov.my/pricecatcher/` | `lookup_item.parquet`, `lookup_premise.parquet`, and newest 2 monthly `pricecatcher_YYYY-MM.parquet` files discovered via HTTP `HEAD` | RM per SKU unit (daily premise observations); rolling 2 months (`2026-11`, `2026-12`) |
| **KPDN PriceCatcher (Prior-Year Mirror)** | `https://storage.data.gov.my/pricecatcher/` | Matching prior-year monthly Parquet files (`YYYY-1-MM`, e.g., `2025-11`, `2025-12`) fetched via `fetch_pricecatcher_yoy_prior()`; graceful `None` fallback on HTTP 404/network error | RM per SKU unit; YoY monsoon seasonality benchmark |

### OpenDOSM API Reliability Rule
The OpenDOSM REST API accepts **at most one `&filter=val@col` parameter per request**. Passing two `&filter=` clauses causes silent misfiltering or dropped records. Accordingly, `mycol.ingest` passes at most one server-side filter (e.g., `filter=p0@sector` or `filter=01@division`), sets `limit=5000`, performs secondary filtering (e.g., `series == 'abs'`) locally in `pandas`, and falls back to `https://storage.dosm.gov.my` Parquet mirrors on HTTP 429 or 5xx responses with exponential backoff.

### Known Vintage Lag Note
District-level real GDP (`gdp_district_real_supply`) reflects the **2020 DOSM benchmark census** (constant 2015 prices), whereas HIES household income, Gini inequality, and poverty reflect the **2024 vintage**, state GDP extends through **2025**, and population projections reflect **2026**. Correlations involving district GDP per capita therefore pair 2020 structural output against contemporary staple prices and should be interpreted as structural cross-sectional associations rather than contemporaneous shocks.

---

## 3. Data Hygiene & Outlier Quarantine

Before computing any price aggregate, the ingestion and analytics pipeline enforces strict deterministic hygiene (applied identically to live and prior-year PriceCatcher tables):

1. **Sentinel & Invalid Key Removal**: Drop rows with `item_code == -1`, `premise_code == -1`, missing `price`, or `price <= 0`.
2. **String Normalization**: Apply `.str.strip()` to all string columns in `lookup_premise` and `lookup_item`. This resolves upstream whitespace splits such as `'Pasar Basah '` vs. `'Pasar Basah'` that would otherwise fragment premise-format averages.
3. **Date Standardization**: Normalize observation dates to `datetime64[ns]`.
4. **Outlier Quarantine Filter**: For each item $i$, let $P_{\text{nat}, i}$ denote the national median price across valid observations. Any observation satisfying:
   $$p < 0.2 \times P_{\text{nat}, i} \quad \text{or} \quad p > 4.0 \times P_{\text{nat}, i}$$
   is **quarantined** prior to district indexing, cross-store comparison, store optimization, and anomaly detection. Typical triggers include decimal-slip typos (e.g., `HALIA BASAH (TUA)` recorded at RM 6,049.00 vs. RM 7.90 national median = `765.7×`) or bulk-carton prices entered against a single-unit SKU. Quarantined records are **never silently discarded**; top extreme rows and counts (**449** quarantined rows in the `2026-11`/`2026-12` snapshot) are logged in `anomalies.json` under `quarantined_samples` and surfaced in Tab 4's audit log.

---

## 4. Matched-Item Spatial Basket Index, Multivariate OLS & Store Optimizer

### 4.1 15-Item Essential Staple Basket ($B$)

The spatial index and local store optimizer both track **15 high-coverage Malaysian essential staples** selected for broad geographic availability across Peninsular and East Malaysia:

| Item Code | Item Description |
| ---: | --- |
| `1` | Standard Chicken (1 kg) |
| `1110` | Grade B Eggs (30s tray) |
| `263` | Cap Buruh Cooking Oil (5 kg) |
| `2066` | Faiza Imported White Rice (10 kg) |
| `1589` | Coarse White Sugar (1 kg) |
| `129` | Holland Onion (1 kg) |
| `1564` | Imported Garlic (1 kg) |
| `95` | Ginger (1 kg) |
| `114` | Tomato (1 kg) |
| `1481` | Cauliflower (1 kg) |
| `1458` | Beijing Cabbage (1 kg) |
| `917` | Cap Sauh Wheat Flour (1 kg) |
| `1476` | Ikan Kembung (1 kg) |
| `1611` | Kara Coconut Milk (200 ml) |
| `1976` | Maggi Kari (5 × 79 g) |

### 4.2 Index Formula & Coverage Guardrail

For each district $d$ and each observed basket item $i \in S_d \subseteq B$, compute the district median price $P_{d,i}$ and national reference median price $P_{\text{nat}, i}$ over cleaned, non-quarantined observations.

A district is eligible for indexing **only if at least 10 of the 15 basket items are observed**:

$$|S_d| \ge 10$$

For eligible districts (**135** qualifying districts in the `2026-11`/`2026-12` snapshot), the **Matched-Item Spatial Basket Index** is computed as the equal-unit matched-basket ratio of sums:

$$I_d = 100 \times \frac{\sum_{i \in S_d} P_{d,i}}{\sum_{i \in S_d} P_{\text{nat}, i}}$$

- $I_d = 100$: District $d$'s matched basket costs exactly the national median.
- $I_d = 108.5$: District $d$ is **8.5% more expensive** than the national median on the identical set of observed staples.
- **Estimated Full 15-Item Basket Cost (RM):**

$$\hat{C}_d = \frac{I_d}{100} \times \sum_{i \in B} P_{\text{nat}, i}$$

**Why matched-item intersection matters:** Summing raw observed prices without matching $S_d$ introduces severe missing-item bias (for example, omitting a high-ticket item such as 10 kg rice would falsely make a sparse rural district appear inexpensive). Restricting both numerator and denominator to $S_d$ eliminates composition bias while preserving coverage across districts with 10–14 reported items.

### 4.3 Bivariate Cross-District Macro Correlations

District basket indices $I_d$ are paired with OpenDOSM macro indicators (HIES 2024 median household income, Gini coefficient, absolute poverty rate, and 2020 real GDP per capita) and evaluated using:
- **Pearson $r$**, two-sided $p$-value, and bivariate **OLS $R^2$**,
- **Spearman $\rho$** (rank-order monotonic association, robust to outliers such as major urban centers or Labuan/KL).

### 4.4 Multivariate Spatial OLS with HC3 Robust Standard Errors

Because bivariate district correlations confound geography (East Malaysia freight/logistics surcharges) with urban market scale, `compute_multivariate_spatial_ols()` in `src/mycol/analytics.py` estimates a cross-sectional multivariate OLS model over all qualifying districts with complete positive covariates:

$$I_d = \beta_0 + \beta_1\,\text{EastMY}_d + \beta_2\,\ln(\text{Pop2026}_d) + \beta_3\,\ln(\text{IncMed2024}_d) + \beta_4\,\text{Gini2024}_d + \varepsilon_d$$

where:
- $\text{EastMY}_d = \mathbf{1}\{\text{state}_d \in \{\text{Sabah}, \text{Sarawak}, \text{W.P. Labuan}\}\}$,
- $\text{Pop2026}_d$ is district population in thousands (`population_2026_k`),
- $\text{IncMed2024}_d$ is HIES 2024 median monthly household income in RM (`income_median_2024`),
- $\text{Gini2024}_d$ is HIES 2024 Gini inequality coefficient (`gini_2024`).

**Heteroskedasticity-Consistent (HC3) Inference:** District residual variance differs systematically across small rural markets and large metropolitan areas. Standard errors use the **MacKinnon & White (1985) HC3** sandwich covariance estimator implemented directly in NumPy/SciPy:

$$\hat{\Sigma}_{\text{HC3}} = (X^\top X)^{-1} \left( X^\top \operatorname{diag}\!\left[ \frac{e_i^2}{\max(1 - h_{ii},\, 10^{-8})^2} \right] X \right) (X^\top X)^{-1}$$

where $e_i = y_i - \hat{y}_i$ and $h_{ii} = x_i^\top (X^\top X)^{-1} x_i$ is observation leverage (with Moore–Penrose pseudoinverse `pinv` and denominator floor $10^{-8}$ for numerical stability). Two-sided $t$-tests use $\text{df} = n - k$ ($k = 5$ parameters), overall fit reports $R^2$, adjusted $R^2$, and the joint $F$-statistic ($df_1 = 4, df_2 = n - 5$).

Each qualifying district receives `predicted_basket_index` ($\hat{I}_d$) and `residual_basket_index` ($e_d = I_d - \hat{I}_d$), surfaced on the choropleth map and ranked into **Top 5 Overpriced** and **Top 5 Underpriced** residual lists (excess local price premium or discount beyond geography, population scale, income, and inequality).

**Verified Live Finding — Simpson's Paradox Reversal (`n = 135`, `R² = 0.3366`, `Adj R² = 0.3161`, `F = 16.49`, `p < 0.0001`):**
- In raw bivariate correlation, median household income appears negatively associated with staple basket cost (`r = -0.11, p = 0.2062`).
- Once East Malaysia geography ($\beta_1 = +5.7231$, $\text{SE}_{\text{HC3}} = 1.4025$, $p = 0.000078$ `***`) and district population scale ($\beta_2 = -2.7080$, $\text{SE}_{\text{HC3}} = 0.7839$, $p = 0.000744$ `***`) are controlled simultaneously, **median income flips sign and becomes strongly positive** ($\beta_3 = +6.9090$, $\text{SE}_{\text{HC3}} = 1.7169$, $p = 0.000097$ `***`).
- Gini inequality is **not statistically significant** ($\beta_4 = +13.2327$, $\text{SE}_{\text{HC3}} = 12.9702$, $p = 0.309512$).
- Substantively, lower-income rural East Malaysia districts incur persistent freight/logistics surcharges while larger urban districts benefit from retail competition; pooling both without controls masks the positive income–price relationship.

### 4.5 Local Store Basket Optimizer (`store_optimizer.json`)

To turn macro dispersion into actionable household savings, `compute_store_optimizer()` builds a compact premise-by-staple price matrix over the same latest **30-day window** (`2026-11-21` to `2026-12-20`) and 15 `BASKET_ITEM_CODES`:

1. **Per-premise medians:** Compute each premise's median price for every observed basket SKU within each qualifying `(od_state, od_district)`.
2. **District benchmarks:** Record `item_medians` and `item_maxes` across reporting premises for each item.
3. **Backend compacting:** Retain premises with **`items_covered >= 4`**, sorted by `(-items_covered, rel_cost_vs_district_median, premise_code)`, keeping up to the **top 12 stores per district** (live snapshot: **135 districts, 1,233 stores**, `456.7 KB`).
4. **Client-side coverage-aware ranking (`web/store-finder.js`):** For any user-selected subset of $N$ staples ($1 \le N \le 15$):
   - Set minimum coverage threshold $M = \max(1, \lceil 0.6 \cdot N \rceil)$ (auto-falling back to all matching stores only if zero stores hit 60% coverage).
   - Score each eligible store using a **median-normalized projected basket total** so missing expensive SKUs (e.g., 10 kg rice) cannot let a sparse store artificially outrank a full-basket competitor:
     $$\text{Score}_s = \left(\frac{\sum_{i \in S_s} P_{s,i}}{\sum_{i \in S_s} P_{d,i}^{\text{med}}}\right) \times \sum_{i \in \text{Sel}} P_{d,i}^{\text{med}}$$
   - Display the **Top 5** outlets with exact `k/N` coverage badges, RM/% savings versus district median and priciest-per-item benchmarks, and expandable item-level breakdowns.

---

## 5. 50-Entry PriceCatcher-to-OpenDOSM District Crosswalk & GeoJSON

KPDN PriceCatcher premise records use town/sub-district labels and alternate spellings that do not always match DOSM administrative district keys (`od_state`, `od_district`). `mycol.crosswalk` applies a deterministic **50-entry crosswalk** (`DISTRICT_CROSSWALK`) with an explicit `macro_fallback_level` indicator (`district` or `state`):

| # | PriceCatcher State | PriceCatcher District | OpenDOSM State | OpenDOSM District | Fallback Level |
| ---: | --- | --- | --- | --- | --- |
| 1 | Johor | Ledang | Johor | Tangkak | `district` |
| 2 | Kelantan | Dabong | Kelantan | Kuala Krai | `district` |
| 3 | Kelantan | Lojing | Kelantan | Kecil Lojing | `district` |
| 4 | Negeri Sembilan | Bahau | Negeri Sembilan | Jempol | `district` |
| 5 | Negeri Sembilan | Gemas | Negeri Sembilan | Tampin | `district` |
| 6 | Negeri Sembilan | Johol | Negeri Sembilan | Kuala Pilah | `district` |
| 7 | Negeri Sembilan | Rompin | Negeri Sembilan | Jempol | `district` |
| 8 | Perak | Gerik | Perak | Hulu Perak | `district` |
| 9 | Perak | Larut, Matang & Selama | Perak | Larut & Matang | `district` |
| 10 | Perak | Parit Buntar | Perak | Kerian | `district` |
| 11 | Perak | Tapah | Perak | Batang Padang | `district` |
| 12 | Perlis | Arau | Perlis | Perlis | `state` |
| 13 | Perlis | Kangar | Perlis | Perlis | `state` |
| 14 | Perlis | Padang Besar | Perlis | Perlis | `state` |
| 15 | Pulau Pinang | Seberang Perai Selatan | Pulau Pinang | S.P. Selatan | `district` |
| 16 | Pulau Pinang | Seberang Perai Tengah | Pulau Pinang | S.P.Tengah | `district` |
| 17 | Pulau Pinang | Seberang Perai Utara | Pulau Pinang | S.P.Utara | `district` |
| 18 | Sabah | Kimanis | Sabah | Papar | `district` |
| 19 | Sabah | Sook | Sabah | Keningau | `district` |
| 20 | Sabah | Tamparuli | Sabah | Tuaran | `district` |
| 21 | Sarawak | Balingian | Sarawak | Mukah | `district` |
| 22 | Sarawak | Batu Niah | Sarawak | Subis | `district` |
| 23 | Sarawak | Bekenu | Sarawak | Subis | `district` |
| 24 | Sarawak | Engkelili | Sarawak | Lubok antu | `district` |
| 25 | Sarawak | Kota Padawan | Sarawak | Kuching | `district` |
| 26 | Sarawak | Kota Samarahan | Sarawak | Samarahan | `district` |
| 27 | Sarawak | Lubok Antu | Sarawak | Lubok antu | `district` |
| 28 | Sarawak | Meradong | Sarawak | Maradong | `district` |
| 29 | Sarawak | Sibujaya | Sarawak | Sibu | `district` |
| 30 | Selangor | Hulu Langat | Selangor | Ulu Langat | `district` |
| 31 | Selangor | Hulu Selangor | Selangor | Ulu Selangor | `district` |
| 32 | Selangor | Petaling Jaya | Selangor | Petaling | `district` |
| 33 | Selangor | Rawang | Selangor | Gombak | `district` |
| 34 | Terengganu | Hulu Terengganu | Terengganu | Hulu | `district` |
| 35 | W.P. Kuala Lumpur | Bandar Tun Razak | W.P. Kuala Lumpur | W.P. Kuala Lumpur | `state` |
| 36 | W.P. Kuala Lumpur | Batu | W.P. Kuala Lumpur | W.P. Kuala Lumpur | `state` |
| 37 | W.P. Kuala Lumpur | Bukit Bintang | W.P. Kuala Lumpur | W.P. Kuala Lumpur | `state` |
| 38 | W.P. Kuala Lumpur | Cheras | W.P. Kuala Lumpur | W.P. Kuala Lumpur | `state` |
| 39 | W.P. Kuala Lumpur | Kepong | W.P. Kuala Lumpur | W.P. Kuala Lumpur | `state` |
| 40 | W.P. Kuala Lumpur | Lembah Pantai | W.P. Kuala Lumpur | W.P. Kuala Lumpur | `state` |
| 41 | W.P. Kuala Lumpur | Segambut | W.P. Kuala Lumpur | W.P. Kuala Lumpur | `state` |
| 42 | W.P. Kuala Lumpur | Seputeh | W.P. Kuala Lumpur | W.P. Kuala Lumpur | `state` |
| 43 | W.P. Kuala Lumpur | Setiawangsa | W.P. Kuala Lumpur | W.P. Kuala Lumpur | `state` |
| 44 | W.P. Kuala Lumpur | Titiwangsa | W.P. Kuala Lumpur | W.P. Kuala Lumpur | `state` |
| 45 | W.P. Kuala Lumpur | Wangsa Maju | W.P. Kuala Lumpur | W.P. Kuala Lumpur | `state` |
| 46 | W.P. Labuan | Kawasan Bandar | W.P. Labuan | W.P. Labuan | `state` |
| 47 | W.P. Labuan | Kawasan Luar Bandar | W.P. Labuan | W.P. Labuan | `state` |
| 48 | W.P. Labuan | W.P Labuan | W.P. Labuan | W.P. Labuan | `state` |
| 49 | W.P. Putrajaya | Wp Putrajaya | W.P. Putrajaya | W.P. Putrajaya | `state` |
| 50 | W.P. Putrajaya | Cyberjaya | Selangor | Sepang | `district` |

### State-Level Fallback & Administrative Notes
- **State-level fallback (`STATE_MACRO_FALLBACK`)**: DOSM does not publish separate sub-district HIES inequality/income rows for **Perlis**, **W.P. Kuala Lumpur**, **W.P. Labuan**, or **W.P. Putrajaya**. Those 18 entries map to their state/federal-territory macro aggregates (`macro_fallback_level = 'state'`) and are explicitly badged in the dashboard UI.
- **Location display deduplication (`format_location`)**: Returns `state` whenever `district == state` (eliminating `"Perlis, Perlis"` or `"W.P. Putrajaya, W.P. Putrajaya"` across tables, OLS residuals, anomaly digests, and RSS feeds), and `"{district}, {state}"` otherwise.
- **Cyberjaya administrative note**: Although KPDN groups **Cyberjaya** under `W.P. Putrajaya` for retail monitoring, Cyberjaya lies administratively within **Sepang, Selangor**. Entry #50 therefore maps `('W.P. Putrajaya', 'Cyberjaya') → ('Selangor', 'Sepang', 'district')`.

### 5.1 Official District GeoJSON & Alias Normalization

`build_district_geojson_asset()` ingests DOSM's official `administrative_2_district.geojson` (**160** administrative district polygons) and prepares `web/data/malaysia_districts.geojson` for the Apache ECharts choropleth:

1. **Six GeoJSON → HIES alias normalizations** (`GDP_POP_DISTRICT_ALIASES`):
   - `('Perak', 'Larut Dan Matang')` → `('Perak', 'Larut & Matang')`
   - `('Terengganu', 'Hulu Terengganu')` → `('Terengganu', 'Hulu')`
   - `('Pulau Pinang', 'Seberang Perai Selatan')` → `('Pulau Pinang', 'S.P. Selatan')`
   - `('Pulau Pinang', 'Seberang Perai Tengah')` → `('Pulau Pinang', 'S.P.Tengah')`
   - `('Pulau Pinang', 'Seberang Perai Utara')` → `('Pulau Pinang', 'S.P.Utara')`
   - `('Sarawak', 'Lubok Antu')` → `('Sarawak', 'Lubok antu')`
2. **Canonical feature properties:** Every feature carries `{"name": f"{state}::{district}", "state": s, "district": d, "display_name": format_location(s, d)}`, joining cleanly against `district_macro.json["districts"][i]["map_key"]`.
3. **Coordinate rounding:** All polygon vertices are recursively rounded to **3 decimal places** (~110 m resolution at Malaysian latitudes), reducing the raw **925.5 KB** download to **620.4 KB** served (compact JSON, `allow_nan=False`) while preserving full island topology (Langkawi, Penang, Labuan, Sabah/Sarawak coastlines).
4. **Match rate:** **135 / 135 (100.0%)** qualifying PriceCatcher districts match exact GeoJSON polygons; the remaining 25 polygons without ≥10/15 tracked staples render as muted `No price data` regions.

---

## 6. Automated Local Staple Anomaly Detector, YoY Seasonality & RSS Feed

The anomaly detector (`src/mycol/anomalies.py`) scans recent non-quarantined observations to surface abrupt district-level price spikes while separating recurring **year-end monsoon seasonality** from genuine abnormal shocks.

### 6.1 Scope, Rolling Windows & Coverage Guardrails
- **Item scope:** Top **60** most widely observed staple SKUs drawn from KPDN's `BARANGAN SEGAR`, `BARANGAN KERING`, and `BARANGAN BERBUNGKUS` item groups.
- **Recent window ($W_{\text{rec}}$):** Most recent **7 calendar days** ending on the latest PriceCatcher observation date (`max_date - 6d` through `max_date`).
- **Baseline window ($W_{\text{base}}$):** Prior **30 calendar days** immediately preceding $W_{\text{rec}}$ (non-overlapping).
- **Minimum coverage guardrails:** An item–district pair $(i, d)$ is evaluated only if:
  - `n_premises_recent >= 4` distinct reporting premises in $W_{\text{rec}}$,
  - `n_obs_recent >= 8` total observations in $W_{\text{rec}}$, and
  - `n_obs_baseline >= 1` positive baseline observation (`baseline_median_rm > 0`) in $W_{\text{base}}$.

### 6.2 Cross-District Modified Z-Score with Scale Floor

For each scanned staple item $i$, let:
- $P_{d,i}^{\text{rec}}$ = district $d$'s median price in $W_{\text{rec}}$,
- $P_{d,i}^{\text{base}}$ = district $d$'s median price in $W_{\text{base}}$,
- $P_{\text{nat}, i}^{(7\text{d})}$ = national median price of item $i$ across all observations in $W_{\text{rec}}$,
- $\text{MAD}_i = \operatorname{median}_{d}\!\left(\left|P_{d,i}^{\text{rec}} - P_{\text{nat}, i}^{(7\text{d})}\right|\right)$ = cross-district median absolute deviation across qualifying districts.

Because price-controlled or sticky staples (e.g., sugar, flour, cooking oil) often exhibit $\text{MAD}_i = 0$, a **5% national-median scale floor** prevents division by zero and suppresses noise from tiny RM 0.05 tick movements:

$$\sigma^*_i = \max\!\left(\text{MAD}_i,\; 0.05 \times P_{\text{nat}, i}^{(7\text{d})}\right), \qquad M_{d,i} = 0.6745 \times \frac{P_{d,i}^{\text{rec}} - P_{\text{nat}, i}^{(7\text{d})}}{\sigma^*_i}$$

Percentage deviations are computed simultaneously against both the district's own prior-30-day baseline and the 7-day national median:

$$\Delta_{\text{base}} = 100 \times \frac{P_{d,i}^{\text{rec}} - P_{d,i}^{\text{base}}}{P_{d,i}^{\text{base}}}, \qquad \Delta_{\text{nat}} = 100 \times \frac{P_{d,i}^{\text{rec}} - P_{\text{nat}, i}^{(7\text{d})}}{P_{\text{nat}, i}^{(7\text{d})}}$$

### 6.3 Severity Classification Rules

Implemented verbatim in `_classify_severity`, alerts are assigned to the highest matching tier using upward price spikes only:

| Severity | Exact Rule (`OR` between dual-threshold and Modified-Z trigger) | Interpretation |
| --- | --- | --- |
| **CRITICAL** | $(\Delta_{\text{base}} \ge 15.0\% \;\land\; \Delta_{\text{nat}} \ge 20.0\%) \;\lor\; (M_{d,i} \ge 4.0 \;\land\; \Delta_{\text{base}} \ge 10.0\%)$ | Severe acute local spike confirmed across $\ge 4$ premises |
| **HIGH** | $(\Delta_{\text{base}} \ge 10.0\% \;\land\; \Delta_{\text{nat}} \ge 12.0\%) \;\lor\; (M_{d,i} \ge 3.0 \;\land\; \Delta_{\text{base}} \ge 8.0\%)$ | Material sustained local spike above baseline and national peers |
| **WATCH** | $(\Delta_{\text{base}} \ge 8.0\% \;\land\; \Delta_{\text{nat}} \ge 8.0\%) \;\lor\; (M_{d,i} \ge 2.5 \;\land\; \Delta_{\text{nat}} \ge 15.0\%)$ | Early warning divergence warranting monitoring |

For every triggered alert, per-premise medians inside $(i, d)$ during $W_{\text{rec}}$ record the **cheapest** and **priciest** local premises, with `local_spread_pct = 100 * (max_p - min_p) / max_p`.

### 6.4 Prior-Year YoY Monsoon Seasonality Benchmark

Fresh-produce prices in Malaysia surge regularly during the **Northeast Monsoon** (Nov–Jan). To avoid flagging predictable recurring surges as unexpected crises, `detect_anomalies()` shifts both $W_{\text{rec}}$ and $W_{\text{base}}$ back exactly **one calendar year** (clamping Feb 29 to Feb 28) and loads matching prior-year PriceCatcher Parquet files (`2025-11`, `2025-12` for the `2026-12` snapshot).

When both prior-year medians ($P_{d,i}^{\text{py,rec}}$ and $P_{d,i}^{\text{py,base}}$) are positive and available:

$$\Delta_{\text{seas}} = 100 \times \left(\frac{P_{d,i}^{\text{py,rec}}}{P_{d,i}^{\text{py,base}}} - 1\right), \qquad \Delta_{\text{YoY}} = 100 \times \left(\frac{P_{d,i}^{\text{rec}}}{P_{d,i}^{\text{py,rec}}} - 1\right), \qquad E_{d,i} = \Delta_{\text{base}} - \Delta_{\text{seas}}$$

| `seasonality_flag` | Exact Classification Rule | Verified Live Count (`2026-12-20`) |
| --- | --- | ---: |
| **`MONSOON_SEASONAL`** | Prior-year benchmark exists $\land\; \Delta_{\text{seas}} \ge 10.0\% \;\land\; E_{d,i} < 8.0\text{ pp}$ | **124** |
| **`ABNORMAL_SHOCK`** | Prior-year benchmark exists and does **not** meet `MONSOON_SEASONAL` criteria | **216** |
| **`NO_PRIOR_BENCHMARK`** | Either $P_{d,i}^{\text{py,rec}}$ or $P_{d,i}^{\text{py,base}}$ is missing / unavailable | **5** |

*Total active alerts:* **345** (`56 CRITICAL`, `79 HIGH`, `210 WATCH`); prior-year window `2025-12-14`–`2025-12-20` vs. `2025-11-14`–`2025-12-13` (`available = true`).

### 6.5 Static RSS 2.0 Feed & Optional Webhook Notifications

- **RSS 2.0 Feed (`web/alerts.xml`):** Generated by `build_rss_feed()` using Python's `xml.etree.ElementTree`, emitting the top **50** `CRITICAL` and `HIGH` alerts with RFC-2822 `pubDate`, Atom self-link (`https://panlymi.github.io/malaysia-cost-of-living-lab/alerts.xml`), category tags (`severity` and seasonality label), unique non-permalink GUIDs (`mycol:{recent_end}:{item_code}:{state}:{district}:{severity}`), and deep-links to `?tab=alerts&state=<url-encoded state>`.
- **Optional Discord/Slack Webhook (`ALERT_WEBHOOK_URL`):** `.github/workflows/refresh-data.yml` includes a secret-gated notification step that reads `ALERT_WEBHOOK_URL` via step `env:` (guarded in shell without using `secrets.*` inside `if:`). When configured as a GitHub repository secret, it posts a JSON payload containing both `"content"` (Discord) and `"text"` (Slack) summarizing total/CRITICAL/HIGH/WATCH/abnormal-shock/monsoon-seasonal counts, the top 5 spikes, and live dashboard + RSS URLs. Failures emit `::warning::Webhook delivery failed` without failing snapshot refresh.

---

## 7. Fuel Subsidy Model Equations & Transport CPI Event Study

All fuel simulations run client-side in `web/fuel-calc.js` using verified weekly pump prices pulled from `data.gov.my` (`fuelprice`), combined with policy regime parameters defined in `mycol.config.FUEL_PARAMS`.

Let $V \in [0, 600]$ denote monthly household fuel consumption in **liters per month** (L/mo), $p_{\text{mkt}}$ denote the prevailing unsubsidized market pump price (RM/L), and $Y_{\text{med}, d}$ denote the optional linked district median monthly household income (RM/mo).

### 7.1 Post-September 2025 RON95 **BUDI 95** (`effective 2025-09-30`)

- **Monthly subsidized quota:** $Q = 300\text{ L/mo}$
- **Subsidized tier price:** $p_{\text{budi95}} = \text{RM }1.99/\text{L}$
- **Market / over-quota price:** $p_{\text{mkt}}$ (`RM 2.60/L` at Sep 2025 launch; live `2026-12-17` market price `RM 3.37/L`)
- **Pre-reform legacy benchmark:** $p_{\text{legacy}}^{\text{RON95}} = \text{RM }2.05/\text{L}$

$$C_{\text{BUDI95}}^{\text{elig}}(V) = \min(V, 300) \cdot p_{\text{budi95}} + \max(V - 300, 0) \cdot p_{\text{mkt}}, \qquad C_{\text{BUDI95}}^{\text{mkt}}(V) = V \cdot p_{\text{mkt}}$$

$$S_{\text{mkt}}(V) = \min(V, 300) \cdot (p_{\text{mkt}} - p_{\text{budi95}}), \qquad S_{\text{legacy}}(V) = V \cdot 2.05 - C_{\text{BUDI95}}^{\text{elig}}(V)$$

At Dec 2026 market pricing (`RM 3.37/L`), eligible households save up to **`RM 414.00/mo`** at the 300 L cap (vs. `RM 183.00/mo` at Sep 2025 launch `RM 2.60/L`).

### 7.2 July 2026 East Malaysia **BUDI Diesel** Transition (`effective 2026-07-01`) & Cash-Aid Comparison

Three diesel regimes are compared side by side:
1. **Direct Pump Subsidy Tier (BUDI Diesel, $p_{\text{budi}} = \text{RM }2.10/\text{L}$):** $C_{\text{pump}}(V) = V \cdot p_{\text{budi}}$
2. **Flat Monthly Cash Aid (BUDI MADANI, $T = \text{RM }200/\text{mo}$):** $C_{\text{cash}}(V) = \max(0,\, V \cdot p_{\text{mkt}} - 200)$
3. **Pre-Reform Legacy East Malaysia / SKDS Benchmark ($p_{\text{SKDS}} = \text{RM }2.15/\text{L}$):** $C_{\text{SKDS}}(V) = V \cdot 2.15$

**Exact breakeven monthly volume** between direct pump subsidy and flat RM 200/mo cash aid:

$$V^* = \frac{200}{p_{\text{mkt}} - p_{\text{budi}}}$$

At `2026-12-17` diesel market pricing (`RM 4.22/L`), $V^* = 200 / (4.22 - 2.10) = \mathbf{94.34\text{ L/mo}}$: below `94.34 L/mo` the cash transfer dominates; above it the RM 2.10/L direct pump tier scales linearly and saves more.

### 7.3 District Income Affordability & Commute Estimator

$$\text{Fuel Burden}_d(V) = 100 \times \frac{C(V)}{Y_{\text{med}, d}}$$

The interactive **Commute-to-Liters Estimator** (`web/fuel-calc.js`) translates vehicle efficiency (`L/100 km`, 7 presets including Bezza, Myvi, City, X50, Hilux, D-Max, and Custom), weekday distance (`km/day`), workdays/month, and weekend `km` into monthly liters $V$ and computes the exact `km/day` equivalent of the 300 L BUDI 95 cap or the diesel breakeven $V^*$.

### 7.4 July 2026 East Malaysia Diesel → Transport CPI Event Study (DiD)

Implemented strictly on official DOSM data in `compute_diesel_transport_event_study()` (attached as `event_study_diesel_transport` inside `cpi_macro.json`), the event study pairs state-level **COICOP Division `07` (Transport) YoY %** (`cpi_state_inflation`, `2024-01` onward) against monthly mean weekly retail pump prices (`diesel` Peninsular, `diesel_eastmsia` East Malaysia):

- **Treated group:** Sabah, Sarawak, and W.P. Labuan (`east_my_transport_yoy` = unweighted mean of the 3 East Malaysia series).
- **Control group:** The 13 Peninsular states and federal territories (`peninsular_transport_yoy` = unweighted mean).
- **Pre-reform window:** `2026-01` to `2026-06` (6 months prior to the `2026-07-01` East Malaysia diesel transition).
- **Post-reform window:** `2026-07` to latest available CPI month (`2026-11`, 5 months).

Difference-in-Differences (DiD) pass-through estimate (percentage points, pp):

$$\text{DiD}_g = \left(\bar{\pi}_{g,\text{post}} - \bar{\pi}_{g,\text{pre}}\right) - \left(\bar{\pi}_{\text{Pen},\text{post}} - \bar{\pi}_{\text{Pen},\text{pre}}\right)$$

**Verified live event-study results (`pre: 2026-01..2026-06`, `post: 2026-07..2026-11`):**
- **Sabah:** `2.78%` pre → `5.04%` post (**peak `+6.70%`** on `2026-10-01`)
- **Sarawak:** `2.00%` post · **W.P. Labuan:** `2.22%` post
- **Peninsular mean:** `1.70%` pre → `2.18%` post
- **DiD (Sabah vs. Peninsular):** **`+1.78 pp`**
- **DiD (East MY mean vs. Peninsular):** **`+1.22 pp`**

---

## 8. Limitations & Responsible Interpretation

1. **Unweighted retail coverage:** PriceCatcher premise counts skew toward urban supermarkets and wet markets participating in KPDN monitoring; remote rural outlets may be under-represented.
2. **SKU brand standardization:** Although specific SKUs are selected for the 15-item basket, occasional pack-size or local-variety reporting differences can persist outside the `[0.2×, 4.0×]` quarantine band.
3. **Experimental cross-sectional index:** The spatial basket index should **not** be cited as an official DOSM cost-of-living index or CPI deflator.
4. **Administrative vintage mismatch:** District real GDP reflects the 2020 benchmark census while HIES socio-economic indicators reflect 2024, population reflects 2026, and PriceCatcher reflects rolling live observations.
5. **Descriptive DiD interpretation:** The East Malaysia Transport CPI DiD (`+1.78 pp` Sabah vs. Peninsular) is a descriptive quasi-experimental comparison without state-level macro/weather covariates or formal parallel-trends hypothesis tests; heterogeneity across Sabah (`5.04%` post), Sarawak (`2.00%`), and Labuan (`2.22%`) reflects differences in logistics structure and local fleet pass-through.
6. **Single-year seasonality baseline:** The monsoon-seasonality classifier compares current spikes against the single prior-year window (`2025-11`/`2025-12`) rather than a multi-year seasonal average; anomalous weather in the prior year shifts the classification threshold.
7. **Display-level GeoJSON rounding:** Rounding district polygon coordinates to 3 decimal places (~110 m) is suitable for choropleth visualization only and not cadastral or distance measurement.
8. **Fuel eligibility simplification:** The calculator models headline policy tiers and quotas; individual BUDI eligibility, commercial SKDS allocations, and vehicle-specific caps follow official Ministry of Finance / KPDN criteria.
9. **Anomaly signals require human verification:** Statistical spikes may reflect genuine supply shocks, festive demand, or localized reporting drift — always inspect premise counts, seasonality flags, and local spread before drawing policy conclusions.

---

## 9. Reproducibility & Automation

- **Core ETL, analytics & contract tests:**
  ```bash
  uv sync --extra dev
  uv run pytest -v                              # 74 offline tests incl. test_schema_contract.py
  uv run python -m mycol.build_snapshots        # builds web/data/*.json, malaysia_districts.geojson, web/alerts.xml, reports/anomaly_digest.md
  ```
- **Reproducible 2-page Policy Brief PDF pipeline:**
  ```bash
  uv sync --extra dev --extra report            # adds matplotlib>=3.9
  uv run python -m mycol.generate_policy_brief  # derives 300 DPI PNGs in figures/ directly from web/data/*.json
  cd report && tectonic policy_brief.tex        # compiles Overleaf- & Tectonic-compatible 2-page A4 PDF
  ```
- **Daily automated refresh:** `.github/workflows/refresh-data.yml` executes daily at **06:00 UTC (14:00 MYT)**, runs `uv run pytest -v`, rebuilds all snapshots (`web/data/*.json`, `web/data/malaysia_districts.geojson`, `web/alerts.xml`, `reports/anomaly_digest.md`), sends an optional secret-gated webhook summary if `ALERT_WEBHOOK_URL` is configured, appends `reports/anomaly_digest.md` to `$GITHUB_STEP_SUMMARY`, and commits updated artifacts back to `main`.
- **Zero-build static deployment:** `.github/workflows/deploy-pages.yml` deploys `web/` (including `index.html`, `alerts.xml`, `data/*.json`, and `data/malaysia_districts.geojson`) directly to GitHub Pages whenever `web/**` changes on `main` or immediately after `Refresh Data` succeeds via `workflow_run`.
