"""Optional screening against user-declared numeric limits; never certification."""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from decimal import Decimal, localcontext
from typing import Any

from .doctor import UNITS, decimal_text, parse_number


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate limit field: {key}")
        result[key] = value
    return result


def read_limits(raw: bytes) -> dict[str, Any]:
    """Parse an explicit-unit mapping with exact string bounds and no defaults."""
    if len(raw) > 65_536:
        raise ValueError("limits file exceeds 64 KiB")
    try:
        data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("limits must be UTF-8 JSON") from exc
    if not isinstance(data, dict) or not data or set(data) - set(UNITS):
        raise ValueError("limits must map thickness and/or mass to bounds")
    limits = {}
    for kind, spec in data.items():
        if not isinstance(spec, dict) or set(spec) != {"minimum", "maximum", "unit"}:
            raise ValueError(f"{kind}: expected minimum, maximum and unit only")
        canonical, factors = UNITS[kind]
        if not isinstance(spec["unit"], str) or spec["unit"] not in factors:
            raise ValueError(f"{kind}: unsupported limit unit")
        if not all(isinstance(spec[k], str) for k in ("minimum", "maximum")):
            raise ValueError(f"{kind}: bounds must be decimal strings")
        lower = parse_number(spec["minimum"], "minimum", nonnegative=True)
        upper = parse_number(spec["maximum"], "maximum", nonnegative=True)
        if lower >= upper:
            raise ValueError(f"{kind}: minimum must be less than maximum")
        with localcontext() as ctx:
            ctx.prec = 80
            scale = factors[spec["unit"]]
            limits[kind] = {
                "minimum": decimal_text(lower * scale),
                "maximum": decimal_text(upper * scale),
                "unit": canonical,
            }
    return {"limits_sha256": hashlib.sha256(raw).hexdigest(), "limits": limits}


def screen(report: dict[str, Any], limits_raw: bytes) -> dict[str, Any]:
    """Classify valid rows only. Missing uncertainty never becomes a pass."""
    metadata = read_limits(limits_raw)
    rows = []
    with localcontext() as ctx:
        ctx.prec = 128
        for row in report["normalized_rows"]:
            kind = row["measurement_type"]
            limit = metadata["limits"].get(kind)
            value = Decimal(row["value"])
            unc = row["uncertainty"]
            lo = hi = None
            if limit is None:
                status = "no_limit"
            else:
                a, b = Decimal(limit["minimum"]), Decimal(limit["maximum"])
                if unc is None:
                    status = ("point_inside_uncertainty_missing" if a <= value <= b
                              else "point_outside_uncertainty_missing")
                else:
                    # This is the stated numeric interval only, not a confidence interval.
                    lower, upper = value - Decimal(unc), value + Decimal(unc)
                    lo, hi = decimal_text(lower), decimal_text(upper)
                    if lower >= a and upper <= b:
                        status = "interval_inside"
                    elif upper < a or lower > b:
                        status = "interval_outside"
                    else:
                        status = "interval_overlap"
            rows.append({
                "source_line": row["source_line"], "sample_id": row["sample_id"],
                "replicate_id": row["replicate_id"], "measurement_type": kind,
                "unit": row["unit"], "value": row["value"],
                "reported_uncertainty": unc, "interval_lower": lo, "interval_upper": hi,
                "status": status,
            })
    return {
        **metadata,
        "scope": "numeric screening only; not conformance, uncertainty validation or certification",
        "counts": dict(sorted(Counter(row["status"] for row in rows).items())),
        "rejected_rows_not_screened": report["counts"]["rejected_rows"],
        "rows": rows,
    }


def screening_summary(report: dict[str, Any]) -> str:
    data = report["screening"]
    lines = ["Optional numeric limit screening (not certification):",
             f"  Limits SHA-256: {data['limits_sha256']}"]
    for status, count in data["counts"].items():
        lines.append(f"  {status}: {count}")
    lines.append(f"  rejected rows not screened: {data['rejected_rows_not_screened']}")
    return "\n".join(lines)
