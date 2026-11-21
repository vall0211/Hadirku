-- ============================================================================
-- HadirKu - Migrasi 001: penyempurnaan skema pada database YANG SUDAH ADA
--
-- Tidak ada DROP TABLE, tidak ada penghapusan kolom, tidak ada penghapusan
-- data. Setiap langkah dicek dulu sehingga skrip ini aman dijalankan ulang.
--
-- Perubahan:
--   1. Kolom timestamp menjadi NOT NULL DEFAULT CURRENT_TIMESTAMP
--      (users.created_at, attendance.created_at/updated_at,
--       leave_requests.created_at). Nilai NULL lama diisi waktu sekarang.
--   2. Foreign key attendance.user_id dan leave_requests.user_id berubah dari
--      ON DELETE CASCADE menjadi RESTRICT, agar riwayat absensi/pengajuan
--      tidak ikut terhapus bila akun peserta dihapus.
--   3. Index idx_leave_user diganti idx_leave_user_date_status
--      (user_id, leave_date, status). Index baru dibuat lebih dulu.
--
-- URUTAN PENGGUNAAN
--   A. BACKUP (wajib), dari terminal:
--        mysqldump -u <user> -p --single-transaction --routines hadirku > backup_hadirku.sql
--   B. Jalankan blok "PEMERIKSAAN AWAL" di bawah dan baca hasilnya.
--   C. Jalankan seluruh file ini:
--        mysql -u <user> -p hadirku < database/migrations/001_hardening_schema.sql
--   D. Jalankan blok "VERIFIKASI" di bagian akhir.
--   E. Jika ada masalah, pulihkan:
--        mysql -u <user> -p hadirku < backup_hadirku.sql
--
-- Catatan: DDL MySQL (ALTER TABLE) tidak dapat di-rollback otomatis; backup
-- pada langkah A adalah satu-satunya jalur pemulihan.
-- ============================================================================

USE db_hadirku;

-- ----------------------------------------------------------------------------
-- PEMERIKSAAN AWAL (hanya membaca)
-- ----------------------------------------------------------------------------
-- Baris dengan timestamp NULL (akan diisi pada langkah 1):
SELECT 'users.created_at NULL' AS pemeriksaan, COUNT(*) AS jumlah FROM users WHERE created_at IS NULL
UNION ALL SELECT 'attendance.created_at NULL', COUNT(*) FROM attendance WHERE created_at IS NULL
UNION ALL SELECT 'attendance.updated_at NULL', COUNT(*) FROM attendance WHERE updated_at IS NULL
UNION ALL SELECT 'leave_requests.created_at NULL', COUNT(*) FROM leave_requests WHERE created_at IS NULL;

-- Nilai role/status tidak valid ('' muncul bila ENUM pernah diisi saat strict mode mati):
SELECT 'users role/status tidak valid' AS pemeriksaan, COUNT(*) AS jumlah
FROM users WHERE role NOT IN ('admin','participant') OR status NOT IN ('active','inactive');

-- Aturan foreign key saat ini:
SELECT TABLE_NAME, CONSTRAINT_NAME, DELETE_RULE
FROM information_schema.REFERENTIAL_CONSTRAINTS
WHERE CONSTRAINT_SCHEMA = DATABASE();

-- ----------------------------------------------------------------------------
-- LANGKAH 1: timestamp NOT NULL (data lama dipertahankan)
-- ----------------------------------------------------------------------------
UPDATE users          SET created_at = CURRENT_TIMESTAMP WHERE created_at IS NULL;
UPDATE attendance     SET created_at = CURRENT_TIMESTAMP WHERE created_at IS NULL;
UPDATE attendance     SET updated_at = COALESCE(created_at, CURRENT_TIMESTAMP) WHERE updated_at IS NULL;
UPDATE leave_requests SET created_at = CURRENT_TIMESTAMP WHERE created_at IS NULL;

ALTER TABLE users
    MODIFY created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP;

ALTER TABLE attendance
    MODIFY created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    MODIFY updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP;

ALTER TABLE leave_requests
    MODIFY created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP;

-- ----------------------------------------------------------------------------
-- LANGKAH 2: index gabungan pada leave_requests (dibuat sebelum index lama dilepas)
-- ----------------------------------------------------------------------------
SET @ada := (SELECT COUNT(*) FROM information_schema.STATISTICS
             WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'leave_requests'
               AND INDEX_NAME = 'idx_leave_user_date_status');
SET @sql := IF(@ada = 0,
    'ALTER TABLE leave_requests ADD INDEX idx_leave_user_date_status (user_id, leave_date, status)',
    'SELECT ''idx_leave_user_date_status sudah ada, dilewati'' AS info');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- Index lama idx_leave_user hanya dilepas jika index gabungan sudah ada
-- (foreign key fk_leave_user tetap memiliki index pendukung).
SET @lama := (SELECT COUNT(*) FROM information_schema.STATISTICS
              WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'leave_requests'
                AND INDEX_NAME = 'idx_leave_user');
SET @baru := (SELECT COUNT(*) FROM information_schema.STATISTICS
              WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'leave_requests'
                AND INDEX_NAME = 'idx_leave_user_date_status');
SET @sql := IF(@lama > 0 AND @baru > 0,
    'ALTER TABLE leave_requests DROP INDEX idx_leave_user',
    'SELECT ''idx_leave_user tidak ada atau belum ada pengganti, dilewati'' AS info');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- ----------------------------------------------------------------------------
-- LANGKAH 3: foreign key CASCADE -> RESTRICT
-- Dilakukan dengan dua ALTER terpisah (DROP lalu ADD) karena beberapa versi
-- MySQL menolak menghapus dan menambah constraint bernama sama dalam satu ALTER.
-- Tidak ada data yang berubah; pada tabel yang sudah konsisten tidak ada baris
-- yatim yang dapat membuat ADD gagal.
-- ----------------------------------------------------------------------------
-- attendance.fk_attendance_user
SET @perlu := (SELECT COUNT(*) FROM information_schema.REFERENTIAL_CONSTRAINTS
               WHERE CONSTRAINT_SCHEMA = DATABASE() AND TABLE_NAME = 'attendance'
                 AND CONSTRAINT_NAME = 'fk_attendance_user' AND DELETE_RULE = 'CASCADE');
SET @sql := IF(@perlu > 0, 'ALTER TABLE attendance DROP FOREIGN KEY fk_attendance_user',
    'SELECT ''fk_attendance_user bukan CASCADE atau tidak ditemukan, dilewati'' AS info');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;
SET @sql := IF(@perlu > 0,
    'ALTER TABLE attendance ADD CONSTRAINT fk_attendance_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE RESTRICT',
    'SELECT ''dilewati'' AS info');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- leave_requests.fk_leave_user
SET @perlu := (SELECT COUNT(*) FROM information_schema.REFERENTIAL_CONSTRAINTS
               WHERE CONSTRAINT_SCHEMA = DATABASE() AND TABLE_NAME = 'leave_requests'
                 AND CONSTRAINT_NAME = 'fk_leave_user' AND DELETE_RULE = 'CASCADE');
SET @sql := IF(@perlu > 0, 'ALTER TABLE leave_requests DROP FOREIGN KEY fk_leave_user',
    'SELECT ''fk_leave_user bukan CASCADE atau tidak ditemukan, dilewati'' AS info');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;
SET @sql := IF(@perlu > 0,
    'ALTER TABLE leave_requests ADD CONSTRAINT fk_leave_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE RESTRICT',
    'SELECT ''dilewati'' AS info');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- ----------------------------------------------------------------------------
-- VERIFIKASI (hanya membaca)
-- ----------------------------------------------------------------------------
-- Semua DELETE_RULE user_id harus RESTRICT; fk_leave_reviewer tetap SET NULL.
SELECT TABLE_NAME, CONSTRAINT_NAME, DELETE_RULE
FROM information_schema.REFERENTIAL_CONSTRAINTS
WHERE CONSTRAINT_SCHEMA = DATABASE();

-- Kolom timestamp harus IS_NULLABLE = NO.
SELECT TABLE_NAME, COLUMN_NAME, IS_NULLABLE, COLUMN_DEFAULT
FROM information_schema.COLUMNS
WHERE TABLE_SCHEMA = DATABASE()
  AND COLUMN_NAME IN ('created_at', 'updated_at');

-- Constraint UNIQUE (user_id, attendance_date) harus tetap ada.
SELECT INDEX_NAME, COLUMN_NAME, NON_UNIQUE
FROM information_schema.STATISTICS
WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'attendance' AND INDEX_NAME = 'uq_user_attendance_date';

-- Jumlah baris tidak boleh berubah dibanding sebelum migrasi.
SELECT (SELECT COUNT(*) FROM users) AS users,
       (SELECT COUNT(*) FROM attendance) AS attendance,
       (SELECT COUNT(*) FROM leave_requests) AS leave_requests;
