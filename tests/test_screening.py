import json
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from materialsdatadoctor.doctor import decimal_text, parse_number, validate
from materialsdatadoctor.screening import read_limits, screen

ROOT = Path(__file__).resolve().parents[1]
HEAD = "sample_id,measurement_type,replicate_id,value,unit,uncertainty,uncertainty_unit\n"
LIMIT = b'{"thickness":{"minimum":"5","maximum":"7","unit":"nm"}}'


def report(*rows):
    return validate((HEAD + "\n".join(rows) + "\n").encode())


class ScreeningTests(unittest.TestCase):
    def test_inside_inclusive_boundaries(self):
        result = screen(report("x,thickness,1,6,nm,1,nm"), LIMIT)
        self.assertEqual(result["counts"], {"interval_inside": 1})
        self.assertEqual(result["rows"][0]["interval_lower"], "5")
        self.assertEqual(result["rows"][0]["interval_upper"], "7")

    def test_overlap_below(self):
        result = screen(report("x,thickness,1,4,nm,1,nm"), LIMIT)
        self.assertEqual(result["counts"], {"interval_overlap": 1})

    def test_overlap_above(self):
        result = screen(report("x,thickness,1,8,nm,1,nm"), LIMIT)
        self.assertEqual(result["counts"], {"interval_overlap": 1})

    def test_strictly_disjoint(self):
        result = screen(report("x,thickness,1,3,nm,1,nm", "y,thickness,1,9,nm,1,nm"), LIMIT)
        self.assertEqual(result["counts"], {"interval_outside": 2})

    def test_missing_uncertainty_never_passes(self):
        result = screen(report("x,thickness,1,6,nm,,", "y,thickness,1,9,nm,,"), LIMIT)
        self.assertEqual(result["counts"], {"point_inside_uncertainty_missing": 1,
                                            "point_outside_uncertainty_missing": 1})
        self.assertIsNone(result["rows"][0]["interval_lower"])

    def test_unknown_limit_is_explicit(self):
        result = screen(report("x,mass,1,2,mg,0,mg"), LIMIT)
        self.assertEqual(result["counts"], {"no_limit": 1})

    def test_rejected_rows_not_screened(self):
        result = screen(report("x,thickness,1,6,mg,,", "y,thickness,1,6,nm,0,nm"), LIMIT)
        self.assertEqual(result["rejected_rows_not_screened"], 1)
        self.assertEqual(len(result["rows"]), 1)

    def test_equivalent_unit_and_high_precision(self):
        r = report("x,thickness,1,0.006,um,0.001,um")
        alternate = b'{"thickness":{"minimum":"50","maximum":"70","unit":"angstrom"}}'
        self.assertEqual(screen(r, alternate)["counts"], {"interval_inside": 1})
        exact = report("x,thickness,1,7.000000000000000000000000001,nm,0,nm")
        self.assertEqual(screen(exact, LIMIT)["counts"], {"interval_outside": 1})

    def test_large_uncertainty_not_clamped(self):
        s = screen(report("x,thickness,1,1,nm,10,nm"), LIMIT)
        self.assertEqual(s["rows"][0]["interval_lower"], "-9")
        self.assertEqual(s["counts"], {"interval_overlap": 1})

    def test_duplicate_json_rejected(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            read_limits(b'{"thickness":{"minimum":"5","minimum":"4","maximum":"7","unit":"nm"}}')

    def test_invalid_limits_never_inferred(self):
        fixtures = [b'{}', b'[]', b'{"foo":{}}',
                    b'{"thickness":{"minimum":5,"maximum":"7","unit":"nm"}}',
                    b'{"thickness":{"minimum":"7","maximum":"5","unit":"nm"}}',
                    b'{"thickness":{"minimum":"5","maximum":"7","unit":"mg"}}',
                    b'{"thickness":{"minimum":"-1","maximum":"7","unit":"nm"}}',
                    b'{"thickness":{"minimum":"5","maximum":"Infinity","unit":"nm"}}',
                    b'{"thickness":{"minimum":"5","maximum":"7","unit":"nm","extra":true}}']
        for fixture in fixtures:
            with self.subTest(fixture=fixture), self.assertRaises(ValueError):
                read_limits(fixture)

    def test_zero_extreme_exponent_bounded(self):
        # Formerly formatting a zero with huge negative exponent could expand into huge text.
        self.assertEqual(decimal_text(Decimal("0e-10000000")), "0")
        self.assertEqual(parse_number("0e-10000000", "uncertainty", nonnegative=True).as_tuple(),
                         Decimal(0).as_tuple())
        r = report("x,thickness,1,6,nm,0e-10000000,nm")
        self.assertEqual(screen(r, LIMIT)["counts"], {"interval_inside": 1})

    def test_cli_opt_in_and_invalid_limits(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            source, limit, output = p/"input.csv", p/"limit.json", p/"out.json"
            source.write_text(HEAD + "x,thickness,1,6,nm,,\n")
            limit.write_bytes(LIMIT)
            cmd = [sys.executable, "-m", "materialsdatadoctor", str(source), "--limits", str(limit),
                   "--json", str(output)]
            result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0)
            self.assertIn("point_inside_uncertainty_missing", result.stdout)
            self.assertIn("screening", json.loads(output.read_text()))
            output.unlink()
            limit.write_text("{}")
            result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertFalse(output.exists())
            result = subprocess.run([sys.executable, "-m", "materialsdatadoctor", str(source),
                                     "--json", str(output)], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0)
            self.assertNotIn("screening", json.loads(output.read_text()))


if __name__ == "__main__":
    unittest.main()
