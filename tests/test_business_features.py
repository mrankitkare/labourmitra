import os
import secrets
import unittest
from pathlib import Path
from decimal import Decimal
from io import BytesIO
from unittest.mock import patch

os.environ.setdefault("SECRET_KEY", secrets.token_urlsafe(32))
os.environ.setdefault("APP_ENV", "test")
for _name in ("DB_HOST", "DB_USER", "DB_PASSWORD", "DB_NAME"):
    os.environ[_name] = ""

import app as labour_app
from translations import translate, translate_booking_status
from werkzeug.datastructures import FileStorage
from werkzeug.exceptions import NotFound


class BusinessCursor:
    def __init__(
        self,
        *,
        booking=None,
        transactions=None,
        status="Open",
        booking_authorized=True,
        auth_role="customer",
        user=None,
        request_count=2,
        booking_elapsed_seconds=15,
        fee_transactions=None,
        payment_orders=None,
        wallet_debits=None,
        bookings_list=None,
    ):
        self.booking = booking
        self.transactions = transactions or []
        self.status = status
        self.booking_authorized = booking_authorized
        self.auth_role = auth_role
        self.user = user or {
            "id": 4,
            "name": "Customer",
            "role": auth_role,
            "is_blocked": 0,
            "password": "pw-hash",
            "wallet_balance": Decimal("250.00"),
            "area": "Indore",
        }
        self.request_count = request_count
        self.booking_elapsed_seconds = booking_elapsed_seconds
        self.fee_transactions = fee_transactions or []
        self.payment_orders = payment_orders or []
        self.wallet_debits = wallet_debits or []
        self.bookings_list = bookings_list or []
        self.queries = []
        self.rowcount = 1
        self.lastrowid = 17

    def execute(self, query, params=None):
        self.queries.append((query, params))

    def fetchone(self):
        query = self.queries[-1][0]
        if "SELECT role, is_blocked, password FROM users WHERE id=%s" in query:
            return {
                "role": self.auth_role,
                "is_blocked": self.user.get("is_blocked", 0),
                "password": self.user.get("password", "pw-hash"),
            }
        if "SELECT * FROM users WHERE id=%s" in query:
            return self.user
        if "SELECT id FROM users WHERE id=%s AND role='labour'" in query:
            return {"id": self.queries[-1][1][0]}
        if "FROM bookings b JOIN users c" in query:
            return self.booking
        if "FROM bookings b" in query and "LEFT JOIN users u ON b.labour_id = u.id" in query:
            return self.booking
        if "SELECT id FROM bookings WHERE id=%s AND customer_id=%s" in query:
            return {"id": 31} if self.booking_authorized else None
        if "SELECT TIMESTAMPDIFF(SECOND, created_at, NOW()) AS elapsed_seconds" in query and "FROM bookings" in query:
            return {"elapsed_seconds": self.booking_elapsed_seconds}
        if "FROM bookings WHERE id=%s" in query:
            return self.booking
        if "SELECT id FROM labour_requests WHERE booking_id=%s AND labour_id=%s" in query:
            return {"id": 91}
        if "SELECT COUNT(*) as count FROM labour_requests" in query or "SELECT COUNT(*) AS count FROM labour_requests" in query:
            return {"count": self.request_count}
        if "SELECT ENGINE FROM information_schema.TABLES" in query:
            return {"ENGINE": "InnoDB"}
        if "SELECT status FROM complaints" in query:
            return {"status": self.status}
        return None

    def fetchall(self):
        query = self.queries[-1][0]
        if "SELECT TABLE_NAME, ENGINE FROM information_schema.TABLES" in query:
            params = self.queries[-1][1] or ()
            return [{"TABLE_NAME": name, "ENGINE": "InnoDB"} for name in params]
        if "SELECT TIMESTAMPDIFF(SECOND, created_at, NOW()) AS elapsed_seconds" in query and "FROM transactions" in query:
            return self.fee_transactions
        if "SELECT amount FROM transactions WHERE user_id=%s AND type='debit'" in query:
            return self.wallet_debits
        if "FROM payment_orders" in query:
            return self.payment_orders
        if "FROM transactions" in query:
            return self.transactions
        if "FROM bookings b" in query and "WHERE b.customer_id=%s" in query:
            return self.bookings_list
        return []

    def close(self):
        pass


class BusinessDatabase:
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


class BusinessFeatureTests(unittest.TestCase):
    def setUp(self):
        labour_app.app.config.update(TESTING=True)

    def _login_session(self, client, *, user_id=4, role="customer", name="Customer"):
        with client.session_transaction() as client_session:
            client_session.update(
                user_id=user_id,
                role=role,
                name=name,
                _admin_csrf_token="csrf-value",
                credential_fingerprint=labour_app._credential_fingerprint("pw-hash"),
            )

    def test_new_booking_starts_matching_without_a_payment_redirect(self):
        cursor = BusinessCursor()
        database = BusinessDatabase(cursor)
        client = labour_app.app.test_client()
        self._login_session(client)
        with (
            patch.object(labour_app, "get_db", return_value=database),
            patch.object(labour_app, "get_settings", return_value={"visiting_charge": "129"}),
            patch.object(labour_app, "trigger_labour_requests", return_value=True) as dispatch,
        ):
            response = client.post(
                "/prepare_booking",
                data={
                    "csrf_token": "csrf-value",
                    "category": "Plumber",
                    "service_type": "Tap repair",
                    "booking_date": "2026-12-20",
                    "area": "Indore",
                    "booking_type": "full_day",
                    "selected_hours": "1",
                    "customer_latitude": "",
                    "customer_longitude": "",
                },
            )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/booking_status/17")
        insert_query = next(
            (q, p) for q, p in cursor.queries if "INSERT INTO bookings" in q
        )
        insert_sql, insert_params = insert_query
        self.assertIn("commission", insert_sql)
        self.assertIn("'Searching for Labour', 'Pending'", insert_sql)
        self.assertNotIn("Pending Payment", insert_sql)
        self.assertEqual(insert_params[3], 129.0)
        self.assertNotIn(10, insert_params)
        dispatch.assert_called_once_with(17)

    def test_nearby_worker_contact_is_only_returned_to_signed_in_customers(self):
        class NearbyCursor(BusinessCursor):
            def fetchall(self):
                if "SELECT id, name, mobile, city, area" in self.queries[-1][0]:
                    return [{
                        "id": 8, "name": "Verified Worker", "mobile": "9123456789",
                        "city": "Indore", "area": "Central", "visiting_charge": 129,
                        "latitude": 22.7, "longitude": 75.8, "category": "Plumber",
                        "average_rating": 4.5, "total_jobs": 3, "total_reviews": 2,
                        "available": 1, "profile_photo": None,
                    }]
                return super().fetchall()

        client = labour_app.app.test_client()
        self.assertEqual(
            client.get("/api/nearby_labours?lat=22.7&lng=75.8").status_code,
            401,
        )
        self._login_session(client)
        database = BusinessDatabase(NearbyCursor())
        with patch.object(labour_app, "get_db", return_value=database):
            response = client.get("/api/nearby_labours?lat=22.7&lng=75.8")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()[0]["mobile"], "9123456789")

    def test_new_invoice_omits_unpaid_platform_fee_and_never_invents_paid_state(self):
        new_paid_booking = {
            "id": 32, "customer_id": 4, "labour_id": 5, "booking_status": "Completed",
            "work_cost_paid": 1, "visiting_charge_paid": 0, "payment_status": "Pending",
            "commission": Decimal("0.00"), "visiting_charge": Decimal("0.00"),
            "final_work_cost": Decimal("500.00"), "customer_name": "Customer",
            "customer_mobile": "9000000000", "labour_name": "Worker", "labour_mobile": "9111111111",
        }
        txns = [
            {"type": "debit", "amount": Decimal("500.00"), "description": "Final payment for Booking #32"},
        ]
        database = BusinessDatabase(BusinessCursor(booking=new_paid_booking, transactions=txns))
        with labour_app.app.test_request_context("/booking/32/invoice"):
            labour_app.session.update(user_id=4, role="customer")
            with patch.object(labour_app, "get_db", return_value=database):
                invoice = labour_app._load_invoice(32)
        self.assertNotIn("Platform fee", [item["label"] for item in invoice["components"]])
        self.assertEqual(invoice["total"], Decimal("500.00"))
        self.assertEqual(invoice["payment_status"], "Paid")

        unpaid_record_booking = dict(new_paid_booking, final_work_cost=None)
        database_no_record = BusinessDatabase(BusinessCursor(booking=unpaid_record_booking))
        with labour_app.app.test_request_context("/booking/32/invoice"):
            labour_app.session.update(user_id=4, role="customer")
            with patch.object(labour_app, "get_db", return_value=database_no_record):
                unpaid_invoice = labour_app._load_invoice(32)
        self.assertNotIn("Platform fee", [item["label"] for item in unpaid_invoice["components"]])
        self.assertEqual(unpaid_invoice["total"], Decimal("0.00"))
        self.assertEqual(unpaid_invoice["payment_status"], "Not paid")

        unpaid_work_booking = dict(new_paid_booking, work_cost_paid=0, final_work_cost=Decimal("0.00"))
        database_unpaid = BusinessDatabase(BusinessCursor(booking=unpaid_work_booking))
        with labour_app.app.test_request_context("/booking/32/invoice"):
            labour_app.session.update(user_id=4, role="customer")
            with patch.object(labour_app, "get_db", return_value=database_unpaid):
                with self.assertRaises(NotFound):
                    labour_app._load_invoice(32)

    def test_booking_status_and_matching_api_track_free_and_legacy_timings(self):
        client = labour_app.app.test_client()
        self._login_session(client)

        new_booking = {
            "booking_status": "Searching for Labour",
            "payment_status": "Pending",
            "labour_id": None,
            "labour_name": None,
        }
        new_cursor = BusinessCursor(
            booking=new_booking,
            request_count=3,
            booking_elapsed_seconds=40,
            fee_transactions=[],
        )
        with patch.object(labour_app, "get_db", return_value=BusinessDatabase(new_cursor)):
            status_page = client.get("/booking_status/17")
            matching_resp = client.get("/api/matching/17")

        self.assertEqual(status_page.status_code, 200)
        self.assertNotIn(b"Pay \xe2\x82\xb910", status_page.data)
        self.assertEqual(matching_resp.status_code, 200)
        payload = matching_resp.get_json()
        self.assertEqual(payload["status"], "Searching for Labour")
        self.assertEqual(payload["payment_status"], "Pending")
        self.assertEqual(payload["matched_labours"], 3)
        self.assertEqual(payload["seconds_left"], labour_app.LABOUR_MATCH_TIMEOUT_SECONDS - 40)

        legacy_cursor = BusinessCursor(
            booking=dict(new_booking, payment_status="Paid"),
            request_count=1,
            booking_elapsed_seconds=200,
            fee_transactions=[{"elapsed_seconds": 95}],
        )
        with patch.object(labour_app, "get_db", return_value=BusinessDatabase(legacy_cursor)):
            legacy_resp = client.get("/api/matching/17")
        self.assertEqual(legacy_resp.status_code, 200)
        self.assertEqual(
            legacy_resp.get_json()["seconds_left"],
            labour_app.LABOUR_MATCH_TIMEOUT_SECONDS - 95,
        )

    def test_labour_accept_and_reject_new_free_booking_without_fake_refund(self):
        client = labour_app.app.test_client()
        self._login_session(client, user_id=8, role="labour", name="Worker")

        accept_cursor = BusinessCursor(
            auth_role="labour",
            booking={"booking_status": "Searching for Labour", "labour_id": None, "customer_id": 4},
            booking_elapsed_seconds=30,
        )
        accept_db = BusinessDatabase(accept_cursor)
        with patch.object(labour_app, "get_db", return_value=accept_db):
            accept_resp = client.post("/accept/17", data={"csrf_token": "csrf-value"})
        self.assertEqual(accept_resp.status_code, 302)
        self.assertEqual(accept_resp.headers["Location"], "/labour/dashboard")
        self.assertTrue(
            any("UPDATE bookings SET booking_status='Accepted'" in q for q, _ in accept_cursor.queries)
        )
        self.assertEqual(accept_db.commits, 1)

        reject_cursor = BusinessCursor(
            auth_role="labour",
            booking={"booking_status": "Searching for Labour", "labour_id": None, "customer_id": 4},
            request_count=0,
            payment_orders=[],
            wallet_debits=[],
        )
        reject_db = BusinessDatabase(reject_cursor)
        with (
            patch.object(labour_app, "get_db", return_value=reject_db),
            patch.object(labour_app, "_payment_ledger_ready", return_value=True),
            patch.object(labour_app, "_refund_status_columns_ready", return_value=True),
            patch.object(labour_app.client.payment, "refund") as razorpay_refund,
        ):
            reject_resp = client.post("/reject/17", data={"csrf_token": "csrf-value"})
        self.assertEqual(reject_resp.status_code, 302)
        self.assertTrue(
            any("UPDATE bookings SET booking_status='No Labour Available'" in q for q, _ in reject_cursor.queries)
        )
        self.assertFalse(
            any("INSERT INTO transactions" in q for q, _ in reject_cursor.queries)
        )
        razorpay_refund.assert_not_called()

    def test_timeout_expiry_closes_free_booking_and_preserves_legacy_wallet_refund(self):
        client = labour_app.app.test_client()
        self._login_session(client)

        free_cursor = BusinessCursor(
            booking={"booking_status": "Searching for Labour", "labour_id": None, "customer_id": 4},
            request_count=0,
            booking_elapsed_seconds=labour_app.LABOUR_MATCH_TIMEOUT_SECONDS + 5,
            fee_transactions=[],
            payment_orders=[],
            wallet_debits=[],
        )
        free_db = BusinessDatabase(free_cursor)
        with (
            patch.object(labour_app, "get_db", return_value=free_db),
            patch.object(labour_app, "_payment_ledger_ready", return_value=True),
            patch.object(labour_app, "_refund_status_columns_ready", return_value=True),
            patch.object(labour_app.client.payment, "refund") as razorpay_refund,
        ):
            resp = client.post(
                "/api/matching/17/expire",
                headers={"X-CSRF-Token": "csrf-value"},
            )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json(), {"status": "No Labour Available", "refund_started": False})
        self.assertTrue(
            any("UPDATE bookings SET booking_status='No Labour Available'" in q for q, _ in free_cursor.queries)
        )
        self.assertFalse(any("payment_status='Refunded'" in q for q, _ in free_cursor.queries))
        self.assertFalse(any("INSERT INTO transactions" in q for q, _ in free_cursor.queries))
        razorpay_refund.assert_not_called()

        legacy_cursor = BusinessCursor(
            booking={"booking_status": "Searching for Labour", "labour_id": None, "customer_id": 4},
            request_count=0,
            fee_transactions=[{"elapsed_seconds": labour_app.LABOUR_MATCH_TIMEOUT_SECONDS + 5}],
            payment_orders=[],
            wallet_debits=[{"amount": Decimal("10.00")}],
        )
        legacy_db = BusinessDatabase(legacy_cursor)
        with (
            patch.object(labour_app, "get_db", return_value=legacy_db),
            patch.object(labour_app, "_payment_ledger_ready", return_value=True),
            patch.object(labour_app, "_refund_status_columns_ready", return_value=True),
        ):
            legacy_resp = client.post(
                "/api/matching/18/expire",
                headers={"X-CSRF-Token": "csrf-value"},
            )
        self.assertEqual(legacy_resp.status_code, 200)
        self.assertEqual(legacy_resp.get_json(), {"status": "No Labour Available", "refund_started": True})
        self.assertTrue(any("payment_status='Refunded'" in q for q, _ in legacy_cursor.queries))
        self.assertTrue(any("INSERT INTO transactions" in q for q, _ in legacy_cursor.queries))

    def test_legacy_unstarted_booking_routes_start_matching_without_payment(self):
        client = labour_app.app.test_client()
        self._login_session(client)
        for endpoint in (
            "/start_booking_search/17",
            "/pay_platform_charge/17",
            "/initiate_razorpay_payment/17",
        ):
            cursor = BusinessCursor(booking={"booking_status": "Pending Payment"})
            database = BusinessDatabase(cursor)
            with self.subTest(endpoint=endpoint):
                with (
                    patch.object(labour_app, "get_db", return_value=database),
                    patch.object(labour_app, "trigger_labour_requests", return_value=True) as dispatch,
                    patch.object(labour_app.client.order, "create") as create_order,
                ):
                    response = client.post(endpoint, data={"csrf_token": "csrf-value"})
                self.assertEqual(response.status_code, 302)
                self.assertEqual(response.headers["Location"], "/booking_status/17")
                self.assertTrue(
                    any(
                        "UPDATE bookings SET booking_status='Searching for Labour'" in q
                        and "created_at=NOW()" in q
                        for q, _ in cursor.queries
                    )
                )
                dispatch.assert_called_once_with(17)
                create_order.assert_not_called()

    def test_customer_templates_omit_mandatory_ten_rupee_fee_prompts(self):
        client = labour_app.app.test_client()
        self._login_session(client)

        dash_cursor = BusinessCursor()
        with patch.object(labour_app, "get_db", return_value=BusinessDatabase(dash_cursor)):
            dash_resp = client.get("/customer/dashboard")
        self.assertEqual(dash_resp.status_code, 200)
        self.assertNotIn("Pay ₹10", dash_resp.get_data(as_text=True))
        self.assertNotIn("Platform request fee", dash_resp.get_data(as_text=True))

        bookings_cursor = BusinessCursor(
            bookings_list=[{
                "id": 17, "name": "Searching...", "city": "N/A", "profile_photo": None,
                "verification_status": None, "rating": None, "category": "Plumber",
                "service_type": None, "booking_type": "full_day", "selected_hours": None,
                "applied_rate": 500, "area": "Indore", "booking_date": "2026-12-20",
                "booking_status": "No Labour Available", "payment_status": "Pending",
                "visiting_charge": 129, "amount": 0, "estimate_amount": 0,
                "final_work_cost": 0, "platform_commission": 0, "labour_earnings": 0,
                "customer_latitude": None, "customer_longitude": None, "labour_id": None,
            }]
        )
        with patch.object(labour_app, "get_db", return_value=BusinessDatabase(bookings_cursor)):
            bookings_resp = client.get("/customer/bookings")
        self.assertEqual(bookings_resp.status_code, 200)
        bookings_html = bookings_resp.get_data(as_text=True)
        self.assertNotIn("Pay ₹10", bookings_html)
        self.assertNotIn("A previous payment has been refunded", bookings_html)

        with labour_app.app.test_request_context("/booking_status/17"):
            payment_html = labour_app.render_template("booking_payment.html", booking_id=17)
        self.assertIn("No initial payment is required", payment_html)
        self.assertNotIn("checkout.razorpay.com", payment_html)

    def test_rejecting_worker_records_status_without_deleting_account(self):
        cursor = BusinessCursor()
        database = BusinessDatabase(cursor)
        with labour_app.app.test_request_context(
            "/admin/verify/22/rejected", method="POST", data={"csrf_token": "token"}
        ):
            labour_app.session["role"] = "admin"
            labour_app.session["_admin_csrf_token"] = "token"
            with patch.object(labour_app, "get_db", return_value=database):
                labour_app.update_verification(22, "rejected")
        self.assertTrue(any("UPDATE users SET verification_status=%s" in q for q, _ in cursor.queries))
        self.assertFalse(any("DELETE FROM users" in q for q, _ in cursor.queries))
        self.assertEqual(database.commits, 1)

    def test_invoice_uses_recorded_debits_and_stable_booking_number(self):
        booking = {
            "id": 31, "customer_id": 4, "labour_id": 5, "booking_status": "Completed",
            "work_cost_paid": 1, "visiting_charge_paid": 1, "payment_status": "Paid",
            "commission": Decimal("10.00"), "visiting_charge": Decimal("100.00"),
            "final_work_cost": Decimal("500.00"), "customer_name": "Customer",
            "customer_mobile": "9000000000", "labour_name": "Worker", "labour_mobile": "9111111111",
        }
        transactions = [
            {"type": "debit", "amount": Decimal("12.00"), "description": "Platform fee for Booking #31"},
            {"type": "debit", "amount": Decimal("100.00"), "description": "Visiting charge for Booking #31"},
            {"type": "debit", "amount": Decimal("500.00"), "description": "Final payment for Booking #31"},
        ]
        cursor = BusinessCursor(booking=booking, transactions=transactions)
        database = BusinessDatabase(cursor)
        with labour_app.app.test_request_context("/booking/31/invoice"):
            labour_app.session.update(user_id=4, role="customer")
            with patch.object(labour_app, "get_db", return_value=database):
                invoice = labour_app._load_invoice(31)
                again = labour_app._load_invoice(31)
        self.assertEqual(invoice["total"], Decimal("612.00"))
        self.assertEqual(invoice["components"][0]["amount"], Decimal("12.00"))
        self.assertEqual(invoice["number"], again["number"])
        self.assertEqual(invoice["number"], "LM-INV-00000031")

    def test_invoice_denies_a_nonparticipant(self):
        booking = {"id": 31, "customer_id": 4, "labour_id": 5}
        database = BusinessDatabase(BusinessCursor(booking=booking))
        with labour_app.app.test_request_context("/booking/31/invoice"):
            labour_app.session.update(user_id=99, role="customer")
            with patch.object(labour_app, "get_db", return_value=database):
                with self.assertRaises(NotFound):
                    labour_app._load_invoice(31)

    def test_complaint_pdf_requires_pdf_signature_and_is_size_limited(self):
        bad_pdf = FileStorage(stream=BytesIO(b"not a pdf"), filename="proof.pdf")
        with self.assertRaises(ValueError):
            labour_app._store_complaint_evidence(bad_pdf)
        too_large = FileStorage(stream=BytesIO(b"%PDF-" + b"x" * (labour_app.MAX_UPLOAD_BYTES + 1)), filename="proof.pdf")
        with self.assertRaises(ValueError):
            labour_app._store_complaint_evidence(too_large)

    def test_customer_complaint_records_booking_and_initial_status(self):
        cursor = BusinessCursor()
        database = BusinessDatabase(cursor)
        with labour_app.app.test_request_context(
            "/complaints", method="POST", data={
                "csrf_token": "token", "booking_id": "31", "category": "Safety",
                "description": "A safety issue that needs review.",
            }
        ):
            labour_app.session.update(user_id=4, role="customer", _admin_csrf_token="token")
            with patch.object(labour_app, "get_db", return_value=database):
                response = labour_app.customer_complaints()
        self.assertEqual(response.status_code, 302)
        self.assertTrue(any("INSERT INTO complaints" in q for q, _ in cursor.queries))
        self.assertTrue(any("INSERT INTO complaint_status_history" in q for q, _ in cursor.queries))
        self.assertEqual(database.commits, 1)

    def test_customer_cannot_complain_about_another_accounts_booking(self):
        cursor = BusinessCursor(booking_authorized=False)
        database = BusinessDatabase(cursor)
        with labour_app.app.test_request_context(
            "/complaints", method="POST", data={
                "csrf_token": "token", "booking_id": "31", "category": "Safety",
                "description": "A safety issue that needs review.",
            }
        ):
            labour_app.session.update(user_id=99, role="customer", _admin_csrf_token="token")
            with patch.object(labour_app, "get_db", return_value=database):
                with self.assertRaises(NotFound):
                    labour_app.customer_complaints()
        self.assertFalse(any("INSERT INTO complaints" in q for q, _ in cursor.queries))

    def test_admin_complaint_status_update_requires_csrf_and_appends_history(self):
        cursor = BusinessCursor(status="Open")
        database = BusinessDatabase(cursor)
        with labour_app.app.test_request_context(
            "/admin/complaints/17/update", method="POST", data={
                "csrf_token": "token", "status": "Resolved", "resolution_notes": "Reviewed with both parties.",
            }
        ):
            labour_app.session.update(user_id=1, role="admin", _admin_csrf_token="token")
            with patch.object(labour_app, "get_db", return_value=database):
                response = labour_app.update_complaint(17)
        self.assertEqual(response.status_code, 302)
        self.assertTrue(any("UPDATE complaints SET status=%s" in q for q, _ in cursor.queries))
        self.assertTrue(any("INSERT INTO complaint_status_history" in q for q, _ in cursor.queries))
        self.assertEqual(database.commits, 1)

    def test_language_fallback_and_booking_status_are_display_only(self):
        self.assertEqual(translate("te", "invoice"), "ఇన్వాయిస్")
        self.assertEqual(translate("mr", "missing_translation_key"), "missing_translation_key")
        self.assertEqual(translate_booking_status("hi", "Completed"), "पूरा हुआ")
        self.assertEqual(translate_booking_status("hi", "Internal state"), "Internal state")

    def test_logged_in_language_selection_persists_with_csrf(self):
        cursor = BusinessCursor()
        database = BusinessDatabase(cursor)
        with labour_app.app.test_request_context(
            "/language", method="POST", data={
                "csrf_token": "token", "language": "mr", "next": "/customer/dashboard",
            }
        ):
            labour_app.session.update(user_id=4, role="customer", _admin_csrf_token="token")
            with patch.object(labour_app, "get_db", return_value=database):
                response = labour_app.set_language()
            self.assertEqual(labour_app.session["language"], "mr")
        self.assertEqual(response.location, "/customer/dashboard")
        self.assertTrue(any("UPDATE users SET language_preference=%s" in q for q, _ in cursor.queries))
        self.assertEqual(database.commits, 1)

    def test_verification_migration_never_defaults_workers_to_verified(self):
        source = (Path(labour_app.__file__).resolve().parent / "migrate_verification.py").read_text(encoding="utf-8")
        self.assertIn("DEFAULT 'pending'", source)
        self.assertIn("LOWER(verification_status)='verified'", source)
        self.assertNotIn("DEFAULT 'verified'", source)


if __name__ == "__main__":
    unittest.main()
