"""
HIS适配器测试
测试HIS计费系统数据适配器的解析、映射、验证功能
"""

import pytest
import os
import tempfile
from datetime import datetime
from src.adapters.his_adapter import (
    HisRecord,
    HisAdapter,
    load_his_adapter,
)


class TestHisRecord:
    """测试HIS计费记录数据结构"""

    def test_create_his_record(self):
        """测试创建HIS记录"""
        record = HisRecord(
            billing_code="BILL001",
            hospital_code="HC001",
            product_name="一次性注射器",
            spec="5ml",
            unit="支",
            quantity=100,
            unit_price=0.5,
            total_amount=50,
            record_date=datetime(2026, 1, 15),
            patient_id="P001",
            visit_id="V001",
            department="内一科",
            operator="张三",
        )

        assert record.billing_code == "BILL001"
        assert record.product_name == "一次性注射器"
        assert record.quantity == 100
        assert record.total_amount == 50

    def test_his_record_to_dict(self):
        """测试转换为字典"""
        record = HisRecord(
            billing_code="BILL001",
            product_name="测试",
            quantity=50,
            total_amount=25,
        )
        data = record.to_dict()

        assert data["billing_code"] == "BILL001"
        assert data["product_name"] == "测试"
        assert data["quantity"] == 50


class TestHisAdapter:
    """测试HIS计费系统数据适配器"""

    @pytest.fixture
    def temp_csv(self):
        """创建临时CSV文件"""
        content = """计费编码,收费项目名称,规格,单位,数量,单价,总金额,计费时间,患者ID,就诊ID,执行科室,操作人
BILL001,一次性注射器,5ml,支,100,0.5,50,2026-01-15,P001,V001,内一科,张三
BILL002,酒精棉球,大号,瓶,50,2.0,100,2026-01-15,P002,V001,内一科,张三
BILL003,纱布,10*10,包,200,1.5,300,2026-01-16,P003,V002,内二科,李四
BILL001,一次性注射器,5ml,支,120,0.5,60,2026-01-16,P001,V001,内一科,张三
BILL002,酒精棉球,大号,瓶,45,2.0,90,2026-01-17,P004,V003,内二科,李四
"""
        fd, path = tempfile.mkstemp(suffix=".csv")
        os.close(fd)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(content)
        yield path
        if os.path.exists(path):
            os.unlink(path)

    def test_parse_his_csv(self, temp_csv):
        """测试解析CSV文件"""
        adapter = HisAdapter()
        records = adapter.parse_his_csv(temp_csv)

        assert len(records) == 5
        assert records[0].billing_code == "BILL001"
        assert records[0].product_name == "一次性注射器"
        assert records[0].quantity == 100
        assert records[0].unit_price == 0.5
        assert records[0].total_amount == 50
        assert records[0].record_date == datetime(2026, 1, 15)

    def test_parse_his_csv_with_mapping(self, temp_csv):
        """测试带编码映射的解析"""
        adapter = HisAdapter(code_mapping={"BILL001": "HC001"})
        records = adapter.parse_his_csv(temp_csv)

        bill001_record = next(r for r in records if r.billing_code == "BILL001")
        assert bill001_record.hospital_code == "HC001"

    def test_add_code_mapping(self):
        """测试添加编码映射"""
        adapter = HisAdapter()
        adapter.add_code_mapping("BILL001", "HC001")
        adapter.add_code_mapping("BILL002", "HC002")

        assert adapter.code_mapping["BILL001"] == "HC001"
        assert adapter.code_mapping["BILL002"] == "HC002"

    def test_validate_and_normalize(self, temp_csv):
        """测试数据验证"""
        adapter = HisAdapter()
        records = adapter.parse_his_csv(temp_csv)

        valid, invalid, errors = adapter.validate_and_normalize(records)

        assert len(valid) == 5
        assert len(invalid) == 0

    def test_validate_negative_quantity(self):
        """测试负数量验证"""
        adapter = HisAdapter()
        records = [
            HisRecord(billing_code="BILL001", quantity=-10),
            HisRecord(billing_code="BILL002", quantity=50),
        ]

        valid, invalid, errors = adapter.validate_and_normalize(records)

        assert len(valid) == 1
        assert len(invalid) == 1

    def test_validate_amount_mismatch(self):
        """测试金额不一致验证"""
        adapter = HisAdapter()
        records = [
            HisRecord(billing_code="BILL001", quantity=10, unit_price=5, total_amount=100),  # 10*5=50, not 100
            HisRecord(billing_code="BILL002", quantity=10, unit_price=5, total_amount=50),  # correct
        ]

        valid, invalid, errors = adapter.validate_and_normalize(records)

        assert len(valid) == 1
        assert len(invalid) == 1
        assert "金额逻辑不一致" in errors[0]["errors"][0]

    def test_align_by_date(self, temp_csv):
        """测试按自然日对齐"""
        adapter = HisAdapter()
        records = adapter.parse_his_csv(temp_csv)

        aligned = adapter.align_by_date(records)

        for record in aligned:
            assert record.period_date is not None
            assert record.period_date.hour == 0
            assert record.period_date.minute == 0
            assert record.period_date.second == 0

    def test_align_by_month(self, temp_csv):
        """测试按自然月对齐"""
        adapter = HisAdapter()
        records = adapter.parse_his_csv(temp_csv)

        aligned = adapter.align_by_month(records)

        for record in aligned:
            assert record.period_date is not None
            assert record.period_date.day == 1
            assert record.period_date.hour == 0

    def test_parse_quantity(self):
        """测试数量解析"""
        adapter = HisAdapter()

        assert adapter._parse_quantity("100") == 100.0
        assert adapter._parse_quantity("50.5") == 50.5
        assert adapter._parse_quantity("-30") == -30.0
        assert adapter._parse_quantity("") == 0.0

    def test_parse_price(self):
        """测试价格解析"""
        adapter = HisAdapter()

        assert adapter._parse_price("0.5") == 0.5
        assert adapter._parse_price("100.00") == 100.0
        assert adapter._parse_price("") == 0.0

    def test_parse_date_formats(self):
        """测试日期解析"""
        adapter = HisAdapter()

        assert adapter._parse_date("2026-01-15") == datetime(2026, 1, 15)
        assert adapter._parse_date("2026/01/15") == datetime(2026, 1, 15)
        assert adapter._parse_date("20260115") == datetime(2026, 1, 15)
        assert adapter._parse_date("2026-01-15 10:30:00") == datetime(2026, 1, 15, 10, 30, 0)
        assert adapter._parse_date("2026年01月15日") == datetime(2026, 1, 15)
        assert adapter._parse_date("") is None

    def test_field_mapping_chinese(self):
        """测试中文字段映射"""
        adapter = HisAdapter()

        assert adapter._map_field_name("计费编码") == "billing_code"
        assert adapter._map_field_name("收费项目名称") == "product_name"
        assert adapter._map_field_name("计费数量") == "quantity"
        assert adapter._map_field_name("计费时间") == "record_date"
        assert adapter._map_field_name("执行科室") == "department"

    def test_export_to_csv(self, temp_csv):
        """测试导出CSV"""
        adapter = HisAdapter()
        records = adapter.parse_his_csv(temp_csv)

        fd, output_path = tempfile.mkstemp(suffix=".csv")
        os.close(fd)
        try:
            adapter.export_to_csv(records, output_path)

            import pandas as pd
            df = pd.read_csv(output_path)
            assert len(df) == 5
        finally:
            if os.path.exists(output_path):
                os.unlink(output_path)

    def test_load_his_adapter(self, temp_csv):
        """测试便捷加载函数"""
        adapter, valid_records = load_his_adapter(temp_csv, alignment="month")

        assert isinstance(adapter, HisAdapter)
        assert len(valid_records) == 5

    def test_convert_to_execution_time(self, temp_csv):
        """测试时间转换功能"""
        adapter = HisAdapter()
        records = adapter.parse_his_csv(temp_csv)

        converted = adapter.convert_to_execution_time(records)

        for record in converted:
            assert record.period_date == record.record_date
