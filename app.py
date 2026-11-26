import calendar
import hmac
import re
import secrets
import threading
import time as monotonic_time
from datetime import date, datetime, time, timedelta, timezone
from functools import wraps
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import bcrypt
import click
from flask import Flask, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash  # hanya untuk memverifikasi hash lama (migrasi ke bcrypt)
from mysql.connector import IntegrityError

from config import Config
from markupsafe import escape

from database import DatabaseConnectionError, get_db, query_all, query_one


BCRYPT_ROUNDS = 12
BCRYPT_PREFIXES = ("$2a$", "$2b$", "$2y$")
BCRYPT_MAX_BYTES = 72  # batas algoritma bcrypt

# ---------------- REGISTRASI ADMINISTRATOR (BOOTSTRAP) ----------------
# Hanya berlaku bila BOOTSTRAP_ADMIN_TOKEN diisi di .env DAN belum ada akun admin.
ADMIN_FULL_NAME_MAX = 100          # sama dengan users.full_name varchar(100)
ADMIN_USERNAME_MAX = 50            # sama dengan users.username varchar(50)
ADMIN_USERNAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{2,49}")
ADMIN_MIN_PASSWORD_LENGTH = 12     # lebih ketat daripada peserta (8)
BOOTSTRAP_TOKEN_MAX_INPUT = 512    # batas panjang input token (cegah input raksasa)
BOOTSTRAP_LOCK_TIMEOUT = 5         # detik menunggu named lock MySQL
BOOTSTRAP_CSRF_KEY = "bootstrap_csrf"
BOOTSTRAP_MAX_FAILS_PER_IP = 5     # kegagalan otorisasi per IP dalam jendela waktu
BOOTSTRAP_MAX_FAILS_GLOBAL = 40    # batas total semua IP (membatasi serangan terdistribusi)
BOOTSTRAP_WINDOW_SECONDS = 15 * 60
# Satu-satunya pesan untuk semua penolakan SEBELUM pemohon terbukti berwenang,
# agar tidak membocorkan alasan (fitur nonaktif / admin sudah ada / token salah).
BOOTSTRAP_DENIED_MESSAGE = "Registrasi administrator tidak dapat diproses."

# ---------------- ATURAN ABSENSI HADIRKU ----------------
try:
    APP_TZ = ZoneInfo("Asia/Jakarta")
except ZoneInfoNotFoundError:  # mis. Windows tanpa paket tzdata; Jakarta tidak memakai DST
    APP_TZ = timezone(timedelta(hours=7), "WIB")

CHECK_IN_START = time(7, 0)          # pop-up/absen masuk mulai 07.00
CHECK_IN_END = time(8, 30)           # sampai 08.30 (dihitung per menit)
CHECK_OUT_START = time(15, 30)       # absen pulang mulai 15.30
CHECK_OUT_END_NEXT_DAY = time(6, 0)  # sampai sebelum 06.00 hari berikutnya

# Batas absen pulang = tanggal kerja + 30 jam (24 jam + 06.00).
CHECKOUT_DEADLINE_HOURS = 30
RESTRICTION_HOURS = 24               # pembatasan izin/sakit selama 1 hari
VIOLATION_LOOKBACK_DAYS = 3          # agar data lama sebelum fitur ini tidak dianggap pelanggaran massal

# 0=Senin ... 6=Minggu. Default semua hari karena kode asli tidak mengenal hari libur.
# Ubah menjadi {0, 1, 2, 3, 4} jika Sabtu-Minggu libur.
WORKING_WEEKDAYS = {0, 1, 2, 3, 4, 5, 6}


def now_jakarta():
    """Waktu sekarang di Asia/Jakarta sebagai datetime naif (sama dengan yang disimpan di DB)."""
    return datetime.now(APP_TZ).replace(tzinfo=None)


def today_jakarta():
    return now_jakarta().date()


def _minute(now):
    return now.time().replace(second=0, microsecond=0)


def is_check_in_window(now):
    return CHECK_IN_START <= _minute(now) <= CHECK_IN_END


def is_check_out_window(now):
    t = now.time()
    return t >= CHECK_OUT_START or t < CHECK_OUT_END_NEXT_DAY


def attendance_work_date(now):
    """Tanggal kerja untuk absen pulang: sebelum 06.00 berarti tanggal kerja kemarin."""
    if now.time() < CHECK_OUT_END_NEXT_DAY:
        return now.date() - timedelta(days=1)
    return now.date()


def hash_password(password):
    """Hash password dengan bcrypt (cost 12, salt unik per password)."""
    return bcrypt.hashpw(
        password.encode("utf-8"),
        bcrypt.gensalt(rounds=BCRYPT_ROUNDS)
    ).decode("utf-8")


def password_too_long(password):
    return len(password.encode("utf-8")) > BCRYPT_MAX_BYTES


def verify_password(password, stored_hash):
    """Kembalikan (valid, perlu_upgrade).

    Hash bcrypt diverifikasi dengan bcrypt.checkpw(). Hash lain dianggap hash
    Werkzeug dari versi sebelumnya dan diverifikasi dengan mekanisme lama;
    jika benar, perlu_upgrade=True agar disimpan ulang sebagai bcrypt.
    """
    stored_hash = stored_hash or ""
    if stored_hash.startswith(BCRYPT_PREFIXES):
        try:
            return bcrypt.checkpw(password.encode("utf-8"), stored_hash.encode("utf-8")), False
        except ValueError:  # hash rusak atau password melebihi batas bcrypt
            return False, False
    try:
        return check_password_hash(stored_hash, password), True
    except (ValueError, TypeError):
        return False, False


class AttemptLimiter:
    """Pembatas percobaan sederhana di memori proses (thread-safe).

    Keterbatasan yang disengaja: state tidak dibagi antar proses/worker dan hilang
    saat restart. Cukup sebagai lapisan dasar; token bootstrap yang panjang tetap
    menjadi pelindung utama terhadap tebakan.
    """

    def __init__(self, max_attempts, window_seconds, max_keys=5000):
        self._max_attempts = max_attempts
        self._window = window_seconds
        self._max_keys = max_keys
        self._hits = {}
        self._lock = threading.Lock()

    def _recent(self, key, now):
        recent = [t for t in self._hits.get(key, ()) if now - t < self._window]
        if recent:
            self._hits[key] = recent
        else:
            self._hits.pop(key, None)
        return recent

    def blocked(self, key):
        with self._lock:
            return len(self._recent(key, monotonic_time.monotonic())) >= self._max_attempts

    def record(self, key):
        with self._lock:
            now = monotonic_time.monotonic()
            if key not in self._hits and len(self._hits) >= self._max_keys:
                for stale in list(self._hits):
                    self._recent(stale, now)
                while len(self._hits) >= self._max_keys:  # masih penuh: buang yang tertua
                    self._hits.pop(next(iter(self._hits)))
            self._hits.setdefault(key, []).append(now)


def validate_admin_registration(full_name, username, password, password_confirm):
    """Validasi input registrasi admin.

    Mengembalikan (full_name_bersih, username_bersih, pesan_error_atau_None).
    Dipanggil hanya SETELAH pemohon lolos otorisasi (token valid), sehingga pesan
    yang spesifik aman ditampilkan.
    """
    full_name = " ".join((full_name or "").split())
    username = (username or "").strip()
    password = password or ""
    password_confirm = password_confirm or ""

    if not full_name or not full_name.isprintable():
        return full_name, username, "Nama lengkap wajib diisi dan tidak boleh berisi karakter kontrol."
    if len(full_name) > ADMIN_FULL_NAME_MAX:
        return full_name, username, "Nama lengkap maksimal %d karakter." % ADMIN_FULL_NAME_MAX
    if not ADMIN_USERNAME_RE.fullmatch(username):
        return full_name, username, (
            "Username 3-%d karakter; hanya huruf, angka, titik, garis bawah, atau strip; "
            "harus diawali huruf atau angka." % ADMIN_USERNAME_MAX
        )
    if len(password) < ADMIN_MIN_PASSWORD_LENGTH:
        return full_name, username, "Password administrator minimal %d karakter." % ADMIN_MIN_PASSWORD_LENGTH
    if password_too_long(password):
        return full_name, username, "Password terlalu panjang (maksimal 72 byte)."
    if not password.strip():
        return full_name, username, "Password tidak boleh hanya berisi spasi."
    if password.lower() == username.lower():
        return full_name, username, "Password tidak boleh sama dengan username."
    if password != password_confirm:
        return full_name, username, "Konfirmasi password tidak sama."
    return full_name, username, None


def mark_alpha(target_date, user_id=None):
    """Tetapkan Alpha bagi peserta aktif yang belum punya baris absensi pada target_date.

    Aman dijalankan berulang: tidak menimpa baris yang sudah ada (hadir/izin/sakit/alpha)
    dan tidak membuat baris ganda. Mengembalikan jumlah baris Alpha yang baru dibuat.
    """
    if target_date.weekday() not in WORKING_WEEKDAYS:
        return 0
    sql = """INSERT INTO attendance (user_id, attendance_date, status)
             SELECT u.id, %s, 'alpha' FROM users u
             WHERE u.role='participant' AND u.status='active'
               AND NOT EXISTS (SELECT 1 FROM attendance a
                               WHERE a.user_id=u.id AND a.attendance_date=%s)"""
    params = [target_date, target_date]
    if user_id is not None:
        sql += " AND u.id=%s"
        params.append(user_id)
    sql += " ON DUPLICATE KEY UPDATE attendance.user_id=attendance.user_id"
    db = get_db()
    cur = db.cursor()
    try:
        cur.execute(sql, tuple(params))
        created = cur.rowcount
        db.commit()
        return max(created, 0)
    except Exception:
        db.rollback()
        raise
    finally:
        cur.close()
        db.close()


def record_checkout_violations(now, user_id=None):
    """Catat pelanggaran absen pulang yang sudah melewati batas (tanggal kerja + 1 hari 06.00).

    Satu pelanggaran per baris absensi (UNIQUE attendance_id + violation_type), sehingga
    evaluasi berulang tidak menggandakan pelanggaran maupun pembatasan.
    Pembatasan: mulai tepat di batas absen pulang, berakhir RESTRICTION_HOURS kemudian.
    """
    last_date = (now - timedelta(hours=CHECKOUT_DEADLINE_HOURS)).date()
    first_date = last_date - timedelta(days=VIOLATION_LOOKBACK_DAYS)
    sql = """INSERT INTO attendance_violations
               (user_id, attendance_id, attendance_date, violation_type,
                restriction_start, restriction_end)
             SELECT a.user_id, a.id, a.attendance_date, 'missing_checkout',
                    DATE_ADD(a.attendance_date, INTERVAL %s HOUR),
                    DATE_ADD(a.attendance_date, INTERVAL %s HOUR)
             FROM attendance a
             WHERE a.status='hadir' AND a.check_in IS NOT NULL AND a.check_out IS NULL
               AND a.attendance_date BETWEEN %s AND %s
               AND NOT EXISTS (SELECT 1 FROM attendance_violations v
                               WHERE v.attendance_id=a.id
                                 AND v.violation_type='missing_checkout')"""
    params = [CHECKOUT_DEADLINE_HOURS, CHECKOUT_DEADLINE_HOURS + RESTRICTION_HOURS,
              first_date, last_date]
    if user_id is not None:
        sql += " AND a.user_id=%s"
        params.append(user_id)
    sql += " ON DUPLICATE KEY UPDATE attendance_violations.id=attendance_violations.id"
    db = get_db()
    cur = db.cursor()
    try:
        cur.execute(sql, tuple(params))
        created = cur.rowcount
        db.commit()
        return max(created, 0)
    except Exception:
        db.rollback()
        raise
    finally:
        cur.close()
        db.close()


def evaluate_attendance(now=None, user_id=None):
    """Evaluasi Alpha dan pelanggaran absen pulang. Aman dijalankan berulang."""
    now = now or now_jakarta()
    result = {"alpha": 0, "violations": 0}
    if _minute(now) > CHECK_IN_END:  # batas absen masuk hari ini sudah lewat
        result["alpha"] = mark_alpha(now.date(), user_id)
    result["violations"] = record_checkout_violations(now, user_id)
    return result


def get_active_restriction(user_id, now):
    """Pembatasan izin/sakit yang sedang berlaku untuk peserta, atau None."""
    return query_one(
        """SELECT restriction_start, restriction_end, attendance_date
           FROM attendance_violations
           WHERE user_id=%s AND restriction_start<=%s AND restriction_end>%s
           ORDER BY restriction_end DESC LIMIT 1""",
        (user_id, now, now)
    )


def create_app():
    Config.validate()  # gagal cepat jika .env belum lengkap
    app = Flask(__name__)
    app.config.from_object(Config)

    def login_required(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not session.get("user_id"):
                flash("Silakan masuk terlebih dahulu.", "warning")
                return redirect(url_for("login"))
            return view(*args, **kwargs)
        return wrapped

    def role_required(role):
        def decorator(view):
            @wraps(view)
            def wrapped(*args, **kwargs):
                if not session.get("user_id"):
                    flash("Silakan masuk terlebih dahulu.", "warning")
                    return redirect(url_for("login"))
                if session.get("role") != role:
                    flash("Anda tidak memiliki akses ke halaman tersebut.", "danger")
                    return redirect(url_for("dashboard"))
                return view(*args, **kwargs)
            return wrapped
        return decorator

    def current_user():
        if not session.get("user_id"):
            return None
        return query_one(
            "SELECT id, full_name, username, role, status FROM users WHERE id=%s",
            (session["user_id"],)
        )

    def run_evaluation(now=None, user_id=None):
        """Jalankan evaluasi tanpa menjatuhkan halaman jika evaluasi gagal; kegagalan dicatat di log."""
        try:
            return evaluate_attendance(now=now, user_id=user_id)
        except Exception:
            app.logger.exception("Evaluasi absensi gagal (user_id=%s).", user_id)
            return None

    def flash_new_violations(user_id):
        """Tampilkan peringatan sekali untuk pelanggaran absen pulang yang belum diberitahukan."""
        rows = query_all(
            """SELECT id, attendance_date, restriction_start, restriction_end
               FROM attendance_violations
               WHERE user_id=%s AND warning_shown_at IS NULL
               ORDER BY id""",
            (user_id,)
        )
        if not rows:
            return
        db = get_db()
        cur = db.cursor()
        try:
            placeholders = ",".join(["%s"] * len(rows))
            cur.execute(
                "UPDATE attendance_violations SET warning_shown_at=%s "
                "WHERE warning_shown_at IS NULL AND id IN (" + placeholders + ")",
                tuple([now_jakarta()] + [r["id"] for r in rows])
            )
            db.commit()
        finally:
            cur.close()
            db.close()
        for r in rows:
            flash(
                "Peringatan: Anda tidak melakukan absensi pulang pada "
                + r["attendance_date"].strftime("%d/%m/%Y")
                + ". Pengajuan izin dan sakit dibatasi sampai "
                + r["restriction_end"].strftime("%d/%m/%Y %H:%M") + " WIB.",
                "danger"
            )

    # ---------------- BOOTSTRAP ADMINISTRATOR ----------------
    bootstrap_ip_limiter = AttemptLimiter(BOOTSTRAP_MAX_FAILS_PER_IP, BOOTSTRAP_WINDOW_SECONDS)
    bootstrap_global_limiter = AttemptLimiter(BOOTSTRAP_MAX_FAILS_GLOBAL, BOOTSTRAP_WINDOW_SECONDS)

    def admin_exists():
        """True bila ada akun role admin (status apa pun, termasuk nonaktif)."""
        return query_one("SELECT 1 AS ada FROM users WHERE role='admin' LIMIT 1") is not None

    def admin_bootstrap_open():
        """Bootstrap terbuka hanya jika token dikonfigurasi DAN belum ada admin.

        Fungsi ini juga disediakan ke template (Step 4) untuk memutuskan apakah panel
        tersembunyi dirender. Keputusan sebenarnya tetap diulang di endpoint POST.
        """
        if not app.config.get("BOOTSTRAP_ADMIN_TOKEN"):
            return False
        return not admin_exists()

    def bootstrap_csrf_token():
        """Token CSRF per sesi khusus form registrasi admin (dipakai template Step 4)."""
        token = session.get(BOOTSTRAP_CSRF_KEY)
        if not token:
            token = secrets.token_urlsafe(32)
            session[BOOTSTRAP_CSRF_KEY] = token
        return token

    def bootstrap_lock_name():
        db_name = str(app.config["DB_CONFIG"].get("database") or "")
        return ("hadirku_bootstrap_admin:" + db_name)[:64]

    def insert_first_admin(full_name, username, password_hash):
        """Buat admin pertama secara atomik. Mengembalikan:
        'created' | 'duplicate' (username sudah ada) | 'closed' (admin sudah ada)
        | 'busy' (lock tidak didapat).

        Dua lapis perlindungan race condition:
        1. Named lock MySQL (GET_LOCK) menyerialkan seluruh proses bootstrap.
        2. INSERT ... WHERE NOT EXISTS (admin) memastikan tidak ada admin kedua
           sekalipun ada jalur lain yang menyisipkan admin di waktu yang sama.
        Hanya INSERT: tidak pernah UPDATE akun yang sudah ada.
        """
        lock_name = bootstrap_lock_name()
        db = get_db()
        cur = db.cursor()
        lock_held = False
        try:
            cur.execute("SELECT GET_LOCK(%s, %s)", (lock_name, BOOTSTRAP_LOCK_TIMEOUT))
            row = cur.fetchone()
            if not row or row[0] != 1:
                return "busy"
            lock_held = True
            cur.execute(
                """INSERT INTO users (full_name, username, password_hash, role, status)
                   SELECT %s, %s, %s, 'admin', 'active' FROM DUAL
                   WHERE NOT EXISTS (SELECT 1 FROM users WHERE role='admin')""",
                (full_name, username, password_hash)
            )
            if cur.rowcount != 1:
                db.rollback()
                return "closed"
            db.commit()
            return "created"
        except IntegrityError:
            db.rollback()
            return "duplicate"
        except Exception:
            db.rollback()
            raise
        finally:
            try:
                if lock_held:
                    cur.execute("SELECT RELEASE_LOCK(%s)", (lock_name,))
                    cur.fetchone()
            except Exception:
                pass  # menutup koneksi tetap melepaskan named lock
            cur.close()
            db.close()

    @app.context_processor
    def inject_user():
        return {
            "logged_user": current_user(),
            "today": today_jakarta(),
            # Callable (lazy): query/session baru berjalan hanya jika template memanggilnya.
            "admin_bootstrap_open": admin_bootstrap_open,
            "bootstrap_csrf_token": bootstrap_csrf_token,
        }

    @app.get("/")
    def index():
        if not session.get("user_id"):
            return redirect(url_for("login"))
        return redirect(url_for("dashboard"))

    def upgrade_password_hash(user, password):
        """Simpan ulang hash lama sebagai bcrypt. Dipanggil hanya setelah password terverifikasi."""
        if password_too_long(password):
            return  # tidak bisa di-bcrypt; hash lama tetap dipakai
        try:
            db = get_db()
            cur = db.cursor()
            try:
                # Syarat password_hash lama mencegah menimpa hash yang berubah di antara waktu.
                cur.execute(
                    "UPDATE users SET password_hash=%s WHERE id=%s AND password_hash=%s",
                    (hash_password(password), user["id"], user["password_hash"])
                )
                db.commit()
            finally:
                cur.close()
                db.close()
        except Exception:
            # Login tetap berhasil; upgrade akan dicoba lagi pada login berikutnya.
            app.logger.warning("Gagal memperbarui hash password pengguna id=%s ke bcrypt.", user["id"])

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if session.get("user_id"):
            return redirect(url_for("dashboard"))
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            user = query_one("SELECT * FROM users WHERE username=%s", (username,))
            valid, needs_upgrade = (False, False)
            if user and user["status"] == "active":
                valid, needs_upgrade = verify_password(password, user["password_hash"])
            if valid:
                if needs_upgrade:
                    upgrade_password_hash(user, password)
                session.clear()
                session["user_id"] = user["id"]
                session["role"] = user["role"]
                session["full_name"] = user["full_name"]
                flash("Selamat datang, " + user["full_name"] + ".", "success")
                return redirect(url_for("dashboard"))
            flash("Username atau password salah, atau akun tidak aktif.", "danger")
        return render_template("auth/login.html")

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if request.method == "POST":
            full_name = request.form.get("full_name", "").strip()
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            if not full_name or not username or len(password) < 8:
                flash("Lengkapi semua kolom. Password minimal 8 karakter.", "danger")
                return render_template("auth/register.html")
            if password_too_long(password):
                flash("Password terlalu panjang (maksimal 72 byte).", "danger")
                return render_template("auth/register.html")
            db = get_db()
            cur = db.cursor()
            try:
                cur.execute(
                    """INSERT INTO users (full_name, username, password_hash, role, status)
                       VALUES (%s, %s, %s, 'participant', 'active')""",
                    (full_name, username, hash_password(password))
                )
                db.commit()
                flash("Pendaftaran berhasil. Silakan masuk.", "success")
                return redirect(url_for("login"))
            except IntegrityError:
                db.rollback()
                flash("Username sudah digunakan.", "danger")
            finally:
                cur.close()
                db.close()
        return render_template("auth/register.html")

    @app.route("/register/admin", methods=["GET", "POST"])
    def register_admin():
        """Registrasi administrator pertama (bootstrap). Hanya memproses POST.

        Backend adalah satu-satunya sumber otorisasi: trigger keyboard dan status UI
        tidak dipercaya. Role selalu 'admin' dan status selalu 'active' dari server;
        field role/status/email dari form tidak pernah dibaca.
        """
        if request.method != "POST":
            return redirect(url_for("register"))  # tidak mengungkap keberadaan endpoint (bukan 405)

        client_ip = request.remote_addr or "unknown"

        def deny(reason):
            """Penolakan sebelum pemohon berwenang: hitung kegagalan, log alasan, pesan generik."""
            bootstrap_ip_limiter.record(client_ip)
            bootstrap_global_limiter.record("*")
            app.logger.warning("Bootstrap admin ditolak: %s (ip=%s)", reason, client_ip)
            flash(BOOTSTRAP_DENIED_MESSAGE, "danger")
            return redirect(url_for("register"), code=303)

        # 1. Pembatasan percobaan (paling murah, sebelum apa pun).
        if bootstrap_ip_limiter.blocked(client_ip) or bootstrap_global_limiter.blocked("*"):
            app.logger.warning("Bootstrap admin dibatasi (terlalu banyak kegagalan) (ip=%s)", client_ip)
            flash(BOOTSTRAP_DENIED_MESSAGE, "danger")
            return redirect(url_for("register"), code=303)

        # 2. CSRF.
        submitted_csrf = request.form.get("csrf_token", "")
        expected_csrf = session.get(BOOTSTRAP_CSRF_KEY) or ""
        if not expected_csrf or not hmac.compare_digest(
            submitted_csrf.encode("utf-8"), expected_csrf.encode("utf-8")
        ):
            return deny("csrf tidak valid")

        # 3. Fitur aktif? (token dikonfigurasi di server)
        configured_token = app.config.get("BOOTSTRAP_ADMIN_TOKEN")
        if not configured_token:
            return deny("fitur nonaktif (token tidak dikonfigurasi)")

        # 4. Bootstrap hanya selama belum ada admin.
        if admin_exists():
            return deny("admin sudah ada")

        # 5. Token bootstrap (perbandingan waktu-konstan).
        submitted_token = request.form.get("bootstrap_token", "")
        if (
            not submitted_token
            or len(submitted_token) > BOOTSTRAP_TOKEN_MAX_INPUT
            or not hmac.compare_digest(
                submitted_token.encode("utf-8"), configured_token.encode("utf-8")
            )
        ):
            return deny("token bootstrap salah")

        # Mulai di sini pemohon terbukti berwenang: pesan validasi boleh spesifik.
        # 6. Validasi input (role/status/email sengaja tidak dibaca).
        full_name, username, problem = validate_admin_registration(
            request.form.get("full_name"),
            request.form.get("username"),
            request.form.get("password"),
            request.form.get("password_confirm"),
        )
        if problem:
            flash(problem, "danger")
            return redirect(url_for("register"), code=303)

        # 7. Hash bcrypt (mahal) hanya setelah semua pemeriksaan murah lolos,
        #    dan di luar named lock agar lock tidak tertahan lama.
        password_hash = hash_password(request.form.get("password", ""))

        # 8. Insert atomik dengan named lock + NOT EXISTS.
        try:
            outcome = insert_first_admin(full_name, username, password_hash)
        except DatabaseConnectionError:
            raise  # ditangani handler 503 (pesan sudah aman, tanpa kredensial)
        except Exception as error:
            app.logger.error(
                "Bootstrap admin gagal menyimpan (%s, errno=%s)",
                type(error).__name__, getattr(error, "errno", None)
            )
            flash("Terjadi kesalahan saat menyimpan akun. Tidak ada akun yang dibuat.", "danger")
            return redirect(url_for("register"), code=303)

        if outcome == "created":
            session.pop(BOOTSTRAP_CSRF_KEY, None)
            app.logger.warning(
                "Bootstrap admin BERHASIL: akun administrator '%s' dibuat (ip=%s)", username, client_ip
            )
            flash("Akun administrator berhasil dibuat. Silakan masuk melalui halaman login.", "success")
            return redirect(url_for("login"), code=303)
        if outcome == "duplicate":
            flash("Username sudah digunakan.", "danger")
            return redirect(url_for("register"), code=303)
        if outcome == "busy":
            flash("Sistem sedang memproses permintaan lain. Coba lagi sebentar lagi.", "warning")
            return redirect(url_for("register"), code=303)
        # 'closed': admin muncul lebih dulu (kalah balapan) -> penolakan generik.
        return deny("admin sudah ada (kalah balapan)")

    @app.get("/logout")
    @login_required
    def logout():
        session.clear()
        flash("Anda telah keluar dari aplikasi.", "success")
        return redirect(url_for("login"))

    @app.get("/dashboard")
    @login_required
    def dashboard():
        if session["role"] == "admin":
            return redirect(url_for("admin_dashboard"))
        return redirect(url_for("participant_dashboard"))

    # ---------------- ADMIN ----------------
    @app.get("/admin")
    @role_required("admin")
    def admin_dashboard():
        run_evaluation()  # pastikan Alpha hari ini sudah tercatat sebelum statistik dihitung
        today_value = today_jakarta()
        totals = query_one(
            """SELECT
                (SELECT COUNT(*) FROM users WHERE role='participant') AS participants,
                SUM(status='hadir') AS hadir,
                SUM(status='izin') AS izin,
                SUM(status='sakit') AS sakit,
                SUM(status='alpha') AS alpha
               FROM attendance WHERE attendance_date=%s""", (today_value,)
        ) or {}
        stats = {
            "participants": totals.get("participants") or 0,
            "hadir": totals.get("hadir") or 0,
            "izin": totals.get("izin") or 0,
            "sakit": totals.get("sakit") or 0,
            "alpha": totals.get("alpha") or 0,
        }
        # Grafik 7 hari terakhir, dihitung langsung dari tabel attendance.
        chart_rows = query_all(
            """SELECT attendance_date,
                SUM(status='hadir') hadir, SUM(status='izin') izin,
                SUM(status='sakit') sakit, SUM(status='alpha') alpha
               FROM attendance
               WHERE attendance_date BETWEEN %s AND %s
               GROUP BY attendance_date ORDER BY attendance_date""",
            (today_value - timedelta(days=6), today_value)
        )
        chart = {r["attendance_date"].isoformat(): r for r in chart_rows}
        days = []
        for offset in range(6, -1, -1):
            day = today_value - timedelta(days=offset)
            row = chart.get(day.isoformat(), {})
            days.append({
                "label": day.strftime("%d/%m"),
                "hadir": row.get("hadir") or 0,
                "izin": row.get("izin") or 0,
                "sakit": row.get("sakit") or 0,
                "alpha": row.get("alpha") or 0,
            })
        return render_template("admin/dashboard.html", stats=stats, days=days)

    @app.get("/admin/peserta")
    @role_required("admin")
    def admin_participants():
        totals = query_one(
            """SELECT COUNT(*) AS total, SUM(status='active') AS active
               FROM users WHERE role='participant'"""
        ) or {}
        total_participants = int(totals.get("total") or 0)
        active_participants = int(totals.get("active") or 0)
        pagination = build_pagination(
            request.args.get("page"), total_participants, PARTICIPANTS_PER_PAGE
        )
        participants = query_all(
            """SELECT id, full_name, username, status FROM users
               WHERE role='participant' ORDER BY full_name, id
               LIMIT %s OFFSET %s""",
            (pagination["per_page"], pagination["offset"])
        )
        return render_template("admin/kelola_peserta.html",
                               participants=participants, pagination=pagination,
                               total_participants=total_participants,
                               active_participants=active_participants)

    @app.post("/admin/peserta/<int:user_id>/status")
    @role_required("admin")
    def change_participant_status(user_id):
        status = request.form.get("status")
        if status not in ("active", "inactive"):
            flash("Status tidak valid.", "danger")
        else:
            db = get_db()
            cur = db.cursor()
            cur.execute(
                "UPDATE users SET status=%s WHERE id=%s AND role='participant'",
                (status, user_id)
            )
            db.commit()
            cur.close()
            db.close()
            flash("Status peserta berhasil diperbarui.", "success")
        return redirect(url_for("admin_participants"))

    @app.get("/admin/pengajuan")
    @role_required("admin")
    def admin_leave_requests():
        # Statistik selalu dihitung dari SELURUH pengajuan (bukan hanya halaman yang tampil);
        # counts["total"] sekaligus dipakai sebagai jumlah data untuk pagination.
        counts = query_one(
            """SELECT COUNT(*) total,
               SUM(status='approved') approved,
               SUM(status='rejected') rejected,
               SUM(status='pending') pending
               FROM leave_requests"""
        ) or {}
        pagination = build_pagination(
            request.args.get("page"), int(counts.get("total") or 0), LEAVE_REQUESTS_PER_PAGE
        )
        # id DESC sebagai pembeda terakhir agar urutan antarhalaman stabil walau created_at sama.
        requests_data = query_all(
            """SELECT lr.*, u.full_name, u.username
               FROM leave_requests lr JOIN users u ON u.id=lr.user_id
               ORDER BY FIELD(lr.status,'pending','approved','rejected'),
                        lr.created_at DESC, lr.id DESC
               LIMIT %s OFFSET %s""",
            (pagination["per_page"], pagination["offset"])
        )
        return render_template("admin/pengajuan_izin.html",
                               requests_data=requests_data, counts=counts,
                               pagination=pagination)

    @app.post("/admin/pengajuan/<int:request_id>/review")
    @role_required("admin")
    def review_leave_request(request_id):
        # Halaman daftar asal dikirim form agar admin kembali ke halaman yang sama setelah review.
        return_page = parse_return_page(request.form.get("page"))
        decision = request.form.get("decision")
        if decision not in ("approved", "rejected"):
            flash("Keputusan tidak valid.", "danger")
            return redirect(url_for("admin_leave_requests", page=return_page))
        db = get_db()
        cur = db.cursor(dictionary=True)
        try:
            db.start_transaction()
            cur.execute("SELECT * FROM leave_requests WHERE id=%s FOR UPDATE", (request_id,))
            leave = cur.fetchone()
            if not leave or leave["status"] != "pending":
                db.rollback()
                flash("Pengajuan tidak ditemukan atau sudah diproses.", "warning")
                return redirect(url_for("admin_leave_requests", page=return_page))
            cur.execute(
                """UPDATE leave_requests
                   SET status=%s, reviewed_by=%s, reviewed_at=NOW()
                   WHERE id=%s""",
                (decision, session["user_id"], request_id)
            )
            if decision == "approved":
                cur.execute(
                    """INSERT INTO attendance (user_id, attendance_date, status)
                       VALUES (%s, %s, %s)
                       ON DUPLICATE KEY UPDATE status=VALUES(status)""",
                    (leave["user_id"], leave["leave_date"], leave["type"])
                )
            db.commit()
            flash("Pengajuan berhasil " + ("disetujui." if decision == "approved" else "ditolak."), "success")
        except Exception:
            db.rollback()
            raise
        finally:
            cur.close()
            db.close()
        return redirect(url_for("admin_leave_requests", page=return_page))

    @app.get("/admin/rekap")
    @role_required("admin")
    def admin_attendance_report():
        # Rekap BULANAN dinamis. Hanya absensi pada bulan terpilih (?month=YYYY-MM) yang dihitung.
        # Tanpa parameter / parameter tidak valid -> bulan berjalan menurut Asia/Jakarta.
        now = now_jakarta()
        today_value = now.date()
        month, period_start, period_end = resolve_report_period(request.args.get("month"), today_value)

        # Evaluasi hanya relevan untuk bulan berjalan (Alpha hari ini). Bulan lampau/mendatang
        # tidak terpengaruh, jadi tidak perlu menulis ke database. run_evaluation() idempoten
        # dan tidak pernah mengubah baris absensi yang sudah ada.
        if month == today_value.strftime("%Y-%m"):
            run_evaluation(now=now)

        # Bulan mendatang: period_end (= hari ini) < period_start, sehingga rentang kosong,
        # tidak ada baris absensi yang cocok, dan semua peserta tampil dengan nilai 0.
        # Satu baris per peserta (GROUP BY); JOIN dibatasi pada periode terpilih saja.
        rows = query_all(
            """SELECT u.id, u.full_name, u.username,
                COALESCE(SUM(a.status='hadir'), 0) AS hadir,
                COALESCE(SUM(a.status='izin'), 0) AS izin,
                COALESCE(SUM(a.status='sakit'), 0) AS sakit,
                COALESCE(SUM(a.status='alpha'), 0) AS alpha,
                COUNT(a.id) AS total
               FROM users u
               LEFT JOIN attendance a ON a.user_id=u.id
                    AND a.attendance_date>=%s AND a.attendance_date<=%s
               WHERE u.role='participant'
               GROUP BY u.id, u.full_name, u.username
               ORDER BY u.full_name, u.id""",
            (period_start, period_end)
        )
        return render_template("admin/rekap_absensi.html", rows=rows, month=month,
                               period_start=period_start, period_end=period_end)

    # ---------------- PESERTA ----------------
    @app.get("/peserta")
    @role_required("participant")
    def participant_dashboard():
        now = now_jakarta()
        today_value = now.date()
        user_id = session["user_id"]

        run_evaluation(now=now, user_id=user_id)
        flash_new_violations(user_id)

        today_row = query_one(
            """SELECT * FROM attendance WHERE user_id=%s AND attendance_date=%s""",
            (user_id, today_value)
        )

        # Absen pulang: cari baris pada TANGGAL KERJA (kemarin jika sebelum 06.00).
        checkout_row = None
        check_out_popup = False
        if is_check_out_window(now):
            checkout_row = query_one(
                """SELECT * FROM attendance
                   WHERE user_id=%s AND attendance_date=%s
                     AND check_in IS NOT NULL AND check_out IS NULL AND status='hadir'""",
                (user_id, attendance_work_date(now))
            )
            check_out_popup = checkout_row is not None

        attendance = today_row
        if checkout_row is not None and checkout_row["attendance_date"] != today_value:
            attendance = checkout_row  # dini hari: tampilkan absensi tanggal kerja kemarin

        check_in_popup = is_check_in_window(now) and today_row is None

        month_start = today_value.replace(day=1)
        next_month_start = (month_start + timedelta(days=32)).replace(day=1)
        summary = query_one(
            """SELECT SUM(status='hadir') hadir, SUM(status='izin') izin,
                      SUM(status='sakit') sakit, SUM(status='alpha') alpha
               FROM attendance WHERE user_id=%s
                 AND attendance_date>=%s AND attendance_date<%s""",
            (user_id, month_start, next_month_start)
        ) or {}

        # Statistik grafik batang untuk bulan terpilih (?month=YYYY-MM). Hanya membaca data peserta
        # yang sedang login (user_id dari session). Validasi bulan dan rentang tanggal memakai
        # resolve_history_month() yang sama dengan Riwayat Absensi, sehingga angkanya selalu cocok.
        # Untuk bulan berjalan, hasil query `summary` di atas dipakai ulang (tanpa query tambahan).
        current_month = today_value.strftime("%Y-%m")
        chart_month, chart_start, chart_end = resolve_history_month(
            request.args.get("month"), today_value
        )
        if chart_month == current_month:
            chart_counts = {key: int(summary.get(key) or 0) for key, _label in MONTHLY_STATUS_BARS}
        else:
            chart_counts = count_monthly_status(user_id, chart_start, chart_end)
        chart_stats = build_monthly_chart(chart_month, chart_counts, current_month)

        restriction = get_active_restriction(user_id, now)
        return render_template(
            "peserta/dashboard.html",
            attendance=attendance, summary=summary,
            check_in_popup=check_in_popup, check_out_popup=check_out_popup,
            restriction=restriction,
            chart_stats=chart_stats, chart_month=chart_month, current_month=current_month
        )

    @app.post("/peserta/absensi/masuk")
    @role_required("participant")
    def check_in():
        now = now_jakarta()
        if not is_check_in_window(now):
            flash("Absensi masuk hanya dapat dilakukan pukul 07.00 sampai 08.30.", "warning")
            return redirect(url_for("participant_dashboard"))
        db = get_db()
        cur = db.cursor()
        try:
            cur.execute(
                """INSERT INTO attendance (user_id, attendance_date, check_in, status)
                   VALUES (%s, %s, %s, 'hadir')""",
                (session["user_id"], now.date(), now.strftime("%H:%M:%S"))
            )
            db.commit()
            flash("Absensi masuk berhasil dicatat.", "success")
        except IntegrityError:
            db.rollback()
            flash("Absensi hari ini sudah tercatat atau tanggal tersebut memiliki status izin/sakit.", "warning")
        finally:
            cur.close()
            db.close()
        return redirect(url_for("participant_dashboard"))

    @app.post("/peserta/absensi/pulang")
    @role_required("participant")
    def check_out():
        now = now_jakarta()
        if not is_check_out_window(now):
            flash("Absensi pulang hanya dapat dilakukan pukul 15.30 sampai 06.00 hari berikutnya.", "warning")
            return redirect(url_for("participant_dashboard"))
        run_evaluation(now=now, user_id=session["user_id"])
        db = get_db()
        cur = db.cursor()
        try:
            cur.execute(
                """UPDATE attendance SET check_out=%s
                   WHERE user_id=%s AND attendance_date=%s
                     AND check_in IS NOT NULL AND check_out IS NULL AND status='hadir'""",
                (now.strftime("%H:%M:%S"), session["user_id"], attendance_work_date(now))
            )
            changed = cur.rowcount
            db.commit()
        finally:
            cur.close()
            db.close()
        flash("Absensi pulang berhasil dicatat." if changed else
              "Absensi pulang tidak dapat dilakukan sebelum absensi masuk atau jika sudah tercatat.", 
              "success" if changed else "warning")
        return redirect(url_for("participant_dashboard"))

    @app.route("/peserta/pengajuan", methods=["GET", "POST"])
    @role_required("participant")
    def participant_leave_request():
        now = now_jakarta()
        user_id = session["user_id"]
        run_evaluation(now=now, user_id=user_id)
        restriction = get_active_restriction(user_id, now)
        status_code = 200
        if request.method == "POST":
            if restriction:
                # PHASE 4: penolakan di backend (berlaku juga untuk request HTTP langsung).
                # Rincian pembatasan ditampilkan template lewat `restriction`, jadi flash dibuat singkat.
                flash("Pengajuan ditolak karena pembatasan pengajuan izin dan sakit masih berlaku.", "danger")
                status_code = 403
            else:
                today = now.date()  # hari ini menurut Asia/Jakarta (sumber tunggal: now_jakarta)
                leave_date = request.form.get("leave_date", "").strip()
                kind = request.form.get("type", "")
                reason = request.form.get("reason", "").strip()
                try:
                    parsed_date = date.fromisoformat(leave_date)
                except ValueError:
                    parsed_date = None
                if not parsed_date or kind not in ("izin", "sakit") or not reason:
                    flash("Tanggal, jenis pengajuan, dan alasan wajib diisi dengan benar "
                          "(format tanggal tidak valid atau ada isian yang kosong).", "danger")
                elif parsed_date < today:
                    # Aturan tanggal: form hanya memiliki SATU tanggal (leave_date), jadi cukup
                    # satu pemeriksaan. Hari ini dan masa depan diperbolehkan.
                    flash("Pengajuan ditolak: tanggal izin/sakit tidak boleh sebelum hari ini ("
                          + today.strftime("%d/%m/%Y") + ").", "danger")
                else:
                    # Aturan harian: maksimal 1 pengajuan per peserta per hari pengajuan
                    # (request_date = hari pengajuan menurut Jakarta), semua jenis dan semua status.
                    # Pengecekan + INSERT dibuat atomik: baris peserta dikunci lebih dulu sehingga
                    # request bersamaan dari peserta yang sama dijalankan bergantian, dan request
                    # kedua melihat hasil commit request pertama (tanpa perubahan skema).
                    db = get_db()
                    cur = db.cursor()
                    try:
                        db.start_transaction()
                        cur.execute("SELECT id FROM users WHERE id=%s FOR UPDATE", (user_id,))
                        if cur.fetchone() is None:
                            db.rollback()
                            flash("Akun peserta tidak ditemukan. Silakan masuk kembali.", "danger")
                            status_code = 403
                        else:
                            cur.execute(
                                """SELECT id FROM leave_requests
                                   WHERE user_id=%s AND request_date=%s LIMIT 1""",
                                (user_id, today)
                            )
                            if cur.fetchone():
                                db.rollback()
                                flash("Pengajuan ditolak: Anda sudah membuat satu pengajuan izin atau "
                                      "sakit hari ini (apa pun jenis dan statusnya). "
                                      "Pengajuan berikutnya dapat dibuat besok.", "warning")
                            else:
                                cur.execute(
                                    """INSERT INTO leave_requests
                                       (user_id, request_date, leave_date, type, reason)
                                       VALUES (%s, %s, %s, %s, %s)""",
                                    (user_id, today, parsed_date, kind, reason)
                                )
                                db.commit()
                                flash("Pengajuan berhasil dikirim dan menunggu pemeriksaan.", "success")
                                return redirect(url_for("participant_leave_request"))
                    except Exception:
                        db.rollback()
                        raise
                    finally:
                        cur.close()
                        db.close()
        requests_data = query_all(
            """SELECT * FROM leave_requests WHERE user_id=%s
               ORDER BY created_at DESC""", (user_id,)
        )
        return render_template("peserta/pengajuan_izin.html",
                               requests_data=requests_data, restriction=restriction), status_code

    @app.get("/peserta/riwayat")
    @role_required("participant")
    def participant_history():
        # Satu nilai `now` dipakai untuk menentukan bulan default DAN evaluasi, supaya keduanya
        # konsisten walau request melintasi pergantian hari/bulan (Asia/Jakarta).
        now = now_jakarta()
        user_id = session["user_id"]
        current_month = now.strftime("%Y-%m")
        month, period_start, period_end = resolve_history_month(request.args.get("month"), now.date())

        # Sama seperti dashboard/pengajuan: pastikan Alpha hari ini (dan pelanggaran absen pulang)
        # sudah tercatat agar riwayat sama dengan ringkasan di dashboard. Hanya untuk bulan berjalan;
        # evaluasi idempoten, dibatasi ke peserta ini, tidak menimpa baris hadir/izin/sakit/alpha
        # yang sudah ada, dan kegagalannya tidak menjatuhkan halaman (lihat run_evaluation).
        if month == current_month:
            run_evaluation(now=now, user_id=user_id)

        # Filter bulan memakai rentang tanggal pada kolom mentah (bisa memakai indeks), bukan
        # DATE_FORMAT(kolom). Rentang mencakup SELURUH bulan (tidak dibatasi hari ini) agar sama
        # dengan ringkasan bulanan di dashboard, termasuk izin/sakit yang sudah disetujui untuk
        # tanggal mendatang pada bulan itu. id DESC sebagai pembeda agar urutan selalu stabil.
        records = query_all(
            """SELECT * FROM attendance
               WHERE user_id=%s AND attendance_date>=%s AND attendance_date<=%s
               ORDER BY attendance_date DESC, id DESC""",
            (user_id, period_start, period_end)
        )
        return render_template("peserta/riwayat.html", records=records, month=month,
                               period_start=period_start, period_end=period_end,
                               current_month=current_month)

    @app.cli.command("create-admin")
    @click.argument("full_name")
    @click.argument("username")
    @click.password_option()
    def create_admin(full_name, username, password):
        """Membuat akun administrator pertama dari terminal."""
        if password_too_long(password):
            raise click.ClickException("Password terlalu panjang (maksimal 72 byte).")
        db = get_db()
        cur = db.cursor()
        try:
            cur.execute(
                """INSERT INTO users (full_name, username, password_hash, role, status)
                   VALUES (%s, %s, %s, 'admin', 'active')""",
                (full_name, username, hash_password(password))
            )
            db.commit()
            click.echo("Akun administrator berhasil dibuat.")
        except IntegrityError:
            db.rollback()
            raise click.ClickException("Username sudah digunakan.")
        finally:
            cur.close()
            db.close()

    @app.cli.command("evaluate-attendance")
    @click.option("--date", "target_date", default=None,
                  help="Tanggal Alpha (YYYY-MM-DD). Kosong = hari ini, hanya jika batas 08.30 sudah lewat.")
    def evaluate_attendance_command(target_date):
        """Tetapkan Alpha dan catat pelanggaran absen pulang. Aman dijalankan berulang (cron 08.31)."""
        now = now_jakarta()
        if target_date:
            try:
                parsed = date.fromisoformat(target_date)
            except ValueError:
                raise click.ClickException("Format tanggal harus YYYY-MM-DD.")
            if parsed > now.date() or (parsed == now.date() and _minute(now) <= CHECK_IN_END):
                raise click.ClickException("Batas absensi masuk pada tanggal tersebut belum berakhir.")
            alpha = mark_alpha(parsed)
            violations = record_checkout_violations(now)
            click.echo("Alpha baru: %d, pelanggaran baru: %d." % (alpha, violations))
        else:
            result = evaluate_attendance(now=now)
            click.echo("Alpha baru: %d, pelanggaran baru: %d." % (result["alpha"], result["violations"]))

    @app.errorhandler(DatabaseConnectionError)
    def database_unavailable(error):
        return ("<h1>Database tidak dapat diakses</h1><p>%s</p>" % escape(str(error)), 503)

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("404.html"), 404

    return app


def resolve_report_period(raw_month, today):
    """Tentukan periode rekap bulanan dari parameter `month` (format HTML type="month": YYYY-MM).

    Mengembalikan (month, period_start, period_end):
    - month: string 'YYYY-MM' yang sudah dinormalisasi (aman dipakai ulang di template).
    - period_start: tanggal 1 bulan terpilih.
    - period_end: hari terakhir bulan terpilih, dibatasi paling jauh `today` (Asia/Jakarta).
      Bulan mendatang menghasilkan period_end < period_start (periode kosong, belum berjalan).
    Parameter kosong atau tidak valid memakai bulan dari `today`.
    """
    year, month = today.year, today.month
    raw = (raw_month or "").strip()
    if (len(raw) == 7 and raw[4] == "-"
            and raw[:4].isascii() and raw[:4].isdigit()
            and raw[5:].isascii() and raw[5:].isdigit()):
        parsed_year, parsed_month = int(raw[:4]), int(raw[5:])
        if parsed_year >= 1 and 1 <= parsed_month <= 12:
            year, month = parsed_year, parsed_month
    period_start = date(year, month, 1)
    last_day = date(year, month, calendar.monthrange(year, month)[1])
    return "%04d-%02d" % (year, month), period_start, min(last_day, today)


def re_valid_month(value):
    """True jika `value` berformat YYYY-MM dengan digit ASCII, tahun >= 1, dan bulan 1-12.

    re.ASCII penting: tanpa itu \\d juga cocok dengan digit Unicode (mis. Arab-Indik) yang
    lolos validasi dan diterima int(), padahal bukan bulan yang valid untuk filter database.
    """
    import re
    if not re.fullmatch(r"\d{4}-\d{2}", value or "", re.ASCII):
        return False
    return int(value[:4]) >= 1 and 1 <= int(value[-2:]) <= 12


def resolve_history_month(raw_month, today):
    """Tentukan bulan Riwayat Absensi dari parameter `month` (format YYYY-MM).

    Mengembalikan (month, month_start, month_end):
    - month: 'YYYY-MM' yang sudah dinormalisasi (aman dipakai ulang di template).
    - month_start / month_end: tanggal pertama dan terakhir bulan itu (keduanya inklusif).
    Parameter kosong atau tidak valid memakai bulan dari `today` (Asia/Jakarta).
    Berbeda dengan rekap admin, rentang TIDAK dipotong di hari ini, supaya daftar riwayat
    cocok dengan ringkasan bulan berjalan di dashboard peserta.
    """
    year, month = today.year, today.month
    raw = (raw_month or "").strip()
    if re_valid_month(raw):
        year, month = int(raw[:4]), int(raw[5:])
    month_start = date(year, month, 1)
    month_end = date(year, month, calendar.monthrange(year, month)[1])
    return "%04d-%02d" % (year, month), month_start, month_end


# ---------------- STATISTIK KEHADIRAN BULANAN (GRAFIK DASHBOARD PESERTA) ----------------
# Urutan dan label batang grafik. `key` sama dengan nilai kolom attendance.status dan
# dengan kelas warna kartu ringkasan (sum-card--hadir, dst.).
MONTHLY_STATUS_BARS = (
    ("hadir", "Hadir"),
    ("izin", "Izin"),
    ("sakit", "Sakit"),
    ("alpha", "Alpha"),
)


def count_monthly_status(user_id, period_start, period_end):
    """Hitung jumlah hari per status untuk SATU peserta pada rentang tanggal (inklusif).

    Hanya membaca data (SELECT). Query agregat tanpa GROUP BY selalu menghasilkan tepat satu baris;
    COALESCE menjadikan status tanpa catatan bernilai 0, dan int() mengubah Decimal MySQL menjadi
    bilangan bulat. Filter rentang memakai kolom mentah (sama seperti Riwayat) agar indeks terpakai.
    """
    row = query_one(
        """SELECT COALESCE(SUM(status='hadir'), 0) AS hadir,
                  COALESCE(SUM(status='izin'), 0) AS izin,
                  COALESCE(SUM(status='sakit'), 0) AS sakit,
                  COALESCE(SUM(status='alpha'), 0) AS alpha
           FROM attendance
           WHERE user_id=%s AND attendance_date>=%s AND attendance_date<=%s""",
        (user_id, period_start, period_end)
    ) or {}
    return {key: int(row.get(key) or 0) for key, _label in MONTHLY_STATUS_BARS}


def build_monthly_chart(month, counts, current_month):
    """Susun data grafik batang yang siap dipakai template.

    - bars[*].height_pct: nilai relatif terhadap nilai tertinggi (0-100), untuk tinggi batang.
    - bars[*].share_pct: persentase terhadap total catatan bulan itu (0-100).
    - labels/values: daftar paralel, praktis bila template memakai library grafik.
    - has_data False berarti tidak ada catatan sama sekali pada bulan tersebut.
    """
    total = sum(counts.values())
    peak = max(counts.values()) if counts else 0
    bars = []
    for key, label in MONTHLY_STATUS_BARS:
        value = counts.get(key, 0)
        bars.append({
            "key": key,
            "label": label,
            "value": value,
            "height_pct": round(value * 100 / peak, 1) if peak else 0,
            "share_pct": round(value * 100 / total, 1) if total else 0,
        })
    return {
        "month": month,
        "is_current": month == current_month,
        "total": total,
        "max": peak,
        "has_data": total > 0,
        "labels": [b["label"] for b in bars],
        "values": [b["value"] for b in bars],
        "bars": bars,
    }


# ---------------- PAGINATION ----------------
PARTICIPANTS_PER_PAGE = 5  # jumlah peserta per halaman pada Kelola Peserta
LEAVE_REQUESTS_PER_PAGE = 10  # jumlah pengajuan per halaman pada Pengajuan Izin & Sakit


def pagination_pages(current, total_pages, around=2):
    """Daftar nomor halaman untuk navigasi; None menandai celah (elipsis).

    Selalu memuat halaman 1, halaman terakhir, dan halaman di sekitar halaman aktif.
    """
    shown = {1, total_pages}
    shown.update(range(max(1, current - around), min(total_pages, current + around) + 1))
    pages = []
    previous = 0
    for number in sorted(shown):
        if number - previous > 1:
            pages.append(None)
        pages.append(number)
        previous = number
    return pages


def parse_return_page(raw_page):
    """Nomor halaman untuk redirect setelah review: bilangan bulat >= 1, selain itu None (halaman 1).

    Nilai besar tidak berbahaya karena build_pagination() membatasinya ke halaman terakhir.
    """
    try:
        page = int(raw_page)
    except (TypeError, ValueError):
        return None
    return page if page >= 1 else None


def build_pagination(raw_page, total, per_page):
    """Hitung data pagination dengan aman.

    raw_page boleh berupa nilai apa pun dari query string: yang bukan angka dianggap halaman 1,
    nilai di bawah 1 menjadi 1, dan nilai di atas halaman terakhir menjadi halaman terakhir.
    """
    try:
        page = int(raw_page)
    except (TypeError, ValueError):
        page = 1
    total_pages = max(1, -(-total // per_page))  # pembulatan ke atas; minimal 1 halaman
    page = min(max(page, 1), total_pages)
    offset = (page - 1) * per_page
    return {
        "page": page,
        "per_page": per_page,
        "total": total,
        "total_pages": total_pages,
        "offset": offset,
        "first_item": offset + 1 if total else 0,
        "last_item": min(offset + per_page, total),
        "has_prev": page > 1,
        "has_next": page < total_pages,
        "prev_page": page - 1,
        "next_page": page + 1,
        "pages": pagination_pages(page, total_pages),
    }


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)