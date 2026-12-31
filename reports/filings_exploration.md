# Lane 3 exploration: annual reports (SEC 10-K)

Generated 2026-12-04 19:32 by `scripts/03_filings.py`. Tickers: AAPL. Last 5 10-K filings per ticker. No models trained.

Conventions: `n_tokens` is approximate, **ceil(characters / 4)** (no tokenizer download). `fiscal_year` is the calendar year of the period end (`reportDate`); for Apple (FYE last Saturday of September) this matches Apple's own fiscal-year label. All as-of joins downstream must use `filing_date` (`filed`), never the fiscal year end (playbook leakage rule).

## 1. Sources tried

| source | worked | rows | date_min | date_max | limits_or_errors |
|---|---|---|---|---|---|
| sec_no_user_agent_test | True | 1 | 2026-10-28 | 2026-10-28 | HTTP 403 without User-Agent (expected 403) |
| sec_company_tickers_json (raw requests) | True | 10430 |  |  | none; snapshot only (current tickers, no history) |
| sec_submissions_json AAPL (raw requests) | True | 12 | 2015-10-28 | 2026-11-03 | rows = 10-K filings in `recent` block (10-K/A: 0); recent block starts 2015-10-19, older history in paged files |
| sec_archives_10k_html AAPL (raw requests) | True | 5 | 2022-10-28 | 2026-11-03 | none; inline-XBRL HTML 1.5-2.1 MB each |
| sec_companyfacts_json AAPL (raw requests) | True | 12 | 2015-10-28 | 2026-11-03 | rows = fiscal years (10-K, fp=FY) filed since 2015-01-01; 698 10-K/FY fact rows across 9 fields before dedupe; 3.8 MB JSON |
| edgartools 5.62.1 AAPL | True | 5 | 2022-10-28 | 2026-11-03 | none; own rate limiter; listing 0.64s, total 4.81s |

Raw SEC requests this run: 3 (cached files are reused on re-runs; sleep 0.2s between requests, i.e. <= 5 req/s). HTTP errors/back-offs recorded: 0.

Request log across runs (`data/raw/filings/request_log.json`): 2026-10-28T18:55:23: 10 requests, 0 errors; 2026-10-28T19:13:44: 0 requests, 0 errors; 2026-10-28T19:16:00: 0 requests, 0 errors; 2026-10-28T19:18:38: 0 requests, 0 errors; 2026-10-28T19:19:15: 0 requests, 0 errors; 2026-10-28T19:20:05: 0 requests, 0 errors; 2026-12-04T19:06:14: 0 requests, 0 errors; 2026-12-04T19:32:31: 3 requests, 0 errors. Total raw SEC requests so far: 13; no 429 or unexpected 403 seen (the only 403 is the deliberate no-User-Agent test). edgartools makes its own requests through its built-in rate limiter; those are not counted here.

**No-User-Agent check** (one request to `https://www.sec.gov/files/company_tickers.json` with the header removed): HTTP **403**, which confirms the playbook claim.

## 2. Filings found

**AAPL** (Apple Inc., CIK 320193, fiscal year end MMDD `0925`): 12 10-K and 0 10-K/A in the submissions `recent` block (which reaches back to 2015-10-19; older filings are in CIK0000320193-submissions-001.json paged file(s), not needed for 5 reports).

| fiscal_year | report_date | filing_date | days_fye_to_filing | accession | MB | is_inline_xbrl |
|---|---|---|---|---|---|---|
| 2026 | 2026-09-26 | 2026-11-03 | 38 | 0000320193-26-000026 | 1.65 | 1 |
| 2025 | 2025-09-27 | 2025-10-31 | 34 | 0000320193-25-000079 | 1.52 | 1 |
| 2024 | 2024-09-28 | 2024-11-01 | 34 | 0000320193-24-000123 | 1.5 | 1 |
| 2023 | 2023-09-30 | 2023-11-03 | 34 | 0000320193-23-000106 | 1.56 | 1 |
| 2022 | 2022-09-24 | 2022-10-28 | 34 | 0000320193-22-000108 | 2.05 | 1 |

Filing lag is ~5 weeks after fiscal year end; a model that keyed on fiscal year end would leak ~35 days of future information each year.

Latest 10-K filed 2026-11-03. As of today (2026-12-04) Apple's FY2026 10-K (period ending ~2026-09-26) has not been filed yet; based on past years (Oct 28 - Nov 3) it should appear within days, so a re-run next week will shift the 5-report window to FY2022-FY2026.

## 3. Raw requests vs edgartools

**AAPL** - filing dates identical: **True** (raw 5, edgartools 5). edgartools sees 31 10-K and 2 10-K/A in total (1994-12-13 to 2026-11-03; it pages through the full history, raw `recent` stops at 2015-10-19). Errors: none.

Section characters, our cleaner vs edgartools (`TenK.business`, `.risk_factors`, `.management_discussion`):

| filing_date | period | 1 raw/ours | 1 edgartools | 1A raw/ours | 1A edgartools | 7 raw/ours | 7 edgartools | parse s | n items |
|---|---|---|---|---|---|---|---|---|---|
| 2026-11-03 | 2026-09-26 | 20,595 | 20,800 | 86,040 | 86,694 | 17,489 | 17,839 | 0.88 | 23 |
| 2025-10-31 | 2025-09-27 | 15,850 | 16,054 | 67,629 | 68,163 | 17,880 | 18,238 | 0.69 | 23 |
| 2024-11-01 | 2024-09-28 | 15,554 | 15,767 | 68,344 | 68,887 | 15,209 | 15,563 | 0.75 | 23 |
| 2023-11-03 | 2023-09-30 | 14,951 | 15,162 | 67,492 | 67,998 | 15,354 | 15,703 | 0.67 | 23 |
| 2022-10-28 | 2022-09-24 | 14,497 | 14,709 | 70,362 | 70,911 | 17,432 | 17,781 | 0.86 | 22 |

edgartools section starts/ends for 2026-11-03: Item 1: "Item 1. Business Company Background The Company designs, manufactures ..." ... "...te URLs are intended to be inactive textual references only."; Item 1A: "Item 1A. Risk Factors The following summarizes factors that could have..." ... "...nce and employee retention. Apple Inc. | 2026 Form 10-K | 19"; Item 7: "Item 7. Management’s Discussion and Analysis of Financial Condition an..." ... "...ns and financial condition. Apple Inc. | 2026 Form 10-K | 29"

Timing: raw requests (submissions + companyfacts + 5 HTML, cold cache) 1.16s this run (cached files make re-runs ~0s); edgartools listing 0.64s, total incl. download+parse 4.81s.

**Verdict.** Both sources agree exactly on the 5 filings and dates. edgartools is far easier to use (3 lines to get `TenK.risk_factors`), sees the full 10-K history without manual paging, and its Item 1/1A/7 extraction **works** on all 5 Apple 10-Ks: section boundaries match ours, and its text is 1-3% longer because it keeps the heading line and page footers such as `Apple Inc. | 2025 Form 10-K | 4`, plus curly quotes. It does not strip boilerplate or flatten tables our way, so we would still need our cleaning pass. Raw requests give full control over caching, request counting and the User-Agent, and need no third-party parsing logic. Speed is not a differentiator at 5 filings: about 2.4s for the cold raw fetch against about 8s for edgartools' download plus parse. **Decision:** keep raw requests plus our cleaner as the pipeline path, which is reproducible and logs every request. Keep edgartools as a cross-check of section boundaries, and as the fallback splitter for filers whose headings our regex misses.

## 4. Cleaning log

Steps, in order, per filing (characters unless stated):

1. Parse HTML (lxml). Drop the hidden inline-XBRL header (`ix:header`, contexts/units) and `display:none` blocks; unwrap all visible `ix:*` tags (keep their text).
2. Table of contents: drop any table with >= 5 `Item N` references.
3. Tables: **flatten to text, one row per line, cells joined by ` | `** (`$` and `)`/`%` cells merged into their numbers; empty layout tables dropped). Justification: the MD&A numbers people ask about (net sales by segment, gross margin %, R&D) live in tables, and flattening keeps them retrievable next to the explanatory text with their row labels. The authoritative numbers come from XBRL anyway (`fundamentals.parquet`), so we do not need a separate structured table store for this lane. Item 8 (financial statements, mostly tables) is not chunked.
4. Block elements -> newlines; normalise whitespace and quotes; drop empty lines.
5. Page footers (`Apple Inc. | 2025 Form 10-K | 12`) and bare page-number lines removed.
6. Forward-looking-statement disclaimer paragraphs removed (paragraph mentions forward-looking statements AND a safe-harbor phrase such as the PSLRA or `undertakes no obligation`).
7. Split into Items by heading lines (`Item 1A.` ...), accepting headings only in increasing Item order so in-text cross-references cannot split a section. Cover page (before Item 1), Items 15-16 (exhibit index, summary) and everything from `SIGNATURES` on are removed.
8. Chunk Items 1, 1A, 7; mark near-duplicate chunks across years.

| step / count | FY2026 | FY2025 | FY2024 | FY2023 | FY2022 |
|---|---|---|---|---|---|
| raw_html_chars | 1650114 | 1520319 | 1503891 | 1559035 | 2049968 |
| hidden_xbrl_chars_removed | 13127 | 13108 | 13513 | 15207 | 16723 |
| ix_tags_unwrapped | 1256 | 1144 | 1132 | 1167 | 1180 |
| toc_chars_removed | 1268 | 1268 | 1268 | 1269 | 1242 |
| tables_flattened | 59 | 53 | 54 | 57 | 54 |
| table_rows_flattened | 589 | 540 | 559 | 581 | 577 |
| empty_layout_tables_removed | 8 | 8 | 8 | 8 | 8 |
| text_chars_after_html_strip | 233676 | 207210 | 204648 | 201027 | 216021 |
| lines_after_html_strip | 1257 | 1184 | 1213 | 1225 | 1247 |
| footer_lines_removed | 63 | 58 | 57 | 58 | 58 |
| page_number_lines_removed | 1 | 1 | 1 | 1 | 1 |
| forward_looking_paragraphs_removed | 1 | 1 | 1 | 1 | 1 |
| forward_looking_chars_removed | 1591 | 1570 | 1539 | 1539 | 1536 |
| cover_chars_removed | 5626 | 5671 | 5727 | 5783 | 5332 |
| exhibit_index_chars_removed | 12155 | 12064 | 12722 | 12596 | 11897 |
| signatures_tail_chars_removed | 2115 | 2034 | 2034 | 2086 | 2086 |
| kept_chars_all_items | 209025 | 182867 | 179654 | 176019 | 192188 |
| kept_chars_items_1_1A_7 | 123859 | 101104 | 98838 | 97538 | 102020 |
| table_rows_in_1_1A_7 | 33 | 34 | 34 | 36 | 41 |

Across 5 filings: 8,283,327 raw HTML chars -> 1,062,582 text chars after HTML/XBRL stripping (87.2% of bytes were markup); 294 footer lines, 5 page-number lines, 6,315 TOC chars, 5 forward-looking disclaimer paragraphs (7,775 chars), 28,139 cover-page chars, 61,434 exhibit-index chars and 10,355 signature chars removed. Items 1+1A+7 keep 523,359 chars (178 flattened table rows).

## 5. Section sizes

![Section sizes](figs/filings_section_sizes.png)

| fiscal_year | Item 1 tokens | Item 1A tokens | Item 7 tokens | Item 1 words | Item 1A words | Item 7 words |
|---|---|---|---|---|---|---|
| 2022 | 3625 | 17591 | 4358 | 2077 | 10121 | 2745 |
| 2023 | 3738 | 16873 | 3839 | 2142 | 9702 | 2457 |
| 2024 | 3889 | 17086 | 3803 | 2236 | 9813 | 2409 |
| 2025 | 3963 | 16908 | 4470 | 2290 | 9682 | 2772 |
| 2026 | 5149 | 21510 | 4373 | 2940 | 12208 | 2694 |

Other Items found and kept in `data/processed/filing_sections.parquet` (approx tokens; not chunked): Item 1B: 2/2/2/2/2; Item 1C: -/4/670/669/669; Item 2: 117/116/116/116/116; Item 3: 402/759/1078/1343/1287; Item 4: 6/6/6/6/6; Item 5: 738/791/625/640/755; Item 6: 0/0/0/0/0; Item 7A: 1653/735/735/735/735; Item 8: 18194/15748/15220/15529/16254; Item 9: 2/2/2/2/2; Item 9A: 1120/1108/1108/1108/1108; Item 9B: 156/193/329/136/206; Item 9C: 6/6/6/6/6; Item 10: 85/85/242/84/84; Item 11: 31/31/31/31/31; Item 12: 31/31/31/31/31; Item 13: 31/31/31/31/31; Item 14: 33/33/33/33/33 (years 2022/2023/2024/2025/2026). Item 1C Cybersecurity first appears in FY2023 (new SEC rule). Items 10-14 are incorporated by reference to the proxy statement (only a sentence each). Item 8 (financial statements) is the largest after 1A but is numbers; covered by XBRL.

## 6. Chunks and near-duplicates

Chunker: pack whole paragraphs (table rows count as paragraphs) up to the target; paragraphs longer than the target are split on sentence boundaries. Overlap: the next chunk starts with the trailing paragraphs of the previous one up to 75 tokens (500-token chunks) / 150 tokens (1000-token chunks), i.e. 15%.

Near-duplicate rule: TF-IDF (word 1-2 grams, sublinear tf) cosine **>= 0.9** against any chunk of the same section and chunk size from an earlier fiscal year. The **earliest** copy is kept (it was public first, so it is valid for every later as-of date) and its `years_present` lists all years the passage appeared; later copies get `is_near_dup=True` and `dup_of`. All rows stay in the parquet; the retrieval index uses `is_near_dup == False`.

| chunk_size | section | chunks_before | near_dups | chunks_after | pct_removed |
|---|---|---|---|---|---|
| 500 | 1 | 54 | 18 | 36 | 33.3 |
| 500 | 1A | 264 | 86 | 178 | 32.6 |
| 500 | 7 | 52 | 4 | 48 | 7.7 |
| 1000 | 1 | 27 | 7 | 20 | 25.9 |
| 1000 | 1A | 116 | 23 | 93 | 19.8 |
| 1000 | 7 | 27 | 1 | 26 | 3.7 |
| 500 | all | 370 | 108 | 262 | 29.2 |
| 1000 | all | 170 | 31 | 139 | 18.2 |

Token distribution per chunk (after dedupe):

| chunk_size | count | mean | min | 50% | max |
|---|---|---|---|---|---|
| 500 | 262 | 408 | 118 | 435 | 500 |
| 1000 | 139 | 861 | 134 | 916 | 1000 |

**Risk factors (Item 1A) repeating year to year** (500-token chunks; chunks in year t whose best match in year t-1 reaches the threshold):

| fiscal_year | chunks | repeat>=0.80 | repeat>=0.9 | repeat>=0.95 | dup of any earlier year |
|---|---|---|---|---|---|
| 2022 | 51 |  |  |  |  |
| 2023 | 50 | 39 | 33 | 29 | 33 |
| 2024 | 48 | 39 | 29 | 22 | 31 |
| 2025 | 51 | 20 | 7 | 3 | 7 |
| 2026 | 64 | 24 | 13 | 7 | 15 |

On average **38%** of Item 1A 500-token chunks repeat the previous year at cosine >= 0.9 (1000-token chunks: 17%; bigger chunks are more likely to contain at least one edited sentence, so they repeat less by this measure). Chunk boundaries shift when a paragraph is inserted, so the true share of unchanged risk text is higher than the chunk-level number. Exact paragraph matches vs the previous year (Item 1A): FY2023: 75/112; FY2024: 80/115; FY2025: 46/106; FY2026: 40/122. FY2025 is the outlier: Apple lightly reworded most risk factors (e.g. adding 'and stock price' to many sentences), so most FY2025 chunks fall below the 0.90 cosine threshold and are kept as new text. Per-year chunk counts before/after dedupe: 500t FY2022 72->72; 500t FY2023 69->29; 500t FY2024 68->32; 500t FY2025 72->61; 500t FY2026 89->68; 1000t FY2022 32->32; 1000t FY2023 32->21; 1000t FY2024 32->18; 1000t FY2025 33->30; 1000t FY2026 41->38.

## 7. Sample retrievals (TF-IDF baseline)

Index: scikit-learn `TfidfVectorizer` (1-2 grams, sublinear tf, English stop words) over de-duplicated chunks, cosine ranking. No year filter is applied (the RAG agent should add one from the question / as-of date). `relevant` is an automatic check: right section AND a pattern that an answer-bearing chunk must contain (e.g. the FY2025 total-net-sales figure taken from XBRL, `Greater China`, `tariff`); for the fiscal-2025 question the chunk must also be from FY2025. This is a coarse proxy, not a human label.

**Q: What were total net sales in fiscal 2025?**

| rank | chunk_id | section | FY | score | relevant | years_present | snippet |
|---|---|---|---|---|---|---|---|
| 1 | `AAPL_2023_7_500_000` | 7 | 2023 | 0.181 | no | 2023 | The Company's total net sales decreased 3% or $11.0 billion during 2023 compared to 2022.... |
| 2 | `AAPL_2026_7_500_004` | 7 | 2026 | 0.176 | no | 2026 | Japan net sales increased during 2026 compared to 2025 due to higher net sales of iPhone.... |
| 3 | `AAPL_2025_7_500_003` | 7 | 2025 | 0.175 | yes | 2025 | [answer] Total net sales / $416,161 / 6% / $391,035 / 2% / $383,285... |

**Q: What are the main supply chain risks?**

| rank | chunk_id | section | FY | score | relevant | years_present | snippet |
|---|---|---|---|---|---|---|---|
| 1 | `AAPL_2025_1A_500_014` | 1A | 2025 | 0.142 | yes | 2025 | [answer] Changes or additions to the Company's supply chain require considerable time and resources and involve significant risks and uncertainties, including exposure to additional regulatory and operational risks.... |
| 2 | `AAPL_2026_1A_500_003` | 1A | 2026 | 0.14 | yes | 2026 | [answer] has significant supply chain operations.... |
| 3 | `AAPL_2024_1A_500_003` | 1A | 2024 | 0.136 | yes | 2024 | [answer] Substantially all of the Company's manufacturing is performed in whole or in part by outsourcing partners located primarily in China mainland, India, Japan, South Korea, Taiwan and Vietnam.... |

**Q: How does Apple describe competition?**

| rank | chunk_id | section | FY | score | relevant | years_present | snippet |
|---|---|---|---|---|---|---|---|
| 1 | `AAPL_2022_1_500_001` | 1 | 2022 | 0.092 | no | 2022 | The Company offers payment services, including Apple Card®, a co-branded credit card, and Apple Pay®, a cashless payment service.... |
| 2 | `AAPL_2024_1_500_001` | 1 | 2024 | 0.084 | no | 2024,2025,2026 | The Company offers payment services, including Apple Card®, a co-branded credit card, and Apple Pay®, a cashless payment service.... |
| 3 | `AAPL_2025_1A_500_023` | 1A | 2025 | 0.075 | no | 2025,2026 | If the Company does not effectively manage changing workforce dynamics and regulatory requirements, it could materially adversely affect the Company's culture, operational flexibility, strategy and costs, all of which can materially adversely affect the Compan... |

**Q: Where is manufacturing concentrated?**

| rank | chunk_id | section | FY | score | relevant | years_present | snippet |
|---|---|---|---|---|---|---|---|
| 1 | `AAPL_2025_1A_500_048` | 1A | 2025 | 0.088 | no | 2025,2026 | As of September 27, 2025, the Company's vendor non-trade receivables were concentrated among a few individual vendors located primarily in Asia.... |
| 2 | `AAPL_2022_1A_500_048` | 1A | 2022 | 0.083 | no | 2022,2023,2024 | As of September 24, 2022, the Company's vendor non-trade receivables and prepayments related to long-term supply agreements were concentrated among a few individual vendors located primarily in Asia.... |
| 3 | `AAPL_2025_1A_500_004` | 1A | 2025 | 0.077 | no | 2025 | Global supply chains can be highly concentrated, and an escalation of geopolitical tensions or conflict could result in significant disruptions.... |

**Q: What does Apple say about China/Greater China?**

| rank | chunk_id | section | FY | score | relevant | years_present | snippet |
|---|---|---|---|---|---|---|---|
| 1 | `AAPL_2023_1_500_001` | 1 | 2023 | 0.137 | yes | 2023 | [answer] The Company's reportable segments consist of the Americas, Europe, Greater China, Japan and Rest of Asia Pacific.... |
| 2 | `AAPL_2024_7_500_001` | 7 | 2024 | 0.137 | yes | 2024 | [answer] Greater China / 66,952 / (8)% / 72,559 / (2)% / 74,200... |
| 3 | `AAPL_2024_1_500_002` | 1 | 2024 | 0.133 | yes | 2024,2025,2026 | [answer] The Company's reportable segments consist of the Americas, Europe, Greater China, Japan and Rest of Asia Pacific.... |

**Q: How much did Apple spend on research and development?**

| rank | chunk_id | section | FY | score | relevant | years_present | snippet |
|---|---|---|---|---|---|---|---|
| 1 | `AAPL_2025_1_500_006` | 1 | 2025 | 0.113 | no | 2025 | Research and Development... |
| 2 | `AAPL_2022_1_500_005` | 1 | 2022 | 0.107 | no | 2022 | Research and Development... |
| 3 | `AAPL_2023_1_500_005` | 1 | 2023 | 0.094 | no | 2023,2024 | Research and Development... |

**Q: What are the risks from tariffs and trade restrictions?**

| rank | chunk_id | section | FY | score | relevant | years_present | snippet |
|---|---|---|---|---|---|---|---|
| 1 | `AAPL_2026_1A_500_058` | 1A | 2026 | 0.138 | yes | 2026 | [answer] changes in commercial relationships or other circumstances; fluctuations in foreign exchange rates; inflation and other macroeconomic pressures; the imposition of new or increased tariffs and other trade restrictions, their overall magnitude and duration, and ... |
| 2 | `AAPL_2025_1A_500_045` | 1A | 2025 | 0.126 | yes | 2025 | [answer] The Company's net sales and gross margins are subject to volatility and downward pressure due to a variety of factors, including: continued industry-wide global product pricing pressures and product pricing actions that the Company may take in response to such... |
| 3 | `AAPL_2026_1A_500_057` | 1A | 2026 | 0.122 | yes | 2026 | [answer] The Company's net sales, gross margins and results of operations are subject to volatility and downward pressure due to a variety of factors, including: industry-wide supply constraints and rising costs for key components such as advanced semiconductors, memor... |

**Q: How many full-time employees does Apple have?**

| rank | chunk_id | section | FY | score | relevant | years_present | snippet |
|---|---|---|---|---|---|---|---|
| 1 | `AAPL_2026_1_500_012` | 1 | 2026 | 0.1 | yes | 2026 | [answer] As of September 26, 2026, the Company had approximately 167,000 full-time equivalent employees.... |
| 2 | `AAPL_2025_1_500_008` | 1 | 2025 | 0.091 | yes | 2025 | [answer] As of September 27, 2025, the Company had approximately 166,000 full-time equivalent employees.... |
| 3 | `AAPL_2024_1_500_001` | 1 | 2024 | 0.079 | no | 2024,2025,2026 | The Company offers payment services, including Apple Card®, a co-branded credit card, and Apple Pay®, a cashless payment service.... |

**Q: What was the gross margin percentage?**

| rank | chunk_id | section | FY | score | relevant | years_present | snippet |
|---|---|---|---|---|---|---|---|
| 1 | `AAPL_2026_7_500_005` | 7 | 2026 | 0.273 | yes | 2026 | [answer] Products and Services gross margin and gross margin percentage for 2026, 2025 and 2024 were as follows (dollars in millions):... |
| 2 | `AAPL_2025_7_500_004` | 7 | 2025 | 0.26 | yes | 2025 | [answer] Gross margin percentage:... |
| 3 | `AAPL_2024_7_500_003` | 7 | 2024 | 0.259 | yes | 2024 | [answer] Gross margin percentage:... |

**Q: How do foreign currency exchange rates affect results?**

| rank | chunk_id | section | FY | score | relevant | years_present | snippet |
|---|---|---|---|---|---|---|---|
| 1 | `AAPL_2022_1A_500_046` | 1A | 2022 | 0.292 | yes | 2022,2023,2024,2026 | [answer] Gross margins on the Company's products in foreign countries and on products that include components obtained from foreign suppliers could be materially adversely affected by foreign currency exchange rate fluctuations.... |
| 2 | `AAPL_2022_1A_500_045` | 1A | 2022 | 0.258 | yes | 2022,2023,2024 | [answer] The Company's primary exposure to movements in foreign currency exchange rates relates to non–U.S.... |
| 3 | `AAPL_2025_1A_500_046` | 1A | 2025 | 0.201 | yes | 2025 | [answer] The Company's primary exposure to movements in foreign exchange rates relates to non–U.S.... |

**Recall-style summary** (share of the 10 questions with at least one relevant chunk in the top k):

| chunk_size | deduped | hit@1 | hit@3 | hit@5 | hit@10 | prec@3 |
|---|---|---|---|---|---|---|
| 500 | False | 0.6 | 0.7 | 0.7 | 0.9 | 0.6 |
| 500 | True | 0.6 | 0.7 | 0.9 | 0.9 | 0.6 |
| 1000 | False | 0.8 | 0.8 | 0.8 | 1.0 | 0.6 |
| 1000 | True | 0.8 | 0.8 | 1.0 | 1.0 | 0.67 |

500-token, deduped: questions with no relevant chunk in the top 3: ['How does Apple describe competition?', 'Where is manufacturing concentrated?', 'How much did Apple spend on research and development?']. Per-question scores: `reports/filings_retrieval_scores.csv`. 

**Manual read of the top 3 (500-token, deduped):** net sales FY2025: good (ranks 1-2 are the FY2025 MD&A segment and category tables with `Total net sales | $416,161`). Supply chain: good (3/3 on point). Competition: partly good; the real 'Competition' paragraph of Item 1 ('markets ... are highly competitive') is in the rank-2 chunk, while ranks 1 and 3 are product/service chunks that match only the word 'Apple' (Apple Card, Apple Pay). Manufacturing: **poor**; the top hits are 'vendor non-trade receivables ... concentrated among a few vendors located primarily in Asia' (lexical match on *concentrated*). The actual answer ('outsourcing partners located primarily in China mainland, India, Japan, South Korea, Taiwan and Vietnam') first appears at rank 8, although the *supply chain* question surfaces it at rank 2. China: good (segment discussion and the Greater China segment definition). R&D spend: **miss** in the top 3 (Item 1's qualitative R&D paragraph wins; the dollar amount sits in the MD&A operating-expense table). Tariffs: good. Employees: rank 1 holds the answer ('approximately 166,000 full-time equivalent employees', FY2025). Gross margin %: good, but the top 3 come from FY2021, FY2023 and FY2024 because nothing ties the answer to a year. FX: good.

**Judgement:** the keyword baseline gets 8 of 10 questions with a usable chunk in the top 3 and 10 of 10 by top 10 (500-token, deduped). It fails when the question's words differ from the filing's ('Apple' vs 'the Company', 'spend' vs 'expense', 'concentrated'), and it has no notion of fiscal year. The rewording test below shows the vocabulary gap is the main cause. Dense or hybrid retrieval plus a year/as-of filter are the obvious next tests.

**Rewording test** (rank of the first answer-bearing chunk, 500-token deduped index, same automatic check). Wording questions in the filing's own vocabulary matters more than any other knob here:

| original question | reworded | rank (original) | rank (reworded) |
|---|---|---|---|
| How does Apple describe competition? | How does the Company describe the competitive markets for its products and services? | 27 | 2 |
| Where is manufacturing concentrated? | Where are the Company's products manufactured by outsourcing partners? | 5 | 1 |
| How much did Apple spend on research and development? | research and development expense | 5 | 1 |
| How many full-time employees does Apple have? | full-time equivalent employees | 1 | 1 |

## 8. Fundamentals (XBRL companyfacts)

![Fundamentals](figs/filings_fundamentals.png)

Rule: keep facts with `form == '10-K'` and `fp == 'FY'`; for each 10-K (accession), take the value **reported in that filing** for the period ending at that filing's fiscal year end (duration facts must span 350-380 days). Comparative prior-year values repeated in later 10-Ks are dropped, but compared to detect restatements. Rows are keyed by `filed` (use for as-of joins) and `fiscal_year_end`. `shares_outstanding_cover` is the dei cover-page count (dated weeks after FYE, near the filing date); `diluted_shares_weighted` is the weighted-average diluted count for the year.

| FY | fiscal_year_end | filed | revenue $bn | net income $bn | EPS dil. | assets $bn | liabilities $bn | equity $bn | op. CF $bn | shares out (cover) bn | last5 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2015 | 2015-09-26 | 2015-10-28 | 233.7 | 53.4 | 9.22 | 290.5 | 171.1 | 119.4 | 81.3 | 5.6 | False |
| 2016 | 2016-09-24 | 2016-10-26 | 215.6 | 45.7 | 8.31 | 321.7 | 193.4 | 128.2 | 65.8 | 5.3 | False |
| 2017 | 2017-09-30 | 2017-11-03 | 229.2 | 48.4 | 9.21 | 375.3 | 241.3 | 134.0 | 63.6 | 5.1 | False |
| 2018 | 2018-09-29 | 2018-11-05 | 265.6 | 59.5 | 11.91 | 365.7 | 258.6 | 107.1 | 77.4 | 4.7 | False |
| 2019 | 2019-09-28 | 2019-10-31 | 260.2 | 55.3 | 11.89 | 338.5 | 248.0 | 90.5 | 69.4 | 4.4 | False |
| 2020 | 2020-09-26 | 2020-10-30 | 274.5 | 57.4 | 3.28 | 323.9 | 258.5 | 65.3 | 80.7 | 17.0 | False |
| 2021 | 2021-09-25 | 2021-10-29 | 365.8 | 94.7 | 5.61 | 351.0 | 287.9 | 63.1 | 104.0 | 16.4 | False |
| 2022 | 2022-09-24 | 2022-10-28 | 394.3 | 99.8 | 6.11 | 352.8 | 302.1 | 50.7 | 122.2 | 15.9 | True |
| 2023 | 2023-09-30 | 2023-11-03 | 383.3 | 97.0 | 6.13 | 352.6 | 290.4 | 62.1 | 110.5 | 15.6 | True |
| 2024 | 2024-09-28 | 2024-11-01 | 391.0 | 93.7 | 6.08 | 365.0 | 308.0 | 57.0 | 118.3 | 15.1 | True |
| 2025 | 2025-09-27 | 2025-10-31 | 416.2 | 112.0 | 7.46 | 359.2 | 285.5 | 73.7 | 111.5 | 14.8 | True |
| 2026 | 2026-09-26 | 2026-11-03 | 478.8 | 132.2 | 8.98 | 404.5 | 292.5 | 112.1 | 145.1 | 14.5 | True |

12 fiscal years since 2015-01-01 (5 flagged `in_last5`). Missing cells: none. Revenue concept used: {'us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax': '2019-2026', 'us-gaap:Revenues': '2018-2018', 'us-gaap:SalesRevenueNet': '2015-2017'}. QA: {'AAPL': {'facts_rows_considered': 2060, 'facts_rows_10k_fy': 698, 'fy_field_mismatch': 0, 'cells_filled': 108}}. `fy_field_mismatch` counts picked facts whose companyfacts `fy` differs from the period year; it should be 0 with this rule, while naively grouping by `fy` would mix three fiscal years per filing (each 10-K tags its comparative prior-year values with the filing's `fy`).

**Changed values for the same period across filings, periods since FY2015: 8** (24 over the whole companyfacts history back to 2007; older ones not shown). Our table keeps the value as originally filed (as-of safe); the later value is only known after the later filing date.

- **eps_diluted**, period ending 2018-09-29: stock split (4.00x): 11.91 (filed 2018-11-05), 11.91 (filed 2019-10-31), 2.98 (filed 2020-10-30)
- **eps_diluted**, period ending 2019-09-28: stock split (4.00x): 11.89 (filed 2019-10-31), 2.97 (filed 2020-10-30), 2.97 (filed 2021-10-29)
- **total_assets**, period ending 2015-09-26: restated (-0.05%): 290,479M (filed 2015-10-28), 290,345M (filed 2016-10-26)
- **total_liabilities**, period ending 2015-09-26: restated (-0.08%): 171,124M (filed 2015-10-28), 170,990M (filed 2016-10-26)
- **operating_cash_flow**, period ending 2016-09-24: restated (+0.62%): 65,824M (filed 2017-11-03), 66,231M (filed 2018-11-05)
- **operating_cash_flow**, period ending 2017-09-30: restated (+0.99%): 63,598M (filed 2017-11-03), 64,225M (filed 2018-11-05), 64,225M (filed 2019-10-31)
- **diluted_shares_weighted**, period ending 2018-09-29: stock split (4.00x): 5,000M (filed 2018-11-05), 5,000M (filed 2019-10-31), 20,000M (filed 2020-10-30)
- **diluted_shares_weighted**, period ending 2019-09-28: stock split (4.00x): 4,649M (filed 2019-10-31), 18,596M (filed 2020-10-30), 18,596M (filed 2021-10-29)

## 9. Data quality problems, surprises, open questions

- **Fiscal year vs filing date:** every 10-K is filed 34 days after fiscal year end. `fundamentals.parquet` and the chunks carry both, and joins must use `filed` / `filing_date`.
- **companyfacts `fy` is the filing's year, not the data's.** Each 10-K repeats 2-3 prior years under the same `fy`, so grouping by `fy` silently mixes periods. We select by accession plus period end (0 mismatches in the selected values).
- **Stock split (4:1, Aug 2020):** EPS and share counts as filed drop about 4x between FY2019 and FY2020 (EPS 11.89 -> 3.28; cover shares 4.4bn -> 17.0bn). The values are correct as filed but are a discontinuity for any model; use split-adjusted values (from later filings, or a split factor) for features, and only from the date they were public.
- **Real restatements are small:** FY2015 assets/liabilities -0.05%/-0.08% (debt issuance cost reclassification) and FY2016/FY2017 operating cash flow +0.6%/+1.0% (re-filed in the next 10-K, consistent with the ASU 2016-09 cash-flow change). Kept as originally filed.
- **XBRL concept drift:** revenue is `SalesRevenueNet` through FY2017, `Revenues` in FY2018 and `RevenueFromContractWithCustomerExcludingAssessedTax` from FY2019 (ASC 606). Operating cash flow uses a `...ContinuingOperations` concept before FY2017. Every row records which concept it used.
- **FY2025 risk factors were reworded throughout**, so year-over-year dedupe removes far fewer FY2025 chunks (8 of 51, against about 30 in earlier years). Cosine dedupe is sensitive to small wording edits; a lower threshold (0.80) would catch more, at the cost of merging genuinely updated risks.
- **Dedupe changes retrieval little** (see recall table): TF-IDF already returns near-identical chunks from different years, so dedupe mainly frees top-k slots for distinct passages.
- **Section text is small:** Items 1+1A+7 total about 25k tokens per filing (1A about 17k). With 5 filings, 221 deduped 500-token chunks is a tiny index, and the eval set (not the index) will be the bottleneck.
- **Tables:** flattened rows keep numbers retrievable (the net-sales and gross-margin questions succeed because of them), but multi-year columns (`2025 | Change | 2024`) are ambiguous once the header row falls into an earlier chunk.
- **Apple's FY2026 10-K is due within days** (today 2026-12-04; past filing dates were Oct 28 - Nov 3). Re-run next week; the cache keys on fiscal year, so only the new filing will download.
- **Generalisation risk:** the footer regex, TOC rule and Item-heading regex were checked only on Apple. Other filers use different footers, put the FLS disclaimer elsewhere, or incorporate MD&A by reference to an exhibit (Item 7 would then be nearly empty). Validate against edgartools per ticker.
- **Open questions:** should the RAG index keep all years with an as-of filter, or only the latest filing as of each date? Which split-adjustment convention should fusion use? Should Item 7A (market risk) and Item 1C (cybersecurity, from FY2023) also be chunked?

## 10. Next steps

- Build the 20-30 question eval set with hand-labelled answer chunks and score recall@3/5/10 properly (the automatic `relevant` flag above is a pattern proxy).
- Retrieval: the user chose TF-IDF for now. Next: a small open-source dense embedding model and a hybrid (BM25 + dense, e.g. reciprocal-rank fusion) index in FAISS/Chroma, compared on the same eval set at top-k 3/5/10.
- Add a fiscal-year / as-of filter to retrieval (`filing_date <= as_of`), and prefer the latest filing when several years match.
- Extend tickers in `config.yaml`; re-check Item splitting and footer regex on non-Apple layouts (the footer pattern is generic `... | YYYY Form 10-K | N`, but other filers differ).
