# Invoice OCR & Accounting Math Benchmark (40 Multi-Country Synthetic PDFs)

An open, MIT-licensed, 100% synthetic benchmark for testing whether invoice OCR tools, Vision LLMs (GPT-4o, Gemini, Claude), and Google Sheets™ add-ons can extract cross-border invoices **without silently writing wrong totals, corrupted European decimals, tampered XMLs, or duplicate bills**.

Maintained by **[InvoiceImport for Google Sheets™ (OneSmallIf Software LLC)](https://invoice.onesmallif.com/)** — every PDF in this repository is programmatically generated from scratch with zero third-party copyrighted files or PII.

---

## Why This Benchmark Exists

Probabilistic OCR and Vision LLMs routinely reach ~95% visual accuracy — and silently fail on the exact 5% that breaks month-end bookkeeping:
- `$0.01` / `0,01€` / `¥1` line-item or grand-total arithmetic drift (`qty × unit_price ≠ line_total`)
- European comma decimals (`1.234,56` or `1.07`) coerced into dates or text inside Google Sheets™
- Leading zeros dropped from invoice numbers (`000412` → `412`)
- Prepaid deposits (`Balance Due`) mistaken for `Grand Total`
- Embedded ZUGFeRD / Factur-X CII XML disagreeing with the visual PDF layer
- Malformed or revoked Japan Qualified Invoice System (`T` + 13 digits) registration numbers
- Credit notes (`TypeCode 381`), packing lists, and duplicate invoice re-uploads passing silently

---

## Dataset Composition (40 Synthetic PDFs)

| Category | Files | Regions / Standards | What It Tests |
|---|---:|---|---|
| **US Commercial & Multi-Page** | 8 (`01–08`) | USD (1–3 pages, up to 40 lines) | Leading-zero invoice numbers (`000412`), 3-decimal fractional qty, line discounts, prepaid deposits |
| **UK / AU / CA VAT & GST** | 6 (`09–14`) | GBP, AUD, CAD | 20% UK VAT inclusive & exclusive, 10% AU GST inclusive, 13% CA HST, zero-rated exports |
| **German ZUGFeRD 2.x EN16931** | 8 (`15–22`) | EUR (embedded `zugferd-invoice.xml`) | Direct CII XML extraction, `BasisQuantity=10`, rebates + prepaid, `1.07` comma-date trap, self-billed `389`, **2 XML-vs-PDF visual tampering traps** |
| **French Factur-X EN16931 & BASIC-WL** | 6 (`23–28`) | EUR (embedded `factur-x.xml`) | Space-grouped French comma decimals (`2 450,00`), header-only `BASIC-WL`, **credit note `381` trap** |
| **Japan Qualified Invoices (QIS)** | 6 (`29–34`) | JPY (0-decimal) | 8% reduced + 10% standard dual tax splits (NTA one-rounding-per-rate), `T+13` check digits, **0.5 JPY precision trap**, **12-digit malformed T-Number trap** |
| **Universal Accounting Red-Team Traps** | 6 (`35–40`) | USD | `$0.01` line math error, `$0.01` grand-total error, dropped-line subtotal mismatch, exact duplicate (`R5`), same-number conflicting-amount (`R5`), packing list |

- **Total**: `40` commercial-grade synthetic PDFs across 6 distinct regional templates (`29` valid invoices expected `VERIFIED`, `11` adversarial traps expected `NEEDS_REVIEW` or `DUPLICATE`, `13` hybrid PDF/A-3 files with real `/Names/EmbeddedFiles` + `/AF` CII XML streams, and `4` skewed & stamped scanned-image PDFs across US/UK/FR/JP).
- **Zero PII / Zero Real Entities**: Every vendor name, street address, VAT ID (`DE000000001`, `FR00000000001`, `GB 000 0000 01`), IBAN (official ISO 13616 test IBANs `DE89 3704 0044 0532 0130 00` / `FR76 3000 6000 0112 3456 7890 189`), and Japan T-Number (`T8000000000001`–`T5000000000004`) is 100% fictional.

---

## Quick Start (Zero External Dependencies — Python 3.11+)

```bash
# 1. Regenerate all 40 PDFs and ground_truth/manifest.json deterministically
python3 scripts/generate_corpus.py

# 2. Run the zero-dependency R1-R5 deterministic accounting verifier self-test
python3 evaluator/run_benchmark.py

# 3. Evaluate predictions from your own OCR / Vision LLM / parser
python3 evaluator/run_benchmark.py --predictions path/to/predictions.json
```

Expected self-test output:
```text
Benchmark: invoice-ocr-sheets-benchmark-40 v1.0.0 (ground_truth_self_test)
  Valid Invoices Exact-Match Verified: 29/29
  Adversarial Traps Blocked:           11/11
  Silent False-Green Rate (SFGR):      0/40 (0.00%)
```

### Prediction File Format (`predictions.json`)

```json
[
  {
    "id": "inv_01",
    "prediction": {
      "document_type": "invoice",
      "tax_mode": "exclusive",
      "vendor_name": "Northwind Logistics LLC",
      "invoice_number": "000412",
      "invoice_date": "2026-08-05",
      "due_date": "2026-09-04",
      "currency": "USD",
      "subtotal": "1040.00",
      "tax": "87.04",
      "shipping": "35.00",
      "other_charges": "0.00",
      "discount": "20.00",
      "grand_total": "1142.04",
      "line_items": [
        {
          "line_number": 1,
          "description": "Warehouse pallet storage",
          "quantity": "12",
          "unit_price": "45.00",
          "line_discount": "0",
          "line_total": "540.00"
        }
      ]
    }
  }
]
```

---

## Measured Baseline (Reproducible, Zero Fabricated Numbers)

We only publish verified numbers run against this exact repository. Pull requests adding reproducible runs for additional OCR engines, LLMs, or Sheets add-ons are welcome.

| System / Pipeline | Embedded CII XML Fast-Path (12 line-bearing PDFs) | Adversarial Traps Blocked | Silent False-Green Rate (SFGR) | Notes |
|---|---:|---:|---:|---|
| **Deterministic R1–R5 Audit Gate (Self-Test)** | N/A | **11/11 (100%)** | **0/40 (0.00%)** | Pure-code `Decimal` gate (`evaluator/audit_gate.py`) |
| **InvoiceImport for Google Sheets™ (OneSmallIf) — CII XML Fast-Path** | **12/12 exact (0 LLM tokens, ~30 ms/PDF)** | **3/3 XML traps (100%)** | **0/12 (0.00%)** | Direct `/AF` & `/Names/EmbeddedFiles` parser + visual PDF cross-check (`21`, `22`, `28` caught) |
| *Community / Third-Party Runs (Parseur, Docparser, Lido, GPT-4o, Gemini, Claude)* | *PRs welcome* | *PRs welcome* | *PRs welcome* | Submit `predictions.json` + command log via PR |

---

## License & Disclosure

- **License**: [MIT](./LICENSE) — free for commercial and academic benchmarking.
- **Disclosure**: Created and maintained by **OneSmallIf Software LLC**, makers of [InvoiceImport for Google Sheets™](https://invoice.onesmallif.com/). Google Sheets™ is a trademark of Google LLC.
