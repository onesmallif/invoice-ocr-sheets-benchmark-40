# Google Sheets™ Invoice Audit Formulas Cheat Sheet

Copy and paste these formulas directly into any Google Sheet to catch **$0.01 / 0,01€ / ¥1** OCR math errors, European comma-decimal corruption, duplicate bills, and malformed Japan QIS T-Numbers **before** posting to your books.

---

## 1. Line-Item Math Check (`Qty × Unit_Price - Discount = Line_Total`)
Assuming `G` = Quantity, `H` = Unit_Price, `I` = Line_Discount, `J` = Line_Total:
```excel
=IF(ROUND(ABS((G2*H2-I2)-J2)*100,0)=0, "OK", "LINE_MATH_ERR")
```
*(For 0-decimal currencies like JPY/KRW, use `ROUND(ABS(...), 0)=0`.)*

## 2. Line-Item Sum vs. Subtotal Rollup (Catches Skipped Lines)
Assuming `Invoices!A2` = `Import_ID`, `G2` = `Subtotal`, `H2` = `Tax`, `M2` = `Tax_Mode` (`"exclusive"` or `"inclusive"`):
```excel
=IF(COUNTIF(Invoice_Line_Items!$A$2:$A$500,A2)=0, "NO_LINES",
  IF(ROUND(ABS(SUMIF(Invoice_Line_Items!$A$2:$A$500,A2,Invoice_Line_Items!$J$2:$J$500)
  -IF(M2="inclusive",G2+H2,G2))*100,0)=0, "OK", "LINE_SUM_DRIFT"))
```

## 3. Grand Total Closure Check (`Subtotal + Tax + Shipping + Other - Discount = Grand_Total`)
Assuming `G` = Subtotal, `H` = Tax, `I` = Shipping, `J` = Other_Charges, `K` = Discount, `L` = Grand_Total:
```excel
=IF(ROUND(ABS((G2+H2+I2+J2-K2)-L2)*100,0)=0, "OK", "TOTAL_DRIFT")
```

## 4. Exact Duplicate & Invoice-Number Conflict Detector
Assuming `B` = Vendor_Name, `C` = Invoice_Number (stored as **Plain Text** so leading zeros like `000412` stay intact!), `F` = Currency, `L` = Grand_Total (uses an expanding `$2:row` window so the original entry stays `OK` and only subsequent repeats flag `DUPLICATE`):
```excel
=IF(COUNTIFS($B$2:B2,B2,$C$2:C2,C2,$F$2:F2,F2,$L$2:L2,L2)>1, "DUPLICATE",
  IF(COUNTIFS($B$2:B2,B2,$C$2:C2,C2)>1, "INV_NO_CONFLICT", "OK"))
```

## 5. European Comma-Decimal Sanitizer (`1.234,56` → `1234.56`, keeping `1.07` as `1.07`)
Safely converts European (`1.234,56`, `2 450,00`, `1,07`) and US (`1,234.56`, `1.07`) text numbers without stripping decimal dots from `1.07`:
```excel
=IF(ISNUMBER(A2), A2, VALUE(
  IF(AND(ISNUMBER(FIND(",",TRIM(A2))), ISNUMBER(FIND(".",TRIM(A2)))),
    IF(FIND(",",TRIM(A2))>FIND(".",TRIM(A2)),
      SUBSTITUTE(SUBSTITUTE(SUBSTITUTE(TRIM(A2)," ",""),".",""),",","."),
      SUBSTITUTE(SUBSTITUTE(TRIM(A2)," ",""),",","")),
    IF(ISNUMBER(FIND(",",TRIM(A2))),
      SUBSTITUTE(SUBSTITUTE(TRIM(A2)," ",""),",","."),
      SUBSTITUTE(TRIM(A2)," ","")))))
```

## 6. Japan Qualified Invoice System (`T` + 13 Digits) Format Check
Google Sheets native `REGEXMATCH` (catches OCR dropping/adding a digit):
```excel
=IF(N2="", "N/A", IF(REGEXMATCH(TRIM(N2), "^T[0-9]{13}$"), "FORMAT_OK", "BAD_T_NUMBER"))
```
*(Note: Format validity alone does not confirm whether an issuer is active or cancelled on the invoice date — verify live status against the Japan National Tax Agency registry at `invoice-kohyo.nta.go.jp`.)*
