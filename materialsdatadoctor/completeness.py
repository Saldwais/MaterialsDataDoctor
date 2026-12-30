"""Check accepted measurements against an experiment's planned sample groups."""
import json

from .doctor import UNITS


def check_plan(report, raw: bytes) -> dict:
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate experiment plan key: {key}")
            result[key] = value
        return result

    plan = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique)
    if not isinstance(plan, list) or not plan:
        raise ValueError("experiment plan must be a nonempty JSON array")
    expected = {}
    fields = {"sample_id", "measurement_type", "min_replicates"}
    for i, entry in enumerate(plan, 1):
        label = f"experiment plan entry {i}"
        if not isinstance(entry, dict) or set(entry) != fields:
            raise ValueError(f"{label} requires sample_id, measurement_type, min_replicates")
        sample, kind, minimum = entry["sample_id"], entry["measurement_type"], entry["min_replicates"]
        if (not isinstance(sample, str) or not sample or sample != sample.strip()
                or len(sample) > 128 or any(ord(c) < 32 or ord(c) == 127 for c in sample)):
            raise ValueError(f"{label} has an invalid sample_id")
        if not isinstance(kind, str) or kind not in UNITS:
            raise ValueError(f"{label} has an unsupported measurement_type")
        if type(minimum) is not int or minimum < 1:
            raise ValueError(f"{label} min_replicates must be a positive integer")
        key = (sample, kind)
        if key in expected:
            raise ValueError(f"{label} duplicates a planned sample and measurement type")
        expected[key] = minimum

    counts = {(g["sample_id"], g["measurement_type"]): g["n"] for g in report["summary"]}
    groups = []
    for key, minimum in sorted(expected.items()):
        n = counts.get(key, 0)
        groups.append({
            "sample_id": key[0], "measurement_type": key[1],
            "min_replicates": minimum, "accepted_replicates": n,
            "missing_replicates": max(0, minimum - n),
            "status": "complete" if n >= minimum else "missing" if n == 0 else "insufficient",
        })
    unexpected = [
        {"sample_id": k[0], "measurement_type": k[1], "accepted_replicates": counts[k]}
        for k in sorted(counts.keys() - expected.keys())
    ]
    return {"complete": all(g["status"] == "complete" for g in groups),
            "groups": groups, "unexpected_groups": unexpected,
            "limitation": "Only accepted, nonduplicate rows count. Unexpected groups are reported for review but do not fail completeness."}
