"""
规则配置测试
测试规则配置管理器的加载、保存、验证功能
"""

import pytest
import os
import tempfile
from src.rules_config import RulesConfigManager
from src.models import DiscrepancyRule


class TestRulesConfigManager:
    """测试规则配置管理器"""

    def test_get_default_rules(self):
        """测试获取默认规则"""
        rules = RulesConfigManager.get_default_rules()

        assert len(rules) == 3

        # 通用规则
        default_rule = next(r for r in rules if r.category == "")
        assert default_rule.absolute_threshold == 10
        assert default_rule.relative_threshold == 0.05
        assert default_rule.ratio_warning == 0.10
        assert default_rule.ratio_severe == 0.20

        # 植入类规则
        implant_rule = next(r for r in rules if r.category == "implant")
        assert implant_rule.absolute_threshold == 5
        assert implant_rule.relative_threshold == 0.03

        # 一次性耗材规则
        disposable_rule = next(r for r in rules if r.category == "disposable")
        assert disposable_rule.absolute_threshold == 20
        assert disposable_rule.relative_threshold == 0.08

    def test_validate_rules_valid(self):
        """测试验证有效规则"""
        rules = RulesConfigManager.get_default_rules()
        is_valid, errors = RulesConfigManager.validate_rules(rules)

        assert is_valid is True
        assert len(errors) == 0

    def test_validate_rules_invalid_relative_threshold(self):
        """测试验证无效相对阈值"""
        rules = [
            DiscrepancyRule(id=1, relative_threshold=-0.1),  # 负数
        ]
        is_valid, errors = RulesConfigManager.validate_rules(rules)

        assert is_valid is False
        assert any("相对阈值" in e for e in errors)

    def test_validate_rules_invalid_ratio_warning(self):
        """测试验证无效警告比率"""
        rules = [
            DiscrepancyRule(id=1, ratio_warning=1.5),  # 超过1
        ]
        is_valid, errors = RulesConfigManager.validate_rules(rules)

        assert is_valid is False
        assert any("警告比率" in e for e in errors)

    def test_validate_rules_invalid_ratio_severe(self):
        """测试验证无效严重比率"""
        rules = [
            DiscrepancyRule(id=1, ratio_severe=-0.1),  # 负数
        ]
        is_valid, errors = RulesConfigManager.validate_rules(rules)

        assert is_valid is False
        assert any("严重比率" in e for e in errors)

    def test_validate_rules_ratio_order(self):
        """测试验证比率顺序"""
        rules = [
            DiscrepancyRule(id=1, ratio_warning=0.2, ratio_severe=0.1),  # severe < warning
        ]
        is_valid, errors = RulesConfigManager.validate_rules(rules)

        assert is_valid is False
        assert any("严重比率应大于等于警告比率" in e for e in errors)

    def test_validate_rules_equal_ratios(self):
        """测试验证相等的比率（有效）"""
        rules = [
            DiscrepancyRule(id=1, ratio_warning=0.1, ratio_severe=0.1),  # 相等
        ]
        is_valid, errors = RulesConfigManager.validate_rules(rules)

        assert is_valid is True
        assert len(errors) == 0

    def test_save_and_load_yaml(self, tmp_path):
        """测试YAML保存和加载"""
        rules = RulesConfigManager.get_default_rules()
        yaml_path = tmp_path / "rules.yaml"

        # 保存
        RulesConfigManager.save_rules_to_yaml(rules, str(yaml_path))
        assert yaml_path.exists()

        # 加载
        loaded_rules = RulesConfigManager.load_rules_from_yaml(str(yaml_path))
        assert len(loaded_rules) == len(rules)

        # 验证每个规则
        for original, loaded in zip(rules, loaded_rules):
            assert original.id == loaded.id
            assert original.category == loaded.category
            assert original.absolute_threshold == loaded.absolute_threshold
            assert original.relative_threshold == loaded.relative_threshold
            assert original.ratio_warning == loaded.ratio_warning
            assert original.ratio_severe == loaded.ratio_severe
            assert original.is_active == loaded.is_active

    def test_load_yaml_file_not_found(self):
        """测试加载不存在的YAML文件"""
        rules = RulesConfigManager.get_rules_from_config("/nonexistent/path.yaml")
        default_rules = RulesConfigManager.get_default_rules()

        assert len(rules) == len(default_rules)

    def test_load_yaml_file_exists(self, tmp_path):
        """测试加载存在的YAML文件"""
        yaml_path = tmp_path / "custom_rules.yaml"
        custom_rules = [
            DiscrepancyRule(id=10, category="test", absolute_threshold=100),
        ]
        RulesConfigManager.save_rules_to_yaml(custom_rules, str(yaml_path))

        rules = RulesConfigManager.get_rules_from_config(str(yaml_path))
        assert len(rules) == 1
        assert rules[0].id == 10

    def test_rule_fields_complete(self):
        """测试规则字段完整性"""
        rules = RulesConfigManager.get_default_rules()

        for rule in rules:
            assert rule.id is not None
            # category 可以为空字符串
            assert isinstance(rule.category, str)
            assert isinstance(rule.absolute_threshold, (int, float))
            assert isinstance(rule.relative_threshold, (int, float))
            assert isinstance(rule.ratio_warning, (int, float))
            assert isinstance(rule.ratio_severe, (int, float))
            assert isinstance(rule.is_active, bool)
