"""
数据库维护脚本
提供数据库优化、备份、恢复等功能
"""

import os
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Optional


def backup_database(db_path: str, backup_dir: str = "backups") -> str:
    """
    备份数据库

    Args:
        db_path: 原始数据库路径
        backup_dir: 备份目录

    Returns:
        备份文件路径
    """
    if not os.path.exists(db_path):
        raise FileNotFoundError(f"数据库文件不存在: {db_path}")

    # 创建备份目录
    os.makedirs(backup_dir, exist_ok=True)

    # 生成带时间戳的备份文件名
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_filename = f"consumables_backup_{timestamp}.db"
    backup_path = os.path.join(backup_dir, backup_filename)

    # 复制数据库文件
    shutil.copy2(db_path, backup_path)
    print(f"数据库已备份到: {backup_path}")

    return backup_path


def restore_database(backup_path: str, target_path: str = "consumables.db") -> bool:
    """
    恢复数据库

    Args:
        backup_path: 备份文件路径
        target_path: 目标数据库路径

    Returns:
        是否成功
    """
    if not os.path.exists(backup_path):
        raise FileNotFoundError(f"备份文件不存在: {backup_path}")

    try:
        # 先备份当前数据库（如果存在）
        if os.path.exists(target_path):
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            emergency_backup = f"{target_path}.emergency_{timestamp}"
            shutil.copy2(target_path, emergency_backup)
            print(f"当前数据库已紧急备份到: {emergency_backup}")

        # 恢复备份
        shutil.copy2(backup_path, target_path)
        print(f"数据库已从 {backup_path} 恢复到 {target_path}")
        return True
    except Exception as e:
        print(f"恢复失败: {e}")
        return False


def run_maintenance(db_path: str, optimize: bool = True, vacuum: bool = True, analyze: bool = True) -> dict:
    """
    运行数据库维护

    Args:
        db_path: 数据库路径
        optimize: 是否设置优化参数
        vacuum: 是否执行 VACUUM
        analyze: 是否执行 ANALYZE

    Returns:
        维护结果
    """
    if not os.path.exists(db_path):
        raise FileNotFoundError(f"数据库文件不存在: {db_path}")

    results = {"success": True, "operations": []}

    conn = sqlite3.connect(db_path)
    try:
        # 备份数据库
        backup_path = backup_database(db_path, "backups")
        results["operations"].append({"op": "backup", "result": "success", "path": backup_path})

        if optimize:
            # 设置优化参数
            conn.execute("PRAGMA query_cache = ON")
            conn.execute("PRAGMA cache_size = -2000")
            conn.execute("PRAGMA synchronous = NORMAL")
            conn.execute("PRAGMA temp_store = MEMORY")
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute("PRAGMA mmap_size = 268435456")
            conn.commit()
            results["operations"].append({"op": "optimize", "result": "success"})

        if analyze:
            conn.execute("ANALYZE")
            conn.commit()
            results["operations"].append({"op": "analyze", "result": "success"})

        if vacuum:
            conn.execute("VACUUM")
            results["operations"].append({"op": "vacuum", "result": "success"})

        # 获取维护后的数据库大小
        new_size = os.path.getsize(db_path)
        results["new_size_bytes"] = new_size
        results["new_size_mb"] = round(new_size / (1024 * 1024), 2)

    except Exception as e:
        results["success"] = False
        results["error"] = str(e)
    finally:
        conn.close()

    return results


def get_database_info(db_path: str) -> dict:
    """
    获取数据库信息

    Args:
        db_path: 数据库路径

    Returns:
        数据库信息字典
    """
    if not os.path.exists(db_path):
        raise FileNotFoundError(f"数据库文件不存在: {db_path}")

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    info = {
        "file_size_bytes": os.path.getsize(db_path),
        "file_size_mb": round(os.path.getsize(db_path) / (1024 * 1024), 2),
        "tables": {},
        "indexes": [],
        "total_records": 0
    }

    # 获取表信息
    cursor.execute("""
        SELECT name FROM sqlite_master
        WHERE type='table'
        AND name NOT LIKE 'sqlite_%'
    """)
    tables = [row[0] for row in cursor.fetchall()]

    for table in tables:
        cursor.execute(f"SELECT COUNT(*) FROM {table}")
        count = cursor.fetchone()[0]
        info["tables"][table] = count
        info["total_records"] += count

    # 获取索引信息
    cursor.execute("""
        SELECT name, tbl_name FROM sqlite_master
        WHERE type='index'
        AND name NOT LIKE 'sqlite_%'
    """)
    info["indexes"] = [{"name": row[0], "table": row[1]} for row in cursor.fetchall()]

    # 检查_integrity
    cursor.execute("PRAGMA integrity_check")
    info["integrity_check"] = cursor.fetchone()[0]

    # 获取版本
    cursor.execute("SELECT sqlite_version()")
    info["sqlite_version"] = cursor.fetchone()[0]

    conn.close()
    return info


def list_backups(backup_dir: str = "backups") -> list:
    """
    列出所有备份

    Args:
        backup_dir: 备份目录

    Returns:
        备份文件列表
    """
    if not os.path.exists(backup_dir):
        return []

    backups = []
    for filename in os.listdir(backup_dir):
        if filename.startswith("consumables_backup_") and filename.endswith(".db"):
            filepath = os.path.join(backup_dir, filename)
            stat = os.stat(filepath)
            backups.append({
                "filename": filename,
                "path": filepath,
                "size_bytes": stat.st_size,
                "size_mb": round(stat.st_size / (1024 * 1024), 2),
                "created": datetime.fromtimestamp(stat.st_mtime).isoformat()
            })

    return sorted(backups, key=lambda x: x["created"], reverse=True)


def cleanup_old_backups(backup_dir: str = "backups", keep_count: int = 10) -> int:
    """
    清理旧备份，保留最近的 N 个

    Args:
        backup_dir: 备份目录
        keep_count: 保留数量

    Returns:
        删除的备份数量
    """
    backups = list_backups(backup_dir)

    if len(backups) <= keep_count:
        return 0

    deleted_count = 0
    for backup in backups[keep_count:]:
        try:
            os.remove(backup["path"])
            print(f"已删除旧备份: {backup['filename']}")
            deleted_count += 1
        except Exception as e:
            print(f"删除备份失败 {backup['filename']}: {e}")

    return deleted_count


if __name__ == "__main__":
    import sys

    db_path = sys.argv[1] if len(sys.argv) > 1 else "consumables.db"

    print("=" * 50)
    print("耗材三系统一致性检测器 - 数据库维护工具")
    print("=" * 50)

    if len(sys.argv) > 2 and sys.argv[2] == "--info":
        # 显示数据库信息
        info = get_database_info(db_path)
        print(f"\n数据库信息: {db_path}")
        print(f"  文件大小: {info['file_size_mb']} MB")
        print(f"  SQLite 版本: {info['sqlite_version']}")
        print(f"  完整性检查: {info['integrity_check']}")
        print(f"  表数量: {len(info['tables'])}")
        print(f"  索引数量: {len(info['indexes'])}")
        print(f"  总记录数: {info['total_records']}")
        print(f"\n表详情:")
        for table, count in info["tables"].items():
            print(f"  {table}: {count} 条记录")

    elif len(sys.argv) > 2 and sys.argv[2] == "--backup":
        # 创建备份
        backup_path = backup_database(db_path)
        print(f"备份完成: {backup_path}")

    elif len(sys.argv) > 2 and sys.argv[2] == "--restore" and len(sys.argv) > 3:
        # 恢复备份
        restore_database(sys.argv[3], db_path)

    elif len(sys.argv) > 2 and sys.argv[2] == "--maintain":
        # 运行维护
        results = run_maintenance(db_path)
        print(f"\n维护完成:")
        for op in results["operations"]:
            print(f"  {op['op']}: {op['result']}")
        print(f"  数据库大小: {results.get('new_size_mb', 'N/A')} MB")

    elif len(sys.argv) > 2 and sys.argv[2] == "--list-backups":
        # 列出备份
        backups = list_backups()
        print(f"\n共有 {len(backups)} 个备份:")
        for backup in backups:
            print(f"  {backup['filename']} - {backup['size_mb']} MB - {backup['created']}")

    elif len(sys.argv) > 2 and sys.argv[2] == "--cleanup" and len(sys.argv) > 3:
        # 清理旧备份
        count = cleanup_old_backups(keep_count=int(sys.argv[3]))
        print(f"已清理 {count} 个旧备份")

    else:
        print(f"\n用法:")
        print(f"  python maintenance.py <db_path> --info          显示数据库信息")
        print(f"  python maintenance.py <db_path> --backup         创建备份")
        print(f"  python maintenance.py <db_path> --restore <backup>  恢复备份")
        print(f"  python maintenance.py <db_path> --maintain      运行维护")
        print(f"  python maintenance.py <db_path> --list-backups 列出备份")
        print(f"  python maintenance.py <db_path> --cleanup <N>   清理旧备份（保留N个）")
        print(f"\n默认数据库: consumables.db")