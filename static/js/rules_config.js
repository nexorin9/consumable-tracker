// 规则配置 JavaScript

document.addEventListener('DOMContentLoaded', function() {
    loadRules();

    document.getElementById('rule-form').addEventListener('submit', function(e) {
        e.preventDefault();
        submitRule();
    });
});

function loadRules() {
    fetch('/rules/data')
        .then(response => response.json())
        .then(data => {
            const tbody = document.getElementById('rules-table-body');
            if (!tbody) return;

            if (data.rules && data.rules.length > 0) {
                tbody.innerHTML = data.rules.map(r => `
                    <tr>
                        <td>${r.id}</td>
                        <td>${r.name || ''}</td>
                        <td>${r.consumable_category || ''}</td>
                        <td>${r.check_type || ''}</td>
                        <td>${r.threshold || 0}</td>
                        <td>${r.severity || ''}</td>
                        <td>
                            <button onclick="deleteRule(${r.id})" class="btn btn-small btn-danger">删除</button>
                        </td>
                    </tr>
                `).join('');
            } else {
                tbody.innerHTML = '<tr><td colspan="7" class="empty-state">暂无规则</td></tr>';
            }
        })
        .catch(err => {
            console.error('加载规则失败:', err);
            document.getElementById('rules-table-body').innerHTML =
                '<tr><td colspan="7" class="error">加载失败</td></tr>';
        });
}

function showAddRuleForm() {
    document.getElementById('add-rule-form').style.display = 'block';
}

function hideAddRuleForm() {
    document.getElementById('add-rule-form').style.display = 'none';
    document.getElementById('rule-form').reset();
}

function submitRule() {
    const form = document.getElementById('rule-form');
    const formData = new FormData(form);

    const rule = {
        name: formData.get('name'),
        category: formData.get('category'),
        check_type: formData.get('check_type'),
        threshold: parseFloat(formData.get('threshold')),
        severity: formData.get('severity'),
        description: formData.get('description')
    };

    fetch('/rules/add', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(rule)
    })
        .then(response => response.json())
        .then(data => {
            if (data.success) {
                alert('规则添加成功');
                hideAddRuleForm();
                loadRules();
            } else {
                alert('规则添加失败');
            }
        })
        .catch(err => alert('请求失败: ' + err));
}

function deleteRule(ruleId) {
    if (!confirm('确定要删除这条规则吗？')) return;

    fetch('/rules/delete/' + ruleId, { method: 'POST' })
        .then(response => response.json())
        .then(data => {
            if (data.success) {
                alert('规则删除成功');
                loadRules();
            } else {
                alert('规则删除失败');
            }
        })
        .catch(err => alert('请求失败: ' + err));
}