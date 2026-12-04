"""Local-only Flask interface with role checks and CSRF-protected mutations."""
from contextlib import contextmanager
import hmac
from pathlib import Path
import secrets
import sqlite3

from flask import (
    Flask, Response, abort, flash, g, jsonify, redirect, render_template,
    request, session, url_for,
)
from werkzeug.exceptions import SecurityError
from werkzeug.security import check_password_hash, generate_password_hash

from .contracts import AREAS, PRIORITIES, STATUSES, TEAMS, MAX_IMPORT, DomainError
from .db import connect, require_schema
from . import service

# Dummy hash prevents skipping expensive verification for unknown usernames.
DUMMY_HASH = generate_password_hash(secrets.token_urlsafe(20))


@contextmanager
def snapshot(conn):
    conn.execute("BEGIN")
    try:
        yield
    finally:
        conn.rollback()


def create_app(database, *, secret_key):
    require_schema(database)
    if not isinstance(secret_key, (str, bytes)) or len(secret_key)<32:
        raise ValueError("A local session secret of at least 32 bytes/characters is required.")
    app=Flask(__name__)
    app.config.update(
        DATABASE=str(Path(database).resolve()), SECRET_KEY=secret_key,
        MAX_CONTENT_LENGTH=192*1024, MAX_FORM_MEMORY_SIZE=192*1024,
        MAX_FORM_PARTS=20, SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Strict",
        TRUSTED_HOSTS=["127.0.0.1","localhost"],
    )

    def db():
        if "db" not in g:
            g.db=connect(app.config["DATABASE"])
        return g.db

    @app.teardown_appcontext
    def close(_):
        conn=g.pop("db",None)
        if conn is not None:
            conn.close()

    def csrf_token():
        if "csrf" not in session:
            session["csrf"]=secrets.token_urlsafe(32)
        return session["csrf"]

    @app.before_request
    def authorize():
        g.user=None
        if request.endpoint is None or request.endpoint=="static":
            return
        if request.method=="POST":
            supplied=request.form.get("csrf","")
            expected=session.get("csrf","")
            if not expected or not supplied or not hmac.compare_digest(
                supplied.encode("utf-8"),expected.encode("utf-8")
            ):
                raise DomainError("Invalid request token. Reload the page.",400)
        uid=session.get("uid")
        if type(uid) is int:
            g.user=db().execute("SELECT id,username,role FROM users WHERE id=?",(uid,)).fetchone()
        if request.endpoint!="login" and g.user is None:
            if request.path.startswith("/api/"):
                return jsonify(error="Authentication required."),401
            return redirect(url_for("login"),code=303)
        if request.endpoint in ("assign_team","change_status") and g.user["role"]!="engineer":
            raise DomainError("Engineer permission required.",403)

    @app.context_processor
    def context():
        return dict(csrf_token=csrf_token, areas=AREAS, priorities=PRIORITIES,
                    teams=TEAMS, statuses=STATUSES)

    @app.after_request
    def headers(response):
        response.headers["Content-Security-Policy"]=(
            "default-src 'self'; style-src 'self'; script-src 'none'; "
            "img-src 'self'; object-src 'none'; base-uri 'none'; "
            "frame-ancestors 'none'; form-action 'self'"
        )
        response.headers["X-Content-Type-Options"]="nosniff"
        response.headers["Referrer-Policy"]="no-referrer"
        response.headers["Cache-Control"]="no-store"
        return response

    @app.errorhandler(DomainError)
    def domain_error(exc):
        if request.path.startswith("/api/"):
            return jsonify(error=str(exc)),exc.code
        return render_template("error.html",message=str(exc),code=exc.code),exc.code

    @app.errorhandler(400)
    @app.errorhandler(404)
    @app.errorhandler(413)
    def http_error(exc):
        # A rejected Host has no URL adapter; do not invoke url_for or templates.
        if isinstance(exc, SecurityError):
            return Response("Invalid request host.\n", status=400, mimetype="text/plain")
        message={400:"Invalid request.",404:"Page not found.",413:"Request exceeds the upload limit."}.get(exc.code,"Request failed.")
        if request.path.startswith("/api/"):
            return jsonify(error=message),exc.code
        return render_template("error.html",message=message,code=exc.code),exc.code

    @app.errorhandler(sqlite3.OperationalError)
    def database_error(exc):
        if getattr(exc,"sqlite_errorcode",None) in (sqlite3.SQLITE_BUSY,sqlite3.SQLITE_LOCKED):
            message="Database is busy. Reload and retry."
            code=503
        else:
            app.logger.error("Database operation failed: %s",type(exc).__name__)
            message="Database operation failed."
            code=500
        if request.path.startswith("/api/"):
            return jsonify(error=message),code
        return render_template("error.html",message=message,code=code),code

    @app.route("/login",methods=["GET","POST"])
    def login():
        if request.method=="POST":
            name=request.form.get("username","")
            password=request.form.get("password","")
            if len(name)>40 or len(password)>256:
                raise DomainError("Invalid username or password.",401)
            row=db().execute("SELECT id,password_hash FROM users WHERE username=?",(name,)).fetchone()
            valid=check_password_hash(row["password_hash"] if row else DUMMY_HASH,password)
            if not row or not valid:
                return render_template("login.html",error="Invalid username or password."),401
            session.clear()
            session["uid"]=row["id"]
            csrf_token()
            return redirect(url_for("overview"),code=303)
        if g.user:
            return redirect(url_for("overview"),code=303)
        return render_template("login.html")

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"),code=303)

    @app.get("/")
    def overview():
        f=service.filters(request.args)
        raw=request.args.get("page","1")
        if not raw.isascii() or not raw.isdigit() or len(raw)>6:
            raise DomainError("Invalid page.")
        page=int(raw)
        with snapshot(db()):
            counts=service.dashboard(db())
            rows,total,pages=service.list_incidents(db(),f,page)
        return render_template("overview.html",stats=counts,rows=rows,filters=f,
                               total=total,page=page,pages=pages)

    @app.route("/incidents/new",methods=["GET","POST"])
    def new_incident():
        if request.method=="POST":
            keys=("title","note","area","asset","batch","priority")
            iid,_=service.create_manual(db(),g.user["id"],
                                        **{k:request.form.get(k) for k in keys})
            flash("Incident recorded. Assignment requires engineer review.")
            return redirect(url_for("detail",iid=iid),code=303)
        return render_template("new.html")

    @app.route("/incidents/import",methods=["GET","POST"])
    def import_report():
        if request.method=="POST":
            upload=request.files.get("inspection")
            if upload is None:
                raise DomainError("Select an inspection JSON file.")
            raw=upload.stream.read(MAX_IMPORT+1)
            iid,created=service.import_inspection(db(),g.user["id"],raw,
                **{k:request.form.get(k) for k in ("area","asset","batch")})
            flash("Inspection imported for human review." if created else
                  "Already imported. Showing the existing incident.")
            return redirect(url_for("detail",iid=iid),code=303)
        return render_template("import.html")

    @app.get("/incidents/<int:iid>")
    def detail(iid):
        with snapshot(db()):
            record=service.incident(db(),iid)
            events=service.history(db(),iid)
        return render_template("detail.html",record=record,events=events,
                               transitions=service.TRANSITIONS[record["status"]])

    def submitted_version():
        value=request.form.get("version","")
        if not value.isascii() or not value.isdigit() or len(value)>10:
            raise DomainError("Invalid record version.")
        return int(value)

    @app.post("/incidents/<int:iid>/assign")
    def assign_team(iid):
        service.assign(db(),g.user["id"],iid,submitted_version(),
                       request.form.get("team"),request.form.get("reason"))
        flash("Responsible team updated and recorded in the audit history.")
        return redirect(url_for("detail",iid=iid),code=303)

    @app.post("/incidents/<int:iid>/transition")
    def change_status(iid):
        service.transition(db(),g.user["id"],iid,submitted_version(),
                           request.form.get("status"),request.form.get("reason"))
        flash("Lifecycle state updated.")
        return redirect(url_for("detail",iid=iid),code=303)

    @app.get("/export.csv")
    def export():
        f=service.filters(request.args)
        with snapshot(db()):
            rows,_,_=service.list_incidents(db(),f,export=True)
        return Response(service.csv_export(rows),mimetype="text/csv",
                        headers={"Content-Disposition":"attachment; filename=quality-incidents.csv"})

    @app.get("/process-insights")
    def process_view():
        with snapshot(db()):
            insights=service.process_insights(db())
        return render_template("process.html",insights=insights)

    @app.get("/api/process-insights")
    def process_api():
        with snapshot(db()):
            insights=service.process_insights(db())
        return jsonify(schema_version=1,**insights)

    @app.get("/api/incidents/<int:iid>")
    def incident_api(iid):
        with snapshot(db()):
            record=service.incident(db(),iid)
            events=service.history(db(),iid)
        return jsonify(schema_version=1,incident=record,events=events)

    return app
