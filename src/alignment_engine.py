"""
时段对齐引擎
将三系统数据按自然日或自然月对齐，解决库房批次时间和计费执行时间口径不一致问题
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Tuple
from enum import Enum

from src.models import ConsumptionRecord
from src.adapters.warehouse_adapter import WarehouseRecord
from src.adapters.department_adapter import DepartmentRecord


class AlignmentMode(Enum):
    """对齐模式"""
    BY_DATE = "by_date"   # 按自然日对齐
    BY_MONTH = "by_month"  # 按自然月对齐


@dataclass
class AlignmentConfig:
    """对齐配置"""
    mode: AlignmentMode = AlignmentMode.BY_DATE
    tolerance_hours: int = 24  # 时间窗口容差（小时）
    fill_missing: bool = True  # 是否填充缺失的时段
    aggregate_method: str = "sum"  # 聚合方式: sum/avg/max


@dataclass
class AlignedPeriod:
    """对齐后的时段数据"""
    period_start: datetime
    period_end: datetime
    warehouse_quantity: float = 0
    department_quantity: float = 0
    his_quantity: float = 0
    warehouse_records: int = 0
    department_records: int = 0
    his_records: int = 0
    unaligned_warehouse: List[str] = None  # 未对齐的库房记录ID列表
    unaligned_department: List[str] = None  # 未对齐的申领记录ID列表
    unaligned_his: List[str] = None  # 未对齐的HIS记录ID列表

    def __post_init__(self):
        if self.unaligned_warehouse is None:
            self.unaligned_warehouse = []
        if self.unaligned_department is None:
            self.unaligned_department = []
        if self.unaligned_his is None:
            self.unaligned_his = []

    def to_dict(self) -> dict:
        return {
            "period_start": self.period_start.isoformat() if self.period_start else None,
            "period_end": self.period_end.isoformat() if self.period_end else None,
            "warehouse_quantity": self.warehouse_quantity,
            "department_quantity": self.department_quantity,
            "his_quantity": self.his_quantity,
            "warehouse_records": self.warehouse_records,
            "department_records": self.department_records,
            "his_records": self.his_records,
            "unaligned_warehouse_count": len(self.unaligned_warehouse),
            "unaligned_department_count": len(self.unaligned_department),
            "unaligned_his_count": len(self.unaligned_his),
        }


@dataclass
class AlignmentResult:
    """对齐结果"""
    aligned_periods: List[AlignedPeriod]
    total_warehouse_records: int
    total_department_records: int
    total_his_records: int
    aligned_warehouse_count: int
    aligned_department_count: int
    aligned_his_count: int
    config: AlignmentConfig

    def get_unaligned_count(self) -> int:
        """获取未对齐记录总数"""
        return (
            self.total_warehouse_records - self.aligned_warehouse_count +
            self.total_department_records - self.aligned_department_count +
            self.total_his_records - self.aligned_his_count
        )

    def to_dict(self) -> dict:
        return {
            "total_warehouse_records": self.total_warehouse_records,
            "total_department_records": self.total_department_records,
            "total_his_records": self.total_his_records,
            "aligned_warehouse_count": self.aligned_warehouse_count,
            "aligned_department_count": self.aligned_department_count,
            "aligned_his_count": self.aligned_his_count,
            "unaligned_total": self.get_unaligned_count(),
            "aligned_periods_count": len(self.aligned_periods),
        }


class AlignmentEngine:
    """时段对齐引擎"""

    def __init__(self, config: AlignmentConfig = None):
        self.config = config or AlignmentConfig()

    def _get_period_key(self, dt: datetime) -> datetime:
        """获取时段键（根据对齐模式）"""
        if self.config.mode == AlignmentMode.BY_DATE:
            return dt.replace(hour=0, minute=0, second=0, microsecond=0)
        elif self.config.mode == AlignmentMode.BY_MONTH:
            return dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        return dt

    def _get_period_range(self, period_key: datetime) -> Tuple[datetime, datetime]:
        """获取时段范围"""
        if self.config.mode == AlignmentMode.BY_DATE:
            period_start = period_key
            period_end = period_key + timedelta(days=1) - timedelta(milliseconds=1)
        else:  # BY_MONTH
            # 获取下个月的第一天
            if period_key.month == 12:
                next_month = period_key.replace(year=period_key.year + 1, month=1)
            else:
                next_month = period_key.replace(month=period_key.month + 1)
            period_start = period_key
            period_end = next_month - timedelta(milliseconds=1)
        return period_start, period_end

    def _aggregate_records(self, records: List, field: str = "quantity") -> float:
        """聚合记录"""
        if not records:
            return 0.0

        if self.config.aggregate_method == "sum":
            return sum(getattr(r, field, 0) for r in records)
        elif self.config.aggregate_method == "avg":
            return sum(getattr(r, field, 0) for r in records) / len(records)
        elif self.config.aggregate_method == "max":
            return max(getattr(r, field, 0) for r in records)
        return 0.0

    def _match_records_to_period(
        self,
        records: List,
        period_key: datetime,
        tolerance_hours: int
    ) -> Tuple[List, List]:
        """
        将记录匹配到指定时段

        Returns:
            (matched_records, unmatched_records)
        """
        period_start, period_end = self._get_period_range(period_key)

        # 扩展时间窗口
        window_start = period_start - timedelta(hours=tolerance_hours)
        window_end = period_end + timedelta(hours=tolerance_hours)

        matched = []
        unmatched = []

        for record in records:
            record_date = getattr(record, "period_date", None) or getattr(record, "record_date", None)
            if record_date is None:
                unmatched.append(record)
                continue

            # 检查是否在时间窗口内
            if window_start <= record_date <= window_end:
                matched.append(record)
            else:
                unmatched.append(record)

        return matched, unmatched

    def align_by_date(
        self,
        warehouse_records: List[WarehouseRecord],
        department_records: List[DepartmentRecord],
        his_records: List,
        start_date: datetime = None,
        end_date: datetime = None
    ) -> AlignmentResult:
        """
        按自然日对齐数据

        Args:
            warehouse_records: 库房系统消耗记录
            department_records: 护理站申领系统消耗记录
            his_records: HIS计费系统消耗记录
            start_date: 对齐起始日期（可选）
            end_date: 对齐结束日期（可选）

        Returns:
            AlignmentResult: 对齐结果
        """
        self.config.mode = AlignmentMode.BY_DATE
        return self._align_records(warehouse_records, department_records, his_records, start_date, end_date)

    def align_by_month(
        self,
        warehouse_records: List[WarehouseRecord],
        department_records: List[DepartmentRecord],
        his_records: List,
        start_date: datetime = None,
        end_date: datetime = None
    ) -> AlignmentResult:
        """
        按自然月对齐数据

        Args:
            warehouse_records: 库房系统消耗记录
            department_records: 护理站申领系统消耗记录
            his_records: HIS计费系统消耗记录
            start_date: 对齐起始日期（可选）
            end_date: 对齐结束日期（可选）

        Returns:
            AlignmentResult: 对齐结果
        """
        self.config.mode = AlignmentMode.BY_MONTH
        return self._align_records(warehouse_records, department_records, his_records, start_date, end_date)

    def _align_records(
        self,
        warehouse_records: List,
        department_records: List,
        his_records: List,
        start_date: Optional[datetime],
        end_date: Optional[datetime]
    ) -> AlignmentResult:
        """内部对齐方法"""
        # 确定时间范围
        all_dates = []
        for record in warehouse_records + department_records + his_records:
            record_date = getattr(record, "period_date", None) or getattr(record, "record_date", None)
            if record_date:
                all_dates.append(record_date)

        if not all_dates:
            return AlignmentResult(
                aligned_periods=[],
                total_warehouse_records=len(warehouse_records),
                total_department_records=len(department_records),
                total_his_records=len(his_records),
                aligned_warehouse_count=0,
                aligned_department_count=0,
                aligned_his_count=0,
                config=self.config
            )

        # 确定起始和结束日期
        if start_date is None:
            start_date = min(all_dates)
        if end_date is None:
            end_date = max(all_dates)

        # 归一化到时段键
        start_key = self._get_period_key(start_date)
        end_key = self._get_period_key(end_date)

        # 生成所有时段
        periods = []
        current_key = start_key
        while current_key <= end_key:
            periods.append(current_key)
            if self.config.mode == AlignmentMode.BY_DATE:
                current_key = current_key + timedelta(days=1)
            else:
                # 移到下个月
                if current_key.month == 12:
                    current_key = current_key.replace(year=current_key.year + 1, month=1)
                else:
                    current_key = current_key.replace(month=current_key.month + 1)

        # 对齐结果
        aligned_periods = []
        total_aligned_warehouse = 0
        total_aligned_department = 0
        total_aligned_his = 0

        for period_key in periods:
            period_start, period_end = self._get_period_range(period_key)

            # 匹配记录到当前时段
            wh_matched, wh_unmatched = self._match_records_to_period(
                warehouse_records, period_key, self.config.tolerance_hours
            )
            dept_matched, dept_unmatched = self._match_records_to_period(
                department_records, period_key, self.config.tolerance_hours
            )
            his_matched, his_unmatched = self._match_records_to_period(
                his_records, period_key, self.config.tolerance_hours
            )

            # 聚合数量
            warehouse_qty = self._aggregate_records(wh_matched)
            department_qty = self._aggregate_records(dept_matched)
            his_qty = self._aggregate_records(his_matched)

            # 记录未对齐的原始记录标识
            unaligned_wh_ids = [getattr(r, "warehouse_code", str(i)) for i, r in enumerate(wh_unmatched)]
            unaligned_dept_ids = [getattr(r, "department_code", str(i)) for i, r in enumerate(dept_unmatched)]
            unaligned_his_ids = [getattr(r, "billing_code", str(i)) for i, r in enumerate(his_unmatched)]

            aligned_period = AlignedPeriod(
                period_start=period_start,
                period_end=period_end,
                warehouse_quantity=warehouse_qty,
                department_quantity=department_qty,
                his_quantity=his_qty,
                warehouse_records=len(wh_matched),
                department_records=len(dept_matched),
                his_records=len(his_matched),
                unaligned_warehouse=unaligned_wh_ids,
                unaligned_department=unaligned_dept_ids,
                unaligned_his=unaligned_his_ids,
            )
            aligned_periods.append(aligned_period)

            total_aligned_warehouse += len(wh_matched)
            total_aligned_department += len(dept_matched)
            total_aligned_his += len(his_matched)

            # 更新未匹配的记录列表供下一个时段使用
            warehouse_records = wh_unmatched
            department_records = dept_unmatched
            his_records = his_unmatched

        return AlignmentResult(
            aligned_periods=aligned_periods,
            total_warehouse_records=total_aligned_warehouse + len(warehouse_records),
            total_department_records=total_aligned_department + len(department_records),
            total_his_records=total_aligned_his + len(his_records),
            aligned_warehouse_count=total_aligned_warehouse,
            aligned_department_count=total_aligned_department,
            aligned_his_count=total_aligned_his,
            config=self.config
        )

    def generate_unaligned_report(self, result: AlignmentResult) -> str:
        """
        生成未对齐数据报告

        Returns:
            未对齐数据报告文本
        """
        if result.get_unaligned_count() == 0:
            return "所有记录均已对齐。"

        lines = ["=== 未对齐数据报告 ===", ""]
        lines.append(f"未对齐记录总数: {result.get_unaligned_count()}")
        lines.append(f"  - 库房系统: {result.total_warehouse_records - result.aligned_warehouse_count} 条")
        lines.append(f"  - 护理站申领: {result.total_department_records - result.aligned_department_count} 条")
        lines.append(f"  - HIS计费: {result.total_his_records - result.aligned_his_count} 条")
        lines.append("")

        # 按未对齐时段统计
        unaligned_by_period = {}
        for period in result.aligned_periods:
            total_unaligned = (
                len(period.unaligned_warehouse) +
                len(period.unaligned_department) +
                len(period.unaligned_his)
            )
            if total_unaligned > 0:
                period_key = period.period_start.strftime("%Y-%m-%d")
                unaligned_by_period[period_key] = total_unaligned

        if unaligned_by_period:
            lines.append("未对齐记录时段分布:")
            for period_key, count in sorted(unaligned_by_period.items()):
                lines.append(f"  {period_key}: {count} 条未对齐记录")

        return "\n".join(lines)


def create_aligned_consumption_records(
    aligned_result: AlignmentResult,
    consumable_id: int
) -> List[ConsumptionRecord]:
    """
    从对齐结果创建标准化的消耗记录

    用于后续的不一致检测
    """
    records = []

    for period in aligned_result.aligned_periods:
        # 库房系统记录
        if period.warehouse_quantity > 0:
            records.append(ConsumptionRecord(
                consumable_id=consumable_id,
                system_type="warehouse",
                quantity=period.warehouse_quantity,
                period_date=period.period_start,
                record_date=period.period_start,
            ))

        # 护理站申领记录
        if period.department_quantity > 0:
            records.append(ConsumptionRecord(
                consumable_id=consumable_id,
                system_type="department",
                quantity=period.department_quantity,
                period_date=period.period_start,
                record_date=period.period_start,
            ))

        # HIS计费记录
        if period.his_quantity > 0:
            records.append(ConsumptionRecord(
                consumable_id=consumable_id,
                system_type="his",
                quantity=period.his_quantity,
                period_date=period.period_start,
                record_date=period.period_start,
            ))

    return records


if __name__ == "__main__":
    # 测试代码
    from datetime import datetime, timedelta

    # 创建测试数据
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
            consumable_name="一次性注射器",
            quantity=90,
            record_date=today,
            period_date=today,
        ),
        DepartmentRecord(
            department_code="DEPT001",
            hospital_code="HC001",
            consumable_name="一次性注射器",
            quantity=60,
            record_date=today + timedelta(days=1),
            period_date=today + timedelta(days=1),
        ),
    ]

    his_records = [
        HisRecord(
            billing_code="BILL001",
            hospital_code="HC001",
            item_name="一次性注射器",
            quantity=95,
            execute_time=today + timedelta(hours=2),
            period_date=today,
        ),
    ]

    # 测试按日对齐
    config = AlignmentConfig(mode=AlignmentMode.BY_DATE, tolerance_hours=24)
    engine = AlignmentEngine(config)

    result = engine.align_by_date(
        warehouse_records,
        department_records,
        his_records,
        start_date=today - timedelta(days=1),
        end_date=today + timedelta(days=2)
    )

    print("=== 对齐结果 ===")
    print(f"总记录数: 库房={result.total_warehouse_records}, 申领={result.total_department_records}, HIS={result.total_his_records}")
    print(f"已对齐: 库房={result.aligned_warehouse_count}, 申领={result.aligned_department_count}, HIS={result.aligned_his_count}")
    print(f"未对齐总数: {result.get_unaligned_count()}")
    print()

    for period in result.aligned_periods:
        print(f"时段: {period.period_start.strftime('%Y-%m-%d')}")
        print(f"  库房: {period.warehouse_quantity} ({period.warehouse_records}条)")
        print(f"  申领: {period.department_quantity} ({period.department_records}条)")
        print(f"  HIS:  {period.his_quantity} ({period.his_records}条)")
        print()

    print(engine.generate_unaligned_report(result))