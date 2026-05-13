"""
差异归因分析引擎
自动分析不一致的可能来源（数据延迟/编码错误/计费差错/盘盈盘亏），输出归因建议
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Tuple, Any
from enum import Enum
from collections import defaultdict

from src.discrepancy_engine import DiscrepancyResult, DiscrepancySummary, SeverityLevel
from src.alignment_engine import AlignmentResult, AlignedPeriod


class AttributionType(Enum):
    """归因类型枚举"""
    DELAY = "delay"                     # 数据延迟
    CODING_ERROR = "coding_error"       # 编码错误
    BILLING_ERROR = "billing_error"     # 计费差错
    STOCK_DISCREPANCY = "stock_discrepancy"  # 盘盈盘亏
    UNKNOWN = "unknown"                 # 未知原因


class ConfidenceLevel(Enum):
    """置信度级别"""
    HIGH = "high"     # 高置信度
    MEDIUM = "medium" # 中置信度
    LOW = "low"      # 低置信度


@dataclass
class AttributionResult:
    """单条差异归因结果"""
    consumable_id: int
    consumable_name: str
    period_start: datetime
    period_end: datetime

    # 三系统数据
    warehouse_quantity: float
    department_quantity: float
    his_quantity: float

    # 归因分析
    attribution_type: AttributionType
    confidence: ConfidenceLevel
    explanation: str  # 归因说明

    # 证据和支持数据
    evidence: List[str] = field(default_factory=list)
    suggestions: List[str] = field(default_factory=list)

    # 具体数值证据
    delay_hours: float = 0  # 延迟小时数（如果是数据延迟）
    quantity_diff: float = 0  # 数量差异
    ratio_diff: float = 0  # 比率差异

    def to_dict(self) -> dict:
        return {
            "consumable_id": self.consumable_id,
            "consumable_name": self.consumable_name,
            "period_start": self.period_start.isoformat() if self.period_start else None,
            "period_end": self.period_end.isoformat() if self.period_end else None,
            "warehouse_quantity": self.warehouse_quantity,
            "department_quantity": self.department_quantity,
            "his_quantity": self.his_quantity,
            "attribution_type": self.attribution_type.value,
            "confidence": self.confidence.value,
            "explanation": self.explanation,
            "evidence": self.evidence,
            "suggestions": self.suggestions,
            "delay_hours": self.delay_hours,
            "quantity_diff": self.quantity_diff,
            "ratio_diff": self.ratio_diff,
        }


@dataclass
class AttributionSummary:
    """归因分析汇总"""
    total_discrepancies: int = 0
    delay_count: int = 0
    coding_error_count: int = 0
    billing_error_count: int = 0
    stock_discrepancy_count: int = 0
    unknown_count: int = 0

    results: List[AttributionResult] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "total_discrepancies": self.total_discrepancies,
            "delay_count": self.delay_count,
            "coding_error_count": self.coding_error_count,
            "billing_error_count": self.billing_error_count,
            "stock_discrepancy_count": self.stock_discrepancy_count,
            "unknown_count": self.unknown_count,
            "results": [r.to_dict() for r in self.results],
        }

    def get_distribution(self) -> Dict[str, int]:
        """获取归因分布"""
        return {
            "数据延迟": self.delay_count,
            "编码错误": self.coding_error_count,
            "计费差错": self.billing_error_count,
            "盘盈盘亏": self.stock_discrepancy_count,
            "未知原因": self.unknown_count,
        }


class AttributionEngine:
    """差异归因分析引擎"""

    # 系统间数量差异阈值（用于判断归因类型）
    DELAY_QUANTITY_TOLERANCE = 0.05  # 5%以内认为是延迟
    BILLING_ERROR_ABS_THRESHOLD = 50  # 绝对差异超过50认为是计费差错
    STOCK_DISCREPANCY_RATIO = 0.15  # 比率超过15%认为是盘盈盘亏

    def __init__(self, alignment_result: AlignmentResult = None):
        """
        初始化归因引擎

        Args:
            alignment_result: 时段对齐结果（用于获取未对齐记录信息）
        """
        self.alignment_result = alignment_result

    def analyze_delay_caused(
        self,
        result: DiscrepancyResult,
        alignment_result: AlignmentResult = None
    ) -> Optional[AttributionResult]:
        """
        分析数据延迟导致的差异

        特征：
        - 两个系统的数量接近（差异在5%以内）
        - 第三个系统数量明显不同
        - 时段边界附近的记录可能被分配到不同日期

        Args:
            result: 不一致检测结果
            alignment_result: 对齐结果（包含未对齐记录）

        Returns:
            AttributionResult 或 None（如果不是数据延迟）
        """
        # 计算三系统两两之间的差异
        diff_wh_his = abs(result.warehouse_quantity - result.his_quantity)
        diff_wh_dept = abs(result.warehouse_quantity - result.department_quantity)
        diff_dept_his = abs(result.department_quantity - result.his_quantity)

        # 找出差异最小的两个系统（它们应该是同步的）
        diffs = [
            ("warehouse", "his", diff_wh_his, result.warehouse_quantity, result.his_quantity),
            ("warehouse", "department", diff_wh_dept, result.warehouse_quantity, result.department_quantity),
            ("department", "his", diff_dept_his, result.department_quantity, result.his_quantity),
        ]
        diffs.sort(key=lambda x: x[2])

        # 最小的差异对
        min_pair = diffs[0]
        third_system = "department" if min_pair[0] == "warehouse" and min_pair[1] == "his" else \
                       "warehouse" if min_pair[0] == "department" else "his"

        # 检查最小差异是否在容忍范围内（5%）
        baseline_qty = max(result.warehouse_quantity, result.department_quantity, result.his_quantity)
        if baseline_qty > 0:
            min_ratio = min_pair[2] / baseline_qty
        else:
            min_ratio = 0

        if min_ratio > self.DELAY_QUANTITY_TOLERANCE:
            return None  # 差异太大，不是延迟

        # 分析第三个系统为何不同
        third_qty = result.his_quantity if third_system == "his" else \
                    result.warehouse_quantity if third_system == "warehouse" else result.department_quantity

        # 如果第三个系统数量明显大于其他两个，可能是延迟到达
        # 如果明显小于，可能是提前消耗
        evidence = []
        suggestions = []

        # 计算延迟的估计时间
        if min_pair[2] > 0 and baseline_qty > 0:
            # 估算：如果5%的差异持续一天，则延迟约0.05天
            delay_hours = (min_pair[2] / baseline_qty) * 24 if baseline_qty > 0 else 0
        else:
            delay_hours = 0

        explanation = f"数据延迟可能性高：{min_pair[0]}与{min_pair[1]}数量接近（差异{min_pair[2]:.1f}），" \
                      f"但{third_system}系统数量为{third_qty:.0f}，与前两者差异较大。" \
                      f"可能原因：耗材消耗记录从{min_pair[0]}系统传递到{third_system}系统存在时间差。"

        evidence.append(f"{min_pair[0]}与{min_pair[1]}系统数据一致（差异{min_pair[2]:.1f}）")
        evidence.append(f"{third_system}系统数据滞后/超前，差异约{abs(min_pair[2]):.1f}")

        suggestions.append(f"建议核查{min_pair[0]}与{min_pair[1]}系统的数据传递机制")
        suggestions.append(f"检查{third_system}系统的数据采集时间戳是否存在延迟")
        suggestions.append("可在下一检测周期关注此差异是否持续存在")

        return AttributionResult(
            consumable_id=result.consumable_id,
            consumable_name=result.consumable_name,
            period_start=result.period_start,
            period_end=result.period_end,
            warehouse_quantity=result.warehouse_quantity,
            department_quantity=result.department_quantity,
            his_quantity=result.his_quantity,
            attribution_type=AttributionType.DELAY,
            confidence=ConfidenceLevel.MEDIUM if min_ratio < 0.03 else ConfidenceLevel.LOW,
            explanation=explanation,
            evidence=evidence,
            suggestions=suggestions,
            delay_hours=delay_hours,
            quantity_diff=min_pair[2],
            ratio_diff=min_ratio,
        )

    def analyze_coding_error(
        self,
        result: DiscrepancyResult
    ) -> Optional[AttributionResult]:
        """
        分析编码错误导致的差异

        特征：
        - 一个系统数量明显偏大，其他两个接近
        - 偏大的比例接近某个整数（如2倍、3倍）
        - 可能存在一对多映射

        Args:
            result: 不一致检测结果

        Returns:
            AttributionResult 或 None（如果不是编码错误）
        """
        # 找出数量最大的系统
        qty_list = [
            ("warehouse", result.warehouse_quantity),
            ("department", result.department_quantity),
            ("his", result.his_quantity),
        ]
        qty_list.sort(key=lambda x: x[1], reverse=True)

        max_system = qty_list[0][0]
        max_qty = qty_list[0][1]
        other_qty_sum = sum(q[1] for q in qty_list[1:])

        if max_qty == 0:
            return None

        # 检查是否是编码错误（一对多映射）
        # 如果最大数量接近其他两者之和，可能存在一对多映射
        if other_qty_sum > 0:
            ratio = max_qty / other_qty_sum
        else:
            ratio = 0

        # 如果比率接近整数（1.5-2.5视为2倍，2.5-3.5视为3倍等）
        integer_ratio = round(ratio) if ratio > 0 else 0

        # 检查是否是一对多的情况：最大数量约占总数的大部分
        total_qty = result.warehouse_quantity + result.department_quantity + result.his_quantity
        if total_qty > 0:
            max_ratio_of_total = max_qty / total_qty
        else:
            max_ratio_of_total = 0

        # 如果最大系统占总量的70%以上，且其他两者接近，可能是一对多
        if max_ratio_of_total > 0.65 and max_ratio_of_total < 0.95:
            evidence = []
            suggestions = []

            # 判断哪个系统有问题
            problem_system = max_system
            good_systems = [q[0] for q in qty_list[1:] if q[1] > 0]

            explanation = f"编码错误可能性高：{problem_system}系统数量为{max_qty:.0f}，" \
                          f"而其他系统（{', '.join(good_systems)}）数量分别为" \
                          f"{', '.join(str(q[1]) for q in qty_list[1:])}。" \
                          f"这表明可能存在一对多映射：同一耗材在{problem_system}系统中被重复计数，" \
                          f"或与其他耗材发生了混淆。"

            evidence.append(f"{problem_system}系统数量({max_qty:.0f})占总量的{max_ratio_of_total:.1%}")
            evidence.append(f"其他系统数量接近但均明显小于{problem_system}系统")

            suggestions.append(f"建议检查{problem_system}系统中的耗材编码是否正确")
            suggestions.append("可能存在一对多映射：同一个耗材在不同系统中的编码不一致")
            suggestions.append("建议核查耗材主数据中的三系统编码映射表是否正确")
            suggestions.append("如存在多次入库记录，应按批次拆分后再比对")

            confidence = ConfidenceLevel.HIGH if max_ratio_of_total > 0.8 else ConfidenceLevel.MEDIUM

            return AttributionResult(
                consumable_id=result.consumable_id,
                consumable_name=result.consumable_name,
                period_start=result.period_start,
                period_end=result.period_end,
                warehouse_quantity=result.warehouse_quantity,
                department_quantity=result.department_quantity,
                his_quantity=result.his_quantity,
                attribution_type=AttributionType.CODING_ERROR,
                confidence=confidence,
                explanation=explanation,
                evidence=evidence,
                suggestions=suggestions,
                quantity_diff=max_qty - max(qty_list[1][1], 1),
                ratio_diff=max_ratio_of_total,
            )

        return None

    def analyze_billing_error(
        self,
        result: DiscrepancyResult
    ) -> Optional[AttributionResult]:
        """
        分析计费差错导致的差异

        特征：
        - 绝对差异较大（超过阈值）
        - 差异在各系统间不均匀分布
        - HIS计费数量与其他两个差异显著

        Args:
            result: 不一致检测结果

        Returns:
            AttributionResult 或 None（如果不是计费差错）
        """
        # 计算两两差异
        diff_wh_his = abs(result.warehouse_quantity - result.his_quantity)
        diff_wh_dept = abs(result.warehouse_quantity - result.department_quantity)
        diff_dept_his = abs(result.department_quantity - result.his_quantity)

        max_diff = max(diff_wh_his, diff_wh_dept, diff_dept_his)
        total_qty = result.warehouse_quantity + result.department_quantity + result.his_quantity

        # 检查是否是计费差错
        # 条件1：最大差异的绝对值较大（超过50）
        # 条件2：差异不是一对多导致的（不是编码错误）
        # 条件3：HIS系统明显偏离其他两个

        # 判断哪个系统偏离最大
        if diff_wh_his >= diff_wh_dept and diff_wh_his >= diff_dept_his:
            # warehouse和his之间差异最大
            if result.warehouse_quantity > 0:
                ratio_wh_his = diff_wh_his / result.warehouse_quantity
            else:
                ratio_wh_his = 0

            # 判断偏离方：HIS偏离warehouse
            if result.his_quantity < result.warehouse_quantity:
                deviated_system = "his"
                normal_system = "warehouse"
                deviated_qty = result.his_quantity
                normal_qty = result.warehouse_quantity
            else:
                deviated_system = "warehouse"
                normal_system = "his"
                deviated_qty = result.warehouse_quantity
                normal_qty = result.his_quantity
        elif diff_wh_dept >= diff_dept_his:
            # warehouse和department之间差异最大
            if result.warehouse_quantity > 0:
                ratio_wh_dept = diff_wh_dept / result.warehouse_quantity
            else:
                ratio_wh_dept = 0

            if result.department_quantity < result.warehouse_quantity:
                deviated_system = "department"
                normal_system = "warehouse"
                deviated_qty = result.department_quantity
                normal_qty = result.warehouse_quantity
            else:
                deviated_system = "warehouse"
                normal_system = "department"
                deviated_qty = result.warehouse_quantity
                normal_qty = result.department_quantity
        else:
            # department和his之间差异最大
            if result.department_quantity > 0:
                ratio_dept_his = diff_dept_his / result.department_quantity
            else:
                ratio_dept_his = 0

            if result.his_quantity < result.department_quantity:
                deviated_system = "his"
                normal_system = "department"
                deviated_qty = result.his_quantity
                normal_qty = result.department_quantity
            else:
                deviated_system = "department"
                normal_system = "his"
                deviated_qty = result.department_quantity
                normal_qty = result.his_quantity

        # 判断是否是计费差错
        # 计费差错的特征：HIS与实际消耗差异较大
        if deviated_system == "his":
            # HIS可能存在计费差错
            if max_diff >= self.BILLING_ERROR_ABS_THRESHOLD or \
               (total_qty > 0 and max_diff / total_qty > self.STOCK_DISCREPANCY_RATIO):
                evidence = []
                suggestions = []

                explanation = f"计费差错可能性高：HIS系统计费数量为{result.his_quantity:.0f}，" \
                              f"而实际消耗（库房/申领）约为{normal_qty:.0f}，" \
                              f"差异达到{max_diff:.0f}。" \
                              f"可能原因：HIS计费时存在多计、漏计或串换规格的情况。"

                evidence.append(f"HIS计费数量({result.his_quantity:.0f})与实际消耗({normal_qty:.0f})差异{max_diff:.0f}")
                evidence.append(f"差异占比：{(max_diff / total_qty * 100):.1f}%" if total_qty > 0 else "无法计算")

                suggestions.append("建议核查HIS计费记录，确认是否存在多计费或漏计费")
                suggestions.append("检查该耗材在HIS中的计费标准是否正确")
                suggestions.append("核对科室申领数量与HIS计费数量是否一致")
                suggestions.append("如涉及医保，应检查是否符合医保报销规定")

                confidence = ConfidenceLevel.HIGH if max_diff >= self.BILLING_ERROR_ABS_THRESHOLD * 2 else ConfidenceLevel.MEDIUM

                return AttributionResult(
                    consumable_id=result.consumable_id,
                    consumable_name=result.consumable_name,
                    period_start=result.period_start,
                    period_end=result.period_end,
                    warehouse_quantity=result.warehouse_quantity,
                    department_quantity=result.department_quantity,
                    his_quantity=result.his_quantity,
                    attribution_type=AttributionType.BILLING_ERROR,
                    confidence=confidence,
                    explanation=explanation,
                    evidence=evidence,
                    suggestions=suggestions,
                    quantity_diff=max_diff,
                    ratio_diff=max_diff / total_qty if total_qty > 0 else 0,
                )

        return None

    def analyze_stock_discrepancy(
        self,
        result: DiscrepancyResult
    ) -> Optional[AttributionResult]:
        """
        分析盘盈盘亏导致的差异

        特征：
        - 三系统数量都不同，但差异相对均匀
        - 没有明显的"偏离者"
        - 可能存在实际库存与账面不符

        Args:
            result: 不一致检测结果

        Returns:
            AttributionResult 或 None（如果不是盘盈盘亏）
        """
        # 检查是否已通过其他归因类型处理
        diff_wh_his = abs(result.warehouse_quantity - result.his_quantity)
        diff_wh_dept = abs(result.warehouse_quantity - result.department_quantity)
        diff_dept_his = abs(result.department_quantity - result.his_quantity)

        max_diff = max(diff_wh_his, diff_wh_dept, diff_dept_his)
        total_qty = result.warehouse_quantity + result.department_quantity + result.his_quantity

        if total_qty == 0:
            return None

        # 计算变异系数（CV），衡量三系统数量的离散程度
        qty_list = [result.warehouse_quantity, result.department_quantity, result.his_quantity]
        if sum(qty_list) == 0:
            return None

        avg_qty = sum(qty_list) / 3
        variance = sum((q - avg_qty) ** 2 for q in qty_list) / 3
        std_dev = variance ** 0.5
        cv = std_dev / avg_qty if avg_qty > 0 else 0

        # 如果CV在5%-25%之间，且没有明显的偏离者，可能是盘盈盘亏
        if 0.05 < cv < 0.25:
            evidence = []
            suggestions = []

            # 计算三系统的偏差方向
            deviations = [
                ("库房", result.warehouse_quantity - avg_qty),
                ("申领", result.department_quantity - avg_qty),
                ("HIS", result.his_quantity - avg_qty),
            ]
            deviations.sort(key=lambda x: x[1], reverse=True)

            direction = "盘盈" if deviations[0][1] > 0 else "盘亏"

            explanation = f"盘盈盘亏可能性较高：三系统数量分别为" \
                          f"库房{result.warehouse_quantity:.0f}、申领{result.department_quantity:.0f}、HIS{result.his_quantity:.0f}，" \
                          f"但无单一系统明显偏离。" \
                          f"变异系数为{cv:.1%}，表明数据离散程度中等。" \
                          f"系统间最大差异{max_diff:.0f}可能反映实际库存与账面存在差异。"

            evidence.append(f"三系统数量分别为：库房={result.warehouse_quantity:.0f}, 申领={result.department_quantity:.0f}, HIS={result.his_quantity:.0f}")
            evidence.append(f"变异系数={cv:.1%}，离散程度中等（不是单一系统问题）")
            evidence.append(f"最大系统间差异={max_diff:.0f}")

            suggestions.append("建议对该耗材进行实地盘点，确认实际库存")
            suggestions.append("如果盘盈/盘亏持续存在，需要分析原因（丢失、损坏、记录错误等）")
            suggestions.append("检查库房系统的入库记录是否完整")
            suggestions.append("如差异持续，建议建立定期盘点机制")

            return AttributionResult(
                consumable_id=result.consumable_id,
                consumable_name=result.consumable_name,
                period_start=result.period_start,
                period_end=result.period_end,
                warehouse_quantity=result.warehouse_quantity,
                department_quantity=result.department_quantity,
                his_quantity=result.his_quantity,
                attribution_type=AttributionType.STOCK_DISCREPANCY,
                confidence=ConfidenceLevel.MEDIUM,
                explanation=explanation,
                evidence=evidence,
                suggestions=suggestions,
                quantity_diff=max_diff,
                ratio_diff=cv,
            )

        return None

    def analyze_one_discrepancy(
        self,
        result: DiscrepancyResult,
        alignment_result: AlignmentResult = None
    ) -> AttributionResult:
        """
        对单条不一致记录进行归因分析

        尝试多种归因类型，返回最可能的一种

        Args:
            result: 不一致检测结果
            alignment_result: 时段对齐结果

        Returns:
            AttributionResult
        """
        # 按优先级尝试各种归因类型
        # 1. 数据延迟
        delay_result = self.analyze_delay_caused(result, alignment_result)
        if delay_result:
            return delay_result

        # 2. 编码错误
        coding_result = self.analyze_coding_error(result)
        if coding_result:
            return coding_result

        # 3. 计费差错
        billing_result = self.analyze_billing_error(result)
        if billing_result:
            return billing_result

        # 4. 盘盈盘亏
        stock_result = self.analyze_stock_discrepancy(result)
        if stock_result:
            return stock_result

        # 5. 未知原因
        evidence = [
            f"三系统数量：库房={result.warehouse_quantity:.0f}, 申领={result.department_quantity:.0f}, HIS={result.his_quantity:.0f}",
            f"差异未匹配到已知归因模式",
        ]
        suggestions = [
            "建议人工核查此差异的具体原因",
            "检查是否存在系统故障或数据导入错误",
            "如无法确定原因，建议记录并持续监控",
        ]

        return AttributionResult(
            consumable_id=result.consumable_id,
            consumable_name=result.consumable_name,
            period_start=result.period_start,
            period_end=result.period_end,
            warehouse_quantity=result.warehouse_quantity,
            department_quantity=result.department_quantity,
            his_quantity=result.his_quantity,
            attribution_type=AttributionType.UNKNOWN,
            confidence=ConfidenceLevel.LOW,
            explanation="无法确定差异原因，可能存在多种因素叠加或系统异常。",
            evidence=evidence,
            suggestions=suggestions,
        )

    def analyze_all(
        self,
        discrepancy_summary: DiscrepancySummary,
        alignment_result: AlignmentResult = None
    ) -> AttributionSummary:
        """
        对所有不一致记录进行归因分析

        Args:
            discrepancy_summary: 不一致检测汇总
            alignment_result: 时段对齐结果（可选）

        Returns:
            AttributionSummary
        """
        summary = AttributionSummary()
        summary.total_discrepancies = len(discrepancy_summary.results)

        for result in discrepancy_summary.results:
            if result.severity == SeverityLevel.NORMAL:
                continue  # 正常的记录不需要归因

            attr_result = self.analyze_one_discrepancy(result, alignment_result)
            summary.results.append(attr_result)

            # 统计归因类型
            if attr_result.attribution_type == AttributionType.DELAY:
                summary.delay_count += 1
            elif attr_result.attribution_type == AttributionType.CODING_ERROR:
                summary.coding_error_count += 1
            elif attr_result.attribution_type == AttributionType.BILLING_ERROR:
                summary.billing_error_count += 1
            elif attr_result.attribution_type == AttributionType.STOCK_DISCREPANCY:
                summary.stock_discrepancy_count += 1
            else:
                summary.unknown_count += 1

        return summary

    def generate_report_text(self, summary: AttributionSummary) -> str:
        """
        生成归因分析报告文本

        Args:
            summary: 归因分析汇总

        Returns:
            报告文本
        """
        if not summary.results:
            return "无差异记录，无需归因分析。"

        lines = [
            "=" * 60,
            "耗材差异归因分析报告",
            "=" * 60,
            f"差异记录总数: {summary.total_discrepancies}",
            f"归因分布:",
        ]

        distribution = summary.get_distribution()
        for cause, count in distribution.items():
            if count > 0:
                lines.append(f"  - {cause}: {count} 条")

        lines.append("")

        # 按归因类型分组显示
        by_type = defaultdict(list)
        for r in summary.results:
            by_type[r.attribution_type].append(r)

        for attr_type in [AttributionType.BILLING_ERROR, AttributionType.CODING_ERROR,
                          AttributionType.DELAY, AttributionType.STOCK_DISCREPANCY,
                          AttributionType.UNKNOWN]:
            if attr_type not in by_type or not by_type[attr_type]:
                continue

            type_name = {
                AttributionType.DELAY: "数据延迟",
                AttributionType.CODING_ERROR: "编码错误",
                AttributionType.BILLING_ERROR: "计费差错",
                AttributionType.STOCK_DISCREPANCY: "盘盈盘亏",
                AttributionType.UNKNOWN: "未知原因",
            }.get(attr_type, attr_type.value)

            lines.append(f"\n【{type_name}】共 {len(by_type[attr_type])} 条")
            lines.append("-" * 40)

            for r in by_type[attr_type][:5]:  # 最多显示5条
                period_str = r.period_start.strftime("%Y-%m-%d") if r.period_start else "未知"
                lines.append(f"  • {r.consumable_name} ({period_str})")
                lines.append(f"    {r.explanation[:60]}...")
                lines.append(f"    置信度: {r.confidence.value}")

            if len(by_type[attr_type]) > 5:
                lines.append(f"    ... 还有 {len(by_type[attr_type]) - 5} 条记录")

        lines.append("")
        lines.append("=" * 60)

        return "\n".join(lines)


def create_attribution_engine(alignment_result: AlignmentResult = None) -> AttributionEngine:
    """
    便捷函数：创建归因分析引擎

    Args:
        alignment_result: 时段对齐结果

    Returns:
        AttributionEngine 实例
    """
    return AttributionEngine(alignment_result=alignment_result)


if __name__ == "__main__":
    # 测试归因分析
    from datetime import datetime

    # 创建测试数据
    from src.discrepancy_engine import DiscrepancyResult, DiscrepancySummary, SeverityLevel

    results = [
        DiscrepancyResult(
            consumable_id=1,
            consumable_name="一次性注射器",
            period_start=datetime(2026, 1, 1),
            period_end=datetime(2026, 1, 1),
            warehouse_quantity=100,
            department_quantity=95,
            his_quantity=98,  # 接近库房和申领，HIS可能延迟
            severity=SeverityLevel.WARNING,
        ),
        DiscrepancyResult(
            consumable_id=2,
            consumable_name="留置针",
            period_start=datetime(2026, 1, 1),
            period_end=datetime(2026, 1, 1),
            warehouse_quantity=200,  # 明显偏大，可能编码错误（一对多）
            department_quantity=50,
            his_quantity=48,
            severity=SeverityLevel.SEVERE,
        ),
        DiscrepancyResult(
            consumable_id=3,
            consumable_name="导尿管",
            period_start=datetime(2026, 1, 1),
            period_end=datetime(2026, 1, 1),
            warehouse_quantity=80,
            department_quantity=75,
            his_quantity=30,  # HIS明显偏低，可能计费差错
            severity=SeverityLevel.SEVERE,
        ),
        DiscrepancyResult(
            consumable_id=4,
            consumable_name="输液器",
            period_start=datetime(2026, 1, 1),
            period_end=datetime(2026, 1, 1),
            warehouse_quantity=100,
            department_quantity=90,
            his_quantity=85,  # 三者都不同，但差异相对均匀
            severity=SeverityLevel.WARNING,
        ),
    ]

    summary = DiscrepancySummary(
        total_periods=4,
        normal_count=0,
        warning_count=2,
        severe_count=2,
        results=results,
    )

    # 执行归因分析
    engine = AttributionEngine()
    attr_summary = engine.analyze_all(summary)

    print("=== 归因分析结果 ===")
    print(f"总差异数: {attr_summary.total_discrepancies}")
    print(f"归因分布: {attr_summary.get_distribution()}")
    print()

    for attr in attr_summary.results:
        print(f"【{attr.attribution_type.value}】{attr.consumable_name}")
        print(f"  说明: {attr.explanation}")
        print(f"  置信度: {attr.confidence.value}")
        print()

    print("\n=== 文本报告 ===")
    print(engine.generate_report_text(attr_summary))