"""
端到端测试脚本
使用示例数据运行完整检测流程并生成报告
"""

import os
import sys

# 添加 src 目录到路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from models import DatabaseManager, ConsumableMaster
from adapters.warehouse_adapter import WarehouseAdapter
from adapters.department_adapter import DepartmentAdapter
from adapters.his_adapter import HisAdapter
from alignment_engine import AlignmentEngine, AlignmentConfig, AlignmentMode
from discrepancy_engine import DiscrepancyEngine, RulesConfigManager
from report_generator import ReportGenerator
from proof_generator import ProofGenerator
from datetime import datetime


def main():
    """运行端到端测试"""
    print("=" * 60)
    print("耗材三系统一致性检测器 - 端到端测试")
    print("=" * 60)

    # 获取数据目录
    data_dir = os.path.join(os.path.dirname(__file__), "..", "data")
    db_path = "test_e2e.db"

    # 清理旧数据
    if os.path.exists(db_path):
        os.unlink(db_path)

    # Step 1: 初始化数据库
    print("\n[Step 1] 初始化数据库...")
    db = DatabaseManager(db_path)
    db.connect()
    db.init_database()

    # 导入主数据
    master_csv = os.path.join(data_dir, "sample_master.csv")
    import pandas as pd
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
    print(f"  已加载 {len(consumables)} 条耗材主数据")

    # Step 2: 解析各系统数据
    print("\n[Step 2] 解析各系统数据...")
    warehouse_adapter = WarehouseAdapter()
    department_adapter = DepartmentAdapter()
    his_adapter = HisAdapter()

    warehouse_csv = os.path.join(data_dir, "sample_warehouse.csv")
    department_csv = os.path.join(data_dir, "sample_department.csv")
    his_csv = os.path.join(data_dir, "sample_his.csv")

    warehouse_records = warehouse_adapter.parse_warehouse_csv(warehouse_csv)
    department_records = department_adapter.parse_department_csv(department_csv)
    his_records = his_adapter.parse_his_csv(his_csv)

    print(f"  库房数据: {len(warehouse_records)} 条")
    print(f"  申领数据: {len(department_records)} 条")
    print(f"  HIS数据: {len(his_records)} 条")

    # Step 3: 时段对齐
    print("\n[Step 3] 执行时段对齐...")
    align_config = AlignmentConfig(mode=AlignmentMode.BY_DATE)
    alignment_engine = AlignmentEngine(align_config)

    alignment_result = alignment_engine.align_by_date(
        warehouse_records,
        department_records,
        his_records,
    )

    print(f"  对齐时段数: {len(alignment_result.aligned_periods)}")
    print(f"  库房已对齐: {alignment_result.aligned_warehouse_count}/{alignment_result.total_warehouse_records}")
    print(f"  申领已对齐: {alignment_result.aligned_department_count}/{alignment_result.total_department_records}")
    print(f"  HIS已对齐: {alignment_result.aligned_his_count}/{alignment_result.total_his_records}")

    # Step 4: 构建检测数据
    print("\n[Step 4] 构建检测数据...")
    aligned_data = []
    for period in alignment_result.aligned_periods:
        for consumable in consumables:
            aligned_data.append({
                "consumable_id": consumable.id,
                "consumable_name": consumable.name,
                "period_start": period.period_start,
                "period_end": period.period_end,
                "warehouse_quantity": period.warehouse_quantity,
                "department_quantity": period.department_quantity,
                "his_quantity": period.his_quantity,
            })

    print(f"  检测数据: {len(aligned_data)} 条")

    # Step 5: 不一致检测
    print("\n[Step 5] 执行不一致检测...")
    rules = RulesConfigManager.get_default_rules()
    discrepancy_engine = DiscrepancyEngine(rules=rules)
    summary = discrepancy_engine.detect_all(consumables, aligned_data)

    print(f"  检测结果:")
    print(f"    总时段: {summary.total_periods}")
    print(f"    正常: {summary.normal_count}")
    print(f"    警告: {summary.warning_count}")
    print(f"    严重: {summary.severe_count}")
    print(f"    通过率: {summary.get_pass_rate():.1f}%")

    # Step 6: 生成HTML报告
    print("\n[Step 6] 生成HTML报告...")
    report_generator = ReportGenerator()
    output_html = "test_report.html"
    report_path = report_generator.generate_html_report(
        summary,
        period_start="2026-04-01",
        period_end="2026-04-30",
        output_path=output_html
    )
    print(f"  报告已生成: {report_path}")

    # Step 7: 生成一致性证明文档
    print("\n[Step 7] 生成一致性证明文档...")
    proof_gen = ProofGenerator()
    doc = proof_gen.build_proof_document(
        consumable_name="一次性注射器",
        consumable_spec="5ml",
        consumable_unit="支",
        warehouse_qty=100,
        department_qty=95,
        his_qty=98,
        period_start=datetime(2026, 4, 1),
        period_end=datetime(2026, 4, 30),
        hospital_name="某医院",
        department_name="内科",
    )
    doc = proof_gen.include_signature_block(doc, signer_title="护士长")

    # 生成Word文档
    output_docx = "test_proof.docx"
    docx_path = proof_gen.generate_proof_docx(doc, output_docx)
    print(f"  Word文档已生成: {docx_path}")

    # 输出文本预览
    text = proof_gen.generate_proof_text(doc)
    print(f"\n  一致性证明文档预览:\n{text}")

    # 清理
    db.close()
    if os.path.exists(db_path):
        os.unlink(db_path)

    print("\n" + "=" * 60)
    print("端到端测试完成!")
    print("=" * 60)


if __name__ == "__main__":
    main()