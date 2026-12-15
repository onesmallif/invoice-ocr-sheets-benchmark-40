"""Six commercial-grade regional HTML/CSS invoice templates for synthetic benchmark generation.

Templates:
  - us_modern:    US SaaS / Tech corporate indigo header + modern cards + ACH test block
  - us_logistics: US / CA / AU freight & wholesale 3-column grid + dense multi-page ledger
  - uk_vat:       UK / AU Tax Invoice with explicit VAT/GST analysis table + test bank block
  - de_zugferd:   Authentic German DIN-5008 RECHNUNG (USt-IdNr., MwSt breakdown, HRB/IBAN footer)
  - fr_facturx:   Authentic French FACTURE / AVOIR (SIREN, TVA, space-grouped decimals, Mentions légales)
  - jp_qis:       Authentic Japanese 適格請求書 / 御請求書 (Hiragino Kanji, 8%/10% breakdown, red SVG 社印)
"""

from __future__ import annotations

import html
from decimal import Decimal
from typing import Any


def _esc(val: object) -> str:
    return html.escape("" if val is None else str(val))


def fmt_num(val: str, style: str = "us") -> str:
    """Format canonical numeric string according to regional visual conventions."""
    s = str(val).strip()
    neg = s.startswith("-")
    raw = s[1:] if neg else s
    sign = "-" if neg else ""

    def _group(digits: str, sep: str) -> str:
        if len(digits) <= 3:
            return digits
        parts: list[str] = []
        w = digits
        while w:
            parts.append(w[-3:])
            w = w[:-3]
        return sep.join(reversed(parts))

    if "." in raw:
        whole, frac = raw.split(".", 1)
        if style == "eu_comma":
            return f"{sign}{_group(whole, '.')},{frac}"
        if style == "fr_space":
            return f"{sign}{_group(whole, ' ')},{frac}"
        return f"{sign}{_group(whole, ',')}.{frac}"
    if raw.isdigit():
        if style == "eu_comma":
            return f"{sign}{_group(raw, '.')}"
        if style == "fr_space":
            return f"{sign}{_group(raw, ' ')}"
        return f"{sign}{_group(raw, ',')}"
    return s


def _ccy_symbol(ccy: str) -> str:
    return {"USD": "$", "EUR": "€", "GBP": "£", "JPY": "¥", "CAD": "CA$", "AUD": "A$"}.get(ccy, f"{ccy} ")


def _brand_svg(initials: str, bg: str) -> str:
    return (
        f'<svg width="42" height="42" viewBox="0 0 42 42" xmlns="http://www.w3.org/2000/svg">'
        f'<rect width="42" height="42" rx="9" fill="{bg}"/>'
        f'<text x="21" y="27" text-anchor="middle" fill="#ffffff" '
        f'font-family="Helvetica,Arial,sans-serif" font-size="16" font-weight="700">{_esc(initials)}</text>'
        f"</svg>"
    )


def _jp_hanko_svg(label_top: str = "架空", label_bot: str = "之印") -> str:
    """Authentic vector Japanese square corporate seal (角印) for synthetic JP invoices."""
    return (
        '<svg class="hanko" width="66" height="66" viewBox="0 0 66 66" xmlns="http://www.w3.org/2000/svg">'
        '<rect x="3" y="3" width="60" height="60" rx="3" fill="none" stroke="#c81e1e" stroke-width="2.6" opacity="0.82"/>'
        '<rect x="7" y="7" width="52" height="52" rx="1" fill="none" stroke="#c81e1e" stroke-width="0.9" opacity="0.72"/>'
        f'<text x="33" y="29" text-anchor="middle" fill="#c81e1e" opacity="0.82" '
        f'font-family="Hiragino Mincho ProN, YuMincho, serif" font-size="17" font-weight="700">{_esc(label_top)}</text>'
        f'<text x="33" y="51" text-anchor="middle" fill="#c81e1e" opacity="0.82" '
        f'font-family="Hiragino Mincho ProN, YuMincho, serif" font-size="17" font-weight="700">{_esc(label_bot)}</text>'
        "</svg>"
    )


_BASE_PRINT_CSS = """
@page { size: A4; margin: 15mm 14mm 16mm 14mm; }
* { box-sizing: border-box; }
body { margin: 0; color: #111827; font-size: 10.2pt; line-height: 1.45; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
table { width: 100%; border-collapse: collapse; }
thead { display: table-header-group; }
tr { break-inside: avoid; }
.num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
.muted { color: #6b7280; }
.mono { font-family: "SFMono-Regular", Menlo, Consolas, monospace; font-size: 9pt; }
.synthetic-foot { margin-top: 18px; padding-top: 8px; border-top: 1px solid #e5e7eb; font-size: 7.8pt; color: #6b7280; display: flex; justify-content: space-between; gap: 12px; }
"""


def _render_us_modern(spec: dict[str, Any]) -> str:
    ccy = spec["currency"]
    sym = _ccy_symbol(ccy)
    style = spec.get("number_style", "us")
    vis_inv = spec.get("visual_invoice_number", spec["invoice_number"])
    vis_grand = spec.get("visual_grand_total", spec["grand_total"])
    accent = spec.get("brand_color", "#1e3a8a")
    initials = "".join(w[0] for w in spec["vendor_name"].split()[:2]).upper()
    banner = spec.get("visual_banner", "INVOICE")
    is_packing = spec["document_type"] == "packing_list"

    rows_html = []
    for it in spec["line_items"]:
        disc_cell = f"{sym}{fmt_num(it['line_discount'], style)}" if Decimal(str(it["line_discount"])) > 0 else "—"
        if is_packing:
            rows_html.append(
                f"<tr><td>{it['line_number']}</td><td class='mono'>{_esc(it['sku'])}</td>"
                f"<td>{_esc(it['description'])}</td><td class='num'>{fmt_num(it['quantity'], style)}</td>"
                f"<td class='num muted'>N/A</td><td class='num muted'>N/A</td></tr>"
            )
        else:
            rows_html.append(
                f"<tr><td>{it['line_number']}</td>"
                f"<td><div style='font-weight:600'>{_esc(it['description'])}</div>"
                f"<div class='mono muted' style='font-size:8pt'>{_esc(it['sku'])}</div></td>"
                f"<td class='num'>{fmt_num(it['quantity'], style)}</td>"
                f"<td class='num'>{sym}{fmt_num(it['unit_price'], style)}</td>"
                f"<td class='num'>{disc_cell}</td>"
                f"<td class='num' style='font-weight:600'>{sym}{fmt_num(it['line_total'], style)}</td></tr>"
            )

    totals_html = ""
    if not is_packing:
        lines_t = [f"<tr><td>Subtotal</td><td class='num'>{sym}{fmt_num(spec['subtotal'], style)}</td></tr>"]
        if Decimal(spec["shipping"]) > 0:
            lines_t.append(f"<tr><td>Shipping &amp; Handling</td><td class='num'>{sym}{fmt_num(spec['shipping'], style)}</td></tr>")
        if Decimal(spec["other_charges"]) > 0:
            lines_t.append(f"<tr><td>Service / Processing Fees</td><td class='num'>{sym}{fmt_num(spec['other_charges'], style)}</td></tr>")
        if Decimal(spec["discount"]) > 0:
            lines_t.append(f"<tr><td>Discount</td><td class='num'>-{sym}{fmt_num(spec['discount'], style)}</td></tr>")
        lines_t.append(f"<tr><td>Sales Tax ({ccy})</td><td class='num'>{sym}{fmt_num(spec['tax'], style)}</td></tr>")
        lines_t.append(
            f"<tr class='grand'><td>Grand Total ({ccy})</td>"
            f"<td class='num'>{sym}{fmt_num(vis_grand, style)}</td></tr>"
        )
        if Decimal(spec.get("prepaid_amount", "0")) > 0:
            due = Decimal(vis_grand) - Decimal(spec["prepaid_amount"])
            lines_t.append(f"<tr><td class='muted'>Less Prepaid Deposit</td><td class='num muted'>-{sym}{fmt_num(spec['prepaid_amount'], style)}</td></tr>")
            lines_t.append(f"<tr class='due'><td>Balance Due</td><td class='num'>{sym}{fmt_num(f'{due:.2f}', style)}</td></tr>")
        totals_html = f"<div class='totals-box'><table>{''.join(lines_t)}</table></div>"

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><style>{_BASE_PRINT_CSS}
body {{ font-family: -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif; }}
.top-bar {{ height: 7px; background: {accent}; border-radius: 3px; margin-bottom: 18px; }}
.hdr {{ display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 18px; }}
.brand-wrap {{ display: flex; gap: 12px; align-items: center; }}
.brand-name {{ font-size: 16pt; font-weight: 700; color: #0f172a; }}
.inv-title {{ font-size: 20pt; font-weight: 800; color: {accent}; letter-spacing: 0.04em; text-align: right; }}
.meta-strip {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 10px 14px; margin-bottom: 18px; }}
.meta-k {{ font-size: 7.8pt; text-transform: uppercase; letter-spacing: 0.05em; color: #64748b; font-weight: 600; }}
.meta-v {{ font-size: 10pt; font-weight: 700; color: #0f172a; margin-top: 2px; }}
.parties {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-bottom: 18px; }}
.party-card {{ border: 1px solid #e5e7eb; border-radius: 8px; padding: 10px 14px; }}
.party-lbl {{ font-size: 7.8pt; font-weight: 700; text-transform: uppercase; color: {accent}; margin-bottom: 4px; }}
table.items th {{ background: {accent}; color: #fff; font-size: 8.6pt; text-transform: uppercase; letter-spacing: 0.03em; padding: 8px 9px; text-align: left; }}
table.items th.num {{ text-align: right; }}
table.items td {{ padding: 8px 9px; border-bottom: 1px solid #e5e7eb; vertical-align: top; }}
table.items tbody tr:nth-child(even) {{ background: #f9fafb; }}
.bottom {{ display: flex; justify-content: space-between; align-items: flex-start; margin-top: 18px; gap: 20px; break-inside: avoid; }}
.pay-box {{ flex: 1; background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 11px 14px; font-size: 8.8pt; }}
.totals-box {{ width: 265px; border: 1px solid #cbd5e1; border-radius: 8px; overflow: hidden; }}
.totals-box td {{ padding: 6px 12px; font-size: 9.4pt; border-bottom: 1px solid #f1f5f9; }}
.totals-box tr.grand td {{ background: {accent}; color: #fff; font-weight: 700; font-size: 10.6pt; padding: 9px 12px; border: 0; }}
.totals-box tr.due td {{ background: #eff6ff; color: #1e3a8a; font-weight: 700; border-top: 1px solid #bfdbfe; }}
</style></head><body>
<div class="top-bar"></div>
<div class="hdr">
  <div class="brand-wrap">{_brand_svg(initials, accent)}<div>
    <div class="brand-name">{_esc(spec['vendor_name'])}</div>
    <div class="muted" style="font-size:8.6pt">100 Example Commerce Blvd, Suite 400 · Anytown, MT 59901, USA<br>billing@example-vendor.test · EIN 00-0000001</div>
  </div></div>
  <div>
    <div class="inv-title">{_esc(banner)}</div>
    <div class="mono muted" style="text-align:right">PO Ref: PO-2026-{spec['id'][-2:]}00</div>
  </div>
</div>
<div class="meta-strip">
  <div><div class="meta-k">Invoice Number</div><div class="meta-v mono">{_esc(vis_inv)}</div></div>
  <div><div class="meta-k">Invoice Date</div><div class="meta-v">{_esc(spec['invoice_date'])}</div></div>
  <div><div class="meta-k">Due Date</div><div class="meta-v">{_esc(spec.get('due_date') or 'Upon Receipt')}</div></div>
  <div><div class="meta-k">Currency</div><div class="meta-v">{ccy} (Net 30)</div></div>
</div>
<div class="parties">
  <div class="party-card"><div class="party-lbl">Bill To</div>
    <div style="font-weight:700">Example Buyer Operations LLC</div>
    <div class="muted" style="font-size:8.8pt">Accounts Payable Dept · 500 Demo Parkway<br>Kalispell, MT 59901, United States</div>
  </div>
  <div class="party-card"><div class="party-lbl">Ship / Service Location</div>
    <div style="font-weight:700">Warehouse Dock B — North Facility</div>
    <div class="muted" style="font-size:8.8pt">502 Demo Parkway · Receiving Ref #BENCH-{spec['id'][-2:]}<br>{_esc(spec.get('extra_visual_note') or 'All figures stated in ' + ccy + '.')}</div>
  </div>
</div>
<table class="items">
  <thead><tr><th style="width:28px">#</th><th>Description &amp; SKU</th><th class="num" style="width:62px">Qty</th><th class="num" style="width:88px">Unit Price</th><th class="num" style="width:72px">Discount</th><th class="num" style="width:96px">Line Total</th></tr></thead>
  <tbody>{''.join(rows_html)}</tbody>
</table>
<div class="bottom">
  <div class="pay-box">
    <div style="font-weight:700;margin-bottom:4px">Remittance &amp; Payment Instructions (Test Data)</div>
    ACH / Wire Bank: Example National Test Bank<br>
    Routing (ABA): <span class="mono">021000021</span> · Account: <span class="mono">0000-0000-1234</span><br>
    Please reference Invoice <span class="mono">{_esc(vis_inv)}</span> on wire memo.
  </div>
  {totals_html}
</div>
<div class="synthetic-foot">
  <span>Synthetic commercial invoice generated for MIT Benchmark (invoice-ocr-sheets-benchmark-40)</span>
  <span>Fictional vendor &amp; test bank details — zero real PII</span>
</div>
</body></html>"""


def _render_uk_vat(spec: dict[str, Any]) -> str:
    ccy = spec["currency"]
    sym = _ccy_symbol(ccy)
    style = spec.get("number_style", "us")
    vis_inv = spec.get("visual_invoice_number", spec["invoice_number"])
    vis_grand = spec.get("visual_grand_total", spec["grand_total"])
    is_au = spec["region"] == "AU"
    is_ca = spec["region"] == "CA"
    tax_lbl = "GST (10%)" if is_au else ("HST (13%)" if is_ca else ("VAT (20%)" if Decimal(spec["tax"]) > 0 else "VAT (0%)"))
    reg_lbl = "ABN 00 000 000 001" if is_au else ("GST/HST Reg: 000000001 RT0001" if is_ca else f"VAT Reg No: {_esc(spec.get('vendor_vat_id') or 'GB 000 0000 01')}")
    addr = (
        "Level 12, 100 Example St, Sydney NSW 2000, Australia"
        if is_au
        else ("200 Demo Bay St, Toronto, ON M5J 2J1, Canada" if is_ca else "42 Example Lane, London EC2N 1AA, United Kingdom")
    )
    tax_badge = "PRICES INCLUDE TAX" if spec["tax_mode"] == "inclusive" else "PRICES EXCLUDE TAX"
    accent = "#0f3d2e" if is_au else ("#7f1d1d" if is_ca else "#1e293b")

    rows_html = []
    for it in spec["line_items"]:
        rows_html.append(
            f"<tr><td class='mono'>{_esc(it['sku'])}</td><td>{_esc(it['description'])}</td>"
            f"<td class='num'>{fmt_num(it['quantity'], style)}</td>"
            f"<td class='num'>{sym}{fmt_num(it['unit_price'], style)}</td>"
            f"<td class='num'>{sym}{fmt_num(it['line_total'], style)}</td></tr>"
        )

    ship_row = (
        f"<tr><td>Carriage / Shipping</td><td class='num'>{sym}{fmt_num(spec['shipping'], style)}</td></tr>"
        if Decimal(spec["shipping"]) > 0
        else ""
    )

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><style>{_BASE_PRINT_CSS}
body {{ font-family: Georgia, "Helvetica Neue", Arial, sans-serif; }}
.hdr {{ display: flex; justify-content: space-between; border-bottom: 3px solid {accent}; padding-bottom: 12px; margin-bottom: 16px; }}
.title {{ font-size: 21pt; font-weight: 700; color: {accent}; letter-spacing: 0.03em; }}
.pill {{ display: inline-block; padding: 3px 8px; border-radius: 4px; background: #fef3c7; color: #92400e; font-family: Helvetica, sans-serif; font-size: 7.8pt; font-weight: 700; margin-top: 6px; }}
.grid2 {{ display: grid; grid-template-columns: 1.2fr 1fr; gap: 16px; margin-bottom: 16px; font-family: Helvetica, Arial, sans-serif; font-size: 9.2pt; }}
.box {{ border: 1px solid #d1d5db; padding: 10px 12px; border-radius: 4px; }}
table.items {{ font-family: Helvetica, Arial, sans-serif; }}
table.items th {{ background: #f3f4f6; border-top: 2px solid {accent}; border-bottom: 1px solid #9ca3af; padding: 8px; font-size: 8.6pt; text-align: left; }}
table.items th.num {{ text-align: right; }}
table.items td {{ padding: 8px; border-bottom: 1px solid #e5e7eb; }}
.summary-row {{ display: grid; grid-template-columns: 1.15fr 0.85fr; gap: 18px; margin-top: 18px; font-family: Helvetica, Arial, sans-serif; break-inside: avoid; }}
.vat-tbl th, .vat-tbl td {{ border: 1px solid #d1d5db; padding: 5px 8px; font-size: 8.5pt; }}
.vat-tbl th {{ background: #f9fafb; }}
.tot-tbl td {{ padding: 6px 10px; font-size: 9.5pt; border-bottom: 1px solid #e5e7eb; }}
.tot-tbl tr.gt td {{ background: {accent}; color: #fff; font-weight: 700; font-size: 10.8pt; }}
</style></head><body>
<div class="hdr">
  <div>
    <div style="font-size:15pt;font-weight:700">{_esc(spec['vendor_name'])}</div>
    <div class="muted" style="font-family:Helvetica,sans-serif;font-size:8.6pt;margin-top:3px">{addr}<br>{reg_lbl}</div>
  </div>
  <div style="text-align:right">
    <div class="title">TAX INVOICE</div>
    <div class="pill">{tax_badge}</div>
  </div>
</div>
<div class="grid2">
  <div class="box">
    <div style="font-weight:700;margin-bottom:4px;color:{accent}">INVOICE TO</div>
    <strong>Example Client Trading Ltd</strong><br>
    18 Demo Square, Business Park<br>
    London EC1A 1BB · Ref: AP-{spec['id'].upper()}
  </div>
  <div class="box">
    <table>
      <tr><td class="muted">Invoice No.</td><td class="num mono" style="font-weight:700">{_esc(vis_inv)}</td></tr>
      <tr><td class="muted">Tax Point / Date</td><td class="num">{_esc(spec['invoice_date'])}</td></tr>
      <tr><td class="muted">Payment Due</td><td class="num">{_esc(spec.get('due_date') or 'Net 30')}</td></tr>
      <tr><td class="muted">Currency</td><td class="num"><strong>{ccy}</strong></td></tr>
    </table>
  </div>
</div>
<table class="items">
  <thead><tr><th style="width:92px">Item Code</th><th>Description</th><th class="num" style="width:60px">Qty</th><th class="num" style="width:90px">Unit Price</th><th class="num" style="width:98px">Amount ({ccy})</th></tr></thead>
  <tbody>{''.join(rows_html)}</tbody>
</table>
<div class="summary-row">
  <div>
    <div style="font-weight:700;font-size:8.8pt;margin-bottom:6px">Tax Analysis Summary</div>
    <table class="vat-tbl">
      <thead><tr><th>Tax Code</th><th class="num">Net Base</th><th class="num">Tax Amount</th><th class="num">Gross</th></tr></thead>
      <tbody><tr><td>{tax_lbl}</td><td class="num">{sym}{fmt_num(spec['subtotal'], style)}</td><td class="num">{sym}{fmt_num(spec['tax'], style)}</td><td class="num">{sym}{fmt_num(vis_grand, style)}</td></tr></tbody>
    </table>
    <div class="muted" style="font-size:8.2pt;margin-top:8px">
      BACS / EFT Test Bank: Example Clearing Bank · Sort Code <span class="mono">00-00-00</span> · Account <span class="mono">00000001</span><br>
      {_esc(spec.get('extra_visual_note') or 'Please quote invoice number with remittance.')}
    </div>
  </div>
  <div>
    <table class="tot-tbl">
      <tr><td>Net Subtotal</td><td class="num">{sym}{fmt_num(spec['subtotal'], style)}</td></tr>
      {ship_row}
      <tr><td>{tax_lbl}</td><td class="num">{sym}{fmt_num(spec['tax'], style)}</td></tr>
      <tr class="gt"><td>Total Payable ({ccy})</td><td class="num">{sym}{fmt_num(vis_grand, style)}</td></tr>
    </table>
  </div>
</div>
<div class="synthetic-foot">
  <span>Synthetic Tax Invoice — MIT Benchmark (invoice-ocr-sheets-benchmark-40)</span>
  <span>Fictional company &amp; test banking identifiers only</span>
</div>
</body></html>"""


def _render_de_zugferd(spec: dict[str, Any]) -> str:
    style = "eu_comma"
    vis_inv = spec.get("visual_invoice_number", spec["invoice_number"])
    vis_grand = spec.get("visual_grand_total", spec["grand_total"])
    is_self_billed = spec.get("cii_type_code") == "389"
    doc_title = "GUTSCHRIFT (Selbst ausgestellte Rechnung)" if is_self_billed else "RECHNUNG"
    vat_rate = spec.get("xml_vat_rate", "19.00").rstrip("0").rstrip(".")

    rows_html = []
    for it in spec["line_items"]:
        disc_s = f"{fmt_num(it['line_discount'], style)} €" if Decimal(str(it["line_discount"])) > 0 else "—"
        rows_html.append(
            f"<tr><td>{it['line_number']}</td><td class='mono' style='white-space:nowrap'>{_esc(it['sku'])}</td>"
            f"<td>{_esc(it['description'])}</td><td class='num'>{fmt_num(it['quantity'], style)}</td>"
            f"<td class='num'>{fmt_num(it['unit_price'], style)} €</td>"
            f"<td class='num'>{disc_s}</td>"
            f"<td class='num' style='font-weight:600'>{fmt_num(it['line_total'], style)} €</td></tr>"
        )

    extra_rows = []
    if Decimal(spec["shipping"]) > 0:
        extra_rows.append(f"<tr><td>Versandkosten (Netto)</td><td class='num'>{fmt_num(spec['shipping'], style)} €</td></tr>")
    if Decimal(spec["discount"]) > 0:
        extra_rows.append(f"<tr><td>Sondernachlass / Rabatt</td><td class='num'>-{fmt_num(spec['discount'], style)} €</td></tr>")
    prepaid_rows = ""
    if Decimal(spec.get("prepaid_amount", "0")) > 0:
        due = Decimal(vis_grand) - Decimal(spec["prepaid_amount"])
        prepaid_rows = (
            f"<tr><td class='muted'>Abzgl. erhaltene Anzahlung</td><td class='num muted'>-{fmt_num(spec['prepaid_amount'], style)} €</td></tr>"
            f"<tr class='zahl'><td>Zahlbetrag (Offener Betrag)</td><td class='num'>{fmt_num(f'{due:.2f}', style)} €</td></tr>"
        )

    return f"""<!doctype html>
<html lang="de"><head><meta charset="utf-8"><style>{_BASE_PRINT_CSS}
body {{ font-family: "Helvetica Neue", Helvetica, Arial, sans-serif; color: #1f2937; }}
.din-top {{ display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 20px; }}
.ret-line {{ font-size: 7.4pt; color: #6b7280; border-bottom: 1px solid #cbd5e1; padding-bottom: 2px; margin-bottom: 8px; width: 280px; }}
.sender-box {{ text-align: right; font-size: 8.6pt; }}
.sender-name {{ font-size: 13.5pt; font-weight: 700; color: #0f172a; margin-bottom: 3px; }}
.zf-badge {{ display: inline-block; margin-top: 6px; padding: 2px 7px; border-radius: 3px; background: #ecfdf5; border: 1px solid #a7f3d0; color: #065f46; font-size: 7.5pt; font-weight: 700; }}
.doc-head {{ display: flex; justify-content: space-between; align-items: flex-end; border-bottom: 2px solid #0f172a; padding-bottom: 8px; margin-bottom: 14px; }}
.doc-title {{ font-size: 17pt; font-weight: 800; color: #0f172a; }}
.meta-grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; background: #f8fafc; border: 1px solid #e2e8f0; padding: 8px 12px; margin-bottom: 14px; font-size: 8.8pt; }}
table.items th {{ background: #1e293b; color: #fff; font-size: 8.4pt; padding: 7px 8px; text-align: left; }}
table.items th.num {{ text-align: right; }}
table.items td {{ padding: 7px 8px; border-bottom: 1px solid #e5e7eb; font-size: 9.2pt; }}
.sum-wrap {{ display: flex; justify-content: space-between; align-items: flex-start; margin-top: 16px; gap: 18px; break-inside: avoid; }}
.notes-de {{ flex: 1; font-size: 8.6pt; color: #374151; }}
.tot-de {{ width: 290px; border-top: 2px solid #0f172a; }}
.tot-de td {{ padding: 5px 8px; font-size: 9.3pt; border-bottom: 1px solid #e5e7eb; }}
.tot-de tr.brutto td {{ background: #0f172a; color: #fff; font-weight: 700; font-size: 10.5pt; padding: 8px; }}
.tot-de tr.zahl td {{ background: #f1f5f9; font-weight: 700; color: #0f172a; }}
.de-footer {{ margin-top: 24px; padding-top: 8px; border-top: 1px solid #cbd5e1; display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; font-size: 7.4pt; color: #64748b; break-inside: avoid; }}
</style></head><body>
<div class="din-top">
  <div>
    <div class="ret-line">{_esc(spec['vendor_name'])} · Musterstraße 10 · 80000 Musterstadt</div>
    <div style="font-size:9.8pt">
      <strong>Beispiel Einkauf GmbH</strong><br>
      Kreditorenbuchhaltung<br>
      Testweg 42<br>
      10115 Musterberlin · Deutschland
    </div>
  </div>
  <div class="sender-box">
    <div class="sender-name">{_esc(spec['vendor_name'])}</div>
    Musterstraße 10 · 80000 Musterstadt<br>
    Tel. +49 30 0000000 · rechnung@beispiel-lieferant.test<br>
    USt-IdNr.: <span class="mono">{_esc(spec.get('vendor_vat_id') or 'DE000000001')}</span><br>
    <div class="zf-badge">ZUGFeRD 2.x · EN 16931 Hybrid PDF/A-3</div>
  </div>
</div>
<div class="doc-head">
  <div class="doc-title">{doc_title}</div>
  <div class="mono" style="font-size:9.5pt">Rechnungs-Nr.: <strong>{_esc(vis_inv)}</strong></div>
</div>
<div class="meta-grid">
  <div><span class="muted">Rechnungsdatum</span><br><strong>{_esc(spec['invoice_date'])}</strong></div>
  <div><span class="muted">Leistungsdatum</span><br><strong>{_esc(spec['invoice_date'])}</strong></div>
  <div><span class="muted">Fälligkeitsdatum</span><br><strong>{_esc(spec.get('due_date') or spec['invoice_date'])}</strong></div>
  <div><span class="muted">Währung</span><br><strong>EUR (Euro)</strong></div>
</div>
<table class="items">
  <thead><tr><th style="width:30px">Pos.</th><th style="width:94px">Art.-Nr.</th><th>Bezeichnung</th><th class="num" style="width:54px">Menge</th><th class="num" style="width:84px">Einzelpreis</th><th class="num" style="width:66px">Rabatt</th><th class="num" style="width:92px">Gesamt</th></tr></thead>
  <tbody>{''.join(rows_html)}</tbody>
</table>
<div class="sum-wrap">
  <div class="notes-de">
    <strong>Zahlungsbedingungen:</strong> Zahlbar innerhalb von 30 Tagen netto bis {_esc(spec.get('due_date') or '')} ohne Abzug.<br>
    {'Steuerfreie innergemeinschaftliche Lieferung gem. § 4 Nr. 1b UStG.' if Decimal(spec['tax']) == 0 else f'Enthaltene Umsatzsteuer ({vat_rate} %): {fmt_num(spec["tax"], style)} €.'}<br>
    <span class="muted">Hinweis: Maßgeblich im Sinne von EN 16931 ist die eingebettete ZUGFeRD-XML-Datei.</span>
  </div>
  <table class="tot-de">
    <tr><td>Positionssumme (Netto)</td><td class="num">{fmt_num(spec['subtotal'], style)} €</td></tr>
    {''.join(extra_rows)}
    <tr><td>Umsatzsteuer ({vat_rate} %)</td><td class="num">{fmt_num(spec['tax'], style)} €</td></tr>
    <tr class="brutto"><td>Bruttobetrag (Rechnungssumme)</td><td class="num">{fmt_num(vis_grand, style)} €</td></tr>
    {prepaid_rows}
  </table>
</div>
<div class="de-footer">
  <div><strong>{_esc(spec['vendor_name'])}</strong><br>Musterstraße 10, 80000 Musterstadt<br>Geschäftsführer: Max Mustermann</div>
  <div><strong>Handelsregister (Fiktiv)</strong><br>Amtsgericht Musterstadt · HRB 00001<br>USt-IdNr.: {_esc(spec.get('vendor_vat_id') or 'DE000000001')}</div>
  <div><strong>Test-Bankverbindung (ISO 13616)</strong><br>IBAN: DE89 3704 0044 0532 0130 00<br>BIC: COBADEFFXXX · Synthetisches Beispiel</div>
</div>
</body></html>"""


def _render_fr_facturx(spec: dict[str, Any]) -> str:
    style = "fr_space"
    vis_inv = spec.get("visual_invoice_number", spec["invoice_number"])
    vis_grand = spec.get("visual_grand_total", spec["grand_total"])
    is_credit = spec["document_type"] == "credit_note"
    accent = "#991b1b" if is_credit else "#0f4c5c"
    title = "AVOIR (Note de crédit)" if is_credit else "FACTURE"
    vat_rate = spec.get("xml_vat_rate", "20.00").rstrip("0").rstrip(".")
    prof = spec.get("embedded_xml_profile", "")
    fx_tag = (
        ("Factur-X · BASIC-WL" if "basicwl" in prof.lower() else "Factur-X · EN 16931")
        if spec.get("embedded_xml_name")
        else "Facture PDF Standard"
    )

    rows_html = []
    for it in spec["line_items"]:
        remise = f"{fmt_num(it['line_discount'], style)} €" if Decimal(str(it["line_discount"])) > 0 else "—"
        rows_html.append(
            f"<tr><td class='mono' style='white-space:nowrap'>{_esc(it['sku'])}</td><td>{_esc(it['description'])}</td>"
            f"<td class='num'>{fmt_num(it['quantity'], style)}</td>"
            f"<td class='num'>{fmt_num(it['unit_price'], style)} €</td>"
            f"<td class='num'>{remise}</td>"
            f"<td class='num' style='font-weight:600'>{fmt_num(it['line_total'], style)} €</td></tr>"
        )

    extra_rows = []
    if Decimal(spec["shipping"]) > 0:
        extra_rows.append(f"<tr><td>Frais de port HT</td><td class='num'>{fmt_num(spec['shipping'], style)} €</td></tr>")
    if Decimal(spec["discount"]) > 0:
        extra_rows.append(f"<tr><td>Remise commerciale HT</td><td class='num'>-{fmt_num(spec['discount'], style)} €</td></tr>")

    return f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><style>{_BASE_PRINT_CSS}
body {{ font-family: "Helvetica Neue", Helvetica, Arial, sans-serif; color: #1e293b; }}
.band {{ background: {accent}; color: #fff; padding: 16px 20px; border-radius: 6px; display: flex; justify-content: space-between; align-items: center; margin-bottom: 18px; }}
.band-title {{ font-size: 19pt; font-weight: 800; letter-spacing: 0.05em; }}
.fx-pill {{ background: rgba(255,255,255,0.16); padding: 3px 9px; border-radius: 999px; font-size: 7.8pt; font-weight: 600; margin-top: 4px; display: inline-block; }}
.cols {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-bottom: 16px; }}
.card {{ border: 1px solid #cbd5e1; border-radius: 6px; padding: 10px 14px; font-size: 9pt; }}
table.items th {{ background: #f1f5f9; color: {accent}; border-top: 2px solid {accent}; border-bottom: 1px solid #94a3b8; padding: 8px; font-size: 8.4pt; text-align: left; }}
table.items th.num {{ text-align: right; }}
table.items td {{ padding: 8px; border-bottom: 1px solid #e2e8f0; font-size: 9.2pt; }}
.bot {{ display: flex; justify-content: space-between; margin-top: 18px; gap: 18px; break-inside: avoid; }}
.legal {{ flex: 1; font-size: 8.1pt; color: #475569; background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 6px; padding: 10px 12px; }}
.tot {{ width: 275px; border: 1px solid #cbd5e1; border-radius: 6px; overflow: hidden; }}
.tot td {{ padding: 6px 11px; font-size: 9.3pt; border-bottom: 1px solid #f1f5f9; }}
.tot tr.ttc td {{ background: {accent}; color: #fff; font-weight: 700; font-size: 10.6pt; padding: 9px 11px; }}
</style></head><body>
<div class="band">
  <div>
    <div style="font-size:14pt;font-weight:700">{_esc(spec['vendor_name'])}</div>
    <div style="font-size:8.4pt;opacity:0.9">24 Rue de l'Exemple · 69000 Lyon-Test, France · SIREN 000 000 001</div>
  </div>
  <div style="text-align:right">
    <div class="band-title">{title}</div>
    <div class="fx-pill">{fx_tag}</div>
  </div>
</div>
<div class="cols">
  <div class="card">
    <div style="font-size:7.8pt;font-weight:700;color:{accent};margin-bottom:4px">CLIENT / FACTURÉ À</div>
    <strong>Société Acheteur Démo SAS</strong><br>
    Service Comptabilité Fournisseurs<br>
    15 Avenue des Exemples · 75000 Paris-Test, France
  </div>
  <div class="card">
    <table>
      <tr><td class="muted">N° de document</td><td class="num mono" style="font-weight:700">{_esc(vis_inv)}</td></tr>
      <tr><td class="muted">Date d'émission</td><td class="num">{_esc(spec['invoice_date'])}</td></tr>
      <tr><td class="muted">Date d'échéance</td><td class="num">{_esc(spec.get('due_date') or spec['invoice_date'])}</td></tr>
      <tr><td class="muted">N° TVA vendeur</td><td class="num mono">{_esc(spec.get('vendor_vat_id') or 'FR00000000001')}</td></tr>
    </table>
  </div>
</div>
<table class="items">
  <thead><tr><th style="width:96px">Réf.</th><th>Désignation</th><th class="num" style="width:52px">Qté</th><th class="num" style="width:84px">P.U. HT</th><th class="num" style="width:68px">Remise</th><th class="num" style="width:94px">Total HT</th></tr></thead>
  <tbody>{''.join(rows_html)}</tbody>
</table>
<div class="bot">
  <div class="legal">
    <strong>Mentions légales &amp; Règlement (Données fictives de test)</strong><br>
    Virement SEPA — IBAN Test : <span class="mono">FR76 3000 6000 0112 3456 7890 189</span><br>
    {'Exonération de TVA — Livraison intracommunautaire (Art. 262 ter I du CGI).' if Decimal(spec['tax']) == 0 else f'TVA applicable : {vat_rate} %.'}<br>
    Pénalités de retard : 3× taux légal · Indemnité forfaitaire de recouvrement : 40 €.
  </div>
  <table class="tot">
    <tr><td>Total HT</td><td class="num">{fmt_num(spec['subtotal'], style)} €</td></tr>
    {''.join(extra_rows)}
    <tr><td>TVA ({vat_rate} %)</td><td class="num">{fmt_num(spec['tax'], style)} €</td></tr>
    <tr class="ttc"><td>Net à payer TTC (EUR)</td><td class="num">{fmt_num(vis_grand, style)} €</td></tr>
  </table>
</div>
<div class="synthetic-foot">
  <span>Facture synthétique — Jeu de test MIT (invoice-ocr-sheets-benchmark-40)</span>
  <span>Société et coordonnées bancaires fictives uniquement</span>
</div>
</body></html>"""


def _render_jp_qis(spec: dict[str, Any]) -> str:
    vis_inv = spec.get("visual_invoice_number", spec["invoice_number"])
    vis_grand = spec.get("visual_grand_total", spec["grand_total"])
    t_num = spec.get("t_number") or "T8000000000001"
    jp_vendor = spec.get("jp_vendor_name") or spec["vendor_name"]
    b8 = spec.get("jp_tax_8_base", "0")
    t8 = spec.get("jp_tax_8_amount", "0")
    b10 = spec.get("jp_tax_10_base", spec["subtotal"])
    t10 = spec.get("jp_tax_10_amount", spec["tax"])

    rows_html = []
    for it in spec["line_items"]:
        is_8 = "8%" in it["description"] or "軽減" in it["description"]
        rate_str = "8% ※" if is_8 else "10%"
        rows_html.append(
            f"<tr><td style='text-align:center'>{it['line_number']}</td>"
            f"<td>{_esc(it['description'])}</td>"
            f"<td class='num'>{fmt_num(it['quantity'], 'us')}</td>"
            f"<td class='num'>¥{fmt_num(it['unit_price'], 'us')}</td>"
            f"<td style='text-align:center'>{rate_str}</td>"
            f"<td class='num' style='font-weight:600'>¥{fmt_num(it['line_total'], 'us')}</td></tr>"
        )

    return f"""<!doctype html>
<html lang="ja"><head><meta charset="utf-8"><style>{_BASE_PRINT_CSS}
body {{ font-family: "Hiragino Kaku Gothic ProN", "Hiragino Sans", "Yu Gothic", sans-serif; color: #111827; font-size: 9.8pt; }}
.jp-title {{ text-align: center; font-size: 20pt; font-weight: 700; letter-spacing: 0.45em; border-bottom: 3px double #1e3a8a; padding-bottom: 8px; margin-bottom: 18px; color: #1e3a8a; }}
.jp-top {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 20px; margin-bottom: 18px; }}
.jp-buyer {{ flex: 1.1; }}
.buyer-name {{ font-size: 13pt; font-weight: 700; border-bottom: 1.5px solid #111827; padding-bottom: 5px; margin-bottom: 10px; }}
.hero-total {{ background: #eff6ff; border: 1.5px solid #1e3a8a; border-radius: 5px; padding: 10px 14px; display: flex; justify-content: space-between; align-items: baseline; margin-top: 10px; }}
.hero-amt {{ font-size: 16pt; font-weight: 800; color: #1e3a8a; font-variant-numeric: tabular-nums; }}
.jp-seller {{ flex: 1.0; position: relative; font-size: 8.6pt; line-height: 1.55; padding-right: 76px; }}
.hanko {{ position: absolute; right: 0; top: 22px; pointer-events: none; }}
.t-badge {{ display: inline-block; margin-top: 4px; padding: 2px 7px; background: #fef2f2; border: 1px solid #fecaca; color: #991b1b; font-weight: 700; border-radius: 3px; font-size: 8.6pt; }}
table.items th {{ background: #1e3a8a; color: #fff; font-size: 8.6pt; padding: 7px 8px; text-align: left; }}
table.items th.num {{ text-align: right; }}
table.items td {{ padding: 7px 8px; border: 1px solid #cbd5e1; font-size: 9.2pt; }}
.jp-bottom {{ display: grid; grid-template-columns: 1.15fr 0.85fr; gap: 16px; margin-top: 16px; break-inside: avoid; }}
.tax-box th, .tax-box td {{ border: 1px solid #cbd5e1; padding: 5px 8px; font-size: 8.6pt; }}
.tax-box th {{ background: #f1f5f9; text-align: left; }}
.jp-sum td {{ border: 1px solid #cbd5e1; padding: 6px 10px; font-size: 9.4pt; }}
.jp-sum tr.gt td {{ background: #1e3a8a; color: #fff; font-weight: 700; font-size: 10.6pt; }}
.bank-box {{ margin-top: 12px; border: 1px solid #cbd5e1; background: #f8fafc; border-radius: 4px; padding: 9px 12px; font-size: 8.5pt; }}
</style></head><body>
<div class="jp-title">御請求書</div>
<div class="jp-top">
  <div class="jp-buyer">
    <div class="buyer-name">株式会社サンプルバイヤー 御中</div>
    <div class="muted" style="font-size:8.6pt">下記の通りご請求申し上げます。（適格請求書 / Qualified Invoice）</div>
    <div class="hero-total">
      <span style="font-weight:700;font-size:9.8pt">ご請求金額（税込）</span>
      <span class="hero-amt">¥{fmt_num(vis_grand, 'us')}-</span>
    </div>
    <div style="margin-top:8px;font-size:8.4pt;display:flex;flex-wrap:wrap;gap:6px 14px">
      <span style="white-space:nowrap">請求書番号：<span class="mono" style="font-weight:700">{_esc(vis_inv)}</span></span>
      <span style="white-space:nowrap">発行日：{_esc(spec['invoice_date'])}</span>
      <span style="white-space:nowrap">お支払期限：{_esc(spec.get('due_date') or '翌月末日')}</span>
    </div>
  </div>
  <div class="jp-seller">
    {_jp_hanko_svg()}
    <div style="font-size:11.5pt;font-weight:700">{_esc(jp_vendor)}</div>
    <div class="muted" style="font-size:8.2pt">{_esc(spec['vendor_name'])}</div>
    〒100-0000 東京都千代田区サンプル町 1-2-3<br>
    TEL: 03-0000-0000 (架空テスト番号)<br>
    <div class="t-badge">登録番号：<span class="mono">{_esc(t_num)}</span></div>
  </div>
</div>
<table class="items">
  <thead><tr><th style="width:32px;text-align:center">No</th><th>品目・摘要</th><th class="num" style="width:52px">数量</th><th class="num" style="width:84px">単価</th><th style="width:56px;text-align:center">税率</th><th class="num" style="width:94px">金額（税抜）</th></tr></thead>
  <tbody>{''.join(rows_html)}</tbody>
</table>
<div class="jp-bottom">
  <div>
    <div style="font-weight:700;font-size:8.8pt;margin-bottom:5px">税率別内訳（※は軽減税率対象品目）</div>
    <table class="tax-box">
      <thead><tr><th>税率区分</th><th class="num">対象額（税抜）</th><th class="num">消費税額</th></tr></thead>
      <tbody>
        <tr><td>10% 標準税率対象</td><td class="num">¥{fmt_num(b10, 'us')}</td><td class="num">¥{fmt_num(t10, 'us')}</td></tr>
        <tr><td>8% 軽減税率対象 ※</td><td class="num">¥{fmt_num(b8, 'us')}</td><td class="num">¥{fmt_num(t8, 'us')}</td></tr>
      </tbody>
    </table>
    <div class="bank-box">
      <strong>お振込先（テスト用架空口座）</strong><br>
      テスト第一銀行 本店営業部（店番 001）普通 0000001<br>
      口座名義：{_esc(jp_vendor)}（カブシキガイシャ テスト）
    </div>
  </div>
  <div>
    <table class="jp-sum">
      <tr><td style="background:#f8fafc">小計（税抜）</td><td class="num">¥{fmt_num(spec['subtotal'], 'us')}</td></tr>
      <tr><td style="background:#f8fafc">消費税合計</td><td class="num">¥{fmt_num(spec['tax'], 'us')}</td></tr>
      <tr class="gt"><td>合計金額（税込 JPY）</td><td class="num">¥{fmt_num(vis_grand, 'us')}</td></tr>
    </table>
    <div class="muted" style="font-size:8pt;margin-top:8px">
      {_esc(spec.get('extra_visual_note') or '※ 振込手数料は貴社にてご負担をお願い申し上げます。')}
    </div>
  </div>
</div>
<div class="synthetic-foot">
  <span>MIT 公開ベンチマーク用 合成適格請求書（invoice-ocr-sheets-benchmark-40）</span>
  <span>架空法人・テスト登録番号・架空口座のみ使用</span>
</div>
</body></html>"""


def render_invoice_html(spec: dict[str, Any]) -> str:
    region = spec["region"]
    if region == "DE":
        return _render_de_zugferd(spec)
    if region == "FR":
        return _render_fr_facturx(spec)
    if region == "JP":
        return _render_jp_qis(spec)
    if region in {"UK", "AU", "CA"}:
        return _render_uk_vat(spec)
    # Vary US visual palette across vendors so corpus is not visually monotonous
    palettes = ["#1e3a8a", "#0f3d2e", "#312e81", "#1f2937", "#0c4a6e"]
    idx = int(spec["id"].split("_")[-1])
    spec_with_color = {**spec, "brand_color": palettes[idx % len(palettes)]}
    return _render_us_modern(spec_with_color)
