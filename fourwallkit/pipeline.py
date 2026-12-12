"""End-to-end pipeline orchestrator for the Four-Wall EBITDA & MILP Solver."""

from __future__ import annotations

import json
from pathlib import Path

from fourwallkit.charts import generate_all_charts
from fourwallkit.data_engine import compute_spatial_cannibalization, load_or_generate_stores
from fourwallkit.excel_builder import build_capital_allocation_workbook
from fourwallkit.solver import (
    build_action_candidates,
    run_budget_frontier,
    solve_capex_milp,
    solve_greedy_baseline,
)


def run_pipeline(
    project_root: str | Path | None = None,
    budget_m: float = 180.0,
    min_stores_per_region: int = 26,
    radius_km: float = 3.0,
) -> dict:
    """Execute full data, spatial, MILP solver, Excel workbook, chart, and JSON snapshot pipeline."""
    root = Path(project_root) if project_root else Path(__file__).resolve().parent.parent

    # Ensure data/raw/.gitkeep exists
    raw_dir = root / "data" / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    (raw_dir / ".gitkeep").touch(exist_ok=True)

    processed_dir = root / "data" / "processed"
    processed_dir.mkdir(parents=True, exist_ok=True)

    # 1. Load or deterministically generate 120 stores (30 per region, seed=42)
    stores_raw, data_source = load_or_generate_stores(data_raw_dir=raw_dir, seed=42)

    # 2. Vectorized Haversine <= 3.0 km spatial cannibalization
    stores_df, pairs_df = compute_spatial_cannibalization(stores_raw, radius_km=radius_km)

    # 3. Build 480 candidate store-action rows & solve MILP vs Greedy
    candidates_df = build_action_candidates(stores_df, discount_rate=0.10, horizon_years=3)
    milp_res = solve_capex_milp(candidates_df, budget_m=budget_m, min_stores_per_region=min_stores_per_region)
    greedy_res = solve_greedy_baseline(candidates_df, budget_m=budget_m, min_stores_per_region=min_stores_per_region)
    frontier_df = run_budget_frontier(candidates_df, min_stores_per_region=min_stores_per_region)

    # Save lightweight processed CSVs for inspection & Streamlit cache
    stores_df.to_csv(processed_dir / "store_fourwall_pnl.csv", index=False)
    pairs_df.to_csv(processed_dir / "spatial_3km_pairs.csv", index=False)
    milp_res["selected_portfolio"].to_csv(processed_dir / "milp_selected_portfolio.csv", index=False)
    frontier_df.to_csv(processed_dir / "budget_frontier.csv", index=False)

    # 4. Build styled 4-tab Excel workbook with live formulas
    excel_path = build_capital_allocation_workbook(
        output_path=root / "excel" / "Retail_Four_Wall_EBITDA_Solver.xlsx",
        stores_df=stores_df,
        pairs_df=pairs_df,
        milp_result=milp_res,
        frontier_df=frontier_df,
    )

    # 5. Generate 4 high-DPI charts
    chart_paths = generate_all_charts(
        images_dir=root / "images",
        stores_df=stores_df,
        pairs_df=pairs_df,
        milp_result=milp_res,
        frontier_df=frontier_df,
    )

    # 6. Export readout_snapshot.json
    total_sales = round(float(stores_df["annual_sales_m"].sum()), 4)
    total_gm = round(float(stores_df["gross_margin_m"].sum()), 4)
    total_ebitda = round(float(stores_df["four_wall_ebitda_m"].sum()), 4)
    ebitda_margin_pct = round(total_ebitda / total_sales, 6) if total_sales else 0.0
    npv_lift_vs_greedy = round(milp_res["total_npv_m"] - greedy_res["total_npv_m"], 4)
    npv_lift_pct = round((npv_lift_vs_greedy / greedy_res["total_npv_m"]) if greedy_res["total_npv_m"] > 0 else 0.0, 6)

    snapshot = {
        "project": "Multi-Store Retail Four-Wall EBITDA & Solver Capital Allocation Model",
        "data_source": data_source,
        "store_count": int(len(stores_df)),
        "stores_per_region": {reg: int((stores_df["region"] == reg).sum()) for reg in ("North", "South", "West", "East")},
        "portfolio_pnl": {
            "annual_sales_m": total_sales,
            "cogs_m": round(float(stores_df["cogs_m"].sum()), 4),
            "gross_margin_m": total_gm,
            "gross_margin_pct": round(total_gm / total_sales, 6),
            "shrinkage_cost_m": round(float(stores_df["shrinkage_cost_m"].sum()), 4),
            "store_payroll_m": round(float(stores_df["store_payroll_m"].sum()), 4),
            "occupancy_rent_m": round(float(stores_df["occupancy_rent_m"].sum()), 4),
            "four_wall_ebitda_m": total_ebitda,
            "four_wall_ebitda_margin_pct": ebitda_margin_pct,
            "negative_ebitda_stores": int((stores_df["four_wall_ebitda_m"] < 0).sum()),
            "avg_sales_per_sqft_inr": round(float((total_sales * 1_000_000.0) / stores_df["store_sqft"].sum()), 2),
        },
        "spatial_cannibalization": {
            "radius_km": float(radius_km),
            "clustered_pairs_count": int(len(pairs_df)),
            "clustered_stores_count": int(stores_df["is_clustered_3km"].sum()),
            "min_pair_distance_km": round(float(pairs_df["distance_km"].min()), 4) if not pairs_df.empty else None,
            "mean_pair_distance_km": round(float(pairs_df["distance_km"].mean()), 4) if not pairs_df.empty else None,
            "min_transfer_factor": round(float(stores_df["transfer_factor"].min()), 4),
            "mean_clustered_transfer_factor": round(
                float(stores_df.loc[stores_df["is_clustered_3km"], "transfer_factor"].mean()), 4
            ) if stores_df["is_clustered_3km"].any() else 1.0,
        },
        "milp_solver_base": {
            "budget_cap_m": float(budget_m),
            "min_stores_per_region": int(min_stores_per_region),
            "total_capex_used_m": milp_res["total_capex_m"],
            "total_3yr_incremental_npv_m": milp_res["total_npv_m"],
            "total_annual_ebitda_lift_m": milp_res["total_annual_ebitda_lift_m"],
            "active_stores": milp_res["active_stores"],
            "action_counts": milp_res["action_counts"],
            "regional_active_stores": milp_res["regional_active"],
            "regional_capex_m": milp_res["regional_capex_m"],
            "regional_npv_m": milp_res["regional_npv_m"],
        },
        "greedy_baseline": {
            "total_capex_used_m": greedy_res["total_capex_m"],
            "total_3yr_incremental_npv_m": greedy_res["total_npv_m"],
            "active_stores": greedy_res["active_stores"],
            "action_counts": greedy_res["action_counts"],
        },
        "milp_vs_greedy": {
            "npv_lift_m": npv_lift_vs_greedy,
            "npv_lift_pct": npv_lift_pct,
        },
        "artifacts": {
            "excel_workbook": str(excel_path.relative_to(root)).replace("\\", "/"),
            "charts": {k: str(Path(v).relative_to(root)).replace("\\", "/") for k, v in chart_paths.items()},
        },
    }

    assets_dir = root / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    snapshot_path = assets_dir / "readout_snapshot.json"
    snapshot_path.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
    return snapshot


if __name__ == "__main__":
    result = run_pipeline()
    print(json.dumps(result, indent=2))
