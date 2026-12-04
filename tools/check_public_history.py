"""Bounded public Git history check. Never print matched values or file contents."""
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
MAX_TEXT_BYTES = 2 * 1024 * 1024
PATTERNS = {
    "github_token": rb"\b(?:gh[pousr]_[A-Za-z0-9]{36,255}|github_pat_[A-Za-z0-9_]{40,255})\b",
    "openai_style_key": rb"\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{32,255}\b",
    "google_api_key": rb"\bAIza[A-Za-z0-9_-]{35}\b",
    "aws_access_key": rb"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b",
    "slack_token": rb"\bxox[baprs]-[A-Za-z0-9-]{20,255}\b",
    "telegram_bot_token": rb"\b[0-9]{8,12}:[A-Za-z0-9_-]{35}\b",
    "private_key_header": rb"-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY-----",
}
REVIEW_SUFFIXES = {".pt", ".pth", ".onnx", ".pkl", ".sqlite", ".sqlite3", ".db", ".zip", ".pdf", ".pem", ".key"}


def git(*args, input_data=None):
    return subprocess.run(
        ["git", *args], cwd=ROOT, input=input_data, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, check=True
    ).stdout


def main():
    if git("rev-parse", "--is-shallow-repository").strip() != b"false":
        raise RuntimeError("Full reachable history is required")
    # rev-list reports one representative path per object, not every renamed alias.
    objects = {}
    for line in git("rev-list", "--objects", "HEAD").splitlines():
        oid, _, path = line.partition(b" ")
        objects[oid] = path.decode("utf-8", errors="replace")
    metadata = git(
        "cat-file", "--batch-check=%(objectname) %(objecttype) %(objectsize)",
        input_data=b"\n".join(objects) + b"\n"
    )
    patterns = {name: re.compile(pattern) for name, pattern in PATTERNS.items()}
    assert patterns["github_token"].search(b"ghp_" + b"A" * 36)
    assert not patterns["github_token"].search(b"ghp_example")
    counts = dict.fromkeys(patterns, 0)
    total = text_blobs = binary = oversized = review_paths = 0
    for line in metadata.splitlines():
        oid, kind, size = line.split()
        if kind != b"blob":
            continue
        total += 1
        path = Path(objects[oid])
        if path.suffix.lower() in REVIEW_SUFFIXES or path.name == ".env":
            review_paths += 1
        if int(size) > MAX_TEXT_BYTES:
            oversized += 1
            continue
        raw = git("cat-file", "blob", oid.decode("ascii"))
        if b"\x00" in raw:
            binary += 1
            continue
        try:
            raw.decode("utf-8")
        except UnicodeDecodeError:
            binary += 1
            continue
        text_blobs += 1
        for name, pattern in patterns.items():
            counts[name] += int(pattern.search(raw) is not None)
    result = {
        "head": git("rev-parse", "HEAD").decode().strip(),
        "reachable_unique_blobs": total,
        "utf8_blobs_checked": text_blobs,
        "binary_blobs_skipped": binary,
        "oversized_blobs_skipped": oversized,
        "credential_pattern_blob_counts": counts,
        "representative_paths_requiring_review": review_paths,
        "scope": "HEAD-reachable blobs only; selected patterns; no image OCR, entitlement or rights checks."
    }
    print("PORTFOLIO_HISTORY " + json.dumps(result, sort_keys=True))
    return int(any(counts.values()) or bool(review_paths))


if __name__ == "__main__":
    sys.exit(main())
