#!/usr/bin/env python3
"""Offline unit tests for gemini-decisions call_decision.py."""

import tempfile
import unittest
from pathlib import Path

from call_decision import (
    annotate_answer,
    build_file_input,
    build_inputs,
    build_payload,
    decide_choice,
    decide_noul,
    decide_score,
    parse_options,
)


class TestCallDecision(unittest.TestCase):
    def test_parse_options_key_value_and_bare(self) -> None:
        self.assertEqual(
            parse_options(["a=選項A", "b=選項B"]),
            {"a": "選項A", "b": "選項B"},
        )
        self.assertEqual(
            parse_options(["支持", "矛盾", "無關"]),
            {"支持": "支持", "矛盾": "矛盾", "無關": "無關"},
        )
        with self.assertRaises(ValueError):
            parse_options(["only_one"])

    def test_annotate_answer_noul_and_score(self) -> None:
        noul = annotate_answer({"type": "noul", "noul": 0.12, "confidence": 0.88}, threshold=0.8)
        self.assertFalse(noul["decision"])
        self.assertEqual(noul["route"], "accept")

        low_conf = annotate_answer({"type": "noul", "noul": 0.55, "confidence": 0.55}, threshold=0.8)
        self.assertTrue(low_conf["decision"])
        self.assertEqual(low_conf["route"], "fallback")

        score = annotate_answer(
            {
                "type": "score",
                "score": 2.93,
                "confidence": 0.91,
                "legend": {"0": "低", "1": "中低", "2": "中", "3": "高", "4": "極高"},
            },
            threshold=0.75,
        )
        self.assertEqual(score["label"], "高")
        self.assertEqual(score["route"], "accept")

    def test_build_file_input_pdf(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pdf = Path(tmp) / "sample.pdf"
            pdf.write_bytes(b"%PDF-1.4\nfake")
            item = build_file_input(pdf)
            self.assertEqual(item["type"], "document")
            self.assertEqual(item["mime_type"], "application/pdf")
            self.assertTrue(item["data"])

    def test_dry_run_modes(self) -> None:
        res_noul = decide_noul("是否相關？", context="測試內容", dry_run=True)
        self.assertTrue(res_noul["dry_run"])
        self.assertEqual(res_noul["payload"]["model"], "gemini-decision-2")
        self.assertEqual(res_noul["payload"]["questions"]["q"]["type"], "noul")

        res_choice = decide_choice("分類", ["A=甲", "B=乙"], context="測試", dry_run=True)
        self.assertEqual(res_choice["payload"]["questions"]["q"]["criteria"], {"A": "甲", "B": "乙"})

        res_score = decide_score("評分", ["差", "中", "優"], context="測試", dry_run=True)
        self.assertEqual(res_score["payload"]["questions"]["q"]["criteria"], ["差", "中", "優"])

    def test_payload_validation(self) -> None:
        with self.assertRaises(ValueError):
            build_inputs()
        with self.assertRaises(ValueError):
            build_payload([{"type": "text", "text": "x"}], {})


if __name__ == "__main__":
    unittest.main()
