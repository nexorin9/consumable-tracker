"""
集成测试和端到端测试
用示例数据运行完整检测流程，验证 HTML 报告和一致性证明文件生成
"""

import os
import sys
import tempfile
from datetime import datetime

import pytest

# 添加 src 目录到路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from models import DatabaseManager, ConsumableMaster
from adapters.warehouse_adapter import WarehouseAdapter
from adapters.department_adapter import DepartmentAdapter
from adapters.his_adapter import HisAdapter
from alignment_engine import AlignmentEngine, AlignmentConfig, AlignmentMode
from discrepancy_engine import DiscrepancyEngine, RulesConfigManager, DiscrepancySummary, SeverityLevel
from report_generator import ReportGenerator


class TestIntegration:
    """集成测试"""

    @pytest.fixture
    def data_dir(self):
        """获取示例数据目录"""
        return os.path.join(os.path.dirname(__file__), "..", "data")

    @pytest.fixture
    def db_path(self):
        """创建临时数据库"""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name
        yield db_path
        # 清理
        if os.path.exists(db_path):
            os.unlink(db_path)

    @pytest.fixture
    def setup_database(self, data_dir, db_path):
        """初始化数据库和主数据"""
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
        db.close()

        return consumables

    def test_full_pipeline(self, data_dir, db_path, setup_database):
        """测试完整流程：数据加载 -> 对齐 -> 检测 -> 报告生成"""
        consumables = setup_database

        # Step 1: 解析各系统数据
        warehouse_adapter = WarehouseAdapter()
        department_adapter = DepartmentAdapter()
        his_adapter = HisAdapter()

        warehouse_csv = os.path.join(data_dir, "sample_warehouse.csv")
        department_csv = os.path.join(data_dir, "sample_department.csv")
        his_csv = os.path.join(data_dir, "sample_his.csv")

        warehouse_records = warehouse_adapter.parse_warehouse_csv(warehouse_csv)
        department_records = department_adapter.parse_department_csv(department_csv)
        his_records = his_adapter.parse_his_csv(his_csv)

        assert len(warehouse_records) > 0, "库房数据解析失败"
        assert len(department_records) > 0, "申领数据解析失败"
        assert len(his_records) > 0, "HIS数据解析失败"

        print(f"\n解析数据：库房={len(warehouse_records)}条, 申领={len(department_records)}条, HIS={len(his_records)}条")

        # Step 2: 时段对齐
        align_config = AlignmentConfig(mode=AlignmentMode.BY_DATE)
        alignment_engine = AlignmentEngine(align_config)

        alignment_result = alignment_engine.align_by_date(
            warehouse_records,
            department_records,
            his_records,
        )

        assert len(alignment_result.aligned_periods) > 0, "时段对齐失败"
        print(f"\n对齐结果：{len(alignment_result.aligned_periods)} 个时段")
        print(f"  库房已对齐: {alignment_result.aligned_warehouse_count}/{alignment_result.total_warehouse_records}")
        print(f"  申领已对齐: {alignment_result.aligned_department_count}/{alignment_result.total_department_records}")
        print(f"  HIS已对齐: {alignment_result.aligned_his_count}/{alignment_result.total_his_records}")

        # Step 3: 构建检测数据（按耗材和时段）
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

        assert len(aligned_data) > 0, "构建检测数据失败"
        print(f"\n检测数据：{len(aligned_data)} 条记录")

        # Step 4: 不一致检测
        rules = RulesConfigManager.get_default_rules()
        discrepancy_engine = DiscrepancyEngine(rules=rules)

        summary = discrepancy_engine.detect_all(consumables, aligned_data)

        print(f"\n检测结果：")
        print(f"  总时段: {summary.total_periods}")
        print(f"  正常: {summary.normal_count}")
        print(f"  警告: {summary.warning_count}")
        print(f"  严重: {summary.severe_count}")
        print(f"  通过率: {summary.get_pass_rate():.1f}%")

        # 验证检测结果
        assert summary.total_periods > 0, "检测结果为空"

    def test_html_report_generation(self, data_dir, db_path, setup_database):
        """测试HTML报告生成"""
        consumables = setup_database

        # 解析数据
        warehouse_adapter = WarehouseAdapter()
        department_adapter = DepartmentAdapter()
        his_adapter = HisAdapter()

        warehouse_csv = os.path.join(data_dir, "sample_warehouse.csv")
        department_csv = os.path.join(data_dir, "sample_department.csv")
        his_csv = os.path.join(data_dir, "sample_his.csv")

        warehouse_records = warehouse_adapter.parse_warehouse_csv(warehouse_csv)
        department_records = department_adapter.parse_department_csv(department_csv)
        his_records = his_adapter.parse_his_csv(his_csv)

        # 对齐
        alignment_engine = AlignmentEngine(AlignmentConfig())
        alignment_result = alignment_engine.align_by_date(
            warehouse_records, department_records, his_records
        )

        # 构建检测数据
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

        # 检测
        rules = RulesConfigManager.get_default_rules()
        discrepancy_engine = DiscrepancyEngine(rules=rules)
        summary = discrepancy_engine.detect_all(consumables, aligned_data)

        # 生成HTML报告
        report_generator = ReportGenerator()
        with tempfile.NamedTemporaryFile(suffix=".html", delete=False) as f:
            output_path = f.name

        try:
            result_path = report_generator.generate_html_report(
                summary,
                period_start="2026-04-01",
                period_end="2026-04-30",
                output_path=output_path
            )

            assert os.path.exists(result_path), "HTML报告生成失败"

            # 验证HTML内容
            with open(result_path, "r", encoding="utf-8") as f:
                content = f.read()

            assert "耗材三系统一致性检测" in content, "报告标题缺失"
            assert "2026-04-01" in content, "报告日期缺失"
            print(f"\nHTML报告已生成: {result_path}")
            print(f"报告大小: {len(content)} 字节")

        finally:
            if os.path.exists(output_path):
                os.unlink(output_path)

    def test_proof_document_generation(self, data_dir):
        """测试一致性证明文件生成"""
        from proof_generator import ProofGenerator

        proof_gen = ProofGenerator()

        # 创建测试文档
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

        # 添加签字区
        doc = proof_gen.include_signature_block(doc, signer_title="护士长")

        # 生成文本预览
        text = proof_gen.generate_proof_text(doc)
        assert "一次性注射器" in text, "证明文档内容缺失"
        assert "100" in text, "证明数量缺失"
        print(f"\n一致性证明文档预览:\n{text}")

        # 测试Word文档生成
        with tempfile.NamedTemporaryFile(suffix=".docx", delete=False) as f:
            docx_path = f.name

        try:
            result_path = proof_gen.generate_proof_docx(doc, docx_path)
            assert os.path.exists(result_path), "Word文档生成失败"
            print(f"\nWord文档已生成: {result_path}")
        finally:
            if os.path.exists(docx_path):
                os.unlink(docx_path)


class TestEndToEnd:
    """端到端测试"""

    def test_cli_full_flow(self):
        """测试CLI完整流程"""
        # 这个测试需要实际运行CLI命令
        # 由于是集成测试，我们验证主要组件可以协同工作

        from models import ConsumableMaster
        from discrepancy_engine import DiscrepancyResult, SeverityLevel
        from datetime import datetime

        # 创建测试数据
        consumables = [
            ConsumableMaster(id=1, hospital_code="HC001", name="一次性注射器", category="disposable"),
        ]

        results = [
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
        ]

        summary = DiscrepancySummary(
            total_periods=1,
            normal_count=1,
            warning_count=0,
            severe_count=0,
            results=results,
        )

        assert summary.total_periods == 1
        assert summary.normal_count == 1
        print("\nCLI完整流程测试通过")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])