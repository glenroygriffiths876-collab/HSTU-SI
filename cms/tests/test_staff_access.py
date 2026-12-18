import concurrent.futures
import json
import os
import secrets
import tempfile
import unittest
from unittest.mock import patch

from cms.staff_access import FORMAT, MAX_PROFILE_BYTES, activate_staff
from cms.store import db, initialize, password_hash, uid


class StaffActivationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.verifier = password_hash(secrets.token_urlsafe(24))

    def setUp(self):
        state = self.enterContext(tempfile.TemporaryDirectory())
        intended_origin = "https://hstu.example.test"
        self.enterContext(patch.dict(os.environ, {"HSTU_STATE": state, "HSTU_ORIGIN": intended_origin}))
        initialize()
        self.profile = dict(format=FORMAT, origin=intended_origin, id=uid(), username="test.manager", name="Test editor",
                            role="manager", temporary_password_verifier=self.verifier)

    def activate(self, **changes):
        return activate_staff(json.dumps({**self.profile, **changes}).encode())

    def test_first_login_and_concurrent_retries(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = [pool.submit(self.activate) for _ in range(2)]
        self.assertEqual(sorted(result.result() for result in outcomes), [False, True])
        with db() as conn:
            row = conn.execute("SELECT role, active, must_change, password FROM users").fetchone()
            self.assertEqual(tuple(row), ("manager", 1, 1, self.verifier))
            self.assertEqual(conn.execute("SELECT count(*) FROM audit").fetchone()[0], 1)

    def test_reimport_preserves_account_owner_and_staff_decisions(self):
        self.activate()
        changed = password_hash(secrets.token_urlsafe(24))
        with db(True) as conn:
            conn.execute("UPDATE users SET active=0, must_change=0, role='reviewer', password=?", (changed,))
        self.assertFalse(self.activate())
        with db() as conn:
            row = conn.execute("SELECT role, active, must_change, password FROM users").fetchone()
            self.assertEqual(tuple(row), ("reviewer", 0, 0, changed))
        for conflict in ({"id": uid()}, {"username": "another.user"}):
            with self.subTest(conflict=conflict), self.assertRaises(ValueError):
                self.activate(**conflict)

    def test_invalid_input_creates_no_account(self):
        for changes in ({"role": "admin"}, {"temporary_password_verifier": "invalid"},
                        {"id": "invalid"}, {"username": ""}, {"format": "unknown"}, {"origin": "https://other.test"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.activate(**changes)
        for raw in (b"not JSON", b" " * (MAX_PROFILE_BYTES + 1)):
            with self.assertRaises(ValueError):
                activate_staff(raw)
        with db() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM users").fetchone()[0], 0)
