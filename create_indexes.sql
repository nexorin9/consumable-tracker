-- SQLite 数据库索引优化脚本
-- 运行方式: sqlite3 consumables.db < create_indexes.sql

-- 为 consumable_master 表创建索引
CREATE INDEX IF NOT EXISTS idx_master_hospital_code ON consumable_master(hospital_code);
CREATE INDEX IF NOT EXISTS idx_master_warehouse_code ON consumable_master(warehouse_code);
CREATE INDEX IF NOT EXISTS idx_master_billing_code ON consumable_master(billing_code);
CREATE INDEX IF NOT EXISTS idx_master_department_code ON consumable_master(department_code);
CREATE INDEX IF NOT EXISTS idx_master_category ON consumable_master(category);
CREATE INDEX IF NOT EXISTS idx_master_name ON consumable_master(name);

-- 为 consumption_records 表创建索引
CREATE INDEX IF NOT EXISTS idx_records_consumable ON consumption_records(consumable_id);
CREATE INDEX IF NOT EXISTS idx_records_period ON consumption_records(period_date);
CREATE INDEX IF NOT EXISTS idx_records_system ON consumption_records(system_type);
CREATE INDEX IF NOT EXISTS idx_records_consumable_period ON consumption_records(consumable_id, period_date);
CREATE INDEX IF NOT EXISTS idx_records_consumable_system ON consumption_records(consumable_id, system_type);
CREATE INDEX IF NOT EXISTS idx_records_location ON consumption_records(location);
CREATE INDEX IF NOT EXISTS idx_records_operator ON consumption_records(operator);

-- 为 system_mapping 表创建索引
CREATE INDEX IF NOT EXISTS idx_mapping_consumable ON system_mapping(consumable_id);
CREATE INDEX IF NOT EXISTS idx_mapping_warehouse ON system_mapping(warehouse_code);
CREATE INDEX IF NOT EXISTS idx_mapping_department ON system_mapping(department_code);
CREATE INDEX IF NOT EXISTS idx_mapping_billing ON system_mapping(billing_code);

-- 为 discrepancy_rules 表创建索引
CREATE INDEX IF NOT EXISTS idx_rules_consumable ON discrepancy_rules(consumable_id);
CREATE INDEX IF NOT EXISTS idx_rules_category ON discrepancy_rules(category);
CREATE INDEX IF NOT EXISTS idx_rules_active ON discrepancy_rules(is_active);

-- 分析表以更新统计信息（帮助查询优化器选择最佳执行计划）
ANALYZE;

-- 打印创建结果
SELECT '索引创建完成，当前索引列表:' as info;
SELECT name FROM sqlite_master WHERE type='index' ORDER BY name;