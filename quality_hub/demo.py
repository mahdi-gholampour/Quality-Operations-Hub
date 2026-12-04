"""Fictional seed records and generated local-only demonstration accounts."""
from pathlib import Path
import secrets

from werkzeug.security import generate_password_hash

from .db import connection, initialize, write
from .service import create_manual, assign, transition, import_inspection

ROOT = Path(__file__).resolve().parents[1]
DEMO = [
    ("Inspection station calibration", "Camera lighting variation and sensor calibration need review.", "inspection", "CAM-02", "B-2601", "high", "maintenance", "investigating"),
    ("Coating record mismatch", "Batch identifier mismatch in coating database record; verify mapping.", "data", "DB-01", "B-2601", "normal", "data", "resolved"),
    ("Rolling schedule discrepancy", "Shift plan and production schedule conflict; review coil dispatch.", "rolling", "LINE-01", "B-2602", "normal", "operations", "closed"),
    ("Reference mask alignment", "Surface inspection mask alignment and defect annotation review.", "inspection", "CAM-01", "B-2603", "low", "quality", "closed"),
    ("Coolant pump vibration", "Pump vibration and bearing noise during rolling; inspect motor.", "utilities", "PUMP-03", "B-2604", "high", "maintenance", "investigating"),
    ("Missing batch metadata", "Batch identifier and timestamp missing from inspection database import.", "data", "DB-01", "B-2605", "normal", "data", "open"),
    ("Coil transfer waiting", "Production schedule and shift dispatch waiting for material transfer.", "rolling", "LINE-02", "B-2606", "normal", "operations", "open"),
    ("Print variation review", "Localized color deviation and surface defect review against reference.", "coating", "COAT-01", "B-2607", "high", "quality", "investigating"),
    ("Review checklist update", "Operator review of defect mask and inspection quality checklist.", "inspection", "CAM-01", "B-2608", "low", None, "open"),
]


def seed(path, passwords=None):
    # CLI generates fresh credentials; deterministic values are test-only.
    passwords = passwords or {role: secrets.token_urlsafe(15) for role in ("operator","engineer")}
    initialize(path)
    try:
        with connection(path) as conn:
            with write(conn):
                for role in ("operator","engineer"):
                    conn.execute("INSERT INTO users(username,password_hash,role) VALUES(?,?,?)",
                                 (role,generate_password_hash(passwords[role]),role))
            for title,note,area,asset,batch,priority,team,status in DEMO:
                iid,_=create_manual(conn,1,title=title,note=note,area=area,asset=asset,batch=batch,priority=priority)
                version=1
                if team:
                    assign(conn,2,iid,version,team,"Synthetic demonstration assignment.")
                    version+=1
                if status in ("investigating","resolved","closed"):
                    transition(conn,2,iid,version,"investigating","Synthetic investigation started.")
                    version+=1
                if status in ("resolved","closed"):
                    transition(conn,2,iid,version,"resolved","Synthetic corrective action reviewed.")
                    version+=1
                if status=="closed":
                    transition(conn,2,iid,version,"closed","Synthetic verification completed.")
            import_inspection(conn,1,(ROOT/"examples/inspection.json").read_bytes(),
                              area="inspection",asset="CAM-03",batch="DEMO-2609")
    except BaseException:
        Path(path).unlink(missing_ok=True)
        raise
    return passwords
