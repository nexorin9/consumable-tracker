@echo off
REM 耗材三系统一致性检测器 - 一键运行脚本
REM 用法: run_check.bat [CSV文件路径...]

cd /d "%~dp0"

echo ========================================
echo  耗材三系统一致性检测器
echo ========================================
echo.

REM 设置默认数据目录
set DATA_DIR=data
set DB_PATH=consumables.db
set OUTPUT_HTML=report.html

REM 检查是否提供了数据文件
if "%1"=="" (
    echo [INFO] 未提供数据文件，使用示例数据...
    set WAREHOUSE_CSV=%DATA_DIR%\sample_warehouse.csv
    set DEPARTMENT_CSV=%DATA_DIR%\sample_department.csv
    set HIS_CSV=%DATA_DIR%\sample_his.csv
) else (
    set WAREHOUSE_CSV=%1
    set DEPARTMENT_CSV=%2
    set HIS_CSV=%3
)

REM 检查数据文件是否存在
if not exist "%WAREHOUSE_CSV%" (
    echo [ERROR] 库房数据文件不存在: %WAREHOUSE_CSV%
    exit /b 1
)
if not exist "%DEPARTMENT_CSV%" (
    echo [ERROR] 申领数据文件不存在: %DEPARTMENT_CSV%
    exit /b 1
)
if not exist "%HIS_CSV%" (
    echo [ERROR] HIS数据文件不存在: %HIS_CSV%
    exit /b 1
)

echo [INFO] 使用数据文件:
echo   库房: %WAREHOUSE_CSV%
echo   申领: %DEPARTMENT_CSV%
echo   HIS:  %HIS_CSV%
echo.

REM 确保数据目录存在
if not exist %DATA_DIR% mkdir %DATA_DIR%

REM 运行检测
echo [STEP 1] 初始化数据库...
python -m consumable_tracker master-data init --db %DB_PATH%

echo.
echo [STEP 2] 导入示例主数据...
python -m consumable_tracker master-data import --db %DB_PATH% --file %DATA_DIR%\sample_master.csv --skip-errors

echo.
echo [STEP 3] 执行一致性检测...
python -m consumable_tracker check ^
    --db %DB_PATH% ^
    --warehouse-csv "%WAREHOUSE_CSV%" ^
    --department-csv "%DEPARTMENT_CSV%" ^
    --his-csv "%HIS_CSV%" ^
    --output %OUTPUT_HTML% ^
    --alignment-mode date

echo.
echo [STEP 4] 导出结果...
python -m consumable_tracker export ^
    --db %DB_PATH% ^
    --warehouse-csv "%WAREHOUSE_CSV%" ^
    --department-csv "%DEPARTMENT_CSV%" ^
    --his-csv "%HIS_CSV%"

echo.
echo ========================================
echo  检测完成！报告已生成: %OUTPUT_HTML%
echo ========================================
pause