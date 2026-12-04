from concurrent.futures import ThreadPoolExecutor
import csv
import io
import json
import sqlite3

from common import DatabaseCase, EXAMPLE
from quality_hub import service as s
from quality_hub.contracts import DomainError
from quality_hub.db import connection, initialize


def manual(**overrides):
    return dict(title="Pump vibration",note="Motor bearing vibration and coolant pump noise.",
                area="utilities",asset="PUMP-07",batch="DEMO-777",priority="high") | overrides


class ServiceTests(DatabaseCase):
    def create(self,**kwargs):
        return s.create_manual(self.conn,1,**manual(**kwargs))[0]

    def count(self):
        return self.conn.execute("SELECT count(*) FROM incidents").fetchone()[0]

    def test_seed_dashboard_reconciles(self):
        d=s.dashboard(self.conn)
        self.assertEqual((d["total"],d["active"],d["high"],d["resolved"],d["closed"]),(10,7,4,1,2))
        self.assertEqual(sum(d["counts"].values()),10)
        self.assertEqual(sum(d["teams"].values()),7)

    def test_process_insights_seed_and_repeated_reopens(self):
        first=s.process_insights(self.conn)
        self.assertEqual(first["unassigned_active"],{"numerator":2,"denominator":7,"percent":28.6})
        self.assertEqual(first["reopened_cases"],{"numerator":0,"denominator":3,"percent":0.0})
        self.assertEqual(sum(r["active"] for r in first["areas"]),7)
        self.assertEqual(sum(r["high_priority"] for r in first["areas"]),4)
        self.assertEqual(first["reopen_events"],0)
        s.transition(self.conn,2,2,4,"investigating","First recheck")
        s.transition(self.conn,2,2,5,"resolved","Correction reviewed")
        s.transition(self.conn,2,2,6,"investigating","Second recheck")
        result=s.process_insights(self.conn)
        self.assertEqual(result["reopened_cases"],{"numerator":1,"denominator":3,"percent":33.3})
        self.assertEqual(result["reopen_events"],2)
        self.assertEqual(result["active"],8)

    def test_process_insights_empty_database(self):
        empty=self.path.with_name("empty.sqlite3")
        initialize(empty)
        with connection(empty) as conn:
            result=s.process_insights(conn)
        self.assertEqual(result["areas"],[])
        self.assertEqual(result["active"],0)
        self.assertIsNone(result["unassigned_active"]["percent"])
        self.assertIsNone(result["reopened_cases"]["percent"])
        self.assertEqual(result["reopen_events"],0)

    def test_insight_drilldowns_reconcile_with_metrics(self):
        def query(**filters):
            return s.list_incidents(self.conn,s.filters(filters),export=True)
        metrics=s.process_insights(self.conn)
        rows,n,_=query(status="active",team="unassigned")
        self.assertEqual(n,metrics["unassigned_active"]["numerator"])
        self.assertTrue(all(r["team"] is None and r["status"] in ("open","investigating") for r in rows))
        _,n,_=query(status="active",priority="high")
        self.assertEqual(n,metrics["high_priority_active"])
        for row in metrics["areas"]:
            matching,n,_=query(status="active",area=row["area"])
            self.assertEqual(n,row["active"])
            self.assertTrue(all(r["area"]==row["area"] for r in matching))
        s.transition(self.conn,2,2,4,"investigating","First recheck")
        s.transition(self.conn,2,2,5,"resolved","Correction reviewed")
        s.transition(self.conn,2,2,6,"investigating","Second recheck")
        rows,n,_=query(history="reopened")
        self.assertEqual(n,s.process_insights(self.conn)["reopened_cases"]["numerator"])
        self.assertEqual([r["id"] for r in rows],[2])
        for bad in ({"area":"unknown"},{"history":"wrong"},{"status":"active OR 1=1"}):
            with self.assertRaises(DomainError):
                s.filters(bad)

    def test_create_manual_advice_never_assigns(self):
        iid=self.create()
        r=s.incident(self.conn,iid)
        self.assertEqual((r["status"],r["team"],r["version"]),("open",None,1))
        self.assertEqual(r["suggestion"]["team"],"maintenance")
        self.assertEqual(len(s.history(self.conn,iid)),1)

    def test_invalid_manual_does_not_write(self):
        for change in ({"title":" "},{"asset":"=bad"},{"batch":"with spaces"},{"priority":"urgent"},
                       {"area":"wrong"},{"note":"x"*2001},{"title":"bad"+chr(0)}):
            with self.subTest(change=change),self.assertRaises(DomainError):
                self.create(**change)
        self.assertEqual(self.count(),10)

    def test_unknown_actor_rejected(self):
        with self.assertRaises(DomainError) as err:
            s.create_manual(self.conn,999,**manual())
        self.assertEqual(err.exception.code,403)
        self.assertEqual(self.count(),10)

    def test_import_idempotence_and_context_conflict(self):
        context=dict(area="inspection",asset="CAM-03",batch="DEMO-2609")
        iid,created=s.import_inspection(self.conn,1,EXAMPLE,**context)
        self.assertEqual((iid,created),(10,False))
        self.assertEqual(len(s.history(self.conn,10)),1)
        with self.assertRaises(DomainError) as err:
            s.import_inspection(self.conn,1,EXAMPLE,**(context|{"batch":"DIFFERENT"}))
        self.assertEqual(err.exception.code,409)
        self.assertEqual(self.count(),10)

    def test_import_new_record_preserves_provenance(self):
        payload=json.loads(EXAMPLE)
        payload["image_sha256"]="a"*64
        iid,created=s.import_inspection(self.conn,1,json.dumps(payload).encode(),
                                       area="inspection",asset="CAM-05",batch="DEMO-10")
        self.assertTrue(created)
        r=s.incident(self.conn,iid)
        self.assertEqual((r["source"],r["priority"],r["status"],r["team"]),("inspection","high","open",None))
        self.assertEqual(r["inspection"]["image_sha256"],"a"*64)
        self.assertEqual(r["inspection"]["flagged_pixels"],166)
        self.assertEqual(len(r["source_digest"]),64)

    def test_simultaneous_imports_are_idempotent(self):
        payload=json.loads(EXAMPLE)
        payload["image_sha256"]="b"*64
        raw=json.dumps(payload).encode()
        def run(_):
            with connection(self.path) as conn:
                return s.import_inspection(conn,1,raw,area="inspection",
                                           asset="CAM-RACE",batch="DEMO-RACE")
        with ThreadPoolExecutor(max_workers=2) as pool:
            result=list(pool.map(run,range(2)))
        self.assertEqual(result[0][0],result[1][0])
        self.assertEqual(sorted(r[1] for r in result),[False,True])
        self.assertEqual(self.count(),11)
        self.assertEqual(len(s.history(self.conn,result[0][0])),1)

    def test_bad_import_no_write(self):
        with self.assertRaises(DomainError):
            s.import_inspection(self.conn,1,b"{}",area="inspection",asset="CAM-05",batch="DEMO-10")
        self.assertEqual(self.count(),10)

    def test_operator_cannot_assign_or_transition(self):
        iid=self.create()
        for call in (lambda:s.assign(self.conn,1,iid,1,"quality","reason"),
                     lambda:s.transition(self.conn,1,iid,1,"investigating","reason")):
            with self.assertRaises(DomainError) as err:
                call()
            self.assertEqual(err.exception.code,403)
        self.assertEqual(s.incident(self.conn,iid)["version"],1)

    def test_requires_team_and_valid_transition(self):
        iid=self.create()
        for status in ("investigating","resolved","closed"):
            with self.assertRaises(DomainError) as err:
                s.transition(self.conn,2,iid,1,status,"reason")
            self.assertEqual(err.exception.code,409)
        self.assertEqual(len(s.history(self.conn,iid)),1)

    def test_full_lifecycle_and_audit(self):
        iid=self.create()
        s.assign(self.conn,2,iid,1,"maintenance","Inspect pump")
        s.transition(self.conn,2,iid,2,"investigating","Review begun")
        s.transition(self.conn,2,iid,3,"resolved","Action verified")
        resolved=s.incident(self.conn,iid)["resolved_at"]
        self.assertIsNotNone(resolved)
        s.transition(self.conn,2,iid,4,"closed","Verified")
        r=s.incident(self.conn,iid)
        self.assertEqual((r["status"],r["version"],r["resolved_at"]),("closed",5,resolved))
        events=s.history(self.conn,iid)
        self.assertEqual([x["incident_version"] for x in events],[5,4,3,2,1])
        self.assertEqual([x["kind"] for x in events],["transition","transition","transition","assigned","created"])
        self.assertEqual(events[0]["actor"],"engineer")

    def test_reopen_resolved_clears_timestamp(self):
        s.transition(self.conn,2,2,4,"investigating","Recheck mapping")
        r=s.incident(self.conn,2)
        self.assertIsNone(r["resolved_at"])
        self.assertEqual(r["status"],"investigating")

    def test_closed_and_resolved_assignment_rejected(self):
        for iid,version in ((2,4),(3,5)):
            with self.subTest(iid=iid),self.assertRaises(DomainError):
                s.assign(self.conn,2,iid,version,"quality","reason")
        with self.assertRaises(DomainError):
            s.transition(self.conn,2,3,5,"investigating","reason")

    def test_same_team_and_empty_reason_rejected(self):
        with self.assertRaises(DomainError):
            s.assign(self.conn,2,1,3,"maintenance","reason")
        with self.assertRaises(DomainError):
            s.assign(self.conn,2,1,3,"quality","  ")
        self.assertEqual(s.incident(self.conn,1)["version"],3)

    def test_concurrent_stale_version_from_separate_connection(self):
        iid=self.create()
        with connection(self.path) as other:
            observed=s.incident(other,iid)["version"]
            s.assign(self.conn,2,iid,1,"maintenance","First write")
            with self.assertRaises(DomainError) as err:
                s.assign(other,2,iid,observed,"data","Stale write")
        self.assertEqual(err.exception.code,409)
        self.assertEqual(s.incident(self.conn,iid)["team"],"maintenance")
        self.assertEqual(len(s.history(self.conn,iid)),2)

    def test_transaction_rolls_back_if_event_insert_fails(self):
        iid=self.create()
        self.conn.execute("CREATE TRIGGER reject_test_event BEFORE INSERT ON events "
                          "WHEN NEW.kind='assigned' BEGIN SELECT RAISE(ABORT,'test failure'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            s.assign(self.conn,2,iid,1,"quality","Must roll back")
        r=s.incident(self.conn,iid)
        self.assertEqual((r["team"],r["version"]),(None,1))
        self.assertEqual(len(s.history(self.conn,iid)),1)

    def test_audit_is_append_only(self):
        for statement in ("UPDATE events SET note='tampered' WHERE id=1","DELETE FROM events WHERE id=1"):
            with self.subTest(statement=statement),self.assertRaises(sqlite3.IntegrityError):
                self.conn.execute(statement)

    def test_foreign_keys_and_status_constraint(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute("UPDATE incidents SET created_by=999 WHERE id=1")
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute("UPDATE incidents SET status='done' WHERE id=1")

    def test_filtered_search_literal_and_pagination(self):
        iid=self.create(title="100% sample")
        rows,n,pages=s.list_incidents(self.conn,s.filters({"q":"%"}))
        self.assertEqual((n,pages,rows[0]["id"]),(1,1,iid))
        rows,n,pages=s.list_incidents(self.conn,s.filters({}),page=2)
        self.assertEqual((n,pages,len(rows)),(11,2,3))
        rows,n,_=s.list_incidents(self.conn,s.filters({"q":"' OR 1=1 --"}))
        self.assertEqual(n,0)

    def test_filtered_export_and_formula_guard(self):
        iid=self.create(title="=2+2")
        rows,n,_=s.list_incidents(self.conn,s.filters({"q":"=2+2"}),export=True)
        self.assertEqual(n,1)
        parsed=list(csv.DictReader(io.StringIO(s.csv_export(rows))))
        self.assertEqual(parsed[0]["title"],"'=2+2")
        self.assertEqual(parsed[0]["id"],str(iid))

    def test_invalid_filters_and_page(self):
        for f in ({"status":"wrong"},{"priority":"bad"},{"team":"oops"},{"q":"x"*101}):
            with self.subTest(f=f),self.assertRaises(DomainError):
                s.filters(f)
        with self.assertRaises(DomainError):
            s.list_incidents(self.conn,s.filters({}),page=3)

    def test_initialize_never_overwrites(self):
        with self.assertRaises(FileExistsError):
            initialize(self.path)
        self.assertEqual(self.count(),10)

    def test_missing_incident(self):
        with self.assertRaises(DomainError) as err:
            s.incident(self.conn,999)
        self.assertEqual(err.exception.code,404)
