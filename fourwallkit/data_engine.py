"""120-Store Four-Wall P&L generation/loading and Haversine <= 3 km spatial cannibalization."""

from __future__ import annotations

from pathlib import Path
from typing import Tuple

import numpy as np
import pandas as pd

EARTH_RADIUS_KM = 6371.0
REGIONS = ("North", "South", "West", "East")

# City hubs per region: (city_name, base_lat, base_lon, tier_multiplier)
REGION_CITIES = {
    "North": [
        ("Delhi Connaught", 28.6315, 77.2167, 1.18),
        ("Gurugram CyberHub", 28.4950, 77.0895, 1.14),
        ("Noida Sector 18", 28.5708, 77.3261, 1.04),
        ("Jaipur MI Road", 26.9154, 75.8058, 0.94),
        ("Chandigarh Sec 17", 30.7398, 76.7830, 1.00),
        ("Lucknow Hazratganj", 26.8500, 80.9499, 0.90),
    ],
    "South": [
        ("Bengaluru Indiranagar", 12.9784, 77.6408, 1.20),
        ("Chennai T. Nagar", 13.0418, 80.2341, 1.08),
        ("Hyderabad Jubilee", 17.4326, 78.4071, 1.12),
        ("Kochi MG Road", 9.9699, 76.2869, 0.95),
        ("Coimbatore RS Puram", 11.0085, 76.9511, 0.92),
        ("Mysuru Sayyaji Rao", 12.3118, 76.6529, 0.88),
    ],
    "West": [
        ("Mumbai Bandra", 19.0596, 72.8295, 1.25),
        ("Pune FC Road", 18.5229, 73.8414, 1.07),
        ("Ahmedabad CG Road", 23.0338, 72.5612, 1.02),
        ("Surat Dumas Road", 21.1587, 72.7798, 0.96),
        ("Thane Ghodbunder", 19.2183, 72.9781, 1.01),
        ("Indore Vijay Nagar", 22.7533, 75.8937, 0.91),
    ],
    "East": [
        ("Kolkata Park Street", 22.5535, 88.3525, 1.10),
        ("Salt Lake Sec V", 22.5735, 88.4331, 1.05),
        ("Bhubaneswar Janpath", 20.2758, 85.8416, 0.93),
        ("Patna Boring Road", 25.6152, 85.1149, 0.89),
        ("Guwahati GS Road", 26.1542, 91.7738, 0.91),
        ("Ranchi Main Road", 23.3629, 85.3256, 0.87),
    ],
}

STREET_SUFFIXES = [
    "High Street",
    "Galleria",
    "Central Mall",
    "Arcade",
    "Plaza",
    "Square",
    "Promenade",
    "Corner",
]


def compute_fourwall_kpis(df: pd.DataFrame) -> pd.DataFrame:
    """Compute standardized Four-Wall EBITDA waterfall & KPI ratios prior to corporate overhead."""
    out = df.copy()
    out["gross_margin_m"] = (out["annual_sales_m"] - out["cogs_m"]).round(4)
    out["four_wall_ebitda_m"] = (
        out["gross_margin_m"]
        - out["shrinkage_cost_m"]
        - out["store_payroll_m"]
        - out["occupancy_rent_m"]
    ).round(4)

    sales_safe = out["annual_sales_m"].replace(0, np.nan)
    sqft_safe = out["store_sqft"].replace(0, np.nan)

    out["sales_per_sqft_inr"] = ((out["annual_sales_m"] * 1_000_000.0) / sqft_safe).round(2)
    out["gross_margin_pct"] = (out["gross_margin_m"] / sales_safe).round(6)
    out["shrinkage_pct"] = (out["shrinkage_cost_m"] / sales_safe).round(6)
    out["store_payroll_pct"] = (out["store_payroll_m"] / sales_safe).round(6)
    out["occupancy_pct"] = (out["occupancy_rent_m"] / sales_safe).round(6)
    out["ebitda_margin_pct"] = (out["four_wall_ebitda_m"] / sales_safe).round(6)
    return out


def generate_synthetic_stores(seed: int = 42, stores_per_region: int = 30) -> pd.DataFrame:
    """Deterministically generate 120 retail stores (30 per region) with realistic <=3 km clusters."""
    rng = np.random.default_rng(seed)
    records = []
    store_idx = 1

    for region in REGIONS:
        cities = REGION_CITIES[region]
        for i in range(stores_per_region):
            # First 14 stores in each region form tight urban clusters (<= 3 km pairs)
            # in the top 3 anchor cities; remaining 16 spread across metro suburbs & tier-2 hubs.
            if i < 14:
                city_idx = i % 3
                city_name, base_lat, base_lon, mult = cities[city_idx]
                # Tight cluster offset (~0.4 km to 2.2 km)
                lat_off = rng.uniform(-0.0085, 0.0085)
                lon_off = rng.uniform(-0.0085, 0.0085)
            else:
                city_idx = i % len(cities)
                city_name, base_lat, base_lon, mult = cities[city_idx]
                # Dispersed suburban/regional offset (~5 km to 20 km)
                angle = (i * 1.17) + rng.uniform(-0.2, 0.2)
                radius_deg = rng.uniform(0.055, 0.16)
                lat_off = radius_deg * np.cos(angle)
                lon_off = radius_deg * np.sin(angle)

            lat = round(float(base_lat + lat_off), 6)
            lon = round(float(base_lon + lon_off), 6)

            store_sqft = int(rng.integers(3200, 11800))
            lease_rem = int(rng.integers(1, 13))
            store_age_yrs = int(rng.integers(1, 14))

            # Assign archetype so portfolio has star performers, remodel candidates,
            # relocate-needed high-rent traps, and structural loss-makers.
            archetype_roll = rng.random()
            if archetype_roll < 0.30:
                archetype = "Star_Flagship"
                sales_sqft_base = rng.uniform(14500, 22500) * mult
                gm_pct = rng.uniform(0.355, 0.415)
                shrink_pct = rng.uniform(0.011, 0.018)
                payroll_pct = rng.uniform(0.110, 0.135)
                rent_pct = rng.uniform(0.080, 0.115)
            elif archetype_roll < 0.65:
                archetype = "Aging_Core"
                sales_sqft_base = rng.uniform(10200, 14800) * mult
                gm_pct = rng.uniform(0.320, 0.365)
                shrink_pct = rng.uniform(0.018, 0.027)
                payroll_pct = rng.uniform(0.130, 0.155)
                rent_pct = rng.uniform(0.105, 0.140)
            elif archetype_roll < 0.85:
                archetype = "High_Rent_Drag"
                sales_sqft_base = rng.uniform(8200, 11800) * mult
                gm_pct = rng.uniform(0.295, 0.335)
                shrink_pct = rng.uniform(0.022, 0.032)
                payroll_pct = rng.uniform(0.145, 0.172)
                rent_pct = rng.uniform(0.155, 0.205)
            else:
                archetype = "Distressed_Tail"
                sales_sqft_base = rng.uniform(5800, 8800) * mult
                gm_pct = rng.uniform(0.265, 0.305)
                shrink_pct = rng.uniform(0.026, 0.038)
                payroll_pct = rng.uniform(0.158, 0.190)
                rent_pct = rng.uniform(0.160, 0.215)

            annual_sales_m = round((store_sqft * sales_sqft_base) / 1_000_000.0, 4)
            avg_ticket_inr = rng.uniform(950, 1650)
            annual_footfall = int((annual_sales_m * 1_000_000.0) / (avg_ticket_inr * rng.uniform(0.42, 0.68)))

            cogs_m = round(annual_sales_m * (1.0 - gm_pct), 4)
            shrinkage_cost_m = round(annual_sales_m * shrink_pct, 4)
            store_payroll_m = round(annual_sales_m * payroll_pct, 4)
            occupancy_rent_m = round(annual_sales_m * rent_pct, 4)

            suffix = STREET_SUFFIXES[(store_idx + i) % len(STREET_SUFFIXES)]
            store_name = f"{city_name.split()[0]} {suffix} #{store_idx:03d}"

            records.append(
                {
                    "store_id": f"STR-{store_idx:03d}",
                    "store_name": store_name,
                    "region": region,
                    "city": city_name,
                    "latitude": lat,
                    "longitude": lon,
                    "store_archetype": archetype,
                    "store_age_years": store_age_yrs,
                    "lease_remaining_years": lease_rem,
                    "store_sqft": store_sqft,
                    "annual_footfall": annual_footfall,
                    "annual_sales_m": annual_sales_m,
                    "cogs_m": cogs_m,
                    "shrinkage_cost_m": shrinkage_cost_m,
                    "store_payroll_m": store_payroll_m,
                    "occupancy_rent_m": occupancy_rent_m,
                }
            )
            store_idx += 1

    df = pd.DataFrame(records)
    return compute_fourwall_kpis(df)


def load_or_generate_stores(
    data_raw_dir: str | Path | None = None,
    seed: int = 42,
) -> Tuple[pd.DataFrame, str]:
    """Auto-load raw store P&L CSVs from data/raw/ if present; else generate 120 stores."""
    if data_raw_dir is None:
        data_raw_dir = Path(__file__).resolve().parent.parent / "data" / "raw"
    else:
        data_raw_dir = Path(data_raw_dir)

    csv_files = sorted(data_raw_dir.glob("*.csv")) if data_raw_dir.exists() else []
    if csv_files:
        frames = [pd.read_csv(f) for f in csv_files]
        raw_df = pd.concat(frames, ignore_index=True)
        df = compute_fourwall_kpis(raw_df)
        source = f"csv:{','.join(f.name for f in csv_files)}"
        return df, source

    df = generate_synthetic_stores(seed=seed, stores_per_region=30)
    return df, "synthetic_seed_42"


def haversine_distance_matrix(lats: np.ndarray, lons: np.ndarray) -> np.ndarray:
    """Compute vectorized N x N Haversine distance matrix in kilometers."""
    lat_rad = np.radians(lats)
    lon_rad = np.radians(lons)

    dlat = lat_rad[:, None] - lat_rad[None, :]
    dlon = lon_rad[:, None] - lon_rad[None, :]

    a = (
        np.sin(dlat / 2.0) ** 2
        + np.cos(lat_rad[:, None]) * np.cos(lat_rad[None, :]) * (np.sin(dlon / 2.0) ** 2)
    )
    c = 2.0 * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))
    dist_km = EARTH_RADIUS_KM * c
    np.fill_diagonal(dist_km, 0.0)
    return dist_km


def compute_spatial_cannibalization(
    stores_df: pd.DataFrame,
    radius_km: float = 3.0,
    base_transfer_rate: float = 0.22,
    max_discount: float = 0.45,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Flag sister stores within <= radius_km and compute Remodel transfer_factor discounts."""
    df = stores_df.copy().reset_index(drop=True)
    lats = df["latitude"].to_numpy(dtype=float)
    lons = df["longitude"].to_numpy(dtype=float)
    dist_mat = haversine_distance_matrix(lats, lons)

    n = len(df)
    eye_mask = np.eye(n, dtype=bool)
    within_mask = (dist_mat <= radius_km) & (~eye_mask)

    # Proximity weight decays linearly from 1.0 at 0 km to 0.0 at radius_km
    proximity_mat = np.where(within_mask, np.maximum(0.0, 1.0 - (dist_mat / radius_km)), 0.0)
    pair_discount_mat = base_transfer_rate * proximity_mat

    # Per-store spatial cannibalization summary
    neighbor_counts = within_mask.sum(axis=1)
    total_discount = np.minimum(max_discount, pair_discount_mat.sum(axis=1))
    transfer_factors = np.round(1.0 - total_discount, 4)

    dist_no_self = np.where(eye_mask, np.inf, dist_mat)
    nearest_km = np.round(dist_no_self.min(axis=1), 4)

    df["cluster_neighbor_count"] = neighbor_counts.astype(int)
    df["is_clustered_3km"] = df["cluster_neighbor_count"] > 0
    df["nearest_sister_km"] = nearest_km
    df["cannibalization_discount"] = np.round(total_discount, 4)
    df["transfer_factor"] = transfer_factors

    # Build unique upper-triangle pair table for <= radius_km
    pair_rows = []
    i_idx, j_idx = np.where(np.triu(within_mask, k=1))
    for i, j in zip(i_idx, j_idx):
        d_km = round(float(dist_mat[i, j]), 4)
        prox_w = round(float(max(0.0, 1.0 - d_km / radius_km)), 4)
        pair_disc = round(float(base_transfer_rate * prox_w), 4)
        if d_km <= 1.0:
            risk_tier = "HIGH"
        elif d_km <= 2.0:
            risk_tier = "MEDIUM"
        else:
            risk_tier = "LOW"
        pair_rows.append(
            {
                "store_a": df.loc[i, "store_id"],
                "store_a_name": df.loc[i, "store_name"],
                "city_a": df.loc[i, "city"],
                "region_a": df.loc[i, "region"],
                "store_b": df.loc[j, "store_id"],
                "store_b_name": df.loc[j, "store_name"],
                "city_b": df.loc[j, "city"],
                "region_b": df.loc[j, "region"],
                "distance_km": d_km,
                "proximity_weight": prox_w,
                "pair_transfer_discount": pair_disc,
                "cluster_risk_tier": risk_tier,
            }
        )

    pairs_df = pd.DataFrame(pair_rows)
    if not pairs_df.empty:
        pairs_df = pairs_df.sort_values("distance_km", ascending=True).reset_index(drop=True)
    return df, pairs_df
