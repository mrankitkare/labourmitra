import os
import secrets
import unittest
from unittest.mock import patch

os.environ.setdefault("SECRET_KEY", secrets.token_urlsafe(32))
os.environ.setdefault("APP_ENV", "test")
for _name in ("DB_HOST", "DB_USER", "DB_PASSWORD", "DB_NAME"):
    os.environ[_name] = ""

import app as labour_app


class EmergencyCursor:
    auth_role = "customer"

    def __init__(self, *, prior=None, active=None, booking=True, status="Active"):
        self.prior = prior
        self.active = active
        self.booking = booking
        self.status = status
        self.lastrowid = 45
        self.queries = []
        self.inserted = []

    def execute(self, query, params=None):
        self.queries.append((query, params))
        if query.startswith("INSERT INTO emergency_alerts") or query.startswith(
            "INSERT INTO emergency_alert_status_history"
        ):
            self.inserted.append(query)

    def fetchone(self):
        query = self.queries[-1][0]
        if "SELECT role, is_blocked, password FROM users" in query:
            return {"role": self.auth_role, "is_blocked": 0, "password": "test-hash"}
        if "FROM users WHERE id=%s AND role=%s" in query:
            return {"id": 7}
        if "request_token=%s" in query:
            return self.prior
        if "status IN ('Active','Acknowledged')" in query:
            return self.active
        if "FROM bookings" in query:
            return {"id": 12} if self.booking else None
        if "SELECT status FROM emergency_alerts" in query:
            return {"status": self.status}
        return None

    def fetchall(self):
        return []

    def close(self):
        pass


class EmergencyDatabase:
    def __init__(self, cursor):
        self._cursor = cursor
        self.commits = 0
        self.rollbacks = 0

    def cursor(self):
        return self._cursor

    def begin(self):
        pass

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


class SosEmergencyTests(unittest.TestCase):
    def setUp(self):
        labour_app.app.config.update(TESTING=True)
        self.client = labour_app.app.test_client()

    def set_session(self, *, role="customer", user_id=7):
        EmergencyCursor.auth_role = role
        with self.client.session_transaction() as current:
            current["role"] = role
            current["user_id"] = user_id
            current["_admin_csrf_token"] = "test-csrf"
            current["credential_fingerprint"] = labour_app._credential_fingerprint("test-hash")

    def post_sos(self, payload, *, role="customer", headers=None):
        EmergencyCursor.auth_role = role
        self.set_session(role=role)
        request_headers = {"X-CSRF-Token": "test-csrf"}
        request_headers.update(headers or {})
        return self.client.post(
            "/api/emergency-alerts", json=payload, headers=request_headers
        )

    def test_customer_can_create_alert_without_location_and_history(self):
        cursor = EmergencyCursor()
        database = EmergencyDatabase(cursor)
        payload = {"request_token": "c0a80112-0000-4000-8000-000000000001"}
        with patch.object(labour_app, "get_db", return_value=database):
            response = self.post_sos(payload)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["status"], "Active")
        self.assertEqual(len(cursor.inserted), 2)
        self.assertEqual(database.commits, 1)
        self.assertIn("location_captured_at", cursor.inserted[0])

    def test_active_alert_rejects_duplicate_submission(self):
        cursor = EmergencyCursor(active={"id": 44, "status": "Active"})
        database = EmergencyDatabase(cursor)
        with patch.object(labour_app, "get_db", return_value=database):
            response = self.post_sos(
                {"request_token": "c0a80112-0000-4000-8000-000000000002"}
            )
        self.assertEqual(response.status_code, 409)
        self.assertFalse(cursor.inserted)

    def test_sos_creation_requires_csrf_token(self):
        cursor = EmergencyCursor()
        database = EmergencyDatabase(cursor)
        self.set_session()
        with patch.object(labour_app, "get_db", return_value=database):
            response = self.client.post(
                "/api/emergency-alerts",
                json={"request_token": "c0a80112-0000-4000-8000-000000000005"},
            )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(any("emergency_alerts" in query for query, _ in cursor.queries))

    def test_request_token_is_idempotent(self):
        cursor = EmergencyCursor(prior={"id": 21, "status": "Resolved"})
        database = EmergencyDatabase(cursor)
        with patch.object(labour_app, "get_db", return_value=database):
            response = self.post_sos(
                {"request_token": "c0a80112-0000-4000-8000-000000000003"}
            )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["duplicate"])
        self.assertFalse(cursor.inserted)

    def test_invalid_booking_or_location_is_rejected(self):
        cursor = EmergencyCursor(booking=False)
        database = EmergencyDatabase(cursor)
        payload = {
            "request_token": "c0a80112-0000-4000-8000-000000000004",
            "booking_id": 12,
            "latitude": 91,
            "longitude": 10,
        }
        with patch.object(labour_app, "get_db", return_value=database):
            response = self.post_sos(payload)
        self.assertEqual(response.status_code, 400)
        self.assertFalse(any("emergency_alerts" in query for query, _ in cursor.queries))

    def test_admin_only_status_transition_is_csrf_protected_and_recorded(self):
        cursor = EmergencyCursor(status="Active")
        database = EmergencyDatabase(cursor)
        self.set_session(role="admin")
        with patch.object(labour_app, "get_db", return_value=database):
            response = self.client.post(
                "/api/admin/emergency-alerts/45/status",
                json={"status": "Acknowledged"},
                headers={"X-CSRF-Token": "test-csrf"},
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["status"], "Acknowledged")
        self.assertTrue(any("UPDATE emergency_alerts" in q for q, _ in cursor.queries))
        self.assertTrue(any("INSERT INTO emergency_alert_status_history" in q for q, _ in cursor.queries))

    def test_resolved_alert_cannot_be_downgraded(self):
        cursor = EmergencyCursor(status="Resolved")
        database = EmergencyDatabase(cursor)
        self.set_session(role="admin")
        with patch.object(labour_app, "get_db", return_value=database):
            response = self.client.post(
                "/api/admin/emergency-alerts/45/status",
                json={"status": "Active"},
                headers={"X-CSRF-Token": "test-csrf"},
            )
        self.assertEqual(response.status_code, 409)
        self.assertFalse(any("UPDATE emergency_alerts" in q for q, _ in cursor.queries))

    def test_admin_api_denies_non_admin(self):
        self.set_session(role="labour")
        database = EmergencyDatabase(EmergencyCursor())
        with patch.object(labour_app, "get_db", return_value=database):
            response = self.client.get("/api/admin/emergency-alerts")
        self.assertEqual(response.status_code, 403)


if __name__ == "__main__":
    unittest.main()
