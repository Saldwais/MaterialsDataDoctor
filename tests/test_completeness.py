import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from materialsdatadoctor.completeness import check_plan
from materialsdatadoctor.doctor import validate

ROOT = Path(__file__).resolve().parents[1]

def encode(value):
    return json.dumps(value).encode("utf-8")

def csv_data(*rows):
    return (chr(10).join(["sample_id,measurement_type,replicate_id,value,unit", *rows]) + chr(10)).encode()

class CompletenessTests(unittest.TestCase):
    def test_excluded_and_duplicate_rows_do_not_complete_plan(self):
        report = validate(csv_data(
            "A,thickness,1,10,nm",
            "A,thickness,2,11,nm",
            "A,thickness,2,11,nm",
            "A,thickness,3,bad,nm",
            "A,mass,1,2,mg"))
        plan = [
            {"sample_id": "A", "measurement_type": "thickness", "min_replicates": 3},
            {"sample_id": "B", "measurement_type": "mass", "min_replicates": 1},
        ]
        out = check_plan(report, encode(plan))
        self.assertFalse(out["complete"])
        a, b = out["groups"]
        self.assertEqual((a["status"], a["accepted_replicates"], a["missing_replicates"]),
                         ("insufficient", 1, 2))
        self.assertEqual(b["status"], "missing")
        self.assertEqual(out["unexpected_groups"],
                         [{"sample_id": "A", "measurement_type": "mass", "accepted_replicates": 1}])

    def test_invalid_plans_are_rejected(self):
        report = validate((ROOT / "examples/measurements.csv").read_bytes())
        good = {"sample_id": "synthetic-A", "measurement_type": "mass", "min_replicates": 2}
        for plan in ([], {}, [good, good], [dict(good, min_replicates=True)],
                     [dict(good, min_replicates=0)], [dict(good, measurement_type="unknown")],
                     [dict(good, sample_id=" synthetic-A")]):
            with self.subTest(plan=plan), self.assertRaises(ValueError):
                check_plan(report, encode(plan))
        with self.assertRaises(ValueError):
            check_plan(report, b'[{"sample_id":"A","sample_id":"B","measurement_type":"mass","min_replicates":1}]')

    def test_cli_writes_incomplete_report_and_exits_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "report.json"
            p = subprocess.run([sys.executable, "-m", "materialsdatadoctor",
                                "examples/measurements.csv", "--plan", "examples/plan.json",
                                "--json", str(output)], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(p.returncode, 1, p.stderr)
            data = json.loads(output.read_text())
            self.assertEqual(data["counts"]["errors"], 0)
            self.assertFalse(data["completeness"]["complete"])
            self.assertIn("2/4 groups complete", p.stdout)

    def test_complete_plan_and_output_collision(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = Path(tmp) / "plan.json"
            plan.write_bytes(encode([{"sample_id": "synthetic-A", "measurement_type": "mass", "min_replicates": 2}]))
            base = [sys.executable, "-m", "materialsdatadoctor", "examples/measurements.csv", "--plan", str(plan)]
            p = subprocess.run(base, cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            p = subprocess.run(base + ["--json", str(plan)], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(p.returncode, 2)
            self.assertIn("must differ", p.stderr)
