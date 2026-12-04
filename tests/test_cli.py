import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from werkzeug.security import check_password_hash
from quality_hub.db import connection

ROOT=Path(__file__).resolve().parents[1]


def cli(*args):
    return subprocess.run([sys.executable,"-m","quality_hub",*map(str,args)],
                          cwd=ROOT,capture_output=True,text=True,timeout=30)


class CliTests(unittest.TestCase):
    def test_init_creates_random_local_credentials_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"demo.sqlite3"
            r=cli("init","--db",p)
            self.assertEqual(r.returncode,0,r.stderr)
            credentials=dict(line.split(": ",1) for line in r.stdout.splitlines()
                             if line.startswith(("operator: ","engineer: ")))
            self.assertEqual(set(credentials),{"operator","engineer"})
            self.assertNotEqual(credentials["operator"],credentials["engineer"])
            with connection(p) as conn:
                rows=list(conn.execute("SELECT username,password_hash FROM users"))
                self.assertTrue(all(check_password_hash(x["password_hash"],credentials[x["username"]]) for x in rows))
            r=cli("init","--db",p)
            self.assertEqual(r.returncode,2)
            with connection(p) as conn:
                self.assertEqual(conn.execute("SELECT count(*) FROM incidents").fetchone()[0],10)

    def test_evaluation_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"result.json"
            r=cli("evaluate-routing","--output",path)
            self.assertEqual(r.returncode,0,r.stderr)
            self.assertEqual(json.loads(path.read_text())["evaluation_examples"],32)
            self.assertEqual(cli("evaluate-routing","--output",path).returncode,2)

    def test_serve_rejects_missing_database(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"absent.sqlite3"
            r=cli("serve","--db",path)
            self.assertEqual(r.returncode,2)
            self.assertFalse(path.exists())
            self.assertIn("database unavailable",r.stderr)
            self.assertNotIn("Traceback",r.stderr)
