-- ---------------------------------------------------------------------
-- 清洗后结构化 JD 落库表
-- 对应 app/config.py 的 STANDARD_JD_FIELDS，由清洗流水线写入
-- 使用前请确认库名与 app/config.py 的 MYSQL_DB 一致（默认 maindb）
-- ---------------------------------------------------------------------
SET NAMES utf8mb4;
USE `maindb`;

CREATE TABLE IF NOT EXISTS `captured_jd` (
  `id`                BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT 'JD ID',
  `source`            VARCHAR(32)     NOT NULL                COMMENT '数据源标识（guopin/boss/zhilian/...）',
  `source_name`       VARCHAR(64)     DEFAULT NULL            COMMENT '数据源中文名',
  `source_url`        VARCHAR(500)    DEFAULT NULL            COMMENT '原始岗位链接',
  `company_name`      VARCHAR(256)    DEFAULT NULL            COMMENT '公司名称',
  `job_title`         VARCHAR(256)    DEFAULT NULL            COMMENT '岗位名称',
  `salary`            VARCHAR(128)    DEFAULT NULL            COMMENT '薪资',
  `city`              VARCHAR(64)     DEFAULT NULL            COMMENT '城市',
  `experience`        VARCHAR(64)     DEFAULT NULL            COMMENT '经验要求',
  `education`         VARCHAR(64)     DEFAULT NULL            COMMENT '学历要求',
  `job_tags`          JSON            DEFAULT NULL            COMMENT '岗位标签（数组）',
  `job_desc`          MEDIUMTEXT      DEFAULT NULL            COMMENT '职位描述/岗位职责',
  `job_requirements`  MEDIUMTEXT      DEFAULT NULL            COMMENT '任职要求',
  `skills`            JSON            DEFAULT NULL            COMMENT '技能标签（数组）',
  `published_at`      VARCHAR(32)     DEFAULT NULL            COMMENT '发布时间',
  `crawled_at`        VARCHAR(32)     DEFAULT NULL            COMMENT '抓取时间',
  `created_at`        DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '入库时间',

  PRIMARY KEY                (`id`),
  UNIQUE KEY `uk_source_url` (`source`, `source_url`),
  KEY `idx_company`          (`company_name`),
  KEY `idx_job_title`        (`job_title`),
  KEY `idx_city`             (`city`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='清洗后结构化JD数据';
