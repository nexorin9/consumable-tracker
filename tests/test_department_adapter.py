"""
护理站适配器测试
测试护理站申领系统数据适配器的解析、映射、验证功能
"""

import pytest
import os
import tempfile
from datetime import datetime
from src.adapters.department_adapter import (
    DepartmentRecord,
    DepartmentAdapter,
    load_department_adapter,
)


class TestDepartmentRecord:
    """测试护理站申领记录数据结构"""

    def test_create_department_record(self):
        """测试创建申领记录"""
        record = DepartmentRecord(
            department_code="REQ001",
            hospital_code="HC001",
            product_name="一次性注射器",
            spec="5ml",
            unit="支",
            quantity=50,
            record_date=datetime(2026, 1, 15),
            location="内一科",
            applicant="张三",
            approver="李四",
        )

        assert record.department_code == "REQ001"
        assert record.product_name == "一次性注射器"
        assert record.quantity == 50
        assert record.location == "内一科"

    def test_department_record_to_dict(self):
        """测试转换为字典"""
        record = DepartmentRecord(
            department_code="REQ001",
            product_name="测试",
            quantity=30,
        )
        data = record.to_dict()

        assert data["department_code"] == "REQ001"
        assert data["product_name"] == "测试"
        assert data["quantity"] == 30


class TestDepartmentAdapter:
    """测试护理站申领系统数据适配器"""

    @pytest.fixture
    def temp_csv(self):
        """创建临时CSV文件"""
        content = """申领单号,物资名称,规格,单位,申领数量,申领日期,护理站,申请人,审批人
REQ001,一次性注射器,5ml,支,50,2026-01-15,内一科,张三,李四
REQ002,酒精棉球,大号,瓶,30,2026-01-15,内一科,张三,李四
REQ003,纱布,10*10,包,100,2026-01-16,内二科,王五,赵六
REQ004,一次性注射器,5ml,支,60,2026-01-16,内一科,张三,李四
REQ005,酒精棉球,大号,瓶,25,2026-01-17,内二科,王五,赵六
"""
        fd, path = tempfile.mkstemp(suffix=".csv")
        os.close(fd)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(content)
        yield path
        if os.path.exists(path):
            os.unlink(path)

    def test_parse_department_csv(self, temp_csv):
        """测试解析CSV文件"""
        adapter = DepartmentAdapter()
        records = adapter.parse_department_csv(temp_csv)

        assert len(records) == 5
        assert records[0].department_code == "REQ001"
        assert records[0].product_name == "一次性注射器"
        assert records[0].quantity == 50
        assert records[0].record_date == datetime(2026, 1, 15)
        assert records[0].location == "内一科"

    def test_parse_department_csv_with_mapping(self, temp_csv):
        """测试带编码映射的解析"""
        adapter = DepartmentAdapter(code_mapping={"REQ001": "HC001"})
        records = adapter.parse_department_csv(temp_csv)

        req001_record = next(r for r in records if r.department_code == "REQ001")
        assert req001_record.hospital_code == "HC001"

    def test_add_code_mapping(self):
        """测试添加编码映射"""
        adapter = DepartmentAdapter()
        adapter.add_code_mapping("REQ001", "HC001")
        adapter.add_code_mapping("REQ002", "HC002")

        assert adapter.code_mapping["REQ001"] == "HC001"
        assert adapter.code_mapping["REQ002"] == "HC002"

    def test_validate_and_normalize(self, temp_csv):
        """测试数据验证"""
        adapter = DepartmentAdapter()
        records = adapter.parse_department_csv(temp_csv)

        valid, invalid, errors = adapter.validate_and_normalize(records)

        assert len(valid) == 5
        assert len(invalid) == 0

    def test_validate_negative_quantity(self):
        """测试负数量验证"""
        adapter = DepartmentAdapter()
        records = [
            DepartmentRecord(department_code="REQ001", quantity=-10),
            DepartmentRecord(department_code="REQ002", quantity=50),
        ]

        valid, invalid, errors = adapter.validate_and_normalize(records)

        assert len(valid) == 1
        assert len(invalid) == 1

    def test_align_by_date(self, temp_csv):
        """测试按自然日对齐"""
        adapter = DepartmentAdapter()
        records = adapter.parse_department_csv(temp_csv)

        aligned = adapter.align_by_date(records)

        for record in aligned:
            assert record.period_date is not None
            assert record.period_date.hour == 0
            assert record.period_date.minute == 0
            assert record.period_date.second == 0

    def test_align_by_month(self, temp_csv):
        """测试按自然月对齐"""
        adapter = DepartmentAdapter()
        records = adapter.parse_department_csv(temp_csv)

        aligned = adapter.align_by_month(records)

        for record in aligned:
            assert record.period_date is not None
            assert record.period_date.day == 1
            assert record.period_date.hour == 0

    def test_parse_quantity(self):
        """测试数量解析"""
        adapter = DepartmentAdapter()

        assert adapter._parse_quantity("100") == 100.0
        assert adapter._parse_quantity("50.5") == 50.5
        assert adapter._parse_quantity("-30") == -30.0
        assert adapter._parse_quantity("") == 0.0

    def test_parse_date_formats(self):
        """测试日期解析"""
        adapter = DepartmentAdapter()

        assert adapter._parse_date("2026-01-15") == datetime(2026, 1, 15)
        assert adapter._parse_date("2026/01/15") == datetime(2026, 1, 15)
        assert adapter._parse_date("20260115") == datetime(2026, 1, 15)
        assert adapter._parse_date("2026-01-15 10:30:00") == datetime(2026, 1, 15, 10, 30, 0)
        assert adapter._parse_date("2026年01月15日") == datetime(2026, 1, 15)
        assert adapter._parse_date("") is None

    def test_field_mapping_chinese(self):
        """测试中文字段映射"""
        adapter = DepartmentAdapter()

        assert adapter._map_field_name("申领单号") == "department_code"
        assert adapter._map_field_name("物资名称") == "product_name"
        assert adapter._map_field_name("申领数量") == "quantity"
        assert adapter._map_field_name("申领日期") == "record_date"
        assert adapter._map_field_name("护理站") == "location"

    def test_export_to_csv(self, temp_csv):
        """测试导出CSV"""
        adapter = DepartmentAdapter()
        records = adapter.parse_department_csv(temp_csv)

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

    def test_load_department_adapter(self, temp_csv):
        """测试便捷加载函数"""
        adapter, valid_records = load_department_adapter(temp_csv, alignment="month")

        assert isinstance(adapter, DepartmentAdapter)
        assert len(valid_records) == 5
