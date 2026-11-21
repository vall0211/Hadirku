-- phpMyAdmin SQL Dump
-- version 5.2.0
-- https://www.phpmyadmin.net/
--
-- Host: localhost:3306
-- Generation Time: Nov 21, 2026 at 08:14 AM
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
  `status` enum('hadir','izin','sakit','alpha') COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'hadir',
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
(10, 11, '2026-11-21', '15:12:21', '15:12:23', 'hadir', '2026-11-21 08:12:21', '2026-11-21 08:12:23');

-- --------------------------------------------------------

--
-- Table structure for table `leave_requests`
--

CREATE TABLE `leave_requests` (
  `id` int NOT NULL,
  `user_id` int NOT NULL,
  `request_date` date NOT NULL,
  `leave_date` date NOT NULL,
  `type` enum('izin','sakit') COLLATE utf8mb4_unicode_ci NOT NULL,
  `reason` text COLLATE utf8mb4_unicode_ci NOT NULL,
  `status` enum('pending','approved','rejected') COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'pending',
  `reviewed_by` int DEFAULT NULL,
  `reviewed_at` datetime DEFAULT NULL,
  `created_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

--
-- Dumping data for table `leave_requests`
--

INSERT INTO `leave_requests` (`id`, `user_id`, `request_date`, `leave_date`, `type`, `reason`, `status`, `reviewed_by`, `reviewed_at`, `created_at`) VALUES
(1, 7, '2026-11-21', '2026-11-21', 'izin', 'main ff', 'approved', 6, '2026-11-21 14:58:39', '2026-11-21 07:58:13'),
(2, 7, '2026-11-21', '2026-11-22', 'sakit', 'Ditinggal dia', 'approved', 6, '2026-11-21 15:02:32', '2026-11-21 08:01:49'),
(3, 7, '2026-11-21', '2026-11-21', 'izin', 'ke gacoan', 'approved', 6, '2026-11-21 15:05:07', '2026-11-21 08:04:00'),
(4, 7, '2026-11-21', '2026-11-21', 'sakit', 'makan hati', 'approved', 6, '2026-11-21 15:06:49', '2026-11-21 08:06:25'),
(5, 8, '2026-11-21', '2026-11-21', 'izin', 'main ml', 'approved', 6, '2026-11-21 15:09:09', '2026-11-21 08:08:45');

-- --------------------------------------------------------

--
-- Table structure for table `users`
--

CREATE TABLE `users` (
  `id` int NOT NULL,
  `full_name` varchar(100) COLLATE utf8mb4_unicode_ci NOT NULL,
  `username` varchar(50) COLLATE utf8mb4_unicode_ci NOT NULL,
  `password_hash` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `role` enum('admin','participant') COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'participant',
  `status` enum('active','inactive') COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'active',
  `created_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

--
-- Dumping data for table `users`
--

INSERT INTO `users` (`id`, `full_name`, `username`, `password_hash`, `role`, `status`, `created_at`) VALUES
(1, 'Nauval Risqullah', 'nauvalganteng', '$2b$12$9OvuZ4iGxU65N8OtjLDvvusWe8LF4geDPVrL.g0LNKXuonCDnjj6u', 'participant', 'active', '2026-11-16 07:41:08'),
(5, 'Afdal', 'Afdal', '$2b$12$ALO9dUy8cAFUo6JL5e6uaubfWG76TfoLOF0WqADKB5/G4wq4JRlsu', 'admin', 'active', '2026-11-21 07:37:47'),
(6, 'Tsumugi Rintaro', 'rintaro', '$2b$12$LepkOjbAtJy9yCtR04vQY..34hU0hl..Jv4V3zy3mmd.F0cfu1Jd2', 'admin', 'active', '2026-11-21 07:40:05'),
(7, 'Ihsan Habibbullah', 'ihsan', '$2b$12$FRq.o0r36gt/YmJpjso7S.QP85Zuoj9N14kh7iwKgm5A.n8/A9LIq', 'participant', 'active', '2026-11-21 07:43:56'),
(8, 'Dio Putra', 'dio', '$2b$12$cjfIiUQLxk1cN52bUvLFVeQBZYUgGs3BcdulXj3PKqnW.nxZXqGUO', 'participant', 'active', '2026-11-21 08:07:56'),
(9, 'Hafiz Al Rizal', 'apis', '$2b$12$kGXe6LiHWHPPUbzR/XofG.kqU9mX4k4CQwMrrMi9mO4YntWXlBHVC', 'participant', 'active', '2026-11-21 08:09:57'),
(10, 'Fittian Mubaraq', 'fittian', '$2b$12$2.3YN7L6BjqNMyEQbddO2u.deu3Ks0cH6UaLDBykANQjU72xKcTr.', 'participant', 'active', '2026-11-21 08:10:57'),
(11, 'Rayvan Kahfi', 'rayvan', '$2b$12$YSVA6fPjaRdSWF/xkhnIOez5bFS0eKV7mCzlG9am5rmfDZkUMLEsW', 'participant', 'active', '2026-11-21 08:12:04');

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
  MODIFY `id` int NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=11;

--
-- AUTO_INCREMENT for table `leave_requests`
--
ALTER TABLE `leave_requests`
  MODIFY `id` int NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=6;

--
-- AUTO_INCREMENT for table `users`
--
ALTER TABLE `users`
  MODIFY `id` int NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=12;

--
-- Constraints for dumped tables
--

--
-- Constraints for table `attendance`
--
ALTER TABLE `attendance`
  ADD CONSTRAINT `fk_attendance_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE RESTRICT;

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
