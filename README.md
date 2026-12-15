# Can Your Invoice OCR Catch a $0.01 Error?

**40 commercial-grade synthetic invoices. 7 countries. 11 accounting traps.**  
Test whether your invoice-to-Sheets workflow silently accepts wrong totals, dropped line items, duplicate bills, European comma-decimal corruption, or conflicting ZUGFeRD / Factur-X XML before bad numbers hit your books.

- **[Copy the Free Google Sheets™ Invoice Audit Template (1-Click Copy)](https://docs.google.com/spreadsheets/d/1U7lNbaljre0F-g5C7KugLqrL6_RzCDmfcxApA2Ehxgk/copy)** — opens directly in your Google Drive in 1 click (or download offline `.xlsx` in [`templates/`](./templates/README.md))
- **[Browse All 40 Synthetic Test PDFs (`pdfs/`)](./pdfs/)** — US, UK, AU, CA, Germany (ZUGFeRD), France (Factur-X), Japan (Qualified Invoice)
- **[Run the Strict Evaluator (`evaluator/run_benchmark.py`)](#reproducible-evaluation-two-tracks)** — verifies full fields, line items, and exact trap codes (zero silent score inflation)

Maintained by **OneSmallIf Software LLC**, maker of **[InvoiceImport for Google Sheets™](https://invoice.onesmallif.com/?utm_source=github&utm_medium=readme&utm_content=hero_brand)** · [YouTube Demos (`@OneSmallIfSoftware`)](https://www.youtube.com/@OneSmallIfSoftware)

---

## Why Deterministic Math Verification Matters

Visual OCR and Vision LLMs can read clean layouts quickly — yet a single undetected `$0.01` line error, dropped leading zero (`000412` → `412`), European comma coerced into a calendar date (`1.07`), or visual PDF disagreeing with its embedded e-invoice XML breaks month-end reconciliation.

![5 Synthetic Accounting Traps Included in This Benchmark](./assets/failure_gallery.png)

> **Transparency Note**: Every trap shown above is a **synthetic benchmark test case** generated programmatically in [`scripts/generate_corpus.py`](./scripts/generate_corpus.py) using 100% fictional company names, addresses, VAT IDs, ISO 13616 test IBANs, and synthetic Japan T-Numbers.

---

## Commercial-Grade Visual Diversity (Not Wireframe Toys)

All 40 PDFs are rendered from 6 distinct regional commercial invoice templates — including **13 genuine PDF/A-3 hybrid e-invoices** (with `/AF` + `/Names/EmbeddedFiles` UN/CEFACT CII XML streams) and **4 realistic skewed, rubber-stamped scanned-image PDFs**:

| US Scanned & Stamped (`08`) | German ZUGFeRD EN16931 (`16`) | French Factur-X EN16931 (`23`) | Japan Qualified Invoice (`30`) |
| :---: | :---: | :---: | :---: |
| <img src="./assets/samples/us_scanned_stamped.png" alt="US Scanned Freight Invoice" width="210"/> | <img src="./assets/samples/de_zugferd_en16931.png" alt="German ZUGFeRD Invoice" width="210"/> | <img src="./assets/samples/fr_facturx_en16931.png" alt="French Factur-X Invoice" width="210"/> | <img src="./assets/samples/jp_qis_dual_rate.png" alt="Japan Qualified Invoice 8%/10%" width="210"/> |

### Dataset Breakdown (40 PDFs = 29 Valid Invoices + 11 Adversarial Traps)

| Category | Files | Regions / Formats | Specific Failure Modes Tested |
|---|---:|---|---|
| **US Commercial, Multi-Page & Scan** | 8 (`01–08`) | USD (1–3p, up to 40 lines + 1 scan) | Leading-zero invoice # (`000412`), 3-decimal qty, line discounts, prepaid deposit vs. grand total, skewed `RECEIVED`-stamped scan |
| **UK / AU / CA Tax Invoices** | 6 (`09–14`) | GBP, AUD, CAD (+ 1 scan) | 20% UK VAT inclusive & exclusive, 10% AU GST inclusive, 13% CA HST, zero-rated exports |
| **German ZUGFeRD 2.x EN16931** | 8 (`15–22`) | EUR (`zugferd-invoice.xml`) | Embedded CII XML extraction & reconciliation, `BasisQuantity=10`, rebates + prepaid, `1,07 €` comma trap, self-billed `389`, **2 XML-vs-PDF mismatch traps (`21`, `22`)** |
| **French Factur-X & Scan** | 6 (`23–28`) | EUR (`factur-x.xml` + 1 scan) | Space-grouped French comma decimals (`2 450,00 €`), header-only `BASIC-WL`, **credit note `381` trap (`28`)** |
| **Japan Qualified Invoices (QIS)** | 6 (`29–34`) | JPY 0-decimal (+ 1 scan) | 8% reduced + 10% standard dual tax splits (NTA one-rounding-per-rate), Mod-9 T-Numbers, **0.5 JPY precision trap (`33`)**, **12-digit malformed T-Number trap (`34`)** |
| **Universal Accounting Red-Team** | 6 (`35–40`) | USD | `$0.01` line math error (`35`), `$0.01` grand-total error (`36`), skipped-line subtotal drift (`37`), exact duplicate (`38`), same-number amount conflict (`39`), packing list (`40`) |

> **Scope & Compliance Note**: This benchmark tests **e-invoice data extraction, deterministic arithmetic reconciliation, and XML-vs-visual mismatch detection**. Extracting a ZUGFeRD or Factur-X PDF into a spreadsheet does **not** by itself replace statutory e-invoicing transmission platforms (such as certified French PDP platforms or German XRechnung exchange requirements), and offline T-Number format checks do not replace live registry verification against Japan's National Tax Agency (`invoice-kohyo.nta.go.jp`).

---

## Free Google Sheets™ Invoice Audit Template (For Bookkeepers)

Don't write Python? Start with our ready-to-use spreadsheet template in **[`templates/`](./templates/README.md)**:
- **[Make a 1-Click Copy in Google Sheets™](https://docs.google.com/spreadsheets/d/1U7lNbaljre0F-g5C7KugLqrL6_RzCDmfcxApA2Ehxgk/copy)** (4 live formula tabs: `Invoices`, `Invoice_Line_Items`, `Exception_Dashboard`, `Cost_Calculator`)
- **[Offline Excel Download (`templates/invoice-audit-template.xlsx`)](./templates/invoice-audit-template.xlsx)** — for Microsoft Excel or manual import
- **[`templates/google-sheets-formulas.md`](./templates/google-sheets-formulas.md)** — copy-paste formulas for line math, total closure, duplicate detection, EU comma cleanup, and Japan `T+13` regex validation
- Uses the **exact same column layout** as **[InvoiceImport for Google Sheets™](https://invoice.onesmallif.com/?utm_source=github&utm_medium=readme&utm_content=sheets_template)** so you can audit manually today and automate batch PDF imports whenever you're ready.

---

## Reproducible Evaluation (Two Tracks)

Our strict evaluator ([`evaluator/run_benchmark.py`](./evaluator/run_benchmark.py)) enforces zero silent score inflation (verified by [`tests/test_evaluator.py`](./tests/test_evaluator.py)):
1. **No ground-truth fallback**: missing IDs in `--predictions` are scored as `MISSING` and fail.
2. **Full-field Exact Match**: validates `invoice_number` (exact string preserving leading zeros), `vendor_name`, `invoice_date`, `currency`, all 6 header amounts (`subtotal`, `tax`, `shipping`, `other_charges`, `discount`, `grand_total`), `t_number` (read strictly from the prediction, never from `manifest.json`), and every line item's `quantity`, `unit_price`, `line_discount`, and `line_total`.
3. **Exact Trap-Code Matching**: traps only pass exact-reason scoring when the verdict emits the expected failure code (not an unrelated crash).
4. **Two-Track Separation**: reports raw `native_status` pre-gate Silent False-Green Rate alongside deterministic R1–R5 gated results, and separates **Track A (Visual OCR / Raw Extraction, `--no-xml-visual-check`)** from **Track B (Hybrid Embedded CII XML + Visual Reconciliation)**.

### Quick Start (Python 3.11+)

```bash
# 1. Verify evaluator integrity tests (proves empty/corrupted predictions cannot game scores)
python3 -m unittest discover -s tests -v

# 2. Run reference self-test against ground_truth/manifest.json
python3 evaluator/run_benchmark.py --self-test

# 3. Evaluate predictions from any OCR engine, Vision LLM, or parser
python3 evaluator/run_benchmark.py --predictions path/to/predictions.json

# 4. Track A (visual-only evaluation without embedded XML cross-check)
python3 evaluator/run_benchmark.py --predictions path/to/predictions.json --no-xml-visual-check
```

### Verified Reproducible Baselines (Only Published When Actually Run & Reproducible)

We deliberately **do not** publish unverified competitor estimates or mix direct XML parsing into visual-only OCR tables.

#### Reference Self-Test (`evaluator/run_benchmark.py --self-test`)
| Check | Measured Result |
|---|---:|
| Valid Invoices Full Exact-Match (Header + All Line Items) | **29 / 29 (100%)** |
| Adversarial Traps Blocked & Exact Failure-Code Matched | **11 / 11 (100%)** |
| Silent False-Green Rate (SFGR) | **0 / 40 (0.00%)** |

#### Track B — Hybrid Embedded CII XML + R1–R5 Visual Reconciliation (`12` line-bearing ZUGFeRD/Factur-X PDFs)
| System | Valid XML Invoices Verified | XML Traps Blocked (`21`, `22`, `28`) | LLM Tokens Used | Silent False-Green Rate |
|---|---:|---:|---:|---:|
| **InvoiceImport for Google Sheets™ (`embedded_xml` fast-path)** | **9 / 9 (100%)** | **3 / 3 (100%)** | **0** | **0 / 12 (0.00%)** |

*(Track A full 40-PDF visual-only multi-model runs — publishing raw prediction JSON, exact model versions, prompts, latency, and per-100-invoice cost — are tracked for `v1.1.0`.)*

---

## License & Attribution

- **License**: [MIT](./LICENSE) — free for commercial, academic, and internal QA use.
- **Maintainer**: **OneSmallIf Software LLC**, makers of [InvoiceImport for Google Sheets™](https://invoice.onesmallif.com/?utm_source=github&utm_medium=readme&utm_content=footer).
- **Trademarks**: Google Sheets™ is a trademark of Google LLC.
