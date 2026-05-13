"""
不一致检测规则引擎
定义「允许偏差阈值」规则、检测三系统同一耗材在不同时段的消耗量差异、生成差异级别（正常/警告/严重）
"""

import yaml
from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Dict, Optional, Tuple, Any
from enum import Enum

from src.models import DiscrepancyRule, ConsumableMaster


class SeverityLevel(Enum):
    """差异级别枚举"""
    NORMAL = "normal"     # 正常
    WARNING = "warning"   # 警告
    SEVERE = "severe"    # 严重


@dataclass
class DiscrepancyResult:
    """单条不一致检测结果"""
    consumable_id: int
    consumable_name: str
    period_start: datetime
    period_end: datetime

    warehouse_quantity: float = 0
    department_quantity: float = 0
    his_quantity: float = 0

    absolute_diff_warehouse_his: float = 0
    absolute_diff_warehouse_dept: float = 0
    absolute_diff_dept_his: float = 0

    relative_diff_warehouse_his: float = 0
    relative_diff_warehouse_dept: float = 0
    relative_diff_dept_his: float = 0

    ratio_warehouse_vs_his: float = 0
    ratio_warehouse_vs_dept: float = 0
    ratio_dept_vs_his: float = 0

    severity: SeverityLevel = SeverityLevel.NORMAL

    # 具体触发的规则
    triggered_rules: List[str] = field(default_factory=list)

    # 基准值（用于计算相对偏差）
    baseline_quantity: float = 0

    def to_dict(self) -> dict:
        return {
            "consumable_id": self.consumable_id,
            "consumable_name": self.consumable_name,
            "period_start": self.period_start.isoformat() if self.period_start else None,
            "period_end": self.period_end.isoformat() if self.period_end else None,
            "warehouse_quantity": self.warehouse_quantity,
            "department_quantity": self.department_quantity,
            "his_quantity": self.his_quantity,
            "absolute_diff_warehouse_his": self.absolute_diff_warehouse_his,
            "absolute_diff_warehouse_dept": self.absolute_diff_warehouse_dept,
            "absolute_diff_dept_his": self.absolute_diff_dept_his,
            "relative_diff_warehouse_his": self.relative_diff_warehouse_his,
            "relative_diff_warehouse_dept": self.relative_diff_warehouse_dept,
            "relative_diff_dept_his": self.relative_diff_dept_his,
            "ratio_warehouse_vs_his": self.ratio_warehouse_vs_his,
            "ratio_warehouse_vs_dept": self.ratio_warehouse_vs_dept,
            "ratio_dept_vs_his": self.ratio_dept_vs_his,
            "severity": self.severity.value,
            "triggered_rules": self.triggered_rules,
            "baseline_quantity": self.baseline_quantity,
        }


@dataclass
class DiscrepancySummary:
    """不一致检测汇总"""
    total_periods: int = 0
    normal_count: int = 0
    warning_count: int = 0
    severe_count: int = 0

    max_absolute_diff: float = 0
    max_relative_diff: float = 0
    max_ratio: float = 0

    results: List[DiscrepancyResult] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "total_periods": self.total_periods,
            "normal_count": self.normal_count,
            "warning_count": self.warning_count,
            "severe_count": self.severe_count,
            "max_absolute_diff": self.max_absolute_diff,
            "max_relative_diff": self.max_relative_diff,
            "max_ratio": self.max_ratio,
            "results": [r.to_dict() for r in self.results],
        }

    def get_pass_rate(self) -> float:
        """获取正常率"""
        if self.total_periods == 0:
            return 0.0
        return self.normal_count / self.total_periods * 100

    def get_warning_rate(self) -> float:
        """获取警告率"""
        if self.total_periods == 0:
            return 0.0
        return self.warning_count / self.total_periods * 100

    def get_severe_rate(self) -> float:
        """获取严重率"""
        if self.total_periods == 0:
            return 0.0
        return self.severe_count / self.total_periods * 100


class DiscrepancyEngine:
    """不一致检测规则引擎"""

    def __init__(self, rules: List[DiscrepancyRule] = None):
        """
        初始化检测引擎

        Args:
            rules: 检测规则列表
        """
        self.rules = rules or []
        self._build_rule_lookup()

    def _build_rule_lookup(self):
        """构建规则查找表"""
        self._rules_by_consumable = {}
        self._rules_by_category = {}
        self._default_rule = None

        for rule in self.rules:
            if not rule.is_active:
                continue

            if rule.consumable_id is None and rule.category == "":
                self._default_rule = rule
            elif rule.consumable_id is not None:
                if rule.consumable_id not in self._rules_by_consumable:
                    self._rules_by_consumable[rule.consumable_id] = []
                self._rules_by_consumable[rule.consumable_id].append(rule)
            elif rule.category:
                if rule.category not in self._rules_by_category:
                    self._rules_by_category[rule.category] = []
                self._rules_by_category[rule.category].append(rule)

    def get_rule_for_consumable(self, consumable: ConsumableMaster) -> DiscrepancyRule:
        """获取耗材适用的规则"""
        # 先查耗材专用规则
        if consumable.id in self._rules_by_consumable:
            rules = self._rules_by_consumable[consumable.id]
            if rules:
                return rules[0]

        # 再查分类规则
        if consumable.category in self._rules_by_category:
            rules = self._rules_by_category[consumable.category]
            if rules:
                return rules[0]

        # 返回默认规则
        return self._default_rule or DiscrepancyRule()

    def check_absolute_diff(
        self,
        value1: float,
        value2: float,
        threshold: float
    ) -> Tuple[bool, float]:
        """
        绝对偏差检测

        Args:
            value1: 值1
            value2: 值2
            threshold: 绝对偏差阈值

        Returns:
            (是否超阈值, 绝对偏差值)
        """
        diff = abs(value1 - value2)
        return diff > threshold, diff

    def check_relative_diff(
        self,
        value1: float,
        value2: float,
        threshold: float,
        baseline: float = None
    ) -> Tuple[bool, float]:
        """
        相对偏差检测

        Args:
            value1: 值1
            value2: 值2
            threshold: 相对偏差阈值（0-1之间的小数，如0.05表示5%）
            baseline: 基准值，默认使用 value1

        Returns:
            (是否超阈值, 相对偏差值)
        """
        if baseline is None:
            baseline = value1

        if baseline == 0:
            # 基准为0时，使用绝对偏差
            diff = abs(value1 - value2)
            return diff > threshold, diff

        diff = abs(value1 - value2) / baseline
        return diff > threshold, diff

    def check_ratio(
        self,
        numerator: float,
        denominator: float,
        warning_threshold: float = 0.10,
        severe_threshold: float = 0.20
    ) -> Tuple[str, float]:
        """
        比率检测

        Args:
            numerator: 分子
            denominator: 分母
            warning_threshold: 警告阈值
            severe_threshold: 严重阈值

        Returns:
            (级别: 'normal'/'warning'/'severe', 比率值)
        """
        if denominator == 0:
            if numerator == 0:
                return "normal", 0.0
            return "severe", float('inf')

        ratio = abs(numerator - denominator) / denominator

        if ratio >= severe_threshold:
            return "severe", ratio
        elif ratio >= warning_threshold:
            return "warning", ratio
        else:
            return "normal", ratio

    def classify_severity(
        self,
        absolute_diff: float,
        relative_diff: float,
        ratio: float,
        rule: DiscrepancyRule
    ) -> SeverityLevel:
        """
        综合差异级别分类

        Args:
            absolute_diff: 绝对偏差
            relative_diff: 相对偏差
            ratio: 比率
            rule: 适用的检测规则

        Returns:
            差异级别
        """
        # 严重阈值判断
        if (
            absolute_diff > rule.absolute_threshold * 2 or
            relative_diff > rule.relative_threshold * 2 or
            ratio > rule.ratio_severe * 2
        ):
            return SeverityLevel.SEVERE

        # 警告阈值判断
        if (
            absolute_diff > rule.absolute_threshold or
            relative_diff > rule.relative_threshold or
            ratio > rule.ratio_warning
        ):
            return SeverityLevel.WARNING

        return SeverityLevel.NORMAL

    def detect_discrepancy(
        self,
        consumable: ConsumableMaster,
        warehouse_qty: float,
        department_qty: float,
        his_qty: float,
        period_start: datetime,
        period_end: datetime
    ) -> DiscrepancyResult:
        """
        检测单个耗材在单个时段的不一致

        Args:
            consumable: 耗材主数据
            warehouse_qty: 库房系统消耗量
            department_qty: 护理站申领消耗量
            his_qty: HIS计费消耗量
            period_start: 时段开始
            period_end: 时段结束

        Returns:
            不一致检测结果
        """
        result = DiscrepancyResult(
            consumable_id=consumable.id or 0,
            consumable_name=consumable.name,
            period_start=period_start,
            period_end=period_end,
            warehouse_quantity=warehouse_qty,
            department_quantity=department_qty,
            his_quantity=his_qty,
        )

        # 获取适用的规则
        rule = self.get_rule_for_consumable(consumable)

        # 计算绝对偏差
        result.absolute_diff_warehouse_his, _ = self.check_absolute_diff(
            warehouse_qty, his_qty, rule.absolute_threshold
        )
        result.absolute_diff_warehouse_dept, _ = self.check_absolute_diff(
            warehouse_qty, department_qty, rule.absolute_threshold
        )
        result.absolute_diff_dept_his, _ = self.check_absolute_diff(
            department_qty, his_qty, rule.absolute_threshold
        )

        # 确定基准值（三系统数量的最大值）
        max_qty = max(warehouse_qty, department_qty, his_qty)
        result.baseline_quantity = max_qty if max_qty > 0 else max(warehouse_qty, department_qty, his_qty)

        # 计算相对偏差
        if result.baseline_quantity > 0:
            result.relative_diff_warehouse_his = abs(warehouse_qty - his_qty) / result.baseline_quantity
            result.relative_diff_warehouse_dept = abs(warehouse_qty - department_qty) / result.baseline_quantity
            result.relative_diff_dept_his = abs(department_qty - his_qty) / result.baseline_quantity
        else:
            result.relative_diff_warehouse_his = 0
            result.relative_diff_warehouse_dept = 0
            result.relative_diff_dept_his = 0

        # 计算比率
        _, result.ratio_warehouse_vs_his = self.check_ratio(
            warehouse_qty, his_qty, rule.ratio_warning, rule.ratio_severe
        )
        _, result.ratio_warehouse_vs_dept = self.check_ratio(
            warehouse_qty, department_qty, rule.ratio_warning, rule.ratio_severe
        )
        _, result.ratio_dept_vs_his = self.check_ratio(
            department_qty, his_qty, rule.ratio_warning, rule.ratio_severe
        )

        # 综合分类级别
        max_abs_diff = max(
            abs(warehouse_qty - his_qty),
            abs(warehouse_qty - department_qty),
            abs(department_qty - his_qty)
        )
        max_rel_diff = max(
            result.relative_diff_warehouse_his,
            result.relative_diff_warehouse_dept,
            result.relative_diff_dept_his
        )
        max_ratio = max(
            result.ratio_warehouse_vs_his,
            result.ratio_warehouse_vs_dept,
            result.ratio_dept_vs_his
        )

        result.severity = self.classify_severity(
            max_abs_diff, max_rel_diff, max_ratio, rule
        )

        # 记录触发的规则
        if result.severity != SeverityLevel.NORMAL:
            triggered = []
            if max_abs_diff > rule.absolute_threshold:
                triggered.append(f"绝对偏差超阈值({rule.absolute_threshold})")
            if max_rel_diff > rule.relative_threshold:
                triggered.append(f"相对偏差超阈值({rule.relative_threshold:.1%})")
            if max_ratio > rule.ratio_warning:
                if max_ratio > rule.ratio_severe:
                    triggered.append(f"比率严重超标({max_ratio:.1%})")
                else:
                    triggered.append(f"比率警告({max_ratio:.1%})")
            result.triggered_rules = triggered

        return result

    def detect_all(
        self,
        consumables: List[ConsumableMaster],
        aligned_data: List[Dict]
    ) -> DiscrepancySummary:
        """
        检测所有耗材的所有时段

        Args:
            consumables: 耗材主数据列表
            aligned_data: 对齐后的数据列表，每个元素包含:
                - consumable_id: 耗材ID
                - period_start: 时段开始
                - period_end: 时段结束
                - warehouse_quantity: 库房数量
                - department_quantity: 申领数量
                - his_quantity: HIS数量

        Returns:
            不一致检测汇总
        """
        summary = DiscrepancySummary()

        for item in aligned_data:
            # 查找耗材
            consumable = None
            for c in consumables:
                if c.id == item.get("consumable_id"):
                    consumable = c
                    break

            if consumable is None:
                continue

            result = self.detect_discrepancy(
                consumable=consumable,
                warehouse_qty=item.get("warehouse_quantity", 0),
                department_qty=item.get("department_quantity", 0),
                his_qty=item.get("his_quantity", 0),
                period_start=item.get("period_start"),
                period_end=item.get("period_end"),
            )

            summary.results.append(result)
            summary.total_periods += 1

            if result.severity == SeverityLevel.NORMAL:
                summary.normal_count += 1
            elif result.severity == SeverityLevel.WARNING:
                summary.warning_count += 1
            else:
                summary.severe_count += 1

            # 更新最大值
            max_abs = max(
                abs(result.warehouse_quantity - result.his_quantity),
                abs(result.warehouse_quantity - result.department_quantity),
                abs(result.department_quantity - result.his_quantity)
            )
            if max_abs > summary.max_absolute_diff:
                summary.max_absolute_diff = max_abs

            max_rel = max(
                result.relative_diff_warehouse_his,
                result.relative_diff_warehouse_dept,
                result.relative_diff_dept_his
            )
            if max_rel > summary.max_relative_diff:
                summary.max_relative_diff = max_rel

            max_ratio = max(
                result.ratio_warehouse_vs_his,
                result.ratio_warehouse_vs_dept,
                result.ratio_dept_vs_his
            )
            if max_ratio > summary.max_ratio:
                summary.max_ratio = max_ratio

        return summary


class RulesConfigManager:
    """检测规则配置管理器"""

    @staticmethod
    def load_rules_from_yaml(file_path: str) -> List[DiscrepancyRule]:
        """
        从 YAML 文件加载规则

        Args:
            file_path: YAML 配置文件路径

        Returns:
            规则列表
        """
        with open(file_path, 'r', encoding='utf-8') as f:
            data = yaml.safe_load(f)

        rules = []
        for item in data.get('rules', []):
            rule = DiscrepancyRule(
                id=item.get('id'),
                consumable_id=item.get('consumable_id'),
                category=item.get('category', ''),
                absolute_threshold=item.get('absolute_threshold', 0),
                relative_threshold=item.get('relative_threshold', 0.05),
                ratio_warning=item.get('ratio_warning', 0.10),
                ratio_severe=item.get('ratio_severe', 0.20),
                is_active=item.get('is_active', True),
            )
            rules.append(rule)

        return rules

    @staticmethod
    def save_rules_to_yaml(rules: List[DiscrepancyRule], file_path: str):
        """
        保存规则到 YAML 文件

        Args:
            rules: 规则列表
            file_path: 输出文件路径
        """
        data = {
            'rules': []
        }

        for rule in rules:
            item = {
                'id': rule.id,
                'consumable_id': rule.consumable_id,
                'category': rule.category,
                'absolute_threshold': rule.absolute_threshold,
                'relative_threshold': rule.relative_threshold,
                'ratio_warning': rule.ratio_warning,
                'ratio_severe': rule.ratio_severe,
                'is_active': rule.is_active,
            }
            data['rules'].append(item)

        with open(file_path, 'w', encoding='utf-8') as f:
            yaml.dump(data, f, allow_unicode=True, default_flow_style=False)

    @staticmethod
    def get_default_rules() -> List[DiscrepancyRule]:
        """
        获取默认规则集

        Returns:
            默认规则列表
        """
        return [
            DiscrepancyRule(
                id=1,
                consumable_id=None,
                category="",
                absolute_threshold=10,  # 默认绝对偏差阈值
                relative_threshold=0.05,  # 默认相对偏差阈值 5%
                ratio_warning=0.10,  # 警告比率 10%
                ratio_severe=0.20,  # 严重比率 20%
                is_active=True,
            ),
            # 植入类耗材更严格
            DiscrepancyRule(
                id=2,
                consumable_id=None,
                category="implant",
                absolute_threshold=5,
                relative_threshold=0.03,  # 3%
                ratio_warning=0.08,
                ratio_severe=0.15,
                is_active=True,
            ),
            # 一次性耗材宽松一些
            DiscrepancyRule(
                id=3,
                consumable_id=None,
                category="disposable",
                absolute_threshold=20,
                relative_threshold=0.08,
                ratio_warning=0.15,
                ratio_severe=0.25,
                is_active=True,
            ),
        ]

    @staticmethod
    def validate_rules(rules: List[DiscrepancyRule]) -> Tuple[bool, List[str]]:
        """
        验证规则配置合法性

        Args:
            rules: 规则列表

        Returns:
            (是否合法, 错误信息列表)
        """
        errors = []

        for rule in rules:
            if rule.relative_threshold < 0 or rule.relative_threshold > 1:
                errors.append(f"规则 {rule.id}: 相对阈值应在 0-1 之间")

            if rule.ratio_warning < 0 or rule.ratio_warning > 1:
                errors.append(f"规则 {rule.id}: 警告比率应在 0-1 之间")

            if rule.ratio_severe < 0 or rule.ratio_severe > 1:
                errors.append(f"规则 {rule.id}: 严重比率应在 0-1 之间")

            if rule.ratio_severe < rule.ratio_warning:
                errors.append(f"规则 {rule.id}: 严重比率应大于等于警告比率")

        return len(errors) == 0, errors


def create_discrepancy_engine(config_path: str = None) -> DiscrepancyEngine:
    """
    便捷函数：创建检测引擎

    Args:
        config_path: 规则配置文件路径

    Returns:
        DiscrepancyEngine 实例
    """
    if config_path:
        rules = RulesConfigManager.load_rules_from_yaml(config_path)
    else:
        rules = RulesConfigManager.get_default_rules()

    return DiscrepancyEngine(rules=rules)


if __name__ == "__main__":
    # 测试代码
    from datetime import datetime

    # 创建测试耗材
    consumable = ConsumableMaster(
        id=1,
        hospital_code="HC001",
        name="一次性注射器",
        spec="5ml",
        unit="支",
        category="disposable",
        default_threshold=0.05
    )

    # 创建检测引擎
    rules = RulesConfigManager.get_default_rules()
    engine = DiscrepancyEngine(rules=rules)

    # 测试检测
    result = engine.detect_discrepancy(
        consumable=consumable,
        warehouse_qty=100,
        department_qty=90,
        his_qty=95,
        period_start=datetime(2026, 1, 1),
        period_end=datetime(2026, 1, 1, 23, 59, 59),
    )

    print("=== 不一致检测结果 ===")
    print(f"耗材: {result.consumable_name}")
    print(f"库房: {result.warehouse_quantity}, 申领: {result.department_quantity}, HIS: {result.his_quantity}")
    print(f"级别: {result.severity.value}")
    print(f"相对偏差(库房 vs HIS): {result.relative_diff_warehouse_his:.2%}")
    print(f"相对偏差(库房 vs 申领): {result.relative_diff_warehouse_dept:.2%}")
    print(f"相对偏差(申领 vs HIS): {result.relative_diff_dept_his:.2%}")
    print(f"触发规则: {result.triggered_rules}")

    # 测试 YAML 导出
    print("\n=== 测试 YAML 配置 ===")
    default_rules = RulesConfigManager.get_default_rules()
    RulesConfigManager.save_rules_to_yaml(default_rules, "test_rules.yaml")
    print("默认规则已导出到 test_rules.yaml")

    # 验证规则
    is_valid, errors = RulesConfigManager.validate_rules(default_rules)
    print(f"规则验证: {'通过' if is_valid else '失败'}")
    if errors:
        for err in errors:
            print(f"  - {err}")