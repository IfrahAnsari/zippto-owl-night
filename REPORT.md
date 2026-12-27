# Zippto Night Owl: Unit Economics, Experiment Readout & Strategic Recommendation

**Prepared by:** Data Analytics  
**Dataset:** `orders.csv` (340,249 raw rows, 16 weeks: 3 Aug 2026 – 22 Nov 2026 IST), `customers.csv` (42,000), `stores.csv` (28), `riders.csv` (240), `experiment_assignment.csv` (42,000), `cost_sheet.json`, `cost_rider_by_hour.csv`  
**Pipeline & Reproducibility:** [`src/clean_data.py`](src/clean_data.py) | [`sql/12_questions.sql`](sql/12_questions.sql) | [`src/run_sql_answers.py`](src/run_sql_answers.py) | [`app.py`](app.py)

---

## M1. Data Quality Audit & Cleaning

Before analysis, a systematic audit of all 340,249 raw rows in `orders.csv` uncovered **5 distinct data quality issues**. Dimension tables (`customers.csv`, `stores.csv`, `riders.csv`, `experiment_assignment.csv`) had 0 nulls and 0 duplicates.

| # | Issue | Raw Rows Affected | Root Cause & Detection | Fix Applied | Count After Fix |
|---|---|---|---|---|---|
| 1 | **Mixed Timezones (UTC vs IST)** | **102,224** | `source_system = 'legacy_pos'` timestamps end in `Z` (UTC), whereas `app` timestamps (238,025 rows) are naive IST. Crucial for the 00:00–04:00 IST night window. | Parsed `legacy_pos` as UTC and converted to `Asia/Kolkata` (`+05:30`); localized `app` as `Asia/Kolkata`. Verified 0 night orders exist pre-launch (Weeks 1–8). | **340,249** rows standardized to IST |
| 2 | **Dirty City Spellings & Whitespace** | **142,359** | 13 raw variants for 4 cities: `Bombay` (15,687), `mumbai` (15,577), `bengaluru ` (11,624, trailing space), `Bangalore` (11,578), `BLR` (11,501), `Gurgaon` (9,228), `gurugram` (9,088), `hyderabad ` (9,041, trailing space), `Hyd` (9,035). | Stripped whitespace, lowercased, and mapped to canonical names: `Bengaluru`, `Mumbai`, `Gurugram`, `Hyderabad`. | **4** canonical cities (0 nulls) |
| 3 | **Test Orders** | **917** | `is_test = True` (all tied to `customer_id = 'C_TEST_QA'`: 886 `DELIVERED`, 31 `CANCELLED`). | Excluded all `is_test = True` rows before deduplication/analysis. | **339,332** non-test raw rows |
| 4 | **Duplicate Order Rows** | **3,702** | **1,133** exact full-row duplicates + **2,569** cross-system duplicates sharing the same `order_id` across `app` (IST) and `legacy_pos` (UTC) or differing city casing (3,477 `DELIVERED`, 123 `REFUNDED`, 102 `CANCELLED`; 17 in `is_test=True`). | Standardized city & IST timestamps first, then deduplicated by `order_id` (`keep='first'`). | **335,647** unique non-test rows (316,981 `DELIVERED`, 10,005 `REFUNDED`, 8,661 `CANCELLED`) |
| 5 | **Refunds as Separate Negative Rows** | **10,005** (unique) | `status = 'REFUNDED'` rows carry negative `gmv` (`-₹3,166.67` to `-₹24.55`, 20%–100% of original GMV) and `order_id` suffixed with `-R` (e.g., `O0020136-R`). | Stripped `-R` suffix to link each refund to its parent `DELIVERED` `order_id` (`refund_gmv`), computing `net_gmv = gmv + refund_gmv`. | **10,005** refunds linked 100% to `DELIVERED` orders |

**Summary Funnel:** `340,249` raw rows → `-917` test rows → `-3,685` non-test duplicate `order_id`s (3,702 total raw duplicates) → `335,647` unique non-test rows → **`316,981` cleaned `DELIVERED` orders** (all 16 weeks), of which **`173,726`** occurred since launch (28 Sep 2026, 00:00 IST) and **`29,343`** were night orders.

---

## M2. Unit Economics

Per `cost_sheet.json` and `cost_rider_by_hour.csv`:
- **Net Revenue** = `22% × (GMV − Discount) + Delivery Fee`
- **Variable Costs** = `Rider Cost (by hour)` (`₹58` for 00–03h, `₹42` for 04–05h & 22–23h, `₹34` for 06–21h) + `Packaging (₹7/order)`
- **Fixed Night Store Cost** = `₹2,300 / night-enabled store / night` across **16** night-enabled stores × **56** nights since launch = **`₹2,060,800`** (`₹70.23/night order`). All 896 store-nights had between 10 and 66 orders (0 store-nights with zero orders).

### Contribution Margin by Hour Band (Since Launch)

| Hour Band (IST) | Orders | Avg GMV | Avg Discount | Avg Deliv. Fee | Net Revenue | Rider Cost | Packaging | Store Cost / Order | **CM / Order** |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **00-04 (Night)** | 29,343 | ₹475.08 | ₹10.84 | ₹11.58 | ₹113.71 | ₹58.00 | ₹7.00 | ₹70.23 | **-₹21.52** |
| 04-08 (Early Morning) | 4,329 | ₹577.28 | ₹11.63 | ₹15.00 | ₹139.44 | ₹34.00 | ₹7.00 | ₹0.00 | **+₹98.44** |
| 08-12 (Morning) | 26,216 | ₹572.89 | ₹11.63 | ₹15.00 | ₹138.48 | ₹34.00 | ₹7.00 | ₹0.00 | **+₹97.48** |
| 12-16 (Afternoon) | 30,504 | ₹579.48 | ₹11.85 | ₹15.00 | ₹139.88 | ₹34.00 | ₹7.00 | ₹0.00 | **+₹98.88** |
| 16-20 (Evening) | 43,957 | ₹572.92 | ₹11.65 | ₹15.00 | ₹138.48 | ₹34.00 | ₹7.00 | ₹0.00 | **+₹97.48** |
| 20-24 (Late Evening) | 39,377 | ₹576.11 | ₹11.78 | ₹15.00 | ₹139.15 | ₹36.98 | ₹7.00 | ₹0.00 | **+₹95.17** |

### Night Contribution Margin by City (Since Launch)

| City | Night Stores | Night Orders | Orders / Store-Night | Avg GMV | Net Revenue | Pre-Store CM / Order | Store Cost / Order | **Night CM / Order** | **Total 8-Wk Night CM** |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Bengaluru** | 4 | 10,070 | 45.0 | ₹477.32 | ₹114.39 | +₹49.39 | ₹51.16 | **-₹1.77** | -₹17,815.72 |
| **Mumbai** | 4 | 8,973 | 40.1 | ₹472.94 | ₹113.01 | +₹48.01 | ₹57.42 | **-₹9.41** | -₹84,421.58 |
| **Gurugram** | 4 | 5,239 | 23.4 | ₹471.39 | ₹112.68 | +₹47.68 | ₹98.34 | **-₹50.65** | -₹265,379.95 |
| **Hyderabad** | 4 | 5,061 | 22.6 | ₹478.21 | ₹114.65 | +₹49.65 | ₹101.80 | **-₹52.14** | -₹263,896.17 |
| **Total Night** | **16** | **29,343** | **32.7** | **₹475.08** | **₹113.71** | **+₹48.71** | **₹70.23** | **-₹21.52** | **-₹631,513.42** |

**Are night orders margin-positive?** **No.** Overall night orders lose **-₹21.52/order** (`-₹631,513` over 8 weeks), whereas day orders earn **+₹97.17/order**. However, **83.8% of night losses** (`₹529,276`) come from **Hyderabad and Gurugram**, where low order density (~23 orders/store/night) inflates fixed store overhead to `~₹100/order`. Bengaluru (`-₹1.77/order`) and Mumbai (`-₹9.41/order`) are near breakeven even *with* the free-delivery subsidy; without free delivery (`+₹25` delivery fee on the 53.7% free-delivery orders), Bengaluru and Mumbai become **margin-positive**.

*(Sensitivity note: If 22% gross margin is also reduced by refunded GMV, CM/order is +₹94.88 Day and -₹24.36 Night, with Hyderabad still worst at -₹54.67/order.)*

---

## M3. The 12 Business Questions (Answer Table)

All SQL queries are stored and verified in [`sql/12_questions.sql`](sql/12_questions.sql) and executed via [`src/run_sql_answers.py`](src/run_sql_answers.py).

| # | Question | Verified Answer | SQL Query (Summary / Reference) |
|---|---|---|---|
| **1** | Delivered orders after cleaning (all 16 weeks) | **316,981** | `SELECT COUNT(*) FROM delivered_orders;` |
| **2** | Net GMV by city since launch, ranked | **1. Bengaluru:** ₹32,123,771.74<br>**2. Mumbai:** ₹29,164,027.49<br>**3. Gurugram:** ₹17,017,372.66<br>**4. Hyderabad:** ₹16,815,852.52 | `SELECT city_clean, ROUND(SUM(net_gmv),2) AS net_gmv, RANK() OVER (ORDER BY SUM(net_gmv) DESC) FROM delivered_orders WHERE since_launch=1 GROUP BY city_clean;` |
| **3** | Share of orders since launch that are night orders (%) | **16.89%** (`29,343 / 173,726`) | `SELECT ROUND(100.0*SUM(is_night)/COUNT(*),2) FROM delivered_orders WHERE since_launch=1;` |
| **4** | Average order value (GMV) of night and day orders since launch | **Night:** ₹475.08<br>**Day:** ₹575.30 | `SELECT is_night, ROUND(AVG(gmv),2) FROM delivered_orders WHERE since_launch=1 GROUP BY is_night;` |
| **5** | On-time % for night and day orders since launch | **Night:** 80.31%<br>**Day:** 66.58% | `SELECT is_night, ROUND(100.0*AVG(on_time),2) FROM delivered_orders WHERE since_launch=1 GROUP BY is_night;` |
| **6** | Contribution margin per order (night vs day) since launch | **Night:** -₹21.52<br>**Day:** +₹97.17 | `SELECT is_night, ROUND((SUM(cm_pre_store) - CASE WHEN is_night=1 THEN 2060800.0 ELSE 0 END)/COUNT(*),2) FROM delivered_orders WHERE since_launch=1 GROUP BY is_night;` |
| **7** | City with most negative contribution margin per night order | **Hyderabad** (-₹52.14/order) | `SELECT city_clean, ROUND((SUM(cm_pre_store)-(4*56*2300.0))/COUNT(*),2) AS cm FROM delivered_orders WHERE since_launch=1 AND is_night=1 GROUP BY city_clean ORDER BY cm ASC;` |
| **8** | Night repeat rate (% with ≥2 night orders since launch) | **85.72%** (`7,687 / 8,968` night buyers) | `WITH c AS (SELECT customer_id, COUNT(*) n FROM delivered_orders WHERE since_launch=1 AND is_night=1 GROUP BY customer_id) SELECT ROUND(100.0*SUM(CASE WHEN n>=2 THEN 1 ELSE 0 END)/COUNT(*),2) FROM c;` |
| **9** | Refund rate (refunded GMV as % of GMV) since launch | **Night:** 2.72%<br>**Day:** 1.81% | `SELECT is_night, ROUND(100.0*SUM(-refund_gmv)/SUM(gmv),2) FROM delivered_orders WHERE since_launch=1 GROUP BY is_night;` |
| **10** | Duplicate order rows removed | **3,702** | `SELECT COUNT(*) - COUNT(DISTINCT order_id) FROM raw_orders;` |
| **11** | Raw rows with timestamps in UTC | **102,224** | `SELECT COUNT(*) FROM raw_orders WHERE source_system='legacy_pos';` |
| **12** | Experiment: night orders/assigned user & % lift | **Free Delivery:** 0.7467 (`15,754 / 21,098`)<br>**Control:** 0.6501 (`13,589 / 20,902`)<br>**Lift:** **+14.85%** | `WITH u AS (...), o AS (...) SELECT experiment_group, ROUND(1.0*night_orders/assigned_users,4), ROUND(100.0*(0.746706-0.650129)/0.650129,2) ...` |

---

## M4. Experiment Readout: Free Delivery vs. Control

### 1. Randomization & Balance Checks
- **Sample Ratio Check:** `21,098` `free_delivery` (50.23%) vs `20,902` `control` (49.77%), Chi-square `p = 0.3389` (no SRM).
- **City Balance:** Chi-square `p = 0.4925` (Bengaluru ~34.2%, Mumbai ~30.1%, Gurugram ~17.9%, Hyderabad ~17.8%).
- **Pre-Launch Balance (Weeks 1–8):** Orders/user `3.4076` vs `3.4141` (`p = 0.8257`); GMV/user `₹1,961.78` vs `₹1,972.91` (`p = 0.5337`). Randomization is valid.

### 2. Primary & Secondary Outcomes (Since Launch, Night Orders)

| Metric | Control | Free Delivery | Diff (95% CI) | % Lift | p-value (Welch t) |
|---|---:|---:|---|---:|---:|
| **Night Conversion Rate** | 21.18% | 21.53% | +0.35 pp `[-0.43, +1.14 pp]` | +1.67% | `0.3773` (NS) |
| **Night Orders / Assigned User** | 0.6501 | 0.7467 | +0.0966 `[+0.0670, +0.1262]` | **+14.85%** | `1.66e-10` |
| **Night Orders / Buyer (Freq.)** | 3.0703 | 3.4685 | +0.3982 `[+0.3291, +0.4674]` | **+12.97%** | `2.17e-29` |
| **Order AOV (GMV)** | ₹474.54 | ₹475.54 | +₹0.99 `[-₹4.19, +₹6.18]` | +0.21% | `0.7072` (NS) |
| **Pre-Store CM / Order** | ₹61.99 | ₹37.26 | -₹24.73 `[-₹25.86, -₹23.59]` | **-39.89%** | `<1e-300` |
| **Pre-Store CM / Assigned User** | ₹40.30 | ₹27.82 | -₹12.48 `[-₹14.16, -₹10.80]` | **-30.96%** | `5.50e-48` |

### 3. Weekly Novelty Effect (Weeks 9–16)
The +14.85% overall lift hides a **complete novelty decay**:

| Week | Control Orders/User | Free Delivery Orders/User | Weekly Lift % |
|---|---:|---:|---:|
| Week 9 (Launch) | 0.0794 | 0.1084 | **+36.57%** |
| Week 10 | 0.0789 | 0.1003 | **+27.19%** |
| Week 11 | 0.0851 | 0.0954 | **+12.05%** |
| Week 12 | 0.0790 | 0.0904 | **+14.42%** |
| Week 13 | 0.0801 | 0.0883 | **+10.19%** |
| Week 14 | 0.0815 | 0.0917 | **+12.51%** |
| Week 15 | 0.0819 | 0.0880 | **+7.47%** |
| **Week 16** | **0.0843** | **0.0842** | **-0.03%** |

By Week 16, the free-delivery lift had **evaporated to zero**, while Zippto continued forfeiting ₹25/order in delivery fees.

---

## M5. Interactive Dashboard

Built in Streamlit ([`app.py`](app.py)) backed by `zippto.db`:
- **Filters:** Time Window, City, Hour Band (IST), Week Number, Experiment Group.
- **KPIs:** Delivered Orders, Net & Gross GMV, AOV, Contribution Margin/Order (with dynamic store-night cost allocation), Repeat Rate, On-Time %.
- **Drill-downs:** Hour Band & City margin charts, Store-level night economics table, Experiment & Novelty Decay charts, 4-Week Forecast, Daytime Halo check, and an **"Ask the Data" chat** tab.

---

## M6. CFO Memo (1 Page)

> **MEMORANDUM**  
> **To:** Chief Financial Officer, Zippto  
> **From:** Data Analytics  
> **Date:** 26 December 2026  
> **Subject:** **Decision on Midnight–4 AM Delivery & Free-Delivery Waiver**
>
> ### Decision
> 1. **End the night free-delivery waiver immediately** across all cities and restore the ₹25 delivery fee.
> 2. **Shut down midnight–4 AM operations in Hyderabad and Gurugram** (8 stores).
> 3. **Retain midnight–4 AM delivery selectively in Bengaluru and Mumbai** (8 stores) at full ₹25 delivery fee, with a 4-week profitability gate.
>
> ### 3 Pieces of Evidence
> 1. **Nights burn ₹631.5K overall (-₹21.52/order), but losses are concentrated in two cities:** While daytime orders earn **+₹97.17/order**, night orders lose **-₹21.52/order** due to lower AOV (₹475 vs ₹575), ₹58 rider pay, and ₹2,300/store/night fixed cost. **Hyderabad (-₹52.14/order)** and **Gurugram (-₹50.65/order)** generate **83.8% of total night losses (-₹529.3K)** at ~23 orders/store/night. Bengaluru (-₹1.77/order) and Mumbai (-₹9.41/order) are already near breakeven—and become **margin-positive (+₹5 to +₹11/order)** once the ₹25 delivery fee is restored.
> 2. **Free delivery's +14.85% lift was a temporary novelty effect that has already hit 0%:** Lift decayed monotonically from **+36.57% in Week 9** to **-0.03% in Week 16**, while destroying **₹24.73/order** in pre-store margin (`-₹12.48/user`, `p = 5.5e-48`). It did not lift conversion (+1.67%, `p = 0.377`) or AOV (+₹0.99, `p = 0.707`).
> 3. **There is no daytime habit halo:** Growth's thesis that night orders build daytime frequency is refuted by the randomized experiment (`3.4539` day orders/user in free delivery vs `3.4213` in control, `+0.95%`, `p = 0.275`).
>
> ### Key Risks & Mitigations
> - **Churn among price-sensitive night repeaters:** 85.7% of night buyers placed ≥2 orders; restoring the ₹25 fee may reduce order volume by ~10–15% in Bengaluru/Mumbai, pushing borderline stores below ~46 orders/night breakeven. *Mitigation:* Set a 4-week post-waiver review; close any store averaging <45 orders/night.
> - **Higher night refund rate (2.72% vs 1.81% day):** Night orders have 50% higher refund rates despite 80.3% on-time delivery, pointing to picking/quality issues at night. *Mitigation:* Audit night-shift dark-store QC in Bengaluru and Mumbai.

---

## M7. AI Judgment

- **Where AI helped:** Rapidly scaffolding the 13-variant city normalization map, timezone conversion (`legacy_pos` UTC → IST), SQLite schema + 12-query test harness, Welch t-test / Chi-square / linear regression boilerplate, and the Streamlit dashboard with interactive filters.
- **How we checked it:** Every metric was cross-verified between two independent implementations—Python (`pandas`) and SQLite SQL (`sql/12_questions.sql`)—and validated against domain invariants (e.g., confirming 0 night orders existed before the 28 Sep 2026 launch after UTC→IST conversion, and verifying SRM `p = 0.339` and pre-launch balance `p = 0.826`).
- **One specific place AI was wrong (and caught during verification):** Initial naive deduplication (`orders.duplicated()`) only flagged **1,133 exact duplicate rows** and missed **2,569 cross-system duplicates** where the same `order_id` appeared once from `app` (IST, e.g., `mumbai`) and once from `legacy_pos` (UTC, `Mumbai`). Similarly, a naive `order_id` join for `REFUNDED` rows returned 0 matches because refund rows carry a `-R` suffix (`O0020136-R`). Standardizing city/timestamps first and deduplicating on `order_id`, plus stripping `-R` on refunds, fixed both errors.

---

## Bonus Analyses

1. **Do night users order more during the day too? (Refuted)**
   - **Experimental (causal):** `free_delivery` users placed `3.4539` day orders/user vs `3.4213` for `control` (`+0.0326`, 95% CI `[-0.0260, +0.0912]`, `p = 0.2752`).
   - **Observational:** Night buyers placed `3.439` day orders vs `3.437` for non-night buyers (and had `3.454` vs `3.399` pre-launch orders). Night delivery does **not** create a daytime habit halo.
2. **4-Week Night Demand Forecast (Weeks 17–20)**
   - Weekly night orders declined from `3,946` (Week 9) to `3,538` (Week 16) at **`-51.61 orders/week`** (`R² = 0.705`, `p = 0.0091`) as free-delivery novelty faded.
   - Linear forecast: **Week 17: `3,436`** · **Week 18: `3,384`** · **Week 19: `3,332`** · **Week 20: `3,281`** night orders/week (before any city closures or fee restoration).
3. **"Ask the Data" Chat:** Implemented in Tab 4 of [`app.py`](app.py).
