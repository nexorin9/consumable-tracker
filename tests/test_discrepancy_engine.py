"""
不一致检测引擎测试
测试不一致检测规则引擎的检测、分类、阈值判断功能
"""

import pytest
from datetime import datetime
from src.discrepancy_engine import (
    DiscrepancyEngine,
    DiscrepancyResult,
    DiscrepancySummary,
    SeverityLevel,
    RulesConfigManager,
    create_discrepancy_engine,
)
from src.models import DiscrepancyRule, ConsumableMaster


class TestSeverityLevel:
    """测试差异级别枚举"""

    def test_severity_values(self):
        """测试差异级别值"""
        assert SeverityLevel.NORMAL.value == "normal"
        assert SeverityLevel.WARNING.value == "warning"
        assert SeverityLevel.SEVERE.value == "severe"


class TestDiscrepancyResult:
    """测试不一致检测结果"""

    def test_create_discrepancy_result(self):
        """测试创建检测结果"""
        result = DiscrepancyResult(
            consumable_id=1,
            consumable_name="一次性注射器",
            period_start=datetime(2026, 1, 1),
            period_end=datetime(2026, 1, 1),
            warehouse_quantity=100,
            department_quantity=90,
            his_quantity=95,
            severity=SeverityLevel.NORMAL,
        )

        assert result.consumable_id == 1
        assert result.severity == SeverityLevel.NORMAL

    def test_to_dict(self):
        """测试转换为字典"""
        result = DiscrepancyResult(
            consumable_id=1,
            consumable_name="测试",
            period_start=datetime(2026, 1, 1),
            period_end=datetime(2026, 1, 1),
            warehouse_quantity=100,
        )
        data = result.to_dict()

        assert data["consumable_id"] == 1
        assert data["severity"] == "normal"


class TestDiscrepancySummary:
    """测试不一致检测汇总"""

    def test_get_pass_rate(self):
        """测试正常率计算"""
        summary = DiscrepancySummary(
            total_periods=100,
            normal_count=80,
            warning_count=15,
            severe_count=5,
        )

        assert summary.get_pass_rate() == 80.0

    def test_get_warning_rate(self):
        """测试警告率计算"""
        summary = DiscrepancySummary(
            total_periods=100,
            normal_count=80,
            warning_count=15,
            severe_count=5,
        )

        assert summary.get_warning_rate() == 15.0

    def test_get_severe_rate(self):
        """测试严重率计算"""
        summary = DiscrepancySummary(
            total_periods=100,
            normal_count=80,
            warning_count=15,
            severe_count=5,
        )

        assert summary.get_severe_rate() == 5.0

    def test_zero_periods(self):
        """测试零时段处理"""
        summary = DiscrepancySummary(total_periods=0)

        assert summary.get_pass_rate() == 0.0
        assert summary.get_warning_rate() == 0.0
        assert summary.get_severe_rate() == 0.0


class TestDiscrepancyEngine:
    """测试不一致检测规则引擎"""

    @pytest.fixture
    def engine(self):
        """创建检测引擎"""
        rules = RulesConfigManager.get_default_rules()
        return DiscrepancyEngine(rules=rules)

    @pytest.fixture
    def consumable(self):
        """创建测试耗材"""
        return ConsumableMaster(
            id=1,
            hospital_code="HC001",
            name="一次性注射器",
            category="disposable",
            default_threshold=0.05,
        )

    def test_check_absolute_diff_within_threshold(self, engine):
        """测试绝对偏差检测 - 阈值内"""
        is_exceeded, diff = engine.check_absolute_diff(100, 105, threshold=10)

        assert is_exceeded is False
        assert diff == 5

    def test_check_absolute_diff_exceeds_threshold(self, engine):
        """测试绝对偏差检测 - 超阈值"""
        is_exceeded, diff = engine.check_absolute_diff(100, 115, threshold=10)

        assert is_exceeded is True
        assert diff == 15

    def test_check_relative_diff_within_threshold(self, engine):
        """测试相对偏差检测 - 阈值内"""
        is_exceeded, diff = engine.check_relative_diff(100, 103, threshold=0.05)

        assert is_exceeded is False
        assert abs(diff - 0.03) < 0.001

    def test_check_relative_diff_exceeds_threshold(self, engine):
        """测试相对偏差检测 - 超阈值"""
        is_exceeded, diff = engine.check_relative_diff(100, 110, threshold=0.05)

        assert is_exceeded is True
        assert abs(diff - 0.1) < 0.001

    def test_check_relative_diff_with_baseline(self, engine):
        """测试相对偏差检测 - 指定基准"""
        is_exceeded, diff = engine.check_relative_diff(50, 60, threshold=0.2, baseline=100)

        assert is_exceeded is False
        assert abs(diff - 0.1) < 0.001

    def test_check_relative_diff_zero_baseline(self, engine):
        """测试相对偏差检测 - 零基准"""
        is_exceeded, diff = engine.check_relative_diff(0, 5, threshold=3)

        assert is_exceeded is True  # 使用绝对偏差, |0-5|=5 > 3
        assert diff == 5

    def test_check_ratio_normal(self, engine):
        """测试比率检测 - 正常"""
        level, ratio = engine.check_ratio(100, 100, warning_threshold=0.1, severe_threshold=0.2)

        assert level == "normal"
        assert ratio == 0.0

    def test_check_ratio_warning(self, engine):
        """测试比率检测 - 警告"""
        # |115-100|/100 = 0.15, warning=0.1 <= 0.15 < severe=0.2 -> warning
        level, ratio = engine.check_ratio(115, 100, warning_threshold=0.1, severe_threshold=0.2)

        assert level == "warning"
        assert abs(ratio - 0.15) < 0.001

    def test_check_ratio_severe(self, engine):
        """测试比率检测 - 严重"""
        level, ratio = engine.check_ratio(130, 100, warning_threshold=0.1, severe_threshold=0.2)

        assert level == "severe"
        assert abs(ratio - 0.3) < 0.001

    def test_check_ratio_zero_denominator(self, engine):
        """测试比率检测 - 零分母"""
        # 分子也为0
        level, ratio = engine.check_ratio(0, 0)
        assert level == "normal"
        assert ratio == 0.0

        # 分子不为0
        level, ratio = engine.check_ratio(10, 0)
        assert level == "severe"

    def test_classify_severity_normal(self, engine):
        """测试严重级别分类 - 正常"""
        rule = DiscrepancyRule(
            absolute_threshold=10,
            relative_threshold=0.05,
            ratio_warning=0.1,
            ratio_severe=0.2,
        )

        severity = engine.classify_severity(
            absolute_diff=5,
            relative_diff=0.02,
            ratio=0.05,
            rule=rule,
        )

        assert severity == SeverityLevel.NORMAL

    def test_classify_severity_warning(self, engine):
        """测试严重级别分类 - 警告"""
        rule = DiscrepancyRule(
            absolute_threshold=10,
            relative_threshold=0.05,
            ratio_warning=0.1,
            ratio_severe=0.2,
        )

        severity = engine.classify_severity(
            absolute_diff=15,
            relative_diff=0.03,
            ratio=0.05,
            rule=rule,
        )

        assert severity == SeverityLevel.WARNING

    def test_classify_severity_severe(self, engine):
        """测试严重级别分类 - 严重"""
        rule = DiscrepancyRule(
            absolute_threshold=10,
            relative_threshold=0.05,
            ratio_warning=0.1,
            ratio_severe=0.2,
        )

        severity = engine.classify_severity(
            absolute_diff=30,
            relative_diff=0.15,
            ratio=0.3,
            rule=rule,
        )

        assert severity == SeverityLevel.SEVERE

    def test_detect_discrepancy_normal(self, engine, consumable):
        """测试检测不一致 - 正常"""
        result = engine.detect_discrepancy(
            consumable=consumable,
            warehouse_qty=100,
            department_qty=98,
            his_qty=97,
            period_start=datetime(2026, 1, 1),
            period_end=datetime(2026, 1, 1),
        )

        assert result.severity == SeverityLevel.NORMAL
        assert len(result.triggered_rules) == 0

    def test_detect_discrepancy_warning(self, engine, consumable):
        """测试检测不一致 - 警告"""
        result = engine.detect_discrepancy(
            consumable=consumable,
            warehouse_qty=100,
            department_qty=86,  # 14% 差异，disposable阈值8%
            his_qty=95,
            period_start=datetime(2026, 1, 1),
            period_end=datetime(2026, 1, 1),
        )

        # disposable 类别阈值较宽松，14%差异超过8%阈值，触发警告
        assert result.severity in [SeverityLevel.WARNING, SeverityLevel.SEVERE]

    def test_detect_discrepancy_implant_strict(self):
        """测试检测不一致 - 植入类更严格"""
        rules = RulesConfigManager.get_default_rules()
        engine = DiscrepancyEngine(rules=rules)

        implant_consumable = ConsumableMaster(
            id=2,
            hospital_code="HC002",
            name="心脏支架",
            category="implant",  # 植入类，更严格
        )

        result = engine.detect_discrepancy(
            consumable=implant_consumable,
            warehouse_qty=100,
            department_qty=80,
            his_qty=95,
            period_start=datetime(2026, 1, 1),
            period_end=datetime(2026, 1, 1),
        )

        # 植入类阈值更严格，应该触发警告或严重
        assert result.severity in [SeverityLevel.WARNING, SeverityLevel.SEVERE]

    def test_detect_all(self, engine):
        """测试批量检测"""
        consumables = [
            ConsumableMaster(id=1, hospital_code="HC001", name="耗材1", category="disposable"),
            ConsumableMaster(id=2, hospital_code="HC002", name="耗材2", category="disposable"),
        ]

        aligned_data = [
            {
                "consumable_id": 1,
                "period_start": datetime(2026, 1, 1),
                "period_end": datetime(2026, 1, 1),
                "warehouse_quantity": 100,
                "department_quantity": 98,
                "his_quantity": 97,
            },
            {
                "consumable_id": 2,
                "period_start": datetime(2026, 1, 1),
                "period_end": datetime(2026, 1, 1),
                "warehouse_quantity": 100,
                "department_quantity": 50,  # 差异较大
                "his_quantity": 48,
            },
        ]

        summary = engine.detect_all(consumables, aligned_data)

        assert summary.total_periods == 2
        assert len(summary.results) == 2
        assert summary.max_absolute_diff > 0

    def test_get_rule_for_consumable_specific(self, engine):
        """测试获取耗材专用规则"""
        consumable = ConsumableMaster(id=1, category="disposable")

        rule = engine.get_rule_for_consumable(consumable)
        assert rule is not None

    def test_get_rule_for_consumable_default(self, engine):
        """测试获取默认规则"""
        consumable = ConsumableMaster(id=999, category="nonexistent")

        rule = engine.get_rule_for_consumable(consumable)
        assert rule is not None  # 返回默认规则


class TestRulesConfigManager:
    """测试规则配置管理器"""

    def test_get_default_rules(self):
        """测试获取默认规则"""
        rules = RulesConfigManager.get_default_rules()

        assert len(rules) == 3
        assert any(r.category == "" for r in rules)  # 通用规则
        assert any(r.category == "implant" for r in rules)
        assert any(r.category == "disposable" for r in rules)

    def test_validate_rules_valid(self):
        """测试验证规则 - 有效"""
        rules = RulesConfigManager.get_default_rules()
        is_valid, errors = RulesConfigManager.validate_rules(rules)

        assert is_valid is True
        assert len(errors) == 0

    def test_validate_rules_invalid_relative(self):
        """测试验证规则 - 无效相对阈值"""
        rules = [
            DiscrepancyRule(id=1, relative_threshold=1.5),  # > 1
        ]
        is_valid, errors = RulesConfigManager.validate_rules(rules)

        assert is_valid is False
        assert len(errors) > 0

    def test_validate_rules_invalid_ratio_order(self):
        """测试验证规则 - 无效比率顺序"""
        rules = [
            DiscrepancyRule(id=1, ratio_warning=0.2, ratio_severe=0.1),  # severe < warning
        ]
        is_valid, errors = RulesConfigManager.validate_rules(rules)

        assert is_valid is False
        assert any("严重比率应大于等于警告比率" in e for e in errors)

    def test_load_and_save_yaml(self, tmp_path):
        """测试YAML加载和保存"""
        rules = RulesConfigManager.get_default_rules()
        yaml_path = tmp_path / "test_rules.yaml"

        # 保存
        RulesConfigManager.save_rules_to_yaml(rules, str(yaml_path))
        assert yaml_path.exists()

        # 加载
        loaded_rules = RulesConfigManager.load_rules_from_yaml(str(yaml_path))
        assert len(loaded_rules) == len(rules)
        assert loaded_rules[0].id == rules[0].id

    def test_create_discrepancy_engine(self):
        """测试便捷函数创建检测引擎"""
        engine = create_discrepancy_engine()

        assert isinstance(engine, DiscrepancyEngine)
        assert len(engine.rules) > 0
