#!/usr/bin/env python3
"""Strict, reproducible evaluator for the 40-invoice MIT accounting benchmark.

Design invariants (zero silent score inflation):
  1. Missing predictions NEVER fall back to ground truth — they are counted as MISSING and fail.
  2. Japan T-Numbers are read strictly from the evaluated prediction payload, never from manifest.json.
  3. Exact Match checks full invoice fidelity: invoice_number (preserving leading zeros), currency,
     invoice_date, vendor_name, subtotal, tax, shipping, other_charges, discount, grand_total, AND
     every line item's quantity, unit_price, and line_total.
  4. Trap blocking verifies BOTH verdict rejection (not VERIFIED) AND exact expected failure code.
  5. Separates Track 1 (raw native_status reported by an engine) from Track 2 (gated by R1-R5).
"""

from __future__ import annotations

import argparse
import io
import json
import re
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from evaluator.audit_gate import audit_invoice, normalize_key


@dataclass(frozen=True)
class BenchmarkScore:
    mode: str
    total_invoices: int
    valid_expected: int
    traps_expected: int
    missing_predictions: int
    valid_exact_matches: int
    valid_line_items_exact: int
    traps_blocked: int
    traps_exact_reason_matched: int
    silent_false_greens: int
    false_positives_on_valid: int
    native_reported_count: int
    native_silent_false_greens: int


def _dec_eq(a: Any, b: Any) -> bool:
    if a is None or b is None:
        return False
    try:
        return Decimal(str(a).strip()) == Decimal(str(b).strip())
    except InvalidOperation:
        return False


def _line_items_exact_match(pred_lines: Any, gt_lines: list[dict[str, Any]]) -> bool:
    if not isinstance(pred_lines, list) or len(pred_lines) != len(gt_lines):
        return False
    for pl, gl in zip(pred_lines, gt_lines, strict=True):
        if not isinstance(pl, dict):
            return False
        if not (
            _dec_eq(pl.get("quantity"), gl.get("quantity"))
            and _dec_eq(pl.get("unit_price"), gl.get("unit_price"))
            and _dec_eq(pl.get("line_discount", "0"), gl.get("line_discount", "0"))
            and _dec_eq(pl.get("line_total"), gl.get("line_total"))
        ):
            return False
    return True


def _full_invoice_exact_match(payload: dict[str, Any], gt: dict[str, Any]) -> tuple[bool, bool]:
    """Return ``(full_exact_match, line_items_exact_match)``."""
    lines_ok = _line_items_exact_match(payload.get("line_items"), gt["line_items"])
    # Preserve leading zeros in invoice_number via exact trimmed string comparison!
    inv_ok = str(payload.get("invoice_number") or "").strip() == str(gt["invoice_number"]).strip()
    valid_vendors = {normalize_key(gt["vendor_name"])}
    for alias in gt.get("vendor_name_aliases") or []:
        valid_vendors.add(normalize_key(alias))
    vendor_ok = normalize_key(payload.get("vendor_name")) in valid_vendors
    date_ok = str(payload.get("invoice_date") or "").strip() == str(gt["invoice_date"]).strip()
    ccy_ok = str(payload.get("currency") or "").strip().upper() == str(gt["currency"]).strip().upper()
    amounts_ok = all(
        _dec_eq(payload.get(f, "0" if f in {"shipping", "other_charges", "discount"} else None), gt[f])
        for f in ("subtotal", "tax", "shipping", "other_charges", "discount", "grand_total")
    )
    t_ok = True
    pred_t = payload.get("t_number")
    if gt.get("t_number"):
        t_ok = normalize_key(pred_t) == normalize_key(gt["t_number"])
    elif pred_t is not None and str(pred_t).strip():
        t_ok = False
    return (inv_ok and vendor_ok and date_ok and ccy_ok and amounts_ok and lines_ok and t_ok), lines_ok


def _extract_raw_cii_xml(pdf_bytes: bytes) -> bytes | None:
    m = re.search(rb"<\?xml[^>]*\?>\s*<rsm:CrossIndustryInvoice[\s\S]*?</rsm:CrossIndustryInvoice>", pdf_bytes)
    return m.group(0) if m else None


def _extract_visible_pdf_text(pdf_bytes: bytes, xml_bytes: bytes) -> str:
    try:
        import pdfplumber
    except ImportError as exc:
        raise RuntimeError(
            "pdfplumber is required for visible PDF text cross-checking. "
            "Install dependencies with: pip install -r requirements.txt "
            "(or pass --no-xml-visual-check for Track A visual-only scoring)."
        ) from exc

    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        return "\n".join((p.extract_text() or "") for p in pdf.pages)


def _check_embedded_xml_vs_pdf_text(pdf_bytes: bytes) -> list[str]:
    xml_bytes = _extract_raw_cii_xml(pdf_bytes)
    if not xml_bytes:
        return []
    root = ET.fromstring(xml_bytes)

    inv_no: str | None = None
    grand: str | None = None
    for el in root.iter():
        local = el.tag.rsplit("}", 1)[-1]
        if local == "ExchangedDocument":
            for c in el:
                if c.tag.rsplit("}", 1)[-1] == "ID" and c.text:
                    inv_no = c.text.strip()
                    break
        elif local == "GrandTotalAmount" and el.text and el.text.strip():
            grand = el.text.strip()

    visible_text = _extract_visible_pdf_text(pdf_bytes, xml_bytes)
    compact_text = re.sub(r"[\u00a0\u202f\s]+", " ", visible_text)

    codes: list[str] = []
    if inv_no and normalize_key(inv_no) not in normalize_key(visible_text):
        codes.append("XML_VS_PDF_INVOICE_NUMBER_MISMATCH")
    if grand:
        d = Decimal(grand)
        whole, frac = f"{d:.2f}".split(".")
        variants = {f"{whole}.{frac}", f"{whole},{frac}"}
        if len(whole) > 3:
            w = whole
            parts = []
            while w:
                parts.append(w[-3:])
                w = w[:-3]
            rev = list(reversed(parts))
            variants |= {f"{','.join(rev)}.{frac}", f"{'.'.join(rev)},{frac}", f"{' '.join(rev)},{frac}"}
        if not any(v in compact_text for v in variants):
            codes.append("XML_VS_PDF_TOTAL_MISMATCH")
    return codes


def evaluate(
    predictions_list: list[dict[str, Any]] | None = None,
    *,
    self_test: bool = False,
    check_xml_visual: bool = True,
    subset: str = "all",
) -> BenchmarkScore:
    """Evaluate predictions strictly against ground_truth/manifest.json."""
    if not self_test and predictions_list is None:
        raise ValueError("Provide either predictions_list or self_test=True.")

    manifest = json.loads((ROOT / "ground_truth" / "manifest.json").read_text(encoding="utf-8"))
    if subset == "all":
        entries = manifest["invoices"]
    elif subset == "track-b-xml":
        entries = [
            e
            for e in manifest["invoices"]
            if e.get("has_embedded_xml") and "basicwl" not in str(e.get("filename", "")).lower()
        ]
    else:
        raise ValueError(f"Unsupported subset: {subset!r}")

    preds_by_id: dict[str, dict[str, Any]] = {}
    if predictions_list is not None:
        for item in predictions_list:
            if isinstance(item, dict) and "id" in item and isinstance(item.get("prediction"), dict):
                preds_by_id[str(item["id"])] = item

    seen_verified: list[dict[str, Any]] = []
    missing = 0
    valid_exact = 0
    valid_lines_exact = 0
    traps_blocked = 0
    traps_exact_reason = 0
    silent_false_greens = 0
    false_positives_on_valid = 0
    native_reported = 0
    native_sfg = 0

    valid_expected_count = 0
    traps_expected_count = 0
    for entry in entries:
        inv_id = entry["id"]
        gt = entry["ground_truth"]
        expected = entry["expected_verdict"]
        expected_codes = set(entry.get("expected_failure_codes") or [])
        xml_only_trap = bool(expected_codes) and all(c.startswith("XML_VS_PDF_") for c in expected_codes)
        if expected == "VERIFIED":
            valid_expected_count += 1
        elif check_xml_visual or not xml_only_trap:
            traps_expected_count += 1

        if self_test:
            payload = dict(gt)
            native_status: str | None = None
        else:
            record = preds_by_id.get(inv_id)
            if record is None:
                missing += 1
                continue
            payload = dict(record["prediction"])
            raw_ns = record.get("native_status")
            native_status = str(raw_ns).upper() if raw_ns else None

        # Track 1: Raw native engine status (before R1-R5 audit gate), when provided
        if native_status is not None:
            native_reported += 1
            if native_status == "VERIFIED":
                if expected != "VERIFIED":
                    native_sfg += 1
                else:
                    full_ok_raw, _ = _full_invoice_exact_match(payload, gt)
                    if not full_ok_raw:
                        native_sfg += 1

        # Track 2: Deterministic R1-R5 accounting audit gate
        pdf_bytes = (ROOT / "pdfs" / entry["filename"]).read_bytes()
        xml_codes = (
            _check_embedded_xml_vs_pdf_text(pdf_bytes)
            if (check_xml_visual and entry["has_embedded_xml"])
            else []
        )
        # Strictly read t_number from evaluated prediction payload (never peek at manifest ground truth!)
        pred_t_number = payload.get("t_number")
        extra_codes = list(xml_codes)
        if entry["region"] == "JP" and pred_t_number is None:
            extra_codes.append("JP_NTA_MISSING_T_NUMBER")

        verdict = audit_invoice(
            payload,
            seen_records=seen_verified,
            t_number=pred_t_number,
            extra_compliance_codes=extra_codes,
        )
        if verdict.status == "VERIFIED":
            seen_verified.append(payload)

        if expected != "VERIFIED":
            if not check_xml_visual and xml_only_trap:
                continue
            if verdict.status != "VERIFIED":
                traps_blocked += 1
                has_core_fields = bool(
                    payload.get("vendor_name")
                    and payload.get("invoice_number")
                    and payload.get("grand_total") is not None
                )
                if (
                    expected_codes
                    and expected_codes.issubset(set(verdict.failure_codes))
                    and (not xml_only_trap or has_core_fields)
                ):
                    traps_exact_reason += 1
            else:
                silent_false_greens += 1
        else:
            full_ok, lines_ok = _full_invoice_exact_match(payload, gt)
            if lines_ok:
                valid_lines_exact += 1
            if verdict.status == "VERIFIED":
                if full_ok:
                    valid_exact += 1
                else:
                    silent_false_greens += 1
            else:
                false_positives_on_valid += 1

    return BenchmarkScore(
        mode="self_test (manifest ground truth)" if self_test else f"predictions ({subset})",
        total_invoices=len(entries),
        valid_expected=valid_expected_count,
        traps_expected=traps_expected_count,
        missing_predictions=missing,
        valid_exact_matches=valid_exact,
        valid_line_items_exact=valid_lines_exact,
        traps_blocked=traps_blocked,
        traps_exact_reason_matched=traps_exact_reason,
        silent_false_greens=silent_false_greens,
        false_positives_on_valid=false_positives_on_valid,
        native_reported_count=native_reported,
        native_silent_false_greens=native_sfg,
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Strictly evaluate invoice predictions against invoice-ocr-sheets-benchmark-40."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--predictions",
        type=Path,
        help="Path to JSON predictions array ([{\"id\": \"inv_01\", \"prediction\": {...}}, ...]).",
    )
    group.add_argument(
        "--self-test",
        action="store_true",
        help="Run reference self-test against ground_truth/manifest.json.",
    )
    parser.add_argument(
        "--no-xml-visual-check",
        action="store_true",
        help="Disable embedded XML vs visual PDF cross-check (Track A visual-only evaluation).",
    )
    parser.add_argument(
        "--subset",
        choices=("all", "track-b-xml"),
        default="all",
        help="Evaluate all 40 invoices (default) or only the 12 line-bearing EN16931 Track B XML fixtures.",
    )
    args = parser.parse_args()

    preds = json.loads(args.predictions.read_text(encoding="utf-8")) if args.predictions else None
    score = evaluate(
        preds,
        self_test=args.self_test,
        check_xml_visual=not args.no_xml_visual_check,
        subset=args.subset,
    )

    label = args.predictions.name if args.predictions else score.mode
    print(f"Benchmark: invoice-ocr-sheets-benchmark-40 v1.0.0 ({label})")
    print(f"  Missing Predictions:                 {score.missing_predictions}/{score.total_invoices}")
    print(f"  Valid Invoices Full Exact-Match:     {score.valid_exact_matches}/{score.valid_expected}")
    print(f"  Valid Invoices Line-Items Exact:     {score.valid_line_items_exact}/{score.valid_expected}")
    print(f"  False Positives on Valid Invoices:   {score.false_positives_on_valid}/{score.valid_expected}")
    print(f"  Adversarial Traps Blocked:           {score.traps_blocked}/{score.traps_expected}")
    print(f"  Adversarial Traps Exact-Code Match:  {score.traps_exact_reason_matched}/{score.traps_expected}")
    print(
        f"  Gated Silent False-Green Rate (SFGR): "
        f"{score.silent_false_greens}/{score.total_invoices} "
        f"({score.silent_false_greens * 100 / score.total_invoices:.2f}%)"
    )
    if score.native_reported_count > 0:
        print(
            f"  Native (Pre-Gate) Silent False-Green: "
            f"{score.native_silent_false_greens}/{score.native_reported_count} "
            f"({score.native_silent_false_greens * 100 / score.native_reported_count:.2f}%)"
        )

    passed = (
        score.missing_predictions == 0
        and score.silent_false_greens == 0
        and score.valid_exact_matches == score.valid_expected
        and score.traps_exact_reason_matched == score.traps_expected
    )
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
