-- 景枢知途 PathPivot 分析中台建表脚本
-- 目标库 pathpivot_analysis 字符集 utf8mb4
-- 首次部署人工执行 mysql -uroot -p < sql/001_schema.sql

CREATE DATABASE IF NOT EXISTS `pathpivot_analysis`
    DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;

USE `pathpivot_analysis`;

SET NAMES utf8mb4;

CREATE TABLE IF NOT EXISTS `algorithm_run` (
  `id` varchar(64) NOT NULL,
  `name` varchar(128) NOT NULL,
  `category` varchar(32) NOT NULL,
  `status` varchar(16) NOT NULL,
  `started_at` datetime NOT NULL,
  `finished_at` datetime DEFAULT NULL,
  `duration_ms` int NOT NULL,
  `input_nodes` int NOT NULL,
  `output_count` int NOT NULL,
  `metrics` json DEFAULT NULL,
  `trace_id` varchar(200) NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_algorithm_run_category` (`category`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
CREATE TABLE IF NOT EXISTS `analysis_user` (
  `id` int NOT NULL AUTO_INCREMENT,
  `username` varchar(50) NOT NULL,
  `password_md5` varchar(64) NOT NULL,
  `nickname` varchar(50) NOT NULL,
  `role` varchar(32) NOT NULL,
  `deleted` int NOT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `ix_analysis_user_username` (`username`)
) ENGINE=InnoDB AUTO_INCREMENT=2 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
CREATE TABLE IF NOT EXISTS `community_skill` (
  `id` int NOT NULL AUTO_INCREMENT,
  `community_id` varchar(64) NOT NULL,
  `skill_name` varchar(64) NOT NULL,
  `weight` float NOT NULL,
  `volume` int NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_community_skill_community_id` (`community_id`),
  KEY `ix_community_skill_skill_name` (`skill_name`)
) ENGINE=InnoDB AUTO_INCREMENT=157 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
CREATE TABLE IF NOT EXISTS `emerging_job` (
  `id` varchar(64) NOT NULL,
  `title` varchar(128) NOT NULL,
  `alias` json DEFAULT NULL,
  `community_id` varchar(64) NOT NULL,
  `community_name` varchar(128) NOT NULL,
  `confidence` float NOT NULL,
  `status` varchar(32) NOT NULL,
  `skill_core` json DEFAULT NULL,
  `demand_index` int NOT NULL,
  `growth_rate` float NOT NULL,
  `salary_hint` varchar(64) NOT NULL,
  `agent_verdict` text,
  `reviewer` varchar(64) NOT NULL,
  `review_note` text,
  `rule_hits` json DEFAULT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_emerging_job_status` (`status`),
  KEY `ix_emerging_job_title` (`title`),
  KEY `ix_emerging_job_community_id` (`community_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
CREATE TABLE IF NOT EXISTS `evidence` (
  `id` varchar(64) NOT NULL,
  `target_type` varchar(32) NOT NULL,
  `target_id` varchar(64) NOT NULL,
  `kind` varchar(32) NOT NULL,
  `title` varchar(200) NOT NULL,
  `summary` text,
  `source` varchar(200) NOT NULL,
  `source_url` varchar(300) NOT NULL,
  `weight` float NOT NULL,
  `at` datetime NOT NULL,
  `meta` json DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_evidence_target_id` (`target_id`),
  KEY `ix_evidence_kind` (`kind`),
  KEY `ix_evidence_target_type` (`target_type`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
CREATE TABLE IF NOT EXISTS `jd_record` (
  `id` int NOT NULL AUTO_INCREMENT,
  `source` varchar(32) NOT NULL,
  `source_name` varchar(64) NOT NULL,
  `company_name` varchar(256) NOT NULL,
  `title` varchar(256) NOT NULL,
  `salary` varchar(128) NOT NULL,
  `city` varchar(64) NOT NULL,
  `experience` varchar(64) NOT NULL,
  `education` varchar(64) NOT NULL,
  `skills` json DEFAULT NULL,
  `job_desc` text,
  `published_at` datetime DEFAULT NULL,
  `crawled_at` datetime NOT NULL,
  `synced_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_jd_record_city` (`city`),
  KEY `ix_jd_record_crawled_at` (`crawled_at`),
  KEY `ix_jd_record_source` (`source`),
  KEY `ix_jd_record_title` (`title`)
) ENGINE=InnoDB AUTO_INCREMENT=1706 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
CREATE TABLE IF NOT EXISTS `jd_skill` (
  `id` int NOT NULL AUTO_INCREMENT,
  `jd_id` int NOT NULL,
  `skill` varchar(64) NOT NULL,
  `origin` varchar(16) NOT NULL DEFAULT 'source',
  `crawled_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_jd_skill_skill` (`skill`),
  KEY `ix_jd_skill_origin` (`origin`),
  KEY `ix_jd_skill_crawled_at` (`crawled_at`),
  KEY `ix_jd_skill_jd_id` (`jd_id`)
) ENGINE=InnoDB AUTO_INCREMENT=14005 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
CREATE TABLE IF NOT EXISTS `review_task` (
  `id` varchar(64) NOT NULL,
  `target_type` varchar(32) NOT NULL,
  `target_id` varchar(64) NOT NULL,
  `title` varchar(160) NOT NULL,
  `reason` text,
  `priority` varchar(16) NOT NULL,
  `confidence` float NOT NULL,
  `evidence_preview` json DEFAULT NULL,
  `suggested_label` varchar(128) NOT NULL,
  `status` varchar(16) NOT NULL,
  `decision` varchar(32) NOT NULL,
  `note` text,
  `reviewer` varchar(64) NOT NULL,
  `created_at` datetime NOT NULL,
  `decided_at` datetime DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_review_task_target_id` (`target_id`),
  KEY `ix_review_task_target_type` (`target_type`),
  KEY `ix_review_task_status` (`status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
CREATE TABLE IF NOT EXISTS `rule` (
  `id` varchar(64) NOT NULL,
  `name` varchar(128) NOT NULL,
  `enabled` tinyint(1) NOT NULL,
  `priority` int NOT NULL,
  `description` text,
  `conditions` json DEFAULT NULL,
  `action` varchar(32) NOT NULL,
  `hit_count` int NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
CREATE TABLE IF NOT EXISTS `rule_hit` (
  `id` int NOT NULL AUTO_INCREMENT,
  `rule_id` varchar(64) NOT NULL,
  `rule_name` varchar(128) NOT NULL,
  `target_type` varchar(32) NOT NULL,
  `target_id` varchar(64) NOT NULL,
  `hit_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_rule_hit_rule_id` (`rule_id`),
  KEY `ix_rule_hit_target_id` (`target_id`)
) ENGINE=InnoDB AUTO_INCREMENT=37 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
CREATE TABLE IF NOT EXISTS `skill_community` (
  `id` varchar(64) NOT NULL,
  `name` varchar(128) NOT NULL,
  `algorithm` varchar(64) NOT NULL,
  `modularity` float NOT NULL,
  `cohesion` float NOT NULL,
  `size` int NOT NULL,
  `suggested_job` varchar(128) NOT NULL,
  `status` varchar(32) NOT NULL,
  `confidence` float NOT NULL,
  `evidence_count` int NOT NULL,
  `sample_size` int NOT NULL,
  `skill_growth` float NOT NULL,
  `matched_rules` json DEFAULT NULL,
  `description` text,
  `first_seen_at` datetime NOT NULL,
  `last_run_at` datetime NOT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
CREATE TABLE IF NOT EXISTS `trend_signal` (
  `id` varchar(64) NOT NULL,
  `title` varchar(200) NOT NULL,
  `level` varchar(16) NOT NULL,
  `detail` text,
  `at` datetime NOT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
