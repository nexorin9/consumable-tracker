"""
护理站申领系统数据适配器
读取护理站申领系统导出的数据，解析字段并映射到统一消耗记录格式
"""

import os
from datetime import datetime
from typing import Optional, List, Dict, Any, Tuple
from dataclasses import dataclass
from pathlib import Path

import pandas as pd


@dataclass
class DepartmentRecord:
    """护理站申领系统记录数据结构"""
    department_code: str = ""       # 科室申领编码
    hospital_code: str = ""        # 院内统一编码（映射后）
    consumable_id: Optional[int] = None  # 耗材主数据ID
    product_name: str = ""         # 产品名称
    spec: str = ""                 # 规格
    unit: str = ""                 # 单位
    quantity: float = 0           # 申领数量
    record_date: Optional[datetime] = None  # 原始记录时间（申领时间）
    period_date: Optional[datetime] = None  # 对齐后的时段日期
    location: str = ""            # 科室/病区
    applicant: str = ""           # 申请人
    approver: str = ""            # 审批人
    raw_data: Dict[str, Any] = None  # 原始数据

    def to_dict(self) -> dict:
        return {
            "department_code": self.department_code,
            "hospital_code": self.hospital_code,
            "consumable_id": self.consumable_id,
            "product_name": self.product_name,
            "spec": self.spec,
            "unit": self.unit,
            "quantity": self.quantity,
            "record_date": self.record_date.isoformat() if self.record_date else None,
            "period_date": self.period_date.isoformat() if self.period_date else None,
            "location": self.location,
            "applicant": self.applicant,
            "approver": self.approver,
            "raw_data": self.raw_data,
        }


class DepartmentAdapter:
    """护理站申领系统数据适配器"""

    # 常见的护理站申领系统字段映射
    FIELD_MAPPING = {
        # 科室申领编码相关
        "申领单号": "department_code",
        "申请单号": "department_code",
        "单据编号": "department_code",
        "物资编码": "department_code",
        "耗材编码": "department_code",
        "编码": "department_code",
        "code": "department_code",
        "request_code": "department_code",
        "requisition_code": "department_code",

        # 名称相关
        "物资名称": "product_name",
        "耗材名称": "product_name",
        "产品名称": "product_name",
        "商品名称": "product_name",
        "名称": "product_name",
        "name": "product_name",
        "product": "product_name",

        # 规格相关
        "规格": "spec",
        "规格型号": "spec",
        "型号": "spec",
        "spec": "spec",

        # 单位相关
        "单位": "unit",
        "计量单位": "unit",
        "unit": "unit",

        # 数量相关
        "数量": "quantity",
        "申领数量": "quantity",
        "申请数量": "quantity",
        "发放数量": "quantity",
        "qty": "quantity",
        "quantity": "quantity",
        "amount": "quantity",

        # 日期相关
        "申领日期": "record_date",
        "申请日期": "record_date",
        "日期": "record_date",
        "时间": "record_date",
        "record_date": "record_date",
        "date": "record_date",
        "request_date": "record_date",

        # 科室/病区
        "科室": "location",
        "病区": "location",
        "护理站": "location",
        "申领科室": "location",
        "申请科室": "location",
        "department": "location",
        "ward": "location",
        "location": "location",

        # 申请人
        "申请人": "applicant",
        "申领人": "applicant",
        "领用人": "applicant",
        "领料人": "applicant",
        "applicant": "applicant",
        "requester": "applicant",

        # 审批人
        "审批人": "approver",
        "审核人": "approver",
        "批准人": "approver",
        "approver": "approver",
    }

    def __init__(self, code_mapping: Dict[str, str] = None):
        """
        初始化适配器

        Args:
            code_mapping: 科室申领编码 -> 院内统一编码 的映射字典
        """
        self.code_mapping = code_mapping or {}

    def add_code_mapping(self, department_code: str, hospital_code: str):
        """添加单个编码映射"""
        self.code_mapping[department_code] = hospital_code

    def load_code_mapping_from_csv(self, csv_path: str):
        """从CSV文件加载编码映射"""
        df = pd.read_csv(csv_path, dtype=str)
        df = df.fillna("")

        # 查找申领编码和院内编码列
        dept_col = None
        hospital_col = None

        for col in df.columns:
            col_lower = col.lower()
            if "department" in col_lower or "dept" in col_lower or "申领" in col or "科室" in col or "病区" in col:
                if dept_col is None:
                    dept_col = col
            if "hospital" in col_lower or "院内" in col or "统一" in col:
                hospital_col = col

        # 如果没找到标准列名，尝试使用第一和第二列
        if not dept_col or not hospital_col:
            if len(df.columns) >= 2:
                dept_col = df.columns[0]
                hospital_col = df.columns[1]

        for _, row in df.iterrows():
            dept_code = str(row.get(dept_col, "")).strip()
            hosp_code = str(row.get(hospital_col, "")).strip()
            if dept_code and hosp_code:
                self.code_mapping[dept_code] = hosp_code

    def _map_field_name(self, field_name: str) -> Optional[str]:
        """将原始字段名映射到标准字段名"""
        field_name_lower = field_name.lower().strip()
        if field_name_lower in self.FIELD_MAPPING:
            return self.FIELD_MAPPING[field_name_lower]
        if field_name in self.FIELD_MAPPING:
            return self.FIELD_MAPPING[field_name]
        return None

    def _parse_date(self, date_value: Any) -> Optional[datetime]:
        """解析日期值"""
        if date_value is None or str(date_value).strip() == "":
            return None

        date_str = str(date_value).strip()

        # 尝试多种日期格式
        date_formats = [
            "%Y-%m-%d",
            "%Y/%m/%d",
            "%Y%m%d",
            "%Y-%m-%d %H:%M:%S",
            "%Y/%m/%d %H:%M:%S",
            "%Y-%m-%d %H:%M",
            "%Y/%m/%d %H:%M",
            "%Y年%m月%d日",
            "%Y年%m月%d日 %H时%M分%S秒",
            "%Y%m%d %H:%M:%S",
        ]

        for fmt in date_formats:
            try:
                return datetime.strptime(date_str, fmt)
            except ValueError:
                continue

        # 尝试 pandas 自动解析
        try:
            return pd.to_datetime(date_str).to_pydatetime()
        except:
            pass

        return None

    def _parse_quantity(self, value: Any) -> float:
        """解析数量值"""
        if value is None or str(value).strip() == "":
            return 0.0

        value_str = str(value).strip()
        # 移除非数字字符（保留小数点和负号）
        import re
        match = re.search(r'-?\d+\.?\d*', value_str)
        if match:
            return float(match.group())
        return 0.0

    def _map_code_to_hospital(self, department_code: str) -> str:
        """将科室申领编码映射到院内统一编码"""
        return self.code_mapping.get(department_code, department_code)

    def parse_department_csv(self, file_path: str, encoding: str = "utf-8") -> List[DepartmentRecord]:
        """
        解析护理站申领系统CSV文件

        Args:
            file_path: CSV文件路径
            encoding: 文件编码，默认utf-8

        Returns:
            解析后的申领记录列表
        """
        df = pd.read_csv(file_path, dtype=str, encoding=encoding)
        df = df.fillna("")
        return self._parse_dataframe(df)

    def parse_department_excel(self, file_path: str, sheet_name: int = 0) -> List[DepartmentRecord]:
        """
        解析护理站申领系统Excel文件

        Args:
            file_path: Excel文件路径
            sheet_name: 工作表名称或索引，默认0

        Returns:
            解析后的申领记录列表
        """
        df = pd.read_excel(file_path, sheet_name=sheet_name, dtype=str)
        df = df.fillna("")
        return self._parse_dataframe(df)

    def _parse_dataframe(self, df: pd.DataFrame) -> List[DepartmentRecord]:
        """解析DataFrame为申领记录列表"""
        records = []
        df = df.fillna("")

        # 建立列名映射
        column_mapping = {}
        for col in df.columns:
            mapped_name = self._map_field_name(col)
            if mapped_name:
                column_mapping[col] = mapped_name

        for idx, row in df.iterrows():
            try:
                # 提取原始数据
                raw_data = {col: str(row[col]) for col in df.columns if pd.notna(row[col])}

                # 构建记录
                record = DepartmentRecord()

                for col, mapped_name in column_mapping.items():
                    value = row[col]
                    if mapped_name == "department_code":
                        record.department_code = str(value).strip()
                        record.hospital_code = self._map_code_to_hospital(record.department_code)
                    elif mapped_name == "product_name":
                        record.product_name = str(value).strip()
                    elif mapped_name == "spec":
                        record.spec = str(value).strip()
                    elif mapped_name == "unit":
                        record.unit = str(value).strip()
                    elif mapped_name == "quantity":
                        record.quantity = self._parse_quantity(value)
                    elif mapped_name == "record_date":
                        record.record_date = self._parse_date(value)
                        record.period_date = record.record_date  # 默认使用原始日期作为时段
                    elif mapped_name == "location":
                        record.location = str(value).strip()
                    elif mapped_name == "applicant":
                        record.applicant = str(value).strip()
                    elif mapped_name == "approver":
                        record.approver = str(value).strip()

                # 如果没有申领编码但有产品名，使用产品名作为标识
                if not record.department_code and record.product_name:
                    record.department_code = record.product_name

                record.raw_data = raw_data
                records.append(record)

            except Exception as e:
                # 记录解析错误但继续处理
                print(f"警告：第 {idx+2} 行解析失败: {e}")
                continue

        return records

    def align_by_date(self, records: List[DepartmentRecord]) -> List[DepartmentRecord]:
        """
        按自然日对齐时段

        Args:
            records: 申领记录列表

        Returns:
            对齐后的记录列表
        """
        aligned_records = []
        for record in records:
            if record.record_date:
                # 截取日期部分（去除时间）
                record.period_date = datetime(
                    record.record_date.year,
                    record.record_date.month,
                    record.record_date.day
                )
            aligned_records.append(record)
        return aligned_records

    def align_by_month(self, records: List[DepartmentRecord]) -> List[DepartmentRecord]:
        """
        按自然月对齐时段

        Args:
            records: 申领记录列表

        Returns:
            对齐后的记录列表
        """
        aligned_records = []
        for record in records:
            if record.record_date:
                # 截取月份第一天作为时段标识
                record.period_date = datetime(
                    record.record_date.year,
                    record.record_date.month,
                    1
                )
            aligned_records.append(record)
        return aligned_records

    def validate_and_normalize(self, records: List[DepartmentRecord]) -> Tuple[List[DepartmentRecord], List[DepartmentRecord], List[Dict]]:
        """
        数据清洗和验证

        Args:
            records: 待验证的记录列表

        Returns:
            (有效记录列表, 无效记录列表, 错误信息列表)
        """
        valid_records = []
        invalid_records = []
        errors = []

        for i, record in enumerate(records):
            record_errors = []

            # 检查申领编码
            if not record.department_code:
                record_errors.append("缺少申领单号/编码")

            # 检查数量
            if record.quantity < 0:
                record_errors.append(f"数量为负数: {record.quantity}")
                record.quantity = 0  # 修正为0

            # 检查日期
            if record.record_date and record.record_date > datetime.now():
                record_errors.append(f"日期超出当前时间: {record.record_date}")

            if record_errors:
                invalid_records.append(record)
                errors.append({
                    "record_index": i,
                    "department_code": record.department_code,
                    "product_name": record.product_name,
                    "errors": record_errors
                })
            else:
                valid_records.append(record)

        return valid_records, invalid_records, errors

    def export_to_csv(self, records: List[DepartmentRecord], output_path: str):
        """
        导出记录到CSV文件

        Args:
            records: 记录列表
            output_path: 输出文件路径
        """
        data = [record.to_dict() for record in records]
        # 移除 raw_data 避免序列化问题
        for item in data:
            item.pop("raw_data", None)
        df = pd.DataFrame(data)
        df.to_csv(output_path, index=False, encoding="utf-8-sig")


def load_department_adapter(
    data_file: str,
    mapping_file: str = None,
    code_mapping: dict = None,
    alignment: str = "month"
) -> Tuple[DepartmentAdapter, List[DepartmentRecord]]:
    """
    便捷函数：加载并解析护理站申领数据

    Args:
        data_file: 申领数据文件路径（CSV或Excel）
        mapping_file: 编码映射文件路径（CSV）
        code_mapping: 编码映射字典
        alignment: 时段对齐方式，"day" 或 "month"

    Returns:
        (DepartmentAdapter, List[DepartmentRecord])
    """
    adapter = DepartmentAdapter(code_mapping=code_mapping)

    # 加载映射文件
    if mapping_file and os.path.exists(mapping_file):
        adapter.load_code_mapping_from_csv(mapping_file)

    # 解析数据文件
    file_ext = Path(data_file).suffix.lower()
    if file_ext == ".csv":
        records = adapter.parse_department_csv(data_file)
    elif file_ext in [".xlsx", ".xls"]:
        records = adapter.parse_department_excel(data_file)
    else:
        raise ValueError(f"不支持的文件格式: {file_ext}")

    # 时段对齐
    if alignment == "day":
        records = adapter.align_by_date(records)
    elif alignment == "month":
        records = adapter.align_by_month(records)

    # 数据验证
    valid_records, invalid_records, errors = adapter.validate_and_normalize(records)

    if invalid_records:
        print(f"警告：发现 {len(invalid_records)} 条无效记录")
        for err in errors[:5]:
            print(f"  - 记录 {err['record_index']}: {err['errors']}")

    return adapter, valid_records


if __name__ == "__main__":
    # 测试代码
    import tempfile

    # 创建测试数据
    test_data = """申领单号,物资名称,规格,单位,申领数量,申领日期,护理站,申请人,审批人
REQ001,一次性注射器,5ml,支,50,2026-01-15,内一科,张三,李四
REQ002,酒精棉球,大号,瓶,30,2026-01-15,内一科,张三,李四
REQ003,纱布,10*10,包,100,2026-01-16,内二科,王五,赵六
REQ004,一次性注射器,5ml,支,60,2026-01-16,内一科,张三,李四
REQ005,酒精棉球,大号,瓶,25,2026-01-17,内二科,王五,赵六
"""

    with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
        f.write(test_data)
        temp_file = f.name

    try:
        # 测试解析
        adapter = DepartmentAdapter()
        records = adapter.parse_department_csv(temp_file)

        print(f"解析到 {len(records)} 条记录：")
        for r in records:
            print(f"  {r.department_code} - {r.product_name}: {r.quantity} {r.unit} @ {r.record_date} [{r.location}]")

        # 测试按月对齐
        records = adapter.align_by_month(records)
        print("\n按月对齐后时段：")
        for r in records:
            print(f"  {r.department_code}: period_date = {r.period_date}")

        # 测试验证
        valid, invalid, errors = adapter.validate_and_normalize(records)
        print(f"\n验证结果：有效 {len(valid)} 条，无效 {len(invalid)} 条")

    finally:
        os.unlink(temp_file)