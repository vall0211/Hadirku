"""Uji koneksi database HadirKu.

Jalankan dari mana saja:  python cek_koneksi.py
Skrip hanya membaca (SELECT) dan tidak pernah menampilkan password.
"""
import sys

import mysql.connector

from config import Config, ConfigError, ENV_PATH
from database import _friendly_message


def main():
    cfg = Config.DB_CONFIG
    try:
        Config.validate()
    except ConfigError as error:
        print("KONFIGURASI TIDAK VALID:", error)
        return 1
    print("File .env      :", ENV_PATH, "(ada)" if ENV_PATH.exists() else "(TIDAK DITEMUKAN)")
    print("Host / Port    : %s / %s" % (cfg["host"], cfg["port"]))
    print("User           :", cfg["user"])
    print("DB_PASSWORD    :", "terisi" if cfg["password"] else "KOSONG")
    print("Nama database  :", cfg["database"])
    print()
    try:
        db = mysql.connector.connect(**cfg)
    except mysql.connector.Error as error:
        print("GAGAL:", _friendly_message(error, cfg))
        return 1
    try:
        cur = db.cursor()
        cur.execute("SELECT COUNT(*) FROM users")
        print("BERHASIL: koneksi OK, tabel users terbaca (%s baris)." % cur.fetchone()[0])
        cur.close()
    except mysql.connector.Error:
        print("Koneksi OK, tetapi tabel 'users' belum ada. Impor database/hadirku.sql.")
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())