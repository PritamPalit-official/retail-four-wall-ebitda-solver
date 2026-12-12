"""Publication-grade matplotlib charts for Four-Wall EBITDA & MILP Solver."""

from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from fourwallkit.data_engine import REGIONS

plt.rcParams["text.parse_math"] = False
plt.rcParams["font.sans-serif"] = ["DejaVu Sans", "Arial", "Helvetica"]
plt.rcParams["axes.edgecolor"] = "#CBD5E1"
plt.rcParams["axes.linewidth"] = 0.8


def plot_fourwall_waterfall(stores_df: pd.DataFrame, out_path: Path) -> Path:
    """Plot portfolio-wide Four-Wall EBITDA waterfall prior to corporate overhead."""
    sales = float(stores_df["annual_sales_m"].sum())
    cogs = float(stores_df["cogs_m"].sum())
    gm = float(stores_df["gross_margin_m"].sum())
    shrink = float(stores_df["shrinkage_cost_m"].sum())
    payroll = float(stores_df["store_payroll_m"].sum())
    rent = float(stores_df["occupancy_rent_m"].sum())
    ebitda = float(stores_df["four_wall_ebitda_m"].sum())

    labels = [
        "Annual\nSales",
        "COGS",
        "Gross\nMargin",
        "Shrinkage",
        "Store\nPayroll",
        "Occupancy\nRent",
        "Four-Wall\nEBITDA",
    ]
    values = [sales, -cogs, gm, -shrink, -payroll, -rent, ebitda]
    is_total = [True, False, True, False, False, False, True]

    bottoms = []
    heights = []
    colors = []
    running = 0.0
    for val, tot in zip(values, is_total):
        if tot:
            bottoms.append(0.0)
            heights.append(val)
            running = val
            colors.append("#1B365D" if val == sales else ("#0F766E" if val == ebitda else "#2563EB"))
        else:
            bottoms.append(running + val)
            heights.append(abs(val))
            running += val
            colors.append("#DC2626")

    fig, ax = plt.subplots(figsize=(11.5, 6.2), dpi=300)
    x = np.arange(len(labels))
    bars = ax.bar(x, heights, bottom=bottoms, width=0.58, color=colors, edgecolor="#0F172A", linewidth=0.6)

    # Connector lines
    running_conn = 0.0
    for idx in range(len(labels) - 1):
        if is_total[idx]:
            running_conn = values[idx]
        else:
            running_conn += values[idx]
        ax.plot([x[idx] + 0.29, x[idx + 1] - 0.29], [running_conn, running_conn], color="#64748B", linestyle="--", linewidth=0.9)

    for idx, (bar, val, tot) in enumerate(zip(bars, values, is_total)):
        top_y = bar.get_y() + bar.get_height()
        pct = (abs(val) / sales) * 100.0
        sign = "" if tot else "-"
        txt = f"{sign}₹{abs(val):,.1f}M\n({pct:.1f}%)"
        ax.text(
            bar.get_x() + bar.get_width() / 2.0,
            top_y + sales * 0.018,
            txt,
            ha="center",
            va="bottom",
            fontsize=8.5,
            fontweight="bold",
            color="#0F172A",
        )

    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=9.5, fontweight="bold", color="#1E293B")
    ax.set_ylabel("INR Millions (₹M)", fontsize=10, fontweight="bold", color="#1E293B")
    ax.set_ylim(0, sales * 1.15)
    ax.grid(axis="y", linestyle=":", alpha=0.5, color="#94A3B8")
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    ax.set_title(
        "120-Store Portfolio Four-Wall EBITDA Waterfall (Prior to Corporate Overhead)",
        fontsize=12.5,
        fontweight="bold",
        color="#1B365D",
        pad=14,
    )
    fig.tight_layout()
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return out_path


def plot_spatial_cannibalization(
    stores_df: pd.DataFrame,
    pairs_df: pd.DataFrame,
    out_path: Path,
) -> Path:
    """Plot 2-panel spatial footprint with <=3 km links and transfer_factor decay curve."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.0, 5.8), dpi=300)

    # Panel 1: Geographic Store Footprint & <= 3.0 km sister links
    region_colors = {
        "North": "#2563EB",
        "South": "#059669",
        "West": "#D97706",
        "East": "#7C3AED",
    }
    coord_map = stores_df.set_index("store_id")[["longitude", "latitude"]].to_dict(orient="index")
    for pair in pairs_df.itertuples(index=False):
        p_a = coord_map[pair.store_a]
        p_b = coord_map[pair.store_b]
        ax1.plot(
            [p_a["longitude"], p_b["longitude"]],
            [p_a["latitude"], p_b["latitude"]],
            color="#EF4444",
            linewidth=1.1,
            alpha=0.65,
            zorder=2,
        )

    for reg in REGIONS:
        sub = stores_df[stores_df["region"] == reg]
        clustered = sub[sub["is_clustered_3km"]]
        isolated = sub[~sub["is_clustered_3km"]]
        ax1.scatter(
            isolated["longitude"],
            isolated["latitude"],
            c=region_colors[reg],
            s=36,
            alpha=0.80,
            edgecolors="#0F172A",
            linewidths=0.4,
            label=f"{reg} (Isolated)",
            zorder=3,
        )
        ax1.scatter(
            clustered["longitude"],
            clustered["latitude"],
            c=region_colors[reg],
            marker="^",
            s=58,
            alpha=0.95,
            edgecolors="#DC2626",
            linewidths=0.9,
            label=f"{reg} (<=3km Cluster)",
            zorder=4,
        )

    ax1.set_title("Store Geographic Clusters & <= 3.0 km Sister Links", fontsize=11, fontweight="bold", color="#1B365D", pad=10)
    ax1.set_xlabel("Longitude (°E)", fontsize=9.5, color="#1E293B")
    ax1.set_ylabel("Latitude (°N)", fontsize=9.5, color="#1E293B")
    ax1.grid(True, linestyle=":", alpha=0.45, color="#94A3B8")
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.legend(loc="lower right", fontsize=7.5, ncol=2, frameon=True, facecolor="white", framealpha=0.92)

    # Panel 2: Transfer Factor vs. Nearest Sister Store Distance
    clustered_df = stores_df[stores_df["nearest_sister_km"] <= 10.0]
    ax2.scatter(
        clustered_df["nearest_sister_km"],
        clustered_df["transfer_factor"],
        c=np.where(clustered_df["is_clustered_3km"], "#DC2626", "#0D9488"),
        s=48,
        alpha=0.85,
        edgecolors="#0F172A",
        linewidths=0.5,
        zorder=3,
    )
    # Theoretical single-pair transfer curve
    d_grid = np.linspace(0.0, 3.0, 100)
    tf_single = 1.0 - 0.22 * (1.0 - d_grid / 3.0)
    ax2.plot(d_grid, tf_single, color="#1B365D", linestyle="--", linewidth=1.6, label="Single-Pair Transfer Curve", zorder=2)
    ax2.axvline(3.0, color="#DC2626", linestyle=":", linewidth=1.4, label="3.0 km Cannibalization Cutoff")

    ax2.set_title("Remodel Transfer Factor vs. Nearest Sister Distance", fontsize=11, fontweight="bold", color="#1B365D", pad=10)
    ax2.set_xlabel("Nearest Sister Store Distance (km)", fontsize=9.5, color="#1E293B")
    ax2.set_ylabel("Remodel Transfer Factor (1.0 = No Discount)", fontsize=9.5, color="#1E293B")
    ax2.set_xlim(-0.2, 10.2)
    ax2.set_ylim(0.50, 1.05)
    ax2.grid(True, linestyle=":", alpha=0.45, color="#94A3B8")
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    ax2.legend(loc="lower right", fontsize=8.5, frameon=True, facecolor="white", framealpha=0.92)

    fig.suptitle("Spatial Cannibalization Engine (Vectorized Haversine <= 3.0 km)", fontsize=13, fontweight="bold", color="#1B365D", y=1.01)
    fig.tight_layout()
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return out_path


def plot_budget_frontier(frontier_df: pd.DataFrame, base_budget_m: float, out_path: Path) -> Path:
    """Plot CapEx Efficient Frontier comparing MILP Optimal NPV vs Greedy Baseline."""
    fig, ax = plt.subplots(figsize=(10.8, 5.8), dpi=300)

    budgets = frontier_df["budget_cap_m"].to_numpy()
    milp_npv = frontier_df["milp_npv_m"].to_numpy()
    greedy_npv = frontier_df["greedy_npv_m"].to_numpy()

    ax.plot(budgets, milp_npv, marker="o", linewidth=2.4, markersize=7, color="#1B365D", label="MILP 0-1 Knapsack Solver (Optimal)")
    ax.plot(budgets, greedy_npv, marker="s", linewidth=2.0, markersize=6, linestyle="--", color="#D97706", label="Greedy ROI-Ranked Baseline")
    ax.fill_between(budgets, greedy_npv, milp_npv, color="#10B981", alpha=0.16, label="MILP Value Lift Over Greedy")

    base_row = frontier_df[frontier_df["budget_cap_m"] == base_budget_m]
    if not base_row.empty:
        bx = float(base_row["budget_cap_m"].iloc[0])
        by_milp = float(base_row["milp_npv_m"].iloc[0])
        by_greedy = float(base_row["greedy_npv_m"].iloc[0])
        lift = by_milp - by_greedy
        ax.axvline(bx, color="#64748B", linestyle=":", linewidth=1.3)
        ax.annotate(
            f"Base Cap: ₹{bx:.0f}M\nMILP: ₹{by_milp:.1f}M\nLift: +₹{lift:.1f}M",
            xy=(bx, by_milp),
            xytext=(bx + 18, by_milp - (milp_npv.max() * 0.14)),
            arrowprops=dict(arrowstyle="->", color="#1B365D", lw=1.2),
            fontsize=8.8,
            fontweight="bold",
            color="#1B365D",
            bbox=dict(boxstyle="round,pad=0.35", facecolor="#EAF1FB", edgecolor="#1B365D", lw=0.9),
        )

    ax.set_title("CapEx Portfolio Efficient Frontier: MILP Solver vs. Greedy Ranking", fontsize=12.5, fontweight="bold", color="#1B365D", pad=12)
    ax.set_xlabel("CapEx Budget Ceiling (₹M)", fontsize=10, fontweight="bold", color="#1E293B")
    ax.set_ylabel("Portfolio 3-Year Incremental NPV (₹M)", fontsize=10, fontweight="bold", color="#1E293B")
    ax.set_ylim(0, milp_npv.max() * 1.15)
    ax.grid(True, linestyle=":", alpha=0.5, color="#94A3B8")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(loc="upper left", fontsize=9, frameon=True, facecolor="white", framealpha=0.94)

    fig.tight_layout()
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return out_path


def plot_regional_allocation(milp_result: dict, out_path: Path) -> Path:
    """Plot regional action mix vs active floor and regional CapEx/NPV allocation."""
    selected = milp_result["selected_portfolio"]
    min_floor = int(milp_result["min_stores_per_region"])

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.6, 5.6), dpi=300)

    # Panel 1: Stacked action mix per region + min active floor line
    action_colors = {
        "Hold": "#94A3B8",
        "Remodel": "#2563EB",
        "Relocate": "#059669",
        "Close": "#DC2626",
    }
    x = np.arange(len(REGIONS))
    bottoms = np.zeros(len(REGIONS))
    for act in ("Remodel", "Relocate", "Hold", "Close"):
        counts = np.array([int(((selected["region"] == r) & (selected["action"] == act)).sum()) for r in REGIONS])
        bars = ax1.bar(x, counts, bottom=bottoms, width=0.55, color=action_colors[act], edgecolor="#0F172A", linewidth=0.5, label=act)
        for idx, c in enumerate(counts):
            if c >= 2:
                ax1.text(x[idx], bottoms[idx] + c / 2.0, str(c), ha="center", va="center", fontsize=8.5, fontweight="bold", color="white")
        bottoms += counts

    ax1.axhline(min_floor, color="#B91C1C", linestyle="--", linewidth=1.6, label=f"Min Active Floor ({min_floor} Stores)")
    ax1.set_xticks(x)
    ax1.set_xticklabels(REGIONS, fontsize=10, fontweight="bold")
    ax1.set_ylabel("Store Count (30 / Region)", fontsize=10, fontweight="bold")
    ax1.set_ylim(0, 36)
    ax1.set_title("Optimal Action Mix & Regional Store Floor Check", fontsize=11, fontweight="bold", color="#1B365D", pad=10)
    ax1.grid(axis="y", linestyle=":", alpha=0.45, color="#94A3B8")
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.legend(loc="upper right", fontsize=8, ncol=3, frameon=True, facecolor="white")

    # Panel 2: Regional CapEx Allocated vs 3-Yr NPV Generated
    capex_vals = [milp_result["regional_capex_m"][r] for r in REGIONS]
    npv_vals = [milp_result["regional_npv_m"][r] for r in REGIONS]
    w = 0.34
    b1 = ax2.bar(x - w / 2, capex_vals, width=w, color="#2563EB", edgecolor="#0F172A", linewidth=0.5, label="CapEx Allocated (₹M)")
    b2 = ax2.bar(x + w / 2, npv_vals, width=w, color="#0D9488", edgecolor="#0F172A", linewidth=0.5, label="3-Yr Incremental NPV (₹M)")

    max_v = max(capex_vals + npv_vals)
    for bar in list(b1) + list(b2):
        h = bar.get_height()
        ax2.text(bar.get_x() + bar.get_width() / 2.0, h + max_v * 0.018, f"₹{h:.1f}M", ha="center", va="bottom", fontsize=8.2, fontweight="bold", color="#0F172A")

    ax2.set_xticks(x)
    ax2.set_xticklabels(REGIONS, fontsize=10, fontweight="bold")
    ax2.set_ylabel("INR Millions (₹M)", fontsize=10, fontweight="bold")
    ax2.set_ylim(0, max_v * 1.26)
    ax2.set_title("Regional CapEx Deployment vs. 3-Yr NPV Return", fontsize=11, fontweight="bold", color="#1B365D", pad=10)
    ax2.grid(axis="y", linestyle=":", alpha=0.45, color="#94A3B8")
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    ax2.legend(loc="upper right", fontsize=8.5, frameon=True, facecolor="white")

    fig.suptitle(
        f"Base Case Optimal Portfolio (CapEx: ₹{milp_result['total_capex_m']:.1f}M / ₹{milp_result['budget_m']:.0f}M | NPV: ₹{milp_result['total_npv_m']:.1f}M)",
        fontsize=12.5,
        fontweight="bold",
        color="#1B365D",
        y=1.01,
    )
    fig.tight_layout()
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return out_path


def generate_all_charts(
    images_dir: str | Path,
    stores_df: pd.DataFrame,
    pairs_df: pd.DataFrame,
    milp_result: dict,
    frontier_df: pd.DataFrame,
) -> dict:
    """Generate all 4 high-DPI analytical charts into images_dir."""
    img_dir = Path(images_dir)
    img_dir.mkdir(parents=True, exist_ok=True)

    return {
        "waterfall": str(plot_fourwall_waterfall(stores_df, img_dir / "fourwall_ebitda_waterfall.png")),
        "spatial": str(plot_spatial_cannibalization(stores_df, pairs_df, img_dir / "spatial_cannibalization_map.png")),
        "frontier": str(plot_budget_frontier(frontier_df, milp_result["budget_m"], img_dir / "solver_budget_frontier.png")),
        "regional": str(plot_regional_allocation(milp_result, img_dir / "regional_action_allocation.png")),
    }
