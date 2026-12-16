# Free Google Sheets™ Invoice Audit Template

Catch **$0.01 math drift**, **skipped line items**, **duplicate bills**, and **malformed Japan T-Numbers** in 60 seconds before bad numbers reach your month-end books.

## Copy Directly to Google Sheets™ (No Download or Coding Required)

**[Copy the Template in Google Sheets™](https://docs.google.com/spreadsheets/d/1U7lNbaljre0F-g5C7KugLqrL6_RzCDmfcxApA2Ehxgk/copy)**

Prefer offline Microsoft Excel or manual upload? Download [`invoice-audit-template.xlsx`](./invoice-audit-template.xlsx) and open **File -> Import -> Upload** in Google Sheets.

### What You See Immediately (6 Pre-Loaded Demo Rows)
- `IMP-001` to `IMP-003` pass every formula check and highlight green as Verified.
- `IMP-004` highlights red for review because the subtotal plus tax is `$453.60` while the grand total reads `$453.61`.
- `IMP-005` highlights amber as a duplicate of `IMP-001` invoice `000412`, while `IMP-001` stays green.
- `IMP-006` highlights red for review because its Japan T-Number has 12 digits instead of 13.

## What Is Included
- **Invoices tab**: Header ledger with live subtotal, grand total, duplicate, and Japan T-Number audit formulas.
- **Line Items tab**: Line-item breakdown checking quantity times unit price minus discount and rolling up into the header tab.
- **Exception Dashboard tab**: One-glance count of clean vs. flagged bills before you pay vendors.
- **Cost Calculator tab**: Enter your client count and monthly invoice volume to compare per-client fees against flat monthly pools (Starter `$19/mo` for 200 invoices, Pro `$59/mo` for 1,000 invoices, plus optional `$10/100` top-up packs).
- **[`google-sheets-formulas.md`](./google-sheets-formulas.md)**: Standalone copy-paste formulas including European comma-decimal cleanup.

---

**Want to skip typing invoices by hand?**  
This template matches the column layout of **[InvoiceImport for Google Sheets™](https://invoice.onesmallif.com/?utm_source=github&utm_medium=readme&utm_campaign=p1_benchmark_template&utm_content=template_readme)** by OneSmallIf Software LLC. Upload up to 50 PDFs, scans, or invoice photos in the sidebar. Every bill gets a math check before a single row is saved.
