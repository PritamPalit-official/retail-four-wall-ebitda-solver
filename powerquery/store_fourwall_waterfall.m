// Power Query (M) — Multi-Store Retail Four-Wall EBITDA Waterfall ETL
// Standardizes store-level P&L metrics prior to corporate overhead allocation.
let
    // Parameter: Point to folder containing raw store P&L CSV exports (data/raw)
    RawFolderPath = "data\raw",
    FolderSource = Folder.Files(RawFolderPath),
    CsvFiles = Table.SelectRows(FolderSource, each Text.Lower([Extension]) = ".csv"),
    CombinedBinary = Table.Combine(
        Table.AddColumn(
            CsvFiles,
            "ParsedCsv",
            each Csv.Document([Content], [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv])
        )[ParsedCsv]
    ),
    PromotedHeaders = Table.PromoteHeaders(CombinedBinary, [PromoteAllScalars = true]),
    TypedColumns = Table.TransformColumnTypes(
        PromotedHeaders,
        {
            {"store_id", type text},
            {"store_name", type text},
            {"region", type text},
            {"city", type text},
            {"latitude", type number},
            {"longitude", type number},
            {"store_sqft", Int64.Type},
            {"annual_footfall", Int64.Type},
            {"lease_remaining_years", Int64.Type},
            {"annual_sales_m", type number},
            {"cogs_m", type number},
            {"shrinkage_cost_m", type number},
            {"store_payroll_m", type number},
            {"occupancy_rent_m", type number}
        }
    ),
    // Waterfall step 1: Gross Margin (₹M)
    AddGrossMargin = Table.AddColumn(
        TypedColumns,
        "Gross Margin (M)",
        each [annual_sales_m] - [cogs_m],
        type number
    ),
    // Waterfall step 2: Four-Wall EBITDA (₹M) prior to corporate overhead
    AddFourWallEBITDA = Table.AddColumn(
        AddGrossMargin,
        "Four-Wall EBITDA (M)",
        each [#"Gross Margin (M)"] - [shrinkage_cost_m] - [store_payroll_m] - [occupancy_rent_m],
        type number
    ),
    // Standardized productivity and margin ratios
    AddSalesPerSqFt = Table.AddColumn(
        AddFourWallEBITDA,
        "Sales/Sq.Ft",
        each try ([annual_sales_m] * 1000000) / [store_sqft] otherwise 0,
        type number
    ),
    AddGrossMarginPct = Table.AddColumn(
        AddSalesPerSqFt,
        "Gross Margin %",
        each try [#"Gross Margin (M)"] / [annual_sales_m] otherwise 0,
        Percentage.Type
    ),
    AddShrinkagePct = Table.AddColumn(
        AddGrossMarginPct,
        "Shrinkage %",
        each try [shrinkage_cost_m] / [annual_sales_m] otherwise 0,
        Percentage.Type
    ),
    AddStorePayrollPct = Table.AddColumn(
        AddShrinkagePct,
        "Store Payroll %",
        each try [store_payroll_m] / [annual_sales_m] otherwise 0,
        Percentage.Type
    ),
    AddOccupancyPct = Table.AddColumn(
        AddStorePayrollPct,
        "Occupancy %",
        each try [occupancy_rent_m] / [annual_sales_m] otherwise 0,
        Percentage.Type
    ),
    AddEbitdaMarginPct = Table.AddColumn(
        AddOccupancyPct,
        "Four-Wall EBITDA %",
        each try [#"Four-Wall EBITDA (M)"] / [annual_sales_m] otherwise 0,
        Percentage.Type
    ),
    AddLeaseBucket = Table.AddColumn(
        AddEbitdaMarginPct,
        "Lease Expiration Bucket",
        each if [lease_remaining_years] <= 2 then "0-2 Yrs (Near-Term)"
             else if [lease_remaining_years] <= 5 then "3-5 Yrs (Mid-Term)"
             else "6+ Yrs (Long-Term)",
        type text
    ),
    SortedOutput = Table.Sort(AddLeaseBucket, {{"region", Order.Ascending}, {"store_id", Order.Ascending}})
in
    SortedOutput
