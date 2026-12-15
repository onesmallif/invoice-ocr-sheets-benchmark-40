# Free Google Sheets™ Invoice Audit Template

Catch **$0.01 math drift**, **skipped line items**, **duplicate bills**, and **malformed Japan T-Numbers** in 60 seconds — before bad numbers reach your month-end books.

## 3-Step Setup (No Coding Required)

1. **Download [`invoice-audit-template.xlsx`](./invoice-audit-template.xlsx)** (click the file → **Download raw file**).
2. Open [Google Sheets](https://sheets.new), click **File → Import → Upload**, and select `invoice-audit-template.xlsx` (**Replace spreadsheet**).
3. Inspect the **6 pre-loaded example rows** in `Invoices` and `Exception_Dashboard`:
   - `IMP-001`–`IMP-003` pass all checks (`VERIFIED`).
   - `IMP-004` is automatically flagged `NEEDS_REVIEW` (`TOTAL_DRIFT` — `$420 + $33.60 = $453.60 ≠ $453.61`).
   - `IMP-005` is automatically flagged `DUPLICATE` (exact repeat of invoice `000412`).
   - `IMP-006` is automatically flagged `NEEDS_REVIEW` (`BAD_T_NUMBER` — 12 digits instead of 13).

## What's Included
- **`Invoices` tab**: Header ledger with live Subtotal, Grand Total, Duplicate, and Japan T-Number audit formulas.
- **`Invoice_Line_Items` tab**: Line-item breakdown checking `Quantity × Unit_Price - Line_Discount = Line_Total` and rolling up into `Invoices`.
- **`Exception_Dashboard` tab**: One-glance count of clean vs. flagged bills before you pay vendors.
- **`Cost_Calculator` tab**: Plug in your client count and monthly invoice volume to compare per-client fees vs. shared page pools.
- **[`google-sheets-formulas.md`](./google-sheets-formulas.md)**: Standalone copy-paste formulas (including EU comma-decimal cleanup).

---

**Want to skip typing invoices by hand?**  
This template uses the exact column layout of **[InvoiceImport for Google Sheets™](https://invoice.onesmallif.com/?utm_source=github&utm_medium=readme&utm_content=template_readme)** (by OneSmallIf Software LLC) — upload up to 50 PDFs, scans, or ZUGFeRD/Factur-X e-invoices directly in the Google Sheets sidebar with automatic arithmetic verification before writing a single row.
