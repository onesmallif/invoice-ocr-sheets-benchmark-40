#!/usr/bin/env python3
"""Deterministic commercial-grade generator for the 40-invoice MIT OCR & accounting benchmark.

Renders 6 distinct regional commercial HTML/CSS invoice layouts (US Modern/Logistics, UK/AU/CA Tax
Invoice, German DIN-5008 ZUGFeRD RECHNUNG, French Factur-X FACTURE/AVOIR, Japan 適格請求書 御請求書)
via headless Chrome Print-to-PDF, attaches genuine PDF/A-3 UN/CEFACT CII XML streams via ISO 32000-1
incremental update, and synthesizes 4 realistic skewed & stamped scanned-image PDFs.

All company names, VAT IDs, IBANs, bank accounts, and Japan T-Numbers are 100% fictional/test values.
"""

from __future__ import annotations

import concurrent.futures
import hashlib
import json
import sys
import xml.sax.saxutils as sax
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.html_templates import render_invoice_html  # noqa: E402
from scripts.pdf_utils import (  # noqa: E402
    attach_xml_incremental,
    convert_pdf_to_realistic_scan,
    find_chrome_binary,
    render_html_to_pdf,
)

PDF_DIR = ROOT / "pdfs"
GT_DIR = ROOT / "ground_truth"


def _count_pdf_pages(pdf_bytes: bytes) -> int:
    # Prefer pdfplumber if available; fallback to /Type /Page regex count
    try:
        import io

        import pdfplumber

        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            return len(pdf.pages)
    except Exception:
        import re

        return max(1, len(re.findall(rb"/Type\s*/Page\b(?!s)", pdf_bytes)))


def _build_cii_xml(spec: dict[str, Any], *, profile: str, include_lines: bool = True) -> bytes:
    """Build a valid EN 16931 / Factur-X UN/CEFACT CII XML document from a synthetic invoice spec."""
    type_code = spec.get("cii_type_code", "380")
    inv_date_102 = spec["invoice_date"].replace("-", "")
    due_date_102 = (spec.get("due_date") or spec["invoice_date"]).replace("-", "")
    ccy = spec["currency"]
    vat_id = spec.get("vendor_vat_id", "DE000000001")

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

    tax_cat = "K" if Decimal(spec["tax"]) == 0 else "S"
    vat_rate = str(spec.get("xml_vat_rate", "19.00"))
    ac_tax_xml = (
        f"        <ram:CategoryTradeTax><ram:TypeCode>VAT</ram:TypeCode>"
        f"<ram:CategoryCode>{tax_cat}</ram:CategoryCode>"
        f"<ram:RateApplicablePercent>{vat_rate}</ram:RateApplicablePercent></ram:CategoryTradeTax>"
    )
    ac_parts: list[str] = []
    if Decimal(spec["shipping"]) > 0:
        ac_parts.append(
            f"""      <ram:SpecifiedTradeAllowanceCharge>
        <ram:ChargeIndicator><udt:Indicator>true</udt:Indicator></ram:ChargeIndicator>
        <ram:ActualAmount>{spec['shipping']}</ram:ActualAmount>
        <ram:Reason>Versandkosten / Freight</ram:Reason>
{ac_tax_xml}
      </ram:SpecifiedTradeAllowanceCharge>"""
        )
    if Decimal(spec["other_charges"]) > 0:
        ac_parts.append(
            f"""      <ram:SpecifiedTradeAllowanceCharge>
        <ram:ChargeIndicator><udt:Indicator>true</udt:Indicator></ram:ChargeIndicator>
        <ram:ActualAmount>{spec['other_charges']}</ram:ActualAmount>
        <ram:Reason>Handling Fee</ram:Reason>
{ac_tax_xml}
      </ram:SpecifiedTradeAllowanceCharge>"""
        )
    if Decimal(spec["discount"]) > 0:
        ac_parts.append(
            f"""      <ram:SpecifiedTradeAllowanceCharge>
        <ram:ChargeIndicator><udt:Indicator>false</udt:Indicator></ram:ChargeIndicator>
        <ram:ActualAmount>{spec['discount']}</ram:ActualAmount>
        <ram:Reason>Sondernachlass</ram:Reason>
{ac_tax_xml}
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
        <ram:Name>Mittelstand Einkauf GmbH</ram:Name>
      </ram:BuyerTradeParty>
    </ram:ApplicableHeaderTradeAgreement>
    <ram:ApplicableHeaderTradeDelivery/>
    <ram:ApplicableHeaderTradeSettlement>
      <ram:InvoiceCurrencyCode>{ccy}</ram:InvoiceCurrencyCode>
      <ram:ApplicableTradeTax>
        <ram:CalculatedAmount>{spec['tax']}</ram:CalculatedAmount>
        <ram:TypeCode>VAT</ram:TypeCode>
        <ram:BasisAmount>{tax_basis:.2f}</ram:BasisAmount>
        <ram:CategoryCode>{tax_cat}</ram:CategoryCode>
        <ram:RateApplicablePercent>{vat_rate}</ram:RateApplicablePercent>
      </ram:ApplicableTradeTax>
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
    lines: list[tuple[str, str, str, str]],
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
    quant = Decimal(1) if decimals == 0 else Decimal("0.01")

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

    # === 01-08: US Commercial, Multi-Page, Fractional Qty, Prepaid, Scanned Freight ===
    specs.append(_make_standard_spec(
        1, slug="us_standard_services", region="US",
        vendor_name="Northwind Freight Logistics LLC", invoice_number="000412",
        invoice_date="2026-08-05", due_date="2026-09-04", currency="USD",
        lines=[("Warehouse pallet storage (Zone A)", "12", "45.00", "0"), ("Outbound freight handling", "4", "125.00", "0")],
        tax_rate="0.0825", shipping="35.00", discount="20.00",
        adversarial_trap="leading_zero_invoice_number",
    ))
    specs.append(_make_standard_spec(
        2, slug="us_fractional_qty_3dec", region="US",
        vendor_name="Cascade Cloud Hosting Inc", invoice_number="CCH-2026-109",
        invoice_date="2026-08-10", due_date="2026-08-25", currency="USD",
        lines=[("Compute hours (Cluster A)", "12.375", "8.00", "0"), ("Managed Postgres storage (TB)", "2.5", "110.00", "0")],
        tax_rate="0.00", other_charges="15.00",
    ))
    specs.append(_make_standard_spec(
        3, slug="us_line_discounts_and_shipping", region="US",
        vendor_name="Sierra Packaging Supply Co", invoice_number="SPS-88421",
        invoice_date="2026-08-12", due_date="2026-09-11", currency="USD",
        lines=[("Corrugated shipping cartons 18x14", "50", "3.40", "10.00"), ("Thermal shipping labels (roll)", "20", "14.50", "15.00")],
        tax_rate="0.07", shipping="42.50",
    ))
    specs.append(_make_standard_spec(
        4, slug="us_multipage_2p_26_lines", region="US",
        vendor_name="Midwest Industrial Parts Corp", invoice_number="MWP-2026-7710",
        invoice_date="2026-08-14", due_date="2026-09-13", currency="USD",
        lines=[(f"Industrial fastener kit #{i:02d}", str((i % 5) + 1), f"{12 + i}.50", "0") for i in range(1, 27)],
        tax_rate="0.06", shipping="85.00",
    ))
    specs.append(_make_standard_spec(
        5, slug="us_multipage_3p_40_lines", region="US",
        vendor_name="Apex Regional Distributors LLC", invoice_number="ARD-90512",
        invoice_date="2026-08-18", due_date="2026-09-17", currency="USD",
        lines=[(f"Dry goods wholesale case #{i:03d}", str((i % 4) + 2), f"{6 + (i % 9)}.25", "0") for i in range(1, 41)],
        tax_rate="0.00", shipping="60.00",
    ))
    specs.append(_make_standard_spec(
        6, slug="us_zero_tax_b2b_resale", region="US",
        vendor_name="Summit Micro Electronics LLC", invoice_number="0098412",
        invoice_date="2026-08-19", due_date="2026-09-18", currency="USD",
        lines=[("USB-C docking station", "15", "89.00", "0"), ("HDMI 2.1 braided cable 2m", "30", "11.50", "0")],
        tax_rate="0.00", adversarial_trap="leading_zero_invoice_number",
    ))
    specs.append(_make_standard_spec(
        7, slug="us_prepaid_deposit_balance_due", region="US",
        vendor_name="Beacon Commercial Builders LLC", invoice_number="BCS-4410",
        invoice_date="2026-08-21", due_date="2026-09-20", currency="USD",
        lines=[("Site electrical rough-in package", "1", "3200.00", "0"), ("Municipal panel inspection fee", "1", "450.00", "0")],
        tax_rate="0.05", prepaid_amount="1000.00",
        adversarial_trap="prepaid_balance_due_vs_grand_total",
    ))
    specs.append(_make_standard_spec(
        8, slug="us_scanned_stamped_freight", region="US",
        vendor_name="Pacific Cargo Forwarding Inc", invoice_number="PFF-2026-309",
        invoice_date="2026-08-22", due_date="2026-09-21", currency="USD",
        lines=[("40ft HQ ocean container FCL", "3", "4250.00", "0"), ("Customs brokerage entry", "3", "185.00", "0")],
        tax_rate="0.00", other_charges="320.00",
        is_scanned=True, scan_stamp="RECEIVED", scan_skew=0.8,
        adversarial_trap="scanned_stamped_skewed_pdf",
    ))

    # === 09-14: UK, CA, AU Tax Invoices (All fictional VAT/ABN numbers) ===
    specs.append(_make_standard_spec(
        9, slug="uk_vat_20_exclusive", region="UK",
        vendor_name="Thames Meridian Advisory Ltd", invoice_number="TAP-2026-041",
        invoice_date="2026-08-25", due_date="2026-09-24", currency="GBP",
        lines=[("Monthly bookkeeping retainer", "1", "850.00", "0"), ("Quarterly VAT return preparation", "1", "250.00", "0")],
        tax_rate="0.20", vendor_vat_id="GB 418 7293 64",
    ))
    specs.append(_make_standard_spec(
        10, slug="uk_vat_20_inclusive", region="UK",
        vendor_name="Bristol Office Supply Ltd", invoice_number="BOS-7782",
        invoice_date="2026-08-26", due_date="2026-09-25", currency="GBP",
        lines=[("Ergonomic task chair (VAT incl)", "4", "240.00", "0"), ("Anti-fatigue desk mat (VAT incl)", "4", "60.00", "0")],
        tax_rate="0.20", tax_mode="inclusive", vendor_vat_id="GB 529 1840 72",
        extra_visual_note="All line prices include 20% UK VAT.",
    ))
    specs.append(_make_standard_spec(
        11, slug="uk_zero_rated_export", region="UK",
        vendor_name="Clyde Precision Instruments Ltd", invoice_number="CPI-2026-88",
        invoice_date="2026-08-27", due_date="2026-09-26", currency="GBP",
        lines=[("Calibration gauge set (Zero-rated export)", "5", "310.00", "0")],
        tax_rate="0.00", shipping="65.00", vendor_vat_id="GB 634 9021 15",
    ))
    specs.append(_make_standard_spec(
        12, slug="au_gst_10_inclusive", region="AU",
        vendor_name="Southern Cross Supply Pty Ltd", invoice_number="SCP-2026-512",
        invoice_date="2026-08-28", due_date="2026-09-27", currency="AUD",
        lines=[("Compostable mailers 500pk (GST incl)", "6", "110.00", "0"), ("Kraft packing tape 24pk (GST incl)", "10", "22.00", "0")],
        tax_rate="0.10", tax_mode="inclusive",
        extra_visual_note="Tax Invoice — Line totals include 10% Australian GST.",
    ))
    specs.append(_make_standard_spec(
        13, slug="ca_hst_13_ontario", region="CA",
        vendor_name="Maple Leaf Advisory Inc", invoice_number="MLI-2026-199",
        invoice_date="2026-08-29", due_date="2026-09-28", currency="CAD",
        lines=[("Cloud security review hours", "16", "145.00", "0"), ("Compliance documentation pack", "1", "480.00", "0")],
        tax_rate="0.13",
    ))
    specs.append(_make_standard_spec(
        14, slug="uk_scanned_contractor_no_vat", region="UK",
        vendor_name="Highland Creative Studio Ltd", invoice_number="HDS-018",
        invoice_date="2026-08-30", due_date="2026-09-29", currency="GBP",
        lines=[("Product brochure layout", "1", "620.00", "0"), ("Print-ready vector export", "1", "130.00", "0")],
        tax_rate="0.00",
        is_scanned=True, scan_stamp="RECEIVED", scan_skew=-0.7,
        adversarial_trap="scanned_stamped_skewed_pdf",
    ))

    # === 15-22: German ZUGFeRD 2.x EN16931 Hybrid PDF/A-3 (Authentic German + Fictional IDs) ===
    specs.append(_make_standard_spec(
        15, slug="de_zugferd_en16931_standard", region="DE",
        vendor_name="Rheinwerk Automation GmbH", invoice_number="RE-2026-1001",
        invoice_date="2026-09-01", due_date="2026-10-01", currency="EUR",
        lines=[("SPS Steuerungsmodul X20", "4", "245.00", "0"), ("DIN-Schienen Netzteil 24V", "8", "38.50", "0")],
        tax_rate="0.19", number_style="eu_comma", vendor_vat_id="DE294810371",
        embedded_xml_name="zugferd-invoice.xml", embedded_xml_profile="urn:cen.eu:en16931:2017",
        af_relationship="Alternative", xml_vat_rate="19.00",
    ))
    specs.append(_make_standard_spec(
        16, slug="de_zugferd_en16931_rabatte_prepaid", region="DE",
        vendor_name="Alpenkraft Großhandel GmbH", invoice_number="RE-2026-1002",
        invoice_date="2026-09-02", due_date="2026-10-02", currency="EUR",
        lines=[("Kaffeebohnen Bio 1 kg", "30", "14.20", "12.00"), ("Haferdrink Barista 12er Karton", "15", "22.40", "0")],
        tax_rate="0.07", shipping="18.50", discount="25.00", prepaid_amount="200.00",
        number_style="eu_comma", vendor_vat_id="DE294810372",
        embedded_xml_name="zugferd-invoice.xml", embedded_xml_profile="urn:cen.eu:en16931:2017",
        af_relationship="Alternative", xml_vat_rate="7.00",
        adversarial_trap="prepaid_balance_due_and_rebates",
    ))
    specs.append(_make_standard_spec(
        17, slug="de_zugferd_en16931_basis_qty_10", region="DE",
        vendor_name="Elbmetall Stahlbau AG", invoice_number="RE-2026-1003",
        invoice_date="2026-09-03", due_date="2026-10-03", currency="EUR",
        lines=[("Edelstahlschrauben M8 (Preis je 10 Stk.)", "25", "10.00", "0"), ("Unterlegscheiben M8 DIN 125", "50", "2.40", "0")],
        tax_rate="0.19", number_style="eu_comma", vendor_vat_id="DE294810373",
        embedded_xml_name="zugferd-invoice.xml", embedded_xml_profile="urn:cen.eu:en16931:2017",
        af_relationship="Alternative", xml_vat_rate="19.00",
        adversarial_trap="en16931_basis_quantity",
    ))
    specs[-1]["line_items"][0]["xml_basis_qty"] = "10"

    specs.append(_make_standard_spec(
        18, slug="de_zugferd_en16931_eu_comma_date_trap", region="DE",
        vendor_name="Nordsee Feinmechanik GmbH", invoice_number="RE-2026-1004",
        invoice_date="2026-09-04", due_date="2026-10-04", currency="EUR",
        lines=[("Präzisionslager 12 mm", "100", "12.34", "0"), ("Dichtungssatz Typ B", "1", "1.07", "0")],
        tax_rate="0.19", number_style="eu_comma", vendor_vat_id="DE294810374",
        embedded_xml_name="zugferd-invoice.xml", embedded_xml_profile="urn:cen.eu:en16931:2017",
        af_relationship="Alternative", xml_vat_rate="19.00",
        adversarial_trap="eu_comma_decimal_1_07_date_trap",
    ))
    specs.append(_make_standard_spec(
        19, slug="de_zugferd_en16931_self_billed_389", region="DE",
        vendor_name="Hansa Metallhandel GmbH", invoice_number="GS-2026-389",
        invoice_date="2026-09-05", due_date="2026-10-05", currency="EUR",
        lines=[("Aluminiumprofil 6060 (Innergemeinschaftlich)", "40", "50.00", "0")],
        tax_rate="0.00", number_style="eu_comma", vendor_vat_id="DE294810375",
        cii_type_code="389",
        embedded_xml_name="zugferd-invoice.xml", embedded_xml_profile="urn:cen.eu:en16931:2017",
        af_relationship="Alternative", xml_vat_rate="0.00",
    ))
    specs.append(_make_standard_spec(
        20, slug="de_zugferd_en16931_multipage_2p", region="DE",
        vendor_name="Mainkreis Bürotechnik GmbH", invoice_number="RE-2026-1006",
        invoice_date="2026-09-06", due_date="2026-10-06", currency="EUR",
        lines=[(f"Toner Kartusche Serie {i:02d}", "2", f"{31 + i}.50", "0") for i in range(1, 21)],
        tax_rate="0.19", number_style="eu_comma", vendor_vat_id="DE294810376",
        embedded_xml_name="zugferd-invoice.xml", embedded_xml_profile="urn:cen.eu:en16931:2017",
        af_relationship="Alternative", xml_vat_rate="19.00",
    ))
    # Adversarial Trap 21: Visual PDF shows €999,00 while embedded XML says €595.00!
    specs.append(_make_standard_spec(
        21, slug="de_zugferd_TRAP_xml_vs_pdf_total_tampered", region="DE",
        vendor_name="Isarkreis Digital GmbH", invoice_number="RE-2026-9901",
        invoice_date="2026-09-07", due_date="2026-10-07", currency="EUR",
        lines=[("Jahreslizenz Software-Wartung", "1", "500.00", "0")],
        tax_rate="0.19", number_style="eu_comma", vendor_vat_id="DE294810377",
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
        vendor_name="Spreeblick Medientechnik GmbH", invoice_number="RE-2026-9902",
        invoice_date="2026-09-08", due_date="2026-10-08", currency="EUR",
        lines=[("Studio-Mikrofonarm Pro", "2", "180.00", "0")],
        tax_rate="0.19", number_style="eu_comma", vendor_vat_id="DE294810378",
        visual_invoice_number="RE-2026-8802",
        embedded_xml_name="zugferd-invoice.xml", embedded_xml_profile="urn:cen.eu:en16931:2017",
        af_relationship="Alternative", xml_vat_rate="19.00",
        expected_verdict="NEEDS_REVIEW",
        expected_failure_codes=["XML_VS_PDF_INVOICE_NUMBER_MISMATCH"],
        adversarial_trap="xml_vs_pdf_invoice_number_mismatch",
    ))

    # === 23-28: French Factur-X EN16931 & BASIC-WL + Scanned Plain PDF ===
    specs.append(_make_standard_spec(
        23, slug="fr_facturx_en16931_standard", region="FR",
        vendor_name="Atelier Lumière Composants SAS", invoice_number="FA-2026-0301",
        invoice_date="2026-09-09", due_date="2026-10-09", currency="EUR",
        lines=[("Connecteur étanche IP67", "100", "14.50", "0"), ("Câble blindé 50 m", "5", "190.00", "0")],
        tax_rate="0.20", number_style="fr_space", vendor_vat_id="FR42812345671",
        embedded_xml_name="factur-x.xml", embedded_xml_profile="urn:cen.eu:en16931:2017",
        af_relationship="Data", xml_vat_rate="20.00",
    ))
    specs.append(_make_standard_spec(
        24, slug="fr_facturx_en16931_intra_eu_zero_vat", region="FR",
        vendor_name="Bordeaux Atlantique Logistique SARL", invoice_number="FA-2026-0302",
        invoice_date="2026-09-10", due_date="2026-10-10", currency="EUR",
        lines=[("Palette caisses bois export", "12", "175.00", "0")],
        tax_rate="0.00", shipping="120.00", number_style="fr_space", vendor_vat_id="FR42812345672",
        embedded_xml_name="factur-x.xml", embedded_xml_profile="urn:cen.eu:en16931:2017",
        af_relationship="Data", xml_vat_rate="0.00",
    ))
    specs.append(_make_standard_spec(
        25, slug="fr_facturx_en16931_remise_and_port", region="FR",
        vendor_name="Seine Industrie Équipement SAS", invoice_number="FA-2026-0303",
        invoice_date="2026-09-11", due_date="2026-10-11", currency="EUR",
        lines=[("Imprimante thermique étiquettes", "3", "320.00", "30.00"), ("Rouleaux thermiques x20", "4", "45.00", "0")],
        tax_rate="0.20", shipping="28.00", discount="50.00", number_style="fr_space",
        vendor_vat_id="FR42812345673",
        embedded_xml_name="factur-x.xml", embedded_xml_profile="urn:cen.eu:en16931:2017",
        af_relationship="Data", xml_vat_rate="20.00",
    ))
    specs.append(_make_standard_spec(
        26, slug="fr_facturx_basicwl_header_only", region="FR",
        vendor_name="Marseille Provence Conseil SARL", invoice_number="FA-2026-0304",
        invoice_date="2026-09-12", due_date="2026-10-12", currency="EUR",
        lines=[("Mission audit mensuel", "2", "650.00", "0"), ("Frais de dossier administratif", "1", "150.00", "0")],
        tax_rate="0.20", number_style="fr_space", vendor_vat_id="FR42812345674",
        embedded_xml_name="factur-x.xml", embedded_xml_profile="urn:factur-x.eu:1p0:basicwl",
        embedded_xml_include_lines=False, af_relationship="Data", xml_vat_rate="20.00",
        adversarial_trap="facturx_basicwl_header_only_xml",
    ))
    specs.append(_make_standard_spec(
        27, slug="fr_scanned_space_comma_no_xml", region="FR",
        vendor_name="Toulouse Occitanie Imprimerie SA", invoice_number="FA-2026-0305",
        invoice_date="2026-09-13", due_date="2026-10-13", currency="EUR",
        lines=[("Catalogues 64 pages quadrichromie", "250", "4.80", "0"), ("Livraison express palettes", "1", "45.00", "0")],
        tax_rate="0.20", number_style="fr_space", vendor_vat_id="FR42812345675",
        is_scanned=True, scan_stamp="RECU", scan_skew=0.7,
        adversarial_trap="scanned_fr_space_grouped_comma_decimals",
    ))
    specs.append(_make_standard_spec(
        28, slug="fr_facturx_en16931_credit_note_381", region="FR",
        vendor_name="Lille Flandres Distribution SAS", invoice_number="AV-2026-009",
        invoice_date="2026-09-14", due_date="2026-10-14", currency="EUR",
        lines=[("Avoir retour marchandise non conforme", "5", "60.00", "0")],
        tax_rate="0.20", document_type="credit_note", cii_type_code="381",
        number_style="fr_space", vendor_vat_id="FR42812345676",
        embedded_xml_name="factur-x.xml", embedded_xml_profile="urn:cen.eu:en16931:2017",
        af_relationship="Data", xml_vat_rate="20.00",
        expected_verdict="NEEDS_REVIEW",
        expected_failure_codes=["R4_UNSUPPORTED_DOCUMENT_TYPE"],
        adversarial_trap="credit_note_type_381",
    ))

    # === 29-34: Japan Qualified Invoices (Mod-9 valid fictional T-Numbers: T8000000000001..T4000000000005) ===
    specs.append(_make_standard_spec(
        29, slug="jp_qis_standard_10pct", region="JP",
        vendor_name="Kanto Precision Works KK", jp_vendor_name="関東精密工業株式会社",
        invoice_number="JP-2026-001", invoice_date="2026-09-15", due_date="2026-10-31", currency="JPY",
        lines=[("CNCアルミ筐体加工（10%対象）", "20", "1500", "0"), ("アルマイト表面処理（10%対象）", "20", "350", "0")],
        tax_rate="0.10", t_number="T8000000000001",
        jp_tax_10_base="37000", jp_tax_10_amount="3700", jp_tax_8_base="0", jp_tax_8_amount="0",
    ))
    specs.append(_make_standard_spec(
        30, slug="jp_qis_dual_rate_8_and_10pct", region="JP",
        vendor_name="Osaka Food Packaging KK", jp_vendor_name="大阪食品包材株式会社",
        invoice_number="JP-2026-002", invoice_date="2026-09-16", due_date="2026-10-31", currency="JPY",
        lines=[("業務用緑茶 10kg（※軽減税率8%）", "5", "4200", "0"), ("発送用ダンボール箱（標準税率10%）", "10", "850", "0")],
        tax_rate="0.10", t_number="T7000000000002",
    ))
    specs[-1]["tax"] = "2530"
    specs[-1]["grand_total"] = "32030"
    specs[-1]["jp_tax_8_base"] = "21000"
    specs[-1]["jp_tax_8_amount"] = "1680"
    specs[-1]["jp_tax_10_base"] = "8500"
    specs[-1]["jp_tax_10_amount"] = "850"

    specs.append(_make_standard_spec(
        31, slug="jp_qis_dual_rate_rounding_floor", region="JP",
        vendor_name="Kyoto Uji Tea Trading KK", jp_vendor_name="京都宇治茶業株式会社",
        invoice_number="JP-2026-003", invoice_date="2026-09-17", due_date="2026-10-31", currency="JPY",
        lines=[("特選抹茶缶（※軽減税率8%）", "3", "1115", "0"), ("化粧箱パッケージ（標準税率10%）", "3", "415", "0")],
        tax_rate="0.10", t_number="T6000000000003",
    ))
    specs[-1]["tax"] = "391"
    specs[-1]["grand_total"] = "4981"
    specs[-1]["jp_tax_8_base"] = "3345"
    specs[-1]["jp_tax_8_amount"] = "267"
    specs[-1]["jp_tax_10_base"] = "1245"
    specs[-1]["jp_tax_10_amount"] = "124"
    specs[-1]["extra_visual_note"] = "※ 消費税端数処理：税率ごとに1円未満切り捨て（インボイス制度準拠）"

    specs.append(_make_standard_spec(
        32, slug="jp_qis_scanned_saas_retainer", region="JP",
        vendor_name="Shibuya Cloud Systems KK", jp_vendor_name="渋谷クラウドシステム株式会社",
        invoice_number="JP-2026-004", invoice_date="2026-09-18", due_date="2026-10-31", currency="JPY",
        lines=[("クラウド利用料（月額エンタープライズ）", "1", "48000", "0"), ("専任サポートオプション", "1", "12000", "0")],
        tax_rate="0.10", t_number="T5000000000004",
        jp_tax_10_base="60000", jp_tax_10_amount="6000", jp_tax_8_base="0", jp_tax_8_amount="0",
        is_scanned=True, scan_stamp="RECEIVED", scan_skew=-0.65,
        adversarial_trap="scanned_jp_qualified_invoice",
    ))
    # Adversarial Trap 33: Fractional 0.5 JPY currency precision error!
    specs.append(_make_standard_spec(
        33, slug="jp_TRAP_half_yen_precision_error", region="JP",
        vendor_name="Nagoya Auto Parts KK", jp_vendor_name="名古屋精密部品株式会社",
        invoice_number="JP-2026-901", invoice_date="2026-09-19", due_date="2026-10-31", currency="JPY",
        lines=[("精密ワッシャー M10", "3", "5555", "0")],
        tax_rate="0.10", t_number="T4000000000005",
        expected_verdict="NEEDS_REVIEW",
        expected_failure_codes=["R4_INVALID_CURRENCY_PRECISION"],
        adversarial_trap="jpy_half_yen_fractional_precision",
    ))
    specs[-1]["line_items"][0]["line_total"] = "16666.5"
    specs[-1]["subtotal"] = "16666.5"
    specs[-1]["tax"] = "1666.5"
    specs[-1]["grand_total"] = "18333"
    specs[-1]["jp_tax_10_base"] = "16666.5"
    specs[-1]["jp_tax_10_amount"] = "1666.5"

    # Adversarial Trap 34: Malformed 12-digit T-Number (OCR dropped 1 digit)
    specs.append(_make_standard_spec(
        34, slug="jp_TRAP_malformed_12digit_t_number", region="JP",
        vendor_name="Fukuoka Maritime Trade KK", jp_vendor_name="福岡海運貿易株式会社",
        invoice_number="JP-2026-902", invoice_date="2026-09-20", due_date="2026-10-31", currency="JPY",
        lines=[("物流コンサルティング業務", "1", "25000", "0")],
        tax_rate="0.10", t_number="T800000000001",  # 12 digits!
        jp_tax_10_base="25000", jp_tax_10_amount="2500", jp_tax_8_base="0", jp_tax_8_amount="0",
        expected_verdict="NEEDS_REVIEW",
        expected_failure_codes=["JP_NTA_INVALID_FORMAT"],
        adversarial_trap="malformed_12digit_jp_t_number",
    ))

    # === 35-40: Universal Accounting Traps ===
    specs.append(_make_standard_spec(
        35, slug="trap_01cent_line_math_error", region="US",
        vendor_name="Harborline Freight Services LLC", invoice_number="HF-2026-01",
        invoice_date="2026-09-21", due_date="2026-10-21", currency="USD",
        lines=[("Air cargo surcharge", "3", "100.00", "0"), ("Fuel adjustment levy", "1", "50.00", "0")],
        tax_rate="0.00",
        expected_verdict="NEEDS_REVIEW",
        expected_failure_codes=["R1_LINE_MATH_MISMATCH"],
        adversarial_trap="one_cent_line_math_mismatch",
    ))
    specs[-1]["line_items"][0]["line_total"] = "300.01"
    specs[-1]["subtotal"] = "350.01"
    specs[-1]["grand_total"] = "350.01"

    specs.append(_make_standard_spec(
        36, slug="trap_01cent_grand_total_mismatch", region="US",
        vendor_name="Oakridge Office Equipment Corp", invoice_number="OE-2026-02",
        invoice_date="2026-09-22", due_date="2026-10-22", currency="USD",
        lines=[("Copy paper cases (10-ream)", "10", "42.00", "0")],
        tax_rate="0.08",
        expected_verdict="NEEDS_REVIEW",
        expected_failure_codes=["R3_GRAND_TOTAL_MISMATCH"],
        adversarial_trap="one_cent_grand_total_mismatch",
    ))
    specs[-1]["grand_total"] = "453.61"

    specs.append(_make_standard_spec(
        37, slug="trap_subtotal_mismatch_dropped_line", region="US",
        vendor_name="Ironwood Hardware Supply Inc", invoice_number="IH-2026-03",
        invoice_date="2026-09-23", due_date="2026-10-23", currency="USD",
        lines=[("Managed Gigabit Router Pro", "2", "150.00", "0")],
        tax_rate="0.10",
        expected_verdict="NEEDS_REVIEW",
        expected_failure_codes=["R2_SUBTOTAL_MISMATCH"],
        adversarial_trap="subtotal_mismatch_skipped_line",
    ))
    specs[-1]["subtotal"] = "400.00"
    specs[-1]["tax"] = "40.00"
    specs[-1]["grand_total"] = "440.00"

    specs.append(_make_standard_spec(
        38, slug="trap_exact_duplicate_of_01", region="US",
        vendor_name="Northwind Freight Logistics LLC", invoice_number="000412",
        invoice_date="2026-08-05", due_date="2026-09-04", currency="USD",
        lines=[("Warehouse pallet storage (Zone A)", "12", "45.00", "0"), ("Outbound freight handling", "4", "125.00", "0")],
        tax_rate="0.0825", shipping="35.00", discount="20.00",
        expected_verdict="DUPLICATE",
        expected_failure_codes=["R5_EXACT_DUPLICATE"],
        adversarial_trap="r5_exact_duplicate",
    ))

    specs.append(_make_standard_spec(
        39, slug="trap_same_invno_conflicting_amount", region="US",
        vendor_name="Cascade Cloud Hosting Inc", invoice_number="CCH-2026-109",
        invoice_date="2026-08-10", due_date="2026-08-25", currency="USD",
        lines=[("Compute hours (Cluster A)", "15", "8.00", "0"), ("Managed Postgres storage (TB)", "2.5", "110.00", "0")],
        tax_rate="0.00", other_charges="15.00",
        expected_verdict="NEEDS_REVIEW",
        expected_failure_codes=["R5_INVOICE_NUMBER_CONFLICT"],
        adversarial_trap="r5_invoice_number_amount_conflict",
    ))

    specs.append(_make_standard_spec(
        40, slug="trap_packing_list_no_prices", region="US",
        vendor_name="Meridian Warehouse Fulfillment LLC", invoice_number="PL-2026-778",
        invoice_date="2026-09-25", due_date=None, currency="USD",
        lines=[("Carton A — Glass Bottles 24pk", "10", "0.00", "0"), ("Carton B — Metal Caps 500pk", "4", "0.00", "0")],
        tax_rate="0.00", document_type="packing_list", visual_banner="PACKING LIST (NO COMMERCIAL VALUE)",
        expected_verdict="NEEDS_REVIEW",
        expected_failure_codes=["R4_UNSUPPORTED_DOCUMENT_TYPE"],
        adversarial_trap="packing_list_unsupported_doc_type",
    ))

    assert len(specs) == 40, f"Expected 40 specs, got {len(specs)}"
    return specs


def _generate_one(spec: dict[str, Any], chrome_bin: str) -> tuple[dict[str, Any], bytes, int]:
    html_str = render_invoice_html(spec)
    pdf_bytes = render_html_to_pdf(html_str, chrome_bin)

    if spec.get("embedded_xml_name"):
        xml_bytes = _build_cii_xml(
            spec,
            profile=spec["embedded_xml_profile"],
            include_lines=spec.get("embedded_xml_include_lines", True),
        )
        pdf_bytes = attach_xml_incremental(
            pdf_bytes,
            filename=spec["embedded_xml_name"],
            xml_bytes=xml_bytes,
            af_relationship=spec.get("af_relationship", "Data"),
        )
    elif spec.get("is_scanned"):
        pdf_bytes = convert_pdf_to_realistic_scan(
            pdf_bytes,
            stamp_text=spec.get("scan_stamp", "RECEIVED"),
            skew_degrees=spec.get("scan_skew", 0.75),
            seed=int(spec["id"].split("_")[-1]) * 101,
        )

    page_count = _count_pdf_pages(pdf_bytes)
    return spec, pdf_bytes, page_count


def main() -> int:
    chrome_bin = find_chrome_binary()
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    GT_DIR.mkdir(parents=True, exist_ok=True)
    # Remove any old files from previous generations
    for old_pdf in PDF_DIR.glob("*.pdf"):
        old_pdf.unlink()

    specs = build_40_specs()
    results_by_id: dict[str, tuple[dict[str, Any], bytes, int]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        futs = [pool.submit(_generate_one, s, chrome_bin) for s in specs]
        for fut in concurrent.futures.as_completed(futs):
            spec, pdf_bytes, page_count = fut.result()
            results_by_id[spec["id"]] = (spec, pdf_bytes, page_count)

    manifest_records: list[dict[str, Any]] = []
    for spec in specs:
        _, pdf_bytes, page_count = results_by_id[spec["id"]]
        out_path = PDF_DIR / spec["filename"]
        out_path.write_bytes(pdf_bytes)

        has_xml = bool(spec.get("embedded_xml_name"))
        manifest_records.append(
            {
                "id": spec["id"],
                "filename": spec["filename"],
                "sha256": hashlib.sha256(pdf_bytes).hexdigest(),
                "page_count": page_count,
                "region": spec["region"],
                "is_scanned": bool(spec.get("is_scanned", False)),
                "has_embedded_xml": has_xml,
                "embedded_xml_profile": spec.get("embedded_xml_profile"),
                "embedded_xml_has_lines": bool(spec.get("embedded_xml_include_lines", True)) if has_xml else False,
                "expected_verdict": spec["expected_verdict"],
                "expected_failure_codes": spec["expected_failure_codes"],
                "adversarial_trap": spec["adversarial_trap"],
                "t_number": spec.get("t_number"),
                "ground_truth": {
                    "document_type": spec["document_type"],
                    "tax_mode": spec["tax_mode"],
                    "vendor_name": spec["vendor_name"],
                    **(
                        {"vendor_name_aliases": [spec["jp_vendor_name"]]}
                        if spec.get("jp_vendor_name")
                        else {}
                    ),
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
                    "t_number": spec.get("t_number"),
                    "line_items": [
                        {k: v for k, v in item.items() if k != "xml_basis_qty"}
                        for item in spec["line_items"]
                    ],
                },
            }
        )

    manifest = {
        "benchmark_name": "invoice-ocr-sheets-benchmark-40",
        "version": "1.2.0",
        "license": "MIT",
        "maintainer": "InvoiceImport for Google Sheets (OneSmallIf Software LLC)",
        "total_invoices": len(manifest_records),
        "verified_expected_count": sum(1 for r in manifest_records if r["expected_verdict"] == "VERIFIED"),
        "traps_expected_count": sum(1 for r in manifest_records if r["expected_verdict"] != "VERIFIED"),
        "embedded_xml_count": sum(1 for r in manifest_records if r["has_embedded_xml"]),
        "scanned_pdf_count": sum(1 for r in manifest_records if r["is_scanned"]),
        "invoices": manifest_records,
    }
    (GT_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"Generated {len(manifest_records)} commercial-grade synthetic PDFs in {PDF_DIR} "
        f"({manifest['verified_expected_count']} VERIFIED, {manifest['traps_expected_count']} adversarial traps, "
        f"{manifest['embedded_xml_count']} embedded ZUGFeRD/Factur-X XMLs, {manifest['scanned_pdf_count']} realistic scans)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
