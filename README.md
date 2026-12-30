# MaterialsDataDoctor

[![MaterialsDataDoctor project showcase and documented evidence](docs/marketing/project-evidence.jpg)](https://github.com/Saldwais/MaterialsDataDoctor/blob/main/validation/epfl-viscous-film-thickness.md)

**[Explore the documented evidence](https://github.com/Saldwais/MaterialsDataDoctor/blob/main/validation/epfl-viscous-film-thickness.md)** · [View original project artwork](docs/marketing/project-cover.jpg)

**A small, auditable data-quality check for thin-film coupon characterization.**

An AI-assisted materials workflow needs more than more data: it needs measurements
with traceable sample IDs, explicit dimensions and units, well-defined repeats,
and uncertainty that is provided rather than invented. MaterialsDataDoctor
validates and normalizes generic exported CSV measurement records **locally**
before they are used for analyses or machine learning.

It is a deliberately narrow starting point (**v0.1.0 alpha**). It does not
control an instrument, use an AI model, infer missing observations, replace
metrology, identify a truly anomalous coating, or certify results.

## Quick start

Python 3.10+; no third-party runtime dependencies, credentials, or network calls.
After cloning this repository, run from its root:

```bash
python -m materialsdatadoctor examples/measurements.csv \
    --json materials.report.json \
    --csv materials.normalized.csv \
    --summary-csv groups.csv
```

An optional local installation uses Python's packaging tooling
(`pip install .`, which may need a build backend if not already installed).
The module command above only requires Python's standard library.

Expected synthetic demo:

```text
Input: 8 | valid: 8 | rejected: 0
Errors: 0 | warnings: 2
WARNING line 7 [uncertainty_missing]: measurement uncertainty was not reported; it is not inferred
WARNING line 9 [repeat_deviation]: more than 20% from within-sample median; review only, not proof of outlier
```

For the deliberately invalid fixture, five records are rejected and one remains:

```bash
python -m materialsdatadoctor examples/problematic.csv
# Expected exit code: 1
```

All example records are fictional, not UIC lab measurements, and are not
evidence of a material's physical properties. No proprietary research data
or unpublished experimental procedures are included.

## Input contract

A UTF-8 comma-separated file with a header. Header positions may vary.
Each data row represents a **single positive absolute measurement**, not a
baseline-subtracted change or a signed film mass difference. Use one unique
replicate ID per sample and property.

| Field | Requirement | Example |
|---|---|---|
| `sample_id` | Required, nonempty ID | `coupon-A` |
| `measurement_type` | Required, supported property | `thickness` |
| `replicate_id` | Required, nonempty ID | `1` |
| `value` | Required, strictly positive finite decimal | `0.0174` |
| `unit` | Required, explicit compatible unit | `um` |
| `uncertainty` | Optional nonnegative absolute uncertainty, not inferred | `0.0005` |
| `uncertainty_unit` | Required if uncertainty is provided, even if the same as the value | `um` |

Uncertainty columns may both be omitted or both present. In the latter case a
blank pair is permitted and generates a warning. Zero is a reported numeric
zero, not a missing value. A declared unit with a missing uncertainty is rejected.

Supported units are case-sensitive:

| Measurement type | Normalized unit | Accepted input units |
|---|---|---|
| Absolute thickness | nm | nm, um, µm, μm, mm, Å, angstrom |
| Absolute mass | mg | mg, ug, µg, μg, g, kg |

The validator uses Decimal arithmetic rather than binary floating point.
Values must have at most 30 significant digits, and nonzero absolute values
must be within decimal exponent bounds of -30 through +30. Unit conversion
does not round the input; group statistics use 80-digit working precision
and the human report is rounded for readability. For scientific reporting,
round the output to a precision appropriate for the method and its uncertainty.

### What is checked?

- CSV header validity, row width, required fields, allowed properties,
  finite numeric ranges, explicit compatible units and uncertainty pairs.
- Duplicate `(sample_id, measurement_type, replicate_id)` keys among otherwise
  valid records: **all those conflicting valid records** are excluded, not
  silently averaged or selected. Invalid records are rejected separately.
- Missing uncertainty, uncertainty equal to or greater than the magnitude
  of the measurement, and a group with just one valid repeat each generate
  review warnings.
- With at least three valid repeats, values over **20%** from the within-sample
  median receive a review warning. This intentionally simple heuristic is
  **not** a statistical outlier test or a pass/fail quality specification.
- Unknown columns are warned about rather than assigned an invented meaning.
  Those columns remain in the original CSV, not the normalized output.

A warning does not remove a record. An error rejects the affected record.
For an ambiguous/corrupt structure (e.g. malformed quoting, unsupported header)
the command stops rather than attempting recovery.

## Outputs and reproducibility

The human report prints the SHA-256 fingerprint of the **exact input bytes**,
counts, issues and within-coupon repeat summaries. To reproduce the check,
retain the source CSV and tool version and rerun the same command.

- **JSON**: schema/tool version, input SHA-256, validation policy, counts, issue
  code/severity and source physical end-line number, accepted normalized records
  with the original values/units, rejected records, and repeat-group summaries.
  Numeric quantities are decimal strings to avoid binary conversion loss.
- **Normalized CSV**: accepted rows only, with source line and original
  values/units retained beside canonical units. Blank uncertainty cells stay blank.
- **Summary CSV**: groups of valid repeats per sample and measurement type; N,
  unweighted arithmetic mean, sample standard deviation (N-1 denominator, blank
  if only one repeat), min/max and number with reported uncertainty.
  Standard deviation describes repeat spread; it is **not** computed measurement
  uncertainty. The tool does not calculate combined uncertainty or confidence
  intervals, and groups cannot establish physical sample equivalence.

Existing files are never overwritten; choose fresh output paths for reruns.
When a validation error occurs, reports of accepted and rejected rows are still
written if requested. Do not train on partial output until errors have been
addressed. If an output write fails, a prior output may already be present;
check exit status and delete or retain it as appropriate.

Exit codes: `0` = no data errors (warnings may exist); `1` = row/data errors;
`2` = structural CSV, invocation, or file I/O failure.

Treat exported values and IDs as untrusted data: do not execute them as code,
and import CSVs as text when using a spreadsheet. Formula-like ID prefixes are
flagged but intentionally preserved. Reports may include the original input
values, so share only synthetic or authorized data. Reports are read and
generated in memory, not designed for unbounded datasets.

## Tests

```bash
python -m unittest discover -s tests -v
```

The suite covers explicit conversions (including Unicode micro and angstrom
aliases), invalid and missing numbers/units, incompatible uncertainty,
duplicate exclusion, deterministic outputs, repeat summaries, CSV structure,
source lineage and the actual CLI entry point with output/exit-code checks.
The included GitHub Actions workflow runs the suite on Python 3.10–3.13 when
enabled, plus positive and intentionally invalid CLI smoke examples. CI
configuration is not a claim that a hosted workflow has already executed.

## Project scope

Developed for Saleh Aldwais's materials-science/engineering portfolio as a
generic, dependency-free research utility, inspired by the need for usable
physical measurement data and transparent provenance. Current scope is
thickness and mass only; there is no claim of additional instrument support,
validated uncertainty propagation, or materials-performance improvement.

Contributions that preserve explicit units and reproducible behavior are
welcome. See [CONTRIBUTING.md](CONTRIBUTING.md). MIT licensed.

## Optional numeric limit screening (v0.2)

Use `--limits` to compare accepted measurements with user-supplied closed numeric
intervals, while preserving the original data-validation result:

```sh
python -m materialsdatadoctor examples/measurements.csv --limits examples/limits.json --json screened.json
```

Each configured measurement type requires explicit `minimum`, `maximum` decimal
strings and a supported `unit`. Duplicate fields, unknown types, non-finite values
and reversed/equal bounds are rejected. The report includes the SHA-256 of the
limits file and normalized numeric bounds, and only accepted data rows are
screened. Existing outputs remain unchanged unless the flag is supplied; the
screening details are additive in JSON and human-readable counts, not written
to existing CSV formats.

Status definitions:

- `interval_inside`: the whole stated value ± reported absolute uncertainty
  interval lies inside the requested limits, including exact boundaries.
- `interval_outside`: the stated interval is strictly disjoint.
- `interval_overlap`: partial intersection or boundary touch when not wholly
  inside.
- `point_inside_uncertainty_missing` / `point_outside_uncertainty_missing`:
  point-only information; neither establishes conformance.
- `no_limit`: no bound was supplied for that measurement type.

These classifications are numerical checks, not acceptance decisions,
measurement uncertainty estimates, probability intervals, or certifications.
A reported uncertainty may be zero; missing uncertainty is never converted to
zero. Rejected input rows are explicitly excluded and counted. Exit status
retains the original data-validation semantics (0 valid input, 1 invalid data,
2 malformed configuration or structural/I/O error); screening status is not
an acceptance gate. Read the report to interpret it. No physical specification,
metrological traceability, or statistical distribution is assumed.

## Check planned experiment completeness

```sh
python -m materialsdatadoctor examples/measurements.csv --plan examples/plan.json --json /tmp/materials-plan.json
```

The plan lists each expected `sample_id`, `measurement_type`, and `min_replicates`. Only accepted rows count, so rejected and duplicate measurements cannot satisfy the plan. Missing or insufficient groups make the command exit with 1 while still writing requested reports. Unplanned groups are listed for review. The bundled plan is synthetic and intentionally incomplete.

## Latest verification

On December 30, 2026, `python3 -m unittest discover -s tests -v`: **58/58 tests passed**. See [verification results](validation/2026-12-30-development.md). Only accepted rows count toward completeness. No new laboratory measurements were analyzed.
