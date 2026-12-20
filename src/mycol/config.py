"""Central configuration constants for the Malaysian Cost-of-Living Lab."""

from __future__ import annotations

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_RAW_DIR = PROJECT_ROOT / "data" / "raw"
WEB_DATA_DIR = PROJECT_ROOT / "web" / "data"
REPORTS_DIR = PROJECT_ROOT / "reports"

OPENDOSM_API = "https://api.data.gov.my/opendosm"
DATA_CATALOGUE_API = "https://api.data.gov.my/data-catalogue"
PRICECATCHER_BASE = "https://storage.data.gov.my/pricecatcher"
DOSM_STORAGE_BASE = "https://storage.dosm.gov.my"
DOSM_DISTRICT_GEOJSON_URL = (
    "https://raw.githubusercontent.com/dosm-malaysia/data-open/main/datasets/geodata/administrative_2_district.geojson"
)
SITE_URL = "https://panlymi.github.io/malaysia-cost-of-living-lab/"

# 15 high-coverage Malaysian essential staples:
# Standard Chicken 1kg, Grade B Eggs 30s, Cap Buruh Cooking Oil 5kg,
# Faiza Imported White Rice 10kg, Coarse White Sugar 1kg, Holland Onion 1kg,
# Imported Garlic 1kg, Ginger 1kg, Tomato 1kg, Cauliflower 1kg,
# Beijing Cabbage 1kg, Cap Sauh Wheat Flour 1kg, Ikan Kembung 1kg,
# Kara Coconut Milk 200ml, Maggi Kari 5x79g
BASKET_ITEM_CODES: list[int] = [
    1,
    1110,
    263,
    2066,
    1589,
    129,
    1564,
    95,
    114,
    1481,
    1458,
    917,
    1476,
    1611,
    1976,
]

COICOP_DIVISIONS: dict[str, str] = {
    "overall": "Overall",
    "01": "Food & Beverages",
    "02": "Alcoholic Beverages & Tobacco",
    "03": "Clothing & Footwear",
    "04": "Housing, Water, Electricity & Gas",
    "05": "Furnishings & Household Maintenance",
    "06": "Health",
    "07": "Transport",
    "08": "Information & Communication",
    "09": "Recreation, Sport & Culture",
    "10": "Education Services",
    "11": "Restaurants & Accommodation",
    "12": "Insurance & Financial Services",
    "13": "Personal Care & Miscellaneous",
}

FUEL_PARAMS: dict[str, int | float | str] = {
    "budi95_monthly_cap_l": 300,
    "pre_sep2025_ron95_rm": 2.05,
    "pre_jul2026_diesel_em_rm": 2.15,
    "budi_madani_cash_rm": 200,
    "budi95_launch_date": "2025-09-30",
    "eastmsia_transition_date": "2026-07-01",
}

OUTLIER_MAX_RATIO: float = 4.0
OUTLIER_MIN_RATIO: float = 0.2

STATE_MACRO_FALLBACK: set[str] = {
    "Perlis",
    "W.P. Kuala Lumpur",
    "W.P. Labuan",
    "W.P. Putrajaya",
}
