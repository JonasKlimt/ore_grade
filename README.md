# Ore Grade Scenarios

This repository implements a data pipeline that compiles, cleans and analyses ore-grade, mine-production (and commodity-price) data for ten minerals. Mine-level ore-grade and production data are sourced from S&P Global (SPGlobal); total global annual production data are sourced from the USGS Mineral Commodity Summaries (MCS); monthly commodity closing prices are sourced from S&P Global (LME and LBMA series). For each commodity the pipeline computes a production-weighted average ore grade per year and fits power-law regression models of ore grade as a function of cumulative global mine production, annual production, year, and commodity price, providing empirical depletion curves. Future mine production scenarios from literature are then combined with the generated regression functions to provide scenarios for future ore grade development.

> [!NOTE] 
> This analysis is part of the publication:
> {PLACEHOLDER]

---

## Data sources

### S&P Global (SPGlobal)

One Excel export (`.xls`) per commodity, located in `data/raw/SPGlobal/`. The files are **not tracked in git** (proprietary data — contact S&P Global for access). The data were pre-filtered using the S&P Global screening tool to include only mines that had at least one year of reported production data in any of the benchmark years 1991, 1995, 2000, 2005, 2010, 2015, 2020 and 2025.

#### Metadata columns (one value per mine)

| Column | Description |
|---|---|
| `PROP_NAME` | Mine / property name |
| `PROP_ID` | Unique S&P property identifier |
| `OPERATOR_NAME` | Current operating company |
| `OWNER_NAME` | Current owner company |
| `COUNTRY_NAME` | Country of operation |
| `GEOLOGIC_ORE_BODY_TYPE` | Deposit type |
| `ORE_MINERALS` | Principal ore minerals |
| `PRIMARY_COMMODITY` | Primary commodity produced |
| `COMMODITIES_LIST` | All commodities produced |
| `ACTV_STATUS` | Operating status (Active / Care & Maintenance / etc.) |
| `DEV_STAGE` | Development stage |
| `MINING_METHODS` | All mining methods used |
| `MINING_METHOD1` | Primary mining method |
| `PROCESSING_METHODS` | All processing methods used |
| `PROCESSING_METHOD1` | Primary processing method |
| `PRODUCTION_FORMS` | Product forms (Concentrate, Doré, etc.) |

#### Time-series columns (one column per year, 1991–2025)

| Commodity | Production series (header) | Unit | Grade series (header) | Unit |
|---|---|---|---|---|
| Cobalt | `RECOVERED_METAL_KILOTONNES` | kt → converted to t | `HEAD_GRD_PCT` | % |
| Copper | `RECOVERED_METAL_KILOTONNES` | kt → converted to t | `HEAD_GRD_PCT` | % |
| Gold | `RECOVERED_METAL_000_OZ` | 000 troy oz → converted to t | `HEAD_GRD_G_PER_TONNE` | g/t → converted to % |
| Iron | `ORE_PROCESSED_MASS_BY_PERIOD` | t | `HEAD_GRD` | % |
| Lead | `RECOVERED_METAL_KILOTONNES` | kt → converted to t | `HEAD_GRD_PCT` | % |
| Lithium | `ORE_PROCESSED_MASS_BY_PERIOD` | t (ore) → converted to Li metal via grade × Li₂O→Li factor | `HEAD_GRD_PCT` (dead link, positionally detected) | % Li₂O |
| Manganese | `ORE_PROCESSED_MASS_BY_PERIOD` | t | `MANGANESE_HEAD_GRD` | % |
| Nickel | `RECOVERED_METAL_KILOTONNES` | kt → converted to t | `HEAD_GRD_PCT` | % |
| Platinum | `RECOVERED_METAL_000_OZ` | 000 troy oz → converted to t | `HEAD_GRD_G_PER_TONNE` | g/t → converted to % |
| Zinc | `RECOVERED_METAL_KILOTONNES` | kt → converted to t | `HEAD_GRD_PCT` | % |

> **Unit notes**: 1 kt = 1,000 t; 1,000 troy oz = 0.031103 t; 1 g/t = 0.0001%; lithium Li₂O→Li factor = 2×6.941 / (2×6.941 + 15.999) ≈ 0.4646.

---

### USGS Mineral Commodity Summaries (MCS)

Located in `data/raw/USGS/`. Total global annual mine production (tonnes, metal content) per commodity, covering 1996–2025, compiled from the annual USGS Mineral Commodity Summaries. Data extraction from published PDF reports was performed using **Claude Sonnet** for automated table recognition and value transcription.

Two files are provided:

| File | Description |
|---|---|
| `USGS_MCS_compilation.xlsx` | Full compiled dataset across all MCS editions (complied using Claude Sonnet 5) |
| `USGS_mine_production_data_1996-2025.csv` | World production values used in the analysis |

The CSV has commodities on rows and years (1996–2025) on columns. Commodities covered: Nickel, Cobalt, Copper, Lithium, Manganese, Lead, Zinc, Platinum, Gold, Iron Ore (and others not used in the analysis).

---

### S&P Global — Commodity Closing Prices

Located in `data/raw/SPGlobal/SPGlobal_Export_prices.xls`. **Not tracked in git** (proprietary data — contact S&P Global for access). Monthly closing prices for seven commodities covering January 1991 – December 2025, aggregated to annual means in the pipeline.

| Column in file | Commodity | Source / exchange | Unit |
|---|---|---|---|
| `LME-Copper Grade A Cash` | Copper | London Metal Exchange | USD/tonne |
| `LME-Nickel Cash` | Nickel | London Metal Exchange | USD/tonne |
| `LME-Cobalt Cash` | Cobalt | London Metal Exchange | USD/tonne |
| `LBMA-Gold Bullion` | Gold | London Bullion Market Association | USD/troy oz |
| `LME-Lead Cash` | Lead | London Metal Exchange | USD/tonne |
| `LME-SHG Zinc 99.995% Cash` | Zinc | London Metal Exchange | USD/tonne |
| `LBMA-Platinum` | Platinum | London Bullion Market Association | USD/troy oz |

> Commodities without price data in this file (iron, lithium, manganese) display a "No price data available" message in panel 4 of their respective figures.

---

### Future demand / extraction scenarios

Three published scenario sets drive the forward-looking ore-grade estimates. All are harmonised to **tonnes per year** on load.

| Folder | File(s) | Sheet / layout | Native unit | Scenarios | Commodities |
|---|---|---|---|---|---|
| `data/raw/IEA/` | `CM_Data_Explorer_1_Minerals_Demand.xlsx` | `1 Total demand for key minerals`; per-commodity blocks, the `Total demand` row is used | kt | Stated Policies, Announced Pledges, Net Zero by 2050 | copper, cobalt, lithium, nickel |
| `data/raw/Naegler_et_al._(2025)/` | `figure_2_plot_quantities.xlsx` | `Fig2`; tidy, annual columns 2015–2050 | t/a | REF, WB2D, 1.5C | all but gold |
| `data/raw/Menacho_et_al._(2026)/` | `figure_4_plot_quantities.xlsx`, `figure_4_plot_quantities_high_recycling.xlsx` | one sheet per commodity; tidy long | kg | 3 IAMs × 8 scenarios × 2 recycling variants = 48 | all but gold and lead |

Notes on the sources:

- **IEA** provides only 2024, 2030, 2035, 2040, 2045 and 2050; intermediate years are linearly interpolated. Its `Total demand` row already includes non-transition ("Other uses") demand, so no correction is applied.
- **Naegler** data is technology roadmap **RM1** only — RM2 is not present in the file. Coal, gas and oil rows are energy carriers and are dropped.
- **Menacho** scenario names are reused across the three IAMs with different meanings, so scenarios are keyed as `<model>|<scenario>`. Years beyond 2050 are dropped and the 5-year steps are linearly interpolated.

**References**

- Naegler, T., Rauner, S., Dirnaichner, A., Jochem, P., Schlosser, S., & Luderer, G. (2025). Raw material demand and geopolitical risk in carbon-neutral futures. *Energy Policy*, 204, 114622. https://doi.org/10.1016/j.enpol.2025.114622
- Menacho, A. J. H., Bantje, D., Bauer, C., Bauer, N., Daioglou, V., Krey, V., Luderer, G., Maczek, F., McKenna, R., & Sacchi, R. (2026). Environmental and material implications of global climate mitigation pathways. *In Review*. https://doi.org/10.21203/rs.3.rs-9527853/v1
- IEA. (2025). *Global Critical Minerals Outlook 2025*. https://www.iea.org/reports/global-critical-minerals-outlook-2025

---

## Results

### Tables (`reports/tables/`)

> [!NOTE]
> All tables are generated by the pipeline. Only the scenario projection tables (`scenario_production_ore_grade` and `scenario_production_ore_grade_average`, 2020–2050) are included in this repository. The others are not, because they contain aggregated S&P Global data (see [License](#license)). An S&P Global licence is required to reproduce them.

| File | Description |
|---|---|
| `weighted_ore_grade_summary.csv/.xlsx` | Annual production-weighted average ore grade per commodity (1991–2025), with number of mine datapoints used, SPGlobal production included in the average, total SPGlobal production available that year, and % coverage |
| `cumulative_mine_production.csv/.xlsx` | Cumulative global mine production (tonnes, metal content) per commodity, accumulated from 1996 using USGS data |
| `scenario_production_ore_grade.csv/.xlsx` | Every scenario trajectory 2020–2050 and the ore grades it implies — see [Scenario ore-grade estimation](#scenario-ore-grade-estimation) |
| `scenario_production_ore_grade_average.csv/.xlsx` | Pooled min / mid / max annual production and ore grade per commodity and year across all scenarios (the envelope shown in the scenario figures) |

### Regression outputs (`reports/regression/`)

| File | Description |
|---|---|
| `regression_equations.txt` | Power-law fit equations and R² for four regression types per commodity: ore grade vs year, vs annual production, vs cumulative production, and vs commodity price |
| `regression_parameters.csv` | Machine-readable fit parameters (a, b, c, R², n, regression_type, x_variable) |

### Figures (`reports/figures/`)

One four-panel figure per commodity (`<commodity>_combined.png`):

| Panel | Content |
|---|---|
| 1 — Weighted-average ore grade | Annual production-weighted ore grade (blue markers); number of SPGlobal datapoints (grey right axis); four power-law regression dotted lines (orange = vs year, green = vs annual production, red = vs cumulative production, purple = vs price) with equations and R² |
| 2 — Ore grade by mine | Connected dot-plot of individual mine ore grades per year (SPGlobal); unweighted average ore grade (dashed black) |
| 3 — Annual mine production | Stacked area of per-mine production (SPGlobal); total production used in the weighted average (black dashed); total global production (black dotted, USGS) |
| 4 — Commodity closing price (half width) | Annual mean closing price 1991–2025 (SPGlobal); "No price data available" for iron, lithium, manganese |

One combined figure (`weighted_average_ore_grade.png`): weighted-average ore grade for all ten commodities on a broken y-axis (four tiers: iron/manganese, mid-grade group, cobalt, gold/platinum).

Per-commodity historical figures are written to `historical_compact/` (4 panels) and `historical_extended/` (8 panels); scenario figures go to `scenarios/`.

### Scenario ore-grade estimation

Future ore grades are estimated by feeding each published demand/extraction scenario into the power-law regressions fitted above. The chain runs as part of `scripts/run_pipeline.py` (`src/scenarios.py` for the data, `src/plotting_scenarios.py` for the figures).

**Method**

1. **Load and harmonise** — the three sources are read and converted to tonnes per year (kt ×1000, kg ÷1000, t/a unchanged).
2. **Gap-fill to a total-production basis** — Menacho reports extraction for energy technologies only, and Naegler reports energy-transition demand only. Both therefore sit far below total global mine production. For each scenario the constant difference to the USGS total in an **anchor year** is added to every year: **2020** for Menacho, **2015** for Naegler. This lazily accounts for demand from other sectors (e.g. the built environment) and assumes that non-transition demand stays flat at its anchor-year level through 2050. IEA `Total demand` needs no correction.
3. **Interpolate** — each trajectory is put on a 1-year grid by linear interpolation strictly *between* its own first and last reported year; nothing is extrapolated, so IEA series begin in 2024. Results are clipped to 2020–2050.
4. **Build cumulative production** — years covered by the USGS record take the historical cumulative value (accumulated from 1996), so every scenario shares an identical baseline; from 2026 the scenario's own annual production is accumulated on top.
5. **Project ore grade** — annual production is fed into the *ore grade vs annual production* regression and cumulative production into the *ore grade vs cumulative production* regression.
6. **Pool bounds** — for each commodity and year, the minimum, maximum and midpoint `(min+max)/2` across **all** scenarios from **all** sources. Ore-grade bounds additionally pool both regression bases *and* the *ore grade vs year* regression, the latter treated as one further pathway from `TIME_REGRESSION_START_YEAR` (2025) onward, so the band spans the full spread of projections.

**Figures (`reports/figures/scenarios/<commodity>_scenarios.png`)**

A 2×2 grid sharing the x-axis within each column, spanning 1990–2050. Only the top row is titled, so the titles act as column headers.

| | Left column — *historic and future scenario production/demand* (Mt) | Right column — *historic and future scenario ore grade* (%) |
|---|---|---|
| **Row 1** | USGS record 1990–2025 (black) plus every individual scenario, coloured by source | Historical weighted-average grade (black) plus, per scenario, a **dotted** line from the annual-production regression and a **solid** line from the cumulative-production regression, in the same source colours; **black dashed** = ore grade vs year regression |
| **Row 2** | USGS record plus the pooled min/max envelope (light fill, darker bound lines, darker midline) | Historical grade plus the pooled ore-grade envelope |

**Summary figure (`reports/figures/scenarios/ore_grade_scenarios_summary.png`)**

Single-column ES&T figure (84.7 mm wide, 600 dpi) of the bottom-right panel above for copper, nickel, lead, zinc and gold (2 rows × 3 columns, the sixth slot is the legend). History is the grey line; the pooled low, mid (`(min+max)/2`) and high ore grades are three solid teal lines of identical width inside a light band. Panels keep their own y-scales under one shared "Ore grade (%)" label. Built by `plot_ore_grade_scenario_summary` in `src/plotting_scenarios.py`.

### Assumptions and limitations

The SI text distributed with this work summarises the headline method. This section records the full set of assumptions, including those omitted there for brevity. They are grouped by where they enter the chain.

#### Scope and commodity coverage

- The study scope is set entirely by the **S&P Global ore-grade export**: the ten commodities analysed are those for which an export was obtained. No commodity outside that set is considered, regardless of scenario availability.
- **Projection is only sufficiently constrained for four commodities: copper, lead, nickel and zinc.** The other six (`INSUFFICIENT_DATA_COMMODITIES` in `src/utils.py`) are still processed and plotted, but carry an `insufficient data` warning on the figure and should not be read quantitatively:

  | Commodity | Reason |
  |---|---|
  | gold | No coverage in any of the three scenario sources — no scenario pathway. The projection is a regression of ore grade over time only; the min/max band is an arbitrary ±20 % (2025) to ±80 % (2050) around the mid value, linearly interpolated, not a scenario bandwidth |
  | cobalt | vs-year fit degenerate (`a=0`); production-based fits only moderate (R² ≈ 0.61 / 0.63) |
  | iron | Weak fits (R² ≈ 0.19–0.23) *and* an ore-vs-metal reporting-basis mismatch (below) |
  | lithium | No robust grade–production relationship (R² ≈ 0.09–0.12); fitted exponents are positive, so projected grade *rises* with extraction |
  | manganese | No robust relationship (R² ≈ 0.07–0.20); annual exponent `b ≈ -5.4` is extremely production-sensitive |
  | platinum | vs-annual fit `b ≈ -13.4` with R² ≈ 0.17 produces **physically impossible extrapolations** (2050 pooled max exceeds 10 000 % grade) |

- Source coverage is uneven and no gap-filling across sources is attempted: **IEA** covers only copper, cobalt, lithium and nickel; **Menacho** does not cover lead; **gold** appears in none. A commodity's envelope is therefore built from whatever subset of sources happens to cover it, and envelope widths are **not comparable between commodities**. Ensemble size per commodity:

  | Ensemble members | Commodities | Sources contributing |
  |---|---|---|
  | 54 | copper, cobalt, lithium, nickel | IEA (3) + Naegler (3) + Menacho (48) |
  | 51 | iron, manganese, platinum, zinc | Naegler (3) + Menacho (48) |
  | 3 | **lead** | Naegler only |
  | 0 | gold | — (band is arbitrary ±20 %→±80 %, see above) |

- **Lead is a special case.** Its regressions are among the strongest (R² ≈ 0.82 / 0.68), so it is not flagged `insufficient data`, but its envelope is derived from **three Naegler scenarios alone**. Its band reflects the spread of a single study rather than a cross-source range and is correspondingly narrow — narrowness here indicates thin coverage, not agreement.
- IEA aggregates without a project equivalent (`Magnet rare earth elements`, `Graphite`) and Naegler's energy-carrier rows (`Coal`, `Gas`, `Oil`) are dropped.

#### Scenario harmonisation

- **Naegler is roadmap RM1 only.** RM2 is not present in the supplied file. The technology-roadmap dimension is therefore unexplored, and the reported spread understates the true scenario range.
- **Menacho scenario names are model-specific** and are keyed as `<model>|<scenario>`; identical scenario labels across IMAGE / MESSAGE / REMIND do not denote the same scenario.
- Both Menacho workbooks (`base` and `high_recycling`) are pooled into the ensemble **as equally weighted members**. The recycling assumption is treated as scenario spread, not as a separate dimension.
- Menacho reports 2020–2100 in 5-year then 10-year steps; **years beyond 2050 are discarded**, and the 5-year steps are linearly interpolated. IEA's 2024/2030/2035/2040/2045/2050 points are likewise linearly interpolated. Linear interpolation between sparse points understates any curvature within an interval.
- **No extrapolation is performed.** Each trajectory is interpolated only between its own first and last reported year, so IEA series begin in **2024**, not 2020. The 2020–2023 portion of the envelope rests on Naegler and Menacho alone.
- Naegler's offset is anchored at **2015** (its first year) but the plotted/tabulated series is clipped to 2020 onward, so its 2020 value does not coincide exactly with the USGS 2020 total.
- The gap-fill offset is **additive and constant**, assuming non-transition demand is frozen at its base-year level to 2050. It is applied per scenario and can in principle be negative if a scenario exceeds observed production in its anchor year.
- **IEA is total demand, not primary production**, and is included uncorrected. This is equivalent to assuming zero secondary supply — a deliberate extreme bounding case, not a projection.

#### Cumulative production

- Cumulative production is counted from **1996**, the first year of the USGS compilation. It therefore represents cumulative extraction over the observation period, **not total historical extraction**, and omits all pre-1996 mining. Because the same truncated basis is used for both fitting and projection the relationship is internally consistent, but the absolute x-values are not true resource-depletion totals.
- All scenarios share an **identical historical cumulative baseline through 2025**; divergence begins only in 2026. Scenario-specific 2020–2025 annual values do not feed the cumulative series.

#### Ensemble and bounds

- Bounds are the **plain min and max across the ensemble**, and the middle case is the **arithmetic midpoint** `(min+max)/2` — not a median, mean, or probability-weighted estimate. The midpoint is not a most-likely value and generally corresponds to no actual scenario.
- The envelope expresses **scenario and model spread, not statistical uncertainty**. Regression fit uncertainty is not propagated; each fit is applied as a point estimate.
- The ensemble is **numerically dominated by Menacho** (48 of the 51–54 members wherever it has coverage). Because the bounds use min/max this does not bias the envelope edges, but it does mean the ensemble is not a balanced sample of the literature, and any future switch to a median or mean would be driven almost entirely by one study.
- The **ore-grade envelope pools three different model forms** (vs annual production, vs cumulative production, vs year) into one band. These are alternative descriptions of the same historical data rather than independent scenarios, so the band mixes scenario spread with model-form spread.
- The **vs-year regression enters the envelope only from 2025**, so the envelope's lower edge can step down discontinuously at that year.
- **Degenerate vs-year fits drop out of the envelope by numerical accident, not by design.** Cobalt and lithium both fit `a=0`; evaluating `0 × year^b` overflows to `NaN`, which the finite-value filter then excludes. The desired outcome is reached, but it is not guarded by an explicit R² test — a future refit that yields a small non-zero `a` would silently re-enter the envelope.

#### Regression behaviour

- Fits are power laws (`a·X^b`, or `a·X^b + c` where that scores a higher R²) selected purely on R², with **no test of physical plausibility** and no constraint that grade must decline, stay positive, or remain below 100 %.
- Several fits are **numerically ill-conditioned**: the vs-year form uses the raw calendar year as x, giving exponents such as `b ≈ -23.6` (copper) to `-62.3` (gold), and the cumulative form relies on near-cancelling large `a` and `c` terms. These are valid over the fitted range but degrade rapidly outside it.
- Fits are estimated on **1996–2025** (grade data begin 1991, but USGS production begins 1996), so `n ≤ 30` for the production-based forms and as few as 17 for manganese.
- The `low_confidence` flag in the output table marks rows where either production-based fit has `R² < LOW_CONFIDENCE_R2` (0.3) or a non-finite R².

#### Historical ore-grade data

- The weighted average uses only mine-years reporting **both** a grade and a processed-ore mass; mines missing either are excluded from that year's average, so coverage varies over time (reported per year in `weighted_ore_grade_summary`).
- Reported grades are **head grades**, i.e. grade of ore delivered to processing — not in-situ resource grade, and not adjusted for recovery.
- Unit conversions applied: gold and platinum g/t → %; lithium **% Li₂O → % Li** (factor 0.4646) to match the USGS lithium-content basis; production kt and thousand troy oz → tonnes.
- **Iron**: the USGS series is tonnes of *ore* while the S&P grades and both scenario sources refer to *metal* content. The offset absorbs the resulting level difference (~2200 Mt) but not the growth-rate difference.
- `USGS_MCS_compilation.xlsx` was compiled from archived USGS PDFs with LLM assistance and its own read-me advises spot-checking. The pipeline reads the smaller curated `USGS_mine_production_data_1996-2025.csv`, not the compilation.
- S&P Global data are licensed and **not redistributed** with this repository. This covers the raw S&P data (downloaded from S&P Global), the processed S&P data (the cleaned dataset generated by this pipeline, `data/processed/`) and the aggregated S&P data underlying the generated plots (`reports/tables/`, except the scenario projection tables); `.gitignore` excludes `data/raw/SPGlobal/*.xls[x]`, `data/processed/` and `reports/tables/` apart from those scenario tables. An S&P Global licence is required to replicate the results.

**Table (`reports/tables/scenario_production_ore_grade.csv`)**

Long format, one row per scenario-year plus pooled aggregate rows.

| Column | Description |
|---|---|
| `row_type` | `scenario` (one trajectory) or `aggregate` (pooled `min`/`mid`/`max`, carried in `scenario`) |
| `commodity`, `source`, `scenario`, `variant`, `year` | Identifiers; `variant` distinguishes Menacho's `base` and `high_recycling` workbooks |
| `annual_t`, `annual_Mt` | Annual production/demand after the offset |
| `cumulative_t`, `cumulative_Mt` | Cumulative production since 1996 |
| `ore_grade_from_annual_pct` | Ore grade from the annual-production regression |
| `ore_grade_from_cumulative_pct` | Ore grade from the cumulative-production regression |
| `ore_grade_pct` | Pooled ore grade (aggregate rows only) |
| `offset_applied_t`, `offset_applied_Mt` | Constant added in step 2 (0 for IEA) |
| `r2_annual`, `r2_cumulative`, `low_confidence` | Fit quality and the resulting flag |
| `caveat` | Free-text note on the offset basis and the iron unit mismatch |

---

## Layout

```
data/
  raw/
    SPGlobal/   # proprietary .xls files (not tracked — see .gitignore)
                # SPGlobal_Export_ore_grade_<commodity>.xls (10 files)
                # SPGlobal_Export_prices.xls
    USGS/       # USGS_mine_production_data_1996-2025.csv (tracked)
    IEA/                        # Global Critical Minerals Outlook 2025
    Naegler_et_al._(2025)/      # figure_2_plot_quantities.xlsx
    Menacho_et_al._(2026)/      # figure_4_plot_quantities(.._high_recycling).xlsx
  processed/    # cleaned tidy CSVs, one per commodity (generated, NOT tracked: mine-level S&P data)
reports/
  figures/
    historical_compact/    # 4-panel figures per commodity + combined weighted-average chart
    historical_extended/   # 8-panel figures per commodity (adds production breakdowns)
    scenarios/             # 2x2 scenario production + ore-grade figures per commodity
  tables/       # summary, cumulative production and scenario tables (generated)
  regression/   # regression equations and parameters (generated)
scripts/
  run_pipeline.py   # end-to-end entry point
src/
  cleaning.py   # raw .xls → tidy CSV
  analysis.py   # production-weighted average grade
  regression.py # cumulative production table + power-law fits
  scenarios.py  # future demand/extraction scenarios + projected ore grades
  plotting.py   # historical figures
  plotting_scenarios.py  # scenario figures
  usgs.py       # USGS data loader
  prices.py     # SPGlobal commodity price loader
  utils.py      # shared paths, constants, helpers
  figstyle/     # shared figure style (palette.py, style.mplstyle)
environment.yml # Conda environment with pinned direct dependency versions
```

## Usage

```powershell
# Create and activate the conda environment (first time only)
conda env create -f environment.yml
conda activate SP_ore_grade_analysis

# Run the full pipeline
conda activate SP_ore_grade_analysis
python scripts/run_pipeline.py
```

All outputs (processed CSVs, tables, figures, regression files) are regenerated from scratch on each run.

## License

The code and figures created by the authors in this repository are licensed under the [Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/) license; see [`LICENSE`](LICENSE).

**Third-party data are not covered by this license** and remain subject to their owners' terms:

- **S&P Global data are proprietary.** This applies to the raw S&P data (mine-level ore-grade and production exports and LME/LBMA commodity prices, downloaded from S&P Global), the processed S&P data (the cleaned dataset generated in this repository, `data/processed/`) and the aggregated S&P data underlying the generated plots (`reports/tables/`, except the scenario projection tables). None of these are shown in this repository and they may not be redistributed. An S&P Global licence is required to replicate the results.
- **USGS** Mineral Commodity Summaries are in the public domain.
- **IEA**, **Naegler et al. (2025)** and **Menacho et al. (2026)** scenario data are subject to the terms of their respective publishers and authors; see the references under *Future demand / extraction scenarios*.
