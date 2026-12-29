# Validation evidence

| Check | Evidence |
| --- | --- |
| Source and grain | Verified the UCI archive SHA-256, 30,000 unique clients, 25 integer fields, zero nulls, binary target, and 7,500 held-out scores. [Profile](../data/summary/profile.json) |
| Policy edge cases | Tests verify strict cutoff exclusion, approval count and losses at exact bounds, undefined default rate for empty approvals, and rejection of missing or nonfinite values. |
| Desktop refresh and rendering | Loaded the six Power BI Import tables in Desktop 2.161.851.0. Rendered both pages, saved PBIX, and exported both pages to PDF. The image previews come from that export. The interactive detail tables scroll for the remaining rows. The complete values are available as CSV. |
| Desktop interactions | Selecting “2+ months late” changed the Portfolio to 3,130 accounts, 2,177 defaults and 69.6% default. Selecting 15% on the Risk page moved the approval rate from 68.2% to 52.8% and the approved loss proxy from NT$42.40m to NT$30.26m. Clearing the selection restored the default threshold. |
| DAX reconciliation | 17 local Analysis Services DAX results matched the independently built Python outputs, including portfolio, holdout, two thresholds and severe delinquency. [DAX checks](../data/summary/desktop-evidence.json) |
| BigQuery grain and reconciliation | Ran GoogleSQL in BigQuery Sandbox (US). The clean fact preserved 30,000 unique clients and the holdout joined 7,500 unique scores with zero invalid rows. All 9 portfolio segments, 22 risk cells and 90 cutoff cells matched Python. [Warehouse receipt](../data/summary/bigquery-evidence.json) |
| Projection benchmark | On the same 30,000-row source, the full 25-column query scanned 6,000,000 bytes and the four-column query scanned 960,000 bytes, an 84% reduction. Dry-run estimates matched observed scans, both executions bypassed the cache, and both returned 30,000 rows. Each job reported 10,485,760 bytes billed. |
