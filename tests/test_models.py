"""
模型测试
测试耗材主数据模型、数据库管理器的核心功能
"""

import pytest
import os
import tempfile
from datetime import datetime
from src.models import (
    ConsumableMaster,
    SystemMapping,
    ConsumptionRecord,
    DiscrepancyRule,
    DatabaseManager,
    ConsumableCategory,
)


class TestConsumableMaster:
    """测试耗材主数据模型"""

    def test_create_consumable_master(self):
        """测试创建耗材主数据"""
        consumable = ConsumableMaster(
            hospital_code="HC001",
            warehouse_code="WH001",
            billing_code="BILL001",
            department_code="DEPT001",
            name="一次性注射器",
            spec="5ml",
            unit="支",
            category="disposable",
            default_threshold=0.05,
        )

        assert consumable.hospital_code == "HC001"
        assert consumable.name == "一次性注射器"
        assert consumable.spec == "5ml"
        assert consumable.category == "disposable"
        assert consumable.default_threshold == 0.05

    def test_consumable_master_to_dict(self):
        """测试转换为字典"""
        consumable = ConsumableMaster(
            id=1,
            hospital_code="HC001",
            name="测试耗材",
            category="disposable",
        )
        data = consumable.to_dict()

        assert data["id"] == 1
        assert data["hospital_code"] == "HC001"
        assert data["name"] == "测试耗材"
        assert "created_at" in data

    def test_consumable_master_from_dict(self):
        """测试从字典创建"""
        data = {
            "id": 1,
            "hospital_code": "HC001",
            "name": "测试耗材",
            "category": "implant",
            "default_threshold": 0.03,
            "created_at": "2026-01-01T00:00:00",
        }
        consumable = ConsumableMaster.from_dict(data)

        assert consumable.id == 1
        assert consumable.hospital_code == "HC001"
        assert consumable.category == "implant"
        assert consumable.default_threshold == 0.03
        assert consumable.created_at == datetime(2026, 1, 1)

    def test_consumable_category_enum(self):
        """测试耗材分类枚举"""
        assert ConsumableCategory.IMPLANT.value == "implant"
        assert ConsumableCategory.DISPOSABLE.value == "disposable"
        assert ConsumableCategory.REAGENT.value == "reagent"


class TestSystemMapping:
    """测试系统映射模型"""

    def test_create_system_mapping(self):
        """测试创建系统映射"""
        mapping = SystemMapping(
            consumable_id=1,
            warehouse_code="WH001",
            department_code="DEPT001",
            billing_code="BILL001",
        )

        assert mapping.consumable_id == 1
        assert mapping.warehouse_code == "WH001"
        assert mapping.is_active is True
        assert mapping.mapping_type == "auto"

    def test_system_mapping_to_dict(self):
        """测试转换为字典"""
        mapping = SystemMapping(
            id=1,
            consumable_id=1,
            warehouse_code="WH001",
            department_code="DEPT001",
            billing_code="BILL001",
        )
        data = mapping.to_dict()

        assert data["id"] == 1
        assert data["consumable_id"] == 1
        assert data["warehouse_code"] == "WH001"


class TestConsumptionRecord:
    """测试消耗记录模型"""

    def test_create_consumption_record(self):
        """测试创建消耗记录"""
        record = ConsumptionRecord(
            consumable_id=1,
            system_type="warehouse",
            record_code="WH001",
            quantity=100,
            record_date=datetime(2026, 1, 15),
            location="中心库房",
        )

        assert record.consumable_id == 1
        assert record.system_type == "warehouse"
        assert record.quantity == 100
        assert record.location == "中心库房"

    def test_consumption_record_to_dict(self):
        """测试转换为字典"""
        record = ConsumptionRecord(
            id=1,
            consumable_id=1,
            system_type="department",
            quantity=50,
            record_date=datetime(2026, 1, 15),
        )
        data = record.to_dict()

        assert data["id"] == 1
        assert data["consumable_id"] == 1
        assert data["system_type"] == "department"
        assert data["quantity"] == 50


class TestDiscrepancyRule:
    """测试检测规则模型"""

    def test_create_discrepancy_rule(self):
        """测试创建检测规则"""
        rule = DiscrepancyRule(
            consumable_id=1,
            category="implant",
            absolute_threshold=5,
            relative_threshold=0.03,
            ratio_warning=0.08,
            ratio_severe=0.15,
        )

        assert rule.consumable_id == 1
        assert rule.category == "implant"
        assert rule.absolute_threshold == 5
        assert rule.relative_threshold == 0.03
        assert rule.is_active is True

    def test_discrepancy_rule_defaults(self):
        """测试检测规则默认值"""
        rule = DiscrepancyRule()

        assert rule.absolute_threshold == 0
        assert rule.relative_threshold == 0.05
        assert rule.ratio_warning == 0.10
        assert rule.ratio_severe == 0.20
        assert rule.is_active is True


class TestDatabaseManager:
    """测试数据库管理器"""

    @pytest.fixture
    def temp_db(self):
        """创建临时数据库"""
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        yield path
        if os.path.exists(path):
            os.unlink(path)

    def test_init_database(self, temp_db):
        """测试数据库初始化"""
        db = DatabaseManager(temp_db)
        db.connect()
        db.init_database()

        cursor = db.conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = [row[0] for row in cursor.fetchall()]

        assert "consumable_master" in tables
        assert "system_mapping" in tables
        assert "consumption_records" in tables
        assert "discrepancy_rules" in tables
        db.close()

    def test_save_and_get_consumable(self, temp_db):
        """测试保存和获取耗材"""
        db = DatabaseManager(temp_db)
        db.connect()
        db.init_database()

        consumable = ConsumableMaster(
            hospital_code="HC001",
            warehouse_code="WH001",
            billing_code="BILL001",
            department_code="DEPT001",
            name="一次性注射器",
            spec="5ml",
            unit="支",
            category="disposable",
        )
        consumable_id = db.save_consumable(consumable)
        assert consumable_id is not None

        retrieved = db.get_consumable_by_hospital_code("HC001")
        assert retrieved is not None
        assert retrieved.hospital_code == "HC001"
        assert retrieved.name == "一次性注射器"
        db.close()

    def test_get_all_consumables(self, temp_db):
        """测试获取所有耗材"""
        db = DatabaseManager(temp_db)
        db.connect()
        db.init_database()

        # 添加多条耗材
        for i in range(3):
            consumable = ConsumableMaster(
                hospital_code=f"HC00{i+1}",
                name=f"测试耗材{i+1}",
            )
            db.save_consumable(consumable)

        all_consumables = db.get_all_consumables()
        assert len(all_consumables) == 3
        db.close()

    def test_save_consumption_record(self, temp_db):
        """测试保存消耗记录"""
        db = DatabaseManager(temp_db)
        db.connect()
        db.init_database()

        # 先添加耗材
        consumable = ConsumableMaster(
            hospital_code="HC001",
            name="测试耗材",
        )
        consumable_id = db.save_consumable(consumable)

        # 保存消耗记录
        record = ConsumptionRecord(
            consumable_id=consumable_id,
            system_type="warehouse",
            quantity=100,
            record_date=datetime(2026, 1, 15),
        )
        record_id = db.save_consumption_record(record)
        assert record_id is not None
        db.close()

    def test_get_consumption_by_period(self, temp_db):
        """测试按时间段获取消耗记录"""
        db = DatabaseManager(temp_db)
        db.connect()
        db.init_database()

        # 添加耗材
        consumable = ConsumableMaster(
            hospital_code="HC001",
            name="测试耗材",
        )
        consumable_id = db.save_consumable(consumable)

        # 添加多条消耗记录
        for i in range(5):
            record = ConsumptionRecord(
                consumable_id=consumable_id,
                system_type="warehouse",
                quantity=100 + i * 10,
                record_date=datetime(2026, 1, 10 + i),
                period_date=datetime(2026, 1, 10 + i),
            )
            db.save_consumption_record(record)

        # 查询特定时段
        records = db.get_consumption_by_period(
            consumable_id,
            datetime(2026, 1, 12),
            datetime(2026, 1, 15),
        )
        assert len(records) == 3  # 12, 13, 14 (没有15)
        db.close()
