"""
数据适配器模块
提供库房系统、护理站申领系统、HIS计费系统的数据适配功能
"""

from .warehouse_adapter import (
    WarehouseAdapter,
    WarehouseRecord,
    load_warehouse_adapter,
)

from .department_adapter import (
    DepartmentAdapter,
    DepartmentRecord,
    load_department_adapter,
)

from .his_adapter import (
    HisAdapter,
    HisRecord,
    load_his_adapter,
)

__all__ = [
    "WarehouseAdapter",
    "WarehouseRecord",
    "load_warehouse_adapter",
    "DepartmentAdapter",
    "DepartmentRecord",
    "load_department_adapter",
    "HisAdapter",
    "HisRecord",
    "load_his_adapter",
]