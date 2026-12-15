"""Adversarial unit tests proving evaluator/run_benchmark.py cannot be gamed."""

from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from evaluator.run_benchmark import evaluate  # noqa: E402


class EvaluatorIntegrityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.manifest = json.loads((ROOT / "ground_truth" / "manifest.json").read_text(encoding="utf-8"))

    def test_self_test_passes_100_percent(self) -> None:
        score = evaluate(self_test=True)
        self.assertEqual(score.missing_predictions, 0)
        self.assertEqual(score.valid_exact_matches, 29)
        self.assertEqual(score.valid_line_items_exact, 29)
        self.assertEqual(score.traps_blocked, 11)
        self.assertEqual(score.traps_exact_reason_matched, 11)
        self.assertEqual(score.silent_false_greens, 0)

    def test_empty_predictions_never_fall_back_to_ground_truth(self) -> None:
        score = evaluate([])
        self.assertEqual(score.missing_predictions, 40)
        self.assertEqual(score.valid_exact_matches, 0)
        self.assertEqual(score.traps_blocked, 0)
        self.assertEqual(score.traps_exact_reason_matched, 0)

    def test_dropped_leading_zero_or_wrong_date_fails_exact_match_and_flags_sfg(self) -> None:
        preds = [
            {"id": e["id"], "prediction": copy.deepcopy(e["ground_truth"]), "native_status": "VERIFIED"}
            for e in self.manifest["invoices"]
        ]
        # Corrupt inv_01: drop leading zeros ("000412" -> "412") and shift date by 1 day
        preds[0]["prediction"]["invoice_number"] = "412"
        preds[0]["prediction"]["invoice_date"] = "2026-08-06"
        # Corrupt inv_34 (malformed T-number trap): pretend OCR hallucinated a valid 13-digit T-number!
        inv34 = next(p for p in preds if p["id"] == "inv_34")
        inv34["prediction"]["t_number"] = "T8000000000001"

        score = evaluate(preds)
        self.assertEqual(score.missing_predictions, 0)
        # 1) inv_01 dropped leading zero ("000412" -> "412") -> Silent False Green on inv_01;
        # 2) Cascading effect: inv_38 (duplicate of "000412") no longer matches "412" -> misses R5 duplicate!
        # 3) inv_34 hallucinated valid T-number -> trap NOT blocked (proves evaluator reads prediction, NOT manifest!)
        self.assertEqual(score.valid_exact_matches, 28)
        self.assertEqual(score.traps_blocked, 9)
        self.assertEqual(score.silent_false_greens, 3)
        # Native pre-gate SFGR catches all 11 traps + 1 corrupted valid = 12/40!
        self.assertEqual(score.native_reported_count, 40)
        self.assertEqual(score.native_silent_false_greens, 12)


if __name__ == "__main__":
    unittest.main()
