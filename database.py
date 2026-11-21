import mysql.connector
from flask import current_app
from mysql.connector import errorcode


class DatabaseConnectionError(RuntimeError):
    """Kegagalan koneksi database dengan pesan aman (tanpa password)."""


def _friendly_message(error, cfg):
    """Ubah error MySQL menjadi pesan mudah dipahami tanpa data sensitif."""
    code = getattr(error, "errno", None)
    if code == errorcode.ER_ACCESS_DENIED_ERROR:
        hint = ("Password MySQL belum diisi di file .env (DB_PASSWORD kosong)."
                if not cfg.get("password") else
                "Username atau password MySQL pada file .env tidak cocok.")
        return ("Koneksi database ditolak. " + hint +
                " Periksa DB_USER dan DB_PASSWORD di file .env.")
    if code == errorcode.ER_BAD_DB_ERROR:
        return ("Database '%s' tidak ditemukan. Impor database/hadirku.sql atau "
                "periksa DB_NAME di file .env." % cfg.get("database"))
    if code in (errorcode.CR_CONN_HOST_ERROR, errorcode.CR_CONNECTION_ERROR):
        return ("Server MySQL tidak dapat dihubungi di %s:%s. Pastikan MySQL sedang "
                "berjalan serta DB_HOST dan DB_PORT di file .env sudah benar."
                % (cfg.get("host"), cfg.get("port")))
    return "Koneksi ke database gagal (kode MySQL: %s). Periksa konfigurasi di file .env." % code


def get_db():
    """Membuka koneksi MySQL untuk satu operasi."""
    cfg = current_app.config["DB_CONFIG"]
    try:
        return mysql.connector.connect(**cfg)
    except mysql.connector.Error as error:
        message = _friendly_message(error, cfg)
        current_app.logger.error(message)
        # "from None" menyembunyikan error asli agar tidak muncul di traceback.
        raise DatabaseConnectionError(message) from None


def query_one(sql, params=()):
    db = get_db()
    try:
        cur = db.cursor(dictionary=True)
        cur.execute(sql, params)
        return cur.fetchone()
    finally:
        cur.close()
        db.close()


def query_all(sql, params=()):
    db = get_db()
    try:
        cur = db.cursor(dictionary=True)
        cur.execute(sql, params)
        return cur.fetchall()
    finally:
        cur.close()
        db.close()