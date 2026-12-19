from flask import Flask, abort, render_template, request, redirect, url_for, session, g, jsonify, flash, send_from_directory
from werkzeug.exceptions import HTTPException
import base64
import ipaddress
import pymysql
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from pymysql.err import IntegrityError
from datetime import datetime, timedelta
from io import BytesIO
import os
import secrets
import requests
import razorpay
from dotenv import load_dotenv
import json
import math
import re
import uuid
import hashlib
import hmac
import warnings
from decimal import Decimal, InvalidOperation
from PIL import Image, UnidentifiedImageError
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from translations import BOOKING_STATUS_TRANSLATIONS, LANGUAGES, TRANSLATIONS, translate, translate_booking_status

# Load .env file for local development
load_dotenv()

# Demo OTP is deliberately separate from APP_ENV and requires both explicit
# development settings. Never allow a non-development process to start with it.
FLASK_ENV = os.environ.get("FLASK_ENV", "").strip().lower()
DEMO_OTP_MODE = os.environ.get("DEMO_OTP_MODE", "").strip().lower() == "true"
if DEMO_OTP_MODE and FLASK_ENV != "development":
    raise RuntimeError(
        "DEMO_OTP_MODE may only be enabled when FLASK_ENV=development."
    )

# ---------------- CONFIG ----------------
FAST2SMS_API_KEY = os.environ.get("FAST2SMS_API_KEY", "YOUR_API_KEY_HERE")
RAZORPAY_KEY_ID = os.environ.get("RAZORPAY_KEY_ID", "rzp_test_YOUR_KEY_ID")
RAZORPAY_KEY_SECRET = os.environ.get("RAZORPAY_KEY_SECRET", "YOUR_KEY_SECRET")
GOOGLE_MAPS_API_KEY = os.environ.get("GOOGLE_MAPS_API_KEY", "")
try:
    LABOUR_MATCH_TIMEOUT_SECONDS = int(
        os.environ.get("LABOUR_MATCH_TIMEOUT_SECONDS", "300")
    )
except ValueError as exc:
    raise RuntimeError("LABOUR_MATCH_TIMEOUT_SECONDS must be a positive integer.") from exc
if LABOUR_MATCH_TIMEOUT_SECONDS <= 0:
    raise RuntimeError("LABOUR_MATCH_TIMEOUT_SECONDS must be a positive integer.")
def send_otp_sms(mobile, otp):
    if DEMO_OTP_MODE and FLASK_ENV == "development":
        app.logger.info("SMS delivery skipped in local demo OTP mode.")
        return False
    if not FAST2SMS_API_KEY or FAST2SMS_API_KEY == "YOUR_API_KEY_HERE":
        app.logger.warning("OTP delivery is unavailable because SMS is not configured.")
        return False

    url = "https://www.fast2sms.com/dev/bulkV2"
    payload = f"variables_values={otp}&route=otp&numbers={mobile}"
    headers = {
        'authorization': FAST2SMS_API_KEY,
        'Content-Type': "application/x-www-form-urlencoded",
        'Cache-Control': "no-cache",
    }
    try:
        response = requests.post(url, data=payload, headers=headers, timeout=10)
        response.raise_for_status()
    except requests.RequestException:
        app.logger.warning("OTP delivery request failed.")
        return False
    try:
        result = response.json()
    except ValueError:
        app.logger.warning("OTP delivery returned an invalid response.")
        return False
    return isinstance(result, dict) and bool(result.get('return', False))

def generate_otp():
    return str(secrets.randbelow(900000) + 100000)

def _otp_digest(otp, mobile, purpose):
    if not isinstance(otp, str) or len(otp) != 6 or not otp.isascii() or not otp.isdigit():
        return None
    message = "\0".join((purpose, str(mobile), otp)).encode("utf-8")
    return hmac.new(app.secret_key.encode("utf-8"), message, hashlib.sha256).hexdigest()

def _otp_matches(otp, digest, mobile, purpose):
    expected = _otp_digest(otp, mobile, purpose)
    return bool(expected and digest and hmac.compare_digest(expected, digest))

def _otp_storage_digest(otp, mobile, purpose):
    if not _otp_digest(otp, mobile, purpose):
        return None
    return _opaque_storage_digest(otp, mobile, purpose)

def _opaque_storage_digest(token, mobile, purpose):
    if not isinstance(token, str) or not token:
        return None
    message = "\0".join((purpose, str(mobile), token)).encode("utf-8")
    digest = hmac.new(app.secret_key.encode("utf-8"), message, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest[:7]).decode("ascii").rstrip("=")

def _otp_storage_matches(otp, stored_digest, mobile, purpose):
    expected = _otp_storage_digest(otp, mobile, purpose)
    return bool(
        expected
        and isinstance(stored_digest, str)
        and hmac.compare_digest(expected, stored_digest)
    )

def _opaque_storage_matches(token, stored_digest, mobile, purpose):
    expected = _opaque_storage_digest(token, mobile, purpose)
    return bool(
        expected
        and isinstance(stored_digest, str)
        and hmac.compare_digest(expected, stored_digest)
    )

def _credential_fingerprint(password_hash):
    message = b"LabourMitra authenticated session v1\0" + str(password_hash).encode("utf-8")
    return hmac.new(app.secret_key.encode("utf-8"), message, hashlib.sha256).hexdigest()

def _otp_storage_ready(cursor):
    cursor.execute(
        "SELECT DATA_TYPE, CHARACTER_MAXIMUM_LENGTH FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='users' AND COLUMN_NAME='otp_code'"
    )
    column = cursor.fetchone()
    if not column or str(column.get("DATA_TYPE") or "").lower() not in {"char", "varchar"}:
        return False
    try:
        return int(column.get("CHARACTER_MAXIMUM_LENGTH") or 0) >= 10
    except (TypeError, ValueError):
        return False

def _is_valid_mobile(mobile):
    return (
        isinstance(mobile, str)
        and len(mobile) == 10
        and mobile.isascii()
        and mobile.isdigit()
    )

OTP_MAX_ATTEMPTS = 3
OTP_SEND_WINDOW = timedelta(hours=1)
OTP_MAX_MOBILE_SENDS_PER_HOUR = 3
OTP_MAX_IP_SENDS_PER_HOUR = 20
OTP_MOBILE_RESEND_COOLDOWN = timedelta(seconds=60)

def _otp_rate_limit_digest(scope, value, purpose):
    if not isinstance(value, str) or not value:
        return None
    message = "\0".join(
        ("otp-rate-limit-v1", scope, purpose, value.strip())
    ).encode("utf-8")
    return hmac.new(
        app.secret_key.encode("utf-8"), message, hashlib.sha256
    ).hexdigest()

def _reserve_otp_send(
    mobile,
    purpose,
    expires_at,
    challenge_id=None,
    remote_addr=None,
    now=None,
):
    address = request.remote_addr if remote_addr is None else remote_addr
    try:
        normalized_address = ipaddress.ip_address(address).compressed
    except (TypeError, ValueError):
        return False, "unavailable"

    mobile_hash = _otp_rate_limit_digest("mobile", str(mobile), "send")
    ip_hash = _otp_rate_limit_digest("ip", normalized_address, "send")
    challenge_mobile_hash = (
        _otp_rate_limit_digest("mobile", str(mobile), purpose)
        if challenge_id
        else None
    )
    challenge_hash = (
        _otp_rate_limit_digest("challenge", challenge_id, purpose)
        if challenge_id
        else None
    )
    if not mobile_hash or not ip_hash:
        return False, "unavailable"

    now = now or datetime.utcnow()
    db = get_db()
    cursor = db.cursor()
    try:
        db.begin()
        cursor.execute(
            "SELECT ENGINE FROM information_schema.TABLES "
            "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='otp_security_limits'"
        )
        table = cursor.fetchone()
        if not table or str(table.get("ENGINE") or "").lower() != "innodb":
            raise RuntimeError("OTP rate limiting requires an InnoDB table.")
        cursor.execute(
            "SELECT COLUMN_NAME FROM information_schema.STATISTICS "
            "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='otp_security_limits' "
            "AND INDEX_NAME='PRIMARY' ORDER BY SEQ_IN_INDEX"
        )
        primary_key = [row["COLUMN_NAME"] for row in cursor.fetchall()]
        if primary_key != ["scope_type", "scope_hash", "purpose"]:
            raise RuntimeError("OTP rate limiting requires its composite primary key.")
        cursor.execute(
            "INSERT INTO otp_security_limits "
            "(scope_type, scope_hash, purpose, window_started_at, send_count) "
            "VALUES ('mobile', %s, 'send', %s, 0), ('ip', %s, 'send', %s, 0) "
            "ON DUPLICATE KEY UPDATE scope_hash=VALUES(scope_hash)",
            (mobile_hash, now, ip_hash, now),
        )
        if challenge_id:
            cursor.execute(
                "INSERT INTO otp_security_limits "
                "(scope_type, scope_hash, purpose, window_started_at, send_count) "
                "VALUES ('mobile', %s, %s, %s, 0) "
                "ON DUPLICATE KEY UPDATE scope_hash=VALUES(scope_hash)",
                (challenge_mobile_hash, purpose, now),
            )
        cursor.execute(
            "SELECT scope_type, window_started_at, send_count, last_sent_at "
            "FROM otp_security_limits WHERE purpose='send' AND "
            "((scope_type='mobile' AND scope_hash=%s) OR "
            "(scope_type='ip' AND scope_hash=%s)) "
            "ORDER BY scope_type FOR UPDATE",
            (mobile_hash, ip_hash),
        )
        buckets = {row["scope_type"]: row for row in cursor.fetchall()}
        if set(buckets) != {"mobile", "ip"}:
            raise RuntimeError("OTP rate-limit rows could not be locked.")

        updated = {}
        for scope, limit in (
            ("mobile", OTP_MAX_MOBILE_SENDS_PER_HOUR),
            ("ip", OTP_MAX_IP_SENDS_PER_HOUR),
        ):
            bucket = buckets[scope]
            window_started_at = bucket.get("window_started_at")
            if not isinstance(window_started_at, datetime):
                raise RuntimeError("OTP rate-limit window is invalid.")
            send_count = int(bucket.get("send_count") or 0)
            if now - window_started_at >= OTP_SEND_WINDOW:
                window_started_at = now
                send_count = 0
            if send_count >= limit:
                db.rollback()
                return False, "rate_limited"
            if (
                scope == "mobile"
                and bucket.get("last_sent_at")
                and now - bucket["last_sent_at"] < OTP_MOBILE_RESEND_COOLDOWN
            ):
                db.rollback()
                return False, "cooldown"
            updated[scope] = (window_started_at, send_count + 1)

        mobile_window, mobile_count = updated["mobile"]
        cursor.execute(
            "UPDATE otp_security_limits SET window_started_at=%s, send_count=%s, "
            "last_sent_at=%s WHERE scope_type='mobile' "
            "AND scope_hash=%s AND purpose='send'",
            (
                mobile_window,
                mobile_count,
                now,
                mobile_hash,
            ),
        )
        if cursor.rowcount != 1:
            raise RuntimeError("OTP mobile rate-limit row was not updated.")

        ip_window, ip_count = updated["ip"]
        cursor.execute(
            "UPDATE otp_security_limits SET window_started_at=%s, send_count=%s, "
            "last_sent_at=%s WHERE scope_type='ip' AND scope_hash=%s AND purpose='send'",
            (ip_window, ip_count, now, ip_hash),
        )
        if cursor.rowcount != 1:
            raise RuntimeError("OTP IP rate-limit row was not updated.")
        if challenge_id:
            cursor.execute(
                "UPDATE otp_security_limits SET challenge_hash=%s, "
                "challenge_expires_at=%s, failed_attempts=0, consumed=0 "
                "WHERE scope_type='mobile' AND scope_hash=%s AND purpose=%s",
                (challenge_hash, expires_at, challenge_mobile_hash, purpose),
            )
            if cursor.rowcount != 1:
                raise RuntimeError("OTP challenge row was not updated.")
        db.commit()
        return True, None
    except Exception:
        db.rollback()
        raise
    finally:
        cursor.close()

def _lock_registration_otp_challenge(cursor, mobile, challenge_id):
    mobile_hash = _otp_rate_limit_digest("mobile", str(mobile), "registration")
    challenge_hash = _otp_rate_limit_digest(
        "challenge", challenge_id, "registration"
    )
    if not mobile_hash or not challenge_hash:
        return None
    cursor.execute(
        "SELECT challenge_hash, challenge_expires_at, failed_attempts, consumed "
        "FROM otp_security_limits WHERE scope_type='mobile' AND scope_hash=%s "
        "AND purpose='registration' FOR UPDATE",
        (mobile_hash,),
    )
    challenge = cursor.fetchone()
    if (
        not challenge
        or not isinstance(challenge.get("challenge_hash"), str)
        or not hmac.compare_digest(challenge["challenge_hash"], challenge_hash)
    ):
        return None
    return challenge

def _registration_encryption_key():
    return hashlib.sha256(
        b"LabourMitra registration state v1\0" + app.secret_key.encode("utf-8")
    ).digest()

def _encrypt_registration_data(data):
    nonce = secrets.token_bytes(12)
    plaintext = json.dumps(data, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    ciphertext = AESGCM(_registration_encryption_key()).encrypt(
        nonce,
        plaintext,
        b"LabourMitra registration state v1",
    )
    return base64.urlsafe_b64encode(nonce + ciphertext).decode("ascii")

def _decrypt_registration_data(token):
    if not isinstance(token, str):
        return None
    try:
        encrypted = base64.urlsafe_b64decode(token.encode("ascii"))
        if len(encrypted) <= 12:
            return None
        plaintext = AESGCM(_registration_encryption_key()).decrypt(
            encrypted[:12],
            encrypted[12:],
            b"LabourMitra registration state v1",
        )
        data = json.loads(plaintext.decode("utf-8"))
    except (InvalidTag, ValueError, UnicodeDecodeError, json.JSONDecodeError):
        app.logger.warning("Registration state could not be decrypted.")
        return None
    return data if isinstance(data, dict) else None

# ---------------- APP CONFIG ----------------
APP_ENV = os.environ.get("APP_ENV", os.environ.get("FLASK_ENV", "development")).strip().lower()
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or os.environ.get("FLASK_SECRET_KEY") or "labourmitra-development-secret"
app.config.update(
    DEBUG=False,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=APP_ENV == "production",
)
PROJECT_FOLDER = os.path.dirname(os.path.abspath(__file__))
LEGACY_UPLOAD_FOLDER = os.path.join(PROJECT_FOLDER, "static", "uploads")
UPLOAD_FOLDER = os.path.join(PROJECT_FOLDER, "uploads")
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 32 * 1024 * 1024
MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_IMAGE_PIXELS = 25_000_000
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def _image_upload_bytes(upload):
    if not upload or not upload.filename:
        return None

    extension = os.path.splitext(upload.filename)[1].lower()
    extension_formats = {
        ".jpg": "JPEG",
        ".jpeg": "JPEG",
        ".png": "PNG",
        ".webp": "WEBP",
    }
    if extension not in extension_formats:
        raise ValueError("Upload a JPG, PNG, or WebP image.")

    raw = upload.stream.read(MAX_UPLOAD_BYTES + 1)
    upload.stream.seek(0)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise ValueError("Each image must be 5 MB or smaller.")

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(raw)) as image:
                image_format = image.format
                width, height = image.size
                if width * height > MAX_IMAGE_PIXELS:
                    raise ValueError("Image dimensions are too large.")
                image.verify()
            if image_format != extension_formats[extension]:
                raise ValueError("The image extension does not match its file contents.")

            with Image.open(BytesIO(raw)) as image:
                mode = "RGBA" if "A" in image.getbands() or "transparency" in image.info else "RGB"
                clean_image = image.convert(mode)
                output = BytesIO()
                clean_image.save(output, format=image_format, optimize=True)
                cleaned = output.getvalue()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise ValueError("The uploaded file is not a valid supported image.") from None

    if len(cleaned) > MAX_UPLOAD_BYTES:
        raise ValueError("Processed image exceeds the 5 MB limit.")
    return os.path.splitext(upload.filename)[1].lower(), cleaned

def _store_uploaded_image(upload, prefix):
    image_data = _image_upload_bytes(upload)
    if image_data is None:
        return None

    extension, content = image_data
    filename = f"{prefix}_{uuid.uuid4().hex}{extension}"
    with open(os.path.join(app.config["UPLOAD_FOLDER"], filename), "xb") as image_file:
        image_file.write(content)
    return filename

def _existing_upload_folder(filename):
    if not filename or secure_filename(filename) != filename:
        return None
    if "/" in filename or "\\" in filename:
        return None
    for folder in (app.config["UPLOAD_FOLDER"], LEGACY_UPLOAD_FOLDER):
        if os.path.isfile(os.path.join(folder, filename)):
            return folder
    return None

def _get_admin_csrf_token():
    token = session.get("_admin_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_admin_csrf_token"] = token
    return token

def _require_csrf_token():
    supplied = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token", "")
    expected = session.get("_admin_csrf_token", "")
    if not supplied or not expected or not hmac.compare_digest(supplied, expected):
        abort(400, description="Missing or invalid CSRF token.")

def _require_admin_csrf():
    _require_csrf_token()

@app.context_processor
def inject_admin_csrf_token():
    token = _get_admin_csrf_token()
    language = session.get("language", "en")
    if language not in LANGUAGES:
        language = "en"
    context = {
        "admin_csrf_token": token,
        "csrf_token": token,
        "current_language": language,
        "language_names": LANGUAGES,
        "translations": TRANSLATIONS.get(language, TRANSLATIONS["en"]),
        "t": lambda key: translate(language, key),
        "status_label": lambda value: translate_booking_status(language, value),
        "booking_status_translations": {
            status: labels.get(language, status)
            for status, labels in BOOKING_STATUS_TRANSLATIONS.items()
        },
    }
    if (
        DEMO_OTP_MODE
        and FLASK_ENV == "development"
        and request.endpoint == "verify_register_otp"
        and request.remote_addr
    ):
        try:
            is_local_request = ipaddress.ip_address(request.remote_addr).is_loopback
        except ValueError:
            is_local_request = False
        registration_data = _decrypt_registration_data(
            session.get("reg_data_encrypted")
        ) if is_local_request else None
        demo_otp = registration_data.get("demo_otp") if registration_data else None
        if isinstance(demo_otp, str) and len(demo_otp) == 6 and demo_otp.isascii() and demo_otp.isdigit():
            context["demo_otp"] = demo_otp
    return context


def _require_local_demo_otp_request():
    if not (DEMO_OTP_MODE and FLASK_ENV == "development"):
        return
    try:
        if not request.remote_addr or not ipaddress.ip_address(request.remote_addr).is_loopback:
            abort(404)
    except ValueError:
        abort(404)


def _login_language(user, guest_language=None):
    saved = user.get("language_preference") if user else None
    if saved in LANGUAGES:
        return saved
    return guest_language if guest_language in LANGUAGES else "en"


def _persist_login_language(db, cursor, user_id, language):
    try:
        cursor.execute(
            "UPDATE users SET language_preference=%s WHERE id=%s",
            (language, user_id),
        )
        db.commit()
    except Exception:
        db.rollback()
        app.logger.warning("Login succeeded, but language preference could not be saved.")


@app.route("/language", methods=["POST"])
def set_language():
    _require_csrf_token()
    language = request.form.get("language", "")
    if language not in LANGUAGES:
        abort(400, description="Unsupported language.")
    session["language"] = language
    if session.get("user_id"):
        db = get_db()
        cursor = db.cursor()
        try:
            cursor.execute(
                "UPDATE users SET language_preference=%s WHERE id=%s",
                (language, session["user_id"]),
            )
            db.commit()
        except Exception:
            db.rollback()
            app.logger.exception("Language preference could not be saved.")
            flash("Language changed for this session but could not be saved to your account.", "warning")
        finally:
            cursor.close()
    next_path = request.form.get("next", "")
    if next_path.startswith("/") and not next_path.startswith("//") and "\\" not in next_path:
        return redirect(next_path)
    return redirect(url_for("home"))

@app.after_request
def prevent_booking_location_caching(response):
    if request.endpoint in {
        "api_booking_location",
        "create_emergency_alert",
        "admin_emergency_alerts",
        "api_admin_emergency_alerts",
        "api_admin_emergency_alert_summary",
        "update_emergency_alert_status",
        "customer_complaints",
        "admin_complaints",
        "update_complaint",
        "complaint_evidence",
        "booking_invoice",
        "download_booking_invoice",
        "labour_invoices",
        "verify_register_otp",
    }:
        response.headers["Cache-Control"] = "no-store"
        response.headers["Pragma"] = "no-cache"
    return response

@app.route("/static/uploads/<path:filename>")
def block_public_uploads(filename):
    if os.path.splitext(filename)[1].lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
        abort(404)
    db = get_db()
    cursor = db.cursor()
    cursor.execute(
        "SELECT id FROM users WHERE role='labour' AND verification_status='approved' "
        "AND COALESCE(is_blocked,0)=0 AND profile_photo=%s",
        (filename,),
    )
    user = cursor.fetchone()
    cursor.close()
    if user:
        return redirect(url_for("public_profile_photo", user_id=user["id"]))
    abort(404)

@app.route("/profile-photo/<int:user_id>")
def public_profile_photo(user_id):
    db = get_db()
    cursor = db.cursor()
    cursor.execute(
        "SELECT profile_photo FROM users WHERE id=%s AND role='labour' "
        "AND verification_status='approved' AND COALESCE(is_blocked,0)=0",
        (user_id,),
    )
    user = cursor.fetchone()
    cursor.close()
    filename = user.get("profile_photo") if user else None
    folder = _existing_upload_folder(filename)
    if (
        not folder
        or os.path.splitext(filename)[1].lower() not in {".jpg", ".jpeg", ".png", ".webp"}
    ):
        abort(404)
    response = send_from_directory(folder, filename)
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response

@app.route("/admin/uploads/<path:filename>")
def admin_uploaded_file(filename):
    if session.get("role") != "admin":
        abort(404)
    folder = _existing_upload_folder(filename)
    if not folder:
        abort(404)
    extension = os.path.splitext(filename)[1].lower()
    is_image = extension in {".jpg", ".jpeg", ".png", ".webp"}
    response = send_from_directory(
        folder,
        filename,
        as_attachment=not is_image,
        mimetype=None if is_image else "application/octet-stream",
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "private, no-store"
    return response

@app.route("/labour/uploads/<path:filename>")
def labour_uploaded_file(filename):
    if session.get("role") != "labour" or not session.get("user_id"):
        abort(404)
    db = get_db()
    cursor = db.cursor()
    cursor.execute(
        "SELECT profile_photo, passbook_photo FROM users WHERE id=%s AND role='labour'",
        (session["user_id"],),
    )
    user = cursor.fetchone()
    cursor.close()
    if not user or filename not in (user.get("profile_photo"), user.get("passbook_photo")):
        abort(404)
    folder = _existing_upload_folder(filename)
    if not folder:
        abort(404)
    is_image = os.path.splitext(filename)[1].lower() in {".jpg", ".jpeg", ".png", ".webp"}
    response = send_from_directory(
        folder,
        filename,
        as_attachment=not is_image,
        mimetype=None if is_image else "application/octet-stream",
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "private, no-store"
    return response

# ---------------- DB CONFIG ----------------
DB_CONFIG = {
    "host": os.environ.get("DB_HOST"),
    "user": os.environ.get("DB_USER"),
    "password": os.environ.get("DB_PASSWORD"),
    "database": os.environ.get("DB_NAME"),
    "port": int(os.environ.get("DB_PORT", 3306)),
    "cursorclass": pymysql.cursors.DictCursor
}

# ---------------- CONSTANTS ----------------
VISITING_CHARGE = 129

ELECTRICIAN_SERVICES = [
    "Fan Installation / Repair",
    "Switch Board Repair",
    "Light / Tube Light Installation",
    "House Wiring Work",
    "AC Power Connection",
    "Washing Machine Power Issue",
    "Inverter Connection",
    "Power Socket Repair",
    "MCB / Fuse Issue",
    "Other Electrical Problem"
]

CATEGORIES = [
    "Electrician",
    "Plumber",
    "Painter",
    "Mason (Raj Mistri)",
    "Helper / General Labour",
    "AC Repair / Installation",
    "Appliance Repair (Washing Machine / Fridge)"
]

VISITING_CHARGE_CATEGORIES = [
    "Electrician",
    "Plumber",
    "AC Repair / Installation",
    "Appliance Repair (Washing Machine / Fridge)"
]

AREAS = [
    "Vijay Nagar",
    "Bhawarkua",
    "MR 10",
    "Palasia",
    "Teen Imli",
    "Aurobindo",
    "Rajendra Nagar"
]

HOURLY_PRICING = {
    "Painter": {"full_day": 850, "hourly": 150},
    "Mason (Raj Mistri)": {"full_day": 1200, "hourly": 200},
    "Helper / General Labour": {"full_day": 600, "hourly": 120}
}


# ---------------- DB CONNECTION ----------------
def get_db():
    if 'db' not in g:
        if any(not DB_CONFIG[key] for key in ("host", "user", "password", "database")):
            raise RuntimeError(
                "Missing database configuration. Set DB_HOST, DB_USER, DB_PASSWORD, and DB_NAME."
            )
        try:
            g.db = pymysql.connect(**DB_CONFIG)
        except Exception:
            app.logger.error("Database connection failed.")
            raise
    return g.db

@app.teardown_appcontext
def close_db(error):
    db = g.pop('db', None)
    if db is not None:
        db.close()

# ---------------- JSON API ----------------
@app.route("/api/register", methods=["POST"])
def api_register():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name") or "").strip()
    mobile = str(data.get("mobile") or "").strip()
    password = data.get("password")
    role = str(data.get("role") or "customer").strip().lower()

    if not name or not mobile or not password:
        return jsonify({"error": "Name, mobile, and password are required."}), 400
    if not _is_valid_mobile(mobile):
        return jsonify({"error": "Enter a valid 10-digit mobile number."}), 400
    if role not in {"customer", "labour"}:
        return jsonify({"error": "Choose a valid account type."}), 400

    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute("SELECT id FROM users WHERE mobile=%s", (mobile,))
        if cursor.fetchone():
            return jsonify({"error": "Mobile number already registered."}), 409

        cursor.execute(
            "INSERT INTO users (name, mobile, password, role, verification_status) "
            "VALUES (%s, %s, %s, %s, %s)",
            (name, mobile, generate_password_hash(password), role,
             "pending" if role == "labour" else "approved"),
        )
        db.commit()
        user_id = int(cursor.lastrowid)
        return jsonify({"id": user_id, "name": name, "mobile": mobile, "role": role}), 201
    except IntegrityError:
        db.rollback()
        return jsonify({"error": "Mobile number already registered."}), 409
    except Exception:
        db.rollback()
        app.logger.exception("API registration failed.")
        return jsonify({"error": "Registration failed."}), 500
    finally:
        cursor.close()


@app.route("/api/login", methods=["POST"])
def api_login():
    data = request.get_json(silent=True) or {}
    mobile = str(data.get("mobile") or "").strip()
    password = data.get("password")

    if not _is_valid_mobile(mobile) or not password:
        return jsonify({"error": "Invalid mobile number or password."}), 400

    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute("SELECT * FROM users WHERE mobile=%s", (mobile,))
        user = cursor.fetchone()
        if not user or user.get("is_blocked"):
            return jsonify({"error": "Invalid credentials."}), 401
        if not check_password_hash(user["password"], password):
            return jsonify({"error": "Invalid credentials."}), 401

        session.clear()
        session["user_id"] = int(user["id"])
        session["name"] = user["name"]
        session["role"] = user["role"]
        session["credential_fingerprint"] = _credential_fingerprint(user["password"])
        return jsonify({
            "id": int(user["id"]),
            "name": user["name"],
            "mobile": user["mobile"],
            "role": user["role"],
        })
    finally:
        cursor.close()


@app.route("/api/bookings", methods=["POST"])
def api_create_booking():
    if session.get("role") != "customer":
        return jsonify({"error": "Authentication required."}), 401

    data = request.get_json(silent=True) or {}
    category = str(data.get("category") or "").strip()
    service_type = str(data.get("service_type") or "").strip()
    booking_date = data.get("booking_date")
    area = str(data.get("area") or "").strip()
    booking_type = str(data.get("booking_type") or "").strip()
    selected_hours = data.get("selected_hours")

    if not category:
        return jsonify({"error": "Category is required."}), 400

    try:
        lat = float(data["customer_latitude"]) if data.get("customer_latitude") not in (None, "") else None
        lng = float(data["customer_longitude"]) if data.get("customer_longitude") not in (None, "") else None
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid coordinates."}), 400

    visiting_charge = VISITING_CHARGE if category in VISITING_CHARGE_CATEGORIES else None
    applied_rate = None
    estimate_amount = None
    if category in HOURLY_PRICING:
        prices = HOURLY_PRICING[category]
        if booking_type == "full_day":
            applied_rate = prices["full_day"]
            estimate_amount = prices["full_day"]
        else:
            applied_rate = prices["hourly"]
            try:
                estimate_amount = float(selected_hours or 1) * prices["hourly"]
            except (TypeError, ValueError):
                estimate_amount = 0

    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute("""
            INSERT INTO bookings
            (customer_id, category, service_type, visiting_charge, commission, booking_date,
             customer_latitude, customer_longitude, area, booking_status, payment_status,
             booking_type, selected_hours, applied_rate, estimate_amount)
            VALUES (%s, %s, %s, %s, 0, %s, %s, %s, %s,
                    'Searching for Labour', 'Pending', %s, %s, %s, %s)
        """, (
            int(session["user_id"]), category, service_type or None, visiting_charge,
            booking_date, lat, lng, area or None, booking_type or None,
            selected_hours, applied_rate, estimate_amount,
        ))
        db.commit()
        return jsonify({"id": int(cursor.lastrowid)}), 201
    except Exception:
        db.rollback()
        app.logger.exception("API booking creation failed.")
        return jsonify({"error": "Booking creation failed."}), 500
    finally:
        cursor.close()


@app.route("/api/customer/bookings", methods=["GET"])
def api_customer_bookings():
    if session.get("role") != "customer":
        return jsonify({"error": "Authentication required."}), 401

    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute("""
            SELECT id, category, service_type, booking_status, booking_date,
                   booking_type, selected_hours, estimate_amount
            FROM bookings
            WHERE customer_id=%s
            ORDER BY id DESC
        """, (int(session["user_id"]),))
        bookings = cursor.fetchall()
        for booking in bookings:
            booking["id"] = int(booking["id"])
        return jsonify(bookings)
    finally:
        cursor.close()

@app.before_request
def invalidate_blocked_or_changed_account_sessions():
    if "reg_data" in session:
        session.pop("reg_data", None)
    user_id = session.get("user_id")
    if not user_id or request.endpoint == "static":
        return None

    cursor = get_db().cursor()
    try:
        cursor.execute(
            "SELECT role, is_blocked, password FROM users WHERE id=%s",
            (user_id,),
        )
        user = cursor.fetchone()
    finally:
        cursor.close()

    if (
        not user
        or user.get("is_blocked")
        or user.get("role") != session.get("role")
        or not isinstance(session.get("credential_fingerprint"), str)
        or not hmac.compare_digest(
            _credential_fingerprint(user.get("password") or ""),
            session.get("credential_fingerprint", ""),
        )
    ):
        login_endpoint = "admin_login" if session.get("role") == "admin" else "login"
        session.clear()
        if request.path.startswith("/api/"):
            return jsonify({"error": "Authentication required."}), 401
        return redirect(url_for(login_endpoint))
    return None

def _transactional_tables_available(cursor, table_names):
    placeholders = ", ".join(["%s"] * len(table_names))
    cursor.execute(
        "SELECT TABLE_NAME, ENGINE FROM information_schema.TABLES "
        "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME IN (" + placeholders + ")",
        tuple(table_names),
    )
    engines = {row["TABLE_NAME"]: row["ENGINE"] for row in cursor.fetchall()}
    return all(engines.get(name, "").lower() == "innodb" for name in table_names)

def _razorpay_signature_verified(payload):
    if (
        not RAZORPAY_KEY_ID
        or not RAZORPAY_KEY_SECRET
        or RAZORPAY_KEY_ID == "rzp_test_YOUR_KEY_ID"
        or RAZORPAY_KEY_SECRET == "YOUR_KEY_SECRET"
    ):
        return False

    if not hasattr(payload, "get"):
        return False

    required = ("razorpay_order_id", "razorpay_payment_id", "razorpay_signature")
    if not all(payload.get(key) for key in required):
        return False

    try:
        client.utility.verify_payment_signature({
            "razorpay_order_id": payload["razorpay_order_id"],
            "razorpay_payment_id": payload["razorpay_payment_id"],
            "razorpay_signature": payload["razorpay_signature"],
        })
    except Exception:
        app.logger.warning("Razorpay signature verification failed")
        return False
    return True

def _online_payment_unavailable():
    return jsonify({
        "status": "unavailable",
        "error": "Online payment processing is unavailable until the payment ledger migration is installed.",
    }), 503

def _payment_error_status(message):
    if "ledger" in message or "credentials" in message or "could not be created" in message:
        return 503
    if "could not be applied" in message:
        return 500
    return 400

_MONEY_INPUT_RE = re.compile(r"^-?[0-9]+(?:\.[0-9]+)?$")
WALLET_TOPUP_MIN_AMOUNT = Decimal("10.00")
WALLET_TOPUP_MAX_AMOUNT = Decimal("10000.00")
WALLET_TOPUP_MIN_PAISE = 1000
WALLET_TOPUP_MAX_PAISE = 1000000
BOOKING_PAYMENT_PURPOSES = frozenset({"visiting_charge", "final_work"})
VALID_PAYMENT_PURPOSES = frozenset({"wallet_topup"}) | BOOKING_PAYMENT_PURPOSES


def _money_amount(value,allow_zero=False):
    if value is None or isinstance(value, bool):
        raise InvalidOperation
    if isinstance(value, Decimal):
        amount = value
    elif isinstance(value, int):
        amount = Decimal(value)
    elif isinstance(value, float):
        if not math.isfinite(value):
            raise InvalidOperation
        raw = str(value)
        if not _MONEY_INPUT_RE.fullmatch(raw):
            raise InvalidOperation
        amount = Decimal(raw)
    elif isinstance(value, str):
        raw = value.strip()
        if not _MONEY_INPUT_RE.fullmatch(raw):
            raise InvalidOperation
        amount = Decimal(raw)
    else:
        raise InvalidOperation

    if not amount.is_finite() or (amount < 0 if allow_zero else amount <= 0):
        raise InvalidOperation
    exponent = amount.as_tuple().exponent
    if not isinstance(exponent, int) or exponent < -2:
        raise InvalidOperation
    return amount.quantize(Decimal("0.01"))


def _matches_booking_amount_paise(raw_amount, amount_paise):
    try:
        return int(_money_amount(raw_amount) * 100) == amount_paise
    except (InvalidOperation, ValueError, TypeError):
        return False

def _commission_fraction(value):
    rate = Decimal(str(value)) / Decimal("100")
    if not rate.is_finite() or rate < 0 or rate > 1:
        raise InvalidOperation
    return rate

def _razorpay_credentials_configured():
    return bool(
        RAZORPAY_KEY_ID
        and RAZORPAY_KEY_SECRET
        and RAZORPAY_KEY_ID != "rzp_test_YOUR_KEY_ID"
        and RAZORPAY_KEY_SECRET != "YOUR_KEY_SECRET"
    )

def _payment_ledger_ready(cursor):
    required_columns = {
        "users": {
            "id", "wallet_balance", "pending_payout", "total_earnings", "available",
            "total_jobs",
        },
        "bookings": {
            "id", "customer_id", "labour_id", "booking_status", "visiting_charge",
            "visiting_charge_paid", "estimate_amount", "work_cost_paid",
            "platform_commission", "labour_earnings", "payment_status", "final_work_cost",
        },
        "transactions": {"user_id", "type", "amount", "description"},
        "labour_wallet_transactions": {
            "labour_id", "booking_id", "amount", "transaction_type", "payment_status",
        },
        "payment_orders": {
            "id", "razorpay_order_id", "razorpay_payment_id", "user_id", "booking_id",
            "purpose", "amount_paise", "currency", "status",
        },
    }
    required_tables = tuple(required_columns)
    placeholders = ", ".join(["%s"] * len(required_tables))
    cursor.execute(
        "SELECT TABLE_NAME, ENGINE FROM information_schema.TABLES "
        "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME IN (" + placeholders + ")",
        required_tables,
    )
    engines = {row["TABLE_NAME"]: (row["ENGINE"] or "").lower() for row in cursor.fetchall()}
    if any(engines.get(name) != "innodb" for name in required_tables):
        return False

    cursor.execute(
        "SELECT TABLE_NAME, COLUMN_NAME FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME IN (" + placeholders + ")",
        required_tables,
    )
    actual_columns = {}
    for row in cursor.fetchall():
        actual_columns.setdefault(row["TABLE_NAME"], set()).add(row["COLUMN_NAME"])
    if any(
        not columns.issubset(actual_columns.get(table_name, set()))
        for table_name, columns in required_columns.items()
    ):
        return False

    cursor.execute(
        "SELECT INDEX_NAME, COLUMN_NAME, SEQ_IN_INDEX FROM information_schema.STATISTICS "
        "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='payment_orders' "
        "AND NON_UNIQUE=0"
    )
    unique_indexes = {}
    for row in cursor.fetchall():
        unique_indexes.setdefault(row["INDEX_NAME"], []).append(row)
    return all(
        any(
            len(columns) == 1 and columns[0]["COLUMN_NAME"] == column
            for columns in unique_indexes.values()
        )
        for column in ("razorpay_order_id", "razorpay_payment_id")
    )

def _refund_status_columns_ready(cursor, include_payment_orders):
    required = {
        ("bookings", "booking_status"): len("No Labour Available"),
        ("bookings", "payment_status"): len("Refund Pending"),
    }
    if include_payment_orders:
        required[("payment_orders", "status")] = len("refund_pending")
    cursor.execute(
        "SELECT TABLE_NAME, COLUMN_NAME, COLUMN_TYPE FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA=DATABASE() AND ("
        + " OR ".join("(TABLE_NAME=%s AND COLUMN_NAME=%s)" for _ in required)
        + ")",
        tuple(value for pair in required for value in pair),
    )
    actual = {
        (row["TABLE_NAME"], row["COLUMN_NAME"]): (row["COLUMN_TYPE"] or "").lower()
        for row in cursor.fetchall()
    }
    for column, min_length in required.items():
        column_type = actual.get(column, "")
        if not column_type.startswith("varchar("):
            return False
        try:
            length = int(column_type.split("(", 1)[1].split(")", 1)[0])
        except (ValueError, IndexError):
            return False
        if length < min_length:
            return False
    return True


def _create_razorpay_order(user_id, purpose, amount_paise, booking_id=None):
    if isinstance(amount_paise, bool) or not isinstance(amount_paise, int) or amount_paise <= 0:
        return None, "Invalid payment amount."

    if purpose not in VALID_PAYMENT_PURPOSES:
        return None, "Unsupported payment purpose."

    # Initial platform fee is no longer accepted.
    if purpose == "platform_fee":
        return None, "Initial booking payment is not required."

    if purpose == "wallet_topup":
        if booking_id is not None:
            return None, "Unsupported booking payment purpose."
        if amount_paise < WALLET_TOPUP_MIN_PAISE:
            return None, "Minimum wallet top-up is ₹10."
        if amount_paise > WALLET_TOPUP_MAX_PAISE:
            return None, "Maximum wallet top-up is ₹10,000."
    elif booking_id is None:
        return None, "Booking ID is required for this payment purpose."

    if not _razorpay_credentials_configured():
        return None, "Razorpay credentials are not configured."

    db = get_db()
    cursor = db.cursor()

    try:
        if not _payment_ledger_ready(cursor):
            return None, "Payment ledger is missing or not transaction-safe."

        db.begin()

        if booking_id is not None:
            if purpose == "visiting_charge":
                cursor.execute(
                    "SELECT booking_status, visiting_charge, visiting_charge_paid "
                    "FROM bookings WHERE id=%s AND customer_id=%s FOR UPDATE",
                    (booking_id, user_id),
                )
                booking = cursor.fetchone()
                payable = (
                    booking
                    and booking["booking_status"] == "Accepted"
                    and not booking["visiting_charge_paid"]
                    and _matches_booking_amount_paise(
                        booking["visiting_charge"], amount_paise
                    )
                )

            elif purpose == "final_work":
                cursor.execute(
                    "SELECT booking_status, estimate_amount, work_cost_paid "
                    "FROM bookings WHERE id=%s AND customer_id=%s FOR UPDATE",
                    (booking_id, user_id),
                )
                booking = cursor.fetchone()
                payable = (
                    booking
                    and booking["booking_status"] == "Work In Progress"
                    and not booking["work_cost_paid"]
                    and _matches_booking_amount_paise(
                        booking["estimate_amount"], amount_paise
                    )
                )

            else:
                db.rollback()
                return None, "Unsupported booking payment purpose."

            if not payable:
                db.rollback()
                return None, "Booking is no longer payable at this amount."

        cursor.execute(
            "SELECT id FROM users WHERE id=%s FOR UPDATE",
            (user_id,),
        )
        if not cursor.fetchone():
            db.rollback()
            return None, "Payment account was not found."

        cursor.execute(
            "SELECT razorpay_order_id, amount_paise, currency "
            "FROM payment_orders "
            "WHERE user_id=%s AND booking_id <=> %s "
            "AND purpose=%s AND status='created' "
            "ORDER BY id DESC LIMIT 1 FOR UPDATE",
            (user_id, booking_id, purpose),
        )

        pending = cursor.fetchone()

        if pending:
            if (
                int(pending["amount_paise"]) != amount_paise
                or pending["currency"] != "INR"
            ):
                db.rollback()
                return None, "A pending payment order exists with a different amount."

            db.rollback()
            return {
                "id": pending["razorpay_order_id"],
                "amount": amount_paise,
                "currency": "INR",
            }, None

        receipt = "lm-" + uuid.uuid4().hex[:32]

        order = client.order.create(data={
            "amount": amount_paise,
            "currency": "INR",
            "payment_capture": 1,
            "receipt": receipt,
            "notes": {
                "purpose": purpose,
                "user_id": str(user_id),
                "booking_id": str(booking_id or ""),
            },
        })

        cursor.execute(
            "INSERT INTO payment_orders "
            "(razorpay_order_id, user_id, booking_id, purpose, "
            "amount_paise, currency, status) "
            "VALUES (%s, %s, %s, %s, %s, 'INR', 'created')",
            (order["id"], user_id, booking_id, purpose, amount_paise),
        )

        db.commit()

        return {
            "id": order["id"],
            "amount": amount_paise,
            "currency": "INR",
        }, None

    except Exception:
        db.rollback()
        app.logger.exception("Razorpay order creation or persistence failed")
        return None, "Payment order could not be created."

    finally:
        cursor.close()

def _fetch_verified_razorpay_payment(payload):
    if not _razorpay_signature_verified(payload):
        return None
    try:
        order_id = payload["razorpay_order_id"]
        payment_id = payload["razorpay_payment_id"]
        order = client.order.fetch(order_id)
        payment = client.payment.fetch(payment_id)
        if (
            str(payment.get("order_id")) != str(order_id)
            or str(order.get("id")) != str(order_id)
            or int(payment.get("amount", -1)) != int(order.get("amount", -2))
            or payment.get("currency") != order.get("currency")
            or payment.get("status") != "captured"
        ):
            return None
        return order, payment
    except Exception:
        app.logger.warning("Razorpay payment details could not be verified")
        return None

def _apply_verified_payment(payload, user_id, purpose, booking_id=None):
    provider_details = _fetch_verified_razorpay_payment(payload)
    if not provider_details:
        return False, "Payment verification failed."
    order, payment = provider_details

    db = get_db()
    cursor = db.cursor()
    dispatch_booking = None
    try:
        if not _payment_ledger_ready(cursor):
            return False, "Payment ledger is missing or not transaction-safe."

        db.begin()
        cursor.execute(
            "SELECT * FROM payment_orders WHERE razorpay_order_id=%s FOR UPDATE",
            (payload["razorpay_order_id"],),
        )
        payment_order = cursor.fetchone()
        if (
            not payment_order
            or str(payment_order["user_id"]) != str(user_id)
            or payment_order["purpose"] != purpose
            or (booking_id is not None and str(payment_order["booking_id"]) != str(booking_id))
            or int(payment_order["amount_paise"]) != int(payment.get("amount", -1))
            or payment_order["currency"] != payment.get("currency")
        ):
            db.rollback()
            return False, "Payment does not match the stored order."

        if payment_order["status"] == "captured":
            db.rollback()
            if str(payment_order["razorpay_payment_id"]) == str(payment["id"]):
                return True, "Payment already processed."
            return False, "Order has already been processed."
        if payment_order["status"] != "created":
            db.rollback()
            return False, "Payment order is not payable."

        amount = Decimal(int(payment_order["amount_paise"])) / Decimal("100")
        if purpose == "wallet_topup":
            cursor.execute(
                "UPDATE users SET wallet_balance=COALESCE(wallet_balance, 0)+%s WHERE id=%s",
                (amount, user_id),
            )
            if cursor.rowcount != 1:
                raise RuntimeError("Wallet owner not found")
            cursor.execute(
                "INSERT INTO transactions (user_id, type, amount, description) "
                "VALUES (%s, 'credit', %s, %s)",
                (user_id, amount, "Razorpay wallet top-up " + str(payment["id"])),
            )
        elif purpose == "platform_fee":
            cursor.execute(
                "UPDATE bookings SET booking_status='Searching for Labour', payment_status='Paid' "
                "WHERE id=%s AND customer_id=%s AND booking_status='Pending Payment'",
                (booking_id, user_id),
            )
            if cursor.rowcount != 1:
                raise RuntimeError("Booking is no longer payable")
            cursor.execute(
                "INSERT INTO transactions (user_id, type, amount, description) "
                "VALUES (%s, 'debit', %s, %s)",
                (user_id, amount, "Platform fee for Booking #" + str(booking_id)),
            )
            dispatch_booking = booking_id
        elif purpose == "visiting_charge":
            cursor.execute(
                "SELECT labour_id, visiting_charge FROM bookings "
                "WHERE id=%s AND customer_id=%s AND booking_status='Accepted' "
                "AND COALESCE(visiting_charge_paid, 0)=0 FOR UPDATE",
                (booking_id, user_id),
            )
            booking = cursor.fetchone()
            if not booking or int(_money_amount(booking["visiting_charge"]) * 100) != int(payment_order["amount_paise"]):
                raise RuntimeError("Booking visiting charge no longer matches the order")
            settings = get_settings()
            rate = _commission_fraction(settings.get("commission_percent", 15))
            platform_part = (amount * rate).quantize(Decimal("0.01"))
            labour_part = amount - platform_part
            cursor.execute(
                "UPDATE bookings SET visiting_charge_paid=1, "
                "platform_commission=COALESCE(platform_commission,0)+%s, "
                "labour_earnings=COALESCE(labour_earnings,0)+%s, "
                "booking_status='Inspection Started' WHERE id=%s AND customer_id=%s "
                "AND booking_status='Accepted' AND COALESCE(visiting_charge_paid,0)=0",
                (platform_part, labour_part, booking_id, user_id),
            )
            if cursor.rowcount != 1:
                raise RuntimeError("Booking visiting charge was already processed")
            cursor.execute(
                "UPDATE users SET pending_payout=COALESCE(pending_payout,0)+%s, "
                "total_earnings=COALESCE(total_earnings,0)+%s WHERE id=%s",
                (labour_part, labour_part, booking["labour_id"]),
            )
            if cursor.rowcount != 1:
                raise RuntimeError("Labour account not found")
            cursor.execute(
                "INSERT INTO labour_wallet_transactions "
                "(labour_id, booking_id, amount, transaction_type, payment_status) "
                "VALUES (%s, %s, %s, 'earning', 'Pending')",
                (booking["labour_id"], booking_id, labour_part),
            )
            cursor.execute(
                "INSERT INTO transactions (user_id, type, amount, description) "
                "VALUES (%s, 'debit', %s, %s)",
                (user_id, amount, "Visiting charge for Booking #" + str(booking_id)),
            )
            cursor.execute(
                "INSERT INTO transactions (user_id, type, amount, description) "
                "VALUES (%s, 'credit', %s, %s)",
                (booking["labour_id"], labour_part, "Visiting earnings for Booking #" + str(booking_id)),
            )
        elif purpose == "final_work":
            cursor.execute(
                "SELECT labour_id, estimate_amount FROM bookings "
                "WHERE id=%s AND customer_id=%s AND booking_status='Work In Progress' "
                "AND COALESCE(work_cost_paid,0)=0 FOR UPDATE",
                (booking_id, user_id),
            )
            booking = cursor.fetchone()
            if not booking or int(_money_amount(booking["estimate_amount"]) * 100) != int(payment_order["amount_paise"]):
                raise RuntimeError("Booking final amount no longer matches the order")
            settings = get_settings()
            try:
                rate = _commission_fraction(settings.get("commission_percent", 15))
            except (InvalidOperation, ValueError, TypeError) as exc:
                raise RuntimeError("Invalid commission configuration") from exc
            platform_part = (amount * rate).quantize(Decimal("0.01"))
            labour_part = amount - platform_part
            cursor.execute(
                "UPDATE bookings SET booking_status='Completed', work_cost_paid=1, final_work_cost=%s, "
                "platform_commission=COALESCE(platform_commission,0)+%s, "
                "labour_earnings=COALESCE(labour_earnings,0)+%s "
                "WHERE id=%s AND customer_id=%s AND booking_status='Work In Progress' "
                "AND COALESCE(work_cost_paid,0)=0",
                (amount, platform_part, labour_part, booking_id, user_id),
            )
            if cursor.rowcount != 1:
                raise RuntimeError("Booking final payment was already processed")
            cursor.execute(
                "UPDATE users SET pending_payout=COALESCE(pending_payout,0)+%s, "
                "total_earnings=COALESCE(total_earnings,0)+%s, available=1, "
                "total_jobs=COALESCE(total_jobs,0)+1 WHERE id=%s",
                (labour_part, labour_part, booking["labour_id"]),
            )
            if cursor.rowcount != 1:
                raise RuntimeError("Labour account not found")
            cursor.execute(
                "INSERT INTO labour_wallet_transactions "
                "(labour_id, booking_id, amount, transaction_type, payment_status) "
                "VALUES (%s, %s, %s, 'earning', 'Pending')",
                (booking["labour_id"], booking_id, labour_part),
            )
            cursor.execute(
                "INSERT INTO transactions (user_id, type, amount, description) "
                "VALUES (%s, 'debit', %s, %s)",
                (user_id, amount, "Final payment for Booking #" + str(booking_id)),
            )
            cursor.execute(
                "INSERT INTO transactions (user_id, type, amount, description) "
                "VALUES (%s, 'credit', %s, %s)",
                (booking["labour_id"], labour_part, "Work earnings for Booking #" + str(booking_id)),
            )
        else:
            db.rollback()
            return False, "Unsupported payment purpose."

        cursor.execute(
            "UPDATE payment_orders SET razorpay_payment_id=%s, status='captured' "
            "WHERE id=%s AND status='created' AND razorpay_payment_id IS NULL",
            (payment["id"], payment_order["id"]),
        )
        if cursor.rowcount != 1:
            raise RuntimeError("Payment order was already processed")
        db.commit()
    except Exception:
        db.rollback()
        app.logger.exception("Verified payment could not be applied")
        return False, "Payment could not be applied; contact support for reconciliation."
    finally:
        cursor.close()

    if dispatch_booking is not None:
        _dispatch_or_refund_unmatched_platform_fee(dispatch_booking)
    return True, "Payment verified."

def get_settings():
    cursor = get_db().cursor()
    try:
        cursor.execute("SELECT setting_key, setting_value FROM settings")
        rows = cursor.fetchall()
        return {r['setting_key']: r['setting_value'] for r in rows}
    finally:
        cursor.close()

# ---------------- HOME ----------------
@app.route("/")
def home():
    return render_template("index.html")

# ---------------- REGISTER ----------------
@app.route("/register", methods=["GET", "POST"])
def register():
    _require_local_demo_otp_request()
    if request.method == "POST":
        _require_csrf_token()
        saved_uploads = []
        try:
            name = request.form.get("name")
            mobile = request.form.get("mobile", "").strip()
            password = request.form.get("password")
            role = request.form.get("role", "").strip().lower()

            if not name or not mobile or not password or not role:
                return render_template("register.html", error="Please fill all required fields", CATEGORIES=CATEGORIES)
            if not _is_valid_mobile(mobile):
                return render_template(
                    "register.html",
                    error="Enter a valid 10-digit mobile number.",
                    CATEGORIES=CATEGORIES,
                )
            if role not in {"customer", "labour"}:
                return render_template(
                    "register.html",
                    error="Choose a valid account type.",
                    CATEGORIES=CATEGORIES,
                )
            db = get_db()
            cursor = db.cursor()
            cursor.execute("SELECT id FROM users WHERE mobile=%s", (mobile,))
            if cursor.fetchone():
                cursor.close()
                return render_template("register.html", error="Mobile number already registered", CATEGORIES=CATEGORIES)
            cursor.close()

            # Handle extra fields for labour
            category = request.form.get("category") if role == "labour" else None
            city = request.form.get("city") if role == "labour" else None
            area = request.form.get("area") if role == "labour" else None
            aadhaar_number = request.form.get("aadhaar_number")
            id_proof_type = request.form.get("id_proof_type") if role == "labour" else None
            if role == "labour" and id_proof_type not in {
                "Aadhaar", "PAN", "Driving License"
            }:
                return render_template(
                    "register.html",
                    error="Choose a valid identity document type.",
                    CATEGORIES=CATEGORIES,
                )

            # Handle payout details
            upi_id = request.form.get("upi_id") if role == "labour" else None
            bank_acc_no = request.form.get("bank_acc_no") if role == "labour" else None
            ifsc_code = request.form.get("ifsc_code") if role == "labour" else None
            acc_holder_name = name if role == "labour" else None # Default to name
            phonepe_gpay_no = mobile if role == "labour" else None # Default to mobile

            passbook_photo = None
            profile_photo = None
            id_proof_image = None
            aadhaar_front = None
            aadhaar_back = None
            address_proof = None
            if role == "labour":
                def save_file(file, prefix):
                    filename = _store_uploaded_image(file, prefix)
                    if filename:
                        saved_uploads.append(filename)
                    return filename

                profile_photo = save_file(request.files.get("profile_photo"), "profile")
                id_proof_image = save_file(request.files.get("id_proof_image"), "id")
                aadhaar_front = save_file(request.files.get("aadhaar_front"), "front")
                aadhaar_back = save_file(request.files.get("aadhaar_back"), "back")
                address_proof = save_file(request.files.get("address_proof"), "addr")
                passbook_photo = save_file(request.files.get("passbook_photo"), "pass")

            otp = generate_otp()
            challenge_id = secrets.token_urlsafe(32)
            expiry_at = datetime.utcnow() + timedelta(minutes=5)
            expiry = expiry_at.strftime("%Y-%m-%d %H:%M:%S")

            registration_data = {
                'name': name,
                'mobile': mobile,
                'password': generate_password_hash(password),
                'role': role,
                'category': category,
                'city': city,
                'area': area,
                'aadhaar_number': aadhaar_number,
                'id_proof_type': id_proof_type,
                'profile_photo': profile_photo,
                'id_proof_image': id_proof_image,
                'aadhaar_front': aadhaar_front,
                'aadhaar_back': aadhaar_back,
                'address_proof': address_proof,
                'upi_id': upi_id,
                'bank_acc_no': bank_acc_no,
                'ifsc_code': ifsc_code,
                'acc_holder_name': acc_holder_name,
                'phonepe_gpay_no': phonepe_gpay_no,
                'passbook_photo': passbook_photo,
                'otp_digest': _otp_digest(otp, mobile, "registration"),
                'expiry': expiry,
                'otp_challenge_id': challenge_id,
            }
            if DEMO_OTP_MODE and FLASK_ENV == "development":
                # Registration state is AES-GCM encrypted before it is placed
                # in the session; keep the OTP out of logs and API responses.
                registration_data['demo_otp'] = otp
            session.pop("reg_data", None)
            session["reg_data_encrypted"] = _encrypt_registration_data(registration_data)

            allowed, limit_reason = _reserve_otp_send(
                mobile,
                "registration",
                expiry_at,
                challenge_id=challenge_id,
            )
            if not allowed:
                for filename in saved_uploads:
                    os.remove(os.path.join(app.config["UPLOAD_FOLDER"], filename))
                session.pop("reg_data_encrypted", None)
                message = (
                    "Too many verification requests. Please try again later."
                    if limit_reason != "unavailable"
                    else "Verification is temporarily unavailable. Please try again later."
                )
                return render_template(
                    "register.html", error=message, CATEGORIES=CATEGORIES
                )

            if not (DEMO_OTP_MODE and FLASK_ENV == "development") and not send_otp_sms(mobile, otp):
                for filename in saved_uploads:
                    os.remove(os.path.join(app.config["UPLOAD_FOLDER"], filename))
                session.pop("reg_data_encrypted", None)
                return render_template(
                    "register.html",
                    error="We could not send the verification code. Please try again later.",
                    CATEGORIES=CATEGORIES,
                )
            return redirect(url_for("verify_register_otp"))

        except ValueError as e:
            for filename in saved_uploads:
                try:
                    os.remove(os.path.join(app.config["UPLOAD_FOLDER"], filename))
                except OSError:
                    app.logger.warning("Could not remove an abandoned registration upload.")
            return render_template("register.html", error=str(e), CATEGORIES=CATEGORIES)
        except Exception:
            for filename in saved_uploads:
                try:
                    os.remove(os.path.join(app.config["UPLOAD_FOLDER"], filename))
                except OSError:
                    app.logger.warning("Could not remove an abandoned registration upload.")
            app.logger.exception("Registration could not be completed.")
            return render_template(
                "register.html",
                error="An error occurred while creating your account. Please try again.",
                CATEGORIES=CATEGORIES,
            )

    return render_template("register.html", CATEGORIES=CATEGORIES)

@app.route("/verify-register-otp", methods=["GET", "POST"])
def verify_register_otp():
    _require_local_demo_otp_request()
    if request.method == "POST":
        _require_csrf_token()
    reg_data = _decrypt_registration_data(session.get("reg_data_encrypted"))
    if not reg_data:
        session.pop("reg_data_encrypted", None)
        return redirect(url_for("register"))
    if not reg_data.get("otp_digest"):
        session.pop("reg_data_encrypted", None)
        return redirect(url_for("register"))

    if request.method == "POST":
        otp_entered = request.form.get("otp")
        now = datetime.utcnow()
        try:
            expiry = datetime.strptime(reg_data["expiry"], "%Y-%m-%d %H:%M:%S")
        except (KeyError, TypeError, ValueError):
            expiry = None
        challenge_id = reg_data.get("otp_challenge_id")
        if not expiry or now > expiry or not challenge_id:
            session.pop("reg_data_encrypted", None)
            return render_template("verify_otp.html", action="register", mobile=reg_data['mobile'], error="OTP Expired. Please register again.")

        db = get_db()
        cursor = db.cursor()
        try:
            db.begin()
            challenge = _lock_registration_otp_challenge(
                cursor, reg_data["mobile"], challenge_id
            )
            if (
                not challenge
                or not challenge.get("challenge_expires_at")
                or now >= challenge["challenge_expires_at"]
                or challenge.get("consumed")
            ):
                db.rollback()
                session.pop("reg_data_encrypted", None)
                return render_template(
                    "verify_otp.html",
                    action="register",
                    mobile=reg_data["mobile"],
                    error="OTP expired or no longer valid. Please register again.",
                )

            attempts = int(challenge.get("failed_attempts") or 0)
            if attempts >= OTP_MAX_ATTEMPTS:
                db.rollback()
                session.pop("reg_data_encrypted", None)
                return render_template(
                    "register.html",
                    error="Too many invalid codes. Please register again.",
                    CATEGORIES=CATEGORIES,
                )

            mobile_hash = _otp_rate_limit_digest(
                "mobile", str(reg_data["mobile"]), "registration"
            )
            challenge_hash = _otp_rate_limit_digest(
                "challenge", challenge_id, "registration"
            )
            if not _otp_matches(
                otp_entered,
                reg_data["otp_digest"],
                reg_data["mobile"],
                "registration",
            ):
                cursor.execute(
                    "UPDATE otp_security_limits SET failed_attempts=failed_attempts+1 "
                    "WHERE scope_type='mobile' AND scope_hash=%s AND purpose='registration' "
                    "AND challenge_hash=%s AND failed_attempts < %s "
                    "AND consumed=0 AND challenge_expires_at > %s",
                    (mobile_hash, challenge_hash, OTP_MAX_ATTEMPTS, now),
                )
                if cursor.rowcount != 1:
                    db.rollback()
                    session.pop("reg_data_encrypted", None)
                    return render_template(
                        "verify_otp.html",
                        action="register",
                        mobile=reg_data["mobile"],
                        error="OTP expired or no longer valid. Please register again.",
                    )
                db.commit()
                if attempts + 1 >= OTP_MAX_ATTEMPTS:
                    session.pop("reg_data_encrypted", None)
                    return render_template(
                        "register.html",
                        error="Too many invalid codes. Please register again.",
                        CATEGORIES=CATEGORIES,
                    )
                return render_template(
                    "verify_otp.html",
                    action="register",
                    mobile=reg_data["mobile"],
                    error="Invalid OTP.",
                )

            cursor.execute(
                "UPDATE otp_security_limits SET consumed=1 "
                "WHERE scope_type='mobile' AND scope_hash=%s AND purpose='registration' "
                "AND challenge_hash=%s AND failed_attempts < %s "
                "AND consumed=0 AND challenge_expires_at > %s",
                (mobile_hash, challenge_hash, OTP_MAX_ATTEMPTS, now),
            )
            if cursor.rowcount != 1:
                db.rollback()
                session.pop("reg_data_encrypted", None)
                return render_template(
                    "verify_otp.html",
                    action="register",
                    mobile=reg_data["mobile"],
                    error="OTP expired or no longer valid. Please register again.",
                )

            sql = """
                INSERT INTO users (name, mobile, password, role, category, city, area,
                                 aadhaar_number, id_proof_type, profile_photo, id_proof_image,
                                 aadhaar_front_image, aadhaar_back_image, address_proof_document,
                                 upi_id, bank_acc_no, ifsc_code, acc_holder_name,
                                 phonepe_gpay_no, passbook_photo, verification_status)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """
            v_status = "pending" if reg_data["role"] == "labour" else "approved"
            cursor.execute(
                sql,
                (
                    reg_data["name"], reg_data["mobile"], reg_data["password"],
                    reg_data["role"], reg_data["category"], reg_data["city"],
                    reg_data["area"], reg_data["aadhaar_number"],
                    reg_data["id_proof_type"], reg_data["profile_photo"],
                    reg_data["id_proof_image"], reg_data["aadhaar_front"],
                    reg_data["aadhaar_back"], reg_data["address_proof"],
                    reg_data["upi_id"], reg_data["bank_acc_no"], reg_data["ifsc_code"],
                    reg_data["acc_holder_name"], reg_data["phonepe_gpay_no"],
                    reg_data["passbook_photo"], v_status,
                ),
            )
            db.commit()
            session.pop("reg_data_encrypted", None)
            flash("Registration successful! Please login.", "success")
            return redirect(url_for("login"))
        except IntegrityError:
            db.rollback()
            session.pop("reg_data_encrypted", None)
            return render_template(
                "verify_otp.html",
                action="register",
                mobile=reg_data["mobile"],
                error="Mobile number already registered.",
            )
        except Exception:
            db.rollback()
            app.logger.exception("Registration could not be completed after OTP verification.")
            return render_template(
                "verify_otp.html",
                action="register",
                mobile=reg_data["mobile"],
                error="Registration could not be completed. Please try again.",
            )
        finally:
            cursor.close()

    return render_template("verify_otp.html", action="register", mobile=reg_data['mobile'])

# ---------------- LOGIN ----------------
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        _require_csrf_token()
        login_type = request.form.get("login_type", "password")
        mobile = request.form.get("mobile", "").strip()
        if not _is_valid_mobile(mobile):
            return render_template("login.html", error="Enter a valid 10-digit mobile number.")

        db = get_db()
        cursor = db.cursor()
        cursor.execute("SELECT * FROM users WHERE mobile=%s", (mobile,))
        user = cursor.fetchone()

        if not user:
            cursor.close()
            return render_template("login.html", error="❌ Mobile number not found")
        if user['is_blocked']:
            cursor.close()
            return render_template("login.html", error="❌ Account is blocked")

        if login_type == "password":
            password = request.form.get("password")
            if check_password_hash(user['password'], password):
                selected_language = _login_language(user, session.get("language"))
                _persist_login_language(db, cursor, user["id"], selected_language)
                cursor.close()
                session.clear()
                session["language"] = selected_language
                session["user_id"] = user['id']
                session["name"] = user['name']
                session["role"] = user['role']
                session["credential_fingerprint"] = _credential_fingerprint(user["password"])
                flash(f"Successfully logged in as {user['role'].upper()}", "success")
                if user['role'] == "admin": return redirect(url_for("admin_dashboard"))
                if user['role'] == "labour": return redirect(url_for("labour_dashboard"))
                return redirect(url_for("customer_dashboard"))
            cursor.close()
            return render_template("login.html", error="❌ Invalid password")

        elif login_type == "otp":
            if user["role"] == "admin":
                cursor.close()
                return render_template(
                    "login.html",
                    error="Administrators must sign in with their password.",
                )

            if not _otp_storage_ready(cursor):
                cursor.close()
                return render_template(
                    "login.html",
                    error="OTP verification is unavailable until the database schema is updated.",
                )

            otp = generate_otp()
            otp_digest = _otp_storage_digest(otp, mobile, "login")
            expiry_at = datetime.now() + timedelta(minutes=2)
            expiry = expiry_at.strftime("%Y-%m-%d %H:%M:%S")

            if not otp_digest:
                cursor.close()
                return render_template(
                    "login.html",
                    error="We could not send the verification code. Please try again later.",
                )

            try:
                allowed, limit_reason = _reserve_otp_send(
                    mobile, "login", expiry_at
                )
            except Exception:
                cursor.close()
                app.logger.exception("OTP rate limiting is unavailable; refusing to send.")
                return render_template(
                    "login.html",
                    error="OTP verification is temporarily unavailable.",
                )
            if not allowed:
                cursor.close()
                return render_template(
                    "login.html",
                    error=(
                        "OTP verification is temporarily unavailable."
                        if limit_reason == "unavailable"
                        else "Too many verification requests. Please try again later."
                    ),
                )

            cursor.execute(
                "UPDATE users SET otp_code=%s, otp_expiry=%s, failed_otp_attempts=0 WHERE id=%s",
                (otp_digest, expiry, user['id']),
            )
            db.commit()
            cursor.close()
            if not send_otp_sms(mobile, otp):
                cleanup_cursor = db.cursor()
                cleanup_cursor.execute(
                    "UPDATE users SET otp_code=NULL, otp_expiry=NULL "
                    "WHERE id=%s AND otp_code=%s",
                    (user["id"], otp_digest),
                )
                db.commit()
                cleanup_cursor.close()
                return render_template(
                    "login.html",
                    error="We could not send the verification code. Please try again later.",
                )
            session['login_mobile'] = mobile
            return redirect(url_for("verify_login_otp"))

    return render_template("login.html")

@app.route("/verify-login-otp", methods=["GET", "POST"])
def verify_login_otp():
    mobile = session.get('login_mobile')
    if not mobile: return redirect(url_for("login"))

    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT * FROM users WHERE mobile=%s", (mobile,))
    user = cursor.fetchone()

    if request.method == "POST":
        _require_csrf_token()
        if not user:
            cursor.close()
            session.pop('login_mobile', None)
            return redirect(url_for("login"))
        if user.get("is_blocked"):
            cursor.close()
            session.clear()
            return render_template("login.html", error="❌ Account is blocked")
        if not _otp_storage_ready(cursor):
            cursor.close()
            session.pop('login_mobile', None)
            return render_template(
                "login.html",
                error="OTP verification is unavailable until the database schema is updated.",
            )

        otp_entered = request.form.get("otp")
        now = datetime.now()

        if not user['otp_code'] or not user['otp_expiry'] or now > user['otp_expiry']:
            cursor.close()
            session.pop('login_mobile', None)
            return render_template("verify_otp.html", action="login", error="OTP expired. Request a new one.", mobile=mobile)

        if int(user.get("failed_otp_attempts") or 0) >= 3:
            cursor.execute(
                "UPDATE users SET otp_code=NULL, otp_expiry=NULL, failed_otp_attempts=0 WHERE id=%s",
                (user['id'],),
            )
            db.commit()
            cursor.close()
            session.pop('login_mobile', None)
            return render_template("login.html", error="Too many invalid codes. Request a new OTP.")

        if _otp_storage_matches(otp_entered, user['otp_code'], mobile, "login"):
            cursor.execute(
                "UPDATE users SET otp_code=NULL, otp_expiry=NULL, failed_otp_attempts=0 "
                "WHERE id=%s AND otp_code=%s",
                (user['id'], user['otp_code']),
            )
            if cursor.rowcount != 1:
                db.rollback()
                cursor.close()
                session.pop('login_mobile', None)
                return render_template("login.html", error="OTP is no longer valid. Request a new one.")
            db.commit()
            selected_language = _login_language(user, session.get("language"))
            _persist_login_language(db, cursor, user["id"], selected_language)
            cursor.close()

            session.clear()
            session["language"] = selected_language
            session["user_id"] = user['id']
            session["name"] = user['name']
            session["role"] = user['role']
            session["credential_fingerprint"] = _credential_fingerprint(user["password"])
            flash(f"Successfully logged in as {user['role'].upper()}", "success")
            if user['role'] == "admin": return redirect(url_for("admin_dashboard"))
            if user['role'] == "labour": return redirect(url_for("labour_dashboard"))
            return redirect(url_for("customer_dashboard"))

        next_attempts = int(user.get("failed_otp_attempts") or 0) + 1
        if next_attempts >= 3:
            cursor.execute(
                "UPDATE users SET otp_code=NULL, otp_expiry=NULL, failed_otp_attempts=0 WHERE id=%s",
                (user['id'],),
            )
            session.pop('login_mobile', None)
        else:
            cursor.execute(
                "UPDATE users SET failed_otp_attempts=%s WHERE id=%s",
                (next_attempts, user['id']),
            )
        db.commit()
        cursor.close()
        if next_attempts >= 3:
            return render_template("login.html", error="Too many invalid codes. Request a new OTP.")
        return render_template("verify_otp.html", action="login", error="Invalid OTP", mobile=mobile)

    cursor.close()
    return render_template("verify_otp.html", action="login", mobile=mobile)

# ---------------- FORGOT PASSWORD ----------------
@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "POST":
        _require_csrf_token()
        mobile = request.form.get("mobile", "").strip()
        if not _is_valid_mobile(mobile):
            return render_template(
                "forgot_password.html",
                error="Enter a valid 10-digit mobile number.",
            )
        db = get_db()
        cursor = db.cursor()
        cursor.execute("SELECT * FROM users WHERE mobile=%s AND role != 'admin'", (mobile,))
        user = cursor.fetchone()

        if not user:
             cursor.close()
             return render_template("forgot_password.html", error="Mobile number not found")
        if user.get("is_blocked"):
            cursor.close()
            return render_template("forgot_password.html", error="Password recovery is unavailable for this account.")
        if not _otp_storage_ready(cursor):
            cursor.close()
            return render_template(
                "forgot_password.html",
                error="OTP verification is unavailable until the database schema is updated.",
            )

        otp = generate_otp()
        otp_digest = _otp_storage_digest(otp, mobile, "forgot-password")
        expiry_at = datetime.now() + timedelta(minutes=2)
        expiry = expiry_at.strftime("%Y-%m-%d %H:%M:%S")

        if not otp_digest:
            cursor.close()
            return render_template(
                "forgot_password.html",
                error="We could not send the verification code. Please try again later.",
            )

        try:
            allowed, limit_reason = _reserve_otp_send(
                mobile, "forgot-password", expiry_at
            )
        except Exception:
            cursor.close()
            app.logger.exception("OTP rate limiting is unavailable; refusing to send.")
            return render_template(
                "forgot_password.html",
                error="OTP verification is temporarily unavailable.",
            )
        if not allowed:
            cursor.close()
            return render_template(
                "forgot_password.html",
                error=(
                    "OTP verification is temporarily unavailable."
                    if limit_reason == "unavailable"
                    else "Too many verification requests. Please try again later."
                ),
            )

        cursor.execute(
            "UPDATE users SET otp_code=%s, otp_expiry=%s, failed_otp_attempts=0 WHERE id=%s",
            (otp_digest, expiry, user['id']),
        )
        db.commit()
        cursor.close()
        if not send_otp_sms(mobile, otp):
            cleanup_cursor = db.cursor()
            cleanup_cursor.execute(
                "UPDATE users SET otp_code=NULL, otp_expiry=NULL "
                "WHERE id=%s AND otp_code=%s",
                (user["id"], otp_digest),
            )
            db.commit()
            cleanup_cursor.close()
            return render_template(
                "forgot_password.html",
                error="We could not send the verification code. Please try again later.",
            )

        session['forgot_mobile'] = mobile
        return redirect(url_for("verify_forgot_otp"))

    return render_template("forgot_password.html")

@app.route("/verify-forgot-otp", methods=["GET", "POST"])
def verify_forgot_otp():
    mobile = session.get('forgot_mobile')
    if not mobile: return redirect(url_for("login"))

    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT * FROM users WHERE mobile=%s", (mobile,))
    user = cursor.fetchone()

    if request.method == "POST":
        _require_csrf_token()
        if not user:
            cursor.close()
            session.pop('forgot_mobile', None)
            return redirect(url_for("login"))
        if user.get("is_blocked"):
            cursor.close()
            session.clear()
            return render_template("login.html", error="❌ Account is blocked")
        if not _otp_storage_ready(cursor):
            cursor.close()
            session.pop('forgot_mobile', None)
            return render_template(
                "forgot_password.html",
                error="OTP verification is unavailable until the database schema is updated.",
            )

        otp_entered = request.form.get("otp")
        now = datetime.now()

        if not user['otp_code'] or not user['otp_expiry'] or now > user['otp_expiry']:
            cursor.close()
            session.pop('forgot_mobile', None)
            return render_template("verify_otp.html", action="forgot", error="OTP expired. Request a new one.", mobile=mobile)

        if int(user.get("failed_otp_attempts") or 0) >= 3:
            cursor.execute(
                "UPDATE users SET otp_code=NULL, otp_expiry=NULL, failed_otp_attempts=0 WHERE id=%s",
                (user['id'],),
            )
            db.commit()
            cursor.close()
            session.pop('forgot_mobile', None)
            return render_template("forgot_password.html", error="Too many invalid codes. Request a new OTP.")

        if _otp_storage_matches(otp_entered, user['otp_code'], mobile, "forgot-password"):
            reset_token = secrets.token_urlsafe(32)
            reset_digest = _opaque_storage_digest(
                reset_token, mobile, "password-reset-session"
            )
            reset_expiry = (
                datetime.now() + timedelta(minutes=5)
            ).strftime("%Y-%m-%d %H:%M:%S")
            if not reset_digest:
                cursor.close()
                session.pop('forgot_mobile', None)
                return render_template(
                    "forgot_password.html",
                    error="Password reset is temporarily unavailable.",
                )
            cursor.execute(
                "UPDATE users SET otp_code=%s, otp_expiry=%s, failed_otp_attempts=0 "
                "WHERE id=%s AND otp_code=%s",
                (reset_digest, reset_expiry, user['id'], user['otp_code']),
            )
            if cursor.rowcount != 1:
                db.rollback()
                cursor.close()
                session.pop('forgot_mobile', None)
                return redirect(url_for("forgot_password"))
            db.commit()
            cursor.close()
            session['reset_mobile'] = mobile
            session['reset_token'] = reset_token
            session.pop('forgot_mobile', None)
            return redirect(url_for("reset_password"))

        next_attempts = int(user.get("failed_otp_attempts") or 0) + 1
        if next_attempts >= 3:
            cursor.execute(
                "UPDATE users SET otp_code=NULL, otp_expiry=NULL, failed_otp_attempts=0 WHERE id=%s",
                (user['id'],),
            )
            session.pop('forgot_mobile', None)
        else:
            cursor.execute(
                "UPDATE users SET failed_otp_attempts=%s WHERE id=%s",
                (next_attempts, user['id']),
            )
        db.commit()
        cursor.close()
        if next_attempts >= 3:
            return render_template("forgot_password.html", error="Too many invalid codes. Request a new OTP.")
        return render_template("verify_otp.html", action="forgot", error="Invalid OTP", mobile=mobile)

    cursor.close()
    return render_template("verify_otp.html", action="forgot", mobile=mobile)

@app.route("/reset-password", methods=["GET", "POST"])
def reset_password():
    mobile = session.get('reset_mobile')
    reset_token = session.get("reset_token")
    if not mobile or not isinstance(reset_token, str):
        session.pop("reset_mobile", None)
        session.pop("reset_token", None)
        return redirect(url_for("login"))

    if request.method == "POST":
        _require_csrf_token()
        password = request.form.get("password")
        if not password or len(password) < 6:
            return render_template("reset_password.html", error="Password must be at least 6 characters.")
        hashed = generate_password_hash(password)
        reset_digest = _opaque_storage_digest(
            reset_token, mobile, "password-reset-session"
        )
        if not reset_digest:
            session.clear()
            return redirect(url_for("login"))

        db = get_db()
        cursor = db.cursor()
        try:
            if not _otp_storage_ready(cursor):
                session.clear()
                return render_template(
                    "reset_password.html",
                    error="Password reset is unavailable until the database schema is updated.",
                )
            db.begin()
            cursor.execute(
                "SELECT id, otp_code, otp_expiry FROM users "
                "WHERE mobile=%s AND role != 'admin' AND COALESCE(is_blocked,0)=0 "
                "FOR UPDATE",
                (mobile,),
            )
            user = cursor.fetchone()
            if (
                not user
                or not user.get("otp_expiry")
                or datetime.now() > user["otp_expiry"]
                or not _opaque_storage_matches(
                    reset_token,
                    user.get("otp_code"),
                    mobile,
                    "password-reset-session",
                )
            ):
                db.rollback()
                session.clear()
                return redirect(url_for("login"))
            cursor.execute(
                "UPDATE users SET password=%s, otp_code=NULL, otp_expiry=NULL, "
                "failed_otp_attempts=0 WHERE id=%s AND otp_code=%s "
                "AND role != 'admin' AND COALESCE(is_blocked,0)=0",
                (hashed, user["id"], reset_digest),
            )
            if cursor.rowcount != 1:
                db.rollback()
                session.clear()
                return redirect(url_for("login"))
            db.commit()
        except Exception:
            db.rollback()
            app.logger.exception("Password reset could not be completed.")
            flash("Password reset could not be completed. Please try again.", "danger")
            return render_template("reset_password.html", error="Password reset could not be completed.")
        finally:
            cursor.close()
        session.clear()
        return redirect(url_for("login"))

    return render_template("reset_password.html")

# ---------------- ADMIN LOGIN ----------------
@app.route("/admin-login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        _require_csrf_token()
        email = request.form.get("email")
        password = request.form.get("password")

        if not email or not password:
            return render_template("admin_login.html", error="❌ Email and password are required")

        db = get_db()
        cursor = db.cursor()

        try:
            cursor.execute("SELECT * FROM users WHERE email=%s AND role='admin'", (email,))
            admin = cursor.fetchone()

            if not admin:
                return render_template("admin_login.html", error="❌ Invalid admin credentials (User not found)")
            if admin.get("is_blocked"):
                return render_template("admin_login.html", error="❌ Invalid admin credentials")

            if check_password_hash(admin['password'], password):
                selected_language = _login_language(admin, session.get("language"))
                _persist_login_language(db, cursor, admin["id"], selected_language)
                session.clear()
                session["language"] = selected_language
                session["user_id"] = admin['id']
                session["name"] = admin['name']
                session["role"] = admin['role']
                session["credential_fingerprint"] = _credential_fingerprint(admin["password"])
                flash("Successfully logged in as ADMIN", "success")
                return redirect(url_for("admin_dashboard"))
            else:
                return render_template("admin_login.html", error="❌ Invalid admin credentials (Wrong password)")

        except Exception:
            app.logger.error("Administrator authentication failed due to a backend error.")
            return render_template("admin_login.html", error="Administrator sign-in failed. Please try again.")
        finally:
            cursor.close()

    return render_template("admin_login.html")

# ---------------- CUSTOMER DASHBOARD ----------------
@app.route("/customer/dashboard")
def customer_dashboard():
    if session.get("role") != "customer":
        return redirect(url_for("login"))

    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT * FROM users WHERE id=%s", (session["user_id"],))
    user_data = cursor.fetchone()
    cursor.execute(
        "SELECT id, category, service_type, booking_status FROM bookings "
        "WHERE customer_id=%s AND booking_status IN "
        "('Searching for Labour','Accepted','Inspection Started','Estimate Sent',"
        "'Work Approved','Work In Progress') ORDER BY id DESC LIMIT 20",
        (session["user_id"],),
    )
    sos_bookings = cursor.fetchall()
    cursor.close()

    return render_template("customer_dashboard.html",
                           name=session["name"],
                           wallet_balance=float(user_data['wallet_balance'] or 0),
                           user=user_data,
                           CATEGORIES=CATEGORIES,
                           AREAS=AREAS,
                           ELECTRICIAN_SERVICES=ELECTRICIAN_SERVICES,
                           sos_bookings=sos_bookings)


EMERGENCY_ALERT_STATUSES = ("Active", "Acknowledged", "Resolved")


def _parse_emergency_location(data):
    latitude = data.get("latitude")
    longitude = data.get("longitude")
    accuracy = data.get("accuracy")
    if latitude is None and longitude is None:
        if accuracy is not None:
            raise ValueError("Location accuracy requires coordinates.")
        return None, None, None
    if latitude is None or longitude is None:
        raise ValueError("Both location coordinates are required.")
    if isinstance(latitude, bool) or isinstance(longitude, bool):
        raise ValueError("Invalid location coordinates.")
    try:
        latitude = float(latitude)
        longitude = float(longitude)
    except (TypeError, ValueError):
        raise ValueError("Invalid location coordinates.") from None
    if (
        not math.isfinite(latitude)
        or not math.isfinite(longitude)
        or not -90 <= latitude <= 90
        or not -180 <= longitude <= 180
    ):
        raise ValueError("Invalid location coordinates.")

    if accuracy is not None:
        if isinstance(accuracy, bool):
            raise ValueError("Invalid location accuracy.")
        try:
            accuracy = float(accuracy)
        except (TypeError, ValueError):
            raise ValueError("Invalid location accuracy.") from None
        if not math.isfinite(accuracy) or not 0 <= accuracy <= 100000:
            raise ValueError("Invalid location accuracy.")
    return latitude, longitude, accuracy


def _emergency_alert_payload(row, history=None):
    payload = dict(row)
    for field in ("created_at", "updated_at", "location_captured_at", "acknowledged_at", "resolved_at"):
        value = payload.get(field)
        if hasattr(value, "isoformat"):
            payload[field] = value.isoformat(sep=" ")
    for field in ("latitude", "longitude", "location_accuracy_m"):
        if payload.get(field) is not None:
            payload[field] = float(payload[field])
    payload["history"] = history or []
    return payload


def _fetch_emergency_alerts(cursor, limit=100):
    cursor.execute(
        "SELECT ea.id, ea.user_id, ea.user_role, ea.booking_id, ea.latitude, "
        "ea.longitude, ea.location_accuracy_m, ea.location_captured_at, ea.status, "
        "ea.created_at, ea.updated_at, ea.acknowledged_at, ea.acknowledged_by_admin_id, "
        "ea.resolved_at, ea.resolved_by_admin_id, u.name AS user_name, "
        "u.mobile AS user_mobile, b.service_type, b.category "
        "FROM emergency_alerts ea LEFT JOIN users u ON u.id=ea.user_id "
        "LEFT JOIN bookings b ON b.id=ea.booking_id "
        "ORDER BY ea.created_at DESC, ea.id DESC LIMIT %s",
        (limit,),
    )
    rows = cursor.fetchall()
    if not rows:
        return []

    alert_ids = [row["id"] for row in rows]
    placeholders = ", ".join(["%s"] * len(alert_ids))
    cursor.execute(
        "SELECT alert_id, from_status, to_status, changed_by_user_id, "
        "changed_by_role, changed_at FROM emergency_alert_status_history "
        "WHERE alert_id IN (" + placeholders + ") ORDER BY id ASC",
        tuple(alert_ids),
    )
    history_by_alert = {}
    for event in cursor.fetchall():
        changed_at = event.get("changed_at")
        history_by_alert.setdefault(event["alert_id"], []).append({
            "from_status": event.get("from_status"),
            "to_status": event.get("to_status"),
            "changed_by_user_id": event.get("changed_by_user_id"),
            "changed_by_role": event.get("changed_by_role"),
            "changed_at": changed_at.isoformat(sep=" ") if hasattr(changed_at, "isoformat") else changed_at,
        })
    return [
        _emergency_alert_payload(row, history_by_alert.get(row["id"], []))
        for row in rows
    ]


@app.route("/api/emergency-alerts", methods=["POST"])
def create_emergency_alert():
    user_id = session.get("user_id")
    role = session.get("role")
    if not user_id:
        return jsonify({"error": "Authentication required."}), 401
    if role not in {"customer", "labour"}:
        return jsonify({"error": "Only customers and labour can send SOS alerts."}), 403
    _require_csrf_token()

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Invalid SOS request."}), 400

    try:
        request_token = str(uuid.UUID(str(data.get("request_token", ""))))
        latitude, longitude, accuracy = _parse_emergency_location(data)
    except (ValueError, AttributeError):
        return jsonify({"error": "Invalid SOS request or location."}), 400

    booking_id = data.get("booking_id")
    if booking_id in (None, ""):
        booking_id = None
    else:
        if isinstance(booking_id, bool) or not re.fullmatch(r"[1-9][0-9]{0,9}", str(booking_id)):
            return jsonify({"error": "Invalid booking reference."}), 400
        booking_id = int(booking_id)

    db = get_db()
    cursor = db.cursor()
    try:
        db.begin()
        cursor.execute(
            "SELECT id FROM users WHERE id=%s AND role=%s "
            "AND COALESCE(is_blocked,0)=0 FOR UPDATE",
            (user_id, role),
        )
        if not cursor.fetchone():
            db.rollback()
            return jsonify({"error": "Account is not eligible to send an SOS alert."}), 403

        cursor.execute(
            "SELECT id, status FROM emergency_alerts "
            "WHERE user_id=%s AND request_token=%s LIMIT 1",
            (user_id, request_token),
        )
        prior_request = cursor.fetchone()
        if prior_request:
            db.commit()
            return jsonify({
                "success": True,
                "duplicate": True,
                "alert_id": prior_request["id"],
                "status": prior_request["status"],
            }), 200

        cursor.execute(
            "SELECT id, status FROM emergency_alerts WHERE user_id=%s "
            "AND status IN ('Active','Acknowledged') "
            "ORDER BY id DESC LIMIT 1 FOR UPDATE",
            (user_id,),
        )
        active_alert = cursor.fetchone()
        if active_alert:
            db.rollback()
            return jsonify({
                "error": "You already have an active SOS alert.",
                "alert_id": active_alert["id"],
                "status": active_alert["status"],
            }), 409

        if booking_id is not None:
            if role == "customer":
                cursor.execute(
                    "SELECT id FROM bookings WHERE id=%s AND customer_id=%s",
                    (booking_id, user_id),
                )
            else:
                cursor.execute(
                    "SELECT b.id FROM bookings b WHERE b.id=%s AND "
                    "(b.labour_id=%s OR EXISTS (SELECT 1 FROM labour_requests lr "
                    "WHERE lr.booking_id=b.id AND lr.labour_id=%s AND lr.status='pending'))",
                    (booking_id, user_id, user_id),
                )
            if not cursor.fetchone():
                db.rollback()
                return jsonify({"error": "Booking not found for this account."}), 404

        cursor.execute(
            "INSERT INTO emergency_alerts "
            "(user_id,user_role,booking_id,request_token,latitude,longitude,"
            "location_accuracy_m,location_captured_at,status,created_at,updated_at) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,"
            "IF(%s IS NULL,NULL,CURRENT_TIMESTAMP),'Active',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)",
            (
                user_id, role, booking_id, request_token, latitude, longitude,
                accuracy, latitude,
            ),
        )
        alert_id = cursor.lastrowid
        cursor.execute(
            "INSERT INTO emergency_alert_status_history "
            "(alert_id,from_status,to_status,changed_by_user_id,changed_by_role,changed_at) "
            "VALUES (%s,NULL,'Active',%s,%s,CURRENT_TIMESTAMP)",
            (alert_id, user_id, role),
        )
        db.commit()
        return jsonify({"success": True, "alert_id": alert_id, "status": "Active"}), 201
    except Exception:
        db.rollback()
        app.logger.exception("Emergency alert creation failed.")
        return jsonify({"error": "Could not send the SOS alert. Please call 112 if immediate help is needed."}), 500
    finally:
        cursor.close()

# ===================== ALL INDIA LOCATION API =====================

@app.route("/api/location/reverse_geocode")
def api_reverse_geocode():
    """Reverse-geocode lat/lng to city/state/area using Google Geocoding API (server-side)."""
    lat = request.args.get("lat", type=float)
    lng = request.args.get("lng", type=float)
    if lat is None or lng is None:
        return jsonify({"error": "lat and lng required"}), 400

    # Try Google Geocoding API first (key stays server-side)
    if GOOGLE_MAPS_API_KEY:
        try:
            url = f"https://maps.googleapis.com/maps/api/geocode/json?latlng={lat},{lng}&language=en&key={GOOGLE_MAPS_API_KEY}"
            resp = requests.get(url, timeout=8)
            data = resp.json()
            if data.get("status") == "OK" and data.get("results"):
                city = ""
                state = ""
                area = ""
                for result in data["results"]:
                    for comp in result.get("address_components", []):
                        types = comp.get("types", [])
                        if "locality" in types and not city:
                            city = comp["long_name"]
                        if "administrative_area_level_1" in types and not state:
                            state = comp["long_name"]
                        if ("sublocality_level_1" in types or "sublocality" in types) and not area:
                            area = comp["long_name"]
                        if "neighborhood" in types and not area:
                            area = comp["long_name"]
                if city:
                    return jsonify({"city": city, "state": state, "area": area, "lat": lat, "lng": lng, "source": "google"})
        except Exception:
            app.logger.warning("Google Geocoding lookup failed.")

    # Fallback: nearest city from local JSON
    try:
        json_path = os.path.join(app.static_folder, "data", "india_cities.json")
        with open(json_path, "r", encoding="utf-8") as f:
            cities = json.load(f)
        best = None
        best_dist = float("inf")
        for c in cities:
            d = (c["lat"] - lat) ** 2 + (c["lng"] - lng) ** 2
            if d < best_dist:
                best_dist = d
                best = c
        if best:
            return jsonify({"city": best["city"], "state": best["state"], "area": "", "lat": lat, "lng": lng, "source": "local_fallback"})
    except Exception:
        app.logger.warning("Local city lookup failed.")

    return jsonify({"error": "Could not determine location"}), 404


@app.route("/api/location/areas")
def api_location_areas():
    """Return locality/area suggestions for a given city using Google Places API or static mapping."""
    city = request.args.get("city", "").strip()
    if not city:
        return jsonify({"areas": []}), 400

    # Try Google Places Text Search for neighborhoods
    if GOOGLE_MAPS_API_KEY:
        try:
            query = f"localities in {city}, India"
            url = f"https://maps.googleapis.com/maps/api/place/textsearch/json?query={query}&language=en&key={GOOGLE_MAPS_API_KEY}"
            resp = requests.get(url, timeout=8)
            data = resp.json()
            if data.get("status") == "OK":
                areas = []
                for place in data.get("results", [])[:20]:
                    name = place.get("name", "")
                    if name and name != city and len(name) < 60:
                        areas.append(name)
                if areas:
                    return jsonify({"areas": sorted(set(areas)), "city": city})
        except Exception:
            app.logger.warning("Google Places lookup failed.")

    # Fallback: common areas for well-known MP cities
    static_areas = {
        "Indore": ["Vijay Nagar", "Bhawarkua", "MR 10", "Palasia", "Teen Imli", "Aurobindo", "Rajendra Nagar", "Rajwada", "Bhanwarkuan", "Annapurna", "Khajrana", "Sapna Sangeeta", "Saket", "LIG Colony", "MG Road", "Rau", "Mhow", "Pithampur", "Scheme No 54", "Scheme No 78", "AB Road", "Ring Road"],
        "Bhopal": ["MP Nagar", "Arera Colony", "New Market", "Habibganj", "Kolar", "Shahpura", "Hoshangabad Road", "Govindpura", "BHEL", "Bairagarh"],
        "Ujjain": ["Freeganj", "Tower Chowk", "Nanakheda", "Dewas Gate", "Mahakal", "Sethi Nagar"],
        "Gwalior": ["Lashkar", "City Center", "Morar", "Thatipur", "Kampoo"],
        "Jabalpur": ["Wright Town", "Napier Town", "Madan Mahal", "Vijay Nagar", "Adhartal"],
    }
    if city in static_areas:
        return jsonify({"areas": static_areas[city], "city": city})

    return jsonify({"areas": [], "city": city})


@app.route("/api/user/update_city", methods=["POST"])
def api_update_city():
    """Update the logged-in user's city, area, lat, lng."""
    if "user_id" not in session:
        return jsonify({"error": "Login required"}), 401
    _require_csrf_token()

    data = request.get_json(silent=True) or {}
    city = (data.get("city") or "").strip()
    area = (data.get("area") or "").strip()
    lat = data.get("latitude")
    lng = data.get("longitude")

    if not city:
        return jsonify({"error": "City is required"}), 400

    # Sanitize lat/lng
    try:
        lat_val = float(lat) if lat is not None else None
        lng_val = float(lng) if lng is not None else None
        if lat_val is not None and (lat_val < -90 or lat_val > 90):
            lat_val = None
        if lng_val is not None and (lng_val < -180 or lng_val > 180):
            lng_val = None
    except (ValueError, TypeError):
        lat_val = None
        lng_val = None

    db = get_db()
    cursor = db.cursor()
    cursor.execute(
        "UPDATE users SET city=%s, area=%s, latitude=%s, longitude=%s WHERE id=%s",
        (city, area if area else None, lat_val, lng_val, session["user_id"])
    )
    db.commit()
    cursor.close()

    return jsonify({"success": True, "city": city, "area": area})


# ---------------- API: NEARBY LABOUR FOR MAP ----------------
@app.route("/api/nearby_labours")
def nearby_labours():
    if session.get("role") != "customer" or not session.get("user_id"):
        return jsonify({"error": "Customer sign-in is required."}), 401
    cat = request.args.get("category")
    lat = request.args.get("lat", type=float)
    lng = request.args.get("lng", type=float)

    if not lat or not lng:
        return jsonify([])

    db = get_db()
    cursor = db.cursor()
    query = """
        SELECT id, name, mobile, city, area, visiting_charge, latitude, longitude,
  def prepare_booking             category, IFNULL(average_rating, 0) as average_rating, total_jobs,
               IFNULL(total_reviews, 0) as total_reviews, available, profile_photo
        FROM users
        WHERE role='labour' AND verification_status='approved' AND COALESCE(location_sharing_enabled,0)=1
          AND latitude IS NOT NULL AND longitude IS NOT NULL
    """
    params = []
    if cat:
        query += " AND category=%s"
        params.append(cat)

    cursor.execute(query, tuple(params))
    labours = cursor.fetchall()
    for l in labours:
        l['latitude'] = float(l['latitude']) if l['latitude'] is not None else None
        l['longitude'] = float(l['longitude']) if l['longitude'] is not None else None

    return jsonify(labours)

# ---------------- SEND BOOKING ----------------
@app.route("/prepare_booking", methods=["POST"])
def prepare_booking():
    if session.get("role") != "customer": return redirect(url_for("login"))
    _require_csrf_token()

    data = {
        'category': request.form.get("category"),
        'service_type': request.form.get("service_type"),
        'booking_date': request.form.get("booking_date"),
        'lat': request.form.get("customer_latitude"),
        'lng': request.form.get("customer_longitude"),
        'area': request.form.get("area"),
        'booking_type': request.form.get("booking_type"),
        'selected_hours': request.form.get("selected_hours")
    }

    db = get_db()
    cursor = db.cursor()

    # Pricing logic
    settings = get_settings()
    v_charge_setting = float(settings.get('visiting_charge', 129))
    visiting_charge_val = v_charge_setting if data['category'] in VISITING_CHARGE_CATEGORIES else None
    applied_rate = None
    estimate_val = None
    if data['category'] in HOURLY_PRICING:
        p = HOURLY_PRICING[data['category']]
        if data['booking_type'] == "full_day":
            applied_rate = p['full_day']
            estimate_val = p['full_day']
        else:
            applied_rate = p['hourly']
            try:
                hrs = float(data.get('selected_hours') or 1)
                estimate_val = hrs * p['hourly']
            except: estimate_val = 0

    # Strictly validate coordinates (latitude: -90 to 90, longitude: -180 to 180, non-zero)
    lat_val = None
    lng_val = None
    if data['lat'] is not None and str(data['lat']).strip():
        try:
            f_lat = float(str(data['lat']).strip())
            if -90.0 <= f_lat <= 90.0 and f_lat != 0.0:
                lat_val = f_lat
        except (ValueError, TypeError):
            lat_val = None

    if data['lng'] is not None and str(data['lng']).strip():
        try:
            f_lng = float(str(data['lng']).strip())
            if -180.0 <= f_lng <= 180.0 and f_lng != 0.0:
                lng_val = f_lng
        except (ValueError, TypeError):
            lng_val = None

    cursor.execute("""
        INSERT INTO bookings
        (customer_id, category, service_type, visiting_charge, commission, booking_date,
         customer_latitude, customer_longitude, area, booking_status, payment_status, booking_type, selected_hours, applied_rate, estimate_amount)
        VALUES (%s, %s, %s, %s, 0, %s, %s, %s, %s, 'Searching for Labour', 'Pending', %s, %s, %s, %s)
    """, (session["user_id"], data['category'], data['service_type'], visiting_charge_val, data['booking_date'],
          lat_val, lng_val, data['area'],
          data['booking_type'], data['selected_hours'], applied_rate, estimate_val))

    booking_id = cursor.lastrowid

    # Update customer's latest known coordinates in users table if valid
    if lat_val is not None and lng_val is not None:
        try:
            cursor.execute("UPDATE users SET latitude=%s, longitude=%s WHERE id=%s", (lat_val, lng_val, session["user_id"]))
        except Exception:
            pass

    db.commit()
    cursor.close()

    trigger_labour_requests(booking_id)

    return redirect(url_for('booking_status_page', booking_id=booking_id))

@app.route("/payment-success", methods=["POST"])
def payment_success():
    if session.get("role") != "customer" or not session.get("user_id"):
        return jsonify({"error": "Unauthorized"}), 401
    _require_csrf_token()
    booking_id = request.form.get("booking_id") or session.get("paying_booking_id")
    if not booking_id:
        return jsonify({"error": "Booking not found"}), 400
    cursor = get_db().cursor()
    try:
        cursor.execute(
            "SELECT id FROM bookings WHERE id=%s AND customer_id=%s",
            (booking_id, session["user_id"]),
        )
        if not cursor.fetchone():
            return jsonify({"error": "Booking not found"}), 404
    finally:
        cursor.close()
    applied, message = _apply_verified_payment(
        request.form, session["user_id"], "platform_fee", booking_id
    )
    if not applied:
        return jsonify({"error": message}), _payment_error_status(message)
    session.pop("paying_booking_id", None)
    session["last_payment_success"] = True
    return redirect(url_for("booking_status_page", booking_id=booking_id))

@app.route("/initiate_razorpay_payment/<int:booking_id>", methods=["POST"])
def initiate_razorpay_payment(booking_id):
    if session.get("role") != "customer" or not session.get("user_id"):
        return redirect(url_for("login"))
    _require_csrf_token()
    _start_free_booking_search(booking_id, session["user_id"])
    return redirect(url_for("booking_status_page", booking_id=booking_id))

@app.route("/payment-failed")
def payment_failed():
    session.pop('pending_booking', None)
    return render_template("payment_result.html", status="failed")

def trigger_labour_requests(booking_id):
    """Broadcasts a booking request to all nearby available and verified labour workers."""
    db = None
    cursor = None
    try:
        db = get_db()
        cursor = db.cursor()

        cursor.execute(
            "SELECT * FROM bookings WHERE id=%s AND booking_status='Searching for Labour'",
            (booking_id,),
        )
        booking = cursor.fetchone()
        if not booking:
            return None

        c_lat = booking.get('customer_latitude')
        c_lng = booking.get('customer_longitude')
        b_area = (booking.get('area') or '').strip()
        category = (booking.get('category') or '').strip()

        # 1. Primary Matching Strategy: Match by Precise Area OR Proximity (25km)
        # We use IFNULL(latitude, 0) to prevent NULL results from breaking the distance formula
        query = """
            SELECT id, name, area,
              (6371 * acos(LEAST(1.0, GREATEST(-1.0,
                cos(radians(%s)) * cos(radians(IFNULL(latitude, 0))) *
                cos(radians(IFNULL(longitude, 0)) - radians(%s)) +
                sin(radians(%s)) * sin(radians(IFNULL(latitude, 0)))
              )))) AS distance
            FROM users
            WHERE role='labour'
              AND category=%s
              AND available=1
              AND verification_status='approved'
              AND (
                TRIM(LOWER(area)) = TRIM(LOWER(%s))
                OR (COALESCE(location_sharing_enabled,0)=1 AND latitude IS NOT NULL AND longitude IS NOT NULL)
              )
            HAVING (distance IS NOT NULL AND distance <= 25) OR (TRIM(LOWER(area)) = TRIM(LOWER(%s)))
            ORDER BY (TRIM(LOWER(area)) = TRIM(LOWER(%s))) DESC, distance ASC
        """
        params = [
            c_lat if c_lat else 0, c_lng if c_lng else 0, c_lat if c_lat else 0,
            category, b_area, b_area, b_area
        ]

        cursor.execute(query, tuple(params))
        labours = cursor.fetchall()

        # 2. Fallback Expansion: If no local workers, search entire category
        if not labours:
            query_broad = """
                SELECT id, name, area, NULL as distance
                FROM users
                WHERE role='labour'
                  AND category=%s
                  AND available=1
                  AND verification_status='approved'
                LIMIT 20
            """
            cursor.execute(query_broad, (category,))
            labours = cursor.fetchall()

        # 3. Create Requests
        for l in labours:
            cursor.execute("""
                INSERT IGNORE INTO labour_requests (booking_id, labour_id, status)
                VALUES (%s, %s, 'pending')
            """, (booking_id, l['id']))
        db.commit()
        cursor.execute(
            "SELECT COUNT(*) AS count FROM labour_requests "
            "WHERE booking_id=%s AND status='pending'",
            (booking_id,),
        )
        return cursor.fetchone()["count"] > 0
    except Exception:
        if db:
            db.rollback()
        app.logger.exception("Labour request matching failed")
        return None
    finally:
        if cursor:
            cursor.close()

def _list_razorpay_refunds(payment_id):
    refunds = []
    skip = 0
    page_size = 100
    while skip <= 1000:
        page = client.payment.fetch_multiple_refund(
            payment_id,
            {"count": page_size, "skip": skip},
        )
        items = page.get("items") if hasattr(page, "get") else None
        if not isinstance(items, list):
            raise RuntimeError("Razorpay returned an invalid refunds collection.")
        refunds.extend(items)
        if len(items) < page_size:
            return refunds
        skip += page_size
    raise RuntimeError("Refund list exceeds the safe reconciliation limit.")

def _matching_platform_fee_refunds(
    refunds, booking_id, payment_order_id, payment_id, expected_amount_paise
):
    matches = []
    for refund in refunds:
        if not hasattr(refund, "get"):
            continue
        notes = refund.get("notes") or {}
        if not isinstance(notes, dict):
            continue
        try:
            amount = int(refund.get("amount", -1))
        except (TypeError, ValueError):
            continue
        if (
            str(refund.get("payment_id") or "") == str(payment_id)
            and amount == expected_amount_paise
            and str(notes.get("payment_order_id") or "") == str(payment_order_id)
            and str(notes.get("booking_id") or "") == str(booking_id)
            and str(notes.get("purpose") or "") == "platform_fee_no_match"
        ):
            matches.append(refund)
    return matches

def _record_platform_fee_refund(booking_id, payment_order_id, payment_id):
    db = get_db()
    cursor = db.cursor()
    try:
        if (
            not _payment_ledger_ready(cursor)
            or not _refund_status_columns_ready(cursor, True)
        ):
            raise RuntimeError("Payment ledger is not ready to record the refund")
        db.begin()
        cursor.execute(
            "UPDATE payment_orders SET status='refunded' "
            "WHERE id=%s AND status='refund_pending' AND razorpay_payment_id=%s",
            (payment_order_id, payment_id),
        )
        if cursor.rowcount != 1:
            raise RuntimeError("Refund order state changed before reconciliation")
        cursor.execute(
            "UPDATE bookings SET payment_status='Refunded' "
            "WHERE id=%s AND booking_status='No Labour Available' "
            "AND payment_status='Refund Pending'",
            (booking_id,),
        )
        if cursor.rowcount != 1:
            raise RuntimeError("Booking refund state changed before reconciliation")
        db.commit()
        return True
    except Exception:
        db.rollback()
        app.logger.exception("Processed Razorpay refund could not be recorded")
        return False
    finally:
        cursor.close()

def _reconcile_platform_fee_refund(
    booking_id, payment_order_id, payment_id, expected_amount_paise
):
    if not _razorpay_credentials_configured():
        return "unavailable"
    try:
        refunds = _list_razorpay_refunds(payment_id)
    except Exception:
        app.logger.exception("Razorpay refund status could not be reconciled.")
        return "unavailable"

    matches = _matching_platform_fee_refunds(
        refunds, booking_id, payment_order_id, payment_id, expected_amount_paise
    )
    if len(matches) != 1:
        return "ambiguous" if matches else "not_found"

    status = str(matches[0].get("status") or "").lower()
    if status == "processed":
        if _record_platform_fee_refund(booking_id, payment_order_id, payment_id):
            return "refunded"
        return "unavailable"
    if status in {"pending", "failed"}:
        return status
    return "ambiguous"

def _request_platform_fee_refund(
    booking_id, payment_order_id, payment_id, expected_amount_paise
):
    if not _razorpay_credentials_configured():
        app.logger.error("Platform-fee refund requires Razorpay credentials; reconciliation is pending")
        return False

    refund_notes = {
        "payment_order_id": str(payment_order_id),
        "booking_id": str(booking_id),
        "purpose": "platform_fee_no_match",
    }
    try:
        refund = client.payment.refund(payment_id, {"notes": refund_notes})
    except Exception:
        app.logger.exception(
            "Razorpay refund request outcome is uncertain; no automatic retry will be attempted."
        )
        return _reconcile_platform_fee_refund(
            booking_id, payment_order_id, payment_id, expected_amount_paise
        ) == "refunded"

    try:
        refund_amount = int(refund.get("amount", -1))
    except (AttributeError, TypeError, ValueError):
        refund_amount = -1
    if (
        not hasattr(refund, "get")
        or str(refund.get("id") or "") == ""
        or str(refund.get("payment_id") or "") != str(payment_id)
        or refund_amount != expected_amount_paise
    ):
        app.logger.error(
            "Razorpay refund response could not be matched; no automatic retry will be attempted."
        )
        return _reconcile_platform_fee_refund(
            booking_id, payment_order_id, payment_id, expected_amount_paise
        ) == "refunded"

    status = str(refund.get("status") or "").lower()
    if status == "processed":
        return _record_platform_fee_refund(booking_id, payment_order_id, payment_id)
    if status == "pending":
        app.logger.warning("Razorpay platform-fee refund remains pending.")
        return False
    app.logger.warning("Razorpay platform-fee refund is not confirmed as processed.")
    return False

def _refund_unmatched_platform_fee(booking_id):
    db = get_db()
    cursor = db.cursor()
    payment_order = None
    try:
        required_tables = ("bookings", "users", "transactions", "labour_requests")
        if not _transactional_tables_available(cursor, required_tables):
            app.logger.error("No-match refund requires InnoDB booking, wallet, and request tables")
            return False

        db.begin()
        cursor.execute(
            "SELECT customer_id, booking_status FROM bookings WHERE id=%s FOR UPDATE",
            (booking_id,),
        )
        booking = cursor.fetchone()
        if not booking or booking["booking_status"] != "Searching for Labour":
            db.rollback()
            return False

        def leave_refund_pending(reason):
            cursor.execute(
                "UPDATE bookings SET booking_status='No Labour Available', "
                "payment_status='Refund Pending' "
                "WHERE id=%s AND booking_status='Searching for Labour'",
                (booking_id,),
            )
            if cursor.rowcount != 1:
                db.rollback()
                return False
            db.commit()
            app.logger.error("Platform-fee refund needs reconciliation: %s", reason)
            return False

        cursor.execute(
            "SELECT COUNT(*) AS count FROM labour_requests "
            "WHERE booking_id=%s AND status='pending'",
            (booking_id,),
        )
        if cursor.fetchone()["count"]:
            db.rollback()
            return False

        cursor.execute(
            "SELECT ENGINE FROM information_schema.TABLES "
            "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='payment_orders'"
        )
        payment_table = cursor.fetchone()
        if not _refund_status_columns_ready(cursor, bool(payment_table)):
            raise RuntimeError("Booking or payment status columns cannot store refund states")
        if payment_table:
            if not _payment_ledger_ready(cursor):
                return leave_refund_pending("payment ledger is not ready")
            cursor.execute(
                "SELECT id, razorpay_payment_id, amount_paise, currency, status "
                "FROM payment_orders "
                "WHERE booking_id=%s AND purpose='platform_fee' ORDER BY id DESC FOR UPDATE",
                (booking_id,),
            )
            orders = cursor.fetchall()
            if len(orders) > 1:
                return leave_refund_pending("multiple platform-fee orders")
            payment_order = orders[0] if orders else None

        if payment_order:
            payment_id = payment_order.get("razorpay_payment_id")
            try:
                expected_amount_paise = int(payment_order["amount_paise"])
            except (KeyError, TypeError, ValueError):
                return leave_refund_pending("platform-fee order amount is invalid")
            if (
                payment_order["status"] != "captured"
                or not payment_id
                or str(payment_order["currency"]).upper() != "INR"
                or expected_amount_paise <= 0
            ):
                return leave_refund_pending("platform-fee order is not captured")
            cursor.execute(
                "UPDATE payment_orders SET status='refund_pending' "
                "WHERE id=%s AND status='captured' AND razorpay_payment_id=%s",
                (payment_order["id"], payment_id),
            )
            if cursor.rowcount != 1:
                return leave_refund_pending("platform-fee refund state changed")
            cursor.execute(
                "UPDATE bookings SET booking_status='No Labour Available', "
                "payment_status='Refund Pending' "
                "WHERE id=%s AND booking_status='Searching for Labour'",
                (booking_id,),
            )
            if cursor.rowcount != 1:
                raise RuntimeError("Booking status changed during refund processing")
            db.commit()
            payment_order = {
                "id": payment_order["id"],
                "payment_id": payment_id,
                "amount_paise": expected_amount_paise,
            }
        else:
            wallet_description = f"Wallet platform fee for Booking #{booking_id}"
            cursor.execute(
                "SELECT amount FROM transactions WHERE user_id=%s AND type='debit' "
                "AND description=%s LIMIT 2 FOR UPDATE",
                (booking["customer_id"], wallet_description),
            )
            wallet_debits = cursor.fetchall()
            if not wallet_debits:
                # Free requests have no wallet/provider payment to refund.
                # Keep their payment state unpaid and only close matching.
                cursor.execute(
                    "UPDATE bookings SET booking_status='No Labour Available' "
                    "WHERE id=%s AND booking_status='Searching for Labour'",
                    (booking_id,),
                )
                if cursor.rowcount != 1:
                    db.rollback()
                    return False
                db.commit()
                return False
            if len(wallet_debits) != 1:
                return leave_refund_pending("wallet platform-fee debit is missing or ambiguous")
            amount = _money_amount(wallet_debits[0]["amount"])
            if amount <= 0:
                return leave_refund_pending("wallet platform-fee amount is invalid")
            cursor.execute(
                "UPDATE bookings SET booking_status='No Labour Available', "
                "payment_status='Refunded' "
                "WHERE id=%s AND booking_status='Searching for Labour'",
                (booking_id,),
            )
            if cursor.rowcount != 1:
                raise RuntimeError("Booking status changed during wallet refund")
            cursor.execute(
                "UPDATE users SET wallet_balance=COALESCE(wallet_balance,0)+%s "
                "WHERE id=%s",
                (amount, booking["customer_id"]),
            )
            if cursor.rowcount != 1:
                raise RuntimeError("Wallet owner not found during platform-fee refund")
            cursor.execute(
                "INSERT INTO transactions (user_id, type, amount, description) "
                "VALUES (%s, 'credit', %s, %s)",
                (
                    booking["customer_id"],
                    amount,
                    f"Refund: platform fee for Booking #{booking_id}",
                ),
            )
            db.commit()
            return True
    except Exception:
        db.rollback()
        app.logger.exception("No-match platform-fee refund could not be initiated")
        return False
    finally:
        cursor.close()

    return _request_platform_fee_refund(
        booking_id,
        payment_order["id"],
        payment_order["payment_id"],
        payment_order["amount_paise"],
    )

def _dispatch_or_refund_unmatched_platform_fee(booking_id):
    if trigger_labour_requests(booking_id) is True:
        return True
    return _refund_unmatched_platform_fee(booking_id)

@app.route("/admin/refunds/reconcile/<int:booking_id>", methods=["POST"])
def reconcile_platform_fee_refund(booking_id):
    if session.get("role") != "admin" or not session.get("user_id"):
        return redirect(url_for("admin_login"))
    _require_admin_csrf()

    db = get_db()
    cursor = db.cursor()
    payment_order = None
    try:
        if not _payment_ledger_ready(cursor):
            flash("Payment ledger is unavailable; refund remains pending.", "danger")
            return redirect(url_for("admin_bookings"))

        db.begin()
        cursor.execute(
            "SELECT booking_status, payment_status FROM bookings "
            "WHERE id=%s FOR UPDATE",
            (booking_id,),
        )
        booking = cursor.fetchone()
        if (
            not booking
            or booking["booking_status"] != "No Labour Available"
            or booking["payment_status"] != "Refund Pending"
        ):
            db.rollback()
            flash("This booking has no pending refund to reconcile.", "warning")
            return redirect(url_for("admin_bookings"))

        cursor.execute(
            "SELECT id, razorpay_payment_id, amount_paise, currency, status "
            "FROM payment_orders WHERE booking_id=%s AND purpose='platform_fee' "
            "FOR UPDATE",
            (booking_id,),
        )
        orders = cursor.fetchall()
        if len(orders) != 1:
            db.rollback()
            flash("Refund records are missing or ambiguous; manual provider review is required.", "danger")
            return redirect(url_for("admin_bookings"))
        payment_order = orders[0]
        if (
            payment_order["status"] != "refund_pending"
            or not payment_order["razorpay_payment_id"]
            or str(payment_order["currency"]).upper() != "INR"
            or int(payment_order["amount_paise"]) <= 0
        ):
            db.rollback()
            flash("Refund order is not in a reconcilable state.", "danger")
            return redirect(url_for("admin_bookings"))
        db.commit()
    except Exception:
        db.rollback()
        app.logger.exception("Refund reconciliation preflight failed.")
        flash("Refund reconciliation could not be started.", "danger")
        return redirect(url_for("admin_bookings"))
    finally:
        cursor.close()

    result = _reconcile_platform_fee_refund(
        booking_id,
        payment_order["id"],
        payment_order["razorpay_payment_id"],
        int(payment_order["amount_paise"]),
    )
    if result == "refunded":
        flash("Razorpay confirms the refund was processed; the ledger was reconciled.", "success")
    elif result == "pending":
        flash("Razorpay still reports this refund as pending. No retry was issued.", "warning")
    elif result == "failed":
        flash("Razorpay reports a failed refund. Manual provider review is required; no retry was issued.", "danger")
    elif result == "not_found":
        flash("No uniquely identified provider refund was found. No retry was issued.", "danger")
    elif result == "ambiguous":
        flash("Multiple or unknown provider refunds make this case ambiguous. No retry was issued.", "danger")
    else:
        flash("Provider refund status is unavailable. No retry was issued.", "danger")
    return redirect(url_for("admin_bookings"))

# ---------------- LEGACY PLATFORM-CHARGE ROUTE ----------------
@app.route("/pay_platform_charge/<int:booking_id>", methods=["POST"])
def pay_platform_charge(booking_id):
    if session.get("role") != "customer" or not session.get("user_id"):
        return redirect(url_for("login"))
    _require_csrf_token()
    _start_free_booking_search(booking_id, session["user_id"])
    return redirect(url_for("booking_status_page", booking_id=booking_id))


def _start_free_booking_search(booking_id, customer_id):
    """Start a legacy unpaid booking without inventing a payment record."""
    db = get_db()
    cursor = db.cursor()
    should_dispatch = False
    try:
        if not _transactional_tables_available(cursor, ("bookings",)):
            return False
        db.begin()
        cursor.execute(
            "SELECT booking_status FROM bookings "
            "WHERE id=%s AND customer_id=%s FOR UPDATE",
            (booking_id, customer_id),
        )
        booking = cursor.fetchone()
        if not booking:
            db.rollback()
            return False
        if booking["booking_status"] == "Pending Payment":
            cursor.execute(
                "UPDATE bookings SET booking_status='Searching for Labour', "
                "commission=0, payment_status='Pending', created_at=NOW() "
                "WHERE id=%s AND customer_id=%s AND booking_status='Pending Payment'",
                (booking_id, customer_id),
            )
            if cursor.rowcount != 1:
                db.rollback()
                return False
            should_dispatch = True
        elif booking["booking_status"] != "Searching for Labour":
            db.rollback()
            return False
        db.commit()
    except Exception:
        db.rollback()
        app.logger.exception("Free booking search could not be started")
        return False
    finally:
        cursor.close()

    if should_dispatch:
        trigger_labour_requests(booking_id)
    return True


@app.route("/start_booking_search/<int:booking_id>", methods=["POST"])
def start_booking_search(booking_id):
    if session.get("role") != "customer" or not session.get("user_id"):
        return redirect(url_for("login"))
    _require_csrf_token()
    if not _start_free_booking_search(booking_id, session["user_id"]):
        flash("This booking could not be started. Refresh your bookings and try again.", "warning")
    return redirect(url_for("booking_status_page", booking_id=booking_id))

# ---------------- BOOKING STATUS UI ----------------
@app.route("/booking_status/<int:booking_id>")
def booking_status_page(booking_id):
    if session.get("role") != "customer":
        return redirect(url_for("login"))
    return render_template("booking_status.html", booking_id=booking_id)

def _booking_matching_elapsed_seconds(cursor, user_id, booking_id, for_update=False):
    query = (
        "SELECT TIMESTAMPDIFF(SECOND, created_at, NOW()) AS elapsed_seconds "
        "FROM transactions WHERE user_id=%s AND type='debit' "
        "AND description IN (%s, %s) LIMIT 2"
    )
    if for_update:
        query += " FOR UPDATE"
    cursor.execute(
        query,
        (
            user_id,
            f"Wallet platform fee for Booking #{booking_id}",
            f"Platform fee for Booking #{booking_id}",
        ),
    )
    rows = cursor.fetchall()
    if len(rows) == 1 and rows[0]["elapsed_seconds"] is not None:
        try:
            return max(0, int(rows[0]["elapsed_seconds"]))
        except (TypeError, ValueError):
            return None

    # New requests have no fee transaction to time from. Their matching window
    # begins when the booking is created; legacy paid requests keep the
    # transaction timestamp above.
    booking_query = (
        "SELECT TIMESTAMPDIFF(SECOND, created_at, NOW()) AS elapsed_seconds "
        "FROM bookings WHERE id=%s AND customer_id=%s"
    )
    if for_update:
        booking_query += " FOR UPDATE"
    cursor.execute(booking_query, (booking_id, user_id))
    booking = cursor.fetchone()
    if not booking or booking.get("elapsed_seconds") is None:
        return None
    try:
        return max(0, int(booking["elapsed_seconds"]))
    except (TypeError, ValueError):
        return None

# ---------------- API: BOOKING MATCHING ENGINE ----------------
@app.route("/api/matching/<int:booking_id>")
def booking_matching(booking_id):
    if session.get("role") != "customer":
        return jsonify({"error": "Unauthorized"}), 401

    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute("""
            SELECT b.booking_status, b.payment_status, b.labour_id, u.name as labour_name
            FROM bookings b
            LEFT JOIN users u ON b.labour_id = u.id
            WHERE b.id=%s AND b.customer_id=%s
        """, (booking_id, session['user_id']))
        booking = cursor.fetchone()

        if not booking:
            return jsonify({"error": "Not Found"}), 404

        cursor.execute(
            "SELECT COUNT(*) as count FROM labour_requests WHERE booking_id=%s",
            (booking_id,),
        )
        req_count = cursor.fetchone()['count']
        seconds_left = None
        if booking["booking_status"] == "Searching for Labour":
            elapsed = _booking_matching_elapsed_seconds(
                cursor, session["user_id"], booking_id
            )
            if elapsed is not None:
                seconds_left = max(0, LABOUR_MATCH_TIMEOUT_SECONDS - elapsed)

        return jsonify({
            "status": booking['booking_status'],
            "payment_status": booking["payment_status"],
            "labour_id": booking['labour_id'],
            "labour_name": booking['labour_name'],
            "matched_labours": req_count,
            "seconds_left": seconds_left,
        })
    finally:
        cursor.close()

@app.route("/api/matching/<int:booking_id>/expire", methods=["POST"])
def expire_labour_requests(booking_id):
    if session.get("role") != "customer" or not session.get("user_id"):
        return jsonify({"error": "Unauthorized"}), 401
    _require_csrf_token()

    db = get_db()
    cursor = db.cursor()
    try:
        if not _transactional_tables_available(
            cursor, ("bookings", "transactions", "labour_requests")
        ):
            return jsonify({"error": "Matching expiry requires InnoDB tables."}), 503

        db.begin()
        cursor.execute(
            "SELECT booking_status, labour_id FROM bookings "
            "WHERE id=%s AND customer_id=%s FOR UPDATE",
            (booking_id, session["user_id"]),
        )
        booking = cursor.fetchone()
        if (
            not booking
            or booking["booking_status"] != "Searching for Labour"
            or booking["labour_id"] is not None
        ):
            db.rollback()
            return jsonify({"error": "Booking is no longer searching."}), 409

        elapsed = _booking_matching_elapsed_seconds(
            cursor, session["user_id"], booking_id, for_update=True
        )
        if elapsed is None:
            db.rollback()
            return jsonify({"error": "Booking matching timestamp is unavailable."}), 409
        if elapsed < LABOUR_MATCH_TIMEOUT_SECONDS:
            db.rollback()
            return jsonify({
                "error": "Matching timeout has not elapsed.",
                "seconds_left": LABOUR_MATCH_TIMEOUT_SECONDS - elapsed,
            }), 409

        cursor.execute(
            "UPDATE labour_requests SET status='rejected' "
            "WHERE booking_id=%s AND status='pending'",
            (booking_id,),
        )
        db.commit()
    except Exception:
        db.rollback()
        app.logger.exception("Labour request timeout could not be recorded")
        return jsonify({"error": "Matching timeout could not be recorded."}), 500
    finally:
        cursor.close()

    refund_started = _refund_unmatched_platform_fee(booking_id)
    return jsonify({
        "status": "No Labour Available",
        "refund_started": refund_started,
    })

# ---------------- WORKFLOW ROUTES ----------------

@app.route("/visiting_charge_checkout/<int:booking_id>")
def visiting_charge_checkout(booking_id):
    if session.get("role") != "customer": return redirect(url_for("login"))
    db = get_db()
    cursor = db.cursor()
    cursor.execute("""
        SELECT b.*, u.name as labour_name
        FROM bookings b
        LEFT JOIN users u ON b.labour_id = u.id
        WHERE b.id=%s AND b.customer_id=%s
    """, (booking_id, session["user_id"]))
    b = cursor.fetchone()

    if not b or b['booking_status'] != 'Accepted':
        cursor.close()
        return redirect(url_for("customer_bookings"))

    vc = float(b['visiting_charge'] or 0)

    # Check if user has enough balance
    cursor.execute("SELECT wallet_balance FROM users WHERE id=%s", (session["user_id"],))
    wallet_balance = float(cursor.fetchone()['wallet_balance'] or 0)

    cursor.close()
    return render_template("visiting_charge_checkout.html", booking=b, vc=vc, wallet_balance=wallet_balance)

@app.route("/process_visiting_payment/<int:booking_id>", methods=["POST"])
def process_visiting_payment(booking_id):
    if session.get("role") != "customer": return redirect(url_for("login"))
    _require_csrf_token()

    payment_method = request.form.get("payment_method")
    if payment_method == "wallet":
        return pay_visiting_charge(booking_id)
    elif payment_method == "online":
        return initiate_visiting_razorpay_payment(booking_id)
    else:
        flash("Please select a payment method.", "danger")
        return redirect(url_for("visiting_charge_checkout", booking_id=booking_id))

@app.route("/initiate_visiting_razorpay_payment/<int:booking_id>", methods=["POST"])
def initiate_visiting_razorpay_payment(booking_id):
    if session.get("role") != "customer" or not session.get("user_id"):
        return redirect(url_for("login"))
    _require_csrf_token()

    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT * FROM bookings WHERE id=%s AND customer_id=%s", (booking_id, session['user_id']))
    booking = cursor.fetchone()
    if not booking or booking['booking_status'] != 'Accepted':
        cursor.close()
        return redirect(url_for('customer_dashboard'))
    vc = _money_amount(booking.get("visiting_charge"))
    cursor.close()
    if vc <= 0 or booking.get("visiting_charge_paid"):
        return redirect(url_for("customer_bookings"))

    order, error = _create_razorpay_order(
        session["user_id"], "visiting_charge", int(vc * 100), booking_id
    )
    if not order:
        return _online_payment_unavailable() if "ledger" in error else (error, 503)
    return render_template(
        "visiting_charge_payment_loader.html",
        order=order,
        key=RAZORPAY_KEY_ID,
        booking_id=booking_id,
        amount=vc,
    )

@app.route("/pay_visiting_razorpay_success/<int:booking_id>", methods=["POST"])
def pay_visiting_razorpay_success(booking_id):
    if session.get("role") != "customer" or not session.get("user_id"):
        return redirect(url_for("login"))
    _require_csrf_token()
    cursor = get_db().cursor()
    try:
        cursor.execute(
            "SELECT id FROM bookings WHERE id=%s AND customer_id=%s "
            "AND booking_status='Accepted'",
            (booking_id, session["user_id"]),
        )
        if not cursor.fetchone():
            return redirect(url_for("customer_bookings"))
    finally:
        cursor.close()
    applied, message = _apply_verified_payment(
        request.form, session["user_id"], "visiting_charge", booking_id
    )
    if not applied:
        return jsonify({"error": message}), _payment_error_status(message)
    flash("Visiting charge verified.", "success")
    return redirect(url_for("customer_bookings"))

@app.route("/pay_visiting_charge/<int:booking_id>", methods=["POST"])
def pay_visiting_charge(booking_id):
    if session.get("role") != "customer" or not session.get("user_id"):
        return redirect(url_for("login"))
    _require_csrf_token()
    db = get_db()
    cursor = db.cursor()
    try:
        required_tables = ("users", "bookings", "transactions", "labour_wallet_transactions")
        if not _transactional_tables_available(cursor, required_tables):
            return "Wallet payments require all payment tables to use InnoDB.", 503

        db.begin()
        cursor.execute(
            "SELECT * FROM bookings WHERE id=%s AND customer_id=%s FOR UPDATE",
            (booking_id, session["user_id"]),
        )
        booking = cursor.fetchone()
        if (
            not booking
            or booking["booking_status"] != "Accepted"
            or booking.get("visiting_charge_paid")
        ):
            db.rollback()
            return redirect(url_for("customer_bookings"))

        vc = _money_amount(booking.get("visiting_charge"))
        if vc < 0:
            db.rollback()
            return "Invalid visiting charge.", 400

        if vc > 0:
            cursor.execute(
                "UPDATE users SET wallet_balance=wallet_balance-%s "
                "WHERE id=%s AND wallet_balance >= %s",
                (vc, session["user_id"], vc),
            )
            if cursor.rowcount != 1:
                db.rollback()
                flash(f"Insufficient wallet balance. You need ₹{vc}. Please add money.", "warning")
                return redirect(url_for("wallet_history"))

            try:
                commission_rate = _commission_fraction(
                    get_settings().get("commission_percent", 15)
                )
            except (InvalidOperation, ValueError, TypeError):
                db.rollback()
                return "Invalid commission configuration.", 500
            plat_vc = (vc * commission_rate).quantize(Decimal("0.01"))
            lab_vc = vc - plat_vc
            cursor.execute(
                "UPDATE bookings SET visiting_charge_paid=1, "
                "platform_commission=platform_commission+%s, labour_earnings=labour_earnings+%s, "
                "booking_status='Inspection Started' "
                "WHERE id=%s AND customer_id=%s AND booking_status='Accepted' "
                "AND COALESCE(visiting_charge_paid, 0)=0",
                (plat_vc, lab_vc, booking_id, session["user_id"]),
            )
            if cursor.rowcount != 1:
                db.rollback()
                return redirect(url_for("customer_bookings"))

            cursor.execute(
                "UPDATE users SET pending_payout=COALESCE(pending_payout, 0)+%s, "
                "total_earnings=COALESCE(total_earnings, 0)+%s "
                "WHERE id=%s",
                (lab_vc, lab_vc, booking["labour_id"]),
            )
            if cursor.rowcount != 1:
                raise RuntimeError("Labour account not found")
            cursor.execute(
                "INSERT INTO labour_wallet_transactions "
                "(labour_id, booking_id, amount, transaction_type, payment_status) "
                "VALUES (%s, %s, %s, 'earning', 'Pending')",
                (booking["labour_id"], booking_id, lab_vc),
            )
            cursor.execute(
                "INSERT INTO transactions (user_id, type, amount, description) "
                "VALUES (%s, 'debit', %s, %s)",
                (session["user_id"], vc, f"Visiting charge for Booking #{booking_id}"),
            )
            cursor.execute(
                "INSERT INTO transactions (user_id, type, amount, description) "
                "VALUES (%s, 'credit', %s, %s)",
                (booking["labour_id"], lab_vc, f"Visiting earnings for Booking #{booking_id}"),
            )
        else:
            cursor.execute(
                "UPDATE bookings SET visiting_charge_paid=1, booking_status='Inspection Started' "
                "WHERE id=%s AND customer_id=%s AND booking_status='Accepted' "
                "AND COALESCE(visiting_charge_paid, 0)=0",
                (booking_id, session["user_id"]),
            )
            if cursor.rowcount != 1:
                db.rollback()
                return redirect(url_for("customer_bookings"))

        db.commit()
    except (InvalidOperation, ValueError):
        db.rollback()
        return "Invalid visiting charge.", 400
    except Exception:
        db.rollback()
        app.logger.exception("Visiting-charge wallet payment failed")
        return "Wallet payment could not be completed.", 500
    finally:
        cursor.close()

    return redirect(url_for("customer_bookings"))

@app.route("/submit_estimate/<int:booking_id>", methods=["POST"])
def submit_estimate(booking_id):
    if session.get("role") != "labour" or not session.get("user_id"):
        return redirect(url_for("login"))
    _require_csrf_token()
    try:
        est = _money_amount(request.form.get("estimate_amount"))
    except (InvalidOperation, ValueError, TypeError):
        flash("Enter a valid estimate amount.", "danger")
        return redirect(url_for("labour_dashboard"))
    if est <= 0:
        flash("Estimate amount must be greater than zero.", "danger")
        return redirect(url_for("labour_dashboard"))
    db = get_db()
    cursor = db.cursor()
    cursor.execute(
        "UPDATE bookings SET booking_status='Estimate Sent', estimate_amount=%s "
        "WHERE id=%s AND labour_id=%s AND booking_status='Inspection Started'",
        (est, booking_id, session["user_id"]),
    )
    if cursor.rowcount != 1:
        db.rollback()
        cursor.close()
        flash("This booking is no longer available for an estimate.", "warning")
        return redirect(url_for("labour_dashboard"))
    db.commit()
    cursor.close()
    return redirect(url_for("labour_dashboard"))

@app.route("/approve_estimate/<int:booking_id>/<action>", methods=["POST"])
def approve_estimate(booking_id, action):
    if session.get("role") != "customer" or not session.get("user_id"):
        return redirect(url_for("login"))
    _require_csrf_token()
    if action not in {"accept", "reject"}:
        abort(400, description="Invalid estimate action.")

    db = get_db()
    cursor = db.cursor()
    try:
        db.begin()
        next_status = "Work Approved" if action == "accept" else "Rejected by Customer"
        cursor.execute(
            "UPDATE bookings SET booking_status=%s "
            "WHERE id=%s AND customer_id=%s AND booking_status='Estimate Sent'",
            (next_status, booking_id, session["user_id"]),
        )
        if cursor.rowcount != 1:
            db.rollback()
            return redirect(url_for("customer_bookings"))
        if action == "reject":
            cursor.execute(
                "SELECT labour_id FROM bookings WHERE id=%s AND customer_id=%s FOR UPDATE",
                (booking_id, session["user_id"]),
            )
            booking = cursor.fetchone()
            if booking and booking["labour_id"]:
                cursor.execute(
                    "UPDATE users SET available=1 WHERE id=%s",
                    (booking["labour_id"],),
                )
                if cursor.rowcount != 1:
                    raise RuntimeError("Labour account not found")
        db.commit()
    except Exception:
        db.rollback()
        app.logger.exception("Estimate decision could not be saved")
        return "Estimate decision could not be saved.", 500
    finally:
        cursor.close()
    return redirect(url_for("customer_bookings"))

@app.route("/begin_work/<int:booking_id>", methods=["POST"])
def begin_work(booking_id):
    if session.get("role") != "labour" or not session.get("user_id"):
        return redirect(url_for("login"))
    _require_csrf_token()
    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute(
            "UPDATE bookings SET booking_status='Work In Progress' "
            "WHERE id=%s AND labour_id=%s AND booking_status='Work Approved'",
            (booking_id, session["user_id"]),
        )
        db.commit()
    except Exception:
        db.rollback()
        app.logger.exception("Work start could not be recorded")
        return "Work could not be started.", 500
    finally:
        cursor.close()
    return redirect(url_for("labour_dashboard"))

@app.route("/checkout/<int:booking_id>")
def checkout(booking_id):
    if session.get("role") != "customer": return redirect(url_for("login"))
    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT * FROM bookings WHERE id=%s AND customer_id=%s", (booking_id, session["user_id"]))
    b = cursor.fetchone()

    if not b or b['booking_status'] != 'Work In Progress':
        return redirect(url_for("customer_bookings"))

    vc = float(b['visiting_charge'] or 0)
    wc = float(b['estimate_amount'] or 0)
    total = vc + wc

    settings = get_settings()
    comm_pct = float(settings.get('commission_percent', 15)) / 100.0

    plat_fee = total * comm_pct
    labour_earnings = total * (1.0 - comm_pct)

    # Check if customer has enough balance for WC (assuming VC was already paid)
    cursor.execute("SELECT wallet_balance FROM users WHERE id=%s", (session["user_id"],))
    wallet_balance = float(cursor.fetchone()['wallet_balance'] or 0)

    cursor.close()
    return render_template("payment.html", booking=b, vc=vc, wc=wc, total=total, plat_fee=plat_fee,
                           labour_earnings=labour_earnings, wallet_balance=wallet_balance,
                           comm_percent=settings.get('commission_percent', 15))

@app.route("/pay_final_work/<int:booking_id>", methods=["POST"])
def pay_final_work(booking_id):
    if session.get("role") != "customer" or not session.get("user_id"):
        return redirect(url_for("login"))
    _require_csrf_token()
    db = get_db()
    cursor = db.cursor()
    try:
        required_tables = ("users", "bookings", "transactions", "labour_wallet_transactions")
        if not _transactional_tables_available(cursor, required_tables):
            return "Wallet payments require all payment tables to use InnoDB.", 503

        db.begin()
        cursor.execute(
            "SELECT * FROM bookings WHERE id=%s AND customer_id=%s FOR UPDATE",
            (booking_id, session["user_id"]),
        )
        booking = cursor.fetchone()
        if (
            not booking
            or booking["booking_status"] != "Work In Progress"
            or booking.get("work_cost_paid")
        ):
            db.rollback()
            return redirect(url_for("customer_bookings"))

        wc = _money_amount(booking.get("estimate_amount"))
        if wc <= 0:
            db.rollback()
            return "Invalid final work amount.", 400

        cursor.execute(
            "UPDATE users SET wallet_balance=wallet_balance-%s "
            "WHERE id=%s AND wallet_balance >= %s",
            (wc, session["user_id"], wc),
        )
        if cursor.rowcount != 1:
            db.rollback()
            flash(f"Insufficient wallet balance. You need ₹{wc}. Please add money.", "warning")
            return redirect(url_for("wallet_history"))

        settings = get_settings()
        try:
            commission_rate = _commission_fraction(settings.get("commission_percent", 15))
        except (InvalidOperation, ValueError, TypeError):
            db.rollback()
            return "Invalid commission configuration.", 500
        plat_wc = (wc * commission_rate).quantize(Decimal("0.01"))
        lab_wc = wc - plat_wc

        cursor.execute(
            "UPDATE bookings SET booking_status='Completed', work_cost_paid=1, final_work_cost=%s, "
            "platform_commission=platform_commission+%s, labour_earnings=labour_earnings+%s "
            "WHERE id=%s AND customer_id=%s AND booking_status='Work In Progress' "
            "AND COALESCE(work_cost_paid, 0)=0",
            (wc, plat_wc, lab_wc, booking_id, session["user_id"]),
        )
        if cursor.rowcount != 1:
            db.rollback()
            return redirect(url_for("customer_bookings"))

        cursor.execute(
            "UPDATE users SET pending_payout=COALESCE(pending_payout, 0)+%s, "
            "total_earnings=COALESCE(total_earnings, 0)+%s, "
            "available=1, total_jobs=total_jobs+1 WHERE id=%s",
            (lab_wc, lab_wc, booking["labour_id"]),
        )
        if cursor.rowcount != 1:
            raise RuntimeError("Labour account not found")
        cursor.execute(
            "INSERT INTO labour_wallet_transactions "
            "(labour_id, booking_id, amount, transaction_type, payment_status) "
            "VALUES (%s, %s, %s, 'earning', 'Pending')",
            (booking["labour_id"], booking_id, lab_wc),
        )
        cursor.execute(
            "INSERT INTO transactions (user_id, type, amount, description) "
            "VALUES (%s, 'debit', %s, %s)",
            (session["user_id"], wc, f"Final payment for Booking #{booking_id}"),
        )
        cursor.execute(
            "INSERT INTO transactions (user_id, type, amount, description) "
            "VALUES (%s, 'credit', %s, %s)",
            (booking["labour_id"], lab_wc, f"Work earnings for Booking #{booking_id}"),
        )
        db.commit()
        return render_template("payment_success.html", amount=wc, booking_id=booking_id)
    except (InvalidOperation, ValueError):
        db.rollback()
        return "Invalid final work amount.", 400
    except Exception:
        db.rollback()
        app.logger.exception("Final-work wallet payment failed")
        return "Wallet payment could not be completed.", 500
    finally:
        cursor.close()

@app.route("/process_final_payment/<int:booking_id>", methods=["POST"])
def process_final_payment(booking_id):
    if session.get("role") != "customer": return redirect(url_for("login"))
    _require_csrf_token()

    payment_method = request.form.get("payment_method")
    if payment_method == "wallet":
        return pay_final_work(booking_id)
    elif payment_method == "online":
        return initiate_final_razorpay_payment(booking_id)
    else:
        flash("Please select a payment method.", "danger")
        return redirect(url_for("checkout", booking_id=booking_id))

@app.route("/initiate_final_razorpay_payment/<int:booking_id>", methods=["POST"])
def initiate_final_razorpay_payment(booking_id):
    if session.get("role") != "customer" or not session.get("user_id"):
        return redirect(url_for("login"))
    _require_csrf_token()

    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT * FROM bookings WHERE id=%s AND customer_id=%s", (booking_id, session['user_id']))
    booking = cursor.fetchone()
    if not booking or booking['booking_status'] != 'Work In Progress':
        cursor.close()
        return redirect(url_for('customer_dashboard'))
    wc = _money_amount(booking.get("estimate_amount"))
    if wc <= 0 or booking.get("work_cost_paid"):
        cursor.close()
        return redirect(url_for("customer_bookings"))
    cursor.close()

    order, error = _create_razorpay_order(
        session["user_id"], "final_work", int(wc * 100), booking_id
    )
    if not order:
        return _online_payment_unavailable() if "ledger" in error else (error, 503)
    return render_template(
        "final_booking_payment.html",
        order=order,
        key=RAZORPAY_KEY_ID,
        booking_id=booking_id,
        amount=wc,
    )

@app.route("/pay_final_razorpay_success/<int:booking_id>", methods=["POST"])
def pay_final_razorpay_success(booking_id):
    if session.get("role") != "customer" or not session.get("user_id"):
        return redirect(url_for("login"))
    _require_csrf_token()
    cursor = get_db().cursor()
    try:
        cursor.execute(
            "SELECT id FROM bookings WHERE id=%s AND customer_id=%s "
            "AND booking_status='Work In Progress'",
            (booking_id, session["user_id"]),
        )
        if not cursor.fetchone():
            return redirect(url_for("customer_bookings"))
    finally:
        cursor.close()
    applied, message = _apply_verified_payment(
        request.form, session["user_id"], "final_work", booking_id
    )
    if not applied:
        return jsonify({"error": message}), _payment_error_status(message)
    return redirect(url_for("customer_bookings"))

# ---------------- WALLET SYSTEM ----------------
@app.route("/wallet")
def wallet_history():
    if not session.get("user_id"): return redirect(url_for("login"))
    db = get_db()
    cursor = db.cursor()

    cursor.execute("SELECT wallet_balance FROM users WHERE id=%s", (session["user_id"],))
    balance = float(cursor.fetchone()['wallet_balance'] or 0)

    cursor.execute("SELECT * FROM transactions WHERE user_id=%s ORDER BY created_at DESC", (session["user_id"],))
    transactions = cursor.fetchall()
    for t in transactions:
        t['amount'] = float(t['amount'])

    cursor.close()
    return render_template("wallet.html", balance=balance, transactions=transactions, config_key=RAZORPAY_KEY_ID)

@app.route("/wallet/add", methods=["POST"])
def add_money():
    if not session.get("user_id"):
        return redirect(url_for("login"))
    _require_csrf_token()
    flash("Wallet top-ups are temporarily unavailable until secure payment records are installed.", "warning")
    return redirect(url_for("wallet_history"))

@app.route("/api/razorpay/create_order", methods=["POST"])
def create_razorpay_order():
    if not session.get("user_id"):
        return jsonify({"error": "Unauthorized"}), 401
    if session.get("role") != "customer":
        return jsonify({"error": "Only customers can add wallet funds."}), 403
    _require_csrf_token()
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Enter a valid wallet top-up amount."}), 400
    try:
        amount = _money_amount(data.get("amount"))
    except (InvalidOperation, ValueError, TypeError):
        return jsonify({"error": "Enter a valid wallet top-up amount."}), 400
    if amount < WALLET_TOPUP_MIN_AMOUNT:
        return jsonify({"error": "Minimum wallet top-up is ₹10."}), 400
    if amount > WALLET_TOPUP_MAX_AMOUNT:
        return jsonify({"error": "Maximum wallet top-up is ₹10,000."}), 400
    order, error = _create_razorpay_order(
        session["user_id"], "wallet_topup", int(amount * 100)
    )
    if not order:
        return jsonify({"error": error}), _payment_error_status(error)
    return jsonify({
        "id": order["id"],
        "amount": order["amount"],
        "currency": order["currency"],
        "key": RAZORPAY_KEY_ID,
    })

@app.route("/api/razorpay/verify", methods=["POST"])
def verify_payment():
    if session.get("role") != "customer" or not session.get("user_id"):
        return jsonify({"error": "Unauthorized"}), 401
    _require_csrf_token()
    data = request.get_json(silent=True) or {}
    applied, message = _apply_verified_payment(
        data,
        session["user_id"],
        "wallet_topup",
    )
    if not applied:
        status = 503 if "ledger" in message else 400
        return jsonify({"status": "failure", "error": message}), status
    return jsonify({"status": "success", "message": message})

# ---------------- CUSTOMER BOOKINGS ----------------
@app.route("/customer/bookings")
def customer_bookings():
    if session.get("role") != "customer":
        return redirect(url_for("login"))

    db = get_db()
    cursor = db.cursor()
    cursor.execute("""
        SELECT b.*, IFNULL(u.name, 'Searching...') as name, IFNULL(u.city, 'N/A') as city,
               u.profile_photo, u.verification_status,
               'Support: +91 XXXXX XXXXX' as caller_info,
               (SELECT rating FROM reviews r WHERE r.booking_id = b.id LIMIT 1) as rating
        FROM bookings b
        LEFT JOIN users u ON b.labour_id = u.id
        WHERE b.customer_id=%s
        ORDER BY b.id DESC
    """, (session["user_id"],))

    bookings = cursor.fetchall()
    for b in bookings:
        b['visiting_charge'] = float(b['visiting_charge'] or 0)
        b['amount'] = float(b['amount'] or 0)
        b['estimate_amount'] = float(b['estimate_amount'] or 0)
        b['applied_rate'] = float(b['applied_rate'] or 0)
        b['final_work_cost'] = float(b['final_work_cost'] or 0)
        b['platform_commission'] = float(b['platform_commission'] or 0)
        b['labour_earnings'] = float(b['labour_earnings'] or 0)
        if b.get('customer_latitude') is not None and b.get('customer_longitude') is not None:
            try:
                b['customer_latitude'] = float(b['customer_latitude'])
                b['customer_longitude'] = float(b['customer_longitude'])
                if b['customer_latitude'] == 0.0 and b['customer_longitude'] == 0.0:
                    b['customer_latitude'] = None
                    b['customer_longitude'] = None
            except (ValueError, TypeError):
                b['customer_latitude'] = None
                b['customer_longitude'] = None
        else:
            b['customer_latitude'] = None
            b['customer_longitude'] = None
    cursor.close()

    return render_template("customer_bookings.html", bookings=bookings, name=session["name"])


# ---------------- API: LABOUR UPDATE LOCATION ----------------
@app.route("/labour/update_location", methods=["POST"])
def update_location():
    if session.get("role") != "labour" or not session.get("user_id"):
        return jsonify({"error": "Unauthorized"}), 401
    _require_csrf_token()

    data = request.get_json(silent=True) or {}
    try:
        lat = float(data.get("lat"))
        lng = float(data.get("lng"))
    except (TypeError, ValueError):
        return jsonify({"error": "Bad Request"}), 400

    if not math.isfinite(lat) or not math.isfinite(lng) or not -90 <= lat <= 90 or not -180 <= lng <= 180:
        return jsonify({"error": "Bad Request"}), 400

    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute(
            "UPDATE users SET latitude=%s, longitude=%s, location_sharing_enabled=1 "
            "WHERE id=%s AND role='labour'",
            (lat, lng, session["user_id"]),
        )
        if cursor.rowcount != 1:
            db.rollback()
            return jsonify({"error": "Labour account not found"}), 404
        db.commit()
        return jsonify({"success": True})
    except Exception:
        db.rollback()
        app.logger.exception("Labour location update failed.")
        return jsonify({"error": "Location update failed."}), 500
    finally:
        cursor.close()


@app.route("/labour/stop_location", methods=["POST"])
def stop_labour_location_sharing():
    if session.get("role") != "labour" or not session.get("user_id"):
        return jsonify({"error": "Unauthorized"}), 401
    _require_csrf_token()
    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute(
            "UPDATE users SET latitude=NULL, longitude=NULL, location_sharing_enabled=0 "
            "WHERE id=%s AND role='labour'",
            (session["user_id"],),
        )
        if cursor.rowcount != 1:
            db.rollback()
            return jsonify({"error": "Labour account not found"}), 404
        db.commit()
        return jsonify({"success": True, "location_sharing_enabled": False})
    except Exception:
        db.rollback()
        app.logger.exception("Labour location opt-out failed.")
        return jsonify({"error": "Could not stop location sharing."}), 500
    finally:
        cursor.close()

# ---------------- LABOUR DASHBOARD ----------------
@app.route("/labour/dashboard")
def labour_dashboard():
    if session.get("role") != "labour":
        return redirect(url_for("login"))

    db = get_db()
    cursor = db.cursor()

    # 1. Check Verification Status
    cursor.execute("SELECT verification_status FROM users WHERE id=%s", (session["user_id"],))
    user_status = cursor.fetchone()

    if not user_status:
        session.clear()
        return redirect(url_for("login"))

    if user_status['verification_status'] in {'pending', 'rejected'}:
        cursor.close()
        return render_template(
            "pending_verification.html",
            verification_status=user_status['verification_status'],
        )

    # Fetch NEW requests from labour_requests table
    cursor.execute("""
        SELECT b.*, u.name as customer_name, u.area as customer_area
        FROM bookings b
        JOIN labour_requests lr ON b.id = lr.booking_id
        JOIN users u ON b.customer_id = u.id
        WHERE lr.labour_id=%s AND lr.status='pending' AND b.booking_status='Searching for Labour'
        ORDER BY b.id DESC
    """, (session['user_id'],))
    requests = cursor.fetchall()

    # Fetch ACTIVE jobs (already accepted)
    cursor.execute("""
        SELECT b.*, u.name as customer_name, u.mobile as customer_mobile, u.area as customer_area
        FROM bookings b
        JOIN users u ON b.customer_id = u.id
        WHERE b.labour_id=%s AND b.booking_status IN ('Accepted', 'Inspection Started', 'Estimate Sent', 'Work Approved', 'Work In Progress')
        ORDER BY b.id DESC
    """, (session['user_id'],))
    active_jobs = cursor.fetchall()

    # Format coordinates and financials for pending requests
    for b in requests:
        b['estimate_amount'] = float(b['estimate_amount'] or 0)
        b['visiting_charge'] = float(b['visiting_charge'] or 0)
        if b.get('customer_latitude') is not None and b.get('customer_longitude') is not None:
            try:
                b['customer_latitude'] = float(b['customer_latitude'])
                b['customer_longitude'] = float(b['customer_longitude'])
                if b['customer_latitude'] == 0.0 and b['customer_longitude'] == 0.0:
                    b['customer_latitude'] = None
                    b['customer_longitude'] = None
            except (ValueError, TypeError):
                b['customer_latitude'] = None
                b['customer_longitude'] = None
        else:
            b['customer_latitude'] = None
            b['customer_longitude'] = None

    # Financial and coordinate processing for active_jobs
    for b in active_jobs:
        b['estimate_amount'] = float(b['estimate_amount'] or 0)
        b['visiting_charge'] = float(b['visiting_charge'] or 0)
        b['labour_earnings'] = float(b['labour_earnings'] or 0)
        if b.get('customer_latitude') is not None and b.get('customer_longitude') is not None:
            try:
                b['customer_latitude'] = float(b['customer_latitude'])
                b['customer_longitude'] = float(b['customer_longitude'])
                if b['customer_latitude'] == 0.0 and b['customer_longitude'] == 0.0:
                    b['customer_latitude'] = None
                    b['customer_longitude'] = None
            except (ValueError, TypeError):
                b['customer_latitude'] = None
                b['customer_longitude'] = None
        else:
            b['customer_latitude'] = None
            b['customer_longitude'] = None

    cursor.execute("""
        SELECT category, average_rating, total_jobs, visiting_charge, wallet_balance, total_earnings, pending_payout, total_reviews,
               location_sharing_enabled
        FROM users WHERE id=%s
    """, (session["user_id"],))
    labour_profile = cursor.fetchone()
    if labour_profile:
        labour_profile['visiting_charge'] = float(labour_profile['visiting_charge'] or 0)
        labour_profile['wallet_balance'] = float(labour_profile['wallet_balance'] or 0)
        labour_profile['pending_payout'] = float(labour_profile['pending_payout'] or 0)
        # Dynamically compute all-time total earnings as released wallet balance + pending payouts
        labour_profile['total_earnings'] = labour_profile['wallet_balance'] + labour_profile['pending_payout']

    # Fetch today's completed earnings from transactions log
    cursor.execute("""
        SELECT SUM(amount) as today_earnings
        FROM labour_wallet_transactions
        WHERE labour_id = %s AND transaction_type = 'earning' AND DATE(created_at) = CURDATE()
    """, (session["user_id"],))
    today_earnings = float(cursor.fetchone()['today_earnings'] or 0)

    # Fetch labour wallet transactions history
    cursor.execute("""
        SELECT lwt.*, b.category as service, u.name as customer_name, b.payout_date
        FROM labour_wallet_transactions lwt
        LEFT JOIN bookings b ON lwt.booking_id = b.id
        LEFT JOIN users u ON b.customer_id = u.id
        WHERE lwt.labour_id = %s
        ORDER BY lwt.created_at DESC
    """, (session["user_id"],))
    transactions_history = cursor.fetchall()

    for t in transactions_history:
        t['amount'] = float(t['amount'] or 0)

    sos_bookings_by_id = {}
    for booking in requests + active_jobs:
        sos_bookings_by_id[booking["id"]] = {
            "id": booking["id"],
            "category": booking.get("category"),
            "service_type": booking.get("service_type"),
            "booking_status": booking.get("booking_status"),
        }

    cursor.close()
    try:
        commission_percent = float(
            _commission_fraction(get_settings().get("commission_percent", 15))
            * Decimal("100")
        )
    except (InvalidOperation, ValueError, TypeError):
        commission_percent = None

    return render_template("labour_dashboard.html",
                           requests=requests,
                           active_jobs=active_jobs,
                           name=session["name"],
                           profile=labour_profile,
                           transactions_history=transactions_history,
                           today_earnings=today_earnings,
                           commission_percent=commission_percent,
                           sos_bookings=list(sos_bookings_by_id.values()),
                           location_sharing_enabled=bool(
                               labour_profile and labour_profile.get("location_sharing_enabled")
                           ))

# ---------------- ACCEPT ----------------
@app.route("/accept/<int:booking_id>", methods=["POST"])
def accept_booking(booking_id):
    if session.get("role") != "labour" or not session.get("user_id"):
        return redirect(url_for("login"))
    _require_csrf_token()

    db = get_db()
    cursor = db.cursor()
    user_id = session["user_id"]
    request_expired = False
    try:
        if not _transactional_tables_available(
            cursor, ("users", "bookings", "transactions", "labour_requests")
        ):
            flash("Booking assignment requires transaction-safe tables.", "danger")
            return redirect(url_for("labour_dashboard"))

        db.begin()
        cursor.execute(
            "SELECT id FROM users WHERE id=%s AND role='labour' "
            "AND verification_status='approved' FOR UPDATE",
            (user_id,),
        )
        if not cursor.fetchone():
            db.rollback()
            flash("Only approved labour accounts can accept bookings.", "danger")
            return redirect(url_for("labour_dashboard"))

        cursor.execute(
            "SELECT booking_status, labour_id, customer_id "
            "FROM bookings WHERE id=%s FOR UPDATE",
            (booking_id,),
        )
        booking = cursor.fetchone()
        if (
            not booking
            or booking["booking_status"] != "Searching for Labour"
            or booking["labour_id"] is not None
        ):
            db.rollback()
            flash("This booking has already been taken by someone else.", "warning")
            return redirect(url_for("labour_dashboard"))

        cursor.execute(
            "SELECT id FROM labour_requests WHERE booking_id=%s AND labour_id=%s "
            "AND status='pending' FOR UPDATE",
            (booking_id, user_id),
        )
        if not cursor.fetchone():
            db.rollback()
            flash("You do not have a pending request for this booking.", "danger")
            return redirect(url_for("labour_dashboard"))

        elapsed = _booking_matching_elapsed_seconds(
            cursor, booking["customer_id"], booking_id, for_update=True
        )
        if elapsed is None:
            db.rollback()
            flash("Could not verify the booking request timeout.", "danger")
            return redirect(url_for("labour_dashboard"))
        if elapsed >= LABOUR_MATCH_TIMEOUT_SECONDS:
            cursor.execute(
                "UPDATE labour_requests SET status='rejected' "
                "WHERE booking_id=%s AND status='pending'",
                (booking_id,),
            )
            db.commit()
            request_expired = True
        else:
            cursor.execute(
                "UPDATE bookings SET booking_status='Accepted', labour_id=%s, assigned_at=NOW() "
                "WHERE id=%s AND booking_status='Searching for Labour' AND labour_id IS NULL",
                (user_id, booking_id),
            )
            if cursor.rowcount != 1:
                db.rollback()
                flash("This booking has already been taken by someone else.", "warning")
                return redirect(url_for("labour_dashboard"))

            cursor.execute(
                "UPDATE labour_requests SET status='accepted' "
                "WHERE booking_id=%s AND labour_id=%s AND status='pending'",
                (booking_id, user_id),
            )
            if cursor.rowcount != 1:
                raise RuntimeError("The labour request is no longer pending")

            cursor.execute(
                "UPDATE labour_requests SET status='rejected' "
                "WHERE booking_id=%s AND labour_id != %s AND status='pending'",
                (booking_id, user_id),
            )
            db.commit()
    except Exception:
        db.rollback()
        app.logger.exception("Booking claim could not be completed")
        flash("Could not accept this booking. Please try again.", "danger")
        return redirect(url_for("labour_dashboard"))
    finally:
        cursor.close()

    if request_expired:
        _refund_unmatched_platform_fee(booking_id)
        flash("This booking request expired and is no longer available.", "warning")
        return redirect(url_for("labour_dashboard"))
    flash("You have successfully accepted the booking request!", "success")
    return redirect(url_for("labour_dashboard"))

# ---------------- REJECT ----------------
@app.route("/reject/<int:booking_id>", methods=["POST"])
def reject_booking(booking_id):
    if session.get("role") != "labour" or not session.get("user_id"):
        return redirect(url_for("login"))
    _require_csrf_token()

    db = get_db()
    cursor = db.cursor()
    should_check_refund = False
    try:
        if not _transactional_tables_available(
            cursor, ("bookings", "labour_requests")
        ):
            flash("Booking request updates require transaction-safe tables.", "danger")
            return redirect(url_for("labour_dashboard"))

        db.begin()
        cursor.execute(
            "SELECT booking_status, labour_id FROM bookings WHERE id=%s FOR UPDATE",
            (booking_id,),
        )
        booking = cursor.fetchone()
        if (
            not booking
            or booking["booking_status"] != "Searching for Labour"
            or booking["labour_id"] is not None
        ):
            db.rollback()
            return redirect(url_for("labour_dashboard"))
        cursor.execute(
            "UPDATE labour_requests SET status='rejected' "
            "WHERE booking_id=%s AND labour_id=%s AND status='pending'",
            (booking_id, session["user_id"]),
        )
        if cursor.rowcount == 1:
            cursor.execute(
                "SELECT COUNT(*) AS count FROM labour_requests "
                "WHERE booking_id=%s AND status='pending'",
                (booking_id,),
            )
            should_check_refund = cursor.fetchone()["count"] == 0
        db.commit()
    except Exception:
        db.rollback()
        app.logger.exception("Labour request rejection failed")
        flash("Could not decline this booking request.", "danger")
    finally:
        cursor.close()
    if should_check_refund:
        _refund_unmatched_platform_fee(booking_id)
    return redirect(url_for("labour_dashboard"))

# ---------------- API: FETCH WORK LOCATION FOR BOOKING ----------------
@app.route("/api/booking/<int:booking_id>/location")
def api_booking_location(booking_id):
    if not session.get("user_id"):
        return jsonify({"success": False, "error": "Unauthorized"}), 401

    db = get_db()
    cursor = db.cursor()
    cursor.execute("""
        SELECT b.id, b.customer_id, b.labour_id, b.customer_latitude, b.customer_longitude, b.area, b.booking_status,
               u.name as customer_name, u.area as customer_area
        FROM bookings b
        JOIN users u ON b.customer_id = u.id
        WHERE b.id = %s
    """, (booking_id,))
    booking = cursor.fetchone()

    if not booking:
        cursor.close()
        return jsonify({"success": False, "error": "Booking not found"}), 404

    user_id = session.get("user_id")
    role = session.get("role")

    # Check access authorization:
    is_authorized = False
    if role == "admin":
        is_authorized = True
    elif role == "customer" and booking["customer_id"] == user_id:
        is_authorized = True
    elif role == "labour":
        cursor.execute(
            "SELECT id FROM users WHERE id=%s AND role='labour' "
            "AND verification_status='approved' AND COALESCE(is_blocked,0)=0",
            (user_id,),
        )
        worker_is_active = cursor.fetchone() is not None
        if worker_is_active and booking["labour_id"] == user_id:
            is_authorized = booking["booking_status"] in {
                "Accepted",
                "Inspection Started",
                "Estimate Sent",
                "Work Approved",
                "Work In Progress",
            }
        elif (
            worker_is_active
            and booking["booking_status"] == "Searching for Labour"
            and booking["labour_id"] is None
        ):
            cursor.execute(
                "SELECT id FROM labour_requests WHERE booking_id=%s AND labour_id=%s "
                "AND status='pending'",
                (booking_id, user_id),
            )
            is_authorized = cursor.fetchone() is not None

    cursor.close()

    if not is_authorized:
        return jsonify({"success": False, "error": "Forbidden"}), 403

    raw_lat = booking.get("customer_latitude")
    raw_lng = booking.get("customer_longitude")

    if raw_lat is None or raw_lng is None:
        return jsonify({
            "success": False,
            "has_location": False,
            "booking_id": booking["id"],
            "customer_name": booking["customer_name"],
            "area": booking.get("area") or booking.get("customer_area") or "Unknown",
            "message": "GPS coordinates not available for this request."
        })

    try:
        lat = float(raw_lat)
        lng = float(raw_lng)
        if (lat == 0.0 and lng == 0.0) or not (-90.0 <= lat <= 90.0) or not (-180.0 <= lng <= 180.0):
            return jsonify({
                "success": False,
                "has_location": False,
                "booking_id": booking["id"],
                "customer_name": booking["customer_name"],
                "area": booking.get("area") or booking.get("customer_area") or "Unknown",
                "message": "GPS coordinates not available for this request."
            })
    except (ValueError, TypeError):
        return jsonify({
            "success": False,
            "has_location": False,
            "booking_id": booking["id"],
            "message": "Invalid coordinates recorded."
        })

    directions_url = f"https://www.google.com/maps/dir/?api=1&destination={lat},{lng}"
    view_url = f"https://www.google.com/maps?q={lat},{lng}"

    return jsonify({
        "success": True,
        "has_location": True,
        "booking_id": booking["id"],
        "customer_name": booking["customer_name"],
        "area": booking.get("area") or booking.get("customer_area") or "Work Location",
        "latitude": lat,
        "longitude": lng,
        "directions_url": directions_url,
        "view_url": view_url
    })

# ---------------- LOGOUT ----------------
@app.route("/logout", methods=["POST"])
def logout():
    _require_csrf_token()
    session.clear()
    return redirect(url_for("login"))

# ---------------- ADMIN DASHBOARD ----------------
@app.route("/admin")
def admin_dashboard():
    if session.get("role") != "admin":
        return redirect(url_for("admin_login"))

    db = get_db()
    cursor = db.cursor()

    cursor.execute("SELECT COUNT(*) as count FROM users WHERE role='customer'")
    total_customers = cursor.fetchone()['count']

    cursor.execute("SELECT COUNT(*) as count FROM users WHERE role='labour'")
    total_labours = cursor.fetchone()['count']

    cursor.execute("SELECT COUNT(*) as count FROM bookings")
    total_bookings = cursor.fetchone()['count']

    cursor.execute("SELECT COUNT(*) as count FROM bookings WHERE booking_status='Completed'")
    completed_jobs = cursor.fetchone()['count']

    cursor.execute("SELECT SUM(platform_commission + amount) as total FROM bookings WHERE booking_status='Completed'")
    total_earnings = float(cursor.fetchone()['total'] or 0)

    cursor.execute("""
        SELECT id, name, mobile, category, city, aadhaar_number, id_proof_type, profile_photo, id_proof_image,
               aadhaar_front_image, aadhaar_back_image, address_proof_document, passbook_photo, verification_status, is_blocked
        FROM users WHERE role='labour' AND verification_status='pending' ORDER BY id DESC
    """)
    labours = cursor.fetchall()

    cursor.close()

    return render_template("admin.html",
                           active_tab="dashboard",
                           total_customers=total_customers,
                           total_labours=total_labours,
                           total_bookings=total_bookings,
                           completed_jobs=completed_jobs,
                           total_earnings=total_earnings,
                           labours=labours)


@app.route("/admin/emergency-alerts")
def admin_emergency_alerts():
    if session.get("role") != "admin":
        return redirect(url_for("admin_login"))
    cursor = get_db().cursor()
    try:
        emergency_alerts = _fetch_emergency_alerts(cursor)
    finally:
        cursor.close()
    return render_template(
        "admin.html",
        active_tab="emergency",
        emergency_alerts=emergency_alerts,
    )


@app.route("/api/admin/emergency-alerts")
def api_admin_emergency_alerts():
    if session.get("role") != "admin":
        return jsonify({"error": "Administrator access required."}), 403
    cursor = get_db().cursor()
    try:
        return jsonify({"alerts": _fetch_emergency_alerts(cursor)})
    finally:
        cursor.close()


@app.route("/api/admin/emergency-alerts/summary")
def api_admin_emergency_alert_summary():
    if session.get("role") != "admin":
        return jsonify({"error": "Administrator access required."}), 403
    cursor = get_db().cursor()
    try:
        cursor.execute(
            "SELECT COUNT(*) AS active_count, MAX(id) AS latest_alert_id "
            "FROM emergency_alerts WHERE status IN ('Active','Acknowledged')"
        )
        summary = cursor.fetchone() or {}
        return jsonify({
            "active_count": int(summary.get("active_count") or 0),
            "latest_alert_id": summary.get("latest_alert_id"),
        })
    finally:
        cursor.close()


@app.route("/api/admin/emergency-alerts/<int:alert_id>/status", methods=["POST"])
def update_emergency_alert_status(alert_id):
    if session.get("role") != "admin" or not session.get("user_id"):
        return jsonify({"error": "Administrator access required."}), 403
    _require_admin_csrf()
    data = request.get_json(silent=True) or {}
    new_status = data.get("status")
    if new_status not in EMERGENCY_ALERT_STATUSES:
        return jsonify({"error": "Invalid emergency alert status."}), 400

    db = get_db()
    cursor = db.cursor()
    try:
        db.begin()
        cursor.execute(
            "SELECT status FROM emergency_alerts WHERE id=%s FOR UPDATE",
            (alert_id,),
        )
        alert = cursor.fetchone()
        if not alert:
            db.rollback()
            return jsonify({"error": "Emergency alert not found."}), 404

        old_status = alert["status"]
        allowed_transitions = {
            "Active": {"Acknowledged", "Resolved"},
            "Acknowledged": {"Resolved"},
            "Resolved": set(),
        }
        if new_status == old_status:
            db.commit()
            return jsonify({"success": True, "status": old_status})
        if new_status not in allowed_transitions.get(old_status, set()):
            db.rollback()
            return jsonify({"error": "That status change is not allowed."}), 409

        if new_status == "Acknowledged":
            cursor.execute(
                "UPDATE emergency_alerts SET status='Acknowledged', "
                "acknowledged_at=CURRENT_TIMESTAMP, acknowledged_by_admin_id=%s, "
                "updated_at=CURRENT_TIMESTAMP WHERE id=%s",
                (session["user_id"], alert_id),
            )
        else:
            cursor.execute(
                "UPDATE emergency_alerts SET status='Resolved', "
                "resolved_at=CURRENT_TIMESTAMP, resolved_by_admin_id=%s, "
                "updated_at=CURRENT_TIMESTAMP WHERE id=%s",
                (session["user_id"], alert_id),
            )
        cursor.execute(
            "INSERT INTO emergency_alert_status_history "
            "(alert_id,from_status,to_status,changed_by_user_id,changed_by_role,changed_at) "
            "VALUES (%s,%s,%s,%s,'admin',CURRENT_TIMESTAMP)",
            (alert_id, old_status, new_status, session["user_id"]),
        )
        db.commit()
        return jsonify({"success": True, "status": new_status})
    except Exception:
        db.rollback()
        app.logger.exception("Emergency alert status update failed.")
        return jsonify({"error": "Could not update the emergency alert status."}), 500
    finally:
        cursor.close()

@app.route("/admin/users")
def admin_users():
    if session.get("role") != "admin": return redirect(url_for("admin_login"))
    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT id, name, mobile, role, is_blocked FROM users WHERE role='customer' ORDER BY id DESC")
    customers = cursor.fetchall()
    cursor.close()
    return render_template("admin.html", active_tab="users", customers=customers)

@app.route("/admin/labours")
def admin_labours():
    if session.get("role") != "admin": return redirect(url_for("admin_login"))
    db = get_db()
    cursor = db.cursor()
    cursor.execute("""
        SELECT id, name, mobile, category, city, aadhaar_number, id_proof_type, profile_photo, id_proof_image,
               aadhaar_front_image, aadhaar_back_image, address_proof_document, passbook_photo, verification_status, is_blocked
        FROM users WHERE role='labour' ORDER BY CASE WHEN verification_status='pending' THEN 1 ELSE 2 END, id DESC
    """)
    labours = cursor.fetchall()
    for l in labours:
        if 'base_rate' in l: l['base_rate'] = float(l['base_rate'] or 0)
        if 'current_rate' in l: l['current_rate'] = float(l['current_rate'] or 0)
        if 'wallet_balance' in l: l['wallet_balance'] = float(l['wallet_balance'] or 0)
    cursor.close()
    return render_template("admin.html", active_tab="labour", labours=labours)

@app.route("/admin/bookings")
def admin_bookings():
    if session.get("role") != "admin": return redirect(url_for("admin_login"))
    db = get_db()
    cursor = db.cursor()
    cursor.execute("""
        SELECT b.*, u1.name as customer_name, u2.name as labour_name
        FROM bookings b
        LEFT JOIN users u1 ON b.customer_id = u1.id
        LEFT JOIN users u2 ON b.labour_id = u2.id
        ORDER BY b.id DESC
    """)
    bookings_data = cursor.fetchall()
    for b in bookings_data:
        b['amount'] = float(b['amount'] or 0)
        b['commission'] = float(b['commission'] or 0)
        if 'platform_commission' in b: b['platform_commission'] = float(b['platform_commission'] or 0)
        if 'labour_earnings' in b: b['labour_earnings'] = float(b['labour_earnings'] or 0)
        if 'visiting_charge' in b: b['visiting_charge'] = float(b['visiting_charge'] or 0)
    cursor.close()
    return render_template("admin.html", active_tab="bookings", bookings=bookings_data)

@app.route("/admin/reviews")
def admin_reviews():
    if session.get("role") != "admin": return redirect(url_for("admin_login"))
    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT r.*, u1.name as customer_name, u2.name as labour_name FROM reviews r JOIN users u1 ON r.customer_id = u1.id JOIN users u2 ON r.labour_id = u2.id ORDER BY r.created_at DESC")
    reviews_data = cursor.fetchall()
    cursor.close()
    return render_template("admin.html", active_tab="reviews", reviews=reviews_data)


COMPLAINT_CATEGORIES = (
    "Payment Issue", "Service Quality", "Behaviour", "Safety", "Other"
)
COMPLAINT_STATUSES = ("Open", "In Review", "Resolved", "Rejected")


def _store_complaint_evidence(upload):
    if not upload or not upload.filename:
        return None
    extension = os.path.splitext(upload.filename)[1].lower()
    if extension != ".pdf":
        return _store_uploaded_image(upload, "complaint")

    content = upload.stream.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise ValueError("Evidence must be 5 MB or smaller.")
    if not content.startswith(b"%PDF-"):
        raise ValueError("The PDF evidence file is invalid.")
    filename = f"complaint_{uuid.uuid4().hex}.pdf"
    with open(os.path.join(app.config["UPLOAD_FOLDER"], filename), "xb") as evidence_file:
        evidence_file.write(content)
    return filename


def _complaint_booking_is_authorized(cursor, booking_id, user_id, role):
    if role == "customer":
        cursor.execute(
            "SELECT id FROM bookings WHERE id=%s AND customer_id=%s",
            (booking_id, user_id),
        )
    else:
        cursor.execute(
            "SELECT b.id FROM bookings b WHERE b.id=%s AND (b.labour_id=%s OR EXISTS "
            "(SELECT 1 FROM labour_requests lr WHERE lr.booking_id=b.id AND lr.labour_id=%s))",
            (booking_id, user_id, user_id),
        )
    return cursor.fetchone() is not None


@app.route("/complaints", methods=["GET", "POST"])
def customer_complaints():
    user_id = session.get("user_id")
    role = session.get("role")
    if not user_id or role not in {"customer", "labour"}:
        return redirect(url_for("login"))

    db = get_db()
    cursor = db.cursor()
    if request.method == "POST":
        _require_csrf_token()
        category = request.form.get("category", "")
        description = (request.form.get("description") or "").strip()
        try:
            booking_id = int(request.form.get("booking_id", ""))
        except (TypeError, ValueError):
            booking_id = 0
        if category not in COMPLAINT_CATEGORIES or not (10 <= len(description) <= 5000) or booking_id <= 0:
            cursor.close()
            flash("Select a booking and category, and provide a description of 10 to 5,000 characters.", "danger")
            return redirect(url_for("customer_complaints"))

        if not _complaint_booking_is_authorized(cursor, booking_id, user_id, role):
            cursor.close()
            abort(404)

        saved_evidence = None
        try:
            saved_evidence = _store_complaint_evidence(request.files.get("evidence"))
            db.begin()
            cursor.execute(
                "INSERT INTO complaints (booking_id,reporter_user_id,reporter_role,category,"
                "description,evidence_filename,status) VALUES (%s,%s,%s,%s,%s,%s,'Open')",
                (booking_id, user_id, role, category, description, saved_evidence),
            )
            complaint_id = cursor.lastrowid
            cursor.execute(
                "INSERT INTO complaint_status_history "
                "(complaint_id,from_status,to_status,changed_by_user_id,changed_by_role,note) "
                "VALUES (%s,NULL,'Open',%s,%s,'Complaint submitted')",
                (complaint_id, user_id, role),
            )
            db.commit()
            flash("Your complaint has been submitted to LabourMitra Admin.", "success")
        except ValueError as exc:
            db.rollback()
            if saved_evidence:
                try:
                    os.remove(os.path.join(app.config["UPLOAD_FOLDER"], saved_evidence))
                except OSError:
                    app.logger.warning("Could not remove an incomplete complaint upload.")
            flash(str(exc), "danger")
        except HTTPException:
            db.rollback()
            raise
        except Exception:
            db.rollback()
            if saved_evidence:
                try:
                    os.remove(os.path.join(app.config["UPLOAD_FOLDER"], saved_evidence))
                except OSError:
                    app.logger.warning("Could not remove an incomplete complaint upload.")
            app.logger.exception("Complaint submission failed.")
            flash("Your complaint could not be submitted. Please try again.", "danger")
        finally:
            try:
                cursor.close()
            except Exception:
                pass
        return redirect(url_for("customer_complaints"))

    if role == "customer":
        cursor.execute(
            "SELECT id,category,service_type,booking_status FROM bookings "
            "WHERE customer_id=%s ORDER BY id DESC LIMIT 100",
            (user_id,),
        )
    else:
        cursor.execute(
            "SELECT DISTINCT b.id,b.category,b.service_type,b.booking_status FROM bookings b "
            "LEFT JOIN labour_requests lr ON lr.booking_id=b.id "
            "WHERE b.labour_id=%s OR lr.labour_id=%s ORDER BY b.id DESC LIMIT 100",
            (user_id, user_id),
        )
    bookings = cursor.fetchall()
    cursor.execute(
        "SELECT id,booking_id,category,description,status,resolution_notes,"
        "evidence_filename,created_at,updated_at FROM complaints "
        "WHERE reporter_user_id=%s ORDER BY created_at DESC,id DESC LIMIT 100",
        (user_id,),
    )
    complaints = cursor.fetchall()
    cursor.close()
    return render_template(
        "complaints.html",
        bookings=bookings,
        complaints=complaints,
        categories=COMPLAINT_CATEGORIES,
    )


@app.route("/complaints/<int:complaint_id>/evidence")
def complaint_evidence(complaint_id):
    user_id = session.get("user_id")
    if not user_id:
        abort(404)
    cursor = get_db().cursor()
    try:
        cursor.execute(
            "SELECT reporter_user_id,evidence_filename FROM complaints WHERE id=%s",
            (complaint_id,),
        )
        complaint = cursor.fetchone()
    finally:
        cursor.close()
    if (
        not complaint
        or not complaint.get("evidence_filename")
        or (session.get("role") != "admin" and str(complaint["reporter_user_id"]) != str(user_id))
    ):
        abort(404)
    folder = _existing_upload_folder(complaint["evidence_filename"])
    if not folder:
        abort(404)
    response = send_from_directory(
        folder, complaint["evidence_filename"], as_attachment=True,
        mimetype="application/octet-stream",
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "private, no-store"
    return response


@app.route("/admin/complaints")
def admin_complaints():
    if session.get("role") != "admin":
        return redirect(url_for("admin_login"))
    cursor = get_db().cursor()
    try:
        cursor.execute(
            "SELECT c.*,u.name AS reporter_name,u.mobile AS reporter_mobile "
            "FROM complaints c JOIN users u ON u.id=c.reporter_user_id "
            "ORDER BY CASE c.status WHEN 'Open' THEN 0 WHEN 'In Review' THEN 1 ELSE 2 END,"
            "c.created_at DESC LIMIT 300"
        )
        complaints = cursor.fetchall()
    finally:
        cursor.close()
    return render_template("admin.html", active_tab="complaints", complaints=complaints)


@app.route("/admin/complaints/<int:complaint_id>/update", methods=["POST"])
def update_complaint(complaint_id):
    if session.get("role") != "admin" or not session.get("user_id"):
        return redirect(url_for("admin_login"))
    _require_admin_csrf()
    status = request.form.get("status", "")
    notes = (request.form.get("resolution_notes") or "").strip()
    if status not in COMPLAINT_STATUSES or len(notes) > 5000:
        abort(400, description="Select a valid status and keep notes within 5,000 characters.")
    db = get_db()
    cursor = db.cursor()
    try:
        db.begin()
        cursor.execute("SELECT status FROM complaints WHERE id=%s FOR UPDATE", (complaint_id,))
        complaint = cursor.fetchone()
        if not complaint:
            db.rollback()
            abort(404)
        previous = complaint["status"]
        cursor.execute(
            "UPDATE complaints SET status=%s,resolution_notes=%s,resolved_by_admin_id=%s "
            "WHERE id=%s",
            (status, notes or None, session["user_id"] if status in {"Resolved", "Rejected"} else None, complaint_id),
        )
        if status != previous or notes:
            cursor.execute(
                "INSERT INTO complaint_status_history "
                "(complaint_id,from_status,to_status,changed_by_user_id,changed_by_role,note) "
                "VALUES (%s,%s,%s,%s,'admin',%s)",
                (complaint_id, previous, status, session["user_id"], notes or None),
            )
        db.commit()
        flash("Complaint updated.", "success")
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        app.logger.exception("Complaint update failed.")
        flash("Complaint could not be updated.", "danger")
    finally:
        cursor.close()
    return redirect(url_for("admin_complaints"))


def _load_invoice(booking_id):
    user_id = session.get("user_id")
    role = session.get("role")
    if not user_id or role not in {"customer", "labour"}:
        abort(404)
    cursor = get_db().cursor()
    try:
        cursor.execute(
            "SELECT b.*,c.name AS customer_name,c.mobile AS customer_mobile,"
            "l.name AS labour_name,l.mobile AS labour_mobile "
            "FROM bookings b JOIN users c ON c.id=b.customer_id "
            "LEFT JOIN users l ON l.id=b.labour_id WHERE b.id=%s",
            (booking_id,),
        )
        booking = cursor.fetchone()
        if (
            not booking
            or (role == "customer" and str(booking["customer_id"]) != str(user_id))
            or (role == "labour" and str(booking.get("labour_id")) != str(user_id))
        ):
            abort(404)
        if booking.get("booking_status") != "Completed" or not booking.get("work_cost_paid"):
            abort(404)

        cursor.execute(
            "SELECT type,amount,description,created_at FROM transactions "
            "WHERE user_id=%s AND type='debit' AND description IN (%s,%s,%s,%s) "
            "ORDER BY created_at ASC",
            (
                booking["customer_id"],
                f"Platform fee for Booking #{booking_id}",
                f"Wallet platform fee for Booking #{booking_id}",
                f"Visiting charge for Booking #{booking_id}",
                f"Final payment for Booking #{booking_id}",
            ),
        )
        ledger_rows = cursor.fetchall()
        ledger = {}
        for row in ledger_rows:
            description = row.get("description") or ""
            component = (
                "platform_fee" if "platform fee" in description.lower()
                else "visiting_charge" if "visiting charge" in description.lower()
                else "final_work"
            )
            ledger.setdefault(component, []).append(row)

        cursor.execute(
            "SELECT purpose,amount_paise,currency,status,razorpay_payment_id,created_at "
            "FROM payment_orders WHERE booking_id=%s ORDER BY id ASC",
            (booking_id,),
        )
        orders = cursor.fetchall()
    finally:
        cursor.close()

    components = []
    definitions = (
        ("Platform fee", "platform_fee", booking.get("commission"), booking.get("payment_status") == "Paid"),
        ("Visiting charge", "visiting_charge", booking.get("visiting_charge"), bool(booking.get("visiting_charge_paid"))),
        ("Labour / service charges", "final_work", booking.get("final_work_cost"), bool(booking.get("work_cost_paid"))),
    )
    total = Decimal("0.00")
    for label, key, recorded_charge, marked_paid in definitions:
        entries = ledger.get(key, [])
        orders_for_component = [o for o in orders if o.get("purpose") == key and o.get("status") == "captured"]
        if key == "platform_fee" and not entries and not orders_for_component and not marked_paid:
            continue
        transaction_total = sum((Decimal(str(row["amount"])) for row in entries), Decimal("0.00"))
        order_total = sum((Decimal(int(row["amount_paise"])) / Decimal("100") for row in orders_for_component), Decimal("0.00"))
        amount = transaction_total if entries else order_total
        if amount == 0 and recorded_charge not in (None, "") and marked_paid:
            amount = Decimal(str(recorded_charge))
        if key == "visiting_charge" and not marked_paid:
            amount = Decimal("0.00")
        if key == "final_work" and not marked_paid:
            amount = Decimal("0.00")
        has_payment_record = bool(entries or orders_for_component or (marked_paid and recorded_charge not in (None, "")))
        status = "Paid" if marked_paid and has_payment_record else "Not paid"
        components.append({"label": label, "amount": amount, "status": status})
        if status == "Paid":
            total += amount

    payable_components = [item for item in components if item["amount"] > 0]
    paid_components = [item for item in payable_components if item["status"] == "Paid"]
    invoice_payment_status = (
        "Paid"
        if payable_components and len(paid_components) == len(payable_components)
        else "Partially paid"
        if paid_components
        else "Not paid"
    )
    invoice = {
        "number": f"LM-INV-{int(booking_id):08d}",
        "booking": booking,
        "components": components,
        "discount": None,
        "total": total,
        "payment_status": invoice_payment_status,
    }
    return invoice


@app.route("/booking/<int:booking_id>/invoice")
def booking_invoice(booking_id):
    invoice = _load_invoice(booking_id)
    return render_template("invoice.html", invoice=invoice)


@app.route("/booking/<int:booking_id>/invoice/download")
def download_booking_invoice(booking_id):
    invoice = _load_invoice(booking_id)
    response = app.make_response(render_template("invoice.html", invoice=invoice, download=True))
    response.headers["Content-Disposition"] = f'attachment; filename="{invoice["number"]}.html"'
    response.headers["Cache-Control"] = "private, no-store"
    return response


@app.route("/labour/invoices")
def labour_invoices():
    if session.get("role") != "labour" or not session.get("user_id"):
        return redirect(url_for("login"))
    cursor = get_db().cursor()
    try:
        cursor.execute(
            "SELECT b.id,b.booking_date,b.created_at,b.category,b.service_type,b.final_work_cost,"
            "b.payment_status FROM bookings b WHERE b.labour_id=%s "
            "AND b.booking_status='Completed' AND COALESCE(b.work_cost_paid,0)=1 "
            "ORDER BY b.id DESC",
            (session["user_id"],),
        )
        bookings = cursor.fetchall()
    finally:
        cursor.close()
    return render_template("labour_invoices.html", bookings=bookings)

@app.route("/admin/settings")
def admin_settings():
    if session.get("role") != "admin": return redirect(url_for("admin_login"))
    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT * FROM settings")
    settings = cursor.fetchall()
    settings_dict = {s['setting_key']: s['setting_value'] for s in settings}
    cursor.close()
    return render_template("admin.html", active_tab="settings", settings=settings_dict)

@app.route("/admin/payouts")
def admin_payouts():
    if session.get("role") != "admin": return redirect(url_for("admin_login"))
    db = get_db()
    cursor = db.cursor()

    # Rejected estimates can still have an earned, paid visiting charge.
    cursor.execute("""
        SELECT b.*, u1.name as customer_name, u2.name as labour_name,
               u2.upi_id, u2.bank_acc_no, u2.ifsc_code, u2.acc_holder_name,
               u2.phonepe_gpay_no, u2.passbook_photo
        FROM bookings b
        JOIN users u1 ON b.customer_id = u1.id
        JOIN users u2 ON b.labour_id = u2.id
        WHERE b.booking_status = 'Completed'
           OR (b.booking_status = 'Rejected by Customer'
               AND COALESCE(b.visiting_charge_paid, 0) = 1)
        ORDER BY b.id DESC
    """)
    payouts = cursor.fetchall()

    total_paid = 0.0
    total_pending = 0.0
    total_commission = 0.0

    for p in payouts:
        p['final_work_cost'] = float(p['final_work_cost'] or 0)
        p['platform_commission'] = float(p['platform_commission'] or 0)
        p['labour_earnings'] = float(p['labour_earnings'] or 0)

        total_commission += p['platform_commission']
        if p['payout_status'] == 'paid':
            total_paid += p['labour_earnings']
        else:
            total_pending += p['labour_earnings']

    cursor.close()
    return render_template("admin.html", active_tab="payouts", payouts=payouts,
                           total_paid=total_paid, total_pending=total_pending,
                           total_commission=total_commission)

@app.route("/admin/payout/update", methods=["POST"])
def update_payout():
    if session.get("role") != "admin" or not session.get("user_id"):
        return redirect(url_for("admin_login"))
    _require_admin_csrf()

    booking_id = request.form.get("booking_id")
    payout_reference = request.form.get("payout_reference")
    admin_note = request.form.get("admin_note")

    db = get_db()
    cursor = db.cursor()
    try:
        if not _transactional_tables_available(
            cursor, ("bookings", "users", "transactions", "labour_wallet_transactions")
        ):
            flash("Payout updates require transaction-safe accounting tables.", "danger")
            return redirect(url_for("admin_payouts"))

        db.begin()
        cursor.execute("""
            SELECT labour_id, labour_earnings, payout_status
            FROM bookings
            WHERE id=%s AND (
                booking_status='Completed'
                OR (booking_status='Rejected by Customer'
                    AND COALESCE(visiting_charge_paid, 0)=1)
            )
            FOR UPDATE
        """, (booking_id,))
        booking = cursor.fetchone()
        if not booking or not booking["labour_id"]:
            db.rollback()
            flash("Completed booking or labour account not found.", "danger")
            return redirect(url_for("admin_payouts"))
        if str(booking.get("payout_status") or "").lower() == "paid":
            db.rollback()
            flash("This booking payout has already been processed.", "warning")
            return redirect(url_for("admin_payouts"))

        labour_id = booking["labour_id"]
        earnings = _money_amount(booking["labour_earnings"], allow_zero=True)
        if earnings <= 0:
            db.rollback()
            flash("Booking has no payable labour earnings.", "danger")
            return redirect(url_for("admin_payouts"))

        cursor.execute("""
            UPDATE bookings
            SET payout_status='paid', payout_date=NOW(), payout_reference=%s, admin_note=%s
            WHERE id=%s AND (
                booking_status='Completed'
                OR (booking_status='Rejected by Customer'
                    AND COALESCE(visiting_charge_paid, 0)=1)
            )
              AND LOWER(COALESCE(payout_status, '')) <> 'paid'
        """, (payout_reference, admin_note, booking_id))
        if cursor.rowcount != 1:
            raise RuntimeError("Booking payout was already processed")

        cursor.execute(
            "UPDATE users SET wallet_balance=COALESCE(wallet_balance,0)+%s, "
            "pending_payout=GREATEST(0.00,COALESCE(pending_payout,0)-%s) WHERE id=%s",
            (earnings, earnings, labour_id),
        )
        if cursor.rowcount != 1:
            raise RuntimeError("Labour account not found")

        cursor.execute("""
            UPDATE labour_wallet_transactions
            SET payment_status = 'Paid'
            WHERE booking_id = %s AND labour_id = %s AND transaction_type = 'earning'
        """, (booking_id, labour_id))
        if cursor.rowcount == 0:
            cursor.execute("""
                INSERT INTO labour_wallet_transactions (labour_id, booking_id, amount, transaction_type, payment_status)
                VALUES (%s, %s, %s, 'earning', 'Paid')
            """, (labour_id, booking_id, earnings))

        cursor.execute("""
            INSERT INTO transactions (user_id, type, amount, description)
            VALUES (%s, 'credit', %s, %s)
        """, (
            labour_id,
            earnings,
            f"Payout received for Booking #{booking_id} (Ref: {payout_reference})",
        ))

        db.commit()
        flash(f"Payout for Booking #{booking_id} marked as Paid! Wallet and earnings updated.", "success")
    except Exception:
        db.rollback()
        app.logger.exception("Payout update failed")
        flash("Payout update failed; no wallet changes were committed.", "danger")
    finally:
        cursor.close()

    return redirect(url_for("admin_payouts"))



# ---------------- ADMIN UPDATE VERIFICATION ----------------
@app.route("/admin/verify/<int:labour_id>/<status>", methods=["POST"])
def update_verification(labour_id, status):
    if session.get("role") != "admin":
        return redirect(url_for("admin_login"))
    _require_admin_csrf()

    # Standardize on 'approved' and 'rejected'. Treat legacy 'verified' as 'approved'
    if status == 'verified':
        status = 'approved'

    if status not in ['approved', 'rejected']:
        flash("Invalid status update requested.", "danger")
        return redirect(request.referrer or url_for("admin_dashboard"))

    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute(
            "UPDATE users SET verification_status=%s WHERE id=%s AND role='labour'",
            (status, labour_id),
        )
        if cursor.rowcount != 1:
            db.rollback()
            flash("Labour worker was not found; no verification change was made.", "warning")
        else:
            db.commit()
            flash(
                "Worker has been marked Verified." if status == "approved"
                else "Worker has been marked Rejected. The account and records were retained.",
                "success" if status == "approved" else "warning",
            )
    except Exception:
        db.rollback()
        app.logger.exception("Labour verification status could not be updated.")
        flash("Verification status could not be updated.", "danger")
    finally:
        cursor.close()

    return redirect(request.referrer or url_for("admin_dashboard"))

@app.route("/admin/delete_labour/<int:labour_id>", methods=["POST"])
def delete_labour(labour_id):
    if session.get("role") != "admin":
        return redirect(url_for("admin_login"))
    _require_admin_csrf()

    db = get_db()
    cursor = db.cursor()

    try:
        # 1. Fetch file paths before deleting the record
        cursor.execute(
            "SELECT profile_photo, id_proof_image, aadhaar_front_image, aadhaar_back_image, "
            "address_proof_document, passbook_photo FROM users WHERE id=%s",
            (labour_id,),
        )
        user = cursor.fetchone()

        if user:
            # Emergency records are retained for audit/history. A hard delete
            # would violate their restrictive user foreign key and must not
            # remove uploaded files before the database rejects it.
            cursor.execute(
                "SELECT TABLE_NAME FROM information_schema.TABLES "
                "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='emergency_alerts'"
            )
            emergency_table = cursor.fetchone()
            if emergency_table:
                cursor.execute(
                    "SELECT id FROM emergency_alerts WHERE user_id=%s LIMIT 1",
                    (labour_id,),
                )
                if cursor.fetchone():
                    flash(
                        "This account has emergency history and cannot be permanently deleted. "
                        "Block the account to prevent sign-in while retaining its records.",
                        "warning",
                    )
                    return redirect(request.referrer or url_for("admin_labours"))

            cursor.execute(
                "SELECT TABLE_NAME FROM information_schema.TABLES "
                "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='complaints'"
            )
            complaints_table = cursor.fetchone()
            if complaints_table:
                cursor.execute(
                    "SELECT id FROM complaints WHERE reporter_user_id=%s LIMIT 1",
                    (labour_id,),
                )
                if cursor.fetchone():
                    flash(
                        "This account has complaint history and cannot be permanently deleted. "
                        "Block the account to prevent sign-in while retaining its records.",
                        "warning",
                    )
                    return redirect(request.referrer or url_for("admin_labours"))

            # 2. Delete files from disk
            file_fields = [
                'profile_photo',
                'id_proof_image',
                'aadhaar_front_image',
                'aadhaar_back_image',
                'address_proof_document',
                'passbook_photo',
            ]
            for field in file_fields:
                file_name = user.get(field)
                if file_name:
                    folder = _existing_upload_folder(file_name)
                    if folder:
                        file_path = os.path.join(folder, file_name)
                        try:
                            os.remove(file_path)
                        except OSError:
                            app.logger.warning("Could not remove a labour upload during account deletion.")

            # 3. Delete from database
            cursor.execute("DELETE FROM users WHERE id=%s", (labour_id,))
            db.commit()
            flash("Labour record and associated documents have been permanently deleted.", "success")
        else:
            flash("Labour record not found.", "warning")

    except Exception as e:
        db.rollback()
        flash(f"Error during deletion: {str(e)}", "danger")
    finally:
        cursor.close()

    return redirect(request.referrer or url_for("admin_labours"))

# ---------------- ADMIN TOGGLE BLOCK ----------------
@app.route("/admin/toggle_block/<int:user_id>", methods=["POST"])
def toggle_block(user_id):
    if session.get("role") != "admin":
        return redirect(url_for("admin_login"))
    _require_admin_csrf()

    db = get_db()
    cursor = db.cursor()
    cursor.execute("UPDATE users SET is_blocked = NOT is_blocked WHERE id=%s", (user_id,))
    db.commit()
    cursor.close()
    return redirect(request.referrer or url_for("admin_users"))

# ---------------- ADMIN SETTINGS ----------------
@app.route("/admin/settings", methods=["POST"])
def update_settings():
    if session.get("role") != "admin":
        return redirect(url_for("admin_login"))
    _require_admin_csrf()

    vc = request.form.get("visiting_charge")
    cp = request.form.get("commission_percent")

    db = get_db()
    cursor = db.cursor()
    cursor.execute("REPLACE INTO settings (setting_key, setting_value) VALUES ('visiting_charge', %s)", (vc,))
    cursor.execute("REPLACE INTO settings (setting_key, setting_value) VALUES ('commission_percent', %s)", (cp,))
    db.commit()
    cursor.close()

    return redirect(url_for("admin_settings"))



# ---------------- ADD REVIEW ----------------
@app.route("/review/<int:booking_id>", methods=["POST"])
def add_review(booking_id):
    if session.get("role") != "customer" or not session.get("user_id"):
        return redirect(url_for("login"))
    _require_csrf_token()

    try:
        rating = int(request.form.get("rating", ""))
    except (TypeError, ValueError):
        rating = 0
    comment = request.form.get("comment", "")
    if rating not in {1, 2, 3, 4, 5} or not isinstance(comment, str):
        flash("Enter a valid rating and review.", "danger")
        return redirect(url_for("customer_bookings"))
    comment = comment.strip()
    if not comment or len(comment) > 2000:
        flash("Review comments must be 1–2000 characters.", "danger")
        return redirect(url_for("customer_bookings"))

    db = get_db()
    cursor = db.cursor()
    try:
        if not _transactional_tables_available(cursor, ("bookings", "reviews", "users")):
            return "Reviews require transaction-safe database tables.", 503

        db.begin()
        cursor.execute(
            "SELECT labour_id FROM bookings WHERE id=%s AND customer_id=%s "
            "AND booking_status='Completed' AND COALESCE(work_cost_paid,0)=1 FOR UPDATE",
            (booking_id, session["user_id"]),
        )
        booking = cursor.fetchone()
        if not booking or not booking["labour_id"]:
            db.rollback()
            flash("Only the customer of a completed, paid booking may leave a review.", "warning")
            return redirect(url_for("customer_bookings"))

        cursor.execute(
            "SELECT id FROM reviews WHERE booking_id=%s LIMIT 1 FOR UPDATE",
            (booking_id,),
        )
        if cursor.fetchone():
            db.rollback()
            flash("A review has already been submitted for this booking.", "warning")
            return redirect(url_for("customer_bookings"))

        cursor.execute("""
            INSERT INTO reviews (booking_id, customer_id, labour_id, rating, comment)
            VALUES (%s, %s, %s, %s, %s)
        """, (booking_id, session["user_id"], booking["labour_id"], rating, comment))

        cursor.execute("""
            UPDATE users SET
                average_rating = (SELECT AVG(rating) FROM reviews WHERE labour_id = %s),
                total_reviews = (SELECT COUNT(*) FROM reviews WHERE labour_id = %s)
            WHERE id = %s
        """, (booking["labour_id"], booking["labour_id"], booking["labour_id"]))
        if cursor.rowcount != 1:
            raise RuntimeError("Labour account not found while updating review rating.")

        db.commit()
    except Exception:
        db.rollback()
        app.logger.exception("Booking review could not be saved.")
        flash("Review could not be saved. Please try again.", "danger")
    finally:
        cursor.close()
    return redirect(url_for("customer_bookings"))

# ---------------- API: LABOUR REVIEWS ----------------
@app.route("/api/labour_reviews/<int:labour_id>")
def labour_reviews(labour_id):
    db = get_db()
    cursor = db.cursor()
    cursor.execute("""
        SELECT r.rating, r.comment, u.name as customer_name, DATE_FORMAT(r.created_at, '%Y-%m-%d') as date
        FROM reviews r
        JOIN users u ON r.customer_id = u.id
        WHERE r.labour_id = %s
        ORDER BY r.created_at DESC
        LIMIT 10
    """, (labour_id,))
    reviews = cursor.fetchall()
    return jsonify(reviews)

# ---------------- COMMUNICATION SYSTEM ----------------

@app.route("/api/request_call/<int:booking_id>", methods=["POST"])
def request_call(booking_id):
    if (
        not session.get("user_id")
        or session.get("role") not in {"customer", "labour"}
    ):
        return jsonify({"success": False, "error": "Login required"}), 401
    _require_csrf_token()

    db = get_db()
    cursor = db.cursor()
    try:
        if not _transactional_tables_available(cursor, ("bookings", "call_requests")):
            return jsonify({"success": False, "error": "Call requests are temporarily unavailable."}), 503

        db.begin()
        cursor.execute(
            "SELECT customer_id, labour_id, booking_status FROM bookings "
            "WHERE id=%s FOR UPDATE",
            (booking_id,),
        )
        booking = cursor.fetchone()
        if not booking:
            db.rollback()
            return jsonify({"success": False, "error": "Booking not found"}), 404

        requester_id = session["user_id"]
        is_customer = (
            session["role"] == "customer"
            and str(booking["customer_id"]) == str(requester_id)
        )
        is_labour = (
            session["role"] == "labour"
            and str(booking["labour_id"]) == str(requester_id)
        )
        if not (is_customer or is_labour):
            db.rollback()
            return jsonify({"success": False, "error": "Forbidden"}), 403
        if booking["booking_status"] not in {
            "Accepted", "Inspection Started", "Estimate Sent", "Work Approved",
            "Work In Progress", "Completed",
        }:
            db.rollback()
            return jsonify({"success": False, "error": "Calls are unavailable for this booking."}), 409

        receiver_id = booking["labour_id"] if is_customer else booking["customer_id"]
        if receiver_id is None:
            db.rollback()
            return jsonify({"success": False, "error": "No assigned booking participant."}), 409

        cursor.execute(
            "SELECT id FROM call_requests "
            "WHERE booking_id=%s AND requester_id=%s AND status='pending' LIMIT 1",
            (booking_id, requester_id),
        )
        if cursor.fetchone():
            db.rollback()
            return jsonify({"success": False, "error": "Call request already pending"}), 400

        cursor.execute(
            "INSERT INTO call_requests (booking_id, requester_id, receiver_id) "
            "VALUES (%s, %s, %s)",
            (booking_id, requester_id, receiver_id),
        )
        db.commit()
        return jsonify({"success": True, "message": "Call request sent to LabourMitra Support"})
    except Exception:
        db.rollback()
        app.logger.exception("Call request could not be saved.")
        return jsonify({"success": False, "error": "Call request could not be saved."}), 500
    finally:
        cursor.close()

@app.route("/api/messages/<int:booking_id>", methods=["POST"])
def get_messages(booking_id):
    if not session.get("user_id") or session.get("role") not in {"customer", "labour"}:
        return jsonify({"error": "Unauthorized"}), 401
    _require_csrf_token()

    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute(
            "SELECT customer_id, labour_id FROM bookings WHERE id=%s",
            (booking_id,),
        )
        booking = cursor.fetchone()
        if not booking:
            return jsonify({"error": "Booking not found"}), 404

        user_id = session["user_id"]
        is_customer = (
            session["role"] == "customer"
            and str(booking["customer_id"]) == str(user_id)
        )
        is_labour = (
            session["role"] == "labour"
            and str(booking["labour_id"]) == str(user_id)
        )
        if not (is_customer or is_labour):
            return jsonify({"error": "Forbidden"}), 403

        cursor.execute("""
            SELECT m.*, u.name as sender_name
            FROM messages m
            JOIN users u ON m.sender_id = u.id
            WHERE m.booking_id = %s
            ORDER BY m.created_at ASC
        """, (booking_id,))
        msgs = cursor.fetchall()

        cursor.execute(
            "UPDATE messages SET is_read=1 WHERE booking_id=%s AND receiver_id=%s",
            (booking_id, user_id),
        )
        db.commit()
    finally:
        cursor.close()

    # Format for JSON
    for m in msgs:
        m['created_at'] = m['created_at'].strftime("%Y-%m-%d %H:%M")

    return jsonify(msgs)

@app.route("/api/send_message/<int:booking_id>", methods=["POST"])
def send_message(booking_id):
    if not session.get("user_id") or session.get("role") not in {"customer", "labour"}:
        return jsonify({"success": False}), 401
    _require_csrf_token()

    msg_text = request.form.get("message", "")
    if not isinstance(msg_text, str) or not msg_text.strip() or len(msg_text) > 2000:
        return jsonify({"success": False}), 400
    msg_text = msg_text.strip()

    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute(
            "SELECT customer_id, labour_id FROM bookings WHERE id=%s",
            (booking_id,),
        )
        booking = cursor.fetchone()
        if not booking:
            return jsonify({"success": False, "error": "Booking not found"}), 404

        user_id = session["user_id"]
        is_customer = (
            session["role"] == "customer"
            and str(booking["customer_id"]) == str(user_id)
        )
        is_labour = (
            session["role"] == "labour"
            and str(booking["labour_id"]) == str(user_id)
        )
        if not (is_customer or is_labour):
            return jsonify({"success": False, "error": "Forbidden"}), 403

        receiver_id = booking["labour_id"] if is_customer else booking["customer_id"]
        if receiver_id is None:
            return jsonify({
                "success": False,
                "error": "No conversation participant is assigned.",
            }), 409
        cursor.execute("""
            INSERT INTO messages (booking_id, sender_id, receiver_id, message_text)
            VALUES (%s, %s, %s, %s)
        """, (booking_id, user_id, receiver_id, msg_text))

        db.commit()
    finally:
        cursor.close()
    return jsonify({"success": True})

# Admin routes for call requests
@app.route("/admin/call_requests")
def admin_call_requests():
    if session.get("role") != "admin":
        return redirect(url_for("admin_login"))

    db = get_db()
    cursor = db.cursor()
    cursor.execute("""
        SELECT cr.*, b.category,
               u1.name as requester_name, u1.mobile as requester_mobile,
               u2.name as receiver_name, u2.mobile as receiver_mobile
        FROM call_requests cr
        JOIN bookings b ON cr.booking_id = b.id
        JOIN users u1 ON cr.requester_id = u1.id
        JOIN users u2 ON cr.receiver_id = u2.id
        ORDER BY cr.created_at DESC
    """)
    call_requests = cursor.fetchall()
    cursor.close()

    return render_template("admin.html", active_tab="calls", call_requests=call_requests)

@app.route("/admin/call_requests/update/<int:request_id>/<status>", methods=["POST"])
def update_call_status(request_id, status):
    if session.get("role") != "admin":
        return redirect(url_for("admin_login"))
    _require_admin_csrf()
    if status not in {"completed", "cancelled"}:
        abort(400, description="Invalid call request status.")

    db = get_db()
    cursor = db.cursor()
    cursor.execute("UPDATE call_requests SET status=%s WHERE id=%s", (status, request_id))
    db.commit()
    cursor.close()

    flash(f"Call request status updated to {status}", "success")
    return redirect(url_for("admin_call_requests"))

# ---------------- LABOUR PROFILE EDIT ----------------

@app.route("/labour/edit_profile")
def labour_edit_profile():
    if session.get("role") != "labour":
        return redirect(url_for("login"))

    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT * FROM users WHERE id=%s", (session["user_id"],))
    user = cursor.fetchone()
    cursor.close()

    return render_template("labour_edit_profile.html",
                           user=user,
                           categories=CATEGORIES,
                           areas=AREAS)

@app.route("/labour/update_profile", methods=["POST"])
def update_labour_profile():
    if session.get("role") != "labour" or not session.get("user_id"):
        return redirect(url_for("login"))
    _require_csrf_token()

    user_id = session["user_id"]
    name = request.form.get("name")
    category = request.form.get("category")
    area = request.form.get("area")
    upi_id = request.form.get("upi_id")
    phonepe_gpay_no = request.form.get("phonepe_gpay_no")
    bank_acc_no = request.form.get("bank_acc_no")
    ifsc_code = request.form.get("ifsc_code")
    acc_holder_name = request.form.get("acc_holder_name")

    update_fields = [
        "name=%s", "category=%s", "area=%s", "upi_id=%s",
        "phonepe_gpay_no=%s", "bank_acc_no=%s", "ifsc_code=%s", "acc_holder_name=%s"
    ]
    params = [name, category, area, upi_id, phonepe_gpay_no, bank_acc_no, ifsc_code, acc_holder_name]
    saved_uploads = []
    db = None
    cursor = None

    try:
        profile_photo = _store_uploaded_image(request.files.get("profile_photo"), "profile")
        if profile_photo:
            saved_uploads.append(profile_photo)
            update_fields.append("profile_photo=%s")
            params.append(profile_photo)

        passbook_photo = _store_uploaded_image(request.files.get("passbook_photo"), "passbook")
        if passbook_photo:
            saved_uploads.append(passbook_photo)
            update_fields.append("passbook_photo=%s")
            params.append(passbook_photo)

        db = get_db()
        cursor = db.cursor()
        params.append(user_id)

        query = f"UPDATE users SET {', '.join(update_fields)} WHERE id=%s"
        cursor.execute(query, tuple(params))
        db.commit()
    except ValueError as error:
        for filename in saved_uploads:
            try:
                os.remove(os.path.join(app.config["UPLOAD_FOLDER"], filename))
            except OSError:
                app.logger.warning("Could not remove a rejected profile upload.")
        flash(str(error), "danger")
        return redirect(url_for("labour_edit_profile"))
    except Exception:
        if db:
            db.rollback()
        for filename in saved_uploads:
            try:
                os.remove(os.path.join(app.config["UPLOAD_FOLDER"], filename))
            except OSError:
                app.logger.warning("Could not remove an abandoned profile upload.")
        app.logger.exception("Labour profile update failed.")
        flash("Profile update failed. Please try again.", "danger")
        return redirect(url_for("labour_edit_profile"))
    finally:
        if cursor:
            cursor.close()

    session["name"] = name # Update session name
    flash("Profile and payment details updated successfully!", "success")
    return redirect(url_for("labour_edit_profile"))


if __name__ == "__main__":
    app.run(debug=False, host='127.0.0.1', port=5000)
