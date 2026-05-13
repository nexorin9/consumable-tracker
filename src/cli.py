"""
耗材三系统一致性检测器 - 主程序入口
整合所有CLI子命令：check、report、proof、master-data
"""

import sys
import os
import csv
from datetime import datetime
from pathlib import Path
from typing import Optional, List

import typer
import pandas as pd
from rich.console import Console
from rich.table import Table
from rich.prompt import Prompt, Confirm
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn
from rich import print as rprint

# 添加 src 目录到路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__)))

from models import DatabaseManager, ConsumableMaster

# 创建主 Typer 应用
app = typer.Typer(
    name="耗材三系统一致性检测器",
    help="院内耗材主数据对照表，自动比对库房系统、护理站申领系统、HIS计费系统中同一耗材的消耗量",
    add_completion=False,
)

# 主数据管理子应用
master_data_app = typer.Typer(
    name="master-data",
    help="耗材主数据管理",
    add_completion=False,
)

# 规则配置管理子应用
rules_app = typer.Typer(
    name="rules",
    help="检测规则配置管理",
    add_completion=False,
)

console = Console()


def get_db(db_path: str = "consumables.db") -> DatabaseManager:
    """获取数据库连接"""
    db = DatabaseManager(db_path)
    db.connect()
    return db


# ============================================================
# 主命令：check - 执行检测
# ============================================================
@app.command()
def check(
    db_path: str = typer.Option("consumables.db", "--db", help="数据库路径"),
    master_csv: str = typer.Option(None, "--master-csv", help="耗材主数据CSV文件（可选）"),
    warehouse_csv: str = typer.Option(..., "--warehouse-csv", help="库房系统数据CSV文件"),
    department_csv: str = typer.Option(..., "--department-csv", help="护理站申领系统CSV文件"),
    his_csv: str = typer.Option(..., "--his-csv", help="HIS计费系统CSV文件"),
    rules_config: str = typer.Option(None, "--rules-config", help="检测规则YAML配置文件"),
    output_html: str = typer.Option("report.html", "--output", help="输出HTML报告路径"),
    period_start: str = typer.Option(None, "--period-start", help="检测时段开始 (YYYY-MM-DD)"),
    period_end: str = typer.Option(None, "--period-end", help="检测时段结束 (YYYY-MM-DD)"),
    alignment_mode: str = typer.Option("date", "--alignment-mode", help="对齐模式: date/month"),
    incremental: bool = typer.Option(False, "--incremental", help="启用增量检测模式"),
):
    """
    执行三系统耗材消耗一致性检测

    示例：
        consumable-tracker check --warehouse-csv data/warehouse.csv --department-csv data/dept.csv --his-csv data/his.csv
        consumable-tracker check --warehouse-csv data/warehouse.csv --department-csv data/dept.csv --his-csv data/his.csv --incremental
    """
    from src.alignment_engine import AlignmentEngine, AlignmentConfig, AlignmentMode
    from src.discrepancy_engine import DiscrepancyEngine, RulesConfigManager
    from src.report_generator import ReportGenerator
    from src.adapters.warehouse_adapter import WarehouseAdapter
    from src.adapters.department_adapter import DepartmentAdapter
    from src.adapters.his_adapter import HisAdapter

    console.print("\n[bold cyan]耗材三系统一致性检测[/bold cyan]")
    console.print(f"  库房数据: {warehouse_csv}")
    console.print(f"  申领数据: {department_csv}")
    console.print(f"  HIS数据: {his_csv}\n")

    # 初始化数据库
    db = get_db(db_path)

    try:
        # Step 1: 加载/导入主数据
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console,
        ) as progress:
            task = progress.add_task("加载耗材主数据...", total=None)

            if master_csv and os.path.exists(master_csv):
                # 从CSV导入主数据
                df = pd.read_csv(master_csv, dtype=str)
                df = df.fillna("")
                for _, row in df.iterrows():
                    consumable = ConsumableMaster(
                        hospital_code=str(row.get("hospital_code", "")).strip(),
                        warehouse_code=str(row.get("warehouse_code", "")).strip(),
                        billing_code=str(row.get("billing_code", "")).strip(),
                        department_code=str(row.get("department_code", "")).strip(),
                        name=str(row.get("name", "")).strip(),
                        spec=str(row.get("spec", "")).strip(),
                        unit=str(row.get("unit", "")).strip(),
                        category=str(row.get("category", "disposable")).strip(),
                    )
                    existing = db.get_consumable_by_hospital_code(consumable.hospital_code)
                    if not existing:
                        db.save_consumable(consumable)

            consumables = db.get_all_consumables()
            progress.update(task, completed=True)

        if not consumables:
            console.print("[red]错误：没有找到耗材主数据，请先导入主数据[/red]")
            raise typer.Exit(1)

        console.print(f"[green]✓ 已加载 {len(consumables)} 条耗材主数据[/green]\n")

        # Step 2: 解析各系统数据
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            console=console,
        ) as progress:
            task = progress.add_task("解析数据文件...", total=3)

            warehouse_adapter = WarehouseAdapter()
            try:
                warehouse_records = warehouse_adapter.parse_warehouse_csv(warehouse_csv)
                progress.advance(task)
                console.print(f"  [green]✓[/green] 库房数据: {len(warehouse_records)} 条")
            except Exception as e:
                console.print(f"  [red]✗[/red] 库房数据解析失败: {e}")
                warehouse_records = []

            dept_adapter = DepartmentAdapter()
            try:
                department_records = dept_adapter.parse_department_csv(department_csv)
                progress.advance(task)
                console.print(f"  [green]✓[/green] 申领数据: {len(department_records)} 条")
            except Exception as e:
                console.print(f"  [red]✗[/red] 申领数据解析失败: {e}")
                department_records = []

            his_adapter = HisAdapter()
            try:
                his_records = his_adapter.parse_his_csv(his_csv)
                progress.advance(task)
                console.print(f"  [green]✓[/green] HIS数据: {len(his_records)} 条")
            except Exception as e:
                console.print(f"  [red]✗[/red] HIS数据解析失败: {e}")
                his_records = []

        # Step 3: 时段对齐（支持增量模式）
        if incremental:
            from src.incremental_checker import IncrementalChecker, CheckpointManager

            console.print("[bold]启用增量检测模式...[/bold]")
            checkpoint_manager = CheckpointManager()
            checker = IncrementalChecker(checkpoint_manager)

            # 运行增量检测
            incremental_result = checker.run_incremental_check(
                warehouse_records,
                department_records,
                his_records,
                alignment_mode=alignment_mode,
            )

            # 输出变化摘要
            changes = incremental_result["changes"]
            console.print(f"[cyan]数据变化摘要:[/cyan]")
            console.print(f"  库房: 新增={changes['warehouse']['added']}, 删除={changes['warehouse']['removed']}, 修改={changes['warehouse']['modified']}")
            console.print(f"  申领: 新增={changes['department']['added']}, 删除={changes['department']['removed']}, 修改={changes['department']['modified']}")
            console.print(f"  HIS: 新增={changes['his']['added']}, 删除={changes['his']['removed']}, 修改={changes['his']['modified']}")

            alignment_result = incremental_result["alignment_result"]

            # 保存新的检测点
            new_checkpoint = incremental_result["new_checkpoint"]
            if new_checkpoint:
                checkpoint_path = checkpoint_manager.save_checkpoint(new_checkpoint)
                console.print(f"[green]✓ 检测点已保存: {checkpoint_path}[/green]")
        else:
            align_config = AlignmentConfig()
            if alignment_mode == "month":
                align_config.mode = AlignmentMode.BY_MONTH

            alignment_engine = AlignmentEngine(align_config)

            # 解析时段参数
            start_dt = None
            end_dt = None
            if period_start:
                try:
                    start_dt = datetime.strptime(period_start, "%Y-%m-%d")
                except ValueError:
                    console.print(f"[yellow]警告：无法解析起始日期 {period_start}，使用数据范围[/yellow]")
            if period_end:
                try:
                    end_dt = datetime.strptime(period_end, "%Y-%m-%d")
                except ValueError:
                    console.print(f"[yellow]警告：无法解析结束日期 {period_end}，使用数据范围[/yellow]")

            if alignment_mode == "month":
                alignment_result = alignment_engine.align_by_month(
                    warehouse_records,
                    department_records,
                    his_records,
                    start_date=start_dt,
                    end_date=end_dt,
                )
            else:
                alignment_result = alignment_engine.align_by_date(
                    warehouse_records,
                    department_records,
                    his_records,
                    start_date=start_dt,
                    end_date=end_dt,
                )

        console.print(f"[green]✓ 对齐完成[/green]")
        console.print(f"  已对齐: 库房={alignment_result.aligned_warehouse_count}, 申领={alignment_result.aligned_department_count}, HIS={alignment_result.aligned_his_count}")
        unaligned = alignment_result.get_unaligned_count()
        if unaligned > 0:
            console.print(f"  [yellow]未对齐: {unaligned} 条[/yellow]")
        console.print()

        # Step 4: 不一致检测
        console.print("[bold]执行不一致检测...[/bold]")
        if rules_config and os.path.exists(rules_config):
            rules = RulesConfigManager.load_rules_from_yaml(rules_config)
            console.print(f"[green]✓ 已加载规则配置: {rules_config}[/green]")
        else:
            rules = RulesConfigManager.get_default_rules()
            console.print("[green]✓ 使用默认检测规则[/green]")

        discrepancy_engine = DiscrepancyEngine(rules=rules)

        # 构建对齐数据
        aligned_data = []
        for period in alignment_result.aligned_periods:
            for consumable in consumables:
                aligned_data.append({
                    "consumable_id": consumable.id,
                    "period_start": period.period_start,
                    "period_end": period.period_end,
                    "warehouse_quantity": period.warehouse_quantity,
                    "department_quantity": period.department_quantity,
                    "his_quantity": period.his_quantity,
                })

        summary = discrepancy_engine.detect_all(consumables, aligned_data)

        console.print(f"[green]✓ 检测完成[/green]")
        console.print(f"  总时段: {summary.total_periods}")
        console.print(f"  正常: [green]{summary.normal_count}[/green]")
        console.print(f"  警告: [yellow]{summary.warning_count}[/yellow]")
        console.print(f"  严重: [red]{summary.severe_count}[/red]")
        console.print(f"  通过率: {summary.get_pass_rate():.1f}%\n")

        # Step 5: 差异归因分析
        console.print("[bold]执行差异归因分析...[/bold]")
        from src.attribution_engine import AttributionEngine

        attribution_engine = AttributionEngine(alignment_result=alignment_result)
        attr_summary = attribution_engine.analyze_all(summary, alignment_result=alignment_result)

        console.print(f"[green]✓ 归因分析完成[/green]")
        distribution = attr_summary.get_distribution()
        for cause, count in distribution.items():
            if count > 0:
                console.print(f"  {cause}: [cyan]{count}[/cyan] 条")

        # 输出归因报告文本
        attr_text = attribution_engine.generate_report_text(attr_summary)
        if attr_summary.results:
            console.print(f"\n[bold]归因分析摘要:[/bold]")
            # 只显示前几行摘要
            lines = attr_text.split('\n')
            for line in lines[3:8]:
                if line.strip():
                    console.print(f"  {line}")

        # Step 6: 生成HTML报告
        console.print(f"\n[bold]生成HTML报告...[/bold]")
        report_generator = ReportGenerator()

        period_start_str = period_start or (alignment_result.aligned_periods[0].period_start.strftime("%Y-%m-%d") if alignment_result.aligned_periods else "未知")
        period_end_str = period_end or (alignment_result.aligned_periods[-1].period_end.strftime("%Y-%m-%d") if alignment_result.aligned_periods else "未知")

        output_path = report_generator.generate_html_report(
            summary,
            period_start=period_start_str,
            period_end=period_end_str,
            output_path=output_html,
            attribution_summary=attr_summary,
        )

        console.print(f"[green]✓ 报告已生成: {output_html}[/green]\n")

        # 输出汇总
        console.print("[bold cyan]检测汇总[/bold cyan]")
        console.print(f"  最大绝对偏差: {summary.max_absolute_diff:.2f}")
        console.print(f"  最大相对偏差: {summary.max_relative_diff:.2%}")
        console.print(f"  最大比率: {summary.max_ratio:.2%}")

    finally:
        db.close()


# ============================================================
# 主命令：report - 生成HTML报告
# ============================================================
@app.command()
def report(
    db_path: str = typer.Option("consumables.db", "--db", help="数据库路径"),
    warehouse_csv: str = typer.Option(None, "--warehouse-csv", help="库房系统数据CSV文件"),
    department_csv: str = typer.Option(None, "--department-csv", help="护理站申领系统CSV文件"),
    his_csv: str = typer.Option(None, "--his-csv", help="HIS计费系统CSV文件"),
    output_html: str = typer.Option("report.html", "--output", help="输出HTML报告路径"),
    output_pdf: str = typer.Option(None, "--pdf", help="同时输出PDF报告路径"),
):
    """
    单独生成HTML差异可视化报告

    示例：
        consumable-tracker report --output my_report.html
        consumable-tracker report --output my_report.html --pdf my_report.pdf
    """
    from src.report_generator import ReportGenerator
    from src.discrepancy_engine import DiscrepancyEngine, RulesConfigManager, DiscrepancySummary

    console.print("\n[bold cyan]生成HTML差异报告[/bold cyan]\n")

    # 检查数据文件
    if not all([warehouse_csv, department_csv, his_csv]):
        console.print("[yellow]警告：未提供数据文件，使用示例数据生成报告[/yellow]")
        from src.discrepancy_engine import DiscrepancyResult, SeverityLevel
        from datetime import datetime

        consumables = [
            ConsumableMaster(id=1, hospital_code="HC001", name="一次性注射器", category="disposable"),
            ConsumableMaster(id=2, hospital_code="HC002", name="留置针", category="implant"),
        ]

        results = [
            DiscrepancyResult(
                consumable_id=1, consumable_name="一次性注射器",
                period_start=datetime(2026, 4, 1), period_end=datetime(2026, 4, 1),
                warehouse_quantity=100, department_quantity=95, his_quantity=98,
                severity=SeverityLevel.NORMAL,
            ),
            DiscrepancyResult(
                consumable_id=1, consumable_name="一次性注射器",
                period_start=datetime(2026, 4, 2), period_end=datetime(2026, 4, 2),
                warehouse_quantity=100, department_quantity=80, his_quantity=95,
                severity=SeverityLevel.WARNING,
                triggered_rules=["相对偏差超阈值(5%)"],
            ),
            DiscrepancyResult(
                consumable_id=2, consumable_name="留置针",
                period_start=datetime(2026, 4, 1), period_end=datetime(2026, 4, 1),
                warehouse_quantity=50, department_quantity=30, his_quantity=45,
                severity=SeverityLevel.SEVERE,
                triggered_rules=["绝对偏差超阈值(10)"],
            ),
        ]

        summary = DiscrepancySummary(
            total_periods=3, normal_count=1, warning_count=1, severe_count=1,
            max_absolute_diff=20, max_relative_diff=0.4, max_ratio=0.4,
            results=results,
        )

        report_generator = ReportGenerator()
        output_path = report_generator.generate_html_report(
            summary,
            period_start="2026-04-01",
            period_end="2026-04-02",
            output_path=output_html,
        )

        console.print(f"[green]✓ 示例报告已生成: {output_html}[/green]")

        # 如果指定了 PDF 输出
        if output_pdf:
            from src.pdf_exporter import PDFExporter
            console.print(f"[cyan]正在生成 PDF 报告...[/cyan]")
            try:
                exporter = PDFExporter()
                pdf_path = exporter.html_to_pdf(output_html, output_pdf)
                console.print(f"[green]✓ PDF 报告已生成: {pdf_path}[/green]")
            except Exception as e:
                console.print(f"[red]✗ PDF 生成失败: {e}[/red]")

        return

    # 使用提供的数据文件
    db = get_db(db_path)
    try:
        consumables = db.get_all_consumables()
        if not consumables:
            console.print("[red]错误：没有找到耗材主数据[/red]")
            raise typer.Exit(1)

        from src.alignment_engine import AlignmentEngine, AlignmentConfig
        from src.adapters.warehouse_adapter import WarehouseAdapter
        from src.adapters.department_adapter import DepartmentAdapter
        from src.adapters.his_adapter import HisAdapter

        warehouse_adapter = WarehouseAdapter()
        department_adapter = DepartmentAdapter()
        his_adapter = HisAdapter()

        warehouse_records = warehouse_adapter.parse_warehouse_csv(warehouse_csv)
        department_records = department_adapter.parse_department_csv(department_csv)
        his_records = his_adapter.parse_his_csv(his_csv)

        alignment_engine = AlignmentEngine(AlignmentConfig())
        alignment_result = alignment_engine.align_by_date(
            warehouse_records, department_records, his_records
        )

        rules = RulesConfigManager.get_default_rules()
        discrepancy_engine = DiscrepancyEngine(rules=rules)

        aligned_data = []
        for period in alignment_result.aligned_periods:
            for consumable in consumables:
                aligned_data.append({
                    "consumable_id": consumable.id,
                    "period_start": period.period_start,
                    "period_end": period.period_end,
                    "warehouse_quantity": period.warehouse_quantity,
                    "department_quantity": period.department_quantity,
                    "his_quantity": period.his_quantity,
                })

        summary = discrepancy_engine.detect_all(consumables, aligned_data)

        report_generator = ReportGenerator()
        output_path = report_generator.generate_html_report(
            summary,
            period_start="数据文件检测",
            period_end="",
            output_path=output_html,
        )

        console.print(f"[green]✓ 报告已生成: {output_html}[/green]")

        # 如果指定了 PDF 输出
        if output_pdf:
            from src.pdf_exporter import PDFExporter
            console.print(f"[cyan]正在生成 PDF 报告...[/cyan]")
            try:
                exporter = PDFExporter()
                pdf_path = exporter.html_to_pdf(output_html, output_pdf)
                console.print(f"[green]✓ PDF 报告已生成: {pdf_path}[/green]")
            except Exception as e:
                console.print(f"[red]✗ PDF 生成失败: {e}[/red]")

    finally:
        db.close()


# ============================================================
# 主命令：proof - 生成一致性证明文件
# ============================================================
@app.command()
def proof(
    db_path: str = typer.Option("consumables.db", "--db", help="数据库路径"),
    consumable_code: str = typer.Option(..., "--consumable-code", help="耗材院内编码"),
    warehouse_qty: float = typer.Option(..., "--warehouse-qty", help="库房系统消耗量"),
    department_qty: float = typer.Option(..., "--department-qty", help="护理站申领量"),
    his_qty: float = typer.Option(..., "--his-qty", help="HIS计费量"),
    period_start: str = typer.Option(..., "--period-start", help="时段开始 (YYYY-MM-DD)"),
    period_end: str = typer.Option(..., "--period-end", help="时段结束 (YYYY-MM-DD)"),
    output_docx: str = typer.Option("proof.docx", "--output-docx", help="输出Word文件路径"),
    output_pdf: str = typer.Option(None, "--output-pdf", help="输出PDF文件路径"),
    hospital_name: str = typer.Option("某医院", "--hospital", help="医院名称"),
    department_name: str = typer.Option("某科室", "--department", help="科室名称"),
):
    """
    生成耗材消耗一致性证明文件

    示例：
        consumable-tracker proof --consumable-code HC001 --warehouse-qty 100 --department-qty 95 --his-qty 98 --period-start 2026-04-01 --period-end 2026-04-30
    """
    from src.proof_generator import ProofGenerator

    console.print("\n[bold cyan]生成一致性证明文件[/bold cyan]\n")

    db = get_db(db_path)
    try:
        consumable = db.get_consumable_by_hospital_code(consumable_code)
        if not consumable:
            console.print(f"[red]错误：未找到院内编码 {consumable_code}[/red]")
            raise typer.Exit(1)

        # 解析日期
        start_dt = datetime.strptime(period_start, "%Y-%m-%d")
        end_dt = datetime.strptime(period_end, "%Y-%m-%d")

        proof_gen = ProofGenerator()

        # 构建证明文档
        doc = proof_gen.build_proof_document(
            consumable_name=consumable.name,
            consumable_spec=consumable.spec,
            consumable_unit=consumable.unit,
            warehouse_qty=warehouse_qty,
            department_qty=department_qty,
            his_qty=his_qty,
            period_start=start_dt,
            period_end=end_dt,
            hospital_name=hospital_name,
            department_name=department_name,
        )

        # 添加签字区
        doc = proof_gen.include_signature_block(doc, signer_title="护士长")

        # 生成Word文档
        docx_path = proof_gen.generate_proof_docx(doc, output_docx)
        console.print(f"[green]✓ Word文档已生成: {output_docx}[/green]")

        # 生成PDF（如果指定）
        if output_pdf:
            pdf_path = proof_gen.generate_proof_pdf(doc, output_pdf)
            console.print(f"[green]✓ PDF文档已生成: {output_pdf}[/green]")

        # 输出文本预览
        console.print(f"\n[bold]证明文档预览:[/bold]")
        console.print(proof_gen.generate_proof_text(doc))

    finally:
        db.close()


# ============================================================
# 主数据管理子命令
# ============================================================
@master_data_app.command("add")
def master_add(
    db_path: str = typer.Option("consumables.db", "--db", help="数据库路径"),
    hospital_code: str = typer.Option(..., "--hospital-code", prompt="院内统一编码", help="院内统一编码"),
    warehouse_code: str = typer.Option("", "--warehouse-code", help="库房系统编码"),
    billing_code: str = typer.Option("", "--billing-code", help="HIS计费编码"),
    department_code: str = typer.Option("", "--department-code", help="护理站申领编码"),
    name: str = typer.Option(..., "--name", prompt="耗材名称", help="耗材名称"),
    spec: str = typer.Option("", "--spec", help="规格"),
    unit: str = typer.Option("", "--unit", help="单位"),
    category: str = typer.Option("disposable", "--category", help="分类"),
    threshold: float = typer.Option(0.05, "--threshold", help="默认允许偏差阈值"),
):
    """添加新的耗材主数据"""
    db = get_db(db_path)
    try:
        consumable = ConsumableMaster(
            hospital_code=hospital_code,
            warehouse_code=warehouse_code,
            billing_code=billing_code,
            department_code=department_code,
            name=name,
            spec=spec,
            unit=unit,
            category=category,
            default_threshold=threshold,
        )

        existing = db.get_consumable_by_hospital_code(hospital_code)
        if existing:
            console.print(f"[red]错误：院内编码 {hospital_code} 已存在[/red]")
            raise typer.Exit(1)

        consumable_id = db.save_consumable(consumable)
        console.print(f"[green]✓ 耗材添加成功 (ID: {consumable_id})[/green]")

    finally:
        db.close()


@master_data_app.command("edit")
def master_edit(
    db_path: str = typer.Option("consumables.db", "--db", help="数据库路径"),
    hospital_code: str = typer.Option(..., "--hospital-code", help="院内统一编码"),
    name: Optional[str] = typer.Option(None, "--name", help="耗材名称"),
    spec: Optional[str] = typer.Option(None, "--spec", help="规格"),
    unit: Optional[str] = typer.Option(None, "--unit", help="单位"),
    category: Optional[str] = typer.Option(None, "--category", help="分类"),
    warehouse_code: Optional[str] = typer.Option(None, "--warehouse-code", help="库房系统编码"),
    billing_code: Optional[str] = typer.Option(None, "--billing-code", help="HIS计费编码"),
    department_code: Optional[str] = typer.Option(None, "--department-code", help="护理站申领编码"),
    threshold: Optional[float] = typer.Option(None, "--threshold", help="默认允许偏差阈值"),
):
    """编辑现有耗材主数据"""
    db = get_db(db_path)
    try:
        consumable = db.get_consumable_by_hospital_code(hospital_code)
        if not consumable:
            console.print(f"[red]错误：未找到院内编码 {hospital_code}[/red]")
            raise typer.Exit(1)

        if name is not None:
            consumable.name = name
        if spec is not None:
            consumable.spec = spec
        if unit is not None:
            consumable.unit = unit
        if category is not None:
            consumable.category = category
        if warehouse_code is not None:
            consumable.warehouse_code = warehouse_code
        if billing_code is not None:
            consumable.billing_code = billing_code
        if department_code is not None:
            consumable.department_code = department_code
        if threshold is not None:
            consumable.default_threshold = threshold

        db.save_consumable(consumable)
        console.print(f"[green]✓ 耗材更新成功[/green]")

    finally:
        db.close()


@master_data_app.command("delete")
def master_delete(
    db_path: str = typer.Option("consumables.db", "--db", help="数据库路径"),
    hospital_code: str = typer.Option(..., "--hospital-code", help="院内统一编码"),
    force: bool = typer.Option(False, "--force", help="跳过确认"),
):
    """删除耗材主数据"""
    if not force:
        if not Confirm.ask(f"确认删除耗材 {hospital_code}？"):
            console.print("[yellow]已取消[/yellow]")
            raise typer.Exit(0)

    db = get_db(db_path)
    try:
        cursor = db.conn.cursor()
        cursor.execute("DELETE FROM consumable_master WHERE hospital_code=?", (hospital_code,))
        db.conn.commit()

        if cursor.rowcount > 0:
            console.print(f"[green]✓ 耗材 {hospital_code} 已删除[/green]")
        else:
            console.print(f"[red]错误：未找到院内编码 {hospital_code}[/red]")
            raise typer.Exit(1)

    finally:
        db.close()


@master_data_app.command("list")
def master_list(
    db_path: str = typer.Option("consumables.db", "--db", help="数据库路径"),
    category: Optional[str] = typer.Option(None, "--category", help="按分类筛选"),
    search: Optional[str] = typer.Option(None, "--search", help="搜索名称或编码"),
    output: Optional[str] = typer.Option(None, "--output", help="导出到CSV文件"),
):
    """列出所有耗材主数据"""
    db = get_db(db_path)
    try:
        consumables = db.get_all_consumables()

        if category:
            consumables = [c for c in consumables if c.category == category]
        if search:
            search_lower = search.lower()
            consumables = [
                c for c in consumables
                if search_lower in c.name.lower()
                or search_lower in c.hospital_code.lower()
                or search_lower in c.warehouse_code.lower()
            ]

        if not consumables:
            console.print("[yellow]没有找到匹配的耗材[/yellow]")
            return

        table = Table(title=f"耗材主数据列表 (共 {len(consumables)} 条)")
        table.add_column("ID", style="cyan", width=4)
        table.add_column("院内编码", style="green")
        table.add_column("名称", style="white")
        table.add_column("规格", style="dim")
        table.add_column("单位", justify="center")
        table.add_column("分类", style="magenta")

        for c in consumables:
            table.add_row(
                str(c.id), c.hospital_code, c.name, c.spec, c.unit, c.category
            )

        console.print(table)

        if output:
            df = pd.DataFrame([c.to_dict() for c in consumables])
            df.to_csv(output, index=False, encoding="utf-8-sig")
            console.print(f"[green]✓ 已导出到 {output}[/green]")

    finally:
        db.close()


@master_data_app.command("import")
def master_import(
    db_path: str = typer.Option("consumables.db", "--db", help="数据库路径"),
    file: str = typer.Option(..., "--file", help="CSV文件路径"),
    skip_errors: bool = typer.Option(True, "--skip-errors", help="跳过错误行"),
):
    """从CSV文件批量导入耗材主数据"""
    db = get_db(db_path)
    try:
        if not os.path.exists(file):
            console.print(f"[red]错误：文件 {file} 不存在[/red]")
            raise typer.Exit(1)

        df = pd.read_csv(file, dtype=str)
        df = df.fillna("")

        imported = 0
        skipped = 0

        for _, row in df.iterrows():
            try:
                consumable = ConsumableMaster(
                    hospital_code=str(row.get("hospital_code", "")).strip(),
                    warehouse_code=str(row.get("warehouse_code", "")).strip(),
                    billing_code=str(row.get("billing_code", "")).strip(),
                    department_code=str(row.get("department_code", "")).strip(),
                    name=str(row.get("name", "")).strip(),
                    spec=str(row.get("spec", "")).strip(),
                    unit=str(row.get("unit", "")).strip(),
                    category=str(row.get("category", "disposable")).strip(),
                    default_threshold=float(row.get("default_threshold", 0.05)) if row.get("default_threshold", "") else 0.05,
                )

                existing = db.get_consumable_by_hospital_code(consumable.hospital_code)
                if existing:
                    if skip_errors:
                        skipped += 1
                        continue
                    else:
                        continue

                db.save_consumable(consumable)
                imported += 1

            except Exception:
                if skip_errors:
                    skipped += 1
                    continue

        console.print(f"[green]✓ 导入完成[/green]")
        console.print(f"  成功: {imported} 条")
        console.print(f"  跳过: {skipped} 条")

    finally:
        db.close()


@master_data_app.command("export")
def master_export(
    db_path: str = typer.Option("consumables.db", "--db", help="数据库路径"),
    output: str = typer.Option("consumables_export.csv", "--output", help="输出CSV路径"),
    category: Optional[str] = typer.Option(None, "--category", help="按分类筛选"),
):
    """导出耗材主数据到CSV文件"""
    db = get_db(db_path)
    try:
        consumables = db.get_all_consumables()

        if category:
            consumables = [c for c in consumables if c.category == category]

        if not consumables:
            console.print("[yellow]没有找到匹配的耗材[/yellow]")
            return

        df = pd.DataFrame([c.to_dict() for c in consumables])
        df.to_csv(output, index=False, encoding="utf-8-sig")
        console.print(f"[green]✓ 已导出 {len(consumables)} 条耗材到 {output}[/green]")

    finally:
        db.close()


@master_data_app.command("init")
def master_init(
    db_path: str = typer.Option("consumables.db", "--db", help="数据库路径"),
    with_sample: bool = typer.Option(False, "--sample", help="添加示例数据"),
):
    """初始化数据库表结构"""
    db = get_db(db_path)
    try:
        db.init_database()
        console.print(f"[green]✓ 数据库表结构创建成功: {db_path}[/green]")

        if with_sample:
            from init_db import add_sample_data
            add_sample_data(db)
            console.print(f"[green]✓ 示例数据添加成功[/green]")

    finally:
        db.close()


# ============================================================
# 向后兼容：保留原有的直接执行方式
# ============================================================
def run_master_data_command():
    """向后兼容的主数据命令入口"""
    import typer
    typer.main.get_command(None)(master_data_app)


# 注册规则配置子命令
from src.cli_rules import (
    list_rules as rules_list,
    add_rule as rules_add,
    edit_rule as rules_edit,
    remove_rule as rules_remove,
)

rules_app.command()(rules_list)
rules_app.command()(rules_add)
rules_app.command()(rules_edit)
rules_app.command()(rules_remove)

# 注册子命令
app.add_typer(master_data_app, name="master-data")
app.add_typer(rules_app, name="rules")


# ============================================================
# 主命令：export - 导出检测结果
# ============================================================
@app.command()
def export(
    db_path: str = typer.Option("consumables.db", "--db", help="数据库路径"),
    warehouse_csv: str = typer.Option(None, "--warehouse-csv", help="库房系统数据CSV文件"),
    department_csv: str = typer.Option(None, "--department-csv", help="护理站申领系统CSV文件"),
    his_csv: str = typer.Option(None, "--his-csv", help="HIS计费系统CSV文件"),
    output_dir: str = typer.Option("exports/", "--output-dir", help="导出目录"),
    export_excel: bool = typer.Option(True, "--excel", help="导出不一致明细Excel"),
    export_csv: bool = typer.Option(True, "--csv", help="导出汇总报告CSV"),
    export_json: bool = typer.Option(True, "--json", help="导出归因分析JSON"),
    include_normal: bool = typer.Option(False, "--include-normal", help="Excel中包含正常记录"),
):
    """
    导出检测结果：Excel不一致明细、CSV汇总报告、JSON归因分析

    示例：
        consumable-tracker export --warehouse-csv data/warehouse.csv --department-csv data/dept.csv --his-csv data/his.csv
        consumable-tracker export --warehouse-csv data/warehouse.csv --department-csv data/dept.csv --his-csv data/his.csv --no-excel --csv
    """
    from src.exporters import export_discrepancy_excel, export_summary_csv, export_attribution_json
    from src.discrepancy_engine import DiscrepancyEngine, RulesConfigManager
    from src.attribution_engine import AttributionEngine
    from src.alignment_engine import AlignmentEngine, AlignmentConfig
    from src.adapters.warehouse_adapter import WarehouseAdapter
    from src.adapters.department_adapter import DepartmentAdapter
    from src.adapters.his_adapter import HisAdapter

    console.print("\n[bold cyan]导出检测结果[/bold cyan]\n")

    # 创建导出目录
    export_path = Path(output_dir)
    export_path.mkdir(parents=True, exist_ok=True)

    # 如果没有提供数据文件，使用示例数据
    if not all([warehouse_csv, department_csv, his_csv]):
        console.print("[yellow]警告：未提供数据文件，无法执行导出[/yellow]")
        console.print("[yellow]请使用 --warehouse-csv、--department-csv 和 --his-csv 提供数据文件[/yellow]")
        raise typer.Exit(1)

    db = get_db(db_path)
    try:
        # 获取耗材主数据
        consumables = db.get_all_consumables()
        if not consumables:
            console.print("[red]错误：没有找到耗材主数据[/red]")
            raise typer.Exit(1)

        # 解析各系统数据
        warehouse_adapter = WarehouseAdapter()
        department_adapter = DepartmentAdapter()
        his_adapter = HisAdapter()

        warehouse_records = warehouse_adapter.parse_warehouse_csv(warehouse_csv)
        department_records = department_adapter.parse_department_csv(department_csv)
        his_records = his_adapter.parse_his_csv(his_csv)

        # 时段对齐
        alignment_engine = AlignmentEngine(AlignmentConfig())
        alignment_result = alignment_engine.align_by_date(
            warehouse_records, department_records, his_records
        )

        # 不一致检测
        rules = RulesConfigManager.get_default_rules()
        discrepancy_engine = DiscrepancyEngine(rules=rules)

        aligned_data = []
        for period in alignment_result.aligned_periods:
            for consumable in consumables:
                aligned_data.append({
                    "consumable_id": consumable.id,
                    "period_start": period.period_start,
                    "period_end": period.period_end,
                    "warehouse_quantity": period.warehouse_quantity,
                    "department_quantity": period.department_quantity,
                    "his_quantity": period.his_quantity,
                })

        summary = discrepancy_engine.detect_all(consumables, aligned_data)

        # 归因分析
        attribution_engine = AttributionEngine(alignment_result=alignment_result)
        attr_summary = attribution_engine.analyze_all(summary, alignment_result=alignment_result)

        # 执行导出
        exported_files = []

        if export_excel:
            console.print("[cyan]导出不一致明细Excel...[/cyan]")
            excel_path = export_discrepancy_excel(
                summary,
                str(export_path / "discrepancy_report.xlsx"),
                include_normal=include_normal
            )
            exported_files.append(excel_path)
            console.print(f"[green]✓ Excel已导出: {excel_path}[/green]")

        if export_csv:
            console.print("[cyan]导出汇总报告CSV...[/cyan]")
            csv_path = export_summary_csv(
                summary,
                str(export_path / "summary_report.csv")
            )
            exported_files.append(csv_path)
            console.print(f"[green]✓ CSV已导出: {csv_path}[/green]")

        if export_json:
            console.print("[cyan]导出归因分析JSON...[/cyan]")
            json_path = export_attribution_json(
                attr_summary,
                str(export_path / "attribution_analysis.json")
            )
            exported_files.append(json_path)
            console.print(f"[green]✓ JSON已导出: {json_path}[/green]")

        console.print(f"\n[bold green]导出完成！共导出 {len(exported_files)} 个文件[/bold green]")

    finally:
        db.close()


if __name__ == "__main__":
    app()