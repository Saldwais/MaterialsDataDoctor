# External real-data validation: measured NbN thin-film thickness

Executed December 27, 2026 UTC, Python 3.12.16, with the actual [MaterialsDataDoctor v0.1.0 source at f4726bb](https://github.com/Saldwais/MaterialsDataDoctor/commit/f4726bb91ecb3eb0fd99621278c931536f6e89f9). CLI ran locally (in-memory files and package from the pinned commit). No model API.

## Source and measurement scope

Emanuel Knehr, Sven Linzen and Mario Ziegler, [data archive DOI 10.5281/zenodo.6675357](https://doi.org/10.5281/zenodo.6675357), version 1, CC BY 4.0 (2022), corresponding to [Wafer-level uniformity of atomic-layer-deposited niobium nitride thin films for quantum devices, J. Vac. Sci. Technol. A 39, 052401 (2021)](https://doi.org/10.1116/6.0001126).

Used the specific 709-byte file `Fig_1a_Film_thickness_data_over_wafer_position.csv` directly from that version. MD5 `173d6c785b7ea974c072597dbd892559` matches the archive; SHA-256 `66b19567c7f2bf91e738926c1fc73a46af6ab08eab4efcea848917548008d3af`.

The 21 distinct wafer-position records have published positive thickness values in nm (range 5.900047619–7.029904762 nm), not synthetic values. This is an exported position-level table, not the authors' raw individual readings. Source `Dicke (nm)` is thickness; `Standardabweichung (nm)` is standard deviation, not automatically a traceable absolute measurement uncertainty. We retain one published absolute thickness estimate per position as its own sample record, with one explicitly labeled published result and no invented raw replicates. We do not combine positions into repeat measurements, impute one missing coordinate, treat the source's standard deviation as instrument uncertainty, or republish the data table. Position IDs are original source-row numbers. See the original licensed dataset for full spatial and dispersion metadata.

The selected source does not establish the metrology uncertainty required by this tool. The warnings accordingly demonstrate why a clean row-level validation is not a scientifically complete dataset or a claim that the study is defective.

## Observed CLI results

| Case | Input rows | Accepted | Rejected | Errors | Warnings | Exit |
|---|---:|---:|---:|---:|---:|---:|
| Original position values mapped to tool schema | 21 | 21 | 0 | 0 | 42 | 0 |
| Same data, one value converted exactly nm → µm | 21 | 21 | 0 | 0 | 42 | 0 |
| Control: duplicate the first position result | 22 | 20 | 2 | 2 | 42 | 1 |
| Control: change one thickness unit to mg | 21 | 20 | 1 | 1 | 41 | 1 |

The original baseline warnings were 21 `singleton` and 21 `uncertainty_missing`. They are expected because only one published value per position is supplied and absolute metrology uncertainty was not established. The equivalent-unit case retains the same exact canonical nm value (6.243904762 nm for the first position, confirmed through the validation API as well as CLI). Both conflicting copies are excluded in the duplicate control; the wrong dimension is rejected. These two controls are deliberately altered exports and do not describe failures in the source data.

These runs validate real input handling, provenance, units and controlled anomaly detection; they do **not** independently measure the NbN film, estimate measurement uncertainty, test deposition quality, or certify metrology. No actual coupon, instrument, private UIC data, or research result belonging to Saleh was used.

## Reproduce

From a clean directory:

```sh
git clone https://github.com/Saldwais/MaterialsDataDoctor.git
cd MaterialsDataDoctor
git checkout f4726bb91ecb3eb0fd99621278c931536f6e89f9
curl -fsSL 'https://zenodo.org/api/records/6675357/files/Fig_1a_Film_thickness_data_over_wafer_position.csv/content' -o source.csv
sha256sum source.csv
```

Run the following local conversion, then the actual CLI on each resulting file. No pre-populated source data is bundled in this repository.

```python
import csv
import copy
import hashlib
from decimal import Decimal
from pathlib import Path

assert hashlib.sha256(Path("source.csv").read_bytes()).hexdigest() == (
    "66b19567c7f2bf91e738926c1fc73a46af6ab08eab4efcea848917548008d3af")
with open("source.csv", newline="", encoding="utf-8") as stream:
    rows = list(csv.DictReader(stream, delimiter=";"))
assert len(rows) == 21
assert len({(r["Pos x (mm)"], r["Pos y (mm)"]) for r in rows}) == 21
header = ["sample_id", "measurement_type", "replicate_id", "value", "unit"]
data = [["position-" + str(i+1), "thickness", "published-1", r["Dicke (nm)"], "nm"]
        for i, r in enumerate(rows)]
equivalent = copy.deepcopy(data)
equivalent[0][3] = str(Decimal(equivalent[0][3]) / 1000)
equivalent[0][4] = "um"
duplicate = data + [data[0][:]]
bad = copy.deepcopy(data)
bad[0][4] = "mg"

for name, records in {"real_data": data, "equivalent_unit": equivalent,
                      "duplicate": duplicate, "wrong_dimension": bad}.items():
    with open(name + ".csv", "x", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(header)
        writer.writerows(records)
```

```sh
python -m materialsdatadoctor real_data.csv
python -m materialsdatadoctor equivalent_unit.csv
python -m materialsdatadoctor duplicate.csv
python -m materialsdatadoctor wrong_dimension.csv
# Last two intentionally exit 1.
```

Fingerprint of generated baseline input bytes: `907bbf8dd637302cb58212dfaf7093c4f4850fbf69303546e2514d1cdb0013e0`. Exact CLI package files and source checksums:

- `materialsdatadoctor/__init__.py`: `3f6e13fbff9f4613257c8f51bf28cb01dea23576cea793d769f00bfa0e921989`
- `materialsdatadoctor/__main__.py`: `f4f0a6b5acfdc8f57018abd705d66069227e3f02e0e2e0067e39116d968c5d61`
- `materialsdatadoctor/doctor.py`: `370d2d001916f6d713e997edb0526413882d1bc2b622e7fdb963132e5ca2b0e3`
