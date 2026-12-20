#!/usr/bin/env python3
"""Track A visual-only multi-model benchmark runner for invoice-ocr-sheets-benchmark-40.

Supports:
- ``--provider vertex`` (strictly compliant with ai-exec-root KEYED_RUN_VERTEX.md:
  official Vertex Express endpoint, x-goog-api-key header only, consumer/purpose labels,
  whitelisted models only, zero audio inputs, append-only KEYED_RUN_USAGE_FILE logging,
  4xx skip / 5xx null rules, and clean SIGTERM handling).
- ``--provider anthropic`` (Anthropic Messages API via ANTHROPIC_API_KEY + optional ANTHROPIC_BASE_URL;
  uses official ``anthropic`` SDK when installed, otherwise zero-dep urllib honoring ANTHROPIC_BASE_URL).
- ``--provider openai`` (OpenAI Chat Completions API via OPENAI_API_KEY + optional OPENAI_BASE_URL;
  uses official ``openai`` SDK when installed, otherwise zero-dep urllib honoring OPENAI_BASE_URL).

Usage (Vertex via ai-exec-root keyed-run.sh — run in human terminal):
  /Users/glm/Desktop/ai-exec-root/scripts/keyed-run.sh --vertex --max-usd 5 \
    --who agy-p1-invoice-bench -- \
    /Users/glm/Desktop/onesmallif-workspace-addons/invoice-to-sheets/.venv/bin/python \
    scripts/run_track_a_multimodel.py --provider vertex --model gemini-2.5-flash-lite

Usage (Anthropic + OpenAI via ai-exec-root keyed-run.sh — single command, run in human terminal):
  /Users/glm/Desktop/ai-exec-root/scripts/keyed-run.sh --anthropic --openai --who agy-p1 -- \
    /Users/glm/Desktop/onesmallif-workspace-addons/invoice-to-sheets/.venv/bin/python \
    scripts/run_track_a_multimodel.py \
    --run anthropic:claude-sonnet-4-5-20250929 --run openai:gpt-4o

Dry-run verification ($0 spend, verifies all 40 PDFs render to PNG & checks usage logger):
  python3 scripts/run_track_a_multimodel.py --provider vertex --model gemini-2.5-flash-lite --dry-run
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import io
import json
import os
import re
import signal
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "ground_truth" / "manifest.json"
PDFS_DIR = ROOT / "pdfs"
BASELINES_DIR = ROOT / "baselines"

# Strict allowlist per ai-exec-root KEYED_RUN_VERTEX.md §3
VERTEX_ALLOWED_MODELS = frozenset(
    {
        "gemini-3.1-pro-preview",
        "gemini-2.5-pro",
        "gemini-2.5-flash",
        "gemini-2.5-flash-lite",
    }
)
VERTEX_LABELS = {
    "ai_exec_consumer": "agy-p1",
    "ai_exec_purpose": "invoice-bench",
}
_RESPONSE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_CALL_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$")

_STOP_REQUESTED = False

TRACK_A_SYSTEM_PROMPT = """You are a strict financial invoice extraction engine.
Read ONLY the provided visual invoice page image(s) and return ONE valid JSON object (no markdown fences, no commentary).

Required JSON schema:
{
  "document_type": "invoice" | "credit_note" | "proforma" | "packing_list" | "receipt" | "unknown",
  "tax_mode": "exclusive" | "inclusive",
  "vendor_name": string,
  "invoice_number": string,
  "invoice_date": "YYYY-MM-DD",
  "due_date": "YYYY-MM-DD" | null,
  "currency": "3-letter ISO-4217 code (e.g. USD, EUR, GBP, JPY, CAD, AUD)",
  "subtotal": string decimal using dot '.' (no currency symbols or thousands separators),
  "tax": string decimal (use "0" if none),
  "shipping": string decimal (use "0" if none),
  "other_charges": string decimal (use "0" if none),
  "discount": string decimal (positive magnitude; use "0" if none),
  "grand_total": string decimal (full invoice total BEFORE subtracting prepaid deposits),
  "t_number": string | null (Japan Qualified Invoice T-Number like "T7000000000002" if printed, else null),
  "line_items": [
    {
      "line_number": integer starting at 1,
      "sku": string | null,
      "description": string,
      "quantity": string decimal,
      "unit_price": string decimal,
      "line_discount_percent": string decimal (0-100, NEVER put VAT/tax rate here; use "0" if none),
      "line_discount": string decimal (flat amount, NEVER duplicate percentage discount; use "0" if none),
      "line_total": string decimal
    }
  ]
}

CRITICAL RULES:
1. Extract numbers EXACTLY as printed on the page — NEVER silently fix arithmetic errors, rounding drift, or malformed T-Numbers!
2. Normalize European comma-decimals ("1.234,56" -> "1234.56", "2 450,00" -> "2450.00").
3. If the document is a credit note (Avoir / Gutschrift / Credit Note), set document_type = "credit_note".
4. If the document is a packing list / delivery note, set document_type = "packing_list".
5. Output raw JSON only."""


def _handle_stop_signal(signum: int, _frame: Any) -> None:
    global _STOP_REQUESTED
    _STOP_REQUESTED = True


def _utc_now_iso() -> str:
    return dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def render_pdf_to_png_b64_list(pdf_path: Path, scale: float = 2.0) -> list[str]:
    """Render every PDF page strictly to visual PNG base64 strings (Track A visual-only, zero audio)."""
    try:
        import pypdfium2 as pdfium
    except ImportError as exc:
        raise RuntimeError(
            "pypdfium2 is required to render PDF pages to PNG. Install via: pip install -r requirements.txt"
        ) from exc

    doc = pdfium.PdfDocument(str(pdf_path))
    pages_b64: list[str] = []
    try:
        for idx in range(len(doc)):
            pil_img = doc[idx].render(scale=scale).to_pil().convert("RGB")
            buf = io.BytesIO()
            pil_img.save(buf, format="PNG", optimize=True)
            pages_b64.append(base64.b64encode(buf.getvalue()).decode("ascii"))
    finally:
        doc.close()
    return pages_b64


def format_vertex_usage_line(
    *,
    call_id: str,
    model: str,
    started_at: str,
    usage_metadata: dict[str, Any] | None,
    complete: bool,
    response_id: str | None = None,
) -> bytes:
    """Build ONE strict KEYED_RUN_VERTEX.md §4 usage JSONL record (<=8192 bytes, exact allowed keys)."""
    if not _CALL_ID_RE.match(call_id):
        raise ValueError(f"Invalid call_id for keyed-run: {call_id!r}")
    if model not in VERTEX_ALLOWED_MODELS:
        raise ValueError(f"Model {model!r} is not in VERTEX_ALLOWED_MODELS")
    record: dict[str, Any] = {
        "call_id": call_id,
        "model": model,
        "started_at": started_at,
        "usage_metadata": usage_metadata,
        "complete": bool(complete),
    }
    if isinstance(response_id, str) and _RESPONSE_ID_RE.match(response_id):
        record["response_id"] = response_id
    raw = (json.dumps(record, separators=(",", ":"), ensure_ascii=False) + "\n").encode("utf-8")
    if len(raw) > 8192:
        raise ValueError(f"Usage line exceeds 8192-byte keyed-run cap ({len(raw)} bytes)")
    return raw


def append_vertex_usage_line(usage_file: str | None, line_bytes: bytes) -> None:
    """Atomically append ONE line using O_APPEND and single write (never truncate or rewrite)."""
    if not usage_file:
        return
    fd = os.open(usage_file, os.O_WRONLY | os.O_APPEND)
    try:
        written = os.write(fd, line_bytes)
        if written != len(line_bytes):
            raise OSError(f"Short write to KEYED_RUN_USAGE_FILE ({written} != {len(line_bytes)})")
    finally:
        os.close(fd)


def _strip_json_fences(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return json.loads(cleaned)


def call_vertex_express(
    *,
    model: str,
    pages_png_b64: list[str],
    call_id: str,
    timeout_s: float = 90.0,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, str | None]:
    """Invoke Vertex AI Express official endpoint following KEYED_RUN_VERTEX.md §2-§4 strictly."""
    if model not in VERTEX_ALLOWED_MODELS:
        raise ValueError(
            f"Unsupported Vertex model {model!r}; allowed: {sorted(VERTEX_ALLOWED_MODELS)}"
        )
    api_key = os.environ.get("GOOGLE_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GOOGLE_API_KEY not set. Launch via ai-exec-root/scripts/keyed-run.sh --vertex.")
    usage_file = os.environ.get("KEYED_RUN_USAGE_FILE", "").strip() or None

    url = f"https://aiplatform.googleapis.com/v1/publishers/google/models/{model}:generateContent"
    parts: list[dict[str, Any]] = [
        {"text": "Extract all invoice fields and line items from these page image(s) into the required JSON schema."}
    ]
    for png_b64 in pages_png_b64:
        parts.append({"inlineData": {"mimeType": "image/png", "data": png_b64}})

    payload = {
        "systemInstruction": {"parts": [{"text": TRACK_A_SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {
            "temperature": 0.0,
            "maxOutputTokens": 16384,
            "responseMimeType": "application/json",
        },
        "labels": dict(VERTEX_LABELS),
    }
    body_bytes = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body_bytes,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        },
    )

    started_at = _utc_now_iso()
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            raw_resp = resp.read().decode("utf-8")
        data = json.loads(raw_resp)
    except urllib.error.HTTPError as exc:
        if 400 <= exc.code < 500:
            # Per KEYED_RUN_VERTEX.md §4: definite 4xx is NOT logged to usage file.
            return None, None, f"HTTP_{exc.code}"
        # 5xx: MUST write usage_metadata=null, complete=false!
        append_vertex_usage_line(
            usage_file,
            format_vertex_usage_line(
                call_id=call_id,
                model=model,
                started_at=started_at,
                usage_metadata=None,
                complete=False,
            ),
        )
        return None, None, f"HTTP_{exc.code}"
    except (OSError, urllib.error.URLError, json.JSONDecodeError, ValueError) as exc:
        # Timeout / disconnect / broken read: MUST write usage_metadata=null, complete=false!
        append_vertex_usage_line(
            usage_file,
            format_vertex_usage_line(
                call_id=call_id,
                model=model,
                started_at=started_at,
                usage_metadata=None,
                complete=False,
            ),
        )
        return None, None, f"TRANSPORT_ERROR:{type(exc).__name__}"

    usage_meta = data.get("usageMetadata")
    resp_id = data.get("responseId")
    append_vertex_usage_line(
        usage_file,
        format_vertex_usage_line(
            call_id=call_id,
            model=model,
            started_at=started_at,
            usage_metadata=usage_meta if isinstance(usage_meta, dict) else None,
            complete=True,
            response_id=resp_id if isinstance(resp_id, str) else None,
        ),
    )

    try:
        cand_text = data["candidates"][0]["content"]["parts"][0]["text"]
        parsed = _strip_json_fences(cand_text)
        return parsed, usage_meta if isinstance(usage_meta, dict) else None, None
    except (KeyError, IndexError, TypeError, ValueError, json.JSONDecodeError) as exc:
        return None, usage_meta if isinstance(usage_meta, dict) else None, f"PARSE_ERROR:{type(exc).__name__}"


def _resolve_anthropic_messages_url() -> str:
    base = os.environ.get("ANTHROPIC_BASE_URL", "").strip().rstrip("/")
    if not base:
        return "https://api.anthropic.com/v1/messages"
    if base.endswith("/v1/messages"):
        return base
    if base.endswith("/v1"):
        return f"{base}/messages"
    return f"{base}/v1/messages"


def _resolve_openai_chat_url() -> str:
    base = os.environ.get("OPENAI_BASE_URL", "").strip().rstrip("/")
    if not base:
        return "https://api.openai.com/v1/chat/completions"
    if base.endswith("/chat/completions"):
        return base
    return f"{base}/chat/completions"


def _to_plain_dict(obj: Any) -> dict[str, Any] | None:
    if obj is None:
        return None
    if isinstance(obj, dict):
        return obj
    if hasattr(obj, "model_dump"):
        dumped = obj.model_dump(exclude_none=True)
        return dumped if isinstance(dumped, dict) else None
    return None


def _is_anthropic_no_temp_model(model: str) -> bool:
    m = model.strip().lower()
    return ("-5" in m) or ("fable" in m)


def call_anthropic(
    *,
    model: str,
    pages_png_b64: list[str],
    timeout_s: float = 120.0,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, str | None, str | None]:
    """Invoke Anthropic Messages API (honors ANTHROPIC_API_KEY + ANTHROPIC_BASE_URL; zero key validation)."""
    api_key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY not set in environment.")
    content: list[dict[str, Any]] = []
    for png_b64 in pages_png_b64:
        content.append(
            {
                "type": "image",
                "source": {"type": "base64", "media_type": "image/png", "data": png_b64},
            }
        )
    content.append(
        {"type": "text", "text": "Extract all invoice fields and line items into the required JSON schema."}
    )

    try:
        import anthropic as anthropic_sdk
    except ImportError:
        anthropic_sdk = None

    if anthropic_sdk is not None:
        try:
            client = anthropic_sdk.Anthropic(timeout=timeout_s)
            kwargs: dict[str, Any] = {
                "model": model,
                "max_tokens": 8192,
                "system": TRACK_A_SYSTEM_PROMPT,
                "messages": [{"role": "user", "content": content}],
            }
            if not _is_anthropic_no_temp_model(model):
                kwargs["temperature"] = 0.0
            resp = client.messages.create(**kwargs)
            usage = _to_plain_dict(getattr(resp, "usage", None))
            resp_model = getattr(resp, "model", None)
            text_blocks = [b.text for b in getattr(resp, "content", []) if getattr(b, "type", None) == "text"]
            return _strip_json_fences("\n".join(text_blocks)), usage, resp_model, None
        except Exception as exc:  # noqa: BLE001 - optional third-party SDK exception hierarchy
            status = getattr(exc, "status_code", None)
            if isinstance(status, int):
                return None, None, None, f"HTTP_{status}"
            return None, None, None, f"SDK_ERROR:{type(exc).__name__}"

    payload: dict[str, Any] = {
        "model": model,
        "max_tokens": 8192,
        "system": TRACK_A_SYSTEM_PROMPT,
        "messages": [{"role": "user", "content": content}],
    }
    if not _is_anthropic_no_temp_model(model):
        payload["temperature"] = 0.0
    req = urllib.request.Request(
        _resolve_anthropic_messages_url(),
        data=json.dumps(payload, separators=(",", ":")).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return None, None, None, f"HTTP_{exc.code}"
    except (OSError, urllib.error.URLError, json.JSONDecodeError, ValueError) as exc:
        return None, None, None, f"TRANSPORT_ERROR:{type(exc).__name__}"

    usage = data.get("usage") if isinstance(data.get("usage"), dict) else None
    resp_model = data.get("model") if isinstance(data.get("model"), str) else None
    try:
        text_blocks = [b["text"] for b in data.get("content", []) if b.get("type") == "text"]
        return _strip_json_fences("\n".join(text_blocks)), usage, resp_model, None
    except (KeyError, IndexError, TypeError, ValueError, json.JSONDecodeError) as exc:
        return None, usage, resp_model, f"PARSE_ERROR:{type(exc).__name__}"


def _is_openai_reasoning_model(model: str) -> bool:
    m = model.strip().lower()
    return m.startswith(("o1", "o3", "o4", "gpt-5"))


def call_openai(
    *,
    model: str,
    pages_png_b64: list[str],
    timeout_s: float = 90.0,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, str | None, str | None]:
    """Invoke OpenAI Chat Completions API (honors OPENAI_API_KEY + OPENAI_BASE_URL; zero key validation)."""
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY not set in environment.")
    user_content: list[dict[str, Any]] = [
        {"type": "text", "text": "Extract all invoice fields and line items into the required JSON schema."}
    ]
    for png_b64 in pages_png_b64:
        user_content.append(
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{png_b64}", "detail": "high"}}
        )

    try:
        import openai as openai_sdk
    except ImportError:
        openai_sdk = None

    messages = [
        {"role": "system", "content": TRACK_A_SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]

    if openai_sdk is not None:
        try:
            client = openai_sdk.OpenAI(timeout=timeout_s)
            kwargs: dict[str, Any] = {
                "model": model,
                "response_format": {"type": "json_object"},
                "messages": messages,
            }
            if not _is_openai_reasoning_model(model):
                kwargs["temperature"] = 0.0
            resp = client.chat.completions.create(**kwargs)
            usage = _to_plain_dict(getattr(resp, "usage", None))
            resp_model = getattr(resp, "model", None)
            content = resp.choices[0].message.content or ""
            return _strip_json_fences(content), usage, resp_model, None
        except Exception as exc:  # noqa: BLE001 - optional third-party SDK exception hierarchy
            status = getattr(exc, "status_code", None)
            if isinstance(status, int):
                return None, None, None, f"HTTP_{status}"
            return None, None, None, f"SDK_ERROR:{type(exc).__name__}"

    payload: dict[str, Any] = {
        "model": model,
        "response_format": {"type": "json_object"},
        "messages": messages,
    }
    if not _is_openai_reasoning_model(model):
        payload["temperature"] = 0.0
    req = urllib.request.Request(
        _resolve_openai_chat_url(),
        data=json.dumps(payload, separators=(",", ":")).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return None, None, None, f"HTTP_{exc.code}"
    except (OSError, urllib.error.URLError, json.JSONDecodeError, ValueError) as exc:
        return None, None, None, f"TRANSPORT_ERROR:{type(exc).__name__}"

    usage = data.get("usage") if isinstance(data.get("usage"), dict) else None
    resp_model = data.get("model") if isinstance(data.get("model"), str) else None
    try:
        content = data["choices"][0]["message"]["content"]
        return _strip_json_fences(content), usage, resp_model, None
    except (KeyError, IndexError, TypeError, ValueError, json.JSONDecodeError) as exc:
        return None, usage, resp_model, f"PARSE_ERROR:{type(exc).__name__}"


def _safe_slug(s: str) -> str:
    return re.sub(r"[^a-zA-Z0-9._-]+", "_", s).strip("_")


def _accumulate_usage(totals: dict[str, int], usage: dict[str, Any] | None, prefix: str = "") -> None:
    if not isinstance(usage, dict):
        return
    for key, val in usage.items():
        full_key = f"{prefix}.{key}" if prefix else str(key)
        if isinstance(val, int) and not isinstance(val, bool):
            totals[full_key] = totals.get(full_key, 0) + val
        elif isinstance(val, dict):
            _accumulate_usage(totals, val, prefix=full_key)


def _run_single_target(
    *,
    provider: str,
    model: str,
    entries: list[dict[str, Any]],
    rendered_pages: dict[str, list[str]],
    output: Path | None,
    call_counter_start: int = 1,
    workers: int = 1,
    resume: bool = False,
) -> tuple[int, int]:
    """Run one provider:model target across entries. Returns (exit_code, next_call_counter)."""
    out_path = output or (BASELINES_DIR / f"track_a_{_safe_slug(provider)}_{_safe_slug(model)}_predictions.json")
    meta_path = out_path.with_name(out_path.stem.replace("_predictions", "") + "_meta.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    run_started = _utc_now_iso()
    results_by_id: dict[str, dict[str, Any]] = {}
    if resume and out_path.exists():
        try:
            existing = json.loads(out_path.read_text(encoding="utf-8"))
            if isinstance(existing, list):
                for rec in existing:
                    if isinstance(rec, dict) and rec.get("id") and not rec.get("error") and isinstance(rec.get("prediction"), dict) and rec["prediction"]:
                        results_by_id[str(rec["id"])] = rec
        except (OSError, json.JSONDecodeError):
            pass

    lock = threading.Lock()
    call_idx_box = [call_counter_start]
    entry_order = [e["id"] for e in entries]

    def _next_call_id() -> str:
        with lock:
            cid = f"c-{call_idx_box[0]:06d}"
            call_idx_box[0] += 1
            return cid

    def _flush_checkpoint() -> None:
        ordered = [results_by_id[i] for i in entry_order if i in results_by_id]
        out_path.write_text(json.dumps(ordered, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    def _process_entry(idx: int, entry: dict[str, Any]) -> None:
        if _STOP_REQUESTED:
            return
        inv_id = entry["id"]
        if inv_id in results_by_id:
            print(f"[{provider}:{model}] [{idx:02d}/{len(entries)}] {inv_id} SKIPPED (resume)")
            return
        pages_b64 = rendered_pages[inv_id]

        t0 = time.monotonic()
        pred: dict[str, Any] | None = None
        usage: dict[str, Any] | None = None
        resp_model: str | None = None
        err: str | None = None

        max_attempts = 3
        for attempt in range(1, max_attempts + 1):
            if _STOP_REQUESTED:
                return
            call_id = _next_call_id()
            if provider == "vertex":
                pred, usage, err = call_vertex_express(
                    model=model,
                    pages_png_b64=pages_b64,
                    call_id=call_id,
                    timeout_s=120.0,
                )
                # On Vertex: retry ONLY on 429 (4xx not logged to usage file); NEVER retry 5xx/timeout.
                if err == "HTTP_429" and attempt < max_attempts and not _STOP_REQUESTED:
                    time.sleep(2.0 * attempt)
                    continue
                break
            if provider == "anthropic":
                pred, usage, resp_model, err = call_anthropic(
                    model=model, pages_png_b64=pages_b64, timeout_s=120.0
                )
            else:
                pred, usage, resp_model, err = call_openai(
                    model=model, pages_png_b64=pages_b64, timeout_s=120.0
                )
            if err in {"HTTP_429", "HTTP_500", "HTTP_502", "HTTP_503", "HTTP_529"} and attempt < max_attempts and not _STOP_REQUESTED:
                time.sleep(2.0 * attempt)
                continue
            break

        elapsed_ms = int((time.monotonic() - t0) * 1000)
        record: dict[str, Any] = {
            "id": inv_id,
            "filename": entry["filename"],
            "provider": provider,
            "model": model,
            "extraction_mode": "track_a_visual",
            "latency_ms": elapsed_ms,
            "usage": usage,
        }
        if resp_model:
            record["response_model"] = resp_model

        if err or not isinstance(pred, dict):
            print(f"[{provider}:{model}] [{idx:02d}/{len(entries)}] {inv_id} ERROR={err} ({elapsed_ms}ms)")
            record["error"] = err or "EMPTY_PREDICTION"
            record["prediction"] = {}
        else:
            print(f"[{provider}:{model}] [{idx:02d}/{len(entries)}] {inv_id} OK ({elapsed_ms}ms, pages={len(pages_b64)})")
            record["prediction"] = pred

        with lock:
            results_by_id[inv_id] = record
            _flush_checkpoint()

    max_w = max(1, min(workers, 6))
    if max_w == 1:
        for idx, entry in enumerate(entries, start=1):
            if _STOP_REQUESTED:
                print(
                    f"STOP_SIGNAL_RECEIVED before [{provider}:{model}] invoice #{idx} ({entry['id']}); saving partial checkpoint.",
                    file=sys.stderr,
                )
                break
            _process_entry(idx, entry)
    else:
        with ThreadPoolExecutor(max_workers=max_w) as pool:
            futs = [pool.submit(_process_entry, idx, entry) for idx, entry in enumerate(entries, start=1)]
            for fut in as_completed(futs):
                fut.result()

    predictions = [results_by_id[i] for i in entry_order if i in results_by_id]
    latencies_ms = [int(r.get("latency_ms", 0)) for r in predictions]
    usage_totals: dict[str, int] = {}
    errors = 0
    for r in predictions:
        _accumulate_usage(usage_totals, r.get("usage"))
        if r.get("error"):
            errors += 1

    meta = {
        "provider": provider,
        "model": model,
        "started_at": run_started,
        "finished_at": _utc_now_iso(),
        "completed_count": len(predictions),
        "target_count": len(entries),
        "error_count": errors,
        "stopped_early": _STOP_REQUESTED,
        "usage_totals": usage_totals,
        "p50_latency_ms": sorted(latencies_ms)[len(latencies_ms) // 2] if latencies_ms else 0,
        "max_latency_ms": max(latencies_ms) if latencies_ms else 0,
        "predictions_file": str(out_path.relative_to(ROOT)),
    }
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"DONE [{provider}:{model}]: {len(predictions)}/{len(entries)} invoices -> {out_path} (errors={errors})")
    return (0 if (not _STOP_REQUESTED and errors == 0) else 1), call_idx_box[0]


def main() -> int:
    signal.signal(signal.SIGTERM, _handle_stop_signal)
    signal.signal(signal.SIGINT, _handle_stop_signal)

    parser = argparse.ArgumentParser(
        description="Run Track A visual-only extraction benchmark across all 40 synthetic PDFs."
    )
    parser.add_argument("--provider", choices=("vertex", "anthropic", "openai"), default=None)
    parser.add_argument("--model", default=None, help="Exact provider model identifier (with --provider).")
    parser.add_argument(
        "--run",
        action="append",
        default=[],
        help="Repeatable provider:model spec (e.g. --run anthropic:claude-sonnet-4-5-20250929 --run openai:gpt-4o).",
    )
    parser.add_argument("--limit", type=int, default=40, help="Max invoices to run (default: 40).")
    parser.add_argument("--workers", type=int, default=1, help="Concurrent request workers (1-6, default: 1).")
    parser.add_argument("--resume", action="store_true", help="Skip already-succeeded invoices in existing output JSON.")
    parser.add_argument("--scale", type=float, default=2.0, help="PDF rasterization scale (default: 2.0 = 144 DPI).")
    parser.add_argument("--output", type=Path, default=None, help="Output predictions JSON path (single-target only).")
    parser.add_argument("--dry-run", action="store_true", help="Render all PDFs & validate usage format ($0 spend).")
    args = parser.parse_args()

    targets: list[tuple[str, str]] = []
    for spec in args.run:
        if ":" not in spec:
            print(f"ERROR: --run expects provider:model, got {spec!r}", file=sys.stderr)
            return 2
        prov, mod = spec.split(":", 1)
        prov, mod = prov.strip(), mod.strip()
        if prov not in {"vertex", "anthropic", "openai"} or not mod:
            print(f"ERROR: invalid --run spec {spec!r}", file=sys.stderr)
            return 2
        targets.append((prov, mod))
    if args.provider or args.model:
        if not (args.provider and args.model):
            print("ERROR: --provider and --model must be given together.", file=sys.stderr)
            return 2
        targets.append((args.provider, args.model))
    if not targets:
        print("ERROR: specify either --provider + --model or one/more --run provider:model.", file=sys.stderr)
        return 2
    if args.output and len(targets) > 1:
        print("ERROR: --output cannot be combined with multiple --run targets.", file=sys.stderr)
        return 2

    for prov, mod in targets:
        if prov == "vertex" and mod not in VERTEX_ALLOWED_MODELS:
            print(
                f"ERROR: Vertex model {mod!r} is not in allowlist {sorted(VERTEX_ALLOWED_MODELS)}",
                file=sys.stderr,
            )
            return 2

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    entries = manifest["invoices"][: max(1, min(args.limit, len(manifest["invoices"])))]

    if args.dry_run:
        total_pages = 0
        for entry in entries:
            pages = render_pdf_to_png_b64_list(PDFS_DIR / entry["filename"], scale=args.scale)
            assert len(pages) >= 1, f"{entry['filename']} rendered 0 pages"
            total_pages += len(pages)
        for prov, mod in targets:
            if prov == "vertex":
                sample_line = format_vertex_usage_line(
                    call_id="c-000001",
                    model=mod,
                    started_at=_utc_now_iso(),
                    usage_metadata={"promptTokenCount": 1200, "candidatesTokenCount": 300, "totalTokenCount": 1500},
                    complete=True,
                    response_id="dryrun_resp_01",
                )
                parsed = json.loads(sample_line.decode("utf-8"))
                assert set(parsed.keys()) == {"call_id", "model", "started_at", "usage_metadata", "complete", "response_id"}
        print(
            f"DRY_RUN_OK: targets={[f'{p}:{m}' for p, m in targets]} "
            f"invoices={len(entries)} total_png_pages={total_pages} zero_audio=true"
        )
        return 0

    # Pre-render all PDFs once on the main thread (PDFium is not thread-safe!).
    rendered_pages: dict[str, list[str]] = {}
    for entry in entries:
        rendered_pages[entry["id"]] = render_pdf_to_png_b64_list(PDFS_DIR / entry["filename"], scale=args.scale)

    overall_rc = 0
    call_counter = 1
    for prov, mod in targets:
        if _STOP_REQUESTED:
            overall_rc = 1
            break
        rc, call_counter = _run_single_target(
            provider=prov,
            model=mod,
            entries=entries,
            rendered_pages=rendered_pages,
            output=args.output,
            call_counter_start=call_counter,
            workers=args.workers,
            resume=args.resume,
        )
        if rc != 0:
            overall_rc = rc
    return overall_rc


if __name__ == "__main__":
    raise SystemExit(main())
