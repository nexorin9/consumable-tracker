"""
时段对齐引擎测试
测试时段对齐引擎的对齐、聚合、未对齐报告功能
"""

import pytest
from datetime import datetime, timedelta
from src.alignment_engine import (
    AlignmentEngine,
    AlignmentConfig,
    AlignmentMode,
    AlignedPeriod,
    AlignmentResult,
    create_aligned_consumption_records,
)
from src.adapters.warehouse_adapter import WarehouseRecord
from src.adapters.department_adapter import DepartmentRecord
from src.adapters.his_adapter import HisRecord


class TestAlignmentConfig:
    """测试对齐配置"""

    def test_default_config(self):
        """测试默认配置"""
        config = AlignmentConfig()

        assert config.mode == AlignmentMode.BY_DATE
        assert config.tolerance_hours == 24
        assert config.fill_missing is True
        assert config.aggregate_method == "sum"


class TestAlignedPeriod:
    """测试对齐时段"""

    def test_create_aligned_period(self):
        """测试创建对齐时段"""
        period = AlignedPeriod(
            period_start=datetime(2026, 1, 15),
            period_end=datetime(2026, 1, 15, 23, 59, 59),
            warehouse_quantity=100,
            department_quantity=90,
            his_quantity=95,
        )

        assert period.warehouse_quantity == 100
        assert period.department_quantity == 90
        assert period.his_quantity == 95

    def test_aligned_period_to_dict(self):
        """测试转换为字典"""
        period = AlignedPeriod(
            period_start=datetime(2026, 1, 15),
            period_end=datetime(2026, 1, 15),
            warehouse_quantity=100,
        )
        data = period.to_dict()

        assert data["warehouse_quantity"] == 100
        assert data["period_start"] == "2026-01-15T00:00:00"


class TestAlignmentResult:
    """测试对齐结果"""

    def test_get_unaligned_count(self):
        """测试未对齐计数"""
        result = AlignmentResult(
            aligned_periods=[],
            total_warehouse_records=100,
            total_department_records=90,
            total_his_records=95,
            aligned_warehouse_count=80,
            aligned_department_count=75,
            aligned_his_count=85,
            config=AlignmentConfig(),
        )

        # 未对齐 = 总数 - 已对齐
        assert result.get_unaligned_count() == (100 - 80) + (90 - 75) + (95 - 85)


class TestAlignmentEngine:
    """测试时段对齐引擎"""

    @pytest.fixture
    def sample_records(self):
        """创建示例记录"""
        today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

        warehouse_records = [
            WarehouseRecord(
                warehouse_code="WH001",
                hospital_code="HC001",
                product_name="一次性注射器",
                quantity=100,
                record_date=today,
                period_date=today,
            ),
            WarehouseRecord(
                warehouse_code="WH001",
                hospital_code="HC001",
                product_name="一次性注射器",
                quantity=50,
                record_date=today + timedelta(hours=12),
                period_date=today + timedelta(hours=12),
            ),
            WarehouseRecord(
                warehouse_code="WH001",
                hospital_code="HC001",
                product_name="一次性注射器",
                quantity=80,
                record_date=today + timedelta(days=1),
                period_date=today + timedelta(days=1),
            ),
        ]

        department_records = [
            DepartmentRecord(
                department_code="DEPT001",
                hospital_code="HC001",
                product_name="一次性注射器",
                quantity=90,
                record_date=today,
                period_date=today,
            ),
            DepartmentRecord(
                department_code="DEPT001",
                hospital_code="HC001",
                product_name="一次性注射器",
                quantity=60,
                record_date=today + timedelta(days=1),
                period_date=today + timedelta(days=1),
            ),
        ]

        his_records = [
            HisRecord(
                billing_code="BILL001",
                hospital_code="HC001",
                product_name="一次性注射器",
                quantity=95,
                record_date=today + timedelta(hours=2),
                period_date=today + timedelta(hours=2),
            ),
        ]

        return warehouse_records, department_records, his_records, today

    def test_align_by_date(self, sample_records):
        """测试按自然日对齐"""
        warehouse_records, department_records, his_records, today = sample_records

        config = AlignmentConfig(mode=AlignmentMode.BY_DATE, tolerance_hours=24)
        engine = AlignmentEngine(config)

        result = engine.align_by_date(
            warehouse_records,
            department_records,
            his_records,
            start_date=today - timedelta(days=1),
            end_date=today + timedelta(days=2),
        )

        assert result is not None
        assert len(result.aligned_periods) > 0
        assert result.total_warehouse_records == 3
        assert result.total_department_records == 2
        assert result.total_his_records == 1

    def test_align_by_month(self, sample_records):
        """测试按自然月对齐"""
        warehouse_records, department_records, his_records, today = sample_records

        config = AlignmentConfig(mode=AlignmentMode.BY_MONTH, tolerance_hours=24)
        engine = AlignmentEngine(config)

        result = engine.align_by_month(
            warehouse_records,
            department_records,
            his_records,
            start_date=today - timedelta(days=1),
            end_date=today + timedelta(days=2),
        )

        assert result is not None
        # 按月对齐应该合并所有记录到同一时段
        assert len(result.aligned_periods) >= 1

    def test_aggregate_method_sum(self):
        """测试聚合方法 - 求和"""
        config = AlignmentConfig(aggregate_method="sum")
        engine = AlignmentEngine(config)

        records = [
            WarehouseRecord(quantity=100, record_date=datetime.now()),
            WarehouseRecord(quantity=50, record_date=datetime.now()),
        ]

        total = engine._aggregate_records(records)
        assert total == 150.0

    def test_aggregate_method_avg(self):
        """测试聚合方法 - 平均"""
        config = AlignmentConfig(aggregate_method="avg")
        engine = AlignmentEngine(config)

        records = [
            WarehouseRecord(quantity=100, record_date=datetime.now()),
            WarehouseRecord(quantity=50, record_date=datetime.now()),
        ]

        avg = engine._aggregate_records(records)
        assert avg == 75.0

    def test_aggregate_method_max(self):
        """测试聚合方法 - 最大"""
        config = AlignmentConfig(aggregate_method="max")
        engine = AlignmentEngine(config)

        records = [
            WarehouseRecord(quantity=100, record_date=datetime.now()),
            WarehouseRecord(quantity=50, record_date=datetime.now()),
        ]

        max_qty = engine._aggregate_records(records)
        assert max_qty == 100.0

    def test_aggregate_empty_records(self):
        """测试聚合空列表"""
        config = AlignmentConfig()
        engine = AlignmentEngine(config)

        total = engine._aggregate_records([])
        assert total == 0.0

    def test_get_period_key_by_date(self):
        """测试获取时段键 - 按日"""
        config = AlignmentConfig(mode=AlignmentMode.BY_DATE)
        engine = AlignmentEngine(config)

        dt = datetime(2026, 1, 15, 10, 30, 45)
        period_key = engine._get_period_key(dt)

        assert period_key == datetime(2026, 1, 15, 0, 0, 0)

    def test_get_period_key_by_month(self):
        """测试获取时段键 - 按月"""
        config = AlignmentConfig(mode=AlignmentMode.BY_MONTH)
        engine = AlignmentEngine(config)

        dt = datetime(2026, 1, 15, 10, 30, 45)
        period_key = engine._get_period_key(dt)

        assert period_key == datetime(2026, 1, 1, 0, 0, 0)

    def test_get_period_range_by_date(self):
        """测试获取时段范围 - 按日"""
        config = AlignmentConfig(mode=AlignmentMode.BY_DATE)
        engine = AlignmentEngine(config)

        period_key = datetime(2026, 1, 15)
        start, end = engine._get_period_range(period_key)

        assert start == datetime(2026, 1, 15)
        assert end == datetime(2026, 1, 15, 23, 59, 59, 999000)

    def test_get_period_range_by_month(self):
        """测试获取时段范围 - 按月"""
        config = AlignmentConfig(mode=AlignmentMode.BY_MONTH)
        engine = AlignmentEngine(config)

        period_key = datetime(2026, 1, 1)
        start, end = engine._get_period_range(period_key)

        assert start == datetime(2026, 1, 1)
        assert end == datetime(2026, 1, 31, 23, 59, 59, 999000)

    def test_generate_unaligned_report_no_issues(self):
        """测试未对齐报告 - 无问题"""
        config = AlignmentConfig()
        result = AlignmentResult(
            aligned_periods=[],
            total_warehouse_records=100,
            total_department_records=100,
            total_his_records=100,
            aligned_warehouse_count=100,
            aligned_department_count=100,
            aligned_his_count=100,
            config=config,
        )

        report = AlignmentEngine(config).generate_unaligned_report(result)
        assert "所有记录均已对齐" in report

    def test_generate_unaligned_report_with_issues(self):
        """测试未对齐报告 - 有问题"""
        config = AlignmentConfig()
        result = AlignmentResult(
            aligned_periods=[
                AlignedPeriod(
                    period_start=datetime(2026, 1, 15),
                    period_end=datetime(2026, 1, 15),
                    unaligned_warehouse=["WH001", "WH002"],
                    unaligned_department=["DEPT001"],
                    unaligned_his=[],
                )
            ],
            total_warehouse_records=100,
            total_department_records=90,
            total_his_records=95,
            aligned_warehouse_count=98,
            aligned_department_count=89,
            aligned_his_count=95,
            config=config,
        )

        report = AlignmentEngine(config).generate_unaligned_report(result)
        assert "未对齐" in report
        assert "WH001" in report or "2" in report

    def test_create_aligned_consumption_records(self):
        """测试从对齐结果创建消耗记录"""
        config = AlignmentConfig()
        aligned_periods = [
            AlignedPeriod(
                period_start=datetime(2026, 1, 15),
                period_end=datetime(2026, 1, 15),
                warehouse_quantity=100,
                department_quantity=90,
                his_quantity=95,
            ),
        ]
        result = AlignmentResult(
            aligned_periods=aligned_periods,
            total_warehouse_records=1,
            total_department_records=1,
            total_his_records=1,
            aligned_warehouse_count=1,
            aligned_department_count=1,
            aligned_his_count=1,
            config=config,
        )

        records = create_aligned_consumption_records(result, consumable_id=1)

        assert len(records) == 3  # warehouse, department, his 各一条
        warehouse_record = next(r for r in records if r.system_type == "warehouse")
        assert warehouse_record.quantity == 100
        assert warehouse_record.consumable_id == 1

    def test_empty_records(self):
        """测试空记录列表"""
        config = AlignmentConfig()
        engine = AlignmentEngine(config)

        result = engine.align_by_date([], [], [])

        assert len(result.aligned_periods) == 0
        assert result.total_warehouse_records == 0
