# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

## [0.1.0] - 2026-05-07

### Added

- **耗材主数据管理**：维护耗材在库房系统、护理站申领系统、HIS计费系统三套编码的对照映射
- **三系统数据适配**：支持从不同系统导出CSV/Excel数据的解析与标准化
- **时段对齐引擎**：按自然日或自然月对齐不同系统的消耗记录
- **不一致检测规则**：支持绝对偏差、相对偏差、比率等多种检测规则
- **差异归因分析**：自动分析不一致的可能来源（数据延迟/编码错误/计费差错/盘盈盘亏）
- **可视化报告**：生成HTML对比报告，支持导出PDF一键提交给科室主任或医保办
- **一致性证明文件**：生成符合飞检要求的一致性证明文档（含护士长签字区）
- **增量检测模式**：只检测新增或变化的数据，支持定时任务场景
- **规则配置CLI**：交互式管理检测规则（list/add/edit/remove）
- **数据导出功能**：导出不一致明细为Excel、汇总报告为CSV、归因分析为JSON
- **Web界面**：查看检测结果、配置规则、生成报告
- **SQLite性能优化**：数据库索引、批量写入优化、查询优化
- **Docker支持**：Dockerfile和docker-compose.yml容器化部署
- **一键运行脚本**：run_check.bat/sh快速执行检测
- **配置文件**：config.yaml和.env.example环境配置