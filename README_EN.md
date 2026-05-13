# Consumable Three-System Consistency Checker

## Project Overview

This project builds an in-hospital consumable master data cross-reference table, automatically comparing consumption quantities of the same consumables across the warehouse system, nursing station requisition system, and HIS billing system, detecting inconsistencies and generating discrepancy reports to assist with consumable management and medical insurance compliance verification.

## Core Features

- **Consumable Master Data Management**: Maintains cross-system code mappings for consumables across warehouse, nursing station, and HIS billing systems
- **Three-System Data Adapters**: Supports parsing and standardization of CSV/Excel data exported from different systems
- **Period Alignment Engine**: Aligns consumption records across systems by calendar day or calendar month
- **Inconsistency Detection Rules**: Supports multiple detection rules including absolute deviation, relative deviation, and ratio thresholds
- **Discrepancy Attribution Analysis**: Automatically analyzes possible sources of inconsistencies (data delay, code errors, billing mistakes, inventory surplus/shortage)
- **Visualized Reports**: Generates HTML comparison reports with PDF export support for submission to department heads or medical insurance offices
- **Consistency Certification Document**: Generates compliance certification documents meeting spot-check requirements (including signature area for head nurse)

## Tech Stack

- Python 3.10+
- SQLite (data storage)
- Typer + Rich (CLI interaction)
- Jinja2 + Chart.js (HTML reports)
- Pandas + OpenPyXL (data processing)
- ReportLab (PDF generation)

## Directory Structure

```
consumable-tracker/
├── data/                       # Sample data directory
│   ├── sample_master.csv       # Consumable master data sample
│   ├── sample_warehouse.csv    # Warehouse system data sample
│   ├── sample_department.csv    # Nursing station requisition data sample
│   └── sample_his.csv          # HIS billing data sample
├── templates/                   # HTML report templates
│   └── report.html             # Discrepancy visualization report template
├── src/
│   ├── __init__.py
│   ├── models.py               # Data models (ConsumableMaster, DatabaseManager, etc.)
│   ├── cli.py                  # CLI main entry
│   ├── init_db.py             # Database initialization script
│   ├── alignment_engine.py     # Period alignment engine
│   ├── discrepancy_engine.py   # Inconsistency detection rule engine
│   ├── proof_generator.py      # Consistency certification document generator
│   ├── report_generator.py     # HTML report generator
│   ├── validators.py           # Data import validation logic
│   ├── rules_config.py         # Rule configuration manager
│   ├── logger.py               # Logging system
│   └── adapters/              # Three-system data adapters
│       ├── __init__.py
│       ├── warehouse_adapter.py # Warehouse system adapter
│       ├── department_adapter.py # Nursing station requisition system adapter
│       └── his_adapter.py      # HIS billing system adapter
├── tests/                      # Test cases
├── default_rules.yaml          # Default detection rule configuration
├── requirements.txt            # Python dependencies
├── pyproject.toml              # Project metadata
└── README.md
```

## Installation

```bash
pip install -e .
```

## Usage

### Master Data Management

```bash
# Initialize database
python -m src.cli master-data init

# Initialize database with sample data
python -m src.cli master-data init --sample

# Add consumable
python -m src.cli master-data add --hospital-code "HC001" --name "Disposable Syringe" --spec "5ml" --unit "piece" --category "disposable"

# Edit consumable
python -m src.cli master-data edit --hospital-code "HC001" --name "New Syringe"

# Delete consumable (requires confirmation)
python -m src.cli master-data delete --hospital-code "HC001"

# List all consumables
python -m src.cli master-data list

# Filter by category
python -m src.cli master-data list --category "disposable"

# Search consumables
python -m src.cli master-data list --search "syringe"

# Export master data
python -m src.cli master-data export --output consumables.csv

# Import master data (CSV batch import)
python -m src.cli master-data import --file data/sample_master.csv
```

### Run Consistency Check

```bash
# Check all consumables (required: CSV files from three systems)
python -m src.cli check \
    --warehouse-csv data/sample_warehouse.csv \
    --department-csv data/sample_department.csv \
    --his-csv data/sample_his.csv

# Specify master data CSV and check period
python -m src.cli check \
    --master-csv data/sample_master.csv \
    --warehouse-csv data/sample_warehouse.csv \
    --department-csv data/sample_department.csv \
    --his-csv data/sample_his.csv \
    --period-start 2026-04-01 \
    --period-end 2026-04-30

# Specify rule configuration file
python -m src.cli check \
    --warehouse-csv data/sample_warehouse.csv \
    --department-csv data/sample_department.csv \
    --his-csv data/sample_his.csv \
    --rules-config default_rules.yaml

# Align by month (default: align by day)
python -m src.cli check \
    --warehouse-csv data/sample_warehouse.csv \
    --department-csv data/sample_department.csv \
    --his-csv data/sample_his.csv \
    --alignment-mode month
```

### Generate Report

```bash
# Generate HTML report
python -m src.cli report --output report.html

# Generate report with real data
python -m src.cli report \
    --warehouse-csv data/sample_warehouse.csv \
    --department-csv data/sample_department.csv \
    --his-csv data/sample_his.csv \
    --output report.html
```

### Generate Consistency Certification

```bash
# Generate Word certification document
python -m src.cli proof \
    --consumable-code "HC001" \
    --warehouse-qty 100 \
    --department-qty 95 \
    --his-qty 98 \
    --period-start 2026-04-01 \
    --period-end 2026-04-30 \
    --output-docx proof.docx \
    --hospital "Some Hospital" \
    --department "Internal Medicine"
```

## Command Reference

### Main Commands

| Command | Description |
|---------|-------------|
| `check` | Run three-system consumable consumption consistency check |
| `report` | Generate HTML discrepancy visualization report standalone |
| `proof` | Generate consumable consumption consistency certification document |
| `master-data` | Consumable master data management (subcommand集合) |

### check Command Parameters

| Parameter | Required | Description |
|-----------|----------|-------------|
| `--warehouse-csv` | Yes | Warehouse system data CSV file |
| `--department-csv` | Yes | Nursing station requisition system CSV file |
| `--his-csv` | Yes | HIS billing system CSV file |
| `--master-csv` | No | Consumable master data CSV file |
| `--db` | No | Database path (default: consumables.db) |
| `--output` | No | Output HTML report path (default: report.html) |
| `--period-start` | No | Check period start (YYYY-MM-DD) |
| `--period-end` | No | Check period end (YYYY-MM-DD) |
| `--alignment-mode` | No | Alignment mode: date/month (default: date) |
| `--rules-config` | No | Detection rule YAML configuration file |

### master-data Subcommands

| Subcommand | Description |
|------------|-------------|
| `add` | Add new consumable |
| `edit` | Edit existing consumable |
| `delete` | Delete consumable |
| `list` | List consumables (supports filtering, search, export) |
| `import` | Batch import from CSV |
| `export` | Export to CSV |
| `init` | Initialize database |

## Configuration

Detection rules can be configured via `default_rules.yaml`:

```yaml
rules:
  # Global default rules
  - id: 1
    category: ""                    # Empty category means global default
    absolute_threshold: 10           # Absolute deviation threshold
    relative_threshold: 0.05        # Relative deviation threshold (5%)
    ratio_warning: 0.10             # Ratio warning threshold (10%)
    ratio_severe: 0.20              # Ratio severe threshold (20%)
    is_active: true

  # Implant consumables rules (stricter)
  - id: 2
    category: "implant"
    absolute_threshold: 5
    relative_threshold: 0.03
    ratio_warning: 0.08
    ratio_severe: 0.15
    is_active: true

  # Disposable consumables rules
  - id: 3
    category: "disposable"
    absolute_threshold: 20
    relative_threshold: 0.08
    ratio_warning: 0.15
    ratio_severe: 0.25
    is_active: true
```

## Data Format

### Consumable Master Data CSV Format

```csv
hospital_code,warehouse_code,billing_code,department_code,name,spec,unit,category,default_threshold
HC001,WH001,BILL001,DEPT001,Disposable Syringe,5ml,piece,disposable,0.05
HC002,WH002,BILL002,DEPT002,Disposable Infusion Set,Standard,piece,disposable,0.05
HC003,WH003,BILL003,DEPT003,Medical Gauze,10cm×10cm,piece,disposable,0.05
```

**Field Description:**
- `hospital_code`: In-hospital unified code (primary key)
- `warehouse_code`: Warehouse system code
- `billing_code`: HIS billing code
- `department_code`: Nursing station requisition code
- `name`: Consumable name
- `spec`: Specification
- `unit`: Unit
- `category`: Category (disposable/implant/reagent/device/lab/high_value)
- `default_threshold`: Default allowed deviation threshold

### Warehouse System Data Format

```csv
warehouse_code,consumable_name,spec,quantity,record_date
WH001,Disposable Syringe,5ml,100,2026-04-01
WH001,Disposable Syringe,5ml,80,2026-04-02
```

### Nursing Station Requisition Data Format

```csv
department_code,consumable_name,spec,quantity,request_date
DEPT001,Disposable Syringe,5ml,95,2026-04-01
DEPT001,Disposable Syringe,5ml,75,2026-04-02
```

### HIS Billing Data Format

```csv
billing_code,consumable_name,spec,quantity,billing_date
BILL001,Disposable Syringe,5ml,98,2026-04-01
BILL001,Disposable Syringe,5ml,92,2026-04-02
```

## Docker Support (Optional)

### Build Image

```bash
docker build -t consumable-tracker .
```

### Run with docker-compose

```bash
# Interactive mode
docker-compose run consumable-tracker-interactive

# One-shot check (requires prepared data files)
docker-compose --profile run-once up consumable-tracker
```

### Manual Container Run

```bash
# Run check
docker run --rm -v $(pwd)/data:/app/data consumable-tracker \
    check --warehouse-csv /app/data/sample_warehouse.csv \
          --department-csv /app/data/sample_department.csv \
          --his-csv /app/data/sample_his.csv \
          --output /app/data/report.html

# Interactive CLI
docker run --rm -it -v $(pwd)/data:/app/data consumable-tracker
```

## One-Click Run Scripts

```bash
# Windows
run_check.bat

# Linux/Mac
chmod +x run_check.sh
./run_check.sh

# Or specify data files
run_check.bat data/my_warehouse.csv data/my_department.csv data/my_his.csv
```

## Applicable Scenarios

- Information科 consumable management: Regular consistency verification across three systems
- Medical insurance office compliance verification: Prepare spot-check materials, generate consistency certification
- Department cost accounting: Analyze department consumable consumption and billing discrepancies
- Grade review preparation: Meet consumable management system review requirements

## License

MIT License