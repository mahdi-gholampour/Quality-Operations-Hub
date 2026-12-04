"""Transactional incident lifecycle. Human assignment is never replaced by ML."""
from datetime import datetime, timezone
import csv
import io
import json
import sqlite3

from .contracts import (
    AREAS, PRIORITIES, STATUSES, TEAMS, DomainError, choice, identifier,
    inspection_record, integer, text,
)
from .db import write
from .routing import default_router

PAGE_SIZE = 8
EXPORT_LIMIT = 1000
TRANSITIONS = {"open": ("investigating",), "investigating": ("resolved",),
               "resolved": ("closed", "investigating"), "closed": ()}


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def actor(conn, uid, engineer=False):
    u = conn.execute("SELECT id, username, role FROM users WHERE id=?", (uid,)).fetchone()
    if u is None or engineer and u["role"] != "engineer":
        raise DomainError("You do not have permission for this action.", 403)
    return u


def incident(conn, iid):
    row = conn.execute("SELECT i.*, u.username AS creator FROM incidents i JOIN users u "
                       "ON u.id=i.created_by WHERE i.id=?", (iid,)).fetchone()
    if row is None:
        raise DomainError("Incident not found.", 404)
    result = dict(row)
    result["suggestion"] = json.loads(result.pop("suggestion_json"))
    result["inspection"] = json.loads(result.pop("source_payload")) if result["source_payload"] else None
    result.pop("source_payload", None)
    return result


def history(conn, iid):
    return [dict(r) for r in conn.execute(
        "SELECT e.*, u.username AS actor FROM events e JOIN users u ON u.id=e.actor_id "
        "WHERE incident_id=? ORDER BY incident_version DESC", (iid,))]


def _event(conn, iid, uid, kind, old, new, note, at, version):
    conn.execute(
        "INSERT INTO events(incident_id,actor_id,kind,old_value,new_value,note,at,incident_version) "
        "VALUES(?,?,?,?,?,?,?,?)", (iid,uid,kind,old,new,note,at,version))


def _context(area, asset, batch):
    return choice(area,AREAS,"area"), identifier(asset,"Asset"), identifier(batch,"Batch")


def _create(conn, uid, title, note, area, asset, batch, priority,
            source, digest=None, payload=None):
    suggestion = default_router().predict(title + " " + note)
    with write(conn):
        actor(conn,uid)
        if digest:
            existing = conn.execute("SELECT id,area,asset,batch FROM incidents WHERE source_digest=?",
                                    (digest,)).fetchone()
            if existing:
                if (existing["area"],existing["asset"],existing["batch"]) != (area,asset,batch):
                    raise DomainError("This inspection already belongs to a different context.",409)
                return existing["id"], False
        at = utc_now()
        cur = conn.execute(
            "INSERT INTO incidents(title,note,area,asset,batch,priority,source,source_digest,"
            "source_payload,suggestion_json,created_by,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (title,note,area,asset,batch,priority,source,digest,payload,
             json.dumps(suggestion,allow_nan=False),uid,at,at))
        iid = cur.lastrowid
        _event(conn,iid,uid,"created",None,"open","Inspection imported." if digest else "Incident recorded.",at,1)
        return iid, True


def create_manual(conn, uid, *, title, note, area, asset, batch, priority):
    area,asset,batch = _context(area,asset,batch)
    return _create(conn,uid,text(title,100,"Title"),text(note,2000,"Description"),
                   area,asset,batch,choice(priority,PRIORITIES,"priority"),"manual")


def import_inspection(conn,uid,raw,*,area,asset,batch):
    area,asset,batch = _context(area,asset,batch)
    p,canonical,digest = inspection_record(raw)
    if p["status"] == "uninspectable":
        title = "Inspection image requires review"
        note = ("Camera image quality failed screening: " + p["quality_reason"] +
                ". Verify lighting and acquisition before inspection.")
    else:
        title = "Surface anomaly requires review"
        count = len(p["regions"])
        region_word = "region" if count == 1 else "regions"
        note = (f"Surface inspection flagged {p['flagged_pixels']} pixels in {count} {region_word}. "
                "Review surface defect evidence and quality inspection mask; confirm with operator.")
    return _create(conn,uid,title,note,area,asset,batch,"high","inspection",digest,canonical)


def _locked_incident(conn, uid, iid, version):
    actor(conn,uid,engineer=True)
    integer(version,1,2**31-1,"version")
    row = incident(conn,iid)
    if row["version"] != version:
        raise DomainError("The record changed. Reload before updating.",409)
    return row


def assign(conn,uid,iid,version,team,note):
    team=choice(team,TEAMS,"team")
    note=text(note,500,"Reason")
    with write(conn):
        row=_locked_incident(conn,uid,iid,version)
        if row["status"] not in ("open","investigating"):
            raise DomainError("Assignment is allowed only for open or investigating incidents.",409)
        if row["team"] == team:
            raise DomainError("The selected team already owns this incident.",409)
        at=utc_now()
        cur=conn.execute("UPDATE incidents SET team=?,version=version+1,updated_at=? WHERE id=? AND version=?",
                         (team,at,iid,version))
        if cur.rowcount != 1:
            raise DomainError("The record changed. Reload before updating.",409)
        _event(conn,iid,uid,"assigned",row["team"],team,note,at,version+1)


def transition(conn,uid,iid,version,status,note):
    status=choice(status,STATUSES,"status")
    note=text(note,500,"Reason")
    with write(conn):
        row=_locked_incident(conn,uid,iid,version)
        if status not in TRANSITIONS[row["status"]]:
            raise DomainError("This state transition is not allowed.",409)
        if row["team"] is None:
            raise DomainError("Assign a responsible team before starting investigation.",409)
        at=utc_now()
        resolved = at if status=="resolved" else row["resolved_at"] if status=="closed" else None
        cur=conn.execute("UPDATE incidents SET status=?,resolved_at=?,version=version+1,updated_at=? "
                         "WHERE id=? AND version=?", (status,resolved,at,iid,version))
        if cur.rowcount != 1:
            raise DomainError("The record changed. Reload before updating.",409)
        _event(conn,iid,uid,"transition",row["status"],status,note,at,version+1)


def filters(params):
    f={}
    for key,options in (("status",(*STATUSES,"active")),("priority",PRIORITIES),("team",(*TEAMS,"unassigned")),("area",AREAS),("history",("reopened",))):
        f[key]=choice(params.get(key,"all"),("all",*options),key)
    q=params.get("q","").strip()
    f["q"]=text(q,100,"Search") if q else ""
    return f


def _where(f):
    clauses, values = [], []
    for key in ("status","priority","team","area","history"):
        v=f[key]
        if v=="all":
            continue
        if key=="team" and v=="unassigned":
            clauses.append("team IS NULL")
        elif key=="status" and v=="active":
            clauses.append("status IN ('open','investigating')")
        elif key=="history":
            clauses.append("EXISTS (SELECT 1 FROM events e WHERE e.incident_id=incidents.id "
                           "AND e.kind='transition' AND e.old_value='resolved' AND e.new_value='investigating')")
        else:
            clauses.append(key+"=?")
            values.append(v)
    if f["q"]:
        needle = "%" + f["q"].replace("\\","\\\\").replace("%","\\%").replace("_","\\_") + "%"
        clauses.append("(title LIKE ? ESCAPE '\\' OR asset LIKE ? ESCAPE '\\' OR batch LIKE ? ESCAPE '\\')")
        values.extend([needle]*3)
    return (" WHERE "+" AND ".join(clauses) if clauses else ""),values


def list_incidents(conn,f,page=1,export=False):
    where,values=_where(f)
    count=conn.execute("SELECT count(*) FROM incidents"+where,values).fetchone()[0]
    limit=EXPORT_LIMIT if export else PAGE_SIZE
    if export and count>limit:
        raise DomainError("Narrow filters before exporting more than 1,000 rows.",400)
    pages=max(1,(count+limit-1)//limit)
    if type(page) is not int or not 1<=page<=pages:
        raise DomainError("Page outside available results.",400)
    rows=conn.execute(
        "SELECT id,title,area,asset,batch,priority,team,status,source,version,created_at,updated_at "
        "FROM incidents"+where+" ORDER BY id DESC LIMIT ? OFFSET ?",(*values,limit,(page-1)*limit))
    return [dict(r) for r in rows],count,pages


def dashboard(conn):
    counts={s:0 for s in STATUSES}
    for r in conn.execute("SELECT status,count(*) AS n FROM incidents GROUP BY status"):
        counts[r["status"]]=r["n"]
    teams={t:0 for t in (*TEAMS,"unassigned")}
    for r in conn.execute("SELECT team,count(*) AS n FROM incidents WHERE status IN ('open','investigating') GROUP BY team"):
        teams[r["team"] or "unassigned"]=r["n"]
    high=conn.execute("SELECT count(*) FROM incidents WHERE priority='high' AND status IN ('open','investigating')").fetchone()[0]
    return {"counts":counts,"teams":teams,"active":counts["open"]+counts["investigating"],
            "high":high,"total":sum(counts.values()),"resolved":counts["resolved"],"closed":counts["closed"]}


def process_insights(conn):
    """Describe the recorded incident process, not factory throughput or SLA."""
    areas = [dict(r) for r in conn.execute(
        "SELECT area,count(*) AS active,"
        "sum(CASE WHEN team IS NULL THEN 1 ELSE 0 END) AS unassigned,"
        "sum(CASE WHEN priority='high' THEN 1 ELSE 0 END) AS high_priority "
        "FROM incidents WHERE status IN ('open','investigating') "
        "GROUP BY area ORDER BY active DESC,area"
    )]
    active = sum(row["active"] for row in areas)
    unassigned = sum(row["unassigned"] for row in areas)
    high = sum(row["high_priority"] for row in areas)
    cohort = conn.execute(
        "SELECT count(DISTINCT CASE WHEN new_value='resolved' THEN incident_id END),"
        "count(DISTINCT CASE WHEN old_value='resolved' AND new_value='investigating' THEN incident_id END),"
        "count(CASE WHEN old_value='resolved' AND new_value='investigating' THEN 1 END) "
        "FROM events WHERE kind='transition'"
    ).fetchone()
    def fraction(n, d):
        return {"numerator": n, "denominator": d, "percent": round(100*n/d,1) if d else None}
    return {
        "active": active, "high_priority_active": high,
        "unassigned_active": fraction(unassigned, active),
        "reopened_cases": fraction(cohort[1], cohort[0]),
        "reopen_events": cohort[2], "areas": areas,
        "scope": "All recorded local incidents and their retained event history; not a time-window KPI."
    }


def csv_export(rows):
    fields=("id","title","area","asset","batch","priority","team","status","source","version","created_at","updated_at")
    buffer=io.StringIO(newline="")
    writer=csv.DictWriter(buffer,fieldnames=fields,lineterminator="\n")
    writer.writeheader()
    for r in rows:
        def safe(v):
            if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@")):
                return "'"+v
            return v
        writer.writerow({k:safe(r[k]) for k in fields})
    return buffer.getvalue()
