"""Streamlit Capital Allocation & Four-Wall EBITDA Solver UI."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from fourwallkit.data_engine import REGIONS, compute_spatial_cannibalization, load_or_generate_stores
from fourwallkit.solver import (
    ACTIONS,
    build_action_candidates,
    run_budget_frontier,
    solve_capex_milp,
    solve_greedy_baseline,
)

st.set_page_config(
    page_title="Multi-Store Retail Four-Wall EBITDA & Solver",
    page_icon="🏬",
    layout="wide",
)

ROOT = Path(__file__).resolve().parent
EXCEL_PATH = ROOT / "excel" / "Retail_Four_Wall_EBITDA_Solver.xlsx"


@st.cache_data
def _load_base_stores() -> tuple[pd.DataFrame, str]:
    return load_or_generate_stores(data_raw_dir=ROOT / "data" / "raw", seed=42)


def main() -> None:
    st.title("🏬 Multi-Store Retail Four-Wall EBITDA & MILP Capital Allocation")
    st.caption(
        "120-Store Four-Wall P&L Waterfall | Vectorized Haversine <= 3 km Spatial Cannibalization | "
        "0-1 Multiple-Choice Knapsack CapEx Solver (scipy.optimize.milp)"
    )

    stores_raw, source = _load_base_stores()

    with st.sidebar:
        st.header("Solver Controls")
        budget_m = st.slider("CapEx Budget Ceiling (₹M)", min_value=60, max_value=360, value=180, step=10)
        min_stores = st.slider("Min Active Stores per Region", min_value=22, max_value=30, value=26, step=1)
        radius_km = st.slider("Spatial Cannibalization Radius (km)", min_value=1.5, max_value=5.0, value=3.0, step=0.5)
        apply_spatial = st.checkbox("Apply Spatial Cannibalization Transfer Discount", value=True)
        selected_regions = st.multiselect("Filter Regions", options=list(REGIONS), default=list(REGIONS))

        st.divider()
        st.caption(f"Data Source: `{source}`")
        if EXCEL_PATH.exists():
            with open(EXCEL_PATH, "rb") as f:
                st.download_button(
                    label="📥 Download Styled Excel Solver (.xlsx)",
                    data=f.read(),
                    file_name="Retail_Four_Wall_EBITDA_Solver.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )

    stores_df, pairs_df = compute_spatial_cannibalization(stores_raw, radius_km=radius_km)
    if not apply_spatial:
        stores_df["transfer_factor"] = 1.0
        stores_df["cannibalization_discount"] = 0.0

    candidates_df = build_action_candidates(stores_df, discount_rate=0.10, horizon_years=3)
    milp_res = solve_capex_milp(candidates_df, budget_m=float(budget_m), min_stores_per_region=int(min_stores))
    greedy_res = solve_greedy_baseline(candidates_df, budget_m=float(budget_m), min_stores_per_region=int(min_stores))
    frontier_df = run_budget_frontier(candidates_df, min_stores_per_region=int(min_stores))

    npv_lift = milp_res["total_npv_m"] - greedy_res["total_npv_m"]

    # Top KPI Strip
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Fleet Four-Wall EBITDA", f"₹{stores_df['four_wall_ebitda_m'].sum():.1f}M", f"{(stores_df['four_wall_ebitda_m'].sum()/stores_df['annual_sales_m'].sum())*100:.1f}% Margin")
    c2.metric("MILP 3-Yr Incremental NPV", f"₹{milp_res['total_npv_m']:.1f}M", f"+₹{npv_lift:.1f}M vs Greedy")
    c3.metric("CapEx Allocated", f"₹{milp_res['total_capex_m']:.1f}M", f"Cap: ₹{budget_m}M")
    c4.metric("Active Stores Post-Action", f"{milp_res['active_stores']} / {len(stores_df)}", f"Floor: {min_stores}/region")
    c5.metric(f"<= {radius_km:.1f} km Sister Pairs", f"{len(pairs_df)}", f"{int(stores_df['is_clustered_3km'].sum())} stores impacted")

    tab1, tab2, tab3, tab4 = st.tabs([
        "Executive CapEx Solver",
        "Four-Wall P&L Waterfall",
        "Spatial Cannibalization",
        "Scenario Budget Frontier",
    ])

    with tab1:
        st.subheader("MILP Optimal Action Mix & Regional Store Floor Compliance")
        col_a, col_b = st.columns(2)
        with col_a:
            act_df = pd.DataFrame([
                {
                    "Action": act,
                    "Stores": milp_res["action_counts"][act],
                    "CapEx (₹M)": round(float(milp_res["selected_portfolio"].loc[milp_res["selected_portfolio"]["action"] == act, "capex_m"].sum()), 2),
                    "3-Yr NPV (₹M)": round(float(milp_res["selected_portfolio"].loc[milp_res["selected_portfolio"]["action"] == act, "incremental_3yr_npv_m"].sum()), 2),
                }
                for act in ACTIONS
            ])
            st.dataframe(act_df, use_container_width=True, hide_index=True)

        with col_b:
            reg_df = pd.DataFrame([
                {
                    "Region": reg,
                    "Active Stores": milp_res["regional_active"][reg],
                    "Min Floor": min_stores,
                    "Floor Check": "PASS" if milp_res["regional_active"][reg] >= min_stores else "BREACH",
                    "CapEx (₹M)": round(milp_res["regional_capex_m"][reg], 2),
                    "3-Yr NPV (₹M)": round(milp_res["regional_npv_m"][reg], 2),
                }
                for reg in REGIONS
            ])
            st.dataframe(reg_df, use_container_width=True, hide_index=True)

        st.subheader("Store-Level Optimal Decisions")
        sel = milp_res["selected_portfolio"].merge(
            stores_df[["store_id", "annual_sales_m", "four_wall_ebitda_m", "ebitda_margin_pct", "lease_remaining_years", "nearest_sister_km"]],
            on="store_id",
            how="left",
        )
        sel_filtered = sel[sel["region"].isin(selected_regions)]
        st.dataframe(
            sel_filtered[
                [
                    "store_id", "store_name", "region", "city", "action",
                    "annual_sales_m", "four_wall_ebitda_m", "lease_remaining_years",
                    "transfer_factor", "capex_m", "net_annual_lift_m", "incremental_3yr_npv_m",
                ]
            ].sort_values("incremental_3yr_npv_m", ascending=False),
            use_container_width=True,
            hide_index=True,
        )

    with tab2:
        st.subheader("Four-Wall P&L Waterfall (Prior to Corporate Overhead)")
        filtered_stores = stores_df[stores_df["region"].isin(selected_regions)]
        wf_cols = st.columns(6)
        wf_cols[0].metric("Sales", f"₹{filtered_stores['annual_sales_m'].sum():.1f}M")
        wf_cols[1].metric("Gross Margin", f"₹{filtered_stores['gross_margin_m'].sum():.1f}M")
        wf_cols[2].metric("Shrinkage", f"-₹{filtered_stores['shrinkage_cost_m'].sum():.1f}M")
        wf_cols[3].metric("Store Payroll", f"-₹{filtered_stores['store_payroll_m'].sum():.1f}M")
        wf_cols[4].metric("Occupancy Rent", f"-₹{filtered_stores['occupancy_rent_m'].sum():.1f}M")
        wf_cols[5].metric("Four-Wall EBITDA", f"₹{filtered_stores['four_wall_ebitda_m'].sum():.1f}M")

        waterfall_img = ROOT / "images" / "fourwall_ebitda_waterfall.png"
        if waterfall_img.exists():
            st.image(str(waterfall_img), use_container_width=True)

        st.dataframe(
            filtered_stores[
                [
                    "store_id", "store_name", "region", "city", "store_sqft",
                    "sales_per_sqft_inr", "annual_sales_m", "gross_margin_pct",
                    "shrinkage_pct", "store_payroll_pct", "occupancy_pct",
                    "four_wall_ebitda_m", "ebitda_margin_pct",
                ]
            ].sort_values("four_wall_ebitda_m", ascending=True),
            use_container_width=True,
            hide_index=True,
        )

    with tab3:
        st.subheader(f"Clustered Sister Store Pairs (<= {radius_km:.1f} km Haversine)")
        spatial_img = ROOT / "images" / "spatial_cannibalization_map.png"
        if spatial_img.exists():
            st.image(str(spatial_img), use_container_width=True)
        if pairs_df.empty:
            st.info("No store pairs found within the selected radius.")
        else:
            st.dataframe(pairs_df, use_container_width=True, hide_index=True)

    with tab4:
        st.subheader("CapEx Budget Efficient Frontier: MILP vs. Greedy Ranking")
        frontier_img = ROOT / "images" / "solver_budget_frontier.png"
        if frontier_img.exists():
            st.image(str(frontier_img), use_container_width=True)
        st.dataframe(frontier_df, use_container_width=True, hide_index=True)


if __name__ == "__main__":
    main()
