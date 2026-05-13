"""
增量检测模块
支持只检测新增或变化的数据，适用于定时任务场景
"""

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict, Any
from dataclasses import dataclass, asdict

from src.models import ConsumableMaster
from src.adapters.warehouse_adapter import WarehouseRecord
from src.adapters.department_adapter import DepartmentRecord
from src.adapters.his_adapter import HisRecord


@dataclass
class Checkpoint:
    """检测点数据"""
    checkpoint_id: str
    created_at: str
    last_warehouse_timestamp: Optional[str]
    last_department_timestamp: Optional[str]
    last_his_timestamp: Optional[str]
    last_warehouse_hash: str
    last_department_hash: str
    last_his_hash: str
    total_records_processed: int
    metadata: Dict[str, Any]

    def to_dict(self) -> dict:
        return {
            "checkpoint_id": self.checkpoint_id,
            "created_at": self.created_at,
            "last_warehouse_timestamp": self.last_warehouse_timestamp,
            "last_department_timestamp": self.last_department_timestamp,
            "last_his_timestamp": self.last_his_timestamp,
            "last_warehouse_hash": self.last_warehouse_hash,
            "last_department_hash": self.last_department_hash,
            "last_his_hash": self.last_his_hash,
            "total_records_processed": self.total_records_processed,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Checkpoint":
        return cls(
            checkpoint_id=data.get("checkpoint_id", ""),
            created_at=data.get("created_at", ""),
            last_warehouse_timestamp=data.get("last_warehouse_timestamp"),
            last_department_timestamp=data.get("last_department_timestamp"),
            last_his_timestamp=data.get("last_his_timestamp"),
            last_warehouse_hash=data.get("last_warehouse_hash", ""),
            last_department_hash=data.get("last_department_hash", ""),
            last_his_hash=data.get("last_his_hash", ""),
            total_records_processed=data.get("total_records_processed", 0),
            metadata=data.get("metadata", {}),
        )


class CheckpointManager:
    """检测点管理器"""

    def __init__(self, checkpoint_dir: str = ".checkpoints"):
        self.checkpoint_dir = Path(checkpoint_dir)
        self.checkpoint_dir.mkdir(exist_ok=True)

    def _get_checkpoint_path(self, checkpoint_id: str) -> Path:
        return self.checkpoint_dir / f"{checkpoint_id}.json"

    def save_checkpoint(self, checkpoint: Checkpoint) -> str:
        """保存检测点"""
        path = self._get_checkpoint_path(checkpoint.checkpoint_id)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(checkpoint.to_dict(), f, ensure_ascii=False, indent=2)
        return str(path)

    def load_checkpoint(self, checkpoint_id: str) -> Optional[Checkpoint]:
        """加载检测点"""
        path = self._get_checkpoint_path(checkpoint_id)
        if not path.exists():
            return None

        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return Checkpoint.from_dict(data)
        except Exception:
            return None

    def list_checkpoints(self) -> List[Checkpoint]:
        """列出所有检测点"""
        checkpoints = []
        for path in self.checkpoint_dir.glob("*.json"):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                checkpoints.append(Checkpoint.from_dict(data))
            except Exception:
                continue
        return sorted(checkpoints, key=lambda x: x.created_at, reverse=True)

    def delete_checkpoint(self, checkpoint_id: str) -> bool:
        """删除检测点"""
        path = self._get_checkpoint_path(checkpoint_id)
        if path.exists():
            path.unlink()
            return True
        return False

    def get_latest_checkpoint(self) -> Optional[Checkpoint]:
        """获取最新的检测点"""
        checkpoints = self.list_checkpoints()
        return checkpoints[0] if checkpoints else None


class IncrementalChecker:
    """增量检测器"""

    def __init__(self, checkpoint_manager: CheckpointManager = None):
        self.checkpoint_manager = checkpoint_manager or CheckpointManager()

    @staticmethod
    def compute_hash(records: List) -> str:
        """计算记录集合的哈希值"""
        import hashlib

        if not records:
            return hashlib.md5(b"").hexdigest()

        # 按关键字段排序后计算哈希
        sorted_records = []
        for r in records:
            key = getattr(r, "warehouse_code", None) or getattr(r, "department_code", None) or getattr(r, "billing_code", "")
            quantity = getattr(r, "quantity", 0)
            date = getattr(r, "record_date", None) or getattr(r, "period_date", None)
            date_str = date.isoformat() if date else ""
            sorted_records.append((key, quantity, date_str))

        sorted_records.sort(key=lambda x: (x[0], x[1], x[2]))
        content = "|".join(f"{k}:{q}:{d}" for k, q, d in sorted_records)
        return hashlib.md5(content.encode("utf-8")).hexdigest()

    @staticmethod
    def compute_record_hash(record) -> str:
        """计算单条记录的哈希值"""
        import hashlib

        key = getattr(record, "warehouse_code", None) or getattr(record, "department_code", None) or getattr(record, "billing_code", "")
        quantity = getattr(record, "quantity", 0)
        date = getattr(record, "record_date", None) or getattr(record, "period_date", None)
        date_str = date.isoformat() if date else ""
        content = f"{key}:{quantity}:{date_str}"
        return hashlib.md5(content.encode("utf-8")).hexdigest()

    def detect_changes(
        self,
        old_records: List,
        new_records: List,
        id_field: str = "code"
    ) -> Dict[str, List]:
        """
        检测记录变化

        Returns:
            {
                "added": [...],      # 新增的记录
                "removed": [...],    # 删除的记录
                "modified": [...],   # 修改的记录
                "unchanged": [...]    # 未变化的记录
            }
        """
        import hashlib

        # 计算旧记录的哈希映射
        old_hashes = {}
        for record in old_records:
            code = getattr(record, id_field, None) or getattr(record, "warehouse_code", None) or getattr(record, "department_code", None)
            if code:
                record_hash = self.compute_record_hash(record)
                if code not in old_hashes:
                    old_hashes[code] = record_hash

        # 分类新记录
        added = []
        modified = []
        unchanged = []

        new_codes = set()
        for record in new_records:
            code = getattr(record, id_field, None) or getattr(record, "warehouse_code", None) or getattr(record, "department_code", None)
            if code:
                new_codes.add(code)
                record_hash = self.compute_record_hash(record)

                if code not in old_hashes:
                    added.append(record)
                elif old_hashes[code] != record_hash:
                    modified.append(record)
                else:
                    unchanged.append(record)

        # 找出删除的记录
        removed_codes = set(old_hashes.keys()) - new_codes
        removed = [r for r in old_records if getattr(r, id_field, None) or getattr(r, "warehouse_code", None) or getattr(r, "department_code", None) in removed_codes]

        return {
            "added": added,
            "removed": removed,
            "modified": modified,
            "unchanged": unchanged,
        }

    def run_incremental_check(
        self,
        warehouse_records: List[WarehouseRecord],
        department_records: List[DepartmentRecord],
        his_records: List[HisRecord],
        checkpoint_id: Optional[str] = None,
        alignment_mode: str = "date",
    ) -> Dict[str, Any]:
        """
        运行增量检测

        Args:
            warehouse_records: 库房系统记录
            department_records: 申领系统记录
            his_records: HIS计费记录
            checkpoint_id: 检测点ID（用于恢复或关联）
            alignment_mode: 对齐模式（date/month）

        Returns:
            增量检测结果，包含变化摘要和新的检测点数据
        """
        from src.alignment_engine import AlignmentEngine, AlignmentConfig, AlignmentMode

        # 计算当前数据的哈希
        current_wh_hash = self.compute_hash(warehouse_records)
        current_dept_hash = self.compute_hash(department_records)
        current_his_hash = self.compute_hash(his_records)

        # 尝试加载上一个检测点
        previous_checkpoint = None
        if checkpoint_id:
            previous_checkpoint = self.checkpoint_manager.load_checkpoint(checkpoint_id)
        else:
            latest = self.checkpoint_manager.get_latest_checkpoint()
            if latest:
                previous_checkpoint = latest

        changes = {
            "warehouse": {"added": 0, "removed": 0, "modified": 0, "unchanged": 0},
            "department": {"added": 0, "removed": 0, "modified": 0, "unchanged": 0},
            "his": {"added": 0, "removed": 0, "modified": 0, "unchanged": 0},
        }

        previous_wh = []
        previous_dept = []
        previous_his = []

        if previous_checkpoint:
            # 有上一个检测点，进行增量对比
            wh_changes = self.detect_changes(previous_wh, warehouse_records, "warehouse_code")
            dept_changes = self.detect_changes(previous_dept, department_records, "department_code")
            his_changes = self.detect_changes(previous_his, his_records, "billing_code")

            changes["warehouse"] = {
                "added": len(wh_changes["added"]),
                "removed": len(wh_changes["removed"]),
                "modified": len(wh_changes["modified"]),
                "unchanged": len(wh_changes["unchanged"]),
            }
            changes["department"] = {
                "added": len(dept_changes["added"]),
                "removed": len(dept_changes["removed"]),
                "modified": len(dept_changes["modified"]),
                "unchanged": len(dept_changes["unchanged"]),
            }
            changes["his"] = {
                "added": len(his_changes["added"]),
                "removed": len(his_changes["removed"]),
                "modified": len(his_changes["modified"]),
                "unchanged": len(his_changes["unchanged"]),
            }

        # 获取最新时间戳
        last_wh_ts = max((r.record_date or r.period_date for r in warehouse_records if hasattr(r, 'record_date') or hasattr(r, 'period_date')), default=None)
        last_dept_ts = max((r.record_date or r.period_date for r in department_records if hasattr(r, 'record_date') or hasattr(r, 'period_date')), default=None)
        last_his_ts = max((r.record_date or r.period_date for r in his_records if hasattr(r, 'record_date') or hasattr(r, 'period_date')), default=None)

        # 创建新的检测点
        new_checkpoint = Checkpoint(
            checkpoint_id=checkpoint_id or datetime.now().strftime("%Y%m%d_%H%M%S"),
            created_at=datetime.now().isoformat(),
            last_warehouse_timestamp=last_wh_ts.isoformat() if last_wh_ts else None,
            last_department_timestamp=last_dept_ts.isoformat() if last_dept_ts else None,
            last_his_timestamp=last_his_ts.isoformat() if last_his_ts else None,
            last_warehouse_hash=current_wh_hash,
            last_department_hash=current_dept_hash,
            last_his_hash=current_his_hash,
            total_records_processed=len(warehouse_records) + len(department_records) + len(his_records),
            metadata={
                "alignment_mode": alignment_mode,
                "warehouse_count": len(warehouse_records),
                "department_count": len(department_records),
                "his_count": len(his_records),
            }
        )

        # 运行时段对齐
        align_config = AlignmentConfig()
        if alignment_mode == "month":
            align_config.mode = AlignmentMode.BY_MONTH

        alignment_engine = AlignmentEngine(align_config)
        if alignment_mode == "month":
            alignment_result = alignment_engine.align_by_month(
                warehouse_records, department_records, his_records
            )
        else:
            alignment_result = alignment_engine.align_by_date(
                warehouse_records, department_records, his_records
            )

        return {
            "changes": changes,
            "alignment_result": alignment_result,
            "new_checkpoint": new_checkpoint,
            "has_changes": any(
                changes[k]["added"] > 0 or changes[k]["removed"] > 0 or changes[k]["modified"] > 0
                for k in ["warehouse", "department", "his"]
            ),
        }

    def create_checkpoint_from_results(
        self,
        results: Dict[str, Any],
        checkpoint_id: Optional[str] = None
    ) -> Checkpoint:
        """从检测结果创建检测点"""
        alignment_result = results.get("alignment_result")

        last_wh_ts = None
        last_dept_ts = None
        last_his_ts = None

        if alignment_result and alignment_result.aligned_periods:
            last_period = alignment_result.aligned_periods[-1]
            last_wh_ts = last_period.period_end
            last_dept_ts = last_period.period_end
            last_his_ts = last_period.period_end

        checkpoint = Checkpoint(
            checkpoint_id=checkpoint_id or datetime.now().strftime("%Y%m%d_%H%M%S"),
            created_at=datetime.now().isoformat(),
            last_warehouse_timestamp=last_wh_ts.isoformat() if last_wh_ts else None,
            last_department_timestamp=last_dept_ts.isoformat() if last_dept_ts else None,
            last_his_timestamp=last_his_ts.isoformat() if last_his_ts else None,
            last_warehouse_hash=results.get("warehouse_hash", ""),
            last_department_hash=results.get("department_hash", ""),
            last_his_hash=results.get("his_hash", ""),
            total_records_processed=results.get("total_records", 0),
            metadata=results.get("metadata", {}),
        )

        return checkpoint


def load_checkpoint(checkpoint_path: str) -> Optional[Checkpoint]:
    """加载检测点的便捷函数"""
    if not os.path.exists(checkpoint_path):
        return None

    try:
        with open(checkpoint_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return Checkpoint.from_dict(data)
    except Exception:
        return None


if __name__ == "__main__":
    # 测试代码
    from datetime import datetime, timedelta

    manager = CheckpointManager()

    # 列出已有检测点
    checkpoints = manager.list_checkpoints()
    print(f"已有检测点: {len(checkpoints)} 个")

    # 测试增量检测
    checker = IncrementalChecker(manager)

    # 创建测试数据
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

    warehouse_records = [
        WarehouseRecord(
            warehouse_code="WH001",
            hospital_code="HC001",
            product_name="一次性注射器",
            quantity=100,
            record_date=today,
            period_date=today,
        ),
    ]

    department_records = [
        DepartmentRecord(
            department_code="DEPT001",
            hospital_code="HC001",
            consumable_name="一次性注射器",
            quantity=95,
            record_date=today,
            period_date=today,
        ),
    ]

    his_records = [
        HisRecord(
            billing_code="BILL001",
            hospital_code="HC001",
            item_name="一次性注射器",
            quantity=98,
            execute_time=today + timedelta(hours=2),
            period_date=today,
        ),
    ]

    # 运行增量检测
    result = checker.run_incremental_check(
        warehouse_records,
        department_records,
        his_records,
        checkpoint_id="test_checkpoint",
    )

    print(f"有变化: {result['has_changes']}")
    print(f"变化摘要: {result['changes']}")

    # 保存检测点
    if result["new_checkpoint"]:
        path = manager.save_checkpoint(result["new_checkpoint"])
        print(f"检测点已保存: {path}")