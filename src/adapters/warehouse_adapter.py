"""
库房系统数据适配器
读取库房系统导出的 CSV/Excel 数据，解析字段并映射到统一消耗记录格式
"""

import os
import sys
from datetime import datetime
from typing import Optional, List, Dict, Any
from dataclasses import dataclass, asdict
from pathlib import Path

import pandas as pd


@dataclass
class WarehouseRecord:
    """库房系统记录数据结构"""
    warehouse_code: str = ""       # 库房系统编码
    hospital_code: str = ""       # 院内统一编码（映射后）
    consumable_id: Optional[int] = None  # 耗材主数据ID
    product_name: str = ""         # 产品名称
    spec: str = ""                 # 规格
    unit: str = ""                 # 单位
    quantity: float = 0           # 消耗数量
    record_date: Optional[datetime] = None  # 原始记录时间
    period_date: Optional[datetime] = None  # 对齐后的时段日期
    location: str = ""            # 库房位置
    operator: str = ""            # 操作人
    batch_no: str = ""            # 批次号
    raw_data: Dict[str, Any] = None  # 原始数据

    def to_dict(self) -> dict:
        return {
            "warehouse_code": self.warehouse_code,
            "hospital_code": self.hospital_code,
            "consumable_id": self.consumable_id,
            "product_name": self.product_name,
            "spec": self.spec,
            "unit": self.unit,
            "quantity": self.quantity,
            "record_date": self.record_date.isoformat() if self.record_date else None,
            "period_date": self.period_date.isoformat() if self.period_date else None,
            "location": self.location,
            "operator": self.operator,
            "batch_no": self.batch_no,
            "raw_data": self.raw_data,
        }


class WarehouseAdapter:
    """库房系统数据适配器"""

    # 常见的库房系统字段映射
    FIELD_MAPPING = {
        # 库房编码相关
        "物资编码": "warehouse_code",
        "物料编码": "warehouse_code",
        "商品编码": "warehouse_code",
        "产品编码": "warehouse_code",
        "耗材编码": "warehouse_code",
        "编码": "warehouse_code",
        "code": "warehouse_code",

        # 名称相关
        "物资名称": "product_name",
        "物料名称": "product_name",
        "商品名称": "product_name",
        "产品名称": "product_name",
        "名称": "product_name",
        "name": "product_name",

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
        "消耗数量": "quantity",
        "出库数量": "quantity",
        "出库量": "quantity",
        "qty": "quantity",
        "quantity": "quantity",
        "amount": "quantity",

        # 日期相关
        "日期": "record_date",
        "出库日期": "record_date",
        "操作日期": "record_date",
        "时间": "record_date",
        "record_date": "record_date",
        "date": "record_date",

        # 库房位置
        "库房": "location",
        "仓库": "location",
        "库房位置": "location",
        "仓库位置": "location",
        "location": "location",

        # 操作人
        "操作人": "operator",
        "经手人": "operator",
        " operator": "operator",
        "operator": "operator",

        # 批次号
        "批次": "batch_no",
        "批次号": "batch_no",
        "batch_no": "batch_no",
        "batch": "batch_no",
    }

    def __init__(self, code_mapping: Dict[str, str] = None):
        """
        初始化适配器

        Args:
            code_mapping: 库房编码 -> 院内统一编码 的映射字典
        """
        self.code_mapping = code_mapping or {}

    def add_code_mapping(self, warehouse_code: str, hospital_code: str):
        """添加单个编码映射"""
        self.code_mapping[warehouse_code] = hospital_code

    def load_code_mapping_from_csv(self, csv_path: str):
        """从CSV文件加载编码映射"""
        df = pd.read_csv(csv_path, dtype=str)
        df = df.fillna("")

        # 查找库房编码和院内编码列
        warehouse_col = None
        hospital_col = None

        for col in df.columns:
            col_lower = col.lower()
            if "warehouse" in col_lower or "库房" in col or "物料" in col:
                warehouse_col = col
            if "hospital" in col_lower or "院内" in col or "统一" in col:
                hospital_col = col

        # 如果没找到标准列名，尝试使用第一和第二列
        if not warehouse_col or not hospital_col:
            if len(df.columns) >= 2:
                warehouse_col = df.columns[0]
                hospital_col = df.columns[1]

        for _, row in df.iterrows():
            wh_code = str(row.get(warehouse_col, "")).strip()
            hosp_code = str(row.get(hospital_col, "")).strip()
            if wh_code and hosp_code:
                self.code_mapping[wh_code] = hosp_code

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

    def _map_code_to_hospital(self, warehouse_code: str) -> str:
        """将库房编码映射到院内统一编码"""
        return self.code_mapping.get(warehouse_code, warehouse_code)

    def parse_warehouse_csv(self, file_path: str, encoding: str = "utf-8") -> List[WarehouseRecord]:
        """
        解析库房系统CSV文件

        Args:
            file_path: CSV文件路径
            encoding: 文件编码，默认utf-8

        Returns:
            解析后的库房记录列表
        """
        df = pd.read_csv(file_path, dtype=str, encoding=encoding)
        return self._parse_dataframe(df)

    def parse_warehouse_excel(self, file_path: str, sheet_name: int = 0) -> List[WarehouseRecord]:
        """
        解析库房系统Excel文件

        Args:
            file_path: Excel文件路径
            sheet_name: 工作表名称或索引，默认0

        Returns:
            解析后的库房记录列表
        """
        df = pd.read_excel(file_path, sheet_name=sheet_name, dtype=str)
        df = df.fillna("")
        return self._parse_dataframe(df)

    def _parse_dataframe(self, df: pd.DataFrame) -> List[WarehouseRecord]:
        """解析DataFrame为库房记录列表"""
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
                record = WarehouseRecord()

                for col, mapped_name in column_mapping.items():
                    value = row[col]
                    if mapped_name == "warehouse_code":
                        record.warehouse_code = str(value).strip()
                        record.hospital_code = self._map_code_to_hospital(record.warehouse_code)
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
                    elif mapped_name == "operator":
                        record.operator = str(value).strip()
                    elif mapped_name == "batch_no":
                        record.batch_no = str(value).strip()

                # 如果没有库房编码但有产品名，使用产品名作为标识
                if not record.warehouse_code and record.product_name:
                    record.warehouse_code = record.product_name

                record.raw_data = raw_data
                records.append(record)

            except Exception as e:
                # 记录解析错误但继续处理
                print(f"警告：第 {idx+2} 行解析失败: {e}")
                continue

        return records

    def validate_and_normalize(self, records: List[WarehouseRecord]) -> tuple:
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

            # 检查库房编码
            if not record.warehouse_code:
                record_errors.append("缺少库房编码")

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
                    "warehouse_code": record.warehouse_code,
                    "errors": record_errors
                })
            else:
                valid_records.append(record)

        return valid_records, invalid_records, errors

    def export_to_csv(self, records: List[WarehouseRecord], output_path: str):
        """
        导出记录到CSV文件

        Args:
            records: 记录列表
            output_path: 输出文件路径
        """
        data = [record.to_dict() for record in records]
        df = pd.DataFrame(data)
        df.to_csv(output_path, index=False, encoding="utf-8-sig")


def load_warehouse_adapter(
    data_file: str,
    mapping_file: str = None,
    code_mapping: dict = None
) -> tuple:
    """
    便捷函数：加载并解析库房数据

    Args:
        data_file: 库房数据文件路径（CSV或Excel）
        mapping_file: 编码映射文件路径（CSV）
        code_mapping: 编码映射字典

    Returns:
        (WarehouseAdapter, List[WarehouseRecord])
    """
    adapter = WarehouseAdapter(code_mapping=code_mapping)

    # 加载映射文件
    if mapping_file and os.path.exists(mapping_file):
        adapter.load_code_mapping_from_csv(mapping_file)

    # 解析数据文件
    file_ext = Path(data_file).suffix.lower()
    if file_ext == ".csv":
        records = adapter.parse_warehouse_csv(data_file)
    elif file_ext in [".xlsx", ".xls"]:
        records = adapter.parse_warehouse_excel(data_file)
    else:
        raise ValueError(f"不支持的文件格式: {file_ext}")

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
    test_data = """物资编码,物资名称,规格,单位,数量,出库日期,库房,操作人
WH001,一次性注射器,5ml,支,100,2026-01-15,中心库房,张三
WH002,酒精棉球,大号,瓶,50,2026-01-15,中心库房,李四
WH003,纱布,10*10,包,200,2026-01-16,中心库房,王五
WH001,一次性注射器,5ml,支,120,2026-01-16,中心库房,张三
WH002,酒精棉球,大号,瓶,45,2026-01-17,中心库房,李四
"""

    with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
        f.write(test_data)
        temp_file = f.name

    try:
        # 测试解析
        adapter = WarehouseAdapter()
        records = adapter.parse_warehouse_csv(temp_file)

        print(f"解析到 {len(records)} 条记录：")
        for r in records:
            print(f"  {r.warehouse_code} - {r.product_name}: {r.quantity} {r.unit} @ {r.record_date}")

        # 测试验证
        valid, invalid, errors = adapter.validate_and_normalize(records)
        print(f"\n验证结果：有效 {len(valid)} 条，无效 {len(invalid)} 条")

    finally:
        os.unlink(temp_file)