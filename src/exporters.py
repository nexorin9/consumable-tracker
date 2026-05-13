"""
数据导出模块
导出不一致明细为 Excel、导出汇总报告为 CSV、导出归因分析为 JSON
"""

import csv
import json
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict, Any

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils.dataframe import dataframe_to_rows

from src.discrepancy_engine import DiscrepancySummary, DiscrepancyResult, SeverityLevel
from src.attribution_engine import AttributionSummary, AttributionResult, AttributionType


class ExporterBase:
    """导出器基类"""

    def __init__(self):
        self.default_output_dir = Path("exports")
        self.default_output_dir.mkdir(exist_ok=True)

    def _ensure_dir(self, output_path: str) -> Path:
        """确保输出目录存在"""
        path = Path(output_path)
        if path.parent != Path("."):
            path.parent.mkdir(parents=True, exist_ok=True)
        return path


class DiscrepancyExcelExporter(ExporterBase):
    """不一致明细Excel导出器"""

    # 样式定义
    HEADER_FILL = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
    HEADER_FONT = Font(color="FFFFFF", bold=True)
    NORMAL_FILL = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
    WARNING_FILL = PatternFill(start_color="FFEB9C", end_color="FFEB9C", fill_type="solid")
    SEVERE_FILL = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")
    THIN_BORDER = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )

    def export(
        self,
        summary: DiscrepancySummary,
        output_path: str = "discrepancy_report.xlsx",
        include_normal: bool = False
    ) -> str:
        """
        导出不一致明细到Excel

        Args:
            summary: 不一致检测汇总
            output_path: 输出文件路径
            include_normal: 是否包含正常记录

        Returns:
            输出文件路径
        """
        output_path = self._ensure_dir(output_path)

        # 筛选记录
        records = summary.results
        if not include_normal:
            records = [r for r in records if r.severity != SeverityLevel.NORMAL]

        if not records:
            # 创建空报告
            wb = Workbook()
            ws = wb.active
            ws.title = "无差异记录"
            ws.append(["无检测到不一致记录"])
            wb.save(output_path)
            return str(output_path)

        # 准备数据
        data = []
        for r in records:
            data.append({
                "耗材ID": r.consumable_id,
                "耗材名称": r.consumable_name,
                "时段开始": r.period_start.strftime("%Y-%m-%d") if r.period_start else "",
                "时段结束": r.period_end.strftime("%Y-%m-%d") if r.period_end else "",
                "库房数量": r.warehouse_quantity,
                "申领数量": r.department_quantity,
                "HIS数量": r.his_quantity,
                "绝对偏差(库房-HIS)": r.absolute_diff_warehouse_his,
                "绝对偏差(库房-申领)": r.absolute_diff_warehouse_dept,
                "绝对偏差(申领-HIS)": r.absolute_diff_dept_his,
                "相对偏差(库房-HIS)": f"{r.relative_diff_warehouse_his:.2%}",
                "相对偏差(库房-申领)": f"{r.relative_diff_warehouse_dept:.2%}",
                "相对偏差(申领-HIS)": f"{r.relative_diff_dept_his:.2%}",
                "差异级别": {"normal": "正常", "warning": "警告", "severe": "严重"}.get(r.severity.value, r.severity.value),
                "触发规则": "; ".join(r.triggered_rules) if r.triggered_rules else "",
            })

        df = pd.DataFrame(data)

        # 创建Excel工作簿
        wb = Workbook()

        # Sheet1: 差异明细
        ws = wb.active
        ws.title = "差异明细"

        # 写入表头
        for col_idx, col_name in enumerate(df.columns, 1):
            cell = ws.cell(row=1, column=col_idx, value=col_name)
            cell.fill = self.HEADER_FILL
            cell.font = self.HEADER_FONT
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = self.THIN_BORDER

        # 写入数据
        for row_idx, row_data in enumerate(df.values, 2):
            for col_idx, value in enumerate(row_data, 1):
                cell = ws.cell(row=row_idx, column=col_idx, value=value)
                cell.border = self.THIN_BORDER

                # 根据差异级别设置行颜色
                severity = df.iloc[row_idx - 2]["差异级别"]
                if severity == "警告":
                    cell.fill = self.WARNING_FILL
                elif severity == "严重":
                    cell.fill = self.SEVERE_FILL

        # 调整列宽
        for col_idx in range(1, len(df.columns) + 1):
            ws.column_dimensions[ws.cell(row=1, column=col_idx).column_letter].width = 15

        # Sheet2: 汇总统计
        ws_summary = wb.create_sheet(title="汇总统计")
        ws_summary.append(["耗材三系统一致性检测汇总报告"])
        ws_summary.append(["生成时间:", datetime.now().strftime("%Y-%m-%d %H:%M:%S")])
        ws_summary.append([])

        ws_summary.append(["汇总指标"])
        ws_summary.append(["总时段数", summary.total_periods])
        ws_summary.append(["正常数", summary.normal_count])
        ws_summary.append(["警告数", summary.warning_count])
        ws_summary.append(["严重数", summary.severe_count])
        ws_summary.append(["正常率", f"{summary.get_pass_rate():.2f}%"])
        ws_summary.append(["警告率", f"{summary.get_warning_rate():.2f}%"])
        ws_summary.append(["严重率", f"{summary.get_severe_rate():.2f}%"])
        ws_summary.append([])
        ws_summary.append(["偏差指标"])
        ws_summary.append(["最大绝对偏差", f"{summary.max_absolute_diff:.2f}"])
        ws_summary.append(["最大相对偏差", f"{summary.max_relative_diff:.2%}"])
        ws_summary.append(["最大比率偏差", f"{summary.max_ratio:.2%}"])

        # 样式化汇总表
        for row in ws_summary.iter_rows(min_row=1, max_row=1):
            for cell in row:
                cell.font = Font(bold=True, size=14)
        for row in ws_summary.iter_rows(min_row=3, max_row=3):
            for cell in row:
                cell.font = Font(bold=True)
        for row in ws_summary.iter_rows(min_row=11, max_row=11):
            for cell in row:
                cell.font = Font(bold=True)

        wb.save(output_path)
        return str(output_path)


class SummaryCsvExporter(ExporterBase):
    """汇总报告CSV导出器"""

    def export(
        self,
        summary: DiscrepancySummary,
        output_path: str = "summary_report.csv"
    ) -> str:
        """
        导出汇总报告到CSV

        Args:
            summary: 不一致检测汇总
            output_path: 输出文件路径

        Returns:
            输出文件路径
        """
        output_path = self._ensure_dir(output_path)

        rows = []

        # 添加汇总信息
        rows.append(["耗材三系统一致性检测汇总报告"])
        rows.append(["生成时间", datetime.now().strftime("%Y-%m-%d %H:%M:%S")])
        rows.append([])

        # 汇总指标
        rows.append(["汇总指标"])
        rows.append(["总时段数", summary.total_periods])
        rows.append(["正常数", summary.normal_count])
        rows.append(["警告数", summary.warning_count])
        rows.append(["严重数", summary.severe_count])
        rows.append(["正常率", f"{summary.get_pass_rate():.2f}%"])
        rows.append(["警告率", f"{summary.get_warning_rate():.2f}%"])
        rows.append(["严重率", f"{summary.get_severe_rate():.2f}%"])
        rows.append([])

        # 偏差指标
        rows.append(["偏差指标"])
        rows.append(["最大绝对偏差", f"{summary.max_absolute_diff:.2f}"])
        rows.append(["最大相对偏差", f"{summary.max_relative_diff:.2%}"])
        rows.append(["最大比率偏差", f"{summary.max_ratio:.2%}"])
        rows.append([])

        # 详细记录
        rows.append(["详细记录"])
        rows.append([
            "耗材名称", "时段", "库房数量", "申领数量", "HIS数量",
            "最大绝对偏差", "最大相对偏差", "差异级别", "触发规则"
        ])

        for r in summary.results:
            period_str = f"{r.period_start.strftime('%Y-%m-%d') if r.period_start else ''} - {r.period_end.strftime('%Y-%m-%d') if r.period_end else ''}"
            max_abs = max(r.absolute_diff_warehouse_his, r.absolute_diff_warehouse_dept, r.absolute_diff_dept_his)
            max_rel = max(r.relative_diff_warehouse_his, r.relative_diff_warehouse_dept, r.relative_diff_dept_his)

            rows.append([
                r.consumable_name,
                period_str,
                r.warehouse_quantity,
                r.department_quantity,
                r.his_quantity,
                f"{max_abs:.2f}",
                f"{max_rel:.2%}",
                {"normal": "正常", "warning": "警告", "severe": "严重"}.get(r.severity.value, r.severity.value),
                "; ".join(r.triggered_rules) if r.triggered_rules else "",
            ])

        # 写入CSV
        with open(output_path, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f)
            for row in rows:
                writer.writerow(row)

        return str(output_path)


class AttributionJsonExporter(ExporterBase):
    """归因分析JSON导出器"""

    def export(
        self,
        summary: AttributionSummary,
        output_path: str = "attribution_analysis.json"
    ) -> str:
        """
        导出归因分析到JSON

        Args:
            summary: 归因分析汇总
            output_path: 输出文件路径

        Returns:
            输出文件路径
        """
        output_path = self._ensure_dir(output_path)

        # 转换为可序列化格式
        export_data = {
            "report_info": {
                "generated_at": datetime.now().isoformat(),
                "report_type": "耗材差异归因分析报告",
            },
            "summary": {
                "total_discrepancies": summary.total_discrepancies,
                "distribution": summary.get_distribution(),
            },
            "results": [r.to_dict() for r in summary.results],
        }

        # 写入JSON
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(export_data, f, ensure_ascii=False, indent=2, default=str)

        return str(output_path)


def export_discrepancy_excel(
    summary: DiscrepancySummary,
    output_path: str = "discrepancy_report.xlsx",
    include_normal: bool = False
) -> str:
    """
    便捷函数：导出不一致明细到Excel

    Args:
        summary: 不一致检测汇总
        output_path: 输出文件路径
        include_normal: 是否包含正常记录

    Returns:
        输出文件路径
    """
    exporter = DiscrepancyExcelExporter()
    return exporter.export(summary, output_path, include_normal)


def export_summary_csv(
    summary: DiscrepancySummary,
    output_path: str = "summary_report.csv"
) -> str:
    """
    便捷函数：导出汇总报告到CSV

    Args:
        summary: 不一致检测汇总
        output_path: 输出文件路径

    Returns:
        输出文件路径
    """
    exporter = SummaryCsvExporter()
    return exporter.export(summary, output_path)


def export_attribution_json(
    summary: AttributionSummary,
    output_path: str = "attribution_analysis.json"
) -> str:
    """
    便捷函数：导出归因分析到JSON

    Args:
        summary: 归因分析汇总
        output_path: 输出文件路径

    Returns:
        输出文件路径
    """
    exporter = AttributionJsonExporter()
    return exporter.export(summary, output_path)


if __name__ == "__main__":
    # 测试导出功能
    from src.discrepancy_engine import DiscrepancySummary, DiscrepancyResult, SeverityLevel
    from src.attribution_engine import AttributionSummary, AttributionResult, AttributionType, ConfidenceLevel
    from datetime import datetime

    # 创建测试数据
    discrepancy_results = [
        DiscrepancyResult(
            consumable_id=1,
            consumable_name="一次性注射器",
            period_start=datetime(2026, 4, 1),
            period_end=datetime(2026, 4, 1),
            warehouse_quantity=100,
            department_quantity=95,
            his_quantity=98,
            severity=SeverityLevel.NORMAL,
        ),
        DiscrepancyResult(
            consumable_id=2,
            consumable_name="留置针",
            period_start=datetime(2026, 4, 1),
            period_end=datetime(2026, 4, 1),
            warehouse_quantity=200,
            department_quantity=50,
            his_quantity=48,
            severity=SeverityLevel.SEVERE,
            triggered_rules=["绝对偏差超阈值(10)", "相对偏差超阈值(5%)"],
        ),
    ]

    discrepancy_summary = DiscrepancySummary(
        total_periods=2,
        normal_count=1,
        warning_count=0,
        severe_count=1,
        max_absolute_diff=150,
        max_relative_diff=0.75,
        max_ratio=0.75,
        results=discrepancy_results,
    )

    # 创建归因数据
    attribution_results = [
        AttributionResult(
            consumable_id=2,
            consumable_name="留置针",
            period_start=datetime(2026, 4, 1),
            period_end=datetime(2026, 4, 1),
            warehouse_quantity=200,
            department_quantity=50,
            his_quantity=48,
            attribution_type=AttributionType.CODING_ERROR,
            confidence=ConfidenceLevel.HIGH,
            explanation="编码错误可能性高：库房系统数量明显偏大",
            evidence=["库房数量(200)占总量的70%以上"],
            suggestions=["建议检查库房系统中的耗材编码是否正确"],
        ),
    ]

    attribution_summary = AttributionSummary(
        total_discrepancies=1,
        coding_error_count=1,
        results=attribution_results,
    )

    # 测试导出
    print("测试Excel导出...")
    excel_path = export_discrepancy_excel(discrepancy_summary, "test_discrepancy.xlsx")
    print(f"Excel报告已生成: {excel_path}")

    print("\n测试CSV导出...")
    csv_path = export_summary_csv(discrepancy_summary, "test_summary.csv")
    print(f"CSV报告已生成: {csv_path}")

    print("\n测试JSON导出...")
    json_path = export_attribution_json(attribution_summary, "test_attribution.json")
    print(f"JSON报告已生成: {json_path}")

    print("\n所有导出测试完成!")