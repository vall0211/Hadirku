-- phpMyAdmin SQL Dump
-- version 5.2.0
-- https://www.phpmyadmin.net/
--
-- Host: localhost:3306
-- Generation Time: Nov 26, 2026 at 06:12 AM
-- Server version: 8.0.30
-- PHP Version: 8.1.10

SET SQL_MODE = "NO_AUTO_VALUE_ON_ZERO";
START TRANSACTION;
SET time_zone = "+00:00";


/*!40101 SET @OLD_CHARACTER_SET_CLIENT=@@CHARACTER_SET_CLIENT */;
/*!40101 SET @OLD_CHARACTER_SET_RESULTS=@@CHARACTER_SET_RESULTS */;
/*!40101 SET @OLD_COLLATION_CONNECTION=@@COLLATION_CONNECTION */;
/*!40101 SET NAMES utf8mb4 */;

--
-- Database: `db_hadirku`
--

-- --------------------------------------------------------

--
-- Table structure for table `attendance`
--

CREATE TABLE `attendance` (
  `id` int NOT NULL,
  `user_id` int NOT NULL,
  `attendance_date` date NOT NULL,
  `check_in` time DEFAULT NULL,
  `check_out` time DEFAULT NULL,
  `status` enum('hadir','izin','sakit','alpha') CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'hadir',
  `created_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

--
-- Dumping data for table `attendance`
--

INSERT INTO `attendance` (`id`, `user_id`, `attendance_date`, `check_in`, `check_out`, `status`, `created_at`, `updated_at`) VALUES
(1, 1, '2026-11-16', '14:42:00', '14:42:11', 'hadir', '2026-11-16 07:42:00', '2026-11-16 07:42:11'),
(2, 7, '2026-11-21', '14:44:15', '14:45:17', 'sakit', '2026-11-21 07:44:15', '2026-11-21 08:06:49'),
(4, 7, '2026-11-22', NULL, NULL, 'sakit', '2026-11-21 08:02:32', '2026-11-21 08:02:32'),
(7, 8, '2026-11-21', '15:08:13', '15:08:14', 'izin', '2026-11-21 08:08:13', '2026-11-21 08:09:09'),
(9, 9, '2026-11-21', '15:10:14', '15:10:15', 'hadir', '2026-11-21 08:10:14', '2026-11-21 08:10:15'),
(10, 11, '2026-11-21', '15:12:21', '15:12:23', 'hadir', '2026-11-21 08:12:21', '2026-11-21 08:12:23'),
(11, 7, '2026-11-25', NULL, NULL, 'sakit', '2026-11-25 06:11:17', '2026-11-25 09:15:57'),
(12, 1, '2026-11-25', NULL, NULL, 'alpha', '2026-11-25 06:34:25', '2026-11-25 06:34:25'),
(13, 8, '2026-11-25', NULL, NULL, 'alpha', '2026-11-25 06:34:25', '2026-11-25 06:34:25'),
(14, 9, '2026-11-25', NULL, NULL, 'alpha', '2026-11-25 06:34:25', '2026-11-25 06:34:25'),
(15, 10, '2026-11-25', NULL, NULL, 'alpha', '2026-11-25 06:34:25', '2026-11-25 06:34:25'),
(16, 11, '2026-11-25', NULL, NULL, 'alpha', '2026-11-25 06:34:25', '2026-11-25 06:34:25'),
(19, 12, '2026-11-25', NULL, NULL, 'alpha', '2026-11-25 09:15:06', '2026-11-25 09:15:06'),
(20, 7, '2026-11-28', NULL, NULL, 'sakit', '2026-11-25 09:15:28', '2026-11-25 09:15:28'),
(21, 7, '2026-11-01', NULL, NULL, 'sakit', '2026-11-25 09:15:42', '2026-11-25 09:15:42'),
(23, 7, '2026-11-27', NULL, NULL, 'sakit', '2026-11-25 09:15:50', '2026-11-25 09:15:50'),
(24, 7, '2026-11-26', NULL, NULL, 'sakit', '2026-11-25 09:15:53', '2026-11-25 09:15:53'),
(26, 8, '2026-11-26', '07:29:57', NULL, 'hadir', '2026-11-26 00:29:57', '2026-11-26 00:29:57'),
(27, 10, '2026-11-26', '07:32:35', NULL, 'hadir', '2026-11-26 00:32:35', '2026-11-26 00:32:35'),
(28, 9, '2026-11-26', '07:33:21', NULL, 'hadir', '2026-11-26 00:33:21', '2026-11-26 00:33:21'),
(29, 12, '2026-11-26', '07:35:16', NULL, 'hadir', '2026-11-26 00:35:16', '2026-11-26 00:35:16'),
(30, 1, '2026-11-26', NULL, NULL, 'alpha', '2026-11-26 02:19:40', '2026-11-26 02:19:40'),
(31, 11, '2026-11-26', NULL, NULL, 'alpha', '2026-11-26 02:19:40', '2026-11-26 02:19:40'),
(33, 7, '2026-11-30', NULL, NULL, 'izin', '2026-11-26 02:24:39', '2026-11-26 02:24:39'),
(34, 15, '2026-11-26', NULL, NULL, 'izin', '2026-11-26 02:25:44', '2026-11-26 02:29:15');

-- --------------------------------------------------------

--
-- Table structure for table `attendance_violations`
--

CREATE TABLE `attendance_violations` (
  `id` int NOT NULL,
  `user_id` int NOT NULL,
  `attendance_id` int NOT NULL,
  `attendance_date` date NOT NULL,
  `violation_type` varchar(30) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'missing_checkout',
  `restriction_start` datetime NOT NULL,
  `restriction_end` datetime NOT NULL,
  `warning_shown_at` datetime DEFAULT NULL,
  `created_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP
) ;

-- --------------------------------------------------------

--
-- Table structure for table `leave_requests`
--

CREATE TABLE `leave_requests` (
  `id` int NOT NULL,
  `user_id` int NOT NULL,
  `request_date` date NOT NULL,
  `leave_date` date NOT NULL,
  `type` enum('izin','sakit') CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  `reason` text CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  `status` enum('pending','approved','rejected') CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'pending',
  `reviewed_by` int DEFAULT NULL,
  `reviewed_at` datetime DEFAULT NULL,
  `created_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

--
-- Dumping data for table `leave_requests`
--

INSERT INTO `leave_requests` (`id`, `user_id`, `request_date`, `leave_date`, `type`, `reason`, `status`, `reviewed_by`, `reviewed_at`, `created_at`) VALUES
(1, 7, '2026-11-21', '2026-11-21', 'izin', 'main ff', 'approved', NULL, '2026-11-21 14:58:39', '2026-11-21 07:58:13'),
(2, 7, '2026-11-21', '2026-11-22', 'sakit', 'Ditinggal dia', 'approved', NULL, '2026-11-21 15:02:32', '2026-11-21 08:01:49'),
(3, 7, '2026-11-21', '2026-11-21', 'izin', 'ke gacoan', 'approved', NULL, '2026-11-21 15:05:07', '2026-11-21 08:04:00'),
(4, 7, '2026-11-21', '2026-11-21', 'sakit', 'makan hati', 'approved', NULL, '2026-11-21 15:06:49', '2026-11-21 08:06:25'),
(5, 8, '2026-11-21', '2026-11-21', 'izin', 'main ml', 'approved', NULL, '2026-11-21 15:09:09', '2026-11-21 08:08:45'),
(6, 7, '2026-11-25', '2026-11-26', 'sakit', 'klfnbklan klak a', 'rejected', NULL, '2026-11-25 13:37:25', '2026-11-25 06:36:11'),
(7, 7, '2026-11-25', '2026-11-25', 'sakit', 'kjcqev ek j', 'approved', NULL, '2026-11-25 16:15:57', '2026-11-25 09:14:10'),
(8, 7, '2026-11-25', '2026-11-26', 'sakit', 'cjqerjv e;', 'approved', NULL, '2026-11-25 16:15:53', '2026-11-25 09:14:19'),
(9, 7, '2026-11-25', '2026-11-27', 'sakit', 'c', 'approved', NULL, '2026-11-25 16:15:50', '2026-11-25 09:14:27'),
(10, 7, '2026-11-25', '2026-11-21', 'sakit', 'clqevj rv', 'approved', NULL, '2026-11-25 16:15:46', '2026-11-25 09:14:39'),
(11, 7, '2026-11-25', '2026-11-01', 'sakit', 'eq jkr;qr', 'approved', NULL, '2026-11-25 16:15:42', '2026-11-25 09:14:47'),
(12, 7, '2026-11-25', '2026-11-28', 'sakit', 'cqjbvr k', 'approved', NULL, '2026-11-25 16:15:28', '2026-11-25 09:14:54'),
(13, 7, '2026-11-26', '2026-11-30', 'izin', 'Adalah, kepo banget dirimu ya', 'approved', 14, '2026-11-26 09:24:39', '2026-11-26 02:22:47'),
(14, 15, '2026-11-26', '2026-11-26', 'izin', 'Saya hari ini izin karena ingin pergi bersama istri saya ke adalah (kepo banget dirimu jadi admin)', 'approved', 14, '2026-11-26 09:29:15', '2026-11-26 02:28:21');

-- --------------------------------------------------------

--
-- Table structure for table `users`
--

CREATE TABLE `users` (
  `id` int NOT NULL,
  `full_name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  `username` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  `password_hash` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  `role` enum('admin','participant') CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'participant',
  `status` enum('active','inactive') CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'active',
  `created_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

--
-- Dumping data for table `users`
--

INSERT INTO `users` (`id`, `full_name`, `username`, `password_hash`, `role`, `status`, `created_at`) VALUES
(1, 'Nauval Risqullah', 'nauvalganteng', '$2b$12$9OvuZ4iGxU65N8OtjLDvvusWe8LF4geDPVrL.g0LNKXuonCDnjj6u', 'participant', 'active', '2026-11-16 07:41:08'),
(7, 'Ihsan Habibbullah', 'ihsan', '$2b$12$FRq.o0r36gt/YmJpjso7S.QP85Zuoj9N14kh7iwKgm5A.n8/A9LIq', 'participant', 'active', '2026-11-21 07:43:56'),
(8, 'Dio Putra', 'dio', '$2b$12$cjfIiUQLxk1cN52bUvLFVeQBZYUgGs3BcdulXj3PKqnW.nxZXqGUO', 'participant', 'active', '2026-11-21 08:07:56'),
(9, 'Hafiz Al Rizal', 'apis', '$2b$12$kGXe6LiHWHPPUbzR/XofG.kqU9mX4k4CQwMrrMi9mO4YntWXlBHVC', 'participant', 'active', '2026-11-21 08:09:57'),
(10, 'Fittian Mubaraq', 'fittian', '$2b$12$2.3YN7L6BjqNMyEQbddO2u.deu3Ks0cH6UaLDBykANQjU72xKcTr.', 'participant', 'active', '2026-11-21 08:10:57'),
(11, 'Rayvan Kahfi', 'rayvan', '$2b$12$YSVA6fPjaRdSWF/xkhnIOez5bFS0eKV7mCzlG9am5rmfDZkUMLEsW', 'participant', 'active', '2026-11-21 08:12:04'),
(12, 'Abraham', 'Abraham', '$2b$12$1Zcniav5DlAteh69cB7gyOYtbeEUfjty8Mfjg/JEEZULDVXZoCfuu', 'participant', 'active', '2026-11-25 09:04:25'),
(14, 'Afdal Adha Firnansyah', 'Afdal', '$2b$12$hGCX3Koa7M/wh.IM81JH5OubKTMI.HP.ujS1taFnujfSXN8TeLZva', 'admin', 'active', '2026-11-26 00:46:05'),
(15, 'Angkasa Aryanegara Aleandra', 'Angkasa', '$2b$12$yu/E9Dfd2Qi8p9XsvfY/r.ZZVM3WQJL5McQ36fuDZURiyHodJ6Dw2', 'participant', 'active', '2026-11-26 02:25:32');

--
-- Indexes for dumped tables
--

--
-- Indexes for table `attendance`
--
ALTER TABLE `attendance`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `uq_user_attendance_date` (`user_id`,`attendance_date`),
  ADD KEY `idx_attendance_date` (`attendance_date`),
  ADD KEY `idx_attendance_status` (`status`);

--
-- Indexes for table `attendance_violations`
--
ALTER TABLE `attendance_violations`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `uq_violation` (`attendance_id`,`violation_type`),
  ADD KEY `idx_restriction` (`user_id`,`restriction_start`,`restriction_end`);

--
-- Indexes for table `leave_requests`
--
ALTER TABLE `leave_requests`
  ADD PRIMARY KEY (`id`),
  ADD KEY `fk_leave_reviewer` (`reviewed_by`),
  ADD KEY `idx_leave_user_date_status` (`user_id`,`leave_date`,`status`),
  ADD KEY `idx_leave_date` (`leave_date`),
  ADD KEY `idx_leave_status` (`status`);

--
-- Indexes for table `users`
--
ALTER TABLE `users`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `username` (`username`);

--
-- AUTO_INCREMENT for dumped tables
--

--
-- AUTO_INCREMENT for table `attendance`
--
ALTER TABLE `attendance`
  MODIFY `id` int NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=36;

--
-- AUTO_INCREMENT for table `attendance_violations`
--
ALTER TABLE `attendance_violations`
  MODIFY `id` int NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `leave_requests`
--
ALTER TABLE `leave_requests`
  MODIFY `id` int NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=15;

--
-- AUTO_INCREMENT for table `users`
--
ALTER TABLE `users`
  MODIFY `id` int NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=16;

--
-- Constraints for dumped tables
--

--
-- Constraints for table `attendance`
--
ALTER TABLE `attendance`
  ADD CONSTRAINT `fk_attendance_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE RESTRICT;

--
-- Constraints for table `attendance_violations`
--
ALTER TABLE `attendance_violations`
  ADD CONSTRAINT `fk_violation_attendance` FOREIGN KEY (`attendance_id`) REFERENCES `attendance` (`id`) ON DELETE RESTRICT,
  ADD CONSTRAINT `fk_violation_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE RESTRICT;

--
-- Constraints for table `leave_requests`
--
ALTER TABLE `leave_requests`
  ADD CONSTRAINT `fk_leave_reviewer` FOREIGN KEY (`reviewed_by`) REFERENCES `users` (`id`) ON DELETE SET NULL,
  ADD CONSTRAINT `fk_leave_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE RESTRICT;
COMMIT;

/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40101 SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS */;
/*!40101 SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION */;
