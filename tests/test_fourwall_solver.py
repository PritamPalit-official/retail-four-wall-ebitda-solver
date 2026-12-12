"""Pytest suite verifying Four-Wall P&L waterfall, <=3km Haversine cannibalization, MILP solver, and OpenPyXL formulas."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import openpyxl
import pandas as pd

from fourwallkit.data_engine import (
    REGIONS,
    compute_fourwall_kpis,
    compute_spatial_cannibalization,
    haversine_distance_matrix,
    load_or_generate_stores,
)
from fourwallkit.excel_builder import build_capital_allocation_workbook
from fourwallkit.solver import (
    build_action_candidates,
    run_budget_frontier,
    solve_capex_milp,
    solve_greedy_baseline,
)


def test_deterministic_120_store_generation_and_csv_autoload(tmp_path: Path) -> None:
    """Verify deterministic 120 stores (30/region, seed=42) and CSV auto-loading from data/raw/."""
    df1, src1 = load_or_generate_stores(data_raw_dir=tmp_path / "empty_raw", seed=42)
    df2, _ = load_or_generate_stores(data_raw_dir=tmp_path / "empty_raw", seed=42)

    assert src1 == "synthetic_seed_42"
    assert len(df1) == 120
    assert df1["region"].value_counts().to_dict() == {r: 30 for r in REGIONS}
    pd.testing.assert_frame_equal(df1, df2)

    # Verify auto-loading when a CSV exists in data/raw/
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir(parents=True)
    sample_csv = df1.head(12).drop(columns=["gross_margin_m", "four_wall_ebitda_m"])
    sample_csv.to_csv(raw_dir / "custom_stores.csv", index=False)

    loaded_df, src_csv = load_or_generate_stores(data_raw_dir=raw_dir, seed=42)
    assert src_csv == "csv:custom_stores.csv"
    assert len(loaded_df) == 12
    assert "four_wall_ebitda_m" in loaded_df.columns


def test_fourwall_ebitda_waterfall_arithmetic() -> None:
    """Verify exact Four-Wall EBITDA waterfall subtraction and standardized KPI ratios."""
    df, _ = load_or_generate_stores(data_raw_dir=Path("nonexistent_dir_xyz"), seed=42)
    recomputed = compute_fourwall_kpis(df)

    expected_gm = np.round(recomputed["annual_sales_m"] - recomputed["cogs_m"], 4)
    expected_ebitda = np.round(
        expected_gm
        - recomputed["shrinkage_cost_m"]
        - recomputed["store_payroll_m"]
        - recomputed["occupancy_rent_m"],
        4,
    )
    assert np.allclose(recomputed["gross_margin_m"], expected_gm, atol=1e-4)
    assert np.allclose(recomputed["four_wall_ebitda_m"], expected_ebitda, atol=1e-4)

    # Check standardized percentage KPIs
    assert np.allclose(recomputed["gross_margin_pct"], recomputed["gross_margin_m"] / recomputed["annual_sales_m"], atol=1e-5)
    assert np.allclose(recomputed["shrinkage_pct"], recomputed["shrinkage_cost_m"] / recomputed["annual_sales_m"], atol=1e-5)
    assert np.allclose(recomputed["store_payroll_pct"], recomputed["store_payroll_m"] / recomputed["annual_sales_m"], atol=1e-5)
    assert np.allclose(recomputed["occupancy_pct"], recomputed["occupancy_rent_m"] / recomputed["annual_sales_m"], atol=1e-5)
    assert np.allclose(
        recomputed["sales_per_sqft_inr"],
        (recomputed["annual_sales_m"] * 1_000_000.0) / recomputed["store_sqft"],
        atol=0.02,
    )


def test_spatial_3km_haversine_cannibalization_discount() -> None:
    """Verify Haversine matrix symmetry, <=3 km sister pairs, and Remodel transfer_factor discount."""
    df, _ = load_or_generate_stores(data_raw_dir=Path("nonexistent_dir_xyz"), seed=42)
    dist_mat = haversine_distance_matrix(df["latitude"].to_numpy(), df["longitude"].to_numpy())

    assert dist_mat.shape == (120, 120)
    assert np.allclose(np.diag(dist_mat), 0.0)
    assert np.allclose(dist_mat, dist_mat.T, atol=1e-9)

    spatial_df, pairs_df = compute_spatial_cannibalization(df, radius_km=3.0)
    assert len(pairs_df) >= 15
    assert (pairs_df["distance_km"] <= 3.0).all()

    clustered = spatial_df[spatial_df["is_clustered_3km"]]
    isolated = spatial_df[~spatial_df["is_clustered_3km"]]
    assert len(clustered) > 0 and len(isolated) > 0
    assert (clustered["transfer_factor"] < 1.0).all()
    assert (clustered["transfer_factor"] >= 0.55).all()
    assert np.allclose(isolated["transfer_factor"], 1.0)

    # Remodel candidate must reflect transfer_factor discount for clustered stores
    candidates = build_action_candidates(spatial_df)
    remodels = candidates[candidates["action"] == "Remodel"].merge(
        spatial_df[["store_id", "is_clustered_3km", "transfer_factor"]],
        on="store_id",
        suffixes=("_cand", "_store"),
    )
    clustered_remodels = remodels[remodels["is_clustered_3km"]]
    assert np.allclose(clustered_remodels["net_annual_lift_m"], clustered_remodels["gross_annual_lift_m"] * clustered_remodels["transfer_factor_store"], atol=1e-3)


def test_milp_feasibility_and_strictly_beats_greedy() -> None:
    """Verify MILP satisfies CapEx budget, regional store floors, mutual exclusivity, and beats greedy."""
    df, _ = load_or_generate_stores(data_raw_dir=Path("nonexistent_dir_xyz"), seed=42)
    spatial_df, _ = compute_spatial_cannibalization(df, radius_km=3.0)
    candidates = build_action_candidates(spatial_df)

    budget_m = 180.0
    min_floor = 26
    milp_res = solve_capex_milp(candidates, budget_m=budget_m, min_stores_per_region=min_floor)
    greedy_res = solve_greedy_baseline(candidates, budget_m=budget_m, min_stores_per_region=min_floor)

    # Exactly 1 action chosen per store (mutual exclusivity)
    selected = milp_res["selected_portfolio"]
    assert len(selected) == 120
    assert selected["store_id"].nunique() == 120

    # Strict CapEx budget feasibility
    assert milp_res["total_capex_m"] <= budget_m + 1e-6

    # Strict regional minimum active store floor feasibility
    for reg in REGIONS:
        assert milp_res["regional_active"][reg] >= min_floor

    # MILP strictly beats greedy ROI baseline
    assert milp_res["total_npv_m"] > greedy_res["total_npv_m"]


def test_openpyxl_workbook_tabs_and_live_solver_formulas(tmp_path: Path) -> None:
    """Verify 4 styled tabs and live SUMPRODUCT, COUNTIFS, and EBITDA waterfall formulas."""
    df, _ = load_or_generate_stores(data_raw_dir=Path("nonexistent_dir_xyz"), seed=42)
    spatial_df, pairs_df = compute_spatial_cannibalization(df, radius_km=3.0)
    candidates = build_action_candidates(spatial_df)
    milp_res = solve_capex_milp(candidates, budget_m=180.0, min_stores_per_region=26)
    frontier_df = run_budget_frontier(candidates, min_stores_per_region=26)

    xlsx_path = build_capital_allocation_workbook(
        output_path=tmp_path / "test_solver.xlsx",
        stores_df=spatial_df,
        pairs_df=pairs_df,
        milp_result=milp_res,
        frontier_df=frontier_df,
    )
    assert xlsx_path.exists()

    wb = openpyxl.load_workbook(xlsx_path, data_only=False)
    assert wb.sheetnames == [
        "Executive_CapEx_Solver",
        "Store_FourWall_PnL",
        "Spatial_3km_Cannibalization",
        "Scenario_Budget_Frontier",
    ]

    ws_exec = wb["Executive_CapEx_Solver"]
    assert "SUMPRODUCT" in str(ws_exec["C8"].value)
    assert "SUMPRODUCT" in str(ws_exec["C11"].value)
    assert "COUNTIFS" in str(ws_exec["G6"].value)
    assert ws_exec["A20"].value == "STR-001"
    assert ws_exec.freeze_panes == "A20"

    ws_pnl = wb["Store_FourWall_PnL"]
    assert ws_pnl["L5"].value == "=J5-K5"
    assert ws_pnl["P5"].value == "=L5-M5-N5-O5"
    assert "=SUM(" in str(ws_pnl["P125"].value)
    assert ws_pnl.freeze_panes == "D5"

    ws_sp = wb["Spatial_3km_Cannibalization"]
    assert "COUNTIF" in str(ws_sp["B6"].value)
    assert "MAX(0,1-I10/3)" in str(ws_sp["J10"].value)

    ws_fr = wb["Scenario_Budget_Frontier"]
    assert ws_fr["H5"].value == "=D5-G5"


def test_powerquery_m_script_exists_and_standardizes_waterfall() -> None:
    """Verify Power Query M script contains standardized Four-Wall EBITDA waterfall expressions."""
    m_path = Path(__file__).resolve().parent.parent / "powerquery" / "store_fourwall_waterfall.m"
    assert m_path.exists()
    content = m_path.read_text(encoding="utf-8")
    for required_col in [
        "Sales/Sq.Ft",
        "Gross Margin %",
        "Shrinkage %",
        "Store Payroll %",
        "Occupancy %",
        "Four-Wall EBITDA (M)",
    ]:
        assert required_col in content
