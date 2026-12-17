import contextlib
import io
import os
import runpy
import secrets
import sys
import unittest
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from unittest.mock import Mock, patch

os.environ["SECRET_KEY"] = secrets.token_urlsafe(32)
os.environ["APP_ENV"] = "test"
os.environ["FLASK_ENV"] = "test"
os.environ["DEMO_OTP_MODE"] = "false"
for _variable in (
    "DB_HOST",
    "DB_PORT",
    "DB_USER",
    "DB_PASSWORD",
    "DB_NAME",
    "RAZORPAY_KEY_ID",
    "RAZORPAY_KEY_SECRET",
    "FAST2SMS_API_KEY",
    "GOOGLE_MAPS_API_KEY",
):
    os.environ[_variable] = ""
os.environ["DB_PORT"] = "3306"

import app as labour_app
from flask import session
from werkzeug.exceptions import BadRequest


class FakeCursor:
    def __init__(self, *, booking=None, user=None, column=None, reset_user=None):
        self.booking = booking
        self.user = user
        self.column = column
        self.reset_user = reset_user
        self.queries = []
        self.rowcount = 0

    def execute(self, query, params=None):
        self.queries.append((query, params))
        if query.startswith("UPDATE users SET password="):
            self.rowcount = 1
            if self.reset_user is not None:
                self.reset_user["otp_code"] = None

    def fetchall(self):
        query = self.queries[-1][0]
        if "information_schema.TABLES" in query:
            names = self.queries[-1][1]
            return [{"TABLE_NAME": name, "ENGINE": "InnoDB"} for name in names]
        return []

    def fetchone(self):
        query = self.queries[-1][0]
        if "information_schema.COLUMNS" in query:
            return self.column
        if "SELECT role, is_blocked, password FROM users" in query:
            return self.user
        if "SELECT id, otp_code, otp_expiry FROM users" in query:
            return self.reset_user
        if "FROM bookings" in query:
            return self.booking
        return None

    def close(self):
        pass


class FakeOtpLimitCursor(FakeCursor):
    def __init__(self, buckets=None):
        super().__init__()
        self.buckets = buckets or {}
        self.table_engine = "InnoDB"
        self.primary_key_columns = ["scope_type", "scope_hash", "purpose"]
        self.result = None
        self.result_rows = []

    def execute(self, query, params=None):
        super().execute(query, params)
        self.rowcount = 0
        self.result = None
        self.result_rows = []
        if "SELECT ENGINE FROM information_schema.TABLES" in query:
            self.result = {"ENGINE": self.table_engine}
        elif "FROM information_schema.STATISTICS" in query:
            self.result_rows = [
                {"COLUMN_NAME": name} for name in self.primary_key_columns
            ]
        elif query.startswith("INSERT INTO otp_security_limits"):
            if "'send'" in query:
                mobile_hash, mobile_start, ip_hash, ip_start = params
                self.buckets.setdefault(
                    ("mobile", mobile_hash, "send"),
                    {
                        "window_started_at": mobile_start,
                        "send_count": 0,
                        "last_sent_at": None,
                        "challenge_hash": None,
                        "challenge_expires_at": None,
                        "failed_attempts": 0,
                        "consumed": 0,
                    },
                )
                self.buckets.setdefault(
                    ("ip", ip_hash, "send"),
                    {
                        "window_started_at": ip_start,
                        "send_count": 0,
                        "last_sent_at": None,
                        "challenge_hash": None,
                        "challenge_expires_at": None,
                        "failed_attempts": 0,
                        "consumed": 0,
                    },
                )
            else:
                mobile_hash, purpose, started = params
                self.buckets.setdefault(
                    ("mobile", mobile_hash, purpose),
                    {
                        "window_started_at": started,
                        "send_count": 0,
                        "last_sent_at": None,
                        "challenge_hash": None,
                        "challenge_expires_at": None,
                        "failed_attempts": 0,
                        "consumed": 0,
                    },
                )
        elif query.startswith("SELECT scope_type, window_started_at"):
            mobile_hash, ip_hash = params
            self.result_rows = [
                dict(scope_type=scope, **row)
                for (scope, scope_hash, bucket_purpose), row in self.buckets.items()
                if bucket_purpose == "send"
                and (
                    (scope == "mobile" and scope_hash == mobile_hash)
                    or (scope == "ip" and scope_hash == ip_hash)
                )
            ]
        elif query.startswith("UPDATE otp_security_limits SET window_started_at"):
            if "scope_type='mobile'" in query:
                window, count, sent_at, scope_hash = params
                key = ("mobile", scope_hash, "send")
                values = {
                    "window_started_at": window,
                    "send_count": count,
                    "last_sent_at": sent_at,
                }
            else:
                window, count, sent_at, scope_hash = params
                key = ("ip", scope_hash, "send")
                values = {
                    "window_started_at": window,
                    "send_count": count,
                    "last_sent_at": sent_at,
                }
            if key in self.buckets:
                self.buckets[key].update(values)
                self.rowcount = 1
        elif query.startswith("UPDATE otp_security_limits SET challenge_hash="):
            challenge_hash, expires_at, mobile_hash, purpose = params
            key = ("mobile", mobile_hash, purpose)
            if key in self.buckets:
                self.buckets[key].update(
                    {
                        "challenge_hash": challenge_hash,
                        "challenge_expires_at": expires_at,
                        "failed_attempts": 0,
                        "consumed": 0,
                    }
                )
                self.rowcount = 1
        elif "SELECT challenge_hash, challenge_expires_at" in query:
            key = ("mobile", params[0], "registration")
            row = self.buckets.get(key)
            if row:
                self.result = {
                    "challenge_hash": row["challenge_hash"],
                    "challenge_expires_at": row["challenge_expires_at"],
                    "failed_attempts": row["failed_attempts"],
                    "consumed": row["consumed"],
                }
        elif "SET failed_attempts=failed_attempts+1" in query:
            mobile_hash, challenge_hash, max_attempts, now = params
            row = self.buckets.get(("mobile", mobile_hash, "registration"))
            if (
                row
                and row["challenge_hash"] == challenge_hash
                and row["failed_attempts"] < max_attempts
                and not row["consumed"]
                and row["challenge_expires_at"] > now
            ):
                row["failed_attempts"] += 1
                self.rowcount = 1
        elif "SET consumed=1" in query:
            mobile_hash, challenge_hash, max_attempts, now = params
            row = self.buckets.get(("mobile", mobile_hash, "registration"))
            if (
                row
                and row["challenge_hash"] == challenge_hash
                and row["failed_attempts"] < max_attempts
                and not row["consumed"]
                and row["challenge_expires_at"] > now
            ):
                row["consumed"] = 1
                self.rowcount = 1
        elif "INSERT INTO users" in query:
            self.rowcount = 1

    def fetchone(self):
        if "SELECT ENGINE FROM information_schema.TABLES" in self.queries[-1][0]:
            return self.result
        if "SELECT challenge_hash, challenge_expires_at" in self.queries[-1][0]:
            return self.result
        return super().fetchone()

    def fetchall(self):
        if "FROM information_schema.STATISTICS" in self.queries[-1][0]:
            return self.result_rows
        if self.queries[-1][0].startswith("SELECT scope_type, window_started_at"):
            return self.result_rows
        return super().fetchall()


class FakeDatabase:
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


class SecurityHardeningTests(unittest.TestCase):
    def test_demo_otp_mode_blocks_fast2sms_requests(self):
        with (
            patch.object(labour_app, "DEMO_OTP_MODE", True),
            patch.object(labour_app, "FLASK_ENV", "development"),
            patch.object(labour_app.requests, "post") as sms_request,
        ):
            self.assertFalse(
                labour_app.send_otp_sms("5550001111", labour_app.generate_otp())
            )
        sms_request.assert_not_called()

    def test_demo_otp_registration_for_customer_and_labour_skips_sms(self):
        for role, mobile in (("customer", "5550001111"), ("labour", "5550002222")):
            cursor = Mock()
            cursor.fetchone.return_value = None
            database = FakeDatabase(cursor)
            client = labour_app.app.test_client()
            with client.session_transaction() as client_session:
                client_session["_admin_csrf_token"] = "demo-test-csrf"

            form_data = {
                "csrf_token": "demo-test-csrf",
                "name": "Local Test Account",
                "mobile": mobile,
                "password": "local-only-test-password",
                "role": role,
            }
            if role == "labour":
                form_data.update(
                    {"category": "Electrician", "id_proof_type": "PAN"}
                )

            with (
                patch.object(labour_app, "DEMO_OTP_MODE", True),
                patch.object(labour_app, "FLASK_ENV", "development"),
                patch.object(labour_app, "get_db", return_value=database),
                patch.object(labour_app, "_reserve_otp_send", return_value=(True, None)),
                patch.object(labour_app, "send_otp_sms") as send_sms,
            ):
                response = client.post("/register", data=form_data)
                self.assertEqual(response.status_code, 302)
                self.assertEqual(response.headers["Location"], "/verify-register-otp")
                send_sms.assert_not_called()

                verify_response = client.get("/verify-register-otp")
                self.assertEqual(verify_response.status_code, 200)
                self.assertIn(b"DEMO OTP MODE", verify_response.data)
                self.assertIn(b"No SMS Sent", verify_response.data)
                self.assertIn(b"Copy OTP", verify_response.data)

                with client.session_transaction() as client_session:
                    registration_data = labour_app._decrypt_registration_data(
                        client_session["reg_data_encrypted"]
                    )
                demo_otp = registration_data["demo_otp"]
                self.assertRegex(demo_otp, r"^[0-9]{6}$")
                self.assertEqual(
                    registration_data["otp_digest"],
                    labour_app._otp_digest(demo_otp, mobile, "registration"),
                )

                mobile_hash = labour_app._otp_rate_limit_digest(
                    "mobile", mobile, "registration"
                )
                challenge_hash = labour_app._otp_rate_limit_digest(
                    "challenge",
                    registration_data["otp_challenge_id"],
                    "registration",
                )
                otp_cursor = FakeOtpLimitCursor(
                    {
                        ("mobile", mobile_hash, "registration"): {
                            "challenge_hash": challenge_hash,
                            "challenge_expires_at": datetime.utcnow()
                            + timedelta(minutes=5),
                            "failed_attempts": 0,
                            "consumed": 0,
                        }
                    }
                )
                otp_database = FakeDatabase(otp_cursor)
                with patch.object(
                    labour_app, "get_db", return_value=otp_database
                ):
                    verified = client.post(
                        "/verify-register-otp",
                        data={
                            "csrf_token": "demo-test-csrf",
                            "otp": demo_otp,
                        },
                    )
                self.assertEqual(verified.status_code, 302)
                self.assertEqual(verified.headers["Location"], "/login")
                self.assertEqual(otp_database.commits, 1)
                self.assertEqual(
                    otp_cursor.buckets[("mobile", mobile_hash, "registration")][
                        "consumed"
                    ],
                    1,
                )

    MIGRATION_SCRIPTS = (
        "init_db.py",
        "backfill_hourly_pricing.py",
        "backfill_pricing.py",
        "migrate_admin.py",
        "migrate_admin_features.py",
        "migrate_hourly.py",
        "migrate_matching.py",
        "migrate_new_flow.py",
        "migrate_otp.py",
        "migrate_payment.py",
        "migrate_pricing.py",
        "migrate_reviews.py",
        "migrate_tier_pricing.py",
        "migrate_verification.py",
        "migrate_wallet.py",
        "migrate_zone_verification.py",
        "update_enum_v2.py",
        "migrate_otp_rate_limits.py",
        "migrate_sos.py",
        "migrate_business_features.py",
    )
    DESTRUCTIVE_MIGRATIONS = {
        "init_db.py",
        "backfill_hourly_pricing.py",
        "backfill_pricing.py",
        "migrate_hourly.py",
        "migrate_matching.py",
        "migrate_new_flow.py",
        "migrate_pricing.py",
        "migrate_verification.py",
        "update_enum_v2.py",
    }

    def setUp(self):
        labour_app.app.config.update(TESTING=True)

    def test_migrations_are_import_safe_and_default_to_no_database_work(self):
        project_root = Path(__file__).resolve().parents[1]
        for script in self.MIGRATION_SCRIPTS:
            path = project_root / script
            with self.subTest(script=script):
                with patch.object(labour_app.pymysql, "connect") as connect:
                    runpy.run_path(str(path), run_name="migration_import_check")
                    connect.assert_not_called()

                argv = [str(path)]
                with (
                    patch.object(sys, "argv", argv),
                    patch.object(labour_app.pymysql, "connect") as connect,
                    contextlib.redirect_stdout(io.StringIO()),
                ):
                    with self.assertRaises(SystemExit) as result:
                        runpy.run_path(str(path), run_name="__main__")
                self.assertEqual(result.exception.code, 0)
                connect.assert_not_called()

    def test_migrations_refuse_non_loopback_hosts_before_connecting(self):
        project_root = Path(__file__).resolve().parents[1]
        env = {
            "DB_HOST": "db.example.invalid",
            "DB_PORT": "3306",
            "DB_USER": "test-user",
            "DB_PASSWORD": "test-only-password",
            "DB_NAME": "test-database",
        }
        for script in self.MIGRATION_SCRIPTS:
            path = project_root / script
            argv = [str(path), "--apply"]
            if script in self.DESTRUCTIVE_MIGRATIONS:
                argv.append("--confirm-destructive")
            with self.subTest(script=script):
                with (
                    patch.dict(os.environ, env),
                    patch.object(sys, "argv", argv),
                    patch.object(labour_app.pymysql, "connect") as connect,
                ):
                    with self.assertRaisesRegex(RuntimeError, "non-loopback"):
                        runpy.run_path(str(path), run_name="__main__")
                connect.assert_not_called()

    def test_otp_storage_uses_short_purpose_bound_digest(self):
        digest = labour_app._otp_storage_digest("123456", "5550001111", "login")
        self.assertEqual(len(digest), 10)
        self.assertNotIn("123456", digest)
        self.assertTrue(
            labour_app._otp_storage_matches(
                "123456", digest, "5550001111", "login"
            )
        )
        self.assertFalse(
            labour_app._otp_storage_matches(
                "123456", digest, "5550001111", "password_reset"
            )
        )
        self.assertFalse(
            labour_app._otp_storage_matches(
                "123457", digest, "5550001111", "login"
            )
        )

    def test_mobile_validation_matches_supported_ten_digit_format(self):
        self.assertTrue(labour_app._is_valid_mobile("5550001111"))
        self.assertFalse(labour_app._is_valid_mobile(" 5550001111"))
        self.assertFalse(labour_app._is_valid_mobile("555000111"))
        self.assertFalse(labour_app._is_valid_mobile("５５５０００１１１１"))

    def test_otp_schema_guard_requires_capacity_for_digest(self):
        cursor = FakeCursor(column={"DATA_TYPE": "varchar", "CHARACTER_MAXIMUM_LENGTH": 10})
        self.assertTrue(labour_app._otp_storage_ready(cursor))
        cursor.column = {"DATA_TYPE": "varchar", "CHARACTER_MAXIMUM_LENGTH": 6}
        self.assertFalse(labour_app._otp_storage_ready(cursor))

    def test_otp_send_limits_persist_hashed_mobile_and_ip_buckets(self):
        cursor = FakeOtpLimitCursor()
        database = FakeDatabase(cursor)
        now = datetime(2026, 1, 1, 12, 0, 0)

        with patch.object(labour_app, "get_db", return_value=database):
            allowed, reason = labour_app._reserve_otp_send(
                "5550001111",
                "registration",
                now + timedelta(minutes=5),
                challenge_id="challenge-token",
                remote_addr="203.0.113.7",
                now=now,
            )

        self.assertTrue(allowed)
        self.assertIsNone(reason)
        self.assertEqual(database.commits, 1)
        self.assertEqual(
            {key[0] for key in cursor.buckets}, {"mobile", "ip"}
        )
        self.assertTrue(all("5550001111" not in key for key in cursor.buckets))
        self.assertTrue(all("203.0.113.7" not in key for key in cursor.buckets))
        self.assertTrue(
            all(
                bucket["send_count"] == 1
                for key, bucket in cursor.buckets.items()
                if key[2] == "send"
            )
        )

    def test_otp_send_limit_rejects_mobile_over_limit(self):
        now = datetime(2026, 1, 1, 12, 0, 0)
        mobile_hash = labour_app._otp_rate_limit_digest(
            "mobile", "5550001111", "send"
        )
        ip_hash = labour_app._otp_rate_limit_digest(
            "ip", "203.0.113.7", "send"
        )
        cursor = FakeOtpLimitCursor(
            {
                ("mobile", mobile_hash, "send"): {
                    "window_started_at": now - timedelta(minutes=2),
                    "send_count": labour_app.OTP_MAX_MOBILE_SENDS_PER_HOUR,
                    "last_sent_at": now - timedelta(minutes=2),
                    "challenge_hash": None,
                    "challenge_expires_at": None,
                    "failed_attempts": 0,
                    "consumed": 0,
                },
                ("ip", ip_hash, "send"): {
                    "window_started_at": now - timedelta(minutes=2),
                    "send_count": 0,
                    "last_sent_at": None,
                    "challenge_hash": None,
                    "challenge_expires_at": None,
                    "failed_attempts": 0,
                    "consumed": 0,
                },
            }
        )
        database = FakeDatabase(cursor)

        with patch.object(labour_app, "get_db", return_value=database):
            allowed, reason = labour_app._reserve_otp_send(
                "5550001111",
                "registration",
                now + timedelta(minutes=5),
                remote_addr="203.0.113.7",
                now=now,
            )

        self.assertFalse(allowed)
        self.assertEqual(reason, "rate_limited")
        self.assertEqual(database.commits, 0)
        self.assertEqual(database.rollbacks, 1)

    def test_otp_rate_limiter_fails_closed_without_innodb(self):
        cursor = FakeOtpLimitCursor()
        cursor.table_engine = "MyISAM"
        database = FakeDatabase(cursor)

        with patch.object(labour_app, "get_db", return_value=database):
            with self.assertRaisesRegex(RuntimeError, "requires an InnoDB table"):
                labour_app._reserve_otp_send(
                    "5550001111",
                    "registration",
                    datetime.utcnow() + timedelta(minutes=5),
                    remote_addr="203.0.113.7",
                )

        self.assertEqual(database.commits, 0)
        self.assertEqual(database.rollbacks, 1)

    def test_otp_send_limit_rejects_ip_over_limit(self):
        now = datetime(2026, 1, 1, 12, 0, 0)
        mobile_hash = labour_app._otp_rate_limit_digest(
            "mobile", "5550001111", "send"
        )
        ip_hash = labour_app._otp_rate_limit_digest(
            "ip", "203.0.113.7", "send"
        )
        cursor = FakeOtpLimitCursor(
            {
                ("mobile", mobile_hash, "send"): {
                    "window_started_at": now - timedelta(minutes=2),
                    "send_count": 0,
                    "last_sent_at": None,
                    "challenge_hash": None,
                    "challenge_expires_at": None,
                    "failed_attempts": 0,
                    "consumed": 0,
                },
                ("ip", ip_hash, "send"): {
                    "window_started_at": now - timedelta(minutes=2),
                    "send_count": labour_app.OTP_MAX_IP_SENDS_PER_HOUR,
                    "last_sent_at": now - timedelta(minutes=2),
                    "challenge_hash": None,
                    "challenge_expires_at": None,
                    "failed_attempts": 0,
                    "consumed": 0,
                },
            }
        )
        database = FakeDatabase(cursor)

        with patch.object(labour_app, "get_db", return_value=database):
            allowed, reason = labour_app._reserve_otp_send(
                "5550001111",
                "registration",
                now + timedelta(minutes=5),
                remote_addr="203.0.113.7",
                now=now,
            )

        self.assertFalse(allowed)
        self.assertEqual(reason, "rate_limited")
        self.assertEqual(database.commits, 0)
        self.assertEqual(database.rollbacks, 1)

    def test_registration_otp_attempts_survive_replayed_session_data(self):
        mobile = "5550001111"
        challenge_id = "challenge-token"
        now = datetime.utcnow()
        mobile_hash = labour_app._otp_rate_limit_digest(
            "mobile", mobile, "registration"
        )
        challenge_hash = labour_app._otp_rate_limit_digest(
            "challenge", challenge_id, "registration"
        )
        cursor = FakeOtpLimitCursor(
            {
                ("mobile", mobile_hash, "registration"): {
                    "window_started_at": now,
                    "send_count": 1,
                    "last_sent_at": now,
                    "challenge_hash": challenge_hash,
                    "challenge_expires_at": now + timedelta(minutes=5),
                    "failed_attempts": 0,
                    "consumed": 0,
                }
            }
        )
        database = FakeDatabase(cursor)
        registration_data = {
            "mobile": mobile,
            "otp_digest": labour_app._otp_digest("123456", mobile, "registration"),
            "otp_challenge_id": challenge_id,
            "expiry": (now + timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S"),
            "name": "Test Customer",
        }
        replayed_session_data = labour_app._encrypt_registration_data(
            registration_data
        )

        for expected_attempts in range(1, labour_app.OTP_MAX_ATTEMPTS + 1):
            with labour_app.app.test_request_context(
                "/verify-register-otp",
                method="POST",
                data={"otp": "000000", "csrf_token": "valid-token"},
                environ_base={"REMOTE_ADDR": "127.0.0.1"},
            ):
                session["_admin_csrf_token"] = "valid-token"
                session["reg_data_encrypted"] = replayed_session_data
                with patch.object(labour_app, "get_db", return_value=database):
                    response = labour_app.verify_register_otp()

            self.assertEqual(
                cursor.buckets[("mobile", mobile_hash, "registration")][
                    "failed_attempts"
                ],
                expected_attempts,
            )
            self.assertIsInstance(response, str)
            if expected_attempts == labour_app.OTP_MAX_ATTEMPTS:
                self.assertIn("Too many invalid codes", response)
            else:
                self.assertIn("Invalid OTP.", response)

    def test_registration_otp_challenge_is_consumed_once(self):
        mobile = "5550001111"
        challenge_id = "challenge-token"
        now = datetime.utcnow()
        mobile_hash = labour_app._otp_rate_limit_digest(
            "mobile", mobile, "registration"
        )
        challenge_hash = labour_app._otp_rate_limit_digest(
            "challenge", challenge_id, "registration"
        )
        cursor = FakeOtpLimitCursor(
            {
                ("mobile", mobile_hash, "registration"): {
                    "window_started_at": now,
                    "send_count": 1,
                    "last_sent_at": now,
                    "challenge_hash": challenge_hash,
                    "challenge_expires_at": now + timedelta(minutes=5),
                    "failed_attempts": 0,
                    "consumed": 0,
                }
            }
        )
        database = FakeDatabase(cursor)
        registration_data = {
            "name": "Test Customer",
            "mobile": mobile,
            "password": "test-hash",
            "role": "customer",
            "category": None,
            "city": None,
            "area": None,
            "aadhaar_number": None,
            "id_proof_type": None,
            "profile_photo": None,
            "id_proof_image": None,
            "aadhaar_front": None,
            "aadhaar_back": None,
            "address_proof": None,
            "upi_id": None,
            "bank_acc_no": None,
            "ifsc_code": None,
            "acc_holder_name": None,
            "phonepe_gpay_no": None,
            "passbook_photo": None,
            "otp_digest": labour_app._otp_digest(
                "123456", mobile, "registration"
            ),
            "expiry": (now + timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S"),
            "otp_challenge_id": challenge_id,
        }
        replayed_session_data = labour_app._encrypt_registration_data(
            registration_data
        )

        with labour_app.app.test_request_context(
            "/verify-register-otp",
            method="POST",
            data={"otp": "123456", "csrf_token": "valid-token"},
            environ_base={"REMOTE_ADDR": "127.0.0.1"},
        ):
            session["_admin_csrf_token"] = "valid-token"
            session["reg_data_encrypted"] = replayed_session_data
            with patch.object(labour_app, "get_db", return_value=database):
                first_response = labour_app.verify_register_otp()

        self.assertEqual(first_response.status_code, 302)
        self.assertEqual(database.commits, 1)
        self.assertEqual(
            cursor.buckets[("mobile", mobile_hash, "registration")]["consumed"],
            1,
        )

        with labour_app.app.test_request_context(
            "/verify-register-otp",
            method="POST",
            data={"otp": "123456", "csrf_token": "valid-token"},
            environ_base={"REMOTE_ADDR": "127.0.0.1"},
        ):
            session["_admin_csrf_token"] = "valid-token"
            session["reg_data_encrypted"] = replayed_session_data
            with patch.object(labour_app, "get_db", return_value=database):
                replay_response = labour_app.verify_register_otp()

        self.assertIsInstance(replay_response, str)
        self.assertEqual(database.commits, 1)
        self.assertEqual(
            sum("INSERT INTO users" in query for query, _ in cursor.queries),
            1,
        )

    def test_settings_query_failure_does_not_fall_back_to_default_settings(self):
        cursor = Mock()
        cursor.execute.side_effect = RuntimeError("simulated settings query failure")
        database = Mock()
        database.cursor.return_value = cursor

        with patch.object(labour_app, "get_db", return_value=database):
            with self.assertRaisesRegex(RuntimeError, "simulated settings query failure"):
                labour_app.get_settings()

        cursor.close.assert_called_once()

    def test_registration_state_is_encrypted_and_round_trips(self):
        data = {"identity_document": "TEST-ID-PLACEHOLDER", "password_hash": "hash-value"}
        encrypted = labour_app._encrypt_registration_data(data)
        self.assertNotIn(data["identity_document"], encrypted)
        self.assertNotIn(data["password_hash"], encrypted)
        self.assertEqual(labour_app._decrypt_registration_data(encrypted), data)
        with patch.object(labour_app.app.logger, "warning"):
            self.assertIsNone(labour_app._decrypt_registration_data("invalid"))

    def test_password_change_invalidates_existing_session_fingerprint(self):
        cursor = FakeCursor(
            user={"role": "customer", "is_blocked": 0, "password": "new-hash"}
        )
        database = FakeDatabase(cursor)
        client = labour_app.app.test_client()
        with client.session_transaction() as client_session:
            client_session["user_id"] = 99
            client_session["role"] = "customer"
            client_session["credential_fingerprint"] = (
                labour_app._credential_fingerprint("old-hash")
            )

        with patch.object(labour_app, "get_db", return_value=database):
            response = client.get("/")

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.location.endswith("/login"))
        with client.session_transaction() as client_session:
            self.assertNotIn("user_id", client_session)

    def test_csrf_rejects_missing_token(self):
        with labour_app.app.test_request_context("/", method="POST"):
            session["_admin_csrf_token"] = "expected"
            with self.assertRaises(BadRequest):
                labour_app._require_csrf_token()

    def test_logout_requires_csrf_token(self):
        with labour_app.app.test_request_context("/logout", method="POST"):
            session["user_id"] = 99
            with self.assertRaises(BadRequest):
                labour_app.logout()

    def test_password_reset_token_is_consumed_once(self):
        reset_token = secrets.token_urlsafe(32)
        mobile = "5550001111"
        reset_user = {
            "id": 7,
            "otp_code": labour_app._opaque_storage_digest(
                reset_token, mobile, "password-reset-session"
            ),
            "otp_expiry": datetime.now() + timedelta(minutes=5),
        }
        cursor = FakeCursor(
            column={"DATA_TYPE": "varchar", "CHARACTER_MAXIMUM_LENGTH": 10},
            reset_user=reset_user,
        )
        database = FakeDatabase(cursor)
        with labour_app.app.test_request_context(
            "/reset-password",
            method="POST",
            data={
                "csrf_token": "valid-token",
                "password": "TEST-ONLY-Password-1",
            },
        ):
            session["user_id"] = 99
            session["role"] = "customer"
            session["_admin_csrf_token"] = "valid-token"
            session["reset_mobile"] = mobile
            session["reset_token"] = reset_token
            with patch.object(labour_app, "get_db", return_value=database):
                first_response = labour_app.reset_password()

        self.assertEqual(first_response.status_code, 302)
        self.assertEqual(database.commits, 1)
        self.assertIsNone(reset_user["otp_code"])

        with labour_app.app.test_request_context(
            "/reset-password",
            method="POST",
            data={
                "csrf_token": "valid-token",
                "password": "TEST-ONLY-Password-2",
            },
        ):
            session["_admin_csrf_token"] = "valid-token"
            session["reset_mobile"] = mobile
            session["reset_token"] = reset_token
            with patch.object(labour_app, "get_db", return_value=database):
                replay_response = labour_app.reset_password()

        self.assertEqual(replay_response.status_code, 302)
        self.assertEqual(database.commits, 1)
        self.assertEqual(database.rollbacks, 1)

    def test_call_request_rejects_nonparticipant(self):
        cursor = FakeCursor(
            booking={
                "customer_id": 10,
                "labour_id": 20,
                "booking_status": "Accepted",
            }
        )
        database = FakeDatabase(cursor)
        with labour_app.app.test_request_context(
            "/api/request_call/4",
            method="POST",
            headers={"X-CSRF-Token": "valid-token"},
        ):
            session["user_id"] = 99
            session["role"] = "customer"
            session["_admin_csrf_token"] = "valid-token"
            with patch.object(labour_app, "get_db", return_value=database):
                response, status = labour_app.request_call(4)

        self.assertEqual(status, 403)
        self.assertEqual(database.rollbacks, 1)
        self.assertFalse(
            any("INSERT INTO call_requests" in query for query, _ in cursor.queries)
        )

    def test_chat_read_rejects_nonparticipant(self):
        cursor = FakeCursor(booking={"customer_id": 10, "labour_id": 20})
        with labour_app.app.test_request_context(
            "/api/messages/4",
            method="POST",
            headers={"X-CSRF-Token": "valid-token"},
        ):
            session["user_id"] = 99
            session["role"] = "customer"
            session["_admin_csrf_token"] = "valid-token"
            with patch.object(
                labour_app, "get_db", return_value=FakeDatabase(cursor)
            ):
                response, status = labour_app.get_messages(4)

        self.assertEqual(status, 403)
        self.assertFalse(
            any("UPDATE messages SET is_read" in query for query, _ in cursor.queries)
        )

    def test_chat_send_rejects_nonparticipant(self):
        cursor = FakeCursor(booking={"customer_id": 10, "labour_id": 20})
        with labour_app.app.test_request_context(
            "/api/send_message/4",
            method="POST",
            data={"message": "Hello"},
            headers={"X-CSRF-Token": "valid-token"},
        ):
            session["user_id"] = 99
            session["role"] = "customer"
            session["_admin_csrf_token"] = "valid-token"
            with patch.object(
                labour_app, "get_db", return_value=FakeDatabase(cursor)
            ):
                response, status = labour_app.send_message(4)

        self.assertEqual(status, 403)
        self.assertFalse(
            any("INSERT INTO messages" in query for query, _ in cursor.queries)
        )

    def test_review_rejects_booking_not_owned_by_customer(self):
        cursor = FakeCursor(booking=None)
        database = FakeDatabase(cursor)
        with labour_app.app.test_request_context(
            "/review/4",
            method="POST",
            data={"csrf_token": "valid-token", "rating": "5", "comment": "Good work"},
        ):
            session["user_id"] = 99
            session["role"] = "customer"
            session["_admin_csrf_token"] = "valid-token"
            with patch.object(labour_app, "get_db", return_value=database):
                response = labour_app.add_review(4)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(database.rollbacks, 1)
        self.assertFalse(
            any("INSERT INTO reviews" in query for query, _ in cursor.queries)
        )

    def test_blocked_account_session_is_invalidated(self):
        cursor = FakeCursor(user={"role": "customer", "is_blocked": 1})
        database = FakeDatabase(cursor)
        client = labour_app.app.test_client()
        with client.session_transaction() as client_session:
            client_session["user_id"] = 99
            client_session["role"] = "customer"

        with patch.object(labour_app, "get_db", return_value=database):
            response = client.get("/")

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.location.endswith("/login"))
        with client.session_transaction() as client_session:
            self.assertNotIn("user_id", client_session)

    def test_failed_refund_request_is_not_retried(self):
        with (
            patch.object(labour_app, "_razorpay_credentials_configured", return_value=True),
            patch.object(
                labour_app.client.payment,
                "refund",
                side_effect=TimeoutError("simulated provider timeout"),
            ) as refund,
            patch.object(
                labour_app,
                "_reconcile_platform_fee_refund",
                return_value="not_found",
            ) as reconcile,
            patch.object(labour_app.app.logger, "exception"),
        ):
            result = labour_app._request_platform_fee_refund(4, 9, "pay_123", 500)

        self.assertFalse(result)
        refund.assert_called_once()
        reconcile.assert_called_once_with(4, 9, "pay_123", 500)

    def test_only_unique_matching_processed_refund_is_reconciled(self):
        provider_refund = {
            "id": "rfnd_123",
            "payment_id": "pay_123",
            "amount": 500,
            "status": "processed",
            "notes": {
                "payment_order_id": "9",
                "booking_id": "4",
                "purpose": "platform_fee_no_match",
            },
        }
        with (
            patch.object(labour_app, "_razorpay_credentials_configured", return_value=True),
            patch.object(
                labour_app, "_list_razorpay_refunds", return_value=[provider_refund]
            ),
            patch.object(
                labour_app, "_record_platform_fee_refund", return_value=True
            ) as record,
        ):
            result = labour_app._reconcile_platform_fee_refund(4, 9, "pay_123", 500)

        self.assertEqual(result, "refunded")
        record.assert_called_once_with(4, 9, "pay_123")

    def test_matching_failure_refunds_when_dispatch_result_is_not_true(self):
        with (
            patch.object(labour_app, "trigger_labour_requests", return_value=None),
            patch.object(
                labour_app, "_refund_unmatched_platform_fee", return_value=True
            ) as refund,
        ):
            self.assertTrue(
                labour_app._dispatch_or_refund_unmatched_platform_fee(4)
            )

        refund.assert_called_once_with(4)


class FakePaymentCursor(FakeCursor):
    def __init__(self, *, user=None, booking=None, pending_order=None):
        super().__init__(booking=booking, user=user)
        self.pending_order = pending_order
        self.inserted_orders = []

    def execute(self, query, params=None):
        super().execute(query, params)
        if query.startswith("INSERT INTO payment_orders"):
            self.inserted_orders.append(params)
            self.rowcount = 1

    def fetchone(self):
        query = self.queries[-1][0]
        if "SELECT id FROM users WHERE id=%s" in query:
            return {"id": self.queries[-1][1][0]} if self.user else None
        if "FROM payment_orders" in query:
            return self.pending_order
        return super().fetchone()


class MoneyAndPaymentValidationTests(unittest.TestCase):
    def setUp(self):
        labour_app.app.config.update(TESTING=True)

    def _wallet_client(self, database):
        client = labour_app.app.test_client()
        with client.session_transaction() as client_session:
            client_session["user_id"] = 10
            client_session["role"] = "customer"
            client_session["credential_fingerprint"] = (
                labour_app._credential_fingerprint("pw-hash")
            )
            client_session["_admin_csrf_token"] = "valid-token"
        return client

    def test_money_amount_accepts_valid_values(self):
        valid_cases = [
            (10, Decimal("10.00")),
            ("10", Decimal("10.00")),
            ("10.50", Decimal("10.50")),
            (10.5, Decimal("10.50")),
            ("1000.99", Decimal("1000.99")),
            (1000.99, Decimal("1000.99")),
            (Decimal("1000.99"), Decimal("1000.99")),
            (" 25.5 ", Decimal("25.50")),
            ("0.01", Decimal("0.01")),
        ]
        for raw, expected in valid_cases:
            with self.subTest(raw=raw):
                self.assertEqual(labour_app._money_amount(raw), expected)

    def test_money_amount_rejects_zero_and_negative_values(self):
        invalid_cases = [
            0,
            0.0,
            "0",
            "0.00",
            "-0",
            "-0.00",
            Decimal("0"),
            Decimal("0.00"),
            -1,
            -0.01,
            "-10",
            "-10.50",
            Decimal("-5.25"),
        ]
        for raw in invalid_cases:
            with self.subTest(raw=raw):
                with self.assertRaises(InvalidOperation):
                    labour_app._money_amount(raw)

    def test_money_amount_rejects_more_than_two_decimal_places_without_rounding(self):
        cases = ["10.999", 10.999, Decimal("10.999"), "10.001", "10.500", "0.001"]
        for raw in cases:
            with self.subTest(raw=raw):
                with self.assertRaises(InvalidOperation):
                    labour_app._money_amount(raw)

    def test_money_amount_rejects_nan_infinity_and_malformed_inputs(self):
        invalid_cases = [
            None,
            "",
            "   ",
            "abc",
            "10.5.5",
            "10.",
            ".50",
            "1e2",
            "10_00",
            "₹100",
            "١٠",
            True,
            False,
            float("nan"),
            float("inf"),
            float("-inf"),
            "NaN",
            "nan",
            "Infinity",
            "-Infinity",
            "inf",
            "-inf",
            Decimal("NaN"),
            Decimal("sNaN"),
            Decimal("Infinity"),
            Decimal("-Infinity"),
        ]
        for raw in invalid_cases:
            with self.subTest(raw=raw):
                with self.assertRaises(InvalidOperation):
                    labour_app._money_amount(raw)

    def test_wallet_topup_endpoint_enforces_min_and_max_boundaries(self):
        user = {"id": 10, "role": "customer", "is_blocked": 0, "password": "pw-hash"}
        headers = {"X-CSRF-Token": "valid-token"}

        for payload in ({"amount": 10}, {"amount": "10.00"}, {"amount": 10000}, {"amount": "10000.00"}):
            cursor = FakePaymentCursor(user=user)
            database = FakeDatabase(cursor)
            client = self._wallet_client(database)
            with self.subTest(payload=payload):
                with (
                    patch.object(labour_app, "get_db", return_value=database),
                    patch.object(labour_app, "_razorpay_credentials_configured", return_value=True),
                    patch.object(labour_app, "_payment_ledger_ready", return_value=True),
                    patch.object(labour_app.client.order, "create", return_value={"id": "order_123"}) as create_order,
                ):
                    response = client.post("/api/razorpay/create_order", json=payload, headers=headers)
                self.assertEqual(response.status_code, 200)
                body = response.get_json()
                expected_paise = int(Decimal(str(payload["amount"])) * 100)
                self.assertEqual(body["amount"], expected_paise)
                create_order.assert_called_once()

        rejected_cases = [
            {"amount": 9.99},
            {"amount": "9.99"},
            {"amount": 0},
            {"amount": -10},
            {"amount": "10.999"},
            {"amount": "NaN"},
            {"amount": "Infinity"},
            {"amount": 10000.01},
            {"amount": "10000.01"},
            {"amount": 15000},
        ]
        for payload in rejected_cases:
            cursor = FakePaymentCursor(user=user)
            database = FakeDatabase(cursor)
            client = self._wallet_client(database)
            with self.subTest(payload=payload):
                with (
                    patch.object(labour_app, "get_db", return_value=database),
                    patch.object(labour_app, "_razorpay_credentials_configured", return_value=True),
                    patch.object(labour_app, "_payment_ledger_ready", return_value=True),
                    patch.object(labour_app.client.order, "create") as create_order,
                ):
                    response = client.post("/api/razorpay/create_order", json=payload, headers=headers)
                self.assertEqual(response.status_code, 400)
                create_order.assert_not_called()

    def test_create_razorpay_order_rejects_invalid_amount_paise_and_purposes(self):
        for bad_paise in (0, -100, True, False, 100.5, "1000", None, Decimal("1000")):
            with self.subTest(amount_paise=bad_paise):
                order, error = labour_app._create_razorpay_order(10, "wallet_topup", bad_paise)
                self.assertIsNone(order)
                self.assertEqual(error, "Invalid payment amount.")

        for bad_purpose in ("invalid", "", None, "refund", "admin_payout", "platform_fee"):
            with self.subTest(purpose=bad_purpose):
                order, error = labour_app._create_razorpay_order(10, bad_purpose, 1000)
                self.assertIsNone(order)
                self.assertEqual(error, "Unsupported payment purpose.")

        order, error = labour_app._create_razorpay_order(10, "wallet_topup", 999)
        self.assertIsNone(order)
        self.assertIn("Minimum wallet top-up", error)

        order, error = labour_app._create_razorpay_order(10, "wallet_topup", 1000001)
        self.assertIsNone(order)
        self.assertIn("Maximum wallet top-up", error)

        order, error = labour_app._create_razorpay_order(10, "wallet_topup", 1000, booking_id=4)
        self.assertIsNone(order)
        self.assertEqual(error, "Unsupported booking payment purpose.")

        for booking_purpose in ("visiting_charge", "final_work"):
            with self.subTest(booking_purpose=booking_purpose):
                order, error = labour_app._create_razorpay_order(10, booking_purpose, 1000)
                self.assertIsNone(order)
                self.assertIn("Booking ID is required", error)

    def test_booking_payments_are_not_restricted_by_wallet_limits(self):
        user = {"id": 10, "role": "customer", "is_blocked": 0, "password": "pw-hash"}
        cases = [
            (
                "visiting_charge",
                1500000,
                {
                    "booking_status": "Accepted",
                    "visiting_charge": Decimal("15000.00"),
                    "visiting_charge_paid": 0,
                },
            ),
            (
                "final_work",
                2500000,
                {
                    "booking_status": "Work In Progress",
                    "estimate_amount": Decimal("25000.00"),
                    "work_cost_paid": 0,
                },
            ),
        ]
        for purpose, amount_paise, booking in cases:
            cursor = FakePaymentCursor(user=user, booking=booking)
            database = FakeDatabase(cursor)
            with self.subTest(purpose=purpose, amount_paise=amount_paise):
                with (
                    patch.object(labour_app, "get_db", return_value=database),
                    patch.object(labour_app, "_razorpay_credentials_configured", return_value=True),
                    patch.object(labour_app, "_payment_ledger_ready", return_value=True),
                    patch.object(labour_app.client.order, "create", return_value={"id": "order_booking_1"}),
                ):
                    order, error = labour_app._create_razorpay_order(
                        10, purpose, amount_paise, booking_id=4
                    )
                self.assertIsNone(error)
                self.assertEqual(order["amount"], amount_paise)
                self.assertEqual(database.commits, 1)

    def test_booking_order_preserves_ownership_and_amount_checks(self):
        user = {"id": 10, "role": "customer", "is_blocked": 0, "password": "pw-hash"}
        cases = [
            (
                "visiting_charge",
                12900,
                {
                    "booking_status": "Accepted",
                    "visiting_charge": Decimal("150.00"),
                    "visiting_charge_paid": 0,
                },
            ),
            (
                "visiting_charge",
                12900,
                {
                    "booking_status": "Accepted",
                    "visiting_charge": None,
                    "visiting_charge_paid": 0,
                },
            ),
            (
                "final_work",
                50000,
                {
                    "booking_status": "Work In Progress",
                    "estimate_amount": Decimal("600.00"),
                    "work_cost_paid": 0,
                },
            ),
        ]
        for purpose, amount_paise, booking in cases:
            cursor = FakePaymentCursor(user=user, booking=booking)
            database = FakeDatabase(cursor)
            with self.subTest(purpose=purpose, booking=booking):
                with (
                    patch.object(labour_app, "get_db", return_value=database),
                    patch.object(labour_app, "_razorpay_credentials_configured", return_value=True),
                    patch.object(labour_app, "_payment_ledger_ready", return_value=True),
                    patch.object(labour_app.client.order, "create") as create_order,
                ):
                    order, error = labour_app._create_razorpay_order(
                        10, purpose, amount_paise, booking_id=4
                    )
                self.assertIsNone(order)
                self.assertEqual(error, "Booking is no longer payable at this amount.")
                self.assertEqual(database.rollbacks, 1)
                create_order.assert_not_called()


if __name__ == "__main__":
    unittest.main()
