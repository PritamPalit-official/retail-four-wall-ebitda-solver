"""Multi-tab styled OpenPyXL Capital Allocation & Four-Wall EBITDA Solver workbook."""

from __future__ import annotations

from pathlib import Path

import openpyxl
import pandas as pd
from openpyxl.formatting.rule import CellIsRule, ColorScaleRule, DataBarRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from fourwallkit.data_engine import REGIONS
from fourwallkit.solver import ACTIONS

# Palette
NAVY_FILL = PatternFill("solid", fgColor="1B365D")
SUBHEADER_FILL = PatternFill("solid", fgColor="2C5282")
KPI_FILL = PatternFill("solid", fgColor="EAF1FB")
ZEBRA_FILL = PatternFill("solid", fgColor="F7FAFC")
TOTAL_FILL = PatternFill("solid", fgColor="E2E8F0")
PASS_FILL = PatternFill("solid", fgColor="D1FAE5")
WARN_FILL = PatternFill("solid", fgColor="FEF3C7")
FAIL_FILL = PatternFill("solid", fgColor="FEE2E2")
SELECTED_FILL = PatternFill("solid", fgColor="E6F4EA")

TITLE_FONT = Font(name="Calibri", size=14, bold=True, color="FFFFFF")
SECTION_FONT = Font(name="Calibri", size=11, bold=True, color="1B365D")
HEADER_FONT = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
BOLD_FONT = Font(name="Calibri", size=10, bold=True, color="0F172A")
BODY_FONT = Font(name="Calibri", size=10, color="1E293B")
INPUT_FONT = Font(name="Calibri", size=10, bold=True, color="1D4ED8")

THIN_BORDER = Border(
    left=Side(style="thin", color="CBD5E1"),
    right=Side(style="thin", color="CBD5E1"),
    top=Side(style="thin", color="CBD5E1"),
    bottom=Side(style="thin", color="CBD5E1"),
)
TOTAL_BORDER = Border(
    top=Side(style="thin", color="334155"),
    bottom=Side(style="double", color="334155"),
    left=Side(style="thin", color="CBD5E1"),
    right=Side(style="thin", color="CBD5E1"),
)

FMT_INR_M = '₹#,##0.00"M"'
FMT_INR_INT = '₹#,##0'
FMT_PCT = "0.0%"
FMT_DEC2 = "0.00"
FMT_DEC4 = "0.0000"
FMT_INT = "#,##0"


def _style_banner(ws, title: str, subtitle: str, max_col: int) -> None:
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max_col)
    cell = ws.cell(row=1, column=1, value=title)
    cell.font = TITLE_FONT
    cell.fill = NAVY_FILL
    cell.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 28

    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=max_col)
    sub = ws.cell(row=2, column=1, value=subtitle)
    sub.font = Font(name="Calibri", size=9, italic=True, color="E2E8F0")
    sub.fill = SUBHEADER_FILL
    sub.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[2].height = 20


def _autofit_columns(ws, min_width: int = 10, max_width: int = 34) -> None:
    for col in ws.columns:
        col_idx = col[0].column
        col_letter = get_column_letter(col_idx)
        max_len = 0
        for cell in col:
            if cell.row in (1, 2):
                continue
            val = cell.value
            if val is None:
                continue
            s = str(val)
            if s.startswith("="):
                # Approximate displayed width for formula cells
                max_len = max(max_len, 14)
            else:
                max_len = max(max_len, len(s))
        ws.column_dimensions[col_letter].width = max(min_width, min(max_width, max_len + 4))


def _build_executive_solver_tab(
    wb: openpyxl.Workbook,
    candidates_with_flags: pd.DataFrame,
    budget_m: float,
    min_stores_per_region: int,
) -> None:
    ws = wb.create_sheet("Executive_CapEx_Solver")
    ws.views.sheetView[0].showGridLines = True

    _style_banner(
        ws,
        "RETAIL FOUR-WALL CAPEX PORTFOLIO OPTIMIZATION (0-1 KNAPSACK SOLVER)",
        "Live SUMPRODUCT & COUNTIFS Solver Dashboard | Constraints: CapEx Budget & Regional Active Store Floors",
        max_col=11,
    )

    # Row boundaries for 480-row decision matrix
    start_row = 20
    end_row = start_row + len(candidates_with_flags) - 1  # 499 for 480 rows

    # Left Block: Solver Parameters & Global KPIs (Cols A-D, Rows 4-15)
    ws.cell(row=4, column=1, value="SOLVER PARAMETERS & PORTFOLIO KPIs").font = SECTION_FONT
    param_headers = [("Parameter / KPI", 1), ("Formula / Notes", 2), ("Value", 3), ("Status / Unit", 4)]
    for text, col_idx in param_headers:
        c = ws.cell(row=5, column=col_idx, value=text)
        c.font = HEADER_FONT
        c.fill = NAVY_FILL
        c.alignment = Alignment(horizontal="center" if col_idx >= 3 else "left", vertical="center")
        c.border = THIN_BORDER

    kpi_rows = [
        ("CapEx Budget Cap (₹M)", "Solver Input Constraint", float(budget_m), "INR Millions", FMT_INR_M, True),
        ("Min Active Stores / Region", "Regional Floor Input", int(min_stores_per_region), "Stores / Region", FMT_INT, True),
        ("Total Portfolio CapEx Used", "SUMPRODUCT(CapEx, Decision)", f"=SUMPRODUCT(F{start_row}:F{end_row},K{start_row}:K{end_row})", "INR Millions", FMT_INR_M, False),
        ("Remaining Budget Headroom", "Budget Cap - CapEx Used", "=C6-C8", "INR Millions", FMT_INR_M, False),
        ("Budget Feasibility Check", "CapEx <= Budget Cap", '=IF(C8<=C6+0.0001,"FEASIBLE","OVER_BUDGET")', "Solver Gate", "@", False),
        ("Total 3-Yr Incremental NPV", "SUMPRODUCT(NPV, Decision)", f"=SUMPRODUCT(I{start_row}:I{end_row},K{start_row}:K{end_row})", "INR Millions", FMT_INR_M, False),
        ("Total Annual EBITDA Lift", "SUMPRODUCT(Lift, Decision)", f"=SUMPRODUCT(H{start_row}:H{end_row},K{start_row}:K{end_row})", "INR Millions / Yr", FMT_INR_M, False),
        ("Active Stores Post-Action", "SUMPRODUCT(Active, Decision)", f"=SUMPRODUCT(J{start_row}:J{end_row},K{start_row}:K{end_row})", "Out of 120 Stores", FMT_INT, False),
        ("Total Store Decisions Flagged", "SUM(Decision_Flag_0_1)", f"=SUM(K{start_row}:K{end_row})", "Must Equal 120", FMT_INT, False),
    ]

    for idx, (label, note, val, unit, num_fmt, is_input) in enumerate(kpi_rows, start=6):
        c1 = ws.cell(row=idx, column=1, value=label)
        c2 = ws.cell(row=idx, column=2, value=note)
        c3 = ws.cell(row=idx, column=3, value=val)
        c4 = ws.cell(row=idx, column=4, value=unit)
        for c in (c1, c2, c3, c4):
            c.border = THIN_BORDER
            c.fill = KPI_FILL if not is_input else PatternFill("solid", fgColor="FFFBEB")
        c1.font = BOLD_FONT
        c2.font = BODY_FONT
        c3.font = INPUT_FONT if is_input else BOLD_FONT
        c3.number_format = num_fmt
        c3.alignment = Alignment(horizontal="right" if num_fmt != "@" else "center", vertical="center")
        c4.font = BODY_FONT
        c4.alignment = Alignment(horizontal="center", vertical="center")

    # Right Block 1: Regional Store Floor Compliance (Cols F-K, Rows 4-10)
    ws.cell(row=4, column=6, value="REGIONAL STORE FLOOR COMPLIANCE (COUNTIFS)").font = SECTION_FONT
    reg_headers = ["Region", "Active Stores", "Min Floor", "Floor Check", "CapEx (₹M)", "3-Yr NPV (₹M)"]
    for offset, text in enumerate(reg_headers):
        c = ws.cell(row=5, column=6 + offset, value=text)
        c.font = HEADER_FONT
        c.fill = NAVY_FILL
        c.alignment = Alignment(horizontal="center", vertical="center")
        c.border = THIN_BORDER

    for r_i, region in enumerate(REGIONS):
        r_row = 6 + r_i
        ws.cell(row=r_row, column=6, value=region).font = BOLD_FONT
        c_act = ws.cell(
            row=r_row,
            column=7,
            value=f'=COUNTIFS($C${start_row}:$C${end_row},F{r_row},$J${start_row}:$J${end_row},1,$K${start_row}:$K${end_row},1)',
        )
        c_min = ws.cell(row=r_row, column=8, value="=$C$7")
        c_chk = ws.cell(row=r_row, column=9, value=f'=IF(G{r_row}>=H{r_row},"PASS","BREACH")')
        c_cap = ws.cell(
            row=r_row,
            column=10,
            value=f'=SUMIFS($F${start_row}:$F${end_row},$C${start_row}:$C${end_row},F{r_row},$K${start_row}:$K${end_row},1)',
        )
        c_npv = ws.cell(
            row=r_row,
            column=11,
            value=f'=SUMIFS($I${start_row}:$I${end_row},$C${start_row}:$C${end_row},F{r_row},$K${start_row}:$K${end_row},1)',
        )
        c_act.number_format = FMT_INT
        c_min.number_format = FMT_INT
        c_cap.number_format = FMT_INR_M
        c_npv.number_format = FMT_INR_M
        for col_i in range(6, 12):
            cell = ws.cell(row=r_row, column=col_i)
            cell.border = THIN_BORDER
            cell.fill = ZEBRA_FILL if r_i % 2 == 1 else PatternFill("solid", fgColor="FFFFFF")
            if col_i != 6:
                cell.font = BODY_FONT
                cell.alignment = Alignment(horizontal="right" if col_i != 9 else "center")

    # Right Block 2: Action Mix Breakdown (Cols F-K, Rows 12-17)
    ws.cell(row=12, column=6, value="PORTFOLIO ACTION MIX SUMMARY").font = SECTION_FONT
    act_headers = ["Action", "Store Count", "% of Fleet", "Annual Lift (₹M)", "CapEx (₹M)", "3-Yr NPV (₹M)"]
    for offset, text in enumerate(act_headers):
        c = ws.cell(row=13, column=6 + offset, value=text)
        c.font = HEADER_FONT
        c.fill = NAVY_FILL
        c.alignment = Alignment(horizontal="center", vertical="center")
        c.border = THIN_BORDER

    for a_i, action in enumerate(ACTIONS):
        a_row = 14 + a_i
        ws.cell(row=a_row, column=6, value=action).font = BOLD_FONT
        c_cnt = ws.cell(
            row=a_row,
            column=7,
            value=f'=COUNTIFS($E${start_row}:$E${end_row},F{a_row},$K${start_row}:$K${end_row},1)',
        )
        c_pct = ws.cell(row=a_row, column=8, value=f"=G{a_row}/$C$14")
        c_lift = ws.cell(
            row=a_row,
            column=9,
            value=f'=SUMIFS($H${start_row}:$H${end_row},$E${start_row}:$E${end_row},F{a_row},$K${start_row}:$K${end_row},1)',
        )
        c_cap = ws.cell(
            row=a_row,
            column=10,
            value=f'=SUMIFS($F${start_row}:$F${end_row},$E${start_row}:$E${end_row},F{a_row},$K${start_row}:$K${end_row},1)',
        )
        c_npv = ws.cell(
            row=a_row,
            column=11,
            value=f'=SUMIFS($I${start_row}:$I${end_row},$E${start_row}:$E${end_row},F{a_row},$K${start_row}:$K${end_row},1)',
        )
        c_cnt.number_format = FMT_INT
        c_pct.number_format = FMT_PCT
        c_lift.number_format = FMT_INR_M
        c_cap.number_format = FMT_INR_M
        c_npv.number_format = FMT_INR_M
        for col_i in range(6, 12):
            cell = ws.cell(row=a_row, column=col_i)
            cell.border = THIN_BORDER
            cell.fill = ZEBRA_FILL if a_i % 2 == 1 else PatternFill("solid", fgColor="FFFFFF")
            if col_i != 6:
                cell.font = BODY_FONT
                cell.alignment = Alignment(horizontal="right")

    # Decision Matrix Table (Row 19 Header, Rows 20..499 Data)
    ws.cell(row=18, column=1, value="STORE-ACTION BINARY DECISION MATRIX (480 CANDIDATE ROWS | DECISION FLAG = 0/1)").font = SECTION_FONT
    matrix_headers = [
        "Store_ID",
        "Store_Name",
        "Region",
        "City",
        "Action",
        "CapEx_Req_M",
        "Transfer_Factor",
        "Net_Annual_Lift_M",
        "Inc_3Yr_NPV_M",
        "Is_Active_Flag",
        "Decision_Flag_0_1",
    ]
    for col_i, h in enumerate(matrix_headers, start=1):
        c = ws.cell(row=19, column=col_i, value=h)
        c.font = HEADER_FONT
        c.fill = NAVY_FILL
        c.alignment = Alignment(horizontal="center", vertical="center")
        c.border = THIN_BORDER
    ws.row_dimensions[19].height = 22

    for idx, rec in enumerate(candidates_with_flags.itertuples(index=False), start=start_row):
        is_selected = int(rec.decision_flag) == 1
        row_fill = SELECTED_FILL if is_selected else (ZEBRA_FILL if idx % 2 == 1 else PatternFill("solid", fgColor="FFFFFF"))
        vals = [
            rec.store_id,
            rec.store_name,
            rec.region,
            rec.city,
            rec.action,
            float(rec.capex_m),
            float(rec.transfer_factor),
            float(rec.net_annual_lift_m),
            float(rec.incremental_3yr_npv_m),
            int(rec.is_active),
            int(rec.decision_flag),
        ]
        fmts = ["@", "@", "@", "@", "@", FMT_INR_M, FMT_DEC4, FMT_INR_M, FMT_INR_M, FMT_INT, FMT_INT]
        for col_i, (val, fmt) in enumerate(zip(vals, fmts), start=1):
            c = ws.cell(row=idx, column=col_i, value=val)
            c.font = BOLD_FONT if (is_selected and col_i in (1, 5, 11)) else BODY_FONT
            c.fill = row_fill
            c.border = THIN_BORDER
            c.number_format = fmt
            if col_i >= 6:
                c.alignment = Alignment(horizontal="right")

    # Conditional formatting rules
    ws.conditional_formatting.add(
        "C10",
        CellIsRule(operator="equal", formula=['"FEASIBLE"'], fill=PASS_FILL, font=BOLD_FONT),
    )
    ws.conditional_formatting.add(
        "I6:I9",
        CellIsRule(operator="equal", formula=['"PASS"'], fill=PASS_FILL, font=BOLD_FONT),
    )
    ws.conditional_formatting.add(
        f"K{start_row}:K{end_row}",
        CellIsRule(operator="equal", formula=["1"], fill=PASS_FILL, font=BOLD_FONT),
    )
    ws.conditional_formatting.add(
        f"I{start_row}:I{end_row}",
        ColorScaleRule(
            start_type="min", start_color="FCA5A5",
            mid_type="num", mid_value=0, mid_color="FEF9C3",
            end_type="max", end_color="86EFAC",
        ),
    )
    ws.freeze_panes = "A20"
    _autofit_columns(ws)


def _build_store_pnl_tab(
    wb: openpyxl.Workbook,
    stores_df: pd.DataFrame,
    selected_portfolio: pd.DataFrame,
) -> None:
    ws = wb.create_sheet("Store_FourWall_PnL")
    ws.views.sheetView[0].showGridLines = True

    _style_banner(
        ws,
        "120-STORE FOUR-WALL EBITDA WATERFALL P&L (PRIOR TO CORPORATE OVERHEAD)",
        "Live Waterfall Formulas: Gross Margin = Sales - COGS | Four-Wall EBITDA = Gross Margin - Shrinkage - Payroll - Rent",
        max_col=25,
    )

    action_lookup = dict(zip(selected_portfolio["store_id"], selected_portfolio["action"]))

    headers = [
        "Store_ID", "Store_Name", "Region", "City", "Latitude", "Longitude",
        "Store_SqFt", "Annual_Footfall", "Lease_Rem_Yrs",
        "Annual_Sales_M", "COGS_M", "Gross_Margin_M",
        "Shrinkage_Cost_M", "Store_Payroll_M", "Occupancy_Rent_M", "Four_Wall_EBITDA_M",
        "Sales_Per_SqFt_INR", "Gross_Margin_Pct", "Shrinkage_Pct",
        "Payroll_Pct", "Occupancy_Pct", "EBITDA_Margin_Pct",
        "Neighbors_3km", "Transfer_Factor", "MILP_Selected_Action",
    ]
    ws.row_dimensions[4].height = 24
    for col_i, h in enumerate(headers, start=1):
        c = ws.cell(row=4, column=col_i, value=h)
        c.font = HEADER_FONT
        c.fill = NAVY_FILL
        c.alignment = Alignment(horizontal="center", vertical="center")
        c.border = THIN_BORDER

    start_row = 5
    end_row = start_row + len(stores_df) - 1  # 124 for 120 stores

    for idx, rec in enumerate(stores_df.itertuples(index=False), start=start_row):
        row_fill = ZEBRA_FILL if idx % 2 == 1 else PatternFill("solid", fgColor="FFFFFF")
        row_vals = [
            rec.store_id,
            rec.store_name,
            rec.region,
            rec.city,
            float(rec.latitude),
            float(rec.longitude),
            int(rec.store_sqft),
            int(rec.annual_footfall),
            int(rec.lease_remaining_years),
            float(rec.annual_sales_m),
            float(rec.cogs_m),
            f"=J{idx}-K{idx}",                      # Gross_Margin_M
            float(rec.shrinkage_cost_m),
            float(rec.store_payroll_m),
            float(rec.occupancy_rent_m),
            f"=L{idx}-M{idx}-N{idx}-O{idx}",        # Four_Wall_EBITDA_M waterfall
            f"=(J{idx}*1000000)/G{idx}",            # Sales_Per_SqFt_INR
            f"=L{idx}/J{idx}",                      # Gross_Margin_Pct
            f"=M{idx}/J{idx}",                      # Shrinkage_Pct
            f"=N{idx}/J{idx}",                      # Payroll_Pct
            f"=O{idx}/J{idx}",                      # Occupancy_Pct
            f"=P{idx}/J{idx}",                      # EBITDA_Margin_Pct
            int(rec.cluster_neighbor_count),
            float(rec.transfer_factor),
            action_lookup.get(rec.store_id, "Hold"),
        ]
        fmts = [
            "@", "@", "@", "@", FMT_DEC4, FMT_DEC4,
            FMT_INT, FMT_INT, FMT_INT,
            FMT_INR_M, FMT_INR_M, FMT_INR_M,
            FMT_INR_M, FMT_INR_M, FMT_INR_M, FMT_INR_M,
            FMT_INR_INT, FMT_PCT, FMT_PCT,
            FMT_PCT, FMT_PCT, FMT_PCT,
            FMT_INT, FMT_DEC4, "@",
        ]
        for col_i, (val, fmt) in enumerate(zip(row_vals, fmts), start=1):
            c = ws.cell(row=idx, column=col_i, value=val)
            c.font = BOLD_FONT if col_i in (1, 16, 25) else BODY_FONT
            c.fill = row_fill
            c.border = THIN_BORDER
            c.number_format = fmt
            if col_i >= 5 and col_i != 25:
                c.alignment = Alignment(horizontal="right")
            elif col_i == 25:
                c.alignment = Alignment(horizontal="center")

    # Portfolio Total / Average Summary Row
    tot_row = end_row + 1
    ws.cell(row=tot_row, column=1, value="PORTFOLIO TOTAL / AVG").font = BOLD_FONT
    for col_i in range(1, 26):
        c = ws.cell(row=tot_row, column=col_i)
        c.fill = TOTAL_FILL
        c.border = TOTAL_BORDER
        if col_i in (7, 8):
            col_l = get_column_letter(col_i)
            c.value = f"=SUM({col_l}{start_row}:{col_l}{end_row})"
            c.number_format = FMT_INT
            c.font = BOLD_FONT
        elif 10 <= col_i <= 16:
            col_l = get_column_letter(col_i)
            c.value = f"=SUM({col_l}{start_row}:{col_l}{end_row})"
            c.number_format = FMT_INR_M
            c.font = BOLD_FONT
        elif col_i == 17:
            c.value = f"=(J{tot_row}*1000000)/G{tot_row}"
            c.number_format = FMT_INR_INT
            c.font = BOLD_FONT
        elif 18 <= col_i <= 22:
            num_col = {18: "L", 19: "M", 20: "N", 21: "O", 22: "P"}[col_i]
            c.value = f"={num_col}{tot_row}/J{tot_row}"
            c.number_format = FMT_PCT
            c.font = BOLD_FONT
        elif col_i == 24:
            c.value = f"=AVERAGE(X{start_row}:X{end_row})"
            c.number_format = FMT_DEC4
            c.font = BOLD_FONT

    ws.conditional_formatting.add(
        f"V{start_row}:V{end_row}",
        ColorScaleRule(
            start_type="min", start_color="FCA5A5",
            mid_type="num", mid_value=0.05, mid_color="FEF9C3",
            end_type="max", end_color="86EFAC",
        ),
    )
    ws.conditional_formatting.add(
        f"P{start_row}:P{end_row}",
        DataBarRule(start_type="min", end_type="max", color="3B82F6"),
    )
    ws.freeze_panes = "D5"
    _autofit_columns(ws)


def _build_spatial_tab(wb: openpyxl.Workbook, pairs_df: pd.DataFrame) -> None:
    ws = wb.create_sheet("Spatial_3km_Cannibalization")
    ws.views.sheetView[0].showGridLines = True

    _style_banner(
        ws,
        "SPATIAL CANNIBALIZATION MATRIX (<= 3.0 KM HAVERSINE CLUSTER PAIRS)",
        "Sister-Store Proximity Weights & Distance-Weighted Remodel Transfer Discounts",
        max_col=12,
    )

    start_row = 10
    end_row = start_row + max(len(pairs_df), 1) - 1

    # Summary KPI cards (Rows 4-7)
    ws.cell(row=4, column=1, value="SPATIAL CLUSTER SUMMARY").font = SECTION_FONT
    summary_items = [
        ("Total <= 3.0 km Sister Pairs", f"=COUNTA(A{start_row}:A{end_row})", FMT_INT),
        ("High-Risk Pairs (<= 1.0 km)", f'=COUNTIF(L{start_row}:L{end_row},"HIGH")', FMT_INT),
        ("Mean Cluster Distance (km)", f"=AVERAGE(I{start_row}:I{end_row})", FMT_DEC2),
        ("Mean Pair Transfer Discount", f"=AVERAGE(K{start_row}:K{end_row})", FMT_PCT),
    ]
    for i, (lbl, formula, fmt) in enumerate(summary_items, start=5):
        c1 = ws.cell(row=i, column=1, value=lbl)
        c2 = ws.cell(row=i, column=2, value=formula)
        c1.font = BOLD_FONT
        c2.font = BOLD_FONT
        c1.fill = KPI_FILL
        c2.fill = KPI_FILL
        c1.border = THIN_BORDER
        c2.border = THIN_BORDER
        c2.number_format = fmt
        c2.alignment = Alignment(horizontal="right")

    headers = [
        "Store_A", "Store_A_Name", "City_A", "Region_A",
        "Store_B", "Store_B_Name", "City_B", "Region_B",
        "Haversine_Dist_km", "Proximity_Weight", "Pair_Transfer_Discount", "Cluster_Risk_Tier",
    ]
    ws.row_dimensions[9].height = 22
    for col_i, h in enumerate(headers, start=1):
        c = ws.cell(row=9, column=col_i, value=h)
        c.font = HEADER_FONT
        c.fill = NAVY_FILL
        c.alignment = Alignment(horizontal="center", vertical="center")
        c.border = THIN_BORDER

    for idx, rec in enumerate(pairs_df.itertuples(index=False), start=start_row):
        row_fill = ZEBRA_FILL if idx % 2 == 1 else PatternFill("solid", fgColor="FFFFFF")
        vals = [
            rec.store_a, rec.store_a_name, rec.city_a, rec.region_a,
            rec.store_b, rec.store_b_name, rec.city_b, rec.region_b,
            float(rec.distance_km),
            f"=MAX(0,1-I{idx}/3)",
            f"=0.22*J{idx}",
            f'=IF(I{idx}<=1,"HIGH",IF(I{idx}<=2,"MEDIUM","LOW"))',
        ]
        fmts = ["@", "@", "@", "@", "@", "@", "@", "@", FMT_DEC4, FMT_DEC4, FMT_PCT, "@"]
        for col_i, (val, fmt) in enumerate(zip(vals, fmts), start=1):
            c = ws.cell(row=idx, column=col_i, value=val)
            c.font = BOLD_FONT if col_i in (1, 5, 12) else BODY_FONT
            c.fill = row_fill
            c.border = THIN_BORDER
            c.number_format = fmt
            if col_i in (9, 10, 11):
                c.alignment = Alignment(horizontal="right")
            elif col_i == 12:
                c.alignment = Alignment(horizontal="center")

    if len(pairs_df) > 0:
        ws.conditional_formatting.add(
            f"L{start_row}:L{end_row}",
            CellIsRule(operator="equal", formula=['"HIGH"'], fill=FAIL_FILL, font=BOLD_FONT),
        )
        ws.conditional_formatting.add(
            f"L{start_row}:L{end_row}",
            CellIsRule(operator="equal", formula=['"MEDIUM"'], fill=WARN_FILL, font=BOLD_FONT),
        )
        ws.conditional_formatting.add(
            f"L{start_row}:L{end_row}",
            CellIsRule(operator="equal", formula=['"LOW"'], fill=PASS_FILL, font=BOLD_FONT),
        )

    ws.freeze_panes = "A10"
    _autofit_columns(ws)


def _build_frontier_tab(wb: openpyxl.Workbook, frontier_df: pd.DataFrame) -> None:
    ws = wb.create_sheet("Scenario_Budget_Frontier")
    ws.views.sheetView[0].showGridLines = True

    _style_banner(
        ws,
        "CAPEX BUDGET EFFICIENT FRONTIER (MILP SOLVER VS GREEDY ROI BASELINE)",
        "Scenario Manager Comparison Across Budget Caps (₹60M - ₹360M) | Regional Floor Held Constant",
        max_col=14,
    )

    headers = [
        "Budget_Cap_M", "MILP_CapEx_Used_M", "CapEx_Util_Pct",
        "MILP_3Yr_NPV_M", "MILP_Annual_Lift_M", "Greedy_CapEx_M", "Greedy_3Yr_NPV_M",
        "MILP_Lift_Over_Greedy_M", "MILP_Lift_Pct",
        "Hold_Count", "Remodel_Count", "Relocate_Count", "Close_Count", "Base_Scenario_Flag",
    ]
    ws.row_dimensions[4].height = 24
    for col_i, h in enumerate(headers, start=1):
        c = ws.cell(row=4, column=col_i, value=h)
        c.font = HEADER_FONT
        c.fill = NAVY_FILL
        c.alignment = Alignment(horizontal="center", vertical="center")
        c.border = THIN_BORDER

    start_row = 5
    end_row = start_row + len(frontier_df) - 1

    for idx, rec in enumerate(frontier_df.itertuples(index=False), start=start_row):
        row_fill = ZEBRA_FILL if idx % 2 == 1 else PatternFill("solid", fgColor="FFFFFF")
        vals = [
            float(rec.budget_cap_m),
            float(rec.milp_capex_used_m),
            f"=B{idx}/A{idx}",
            float(rec.milp_npv_m),
            float(rec.milp_annual_lift_m),
            float(rec.greedy_capex_used_m),
            float(rec.greedy_npv_m),
            f"=D{idx}-G{idx}",
            f"=IF(G{idx}>0,H{idx}/G{idx},0)",
            int(rec.hold_count),
            int(rec.remodel_count),
            int(rec.relocate_count),
            int(rec.close_count),
            f'=IF(A{idx}=Executive_CapEx_Solver!$C$6,"BASE_CASE","")',
        ]
        fmts = [
            FMT_INR_M, FMT_INR_M, FMT_PCT,
            FMT_INR_M, FMT_INR_M, FMT_INR_M, FMT_INR_M,
            FMT_INR_M, FMT_PCT,
            FMT_INT, FMT_INT, FMT_INT, FMT_INT, "@",
        ]
        for col_i, (val, fmt) in enumerate(zip(vals, fmts), start=1):
            c = ws.cell(row=idx, column=col_i, value=val)
            c.font = BOLD_FONT if col_i in (1, 4, 8, 14) else BODY_FONT
            c.fill = row_fill
            c.border = THIN_BORDER
            c.number_format = fmt
            c.alignment = Alignment(horizontal="center" if col_i == 14 else "right")

    ws.conditional_formatting.add(
        f"A{start_row}:N{end_row}",
        FormulaRule(formula=[f'$N{start_row}="BASE_CASE"'], fill=SELECTED_FILL),
    )
    ws.conditional_formatting.add(
        f"H{start_row}:H{end_row}",
        DataBarRule(start_type="min", end_type="max", color="10B981"),
    )
    ws.freeze_panes = "B5"
    _autofit_columns(ws)


def build_capital_allocation_workbook(
    output_path: str | Path,
    stores_df: pd.DataFrame,
    pairs_df: pd.DataFrame,
    milp_result: dict,
    frontier_df: pd.DataFrame,
) -> Path:
    """Create the 4-tab styled Capital Allocation & Four-Wall EBITDA Excel workbook."""
    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    wb = openpyxl.Workbook()
    # Remove default sheet after building custom tabs
    default_sheet = wb.active

    _build_executive_solver_tab(
        wb,
        candidates_with_flags=milp_result["candidates_with_flags"],
        budget_m=milp_result["budget_m"],
        min_stores_per_region=milp_result["min_stores_per_region"],
    )
    _build_store_pnl_tab(
        wb,
        stores_df=stores_df,
        selected_portfolio=milp_result["selected_portfolio"],
    )
    _build_spatial_tab(wb, pairs_df=pairs_df)
    _build_frontier_tab(wb, frontier_df=frontier_df)

    wb.remove(default_sheet)
    wb.save(out_path)
    return out_path
