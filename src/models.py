"""
耗材主数据模型
定义耗材编码（院内码、库房码、计费码）、名称、规格、单位、分类、三系统编码映射表
"""

import sqlite3
from dataclasses import dataclass
from datetime import datetime
from typing import Optional, List
from enum import Enum


class ConsumableCategory(Enum):
    """耗材分类枚举"""
    IMPLANT = "implant"           # 植入类
    DISPOSABLE = "disposable"    # 一次性使用
    REAGENT = "reagent"           # 试剂
    DEVICE = "device"            # 设备类
    PACKAGING = "packaging"       # 包装类
    OTHER = "other"              # 其他


@dataclass
class ConsumableMaster:
    """耗材主数据模型"""
    id: Optional[int] = None
    hospital_code: str = ""           # 院内统一编码
    warehouse_code: str = ""         # 库房系统编码
    billing_code: str = ""           # HIS计费编码
    department_code: str = ""        # 护理站申领编码
    name: str = ""                   # 耗材名称
    spec: str = ""                   # 规格
    unit: str = ""                   # 单位
    category: str = ""               # 分类
    default_threshold: float = 0.05  # 默认允许偏差阈值（5%）
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "hospital_code": self.hospital_code,
            "warehouse_code": self.warehouse_code,
            "billing_code": self.billing_code,
            "department_code": self.department_code,
            "name": self.name,
            "spec": self.spec,
            "unit": self.unit,
            "category": self.category,
            "default_threshold": self.default_threshold,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ConsumableMaster":
        created_at = data.get("created_at")
        updated_at = data.get("updated_at")
        if isinstance(created_at, str):
            created_at = datetime.fromisoformat(created_at)
        if isinstance(updated_at, str):
            updated_at = datetime.fromisoformat(updated_at)
        return cls(
            id=data.get("id"),
            hospital_code=data.get("hospital_code", ""),
            warehouse_code=data.get("warehouse_code", ""),
            billing_code=data.get("billing_code", ""),
            department_code=data.get("department_code", ""),
            name=data.get("name", ""),
            spec=data.get("spec", ""),
            unit=data.get("unit", ""),
            category=data.get("category", ""),
            default_threshold=data.get("default_threshold", 0.05),
            created_at=created_at,
            updated_at=updated_at,
        )


@dataclass
class SystemMapping:
    """三系统对照关系模型"""
    id: Optional[int] = None
    consumable_id: int = 0           # 关联耗材主数据ID
    warehouse_code: str = ""         # 库房系统编码
    department_code: str = ""        # 护理站申领编码
    billing_code: str = ""           # HIS计费编码
    mapping_type: str = "auto"       # 映射类型: auto(自动)/manual(手动)
    is_active: bool = True
    created_at: Optional[datetime] = None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "consumable_id": self.consumable_id,
            "warehouse_code": self.warehouse_code,
            "department_code": self.department_code,
            "billing_code": self.billing_code,
            "mapping_type": self.mapping_type,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


@dataclass
class ConsumptionRecord:
    """三系统各自的消耗记录"""
    id: Optional[int] = None
    consumable_id: int = 0           # 关联耗材主数据ID
    system_type: str = ""             # 数据来源: warehouse/department/his
    record_code: str = ""             # 原始记录编码
    quantity: float = 0              # 消耗数量
    record_date: Optional[datetime] = None  # 记录时间
    period_date: Optional[datetime] = None  # 对齐后的时段日期
    location: str = ""               # 科室/库房位置
    operator: str = ""               # 操作人
    raw_data: str = ""                # 原始数据JSON
    created_at: Optional[datetime] = None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "consumable_id": self.consumable_id,
            "system_type": self.system_type,
            "record_code": self.record_code,
            "quantity": self.quantity,
            "record_date": self.record_date.isoformat() if self.record_date else None,
            "period_date": self.period_date.isoformat() if self.period_date else None,
            "location": self.location,
            "operator": self.operator,
            "raw_data": self.raw_data,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


@dataclass
class DiscrepancyRule:
    """检测规则模型"""
    id: Optional[int] = None
    consumable_id: Optional[int] = None  # 为None表示通用规则
    category: str = ""               # 耗材分类
    absolute_threshold: float = 0    # 绝对偏差阈值
    relative_threshold: float = 0.05  # 相对偏差阈值（默认5%）
    ratio_warning: float = 0.10      # 警告比率阈值
    ratio_severe: float = 0.20       # 严重比率阈值
    is_active: bool = True
    created_at: Optional[datetime] = None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "consumable_id": self.consumable_id,
            "category": self.category,
            "absolute_threshold": self.absolute_threshold,
            "relative_threshold": self.relative_threshold,
            "ratio_warning": self.ratio_warning,
            "ratio_severe": self.ratio_severe,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class DatabaseManager:
    """数据库管理器"""

    def __init__(self, db_path: str = "consumables.db"):
        self.db_path = db_path
        self.conn = None

    def connect(self):
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row

    def close(self):
        if self.conn:
            self.conn.close()

    def init_database(self):
        """初始化数据库表结构"""
        if not self.conn:
            self.connect()

        cursor = self.conn.cursor()

        # 耗材主数据表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS consumable_master (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                hospital_code TEXT UNIQUE NOT NULL,
                warehouse_code TEXT,
                billing_code TEXT,
                department_code TEXT,
                name TEXT NOT NULL,
                spec TEXT,
                unit TEXT,
                category TEXT,
                default_threshold REAL DEFAULT 0.05,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # 系统映射表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS system_mapping (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                consumable_id INTEGER NOT NULL,
                warehouse_code TEXT,
                department_code TEXT,
                billing_code TEXT,
                mapping_type TEXT DEFAULT 'auto',
                is_active BOOLEAN DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (consumable_id) REFERENCES consumable_master(id)
            )
        """)

        # 消耗记录表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS consumption_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                consumable_id INTEGER NOT NULL,
                system_type TEXT NOT NULL,
                record_code TEXT,
                quantity REAL NOT NULL,
                record_date TIMESTAMP,
                period_date TIMESTAMP,
                location TEXT,
                operator TEXT,
                raw_data TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (consumable_id) REFERENCES consumable_master(id)
            )
        """)

        # 检测规则表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS discrepancy_rules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                consumable_id INTEGER,
                category TEXT,
                absolute_threshold REAL DEFAULT 0,
                relative_threshold REAL DEFAULT 0.05,
                ratio_warning REAL DEFAULT 0.10,
                ratio_severe REAL DEFAULT 0.20,
                is_active BOOLEAN DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (consumable_id) REFERENCES consumable_master(id)
            )
        """)

        # 创建索引
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_master_hospital_code ON consumable_master(hospital_code)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_records_consumable ON consumption_records(consumable_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_records_period ON consumption_records(period_date)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_records_system ON consumption_records(system_type)")

        self.conn.commit()

    def save_consumable(self, consumable: ConsumableMaster) -> int:
        """保存耗材主数据"""
        if not self.conn:
            self.connect()

        cursor = self.conn.cursor()
        if consumable.id:
            # 更新
            cursor.execute("""
                UPDATE consumable_master
                SET hospital_code=?, warehouse_code=?, billing_code=?, department_code=?,
                    name=?, spec=?, unit=?, category=?, default_threshold=?, updated_at=CURRENT_TIMESTAMP
                WHERE id=?
            """, (
                consumable.hospital_code, consumable.warehouse_code,
                consumable.billing_code, consumable.department_code,
                consumable.name, consumable.spec, consumable.unit,
                consumable.category, consumable.default_threshold,
                consumable.id
            ))
            return consumable.id
        else:
            # 新增
            cursor.execute("""
                INSERT INTO consumable_master
                (hospital_code, warehouse_code, billing_code, department_code,
                 name, spec, unit, category, default_threshold)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                consumable.hospital_code, consumable.warehouse_code,
                consumable.billing_code, consumable.department_code,
                consumable.name, consumable.spec, consumable.unit,
                consumable.category, consumable.default_threshold
            ))
            self.conn.commit()
            return cursor.lastrowid

    def get_consumable_by_hospital_code(self, hospital_code: str) -> Optional[ConsumableMaster]:
        """根据院内码获取耗材"""
        if not self.conn:
            self.connect()

        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM consumable_master WHERE hospital_code=?", (hospital_code,))
        row = cursor.fetchone()
        if row:
            return ConsumableMaster.from_dict(dict(row))
        return None

    def get_all_consumables(self) -> List[ConsumableMaster]:
        """获取所有耗材"""
        if not self.conn:
            self.connect()

        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM consumable_master ORDER BY name")
        return [ConsumableMaster.from_dict(dict(row)) for row in cursor.fetchall()]

    def save_consumption_record(self, record: ConsumptionRecord) -> int:
        """保存消耗记录"""
        if not self.conn:
            self.connect()

        cursor = self.conn.cursor()
        cursor.execute("""
            INSERT INTO consumption_records
            (consumable_id, system_type, record_code, quantity, record_date, period_date, location, operator, raw_data)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            record.consumable_id, record.system_type, record.record_code,
            record.quantity, record.record_date, record.period_date,
            record.location, record.operator, record.raw_data
        ))
        self.conn.commit()
        return cursor.lastrowid

    def get_consumption_by_period(self, consumable_id: int, period_start, period_end, system_type: str = None) -> List[ConsumptionRecord]:
        """获取指定时段的消耗记录"""
        if not self.conn:
            self.connect()

        cursor = self.conn.cursor()
        if system_type:
            cursor.execute("""
                SELECT * FROM consumption_records
                WHERE consumable_id=? AND period_date>=? AND period_date<=? AND system_type=?
                ORDER BY period_date
            """, (consumable_id, period_start, period_end, system_type))
        else:
            cursor.execute("""
                SELECT * FROM consumption_records
                WHERE consumable_id=? AND period_date>=? AND period_date<=?
                ORDER BY period_date
            """, (consumable_id, period_start, period_end))

        return [ConsumptionRecord(
            id=row["id"],
            consumable_id=row["consumable_id"],
            system_type=row["system_type"],
            record_code=row["record_code"],
            quantity=row["quantity"],
            record_date=datetime.fromisoformat(row["record_date"]) if row["record_date"] else None,
            period_date=datetime.fromisoformat(row["period_date"]) if row["period_date"] else None,
            location=row["location"],
            operator=row["operator"],
            raw_data=row["raw_data"],
            created_at=datetime.fromisoformat(row["created_at"]) if row["created_at"] else None,
        ) for row in cursor.fetchall()]

    def batch_insert_consumables(self, consumables: List[ConsumableMaster]) -> int:
        """
        批量插入耗材主数据

        Args:
            consumables: 耗材主数据列表

        Returns:
            插入成功的数据条数
        """
        if not self.conn:
            self.connect()

        cursor = self.conn.cursor()
        inserted_count = 0

        cursor.execute("BEGIN TRANSACTION")

        try:
            for consumable in consumables:
                cursor.execute("""
                    INSERT OR REPLACE INTO consumable_master
                    (hospital_code, warehouse_code, billing_code, department_code,
                     name, spec, unit, category, default_threshold)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    consumable.hospital_code, consumable.warehouse_code,
                    consumable.billing_code, consumable.department_code,
                    consumable.name, consumable.spec, consumable.unit,
                    consumable.category, consumable.default_threshold
                ))
                inserted_count += 1

            self.conn.commit()
            return inserted_count
        except Exception as e:
            self.conn.rollback()
            raise e

    def batch_insert_records(self, records: List[ConsumptionRecord]) -> int:
        """
        批量插入消耗记录

        Args:
            records: 消耗记录列表

        Returns:
            插入成功的数据条数
        """
        if not self.conn:
            self.connect()

        cursor = self.conn.cursor()
        inserted_count = 0

        cursor.execute("BEGIN TRANSACTION")

        try:
            for record in records:
                cursor.execute("""
                    INSERT INTO consumption_records
                    (consumable_id, system_type, record_code, quantity, record_date, period_date, location, operator, raw_data)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    record.consumable_id, record.system_type, record.record_code,
                    record.quantity, record.record_date, record.period_date,
                    record.location, record.operator, record.raw_data
                ))
                inserted_count += 1

            self.conn.commit()
            return inserted_count
        except Exception as e:
            self.conn.rollback()
            raise e

    def optimize_queries(self) -> dict:
        """
        优化查询性能：设置 SQLite 优化参数

        Returns:
            优化结果字典
        """
        if not self.conn:
            self.connect()

        results = {}

        # 启用 SQL 命中缓存
        self.conn.execute("PRAGMA query_cache = ON")
        results["query_cache"] = "enabled"

        # 设置缓存大小（单位：页，负数表示 KB）
        self.conn.execute("PRAGMA cache_size = -2000")  # 2MB 缓存
        results["cache_size"] = "2MB"

        # 设置同步模式为 NORMAL（平衡安全性和速度）
        self.conn.execute("PRAGMA synchronous = NORMAL")
        results["synchronous"] = "normal"

        # 设置 temp store 为 MEMORY
        self.conn.execute("PRAGMA temp_store = MEMORY")
        results["temp_store"] = "memory"

        # 启用外键约束
        self.conn.execute("PRAGMA foreign_keys = ON")
        results["foreign_keys"] = "enabled"

        # 设置 mmap 大小（加速大数据库读取）
        self.conn.execute("PRAGMA mmap_size = 268435456")  # 256MB
        results["mmap_size"] = "256MB"

        self.conn.commit()

        return results

    def vacuum_db(self) -> bool:
        """
        压缩数据库文件

        Returns:
            是否成功
        """
        if not self.conn:
            self.connect()

        try:
            # VACUUM 需要在单独的事务中执行
            self.conn.execute("VACUUM")
            return True
        except Exception as e:
            print(f"VACUUM 失败: {e}")
            return False

    def get_db_stats(self) -> dict:
        """
        获取数据库统计信息

        Returns:
            统计信息字典
        """
        if not self.conn:
            self.connect()

        cursor = self.conn.cursor()

        # 获取表信息
        cursor.execute("""
            SELECT name, COUNT(*) as count
            FROM sqlite_master
            WHERE type='table'
            AND name NOT LIKE 'sqlite_%'
        """)
        tables = {row["name"]: row["count"] for row in cursor.fetchall()}

        # 获取索引数量
        cursor.execute("""
            SELECT COUNT(*) as index_count
            FROM sqlite_master
            WHERE type='index'
            AND name NOT LIKE 'sqlite_%'
        """)
        index_count = cursor.fetchone()["index_count"]

        # 获取数据库文件大小
        import os
        db_size = os.path.getsize(self.db_path) if os.path.exists(self.db_path) else 0

        return {
            "tables": tables,
            "index_count": index_count,
            "db_size_bytes": db_size,
            "db_size_mb": round(db_size / (1024 * 1024), 2)
        }


if __name__ == "__main__":
    # 测试数据库初始化
    db = DatabaseManager("test_consumables.db")
    db.connect()
    db.init_database()
    print("数据库初始化成功")

    # 测试添加耗材
    consumable = ConsumableMaster(
        hospital_code="HC001",
        warehouse_code="WH001",
        billing_code="BILL001",
        department_code="DEPT001",
        name="一次性注射器",
        spec="5ml",
        unit="支",
        category="disposable",
        default_threshold=0.05
    )
    consumable_id = db.save_consumable(consumable)
    print(f"添加耗材成功，ID: {consumable_id}")

    # 测试查询
    result = db.get_consumable_by_hospital_code("HC001")
    print(f"查询结果: {result}")

    db.close()