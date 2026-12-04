"""Local synthetic recovery rehearsal, not a production backup product.

The SQLite online backup API includes committed WAL data. A rehearsal uses only
temporary fictional databases and returns aggregate evidence, never DB bytes.
"""
from contextlib import closing
import os
from pathlib import Path
import secrets
import sqlite3
import tempfile
import time

from .db import connection
from .demo import seed
from .service import assign, history, incident, transition


def readonly(path):
    return sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True, timeout=5)


def verify_snapshot(path):
    """Check integrity, references and selected event/projection invariants."""
    with closing(readonly(path)) as conn:
        if conn.execute("PRAGMA user_version").fetchone()[0] != 1:
            raise ValueError("Unsupported snapshot schema")
        if conn.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("Snapshot integrity check failed")
        if conn.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise ValueError("Snapshot foreign key check failed")
        bad = conn.execute(
            "SELECT i.id FROM incidents i LEFT JOIN events e ON e.incident_id=i.id "
            "GROUP BY i.id HAVING count(e.id)!=i.version OR min(e.incident_version)!=1 "
            "OR max(e.incident_version)!=i.version LIMIT 1"
        ).fetchone()
        if bad is not None:
            raise ValueError("Snapshot event sequence does not reconcile")
        bad_projection = conn.execute(
            "SELECT i.id FROM incidents i WHERE i.status IS NOT "
            "(SELECT e.new_value FROM events e WHERE e.incident_id=i.id "
            "AND e.kind IN ('created','transition') ORDER BY e.incident_version DESC LIMIT 1) "
            "OR i.team IS NOT (SELECT e.new_value FROM events e WHERE e.incident_id=i.id "
            "AND e.kind='assigned' ORDER BY e.incident_version DESC LIMIT 1) LIMIT 1"
        ).fetchone()
        if bad_projection is not None:
            raise ValueError("Snapshot current projection does not reconcile")
        return {
            "integrity": "ok",
            "foreign_keys": "ok",
            "event_projection": "ok",
            "incidents": conn.execute("SELECT count(*) FROM incidents").fetchone()[0],
            "events": conn.execute("SELECT count(*) FROM events").fetchone()[0],
        }


def create_snapshot(source, destination):
    """Create and verify a NEW snapshot in a trusted local directory.

    Not an encrypted, scheduled, remote or disaster-tolerant backup. Never
    overwrite an existing destination. No source database is deleted or replaced.
    """
    destination = Path(destination)
    with closing(readonly(source)) as src:
        fd = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
        try:
            deadline = time.monotonic() + 10

            def check_progress(status, remaining, total):
                if time.monotonic() > deadline:
                    raise TimeoutError("Snapshot deadline exceeded")

            with closing(sqlite3.connect(destination, timeout=5)) as dst:
                src.backup(dst, pages=128, progress=check_progress, sleep=.05)
            return verify_snapshot(destination)
        except BaseException:
            destination.unlink(missing_ok=True)
            raise


def rehearse():
    """Recover a separate fictional snapshot and exercise authenticated writes."""
    from .web import create_app

    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        source = root / "source.sqlite3"
        restored = root / "recovered.sqlite3"
        credentials = seed(source)
        with connection(source) as conn:
            assign(conn, 2, 10, 1, "quality", "Rehearsal ownership")
            at_snapshot = incident(conn, 10)
            saved_history = history(conn, 10)
            # Source connection remains open; use SQLite's actual backup API.
            snapshot = create_snapshot(source, restored)
            transition(conn, 2, 10, 2, "investigating", "Source changed after snapshot")
            source_after = incident(conn, 10)

        with connection(restored) as conn:
            recovered = incident(conn, 10)
            recovered_history = history(conn, 10)
        if recovered != at_snapshot or recovered_history != saved_history:
            raise RuntimeError("Recovered record or history differs from snapshot")
        if source_after["version"] != recovered["version"] + 1:
            raise RuntimeError("Post-snapshot change was not isolated")

        app = create_app(restored, secret_key=secrets.token_urlsafe(32))
        app.testing = True
        client = app.test_client()
        client.get("/login")

        def csrf():
            with client.session_transaction() as session:
                return session["csrf"]

        login = client.post("/login", data={
            "username": "engineer", "password": credentials["engineer"], "csrf": csrf(),
        })
        if login.status_code != 303:
            raise RuntimeError("Recovered account authentication failed")
        before = client.get("/api/incidents/10")
        if before.status_code != 200 or before.json["incident"] != recovered:
            raise RuntimeError("Recovered service did not return the snapshot state")
        updated = client.post("/incidents/10/transition", data={
            "csrf": csrf(), "status": "investigating", "version": str(recovered["version"]),
            "reason": "Recovered service accepts a new authorized transition",
        })
        after = client.get("/api/incidents/10")
        if (updated.status_code != 303 or after.status_code != 200
                or after.json["incident"]["version"] != recovered["version"] + 1
                or len(after.json["events"]) != len(recovered_history) + 1):
            raise RuntimeError("Recovered service could not continue the lifecycle")
        with connection(source) as conn:
            if incident(conn, 10) != source_after:
                raise RuntimeError("Recovery unexpectedly changed original source")
        final = verify_snapshot(restored)
        return {
            "snapshot": snapshot,
            "restored_version": recovered["version"],
            "source_version_after_snapshot": source_after["version"],
            "post_snapshot_event_not_in_backup": True,
            "source_payload_preserved": recovered["inspection"] == at_snapshot["inspection"],
            "authenticated_read_http_status": before.status_code,
            "authorized_update_http_status": updated.status_code,
            "recovered_version_after_update": after.json["incident"]["version"],
            "recovered_database_after_update": final,
            "source_unchanged_by_recovery": True,
            "scope": "Fictional local SQLite, point-in-time recovery exercise; not a measured RPO/RTO, SLA or production recovery guarantee."
        }
