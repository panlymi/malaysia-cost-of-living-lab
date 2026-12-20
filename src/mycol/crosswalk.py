"""District crosswalk mapping PriceCatcher districts to OpenDOSM geographies."""

from __future__ import annotations

import pandas as pd

from mycol.config import STATE_MACRO_FALLBACK

# Verified 50-entry mapping: (pc_state, pc_district) -> (od_state, od_district, macro_fallback_level)
DISTRICT_CROSSWALK: dict[tuple[str, str], tuple[str, str, str]] = {
    # Johor
    ("Johor", "Ledang"): ("Johor", "Tangkak", "district"),
    # Kelantan
    ("Kelantan", "Dabong"): ("Kelantan", "Kuala Krai", "district"),
    ("Kelantan", "Lojing"): ("Kelantan", "Kecil Lojing", "district"),
    # Negeri Sembilan
    ("Negeri Sembilan", "Bahau"): ("Negeri Sembilan", "Jempol", "district"),
    ("Negeri Sembilan", "Gemas"): ("Negeri Sembilan", "Tampin", "district"),
    ("Negeri Sembilan", "Johol"): ("Negeri Sembilan", "Kuala Pilah", "district"),
    ("Negeri Sembilan", "Rompin"): ("Negeri Sembilan", "Jempol", "district"),
    # Perak
    ("Perak", "Gerik"): ("Perak", "Hulu Perak", "district"),
    ("Perak", "Larut, Matang & Selama"): ("Perak", "Larut & Matang", "district"),
    ("Perak", "Parit Buntar"): ("Perak", "Kerian", "district"),
    ("Perak", "Tapah"): ("Perak", "Batang Padang", "district"),
    # Perlis (state-level macro fallback)
    ("Perlis", "Arau"): ("Perlis", "Perlis", "state"),
    ("Perlis", "Kangar"): ("Perlis", "Perlis", "state"),
    ("Perlis", "Padang Besar"): ("Perlis", "Perlis", "state"),
    # Pulau Pinang
    ("Pulau Pinang", "Seberang Perai Selatan"): ("Pulau Pinang", "S.P. Selatan", "district"),
    ("Pulau Pinang", "Seberang Perai Tengah"): ("Pulau Pinang", "S.P.Tengah", "district"),
    ("Pulau Pinang", "Seberang Perai Utara"): ("Pulau Pinang", "S.P.Utara", "district"),
    # Sabah
    ("Sabah", "Kimanis"): ("Sabah", "Papar", "district"),
    ("Sabah", "Sook"): ("Sabah", "Keningau", "district"),
    ("Sabah", "Tamparuli"): ("Sabah", "Tuaran", "district"),
    # Sarawak
    ("Sarawak", "Balingian"): ("Sarawak", "Mukah", "district"),
    ("Sarawak", "Batu Niah"): ("Sarawak", "Subis", "district"),
    ("Sarawak", "Bekenu"): ("Sarawak", "Subis", "district"),
    ("Sarawak", "Engkelili"): ("Sarawak", "Lubok antu", "district"),
    ("Sarawak", "Kota Padawan"): ("Sarawak", "Kuching", "district"),
    ("Sarawak", "Kota Samarahan"): ("Sarawak", "Samarahan", "district"),
    ("Sarawak", "Lubok Antu"): ("Sarawak", "Lubok antu", "district"),
    ("Sarawak", "Meradong"): ("Sarawak", "Maradong", "district"),
    ("Sarawak", "Sibujaya"): ("Sarawak", "Sibu", "district"),
    # Selangor
    ("Selangor", "Hulu Langat"): ("Selangor", "Ulu Langat", "district"),
    ("Selangor", "Hulu Selangor"): ("Selangor", "Ulu Selangor", "district"),
    ("Selangor", "Petaling Jaya"): ("Selangor", "Petaling", "district"),
    ("Selangor", "Rawang"): ("Selangor", "Gombak", "district"),
    # Terengganu
    ("Terengganu", "Hulu Terengganu"): ("Terengganu", "Hulu", "district"),
    # W.P. Kuala Lumpur (11 districts -> state-level macro fallback)
    ("W.P. Kuala Lumpur", "Bandar Tun Razak"): ("W.P. Kuala Lumpur", "W.P. Kuala Lumpur", "state"),
    ("W.P. Kuala Lumpur", "Batu"): ("W.P. Kuala Lumpur", "W.P. Kuala Lumpur", "state"),
    ("W.P. Kuala Lumpur", "Bukit Bintang"): ("W.P. Kuala Lumpur", "W.P. Kuala Lumpur", "state"),
    ("W.P. Kuala Lumpur", "Cheras"): ("W.P. Kuala Lumpur", "W.P. Kuala Lumpur", "state"),
    ("W.P. Kuala Lumpur", "Kepong"): ("W.P. Kuala Lumpur", "W.P. Kuala Lumpur", "state"),
    ("W.P. Kuala Lumpur", "Lembah Pantai"): ("W.P. Kuala Lumpur", "W.P. Kuala Lumpur", "state"),
    ("W.P. Kuala Lumpur", "Segambut"): ("W.P. Kuala Lumpur", "W.P. Kuala Lumpur", "state"),
    ("W.P. Kuala Lumpur", "Seputeh"): ("W.P. Kuala Lumpur", "W.P. Kuala Lumpur", "state"),
    ("W.P. Kuala Lumpur", "Setiawangsa"): ("W.P. Kuala Lumpur", "W.P. Kuala Lumpur", "state"),
    ("W.P. Kuala Lumpur", "Titiwangsa"): ("W.P. Kuala Lumpur", "W.P. Kuala Lumpur", "state"),
    ("W.P. Kuala Lumpur", "Wangsa Maju"): ("W.P. Kuala Lumpur", "W.P. Kuala Lumpur", "state"),
    # W.P. Labuan (3 districts -> state-level macro fallback)
    ("W.P. Labuan", "Kawasan Bandar"): ("W.P. Labuan", "W.P. Labuan", "state"),
    ("W.P. Labuan", "Kawasan Luar Bandar"): ("W.P. Labuan", "W.P. Labuan", "state"),
    ("W.P. Labuan", "W.P Labuan"): ("W.P. Labuan", "W.P. Labuan", "state"),
    # W.P. Putrajaya
    ("W.P. Putrajaya", "Wp Putrajaya"): ("W.P. Putrajaya", "W.P. Putrajaya", "state"),
    ("W.P. Putrajaya", "Cyberjaya"): ("Selangor", "Sepang", "district"),
}


def canonicalize_district(state: str, district: str) -> tuple[str, str, str]:
    """Map a PriceCatcher ``(state, district)`` pair to OpenDOSM geography.

    Returns ``(od_state, od_district, macro_fallback_level)`` where
    ``macro_fallback_level`` is either ``"district"`` or ``"state"``.
    """
    clean_state = "" if state is None or pd.isna(state) else str(state).strip()
    clean_district = "" if district is None or pd.isna(district) else str(district).strip()

    key = (clean_state, clean_district)
    if key in DISTRICT_CROSSWALK:
        return DISTRICT_CROSSWALK[key]

    if clean_state in STATE_MACRO_FALLBACK:
        return (clean_state, clean_state, "state")

    return (clean_state, clean_district, "district")


def apply_crosswalk(df: pd.DataFrame) -> pd.DataFrame:
    """Return a copy of ``df`` with ``od_state``, ``od_district``, and ``macro_fallback_level``."""
    missing = {"state", "district"} - set(df.columns)
    if missing:
        raise ValueError(f"DataFrame missing required columns for crosswalk: {sorted(missing)}")

    out = df.copy()
    if out.empty:
        out["od_state"] = pd.Series(dtype="object")
        out["od_district"] = pd.Series(dtype="object")
        out["macro_fallback_level"] = pd.Series(dtype="object")
        return out

    mapped = [
        canonicalize_district(s, d)
        for s, d in zip(out["state"], out["district"], strict=True)
    ]
    out["od_state"] = [m[0] for m in mapped]
    out["od_district"] = [m[1] for m in mapped]
    out["macro_fallback_level"] = [m[2] for m in mapped]
    return out
