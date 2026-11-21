# Laporan Audit Teknis HadirKu (Fase 1)

Tanggal: 15 November 2026
Sumber: `Aplikasi_Hadirku__11_.zip` (diekstrak dan dibaca langsung; tidak ada kode yang diubah pada tahap ini).

## 0. Status verifikasi dan batasan environment

Hanya temuan yang dibaca langsung dari kode yang dilaporkan di bawah. Belum ada satu pun perbaikan yang dijalankan atau diuji.

Environment kerja saya saat audit ini:

| Komponen | Status |
|---|---|
| Python 3.12, Flask 3.1.3, Jinja2, openpyxl, reportlab, sqlite3 | Tersedia |
| MySQL / MariaDB server | **Tidak ada** |
| `mysql-connector-python`, `bcrypt`, `pytest` | **Tidak terpasang** |
| Akses jaringan (pip install) | **Tidak ada** |

Akibatnya, semua alur yang bergantung pada MySQL (transaksi, `FOR UPDATE`, `ON DUPLICATE KEY`, migrasi) tidak dapat dijalankan di sini. Yang dapat saya uji: logika murni (aturan absensi, validasi, zona waktu), rendering template, CSRF, dan throttling, dengan lapisan database yang di-stub.

## 1. Inventaris singkat

- Backend: `app.py` (499 baris, semua rute dalam satu fungsi `create_app`), `config.py`, `database.py`.
- Template: 11 file (auth, admin, peserta). Helper tampilan (`jam`, `tgl`, `tgl_hari`, `bulan_label`) didefinisikan sebagai macro di `base_admin.html` dan `base_peserta.html`; ini bukan bug.
- Database: `db_hadirku.sql` (users, attendance, leave_requests) dan satu migrasi `001_hardening_schema`.
- Tes otomatis: tidak ada. Dokumentasi: tidak ada README.
- `static/css/style.css` dan `static/js/interaksi.js`: kosong (0 byte) dan tidak dirujuk template.

## 2. Temuan

Tingkat risiko: **Kritis** / **Tinggi** / **Sedang** / **Rendah**.

### A. Keamanan

| # | Temuan | Lokasi | Penjelasan | Risiko | Perbaikan | Verifikasi |
|---|---|---|---|---|---|---|
| A1 | Tidak ada proteksi CSRF | Semua form POST; tidak ada token di `templates/**` | Situs lain dapat memicu check-in/out, approve/reject izin, atau menonaktifkan peserta atas nama admin yang sedang login | Kritis | Token CSRF per sesi pada semua POST (form dan fetch), validasi di `before_request` | Tes: POST tanpa/dengan token salah ditolak 400/403 |
| A2 | Sesi tidak dicek ulang terhadap status akun | `login_required` / `role_required`, `app.py:57-78`; `current_user()` hanya untuk tampilan | Peserta yang dinonaktifkan admin tetap bisa absen dan mengajukan izin sampai sesi berakhir | Tinggi | Muat user dari DB tiap request, tolak dan bersihkan sesi jika `inactive` atau role berubah | Tes: nonaktifkan akun lalu pakai sesi lama, harus ditolak |
| A3 | Logout lewat GET | `app.py:173` | Logout dapat dipicu `<img src="/logout">` dari situs lain | Rendah | Ubah ke POST + CSRF | Tes: GET /logout tidak memutus sesi |
| A4 | Tidak ada pembatasan percobaan login | `login()`, `app.py:120` | Brute force password tanpa hambatan | Tinggi | Throttling per username+IP (penyimpanan di DB agar tahan restart/multi-proses) | Tes: N gagal berturut-turut menghasilkan 429 |
| A5 | Registrasi publik tanpa throttle | `register()`, `app.py:143` | Pembuatan akun massal; pesan "Username sudah digunakan" membuka enumerasi username | Sedang | Throttle per IP; pertimbangkan persetujuan admin | Tes |
| A6 | `debug=True` pada entrypoint | `app.py:500` | Werkzeug debugger (eksekusi kode jarak jauh) aktif jika dijalankan langsung | Kritis (di produksi) | Debug hanya dari env, default mati; `run.py` terpisah | Tes konfigurasi |
| A7 | Cookie sesi tanpa kebijakan eksplisit | `config.py`: tidak ada `SESSION_COOKIE_*` | Secure/SameSite/HttpOnly bergantung default; tidak ada masa berlaku sesi | Sedang | `HttpOnly`, `SameSite=Lax`, `Secure` di produksi, `PERMANENT_SESSION_LIFETIME` | Tes header Set-Cookie |
| A8 | Tidak ada security header | seluruh respons | Tanpa CSP, X-Frame-Options, nosniff, Referrer-Policy | Sedang | `after_request` | Tes header |
| A9 | `.env` asli ikut dalam ZIP | root proyek | Berisi SECRET_KEY (64 karakter, bukan placeholder), `DB_USER=root`, DB_PASSWORD terisi. Nilai tidak saya tampilkan. | Kritis | **Anggap kredensial itu bocor: ganti SECRET_KEY dan password MySQL.** Jangan sertakan `.env` dalam distribusi | Pemeriksaan isi ZIP rilis |
| A10 | Aplikasi memakai akun MySQL `root` | `.env` | Hak terlalu besar bila ada SQL injection atau kebocoran kredensial | Tinggi | Akun khusus dengan hak SELECT/INSERT/UPDATE pada DB aplikasi | Dokumentasi + skrip pembuatan user |
| A11 | `.venv/` (81 MB, binary Windows) dan `__pycache__/` ikut dalam ZIP | root proyek | Tidak portabel, membengkakkan paket | Rendah | Kecualikan dari rilis; `.gitignore` sudah mencakup | Isi ZIP rilis |
| A12 | Tidak ada handler 403/500; error DB dirender sebagai HTML mentah | `app.py:481-487` | `render_template("404.html")` memanggil template **yang tidak ada**, sehingga setiap 404 berujung 500 | Sedang | Template error terpusat 400/403/404/405/409/422/500/503 | Tes: URL tak dikenal menghasilkan halaman 404 |

Catatan positif yang saya verifikasi di kode: query memakai parameter (tidak ditemukan SQL injection), bcrypt cost 12 dengan upgrade otomatis dari hash lama, `session.clear()` saat login, pesan login generik, validasi konfigurasi saat startup tanpa membocorkan nilai, tidak ada pendaftaran admin publik.

### B. Logika bisnis dan integritas data

| # | Temuan | Lokasi | Penjelasan | Risiko | Perbaikan | Verifikasi |
|---|---|---|---|---|---|---|
| B1 | **Persetujuan izin menimpa absensi yang sudah ada** | `review_leave_request`, `app.py:301-307` | `ON DUPLICATE KEY UPDATE status=VALUES(status)` mengubah baris `hadir` (yang sudah punya check_in/out) menjadi `izin`/`sakit` sambil mempertahankan jam. Data absensi rusak dan bertentangan dengan aturan "jangan menimpa aktivitas absensi" | Kritis | Deteksi konflik sebelum approve; tolak approve (atau minta koreksi eksplisit oleh admin dengan alasan dan audit) | Tes: approve pada tanggal yang sudah check-in tidak mengubah baris |
| B2 | Zona waktu tidak konsisten | `date.today()` (zona OS Python) vs `CURTIME()/CURDATE()/NOW()` (zona server MySQL), `app.py:191,214,346,365,384,297` | Tanggal absensi dari Python dan jam dari MySQL bisa berbeda hari/zona; grafik (CURDATE) dan statistik hari ini (date.today) bisa tidak sejalan | Tinggi | Satu sumber waktu: Python `Asia/Jakarta`, kirim sebagai parameter; hapus pemakaian `CURTIME/CURDATE/NOW` | Tes dengan jam palsu di sekitar tengah malam |
| B3 | Absen di hari libur/akhir pekan diperbolehkan; tidak ada jadwal kerja, hari libur, atau periode magang | `check_in()` | Semua hari dianggap hari kerja | Sedang | Tabel `holidays` dan aturan jadwal kerja; **butuh keputusan Anda** (lihat bagian 4) | Tes |
| B4 | Tidak ada konsep terlambat, pulang cepat, alpha otomatis | `app.py` | `alpha` ada di ENUM dan dihitung di laporan, tetapi tidak ada proses yang membuatnya | Sedang | Aturan jadwal + proses penandaan alpha yang menghormati jadwal dan cuti | Tes |
| B5 | Pengajuan izin: validasi tanggal lemah | `participant_leave_request`, `app.py:400-440` | Tanggal masa lalu/jauh diterima; tidak dicek bentrok dengan absensi atau izin approved; cek duplikat pending bukan atomik (SELECT lalu INSERT) | Sedang | Validasi rentang, deteksi konflik, constraint unik terhadap duplikat pending | Tes konkuren |
| B6 | Check-in tidak menolak tanggal yang sudah izin/sakit secara eksplisit | `check_in()` | Hanya mengandalkan `IntegrityError` dari UNIQUE, lalu pesan generik | Rendah | Cek status eksplisit dengan pesan yang jelas | Tes |
| B7 | Tidak ada audit log | seluruh aplikasi | Aktivasi/nonaktivasi akun, persetujuan izin, koreksi tidak tercatat (siapa, kapan, nilai lama/baru) | Tinggi | Tabel `audit_logs` + pencatatan dalam transaksi yang sama | Tes |
| B8 | Dashboard admin: "peserta" menghitung semua akun termasuk nonaktif; tidak ada kartu aktif/nonaktif/pending seperti yang dispesifikasikan | `admin_dashboard` | Statistik tidak sesuai definisi | Sedang | Hitung per kategori, definisi periode jelas | Tes angka |
| B9 | Tidak ada koreksi absensi oleh admin, pencarian/filter peserta, detail peserta, laporan harian/mingguan/per-peserta, ekspor Excel/PDF | rute admin | Fitur yang dispesifikasikan belum ada | Sedang | Implementasi bertahap (lihat bagian 4) | Tes ekspor |

### C. Penanganan error dan koneksi

| # | Temuan | Lokasi | Risiko | Perbaikan |
|---|---|---|---|---|
| C1 | `check_out`, `change_participant_status`, `participant_leave_request` tidak memakai `try/finally`: exception menyisakan koneksi/cursor terbuka dan tidak rollback | `app.py:242-255, 380-395, 410-435` | Sedang | Context manager koneksi/transaksi terpusat |
| C2 | Satu koneksi MySQL baru per query, tanpa pool; satu request dapat membuka beberapa koneksi (termasuk `current_user()` di context processor tiap render) | `database.py`, `app.py:88-90` | Sedang | Pool atau satu koneksi per request |
| C3 | Pesan error DB merujuk `database/hadirku.sql`, padahal file bernama `db_hadirku.sql` | `database.py` | Rendah | Samakan nama |

### D. Database dan konfigurasi

| # | Temuan | Penjelasan | Risiko |
|---|---|---|---|
| D1 | Nama database tidak konsisten: komentar migrasi/`catatan` menyebut `hadirku`; skema dan kode memakai `db_hadirku` | Operator dapat menjalankan migrasi pada database yang salah | Sedang |
| D2 | Migrasi 001 berformat SQL manual tanpa pelacakan versi (tabel `schema_migrations`) | Tidak dapat diketahui migrasi mana yang sudah berjalan | Sedang |
| D3 | `users` tidak punya `updated_at`; `leave_requests` tidak punya `updated_at`; tidak ada constraint yang mencegah dua pengajuan pending untuk tanggal yang sama | Integritas hanya dijaga aplikasi | Sedang |
| D4 | `requirements.txt` memakai rentang longgar (`bcrypt>=4.0` tanpa batas atas); `openpyxl`/`reportlab` belum tercantum untuk ekspor | Build tidak dapat diulang | Rendah |
| D5 | `cek_koneksi.py` dan `scripts/create_admin.py` mengimpor `app.py`, yang menjalankan `create_app()` saat import (`app = create_app()` di level modul) | Efek samping saat import; menyulitkan tes | Rendah |

### E. Antarmuka

| # | Temuan | Risiko |
|---|---|---|
| E1 | Bootstrap Icons dan Chart.js dimuat dari CDN; font dari Google Fonts. Tanpa internet, ikon admin dan grafik gagal tampil. | Sedang |
| E2 | Logout pada navigasi berupa tautan GET (lihat A3) | Rendah |
| E3 | Belum ada konfirmasi pada aksi sensitif (nonaktifkan akun, tolak/setujui izin) | Rendah |
| E4 | `style.css` dan `interaksi.js` kosong dan tidak dipakai; sisa dari struktur awal | Rendah |

## 3. Yang belum dapat saya nilai

- Tampilan visual dan responsivitas (belum dirender di browser).
- Perilaku nyata terhadap data MySQL Anda yang sudah ada (saya tidak punya dump datanya).
- Isi `Laporan_Pengembangan_Aplikasi_HadirKu.pdf` dan 16 gambar referensi desain (belum dibuka pada tahap ini).

## 4. Keputusan yang saya perlukan sebelum Fase 2

1. **Pengujian**: tes terhadap MySQL sungguhan tidak bisa dijalankan di sini. Saya sarankan tes terdiri dari (a) tes logika murni dan rendering yang benar-benar saya jalankan di sini, dan (b) tes integrasi MySQL yang saya tulis tetapi Anda jalankan di mesin Anda (`pytest tests/integration`); keduanya akan dilaporkan terpisah.
2. **Cakupan arsitektur**: prompt meminta modul `auth/admin/participant/...` dan beberapa tabel baru, sedangkan catatan proyek Anda sebelumnya meminta implementasi sederhana tanpa fitur tambahan. Saya usulkan refactor sedang: paket `app/` dengan blueprint per area, nama endpoint dipertahankan agar template tidak rusak, tanpa lapisan "repositories" terpisah.
3. **Aturan hari kerja**: apakah Senin-Jumat, jam masuk/pulang berapa, dan apakah batas terlambat perlu ada? Tanpa ini, B3 dan B4 hanya bisa saya selesaikan sebagian.
4. **Ekspor Excel/PDF dan koreksi absensi**: sertakan sekarang atau tahap berikutnya?

## 5. Tindakan segera yang tidak menunggu kode

- Ganti `SECRET_KEY` dan password MySQL, lalu buat akun database khusus aplikasi (bukan `root`), karena `.env` asli ikut terkirim dalam ZIP.
