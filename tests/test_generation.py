import subprocess
import sys
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from taskmind.automation.generator import candidate_id, generate_robot
from taskmind.discovery.fragments import discover
from taskmind.ingestion.json_reader import read_events


LOG = Path(__file__).resolve().parents[1] / "simulation/abstraction/final/events.json"


class GenerationTests(unittest.TestCase):
    def setUp(self):
        self.patterns = discover(read_events(LOG))
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.output = Path(directory.name) / "scenario.robot"

    def test_selected_sequence_and_runtime_parameters(self):
        pattern = next(p for p in self.patterns if p.actions[0][2] == "client_id")
        generate_robot(pattern, self.output)
        suite = self.output.read_text(encoding="utf-8").splitlines()
        self.assertIn("Test Setup    Open CRM    ${URL}", suite)
        self.assertEqual(suite[-4:], [
            "    Fill Field    css=#client-id    ${CLIENT_ID}",
            "    Click Element    css=#client-search",
            "    Click Element    css=#open-contracts",
            "    Verify Contracts    ${CLIENT_ID}",
        ])
        self.assertEqual(candidate_id(pattern), candidate_id(replace(pattern, case_count=99)))

    def run_generation(self, identifier):
        return subprocess.run(
            [sys.executable, "-m", "taskmind.interfaces.cli", "generate", str(LOG),
             "--candidate", identifier, "--output", str(self.output)],
            text=True, capture_output=True,
        )

    def test_background_candidate_fails_before_writing(self):
        background = next(p for p in self.patterns if p.actions[0][2] == "settings")
        result = self.run_generation(candidate_id(background))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unsupported CRM action: crm/navigate/settings", result.stderr)
        self.assertFalse(self.output.exists())

    def test_unknown_candidate_preserves_existing_file(self):
        self.output.write_text("existing", encoding="utf-8")
        result = self.run_generation("unknown")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("candidate not found", result.stderr)
        self.assertEqual(self.output.read_text(encoding="utf-8"), "existing")
