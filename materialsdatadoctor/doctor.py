"""Offline CSV validation and descriptive within-coupon repeat statistics.

The tool does not infer measurement units, decide material quality, or estimate
measurement uncertainty beyond the uncertainty already reported by the author.
"""
from __future__ import annotations

import csv
import hashlib
import io
import re
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation, localcontext
from typing import Any

from . import __version__

# Decimal factors to the canonical unit. Aliases are explicit and case-sensitive.
UNITS = {
    "thickness": ("nm", {"nm": Decimal("1"), "um": Decimal("1000"),
                         "µm": Decimal("1000"), "μm": Decimal("1000"),
                         "mm": Decimal("1000000"), "Å": Decimal("0.1"),
                         "angstrom": Decimal("0.1")}),
    "mass": ("mg", {"mg": Decimal("1"), "ug": Decimal("0.001"),
                    "µg": Decimal("0.001"), "μg": Decimal("0.001"),
                    "g": Decimal("1000"), "kg": Decimal("1000000")}),
}
REQUIRED = ("sample_id", "measurement_type", "replicate_id", "value", "unit")
OPTIONAL = ("uncertainty", "uncertainty_unit")
FIELD_NAMES = REQUIRED + OPTIONAL
# Bound numeric magnitude and significant digits to keep arithmetic reproducible.
NUMBER_RE = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?\Z", re.ASCII)
SCHEMA_VERSION = "1"
SUMMARY_FIELDS = (
    "sample_id", "measurement_type", "unit", "n", "mean", "sample_stddev", "min", "max",
    "n_with_reported_uncertainty",
)
NORMALIZED_FIELDS = (
    "source_line", "sample_id", "measurement_type", "replicate_id",
    "value", "unit", "uncertainty", "uncertainty_unit",
    "input_value", "input_unit", "input_uncertainty", "input_uncertainty_unit",
)


@dataclass(frozen=True)
class Issue:
    line: int
    severity: str
    code: str
    message: str


class DataFormatError(ValueError):
    """A structural error prevents reliable CSV interpretation."""


def decimal_text(x: Decimal) -> str:
    """Return a deterministic plain decimal without scientific notation."""
    if x == 0:
        return "0"
    s = format(x, "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s


def parse_number(raw: str, field: str, *, nonnegative: bool) -> Decimal:
    """Parse a finite bounded decimal; nonnegative only for uncertainty."""
    if not raw or len(raw) > 80 or not NUMBER_RE.fullmatch(raw):
        raise ValueError(f"{field} must be an explicit finite decimal number")
    try:
        x = Decimal(raw)
    except InvalidOperation as exc:
        raise ValueError(f"{field} is not a valid decimal") from exc
    if not x.is_finite():
        raise ValueError(f"{field} must be finite")
    if len(x.as_tuple().digits) > 30 or (x != 0 and not -30 <= x.adjusted() <= 30):
        raise ValueError(f"{field} exceeds supported magnitude or precision")
    if (nonnegative and x < 0) or (not nonnegative and x <= 0):
        qualifier = "nonnegative" if nonnegative else "strictly positive"
        raise ValueError(f"{field} must be {qualifier}")
    return Decimal(0) if x == 0 else x


def validate(raw: bytes) -> dict[str, Any]:
    """Validate UTF-8 CSV bytes; return a deterministic machine-readable report.

    Unknown columns generate warnings and are not copied to normalized output.
    An input record's line is the CSV reader's physical end line.
    """
    issues: list[Issue] = []
    rows: list[dict[str, Any]] = []
    rejected: dict[int, dict[str, Any]] = {}
    seen: defaultdict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    total_rows = 0

    def issue(line: int, severity: str, code: str, message: str) -> None:
        issues.append(Issue(line, severity, code, message))

    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise DataFormatError("input must be UTF-8 CSV") from exc
    if "\x00" in text:
        raise DataFormatError("input contains a NUL character")
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    try:
        header = next(reader)
    except StopIteration as exc:
        raise DataFormatError("input has no CSV header") from exc
    except csv.Error as exc:
        raise DataFormatError(f"invalid CSV header: {exc}") from exc
    header = [c.strip() for c in header]
    if any(not field for field in header) or len(set(header)) != len(header):
        raise DataFormatError("header must have nonempty, unique column names")
    missing = sorted(set(REQUIRED) - set(header))
    if missing:
        raise DataFormatError("missing required columns: " + ", ".join(missing))
    if len(set(OPTIONAL).intersection(header)) == 1:
        raise DataFormatError("uncertainty and uncertainty_unit columns must appear together")
    unknown = sorted(set(header) - set(FIELD_NAMES))
    if unknown:
        issue(1, "warning", "unknown_columns",
              "unknown columns are not copied: " + ", ".join(unknown))

    try:
        for fields in reader:
            if not fields or all(not x.strip() for x in fields):
                continue
            total_rows += 1
            line = reader.line_num
            if len(fields) != len(header):
                issue(line, "error", "row_width",
                      f"expected {len(header)} columns; found {len(fields)}")
                rejected[line] = {"source_line": line, "raw_fields": fields}
                continue
            data = {k: v.strip() for k, v in zip(header, fields)}
            # Report only recognized values, including rejected values; unknown
            # source columns remain in source CSV and are not published here.
            source = {k: data.get(k, "") for k in FIELD_NAMES}
            row_issue = False

            def error(code: str, msg: str) -> None:
                nonlocal row_issue
                issue(line, "error", code, msg)
                row_issue = True

            for k in ("sample_id", "replicate_id"):
                if not source[k] or len(source[k]) > 128:
                    error("invalid_id", f"{k} must be nonempty and at most 128 characters")
                elif any(ord(c) < 32 or ord(c) == 127 for c in source[k]):
                    error("invalid_id", f"{k} must not contain control characters")
                elif source[k].startswith(("=", "+", "-", "@")):
                    issue(line, "warning", "spreadsheet_id",
                          f"{k} may be interpreted as a formula in a spreadsheet; import as text")

            kind = source["measurement_type"]
            canonical, factors = UNITS.get(kind, ("", {}))
            if not factors:
                error("measurement_type", "measurement_type must be thickness or mass")
            elif source["unit"] not in factors:
                error("unit", f"unsupported or missing unit for {kind}")
            try:
                value = parse_number(source["value"], "value", nonnegative=False)
            except ValueError as exc:
                error("value", str(exc))
                value = None

            uncertainty = None
            if source["uncertainty"]:
                if not source["uncertainty_unit"] or source["uncertainty_unit"] not in factors:
                    error("uncertainty_unit",
                          "explicit supported uncertainty_unit for this measurement_type is required")
                try:
                    uncertainty = parse_number(source["uncertainty"], "uncertainty", nonnegative=True)
                except ValueError as exc:
                    error("uncertainty", str(exc))
            elif source["uncertainty_unit"]:
                error("uncertainty", "uncertainty_unit provided but uncertainty value is missing")
            else:
                issue(line, "warning", "uncertainty_missing",
                      "measurement uncertainty was not reported; it is not inferred")

            if row_issue:
                rejected[line] = {"source_line": line, "fields": source}
                continue
            assert value is not None
            with localcontext() as ctx:
                ctx.prec = 80
                val = value * factors[source["unit"]]
                unc = (uncertainty * factors[source["uncertainty_unit"]]
                       if uncertainty is not None else None)
            if unc is not None and unc >= val:
                issue(line, "warning", "uncertainty_large",
                      "reported absolute uncertainty is at least as large as the measurement")
            row = {
                "source_line": line, "sample_id": source["sample_id"],
                "measurement_type": kind, "replicate_id": source["replicate_id"],
                "value": decimal_text(val), "unit": canonical,
                "uncertainty": None if unc is None else decimal_text(unc),
                "uncertainty_unit": None if unc is None else canonical,
                "input_value": source["value"], "input_unit": source["unit"],
                "input_uncertainty": source["uncertainty"] or None,
                "input_uncertainty_unit": source["uncertainty_unit"] or None,
            }
            rows.append(row)
            seen[(row["sample_id"], kind, row["replicate_id"])].append(row)
    except csv.Error as exc:
        raise DataFormatError(f"CSV syntax error at line {reader.line_num}: {exc}") from exc

    duplicates = {r["source_line"] for matches in seen.values() if len(matches) > 1 for r in matches}
    if duplicates:
        for row in rows:
            line = row["source_line"]
            if line in duplicates:
                issue(line, "error", "duplicate_replicate",
                      "duplicate sample_id, measurement_type, replicate_id; all conflicting valid rows excluded")
                rejected[line] = row
        rows = [row for row in rows if row["source_line"] not in duplicates]

    if total_rows == 0:
        issue(1, "error", "empty_dataset", "no measurement records found")

    # CSV order within a group has no effect on repeat statistics.
    groups: defaultdict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        groups[(r["sample_id"], r["measurement_type"])].append(r)
    summary = []
    with localcontext() as ctx:
        ctx.prec = 80
        for (sample, kind), members in sorted(groups.items()):
            values = sorted(Decimal(r["value"]) for r in members)
            n = len(values)
            mean = sum(values, Decimal(0)) / n
            sd = None if n < 2 else (
                sum(((v - mean) ** 2 for v in values), Decimal(0)) / (n - 1)
            ).sqrt()
            if n == 1:
                issue(members[0]["source_line"], "warning", "singleton",
                      "one repeat only; repeat spread cannot be computed")
            if n >= 3:
                # A mechanical review flag, not a scientific acceptance rule.
                # Exactly threshold does not trigger a warning.
                median = (values[n // 2] if n % 2 else
                          (values[n // 2 - 1] + values[n // 2]) / 2)
                for r in members:
                    if abs(Decimal(r["value"]) - median) > abs(median) * Decimal("0.20"):
                        issue(r["source_line"], "warning", "repeat_deviation",
                              "more than 20% from within-sample median; review only, not proof of outlier")
            count_unc = sum(r["uncertainty"] is not None for r in members)
            summary.append({
                "sample_id": sample, "measurement_type": kind, "unit": members[0]["unit"],
                "n": n, "mean": decimal_text(mean), "sample_stddev": None if sd is None else decimal_text(sd),
                "min": decimal_text(values[0]), "max": decimal_text(values[-1]),
                "n_with_reported_uncertainty": count_unc,
            })
    issues.sort(key=lambda it: (it.line, it.severity, it.code, it.message))
    counts = Counter(it.severity for it in issues)
    return {
        "schema_version": SCHEMA_VERSION,
        "tool_version": __version__,
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "policy": {"canonical_units": {k: v[0] for k, v in UNITS.items()},
                   "repeat_deviation_fraction": "0.20", "repeat_deviation_minimum_repeats": 3,
                   "decimal_precision": 80, "duplicate_policy": "exclude all conflicting valid rows"},
        "counts": {"input_rows": total_rows, "valid_rows": len(rows), "rejected_rows": len(rejected),
                   "errors": counts["error"], "warnings": counts["warning"]},
        "issues": [asdict(it) for it in issues], "normalized_rows": rows,
        "rejected_rows": [rejected[line] for line in sorted(rejected)], "summary": summary,
    }


def normalized_csv(report: dict[str, Any]) -> str:
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=NORMALIZED_FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(report["normalized_rows"])
    return stream.getvalue()


def summary_csv(report: dict[str, Any]) -> str:
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=SUMMARY_FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(report["summary"])
    return stream.getvalue()


def human_report(report: dict[str, Any]) -> str:
    counts = report["counts"]
    lines = [
        f"MaterialsDataDoctor {report['tool_version']} | SHA-256 {report['source_sha256']}",
        f"Input: {counts['input_rows']} | valid: {counts['valid_rows']} | rejected: {counts['rejected_rows']}",
        f"Errors: {counts['errors']} | warnings: {counts['warnings']}",
    ]
    for it in report["issues"]:
        lines.append(f"{it['severity'].upper()} line {it['line']} [{it['code']}]: {it['message']}")
    lines.append("Within-sample repeat summaries (descriptive, not acceptance criteria):")
    for group in report["summary"]:
        # Displayed statistics may be rounded in this human report only.
        mean = format(Decimal(group["mean"]), ".8g")
        sd = ("not available" if group["sample_stddev"] is None else
              format(Decimal(group["sample_stddev"]), ".8g"))
        lines.append(f"  {group['sample_id']!r} {group['measurement_type']}: n={group['n']}, "
                     f"mean={mean} {group['unit']}, sample SD={sd}; "
                     f"uncertainty reported {group['n_with_reported_uncertainty']}/{group['n']}")
    return "\n".join(lines)
