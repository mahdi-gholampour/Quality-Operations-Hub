"""Untrusted input boundaries, including the public steel-lab v1 record."""
import hashlib
import json
import re
import unicodedata

AREAS = ("rolling", "coating", "inspection", "utilities", "data")
PRIORITIES = ("low", "normal", "high")
TEAMS = ("quality", "maintenance", "data", "operations")
STATUSES = ("open", "investigating", "resolved", "closed")
METHODS = ("global", "local", "detrended")
MAX_IMPORT = 128 * 1024
SCOPE = "Contrast anomalies only; no automatic product acceptance or rejection."


class DomainError(ValueError):
    def __init__(self, message, code=400):
        super().__init__(message)
        self.code = code


def text(value, limit, field):
    if not isinstance(value, str):
        raise DomainError(f"{field} is required.")
    value = value.strip()
    if not 1 <= len(value) <= limit or any(
        unicodedata.category(c) in ("Cc", "Cs") and c not in "\n\t" for c in value
    ):
        raise DomainError(f"{field} must contain 1–{limit} valid characters.")
    return value


def choice(value, options, field):
    if value not in options:
        raise DomainError(f"Invalid {field}.")
    return value


def identifier(value, field):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,39}", value):
        raise DomainError(f"{field}: use 1–40 letters, digits, dots, underscores or hyphens.")
    return value


def integer(value, low, high, field):
    if type(value) is not int or not low <= value <= high:
        raise DomainError(f"Invalid {field}.")
    return value


def number(value, low, high, field):
    if type(value) not in (int, float) or not low <= value <= high:
        raise DomainError(f"Invalid {field}.")
    return value


def object_fields(value, keys, field):
    if not isinstance(value, dict) or set(value) != set(keys):
        raise DomainError(f"Unexpected fields in {field}.")
    return value


def parse_json(raw):
    if not isinstance(raw, bytes) or len(raw) > MAX_IMPORT:
        raise DomainError("Inspection file exceeds the 128 KiB limit.")

    def unique(pairs):
        result = {}
        for k, v in pairs:
            if k in result:
                raise DomainError("Duplicate JSON key.")
            result[k] = v
        return result

    def reject_constant(_):
        raise DomainError("Nonfinite JSON value.")

    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=unique, parse_constant=reject_constant)
    except DomainError:
        raise
    except (ValueError, UnicodeError, RecursionError, OverflowError) as exc:
        raise DomainError("Invalid UTF-8 inspection JSON.") from exc


def inspection_record(raw):
    """Validate advisory records only; no-anomaly frames are not incidents."""
    p = object_fields(parse_json(raw), (
        "schema_version", "shape_hw", "settings", "status", "quality_reason",
        "operator_review_required", "flagged_pixels", "regions", "evidence_scope", "image_sha256"
    ), "inspection record")
    integer(p["schema_version"], 1, 1, "schema version")
    shape = p["shape_hw"]
    if not isinstance(shape, list) or len(shape) != 2:
        raise DomainError("Invalid frame shape.")
    h, w = [integer(v, 48, 1_048_576, "frame dimension") for v in shape]
    if h*w > 1_048_576:
        raise DomainError("Frame exceeds the inspection pixel limit.")
    settings = object_fields(p["settings"], ("method", "threshold", "min_area"), "settings")
    choice(settings["method"], METHODS, "method")
    number(settings["threshold"], 1, 255, "threshold")
    min_area = integer(settings["min_area"], 1, 10_000, "minimum area")
    status = choice(p["status"], ("review_required", "uninspectable", "no_anomaly_flagged"), "status")
    if type(p["operator_review_required"]) is not bool or p["operator_review_required"] != (status != "no_anomaly_flagged"):
        raise DomainError("Inconsistent review flag.")
    if p["evidence_scope"] != SCOPE:
        raise DomainError("Unexpected inspection evidence scope.")
    if not isinstance(p["image_sha256"], str) or not re.fullmatch(r"[a-f0-9]{64}", p["image_sha256"]):
        raise DomainError("Invalid image SHA-256.")
    flagged = integer(p["flagged_pixels"], 0, h*w, "flagged pixel count")
    regions = p["regions"]
    if not isinstance(regions, list) or len(regions) > 1024:
        raise DomainError("Invalid or oversized region list.")
    total, ids = 0, set()
    for r in regions:
        object_fields(r, ("region_id", "bbox_xyxy", "area_px", "peak_residual"), "region")
        rid = integer(r["region_id"], 1, h*w, "region id")
        if rid in ids:
            raise DomainError("Duplicate region identifier.")
        ids.add(rid)
        box = r["bbox_xyxy"]
        if not isinstance(box, list) or len(box) != 4:
            raise DomainError("Invalid bounding box.")
        x1,y1,x2,y2 = [integer(v, 0, lim, "coordinate") for v,lim in zip(box,(w,h,w,h))]
        if not x1 < x2 or not y1 < y2:
            raise DomainError("Degenerate bounding box.")
        total += integer(r["area_px"], min_area, (x2-x1)*(y2-y1), "region area")
        # Exported residual can be rounded to three decimal places.
        number(r["peak_residual"], max(0, settings["threshold"] - .001), 255, "peak residual")
    if total != flagged:
        raise DomainError("Region areas do not reconcile with flagged pixels.")
    if status == "uninspectable":
        if regions or flagged or p["quality_reason"] not in ("excessive_clipping", "insufficient_variation"):
            raise DomainError("Inconsistent uninspectable record.")
    elif p["quality_reason"] is not None or bool(regions) != (status == "review_required"):
        raise DomainError("Inconsistent inspection result.")
    if status == "no_anomaly_flagged":
        raise DomainError("No review flag: this record does not create an incident.")
    # Numeric threshold/peak values and region ordering are normalized for deduplication.
    p["settings"]["threshold"] = float(settings["threshold"])
    for r in regions:
        r["peak_residual"] = float(r["peak_residual"])
    p["regions"] = sorted(regions, key=lambda r: r["region_id"])
    canonical = json.dumps(p, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return p, canonical, hashlib.sha256(canonical.encode("utf-8")).hexdigest()
