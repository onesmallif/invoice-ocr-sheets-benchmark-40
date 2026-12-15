# Free Google Sheets™ Invoice Audit Template

Catch **$0.01 math drift**, **skipped line items**, **duplicate bills**, and **malformed Japan T-Numbers** in 60 seconds — before bad numbers reach your month-end books.

## Instant 1-Click Setup (Google Sheets™ — No Download or Coding Required)

👉 **[Click Here to Make Your Own Copy in Google Sheets™](https://docs.google.com/spreadsheets/d/1U7lNbaljre0F-g5C7KugLqrL6_RzCDmfcxApA2Ehxgk/copy)**

*(Prefer offline Microsoft Excel or manual upload? Download [`invoice-audit-template.xlsx`](./invoice-audit-template.xlsx) and use **File → Import → Upload** in Google Sheets.)*

### What You'll See Immediately (6 Pre-Loaded Demo Rows)
- `IMP-001`–`IMP-003` pass every formula check (**`VERIFIED`**).
- `IMP-004` is automatically flagged **`NEEDS_REVIEW`** (`TOTAL_DRIFT` — `$420 + $33.60 = $453.60 ≠ $453.61`).
- `IMP-005` is automatically flagged **`DUPLICATE`** (exact repeat of `IMP-001` invoice `000412`, while `IMP-001` remains `VERIFIED`).
- `IMP-006` is automatically flagged **`NEEDS_REVIEW`** (`BAD_T_NUMBER` — 12 digits instead of 13).

## What's Included
- **`Invoices` tab**: Header ledger with live Subtotal, Grand Total, Duplicate, and Japan T-Number audit formulas.
- **`Invoice_Line_Items` tab**: Line-item breakdown checking `Quantity × Unit_Price - Line_Discount = Line_Total` and rolling up into `Invoices`.
- **`Exception_Dashboard` tab**: One-glance count of clean vs. flagged bills before you pay vendors.
- **`Cost_Calculator` tab**: Plug in your client count and monthly invoice volume to compare per-client fees vs. shared page pools.
- **[`google-sheets-formulas.md`](./google-sheets-formulas.md)**: Standalone copy-paste formulas (including EU comma-decimal cleanup).

---

**Want to skip typing invoices by hand?**  
This template uses the exact column layout of **[InvoiceImport for Google Sheets™](https://invoice.onesmallif.com/?utm_source=github&utm_medium=readme&utm_content=template_readme)** (by OneSmallIf Software LLC) — upload up to 50 PDFs, scans, or ZUGFeRD/Factur-X e-invoices directly in the Google Sheets sidebar with automatic arithmetic verification before writing a single row.
