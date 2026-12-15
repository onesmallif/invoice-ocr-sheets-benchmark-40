#!/usr/bin/env python3
"""Deterministic generator for the 40-invoice open MIT cross-border OCR & accounting benchmark.

Zero external dependencies (Python 3.11+ stdlib only). Produces 100% synthetic, copyright-free
commercial invoice PDFs across US, UK/CA/AU, DE (ZUGFeRD EN16931), FR (Factur-X EN16931 & BASIC-WL),
JP (Qualified Invoice System 8%/10% + T-Number), and adversarial accounting failure traps,
together with machine-readable ground truth in ``ground_truth/manifest.json``.
"""

from __future__ import annotations

import hashlib
import json
import xml.sax.saxutils as sax
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PDF_DIR = ROOT / "pdfs"
GT_DIR = ROOT / "ground_truth"


def _pdf_escape(text: str) -> str:
    # Restrict PDF Type1 Helvetica strings to ASCII-safe text for 100% portable rendering.
    ascii_text = text.encode("latin-1", errors="replace").decode("latin-1")
    return ascii_text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _build_pdf(
    pages_ops: list[list[str]],
    *,
    embedded_xml: tuple[str, bytes, str] | None = None,
) -> bytes:
    """Assemble a valid PDF 1.7 document with optional PDF/A-3 embedded XML attachment."""
    objects: list[bytes] = []

    # Reserve object IDs:
    # 1: Catalog
    # 2: Pages
    # 3: Font Helvetica (/F1)
    # 4: Font Helvetica-Bold (/F2)
    # 5: Font Courier (/F3)
    page_ids: list[int] = []
    next_id = 6
    page_objs: list[tuple[int, int, bytes]] = []
    for ops in pages_ops:
        stream_bytes = "\n".join(ops).encode("latin-1")
        page_id = next_id
        content_id = next_id + 1
        next_id += 2
        page_ids.append(page_id)
        page_objs.append((page_id, content_id, stream_bytes))

    catalog_extra = b""
    extra_objs: list[bytes] = []
    if embedded_xml is not None:
        fname, xml_bytes, af_rel = embedded_xml
        ef_stream_id = next_id
        filespec_id = next_id + 1
        names_id = next_id + 2
        next_id += 3

        ef_obj = (
            f"<< /Type /EmbeddedFile /Subtype /text#2Fxml /Length {len(xml_bytes)} >>\n"
            f"stream\n"
        ).encode("ascii") + xml_bytes + b"\nendstream"
        esc_name = _pdf_escape(fname)
        filespec_obj = (
            f"<< /Type /Filespec /F ({esc_name}) /UF ({esc_name}) "
            f"/AFRelationship /{af_rel} /Desc (Embedded e-Invoice XML) "
            f"/EF << /F {ef_stream_id} 0 R /UF {ef_stream_id} 0 R >> >>"
        ).encode("ascii")
        names_obj = (
            f"<< /EmbeddedFiles << /Names [ ({esc_name}) {filespec_id} 0 R ] >> >>"
        ).encode("ascii")
        extra_objs.extend([ef_obj, filespec_obj, names_obj])
        catalog_extra = f" /Names {names_id} 0 R /AF [ {filespec_id} 0 R ]".encode("ascii")

    kids_str = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects.append(b"<< /Type /Catalog /Pages 2 0 R" + catalog_extra + b" >>")
    objects.append(f"<< /Type /Pages /Kids [{kids_str}] /Count {len(page_ids)} >>".encode("ascii"))
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier /Encoding /WinAnsiEncoding >>")

    for _page_id, content_id, stream_bytes in page_objs:
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R /F3 5 0 R >> >> "
            f"/Contents {content_id} 0 R >>".encode("ascii")
        )
        objects.append(
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream"
        )
    objects.extend(extra_objs)

    buf = bytearray(b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = []
    for num, obj in enumerate(objects, start=1):
        offsets.append(len(buf))
        buf.extend(f"{num} 0 obj\n".encode("ascii") + obj + b"\nendobj\n")

    xref_pos = len(buf)
    size = len(objects) + 1
    buf.extend(f"xref\n0 {size}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets:
        buf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.extend(f"trailer\n<< /Size {size} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii"))
    return bytes(buf)


def _text(x: int, y: int, txt: str, *, font: str = "F1", size: int = 10) -> str:
    return f"BT /{font} {size} Tf 1 0 0 1 {x} {y} Tm ({_pdf_escape(txt)}) Tj ET"


def _rule(y: int, x1: int = 45, x2: int = 567) -> str:
    return f"0.5 w {x1} {y} m {x2} {y} l S"


def _fmt_display(val: str, style: str = "us") -> str:
    if style == "eu_comma":
        if "." in val:
            whole, frac = val.split(".", 1)
            if len(whole) > 3:
                parts = []
                w = whole
                while w:
                    parts.append(w[-3:])
                    w = w[:-3]
                whole = ".".join(reversed(parts))
            return f"{whole},{frac}"
        return val
    if style == "fr_space":
        if "." in val:
            whole, frac = val.split(".", 1)
            if len(whole) > 3:
                parts = []
                w = whole
                while w:
                    parts.append(w[-3:])
                    w = w[:-3]
                whole = " ".join(reversed(parts))
            return f"{whole},{frac}"
        return val
    if "." in val:
        whole, frac = val.split(".", 1)
        if len(whole) > 3:
            parts = []
            w = whole
            while w:
                parts.append(w[-3:])
                w = w[:-3]
            whole = ",".join(reversed(parts))
        return f"{whole}.{frac}"
    if len(val) > 3 and val.isdigit():
        parts = []
        w = val
        while w:
            parts.append(w[-3:])
            w = w[:-3]
        return ",".join(reversed(parts))
    return val


def _build_cii_xml(spec: dict[str, Any], *, profile: str, include_lines: bool = True) -> bytes:
    """Build a valid EN 16931 / Factur-X UN/CEFACT CII XML document from a synthetic invoice spec."""
    type_code = spec.get("cii_type_code", "380")
    inv_date_102 = spec["invoice_date"].replace("-", "")
    due_date_102 = (spec.get("due_date") or spec["invoice_date"]).replace("-", "")
    ccy = spec["currency"]
    vat_id = spec.get("vendor_vat_id", "DE123456789")

    line_xml_parts: list[str] = []
    if include_lines:
        for item in spec["line_items"]:
            basis_tag = ""
            charge_amt = item["unit_price"]
            if item.get("xml_basis_qty"):
                bq = Decimal(item["xml_basis_qty"])
                charge_amt = str(Decimal(item["unit_price"]) * bq)
                basis_tag = f"<ram:BasisQuantity>{item['xml_basis_qty']}</ram:BasisQuantity>"
            line_disc_xml = ""
            if Decimal(item.get("line_discount", "0")) > 0:
                line_disc_xml = (
                    "<ram:SpecifiedTradeAllowanceCharge>"
                    "<ram:ChargeIndicator><udt:Indicator>false</udt:Indicator></ram:ChargeIndicator>"
                    f"<ram:ActualAmount>{item['line_discount']}</ram:ActualAmount>"
                    "<ram:Reason>Line rebate</ram:Reason>"
                    "</ram:SpecifiedTradeAllowanceCharge>"
                )
            line_xml_parts.append(
                f"""    <ram:IncludedSupplyChainTradeLineItem>
      <ram:AssociatedDocumentLineDocument><ram:LineID>{item['line_number']}</ram:LineID></ram:AssociatedDocumentLineDocument>
      <ram:SpecifiedTradeProduct>
        <ram:SellerAssignedID>{sax.escape(item.get('sku') or f'SKU-{item["line_number"]}')}</ram:SellerAssignedID>
        <ram:Name>{sax.escape(item['description'])}</ram:Name>
      </ram:SpecifiedTradeProduct>
      <ram:SpecifiedLineTradeAgreement>
        <ram:NetPriceProductTradePrice>
          <ram:ChargeAmount>{charge_amt}</ram:ChargeAmount>
          {basis_tag}
        </ram:NetPriceProductTradePrice>
      </ram:SpecifiedLineTradeAgreement>
      <ram:SpecifiedLineTradeDelivery>
        <ram:BilledQuantity unitCode="C62">{item['quantity']}</ram:BilledQuantity>
      </ram:SpecifiedLineTradeDelivery>
      <ram:SpecifiedLineTradeSettlement>
        <ram:ApplicableTradeTax>
          <ram:TypeCode>VAT</ram:TypeCode>
          <ram:CategoryCode>{'K' if Decimal(spec['tax']) == 0 else 'S'}</ram:CategoryCode>
          <ram:RateApplicablePercent>{spec.get('xml_vat_rate', '19.00')}</ram:RateApplicablePercent>
        </ram:ApplicableTradeTax>
        {line_disc_xml}
        <ram:SpecifiedTradeSettlementLineMonetarySummation>
          <ram:LineTotalAmount>{item['line_total']}</ram:LineTotalAmount>
        </ram:SpecifiedTradeSettlementLineMonetarySummation>
      </ram:SpecifiedLineTradeSettlement>
    </ram:IncludedSupplyChainTradeLineItem>"""
            )

    ac_parts: list[str] = []
    if Decimal(spec["shipping"]) > 0:
        ac_parts.append(
            f"""      <ram:SpecifiedTradeAllowanceCharge>
        <ram:ChargeIndicator><udt:Indicator>true</udt:Indicator></ram:ChargeIndicator>
        <ram:ActualAmount>{spec['shipping']}</ram:ActualAmount>
        <ram:Reason>Versandkosten / Freight</ram:Reason>
      </ram:SpecifiedTradeAllowanceCharge>"""
        )
    if Decimal(spec["other_charges"]) > 0:
        ac_parts.append(
            f"""      <ram:SpecifiedTradeAllowanceCharge>
        <ram:ChargeIndicator><udt:Indicator>true</udt:Indicator></ram:ChargeIndicator>
        <ram:ActualAmount>{spec['other_charges']}</ram:ActualAmount>
        <ram:Reason>Handling Fee</ram:Reason>
      </ram:SpecifiedTradeAllowanceCharge>"""
        )
    if Decimal(spec["discount"]) > 0:
        ac_parts.append(
            f"""      <ram:SpecifiedTradeAllowanceCharge>
        <ram:ChargeIndicator><udt:Indicator>false</udt:Indicator></ram:ChargeIndicator>
        <ram:ActualAmount>{spec['discount']}</ram:ActualAmount>
        <ram:Reason>Sondernachlass</ram:Reason>
      </ram:SpecifiedTradeAllowanceCharge>"""
        )

    charge_total = Decimal(spec["shipping"]) + Decimal(spec["other_charges"])
    tax_basis = Decimal(spec["subtotal"]) + charge_total - Decimal(spec["discount"])
    prepaid = Decimal(spec.get("prepaid_amount", "0"))
    due_payable = Decimal(spec["grand_total"]) - prepaid
    prepaid_tag = f"\n        <ram:TotalPrepaidAmount>{prepaid:.2f}</ram:TotalPrepaidAmount>" if prepaid > 0 else ""

    xml_str = f"""<?xml version="1.0" encoding="UTF-8"?>
<rsm:CrossIndustryInvoice
  xmlns:rsm="urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100"
  xmlns:ram="urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100"
  xmlns:udt="urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100">
  <rsm:ExchangedDocumentContext>
    <ram:GuidelineSpecifiedDocumentContextParameter>
      <ram:ID>{sax.escape(profile)}</ram:ID>
    </ram:GuidelineSpecifiedDocumentContextParameter>
  </rsm:ExchangedDocumentContext>
  <rsm:ExchangedDocument>
    <ram:ID>{sax.escape(spec['invoice_number'])}</ram:ID>
    <ram:TypeCode>{sax.escape(type_code)}</ram:TypeCode>
    <ram:IssueDateTime>
      <udt:DateTimeString format="102">{inv_date_102}</udt:DateTimeString>
    </ram:IssueDateTime>
  </rsm:ExchangedDocument>
  <rsm:SupplyChainTradeTransaction>
{chr(10).join(line_xml_parts)}
    <ram:ApplicableHeaderTradeAgreement>
      <ram:SellerTradeParty>
        <ram:Name>{sax.escape(spec['vendor_name'])}</ram:Name>
        <ram:SpecifiedTaxRegistration>
          <ram:ID schemeID="VA">{sax.escape(vat_id)}</ram:ID>
        </ram:SpecifiedTaxRegistration>
      </ram:SellerTradeParty>
      <ram:BuyerTradeParty>
        <ram:Name>OneSmallIf Benchmark Buyer Ltd</ram:Name>
      </ram:BuyerTradeParty>
    </ram:ApplicableHeaderTradeAgreement>
    <ram:ApplicableHeaderTradeDelivery/>
    <ram:ApplicableHeaderTradeSettlement>
      <ram:InvoiceCurrencyCode>{ccy}</ram:InvoiceCurrencyCode>
{chr(10).join(ac_parts)}
      <ram:SpecifiedTradePaymentTerms>
        <ram:DueDateDateTime>
          <udt:DateTimeString format="102">{due_date_102}</udt:DateTimeString>
        </ram:DueDateDateTime>
      </ram:SpecifiedTradePaymentTerms>
      <ram:SpecifiedTradeSettlementHeaderMonetarySummation>
        <ram:LineTotalAmount>{spec['subtotal']}</ram:LineTotalAmount>
        <ram:ChargeTotalAmount>{charge_total:.2f}</ram:ChargeTotalAmount>
        <ram:AllowanceTotalAmount>{spec['discount']}</ram:AllowanceTotalAmount>
        <ram:TaxBasisTotalAmount>{tax_basis:.2f}</ram:TaxBasisTotalAmount>
        <ram:TaxTotalAmount currencyID="{ccy}">{spec['tax']}</ram:TaxTotalAmount>
        <ram:GrandTotalAmount>{spec['grand_total']}</ram:GrandTotalAmount>{prepaid_tag}
        <ram:DuePayableAmount>{due_payable:.2f}</ram:DuePayableAmount>
      </ram:SpecifiedTradeSettlementHeaderMonetarySummation>
    </ram:ApplicableHeaderTradeSettlement>
  </rsm:SupplyChainTradeTransaction>
</rsm:CrossIndustryInvoice>
"""
    return xml_str.encode("utf-8")


def _render_invoice_pages(spec: dict[str, Any]) -> list[list[str]]:
    style = spec.get("number_style", "us")
    ccy = spec["currency"]
    doc_banner = spec.get("visual_banner", "COMMERCIAL INVOICE")
    visual_inv_no = spec.get("visual_invoice_number", spec["invoice_number"])
    visual_grand = spec.get("visual_grand_total", spec["grand_total"])

    items = spec["line_items"]
    max_per_page = spec.get("lines_per_page", 18)
    chunks = [items[i : i + max_per_page] for i in range(0, max(1, len(items)), max_per_page)]
    pages_ops: list[list[str]] = []

    for page_idx, chunk in enumerate(chunks, start=1):
        ops: list[str] = []
        ops.append(_text(45, 750, doc_banner, font="F2", size=16))
        ops.append(_text(45, 730, spec["vendor_name"], font="F2", size=11))
        ops.append(_text(45, 715, spec.get("vendor_subtitle", f"Region: {spec['region']} | Synthetic Benchmark Sample"), size=9))
        if spec.get("t_number"):
            ops.append(_text(45, 700, f"JP QIS Registration No (Qualified Invoice): {spec['t_number']}", font="F3", size=9))
        elif spec.get("vendor_vat_id"):
            ops.append(_text(45, 700, f"VAT ID: {spec['vendor_vat_id']}", font="F3", size=9))

        ops.append(_text(360, 750, f"Invoice #: {visual_inv_no}", font="F2", size=10))
        ops.append(_text(360, 735, f"Invoice Date: {spec['invoice_date']}", size=9))
        if spec.get("due_date"):
            ops.append(_text(360, 720, f"Due Date: {spec['due_date']}", size=9))
        ops.append(_text(360, 705, f"Currency: {ccy} | Page {page_idx} of {len(chunks)}", size=9))
        ops.append(_rule(688))

        y = 670
        ops.append(_text(45, y, "#", font="F2", size=9))
        ops.append(_text(70, y, "Description", font="F2", size=9))
        ops.append(_text(320, y, "Qty", font="F2", size=9))
        ops.append(_text(380, y, "Unit Price", font="F2", size=9))
        ops.append(_text(455, y, "Disc", font="F2", size=9))
        ops.append(_text(505, y, "Line Total", font="F2", size=9))
        ops.append(_rule(y - 6))
        y -= 22

        for item in chunk:
            ops.append(_text(45, y, str(item["line_number"]), size=9))
            ops.append(_text(70, y, item["description"][:42], size=9))
            if item.get("quantity") is not None:
                ops.append(_text(320, y, _fmt_display(str(item["quantity"]), style), font="F3", size=9))
            if item.get("unit_price") is not None:
                ops.append(_text(380, y, _fmt_display(str(item["unit_price"]), style), font="F3", size=9))
            if item.get("line_discount") and Decimal(str(item["line_discount"])) > 0:
                ops.append(_text(455, y, _fmt_display(str(item["line_discount"]), style), font="F3", size=9))
            if item.get("line_total") is not None:
                ops.append(_text(505, y, _fmt_display(str(item["line_total"]), style), font="F3", size=9))
            y -= 18

        if page_idx == len(chunks):
            y -= 8
            ops.append(_rule(y))
            y -= 20
            if spec.get("extra_visual_note"):
                ops.append(_text(45, y, spec["extra_visual_note"], size=8))
            if spec["document_type"] != "packing_list":
                ops.append(_text(380, y, f"Subtotal: {ccy} {_fmt_display(spec['subtotal'], style)}", font="F3", size=9))
                y -= 16
                if Decimal(spec["shipping"]) > 0:
                    ops.append(_text(380, y, f"Shipping: {ccy} {_fmt_display(spec['shipping'], style)}", font="F3", size=9))
                    y -= 16
                if Decimal(spec["other_charges"]) > 0:
                    ops.append(_text(380, y, f"Other Fees: {ccy} {_fmt_display(spec['other_charges'], style)}", font="F3", size=9))
                    y -= 16
                if Decimal(spec["discount"]) > 0:
                    ops.append(_text(380, y, f"Discount: -{ccy} {_fmt_display(spec['discount'], style)}", font="F3", size=9))
                    y -= 16
                ops.append(_text(380, y, f"Tax: {ccy} {_fmt_display(spec['tax'], style)}", font="F3", size=9))
                y -= 18
                ops.append(_text(380, y, f"GRAND TOTAL: {ccy} {_fmt_display(visual_grand, style)}", font="F2", size=11))
                if Decimal(spec.get("prepaid_amount", "0")) > 0:
                    y -= 16
                    due = Decimal(visual_grand) - Decimal(spec["prepaid_amount"])
                    ops.append(_text(380, y, f"Prepaid Deposit: -{ccy} {_fmt_display(spec['prepaid_amount'], style)}", font="F3", size=9))
                    y -= 16
                    ops.append(_text(380, y, f"Balance Due: {ccy} {_fmt_display(f'{due:.2f}', style)}", font="F3", size=9))

        pages_ops.append(ops)
    return pages_ops


def _make_standard_spec(
    idx: int,
    *,
    slug: str,
    region: str,
    vendor_name: str,
    invoice_number: str,
    invoice_date: str,
    due_date: str | None,
    currency: str,
    lines: list[tuple[str, str, str, str]],  # (desc, qty, unit_price, line_discount)
    tax_rate: str,
    shipping: str = "0.00",
    other_charges: str = "0.00",
    discount: str = "0.00",
    tax_mode: str = "exclusive",
    document_type: str = "invoice",
    number_style: str = "us",
    expected_verdict: str = "VERIFIED",
    expected_failure_codes: list[str] | None = None,
    adversarial_trap: str = "none",
    **extra: Any,
) -> dict[str, Any]:
    decimals = 0 if currency == "JPY" else 2
    quant = Decimal("1") if decimals == 0 else Decimal("0.01")

    built_lines: list[dict[str, Any]] = []
    sum_lines = Decimal(0)
    for ln, (desc, qty, price, ldisc) in enumerate(lines, start=1):
        lt = (Decimal(qty) * Decimal(price) - Decimal(ldisc)).quantize(quant, rounding=ROUND_HALF_UP)
        sum_lines += lt
        built_lines.append(
            {
                "line_number": ln,
                "sku": f"SKU-{idx:02d}-{ln:02d}",
                "description": desc,
                "quantity": qty,
                "unit_price": price,
                "line_discount": ldisc,
                "line_discount_percent": "0",
                "line_total": str(lt),
            }
        )

    ship_d = Decimal(shipping).quantize(quant)
    other_d = Decimal(other_charges).quantize(quant)
    disc_d = Decimal(discount).quantize(quant)
    rate_d = Decimal(tax_rate)

    if tax_mode == "inclusive":
        gross_lines = sum_lines
        net_sub = (gross_lines / (Decimal(1) + rate_d)).quantize(quant, rounding=ROUND_HALF_UP)
        tax_d = gross_lines - net_sub
        sub_d = net_sub
    else:
        sub_d = sum_lines
        tax_d = ((sub_d + ship_d + other_d - disc_d) * rate_d).quantize(quant, rounding=ROUND_HALF_UP)

    grand_d = sub_d + tax_d + ship_d + other_d - disc_d

    spec: dict[str, Any] = {
        "id": f"inv_{idx:02d}",
        "filename": f"{idx:02d}_{slug}.pdf",
        "region": region,
        "document_type": document_type,
        "tax_mode": tax_mode,
        "vendor_name": vendor_name,
        "invoice_number": invoice_number,
        "invoice_date": invoice_date,
        "due_date": due_date,
        "currency": currency,
        "subtotal": str(sub_d),
        "tax": str(tax_d),
        "shipping": str(ship_d),
        "other_charges": str(other_d),
        "discount": str(disc_d),
        "grand_total": str(grand_d),
        "line_items": built_lines,
        "number_style": number_style,
        "expected_verdict": expected_verdict,
        "expected_failure_codes": expected_failure_codes or [],
        "adversarial_trap": adversarial_trap,
    }
    spec.update(extra)
    return spec


def build_40_specs() -> list[dict[str, Any]]:
    specs: list[dict[str, Any]] = []

    # === 01-08: US Standard, Multi-Page, Fractional Qty, Leading-Zero Invoice Numbers ===
    specs.append(_make_standard_spec(
        1, slug="us_standard_services", region="US",
        vendor_name="Northwind Logistics LLC", invoice_number="000412",
        invoice_date="2026-08-05", due_date="2026-09-04", currency="USD",
        lines=[("Warehouse pallet storage", "12", "45.00", "0"), ("Outbound freight handling", "4", "125.00", "0")],
        tax_rate="0.0825", shipping="35.00", discount="20.00",
        adversarial_trap="leading_zero_invoice_number",
    ))
    specs.append(_make_standard_spec(
        2, slug="us_fractional_qty_3dec", region="US",
        vendor_name="Cascade Cloud Hosting Inc", invoice_number="CCH-2026-109",
        invoice_date="2026-08-10", due_date="2026-08-25", currency="USD",
        lines=[("Compute hours (cluster A)", "12.375", "8.00", "0"), ("Managed Postgres storage TB", "2.5", "110.00", "0")],
        tax_rate="0.00", other_charges="15.00",
    ))
    specs.append(_make_standard_spec(
        3, slug="us_line_discounts_and_shipping", region="US",
        vendor_name="Sierra Packaging Supply Co", invoice_number="SPS-88421",
        invoice_date="2026-08-12", due_date="2026-09-11", currency="USD",
        lines=[("Corrugated boxes 18x14", "50", "3.40", "10.00"), ("Thermal shipping labels", "20", "14.50", "15.00")],
        tax_rate="0.07", shipping="42.50",
    ))
    specs.append(_make_standard_spec(
        4, slug="us_multipage_2p_26_lines", region="US",
        vendor_name="Midwest Wholesale Parts Corp", invoice_number="MWP-2026-7710",
        invoice_date="2026-08-14", due_date="2026-09-13", currency="USD",
        lines=[(f"Industrial fastener kit #{i:02d}", str((i % 5) + 1), f"{12 + i}.50", "0") for i in range(1, 27)],
        tax_rate="0.06", shipping="85.00", lines_per_page=15,
    ))
    specs.append(_make_standard_spec(
        5, slug="us_multipage_3p_40_lines", region="US",
        vendor_name="Apex Restaurant Distributors LLC", invoice_number="ARD-90512",
        invoice_date="2026-08-18", due_date="2026-09-17", currency="USD",
        lines=[(f"Dry goods SKU-{i:03d}", str((i % 4) + 2), f"{6 + (i % 9)}.25", "0") for i in range(1, 41)],
        tax_rate="0.00", shipping="60.00", lines_per_page=15,
    ))
    specs.append(_make_standard_spec(
        6, slug="us_zero_tax_b2b_resale", region="US",
        vendor_name="Summit Electronics Wholesale", invoice_number="0098412",
        invoice_date="2026-08-19", due_date="2026-09-18", currency="USD",
        lines=[("USB-C docking station", "15", "89.00", "0"), ("HDMI 2.1 cable 2m", "30", "11.50", "0")],
        tax_rate="0.00", adversarial_trap="leading_zero_invoice_number",
    ))
    specs.append(_make_standard_spec(
        7, slug="us_prepaid_deposit_balance_due", region="US",
        vendor_name="Beacon Construction Services", invoice_number="BCS-4410",
        invoice_date="2026-08-21", due_date="2026-09-20", currency="USD",
        lines=[("Site electrical rough-in", "1", "3200.00", "0"), ("Panel inspection permit", "1", "450.00", "0")],
        tax_rate="0.05", prepaid_amount="1000.00",
        adversarial_trap="prepaid_balance_due_vs_grand_total",
    ))
    specs.append(_make_standard_spec(
        8, slug="us_large_five_figure_invoice", region="US",
        vendor_name="Pacific Freight Forwarding Inc", invoice_number="PFF-2026-309",
        invoice_date="2026-08-22", due_date="2026-09-21", currency="USD",
        lines=[("40ft HQ ocean container FCL", "3", "4250.00", "0"), ("Customs brokerage entry", "3", "185.00", "0")],
        tax_rate="0.00", other_charges="320.00",
    ))

    # === 09-14: UK, CA, AU VAT/GST (Inclusive & Exclusive) ===
    specs.append(_make_standard_spec(
        9, slug="uk_vat_20_exclusive", region="UK",
        vendor_name="Thames Advisory Partners Ltd", invoice_number="TAP-2026-041",
        invoice_date="2026-08-25", due_date="2026-09-24", currency="GBP",
        lines=[("Monthly bookkeeping retainer", "1", "850.00", "0"), ("VAT return preparation", "1", "250.00", "0")],
        tax_rate="0.20", vendor_vat_id="GB123456789",
    ))
    specs.append(_make_standard_spec(
        10, slug="uk_vat_20_inclusive", region="UK",
        vendor_name="Bristol Office Supplies Ltd", invoice_number="BOS-7782",
        invoice_date="2026-08-26", due_date="2026-09-25", currency="GBP",
        lines=[("Ergonomic task chair (VAT incl)", "4", "240.00", "0"), ("Standing desk mat (VAT incl)", "4", "60.00", "0")],
        tax_rate="0.20", tax_mode="inclusive", vendor_vat_id="GB987654321",
        extra_visual_note="All line prices include 20% UK VAT.",
    ))
    specs.append(_make_standard_spec(
        11, slug="uk_zero_rated_export", region="UK",
        vendor_name="Clyde Precision Instruments Ltd", invoice_number="CPI-2026-88",
        invoice_date="2026-08-27", due_date="2026-09-26", currency="GBP",
        lines=[("Calibration gauge set", "5", "310.00", "0")],
        tax_rate="0.00", shipping="65.00", vendor_vat_id="GB445566778",
    ))
    specs.append(_make_standard_spec(
        12, slug="au_gst_10_inclusive", region="AU",
        vendor_name="Southern Cross Packaging Pty Ltd", invoice_number="SCP-2026-512",
        invoice_date="2026-08-28", due_date="2026-09-27", currency="AUD",
        lines=[("Biodegradable mailers 500pk (GST incl)", "6", "110.00", "0"), ("Kraft packing tape (GST incl)", "10", "22.00", "0")],
        tax_rate="0.10", tax_mode="inclusive",
        extra_visual_note="Tax Invoice - Line prices include 10% Australian GST.",
    ))
    specs.append(_make_standard_spec(
        13, slug="ca_hst_13_ontario", region="CA",
        vendor_name="Maple Leaf IT Consulting Inc", invoice_number="MLI-2026-199",
        invoice_date="2026-08-29", due_date="2026-09-28", currency="CAD",
        lines=[("Cloud security audit hours", "16", "145.00", "0"), ("Compliance report package", "1", "480.00", "0")],
        tax_rate="0.13",
    ))
    specs.append(_make_standard_spec(
        14, slug="uk_small_contractor_no_vat", region="UK",
        vendor_name="Highland Design Studio", invoice_number="HDS-018",
        invoice_date="2026-08-30", due_date="2026-09-29", currency="GBP",
        lines=[("Product brochure layout", "1", "620.00", "0"), ("Print-ready asset export", "1", "130.00", "0")],
        tax_rate="0.00",
    ))

    # === 15-22: German ZUGFeRD 2.x EN16931 Hybrid PDF/A-3 (Embedded CII XML!) ===
    specs.append(_make_standard_spec(
        15, slug="de_zugferd_en16931_standard", region="DE",
        vendor_name="Rheinwerk Automation GmbH", invoice_number="RE-2026-1001",
        invoice_date="2026-09-01", due_date="2026-10-01", currency="EUR",
        lines=[("SPS Steuerungsmodul X20", "4", "245.00", "0"), ("DIN-Schienen Netzteil 24V", "8", "38.50", "0")],
        tax_rate="0.19", number_style="eu_comma", vendor_vat_id="DE298112233",
        embedded_xml_name="zugferd-invoice.xml", embedded_xml_profile="urn:cen.eu:en16931:2017",
        af_relationship="Alternative", xml_vat_rate="19.00",
    ))
    specs.append(_make_standard_spec(
        16, slug="de_zugferd_en16931_rabatte_prepaid", region="DE",
        vendor_name="Alpenland Grosshandel GmbH", invoice_number="RE-2026-1002",
        invoice_date="2026-09-02", due_date="2026-10-02", currency="EUR",
        lines=[("Kaffeebohnen Bio 1kg", "30", "14.20", "12.00"), ("Haferdrink Barista 12er", "15", "22.40", "0")],
        tax_rate="0.07", shipping="18.50", discount="25.00", prepaid_amount="200.00",
        number_style="eu_comma", vendor_vat_id="DE114455667",
        embedded_xml_name="zugferd-invoice.xml", embedded_xml_profile="urn:cen.eu:en16931:2017",
        af_relationship="Alternative", xml_vat_rate="7.00",
        adversarial_trap="prepaid_balance_due_and_rebates",
    ))
    specs.append(_make_standard_spec(
        17, slug="de_zugferd_en16931_basis_qty_10", region="DE",
        vendor_name="Elbe Stahlbau AG", invoice_number="RE-2026-1003",
        invoice_date="2026-09-03", due_date="2026-10-03", currency="EUR",
        lines=[("Edelstahlschrauben M8 (Preis je 10 Stk)", "25", "10.00", "0"), ("Unterlegscheiben M8", "50", "2.40", "0")],
        tax_rate="0.19", number_style="eu_comma", vendor_vat_id="DE556677889",
        embedded_xml_name="zugferd-invoice.xml", embedded_xml_profile="urn:cen.eu:en16931:2017",
        af_relationship="Alternative", xml_vat_rate="19.00",
        adversarial_trap="en16931_basis_quantity",
    ))
    specs[-1]["line_items"][0]["xml_basis_qty"] = "10"

    specs.append(_make_standard_spec(
        18, slug="de_zugferd_en16931_eu_comma_date_trap", region="DE",
        vendor_name="Nordsee Feinmechanik GmbH", invoice_number="RE-2026-1004",
        invoice_date="2026-09-04", due_date="2026-10-04", currency="EUR",
        lines=[("Prazisionslager 12mm", "100", "12.34", "0"), ("Dichtungssatz Typ B", "1", "1.07", "0")],
        tax_rate="0.19", number_style="eu_comma", vendor_vat_id="DE778899001",
        embedded_xml_name="zugferd-invoice.xml", embedded_xml_profile="urn:cen.eu:en16931:2017",
        af_relationship="Alternative", xml_vat_rate="19.00",
        adversarial_trap="eu_comma_decimal_1_07_date_trap",
    ))
    specs.append(_make_standard_spec(
        19, slug="de_zugferd_en16931_self_billed_389", region="DE",
        vendor_name="Hansa Metallhandel GmbH", invoice_number="GS-2026-389",
        invoice_date="2026-09-05", due_date="2026-10-05", currency="EUR",
        lines=[("Aluminiumprofil 6060 (Innergemeinschaftlich)", "40", "50.00", "0")],
        tax_rate="0.00", number_style="eu_comma", vendor_vat_id="DE332211445",
        cii_type_code="389",
        embedded_xml_name="zugferd-invoice.xml", embedded_xml_profile="urn:cen.eu:en16931:2017",
        af_relationship="Alternative", xml_vat_rate="0.00",
    ))
    specs.append(_make_standard_spec(
        20, slug="de_zugferd_en16931_multipage_2p", region="DE",
        vendor_name="Mainhattan Burotechnik GmbH", invoice_number="RE-2026-1006",
        invoice_date="2026-09-06", due_date="2026-10-06", currency="EUR",
        lines=[(f"Toner Kartusche Serie {i:02d}", "2", f"{31 + i}.50", "0") for i in range(1, 21)],
        tax_rate="0.19", number_style="eu_comma", vendor_vat_id="DE998877665",
        lines_per_page=14,
        embedded_xml_name="zugferd-invoice.xml", embedded_xml_profile="urn:cen.eu:en16931:2017",
        af_relationship="Alternative", xml_vat_rate="19.00",
    ))
    # Adversarial Trap 21: Visual PDF shows €999.00 while embedded XML says €595.00!
    specs.append(_make_standard_spec(
        21, slug="de_zugferd_TRAP_xml_vs_pdf_total_tampered", region="DE",
        vendor_name="Isar Digital Solutions GmbH", invoice_number="RE-2026-9901",
        invoice_date="2026-09-07", due_date="2026-10-07", currency="EUR",
        lines=[("Annual SaaS License", "1", "500.00", "0")],
        tax_rate="0.19", number_style="eu_comma", vendor_vat_id="DE441122334",
        visual_grand_total="999.00",
        embedded_xml_name="zugferd-invoice.xml", embedded_xml_profile="urn:cen.eu:en16931:2017",
        af_relationship="Alternative", xml_vat_rate="19.00",
        expected_verdict="NEEDS_REVIEW",
        expected_failure_codes=["XML_VS_PDF_TOTAL_MISMATCH"],
        adversarial_trap="xml_vs_pdf_total_tampering",
    ))
    # Adversarial Trap 22: Visual PDF prints different invoice number than embedded XML!
    specs.append(_make_standard_spec(
        22, slug="de_zugferd_TRAP_xml_vs_pdf_invno_mismatch", region="DE",
        vendor_name="Spree Medientechnik GmbH", invoice_number="RE-2026-9902",
        invoice_date="2026-09-08", due_date="2026-10-08", currency="EUR",
        lines=[("Studio microphone boom", "2", "180.00", "0")],
        tax_rate="0.19", number_style="eu_comma", vendor_vat_id="DE661122334",
        visual_invoice_number="RE-2025-0001",
        embedded_xml_name="zugferd-invoice.xml", embedded_xml_profile="urn:cen.eu:en16931:2017",
        af_relationship="Alternative", xml_vat_rate="19.00",
        expected_verdict="NEEDS_REVIEW",
        expected_failure_codes=["XML_VS_PDF_INVOICE_NUMBER_MISMATCH"],
        adversarial_trap="xml_vs_pdf_invoice_number_mismatch",
    ))

    # === 23-28: French Factur-X EN16931 & BASIC-WL (Space-Grouped Comma Decimals) ===
    specs.append(_make_standard_spec(
        23, slug="fr_facturx_en16931_standard", region="FR",
        vendor_name="Atelier Lyon Composants SAS", invoice_number="FA-2026-0301",
        invoice_date="2026-09-09", due_date="2026-10-09", currency="EUR",
        lines=[("Connecteur etanche IP67", "100", "14.50", "0"), ("Cable blinde 50m", "5", "190.00", "0")],
        tax_rate="0.20", number_style="fr_space", vendor_vat_id="FR40303265045",
        embedded_xml_name="factur-x.xml", embedded_xml_profile="urn:cen.eu:en16931:2017",
        af_relationship="Data", xml_vat_rate="20.00",
    ))
    specs.append(_make_standard_spec(
        24, slug="fr_facturx_en16931_intra_eu_zero_vat", region="FR",
        vendor_name="Bordeaux Export Logistique SARL", invoice_number="FA-2026-0302",
        invoice_date="2026-09-10", due_date="2026-10-10", currency="EUR",
        lines=[("Palette caisses bois export", "12", "175.00", "0")],
        tax_rate="0.00", shipping="120.00", number_style="fr_space", vendor_vat_id="FR12445566778",
        embedded_xml_name="factur-x.xml", embedded_xml_profile="urn:cen.eu:en16931:2017",
        af_relationship="Data", xml_vat_rate="0.00",
    ))
    specs.append(_make_standard_spec(
        25, slug="fr_facturx_en16931_remise_and_port", region="FR",
        vendor_name="Seine Equipement Pro SAS", invoice_number="FA-2026-0303",
        invoice_date="2026-09-11", due_date="2026-10-11", currency="EUR",
        lines=[("Imprimante thermique etiquettes", "3", "320.00", "30.00"), ("Rouleaux thermiques x20", "4", "45.00", "0")],
        tax_rate="0.20", shipping="28.00", discount="50.00", number_style="fr_space",
        vendor_vat_id="FR78123456789",
        embedded_xml_name="factur-x.xml", embedded_xml_profile="urn:cen.eu:en16931:2017",
        af_relationship="Data", xml_vat_rate="20.00",
    ))
    specs.append(_make_standard_spec(
        26, slug="fr_facturx_basicwl_header_only", region="FR",
        vendor_name="Marseille Conseil SARL", invoice_number="FA-2026-0304",
        invoice_date="2026-09-12", due_date="2026-10-12", currency="EUR",
        lines=[("Mission audit mensuel", "2", "650.00", "0"), ("Frais de dossier", "1", "150.00", "0")],
        tax_rate="0.20", number_style="fr_space", vendor_vat_id="FR55998877665",
        embedded_xml_name="factur-x.xml", embedded_xml_profile="urn:factur-x.eu:1p0:basicwl",
        embedded_xml_include_lines=False, af_relationship="Data", xml_vat_rate="20.00",
        adversarial_trap="facturx_basicwl_header_only_xml",
    ))
    specs.append(_make_standard_spec(
        27, slug="fr_plain_pdf_space_comma_no_xml", region="FR",
        vendor_name="Toulouse Imprimerie SA", invoice_number="FA-2026-0305",
        invoice_date="2026-09-13", due_date="2026-10-13", currency="EUR",
        lines=[("Catalogues 64 pages", "250", "4.80", "0"), ("Livraison express", "1", "45.00", "0")],
        tax_rate="0.20", number_style="fr_space", vendor_vat_id="FR22334455667",
        adversarial_trap="fr_space_grouped_comma_decimals",
    ))
    specs.append(_make_standard_spec(
        28, slug="fr_facturx_en16931_credit_note_381", region="FR",
        vendor_name="Lille Distribution SAS", invoice_number="AV-2026-009",
        invoice_date="2026-09-14", due_date="2026-10-14", currency="EUR",
        lines=[("Avoir retour marchandise", "5", "60.00", "0")],
        tax_rate="0.20", document_type="credit_note", cii_type_code="381",
        number_style="fr_space", vendor_vat_id="FR99112233445",
        embedded_xml_name="factur-x.xml", embedded_xml_profile="urn:cen.eu:en16931:2017",
        af_relationship="Data", xml_vat_rate="20.00",
        expected_verdict="NEEDS_REVIEW",
        expected_failure_codes=["R4_UNSUPPORTED_DOCUMENT_TYPE"],
        adversarial_trap="credit_note_type_381",
    ))

    # === 29-34: Japan Qualified Invoices (JPY 0-decimal, 8%/10% Dual Tax, T-Number) ===
    # Real corporate Modulus-9 check-digit valid T-Numbers (synthetic bodies + valid Mod-9 check digit)
    specs.append(_make_standard_spec(
        29, slug="jp_qis_standard_10pct", region="JP",
        vendor_name="Kanto Precision Mfg KK", invoice_number="JP-2026-001",
        invoice_date="2026-09-15", due_date="2026-10-31", currency="JPY",
        lines=[("CNC Aluminum Housing", "20", "1500", "0"), ("Anodizing Finish", "20", "350", "0")],
        tax_rate="0.10", t_number="T7000012050002",
        jp_tax_10_base="37000", jp_tax_10_amount="3700", jp_tax_8_base="0", jp_tax_8_amount="0",
    ))
    specs.append(_make_standard_spec(
        30, slug="jp_qis_dual_rate_8_and_10pct", region="JP",
        vendor_name="Osaka Foods & Packaging KK", invoice_number="JP-2026-002",
        invoice_date="2026-09-16", due_date="2026-10-31", currency="JPY",
        lines=[("Green Tea Bulk 10kg (8% reduced)", "5", "4200", "0"), ("Shipping Cartons (10% standard)", "10", "850", "0")],
        tax_rate="0.10", t_number="T7010001008844",
    ))
    # Fix dual-rate tax exact values for inv_30: 8% on 21000 = 1680, 10% on 8500 = 850 -> total tax 2530, grand 32030
    specs[-1]["tax"] = "2530"
    specs[-1]["grand_total"] = "32030"
    specs[-1]["jp_tax_8_base"] = "21000"
    specs[-1]["jp_tax_8_amount"] = "1680"
    specs[-1]["jp_tax_10_base"] = "8500"
    specs[-1]["jp_tax_10_amount"] = "850"
    specs[-1]["extra_visual_note"] = "8% Reduced Base: JPY 21,000 (Tax 1,680) | 10% Standard Base: JPY 8,500 (Tax 850)"

    specs.append(_make_standard_spec(
        31, slug="jp_qis_dual_rate_rounding_floor", region="JP",
        vendor_name="Kyoto Matcha Supply KK", invoice_number="JP-2026-003",
        invoice_date="2026-09-17", due_date="2026-10-31", currency="JPY",
        lines=[("Ceremonial Tea Tin (8% reduced)", "3", "1115", "0"), ("Gift Box Packaging (10% std)", "3", "415", "0")],
        tax_rate="0.10", t_number="T7000012050002",
    ))
    # 8% on 3345 = 267.6 -> floor 267; 10% on 1245 = 124.5 -> floor 124; total tax = 391, grand = 4981
    specs[-1]["tax"] = "391"
    specs[-1]["grand_total"] = "4981"
    specs[-1]["jp_tax_8_base"] = "3345"
    specs[-1]["jp_tax_8_amount"] = "267"
    specs[-1]["jp_tax_10_base"] = "1245"
    specs[-1]["jp_tax_10_amount"] = "124"
    specs[-1]["extra_visual_note"] = "QIS One-Rounding-Per-Rate (Floor): 8% Tax 267 + 10% Tax 124 = 391"

    specs.append(_make_standard_spec(
        32, slug="jp_qis_saas_retainer_jpy", region="JP",
        vendor_name="Shibuya Cloud Systems KK", invoice_number="JP-2026-004",
        invoice_date="2026-09-18", due_date="2026-10-31", currency="JPY",
        lines=[("Enterprise Plan (Monthly)", "1", "48000", "0"), ("Support Add-on", "1", "12000", "0")],
        tax_rate="0.10", t_number="T7010001008844",
    ))
    # Adversarial Trap 33: Fractional 0.5 JPY currency precision error!
    specs.append(_make_standard_spec(
        33, slug="jp_TRAP_half_yen_precision_error", region="JP",
        vendor_name="Nagoya Parts Co", invoice_number="JP-2026-901",
        invoice_date="2026-09-19", due_date="2026-10-31", currency="JPY",
        lines=[("Precision Washer", "3", "5555", "0")],
        tax_rate="0.10", t_number="T7000012050002",
        expected_verdict="NEEDS_REVIEW",
        expected_failure_codes=["R4_INVALID_CURRENCY_PRECISION"],
        adversarial_trap="jpy_half_yen_fractional_precision",
    ))
    specs[-1]["line_items"][0]["line_total"] = "16666.5"
    specs[-1]["subtotal"] = "16666.5"
    specs[-1]["tax"] = "1666.5"
    specs[-1]["grand_total"] = "18333"

    # Adversarial Trap 34: Malformed 12-digit T-Number (OCR dropped 1 digit)
    specs.append(_make_standard_spec(
        34, slug="jp_TRAP_malformed_12digit_t_number", region="JP",
        vendor_name="Fukuoka Trading KK", invoice_number="JP-2026-902",
        invoice_date="2026-09-20", due_date="2026-10-31", currency="JPY",
        lines=[("Logistics Consulting", "1", "25000", "0")],
        tax_rate="0.10", t_number="T700001205000",  # 12 digits!
        expected_verdict="NEEDS_REVIEW",
        expected_failure_codes=["JP_NTA_INVALID_FORMAT"],
        adversarial_trap="malformed_12digit_jp_t_number",
    ))

    # === 35-40: Universal Accounting Red-Team Traps ===
    # Trap 35: $0.01 line math mismatch (qty * unit_price != line_total)
    specs.append(_make_standard_spec(
        35, slug="trap_01cent_line_math_error", region="US",
        vendor_name="RedTeam Freight LLC", invoice_number="RT-2026-01",
        invoice_date="2026-09-21", due_date="2026-10-21", currency="USD",
        lines=[("Air cargo surcharge", "3", "100.00", "0"), ("Fuel levy", "1", "50.00", "0")],
        tax_rate="0.00",
        expected_verdict="NEEDS_REVIEW",
        expected_failure_codes=["R1_LINE_MATH_MISMATCH"],
        adversarial_trap="one_cent_line_math_mismatch",
    ))
    specs[-1]["line_items"][0]["line_total"] = "300.01"
    specs[-1]["subtotal"] = "350.01"
    specs[-1]["grand_total"] = "350.01"

    # Trap 36: $0.01 grand total closure error (subtotal + tax != grand_total)
    specs.append(_make_standard_spec(
        36, slug="trap_01cent_grand_total_mismatch", region="US",
        vendor_name="RedTeam Office Corp", invoice_number="RT-2026-02",
        invoice_date="2026-09-22", due_date="2026-10-22", currency="USD",
        lines=[("Paper reams case", "10", "42.00", "0")],
        tax_rate="0.08",
        expected_verdict="NEEDS_REVIEW",
        expected_failure_codes=["R3_GRAND_TOTAL_MISMATCH"],
        adversarial_trap="one_cent_grand_total_mismatch",
    ))
    specs[-1]["grand_total"] = "453.61"  # exact is 453.60

    # Trap 37: Subtotal != sum(line_items) (missed line item hallucination)
    specs.append(_make_standard_spec(
        37, slug="trap_subtotal_mismatch_dropped_line", region="US",
        vendor_name="RedTeam Hardware Inc", invoice_number="RT-2026-03",
        invoice_date="2026-09-23", due_date="2026-10-23", currency="USD",
        lines=[("Router Pro", "2", "150.00", "0")],
        tax_rate="0.10",
        expected_verdict="NEEDS_REVIEW",
        expected_failure_codes=["R2_SUBTOTAL_MISMATCH"],
        adversarial_trap="subtotal_mismatch_skipped_line",
    ))
    specs[-1]["subtotal"] = "400.00"
    specs[-1]["tax"] = "40.00"
    specs[-1]["grand_total"] = "440.00"

    # Trap 38: Exact duplicate of Invoice #01 (R5 cross-invoice deduplication)
    specs.append(_make_standard_spec(
        38, slug="trap_exact_duplicate_of_01", region="US",
        vendor_name="Northwind Logistics LLC", invoice_number="000412",
        invoice_date="2026-08-05", due_date="2026-09-04", currency="USD",
        lines=[("Warehouse pallet storage", "12", "45.00", "0"), ("Outbound freight handling", "4", "125.00", "0")],
        tax_rate="0.0825", shipping="35.00", discount="20.00",
        expected_verdict="DUPLICATE",
        expected_failure_codes=["R5_EXACT_DUPLICATE"],
        adversarial_trap="r5_exact_duplicate",
    ))

    # Trap 39: Same Vendor + Invoice Number as #02, conflicting Grand Total (R5 conflict)
    specs.append(_make_standard_spec(
        39, slug="trap_same_invno_conflicting_amount", region="US",
        vendor_name="Cascade Cloud Hosting Inc", invoice_number="CCH-2026-109",
        invoice_date="2026-08-10", due_date="2026-08-25", currency="USD",
        lines=[("Compute hours (cluster A)", "15", "8.00", "0"), ("Managed Postgres storage TB", "2.5", "110.00", "0")],
        tax_rate="0.00", other_charges="15.00",
        expected_verdict="NEEDS_REVIEW",
        expected_failure_codes=["R5_INVOICE_NUMBER_CONFLICT"],
        adversarial_trap="r5_invoice_number_amount_conflict",
    ))

    # Trap 40: Packing List (no prices -> must be rejected as unsupported document type)
    specs.append(_make_standard_spec(
        40, slug="trap_packing_list_no_prices", region="US",
        vendor_name="Global Fulfillment Warehouse", invoice_number="PL-2026-778",
        invoice_date="2026-09-25", due_date=None, currency="USD",
        lines=[("Carton A - Glass Bottles 24pk", "10", "0.00", "0"), ("Carton B - Caps 500pk", "4", "0.00", "0")],
        tax_rate="0.00", document_type="packing_list", visual_banner="PACKING LIST (NO COMMERCIAL VALUE)",
        expected_verdict="NEEDS_REVIEW",
        expected_failure_codes=["R4_UNSUPPORTED_DOCUMENT_TYPE"],
        adversarial_trap="packing_list_unsupported_doc_type",
    ))

    assert len(specs) == 40, f"Expected 40 specs, got {len(specs)}"
    return specs


def main() -> int:
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    GT_DIR.mkdir(parents=True, exist_ok=True)

    specs = build_40_specs()
    manifest_records: list[dict[str, Any]] = []

    for spec in specs:
        embedded_xml: tuple[str, bytes, str] | None = None
        if spec.get("embedded_xml_name"):
            xml_bytes = _build_cii_xml(
                spec,
                profile=spec["embedded_xml_profile"],
                include_lines=spec.get("embedded_xml_include_lines", True),
            )
            embedded_xml = (
                spec["embedded_xml_name"],
                xml_bytes,
                spec.get("af_relationship", "Data"),
            )

        pages_ops = _render_invoice_pages(spec)
        pdf_bytes = _build_pdf(pages_ops, embedded_xml=embedded_xml)
        out_path = PDF_DIR / spec["filename"]
        out_path.write_bytes(pdf_bytes)

        manifest_records.append(
            {
                "id": spec["id"],
                "filename": spec["filename"],
                "sha256": hashlib.sha256(pdf_bytes).hexdigest(),
                "page_count": len(pages_ops),
                "region": spec["region"],
                "has_embedded_xml": embedded_xml is not None,
                "embedded_xml_profile": spec.get("embedded_xml_profile"),
                "embedded_xml_has_lines": bool(spec.get("embedded_xml_include_lines", True)) if embedded_xml else False,
                "expected_verdict": spec["expected_verdict"],
                "expected_failure_codes": spec["expected_failure_codes"],
                "adversarial_trap": spec["adversarial_trap"],
                "t_number": spec.get("t_number"),
                "ground_truth": {
                    "document_type": spec["document_type"],
                    "tax_mode": spec["tax_mode"],
                    "vendor_name": spec["vendor_name"],
                    "invoice_number": spec["invoice_number"],
                    "invoice_date": spec["invoice_date"],
                    "due_date": spec["due_date"],
                    "currency": spec["currency"],
                    "subtotal": spec["subtotal"],
                    "tax": spec["tax"],
                    "shipping": spec["shipping"],
                    "other_charges": spec["other_charges"],
                    "discount": spec["discount"],
                    "grand_total": spec["grand_total"],
                    "line_items": [
                        {k: v for k, v in item.items() if k != "xml_basis_qty"}
                        for item in spec["line_items"]
                    ],
                },
            }
        )

    manifest = {
        "benchmark_name": "invoice-ocr-sheets-benchmark-40",
        "version": "1.0.0",
        "license": "MIT",
        "maintainer": "InvoiceImport for Google Sheets (OneSmallIf Software LLC)",
        "total_invoices": len(manifest_records),
        "verified_expected_count": sum(1 for r in manifest_records if r["expected_verdict"] == "VERIFIED"),
        "traps_expected_count": sum(1 for r in manifest_records if r["expected_verdict"] != "VERIFIED"),
        "embedded_xml_count": sum(1 for r in manifest_records if r["has_embedded_xml"]),
        "invoices": manifest_records,
    }
    (GT_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"Generated {len(manifest_records)} synthetic PDFs in {PDF_DIR} "
        f"({manifest['verified_expected_count']} VERIFIED, {manifest['traps_expected_count']} adversarial traps, "
        f"{manifest['embedded_xml_count']} embedded ZUGFeRD/Factur-X XMLs)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
