# Can Your Invoice Pipeline Beat a 40-Invoice Accounting Audit?

**40 commercial-grade synthetic invoices. 7 countries. 11 accounting traps.**  
An open, reproducible benchmark testing how **ordinary-user prompts**, **prompt-engineered API pipelines**, **autonomous coding agents**, and **[InvoiceImport for Google Sheets™](https://invoice.onesmallif.com/)** perform before bad numbers reach your spreadsheet.

- **[Copy the Free Google Sheets™ Invoice Audit Template](https://docs.google.com/spreadsheets/d/1U7lNbaljre0F-g5C7KugLqrL6_RzCDmfcxApA2Ehxgk/copy)**: opens directly in your Google Drive, or download the offline Excel file in [`templates/`](./templates/README.md).
- **[Browse All 40 Synthetic Test PDFs (`pdfs/`)](./pdfs/)**: US, UK, AU, CA, Germany ZUGFeRD, France Factur-X, and Japan Qualified Invoices.
- **[Inspect Every Committed Baseline (`baselines/v1.2.0/`)](./baselines/v1.2.0/)**: raw JSON predictions, latency, and token metadata for every tier.

Maintained by **OneSmallIf Software LLC**, maker of **[InvoiceImport for Google Sheets™](https://invoice.onesmallif.com/)** | [Full Benchmark Write-up](https://invoice.onesmallif.com/benchmark) | [Google Workspace Marketplace](https://workspace.google.com/marketplace/app/invoiceimport/429652847006) | [YouTube Demos](https://www.youtube.com/@OneSmallIfSoftware)

---

## Headline Results (`v1.2.0`): 3-Tier Fair Ladder vs. InvoiceImport

**Why a 3-Tier Ladder instead of a rigged single-prompt test?**  
In late 2026, frontier Vision LLMs (`claude-opus-5-5`, `gpt-6.3-astra`, `gemini-4-carbon`) are genuinely strong: with a careful 40-line prompt they catch **8 / 8** single-image visual traps (including `$0.01` math errors and 12-digit Japan T-Numbers), and when given raw PDFs plus a Python/Bash terminal as autonomous agents they even write XML and dedup scripts to catch **11 / 11**.

Yet putting real vendor invoices into **Google Sheets™** every month is an end-to-end engineering workflow, not a one-off prompt. Below is the honest, apples-to-apples comparison on the exact same 40 confound-free PDFs (**no external gate gifted to the LLMs** — every system judges `VERIFIED` vs. `NEEDS_REVIEW` on its own):

| Tier & System | Valid Exact & Verified (29) | False Alarms on Valid (29) | Visual Traps Caught (8) | XML + Cross-Sheet Traps (`#22, #38, #39`) | Silent Bad Rows Entering Sheet (SFGR / 40) | Production Sheets Workflow & Engineering Overhead |
|---|---:|---:|---:|---:|---:|---|
| **InvoiceImport for Google Sheets™** *(Production Pipeline)* | **28 / 29** *(29/29 amounts & lines; `#32` missed scanned JP T-Number)* | **1** *(`#32` strict T-Number check)* | **8 / 8** | **3 / 3** | **0 / 40 (0.00%)** | **Zero-code Google Sheets™ Add-on**: side-by-side PDF review, deterministic XML read (**0 AI calls** on 12 line-bearing XML files), cross-sheet dedup, `=SUM()` & leading-zero protection (Free 15/mo, Beta 60/mo, Starter `$19/mo`, Pro `$59/mo`) |
| **Tier 3 — Zero-Context Agent + Python/Bash:** `gemini-4-carbon-high` | **29 / 29** | **0** | **8 / 8** | **3 / 3** *(wrote XML + dedup scripts)* | **0 / 40 (0.00%)** | Requires local developer terminal & Python sandbox; no Sheets UI, formula safety, or audit log |
| **Tier 3 — Zero-Context Agent + Python/Bash:** `claude-opus-5-5-high` | 28 / 29 | 1 (`#19`) | **8 / 8** | **3 / 3** *(wrote XML + dedup scripts)* | **0 / 40 (0.00%)** | Requires local developer terminal & Python sandbox; unusable for non-dev bookkeepers |
| **Tier 2 — Expert 40-Line Audit Prompt (API):** `claude-opus-5-5` | **29 / 29** | **0** | **8 / 8** | **0 / 3** | **3 / 40 (7.50%)** | Raw API only: misses XML tampering & sheet duplicates; still needs custom XML parser, dedup DB & Sheets UI |
| **Tier 2 — Expert 40-Line Audit Prompt (API):** `gpt-6.3-astra` | **29 / 29** | **0** | **8 / 8** | **0 / 3** | **3 / 40 (7.50%)** | Raw API only: misses XML tampering & sheet duplicates; still needs custom XML parser, dedup DB & Sheets UI |
| **Tier 2 — Expert 40-Line Audit Prompt (API):** `claude-sonnet-5-5` | 28 / 29 | 1 (`#17`) | **8 / 8** | **0 / 3** | **3 / 40 (7.50%)** | Raw API only: misses 3 system traps; still needs custom backend & prompt upkeep |
| **Tier 2 — Expert 40-Line Audit Prompt (API):** `gpt-6.2-sol` | 28 / 29 | 1 (`#11`) | **8 / 8** | **0 / 3** | **3 / 40 (7.50%)** | Raw API only: misses 3 system traps; still needs custom backend & prompt upkeep |
| **Tier 1 — Ordinary User Naive Prompt (API):** `claude-sonnet-5-5` | 21 / 29 | 7 | 7 / 8 *(missed `#34`!)* | **0 / 3** | **5 / 40 (12.50%)** *(incl. `#12` subtotal corruption)* | High false alarms + silent bad rows entering sheet |
| **Tier 1 — Ordinary User Naive Prompt (API):** `claude-opus-5-5` | 15 / 29 | 14 (48%)† | **8 / 8** | 1 / 3 *(missed `#38, #39`)* | **2 / 40 (5.00%)** | Nearly half of valid bills blocked by over-cautious alerts + misses sheet duplicates |
| **Tier 1 — Ordinary User Naive Prompt (API):** `gpt-6.3-astra` | 11 / 29 | 18 (62%)† | **8 / 8** | 1 / 3 *(missed `#38, #39`)* | **2 / 40 (5.00%)** | 62% of valid bills blocked by false alarms + misses sheet duplicates |
| **Tier 1 — Ordinary User Naive Prompt (API):** `gpt-6.2-sol` | 8 / 29 | 21 (72%)† | **8 / 8** | 2 / 3 | **1 / 40 (2.50%)** | 72% of valid bills blocked by false alarms |

> **Raw API token & latency logs:** Full per-run token usage and timing metadata (`$0.47–$3.07` raw API/agent token cost per 40 PDFs; `5.5s` API P50 to `15m 21s` agent runtime) are archived transparently in [`baselines/v1.2.0/`](./baselines/v1.2.0/). Raw API tokens are unbaked ingredients — building and maintaining XML extraction, cross-sheet deduplication, `=SUM()` protection, and side-by-side PDF review for non-dev bookkeepers is what turns raw OCR into an accounting workflow (at `$19/mo` vs `$103–$298/mo` for AutoEntry or ~10 hrs/mo of manual typing).

> **† Transparency note on Tier 1 Naive false alarms:** Inspection of the raw JSON outputs in `baselines/v1.2.0/` shows that `claude-opus-5-5`, `gpt-6.3-astra`, and `gpt-6.2-sol` usually got the arithmetic right, but without an accounting-scope prompt they also audited synthetic remittance footers (flagging placeholder ABA routing numbers, IBAN bank codes, synthetic UK VAT / Australian ABN checksums, and prepaid deposits) as `NEEDS_REVIEW`. Adding the 40-line Tier 2 prompt eliminated those false alarms — yet single-call APIs still missed all 3 embedded-XML and cross-sheet duplicate traps (`7.50%` SFGR).

### What This Proves in 3 Takeaways

1. **Ordinary prompts fail silently or cry wolf (Tier 1).** Without a 40-line accounting prompt, flagship models trigger **24% to 72% false alarms** on valid invoices (flagging prepaid deposits, `RECEIVED` stamps, or self-billed `389` invoices), while mainstream `claude-sonnet-5-5` silently lets a malformed 12-digit Japan T-Number (`#34`) and a VAT-inclusive subtotal mismatch (`#12`) enter the ledger (**12.5% SFGR**).
2. **Even an expert prompt hits a hard 7.5% wall in single-call APIs / Zapier / Make (Tier 2).** `claude-opus-5-5` (`$3.18 / 100`) and `gpt-6.3-astra` (`$4.91 / 100`) ace all 8 visual traps on their own, yet remain structurally blind to embedded ZUGFeRD/Factur-X XML mismatches (`#22`) and cross-sheet duplicates or amount conflicts (`#38`, `#39`) — letting **3 / 40 (7.5%)** bad rows pass silently.
3. **Autonomous coding agents can solve all 11 traps at 3.6× to 11.7× the wait time (Tier 3).** Given 40 blind neutral-filename PDFs (`invoice_01.pdf..invoice_40.pdf`) and Python/Bash tools with zero hints, `claude-opus-5-5-high` (`4m 42s`, `39 / 40`) and `gemini-4-carbon-high` (`15m 21s`, `40 / 40`) wrote their own XML and dedup scripts to catch every trap. **InvoiceImport delivers `28 / 29` strict valid exact-match (`29 / 29` amounts and line items; `1` strict false alarm on scanned JP image `#32` where text-layer T-Number extraction left `t_number: null`) + `11 / 11` traps blocked (`11 / 11` exact failure codes) + `0 / 40 (0.00%)` SFGR in `78.7s` (`1.9s` P50) natively inside Google Sheets™** (no terminal, no API keys, no scripts to maintain). Across the **13** embedded-XML hybrid PDFs, **12** line-bearing EN16931 XML files ran on the `0 LLM token` direct XML fast path, while the 13th file (`#26`, French `BASIC-WL` header-only XML with no embedded line items) intentionally used native PDF text extraction so every line item was captured.

> **\*Pricing & Cost Methodology**: API token costs for Tier 1–2 (`baselines/v1.2.0/*_meta.json`) and Tier 3 agent runs (`baselines/v1.2.0/tier3_agent_*_meta.json`) are computed at Dec-2026 published standard list prices (per 1M tokens in/out; thinking billed as output): `claude-opus-5-5` (`$4/$20`, cache read `$0.40`), `claude-sonnet-5-5` (`$2/$10`), `gpt-6.3-astra` (`$8/$40`), `gpt-6.2-sol` (`$2/$10`), `gemini-4-carbon` (`$4/$20`, cache read `$0.20`). Tier 1–2 figures cover **single-call vision inference only** and exclude PDF rasterization, embedded XML parsing, duplicate state, formula-safe Google Sheets writes, and review UI. InvoiceImport pricing reflects public Google Workspace Marketplace plans.

---

## Commercial-Grade Visual Diversity & Confound-Free Corpus (`v1.2.0`)

![5 Synthetic Accounting Traps Included in This Benchmark](./assets/failure_gallery.png)

> **Transparency & Confound-Free Note (`v1.2.0`)**: Every invoice in `pdfs/` is 100% synthetic data generated by [`scripts/generate_corpus.py`](./scripts/generate_corpus.py) using fictional company names, addresses, VAT IDs, bank numbers, and synthetic Japan T-Numbers (zero real PII). In `v1.2.0`, distracting "Synthetic Benchmark / Test Data" footers were removed from the rendered PDF pages and all 40 PDFs + embedded XML streams were verified to contain **0** off-field test disclaimers so Tier 1 naive prompts and Tier 3 zero-context agents evaluate genuine accounting validity rather than rejecting test footers.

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
