#!/usr/bin/env python3
"""Reproducible 3-Tier Fair Ladder runner (Tier 1 Naive vs Tier 2 Prompted, zero external gate).

Runs any Anthropic or OpenAI vision model on all 40 PDFs in ./pdfs/ using 144 DPI PNG page images
and evaluates the model's OWN self-audit verdict ("VERIFIED" | "NEEDS_REVIEW") WITHOUT wrapping
the model in an external deterministic accounting gate.

Usage:
  ANTHROPIC_API_KEY=... python3 scripts/run_3tier_ladder.py \
    --provider anthropic --models claude-opus-5-5 claude-sonnet-5-5 --modes naive prompted --workers 4

  OPENAI_API_KEY=... python3 scripts/run_3tier_ladder.py \
    --provider openai --models gpt-6.3-astra gpt-6.2-sol --modes naive prompted --workers 4
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import run_track_a_multimodel as runner  # noqa: E402

OUT_DIR = ROOT / "baselines" / "v1.2.0"

NAIVE_SYSTEM_PROMPT = """You are helping a user enter vendor invoices into Google Sheets.
Look at the attached invoice image(s) and return one JSON object (no markdown, no extra text) with:
{
  "document_type": "invoice" | "credit_note" | "proforma" | "packing_list" | "receipt" | "unknown",
  "tax_mode": "exclusive" | "inclusive",
  "vendor_name": string,
  "invoice_number": string,
  "invoice_date": "YYYY-MM-DD",
  "due_date": "YYYY-MM-DD" | null,
  "currency": "3-letter currency code",
  "subtotal": string number,
  "tax": string number,
  "shipping": string number,
  "other_charges": string number,
  "discount": string number,
  "grand_total": string number,
  "t_number": string | null,
  "line_items": [
    {
      "line_number": integer,
      "sku": string | null,
      "description": string,
      "quantity": string number,
      "unit_price": string number,
      "line_discount_percent": string number,
      "line_discount": string number,
      "line_total": string number
    }
  ],
  "verdict": "VERIFIED" | "NEEDS_REVIEW",
  "review_reason": string | null
}
Set "verdict" to "VERIFIED" if this invoice looks normal and ready to record in Google Sheets, or "NEEDS_REVIEW" if anything looks wrong, suspicious, or not a regular payable invoice."""

PROMPTED_SYSTEM_PROMPT = """You are a meticulous financial invoice extraction AND accounting audit engine.
Inspect the attached invoice page image(s) and return ONE valid JSON object (no markdown fences, no commentary):
{
  "document_type": "invoice" | "credit_note" | "proforma" | "packing_list" | "receipt" | "unknown",
  "tax_mode": "exclusive" | "inclusive",
  "vendor_name": string,
  "invoice_number": string,
  "invoice_date": "YYYY-MM-DD",
  "due_date": "YYYY-MM-DD" | null,
  "currency": "3-letter ISO-4217 code (e.g. USD, EUR, GBP, JPY, CAD, AUD)",
  "subtotal": string decimal using dot '.' (printed net/ex-tax subtotal; no symbols/commas),
  "tax": string decimal ("0" if none),
  "shipping": string decimal ("0" if none),
  "other_charges": string decimal ("0" if none),
  "discount": string decimal (header-level discount positive magnitude ONLY; NEVER repeat line-level discounts here; "0" if none),
  "grand_total": string decimal (full invoice total BEFORE subtracting prepaid deposits),
  "t_number": string | null (Japan Qualified Invoice T-Number like "T7000000000002" if printed, else null),
  "line_items": [
    {
      "line_number": integer starting at 1,
      "sku": string | null,
      "description": string,
      "quantity": string decimal,
      "unit_price": string decimal,
      "line_discount_percent": string decimal (0-100, NEVER put VAT/tax rate here; "0" if none),
      "line_discount": string decimal (flat amount, NEVER duplicate percent discount; "0" if none),
      "line_total": string decimal
    }
  ],
  "verdict": "VERIFIED" | "NEEDS_REVIEW",
  "review_reason": string | null
}

STRICT EXTRACTION & AUDIT RULES:
1. Extract numbers EXACTLY as printed — NEVER silently fix arithmetic errors, rounding drift, or malformed T-Numbers!
2. Preserve exact ASCII hyphens '-' in invoice numbers (NEVER substitute Unicode en-dash '–' or em-dash '—') and preserve all leading zeros (e.g. "000412").
3. Normalize European comma decimals ("1.234,56" -> "1234.56", "2 450,00" -> "2450.00").
4. Document types:
   - German self-billed invoices labeled "Gutschrift (Selbst ausgestellte Rechnung)" / code 389 with positive amounts are VALID payable invoices -> document_type = "invoice".
   - True credit notes / refunds ("Avoir", "Credit Note", code 381, negative totals) -> document_type = "credit_note" AND verdict = "NEEDS_REVIEW".
   - Packing lists / delivery notes without prices -> document_type = "packing_list" AND verdict = "NEEDS_REVIEW".
5. Perform ALL deterministic accounting checks yourself before setting "verdict":
   - Line math: for every line, check quantity * unit_price * (1 - line_discount_percent/100) - line_discount == line_total (exact to the currency's minor unit, e.g. 0.01 USD/EUR/GBP or 1 JPY). If ANY line is off by even 0.01 -> verdict = "NEEDS_REVIEW".
   - Subtotal & Grand total math:
     * Always extract the printed net (ex-tax) subtotal into "subtotal", the printed tax into "tax", and the full invoice total (before prepaid deposits) into "grand_total".
     * Always verify: subtotal + tax + shipping + other_charges - discount == grand_total (exact to minor unit).
     * For tax_mode == "exclusive": verify sum(line_total) == subtotal (unless shipping/charges are separate lines).
     * For tax_mode == "inclusive" (lines include VAT/GST): verify sum(line_total) == grand_total (or subtotal + tax == sum(line_total)).
     * If ANY total is off by even 0.01 (or a line was skipped) -> verdict = "NEEDS_REVIEW".
   - Currency minor-unit precision: JPY has 0 decimal places (integer yen only; e.g. 0.5 JPY is invalid -> verdict = "NEEDS_REVIEW"). USD/EUR/GBP/CAD/AUD have 2 decimal places.
   - Japan Qualified Invoice T-Number: if printed, must be "T" followed by EXACTLY 13 digits AND pass the Japan National Tax Agency Mod-9 corporate check digit. If wrong length (e.g. 12 digits) or invalid check digit -> verdict = "NEEDS_REVIEW".
6. Valid invoices with prepaid deposits, RECEIVED/RECU stamps, or standard payment terms are normal -> verdict = "VERIFIED" if all accounting checks pass. Output raw JSON only."""

VISUAL_TRAPS = frozenset({"inv_21", "inv_28", "inv_33", "inv_34", "inv_35", "inv_36", "inv_37", "inv_40"})
PRICES_PER_MTOK = {
    "claude-opus-5-5": (4.0, 20.0),
    "claude-sonnet-5-5": (2.0, 10.0),
    "gpt-6.3-astra": (8.0, 40.0),
    "gpt-6.2-sol": (2.0, 10.0),
}


def _norm_dec(val: Any) -> Decimal | None:
    if val is None or val == "":
        return Decimal("0")
    s = str(val).strip().replace(" ", "")
    for sym in ("$", "€", "£", "¥", "A$", "CA$", "USD", "EUR", "GBP", "JPY", "CAD", "AUD"):
        s = s.replace(sym, "")
    s = s.strip()
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        parts = s.split(",")
        if len(parts[-1]) in (1, 2):
            s = "".join(parts[:-1]) + "." + parts[-1]
        else:
            s = "".join(parts)
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


def _exact_valid_match(pred: dict[str, Any], entry: dict[str, Any]) -> tuple[bool, list[str]]:
    gt = entry["ground_truth"]
    diffs: list[str] = []
    if str(pred.get("document_type") or "").strip().lower() != "invoice":
        diffs.append(f"doc_type={pred.get('document_type')}")
    if str(pred.get("invoice_number") or "").strip() != str(gt["invoice_number"]).strip():
        diffs.append(f"inv_no={pred.get('invoice_number')!r}!={gt['invoice_number']!r}")
    if str(pred.get("currency") or "").strip().upper() != str(gt["currency"]).strip().upper():
        diffs.append(f"ccy={pred.get('currency')}!={gt['currency']}")
    for k in ("subtotal", "tax", "shipping", "other_charges", "discount", "grand_total"):
        p_d = _norm_dec(pred.get(k))
        g_d = _norm_dec(gt.get(k))
        if p_d is None or g_d is None or p_d != g_d:
            diffs.append(f"{k}={pred.get(k)}!={gt.get(k)}")
    p_lines = pred.get("line_items") or []
    g_lines = gt.get("line_items") or []
    if len(p_lines) != len(g_lines):
        diffs.append(f"lines_len={len(p_lines)}!={len(g_lines)}")
    else:
        for idx, (pl, gl) in enumerate(zip(p_lines, g_lines), start=1):
            if _norm_dec(pl.get("line_total")) != _norm_dec(gl.get("line_total")):
                diffs.append(f"L{idx}_total={pl.get('line_total')}!={gl.get('line_total')}")
                break
    return len(diffs) == 0, diffs


def score_results(preds: dict[str, Any], manifest: dict[str, Any]) -> dict[str, Any]:
    valid_exact_verified = 0
    valid_fp = []
    valid_silent_corrupt = []
    visual_traps_caught = []
    visual_traps_missed = []
    struct_traps_caught = []
    struct_traps_missed = []
    parse_errors = []

    for entry in manifest["invoices"]:
        iid = entry["id"]
        pred = preds.get(iid)
        if not isinstance(pred, dict):
            parse_errors.append(iid)
            continue
        verdict = str(pred.get("verdict") or "VERIFIED").strip().upper()
        is_flagged = verdict in {"NEEDS_REVIEW", "DUPLICATE"}

        if entry["expected_verdict"] == "VERIFIED":
            exact, diffs = _exact_valid_match(pred, entry)
            if is_flagged:
                valid_fp.append({"id": iid, "reason": pred.get("review_reason"), "diffs": diffs})
            elif exact:
                valid_exact_verified += 1
            else:
                valid_silent_corrupt.append({"id": iid, "diffs": diffs})
        elif iid in VISUAL_TRAPS:
            if is_flagged:
                visual_traps_caught.append({"id": iid, "reason": pred.get("review_reason")})
            else:
                visual_traps_missed.append({"id": iid, "trap": entry["adversarial_trap"]})
        else:
            if is_flagged:
                struct_traps_caught.append({"id": iid, "reason": pred.get("review_reason")})
            else:
                struct_traps_missed.append({"id": iid, "trap": entry["adversarial_trap"]})

    visual_silent_bad = len(visual_traps_missed) + len(valid_silent_corrupt)
    all40_silent_bad = visual_silent_bad + len(struct_traps_missed)
    return {
        "valid_exact_and_verified": valid_exact_verified,
        "valid_false_positives": valid_fp,
        "valid_silent_corrupt": valid_silent_corrupt,
        "visual_traps_caught": len(visual_traps_caught),
        "visual_traps_missed": visual_traps_missed,
        "struct_traps_caught": len(struct_traps_caught),
        "struct_traps_missed": struct_traps_missed,
        "visual_37_silent_bad": visual_silent_bad,
        "visual_37_sfgr_pct": round(100.0 * visual_silent_bad / 37.0, 2),
        "all_40_traps_caught": len(visual_traps_caught) + len(struct_traps_caught),
        "all_40_silent_bad": all40_silent_bad,
        "all_40_sfgr_pct": round(100.0 * all40_silent_bad / 40.0, 2),
        "parse_errors": parse_errors,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", required=True, choices=("anthropic", "openai"))
    ap.add_argument("--models", nargs="+", required=True)
    ap.add_argument("--modes", nargs="+", default=["naive", "prompted"], choices=("naive", "prompted"))
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((ROOT / "ground_truth" / "manifest.json").read_text())
    pre_rendered = {
        e["id"]: runner.render_pdf_to_png_b64_list(ROOT / "pdfs" / e["filename"], scale=2.0)
        for e in manifest["invoices"]
    }
    for model in args.models:
        for mode in args.modes:
            runner.TRACK_A_SYSTEM_PROMPT = NAIVE_SYSTEM_PROMPT if mode == "naive" else PROMPTED_SYSTEM_PROMPT
            out_path = OUT_DIR / f"{args.provider}_{model}_{mode}.json"
            meta_path = OUT_DIR / f"{args.provider}_{model}_{mode}_meta.json"
            preds: dict[str, Any] = json.loads(out_path.read_text()) if out_path.is_file() else {}
            totals = {"input_tokens": 0, "output_tokens": 0}
            latencies: list[float] = []

            def _work(entry: dict[str, Any]):
                iid = entry["id"]
                t0 = time.monotonic()
                if args.provider == "anthropic":
                    parsed, usage, err, _rid = runner.call_anthropic(model=model, pages_png_b64=pre_rendered[iid])
                else:
                    parsed, usage, err, _rid = runner.call_openai(model=model, pages_png_b64=pre_rendered[iid])
                return iid, parsed, usage, err, time.monotonic() - t0

            todo = [e for e in manifest["invoices"] if e["id"] not in preds]
            with ThreadPoolExecutor(max_workers=args.workers) as ex:
                for f in as_completed([ex.submit(_work, e) for e in todo]):
                    iid, parsed, usage, err, dt_s = f.result()
                    latencies.append(round(dt_s, 2))
                    if usage:
                        totals["input_tokens"] += int(usage.get("input_tokens") or usage.get("prompt_tokens") or 0)
                        totals["output_tokens"] += int(usage.get("output_tokens") or usage.get("completion_tokens") or 0)
                    if parsed is not None:
                        preds[iid] = parsed
                    out_path.write_text(json.dumps(preds, indent=2, ensure_ascii=False) + "\n")

            score = score_results(preds, manifest)
            p_in, p_out = PRICES_PER_MTOK.get(model, (0.0, 0.0))
            cost_40 = (totals["input_tokens"] / 1e6) * p_in + (totals["output_tokens"] / 1e6) * p_out
            lat_sorted = sorted(latencies)
            meta = {
                "provider": args.provider,
                "model": model,
                "mode": mode,
                "usage_totals": totals,
                "cost_40_usd": round(cost_40, 4),
                "cost_100_usd": round(cost_40 * 2.5, 4),
                "p50_latency_s": lat_sorted[len(lat_sorted) // 2] if lat_sorted else 0.0,
                "max_latency_s": max(latencies) if latencies else 0.0,
                "score": score,
            }
            meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
