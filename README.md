# Can Your Invoice OCR Catch a $0.01 Error?

**40 commercial-grade synthetic invoices. 7 countries. 11 accounting traps.**  
Test whether your invoice-to-Sheets pipeline silently saves wrong totals, dropped line items, duplicate bills, European comma-decimal errors, or conflicting ZUGFeRD and Factur-X XML before bad numbers reach your books.

- **[Copy the Free Google Sheets™ Invoice Audit Template](https://docs.google.com/spreadsheets/d/1U7lNbaljre0F-g5C7KugLqrL6_RzCDmfcxApA2Ehxgk/copy)**: opens directly in your Google Drive, or download the offline Excel file in [`templates/`](./templates/README.md).
- **[Browse All 40 Synthetic Test PDFs (`pdfs/`)](./pdfs/)**: US, UK, AU, CA, Germany ZUGFeRD, France Factur-X, and Japan Qualified Invoices.
- **[Run the Strict Evaluator (`evaluator/run_benchmark.py`)](#reproducible-evaluation-two-tracks)**: verifies full fields, line items, and exact trap codes with zero silent score inflation.

Maintained by **OneSmallIf Software LLC**, maker of **[InvoiceImport for Google Sheets™](https://invoice.onesmallif.com/?utm_source=github&utm_medium=readme&utm_content=hero_brand)** | [Google Workspace Marketplace](https://workspace.google.com/marketplace/app/invoiceimport/429652847006) | [YouTube Demos](https://www.youtube.com/@OneSmallIfSoftware)

---

## Why Deterministic Math Verification Matters

Visual OCR and Vision LLMs read clean layouts fast. Yet a single undetected `$0.01` line error, dropped leading zero (`000412` turned into `412`), European comma turned into a date (`1.07`), or visible PDF disagreeing with its embedded XML breaks month-end close.

![5 Synthetic Accounting Traps Included in This Benchmark](./assets/failure_gallery.png)

> **Transparency Note**: Every trap shown above is a synthetic benchmark case built in [`scripts/generate_corpus.py`](./scripts/generate_corpus.py) using fictional company names, addresses, VAT IDs, test IBANs, and synthetic Japan T-Numbers.

---

## Commercial-Grade Visual Diversity

All 40 PDFs render from 6 distinct regional invoice templates. The set includes **13 synthetic embedded-CII test fixtures** (carrying attached ZUGFeRD or Factur-X CII XML streams with EN16931 header tax breakdowns) and **4 skewed, stamped scanned-image PDFs**:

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

> **Scope Note**: This benchmark tests e-invoice data extraction, arithmetic checks, and XML-vs-PDF mismatch detection. Extracting a ZUGFeRD or Factur-X PDF into Google Sheets does not replace certified French PDP platforms or German GoBD archival systems, and offline T-Number checks do not replace live Japan NTA registry lookups.

---

## Free Google Sheets™ Invoice Audit Template

Prefer spreadsheets over Python? Start with the template in **[`templates/`](./templates/README.md)**:
- **[Copy the Template in Google Sheets™](https://docs.google.com/spreadsheets/d/1U7lNbaljre0F-g5C7KugLqrL6_RzCDmfcxApA2Ehxgk/copy)**: 4 live formula tabs with red, amber, and green flags.
- **[Offline Excel Download (`templates/invoice-audit-template.xlsx`)](./templates/invoice-audit-template.xlsx)**: works in Microsoft Excel or via Google Sheets import.
- **[`templates/google-sheets-formulas.md`](./templates/google-sheets-formulas.md)**: copy-paste formulas for line math, total checks, duplicates, European commas, and Japan `T+13` regex checks.
- Matches the exact column layout of **[InvoiceImport for Google Sheets™](https://invoice.onesmallif.com/?utm_source=github&utm_medium=readme&utm_content=sheets_template)** so you can audit manually today and automate batch PDF imports whenever you are ready.

---

## Reproducible Evaluation (Two Tracks)

The evaluator in [`evaluator/run_benchmark.py`](./evaluator/run_benchmark.py) prevents silent score inflation and is covered by [`tests/test_evaluator.py`](./tests/test_evaluator.py):
1. **No ground-truth fallback**: missing IDs in `--predictions` fail explicitly.
2. **Full-field exact match**: checks invoice number with leading zeros, vendor name, date, currency, all 6 header amounts, T-Number read strictly from predictions, and every line item.
3. **Exact trap-code matching**: traps only score as caught when the evaluator emits the expected failure reason.
4. **Two-track separation**: separates **Track A** visual OCR (`--no-xml-visual-check`) from **Track B** hybrid embedded XML plus visual PDF cross-check.

### Quick Start (Python 3.11+)

```bash
# 0. Install pdfplumber (required for visible PDF text cross-checks)
pip install -r requirements.txt

# 1. Verify evaluator integrity tests
python3 -m unittest discover -s tests -v

# 2. Run reference self-test against ground_truth/manifest.json
python3 evaluator/run_benchmark.py --self-test

# 3. Evaluate predictions from any OCR engine, Vision LLM, or parser
python3 evaluator/run_benchmark.py --predictions path/to/predictions.json

# 4. Track A visual-only evaluation without embedded XML cross-check
python3 evaluator/run_benchmark.py --predictions path/to/predictions.json --no-xml-visual-check
```

### Verified Reproducible Baselines

We do not publish unverified competitor estimates or mix direct XML parsing into visual-only OCR tables.

#### Reference Self-Test (`evaluator/run_benchmark.py --self-test`)
| Check | Measured Result |
|---|---:|
| Valid Invoices Full Exact-Match (Header + All Line Items) | **29 / 29 (100%)** |
| Adversarial Traps Blocked & Exact Failure-Code Matched | **11 / 11 (100%)** |
| Silent False-Green Rate (SFGR) | **0 / 40 (0.00%)** |

#### Track B: Hybrid Embedded XML + Visual Cross-Check (12 line-bearing ZUGFeRD/Factur-X PDFs)
| System | Valid XML Invoices Verified | XML Traps Blocked (`21`, `22`, `28`) | LLM Tokens Used | Silent False-Green Rate |
|---|---:|---:|---:|---:|
| **InvoiceImport for Google Sheets™** | **9 / 9 (100%)** | **3 / 3 (100%)** | **0** | **0 / 12 (0.00%)** |

Reproduce directly from the committed raw JSON baseline ([`baselines/invoiceimport_track_b_xml_predictions.json`](./baselines/invoiceimport_track_b_xml_predictions.json), covering all 12 line-bearing EN16931 ZUGFeRD/Factur-X fixtures; header-only `BASIC-WL` `inv_26` omits XML line items by standard and falls back to Track A visual extraction):
```bash
python3 evaluator/run_benchmark.py --predictions baselines/invoiceimport_track_b_xml_predictions.json --subset track-b-xml
```

Track A full 40-PDF visual-only multi-model runs (with raw prediction JSON, exact model versions, prompts, latency, and per-100-invoice cost) are tracked for `v1.1.0`.

---

## License & Attribution

- **License**: [MIT](./LICENSE), free for commercial, academic, and internal QA use.
- **Maintainer**: **OneSmallIf Software LLC**, makers of [InvoiceImport for Google Sheets™](https://invoice.onesmallif.com/?utm_source=github&utm_medium=readme&utm_content=footer).
- **Trademarks**: Google Sheets™ is a trademark of Google LLC.
