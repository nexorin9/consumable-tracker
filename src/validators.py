"""
数据导入验证模块
提供耗材主数据、库房数据、申领数据、HIS数据的验证功能
"""

import re
from datetime import datetime
from typing import List, Dict, Any, Tuple, Optional
from dataclasses import dataclass, field


@dataclass
class ValidationError:
    """验证错误信息"""
    field: str = ""
    message: str = ""
    row_index: int = 0
    value: Any = None

    def to_dict(self) -> dict:
        return {
            "field": self.field,
            "message": self.message,
            "row_index": self.row_index,
            "value": str(self.value) if self.value is not None else None,
        }


@dataclass
class ValidationResult:
    """验证结果"""
    is_valid: bool = True
    errors: List[ValidationError] = field(default_factory=list)
    warnings: List[ValidationError] = field(default_factory=list)
    valid_count: int = 0
    invalid_count: int = 0

    def add_error(self, field: str, message: str, row_index: int = 0, value: Any = None):
        self.is_valid = False
        self.errors.append(ValidationError(
            field=field,
            message=message,
            row_index=row_index,
            value=value
        ))
        self.invalid_count += 1

    def add_warning(self, field: str, message: str, row_index: int = 0, value: Any = None):
        self.warnings.append(ValidationError(
            field=field,
            message=message,
            row_index=row_index,
            value=value
        ))

    def merge(self, other: "ValidationResult"):
        """合并另一个验证结果"""
        self.errors.extend(other.errors)
        self.warnings.extend(other.warnings)
        self.valid_count += other.valid_count
        self.invalid_count += other.invalid_count
        if other.errors:
            self.is_valid = False

    def summary(self) -> str:
        """生成验证结果摘要"""
        lines = []
        lines.append(f"验证结果: {'通过' if self.is_valid else '失败'}")
        lines.append(f"有效记录: {self.valid_count}")
        if self.errors:
            lines.append(f"错误记录: {self.invalid_count}")
        if self.warnings:
            lines.append(f"警告记录: {len(self.warnings)}")
        return "\n".join(lines)


class MasterDataValidator:
    """耗材主数据验证器"""

    # 必填字段
    REQUIRED_FIELDS = ["hospital_code", "name"]

    # 编码格式正则（院内码通常为字母+数字组合）
    HOSPITAL_CODE_PATTERN = re.compile(r'^[A-Z]{1,4}[0-9]{2,6}$|^[0-9]{4,10}$')

    # 耗材分类枚举值
    CATEGORY_VALUES = ["implant", "disposable", "reagent", "device", "packaging", "other", ""]

    def validate_master_data(self, records: List[Dict[str, Any]]) -> ValidationResult:
        """
        验证耗材主数据

        Args:
            records: 主数据字典列表

        Returns:
            ValidationResult
        """
        result = ValidationResult()

        for i, record in enumerate(records):
            row_errors = []
            row_warnings = []

            # 检查必填字段
            for field in self.REQUIRED_FIELDS:
                if not record.get(field) or str(record.get(field)).strip() == "":
                    row_errors.append(f"缺少必填字段: {field}")

            # 验证院内编码格式
            hospital_code = record.get("hospital_code", "")
            if hospital_code:
                if not self.HOSPITAL_CODE_PATTERN.match(str(hospital_code).strip()):
                    row_warnings.append(f"院内编码格式不规范: {hospital_code}（建议格式：字母+数字组合）")

            # 验证库房编码（如果存在）
            warehouse_code = record.get("warehouse_code", "")
            if warehouse_code and len(str(warehouse_code)) < 2:
                row_warnings.append(f"库房编码过短: {warehouse_code}")

            # 验证计费编码（如果存在）
            billing_code = record.get("billing_code", "")
            if billing_code and len(str(billing_code)) < 2:
                row_warnings.append(f"计费编码过短: {billing_code}")

            # 验证分类值
            category = record.get("category", "")
            if category and category not in self.CATEGORY_VALUES:
                row_warnings.append(f"耗材分类值不在枚举范围内: {category}（有效值: {', '.join(self.CATEGORY_VALUES[:-1])}）")

            # 验证默认阈值
            threshold = record.get("default_threshold")
            if threshold is not None:
                try:
                    threshold_val = float(threshold)
                    if threshold_val < 0 or threshold_val > 1:
                        row_warnings.append(f"阈值应在0-1之间: {threshold_val}")
                except (ValueError, TypeError):
                    row_errors.append(f"阈值不是有效数字: {threshold}")

            # 记录错误和警告
            if row_errors:
                for err in row_errors:
                    result.add_error("master_data", err, i, record.get("hospital_code"))
            else:
                result.valid_count += 1

            for warn in row_warnings:
                result.add_warning("master_data", warn, i, record.get("hospital_code"))

        return result


class WarehouseValidator:
    """库房系统数据验证器"""

    REQUIRED_FIELDS = ["warehouse_code", "quantity"]

    def validate_warehouse_records(self, records: List[Dict[str, Any]]) -> ValidationResult:
        """
        验证库房系统记录

        Args:
            records: 库房记录字典列表

        Returns:
            ValidationResult
        """
        result = ValidationResult()

        for i, record in enumerate(records):
            row_errors = []
            row_warnings = []

            # 检查必填字段
            if not record.get("warehouse_code") or str(record.get("warehouse_code")).strip() == "":
                row_errors.append("缺少库房编码")

            # 检查数量
            quantity = record.get("quantity")
            if quantity is None or str(quantity).strip() == "":
                row_errors.append("缺少数量")
            else:
                try:
                    qty = float(str(quantity).strip())
                    if qty < 0:
                        row_errors.append(f"数量为负数: {qty}")
                    elif qty == 0:
                        row_warnings.append("数量为0")
                except (ValueError, TypeError):
                    row_errors.append(f"数量格式无效: {quantity}")

            # 检查日期（如果存在）
            record_date = record.get("record_date")
            if record_date:
                if isinstance(record_date, datetime):
                    if record_date > datetime.now():
                        row_errors.append(f"日期超出当前时间: {record_date.strftime('%Y-%m-%d')}")
                elif isinstance(record_date, str):
                    # 尝试解析字符串日期
                    try:
                        parsed_date = datetime.fromisoformat(record_date.replace("/", "-"))
                        if parsed_date > datetime.now():
                            row_errors.append(f"日期超出当前时间: {record_date}")
                    except ValueError:
                        row_errors.append(f"日期格式无效: {record_date}")

            # 检查规格和单位的一致性（警告）
            spec = record.get("spec", "")
            unit = record.get("unit", "")
            if spec and not unit:
                row_warnings.append("有规格但无单位")

            # 记录错误和警告
            if row_errors:
                for err in row_errors:
                    result.add_error("warehouse", err, i, record.get("warehouse_code"))
            else:
                result.valid_count += 1

            for warn in row_warnings:
                result.add_warning("warehouse", warn, i, record.get("warehouse_code"))

        return result


class DepartmentValidator:
    """护理站申领系统数据验证器"""

    REQUIRED_FIELDS = ["department_code", "quantity"]

    def validate_department_records(self, records: List[Dict[str, Any]]) -> ValidationResult:
        """
        验证护理站申领记录

        Args:
            records: 申领记录字典列表

        Returns:
            ValidationResult
        """
        result = ValidationResult()

        for i, record in enumerate(records):
            row_errors = []
            row_warnings = []

            # 检查必填字段
            if not record.get("department_code") or str(record.get("department_code")).strip() == "":
                row_errors.append("缺少申领单号/编码")

            # 检查数量
            quantity = record.get("quantity")
            if quantity is None or str(quantity).strip() == "":
                row_errors.append("缺少申领数量")
            else:
                try:
                    qty = float(str(quantity).strip())
                    if qty < 0:
                        row_errors.append(f"申领数量为负数: {qty}")
                    elif qty == 0:
                        row_warnings.append("申领数量为0")
                except (ValueError, TypeError):
                    row_errors.append(f"申领数量格式无效: {quantity}")

            # 检查日期
            record_date = record.get("record_date")
            if record_date:
                if isinstance(record_date, datetime):
                    if record_date > datetime.now():
                        row_errors.append(f"日期超出当前时间: {record_date.strftime('%Y-%m-%d')}")
                elif isinstance(record_date, str):
                    try:
                        parsed_date = datetime.fromisoformat(record_date.replace("/", "-"))
                        if parsed_date > datetime.now():
                            row_errors.append(f"日期超出当前时间: {record_date}")
                    except ValueError:
                        row_errors.append(f"日期格式无效: {record_date}")

            # 检查科室/病区（如果存在但为空）
            location = record.get("location", "")
            if location == "" or location == "未知":
                row_warnings.append("科室/病区信息缺失")

            # 记录错误和警告
            if row_errors:
                for err in row_errors:
                    result.add_error("department", err, i, record.get("department_code"))
            else:
                result.valid_count += 1

            for warn in row_warnings:
                result.add_warning("department", warn, i, record.get("department_code"))

        return result


class HisValidator:
    """HIS计费系统数据验证器"""

    REQUIRED_FIELDS = ["billing_code", "quantity"]

    def validate_his_records(self, records: List[Dict[str, Any]]) -> ValidationResult:
        """
        验证HIS计费记录

        Args:
            records: HIS记录字典列表

        Returns:
            ValidationResult
        """
        result = ValidationResult()

        for i, record in enumerate(records):
            row_errors = []
            row_warnings = []

            # 检查必填字段
            if not record.get("billing_code") or str(record.get("billing_code")).strip() == "":
                row_errors.append("缺少计费编码")

            # 检查数量
            quantity = record.get("quantity")
            if quantity is None or str(quantity).strip() == "":
                row_errors.append("缺少计费数量")
            else:
                try:
                    qty = float(str(quantity).strip())
                    if qty < 0:
                        row_errors.append(f"计费数量为负数: {qty}")
                    elif qty == 0:
                        row_warnings.append("计费数量为0")
                except (ValueError, TypeError):
                    row_errors.append(f"计费数量格式无效: {quantity}")

            # 检查单价和总金额的一致性
            unit_price = record.get("unit_price")
            total_amount = record.get("total_amount")
            if unit_price is not None and total_amount is not None:
                try:
                    up = float(str(unit_price).strip())
                    ta = float(str(total_amount).strip())
                    if up > 0 and ta > 0:
                        expected_total = round(up * float(quantity) if quantity else 0, 2)
                        if abs(ta - expected_total) > 0.01:
                            row_warnings.append(f"金额逻辑不一致: 单价*数量={expected_total}, 总金额={ta}")
                except (ValueError, TypeError):
                    pass

            # 检查日期
            record_date = record.get("record_date")
            if record_date:
                if isinstance(record_date, datetime):
                    if record_date > datetime.now():
                        row_errors.append(f"日期超出当前时间: {record_date.strftime('%Y-%m-%d')}")
                elif isinstance(record_date, str):
                    try:
                        parsed_date = datetime.fromisoformat(record_date.replace("/", "-"))
                        if parsed_date > datetime.now():
                            row_errors.append(f"日期超出当前时间: {record_date}")
                    except ValueError:
                        row_errors.append(f"日期格式无效: {record_date}")

            # 检查执行科室
            department = record.get("department", "")
            if department == "" or department == "未知":
                row_warnings.append("执行科室信息缺失")

            # 记录错误和警告
            if row_errors:
                for err in row_errors:
                    result.add_error("his", err, i, record.get("billing_code"))
            else:
                result.valid_count += 1

            for warn in row_warnings:
                result.add_warning("his", warn, i, record.get("billing_code"))

        return result


def collect_import_errors(
    master_result: ValidationResult = None,
    warehouse_result: ValidationResult = None,
    department_result: ValidationResult = None,
    his_result: ValidationResult = None,
    by_type: bool = True
) -> Dict[str, Any]:
    """
    收集所有验证错误并分类报告

    Args:
        master_result: 主数据验证结果
        warehouse_result: 库房数据验证结果
        department_result: 申领数据验证结果
        his_result: HIS数据验证结果
        by_type: 是否按类型分组

    Returns:
        错误报告字典
    """
    report = {
        "summary": {
            "total_errors": 0,
            "total_warnings": 0,
            "total_valid": 0,
            "overall_valid": True,
        },
        "by_type": {},
        "all_errors": [],
        "all_warnings": [],
    }

    results = {
        "master": master_result,
        "warehouse": warehouse_result,
        "department": department_result,
        "his": his_result,
    }

    type_names = {
        "master": "耗材主数据",
        "warehouse": "库房系统数据",
        "department": "护理站申领数据",
        "his": "HIS计费数据",
    }

    for type_name, result in results.items():
        if result is None:
            continue

        type_report = {
            "name": type_names.get(type_name, type_name),
            "valid_count": result.valid_count,
            "invalid_count": result.invalid_count,
            "errors": [e.to_dict() for e in result.errors],
            "warnings": [e.to_dict() for e in result.warnings],
        }

        report["by_type"][type_name] = type_report
        report["summary"]["total_errors"] += len(result.errors)
        report["summary"]["total_warnings"] += len(result.warnings)
        report["summary"]["total_valid"] += result.valid_count

        if result.errors:
            report["summary"]["overall_valid"] = False

    return report


def format_error_report(report: Dict[str, Any]) -> str:
    """
    格式化错误报告为可读字符串

    Args:
        report: collect_import_errors 返回的报告字典

    Returns:
        格式化的报告字符串
    """
    lines = []
    lines.append("=" * 60)
    lines.append("数据导入验证报告")
    lines.append("=" * 60)

    # 汇总信息
    summary = report.get("summary", {})
    lines.append(f"\n总体状态: {'通过' if summary.get('overall_valid', True) else '失败'}")
    lines.append(f"有效记录: {summary.get('total_valid', 0)}")
    lines.append(f"错误记录: {summary.get('total_errors', 0)}")
    lines.append(f"警告记录: {summary.get('total_warnings', 0)}")

    # 按类型详情
    by_type = report.get("by_type", {})
    for type_name, type_report in by_type.items():
        lines.append(f"\n--- {type_report['name']} ---")
        lines.append(f"有效: {type_report['valid_count']}, 无效: {type_report['invalid_count']}")

        if type_report['errors']:
            lines.append(f"错误 ({len(type_report['errors'])} 条):")
            for err in type_report['errors'][:10]:  # 最多显示10条
                lines.append(f"  [行{err['row_index']}] {err['field']}: {err['message']}")
            if len(type_report['errors']) > 10:
                lines.append(f"  ... 还有 {len(type_report['errors']) - 10} 条错误")

        if type_report['warnings']:
            lines.append(f"警告 ({len(type_report['warnings'])} 条):")
            for warn in type_report['warnings'][:5]:  # 最多显示5条
                lines.append(f"  [行{warn['row_index']}] {warn['field']}: {warn['message']}")
            if len(type_report['warnings']) > 5:
                lines.append(f"  ... 还有 {len(type_report['warnings']) - 5} 条警告")

    lines.append("\n" + "=" * 60)
    return "\n".join(lines)


if __name__ == "__main__":
    # 测试代码
    print("数据导入验证模块测试")
    print("-" * 40)

    # 测试主数据验证
    master_validator = MasterDataValidator()
    test_master_records = [
        {"hospital_code": "HC001", "name": "一次性注射器", "category": "disposable"},
        {"hospital_code": "HC002", "name": "酒精棉球", "category": "invalid_category"},
        {"hospital_code": "", "name": ""},  # 缺少必填字段
        {"hospital_code": "INVALID", "name": "测试耗材"},  # 编码格式不规范
    ]

    master_result = master_validator.validate_master_data(test_master_records)
    print("\n主数据验证结果:")
    print(f"  有效: {master_result.valid_count}, 无效: {master_result.invalid_count}")
    for err in master_result.errors:
        print(f"  错误: {err.message}")

    # 测试库房数据验证
    warehouse_validator = WarehouseValidator()
    test_warehouse_records = [
        {"warehouse_code": "WH001", "quantity": 100, "record_date": "2026-01-15"},
        {"warehouse_code": "WH002", "quantity": -10, "record_date": "2026-01-16"},  # 负数
        {"warehouse_code": "WH003", "quantity": "invalid", "record_date": "2026-01-17"},  # 无效数量
        {"warehouse_code": "", "quantity": 50, "record_date": "2026-01-18"},  # 缺少编码
    ]

    warehouse_result = warehouse_validator.validate_warehouse_records(test_warehouse_records)
    print("\n库房数据验证结果:")
    print(f"  有效: {warehouse_result.valid_count}, 无效: {warehouse_result.invalid_count}")
    for err in warehouse_result.errors:
        print(f"  错误: {err.message}")

    # 测试汇总报告
    print("\n" + "-" * 40)
    print("汇总验证报告:")
    report = collect_import_errors(
        master_result=master_result,
        warehouse_result=warehouse_result
    )
    print(format_error_report(report))