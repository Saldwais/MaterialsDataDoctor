import csv
import hashlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from materialsdatadoctor.doctor import (
    DataFormatError, decimal_text, normalized_csv, parse_number,
    summary_csv, validate,
)

ROOT = Path(__file__).resolve().parents[1]
HEADER = "sample_id,measurement_type,replicate_id,value,unit,uncertainty,uncertainty_unit\n"


def report(*records, header=HEADER):
    return validate((header + "\n".join(records) + "\n").encode())


def codes(r, severity=None):
    return {i["code"] for i in r["issues"] if severity is None or i["severity"] == severity}


class ValidationTests(unittest.TestCase):
    def test_mixed_thickness_units(self):
        r = report("a,thickness,1,0.014,µm,0.001,µm",
                   "a,thickness,2,140,Å,10,Å",
                   "a,thickness,3,14,nm,1,nm")
        self.assertEqual([x["value"] for x in r["normalized_rows"]], ["14"] * 3)
        self.assertEqual([x["uncertainty"] for x in r["normalized_rows"]], ["1"] * 3)
        self.assertEqual(r["summary"][0]["sample_stddev"], "0")
        self.assertEqual(r["counts"]["errors"], 0)

    def test_mass_conversions(self):
        r = report("m,mass,1,0.001,g,2,ug",
                   "m,mass,2,1000,μg,0.002,mg",
                   "m,mass,3,0.000001,kg,2,µg")
        self.assertEqual([x["value"] for x in r["normalized_rows"]], ["1"] * 3)
        self.assertEqual([x["uncertainty"] for x in r["normalized_rows"]], ["0.002"] * 3)

    def test_unknown_unit_rejected(self):
        r = report("a,thickness,1,2,in,0.01,nm")
        self.assertIn("unit", codes(r, "error"))
        self.assertEqual(r["counts"]["rejected_rows"], 1)

    def test_missing_unit_rejected_not_inferred(self):
        r = report("a,mass,1,2,,0.01,mg")
        self.assertEqual(r["counts"]["valid_rows"], 0)

    def test_cross_dimension_uncertainty_rejected(self):
        r = report("a,mass,1,2,mg,0.01,nm")
        self.assertIn("uncertainty_unit", codes(r, "error"))

    def test_uncertainty_unit_cannot_be_inferred(self):
        r = report("a,mass,1,2,mg,0.01,")
        self.assertIn("uncertainty_unit", codes(r, "error"))

    def test_uncertainty_absent_warning(self):
        r = report("a,mass,1,2,mg,,")
        self.assertIsNone(r["normalized_rows"][0]["uncertainty"])
        self.assertIn("uncertainty_missing", codes(r, "warning"))
        self.assertEqual(r["counts"]["errors"], 0)

    def test_uncertainty_zero_preserved(self):
        r = report("a,mass,1,2,mg,0,mg")
        self.assertEqual(r["normalized_rows"][0]["uncertainty"], "0")
        self.assertNotIn("uncertainty_missing", codes(r))

    def test_large_uncertainty_warning_normalized(self):
        r = report("a,mass,1,2,mg,0.003,g")
        self.assertEqual(r["counts"]["valid_rows"], 1)
        self.assertIn("uncertainty_large", codes(r, "warning"))

    def test_uncertainty_unit_without_value_rejected(self):
        r = report("a,thickness,1,2,nm,,nm")
        self.assertIn("uncertainty", codes(r, "error"))

    def test_negative_values_and_negative_uncertainty(self):
        r = report("a,mass,1,-1,mg,0,mg",
                   "a,mass,2,1,mg,-0.1,mg",
                   "a,mass,3,0,mg,0,mg")
        self.assertEqual(r["counts"]["rejected_rows"], 3)
        self.assertIn("value", codes(r, "error"))
        self.assertIn("uncertainty", codes(r, "error"))

    def test_non_finite_and_invalid_numbers(self):
        for token in ("NaN", "Infinity", "1e10000", "1e-1000", "1,000", "1_000", "abc"):
            with self.subTest(token=token):
                with self.assertRaises(ValueError):
                    parse_number(token, "value", nonnegative=False)

    def test_decimal_text(self):
        self.assertEqual(decimal_text(Decimal("0.000")), "0")
        self.assertEqual(decimal_text(Decimal("00123.45000")), "123.45")
        self.assertEqual(decimal_text(Decimal("1e-7")), "0.0000001")

    def test_duplicate_valid_repeat_all_conflicts_excluded(self):
        r = report("a,mass,1,1,mg,,",
                   "a,mass,1,2,mg,,",
                   "a,mass,2,9,mg,,")
        self.assertEqual(r["counts"]["valid_rows"], 1)
        self.assertEqual(r["counts"]["rejected_rows"], 2)
        self.assertEqual([i["line"] for i in r["issues"] if i["code"] == "duplicate_replicate"], [2, 3])
        self.assertEqual(r["summary"][0]["mean"], "9")

    def test_repeat_ids_not_global(self):
        r = report("a,mass,1,1,mg,,", "b,mass,1,2,mg,,", "a,thickness,1,3,nm,,")
        self.assertEqual(r["counts"]["valid_rows"], 3)
        self.assertEqual(len(r["summary"]), 3)

    def test_blank_and_control_ids_rejected(self):
        r = report(",mass,1,1,mg,,", 'a,mass,"r\n2",1,mg,,', "b,mass,,1,mg,,")
        self.assertEqual(r["counts"]["rejected_rows"], 3)

    def test_spreadsheet_id_warning(self):
        r = report("=x,mass,1,1,mg,,")
        self.assertIn("spreadsheet_id", codes(r, "warning"))
        self.assertEqual(r["normalized_rows"][0]["sample_id"], "=x")

    def test_unknown_measurement_type_rejected(self):
        r = report("a,hardness,1,5,GPa,,")
        self.assertIn("measurement_type", codes(r, "error"))

    def test_row_width_rejected(self):
        r = report("a,mass,1,1,mg", "a,mass,2,2,mg,,")
        self.assertIn("row_width", codes(r, "error"))
        self.assertEqual(r["counts"]["valid_rows"], 1)

    def test_wrong_header_rejected(self):
        for h in ("sample_id,measurement_type,replicate_id,value\n",
                  "sample_id,measurement_type,sample_id,replicate_id,value,unit\n",
                  "sample_id,measurement_type,replicate_id,value,unit,uncertainty\n"):
            with self.subTest(header=h):
                with self.assertRaises(DataFormatError):
                    report("a,mass,1,1", header=h)

    def test_invalid_utf8_rejected(self):
        with self.assertRaises(DataFormatError):
            validate(b"\xff")

    def test_malformed_csv_rejected(self):
        with self.assertRaises(DataFormatError):
            report('a,mass,1,"unfinished')

    def test_blank_dataset_error(self):
        r = report("")
        self.assertEqual(r["counts"]["valid_rows"], 0)
        self.assertIn("empty_dataset", codes(r, "error"))

    def test_optional_columns_absent(self):
        h = "sample_id,measurement_type,replicate_id,value,unit\n"
        r = report("a,mass,1,1,mg", header=h)
        self.assertEqual(r["counts"]["valid_rows"], 1)
        self.assertIn("uncertainty_missing", codes(r, "warning"))

    def test_extra_columns_warning(self):
        h = HEADER.strip() + ",operator\n"
        r = report("a,mass,1,1,mg,,,example-operator", header=h)
        self.assertIn("unknown_columns", codes(r, "warning"))
        self.assertNotIn("operator", r["normalized_rows"][0])

    def test_utf8_bom_supported_hash_original_bytes(self):
        raw = b"\xef\xbb\xbf" + (HEADER + "a,mass,1,1,mg,,\n").encode()
        r = validate(raw)
        self.assertEqual(r["counts"]["valid_rows"], 1)
        self.assertEqual(r["source_sha256"], hashlib.sha256(raw).hexdigest())

    def test_reordered_headers_and_trimmed_fields(self):
        r = report(" 1 , a , mg , 2 , mass ", header="replicate_id,sample_id,unit,value,measurement_type\n")
        self.assertEqual(r["normalized_rows"][0]["sample_id"], "a")
        self.assertEqual(r["normalized_rows"][0]["value"], "2")

    def test_sample_stddev(self):
        r = report("a,mass,1,1,mg,,", "a,mass,2,2,mg,,", "a,mass,3,3,mg,,")
        s = r["summary"][0]
        self.assertEqual((s["mean"], s["sample_stddev"], s["min"], s["max"]), ("2", "1", "1", "3"))

    def test_singleton_does_not_infer_spread(self):
        r = report("a,mass,1,1,mg,0.01,mg")
        self.assertIsNone(r["summary"][0]["sample_stddev"])
        self.assertIn("singleton", codes(r))

    def test_deviation_flag_not_rejection(self):
        r = report("a,mass,1,10,mg,,", "a,mass,2,10,mg,,", "a,mass,3,13,mg,,")
        self.assertIn("repeat_deviation", codes(r, "warning"))
        self.assertEqual(r["counts"]["valid_rows"], 3)

    def test_deviation_threshold_exact_not_flagged(self):
        r = report("a,mass,1,10,mg,,", "a,mass,2,10,mg,,", "a,mass,3,12,mg,,")
        self.assertNotIn("repeat_deviation", codes(r))

    def test_normalized_csv_preserves_raw_units_and_line(self):
        r = report("a,mass,1,0.001,g,0.01,mg")
        row = next(csv.DictReader(io.StringIO(normalized_csv(r))))
        self.assertEqual((row["value"], row["unit"], row["input_value"], row["input_unit"], row["source_line"]),
                         ("1", "mg", "0.001", "g", "2"))

    def test_summary_csv_matches_json(self):
        r = report("a,thickness,1,2,nm,0.1,nm")
        row = next(csv.DictReader(io.StringIO(summary_csv(r))))
        self.assertEqual(row["sample_stddev"], "")
        self.assertEqual(row["n_with_reported_uncertainty"], "1")

    def test_deterministic_report(self):
        r = report("a,mass,1,1,mg,,", "a,mass,2,2,mg,,")
        self.assertEqual(json.dumps(r), json.dumps(report("a,mass,1,1,mg,,", "a,mass,2,2,mg,,")))


class CLITests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-m", "materialsdatadoctor", *map(str, args)],
                              cwd=ROOT, capture_output=True, text=True)

    def test_valid_emits_report_normalized_summary(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            run = self.run_cli(ROOT / "examples/measurements.csv", "--json", td / "r.json",
                               "--csv", td / "n.csv", "--summary-csv", td / "s.csv")
            self.assertEqual(run.returncode, 0, run.stderr)
            r = json.loads((td / "r.json").read_text())
            self.assertEqual(r["counts"]["valid_rows"], 8)
            self.assertEqual(len((td / "n.csv").read_text().splitlines()), 9)
            self.assertEqual(len((td / "s.csv").read_text().splitlines()), 4)
            self.assertIn("SHA-256", run.stdout)

    def test_invalid_example_reports_partial_and_exit_one(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "r.json"
            run = self.run_cli(ROOT / "examples/problematic.csv", "--json", p)
            self.assertEqual(run.returncode, 1)
            r = json.loads(p.read_text())
            self.assertEqual((r["counts"]["valid_rows"], r["counts"]["rejected_rows"]), (1, 5))

    def test_missing_file_exit_two(self):
        run = self.run_cli(ROOT / "examples/nonexistent.csv")
        self.assertEqual(run.returncode, 2)

    def test_no_input_overwrite(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "source.csv"
            content = HEADER + "a,mass,1,1,mg,,\n"
            p.write_text(content)
            run = self.run_cli(p, "--csv", p)
            self.assertEqual(run.returncode, 2)
            self.assertEqual(p.read_text(), content)

    def test_no_output_overwrite(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "existing.csv"
            p.write_text("preserve")
            run = self.run_cli(ROOT / "examples/measurements.csv", "--csv", p)
            self.assertEqual(run.returncode, 2)
            self.assertEqual(p.read_text(), "preserve")

    def test_duplicate_output_path(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "same.csv"
            run = self.run_cli(ROOT / "examples/measurements.csv", "--csv", p, "--summary-csv", p)
            self.assertEqual(run.returncode, 2)
            self.assertFalse(p.exists())

    def test_version(self):
        self.assertEqual(self.run_cli("--version").stdout.strip(), "0.2.0")


if __name__ == "__main__":
    unittest.main()
