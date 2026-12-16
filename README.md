# Multi-Store Retail Four-Wall EBITDA & Solver Capital Allocation Model

**Live Streamlit App:** [https://pritampalit-official-retail-four-wall-ebitda-solver-app-oecje5.streamlit.app/](https://pritampalit-official-retail-four-wall-ebitda-solver-app-oecje5.streamlit.app/)

An end-to-end Retail FP&A, Spatial Cannibalization, and Capital Allocation Optimization platform built with Python (`scipy.optimize.milp`, `numpy`, `pandas`), **Power Query (M)**, **OpenPyXL** (live Excel `SUMPRODUCT` & `COUNTIFS` Solver formulas), and **Streamlit**.

---

## Key Verified Metrics (Base Case: `seed=42`, `₹180.0M` CapEx Cap, `>= 26` Active Stores / Region)

| Metric | Value | Notes |
|---|---|---|
| **Fleet Coverage** | **120 Stores** | 30 stores per region (`North`, `South`, `West`, `East`) |
| **Annual Portfolio Sales** | **₹12,760.45M** | Avg Sales / Sq.Ft: **₹14,086.63** |
| **Gross Margin** | **₹4,531.65M** | **35.51%** of Sales (`COGS: ₹8,228.80M`) |
| **Four-Wall EBITDA (Pre-Corp OH)** | **₹971.76M** | **7.62%** margin (`35` negative-EBITDA stores) |
| **Spatial Clusters (`<= 3.0 km`)** | **115 Sister Pairs** | **61** stores impacted; mean distance **1.05 km**; mean clustered `transfer_factor` **0.5800** |
| **MILP Optimal 3-Yr Incremental NPV** | **₹551.90M** | CapEx Used: **₹179.77M / ₹180.00M** (`+₹294.22M/yr` EBITDA lift) |
| **MILP Optimal Action Mix** | **95 Hold / 5 Remodel / 4 Relocate / 16 Close** | **104** active stores (`26` per region, all floors satisfied) |
| **Greedy ROI Baseline 3-Yr NPV** | **₹519.16M** | CapEx Used: **₹178.66M** (`93 Hold / 9 Remodel / 2 Relocate / 16 Close`) |
| **MILP Lift Over Greedy Baseline** | **+₹32.74M (+6.31%)** | Global 0–1 Multiple-Choice Knapsack strictly outperforms ROI ranking |

---

## Architecture & Repository Structure

- **`fourwallkit/data_engine.py`**: Auto-loads raw store P&L CSVs from `data/raw/` if present, or deterministically generates `120` stores (`seed=42`, `30` per region) with `store_sqft`, `annual_footfall`, `annual_sales_m`, `cogs_m`, `gross_margin_m`, `shrinkage_cost_m`, `store_payroll_m`, `occupancy_rent_m`, `four_wall_ebitda_m`, `lease_remaining_years`, and vectorized Haversine `<= 3.0 km` sister-store clustering (`transfer_factor` discounts).
- **`fourwallkit/solver.py`**: Formulates the mutually exclusive store-action portfolio (`Hold`, `Remodel`, `Relocate`, `Close` — 480 binary decision variables) and solves the constrained 0–1 Multiple-Choice Knapsack via `scipy.optimize.milp` maximizing 3-Year Incremental NPV subject to CapEx budget and regional minimum active store constraints, benchmarked against a Greedy ROI baseline and a 9-point efficient frontier (`₹60M`–`₹360M`).
- **`powerquery/store_fourwall_waterfall.m`**: Power Query (M) ETL computing standardized `Sales/Sq.Ft`, `Gross Margin %`, `Shrinkage %`, `Store Payroll %`, `Occupancy %`, `Four-Wall EBITDA (M)`, `Four-Wall EBITDA %`, and `Lease Expiration Bucket`.
- **`excel/Retail_Four_Wall_EBITDA_Solver.xlsx`**: Styled 4-tab OpenPyXL capital allocation workbook featuring **live Excel formulas** (`SUMPRODUCT` for CapEx & 3-Yr NPV over 480 binary `0/1` decision flags, `COUNTIFS`/`SUMIFS` for regional store floors and action mix, live Four-Wall EBITDA waterfall subtraction formulas, conditional formatting, and freeze panes):
  1. `Executive_CapEx_Solver`
  2. `Store_FourWall_PnL`
  3. `Spatial_3km_Cannibalization`
  4. `Scenario_Budget_Frontier`
- **`app.py`**: Interactive Streamlit Capital Allocation & Solver UI allowing real-time adjustment of the CapEx ceiling, regional store floor, and spatial cannibalization radius.
- **`tests/test_fourwall_solver.py`**: Pytest verification suite (`6/6` tests passing) covering deterministic generation & CSV autoload, Four-Wall EBITDA waterfall arithmetic, `<= 3.0 km` Haversine cannibalization & `transfer_factor` discounts, MILP feasibility strictly beating greedy ranking, OpenPyXL live solver formulas, and Power Query M standardization.

---

## Visual Insights

### 1. Portfolio Four-Wall EBITDA Waterfall
![Portfolio Four-Wall EBITDA Waterfall](images/fourwall_ebitda_waterfall.png)

### 2. Spatial Cannibalization (`<= 3.0 km` Haversine Clustering)
![Spatial Cannibalization Engine](images/spatial_cannibalization_map.png)

### 3. CapEx Budget Efficient Frontier (MILP Solver vs. Greedy Ranking)
![CapEx Portfolio Efficient Frontier](images/solver_budget_frontier.png)

### 4. Regional Action Mix & CapEx Return
![Regional Action Allocation](images/regional_action_allocation.png)

---

## Quickstart

```powershell
# 1. Create and activate Python 3.11 virtual environment
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt

# 3. Run full pipeline (generates Excel workbook, charts, CSVs, and snapshot JSON)
python -m fourwallkit.pipeline

# 4. Run test suite (6/6 passing)
pytest -v

# 5. Launch interactive Streamlit Solver UI
streamlit run app.py
```
