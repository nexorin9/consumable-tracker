"""
日志记录系统
记录检测过程、错误信息、运行状态，日志文件输出到 logs/ 目录
支持日志轮转（按大小或日期）
"""

import os
import logging
from logging.handlers import RotatingFileHandler, TimedRotatingFileHandler
from datetime import datetime
from typing import Optional, Dict, Any
from pathlib import Path


# 全局日志器
_logger: Optional[logging.Logger] = None
_log_dir = "logs"


def setup_logging(
    log_dir: str = "logs",
    level: int = logging.INFO,
    max_bytes: int = 10 * 1024 * 1024,  # 10MB
    backup_count: int = 5,
    when: str = "midnight",
) -> logging.Logger:
    """
    初始化日志系统

    Args:
        log_dir: 日志目录
        level: 日志级别
        max_bytes: 单个日志文件最大字节数（用于轮转）
        backup_count: 保留的备份文件数量
        when: 时间轮转单位 ('midnight', 'H', 'D', 'W0'-'W6')
    """
    global _logger, _log_dir

    _log_dir = log_dir

    # 创建日志目录
    os.makedirs(log_dir, exist_ok=True)

    # 创建日志器
    logger = logging.getLogger("consumable_tracker")
    logger.setLevel(level)

    # 清除已有的处理器
    logger.handlers.clear()

    # 日志格式
    formatter = logging.Formatter(
        fmt="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # 控制台处理器
    console_handler = logging.StreamHandler()
    console_handler.setLevel(level)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # 文件处理器 - 按大小轮转
    log_file = os.path.join(log_dir, "consumable_tracker.log")
    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
    )
    file_handler.setLevel(level)
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    _logger = logger
    return logger


def get_logger() -> logging.Logger:
    """获取全局日志器，未初始化时自动初始化"""
    global _logger
    if _logger is None:
        setup_logging()
    return _logger


def log_check_start(
    check_type: str = "full",
    start_time: Optional[datetime] = None,
    config: Optional[Dict[str, Any]] = None,
) -> None:
    """
    记录检测开始日志

    Args:
        check_type: 检测类型 ('full', 'incremental', 'single')
        start_time: 检测开始时间
        config: 检测配置信息
    """
    logger = get_logger()
    start_ts = start_time or datetime.now()
    logger.info("=" * 60)
    logger.info(f"【检测开始】类型: {check_type}, 开始时间: {start_ts.strftime('%Y-%m-%d %H:%M:%S')}")
    if config:
        logger.info(f"【检测配置】{config}")
    logger.info("=" * 60)


def log_check_progress(
    stage: str,
    message: str,
    progress: Optional[float] = None,
) -> None:
    """
    记录检测进度日志

    Args:
        stage: 当前阶段
        message: 进度消息
        progress: 进度百分比 (0-100)
    """
    logger = get_logger()
    progress_str = f" [{progress:.1f}%]" if progress is not None else ""
    logger.info(f"【{stage}】{message}{progress_str}")


def log_discrepancy_found(
    consumable_id: int,
    consumable_name: str,
    severity: str,
    details: Dict[str, Any],
) -> None:
    """
    记录发现不一致日志

    Args:
        consumable_id: 耗材ID
        consumable_name: 耗材名称
        severity: 严重级别 ('normal', 'warning', 'severe')
        details: 详细信息
    """
    logger = get_logger()
    severity_emoji = {
        "normal": "ℹ️",
        "warning": "⚠️",
        "severe": "🚨",
    }
    emoji = severity_emoji.get(severity, "❓")
    logger.warning(
        f"{emoji} 【发现不一致】耗材ID: {consumable_id}, "
        f"名称: {consumable_name}, 级别: {severity}, 详情: {details}"
    )


def log_system_data_loaded(
    system: str,
    record_count: int,
    source_file: str,
) -> None:
    """
    记录系统数据加载日志

    Args:
        system: 系统名称 ('warehouse', 'department', 'his')
        record_count: 记录数量
        source_file: 数据源文件
    """
    logger = get_logger()
    logger.info(f"【数据加载】{system}系统: {record_count} 条记录, 来源: {source_file}")


def log_alignment_result(
    consumable_name: str,
    aligned_count: int,
    unaligned_count: int,
) -> None:
    """
    记录时段对齐结果

    Args:
        consumable_name: 耗材名称
        aligned_count: 成功对齐的记录数
        unaligned_count: 未对齐的记录数
    """
    logger = get_logger()
    logger.info(
        f"【对齐完成】耗材: {consumable_name}, "
        f"已对齐: {aligned_count}, 未对齐: {unaligned_count}"
    )


def log_rule_triggered(
    rule_name: str,
    consumable_name: str,
    threshold: float,
    actual_value: float,
) -> None:
    """
    记录规则触发日志

    Args:
        rule_name: 规则名称
        consumable_name: 耗材名称
        threshold: 阈值
        actual_value: 实际值
    """
    logger = get_logger()
    logger.info(
        f"【规则触发】{rule_name} - 耗材: {consumable_name}, "
        f"阈值: {threshold}, 实际值: {actual_value}"
    )


def log_error(
    stage: str,
    error_message: str,
    exception: Optional[Exception] = None,
) -> None:
    """
    记录错误日志

    Args:
        stage: 发生错误的阶段
        error_message: 错误消息
        exception: 异常对象
    """
    logger = get_logger()
    if exception:
        logger.error(f"【错误-{stage}】{error_message}", exc_info=True)
    else:
        logger.error(f"【错误-{stage}】{error_message}")


def log_check_complete(
    check_type: str = "full",
    end_time: Optional[datetime] = None,
    duration_seconds: Optional[float] = None,
    summary: Optional[Dict[str, Any]] = None,
) -> None:
    """
    记录检测完成日志

    Args:
        check_type: 检测类型
        end_time: 检测结束时间
        duration_seconds: 耗时（秒）
        summary: 检测摘要信息
    """
    logger = get_logger()
    end_ts = end_time or datetime.now()
    duration_str = f"{duration_seconds:.2f}秒" if duration_seconds is not None else "未知"

    logger.info("=" * 60)
    logger.info(f"【检测完成】类型: {check_type}, 结束时间: {end_ts.strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info(f"【耗时】{duration_str}")

    if summary:
        logger.info(f"【摘要】总检测项: {summary.get('total_items', 0)}")
        logger.info(f"【摘要】正常: {summary.get('normal_count', 0)}, "
                    f"警告: {summary.get('warning_count', 0)}, "
                    f"严重: {summary.get('severe_count', 0)}")

    logger.info("=" * 60)


def log_validation_error(
    file_name: str,
    row_number: int,
    field_name: str,
    error_message: str,
) -> None:
    """
    记录数据验证错误

    Args:
        file_name: 文件名
        row_number: 行号
        field_name: 字段名
        error_message: 错误消息
    """
    logger = get_logger()
    logger.warning(
        f"【验证错误】文件: {file_name}, 行: {row_number}, "
        f"字段: {field_name}, 错误: {error_message}"
    )


def log_import_complete(
    file_name: str,
    total_rows: int,
    success_count: int,
    error_count: int,
) -> None:
    """
    记录数据导入完成

    Args:
        file_name: 文件名
        total_rows: 总行数
        success_count: 成功导入数
        error_count: 错误数
    """
    logger = get_logger()
    logger.info(
        f"【导入完成】文件: {file_name}, 总行数: {total_rows}, "
        f"成功: {success_count}, 失败: {error_count}"
    )
