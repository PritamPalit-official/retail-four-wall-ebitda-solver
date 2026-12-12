"""Constrained CapEx Portfolio Optimization (scipy.optimize.milp) & Greedy Baseline."""

from __future__ import annotations

from typing import Dict, Iterable, List

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp

from fourwallkit.data_engine import REGIONS

ACTIONS = ("Hold", "Remodel", "Relocate", "Close")


def build_action_candidates(
    stores_df: pd.DataFrame,
    discount_rate: float = 0.10,
    horizon_years: int = 3,
) -> pd.DataFrame:
    """Build 4 mutually exclusive CapEx action candidates per store (480 rows)."""
    pv_factor = sum(1.0 / ((1.0 + discount_rate) ** t) for t in range(1, horizon_years + 1))
    rows: List[dict] = []

    for row in stores_df.itertuples(index=False):
        sales = float(row.annual_sales_m)
        gm = float(row.gross_margin_m)
        ebitda = float(row.four_wall_ebitda_m)
        sqft = float(row.store_sqft)
        age = float(row.store_age_years)
        lease_rem = float(row.lease_remaining_years)
        rent_pct = float(row.occupancy_pct)
        shrink_pct = float(row.shrinkage_pct)
        transfer_factor = float(row.transfer_factor)
        is_clustered = bool(row.is_clustered_3km)

        # 1. Hold (status quo baseline)
        rows.append(
            {
                "store_id": row.store_id,
                "store_name": row.store_name,
                "region": row.region,
                "city": row.city,
                "action": "Hold",
                "capex_m": 0.0,
                "gross_annual_lift_m": 0.0,
                "transfer_factor": 1.0,
                "net_annual_lift_m": 0.0,
                "incremental_3yr_npv_m": 0.0,
                "is_active": 1,
            }
        )

        # 2. Remodel (subject to <= 3 km spatial cannibalization transfer_factor)
        remodel_capex = round(3.8 + 0.00095 * sqft, 4)
        age_upside = 0.042 + 0.0045 * min(age, 10.0)
        lease_factor = 1.0 if lease_rem >= 4 else 0.78
        gross_remodel_lift = sales * age_upside * lease_factor
        net_remodel_lift = gross_remodel_lift * transfer_factor
        remodel_npv = round(net_remodel_lift * pv_factor - remodel_capex, 4)
        rows.append(
            {
                "store_id": row.store_id,
                "store_name": row.store_name,
                "region": row.region,
                "city": row.city,
                "action": "Remodel",
                "capex_m": remodel_capex,
                "gross_annual_lift_m": round(gross_remodel_lift, 4),
                "transfer_factor": transfer_factor,
                "net_annual_lift_m": round(net_remodel_lift, 4),
                "incremental_3yr_npv_m": remodel_npv,
                "is_active": 1,
            }
        )

        # 3. Relocate (escape high rent / tight cluster cannibalization; higher CapEx)
        relocate_capex = round(6.8 + 0.00115 * sqft, 4)
        sales_uplift = 1.22 if (is_clustered or rent_pct > 0.140) else 1.09
        new_sales = sales * sales_uplift
        new_gm_pct = max(float(row.gross_margin_pct), 0.345)
        new_shrink_pct = min(shrink_pct, 0.016)
        new_payroll_pct = min(float(row.store_payroll_pct), 0.132)
        new_rent_pct = min(rent_pct, 0.095)
        new_ebitda = new_sales * (new_gm_pct - new_shrink_pct - new_payroll_pct - new_rent_pct)
        net_relocate_lift = new_ebitda - ebitda
        relocate_npv = round(net_relocate_lift * pv_factor - relocate_capex, 4)
        rows.append(
            {
                "store_id": row.store_id,
                "store_name": row.store_name,
                "region": row.region,
                "city": row.city,
                "action": "Relocate",
                "capex_m": relocate_capex,
                "gross_annual_lift_m": round(net_relocate_lift, 4),
                "transfer_factor": 1.0,
                "net_annual_lift_m": round(net_relocate_lift, 4),
                "incremental_3yr_npv_m": relocate_npv,
                "is_active": 1,
            }
        )

        # 4. Close (exit store, avoid negative EBITDA, capture sister sales if clustered <= 3km)
        close_capex = round(1.1 + 0.28 * min(lease_rem, 6.0), 4)
        sister_recapture = (0.095 * gm) if is_clustered else 0.0
        net_close_lift = (-ebitda) + sister_recapture
        close_npv = round(net_close_lift * pv_factor - close_capex, 4)
        rows.append(
            {
                "store_id": row.store_id,
                "store_name": row.store_name,
                "region": row.region,
                "city": row.city,
                "action": "Close",
                "capex_m": close_capex,
                "gross_annual_lift_m": round(net_close_lift, 4),
                "transfer_factor": 1.0,
                "net_annual_lift_m": round(net_close_lift, 4),
                "incremental_3yr_npv_m": close_npv,
                "is_active": 0,
            }
        )

    return pd.DataFrame(rows)


def solve_capex_milp(
    candidates_df: pd.DataFrame,
    budget_m: float = 180.0,
    min_stores_per_region: int = 26,
) -> Dict:
    """Solve 0-1 Multiple-Choice Knapsack via scipy.optimize.milp maximizing 3-Year Incremental NPV."""
    df = candidates_df.copy().reset_index(drop=True)
    n_vars = len(df)
    store_ids = df["store_id"].unique()
    n_stores = len(store_ids)
    store_to_idx = {sid: idx for idx, sid in enumerate(store_ids)}

    # Objective: maximize NPV -> minimize -NPV
    c = -df["incremental_3yr_npv_m"].to_numpy(dtype=float)

    # Constraints matrix:
    # - n_stores equality constraints: sum_a x_{i,a} == 1
    # - 1 CapEx budget constraint: sum capex * x <= budget_m
    # - 4 regional min active store constraints: sum_{i in R} is_active * x >= min_stores_per_region
    n_regions = len(REGIONS)
    total_rows = n_stores + 1 + n_regions
    A = np.zeros((total_rows, n_vars), dtype=float)
    lb = np.zeros(total_rows, dtype=float)
    ub = np.zeros(total_rows, dtype=float)

    for k, sid in enumerate(df["store_id"]):
        A[store_to_idx[sid], k] = 1.0
    lb[:n_stores] = 1.0
    ub[:n_stores] = 1.0

    budget_row = n_stores
    A[budget_row, :] = df["capex_m"].to_numpy(dtype=float)
    lb[budget_row] = -np.inf
    ub[budget_row] = float(budget_m)

    for r_idx, region in enumerate(REGIONS):
        row_idx = n_stores + 1 + r_idx
        mask = (df["region"] == region).to_numpy(dtype=float) * df["is_active"].to_numpy(dtype=float)
        A[row_idx, :] = mask
        lb[row_idx] = float(min_stores_per_region)
        ub[row_idx] = np.inf

    constraints = LinearConstraint(A, lb, ub)
    integrality = np.ones(n_vars, dtype=int)
    bounds = Bounds(lb=np.zeros(n_vars), ub=np.ones(n_vars))

    res = milp(c=c, integrality=integrality, bounds=bounds, constraints=constraints)
    if not res.success:
        raise RuntimeError(f"MILP optimization failed: {res.message}")

    decision_flags = np.rint(res.x).astype(int)
    df["decision_flag"] = decision_flags
    selected = df[df["decision_flag"] == 1].copy().reset_index(drop=True)

    action_counts = {act: int((selected["action"] == act).sum()) for act in ACTIONS}
    regional_active = {
        reg: int(selected.loc[selected["region"] == reg, "is_active"].sum()) for reg in REGIONS
    }
    regional_capex = {
        reg: round(float(selected.loc[selected["region"] == reg, "capex_m"].sum()), 4)
        for reg in REGIONS
    }
    regional_npv = {
        reg: round(float(selected.loc[selected["region"] == reg, "incremental_3yr_npv_m"].sum()), 4)
        for reg in REGIONS
    }

    return {
        "status": "optimal",
        "budget_m": float(budget_m),
        "min_stores_per_region": int(min_stores_per_region),
        "total_capex_m": round(float(selected["capex_m"].sum()), 4),
        "total_npv_m": round(float(selected["incremental_3yr_npv_m"].sum()), 4),
        "total_annual_ebitda_lift_m": round(float(selected["net_annual_lift_m"].sum()), 4),
        "active_stores": int(selected["is_active"].sum()),
        "action_counts": action_counts,
        "regional_active": regional_active,
        "regional_capex_m": regional_capex,
        "regional_npv_m": regional_npv,
        "candidates_with_flags": df,
        "selected_portfolio": selected,
    }


def solve_greedy_baseline(
    candidates_df: pd.DataFrame,
    budget_m: float = 180.0,
    min_stores_per_region: int = 26,
) -> Dict:
    """Greedy ROI-ranked baseline (NPV/CapEx descending) respecting budget and regional floors."""
    df = candidates_df.copy().reset_index(drop=True)
    # Start all stores at Hold
    selected_map: Dict[str, dict] = {}
    for row in df[df["action"] == "Hold"].to_dict(orient="records"):
        selected_map[row["store_id"]] = row

    regional_active = {
        reg: int(sum(1 for r in selected_map.values() if r["region"] == reg))
        for reg in REGIONS
    }

    proposals = df[(df["action"] != "Hold") & (df["incremental_3yr_npv_m"] > 0)].copy()
    proposals["roi_ratio"] = proposals["incremental_3yr_npv_m"] / proposals["capex_m"].clip(lower=0.05)
    proposals = proposals.sort_values(["roi_ratio", "incremental_3yr_npv_m"], ascending=[False, False])

    used_capex = 0.0
    assigned_stores = set()
    for row in proposals.to_dict(orient="records"):
        sid = row["store_id"]
        if sid in assigned_stores:
            continue
        capex = float(row["capex_m"])
        if used_capex + capex > budget_m + 1e-9:
            continue
        reg = row["region"]
        if row["is_active"] == 0 and regional_active[reg] - 1 < min_stores_per_region:
            continue

        selected_map[sid] = row
        assigned_stores.add(sid)
        used_capex += capex
        if row["is_active"] == 0:
            regional_active[reg] -= 1

    selected = pd.DataFrame(list(selected_map.values()))
    action_counts = {act: int((selected["action"] == act).sum()) for act in ACTIONS}

    return {
        "status": "greedy_feasible",
        "budget_m": float(budget_m),
        "min_stores_per_region": int(min_stores_per_region),
        "total_capex_m": round(float(selected["capex_m"].sum()), 4),
        "total_npv_m": round(float(selected["incremental_3yr_npv_m"].sum()), 4),
        "total_annual_ebitda_lift_m": round(float(selected["net_annual_lift_m"].sum()), 4),
        "active_stores": int(selected["is_active"].sum()),
        "action_counts": action_counts,
        "regional_active": regional_active,
        "selected_portfolio": selected,
    }


def run_budget_frontier(
    candidates_df: pd.DataFrame,
    budgets: Iterable[float] = (60.0, 90.0, 120.0, 150.0, 180.0, 210.0, 240.0, 300.0, 360.0),
    min_stores_per_region: int = 26,
) -> pd.DataFrame:
    """Evaluate MILP vs Greedy efficient frontier across CapEx budget scenarios."""
    rows = []
    for b in budgets:
        milp_res = solve_capex_milp(candidates_df, budget_m=float(b), min_stores_per_region=min_stores_per_region)
        greedy_res = solve_greedy_baseline(candidates_df, budget_m=float(b), min_stores_per_region=min_stores_per_region)
        npv_lift = round(milp_res["total_npv_m"] - greedy_res["total_npv_m"], 4)
        lift_pct = round((npv_lift / greedy_res["total_npv_m"]) if greedy_res["total_npv_m"] > 0 else 0.0, 6)
        rows.append(
            {
                "budget_cap_m": float(b),
                "milp_capex_used_m": milp_res["total_capex_m"],
                "milp_npv_m": milp_res["total_npv_m"],
                "milp_annual_lift_m": milp_res["total_annual_ebitda_lift_m"],
                "greedy_capex_used_m": greedy_res["total_capex_m"],
                "greedy_npv_m": greedy_res["total_npv_m"],
                "milp_over_greedy_lift_m": npv_lift,
                "milp_over_greedy_lift_pct": lift_pct,
                "hold_count": milp_res["action_counts"]["Hold"],
                "remodel_count": milp_res["action_counts"]["Remodel"],
                "relocate_count": milp_res["action_counts"]["Relocate"],
                "close_count": milp_res["action_counts"]["Close"],
                "active_stores": milp_res["active_stores"],
            }
        )
    return pd.DataFrame(rows)
