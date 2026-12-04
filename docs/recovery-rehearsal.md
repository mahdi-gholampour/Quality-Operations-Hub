# Service recovery rehearsal

A quality register has operational value only if its records remain recoverable. This local exercise tests the current SQLite schema and the same authenticated workflow, using generated accounts and temporary fictional records. It is an AI-assisted engineering lab, not a claim of prior industrial ITSM experience.

## Reproduce

From the quality application directory with its runtime dependencies installed:

```bash
python -m quality_hub rehearse-recovery
```

Optionally save the aggregate report to a **new** file using `--output`. The connected reviewer bundle also runs the exercise. Temporary source and recovered database files are not included in the exported evidence.

## Exercise and acceptance criteria

1. Seed a fictional register, assign the existing inspection incident and record its current version and events.
2. Use SQLite's online backup API to create a new consistent copy. Check database integrity, references, event version continuity and the current state/team projection.
3. Commit another event on the source after the backup. The recovered database must still have the earlier version and intact inspection payload.
4. Instantiate a new local application using the recovered copy. Authenticate, read the recovered record and continue the allowed lifecycle with the correct version.
5. Check that the recovered database remains consistent and that the original source was not modified by the recovery operation.

The later source event is deliberately not in the snapshot. This makes the recovery-point limitation visible instead of implying zero data loss. No time-based recovery objective is measured.

## Operational decision

Before a real rollout, an accountable owner would define data classification, backup frequency and retention, encryption, access management, off-host storage, incident escalation and tested recovery objectives. A successful local rehearsal is a starting point for those requirements, not a substitute for them. Do not run these examples on operational databases, publish backup files or treat a database hash as proof of authenticity.

[Implementation](../quality_hub/recovery.py) · [Regression tests](../tests/test_recovery.py) · [Design](design.md)
