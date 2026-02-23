import pathlib
import subprocess
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "context_guardian_probe.py"
FIXTURES = ROOT / "tests" / "fixtures" / "context_guardian_probe"


class ContextGuardianProbeTests(unittest.TestCase):
    def run_fixture(self, name: str) -> str:
        p = subprocess.run(
            [
                "python3",
                str(SCRIPT),
                "orchestrator-main",
                "--no-cache",
                "--fixture",
                str(FIXTURES / name),
            ],
            text=True,
            capture_output=True,
            check=True,
        )
        return p.stdout.strip()

    def test_sanity_downgrades_false_emergency_when_metadata_below_threshold(self):
        out = self.run_fixture("emergency_false_positive.json")
        self.assertTrue(out.startswith("WARN "), out)
        self.assertIn("source=token_metadata", out)
        self.assertIn("confidence=high", out)
        self.assertIn("sanityAdjusted=true", out)

    def test_heuristic_output_is_annotated_without_sanity_adjustment(self):
        out = self.run_fixture("heuristic_warn.json")
        self.assertTrue(out.startswith("WARN "), out)
        self.assertIn("source=heuristic", out)
        self.assertIn("confidence=low", out)
        self.assertIn("sanityAdjusted=false", out)


if __name__ == "__main__":
    unittest.main()
