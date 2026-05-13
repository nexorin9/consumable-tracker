"""
规则配置管理模块
支持 YAML 配置文件定义不同耗材类别的检测阈值、支持默认规则和自定义规则
"""

import yaml
from pathlib import Path
from typing import List, Dict, Optional, Tuple

from src.models import DiscrepancyRule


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

    @staticmethod
    def get_rules_from_config(config_path: str = None) -> List[DiscrepancyRule]:
        """
        从配置文件获取规则，若文件不存在则返回默认规则

        Args:
            config_path: 配置文件路径

        Returns:
            规则列表
        """
        if config_path and Path(config_path).exists():
            return RulesConfigManager.load_rules_from_yaml(config_path)
        return RulesConfigManager.get_default_rules()


def create_rules_manager(config_path: str = None) -> RulesConfigManager:
    """
    便捷函数：创建规则配置管理器

    Args:
        config_path: 规则配置文件路径

    Returns:
        RulesConfigManager 实例
    """
    return RulesConfigManager()


if __name__ == "__main__":
    # 测试代码
    import sys

    # 获取默认规则
    default_rules = RulesConfigManager.get_default_rules()
    print(f"默认规则数量: {len(default_rules)}")

    for rule in default_rules:
        print(f"  - ID:{rule.id}, 分类:{rule.category or '全局'}, "
              f"绝对阈值:{rule.absolute_threshold}, "
              f"相对阈值:{rule.relative_threshold:.1%}, "
              f"警告比率:{rule.ratio_warning:.1%}, "
              f"严重比率:{rule.ratio_severe:.1%}")

    # 验证规则
    is_valid, errors = RulesConfigManager.validate_rules(default_rules)
    print(f"\n规则验证: {'通过' if is_valid else '失败'}")
    if errors:
        for err in errors:
            print(f"  - {err}")

    # 测试导出
    test_yaml = "test_rules.yaml"
    RulesConfigManager.save_rules_to_yaml(default_rules, test_yaml)
    print(f"\n已导出规则到 {test_yaml}")

    # 测试导入
    loaded_rules = RulesConfigManager.load_rules_from_yaml(test_yaml)
    print(f"从 {test_yaml} 加载了 {len(loaded_rules)} 条规则")

    # 清理测试文件
    import os
    if os.path.exists(test_yaml):
        os.remove(test_yaml)
        print(f"已清理测试文件 {test_yaml}")