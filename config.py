import os
from pathlib import Path

from dotenv import load_dotenv

# =====================================================
# DIREKTORI PROYEK
# =====================================================

BASE_DIR = Path(__file__).resolve().parent
ENV_PATH = BASE_DIR / ".env"

# Membaca file .env dari direktori proyek
load_dotenv(ENV_PATH)


# =====================================================
# KONFIGURASI SECRET KEY
# =====================================================

_PLACEHOLDER_SECRETS = {
    "ganti-dengan-kunci-acak-yang-panjang",
    "ganti-secret-key-sebelum-digunakan",
    "isi_secret_key"
}

_MIN_SECRET_LENGTH = 16

# Token bootstrap administrator (opsional). Lebih panjang dari SECRET_KEY
# karena token ini diketik/ditempel manusia dan menjadi satu-satunya
# rahasia yang melindungi pembuatan admin pertama dari halaman web.
_PLACEHOLDER_BOOTSTRAP_TOKENS = {
    "ganti-dengan-token-bootstrap-acak",
    "isi_token_bootstrap",
}

_MIN_BOOTSTRAP_TOKEN_LENGTH = 32


# =====================================================
# CUSTOM CONFIGURATION ERROR
# =====================================================

class ConfigError(RuntimeError):
    """Konfigurasi environment tidak lengkap atau tidak valid."""


# =====================================================
# HELPER ENVIRONMENT
# =====================================================

def _env(name):
    return (os.getenv(name) or "").strip()


# =====================================================
# APPLICATION CONFIGURATION
# =====================================================

class Config:

    # SECRET KEY
    SECRET_KEY = _env("SECRET_KEY") or None

    # TOKEN BOOTSTRAP ADMINISTRATOR
    # Kosong/tidak diisi = registrasi administrator dari halaman web NONAKTIF.
    BOOTSTRAP_ADMIN_TOKEN = _env("BOOTSTRAP_ADMIN_TOKEN") or None

    # DATABASE CONFIGURATION
    DB_CONFIG = {
        "host": _env("DB_HOST") or "localhost",

        "port": (
            int(_env("DB_PORT") or "3306")
            if (_env("DB_PORT") or "3306").isdigit()
            else 0
        ),

        "user": _env("DB_USER") or "root",

        # Password boleh kosong
        "password": _env("DB_PASSWORD") or None,

        "database": _env("DB_NAME") or "db_hadirku",

        "charset": "utf8mb4",

        "collation": "utf8mb4_unicode_ci",

        "autocommit": False,
    }

    # =================================================
    # VALIDASI KONFIGURASI
    # =================================================

    @classmethod
    def validate(cls):

        problems = []

        # Validasi SECRET KEY
        secret = _env("SECRET_KEY")

        if not secret:
            problems.append("SECRET_KEY belum diisi")

        elif (
            secret in _PLACEHOLDER_SECRETS
            or len(secret) < _MIN_SECRET_LENGTH
        ):
            problems.append(
                "SECRET_KEY masih nilai contoh atau terlalu pendek "
                "(minimal %d karakter)" % _MIN_SECRET_LENGTH
            )

        # Validasi token bootstrap administrator (hanya jika diisi).
        # Nilai token TIDAK PERNAH dimasukkan ke pesan error.
        bootstrap_token = _env("BOOTSTRAP_ADMIN_TOKEN")

        if bootstrap_token:

            if (
                bootstrap_token in _PLACEHOLDER_BOOTSTRAP_TOKENS
                or len(bootstrap_token) < _MIN_BOOTSTRAP_TOKEN_LENGTH
            ):
                problems.append(
                    "BOOTSTRAP_ADMIN_TOKEN masih nilai contoh atau terlalu "
                    "pendek (minimal %d karakter; kosongkan untuk "
                    "menonaktifkan fitur)" % _MIN_BOOTSTRAP_TOKEN_LENGTH
                )

            elif bootstrap_token == secret:
                problems.append(
                    "BOOTSTRAP_ADMIN_TOKEN tidak boleh sama dengan SECRET_KEY"
                )

        # Validasi database
        for name in ("DB_HOST", "DB_USER", "DB_NAME"):

            if not _env(name):
                problems.append("%s belum diisi" % name)

        # DB_PASSWORD TIDAK WAJIB DIISI
        # Password kosong diperbolehkan.

        # Validasi port database
        port = _env("DB_PORT") or "3306"

        if not port.isdigit() or not 0 < int(port) < 65536:
            problems.append(
                "DB_PORT harus berupa angka port yang valid"
            )

        # Tampilkan error jika terdapat konfigurasi bermasalah
        if problems:

            raise ConfigError(
                "Konfigurasi belum lengkap: "
                + "; ".join(problems)
                + ". Isi pada file %s (lihat .env.example)." % ENV_PATH
            )