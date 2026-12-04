"""Run the actual browser against an isolated local database and capture evidence."""
from contextlib import contextmanager
import csv
import json
import os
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
    # A form redirect can reach the new page before its stylesheet loads.
    page.wait_for_load_state("load")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), "Page overflows horizontally"


@contextmanager
def seeded_server():
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/"browser.sqlite3"
        seed(path,PASSWORDS)
        app=create_app(path,secret_key="browser-test-only-secret-key-123456789")
        server=make_server("127.0.0.1",0,app,threaded=True)
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        url=f"http://127.0.0.1:{server.server_port}"
        try:
            yield url
        finally:
            server.shutdown()
            thread.join(timeout=5)
            server.server_close()


def assert_duplicate_import(page, url, expected):
    page.goto(url + "/incidents/import")
    page.locator('input[name="inspection"]').set_input_files(ROOT / "examples/inspection.json")
    page.get_by_label("Area").select_option("inspection")
    page.get_by_label("Asset identifier").fill("CAM-03")
    page.get_by_label("Batch identifier").fill("DEMO-2609")
    page.get_by_role("button", name="Import for review").click()
    expect(page).to_have_url(url + "/incidents/10")
    expect(page.get_by_text("Already imported. Showing the existing incident.")).to_be_visible()
    expect(page.locator(".detail-shortcuts")).to_have_count(0)
    assert page.request.get(url + "/api/incidents/10").json() == expected


def jump_to_form(page, label, fragment, first_field):
    shortcut = page.get_by_role("link", name=label, exact=True)
    expect(shortcut).to_be_in_viewport(ratio=1)
    expect(shortcut).to_have_attribute("href", fragment)
    assert page.evaluate("window.scrollY") == 0
    for _ in range(12):
        page.keyboard.press("Tab")
        if shortcut.evaluate("link => link === document.activeElement"):
            break
    expect(shortcut).to_be_focused()
    assert shortcut.evaluate("""link => {
        const style = getComputedStyle(link);
        return link.matches(':focus-visible') && style.outlineStyle === 'solid'
            && parseFloat(style.outlineWidth) > 0;
    }""")
    page.keyboard.press("Enter")
    expect(page).to_have_url(page.url.split("#")[0] + fragment)
    target = page.locator(fragment)
    expect(target).to_be_focused()
    expect(target).to_be_in_viewport(ratio=1)
    target_top = target.bounding_box()["y"]
    page.keyboard.press("Tab")
    expect(first_field).to_be_focused()
    return target_top


def assert_unassigned(page, url, numerator, denominator):
    page.goto(url + "/process-insights")
    metric = page.get_by_role("progressbar", name="Unassigned active incidents")
    expect(metric).to_have_attribute("value", str(numerator))
    expect(metric).to_have_attribute("max", str(denominator))
    result = page.request.get(url + "/api/process-insights").json()["unassigned_active"]
    assert (result["numerator"], result["denominator"]) == (numerator, denominator), result
    return result


def mobile_lifecycle(browser, url, output):
    viewport = {"width": 390, "height": 844}
    context = browser.new_context(viewport=viewport, device_scale_factor=1, accept_downloads=True)
    page = context.new_page()
    page.set_default_timeout(10000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    incident_url = url + "/incidents/10"
    api_url = url + "/api/incidents/10"

    login(page, url, "operator")
    original = page.request.get(api_url).json()
    record = original["incident"]
    assert (record["id"], record["area"], record["asset"], record["batch"]) == (
        10, "inspection", "CAM-03", "DEMO-2609"
    )
    assert (record["status"], record["team"], record["version"]) == ("open", None, 1)
    assert len(original["events"]) == 1 and record["source_digest"]
    assert_duplicate_import(page, url, original)
    logout(page)

    login(page, url, "engineer")
    metrics = {"seeded": assert_unassigned(page, url, 2, 7)}
    page.goto(incident_url)
    dimensions(page)
    shortcut = page.get_by_role("link", name="Assign responsible team")
    heading = page.get_by_role("heading", name="Responsible team", exact=True)
    expect(shortcut).to_be_in_viewport(ratio=1)
    expect(page.get_by_role("link", name="Go to lifecycle action")).to_have_count(0)
    expect(page.get_by_role("heading", name="Inspection evidence")).to_be_visible()
    expect(page.get_by_text(record["source_digest"], exact=True)).to_be_visible()
    expect(page.get_by_role("heading", name="Audit history")).to_be_visible()
    team = page.get_by_label("Team", exact=True)
    expect(team).to_have_count(1)
    expect(page.get_by_label("Next status")).to_have_count(0)
    assert page.evaluate("window.scrollY") == 0
    measurements = {"viewport": viewport, "assignment_heading_top_px": heading.bounding_box()["y"],
                    "assignment_shortcut_top_px": shortcut.bounding_box()["y"]}
    page.screenshot(path=output / "mobile-after.png")

    page.set_viewport_size({"width": 1280, "height": 850})
    dimensions(page)
    expect(page.locator(".detail-shortcuts")).to_be_hidden()
    assert page.locator(".detail-left").bounding_box()["x"] < page.locator(".detail-right").bounding_box()["x"]
    page.screenshot(path=output / "desktop-after.png")
    page.set_viewport_size(viewport)
    page.reload()

    measurements["assignment_heading_after_jump_px"] = jump_to_form(
        page, "Assign responsible team", "#responsible-team", team
    )
    assignment_reason = "Quality will review the inspection evidence."
    team.select_option("quality")
    page.get_by_label("Assignment reason").fill(assignment_reason)
    page.get_by_role("button", name="Assign team").click()
    assigned = page.request.get(api_url).json()
    assert (assigned["incident"]["team"], assigned["incident"]["version"]) == ("quality", 2)
    metrics["assigned"] = assert_unassigned(page, url, 1, 7)

    logout(page)
    login(page, url, "operator")
    assert_duplicate_import(page, url, assigned)
    logout(page)
    login(page, url, "engineer")
    page.goto(incident_url)

    steps = (
        ("open", "investigating", "Review the flagged region with the operator."),
        ("investigating", "resolved", "Confirm the disposition against the inspection record."),
        ("resolved", "closed", "Complete the final evidence and audit review."),
    )
    status = page.get_by_label("Next status")
    for _, state, reason in steps:
        dimensions(page)
        expect(page.get_by_role("link", name="Assign responsible team")).to_have_count(0)
        expect(status).to_have_count(1)
        jump_to_form(page, "Go to lifecycle action", "#lifecycle-action", status)
        status.select_option(state)
        page.get_by_label("Action reason").fill(reason)
        page.get_by_role("button", name="Update status").click()

    expect(page.get_by_text("Closed record. Further updates are disabled.")).to_be_visible()
    expect(page.locator(".detail-shortcuts")).to_have_count(0)
    expect(team).to_have_count(0)
    expect(status).to_have_count(0)
    final = page.request.get(api_url).json()
    closed = final["incident"]
    assert (closed["status"], closed["team"], closed["version"]) == ("closed", "quality", 5)
    assert (closed["source_digest"], closed["inspection"]) == (record["source_digest"], record["inspection"])
    assert final["events"][-1] == original["events"][0]
    event_fields = ("incident_version", "actor", "kind", "old_value", "new_value", "note")
    audit = [tuple(event[field] for field in event_fields) for event in reversed(final["events"])]
    assert audit == [
        (1, "operator", "created", None, "open", "Inspection imported."),
        (2, "engineer", "assigned", None, "quality", assignment_reason),
        *((version, "engineer", "transition", old, new, reason)
          for version, (old, new, reason) in enumerate(steps, start=3)),
    ], audit

    metrics["closed"] = assert_unassigned(page, url, 1, 6)
    page.get_by_role("link", name="Review unassigned queue").click()
    expect(page.get_by_label("Status", exact=True)).to_have_value("active")
    expect(page.get_by_label("Team", exact=True)).to_have_value("unassigned")
    expect(page.get_by_text("1 matching record", exact=False)).to_be_visible()
    queue = page.get_by_role("region", name="Scrollable incident list")
    links = queue.locator("tbody .incident-link")
    with page.expect_download() as download:
        page.get_by_role("link", name="Download CSV").click()
    with Path(download.value.path()).open(encoding="utf-8", newline="") as exported:
        rows = list(csv.DictReader(exported))
    assert [(link.get_attribute("href"), link.inner_text()) for link in links.all()] == [
        (f"/incidents/{row['id']}", row["title"]) for row in rows
    ] == [("/incidents/9", "Review checklist update")]
    assert (rows[0]["status"], rows[0]["team"]) == ("open", "")
    assert not errors, errors
    context.close()
    return {"measurements": measurements, "unassigned_active": metrics, "final_version": closed["version"],
            "source_digest": closed["source_digest"], "events": [dict(zip(event_fields, row)) for row in audit],
            "queue_ids": [int(row["id"]) for row in rows]}


def run(output):
    output.mkdir(parents=True,exist_ok=False)
    checks=[]
    with sync_playwright() as pw:
        with pw.chromium.launch(
            headless=True, executable_path=os.environ.get("QUALITY_HUB_CHROMIUM_EXECUTABLE")
        ) as browser:
            with seeded_server() as url:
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
            with seeded_server() as url:
                mobile_results = mobile_lifecycle(browser, url, output)
            checks.append("390px keyboard shortcuts, inspection lifecycle, audit and queue")
    result={"checks":checks,"passed":len(checks),"scope":"Real Chromium; isolated fictional databases; desktop and mobile viewports.",
            "mobile_lifecycle":mobile_results}
    (output/"browser-results.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    print("BROWSER_CHECKS "+json.dumps(result,separators=(",",":")))


if __name__=="__main__":
    run(Path(sys.argv[1]))
