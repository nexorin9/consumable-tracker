#!/bin/bash
# 耗材三系统一致性检测器 - 一键运行脚本
# 用法: ./run_check.sh [CSV文件路径...]

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "========================================"
echo " 耗材三系统一致性检测器"
echo "========================================"
echo ""

# 设置默认值
DATA_DIR="data"
DB_PATH="consumables.db"
OUTPUT_HTML="report.html"

# 解析命令行参数
WAREHOUSE_CSV="${1:-$DATA_DIR/sample_warehouse.csv}"
DEPARTMENT_CSV="${2:-$DATA_DIR/sample_department.csv}"
HIS_CSV="${3:-$DATA_DIR/sample_his.csv}"

# 检查数据文件是否存在
if [ ! -f "$WAREHOUSE_CSV" ]; then
    echo "[ERROR] 库房数据文件不存在: $WAREHOUSE_CSV"
    exit 1
fi
if [ ! -f "$DEPARTMENT_CSV" ]; then
    echo "[ERROR] 申领数据文件不存在: $DEPARTMENT_CSV"
    exit 1
fi
if [ ! -f "$HIS_CSV" ]; then
    echo "[ERROR] HIS数据文件不存在: $HIS_CSV"
    exit 1
fi

echo "[INFO] 使用数据文件:"
echo "  库房: $WAREHOUSE_CSV"
echo "  申领: $DEPARTMENT_CSV"
echo "  HIS:  $HIS_CSV"
echo ""

# 确保数据目录存在
mkdir -p "$DATA_DIR"

# 运行检测
echo "[STEP 1] 初始化数据库..."
python -m consumable_tracker master-data init --db "$DB_PATH"

echo ""
echo "[STEP 2] 导入示例主数据..."
python -m consumable_tracker master-data import --db "$DB_PATH" --file "$DATA_DIR/sample_master.csv" --skip-errors || true

echo ""
echo "[STEP 3] 执行一致性检测..."
python -m consumable_tracker check \
    --db "$DB_PATH" \
    --warehouse-csv "$WAREHOUSE_CSV" \
    --department-csv "$DEPARTMENT_CSV" \
    --his-csv "$HIS_CSV" \
    --output "$OUTPUT_HTML" \
    --alignment-mode date

echo ""
echo "[STEP 4] 导出结果..."
python -m consumable_tracker export \
    --db "$DB_PATH" \
    --warehouse-csv "$WAREHOUSE_CSV" \
    --department-csv "$DEPARTMENT_CSV" \
    --his-csv "$HIS_CSV"

echo ""
echo "========================================"
echo " 检测完成！报告已生成: $OUTPUT_HTML"
echo "========================================"