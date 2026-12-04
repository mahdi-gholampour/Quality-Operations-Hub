from pathlib import Path
import sqlite3
import tempfile
import unittest

from quality_hub.db import connection, connect
from quality_hub.demo import seed

ROOT=Path(__file__).resolve().parents[1]
EXAMPLE=(ROOT/"examples/inspection.json").read_bytes()
# Test fixtures, never used for generated user accounts.
PASSWORDS={"operator":"test-only-operator-2604","engineer":"test-only-engineer-2604"}


class DatabaseCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base=tempfile.TemporaryDirectory()
        cls.base_db=Path(cls.base.name)/"base.sqlite3"
        seed(cls.base_db,PASSWORDS)

    @classmethod
    def tearDownClass(cls):
        cls.base.cleanup()

    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"case.sqlite3"
        with connection(self.base_db) as source:
            dest=sqlite3.connect(self.path)
            try:
                source.backup(dest)
            finally:
                dest.close()
        self.conn=connect(self.path)

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()
