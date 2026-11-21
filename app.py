from datetime import date, datetime
from functools import wraps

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

    @app.context_processor
    def inject_user():
        return {"logged_user": current_user(), "today": date.today()}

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
        today_value = date.today()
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
               WHERE attendance_date BETWEEN DATE_SUB(CURDATE(), INTERVAL 6 DAY) AND CURDATE()
               GROUP BY attendance_date ORDER BY attendance_date"""
        )
        chart = {r["attendance_date"].isoformat(): r for r in chart_rows}
        days = []
        for offset in range(6, -1, -1):
            day = date.today().fromordinal(date.today().toordinal() - offset)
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
        participants = query_all(
            """SELECT id, full_name, username, status FROM users
               WHERE role='participant' ORDER BY full_name"""
        )
        return render_template("admin/kelola_peserta.html", participants=participants)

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
        requests_data = query_all(
            """SELECT lr.*, u.full_name, u.username
               FROM leave_requests lr JOIN users u ON u.id=lr.user_id
               ORDER BY FIELD(lr.status,'pending','approved','rejected'),
                        lr.created_at DESC"""
        )
        counts = query_one(
            """SELECT COUNT(*) total,
               SUM(status='approved') approved,
               SUM(status='rejected') rejected,
               SUM(status='pending') pending
               FROM leave_requests"""
        ) or {}
        return render_template("admin/pengajuan_izin.html",
                               requests_data=requests_data, counts=counts)

    @app.post("/admin/pengajuan/<int:request_id>/review")
    @role_required("admin")
    def review_leave_request(request_id):
        decision = request.form.get("decision")
        if decision not in ("approved", "rejected"):
            flash("Keputusan tidak valid.", "danger")
            return redirect(url_for("admin_leave_requests"))
        db = get_db()
        cur = db.cursor(dictionary=True)
        try:
            db.start_transaction()
            cur.execute("SELECT * FROM leave_requests WHERE id=%s FOR UPDATE", (request_id,))
            leave = cur.fetchone()
            if not leave or leave["status"] != "pending":
                db.rollback()
                flash("Pengajuan tidak ditemukan atau sudah diproses.", "warning")
                return redirect(url_for("admin_leave_requests"))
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
        return redirect(url_for("admin_leave_requests"))

    @app.get("/admin/rekap")
    @role_required("admin")
    def admin_attendance_report():
        month = request.args.get("month", date.today().strftime("%Y-%m"))
        if not re_valid_month(month):
            month = date.today().strftime("%Y-%m")
        rows = query_all(
            """SELECT u.id, u.full_name, u.username,
                SUM(a.status='hadir') hadir,
                SUM(a.status='izin') izin,
                SUM(a.status='sakit') sakit,
                SUM(a.status='alpha') alpha,
                COUNT(a.id) total
               FROM users u
               LEFT JOIN attendance a ON a.user_id=u.id
                 AND DATE_FORMAT(a.attendance_date, '%%Y-%%m')=%s
               WHERE u.role='participant'
               GROUP BY u.id, u.full_name, u.username
               ORDER BY u.full_name""", (month,)
        )
        return render_template("admin/rekap_absensi.html", rows=rows, month=month)

    # ---------------- PESERTA ----------------
    @app.get("/peserta")
    @role_required("participant")
    def participant_dashboard():
        attendance = query_one(
            """SELECT * FROM attendance WHERE user_id=%s AND attendance_date=%s""",
            (session["user_id"], date.today())
        )
        summary = query_one(
            """SELECT SUM(status='hadir') hadir, SUM(status='izin') izin,
                      SUM(status='sakit') sakit, SUM(status='alpha') alpha
               FROM attendance WHERE user_id=%s AND MONTH(attendance_date)=MONTH(CURDATE())
                 AND YEAR(attendance_date)=YEAR(CURDATE())""",
            (session["user_id"],)
        ) or {}
        return render_template("peserta/dashboard.html", attendance=attendance, summary=summary)

    @app.post("/peserta/absensi/masuk")
    @role_required("participant")
    def check_in():
        db = get_db()
        cur = db.cursor()
        try:
            cur.execute(
                """INSERT INTO attendance (user_id, attendance_date, check_in, status)
                   VALUES (%s, %s, CURTIME(), 'hadir')""",
                (session["user_id"], date.today())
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
        db = get_db()
        cur = db.cursor()
        cur.execute(
            """UPDATE attendance SET check_out=CURTIME()
               WHERE user_id=%s AND attendance_date=%s
                 AND check_in IS NOT NULL AND check_out IS NULL AND status='hadir'""",
            (session["user_id"], date.today())
        )
        changed = cur.rowcount
        db.commit()
        cur.close()
        db.close()
        flash("Absensi pulang berhasil dicatat." if changed else
              "Absensi pulang tidak dapat dilakukan sebelum absensi masuk atau jika sudah tercatat.", 
              "success" if changed else "warning")
        return redirect(url_for("participant_dashboard"))

    @app.route("/peserta/pengajuan", methods=["GET", "POST"])
    @role_required("participant")
    def participant_leave_request():
        if request.method == "POST":
            leave_date = request.form.get("leave_date", "")
            kind = request.form.get("type", "")
            reason = request.form.get("reason", "").strip()
            try:
                parsed_date = date.fromisoformat(leave_date)
            except ValueError:
                parsed_date = None
            if not parsed_date or kind not in ("izin", "sakit") or not reason:
                flash("Tanggal, jenis pengajuan, dan alasan wajib diisi.", "danger")
            else:
                db = get_db()
                cur = db.cursor()
                cur.execute(
                    """SELECT id FROM leave_requests
                       WHERE user_id=%s AND leave_date=%s AND status='pending'""",
                    (session["user_id"], parsed_date)
                )
                exists = cur.fetchone()
                if exists:
                    flash("Masih ada pengajuan menunggu untuk tanggal tersebut.", "warning")
                else:
                    cur.execute(
                        """INSERT INTO leave_requests
                           (user_id, request_date, leave_date, type, reason)
                           VALUES (%s, %s, %s, %s, %s)""",
                        (session["user_id"], date.today(), parsed_date, kind, reason)
                    )
                    db.commit()
                    flash("Pengajuan berhasil dikirim dan menunggu pemeriksaan.", "success")
                    cur.close()
                    db.close()
                    return redirect(url_for("participant_leave_request"))
                cur.close()
                db.close()
        requests_data = query_all(
            """SELECT * FROM leave_requests WHERE user_id=%s
               ORDER BY created_at DESC""", (session["user_id"],)
        )
        return render_template("peserta/pengajuan_izin.html", requests_data=requests_data)

    @app.get("/peserta/riwayat")
    @role_required("participant")
    def participant_history():
        month = request.args.get("month", date.today().strftime("%Y-%m"))
        if not re_valid_month(month):
            month = date.today().strftime("%Y-%m")
        records = query_all(
            """SELECT * FROM attendance
               WHERE user_id=%s AND DATE_FORMAT(attendance_date, '%%Y-%%m')=%s
               ORDER BY attendance_date DESC""",
            (session["user_id"], month)
        )
        return render_template("peserta/riwayat.html", records=records, month=month)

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

    @app.errorhandler(DatabaseConnectionError)
    def database_unavailable(error):
        return ("<h1>Database tidak dapat diakses</h1><p>%s</p>" % escape(str(error)), 503)

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("404.html"), 404

    return app


def re_valid_month(value):
    import re
    return bool(re.fullmatch(r"\d{4}-\d{2}", value or "")) and 1 <= int(value[-2:]) <= 12


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)