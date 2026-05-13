"""
库房适配器测试
测试库房系统数据适配器的解析、映射、验证功能
"""

import pytest
import os
import tempfile
from datetime import datetime
from src.adapters.warehouse_adapter import (
    WarehouseRecord,
    WarehouseAdapter,
    load_warehouse_adapter,
)


class TestWarehouseRecord:
    """测试库房记录数据结构"""

    def test_create_warehouse_record(self):
        """测试创建库房记录"""
        record = WarehouseRecord(
            warehouse_code="WH001",
            hospital_code="HC001",
            product_name="一次性注射器",
            spec="5ml",
            unit="支",
            quantity=100,
            record_date=datetime(2026, 1, 15),
        )

        assert record.warehouse_code == "WH001"
        assert record.hospital_code == "HC001"
        assert record.product_name == "一次性注射器"
        assert record.quantity == 100

    def test_warehouse_record_to_dict(self):
        """测试转换为字典"""
        record = WarehouseRecord(
            warehouse_code="WH001",
            product_name="测试",
            quantity=50,
        )
        data = record.to_dict()

        assert data["warehouse_code"] == "WH001"
        assert data["product_name"] == "测试"
        assert data["quantity"] == 50


class TestWarehouseAdapter:
    """测试库房系统数据适配器"""

    @pytest.fixture
    def temp_csv(self):
        """创建临时CSV文件"""
        content = """物资编码,物资名称,规格,单位,数量,出库日期,库房,操作人
WH001,一次性注射器,5ml,支,100,2026-01-15,中心库房,张三
WH002,酒精棉球,大号,瓶,50,2026-01-15,中心库房,李四
WH003,纱布,10*10,包,200,2026-01-16,中心库房,王五
WH001,一次性注射器,5ml,支,120,2026-01-16,中心库房,张三
WH002,酒精棉球,大号,瓶,45,2026-01-17,中心库房,李四
"""
        fd, path = tempfile.mkstemp(suffix=".csv")
        os.close(fd)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(content)
        yield path
        if os.path.exists(path):
            os.unlink(path)

    def test_parse_warehouse_csv(self, temp_csv):
        """测试解析CSV文件"""
        adapter = WarehouseAdapter()
        records = adapter.parse_warehouse_csv(temp_csv)

        assert len(records) == 5
        assert records[0].warehouse_code == "WH001"
        assert records[0].product_name == "一次性注射器"
        assert records[0].quantity == 100
        assert records[0].record_date == datetime(2026, 1, 15)

    def test_parse_warehouse_csv_with_mapping(self, temp_csv):
        """测试带编码映射的解析"""
        adapter = WarehouseAdapter(code_mapping={"WH001": "HC001", "WH002": "HC002"})
        records = adapter.parse_warehouse_csv(temp_csv)

        wh001_record = next(r for r in records if r.warehouse_code == "WH001")
        assert wh001_record.hospital_code == "HC001"

    def test_add_code_mapping(self):
        """测试添加编码映射"""
        adapter = WarehouseAdapter()
        adapter.add_code_mapping("WH001", "HC001")
        adapter.add_code_mapping("WH002", "HC002")

        assert adapter.code_mapping["WH001"] == "HC001"
        assert adapter.code_mapping["WH002"] == "HC002"

    def test_validate_and_normalize(self, temp_csv):
        """测试数据验证"""
        adapter = WarehouseAdapter()
        records = adapter.parse_warehouse_csv(temp_csv)

        valid, invalid, errors = adapter.validate_and_normalize(records)

        assert len(valid) == 5
        assert len(invalid) == 0
        assert len(errors) == 0

    def test_validate_negative_quantity(self):
        """测试负数量验证"""
        adapter = WarehouseAdapter()
        records = [
            WarehouseRecord(warehouse_code="WH001", quantity=-10),
            WarehouseRecord(warehouse_code="WH002", quantity=50),
        ]

        valid, invalid, errors = adapter.validate_and_normalize(records)

        assert len(valid) == 1
        assert len(invalid) == 1
        assert errors[0]["warehouse_code"] == "WH001"

    def test_validate_missing_code(self):
        """测试缺少编码验证"""
        adapter = WarehouseAdapter()
        records = [
            WarehouseRecord(warehouse_code="", product_name="测试", quantity=50),
        ]

        valid, invalid, errors = adapter.validate_and_normalize(records)

        assert len(valid) == 0
        assert len(invalid) == 1

    def test_parse_quantity(self):
        """测试数量解析"""
        adapter = WarehouseAdapter()

        assert adapter._parse_quantity("100") == 100.0
        assert adapter._parse_quantity("100.5") == 100.5
        assert adapter._parse_quantity("-50") == -50.0  # 负数保留负号
        assert adapter._parse_quantity("") == 0.0
        assert adapter._parse_quantity(None) == 0.0
        assert adapter._parse_quantity("abc") == 0.0

    def test_parse_date_formats(self):
        """测试日期解析"""
        adapter = WarehouseAdapter()

        # 多种日期格式
        assert adapter._parse_date("2026-01-15") == datetime(2026, 1, 15)
        assert adapter._parse_date("2026/01/15") == datetime(2026, 1, 15)
        assert adapter._parse_date("20260115") == datetime(2026, 1, 15)
        assert adapter._parse_date("2026-01-15 10:30:00") == datetime(2026, 1, 15, 10, 30, 0)
        assert adapter._parse_date("2026年01月15日") == datetime(2026, 1, 15)
        assert adapter._parse_date("") is None
        assert adapter._parse_date(None) is None

    def test_field_mapping_chinese(self):
        """测试中文字段映射"""
        adapter = WarehouseAdapter()

        assert adapter._map_field_name("物资编码") == "warehouse_code"
        assert adapter._map_field_name("物资名称") == "product_name"
        assert adapter._map_field_name("数量") == "quantity"
        assert adapter._map_field_name("出库日期") == "record_date"
        assert adapter._map_field_name("库房") == "location"

    def test_export_to_csv(self, temp_csv):
        """测试导出CSV"""
        adapter = WarehouseAdapter()
        records = adapter.parse_warehouse_csv(temp_csv)

        fd, output_path = tempfile.mkstemp(suffix=".csv")
        os.close(fd)
        try:
            adapter.export_to_csv(records, output_path)

            # 读取导出文件验证
            import pandas as pd
            df = pd.read_csv(output_path)
            assert len(df) == 5
        finally:
            if os.path.exists(output_path):
                os.unlink(output_path)

    def test_load_warehouse_adapter(self, temp_csv):
        """测试便捷加载函数"""
        adapter, valid_records = load_warehouse_adapter(temp_csv)

        assert isinstance(adapter, WarehouseAdapter)
        assert len(valid_records) == 5
