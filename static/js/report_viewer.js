// 报告查看 JavaScript

document.addEventListener('DOMContentLoaded', function() {
    // 页面加载时自动执行
});

function refreshReports() {
    location.reload();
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
                refreshReports();
                window.open('/report/' + data.report_path, '_blank');
            } else {
                alert('报告生成失败: ' + (data.error || '未知错误'));
            }
        })
        .catch(err => alert('生成请求失败: ' + err));
}

function downloadReport(filename) {
    window.location.href = '/report/' + filename + '/download';
}