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