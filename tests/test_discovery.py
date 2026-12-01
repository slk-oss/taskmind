import subprocess
import sys
import unittest
from dataclasses import replace
from pathlib import Path

from taskmind.discovery.fragments import Occurrence, discover
from taskmind.evaluation.occurrences import evaluate
from taskmind.ingestion.json_reader import read_events


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/fixtures/three_cases.json"
DEMO = ROOT / "simulation/demo"


class DiscoveryTests(unittest.TestCase):
    def test_interleaved_reversed_cases_and_stable_action_key(self):
        events = read_events(FIXTURE)
        events[3] = replace(events[3], element_text="Идентификатор клиента")
        shuffled = events[2::3] + events[1::3] + events[::3]
        patterns = discover(shuffled)
        self.assertEqual(patterns, discover(events))
        self.assertEqual(len(patterns), 1)
        self.assertEqual(patterns[0].occurrences, (
            Occurrence("case-001", 1, 3), Occurrence("case-002", 1, 3),
        ))
        self.assertEqual(patterns[0].actions[0], ("demo_crm", "input", "client_id_input"))

    def test_windows_end_at_case_boundary(self):
        events = read_events(FIXTURE)
        self.assertEqual(discover(events[:2] + events[3:5], min_cases=1), [])

    def test_overlapping_windows_and_unique_cases(self):
        sample = read_events(FIXTURE)
        events = [replace(sample[0], sequence_number=i) for i in (0, 3, 5)]
        self.assertEqual(discover(events, length=2), [])
        events.extend(replace(sample[3], sequence_number=i) for i in (1, 2))
        pattern, = discover(events, length=2)
        self.assertEqual(pattern.case_count, 2)
        self.assertEqual(pattern.occurrences, (
            Occurrence("case-001", 0, 3), Occurrence("case-001", 3, 5),
            Occurrence("case-002", 1, 2),
        ))

    def test_exact_matching_consumes_label_once(self):
        hit = Occurrence("a", 3, 7)
        miss = Occurrence("b", 3, 7)
        shifted = Occurrence("b", 4, 7)
        score = evaluate([hit, hit, shifted], {hit, miss})
        self.assertEqual((score.hits, score.false_positives, score.misses), (1, [hit, shifted], [miss]))
        self.assertEqual((score.precision, score.recall, score.f1), (1 / 3, 1 / 2, 0.4))


class CliTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "taskmind.interfaces.cli", *args],
            text=True, capture_output=True,
        )

    def test_three_cases(self):
        result = self.run_cli("discover", FIXTURE, "--show-spans")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("cases=3 patterns=1", result.stdout)
        self.assertIn("client_contracts_page | occurrences=2 cases=2/3", result.stdout)
        self.assertIn("case-001[1..3], case-002[1..3]", result.stdout)

    def test_cli_thresholds(self):
        result = self.run_cli("discover", FIXTURE, "--length", "2", "--min-cases", "3")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("occurrences=3 cases=3/3", result.stdout)

    def test_bad_length(self):
        result = self.run_cli("discover", FIXTURE, "--length", "0")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("must be positive", result.stderr)

    def test_demo_evaluation(self):
        result = self.run_cli("evaluate", DEMO / "events.json", DEMO / "labels.json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("TP=18 FP=4 FN=2", result.stdout)
        self.assertIn("precision=0.818 recall=0.900 F1=0.857", result.stdout)
