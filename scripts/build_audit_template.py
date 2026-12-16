#!/usr/bin/env python3
"""Generate a clean, formula-driven .xlsx Invoice Audit Template (zero external dependencies).

Produces ``templates/invoice-audit-template.xlsx`` compatible with both Google Sheets™
(File -> Import -> Upload) and Microsoft Excel, with 4 live worksheets:
  1. Invoices              — header ledger with live R1-R5 formula checks & Audit_Status
  2. Invoice_Line_Items    — line-item detail with Qty*Price-Discount = Line_Total verification
  3. Exception_Dashboard   — live COUNTIF KPI summary & month-end review checklist
  4. Cost_Calculator       — monthly bookkeeper cost comparison (Dext / AutoEntry vs shared page pools)
"""

from __future__ import annotations

import xml.sax.saxutils as sax
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUT_XLSX = ROOT / "templates" / "invoice-audit-template.xlsx"


def _col_letter(col_idx: int) -> str:
    res = ""
    n = col_idx
    while n > 0:
        n, rem = divmod(n - 1, 26)
        res = chr(65 + rem) + res
    return res


def _cell_xml(col_idx: int, row_idx: int, val: Any, style_id: int = 0) -> str:
    ref = f"{_col_letter(col_idx)}{row_idx}"
    s_attr = f' s="{style_id}"' if style_id else ""
    if val is None or val == "":
        return f'<c r="{ref}"{s_attr}/>'
    if isinstance(val, str) and val.startswith("="):
        expr = sax.escape(val[1:])
        return f'<c r="{ref}"{s_attr}><f>{expr}</f></c>'
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return f'<c r="{ref}"{s_attr}><v>{val}</v></c>'
    txt = sax.escape(str(val))
    return f'<c r="{ref}" t="inlineStr"{s_attr}><is><t>{txt}</t></is></c>'


def _sheet_xml(
    rows: list[list[tuple[Any, int]]],
    col_widths: list[float],
    *,
    freeze_row: int = 1,
    conditional_formatting_xml: str = "",
) -> str:
    cols_xml = "".join(
        f'<col min="{i}" max="{i}" width="{w}" customWidth="1"/>'
        for i, w in enumerate(col_widths, start=1)
    )
    rows_xml: list[str] = []
    for r_idx, row in enumerate(rows, start=1):
        cells = "".join(_cell_xml(c_idx, r_idx, val, style) for c_idx, (val, style) in enumerate(row, start=1))
        ht = ' ht="24" customHeight="1"' if r_idx == 1 else ""
        rows_xml.append(f'<row r="{r_idx}"{ht}>{cells}</row>')

    pane = (
        f'<sheetViews><sheetView workbookViewId="0">'
        f'<pane ySplit="{freeze_row}" topLeftCell="A{freeze_row + 1}" activePane="bottomLeft" state="frozen"/>'
        f"</sheetView></sheetViews>"
        if freeze_row > 0
        else '<sheetViews><sheetView workbookViewId="0"/></sheetViews>'
    )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f"{pane}"
        f"<cols>{cols_xml}</cols>"
        f"<sheetData>{''.join(rows_xml)}</sheetData>"
        f"{conditional_formatting_xml}"
        "</worksheet>"
    )


def _styles_xml() -> str:
    # Cell style IDs (cellXfs):
    # 0 = default body
    # 1 = dark navy bold header (white text)
    # 2 = bold title / section banner
    # 3 = currency / 2-dec numeric
    # 4 = soft highlight (inputs / editable cells)
    #
    # Differential formatting IDs (dxfs) for conditionalFormatting:
    # dxf 0 = Red Alert badge (#FCE8E6 bg, bold #A50E0E text)
    # dxf 1 = Amber Duplicate badge (#FEF3C7 bg, bold #92400E text)
    # dxf 2 = Green Verified/OK badge (#E6F4EA bg, bold #137333 text)
    # dxf 3 = Soft Rose full-row tint (#FFF1F2 bg, #881337 text)
    # dxf 4 = Soft Amber full-row tint (#FFFBEB bg, #78350F text)
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <fonts count="3">
    <font><sz val="10"/><color rgb="FF111827"/><name val="Calibri"/></font>
    <font><b/><sz val="10"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>
    <font><b/><sz val="11"/><color rgb="FF0F172A"/><name val="Calibri"/></font>
  </fonts>
  <fills count="4">
    <fill><patternFill patternType="none"/></fill>
    <fill><patternFill patternType="gray125"/></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FF1E3A8A"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFEFF6FF"/></patternFill></fill>
  </fills>
  <borders count="2">
    <border><left/><right/><top/><bottom/><diagonal/></border>
    <border>
      <left style="thin"><color rgb="FFD1D5DB"/></left>
      <right style="thin"><color rgb="FFD1D5DB"/></right>
      <top style="thin"><color rgb="FFD1D5DB"/></top>
      <bottom style="thin"><color rgb="FFD1D5DB"/></bottom>
    </border>
  </borders>
  <cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
  <cellXfs count="5">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0"/>
    <xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0"><alignment vertical="center"/></xf>
    <xf numFmtId="0" fontId="2" fillId="3" borderId="1" xfId="0"><alignment vertical="center"/></xf>
    <xf numFmtId="4" fontId="0" fillId="0" borderId="1" xfId="0"/>
    <xf numFmtId="0" fontId="0" fillId="3" borderId="1" xfId="0"/>
  </cellXfs>
  <dxfs count="5">
    <dxf><font><b/><color rgb="FFA50E0E"/></font><fill><patternFill patternType="solid"><fgColor rgb="FFFCE8E6"/><bgColor rgb="FFFCE8E6"/></patternFill></fill></dxf>
    <dxf><font><b/><color rgb="FF92400E"/></font><fill><patternFill patternType="solid"><fgColor rgb="FFFEF3C7"/><bgColor rgb="FFFEF3C7"/></patternFill></fill></dxf>
    <dxf><font><b/><color rgb="FF137333"/></font><fill><patternFill patternType="solid"><fgColor rgb="FFE6F4EA"/><bgColor rgb="FFE6F4EA"/></patternFill></fill></dxf>
    <dxf><font><color rgb="FF881337"/></font><fill><patternFill patternType="solid"><fgColor rgb="FFFFF1F2"/><bgColor rgb="FFFFF1F2"/></patternFill></fill></dxf>
    <dxf><font><color rgb="FF78350F"/></font><fill><patternFill patternType="solid"><fgColor rgb="FFFFFBEB"/><bgColor rgb="FFFFFBEB"/></patternFill></fill></dxf>
  </dxfs>
</styleSheet>"""


def build_workbook() -> None:
    # === Tab 1: Invoices ===
    inv_headers = [
        "Import_ID", "Vendor_Name", "Invoice_Number", "Invoice_Date", "Due_Date",
        "Currency", "Subtotal", "Tax", "Shipping", "Other_Charges", "Discount",
        "Grand_Total", "Tax_Mode", "JP_T_Number",
        "Check_Line_Sum", "Check_Grand_Total", "Check_Duplicate", "Check_JP_T_Num", "Audit_Status",
    ]
    inv_rows: list[list[tuple[Any, int]]] = [[(h, 1) for h in inv_headers]]

    sample_invoices = [
        ("IMP-001", "Northwind Test Logistics LLC", "000412", "2026-08-05", "2026-09-04", "USD", 1040.00, 87.04, 35.00, 0.00, 20.00, 1142.04, "exclusive", ""),
        ("IMP-002", "Alpenmuster Großhandel GmbH", "RE-2026-1002", "2026-09-02", "2026-10-02", "EUR", 750.00, 52.05, 18.50, 0.00, 25.00, 795.55, "exclusive", ""),
        ("IMP-003", "Osaka Sample Foods KK", "JP-2026-002", "2026-09-16", "2026-10-31", "JPY", 29500, 2530, 0, 0, 0, 32030, "exclusive", "T7000000000002"),
        # Deliberate $0.01 grand-total error (RedTeam inv_36): 420 + 33.60 = 453.60 != 453.61
        ("IMP-004", "RedTeam Example Office Corp", "RT-2026-02", "2026-09-22", "2026-10-22", "USD", 420.00, 33.60, 0.00, 0.00, 0.00, 453.61, "exclusive", ""),
        # Deliberate exact duplicate of IMP-001 (RedTeam inv_38)
        ("IMP-005", "Northwind Test Logistics LLC", "000412", "2026-08-05", "2026-09-04", "USD", 1040.00, 87.04, 35.00, 0.00, 20.00, 1142.04, "exclusive", ""),
        # Deliberate malformed 12-digit Japan T-Number (RedTeam inv_34)
        ("IMP-006", "Fukuoka Sample Trade KK", "JP-2026-902", "2026-09-20", "2026-10-31", "JPY", 25000, 2500, 0, 0, 0, 27500, "exclusive", "T800000000001"),
    ]

    for idx, row_vals in enumerate(sample_invoices, start=2):
        # Formulas (standard Excel + Google Sheets compatible — no Google-only functions inside .xlsx):
        # O (Check_Line_Sum): verifies every line item passes Line_Math_Check AND sum of lines matches Subtotal (+Tax if inclusive)
        f_line = (
            f'=IF(COUNTIF(Invoice_Line_Items!$A$2:$A$500,A{idx})=0,"NO_LINES",'
            f'IF(COUNTIFS(Invoice_Line_Items!$A$2:$A$500,A{idx},Invoice_Line_Items!$K$2:$K$500,"<>OK")>0,"LINE_MATH_ERR",'
            f'IF(ROUND(ABS(SUMIF(Invoice_Line_Items!$A$2:$A$500,A{idx},Invoice_Line_Items!$J$2:$J$500)'
            f'-IF(M{idx}="inclusive",G{idx}+H{idx},G{idx}))*100,0)=0,"OK","LINE_SUM_DRIFT")))'
        )
        # P (Check_Grand_Total): Subtotal + Tax + Shipping + Other - Discount == Grand_Total (exact 0-cent tolerance)
        f_grand = f'=IF(ROUND(ABS((G{idx}+H{idx}+I{idx}+J{idx}-K{idx})-L{idx})*100,0)=0,"OK","TOTAL_DRIFT")'
        # Q (Check_Duplicate): flags ONLY subsequent repeat entries (prior rows $2..current row) so the original stays VERIFIED!
        f_dup = (
            f'=IF(COUNTIFS($B$2:B{idx},B{idx},$C$2:C{idx},C{idx},$F$2:F{idx},F{idx},$L$2:L{idx},L{idx})>1,"DUPLICATE",'
            f'IF(COUNTIFS($B$2:B{idx},B{idx},$C$2:C{idx},C{idx})>1,"INV_NO_CONFLICT","OK"))'
        )
        # R (Check_JP_T_Num): if JP T-Number is provided, verifies starts with "T" + 13 digits (length 14, numeric tail)
        f_jp = (
            f'=IF(N{idx}="","N/A",'
            f'IF(AND(LEFT(N{idx},1)="T",LEN(N{idx})=14,ISNUMBER(VALUE(RIGHT(N{idx},13)))),"FORMAT_OK","BAD_T_NUMBER"))'
        )
        # S (Audit_Status): unified status roll-up (explicitly requires 0 line-item math errors!)
        f_status = (
            f'=IF(Q{idx}="DUPLICATE","DUPLICATE",'
            f'IF(AND(O{idx}="OK",P{idx}="OK",Q{idx}="OK",OR(R{idx}="N/A",R{idx}="FORMAT_OK"),'
            f'COUNTIFS(Invoice_Line_Items!$A$2:$A$500,A{idx},Invoice_Line_Items!$K$2:$K$500,"<>OK")=0),"VERIFIED","NEEDS_REVIEW"))'
        )

        cells: list[tuple[Any, int]] = []
        for c_i, val in enumerate(row_vals):
            style = 3 if c_i in {6, 7, 8, 9, 10, 11} else 0
            cells.append((val, style))
        cells.extend([(f_line, 0), (f_grand, 0), (f_dup, 0), (f_jp, 0), (f_status, 2)])
        inv_rows.append(cells)

    # Add 15 blank ready-to-type formula rows (rows 8..22)
    for idx in range(len(sample_invoices) + 2, len(sample_invoices) + 17):
        f_line = (
            f'=IF(A{idx}="","",IF(COUNTIF(Invoice_Line_Items!$A$2:$A$500,A{idx})=0,"NO_LINES",'
            f'IF(COUNTIFS(Invoice_Line_Items!$A$2:$A$500,A{idx},Invoice_Line_Items!$K$2:$K$500,"<>OK")>0,"LINE_MATH_ERR",'
            f'IF(ROUND(ABS(SUMIF(Invoice_Line_Items!$A$2:$A$500,A{idx},Invoice_Line_Items!$J$2:$J$500)'
            f'-IF(M{idx}="inclusive",G{idx}+H{idx},G{idx}))*100,0)=0,"OK","LINE_SUM_DRIFT"))))'
        )
        f_grand = f'=IF(A{idx}="","",IF(ROUND(ABS((G{idx}+H{idx}+I{idx}+J{idx}-K{idx})-L{idx})*100,0)=0,"OK","TOTAL_DRIFT"))'
        f_dup = (
            f'=IF(A{idx}="","",IF(COUNTIFS($B$2:B{idx},B{idx},$C$2:C{idx},C{idx},$F$2:F{idx},F{idx},$L$2:L{idx},L{idx})>1,"DUPLICATE",'
            f'IF(COUNTIFS($B$2:B{idx},B{idx},$C$2:C{idx},C{idx})>1,"INV_NO_CONFLICT","OK")))'
        )
        f_jp = (
            f'=IF(A{idx}="","",IF(N{idx}="","N/A",'
            f'IF(AND(LEFT(N{idx},1)="T",LEN(N{idx})=14,ISNUMBER(VALUE(RIGHT(N{idx},13)))),"FORMAT_OK","BAD_T_NUMBER")))'
        )
        f_status = (
            f'=IF(A{idx}="","",IF(Q{idx}="DUPLICATE","DUPLICATE",'
            f'IF(AND(O{idx}="OK",P{idx}="OK",Q{idx}="OK",OR(R{idx}="N/A",R{idx}="FORMAT_OK"),'
            f'COUNTIFS(Invoice_Line_Items!$A$2:$A$500,A{idx},Invoice_Line_Items!$K$2:$K$500,"<>OK")=0),"VERIFIED","NEEDS_REVIEW")))'
        )
        blank = [("", 0)] * 14 + [(f_line, 0), (f_grand, 0), (f_dup, 0), (f_jp, 0), (f_status, 0)]
        inv_rows.append(blank)

    inv_widths = [12, 28, 16, 13, 13, 10, 12, 11, 11, 13, 11, 13, 11, 17, 16, 17, 16, 15, 16]

    # === Tab 2: Invoice_Line_Items ===
    li_headers = [
        "Import_ID", "Vendor_Name", "Invoice_Number", "Currency", "Line_Number",
        "Description", "Quantity", "Unit_Price", "Line_Discount", "Line_Total", "Line_Math_Check",
    ]
    li_rows: list[list[tuple[Any, int]]] = [[(h, 1) for h in li_headers]]
    sample_lines = [
        ("IMP-001", "Northwind Test Logistics LLC", "000412", "USD", 1, "Warehouse pallet storage (Zone A)", 12, 45.00, 0.00, 540.00),
        ("IMP-001", "Northwind Test Logistics LLC", "000412", "USD", 2, "Outbound freight handling", 4, 125.00, 0.00, 500.00),
        ("IMP-002", "Alpenmuster Großhandel GmbH", "RE-2026-1002", "EUR", 1, "Kaffeebohnen Bio 1 kg", 30, 14.20, 12.00, 414.00),
        ("IMP-002", "Alpenmuster Großhandel GmbH", "RE-2026-1002", "EUR", 2, "Haferdrink Barista 12er Karton", 15, 22.40, 0.00, 336.00),
        ("IMP-003", "Osaka Sample Foods KK", "JP-2026-002", "JPY", 1, "業務用緑茶 10kg (8% reduced)", 5, 4200, 0, 21000),
        ("IMP-003", "Osaka Sample Foods KK", "JP-2026-002", "JPY", 2, "発送用ダンボール箱 (10% standard)", 10, 850, 0, 8500),
        ("IMP-004", "RedTeam Example Office Corp", "RT-2026-02", "USD", 1, "Copy paper cases (10-ream)", 10, 42.00, 0.00, 420.00),
        ("IMP-005", "Northwind Test Logistics LLC", "000412", "USD", 1, "Warehouse pallet storage (Zone A)", 12, 45.00, 0.00, 540.00),
        ("IMP-005", "Northwind Test Logistics LLC", "000412", "USD", 2, "Outbound freight handling", 4, 125.00, 0.00, 500.00),
        ("IMP-006", "Fukuoka Sample Trade KK", "JP-2026-902", "JPY", 1, "物流コンサルティング業務", 1, 25000, 0, 25000),
    ]
    for idx, vals in enumerate(sample_lines, start=2):
        f_chk = f'=IF(ROUND(ABS((G{idx}*H{idx}-I{idx})-J{idx})*100,0)=0,"OK","LINE_MATH_ERR")'
        cells = [(v, 3 if ci in {7, 8, 9} else 0) for ci, v in enumerate(vals)] + [(f_chk, 0)]
        li_rows.append(cells)

    for idx in range(len(sample_lines) + 2, len(sample_lines) + 22):
        f_chk = f'=IF(A{idx}="","",IF(ROUND(ABS((G{idx}*H{idx}-I{idx})-J{idx})*100,0)=0,"OK","LINE_MATH_ERR"))'
        li_rows.append([("", 0)] * 10 + [(f_chk, 0)])

    li_widths = [12, 28, 16, 10, 12, 34, 10, 12, 13, 13, 16]

    # === Tab 3: Exception_Dashboard ===
    dash_rows: list[list[tuple[Any, int]]] = [
        [("Invoice Audit Exception Dashboard — OneSmallIf Free Template", 1), ("", 1), ("", 1)],
        [("Metric", 2), ("Count / Value", 2), ("Action", 2)],
        [("Total Invoices Logged", 0), ('=COUNTA(Invoices!A2:A500)', 0), ("All rows entered in Invoices tab", 0)],
        [("VERIFIED (Math & Dedup Clean)", 0), ('=COUNTIF(Invoices!S2:S500,"VERIFIED")', 0), ("Safe to post to month-end ledger", 0)],
        [("NEEDS_REVIEW (Math / Tax / T-Num Drift)", 0), ('=COUNTIF(Invoices!S2:S500,"NEEDS_REVIEW")', 0), ("Inspect red rows before payment!", 0)],
        [("DUPLICATE (Exact Repeat Invoice)", 0), ('=COUNTIF(Invoices!S2:S500,"DUPLICATE")', 0), ("Block double payment immediately", 0)],
        [("Line-Item Math Errors", 0), ('=COUNTIF(Invoice_Line_Items!K2:K500,"LINE_MATH_ERR")', 0), ("Check Quantity x Unit_Price - Discount", 0)],
        [("", 0), ("", 0), ("", 0)],
        [("Skip Manual Typing", 2), ("InvoiceImport for Google Sheets™", 2), ("https://invoice.onesmallif.com/", 4)],
        [("Matching Schema", 0), ("100% compatible columns", 0), ("Auto-import PDFs, scans, and photos into these exact tabs with math checks", 0)],
    ]
    dash_widths = [38, 28, 62]

    # === Tab 4: Cost_Calculator ===
    calc_rows: list[list[tuple[Any, int]]] = [
        [("Bookkeeper Monthly Invoice Processing Cost Calculator", 1), ("", 1), ("", 1)],
        [("Your Practice Inputs (Edit Blue Cells)", 2), ("Value", 2), ("Notes", 2)],
        [("Number of Active Clients", 0), (8, 4), ("Typical solo bookkeeper: 5-30 micro-clients", 0)],
        [("Monthly Invoices with Line Items", 0), (250, 4), ("Avg ~1.5 pages per invoice", 0)],
        [("Total Monthly Pages", 0), ("=B4*1.5", 0), ("Estimated page volume across all clients", 0)],
        [("", 0), ("", 0), ("", 0)],
        [("Pricing Model Comparison (USD / Month)", 2), ("Est. Monthly Cost", 2), ("Basis / Public Anchor", 2)],
        [("Per-Client Practice Floor (e.g. Dext 10-client min @ $20/client)", 0), ("=MAX(10,B3)*20", 3), ("10-client minimum penalizes <10 client practices", 0)],
        [("2x Line-Item Credit Model (e.g. AutoEntry @ $0.22/credit x 2)", 0), ("=B4*2*0.22", 3), ("Line-item extraction consumes 2 credits per invoice", 0)],
        [("Shared Flat Invoice Pool (Starter $19/200, Pro $59/1,000, +$10/100 top-up)", 0), ("=IF(B4<=15,0,IF(B4<=200,19,IF(B4<=500,19+CEILING((B4-200)/100,1)*10,IF(B4<=1000,59,CEILING(B4/1000,1)*59))))", 3), ("Unlimited client sheets, zero per-client fees (InvoiceImport)", 0)],
        [("Estimated Monthly Savings vs Per-Client Floor", 2), ("=B8-B10", 3), ("Positive = monthly savings kept by your practice", 0)],
    ]
    calc_widths = [54, 18, 54]

    inv_cf = """
  <conditionalFormatting sqref="O2:S500">
    <cfRule type="expression" dxfId="0" priority="1"><formula>OR(O2="NEEDS_REVIEW",O2="TOTAL_DRIFT",O2="LINE_SUM_DRIFT",O2="LINE_MATH_ERR",O2="BAD_T_NUMBER",O2="INV_NO_CONFLICT",O2="NO_LINES")</formula></cfRule>
    <cfRule type="expression" dxfId="1" priority="2"><formula>O2="DUPLICATE"</formula></cfRule>
    <cfRule type="expression" dxfId="2" priority="3"><formula>OR(O2="VERIFIED",O2="OK",O2="FORMAT_OK")</formula></cfRule>
  </conditionalFormatting>
  <conditionalFormatting sqref="A2:N500">
    <cfRule type="expression" dxfId="3" priority="4"><formula>$S2="NEEDS_REVIEW"</formula></cfRule>
    <cfRule type="expression" dxfId="4" priority="5"><formula>$S2="DUPLICATE"</formula></cfRule>
  </conditionalFormatting>"""

    li_cf = """
  <conditionalFormatting sqref="K2:K500">
    <cfRule type="expression" dxfId="0" priority="1"><formula>K2="LINE_MATH_ERR"</formula></cfRule>
    <cfRule type="expression" dxfId="2" priority="2"><formula>K2="OK"</formula></cfRule>
  </conditionalFormatting>
  <conditionalFormatting sqref="A2:J500">
    <cfRule type="expression" dxfId="3" priority="3"><formula>$K2="LINE_MATH_ERR"</formula></cfRule>
  </conditionalFormatting>"""

    dash_cf = """
  <conditionalFormatting sqref="B4">
    <cfRule type="expression" dxfId="2" priority="1"><formula>B4&gt;0</formula></cfRule>
  </conditionalFormatting>
  <conditionalFormatting sqref="B5">
    <cfRule type="expression" dxfId="0" priority="2"><formula>B5&gt;0</formula></cfRule>
  </conditionalFormatting>
  <conditionalFormatting sqref="B6">
    <cfRule type="expression" dxfId="1" priority="3"><formula>B6&gt;0</formula></cfRule>
  </conditionalFormatting>
  <conditionalFormatting sqref="B7">
    <cfRule type="expression" dxfId="0" priority="4"><formula>B7&gt;0</formula></cfRule>
  </conditionalFormatting>"""

    calc_cf = """
  <conditionalFormatting sqref="B11">
    <cfRule type="expression" dxfId="2" priority="1"><formula>B11&gt;0</formula></cfRule>
  </conditionalFormatting>"""

    sheets = [
        ("Invoices", _sheet_xml(inv_rows, inv_widths, freeze_row=1, conditional_formatting_xml=inv_cf)),
        ("Invoice_Line_Items", _sheet_xml(li_rows, li_widths, freeze_row=1, conditional_formatting_xml=li_cf)),
        ("Exception_Dashboard", _sheet_xml(dash_rows, dash_widths, freeze_row=0, conditional_formatting_xml=dash_cf)),
        ("Cost_Calculator", _sheet_xml(calc_rows, calc_widths, freeze_row=0, conditional_formatting_xml=calc_cf)),
    ]

    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        + "".join(
            f'<Override PartName="/xl/worksheets/sheet{i}.xml" '
            f'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            for i in range(1, len(sheets) + 1)
        )
        + "</Types>"
    )
    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        "</Relationships>"
    )
    wb_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
        + "".join(
            f'<sheet name="{sax.escape(name)}" sheetId="{i}" r:id="rId{i}"/>'
            for i, (name, _) in enumerate(sheets, start=1)
        )
        + "</sheets></workbook>"
    )
    wb_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        + "".join(
            f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>'
            for i in range(1, len(sheets) + 1)
        )
        + f'<Relationship Id="rId{len(sheets) + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        + "</Relationships>"
    )

    OUT_XLSX.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUT_XLSX, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", root_rels)
        zf.writestr("xl/workbook.xml", wb_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        zf.writestr("xl/styles.xml", _styles_xml())
        for i, (_, xml_body) in enumerate(sheets, start=1):
            zf.writestr(f"xl/worksheets/sheet{i}.xml", xml_body)

    print(f"Built {OUT_XLSX} ({OUT_XLSX.stat().st_size:,} bytes, {len(sheets)} tabs).")


if __name__ == "__main__":
    build_workbook()
