# Real research validation: EPFL silicone-oil film thickness data

Independent measurement-data screening, executed 2026-12-27 UTC using MaterialsDataDoctor `388ebe3d1b85b8d5c4b927c7919dde4989aeb285`. The local CLI, validator and screening module Git blobs were checked against the pinned version.

Source: L. Molefe, G. A. Zampogna, J. M. Kolinski and F. Gallaire, **Coating thickness prediction for a viscous film on a rough plate**, Journal of Fluid Mechanics (2024). [Authors' dataset, Zenodo version DOI 10.5281/zenodo.13939482](https://doi.org/10.5281/zenodo.13939482). This case includes every CSV under Figure 10's experimental directory (seven files); excludes theoretical predictions. The source labels the measured film thickness h0 in metres. Aggregate standard deviations are **not** converted into absolute measurement uncertainty, and each published estimate is treated separately, not as a sequence of repeated readings of a single specimen.

| Outcome | Actual result |
|---|---:|
| Source estimates | 69 |
| Accepted strictly positive thickness estimates | 54 |
| Rejected zero thickness estimates | 15 |
| Warnings | 123 (69 missing uncertainty, 54 singleton) |
| Illustrative 5–25 µm point-only screening | 17 inside, 37 outside |
| Rejected rows excluded from screening | 15 |
| CLI exit | 1 |

Independent decimal arithmetic confirmed the same counts: 15 zeros, 17 inside, 37 outside. This is a useful limitation exposed by actual data: **zero values can be meaningful scientific observations**, but the current positive-only tool rejects them. They were not deleted, replaced, or represented as source errors; their provenance is preserved in the rejection report. Limits of 5–25 µm are illustrative only, not research-author acceptance criteria. No absolute uncertainties were inferred and no conformance pass, material fabrication or metrology certification is claimed.

## Reproduce

From a separate temporary directory:

```sh
curl -fsSL 'https://zenodo.org/api/records/13939482/files/data.zip/content' -o data.zip
sha256sum data.zip
# 4bbcaa7f1d682a1a6b3679916d3f94591242a58234a2936218abf8ff0e8189b0
```

Verified member hashes (relative to `data/figure10/experiment/`):

| File | SHA-256 |
|---|---|
| 10_l=12um_aggregate.csv | 5d55bbc71b2a619a3b1cb502267f00ab9597a0332443358ffe4d2110d85e36ce |
| 10_l=18um_aggregate.csv | d8e30086e50d9dbba6651cda6f971f950d6d3c046b9a5d9fdcad96dfce7c9d6a |
| 10_l=36um_aggregate.csv | 43d3bc6521cd3fe13c6905c00d089b0dfbf25fc4203d4f62d3c9540f6b9dc344 |
| 10_l=5um_aggregate.csv | c965a44a68fa8e9694562ddc9ad4e2de20551a4e5b45f00763308c2c1d16de97 |
| 10_l=6um_aggregate.csv | c5eaab7ec1f02183d63d41a05513b3e49ad10012ce1ffdb492cca36db5cf5299 |
| 10_l=72um_aggregate.csv | 36419a6789b730f828ca900435fd2a460ddc9b5bd9877ec7cce3cd23d9bfa703 |
| 10_smooth.csv | 65fb50a27c50ee57dd391e43463ae7052345eb1452d2447808379b80a57ef064 |

Run the following converter in the temporary directory. It preserves each source row ID, extracts the documented thickness column and uses exact decimal unit conversion; no original data are redistributed here.

```python
import csv,hashlib,zipfile
from decimal import Decimal
from pathlib import Path
from collections import Counter
assert hashlib.sha256(Path('data.zip').read_bytes()).hexdigest()=='4bbcaa7f1d682a1a6b3679916d3f94591242a58234a2936218abf8ff0e8189b0'
rows=[]
with zipfile.ZipFile('data.zip') as z:
    for name in sorted(x for x in z.namelist() if x.startswith('data/figure10/experiment/') and x.endswith('.csv')):
        raw=z.read(name)
        print(name,hashlib.sha256(raw).hexdigest())
        smooth=name.endswith('smooth.csv')
        lines=raw.decode().splitlines()
        assert 'h0 (m)' in lines[0 if smooth else 1]
        for i,line in enumerate(lines):
            if line.startswith('#'): continue
            value=Decimal(next(csv.reader([line]))[4 if smooth else 2])*Decimal(1000000)
            rows.append([Path(name).stem+'-line-'+str(i+1),'thickness','published',str(value),'um','',''])
values=[Decimal(x[3]) for x in rows]
assert Counter('zero' if x==0 else 'inside' if 5<=x<=25 else 'outside' for x in values)=={'zero':15,'inside':17,'outside':37}
with open('real.csv','x',newline='') as f:
    w=csv.writer(f)
    w.writerow(['sample_id','measurement_type','replicate_id','value','unit','uncertainty','uncertainty_unit'])
    w.writerows(rows)
Path('bounds.json').write_text('{"thickness":{"minimum":"5","maximum":"25","unit":"um"}}')
```

From the pinned MaterialsDataDoctor checkout (adjust absolute paths to the temporary directory):

```sh
python -m materialsdatadoctor /tmp/case_materials_real/real.csv --limits /tmp/case_materials_real/bounds.json --json /tmp/case_materials_real/result.json
# Expected exit 1. Inspect counts, rejected_rows and screening.counts in result.json.
```

No paid APIs, physical experiments, upstream modifications or author endorsement.
