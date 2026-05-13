"""
HTML差异可视化报告生成器
使用 Jinja2 模板生成带图表的 HTML 报告，展示三系统消耗量对比、不一致明细、超阈值项高亮
"""

import os
from datetime import datetime
from typing import List, Dict, Optional, Any
from jinja2 import Environment, FileSystemLoader, select_autoescape

from src.discrepancy_engine import DiscrepancySummary, DiscrepancyResult, SeverityLevel


class ReportGenerator:
    """HTML报告生成器"""

    def __init__(self, template_dir: str = None):
        """
        初始化报告生成器

        Args:
            template_dir: 模板目录路径，默认为项目根目录下的 templates/
        """
        if template_dir is None:
            # 默认使用项目目录下的 templates
            project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            template_dir = os.path.join(project_root, "templates")

        self.template_dir = template_dir
        self.env = Environment(
            loader=FileSystemLoader(template_dir),
            autoescape=select_autoescape(['html', 'xml'])
        )

    def build_summary_section(self, summary: DiscrepancySummary) -> Dict[str, Any]:
        """
        构建汇总区块数据

        Returns:
            汇总数据字典
        """
        return {
            "total_periods": summary.total_periods,
            "normal_count": summary.normal_count,
            "warning_count": summary.warning_count,
            "severe_count": summary.severe_count,
            "pass_rate": summary.get_pass_rate(),
        }

    def build_comparison_chart(self, summary: DiscrepancySummary) -> Dict[str, Any]:
        """
        构建对比图表数据

        Returns:
            图表数据字典，包含 labels, warehouse_data, department_data, his_data
        """
        # 按耗材分组汇总数据
        consumable_data = {}

        for result in summary.results:
            key = result.consumable_name
            if key not in consumable_data:
                consumable_data[key] = {
                    "warehouse": [],
                    "department": [],
                    "his": []
                }
            consumable_data[key]["warehouse"].append(result.warehouse_quantity)
            consumable_data[key]["department"].append(result.department_quantity)
            consumable_data[key]["his"].append(result.his_quantity)

        # 生成图表标签和数据
        chart_labels = []
        warehouse_data = []
        department_data = []
        his_data = []

        for name, data in consumable_data.items():
            chart_labels.append(name)
            warehouse_data.append(sum(data["warehouse"]))
            department_data.append(sum(data["department"]))
            his_data.append(sum(data["his"]))

        return {
            "chart_labels": chart_labels,
            "warehouse_data": warehouse_data,
            "department_data": department_data,
            "his_data": his_data,
        }

    def build_discrepancy_table(self, summary: DiscrepancySummary) -> List[Dict[str, Any]]:
        """
        构建不一致明细表格数据

        Returns:
            明细列表
        """
        details = []

        for result in summary.results:
            # 计算最大偏差
            max_diff = max(
                abs(result.warehouse_quantity - result.his_quantity),
                abs(result.warehouse_quantity - result.department_quantity),
                abs(result.department_quantity - result.his_quantity)
            )

            period_str = ""
            if result.period_start:
                period_str = result.period_start.strftime("%Y-%m-%d")
                if result.period_end and result.period_end != result.period_start:
                    period_str += " ~ " + result.period_end.strftime("%Y-%m-%d")

            details.append({
                "consumable_name": result.consumable_name,
                "period": period_str,
                "warehouse_qty": result.warehouse_quantity,
                "department_qty": result.department_quantity,
                "his_qty": result.his_quantity,
                "max_diff": max_diff,
                "severity": result.severity.value,
            })

        # 按严重程度排序
        severity_order = {"severe": 0, "warning": 1, "normal": 2}
        details.sort(key=lambda x: severity_order.get(x["severity"], 2))

        return details

    def build_alert_list(self, summary: DiscrepancySummary) -> List[Dict[str, Any]]:
        """
        构建超阈值告警列表

        Returns:
            告警列表
        """
        alerts = []

        for result in summary.results:
            if result.severity == SeverityLevel.NORMAL:
                continue

            period_str = ""
            if result.period_start:
                period_str = result.period_start.strftime("%Y-%m-%d")

            # 生成告警消息
            max_diff = max(
                abs(result.warehouse_quantity - result.his_quantity),
                abs(result.warehouse_quantity - result.department_quantity),
                abs(result.department_quantity - result.his_quantity)
            )

            if result.severity == SeverityLevel.SEVERE:
                message = f"库房: {result.warehouse_quantity:.0f} | 申领: {result.department_quantity:.0f} | HIS: {result.his_quantity:.0f} | 最大偏差: {max_diff:.1f}"
            else:
                message = f"库房: {result.warehouse_quantity:.0f} | 申领: {result.department_quantity:.0f} | HIS: {result.his_quantity:.0f} | 最大偏差: {max_diff:.1f}"

            alerts.append({
                "level": result.severity.value,
                "consumable_name": result.consumable_name,
                "period": period_str,
                "message": message,
                "triggered_rules": result.triggered_rules,
            })

        return alerts

    def generate_html_report(
        self,
        summary: DiscrepancySummary,
        period_start: str = None,
        period_end: str = None,
        output_path: str = None,
        attribution_summary: "AttributionSummary" = None
    ) -> str:
        """
        生成完整的 HTML 报告

        Args:
            summary: 不一致检测汇总
            period_start: 检测周期开始
            period_end: 检测周期结束
            output_path: 输出文件路径（可选）

        Returns:
            生成的 HTML 内容或文件路径
        """
        # 加载模板
        template = self.env.get_template("report.html")

        # 构建汇总数据
        summary_data = self.build_summary_section(summary)
        chart_data = self.build_comparison_chart(summary)
        discrepancy_details = self.build_discrepancy_table(summary)
        alert_items = self.build_alert_list(summary)

        # 检查是否有图表数据
        has_chart_data = len(chart_data["chart_labels"]) > 0

        # 构建归因分析数据
        if attribution_summary:
            attribution_data = {
                "attribution_summary": {
                    "delay_count": attribution_summary.delay_count,
                    "coding_error_count": attribution_summary.coding_error_count,
                    "billing_error_count": attribution_summary.billing_error_count,
                    "stock_discrepancy_count": attribution_summary.stock_discrepancy_count,
                    "unknown_count": attribution_summary.unknown_count,
                },
                "attribution_results": [
                    {
                        "consumable_name": r.consumable_name,
                        "period": r.period_start.strftime("%Y-%m-%d") if r.period_start else "未知",
                        "attribution_type": r.attribution_type.value,
                        "confidence": r.confidence.value,
                        "explanation": r.explanation,
                        "suggestions": r.suggestions,
                    }
                    for r in attribution_summary.results
                ],
            }
        else:
            attribution_data = None

        # 渲染模板
        html_content = template.render(
            period_start=period_start or "未知",
            period_end=period_end or "未知",
            generated_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            total_consumables=len(set(r.consumable_name for r in summary.results)),
            total_periods=summary_data["total_periods"],
            normal_count=summary_data["normal_count"],
            warning_count=summary_data["warning_count"],
            severe_count=summary_data["severe_count"],
            pass_rate=summary_data["pass_rate"],
            has_chart_data=has_chart_data,
            chart_labels=chart_data["chart_labels"],
            warehouse_data=chart_data["warehouse_data"],
            department_data=chart_data["department_data"],
            his_data=chart_data["his_data"],
            discrepancy_details=discrepancy_details,
            alert_items=alert_items,
            attribution_summary=attribution_data["attribution_summary"] if attribution_data else None,
            attribution_results=attribution_data["attribution_results"] if attribution_data else None,
        )

        # 如果指定了输出路径，写入文件
        if output_path:
            with open(output_path, "w", encoding="utf-8") as f:
                f.write(html_content)
            return output_path

        return html_content

    def generate_summary_text(self, summary: DiscrepancySummary) -> str:
        """
        生成纯文本汇总（用于控制台输出）

        Args:
            summary: 不一致检测汇总

        Returns:
            文本汇总
        """
        lines = [
            "=" * 50,
            "耗材三系统一致性检测报告",
            "=" * 50,
            f"检测时段数: {summary.total_periods}",
            f"  - 正常: {summary.normal_count}",
            f"  - 警告: {summary.warning_count}",
            f"  - 严重: {summary.severe_count}",
            f"通过率: {summary.get_pass_rate():.1f}%",
            "",
            f"最大绝对偏差: {summary.max_absolute_diff:.2f}",
            f"最大相对偏差: {summary.max_relative_diff:.2%}",
            f"最大比率: {summary.max_ratio:.2%}",
            "=" * 50,
        ]
        return "\n".join(lines)


def generate_report_from_files(
    master_csv: str,
    warehouse_csv: str,
    department_csv: str,
    his_csv: str,
    output_html: str,
    config_path: str = None
) -> str:
    """
    从多个数据文件生成报告的便捷函数

    Args:
        master_csv: 耗材主数据 CSV
        warehouse_csv: 库房系统数据 CSV
        department_csv: 申领系统数据 CSV
        his_csv: HIS计费数据 CSV
        output_html: 输出 HTML 路径
        config_path: 规则配置文件路径

    Returns:
        生成的 HTML 文件路径
    """
    from src.adapters.warehouse_adapter import WarehouseAdapter
    from src.adapters.department_adapter import DepartmentAdapter
    from src.adapters.his_adapter import HisAdapter
    from src.alignment_engine import AlignmentEngine, AlignmentConfig
    from src.discrepancy_engine import DiscrepancyEngine, RulesConfigManager
    from src.models import DatabaseManager, ConsumableMaster

    # 加载主数据
    db = DatabaseManager()
    db.connect()
    db.init_database()

    # 解析数据文件
    warehouse_adapter = WarehouseAdapter()
    department_adapter = DepartmentAdapter()
    his_adapter = HisAdapter()

    try:
        warehouse_records = warehouse_adapter.parse_warehouse_csv(warehouse_csv)
    except Exception as e:
        print(f"警告: 库房数据解析失败 ({e})，使用空数据")
        warehouse_records = []

    try:
        department_records = department_adapter.parse_department_csv(department_csv)
    except Exception as e:
        print(f"警告: 申领数据解析失败 ({e})，使用空数据")
        department_records = []

    try:
        his_records = his_adapter.parse_his_csv(his_csv)
    except Exception as e:
        print(f"警告: HIS数据解析失败 ({e})，使用空数据")
        his_records = []

    # 获取所有耗材
    consumables = db.get_all_consumables()

    # 对齐数据
    alignment_engine = AlignmentEngine(AlignmentConfig())
    alignment_result = alignment_engine.align_by_date(
        warehouse_records, department_records, his_records
    )

    # 转换对齐结果为检测格式
    aligned_data = []
    for period in alignment_result.aligned_periods:
        aligned_data.append({
            "consumable_id": 1,  # 默认使用第一个耗材
            "period_start": period.period_start,
            "period_end": period.period_end,
            "warehouse_quantity": period.warehouse_quantity,
            "department_quantity": period.department_quantity,
            "his_quantity": period.his_quantity,
        })

    # 检测不一致
    if config_path:
        rules = RulesConfigManager.load_rules_from_yaml(config_path)
    else:
        rules = RulesConfigManager.get_default_rules()

    engine = DiscrepancyEngine(rules=rules)

    # 为每个耗材检测
    summary = engine.detect_all(consumables, aligned_data)

    # 生成报告
    generator = ReportGenerator()
    output_path = generator.generate_html_report(
        summary,
        period_start="数据文件检测",
        period_end="",
        output_path=output_html
    )

    db.close()

    return output_path


if __name__ == "__main__":
    # 测试报告生成
    from datetime import datetime
    from src.discrepancy_engine import DiscrepancyEngine, DiscrepancyResult, DiscrepancySummary, SeverityLevel
    from src.models import ConsumableMaster

    # 创建测试数据
    consumables = [
        ConsumableMaster(id=1, hospital_code="HC001", name="一次性注射器", category="disposable"),
        ConsumableMaster(id=2, hospital_code="HC002", name="留置针", category="disposable"),
    ]

    results = [
        DiscrepancyResult(
            consumable_id=1,
            consumable_name="一次性注射器",
            period_start=datetime(2026, 1, 1),
            period_end=datetime(2026, 1, 1),
            warehouse_quantity=100,
            department_quantity=95,
            his_quantity=98,
            severity=SeverityLevel.NORMAL,
        ),
        DiscrepancyResult(
            consumable_id=1,
            consumable_name="一次性注射器",
            period_start=datetime(2026, 1, 2),
            period_end=datetime(2026, 1, 2),
            warehouse_quantity=100,
            department_quantity=80,
            his_quantity=95,
            severity=SeverityLevel.WARNING,
            triggered_rules=["相对偏差超阈值(5%)"],
        ),
        DiscrepancyResult(
            consumable_id=2,
            consumable_name="留置针",
            period_start=datetime(2026, 1, 1),
            period_end=datetime(2026, 1, 1),
            warehouse_quantity=50,
            department_quantity=30,
            his_quantity=45,
            severity=SeverityLevel.SEVERE,
            triggered_rules=["绝对偏差超阈值(10)"],
        ),
    ]

    summary = DiscrepancySummary(
        total_periods=3,
        normal_count=1,
        warning_count=1,
        severe_count=1,
        results=results,
    )

    # 生成报告
    generator = ReportGenerator()
    html = generator.generate_html_report(
        summary,
        period_start="2026-01-01",
        period_end="2026-01-02",
        output_path="test_report.html"
    )

    print(f"报告已生成: {html}")
    print("\n文本汇总:")
    print(generator.generate_summary_text(summary))