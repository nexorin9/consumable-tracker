"""
耗材消耗一致性证明文件生成器
生成符合飞检要求的一致性证明文档（含三系统消耗量汇总、差异说明、护士长签字区）
"""

import json
from dataclasses import dataclass, asdict
from datetime import datetime
from typing import Optional, List, Dict
from pathlib import Path


@dataclass
class ProofDocument:
    """一致性证明文档数据结构"""
    title: str = ""
    hospital_name: str = ""
    department_name: str = ""
    report_date: Optional[datetime] = None
    period_start: Optional[datetime] = None
    period_end: Optional[datetime] = None
    consumable_name: str = ""
    consumable_spec: str = ""
    consumable_unit: str = ""

    warehouse_quantity: float = 0  # 库房系统消耗量
    department_quantity: float = 0  # 护理站申领量
    his_quantity: float = 0  # HIS计费量

    warehouse_minus_his: float = 0  # 库房-HIS差异
    department_minus_his: float = 0  # 护理站-HIS差异
    warehouse_minus_dept: float = 0  # 库房-护理站差异

    is_consistent: bool = True
    severity: str = "normal"  # normal/warning/severe
    notes: str = ""

    signature_name: str = ""
    signature_title: str = ""
    signature_date: Optional[datetime] = None

    def to_dict(self) -> dict:
        return {
            "title": self.title,
            "hospital_name": self.hospital_name,
            "department_name": self.department_name,
            "report_date": self.report_date.isoformat() if self.report_date else None,
            "period_start": self.period_start.isoformat() if self.period_start else None,
            "period_end": self.period_end.isoformat() if self.period_end else None,
            "consumable_name": self.consumable_name,
            "consumable_spec": self.consumable_spec,
            "consumable_unit": self.consumable_unit,
            "warehouse_quantity": self.warehouse_quantity,
            "department_quantity": self.department_quantity,
            "his_quantity": self.his_quantity,
            "warehouse_minus_his": self.warehouse_minus_his,
            "department_minus_his": self.department_minus_his,
            "warehouse_minus_dept": self.warehouse_minus_dept,
            "is_consistent": self.is_consistent,
            "severity": self.severity,
            "notes": self.notes,
            "signature_name": self.signature_name,
            "signature_title": self.signature_title,
            "signature_date": self.signature_date.isoformat() if self.signature_date else None,
        }


class ProofGenerator:
    """一致性证明文件生成器"""

    def __init__(self, db_manager=None):
        self.db_manager = db_manager

    def build_proof_document(
        self,
        consumable_name: str,
        consumable_spec: str,
        consumable_unit: str,
        warehouse_qty: float,
        department_qty: float,
        his_qty: float,
        period_start: datetime,
        period_end: datetime,
        hospital_name: str = "某医院",
        department_name: str = "某科室",
        notes: str = "",
    ) -> ProofDocument:
        """构建证明文档对象"""
        doc = ProofDocument()
        doc.title = "耗材消耗一致性证明"
        doc.hospital_name = hospital_name
        doc.department_name = department_name
        doc.report_date = datetime.now()
        doc.period_start = period_start
        doc.period_end = period_end
        doc.consumable_name = consumable_name
        doc.consumable_spec = consumable_spec
        doc.consumable_unit = consumable_unit

        doc.warehouse_quantity = warehouse_qty
        doc.department_quantity = department_qty
        doc.his_quantity = his_qty

        doc.warehouse_minus_his = round(warehouse_qty - his_qty, 2)
        doc.department_minus_his = round(department_qty - his_qty, 2)
        doc.warehouse_minus_dept = round(warehouse_qty - department_qty, 2)

        # 判断一致性（允许±5%偏差）
        max_diff = max(
            abs(doc.warehouse_minus_his),
            abs(doc.department_minus_his),
            abs(doc.warehouse_minus_dept)
        )
        ref_qty = max(his_qty, department_qty, warehouse_qty, 1)

        if max_diff / ref_qty <= 0.05:
            doc.is_consistent = True
            doc.severity = "normal"
        elif max_diff / ref_qty <= 0.15:
            doc.is_consistent = False
            doc.severity = "warning"
        else:
            doc.is_consistent = False
            doc.severity = "severe"

        doc.notes = notes
        return doc

    def include_signature_block(
        self,
        doc: ProofDocument,
        signer_name: str = "",
        signer_title: str = "护士长",
    ) -> ProofDocument:
        """添加签字盖章区域"""
        doc.signature_name = signer_name or doc.signature_name
        doc.signature_title = signer_title
        doc.signature_date = datetime.now()
        return doc

    def _get_discrepancy_explanation(self, doc: ProofDocument) -> str:
        """生成差异说明文本"""
        explanations = []

        wh_his = doc.warehouse_minus_his
        dept_his = doc.department_minus_his
        wh_dept = doc.warehouse_minus_dept

        if wh_his > 0:
            explanations.append(f"库房系统消耗量高于HIS计费量{wh_his}{doc.consumable_unit}，可能存在库房已出库但计费未执行的情况。")
        elif wh_his < 0:
            explanations.append(f"HIS计费量高于库房系统消耗量{abs(wh_his)}{doc.consumable_unit}，可能存在计费先行但库房出库滞后的情况。")

        if dept_his > 0:
            explanations.append(f"护理站申领量高于HIS计费量{dept_his}{doc.consumable_unit}，可能存在申领未计费或计费未执行的情况。")
        elif dept_his < 0:
            explanations.append(f"HIS计费量高于护理站申领量{abs(dept_his)}{doc.consumable_unit}，可能存在无申领记录但已计费的情况。")

        if wh_dept > 0:
            explanations.append(f"库房系统消耗量高于护理站申领量{wh_dept}{doc.consumable_unit}，建议核查科室领用与库房出库是否一致。")
        elif wh_dept < 0:
            explanations.append(f"护理站申领量高于库房系统消耗量{abs(wh_dept)}{doc.consumable_unit}，建议核查库房库存与科室申领是否一致。")

        if not explanations:
            explanations.append("三系统消耗量基本一致，未发现明显差异。")

        return "；".join(explanations)

    def _get_verification_suggestions(self, doc: ProofDocument) -> List[str]:
        """生成核查建议"""
        suggestions = []

        if doc.severity == "severe":
            suggestions.append("【严重】差异超过15%，建议立即开展专项核查")
            suggestions.append("1. 追溯原始单据，核对出库时间与计费时间")
            suggestions.append("2. 检查是否存在计费错误或漏费情况")
            suggestions.append("3. 核实科室是否存在多领或少领情况")
            suggestions.append("4. 如涉及医保费用，建议启动医保合规审查")
        elif doc.severity == "warning":
            suggestions.append("【警告】差异在5%-15%之间，建议进行专项核查")
            suggestions.append("1. 核对近期出入库记录与计费明细")
            suggestions.append("2. 检查是否存在时间差导致的暂时性差异")
            suggestions.append("3. 确认耗材使用流程是否规范")
        else:
            suggestions.append("【正常】差异在可接受范围内（≤5%），维持常规监控")

        return suggestions

    def generate_proof_text(self, doc: ProofDocument) -> str:
        """生成纯文本格式的证明文档（用于调试或简单输出）"""
        lines = []
        lines.append("=" * 60)
        lines.append(f"{doc.title}")
        lines.append("=" * 60)
        lines.append(f"医疗机构：{doc.hospital_name}")
        lines.append(f"科室/病区：{doc.department_name}")
        lines.append(f"报告日期：{doc.report_date.strftime('%Y年%m月%d日') if doc.report_date else ''}")
        lines.append(f"核查时段：{doc.period_start.strftime('%Y年%m月%d日') if doc.period_start else ''} 至 {doc.period_end.strftime('%Y年%m月%d日') if doc.period_end else ''}")
        lines.append("")
        lines.append("-" * 60)
        lines.append("耗材信息")
        lines.append("-" * 60)
        lines.append(f"名称：{doc.consumable_name}")
        lines.append(f"规格：{doc.consumable_spec}")
        lines.append(f"单位：{doc.consumable_unit}")
        lines.append("")
        lines.append("-" * 60)
        lines.append("三系统消耗量汇总")
        lines.append("-" * 60)
        lines.append(f"库房系统消耗量：{doc.warehouse_quantity} {doc.consumable_unit}")
        lines.append(f"护理站申领量：{doc.department_quantity} {doc.consumable_unit}")
        lines.append(f"HIS计费量：{doc.his_quantity} {doc.consumable_unit}")
        lines.append("")
        lines.append("-" * 60)
        lines.append("差异分析")
        lines.append("-" * 60)
        lines.append(f"库房 - HIS差异：{doc.warehouse_minus_his:+.2f} {doc.consumable_unit}")
        lines.append(f"护理站 - HIS差异：{doc.department_minus_his:+.2f} {doc.consumable_unit}")
        lines.append(f"库房 - 护理站差异：{doc.warehouse_minus_dept:+.2f} {doc.consumable_unit}")
        lines.append("")
        lines.append("-" * 60)
        lines.append("差异说明")
        lines.append("-" * 60)
        lines.append(self._get_discrepancy_explanation(doc))
        lines.append("")
        lines.append("-" * 60)
        lines.append("核查建议")
        lines.append("-" * 60)
        for suggestion in self._get_verification_suggestions(doc):
            lines.append(suggestion)
        lines.append("")
        lines.append("-" * 60)
        lines.append("签字确认")
        lines.append("-" * 60)
        lines.append(f"核查人签字：____________________")
        lines.append(f"职务/职称：{doc.signature_title}")
        lines.append(f"签字日期：____________________")
        lines.append("=" * 60)
        return "\n".join(lines)

    def generate_proof_docx(self, doc: ProofDocument, output_path: str) -> bool:
        """生成 Word 证明文件"""
        try:
            from docx import Document
            from docx.shared import Pt, Inches, RGBColor
            from docx.enum.text import WD_ALIGN_PARAGRAPH
            from docx.enum.table import WD_TABLE_ALIGNMENT
            from docx.oxml.ns import qn
        except ImportError:
            print("python-docx not installed, using text fallback")
            return self._generate_proof_text_fallback(doc, output_path)

        doc_word = Document()

        # 设置中文字体
        doc_word.styles['Normal'].font.name = 'Microsoft YaHei'
        doc_word.styles['Normal']._element.rPr.rFonts.set(qn('w:eastAsia'), 'Microsoft YaHei')

        # 标题
        title = doc_word.add_heading(doc.title, level=0)
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER

        # 基本信息表
        doc_word.add_heading('基本信息', level=1)
        table = doc_word.add_table(rows=4, cols=2)
        table.style = 'Table Grid'
        table.alignment = WD_TABLE_ALIGNMENT.CENTER

        info_data = [
            ("医疗机构", doc.hospital_name),
            ("科室/病区", doc.department_name),
            ("报告日期", doc.report_date.strftime('%Y年%m月%d日') if doc.report_date else ''),
            ("核查时段", f"{doc.period_start.strftime('%Y年%m月%d日') if doc.period_start else ''} 至 {doc.period_end.strftime('%Y年%m月%d日') if doc.period_end else ''}"),
        ]
        for i, (key, value) in enumerate(info_data):
            table.rows[i].cells[0].text = key
            table.rows[i].cells[1].text = value

        # 耗材信息
        doc_word.add_heading('耗材信息', level=1)
        table2 = doc_word.add_table(rows=3, cols=2)
        table2.style = 'Table Grid'
        consumable_info = [
            ("名称", doc.consumable_name),
            ("规格", doc.consumable_spec),
            ("单位", doc.consumable_unit),
        ]
        for i, (key, value) in enumerate(consumable_info):
            table2.rows[i].cells[0].text = key
            table2.rows[i].cells[1].text = value

        # 三系统消耗量汇总
        doc_word.add_heading('三系统消耗量汇总', level=1)
        table3 = doc_word.add_table(rows=4, cols=2)
        table3.style = 'Table Grid'
        qty_data = [
            ("库房系统消耗量", f"{doc.warehouse_quantity} {doc.consumable_unit}"),
            ("护理站申领量", f"{doc.department_quantity} {doc.consumable_unit}"),
            ("HIS计费量", f"{doc.his_quantity} {doc.consumable_unit}"),
            ("", ""),
        ]
        for i, (key, value) in enumerate(qty_data):
            table3.rows[i].cells[0].text = key
            table3.rows[i].cells[1].text = value

        # 差异分析
        doc_word.add_heading('差异分析', level=1)
        table4 = doc_word.add_table(rows=4, cols=2)
        table4.style = 'Table Grid'
        diff_data = [
            ("库房 - HIS差异", f"{doc.warehouse_minus_his:+.2f} {doc.consumable_unit}"),
            ("护理站 - HIS差异", f"{doc.department_minus_his:+.2f} {doc.consumable_unit}"),
            ("库房 - 护理站差异", f"{doc.warehouse_minus_dept:+.2f} {doc.consumable_unit}"),
            ("一致性结论", f"{'正常' if doc.is_consistent else '异常'}")
        ]
        for i, (key, value) in enumerate(diff_data):
            table4.rows[i].cells[0].text = key
            table4.rows[i].cells[1].text = value

        # 差异说明
        doc_word.add_heading('差异说明', level=1)
        p = doc_word.add_paragraph(self._get_discrepancy_explanation(doc))

        # 核查建议
        doc_word.add_heading('核查建议', level=1)
        for suggestion in self._get_verification_suggestions(doc):
            doc_word.add_paragraph(suggestion)

        # 签字区
        doc_word.add_heading('签字确认', level=1)
        table5 = doc_word.add_table(rows=3, cols=2)
        table5.style = 'Table Grid'
        sig_data = [
            ("核查人签字", "____________________"),
            ("职务/职称", doc.signature_title),
            ("签字日期", "____________________"),
        ]
        for i, (key, value) in enumerate(sig_data):
            table5.rows[i].cells[0].text = key
            table5.rows[i].cells[1].text = value

        doc_word.save(output_path)
        return True

    def generate_proof_pdf(self, doc: ProofDocument, output_path: str) -> bool:
        """生成 PDF 证明文件"""
        try:
            from reportlab.lib.pagesizes import A4
            from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
            from reportlab.lib.units import mm
            from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak
            from reportlab.lib import colors
            from reportlab.pdfbase import pdfmetrics
            from reportlab.pdfbase.ttfonts import TTFont
        except ImportError:
            print("reportlab not installed, using docx fallback")
            return self.generate_proof_docx(doc, output_path.replace('.pdf', '.docx'))

        # 注册中文字体（如果可用）
        try:
            pdfmetrics.registerFont(TTFont('MicrosoftYaHei', 'msyh.ttc'))
            font_name = 'MicrosoftYaHei'
        except Exception:
            font_name = 'Helvetica'

        # 创建PDF
        pdf_doc = SimpleDocTemplate(
            output_path,
            pagesize=A4,
            rightMargin=20*mm,
            leftMargin=20*mm,
            topMargin=20*mm,
            bottomMargin=20*mm
        )

        styles = getSampleStyleSheet()
        styles.add(ParagraphStyle(
            name='ChineseTitle',
            fontName=font_name,
            fontSize=18,
            alignment=1,  # CENTER
            spaceAfter=20,
        ))
        styles.add(ParagraphStyle(
            name='ChineseBody',
            fontName=font_name,
            fontSize=10,
            spaceAfter=10,
        ))

        story = []

        # 标题
        story.append(Paragraph(doc.title, styles['ChineseTitle']))
        story.append(Spacer(1, 10*mm))

        # 基本信息
        story.append(Paragraph('<b>基本信息</b>', styles['ChineseBody']))
        info_data = [
            ['医疗机构', doc.hospital_name],
            ['科室/病区', doc.department_name],
            ['报告日期', doc.report_date.strftime('%Y年%m月%d日') if doc.report_date else ''],
            ['核查时段', f"{doc.period_start.strftime('%Y年%m月%d日') if doc.period_start else ''} 至 {doc.period_end.strftime('%Y年%m月%d日') if doc.period_end else ''}" ],
        ]
        t = Table(info_data, colWidths=[50*mm, 120*mm])
        t.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (-1, -1), font_name),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('ALIGN', (0, 0), (0, -1), 'RIGHT'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ]))
        story.append(t)
        story.append(Spacer(1, 10*mm))

        # 耗材信息
        story.append(Paragraph('<b>耗材信息</b>', styles['ChineseBody']))
        consumable_data = [
            ['名称', doc.consumable_name],
            ['规格', doc.consumable_spec],
            ['单位', doc.consumable_unit],
        ]
        t2 = Table(consumable_data, colWidths=[50*mm, 120*mm])
        t2.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (-1, -1), font_name),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ]))
        story.append(t2)
        story.append(Spacer(1, 10*mm))

        # 三系统消耗量
        story.append(Paragraph('<b>三系统消耗量汇总</b>', styles['ChineseBody']))
        qty_data = [
            ['库房系统消耗量', f'{doc.warehouse_quantity} {doc.consumable_unit}'],
            ['护理站申领量', f'{doc.department_quantity} {doc.consumable_unit}'],
            ['HIS计费量', f'{doc.his_quantity} {doc.consumable_unit}'],
        ]
        t3 = Table(qty_data, colWidths=[50*mm, 120*mm])
        t3.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (-1, -1), font_name),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ]))
        story.append(t3)
        story.append(Spacer(1, 10*mm))

        # 差异分析
        story.append(Paragraph('<b>差异分析</b>', styles['ChineseBody']))
        diff_data = [
            ['库房 - HIS差异', f'{doc.warehouse_minus_his:+.2f} {doc.consumable_unit}'],
            ['护理站 - HIS差异', f'{doc.department_minus_his:+.2f} {doc.consumable_unit}'],
            ['库房 - 护理站差异', f'{doc.warehouse_minus_dept:+.2f} {doc.consumable_unit}'],
            ['一致性结论', '正常' if doc.is_consistent else '异常'],
        ]
        t4 = Table(diff_data, colWidths=[50*mm, 120*mm])
        t4.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (-1, -1), font_name),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ]))
        story.append(t4)
        story.append(Spacer(1, 10*mm))

        # 差异说明
        story.append(Paragraph('<b>差异说明</b>', styles['ChineseBody']))
        story.append(Paragraph(self._get_discrepancy_explanation(doc), styles['ChineseBody']))
        story.append(Spacer(1, 10*mm))

        # 核查建议
        story.append(Paragraph('<b>核查建议</b>', styles['ChineseBody']))
        for suggestion in self._get_verification_suggestions(doc):
            story.append(Paragraph(suggestion, styles['ChineseBody']))
        story.append(Spacer(1, 10*mm))

        # 签字区
        story.append(Paragraph('<b>签字确认</b>', styles['ChineseBody']))
        sig_data = [
            ['核查人签字', '____________________'],
            ['职务/职称', doc.signature_title],
            ['签字日期', '____________________'],
        ]
        t5 = Table(sig_data, colWidths=[50*mm, 120*mm])
        t5.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (-1, -1), font_name),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ]))
        story.append(t5)

        pdf_doc.build(story)
        return True

    def _generate_proof_text_fallback(self, doc: ProofDocument, output_path: str) -> bool:
        """生成纯文本格式的证明文档（降级方案）"""
        text = self.generate_proof_text(doc)
        with open(output_path.replace('.pdf', '.txt').replace('.docx', '.txt'), 'w', encoding='utf-8') as f:
            f.write(text)
        return True


if __name__ == "__main__":
    # 测试证明文档生成
    generator = ProofGenerator()

    # 构建测试文档
    doc = generator.build_proof_document(
        consumable_name="一次性注射器",
        consumable_spec="5ml",
        consumable_unit="支",
        warehouse_qty=1000,
        department_qty=950,
        his_qty=980,
        period_start=datetime(2026, 4, 1),
        period_end=datetime(2026, 4, 30),
        hospital_name="某市人民医院",
        department_name="内科一病区",
    )

    # 添加签字区
    doc = generator.include_signature_block(doc, signer_title="护士长")

    # 输出文本版本
    print(generator.generate_proof_text(doc))

    # 生成 docx
    generator.generate_proof_docx(doc, "test_proof.docx")
    print("已生成 test_proof.docx")
