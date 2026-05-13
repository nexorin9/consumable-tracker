"""
数据库初始化脚本
用于创建数据库表结构和初始数据
"""

import sys
import os

# 添加src目录到路径以便导入models
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from models import DatabaseManager, ConsumableMaster, DiscrepancyRule


def init_database(db_path: str = "consumables.db", with_sample_data: bool = False):
    """
    初始化数据库

    Args:
        db_path: 数据库文件路径
        with_sample_data: 是否添加示例数据
    """
    print(f"初始化数据库: {db_path}")

    db = DatabaseManager(db_path)
    db.connect()
    db.init_database()
    print("✓ 数据库表结构创建成功")

    if with_sample_data:
        print("✓ 正在添加示例数据...")
        add_sample_data(db)

    db.close()
    print("✓ 数据库初始化完成")


def add_sample_data(db: DatabaseManager):
    """添加示例数据"""
    # 添加示例耗材
    sample_consumables = [
        ConsumableMaster(
            hospital_code="HC001",
            warehouse_code="WH001",
            billing_code="BILL001",
            department_code="DEPT001",
            name="一次性注射器",
            spec="5ml",
            unit="支",
            category="disposable",
            default_threshold=0.05
        ),
        ConsumableMaster(
            hospital_code="HC002",
            warehouse_code="WH002",
            billing_code="BILL002",
            department_code="DEPT002",
            name="输液器",
            spec="一次性",
            unit="套",
            category="disposable",
            default_threshold=0.05
        ),
        ConsumableMaster(
            hospital_code="HC003",
            warehouse_code="WH003",
            billing_code="BILL003",
            department_code="DEPT003",
            name="留置针",
            spec="22G",
            unit="支",
            category="disposable",
            default_threshold=0.03
        ),
        ConsumableMaster(
            hospital_code="HC004",
            warehouse_code="WH004",
            billing_code="BILL004",
            department_code="DEPT004",
            name="心电图电极",
            spec="成人",
            unit="个",
            category="disposable",
            default_threshold=0.10
        ),
        ConsumableMaster(
            hospital_code="HC005",
            warehouse_code="WH005",
            billing_code="BILL005",
            department_code="DEPT005",
            name="纱布",
            spec="10x10cm",
            unit="块",
            category="packaging",
            default_threshold=0.08
        ),
    ]

    for consumable in sample_consumables:
        db.save_consumable(consumable)
        print(f"  - 添加耗材: {consumable.name}")

    # 添加默认检测规则
    default_rules = [
        DiscrepancyRule(
            category="disposable",
            absolute_threshold=5,
            relative_threshold=0.05,
            ratio_warning=0.10,
            ratio_severe=0.20
        ),
        DiscrepancyRule(
            category="implant",
            absolute_threshold=2,
            relative_threshold=0.03,
            ratio_warning=0.05,
            ratio_severe=0.10
        ),
        DiscrepancyRule(
            category="reagent",
            absolute_threshold=10,
            relative_threshold=0.08,
            ratio_warning=0.15,
            ratio_severe=0.25
        ),
    ]

    for rule in default_rules:
        print(f"  - 添加规则: {rule.category}")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="初始化耗材追踪数据库")
    parser.add_argument("--db", default="consumables.db", help="数据库文件路径")
    parser.add_argument("--sample", action="store_true", help="添加示例数据")
    args = parser.parse_args()

    init_database(args.db, args.sample)