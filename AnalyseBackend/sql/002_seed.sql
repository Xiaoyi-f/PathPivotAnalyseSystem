-- 景枢知途 PathPivot 分析中台初始化数据
-- 分析员账号 admin 密码 123456 以 MD5 存储
-- 五条内置规则阈值与前端规则页一致

USE `pathpivot_analysis`;

SET NAMES utf8mb4;

INSERT INTO `analysis_user` (`username`, `password_md5`, `nickname`, `role`, `deleted`, `created_at`)
VALUES ('admin', 'e10adc3949ba59abbe56e057f20f883e', '分析员·林舟', 'admin', 0, NOW())
ON DUPLICATE KEY UPDATE `password_md5` = VALUES(`password_md5`), `nickname` = VALUES(`nickname`);

INSERT INTO `rule` (`id`, `name`, `enabled`, `priority`, `description`, `conditions`, `action`, `hit_count`, `updated_at`)
VALUES
    ('rule_discard_soft', '软技能噪声过滤', 1, 5, '内聚度过低的社区直接丢弃 避免通用词聚团',
     '[{"field": "cohesion", "operator": "lte", "value": 0.35}]', 'discard', 0, NOW()),
    ('rule_modularity', '模块度阈值', 1, 10, '模块度达到门槛的社区晋升为新兴岗位候选',
     '[{"field": "modularity", "operator": "gte", "value": 0.32}]', 'promote', 0, NOW()),
    ('rule_skill_core', '核心技能完备', 1, 15, '核心技能数量与内聚度同时达标才允许晋升',
     '[{"field": "core_skill_count", "operator": "gte", "value": 3}, {"field": "cohesion", "operator": "gte", "value": 0.6}]', 'promote', 0, NOW()),
    ('rule_growth', '技能增长阈值', 1, 20, '核心技能近 30 日提及增长超过 20% 转入人工复核',
     '[{"field": "skill_growth", "operator": "gte", "value": 0.2}]', 'review', 0, NOW()),
    ('rule_niche', '小众岗位保护', 1, 30, '样本量不足 30 条的社区强制人工判断',
     '[{"field": "sample_size", "operator": "lte", "value": 30}]', 'review', 0, NOW())
ON DUPLICATE KEY UPDATE `name` = VALUES(`name`), `priority` = VALUES(`priority`),
    `description` = VALUES(`description`), `conditions` = VALUES(`conditions`), `action` = VALUES(`action`);
