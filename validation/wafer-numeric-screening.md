# v0.2: external wafer data and explicit numeric limit screening

This is a repeatable validation of the actual tool CLI, using the same
public Zenodo measurements as the original [NbN audit](zenodo-nbn-wafer-thickness.md).
No material was fabricated, characterized, or certified.

**Source:** Emanuel Knehr, Sven Linzen and Mario Ziegler, data archive
[DOI 10.5281/zenodo.6675357](https://doi.org/10.5281/zenodo.6675357), version 1,
CC BY 4.0 (2022), corresponding to [the 2021 paper](https://doi.org/10.1116/6.0001126).
Source file `Fig_1a_Film_thickness_data_over_wafer_position.csv`, SHA-256
`66b19567c7f2bf91e738926c1fc73a46af6ab08eab4efcea848917548008d3af`.
The source is explicitly **position-level** thickness, not repeated instrument
readings. The source standard deviation is not treated as absolute metrology
uncertainty and the original data are not republished.

## Results, run 2026-12-27 UTC

For demonstration, supplied an illustrative numerical screening interval of
6–7 nm, **not** an author-provided material acceptance specification.
Independently counting exact decimal point estimates in the source gave
16 within and five outside that interval.

| Case | Valid | Rejected | Existing warnings | Screening status counts | CLI exit |
|---|---:|---:|---:|---|---:|
| Original 21 position estimates | 21 | 0 | 42 | 16 point inside / 5 point outside; all uncertainty missing | 0 |
| Equivalent first value converted exactly to µm | 21 | 0 | 42 | identical screening rows | 0 |
| Control: supply illustrative 0.1 nm uncertainty on first value only | 21 | 0 | 41 | 1 interval inside; 15 point inside / 5 point outside; uncertainty still missing for 20 rows | 0 |
| Control: duplicate first position record | 20 | 2 | 42 | 15 point inside / 5 point outside; two rejected and not screened | 1 |

The control that adds uncertainty is deliberately altered input, **not
uncertainty reported by the authors**. The baseline establishes point-only
screening; it does not establish conformance of any position. Existing
validation warnings remain visible. The interval bounds are recorded in the
report with SHA-256 `5521dbb4bd6f5c4e8b02075381a3c5061dd1cd74890bb7013406bf6a7259dc56`.

Added 13 regression test methods (54 total) for inclusive/overlap/disjoint
intervals; exact unit transforms and high-precision comparisons; missing
uncertainty/measurement limits; rejection provenance; malformed limits;
backward-compatible CLI; and the extreme-zero-exponent case that previously
could cause unnecessary enormous decimal formatting. The latter is fixed by
canonicalizing zero and formatting it without expanding exponents.

## Reproduce

In an empty directory inside the repository, obtain the exact public source:

```sh
curl -fsSL 'https://zenodo.org/api/records/6675357/files/Fig_1a_Film_thickness_data_over_wafer_position.csv/content' -o source.csv
sha256sum source.csv
```

Run this conversion in that directory (or use absolute paths):

```python
import csv, hashlib
from pathlib import Path
from decimal import Decimal

assert hashlib.sha256(Path("source.csv").read_bytes()).hexdigest() == (
    "66b19567c7f2bf91e738926c1fc73a46af6ab08eab4efcea848917548008d3af")
with open("source.csv", newline="", encoding="utf-8") as f:
    rows = list(csv.DictReader(f, delimiter=";"))
assert len(rows) == 21
assert len({(r["Pos x (mm)"], r["Pos y (mm)"]) for r in rows}) == 21
header = ["sample_id", "measurement_type", "replicate_id", "value", "unit",
          "uncertainty", "uncertainty_unit"]
base = [[f"position-{i+1}", "thickness", "published-1", r["Dicke (nm)"], "nm", "", ""]
        for i,r in enumerate(rows)]
assert sum(Decimal("6") <= Decimal(r[3]) <= Decimal("7") for r in base) == 16
equivalent = [r[:] for r in base]
equivalent[0][3] = str(Decimal(equivalent[0][3]) / 1000)
equivalent[0][4] = "um"
control = [r[:] for r in base]
control[0][-2:] = ["0.1", "nm"]  # illustrative only
duplicate = base + [base[0][:]]
for name, records in {"real":base, "equivalent":equivalent,
                      "illustrative_uncertainty":control, "duplicate":duplicate}.items():
    with open(name+".csv", "x", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(records)
Path("bounds.json").write_text('{"thickness":{"minimum":"6","maximum":"7","unit":"nm"}}')
```

Run from the repo root, adjusting the path to the generated files:

```sh
python -m materialsdatadoctor real.csv --limits bounds.json --json real.json
python -m materialsdatadoctor equivalent.csv --limits bounds.json --json equivalent.json
python -m materialsdatadoctor illustrative_uncertainty.csv --limits bounds.json --json illustrative_uncertainty.json
python -m materialsdatadoctor duplicate.csv --limits bounds.json --json duplicate.json
# Last command intentionally exits 1.
python -m unittest discover -s tests -v
```

This verifies data handling and arithmetic using real inputs; it does not
establish instrument uncertainty, new physical performance, compliance, or
the fitness of the illustrative bounds for an engineering use case.
