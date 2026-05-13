# 耗材三系统一致性检测器

## 项目概述

构建院内耗材主数据对照表，自动比对耗材库房系统、护理站申领系统、HIS计费系统中同一耗材的消耗量，检测不一致并输出差异报告，辅助耗材管理与医保合规核查。

## 核心功能

- **耗材主数据管理**：维护耗材在库房系统、护理站申领系统、HIS计费系统三套编码的对照映射
- **三系统数据适配**：支持从不同系统导出CSV/Excel数据的解析与标准化
- **时段对齐引擎**：按自然日或自然月对齐不同系统的消耗记录
- **不一致检测规则**：支持绝对偏差、相对偏差、比率等多种检测规则
- **差异归因分析**：自动分析不一致的可能来源（数据延迟/编码错误/计费差错/盘盈盘亏）
- **可视化报告**：生成HTML对比报告，支持导出PDF一键提交给科室主任或医保办
- **一致性证明文件**：生成符合飞检要求的一致性证明文档（含护士长签字区）

## 技术栈

- Python 3.10+
- SQLite（数据存储）
- Typer + Rich（CLI交互）
- Jinja2 + Chart.js（HTML报告）
- Pandas + OpenPyXL（数据处理）
- ReportLab（PDF生成）

## 目录结构

```
consumable-tracker/
├── data/                       # 示例数据目录
│   ├── sample_master.csv       # 耗材主数据示例
│   ├── sample_warehouse.csv    # 库房系统数据示例
│   ├── sample_department.csv    # 护理站申领数据示例
│   └── sample_his.csv          # HIS计费数据示例
├── templates/                   # HTML报告模板
│   └── report.html             # 差异可视化报告模板
├── src/
│   ├── __init__.py
│   ├── models.py               # 数据模型（ConsumableMaster、DatabaseManager等）
│   ├── cli.py                  # CLI主入口
│   ├── init_db.py             # 数据库初始化脚本
│   ├── alignment_engine.py     # 时段对齐引擎
│   ├── discrepancy_engine.py   # 不一致检测规则引擎
│   ├── proof_generator.py      # 一致性证明文件生成器
│   ├── report_generator.py     # HTML报告生成器
│   ├── validators.py           # 数据导入验证逻辑
│   ├── rules_config.py         # 规则配置管理器
│   ├── logger.py               # 日志记录系统
│   └── adapters/              # 三系统数据适配器
│       ├── __init__.py
│       ├── warehouse_adapter.py # 库房系统适配器
│       ├── department_adapter.py # 护理站申领系统适配器
│       └── his_adapter.py      # HIS计费系统适配器
├── tests/                      # 测试用例
├── default_rules.yaml          # 默认检测规则配置
├── requirements.txt            # Python依赖
├── pyproject.toml              # 项目元数据
└── README.md
```

## 安装

```bash
pip install -e .
```

## 使用方法

### 主数据管理

```bash
# 初始化数据库
python -m src.cli master-data init

# 初始化数据库并添加示例数据
python -m src.cli master-data init --sample

# 添加耗材
python -m src.cli master-data add --hospital-code "HC001" --name "一次性注射器" --spec "5ml" --unit "支" --category "disposable"

# 编辑耗材
python -m src.cli master-data edit --hospital-code "HC001" --name "新型注射器"

# 删除耗材（需确认）
python -m src.cli master-data delete --hospital-code "HC001"

# 列出所有耗材
python -m src.cli master-data list

# 按分类筛选
python -m src.cli master-data list --category "disposable"

# 搜索耗材
python -m src.cli master-data list --search "注射"

# 导出耗材主数据
python -m src.cli master-data export --output consumables.csv

# 导入主数据（CSV批量导入）
python -m src.cli master-data import --file data/sample_master.csv
```

### 执行一致性检测

```bash
# 检测所有耗材（必需参数：三个系统的CSV文件）
python -m src.cli check \
    --warehouse-csv data/sample_warehouse.csv \
    --department-csv data/sample_department.csv \
    --his-csv data/sample_his.csv

# 指定主数据CSV和检测时段
python -m src.cli check \
    --master-csv data/sample_master.csv \
    --warehouse-csv data/sample_warehouse.csv \
    --department-csv data/sample_department.csv \
    --his-csv data/sample_his.csv \
    --period-start 2026-04-01 \
    --period-end 2026-04-30

# 指定规则配置文件
python -m src.cli check \
    --warehouse-csv data/sample_warehouse.csv \
    --department-csv data/sample_department.csv \
    --his-csv data/sample_his.csv \
    --rules-config default_rules.yaml

# 按月对齐（默认按日对齐）
python -m src.cli check \
    --warehouse-csv data/sample_warehouse.csv \
    --department-csv data/sample_department.csv \
    --his-csv data/sample_his.csv \
    --alignment-mode month
```

### 生成报告

```bash
# 生成HTML报告
python -m src.cli report --output report.html

# 使用真实数据生成报告
python -m src.cli report \
    --warehouse-csv data/sample_warehouse.csv \
    --department-csv data/sample_department.csv \
    --his-csv data/sample_his.csv \
    --output report.html
```

### 生成一致性证明文件

```bash
# 生成Word证明文件
python -m src.cli proof \
    --consumable-code "HC001" \
    --warehouse-qty 100 \
    --department-qty 95 \
    --his-qty 98 \
    --period-start 2026-04-01 \
    --period-end 2026-04-30 \
    --output-docx proof.docx \
    --hospital "某医院" \
    --department "内科"
```

## 命令参考

### 主命令

| 命令 | 说明 |
|------|------|
| `check` | 执行三系统耗材消耗一致性检测 |
| `report` | 单独生成HTML差异可视化报告 |
| `proof` | 生成耗材消耗一致性证明文件 |
| `master-data` | 耗材主数据管理（子命令集合） |

### check 命令参数

| 参数 | 必填 | 说明 |
|------|------|------|
| `--warehouse-csv` | 是 | 库房系统数据CSV文件 |
| `--department-csv` | 是 | 护理站申领系统CSV文件 |
| `--his-csv` | 是 | HIS计费系统CSV文件 |
| `--master-csv` | 否 | 耗材主数据CSV文件 |
| `--db` | 否 | 数据库路径（默认 consumables.db） |
| `--output` | 否 | 输出HTML报告路径（默认 report.html） |
| `--period-start` | 否 | 检测时段开始 (YYYY-MM-DD) |
| `--period-end` | 否 | 检测时段结束 (YYYY-MM-DD) |
| `--alignment-mode` | 否 | 对齐模式：date/month（默认 date） |
| `--rules-config` | 否 | 检测规则YAML配置文件 |

### master-data 子命令

| 子命令 | 说明 |
|--------|------|
| `add` | 添加新耗材 |
| `edit` | 编辑现有耗材 |
| `delete` | 删除耗材 |
| `list` | 列出耗材（支持筛选、搜索、导出） |
| `import` | 从CSV批量导入 |
| `export` | 导出到CSV |
| `init` | 初始化数据库 |

## 配置说明

检测规则可通过 `default_rules.yaml` 进行配置：

```yaml
rules:
  # 全局默认规则
  - id: 1
    category: ""                    # 空类别表示全局默认
    absolute_threshold: 10           # 绝对偏差阈值
    relative_threshold: 0.05        # 相对偏差阈值（5%）
    ratio_warning: 0.10             # 比率警告阈值（10%）
    ratio_severe: 0.20              # 比率严重阈值（20%）
    is_active: true

  # 植入类耗材规则（更严格）
  - id: 2
    category: "implant"
    absolute_threshold: 5
    relative_threshold: 0.03
    ratio_warning: 0.08
    ratio_severe: 0.15
    is_active: true

  # 一次性耗材规则
  - id: 3
    category: "disposable"
    absolute_threshold: 20
    relative_threshold: 0.08
    ratio_warning: 0.15
    ratio_severe: 0.25
    is_active: true
```

## 数据格式

### 耗材主数据 CSV 格式

```csv
hospital_code,warehouse_code,billing_code,department_code,name,spec,unit,category,default_threshold
HC001,WH001,BILL001,DEPT001,一次性注射器,5ml,支,disposable,0.05
HC002,WH002,BILL002,DEPT002,一次性输液器,普通型,根,disposable,0.05
HC003,WH003,BILL003,DEPT003,医用纱布,10cm×10cm,块,disposable,0.05
```

**字段说明：**
- `hospital_code`：院内统一编码（主键）
- `warehouse_code`：库房系统编码
- `billing_code`：HIS计费编码
- `department_code`：护理站申领编码
- `name`：耗材名称
- `spec`：规格
- `unit`：单位
- `category`：分类（disposable/implant/reagent/device/lab/high_value）
- `default_threshold`：默认允许偏差阈值

### 库房系统数据格式

```csv
warehouse_code,consumable_name,spec,quantity,record_date
WH001,一次性注射器,5ml,100,2026-04-01
WH001,一次性注射器,5ml,80,2026-04-02
```

### 护理站申领数据格式

```csv
department_code,consumable_name,spec,quantity,request_date
DEPT001,一次性注射器,5ml,95,2026-04-01
DEPT001,一次性注射器,5ml,75,2026-04-02
```

### HIS计费数据格式

```csv
billing_code,consumable_name,spec,quantity,billing_date
BILL001,一次性注射器,5ml,98,2026-04-01
BILL001,一次性注射器,5ml,92,2026-04-02
```

## Docker 支持（可选）

### 构建镜像

```bash
docker build -t consumable-tracker .
```

### 使用 docker-compose 运行

```bash
# 交互式模式
docker-compose run consumable-tracker-interactive

# 一键执行检测（需先准备好数据文件）
docker-compose --profile run-once up consumable-tracker
```

### 手动运行容器

```bash
# 运行检测
docker run --rm -v $(pwd)/data:/app/data consumable-tracker \
    check --warehouse-csv /app/data/sample_warehouse.csv \
          --department-csv /app/data/sample_department.csv \
          --his-csv /app/data/sample_his.csv \
          --output /app/data/report.html

# 交互式CLI
docker run --rm -it -v $(pwd)/data:/app/data consumable-tracker
```

## 一键运行脚本

```bash
# Windows
run_check.bat

# Linux/Mac
chmod +x run_check.sh
./run_check.sh

# 或指定数据文件
run_check.bat data/my_warehouse.csv data/my_department.csv data/my_his.csv
```

## 适用场景

- 信息科耗材管理：定期核查三系统消耗一致性
- 医保办合规核查：准备飞检材料，生成一致性证明
- 科室成本核算：分析科室耗材消耗与计费差异
- 等级评审准备：满足耗材管理制度相关评审要求

## 许可证

MIT License

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
