"""Run the actual browser against an isolated local database and capture evidence."""
import json
from pathlib import Path
import sys
import tempfile
import threading

from playwright.sync_api import sync_playwright, expect
from werkzeug.serving import make_server

from quality_hub.demo import seed
from quality_hub.web import create_app

ROOT=Path(__file__).resolve().parents[1]
PASSWORDS={"operator":"browser-test-only-operator","engineer":"browser-test-only-engineer"}


def login(page,url,role):
    page.goto(url+"/login")
    page.get_by_label("Username").fill(role)
    page.get_by_label("Password").fill(PASSWORDS[role])
    page.get_by_role("button",name="Sign in",exact=True).click()
    expect(page.get_by_role("heading",name="Operations overview")).to_be_visible()


def logout(page):
    page.get_by_role("button",name="Sign out").click()
    expect(page.get_by_role("heading",name="Sign in",exact=True)).to_be_visible()


def dimensions(page):
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), "Page overflows horizontally"


def run(output):
    output.mkdir(parents=True,exist_ok=False)
    checks=[]
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/"browser.sqlite3"
        seed(path,PASSWORDS)
        app=create_app(path,secret_key="browser-test-only-secret-key-123456789")
        server=make_server("127.0.0.1",0,app,threaded=True)
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        url=f"http://127.0.0.1:{server.server_port}"
        try:
            with sync_playwright() as pw:
                browser=pw.chromium.launch(headless=True)
                context=browser.new_context(viewport={"width":1440,"height":1080},device_scale_factor=1,accept_downloads=True)
                page=context.new_page()
                page.set_default_timeout(10000)
                errors=[]
                page.on("pageerror",lambda e: errors.append(str(e)))
                login(page,url,"engineer")
                dimensions(page)
                expect(page.get_by_role("region",name="Scrollable incident list")).to_be_visible()
                expect(page.get_by_text("10 matching records",exact=False)).to_be_visible()
                page.screenshot(path=str(output/"dashboard.jpg"),type="jpeg",quality=76,full_page=True)
                checks.append("desktop dashboard and seeded records")

                # Exercise a genuine public-lab import through the operator role.
                logout(page)
                login(page,url,"operator")
                page.goto(url+"/incidents/import")
                page.locator('input[name="inspection"]').set_input_files(str(ROOT/"examples/inspection.json"))
                page.get_by_label("Asset identifier").fill("CAM-03")
                page.get_by_label("Batch identifier").fill("DEMO-2609")
                page.get_by_role("button",name="Import for review").click()
                expect(page.get_by_text("Already imported. Showing the existing incident.")).to_be_visible()
                expect(page.get_by_role("heading",name="Inspection evidence")).to_be_visible()
                expect(page.get_by_role("button",name="Assign team")).to_have_count(0)
                assert page.request.get(url+"/api/incidents/10").json()["incident"]["inspection"]["flagged_pixels"]==166
                checks.append("operator file import idempotence and read-only lifecycle")

                page.goto(url+"/incidents/new")
                page.get_by_label("Title").fill("Browser fixture: pump vibration")
                page.get_by_label("Description").fill("Motor bearing vibration and pump noise; inspect equipment.")
                page.get_by_label("Area").select_option("utilities")
                page.get_by_label("Asset identifier").fill("PUMP-07")
                page.get_by_label("Batch identifier").fill("DEMO-BROWSER")
                page.get_by_label("Priority").select_option("high")
                page.get_by_role("button",name="Create incident").click()
                expect(page.get_by_role("heading",name="Browser fixture: pump vibration")).to_be_visible()
                expect(page.get_by_text("Suggested responsibility")).to_be_visible()
                record_path=page.url.removeprefix(url)
                iid=int(record_path.rsplit("/",1)[1])
                assert page.request.get(url+f"/api/incidents/{iid}").json()["incident"]["team"] is None
                checks.append("manual create and advisory routing without automatic assignment")

                logout(page)
                login(page,url,"engineer")
                page.goto(url+record_path)
                page.get_by_label("Team",exact=True).select_option("maintenance")
                page.get_by_label("Assignment reason").fill("Human reviewed pump evidence.")
                page.get_by_role("button",name="Assign team").click()
                for state,reason in (("investigating","Investigation started."),("resolved","Corrective action verified."),("closed","Final review complete.")):
                    page.get_by_label("Next status").select_option(state)
                    page.get_by_label("Action reason").fill(reason)
                    page.get_by_role("button",name="Update status").click()
                report=page.request.get(url+f"/api/incidents/{iid}").json()
                assert report["incident"]["status"]=="closed" and report["incident"]["version"]==5
                assert len(report["events"])==5
                expect(page.get_by_text("Closed record. Further updates are disabled.")).to_be_visible()
                checks.append("engineer assignment, full lifecycle and five-event audit trail")

                page.goto(url+"/")
                page.get_by_label("Search").fill("Browser fixture")
                page.get_by_role("button",name="Apply").click()
                expect(page.get_by_text("1 matching record",exact=False)).to_be_visible()
                with page.expect_download() as download:
                    page.get_by_role("link",name="Download CSV").click()
                csv=Path(download.value.path()).read_text()
                assert "Browser fixture: pump vibration" in csv and "Inspection station calibration" not in csv
                checks.append("filtered register and actual CSV download")

                page.goto(url+"/incidents/10")
                page.get_by_label("Team",exact=True).select_option("quality")
                page.get_by_label("Assignment reason").fill("Review generated surface anomaly evidence.")
                page.get_by_role("button",name="Assign team").click()
                page.get_by_label("Next status").select_option("investigating")
                page.get_by_label("Action reason").fill("Inspect the flagged region before disposition.")
                page.get_by_role("button",name="Update status").click()
                dimensions(page)
                expect(page.get_by_role("heading",name="Audit history")).to_be_visible()
                page.evaluate("window.scrollTo(0,0)")
                page.screenshot(path=str(output/"incident.jpg"),type="jpeg",quality=76,full_page=True)
                checks.append("imported inspection traceability and investigation")

                page.set_viewport_size({"width":390,"height":1100})
                page.goto(url+"/")
                dimensions(page)
                expect(page.get_by_role("heading",name="Operations overview")).to_be_visible()
                page.screenshot(path=str(output/"mobile.jpg"),type="jpeg",quality=76)
                page.goto(url+"/incidents/10")
                dimensions(page)
                expect(page.get_by_role("heading",name="Inspection evidence")).to_be_visible()
                checks.append("390px mobile dashboard and detail without page overflow")
                page.goto(url+"/process-insights")
                dimensions(page)
                expect(page.get_by_role("heading",name="Active backlog by area")).to_be_visible()
                data=page.request.get(url+"/api/process-insights").json()
                assert data["active"]==7 and data["reopened_cases"]["denominator"]==4,data
                page.set_viewport_size({"width":1440,"height":1080})
                dimensions(page)
                page.screenshot(path=str(output/"process-insights.jpg"),type="jpeg",quality=76,full_page=True)
                checks.append("authenticated process insights, historical cohort and responsive backlog")
                page.get_by_role("link",name="Review unassigned queue").click()
                expect(page.get_by_text("1 matching record",exact=False)).to_be_visible()
                expect(page.get_by_label("Status",exact=True)).to_have_value("active")
                expect(page.get_by_label("Team",exact=True)).to_have_value("unassigned")
                with page.expect_download() as download:
                    page.get_by_role("link",name="Download CSV").click()
                assert len(Path(download.value.path()).read_text().splitlines())==2
                page.goto(url+"/process-insights")
                page.get_by_role("link",name="Inspection",exact=True).click()
                expect(page.get_by_label("Area",exact=True)).to_have_value("inspection")
                expect(page.get_by_text("3 matching records",exact=False)).to_be_visible()
                page.goto(url+"/process-insights")
                page.get_by_role("link",name="Review reopened cases").click()
                expect(page.get_by_text("0 matching records",exact=False)).to_be_visible()
                page.set_viewport_size({"width":390,"height":1100})
                page.goto(url+"/process-insights")
                dimensions(page)
                expect(page.get_by_role("link",name="Review unassigned queue")).to_be_visible()
                page.screenshot(path=str(output/"process-mobile.jpg"),type="jpeg",quality=76,full_page=True)
                checks.append("process metrics drill down to matching register, CSV and mobile view")
                assert not errors,errors
                context.close()
                browser.close()
        finally:
            server.shutdown()
            thread.join(timeout=5)
            server.server_close()
    result={"checks":checks,"passed":len(checks),"scope":"Real Chromium; isolated fictional database; desktop and mobile viewport."}
    (output/"browser-results.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    print("BROWSER_CHECKS "+json.dumps(result,separators=(",",":")))


if __name__=="__main__":
    run(Path(sys.argv[1]))
