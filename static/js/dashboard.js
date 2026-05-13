// 仪表盘 JavaScript

document.addEventListener('DOMContentLoaded', function() {
    loadDashboardData();
    loadDiscrepancies();
});

function loadDashboardData() {
    fetch('/dashboard/data')
        .then(response => response.json())
        .then(data => {
            document.getElementById('total-consumables').textContent = data.total_consumables || 0;
            document.getElementById('discrepancy-count').textContent = data.discrepancy_count || 0;
            document.getElementById('critical-count').textContent = data.critical_count || 0;
            document.getElementById('warning-count').textContent = data.warning_count || 0;
        })
        .catch(err => console.error('加载仪表盘数据失败:', err));
}

function loadDiscrepancies() {
    fetch('/api/discrepancies')
        .then(response => response.json())
        .then(data => {
            const tbody = document.getElementById('discrepancy-table-body');
            if (!tbody) return;

            if (data.discrepancies && data.discrepancies.length > 0) {
                tbody.innerHTML = data.discrepancies.map(d => `
                    <tr class="severity-${d.severity}">
                        <td>${d.consumable_name || '未知'}</td>
                        <td>${d.hospital_code || ''}</td>
                        <td>${d.system_source || ''}</td>
                        <td>${d.quantity || 0}</td>
                        <td>${d.record_date || ''}</td>
                        <td><span class="severity-badge">${d.severity}</span></td>
                    </tr>
                `).join('');
            } else {
                tbody.innerHTML = '<tr><td colspan="6" class="empty-state">暂无不一致记录</td></tr>';
            }
        })
        .catch(err => {
            console.error('加载不一致记录失败:', err);
            document.getElementById('discrepancy-table-body').innerHTML =
                '<tr><td colspan="6" class="error">加载失败</td></tr>';
        });
}

function runCheck() {
    if (!confirm('确定要运行检测吗？这可能需要一些时间。')) return;

    const btn = event.target;
    btn.disabled = true;
    btn.textContent = '检测中...';

    fetch('/api/check/run', { method: 'POST' })
        .then(response => response.json())
        .then(data => {
            if (data.success) {
                alert('检测完成');
                loadDashboardData();
                loadDiscrepancies();
            } else {
                alert('检测失败: ' + (data.error || '未知错误'));
            }
        })
        .catch(err => alert('检测请求失败: ' + err))
        .finally(() => {
            btn.disabled = false;
            btn.textContent = '运行检测';
        });
}

function generateReport() {
    const period = document.getElementById('report-period')?.value || 'month';

    fetch('/report/generate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ period: period })
    })
        .then(response => response.json())
        .then(data => {
            if (data.success) {
                alert('报告生成成功');
                window.open('/report/' + data.report_path, '_blank');
            } else {
                alert('报告生成失败: ' + (data.error || '未知错误'));
            }
        })
        .catch(err => alert('生成请求失败: ' + err));
}