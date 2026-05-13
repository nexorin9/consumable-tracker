"""
规则配置交互式CLI
提供 list-rules、add-rule、edit-rule、remove-rule 子命令
"""

import sys
import os
from typing import Optional, List

import typer
from rich.console import Console
from rich.table import Table
from rich.prompt import Prompt, Confirm
from rich import print as rprint

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.models import DiscrepancyRule
from src.rules_config import RulesConfigManager


# 创建 Typer 应用
rules_app = typer.Typer(
    name="rules",
    help="检测规则配置管理",
    add_completion=False,
)

console = Console()


@rules_app.command()
def list_rules(
    config: str = typer.Option(None, "--config", help="规则配置文件路径"),
    output: Optional[str] = typer.Option(None, "--output", help="导出到YAML文件"),
):
    """
    列出当前所有检测规则

    示例：
        consumable-tracker rules list
        consumable-tracker rules list --config my_rules.yaml
    """
    if config and os.path.exists(config):
        rules = RulesConfigManager.load_rules_from_yaml(config)
        console.print(f"[cyan]从配置文件加载规则: {config}[/cyan]")
    else:
        rules = RulesConfigManager.get_default_rules()
        console.print("[cyan]使用默认规则集[/cyan]")

    if not rules:
        console.print("[yellow]没有找到规则[/yellow]")
        return

    # 创建表格
    table = Table(title=f"检测规则列表 (共 {len(rules)} 条)")
    table.add_column("ID", style="cyan", width=4)
    table.add_column("分类", style="magenta")
    table.add_column("绝对阈值", justify="right")
    table.add_column("相对阈值", justify="right")
    table.add_column("警告比率", justify="right")
    table.add_column("严重比率", justify="right")
    table.add_column("状态", style="green")

    for rule in rules:
        table.add_row(
            str(rule.id),
            rule.category or "全局",
            f"{rule.absolute_threshold:.2f}",
            f"{rule.relative_threshold:.1%}",
            f"{rule.ratio_warning:.1%}",
            f"{rule.ratio_severe:.1%}",
            "启用" if rule.is_active else "禁用",
        )

    console.print(table)

    # 导出到YAML
    if output:
        RulesConfigManager.save_rules_to_yaml(rules, output)
        console.print(f"[green]✓ 已导出到 {output}[/green]")


@rules_app.command()
def add_rule(
    config: str = typer.Option("rules.yaml", "--config", help="规则配置文件路径"),
):
    """
    添加新的检测规则（交互式）

    示例：
        consumable-tracker rules add
    """
    console.print("\n[bold cyan]添加新检测规则[/bold cyan]\n")

    # 交互式输入
    rule_id = Prompt.ask("规则ID (留空自动生成)")
    category = Prompt.ask("耗材分类 (留空为全局规则)", default="")
    absolute_threshold = Prompt.ask("绝对偏差阈值", default="10")
    relative_threshold = Prompt.ask("相对偏差阈值 (0-1)", default="0.05")
    ratio_warning = Prompt.ask("警告比率 (0-1)", default="0.10")
    ratio_severe = Prompt.ask("严重比率 (0-1)", default="0.20")

    # 转换类型
    try:
        rule_id = int(rule_id) if rule_id else None
        absolute_threshold = float(absolute_threshold)
        relative_threshold = float(relative_threshold)
        ratio_warning = float(ratio_warning)
        ratio_severe = float(ratio_severe)
    except ValueError:
        console.print("[red]错误：数值格式不正确[/red]")
        raise typer.Exit(1)

    # 验证
    new_rule = DiscrepancyRule(
        id=rule_id,
        consumable_id=None,
        category=category if category else "",
        absolute_threshold=absolute_threshold,
        relative_threshold=relative_threshold,
        ratio_warning=ratio_warning,
        ratio_severe=ratio_severe,
        is_active=True,
    )

    is_valid, errors = RulesConfigManager.validate_rules([new_rule])
    if not is_valid:
        console.print("[red]规则验证失败:[/red]")
        for err in errors:
            console.print(f"  [red]✗ {err}[/red]")
        raise typer.Exit(1)

    # 加载或创建规则列表
    if os.path.exists(config):
        rules = RulesConfigManager.load_rules_from_yaml(config)
    else:
        rules = []

    # 检查ID是否重复
    if rule_id and any(r.id == rule_id for r in rules):
        console.print(f"[red]错误：规则ID {rule_id} 已存在[/red]")
        raise typer.Exit(1)

    # 自动生成ID
    if not new_rule.id:
        max_id = max([r.id for r in rules if r.id], default=0)
        new_rule.id = max_id + 1

    rules.append(new_rule)

    # 保存
    RulesConfigManager.save_rules_to_yaml(rules, config)
    console.print(f"[green]✓ 规则已添加 (ID: {new_rule.id})[/green]")
    console.print(f"[green]✓ 已保存到 {config}[/green]")


@rules_app.command()
def edit_rule(
    rule_id: int = typer.Argument(..., help="要编辑的规则ID"),
    config: str = typer.Option("rules.yaml", "--config", help="规则配置文件路径"),
):
    """
    编辑现有检测规则（交互式）

    示例：
        consumable-tracker rules edit 1
    """
    if not os.path.exists(config):
        console.print(f"[red]错误：配置文件 {config} 不存在[/red]")
        raise typer.Exit(1)

    rules = RulesConfigManager.load_rules_from_yaml(config)

    # 查找规则
    target_rule = None
    for rule in rules:
        if rule.id == rule_id:
            target_rule = rule
            break

    if not target_rule:
        console.print(f"[red]错误：未找到ID为 {rule_id} 的规则[/red]")
        raise typer.Exit(1)

    console.print(f"\n[bold cyan]编辑规则 ID:{rule_id}[/bold cyan]")
    console.print(f"当前值: 分类={target_rule.category or '全局'}, "
                  f"绝对阈值={target_rule.absolute_threshold}, "
                  f"相对阈值={target_rule.relative_threshold:.1%}\n")

    # 交互式输入（保留原值）
    category = Prompt.ask("耗材分类 (留空保持不变)", default=target_rule.category or "")
    absolute_threshold = Prompt.ask("绝对偏差阈值", default=str(target_rule.absolute_threshold))
    relative_threshold = Prompt.ask("相对偏差阈值 (0-1)", default=str(target_rule.relative_threshold))
    ratio_warning = Prompt.ask("警告比率 (0-1)", default=str(target_rule.ratio_warning))
    ratio_severe = Prompt.ask("严重比率 (0-1)", default=str(target_rule.ratio_severe))
    is_active = Confirm.ask("是否启用", default=target_rule.is_active)

    # 转换类型
    try:
        absolute_threshold = float(absolute_threshold)
        relative_threshold = float(relative_threshold)
        ratio_warning = float(ratio_warning)
        ratio_severe = float(ratio_severe)
    except ValueError:
        console.print("[red]错误：数值格式不正确[/red]")
        raise typer.Exit(1)

    # 更新规则
    target_rule.category = category if category else ""
    target_rule.absolute_threshold = absolute_threshold
    target_rule.relative_threshold = relative_threshold
    target_rule.ratio_warning = ratio_warning
    target_rule.ratio_severe = ratio_severe
    target_rule.is_active = is_active

    # 验证
    is_valid, errors = RulesConfigManager.validate_rules([target_rule])
    if not is_valid:
        console.print("[red]规则验证失败:[/red]")
        for err in errors:
            console.print(f"  [red]✗ {err}[/red]")
        raise typer.Exit(1)

    # 保存
    RulesConfigManager.save_rules_to_yaml(rules, config)
    console.print(f"[green]✓ 规则 ID:{rule_id} 已更新[/green]")
    console.print(f"[green]✓ 已保存到 {config}[/green]")


@rules_app.command()
def remove_rule(
    rule_id: int = typer.Argument(..., help="要删除的规则ID"),
    config: str = typer.Option("rules.yaml", "--config", help="规则配置文件路径"),
    force: bool = typer.Option(False, "--force", help="跳过确认"),
):
    """
    删除检测规则

    示例：
        consumable-tracker rules remove 1
        consumable-tracker rules remove 1 --force
    """
    if not os.path.exists(config):
        console.print(f"[red]错误：配置文件 {config} 不存在[/red]")
        raise typer.Exit(1)

    rules = RulesConfigManager.load_rules_from_yaml(config)

    # 查找规则
    target_rule = None
    for rule in rules:
        if rule.id == rule_id:
            target_rule = rule
            break

    if not target_rule:
        console.print(f"[red]错误：未找到ID为 {rule_id} 的规则[/red]")
        raise typer.Exit(1)

    # 确认删除
    if not force:
        if not Confirm.ask(f"确认删除规则 ID:{rule_id} (分类: {target_rule.category or '全局'})？"):
            console.print("[yellow]已取消[/yellow]")
            raise typer.Exit(0)

    # 删除
    rules.remove(target_rule)

    # 保存
    RulesConfigManager.save_rules_to_yaml(rules, config)
    console.print(f"[green]✓ 规则 ID:{rule_id} 已删除[/green]")


if __name__ == "__main__":
    rules_app()