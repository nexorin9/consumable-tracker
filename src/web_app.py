"""
耗材三系统一致性检测器 - Web界面
提供检测结果查看、规则配置、报告查看功能
"""

import os
import sys
from datetime import datetime
from pathlib import Path

from flask import Flask, render_template, request, jsonify, send_file
from rich.console import Console

# 添加 src 目录到路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from models import DatabaseManager
from discrepancy_engine import DiscrepancyEngine
from attribution_engine import AttributionEngine
from alignment_engine import AlignmentEngine

app = Flask(__name__, template_folder='../templates')

# 配置
BASE_DIR = Path(__file__).parent.parent
DB_PATH = BASE_DIR / 'consumables.db'
DATA_DIR = BASE_DIR / 'data'
EXPORT_DIR = BASE_DIR / 'exports'

console = Console()


def get_db():
    """获取数据库管理器"""
    return DatabaseManager(str(DB_PATH))


@app.route('/')
def index():
    """仪表盘首页 - 检测结果概览"""
    db = get_db()

    # 获取统计数据
    stats = {
        'total_consumables': 0,
        'discrepancy_count': 0,
        'critical_count': 0,
        'warning_count': 0,
        'last_check_time': '从未运行'
    }

    try:
        # 读取最近检测记录
        check_logs_path = BASE_DIR / 'logs' / 'check.log'
        if check_logs_path.exists():
            with open(check_logs_path, 'r', encoding='utf-8') as f:
                lines = f.readlines()
                if lines:
                    for line in reversed(lines):
                        if '检测完成' in line:
                            stats['last_check_time'] = line.strip()[:19]
                            break
    except Exception:
        pass

    return render_template('dashboard.html', stats=stats)


@app.route('/dashboard/data')
def dashboard_data():
    """获取仪表盘JSON数据"""
    db = get_db()

    # 获取耗材总数
    consumables = db.get_all_consumables()
    stats = {
        'total_consumables': len(consumables),
        'discrepancy_count': 0,
        'critical_count': 0,
        'warning_count': 0,
    }

    # 获取不一致记录
    try:
        conn = db.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT COUNT(*) FROM consumption_records
            WHERE is_discrepancy = 1
        """)
        stats['discrepancy_count'] = cursor.fetchone()[0]

        cursor.execute("""
            SELECT COUNT(*) FROM consumption_records
            WHERE severity = '严重'
        """)
        stats['critical_count'] = cursor.fetchone()[0]

        cursor.execute("""
            SELECT COUNT(*) FROM consumption_records
            WHERE severity = '警告'
        """)
        stats['warning_count'] = cursor.fetchone()[0]
        conn.close()
    except Exception:
        pass

    return jsonify(stats)


@app.route('/rules')
def rules_config():
    """规则配置页面"""
    return render_template('rules_config.html')


@app.route('/rules/data')
def rules_data():
    """获取规则列表JSON"""
    db = get_db()
    rules = db.get_all_rules()
    return jsonify({'rules': rules})


@app.route('/rules/add', methods=['POST'])
def rules_add():
    """添加规则"""
    data = request.json
    db = get_db()

    rule = {
        'name': data.get('name'),
        'consumable_category': data.get('category', ''),
        'check_type': data.get('check_type', 'absolute'),
        'threshold': float(data.get('threshold', 0)),
        'severity': data.get('severity', '警告'),
        'description': data.get('description', '')
    }

    db.add_rule(rule)
    return jsonify({'success': True})


@app.route('/rules/delete/<int:rule_id>', methods=['POST'])
def rules_delete(rule_id):
    """删除规则"""
    db = get_db()
    db.delete_rule(rule_id)
    return jsonify({'success': True})


@app.route('/report')
def report_viewer():
    """报告查看页面"""
    # 获取可用的报告文件
    reports = []
    try:
        for f in EXPORT_DIR.glob('*.html'):
            reports.append({
                'name': f.name,
                'path': f.name,
                'size': f.stat().st_size,
                'modified': datetime.fromtimestamp(f.stat().st_mtime).strftime('%Y-%m-%d %H:%M')
            })
    except Exception:
        pass

    return render_template('report_viewer.html', reports=reports)


@app.route('/report/<path:filename>')
def serve_report(filename):
    """查看报告文件"""
    report_path = EXPORT_DIR / filename
    if report_path.exists():
        return send_file(report_path)
    return "报告不存在", 404


@app.route('/report/generate', methods=['POST'])
def generate_report():
    """生成报告"""
    data = request.json
    period = data.get('period', 'month')

    try:
        from report_generator import ReportGenerator
        generator = ReportGenerator(str(DB_PATH), str(EXPORT_DIR))
        report_path = generator.generate_html_report(period=period)

        return jsonify({
            'success': True,
            'report_path': os.path.basename(report_path)
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/consumables')
def api_consumables():
    """获取耗材列表API"""
    db = get_db()
    consumables = db.get_all_consumables()

    result = []
    for c in consumables:
        result.append({
            'id': c['id'],
            'hospital_code': c['hospital_code'],
            'name': c['name'],
            'spec': c['spec'],
            'unit': c['unit']
        })

    return jsonify({'consumables': result})


@app.route('/api/discrepancies')
def api_discrepancies():
    """获取不一致记录API"""
    db = get_db()

    try:
        conn = db.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT cr.*, cm.name as consumable_name, cm.hospital_code
            FROM consumption_records cr
            LEFT JOIN consumable_master cm ON cr.consumable_id = cm.id
            WHERE cr.is_discrepancy = 1
            ORDER BY cr.record_date DESC
            LIMIT 100
        """)
        rows = cursor.fetchall()
        conn.close()

        result = []
        for r in rows:
            result.append({
                'id': r[0],
                'consumable_name': r[1],
                'hospital_code': r[2],
                'system_source': r[3],
                'quantity': r[4],
                'record_date': r[5],
                'severity': r[6],
                'is_discrepancy': bool(r[7])
            })

        return jsonify({'discrepancies': result})
    except Exception:
        return jsonify({'discrepancies': []})


@app.route('/health')
def health_check():
    """健康检查"""
    return jsonify({'status': 'ok', 'timestamp': datetime.now().isoformat()})


def create_static_dirs():
    """创建静态资源目录"""
    static_dir = BASE_DIR / 'static'
    static_dir.mkdir(exist_ok=True)

    css_dir = static_dir / 'css'
    css_dir.mkdir(exist_ok=True)

    js_dir = static_dir / 'js'
    js_dir.mkdir(exist_ok=True)


def init_web_app():
    """初始化Web应用"""
    # 确保必要目录存在
    create_static_dirs()

    # 检查数据库
    if not DB_PATH.exists():
        console.print("[yellow]数据库不存在，首次运行请先执行 check 命令初始化数据[/yellow]")


if __name__ == '__main__':
    init_web_app()
    console.print("[green]启动Web服务: http://localhost:5000[/green]")
    app.run(host='0.0.0.0', port=5000, debug=True)