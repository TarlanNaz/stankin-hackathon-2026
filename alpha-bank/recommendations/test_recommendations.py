import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from recommendations import Thresholds, analyze_process


def make_process(action: str, *durations: float, policy: str = "allow") -> dict:
    return {
        "process_id": "test-process",
        "steps": [
            {
                "step_id": str(index),
                "name": f"Этап {index}",
                "action_type": action,
                "processing_min": 0,
                "waiting_min": duration,
                "automation_policy": policy,
                "next_steps": [str(index + 1)] if index < len(durations) else [],
            }
            for index, duration in enumerate(durations, start=1)
        ],
    }


class RecommendationRegressionTests(unittest.TestCase):
    def test_piped_cli_json_survives_windows_oem_decoding(self):
        process = make_process("validation", 30)
        env = {**os.environ, "BETTERTOKEN_API_KEY": ""}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "process.json"
            path.write_text(json.dumps(process, ensure_ascii=False), encoding="utf-8-sig")
            for script in ("recommendations.py", "recommendations_llm.py"):
                with self.subTest(script=script):
                    result = subprocess.check_output(
                        [sys.executable, "-B", str(Path(__file__).with_name(script)), str(path)], env=env,
                    )
                    report = json.loads(result.decode("cp866"))
                    self.assertEqual(report["findings"][0]["step_name"], "Этап 1")
                    self.assertIn("ожидания процесса", report["findings"][0]["signals"][0]["explanation"])

    def test_equal_totals_keep_input_order_despite_float_roundoff(self):
        process = make_process("validation", 0.3, 0.2, 0.300000000000001)
        process["steps"][1]["processing_min"] = 0.1
        report = analyze_process(process, thresholds=Thresholds(0, 0, 0, 0))
        self.assertEqual([finding["step_id"] for finding in report["findings"]], ["3", "1", "2"])
        self.assertEqual([finding["priority_minutes"] for finding in report["findings"][1:]], [0.3, 0.3])

    def test_summary_mentions_time_hypotheses_only_when_proposed(self):
        process = make_process("approval", 0, policy="manual_only")
        process["steps"][0]["processing_min"] = 30
        manual_report = analyze_process(process)
        self.assertIn("Числовых изменений времени пока нет", manual_report["summary"])
        self.assertNotIn("Предложенные значения времени", manual_report["summary"])

        process["steps"][0]["waiting_min"] = 30
        self.assertIn("Предложенные значения времени", analyze_process(process)["summary"])

    def test_explanation_keeps_fractional_threshold(self):
        process = make_process("validation", 20.25, 79.75)
        report = analyze_process(process, thresholds=Thresholds(waiting_share=0.2025))
        signal, = report["findings"][1]["signals"]
        self.assertIn("(20.25%)", signal["explanation"])
        self.assertIn("15 мин и 20.25%", signal["explanation"])

    def test_equal_waits_qualify_at_twenty_percent(self):
        report = analyze_process(make_process("validation", *([15.08] * 5)))
        self.assertEqual(len(report["findings"]), 5)
        for finding in report["findings"]:
            self.assertEqual(finding["signals"][0]["kind"], "waiting")
            self.assertAlmostEqual(finding["signals"][0]["share"], 0.20)

    def test_processing_share_boundary_excludes_a_shorter_step(self):
        process = make_process("validation", 15.08, 15.08, 15.08, 15.08, 30.0)
        for step in process["steps"]:
            step["processing_min"] = step["waiting_min"]
            step["waiting_min"] = 0
        report = analyze_process(process, thresholds=Thresholds(processing_share=0.20))
        self.assertEqual([finding["step_id"] for finding in report["findings"]], ["5"])

    def test_manual_approval_keeps_review_policy_without_a_draft(self):
        process = make_process("approval", 0, policy="human_review")
        process["steps"][0]["processing_min"] = 30
        finding, = analyze_process(process)["findings"]
        self.assertEqual(finding["automation_policy"], "human_review")
        self.assertEqual(finding["execution_mode"], "manual")
        self.assertNotIn("черновик", finding["constraint"])
        self.assertEqual(finding["measures"][0]["technology"], "manual")
        self.assertIsNone(finding["measures"][0]["hypothesis"])

    def test_actual_draft_uses_human_review(self):
        process = make_process("document_processing", 0, policy="human_review")
        process["steps"][0]["processing_min"] = 30
        finding, = analyze_process(process)["findings"]
        self.assertEqual(finding["execution_mode"], "human_review")
        self.assertIn("черновик", finding["constraint"])
