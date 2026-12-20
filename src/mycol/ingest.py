"""Data ingestion layer for OpenDOSM, Data Catalogue, and PriceCatcher datasets."""

from __future__ import annotations

import json
import logging
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import requests

from mycol.config import (
    DATA_CATALOGUE_API,
    DATA_RAW_DIR,
    DOSM_DISTRICT_GEOJSON_URL,
    DOSM_STORAGE_BASE,
    OPENDOSM_API,
    PRICECATCHER_BASE,
)
from mycol.crosswalk import apply_crosswalk

logger = logging.getLogger(__name__)

MYT = timezone(timedelta(hours=8))
DEFAULT_HEADERS = {
    "User-Agent": "malaysia-cost-of-living-lab/0.1 (+https://data.gov.my)",
    "Accept": "application/json, application/octet-stream, */*",
}
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


def _make_session() -> requests.Session:
    session = requests.Session()
    session.headers.update(DEFAULT_HEADERS)
    return session


def _request_with_retry(
    session: requests.Session,
    method: str,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    timeout: int = 60,
    max_retries: int = 4,
    base_delay: float = 1.0,
) -> requests.Response:
    """Execute an HTTP request with exponential backoff on retryable errors."""
    last_exc: Exception | None = None
    last_resp: requests.Response | None = None

    for attempt in range(max_retries + 1):
        try:
            resp = session.request(method, url, params=params, timeout=timeout)
            if resp.status_code not in RETRYABLE_STATUS_CODES:
                return resp
            last_resp = resp
            logger.warning(
                "HTTP %s for %s (attempt %d/%d)",
                resp.status_code,
                url,
                attempt + 1,
                max_retries + 1,
            )
        except requests.RequestException as exc:
            last_exc = exc
            logger.warning(
                "Request error for %s: %s (attempt %d/%d)",
                url,
                exc,
                attempt + 1,
                max_retries + 1,
            )

        if attempt < max_retries:
            retry_after = last_resp.headers.get("Retry-After") if last_resp is not None else None
            if retry_after is not None:
                try:
                    sleep_s = max(float(retry_after), base_delay)
                except ValueError:
                    sleep_s = base_delay * (2**attempt)
            else:
                sleep_s = base_delay * (2**attempt)
            time.sleep(min(sleep_s, 30.0))

    if last_resp is not None:
        return last_resp
    assert last_exc is not None
    raise last_exc


def _download_file(
    session: requests.Session,
    url: str,
    dest: Path,
    *,
    refresh: bool = False,
    timeout: int = 120,
) -> Path:
    """Download a binary file (e.g., Parquet) into ``dest`` with caching."""
    if dest.exists() and not refresh:
        return dest

    dest.parent.mkdir(parents=True, exist_ok=True)
    resp = _request_with_retry(session, "GET", url, timeout=timeout)
    resp.raise_for_status()

    tmp_path = dest.with_suffix(dest.suffix + ".part")
    tmp_path.write_bytes(resp.content)
    tmp_path.replace(dest)
    return dest


def _fetch_api_json(
    session: requests.Session,
    base_url: str,
    *,
    dataset_id: str,
    date_start: str | None = None,
    single_filter: str | None = None,
    limit: int = 5000,
    mirror_url: str | None = None,
    mirror_cache: Path | None = None,
    refresh: bool = False,
) -> tuple[pd.DataFrame, bool]:
    """Fetch rows from an OpenDOSM or Data Catalogue endpoint with Parquet mirror fallback.

    OpenDOSM PITFALL: Never pass two ``filter=`` parameters in one URL; pass at most
    one ``filter=val@col`` and apply secondary filters in pandas.

    Returns ``(dataframe, used_mirror)``.
    """
    params: dict[str, Any] = {"id": dataset_id, "limit": limit}
    if date_start:
        params["date_start"] = date_start
    if single_filter:
        params["filter"] = single_filter

    resp = _request_with_retry(session, "GET", base_url, params=params, timeout=60)
    if resp.status_code in RETRYABLE_STATUS_CODES and mirror_url:
        logger.warning(
            "API %s returned HTTP %s; falling back to Parquet mirror %s",
            dataset_id,
            resp.status_code,
            mirror_url,
        )
        cache_path = mirror_cache or (DATA_RAW_DIR / f"{dataset_id}_mirror.parquet")
        _download_file(session, mirror_url, cache_path, refresh=refresh)
        return pd.read_parquet(cache_path), True

    resp.raise_for_status()
    payload = resp.json()
    if isinstance(payload, dict) and "data" in payload:
        rows = payload["data"]
    elif isinstance(payload, list):
        rows = payload
    else:
        raise ValueError(f"Unexpected JSON payload structure for {dataset_id}: {type(payload)}")

    return pd.DataFrame(rows), False


def _strip_string_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Strip leading/trailing whitespace from all string/object columns containing strings."""
    out = df.copy()
    for col in out.columns:
        dtype = out[col].dtype
        if pd.api.types.is_string_dtype(dtype) or dtype == "object":
            mask = out[col].notna()
            if mask.any() and out.loc[mask, col].map(lambda v: isinstance(v, str)).all():
                out[col] = out[col].str.strip()
    return out


def _coerce_dates(df: pd.DataFrame, col: str = "date") -> pd.DataFrame:
    if col in df.columns:
        df = df.copy()
        df[col] = pd.to_datetime(df[col], errors="coerce")
    return df


def _coerce_numeric(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    df = df.copy()
    for col in cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").astype("float64")
    return df


def _normalize_division_col(df: pd.DataFrame) -> pd.DataFrame:
    if "division" in df.columns:
        df = df.copy()
        df["division"] = df["division"].astype(str).str.strip()
    return df


def _save_cache(df: pd.DataFrame, cache_path: Path) -> None:
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = cache_path.with_suffix(cache_path.suffix + ".part")
    df.to_parquet(tmp_path, index=False)
    tmp_path.replace(cache_path)


def fetch_cpi_core(*, refresh: bool = False, session: requests.Session | None = None) -> pd.DataFrame:
    """Fetch national core CPI (2018-01 onwards). Handles null index for division '02' as NaN."""
    cache_path = DATA_RAW_DIR / "cpi_core.parquet"
    if cache_path.exists() and not refresh:
        df = pd.read_parquet(cache_path)
        return _normalize_division_col(_coerce_numeric(_coerce_dates(df), ["index"]))

    sess = session or _make_session()
    df, used_mirror = _fetch_api_json(
        sess,
        OPENDOSM_API,
        dataset_id="cpi_core",
        date_start="2018-01-01@date",
        limit=5000,
        mirror_url=f"{DOSM_STORAGE_BASE}/cpi/cpi_core.parquet",
        mirror_cache=DATA_RAW_DIR / "cpi_core_mirror.parquet",
        refresh=refresh,
    )
    df = _coerce_dates(df)
    if used_mirror and "date" in df.columns:
        df = df[df["date"] >= pd.Timestamp("2018-01-01")].copy()
    df = _normalize_division_col(df)
    df = _coerce_numeric(df, ["index"])
    df = _strip_string_columns(df)
    if "date" in df.columns:
        df = df.sort_values([c for c in ["date", "division"] if c in df.columns]).reset_index(drop=True)
    _save_cache(df, cache_path)
    return df


def fetch_cpi_headline(*, refresh: bool = False, session: requests.Session | None = None) -> pd.DataFrame:
    """Fetch national headline CPI (2017-01 onwards)."""
    cache_path = DATA_RAW_DIR / "cpi_headline.parquet"
    if cache_path.exists() and not refresh:
        df = pd.read_parquet(cache_path)
        return _normalize_division_col(_coerce_numeric(_coerce_dates(df), ["index"]))

    sess = session or _make_session()
    df, used_mirror = _fetch_api_json(
        sess,
        OPENDOSM_API,
        dataset_id="cpi_headline",
        date_start="2017-01-01@date",
        limit=5000,
        mirror_url=f"{DOSM_STORAGE_BASE}/cpi/cpi_headline.parquet",
        mirror_cache=DATA_RAW_DIR / "cpi_headline_mirror.parquet",
        refresh=refresh,
    )
    df = _coerce_dates(df)
    if used_mirror and "date" in df.columns:
        df = df[df["date"] >= pd.Timestamp("2017-01-01")].copy()
    df = _normalize_division_col(df)
    df = _coerce_numeric(df, ["index"])
    df = _strip_string_columns(df)
    if "date" in df.columns:
        df = df.sort_values([c for c in ["date", "division"] if c in df.columns]).reset_index(drop=True)
    _save_cache(df, cache_path)
    return df


def fetch_cpi_state_inflation(
    *, refresh: bool = False, session: requests.Session | None = None
) -> pd.DataFrame:
    """Fetch state CPI inflation for divisions 'overall', '01', and '07' (2023-01 onwards).

    Issues one API request per division to avoid truncation and dual-filter pitfalls.
    """
    cache_path = DATA_RAW_DIR / "cpi_state_inflation.parquet"
    if cache_path.exists() and not refresh:
        df = pd.read_parquet(cache_path)
        return _normalize_division_col(_coerce_numeric(_coerce_dates(df), ["inflation_yoy", "inflation_mom"]))

    sess = session or _make_session()
    divisions = ["overall", "01", "07"]
    parts: list[pd.DataFrame] = []
    mirror_url = f"{DOSM_STORAGE_BASE}/cpi/cpi_2d_state_inflation.parquet"

    for div in divisions:
        part, used_mirror = _fetch_api_json(
            sess,
            OPENDOSM_API,
            dataset_id="cpi_state_inflation",
            date_start="2023-01-01@date",
            single_filter=f"{div}@division",
            limit=5000,
            mirror_url=mirror_url,
            mirror_cache=DATA_RAW_DIR / "cpi_state_inflation_mirror.parquet",
            refresh=refresh,
        )
        part = _coerce_dates(part)
        part = _normalize_division_col(part)
        if used_mirror:
            if "date" in part.columns:
                part = part[part["date"] >= pd.Timestamp("2023-01-01")]
            if "division" in part.columns:
                part = part[part["division"] == div]
        parts.append(part)

    df = pd.concat(parts, ignore_index=True)
    df = _strip_string_columns(df)
    df = _coerce_numeric(df, ["inflation_yoy", "inflation_mom", "index"])
    sort_cols = [c for c in ["date", "state", "division"] if c in df.columns]
    if sort_cols:
        df = df.sort_values(sort_cols).reset_index(drop=True)
    _save_cache(df, cache_path)
    return df


def _fetch_hies_table(
    dataset_id: str,
    limit: int,
    numeric_cols: list[str],
    *,
    refresh: bool = False,
    session: requests.Session | None = None,
) -> pd.DataFrame:
    cache_path = DATA_RAW_DIR / f"{dataset_id}.parquet"
    if cache_path.exists() and not refresh:
        df = pd.read_parquet(cache_path)
        return _coerce_numeric(_coerce_dates(df), numeric_cols)

    sess = session or _make_session()
    df, _ = _fetch_api_json(
        sess,
        OPENDOSM_API,
        dataset_id=dataset_id,
        limit=limit,
        mirror_url=f"{DOSM_STORAGE_BASE}/hies/{dataset_id}.parquet",
        mirror_cache=DATA_RAW_DIR / f"{dataset_id}_mirror.parquet",
        refresh=refresh,
    )
    df = _coerce_dates(df)
    df = _strip_string_columns(df)
    df = _coerce_numeric(df, numeric_cols)
    sort_cols = [c for c in ["date", "state", "district"] if c in df.columns]
    if sort_cols:
        df = df.sort_values(sort_cols).reset_index(drop=True)
    _save_cache(df, cache_path)
    return df


def fetch_hies_district(
    *, refresh: bool = False, session: requests.Session | None = None
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Fetch district HIES tables: ``(inequality_df, income_df, poverty_df)``."""
    sess = session or _make_session()
    inequality_df = _fetch_hies_table(
        "hh_inequality_district", 2000, ["gini"], refresh=refresh, session=sess
    )
    income_df = _fetch_hies_table(
        "hh_income_district",
        2000,
        ["income_mean", "income_median"],
        refresh=refresh,
        session=sess,
    )
    poverty_df = _fetch_hies_table(
        "hh_poverty_district",
        2000,
        ["poverty_absolute", "poverty_relative", "poverty_hardcore"],
        refresh=refresh,
        session=sess,
    )
    return inequality_df, income_df, poverty_df


def fetch_hies_state(
    *, refresh: bool = False, session: requests.Session | None = None
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Fetch state HIES tables: ``(inequality_state_df, income_state_df)``."""
    sess = session or _make_session()
    inequality_state_df = _fetch_hies_table(
        "hh_inequality_state", 500, ["gini"], refresh=refresh, session=sess
    )
    income_state_df = _fetch_hies_table(
        "hh_income_state",
        500,
        ["income_mean", "income_median"],
        refresh=refresh,
        session=sess,
    )
    return inequality_state_df, income_state_df


def fetch_gdp_district(
    *, refresh: bool = False, session: requests.Session | None = None
) -> pd.DataFrame:
    """Fetch district real GDP (total sector ``p0``, ``series == 'abs'``, RM million constant 2015)."""
    cache_path = DATA_RAW_DIR / "gdp_district_real_supply.parquet"
    if cache_path.exists() and not refresh:
        df = pd.read_parquet(cache_path)
        return _coerce_numeric(_coerce_dates(df), ["value"])

    sess = session or _make_session()
    df, used_mirror = _fetch_api_json(
        sess,
        OPENDOSM_API,
        dataset_id="gdp_district_real_supply",
        date_start="2020-01-01@date",
        single_filter="p0@sector",
        limit=2000,
        mirror_url=f"{DOSM_STORAGE_BASE}/gdp/gdp_district_real_supply.parquet",
        mirror_cache=DATA_RAW_DIR / "gdp_district_real_supply_mirror.parquet",
        refresh=refresh,
    )
    df = _coerce_dates(df)
    df = _strip_string_columns(df)
    if used_mirror:
        if "date" in df.columns:
            df = df[df["date"] >= pd.Timestamp("2020-01-01")]
        if "sector" in df.columns:
            df = df[df["sector"] == "p0"]
    if "series" in df.columns:
        df = df[df["series"] == "abs"].copy()
    df = _coerce_numeric(df, ["value"])
    sort_cols = [c for c in ["date", "state", "district"] if c in df.columns]
    if sort_cols:
        df = df.sort_values(sort_cols).reset_index(drop=True)
    _save_cache(df, cache_path)
    return df


def fetch_gdp_state(
    *, refresh: bool = False, session: requests.Session | None = None
) -> pd.DataFrame:
    """Fetch state real GDP (total sector ``p0``, ``series == 'abs'``, 2015 onwards)."""
    cache_path = DATA_RAW_DIR / "gdp_state_real_supply.parquet"
    if cache_path.exists() and not refresh:
        df = pd.read_parquet(cache_path)
        return _coerce_numeric(_coerce_dates(df), ["value"])

    sess = session or _make_session()
    df, used_mirror = _fetch_api_json(
        sess,
        OPENDOSM_API,
        dataset_id="gdp_state_real_supply",
        date_start="2015-01-01@date",
        single_filter="p0@sector",
        limit=1000,
        mirror_url=f"{DOSM_STORAGE_BASE}/gdp/gdp_state_real_supply.parquet",
        mirror_cache=DATA_RAW_DIR / "gdp_state_real_supply_mirror.parquet",
        refresh=refresh,
    )
    df = _coerce_dates(df)
    df = _strip_string_columns(df)
    if used_mirror:
        if "date" in df.columns:
            df = df[df["date"] >= pd.Timestamp("2015-01-01")]
        if "sector" in df.columns:
            df = df[df["sector"] == "p0"]
    if "series" in df.columns:
        df = df[df["series"] == "abs"].copy()
    df = _coerce_numeric(df, ["value"])
    sort_cols = [c for c in ["date", "state"] if c in df.columns]
    if sort_cols:
        df = df.sort_values(sort_cols).reset_index(drop=True)
    _save_cache(df, cache_path)
    return df


def fetch_population_district(
    *, refresh: bool = False, session: requests.Session | None = None
) -> pd.DataFrame:
    """Fetch district population Parquet (total both sexes, overall age & ethnicity, thousands)."""
    raw_path = DATA_RAW_DIR / "population_district.parquet"
    sess = session or _make_session()
    url = f"{DOSM_STORAGE_BASE}/population/population_district.parquet"
    _download_file(sess, url, raw_path, refresh=refresh)

    df = pd.read_parquet(raw_path)
    df = _strip_string_columns(df)
    df = _coerce_dates(df)
    for col, expected in (("sex", "both"), ("age", "overall"), ("ethnicity", "overall")):
        if col in df.columns:
            df = df[df[col] == expected]
    df = _coerce_numeric(df, ["population"])
    sort_cols = [c for c in ["date", "state", "district"] if c in df.columns]
    if sort_cols:
        df = df.sort_values(sort_cols).reset_index(drop=True)
    return df.reset_index(drop=True)


def fetch_fuelprice(
    *, refresh: bool = False, session: requests.Session | None = None
) -> pd.DataFrame:
    """Fetch weekly Malaysian fuel prices (``level`` series, 2024-01 onwards, sorted ascending)."""
    cache_path = DATA_RAW_DIR / "fuelprice.parquet"
    if cache_path.exists() and not refresh:
        df = pd.read_parquet(cache_path)
        df = _coerce_dates(df)
        if "date" in df.columns:
            df = df.sort_values("date").reset_index(drop=True)
        return df

    sess = session or _make_session()
    df, used_mirror = _fetch_api_json(
        sess,
        DATA_CATALOGUE_API,
        dataset_id="fuelprice",
        date_start="2024-01-01@date",
        single_filter="level@series_type",
        limit=2000,
        mirror_url="https://storage.data.gov.my/commodities/fuelprice.parquet",
        mirror_cache=DATA_RAW_DIR / "fuelprice_mirror.parquet",
        refresh=refresh,
    )
    df = _coerce_dates(df)
    df = _strip_string_columns(df)
    if used_mirror:
        if "date" in df.columns:
            df = df[df["date"] >= pd.Timestamp("2024-01-01")]
        if "series_type" in df.columns:
            df = df[df["series_type"] == "level"]

    num_cols = [c for c in ["ron95", "ron97", "diesel", "diesel_eastmsia", "ron95_budi95", "ron95_skps"] if c in df.columns]
    df = _coerce_numeric(df, num_cols)
    if "date" in df.columns:
        df = df.sort_values("date").reset_index(drop=True)
    _save_cache(df, cache_path)
    return df


def discover_latest_pricecatcher_months(
    n: int = 2,
    *,
    session: requests.Session | None = None,
    max_lookback: int = 24,
) -> list[str]:
    """Discover the newest ``n`` available PriceCatcher monthly Parquet files via HTTP HEAD.

    Steps backward from the current Malaysia year-month (UTC+8) and returns
    month strings sorted ascending (e.g., ``["2026-11", "2026-12"]``).
    """
    if n <= 0:
        return []

    sess = session or _make_session()
    now_myt = datetime.now(MYT)
    year, month = now_myt.year, now_myt.month
    found: list[str] = []

    for _ in range(max_lookback):
        ym = f"{year:04d}-{month:02d}"
        url = f"{PRICECATCHER_BASE}/pricecatcher_{ym}.parquet"
        try:
            resp = _request_with_retry(sess, "HEAD", url, timeout=20, max_retries=2)
            if resp.status_code == 200:
                found.append(ym)
                if len(found) == n:
                    break
            elif resp.status_code != 404:
                logger.warning("Unexpected HTTP %s checking %s", resp.status_code, url)
        except requests.RequestException as exc:
            logger.warning("HEAD request failed for %s: %s", url, exc)

        month -= 1
        if month == 0:
            month = 12
            year -= 1

    return sorted(found)


def _clean_prices_frame(prices_df: pd.DataFrame) -> pd.DataFrame:
    """Apply standard PriceCatcher hygiene rules to a prices DataFrame."""
    clean_prices = prices_df.copy()
    if "date" in clean_prices.columns:
        clean_prices["date"] = pd.to_datetime(clean_prices["date"], errors="coerce")
    if "price" in clean_prices.columns:
        clean_prices["price"] = pd.to_numeric(clean_prices["price"], errors="coerce")
    if "item_code" in clean_prices.columns:
        clean_prices["item_code"] = pd.to_numeric(clean_prices["item_code"], errors="coerce")
    if "premise_code" in clean_prices.columns:
        clean_prices["premise_code"] = pd.to_numeric(clean_prices["premise_code"], errors="coerce")

    valid = pd.Series(True, index=clean_prices.index)
    if "item_code" in clean_prices.columns:
        valid &= clean_prices["item_code"].notna() & (clean_prices["item_code"] != -1)
    if "premise_code" in clean_prices.columns:
        valid &= clean_prices["premise_code"].notna() & (clean_prices["premise_code"] != -1)
    if "price" in clean_prices.columns:
        valid &= clean_prices["price"].notna() & (clean_prices["price"] > 0)

    clean_prices = clean_prices.loc[valid].copy()
    if "item_code" in clean_prices.columns:
        clean_prices["item_code"] = clean_prices["item_code"].astype("int64")
    if "premise_code" in clean_prices.columns:
        clean_prices["premise_code"] = clean_prices["premise_code"].astype("int64")
    return clean_prices.reset_index(drop=True)


def clean_pricecatcher_tables(
    prices_df: pd.DataFrame,
    items_df: pd.DataFrame,
    premises_df: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, int, int]:
    """Apply PriceCatcher hygiene rules and district crosswalk.

    Returns ``(clean_prices, clean_items, clean_premises, raw_rows, clean_rows)``.
    """
    raw_rows = int(len(prices_df))
    clean_prices = _clean_prices_frame(prices_df)
    clean_rows = int(len(clean_prices))

    clean_items = _strip_string_columns(items_df)
    if "item_code" in clean_items.columns:
        clean_items["item_code"] = pd.to_numeric(clean_items["item_code"], errors="coerce")
        clean_items = clean_items[
            clean_items["item_code"].notna() & (clean_items["item_code"] != -1)
        ].copy()
        clean_items["item_code"] = clean_items["item_code"].astype("int64")
    clean_items = clean_items.reset_index(drop=True)

    clean_premises = _strip_string_columns(premises_df)
    if "premise_code" in clean_premises.columns:
        clean_premises["premise_code"] = pd.to_numeric(clean_premises["premise_code"], errors="coerce")
        clean_premises = clean_premises[
            clean_premises["premise_code"].notna() & (clean_premises["premise_code"] != -1)
        ].copy()
        clean_premises["premise_code"] = clean_premises["premise_code"].astype("int64")
    clean_premises = apply_crosswalk(clean_premises).reset_index(drop=True)

    return clean_prices, clean_items, clean_premises, raw_rows, clean_rows


def fetch_pricecatcher(
    months: list[str] | None = None,
    refresh: bool = False,
    *,
    session: requests.Session | None = None,
) -> dict[str, Any]:
    """Download, clean, and return PriceCatcher tables and row counts."""
    sess = session or _make_session()
    target_months = list(months) if months is not None else discover_latest_pricecatcher_months(2, session=sess)
    if not target_months:
        raise RuntimeError("Could not discover any available PriceCatcher monthly Parquet files.")

    items_path = _download_file(
        sess,
        f"{PRICECATCHER_BASE}/lookup_item.parquet",
        DATA_RAW_DIR / "lookup_item.parquet",
        refresh=refresh,
    )
    premises_path = _download_file(
        sess,
        f"{PRICECATCHER_BASE}/lookup_premise.parquet",
        DATA_RAW_DIR / "lookup_premise.parquet",
        refresh=refresh,
    )

    monthly_frames: list[pd.DataFrame] = []
    for ym in target_months:
        month_path = _download_file(
            sess,
            f"{PRICECATCHER_BASE}/pricecatcher_{ym}.parquet",
            DATA_RAW_DIR / f"pricecatcher_{ym}.parquet",
            refresh=refresh,
        )
        monthly_frames.append(pd.read_parquet(month_path))

    raw_prices = pd.concat(monthly_frames, ignore_index=True)
    raw_items = pd.read_parquet(items_path)
    raw_premises = pd.read_parquet(premises_path)

    clean_prices, clean_items, clean_premises, raw_rows, clean_rows = clean_pricecatcher_tables(
        raw_prices, raw_items, raw_premises
    )

    return {
        "prices": clean_prices,
        "items": clean_items,
        "premises": clean_premises,
        "months": target_months,
        "raw_rows": raw_rows,
        "clean_rows": clean_rows,
    }


def fetch_district_geojson(
    *,
    refresh: bool = False,
    session: requests.Session | None = None,
) -> dict[str, Any]:
    """Download and cache the official DOSM administrative district GeoJSON."""
    cache_path = DATA_RAW_DIR / "administrative_2_district.geojson"
    own_session = session is None
    sess = session or _make_session()
    try:
        _download_file(sess, DOSM_DISTRICT_GEOJSON_URL, cache_path, refresh=refresh, timeout=120)
    finally:
        if own_session:
            sess.close()
    return json.loads(cache_path.read_text(encoding="utf-8"))


def _shift_ym_back_one_year(ym: str) -> str:
    match = re.fullmatch(r"(\d{4})-(\d{2})", ym.strip())
    if not match:
        raise ValueError(f"Expected YYYY-MM month string, got {ym!r}")
    year, month = int(match.group(1)), int(match.group(2))
    if not (1 <= month <= 12):
        raise ValueError(f"Invalid month in {ym!r}")
    return f"{year - 1:04d}-{month:02d}"


def fetch_pricecatcher_yoy_prior(
    months: list[str],
    *,
    refresh: bool = False,
    session: requests.Session | None = None,
) -> pd.DataFrame | None:
    """Download and clean prior-year PriceCatcher monthly Parquet files for YoY seasonality.

    Returns ``None`` gracefully if no prior-year files are available (e.g. HTTP 404 or network error).
    """
    if not months:
        return None

    prior_months = sorted({_shift_ym_back_one_year(m) for m in months})
    own_session = session is None
    sess = session or _make_session()
    frames: list[pd.DataFrame] = []
    try:
        for prior_ym in prior_months:
            url = f"{PRICECATCHER_BASE}/pricecatcher_{prior_ym}.parquet"
            dest = DATA_RAW_DIR / f"pricecatcher_{prior_ym}.parquet"
            try:
                _download_file(sess, url, dest, refresh=refresh, timeout=120)
                frames.append(pd.read_parquet(dest))
            except (requests.RequestException, OSError) as exc:
                logger.warning("Skipping prior-year PriceCatcher %s: %s", prior_ym, exc)
    finally:
        if own_session:
            sess.close()

    if not frames:
        return None

    combined = pd.concat(frames, ignore_index=True)
    return _clean_prices_frame(combined)


def load_all_data(months: list[str] | None = None, refresh: bool = False) -> dict[str, Any]:
    """Load all macro, household, GDP, population, fuel price, and PriceCatcher datasets."""
    session = _make_session()
    try:
        cpi_core = fetch_cpi_core(refresh=refresh, session=session)
        cpi_headline = fetch_cpi_headline(refresh=refresh, session=session)
        cpi_state_inflation = fetch_cpi_state_inflation(refresh=refresh, session=session)
        hies_ineq_d, hies_inc_d, hies_pov_d = fetch_hies_district(refresh=refresh, session=session)
        hies_ineq_s, hies_inc_s = fetch_hies_state(refresh=refresh, session=session)
        gdp_district = fetch_gdp_district(refresh=refresh, session=session)
        gdp_state = fetch_gdp_state(refresh=refresh, session=session)
        population_district = fetch_population_district(refresh=refresh, session=session)
        fuelprice = fetch_fuelprice(refresh=refresh, session=session)
        pricecatcher = fetch_pricecatcher(months=months, refresh=refresh, session=session)
    finally:
        session.close()

    return {
        "cpi_core": cpi_core,
        "cpi_headline": cpi_headline,
        "cpi_state_inflation": cpi_state_inflation,
        "hies_inequality_district": hies_ineq_d,
        "hies_income_district": hies_inc_d,
        "hies_poverty_district": hies_pov_d,
        "hies_inequality_state": hies_ineq_s,
        "hies_income_state": hies_inc_s,
        "gdp_district": gdp_district,
        "gdp_state": gdp_state,
        "population_district": population_district,
        "fuelprice": fuelprice,
        "pricecatcher": pricecatcher,
    }
