# Methodology — Malaysian Cost-of-Living & Fuel Subsidy Analytics Lab

This document details the econometric design, statistical hygiene, spatial crosswalk rules, anomaly-detection equations, and fuel subsidy policy formulas used across the **Malaysian Cost-of-Living & Fuel Subsidy Analytics Lab** (`mycol`).

---

## 1. Methodological Separation: Official DOSM CPI vs. KPDN PriceCatcher

Following guidance from the **Department of Statistics Malaysia (DOSM)**, this project **never blends, merges, or compares raw KPDN PriceCatcher retail prices directly against official Consumer Price Index (CPI) inflation rates**. The two datasets measure fundamentally different statistical objects:

| Dimension | Official DOSM CPI (`cpi_headline`, `cpi_core`, `cpi_state_inflation`) | KPDN PriceCatcher (`pricecatcher`) |
| --- | --- | --- |
| **Primary Purpose** | Official macroeconomic inflation measurement over time | High-frequency retail price transparency, spatial dispersion, and spike surveillance |
| **Classification & Weights** | COICOP 2018 expenditure-weighted across 13 divisions (`01`–`13`, base `2010 = 100`) derived from the Household Expenditure Survey (HES) | Unweighted item-level spot shelf prices for selected consumer SKUs |
| **Formula Type** | Official temporal index (Laspeyres-type fixed-weight aggregation) | Experimental cross-sectional matched-basket spatial ratio and premise-format dispersion |
| **Quality & Outlet Adjustment** | Controlled matched-model substitution, outlet sampling frame, seasonal/quality treatment | Raw voluntary/inspected premise listings; promotional pricing, stockouts, and brand packaging vary |
| **Geographic Granularity** | National and 16 states/federal territories | Individual retail premises mapped to districts (~140+ districts across Malaysia) |
| **Use in This Lab** | Tab 2 (*Official CPI Trends*) — strictly standalone time series | Tab 1 (*Grocery Gaps & Macro*) and Tab 4 (*Local Spike Alerts*) |

> **Analytical Rule:** Spatial PriceCatcher basket indices answer *"where is a comparable basket of staples more expensive today?"*, whereas official DOSM CPI answers *"how fast is Malaysia's weighted consumer price level rising over time?"*.

---

## 2. Data Sources & Vintage Table

All datasets are retrieved programmatically from public Malaysian open-data endpoints operated by **DOSM / OpenDOSM**, **KPDN**, and **data.gov.my**.

| Dataset | Source / Endpoint | Key Filter & API Strategy | Units & Vintage |
| --- | --- | --- | --- |
| **CPI Core** | `https://api.data.gov.my/opendosm?id=cpi_core` | `date_start=2018-01-01@date`, `limit=5000`; `index: null` in division `02` handled as `NaN` | Index (`2010=100`) & YoY %; 2018–present |
| **CPI Headline** | `https://api.data.gov.my/opendosm?id=cpi_headline` | `date_start=2017-01-01@date`, `limit=5000` | Index (`2010=100`) & YoY %; 2017–present |
| **CPI State Inflation** | `https://api.data.gov.my/opendosm?id=cpi_state_inflation` | Three separate calls (`filter=overall@division`, `filter=01@division`, `filter=07@division`, `date_start=2023-01-01@date`, `limit=5000`) concatenated | YoY % by state & division; 2023–present |
| **HIES District** | `hh_inequality_district`, `hh_income_district`, `hh_poverty_district` (OpenDOSM) | `limit=2000` each; Parquet mirror fallback on HTTP 429/5xx | Gini, median/mean monthly income (RM), absolute poverty %; HIES 2024 |
| **HIES State** | `hh_inequality_state`, `hh_income_state` (OpenDOSM) | `limit=500` each; fills state-level fallback for Perlis & Federal Territories | Gini & median income (RM); HIES 2024 |
| **Real GDP (District)** | `gdp_district_real_supply` (OpenDOSM) | `date_start=2020-01-01@date`, `filter=p0@sector`, `limit=2000`; filter `series == 'abs'` in pandas | RM million (constant 2015 prices); 2020 census benchmark |
| **Real GDP (State)** | `gdp_state_real_supply` (OpenDOSM) | `date_start=2015-01-01@date`, `filter=p0@sector`, `limit=1000`; filter `series == 'abs'` in pandas | RM million (constant 2015 prices); 2015–2025 |
| **District Population** | `https://storage.dosm.gov.my/population/population_district.parquet` | Filter `sex == 'both'`, `age == 'overall'`, `ethnicity == 'overall'` | Thousands of persons |
| **Retail Fuel Prices** | `https://api.data.gov.my/data-catalogue?id=fuelprice` | `filter=level@series_type`, `date_start=2024-01-01@date`, `limit=2000` | RM/L (weekly); 2024–present |
| **KPDN PriceCatcher** | `https://storage.data.gov.my/pricecatcher/` | `lookup_item.parquet`, `lookup_premise.parquet`, and newest 2 monthly `pricecatcher_YYYY-MM.parquet` files discovered via HTTP `HEAD` | RM per SKU unit (daily premise observations); rolling 2 months |

### OpenDOSM API Reliability Rule
The OpenDOSM REST API accepts **at most one `&filter=val@col` parameter per request**. Passing two `&filter=` clauses causes silent misfiltering or dropped records. Accordingly, `mycol.ingest` passes at most one server-side filter (e.g., `filter=p0@sector` or `filter=01@division`), sets `limit=5000`, performs secondary filtering (e.g., `series == 'abs'`) locally in `pandas`, and falls back to `https://storage.dosm.gov.my` Parquet mirrors on HTTP 429 or 5xx responses with exponential backoff.

### Known Vintage Lag Note
District-level real GDP (`gdp_district_real_supply`) reflects the **2020 DOSM benchmark census** (constant 2015 prices), whereas HIES household income, Gini inequality, and poverty reflect the **2024 vintage** and state GDP extends through **2025**. Correlations involving district GDP per capita therefore pair 2020 structural output against contemporary staple prices and should be interpreted as structural cross-sectional associations rather than contemporaneous shocks.

---

## 3. Data Hygiene & Outlier Quarantine

Before computing any price aggregate, the ingestion and analytics pipeline enforces strict deterministic hygiene:

1. **Sentinel & Invalid Key Removal**: Drop rows with `item_code == -1`, `premise_code == -1`, missing `price`, or `price <= 0`.
2. **String Normalization**: Apply `.str.strip()` to all string columns in `lookup_premise` and `lookup_item`. This resolves upstream whitespace splits such as `'Pasar Basah '` vs. `'Pasar Basah'` that would otherwise fragment premise-format averages.
3. **Date Standardization**: Normalize observation dates to `datetime64[ns]`.
4. **Outlier Quarantine Filter**: For each item $i$, let $P_{\text{nat}, i}$ denote the national median price across valid observations. Any observation satisfying:
   $$p < 0.2 \times P_{\text{nat}, i} \quad \text{or} \quad p > 4.0 \times P_{\text{nat}, i}$$
   is **quarantined** prior to district indexing, cross-store comparison, and anomaly detection. Typical triggers include decimal-slip typos (e.g., RM 45.00 instead of RM 4.50) or bulk-carton prices entered against a single-unit SKU. Quarantined records are **never silently discarded**; representative rows and summary counts are logged in `anomalies.json` under `quarantined_samples` and surfaced in Tab 4's audit log.

---

## 4. Matched-Item Spatial Basket Index

### 4.1 15-Item Essential Staple Basket ($B$)

The spatial index tracks **15 high-coverage Malaysian essential staples** selected for broad geographic availability across both Peninsular and East Malaysia:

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

For eligible districts, the **Matched-Item Spatial Basket Index** is computed as the equal-unit matched-basket ratio of sums (analogous to an unweighted spatial Paasche/Laspeyres unit-quantity ratio comparing district $d$ strictly against the exact same item subset nationally):

$$I_d = 100 \times \frac{\sum_{i \in S_d} P_{d,i}}{\sum_{i \in S_d} P_{\text{nat}, i}}$$

- $I_d = 100$: District $d$'s matched basket costs exactly the national median.
- $I_d = 108.5$: District $d$ is **8.5% more expensive** than the national median on the identical set of observed staples.
- **Estimated Full 15-Item Basket Cost (RM):**

$$\hat{C}_d = \frac{I_d}{100} \times \sum_{i \in B} P_{\text{nat}, i}$$

**Why matched-item intersection matters:** Summing raw observed prices without matching $S_d$ introduces severe missing-item bias (for example, omitting a high-ticket item such as 10 kg rice would falsely make a sparse rural district appear inexpensive). Restricting both numerator and denominator to $S_d$ eliminates composition bias while preserving coverage across districts with 10–14 reported items.

### 4.3 Cross-District Macro Correlations

District basket indices $I_d$ are paired with OpenDOSM macro indicators (HIES 2024 median household income, Gini coefficient, absolute poverty rate, and 2020 real GDP per capita) and evaluated using:
- **Pearson $r$**, two-sided $p$-value, and **OLS $R^2$** (linear association),
- **Spearman $\rho$** (rank-order monotonic association, robust to outliers such as major urban centers or Labuan/KL).

---

## 5. 50-Entry PriceCatcher-to-OpenDOSM District Crosswalk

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
- **State-level fallback (`STATE_MACRO_FALLBACK`)**: DOSM does not publish separate sub-district HIES inequality/income rows for **Perlis**, **W.P. Kuala Lumpur**, **W.P. Labuan**, or **W.P. Putrajaya**. Those 18 entries map to their state/federal-territory macro aggregates (`macro_fallback_level = 'state'`) and are explicitly badged in the dashboard UI so sub-areas are never mistaken for independent district HIES observations.
- **Cyberjaya administrative note**: Although KPDN groups **Cyberjaya** under `W.P. Putrajaya` for retail price monitoring, Cyberjaya is administratively located within the district of **Sepang, Selangor**. Entry #50 therefore maps `('W.P. Putrajaya', 'Cyberjaya') → ('Selangor', 'Sepang', 'district')` so its retail prices align with the matching administrative population and household income base.

---

## 6. Automated Local Staple Anomaly Detector

The anomaly detector scans recent non-quarantined observations to surface abrupt district-level price spikes relative to each district's own recent history.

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

$$\sigma^*_i = \max\!\left(\text{MAD}_i,\; 0.05 \times P_{\text{nat}, i}^{(7\text{d})}\right)$$

$$M_{d,i} = 0.6745 \times \frac{P_{d,i}^{\text{rec}} - P_{\text{nat}, i}^{(7\text{d})}}{\sigma^*_i}$$

Percentage deviations are computed simultaneously against both the district's own prior-30-day baseline and the 7-day national median:

$$\Delta_{\text{base}} = 100 \times \frac{P_{d,i}^{\text{rec}} - P_{d,i}^{\text{base}}}{P_{d,i}^{\text{base}}}, \qquad \Delta_{\text{nat}} = 100 \times \frac{P_{d,i}^{\text{rec}} - P_{\text{nat}, i}^{(7\text{d})}}{P_{\text{nat}, i}^{(7\text{d})}}$$

### 6.3 Severity Classification Rules

Implemented verbatim in `src/mycol/anomalies.py` (`_classify_severity`), alerts are assigned to the highest matching tier using upward price spikes only:

| Severity | Exact Rule (`OR` between dual-threshold and Modified-Z trigger) | Interpretation |
| --- | --- | --- |
| **CRITICAL** | $(\Delta_{\text{base}} \ge 15.0\% \;\land\; \Delta_{\text{nat}} \ge 20.0\%) \;\lor\; (M_{d,i} \ge 4.0 \;\land\; \Delta_{\text{base}} \ge 10.0\%)$ | Severe acute local spike confirmed across $\ge 4$ premises |
| **HIGH** | $(\Delta_{\text{base}} \ge 10.0\% \;\land\; \Delta_{\text{nat}} \ge 12.0\%) \;\lor\; (M_{d,i} \ge 3.0 \;\land\; \Delta_{\text{base}} \ge 8.0\%)$ | Material sustained local spike above baseline and national peers |
| **WATCH** | $(\Delta_{\text{base}} \ge 8.0\% \;\land\; \Delta_{\text{nat}} \ge 8.0\%) \;\lor\; (M_{d,i} \ge 2.5 \;\land\; \Delta_{\text{nat}} \ge 15.0\%)$ | Early warning divergence warranting monitoring |

For every triggered alert, the detector computes per-premise medians inside $(i, d)$ during $W_{\text{rec}}$, records the **cheapest** and **priciest** local premises, and reports the intra-district spread as `local_spread_pct = 100 * (max_p - min_p) / max_p`, translating anomaly surveillance into immediately actionable consumer-switching insight.

---

## 7. Fuel Subsidy Model Equations

All fuel simulations run client-side in `web/fuel-calc.js` using verified weekly pump prices pulled from `data.gov.my` (`fuelprice`), combined with policy regime parameters defined in `mycol.config.FUEL_PARAMS`.

Let $V \in [0, 600]$ denote monthly household fuel consumption in **liters per month** (L/mo), $p_{\text{mkt}}$ denote the prevailing unsubsidized market pump price (RM/L), and $Y_{\text{med}, d}$ denote the optional linked district median monthly household income (RM/mo).

### 7.1 Post-September 2025 RON95 **BUDI 95** (`effective 2025-09-30`)

- **Monthly subsidized quota:** $Q = 300\text{ L/mo}$
- **Subsidized tier price:** $p_{\text{budi95}} = \text{RM }1.99/\text{L}$
- **Market / over-quota price:** $p_{\text{mkt}}$ (`RM 2.60/L` at Sep 2025 launch scenario, or live latest `ron95` market price from `data.gov.my`)
- **Pre-reform legacy benchmark:** $p_{\text{legacy}}^{\text{RON95}} = \text{RM }2.05/\text{L}$

For an **eligible citizen**, monthly expenditure follows a piecewise-linear (kinked) schedule at $V = 300\text{ L}$:

$$C_{\text{BUDI95}}^{\text{elig}}(V) = \min(V, 300) \cdot p_{\text{budi95}} + \max(V - 300, 0) \cdot p_{\text{mkt}}$$

For a **non-eligible / commercial** user:

$$C_{\text{BUDI95}}^{\text{mkt}}(V) = V \cdot p_{\text{mkt}}$$

Monthly subsidy savings versus unsubsidized market pricing and versus the pre-reform legacy RM 2.05/L benchmark are:

$$S_{\text{mkt}}(V) = C_{\text{BUDI95}}^{\text{mkt}}(V) - C_{\text{BUDI95}}^{\text{elig}}(V) = \min(V, 300) \cdot (p_{\text{mkt}} - p_{\text{budi95}})$$

$$S_{\text{legacy}}(V) = V \cdot 2.05 - C_{\text{BUDI95}}^{\text{elig}}(V)$$

Notice that savings relative to the legacy RM 2.05/L pump price peak at $V = 300\text{ L}$ (saving $300 \times (2.05 - 1.99) = \text{RM }18.00/\text{mo}$), then shrink as over-quota liters are billed at $p_{\text{mkt}} > 2.05$.

### 7.2 July 2026 East Malaysia **BUDI Diesel** Transition (`effective 2026-07-01`) & Cash-Aid Comparison

The model contrasts **three diesel regimes** side by side:

1. **Direct Pump Subsidy Tier (BUDI Diesel, $p_{\text{budi}} = \text{RM }2.10/\text{L}$):**
   $$C_{\text{pump}}(V) = V \cdot p_{\text{budi}}$$
2. **Flat Monthly Cash Aid (BUDI MADANI, $T = \text{RM }200/\text{mo}$):**
   $$C_{\text{cash}}(V) = \max\!\left(0,\; V \cdot p_{\text{mkt}} - 200\right)$$
3. **Pre-Reform Legacy East Malaysia / SKDS Benchmark ($p_{\text{SKDS}} = \text{RM }2.15/\text{L}$):**
   $$C_{\text{SKDS}}(V) = V \cdot 2.15$$

Comparing the direct RM 2.10/L pump tier against the RM 200/mo BUDI MADANI cash transfer yields the **exact breakeven monthly volume** $V^*$:

$$V^* = \frac{200}{p_{\text{mkt}} - p_{\text{budi}}}$$

- When $V < V^*$, households are strictly better off under the **RM 200/mo cash aid** scheme (net cash surplus remains relative to paying the lower pump tier).
- When $V > V^*$, high-mileage drivers save more under the **RM 2.10/L direct pump tier** because per-liter savings scale linearly with volume.

### 7.3 District Income Affordability Metric

When a user links a district $d$ from `district_macro.json`, fuel burden as a share of median monthly household income is computed as:

$$\text{Fuel Burden}_d(V) = 100 \times \frac{C(V)}{Y_{\text{med}, d}}$$

---

## 8. Limitations & Responsible Interpretation

1. **Unweighted retail coverage:** PriceCatcher premise counts skew toward urban supermarkets and wet markets participating in KPDN price monitoring; rural remote outlets may be under-represented.
2. **SKU brand standardization:** Although specific SKUs are selected for the 15-item basket, occasional pack-size or local-variety reporting differences can persist outside the `[0.2×, 4.0×]` quarantine band.
3. **Experimental cross-sectional index:** The spatial basket index should **not** be cited as an official DOSM cost-of-living index or CPI deflator.
4. **Administrative vintage mismatch:** District real GDP reflects the 2020 benchmark census while HIES socio-economic indicators reflect 2024 and PriceCatcher reflects rolling live 2026 observations.
5. **Fuel eligibility simplification:** The calculator models headline policy tiers and quotas; individual BUDI eligibility, commercial fleet SKDS allocations, and vehicle-specific caps depend on official Ministry of Finance / KPDN registration criteria.
6. **Anomaly signals require human verification:** Statistical spikes may reflect genuine supply shocks, festive demand, or localized reporting drift — always verify the listed premise counts and local spread before drawing policy conclusions.

---

## 9. Reproducibility & Automation

- **Local execution:** `uv sync --extra dev`, `uv run pytest -v`, and `uv run python -m mycol.build_snapshots` deterministically regenerate `web/data/*.json` and `reports/anomaly_digest.md`.
- **Daily refresh:** `.github/workflows/refresh-data.yml` executes daily at **06:00 UTC (14:00 MYT)**, runs the unit test suite, rebuilds snapshots, appends `reports/anomaly_digest.md` to the GitHub Actions Step Summary, and commits updated snapshots back to `main`.
- **Zero-build static deployment:** `.github/workflows/deploy-pages.yml` deploys `web/` directly to GitHub Pages whenever `web/**` changes on `main` or immediately after `Refresh Data` succeeds via `workflow_run`.
