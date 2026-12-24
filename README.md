# Can Your Invoice Pipeline Beat a 40-Invoice Accounting Audit?

**40 commercial-grade synthetic invoices. 7 countries. 11 accounting traps.**  
An open, reproducible benchmark testing how **ordinary-user prompts**, **prompt-engineered API pipelines**, **autonomous coding agents**, and **[InvoiceImport for Google Sheets™](https://invoice.onesmallif.com/)** perform before bad numbers reach your spreadsheet.

- **[Copy the Free Google Sheets™ Invoice Audit Template](https://docs.google.com/spreadsheets/d/1U7lNbaljre0F-g5C7KugLqrL6_RzCDmfcxApA2Ehxgk/copy)**: opens directly in your Google Drive, or download the offline Excel file in [`templates/`](./templates/README.md).
- **[Browse All 40 Synthetic Test PDFs (`pdfs/`)](./pdfs/)**: US, UK, AU, CA, Germany ZUGFeRD, France Factur-X, and Japan Qualified Invoices.
- **[Inspect Every Committed Baseline (`baselines/v1.2.0/`)](./baselines/v1.2.0/)**: raw JSON predictions, latency, and token metadata for every tier.

Maintained by **OneSmallIf Software LLC**, maker of **[InvoiceImport for Google Sheets™](https://invoice.onesmallif.com/)** | [Full Benchmark Write-up](https://invoice.onesmallif.com/benchmark) | [Google Workspace Marketplace](https://workspace.google.com/marketplace/app/invoiceimport/429652847006) | [YouTube Demos](https://www.youtube.com/@OneSmallIfSoftware)

---

## Headline Results (`v1.2.0`): Same-Corpus 9-Run Comparison

**Why compare two prompt levels alongside a production pipeline?**  
In late 2026, frontier Vision LLMs (`claude-opus-5-5`, `gpt-6.3-astra`) are strong on single clean PDFs: with a structured 52-line accounting audit prompt they extract all **29 / 29** valid bills and catch **8 / 8** visual traps. Yet putting real vendor invoices into **Google Sheets™** every month also requires reading embedded XML and checking prior spreadsheet rows.

Below is the apples-to-apples comparison across all **9 runs executed on the exact same `v1.2.0` 40-PDF corpus** (verified by SHA-256 against `ground_truth/manifest.json`, with zero external code given to the models). All 9 rows are scored under the **unchanged strict evaluator (`evaluator/run_benchmark.py`)**: exact vendor (accepting listed Kanji/Romanized aliases), invoice number, date, currency, header amounts, each line's quantity, unit price, discount amount, and total (in order), and Japan T-Number (rejecting non-Japanese tax IDs placed in the T-Number field):

| Setup & System | Valid Exact (`/29`) | Native False Alarms (`/29`) | Visual Traps Flagged (`/8`) | XML + Sheet Traps (`#22, #38, #39`) | Silent Amount/Trap Errors (`/40`) | Speed & Production Workflow |
|---|---:|---:|---:|---:|---:|---|
| **InvoiceImport for Google Sheets™** *(Dec 20, 2026 run)* | **28 / 29** *(29/29 amounts & scored line fields; `#32` blank T-Number)* | **0** *(1 scorer flag on `#32`)* | **8 / 8** *(exact codes)* | **3 / 3** *(exact codes)* | **0 / 40 (0.00%)** *(1 native T-Number miss on `#32`)* | **78.7s total (1.86s median, 9.33s max)**; 12 line-bearing XMLs skipped AI. Free 15/mo; Beta 60/mo through Jan 15, 2027 (hard UTC cutoff); planned `$19`/`$59` |
| **Structured Audit Prompt (52 lines, API):** `claude-opus-5-5` | **29 / 29** | **0** | **8 / 8** | **0 / 3** | **3 / 40 (7.50%)** | `5.55s` median / `21.36s` 95th pct. (`$1.27`/40; `$3.18`/100); single-document image input only |
| **Structured Audit Prompt (52 lines, API):** `gpt-6.3-astra` | **29 / 29** | **0** | **8 / 8** | **0 / 3** | **3 / 40 (7.50%)** | `6.66s` median / `27.04s` 95th pct. (`$1.96`/40; `$4.91`/100); single-document image input only |
| **Structured Audit Prompt (52 lines, API):** `claude-sonnet-5-5` | 28 / 29 | 1 (`#17`) | **8 / 8** | **0 / 3** | **3 / 40 (7.50%)** | `5.76s` median / `15.78s` 95th pct. (`$0.72`/40; `$1.81`/100); single-document image input only |
| **Structured Audit Prompt (52 lines, API):** `gpt-6.2-sol` | 28 / 29 | 1 (`#11`) | **8 / 8** | **0 / 3** | **3 / 40 (7.50%)** | `6.62s` median / `20.47s` 95th pct. (`$0.49`/40; `$1.22`/100); single-document image input only |
| **Naive Prompt (33 lines, API):** `claude-sonnet-5-5` | 10 / 29 *(21/29 excl. non-JP tax IDs)* | 7 | 7 / 8 *(missed `#34`)* | **0 / 3** | **5 / 40 (12.50%)** *(incl. `#12` AUD 880 vs 800)* | `8.06s` median / `20.81s` 95th pct. (`$0.69`/40; `$1.73`/100); placed non-JP tax IDs in T-Number on 11 bills |
| **Naive Prompt (33 lines, API):** `claude-opus-5-5` | 15 / 29 | 14 (48%)† | **8 / 8** | 1 / 3 | **2 / 40 (5.00%)** | `9.67s` median / `21.71s` 95th pct. (`$1.34`/40; `$3.34`/100); heavy over-flagging on valid bills |
| **Naive Prompt (33 lines, API):** `gpt-6.3-astra` | 11 / 29 | 18 (62%)† | **8 / 8** | 1 / 3 | **2 / 40 (5.00%)** | `7.91s` median / `24.68s` 95th pct. (`$1.86`/40; `$4.66`/100); heavy over-flagging on valid bills |
| **Naive Prompt (33 lines, API):** `gpt-6.2-sol` | 8 / 29 | 21 (72%)† | **8 / 8** | 2 / 3 | **1 / 40 (2.50%)** | `8.26s` median / `28.15s` 95th pct. (`$0.47`/40; `$1.18`/100); flagged `#38` over fake bank code, not duplicate |

> **Prior-revision (`v1.1.0`) coding-agent reference logs (segregated from same-corpus table):** We also archived two autonomous coding-agent runs with Python/Bash access in [`baselines/v1.2.0/`](./baselines/v1.2.0/) (`gemini-4-carbon-high`: `29/29` valid, `11/11` traps in `15m 21s`; `claude-opus-5-5-high`: `28/29` valid, `11/11` traps in `4m 42s`). A pre-publication audit confirmed both agent prediction files were generated on the prior `v1.1.0` PDF corpus before placeholder vendor names were renamed (34 of 40 vendor names differ from the current `v1.2.0` manifest). Rather than mix corpora, we exclude both agent runs from the 9-run `v1.2.0` same-corpus table above until re-run on current PDF hashes.

> **† Transparency note on Naive Prompt false alarms & Trap columns:** Trap columns count any non-`VERIFIED` review flag (InvoiceImport matched all 11 exact expected failure codes). Inspection of the raw JSON logs shows naive `claude-opus-5-5`, `gpt-6.3-astra`, and `gpt-6.2-sol` mostly computed invoice math accurately, but without scope instructions audited synthetic placeholder ABA/IBAN/VAT codes in footers, flagging 48% to 72% of valid bills (real bills may trigger fewer flags). Naive `claude-sonnet-5-5` dropped from `21/29` to `10/29` under the unchanged strict evaluator because it populated non-Japanese tax IDs into `t_number` on 11 bills (`#06, #08, #09, #10, #13, #15, #16, #20, #23, #24, #27`), while its amount/trap silent-error count stayed `5/40`. Commercial SaaS tools (Dext, AutoEntry, Docparser) were not run on this corpus.

### Key Findings from the 9 Same-Corpus Runs

1. **Naive prompts over-flag valid bills or let errors slip through.** Three naive runs flagged **48% to 72%** of valid bills over synthetic footer codes, while naive `claude-sonnet-5-5` silently passed **5 / 40 (12.50%)** amount or trap errors: `#34` (12-digit Japan T-Number), `#22`, `#38`, `#39`, and valid Australian GST-inclusive invoice `#12` (`subtotal` read as `AUD 880.00` instead of `800.00`).
2. **All four structured-prompt runs stopped at 3 / 40 (7.50%).** Two models using the same 52-line structured prompt (`claude-opus-5-5` and `gpt-6.3-astra`) beat InvoiceImport on valid bills (**29 / 29, 0 false alarms**), yet all four single-document runs missed `#22`, `#38`, and `#39` because their inputs excluded embedded XML and prior spreadsheet rows. Detecting those cases requires access to embedded XML and prior rows (we did not test a custom integration combining those inputs with the structured prompt).
3. **InvoiceImport was faster per file while closing all 11 traps.** InvoiceImport's archived Dec 20 run read `29 / 29` amounts, dates, and scored line fields accurately (marked scanned JP `#32` verified with a blank T-Number, flagged by the strict evaluator to **`28 / 29`**), blocked **`11 / 11`** traps with exact failure codes (`0 / 40` silent amount/trap errors), and ran in **`78.7s` total (`1.86s` median)** versus `5.55s` to `9.67s` median across the eight prompted runs. Across the **13** embedded-XML hybrid PDFs, **12** line-bearing EN 16931 XML files skipped AI on the direct XML parser, while `#26` (French `BASIC-WL` header-only XML) fell back to native PDF text extraction so line items were kept.

> **\*Pricing & Cost Methodology**: API token costs (`baselines/v1.2.0/*_meta.json`) are computed at Dec-2026 published standard list prices (per 1M tokens in/out; thinking billed as output): `claude-opus-5-5` (`$4/$20`, cache read `$0.40`), `claude-sonnet-5-5` (`$2/$10`), `gpt-6.3-astra` (`$8/$40`), `gpt-6.2-sol` (`$2/$10`), `gemini-4-carbon` (`$4/$20`, cache read `$0.20`). Prompted API figures cover single-document vision inference only. InvoiceImport reflects public Google Workspace Marketplace plans (Free 15/mo forever; Beta 60/mo up to 60/day through Jan 15, 2027 UTC; planned Starter `$19/mo` and Pro `$59/mo`, pending Stripe approval). Local Japan Modulus-9 T-Number check-digit validation went live in production on Dec 24, 2026 (after the Dec 20 run).

---

## Commercial-Grade Visual Diversity & Controlled Corpus (`v1.2.0`)

![5 Synthetic Accounting Traps Included in This Benchmark](./assets/failure_gallery.png)

> **Transparency Note (`v1.2.0`)**: Every invoice in `pdfs/` is 100% synthetic data generated by [`scripts/generate_corpus.py`](./scripts/generate_corpus.py) using fictional company names, addresses, VAT IDs, bank numbers, and synthetic Japan T-Numbers (zero real PII). In `v1.2.0`, distracting "Synthetic Benchmark / Test Data" footers were removed from the rendered PDF pages and all 40 PDFs + embedded XML streams were verified to contain **0** off-field test disclaimers.

All 40 PDFs render from 5 distinct regional layouts (US, UK/AU/CA, Germany ZUGFeRD, France Factur-X, and Japan QIS), including **13 embedded-CII XML fixtures** (12 line-bearing EN16931 XML files + 1 header-only French `BASIC-WL` file `#26`) and **4 skewed, stamped scanned-image PDFs**:

| US Scanned & Stamped (`08`) | German ZUGFeRD EN16931 (`16`) | French Factur-X EN16931 (`23`) | Japan Qualified Invoice (`30`) |
| :---: | :---: | :---: | :---: |
| <img src="./assets/samples/us_scanned_stamped.png" alt="US Scanned Freight Invoice" width="210"/> | <img src="./assets/samples/de_zugferd_en16931.png" alt="German ZUGFeRD Invoice" width="210"/> | <img src="./assets/samples/fr_facturx_en16931.png" alt="French Factur-X Invoice" width="210"/> | <img src="./assets/samples/jp_qis_dual_rate.png" alt="Japan Qualified Invoice 8%/10%" width="210"/> |

### Dataset Breakdown (40 PDFs = 29 Valid Invoices + 11 Traps)

| Category | Files | Regions & Formats | Failure Modes Tested |
|---|---:|---|---|
| **US Commercial, Multi-Page & Scan** | 8 (`01-08`) | USD (1 to 3 pages, up to 40 lines + 1 scan) | Leading-zero invoice `000412`, 3-decimal qty, line discounts, prepaid deposit vs. grand total, skewed stamped scan |
| **UK / AU / CA Tax Invoices** | 6 (`09-14`) | GBP, AUD, CAD + 1 scan | 20% UK VAT inclusive & exclusive, 10% AU GST inclusive, 13% CA HST, zero-rated exports |
| **German ZUGFeRD 2.x EN16931** | 8 (`15-22`) | EUR (`zugferd-invoice.xml`) | Embedded XML extraction, `BasisQuantity=10`, rebates + prepaid, `1,07 €` comma trap, self-billed `389`, 2 XML-vs-PDF mismatch traps (`21`, `22`) |
| **French Factur-X & Scan** | 6 (`23-28`) | EUR (`factur-x.xml` + 1 scan) | Space-grouped French commas (`2 450,00 €`), header-only `BASIC-WL`, credit note `381` trap (`28`) |
| **Japan Qualified Invoices (QIS)** | 6 (`29-34`) | JPY 0-decimal + 1 scan | 8% reduced + 10% standard dual tax splits, Mod-9 T-Numbers, `0.5 JPY` precision trap (`33`), 12-digit T-Number trap (`34`) |
| **Universal Accounting Traps** | 6 (`35-40`) | USD | `$0.01` line error (`35`), `$0.01` grand-total error (`36`), skipped-line drift (`37`), duplicate (`38`), same-number conflict (`39`), packing list (`40`) |

> **Scope Note**: This benchmark tests e-invoice extraction, arithmetic verification, cross-sheet duplicate checks, and XML-vs-PDF consistency. Extracting a ZUGFeRD or Factur-X PDF into Google Sheets does not replace certified French PDP platforms or German GoBD archival systems, and offline T-Number checks do not replace live Japan NTA registry lookups.

---

## Free Google Sheets™ Invoice Audit Template

Prefer spreadsheets over Python? Start with the template in **[`templates/`](./templates/README.md)**:
- **[Copy the Template in Google Sheets™](https://docs.google.com/spreadsheets/d/1U7lNbaljre0F-g5C7KugLqrL6_RzCDmfcxApA2Ehxgk/copy)**: 4 live formula tabs with red, amber, and green flags.
- **[Offline Excel Download (`templates/invoice-audit-template.xlsx`)](./templates/invoice-audit-template.xlsx)**: works in Microsoft Excel or via Google Sheets import.
- **[`templates/google-sheets-formulas.md`](./templates/google-sheets-formulas.md)**: copy-paste formulas for line math, total checks, duplicates, European commas, and Japan `T+13` regex checks.
- Matches the exact column layout of **[InvoiceImport for Google Sheets™](https://invoice.onesmallif.com/invoice-audit-template)** so you can audit manually today and automate batch PDF imports whenever you are ready.

---

## Reproducible Evaluation & Verification

The strict evaluator in [`evaluator/run_benchmark.py`](./evaluator/run_benchmark.py) is covered by [`tests/test_evaluator.py`](./tests/test_evaluator.py):

```bash
# 0. Install dependencies
pip install -r requirements.txt

# 1. Verify evaluator integrity tests
python3 -m unittest discover -s tests -v

# 2. Run reference self-test against ground_truth/manifest.json
python3 evaluator/run_benchmark.py --self-test

# 3. Verify InvoiceImport full 40-invoice production baseline (28/29 strict exact-match, 29/29 lines & totals, 1 strict flag on #32 T-Number, 11/11 traps exact-code, 0.00% SFGR)
python3 evaluator/run_benchmark.py --predictions baselines/v1.2.0/invoiceimport_full_40_predictions.json

# 4. Verify Track B hybrid embedded XML baseline (12 line-bearing ZUGFeRD/Factur-X PDFs, 0 LLM tokens)
python3 evaluator/run_benchmark.py --predictions baselines/invoiceimport_track_b_xml_predictions.json --subset track-b-xml

# 5. Reproduce Tier 1 (Naive) & Tier 2 (Prompted) ladder on your own Anthropic / OpenAI keys
python3 scripts/run_3tier_ladder.py --provider anthropic --models claude-opus-5-5 claude-sonnet-5-5 --modes naive prompted
```

### Appendix: Track B Embedded XML & Historical `v1.1.0` Raw Extraction Archive

- **Track B (`baselines/invoiceimport_track_b_xml_predictions.json`)**: InvoiceImport verifies **9 / 9** valid line-bearing ZUGFeRD/Factur-X XML invoices and blocks **3 / 3** XML traps (`#21`, `#22`, `#28`) using **0 LLM tokens** and **0 / 12 (0.00%)** SFGR.
- **Historical `v1.1.0` 7-Model Raw Visual Extraction Archive (`baselines/track_a_*`)**: Raw extraction baselines across 7 models (`claude-opus-5-5`, `claude-sonnet-5-5`, `gpt-6.3-astra`, `gpt-6.2-sol`, `gpt-5.5`, `gpt-5.4`, `gemini-3.1-pro-preview`) remain archived in `baselines/` showing earlier-generation failure modes (`gpt-6.2-sol` Unicode `–` en-dash substitution breaking `VLOOKUP`, `gpt-5.5` hallucinating an extra `0` inside a 12-digit Japan T-Number `#34`, and `gpt-5.4` header-discount conflicts).

---

## Contributing & License

- **License**: MIT ([LICENSE](./LICENSE)). Free for commercial and academic benchmarking, CI regression suites, and OCR evaluations.
- **Submit a baseline**: Open a PR adding your tool or model's prediction JSON under `baselines/v1.2.0/` along with the exact `evaluator/run_benchmark.py` or `scripts/run_3tier_ladder.py` output.
