import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from taskmind.discovery.fragments import Occurrence, discover
from taskmind.discovery.semantic import group_actions
from taskmind.ingestion.json_reader import read_events
from taskmind.interfaces.cli import main


ROOT = Path(__file__).resolve().parents[1]
SAMPLE = read_events(ROOT / "tests/fixtures/events_valid.json")


class SemanticTests(unittest.TestCase):
    def test_equivalence_and_context(self):
        sample = SAMPLE[1]
        alias = replace(sample, element_id="lookup", element_text="Искать клиента")
        other = replace(sample, element_id="delete", element_text="Удалить клиента")
        field = replace(sample, event_type="input")
        app = replace(sample, application="other")
        events = [alias, sample, other, field, app]

        def encode(texts):
            return [(0, 1) if "Удалить" in text else (1, 0) for text in texts]

        mapping = group_actions(events, encode, 0.7)
        keys = [(e.application, e.event_type, e.element_id) for e in events]
        representatives = [mapping[key] for key in keys]
        self.assertEqual(representatives[0], representatives[1])
        self.assertEqual(len(set(representatives)), 4)
        self.assertEqual(mapping, group_actions(events[::-1], encode, 0.7))

    def test_cli_semantic_gap_with_fixed_embeddings(self):
        log = ROOT / "simulation/abstraction/final/events.json"
        # Unique texts have orthogonal vectors so only identical action keys merge.
        def encode(texts):
            return [[float(i == j) for j in range(len(texts))] for i in range(len(texts))]

        args = ["taskmind", "discover", str(log), "--mode", "semantic-gap", "--show-spans"]
        with patch("sys.argv", args), patch("taskmind.interfaces.cli.MiniLM", return_value=encode):
            with patch("builtins.print") as output:
                main()
        self.assertIn("final-05[1..4]", str(output.call_args_list))


class GapTests(unittest.TestCase):
    def test_gap_positions_competition_and_case_boundaries(self):
        first, middle, last = SAMPLE
        events = []
        for case in ("a", "b"):
            steps = (first, middle, replace(middle, element_id="extra"), last)
            events.extend(replace(e, case_id=case, sequence_number=i * 10) for i, e in enumerate(steps))
        patterns = discover(reversed(events), allow_gap=True)
        spans = [span for pattern in patterns for span in pattern.occurrences]
        self.assertIn(Occurrence("a", 0, 30), spans)
        self.assertEqual(len(spans), len(set(spans)))
        self.assertEqual(discover(events[:2] + events[-2:], min_cases=1, allow_gap=True), [])

    def test_only_one_internal_skip(self):
        first, middle, last = SAMPLE
        chain = (first, middle, replace(middle, element_id="extra1"),
                 replace(middle, element_id="extra2"), last)
        trace = [replace(e, sequence_number=i) for i, e in enumerate(chain)]
        spans = {s for p in discover(trace, min_cases=1, allow_gap=True) for s in p.occurrences}
        self.assertNotIn(Occurrence(first.case_id, 0, 4), spans)
