import io
import json
import re

from common import DatabaseCase, PASSWORDS, EXAMPLE
from quality_hub.web import create_app
from quality_hub.service import incident


class WebTests(DatabaseCase):
    def setUp(self):
        super().setUp()
        self.app=create_app(self.path,secret_key="test-secret-not-for-production-123456789")
        self.app.testing=True
        self.client=self.app.test_client()

    def csrf(self,path="/"):
        response=self.client.get(path)
        match=re.search(r'name="csrf" value="([^"]+)"',response.get_data(as_text=True))
        self.assertIsNotNone(match)
        return match.group(1)

    def login(self,role="operator"):
        response=self.client.post("/login",data={"csrf":self.csrf("/login"),
                                                 "username":role,"password":PASSWORDS[role]})
        self.assertEqual(response.status_code,303)
        return response

    def post(self,path,**data):
        return self.client.post(path,data={"csrf":self.csrf(),**data})

    def test_anonymous_redirect_and_api_401(self):
        self.assertEqual(self.client.get("/").status_code,303)
        self.assertEqual(self.client.get("/api/incidents/10").status_code,401)

    def test_login_invalid_credentials(self):
        r=self.client.post("/login",data={"csrf":self.csrf("/login"),
                                         "username":"operator","password":"wrong"})
        self.assertEqual(r.status_code,401)
        self.assertIn(b"Invalid username or password",r.data)

    def test_csrf_required_for_login_and_mutations(self):
        self.assertEqual(self.client.post("/login",data={"username":"operator","password":PASSWORDS["operator"]}).status_code,400)
        self.login()
        self.assertEqual(self.client.post("/incidents/new",data={}).status_code,400)

    def test_login_rotates_csrf(self):
        old=self.csrf("/login")
        r=self.client.post("/login",data={"csrf":old,"username":"operator","password":PASSWORDS["operator"]})
        self.assertEqual(r.status_code,303)
        self.assertNotEqual(old,self.csrf())

    def test_headers_and_cookie(self):
        r=self.login()
        cookie=r.headers["Set-Cookie"]
        self.assertIn("HttpOnly",cookie)
        self.assertIn("SameSite=Strict",cookie)
        r=self.client.get("/")
        self.assertIn("frame-ancestors 'none'",r.headers["Content-Security-Policy"])
        self.assertEqual(r.headers["Cache-Control"],"no-store")
        self.assertEqual(r.headers["X-Content-Type-Options"],"nosniff")

    def test_host_header_guard(self):
        response=self.client.get("/login",headers={"Host":"external.invalid"})
        self.assertEqual(response.status_code,400)
        self.assertEqual(response.get_data(as_text=True),"Invalid request host.\n")
        self.assertNotIn("Set-Cookie",response.headers)

    def test_dashboard_and_detail_render(self):
        self.login("engineer")
        r=self.client.get("/")
        self.assertEqual(r.status_code,200)
        self.assertIn(b"Operations overview",r.data)
        self.assertIn(b"Incident register",r.data)
        r=self.client.get("/incidents/10")
        self.assertEqual(r.status_code,200)
        self.assertIn(b"Inspection evidence",r.data)
        self.assertIn(b"Assign team",r.data)

    def test_operator_cannot_submit_engineer_action(self):
        self.login()
        r=self.post("/incidents/10/assign",version="1",team="quality",reason="unauthorized")
        self.assertEqual(r.status_code,403)
        self.assertIsNone(incident(self.conn,10)["team"])
        self.assertNotIn(b"Assign team",self.client.get("/incidents/10").data)

    def test_manual_html_escape(self):
        self.login()
        r=self.post("/incidents/new",title="<script>alert(1)</script>",note="Example",
                    area="inspection",asset="CAM-04",batch="DEMO-1",priority="normal")
        self.assertEqual(r.status_code,303)
        page=self.client.get(r.headers["Location"])
        self.assertIn(b"&lt;script&gt;alert(1)&lt;/script&gt;",page.data)
        self.assertNotIn(b"<script>alert(1)</script>",page.data)

    def test_import_duplicate_and_conflict(self):
        self.login()
        def upload(batch):
            return self.client.post("/incidents/import",data={"csrf":self.csrf(),"area":"inspection",
                "asset":"CAM-03","batch":batch,"inspection":(io.BytesIO(EXAMPLE),"inspection.json")})
        r=upload("DEMO-2609")
        self.assertEqual((r.status_code,r.headers["Location"]),(303,"/incidents/10"))
        self.assertEqual(upload("DIFFERENT").status_code,409)

    def test_import_rejects_bad_json(self):
        self.login()
        r=self.client.post("/incidents/import",data={"csrf":self.csrf(),"area":"inspection",
             "asset":"CAM-03","batch":"DEMO-2609","inspection":(io.BytesIO(b"bad"),"bad.json")})
        self.assertEqual(r.status_code,400)

    def test_request_size_limit(self):
        self.login()
        r=self.client.post("/incidents/import",data={"csrf":self.csrf(),"inspection":(io.BytesIO(b"x"*200000),"big.json")})
        self.assertEqual(r.status_code,413)

    def test_engineer_update_and_stale_request(self):
        self.login("engineer")
        r=self.post("/incidents/10/assign",version="1",team="quality",reason="Review")
        self.assertEqual(r.status_code,303)
        r=self.post("/incidents/10/transition",version="1",status="investigating",reason="Stale")
        self.assertEqual(r.status_code,409)
        r=self.post("/incidents/10/transition",version="2",status="investigating",reason="Start")
        self.assertEqual(r.status_code,303)
        self.assertEqual(incident(self.conn,10)["status"],"investigating")

    def test_json_and_csv_are_authenticated(self):
        self.login()
        r=self.client.get("/api/incidents/10")
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json["incident"]["inspection"]["flagged_pixels"],166)
        self.assertNotIn("password_hash",json.dumps(r.json))
        r=self.client.get("/export.csv?status=closed")
        self.assertEqual(r.status_code,200)
        self.assertEqual(len(r.data.decode().splitlines()),3)
        self.assertIn("attachment",r.headers["Content-Disposition"])

    def test_process_insights_authentication_and_rendering(self):
        self.assertEqual(self.client.get("/process-insights").status_code,303)
        self.assertEqual(self.client.get("/api/process-insights").status_code,401)
        self.login()
        response=self.client.get("/process-insights")
        self.assertEqual(response.status_code,200)
        self.assertIn(b"Active backlog by area",response.data)
        self.assertIn(b"2 / 7",response.data)
        result=self.client.get("/api/process-insights")
        self.assertEqual(result.status_code,200)
        self.assertEqual(result.json["schema_version"],1)
        self.assertEqual(result.json["reopened_cases"]["denominator"],3)
        self.assertNotIn("password_hash",json.dumps(result.json))

    def test_insight_drilldown_and_csv_agree(self):
        self.login()
        response=self.client.get("/?status=active&team=unassigned&area=inspection")
        self.assertEqual(response.status_code,200)
        self.assertIn(b"2 matching records",response.data)
        self.assertIn(b"Review checklist update",response.data)
        self.assertNotIn(b"Coating record mismatch",response.data)
        export=self.client.get("/export.csv?status=active&team=unassigned&area=inspection")
        self.assertEqual(export.status_code,200)
        self.assertEqual(len(export.data.decode().splitlines()),3)
        self.assertEqual(self.client.get("/?history=bogus").status_code,400)
        self.assertEqual(self.client.get("/export.csv?area=bogus").status_code,400)

    def test_invalid_query_and_missing_record(self):
        self.login()
        self.assertEqual(self.client.get("/?page=-1").status_code,400)
        self.assertEqual(self.client.get("/?status=bad").status_code,400)
        self.assertEqual(self.client.get("/incidents/999").status_code,404)
        self.assertEqual(self.client.get("/api/incidents/999").status_code,404)

    def test_logout_clears_access(self):
        self.login()
        self.assertEqual(self.post("/logout").status_code,303)
        self.assertEqual(self.client.get("/api/incidents/10").status_code,401)
