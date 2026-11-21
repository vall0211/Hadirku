
"""
Membuat akun ADMINISTRATOR HadirKu dari terminal.

Jalankan dari mana saja:
    python scripts/create_admin.py

Skrip ini sengaja dibuat sebagai alat terminal, bukan halaman web:
tidak ada registrasi admin publik.

Konfigurasi dan koneksi database memakai mekanisme aplikasi
yang sama (config.py, database.py, file .env).

Hashing bcrypt memakai fungsi hash_password() dari app.py
sehingga hasilnya identik dengan akun yang dibuat lewat:
    flask --app app create-admin

Password ditampilkan saat diketik melalui input().
"""

import re
import sys
from pathlib import Path

# Agar "import config / database / app" bekerja dari direktori mana pun.
ROOT = Path(__file__).resolve().parent.parent

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mysql.connector import Error as MySQLError, IntegrityError  # noqa: E402

from config import ConfigError, ENV_PATH  # noqa: E402

try:
    # Mengimpor app.py menjalankan Config.validate().
    # .env yang belum lengkap langsung ditolak sebelum input diminta.
    from app import app, hash_password, password_too_long  # noqa: E402

except ConfigError as error:
    print("KONFIGURASI TIDAK VALID:", error)
    sys.exit(1)

from database import DatabaseConnectionError, get_db  # noqa: E402


MIN_PASSWORD_LENGTH = 8
MAX_FULL_NAME = 100
MAX_USERNAME = 50
MAX_PASSWORD_TRIES = 3


class Cancelled(Exception):
    """Proses dibatalkan tanpa mengubah data."""


def ask_full_name():
    while True:
        value = " ".join(
            input("Nama lengkap administrator : ").split()
        )

        if not value:
            print("  Nama tidak boleh kosong.")

        elif len(value) > MAX_FULL_NAME:
            print(
                "  Nama maksimal %d karakter."
                % MAX_FULL_NAME
            )

        else:
            return value


def ask_username():
    while True:
        value = input("Username                   : ").strip()

        if not value:
            print("  Username tidak boleh kosong.")

        elif len(value) > MAX_USERNAME:
            print(
                "  Username maksimal %d karakter."
                % MAX_USERNAME
            )

        elif re.search(r"\s", value):
            print("  Username tidak boleh mengandung spasi.")

        else:
            return value


def ask_password():
    """
    Meminta password dan konfirmasi dengan karakter terlihat.
    """

    for attempt in range(1, MAX_PASSWORD_TRIES + 1):

        password = input("Password                   : ")
        confirm = input("Konfirmasi password        : ")

        if len(password) < MIN_PASSWORD_LENGTH:
            problem = (
                "Password minimal %d karakter."
                % MIN_PASSWORD_LENGTH
            )

        elif password_too_long(password):
            problem = (
                "Password terlalu panjang (maksimal 72 byte)."
            )

        elif password != confirm:
            problem = "Password dan konfirmasi tidak sama."

        else:
            return password

        print("  " + problem)

        if attempt < MAX_PASSWORD_TRIES:
            print(
                "  Coba lagi (%d/%d)."
                % (attempt + 1, MAX_PASSWORD_TRIES)
            )

    raise Cancelled(
        "Password tidak valid %d kali berturut-turut. "
        "Tidak ada akun yang dibuat."
        % MAX_PASSWORD_TRIES
    )


def username_exists(cur, username):
    cur.execute(
        "SELECT id FROM users WHERE username=%s",
        (username,)
    )

    return cur.fetchone() is not None


def insert_admin(full_name, username, password):
    """
    Simpan akun administrator.

    Mengembalikan:
        True  : akun berhasil dibuat.
        False : username sudah digunakan.
    """

    db = get_db()
    cur = db.cursor()

    try:
        if username_exists(cur, username):
            return False

        cur.execute(
            """
            INSERT INTO users
                (full_name, username, password_hash, role, status)
            VALUES
                (%s, %s, %s, 'admin', 'active')
            """,
            (
                full_name,
                username,
                hash_password(password),
            ),
        )

        db.commit()

        return True

    except IntegrityError:
        # Mengantisipasi username dipakai proses lain
        # setelah pemeriksaan username_exists().
        db.rollback()
        return False

    except Exception:
        db.rollback()
        raise

    finally:
        cur.close()
        db.close()


def check_connection():
    """
    Pastikan database dapat dihubungi dan tabel users tersedia
    sebelum meminta input pengguna.
    """

    db = get_db()
    cur = db.cursor()

    try:
        cur.execute("SELECT 1 FROM users LIMIT 1")
        cur.fetchall()

    finally:
        cur.close()
        db.close()


def main():
    print("== Pembuatan akun administrator HadirKu ==")
    print("File .env : %s" % ENV_PATH)

    try:
        with app.app_context():

            # Periksa koneksi database sebelum meminta input.
            try:
                check_connection()

            except MySQLError as error:
                code = getattr(error, "errno", None)

                if code == 1146:
                    print(
                        "GAGAL: tabel 'users' belum ada. "
                        "Impor database/hadirku.sql terlebih dahulu."
                    )

                else:
                    print(
                        "GAGAL: kesalahan database "
                        "(kode MySQL: %s)." % code
                    )

                return 1

            print("Koneksi database OK.\n")

            # Input identitas administrator.
            full_name = ask_full_name()
            username = ask_username()

            # Password terlihat saat diketik.
            password = ask_password()

            try:
                created = insert_admin(
                    full_name,
                    username,
                    password
                )

            except MySQLError as error:
                print(
                    "GAGAL: kesalahan database "
                    "(kode MySQL: %s). "
                    "Tidak ada akun yang dibuat."
                    % getattr(error, "errno", None)
                )

                return 1

            finally:
                # Melepaskan referensi password secepat mungkin.
                password = None

            if not created:
                print(
                    "\nGAGAL: username '%s' sudah digunakan. "
                    "Tidak ada data yang diubah."
                    % username
                )

                return 1

            print(
                "\nBERHASIL: akun administrator '%s' dibuat."
                % username
            )

            print(
                "Silakan login di halaman /login "
                "dengan username tersebut dan password "
                "yang baru dimasukkan."
            )

            return 0

    except DatabaseConnectionError as error:
        print("GAGAL:", error)
        return 1

    except Cancelled as error:
        print("\nDIBATALKAN:", error)
        return 1

    except (KeyboardInterrupt, EOFError):
        print("\nDIBATALKAN. Tidak ada akun yang dibuat.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
