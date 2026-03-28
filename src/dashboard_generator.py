"""
预警仪表盘生成器 - 生成自包含的 HTML 可视化仪表盘
"""

import json
import os
from typing import List, Dict, Any, Optional
from datetime import datetime

from src.alert_engine import OverrunAlert, AlertSummary
from src.demo_data import get_demo_patients, get_demo_benchmarks
from src.benchmark_loader import BenchmarkLoader
from src.patient_event import PatientEventRepository
from src.alert_engine import AlertEngine, sort_alerts_by_risk, filter_alerts_by_dept, filter_alerts_by_drg, generate_summary
from src.recommendation_generator import RecommendationGenerator


class DashboardGenerator:
    """预警仪表盘生成器"""

    def __init__(self, drg_path: str = None, patient_path: str = None, demo_mode: bool = False):
        self.drg_path = drg_path
        self.patient_path = patient_path
        self.demo_mode = demo_mode
        self.alert_engine = AlertEngine()
        self.rec_generator = RecommendationGenerator()
        self._benchmarks: Optional[Dict] = None
        self._patients: Optional[List] = None

    def _load_data(self) -> None:
        """加载数据和标杆数据"""
        if self.demo_mode:
            if self._benchmarks is None:
                demo_benchmarks = get_demo_benchmarks()
                self._benchmarks = demo_benchmarks
            if self._patients is None:
                self._patients = get_demo_patients()
        else:
            if self._benchmarks is None:
                bench_loader = BenchmarkLoader(self.drg_path)
                self._benchmarks = {b.drg_code: b for b in bench_loader.get_all_benchmarks()}
            if self._patients is None:
                repo = PatientEventRepository(self.patient_path)
                self._patients = repo.get_all_patients()

    def generate_alerts_data(
        self,
        date_str: str = None,
        threshold_days: int = 3,
        dept_filter: str = None,
        drg_filter: str = None
    ) -> Dict[str, Any]:
        """
        生成仪表盘所需的预警数据

        Returns:
            包含 alerts 和 summary 的字典
        """
        self._load_data()

        ref_date = datetime.strptime(date_str, '%Y-%m-%d') if date_str else datetime.now()

        # 批量扫描
        alerts = self.alert_engine.scan_all_patients(
            self._patients,
            self._benchmarks,
            ref_date,
            threshold_days
        )

        # 筛选
        if dept_filter:
            alerts = filter_alerts_by_dept(alerts, dept_filter)
        if drg_filter:
            alerts = filter_alerts_by_drg(alerts, drg_filter)

        # 排序
        alerts = sort_alerts_by_risk(alerts)

        # 为每个预警添加整改建议
        for alert in alerts:
            recommendations = self.rec_generator.generate_recommendations(alert)
            ranked_recs = self.rec_generator.rank_recommendations(recommendations)
            alert.recommendations = [r.text for r in ranked_recs]

        # 生成摘要
        summary = generate_summary(alerts)

        return {
            'alerts': [alert.to_dict() for alert in alerts],
            'summary': summary.to_dict()
        }

    def generate_dashboard_html(
        self,
        alerts_data: Dict[str, Any],
        output_path: str = None,
        title: str = "DRG住院天数超转预警仪表盘"
    ) -> str:
        """
        生成自包含的 HTML 仪表盘

        Args:
            alerts_data: 包含 alerts 和 summary 的数据
            output_path: 输出文件路径（可选）
            title: 仪表盘标题

        Returns:
            HTML 文件路径
        """
        alerts = alerts_data.get('alerts', [])
        summary = alerts_data.get('summary', {})

        # 准备图表数据
        # 1. 风险评分分布（柱状图）
        risk_score_buckets = {
            '0-20': 0, '21-40': 0, '41-60': 0, '61-80': 0, '81-100': 0
        }
        for alert in alerts:
            score = alert.get('risk_score', 0)
            if score <= 20:
                risk_score_buckets['0-20'] += 1
            elif score <= 40:
                risk_score_buckets['21-40'] += 1
            elif score <= 60:
                risk_score_buckets['41-60'] += 1
            elif score <= 80:
                risk_score_buckets['61-80'] += 1
            else:
                risk_score_buckets['81-100'] += 1

        # 2. 科室分布（饼图）
        dept_distribution = summary.get('dept_distribution', {})
        dept_labels = list(dept_distribution.keys())
        dept_data = list(dept_distribution.values())

        # 3. DRG类型分布（饼图）
        drg_distribution = summary.get('drg_distribution', {})
        drg_labels = list(drg_distribution.keys())
        drg_data = list(drg_distribution.values())

        # 4. 超期天数分布（折线图）- 按超期天数区间统计
        overrun_distribution = {
            '已超期(>5天)': 0,
            '已超期(1-5天)': 0,
            '临界(0天)': 0,
            '预警(<-3天)': 0,
            '安全(<= -3天)': 0
        }
        for alert in alerts:
            overrun = alert.get('overrun_days', 0)
            if overrun > 5:
                overrun_distribution['已超期(>5天)'] += 1
            elif overrun > 0:
                overrun_distribution['已超期(1-5天)'] += 1
            elif overrun == 0:
                overrun_distribution['临界(0天)'] += 1
            elif overrun > -3:
                overrun_distribution['预警(<-3天)'] += 1
            else:
                overrun_distribution['安全(<= -3天)'] += 1

        # 风险等级分布
        risk_level_counts = {
            'high': summary.get('high_risk_count', 0),
            'medium': summary.get('medium_risk_count', 0),
            'low': summary.get('low_risk_count', 0)
        }

        # 患者预警列表数据（JSON）
        alerts_json = json.dumps(alerts, ensure_ascii=False)

        # 生成 HTML
        html_content = f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{title}</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
    <style>
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
            background: linear-gradient(135deg, #1e3c72 0%, #2a5298 100%);
            min-height: 100vh;
            padding: 20px;
        }}
        .container {{
            max-width: 1400px;
            margin: 0 auto;
        }}
        .header {{
            background: white;
            border-radius: 12px;
            padding: 24px;
            margin-bottom: 20px;
            box-shadow: 0 4px 6px rgba(0,0,0,0.1);
        }}
        .header h1 {{
            color: #1e3c72;
            font-size: 28px;
            margin-bottom: 8px;
        }}
        .header .subtitle {{
            color: #666;
            font-size: 14px;
        }}
        .stats-row {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 16px;
            margin-bottom: 20px;
        }}
        .stat-card {{
            background: white;
            border-radius: 12px;
            padding: 20px;
            text-align: center;
            box-shadow: 0 4px 6px rgba(0,0,0,0.1);
            transition: transform 0.2s;
        }}
        .stat-card:hover {{
            transform: translateY(-4px);
        }}
        .stat-card.high {{ border-left: 4px solid #e74c3c; }}
        .stat-card.medium {{ border-left: 4px solid #f39c12; }}
        .stat-card.low {{ border-left: 4px solid #27ae60; }}
        .stat-card.total {{ border-left: 4px solid #3498db; }}
        .stat-value {{
            font-size: 36px;
            font-weight: bold;
            margin-bottom: 4px;
        }}
        .stat-value.high {{ color: #e74c3c; }}
        .stat-value.medium {{ color: #f39c12; }}
        .stat-value.low {{ color: #27ae60; }}
        .stat-value.total {{ color: #3498db; }}
        .stat-label {{
            color: #666;
            font-size: 14px;
        }}
        .charts-row {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(400px, 1fr));
            gap: 20px;
            margin-bottom: 20px;
        }}
        .chart-card {{
            background: white;
            border-radius: 12px;
            padding: 20px;
            box-shadow: 0 4px 6px rgba(0,0,0,0.1);
        }}
        .chart-title {{
            font-size: 16px;
            font-weight: 600;
            color: #333;
            margin-bottom: 16px;
            padding-bottom: 8px;
            border-bottom: 2px solid #3498db;
        }}
        .chart-container {{
            position: relative;
            height: 250px;
        }}
        .table-card {{
            background: white;
            border-radius: 12px;
            padding: 20px;
            box-shadow: 0 4px 6px rgba(0,0,0,0.1);
            overflow-x: auto;
        }}
        table {{
            width: 100%;
            border-collapse: collapse;
        }}
        th {{
            background: #f8f9fa;
            padding: 12px;
            text-align: left;
            font-weight: 600;
            color: #333;
            border-bottom: 2px solid #dee2e6;
        }}
        td {{
            padding: 12px;
            border-bottom: 1px solid #dee2e6;
        }}
        tr:hover {{
            background: #f8f9fa;
        }}
        .risk-badge {{
            display: inline-block;
            padding: 4px 12px;
            border-radius: 12px;
            font-size: 12px;
            font-weight: 600;
        }}
        .risk-badge.high {{
            background: #fdecea;
            color: #e74c3c;
        }}
        .risk-badge.medium {{
            background: #fef5e6;
            color: #f39c12;
        }}
        .risk-badge.low {{
            background: #e8f8f0;
            color: #27ae60;
        }}
        .overrun-text {{
            font-weight: 600;
        }}
        .overrun-text.positive {{
            color: #e74c3c;
        }}
        .overrun-text.negative {{
            color: #27ae60;
        }}
        .overrun-text.zero {{
            color: #f39c12;
        }}
        .footer {{
            text-align: center;
            color: rgba(255,255,255,0.7);
            margin-top: 20px;
            font-size: 12px;
        }}
        @media (max-width: 768px) {{
            .charts-row {{
                grid-template-columns: 1fr;
            }}
            .header h1 {{
                font-size: 22px;
            }}
            .stat-value {{
                font-size: 28px;
            }}
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>{title}</h1>
            <div class="subtitle">生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</div>
        </div>

        <div class="stats-row">
            <div class="stat-card total">
                <div class="stat-value total">{summary.get('total_alerts', 0)}</div>
                <div class="stat-label">预警总数</div>
            </div>
            <div class="stat-card high">
                <div class="stat-value high">{summary.get('high_risk_count', 0)}</div>
                <div class="stat-label">高危预警</div>
            </div>
            <div class="stat-card medium">
                <div class="stat-value medium">{summary.get('medium_risk_count', 0)}</div>
                <div class="stat-label">中危预警</div>
            </div>
            <div class="stat-card low">
                <div class="stat-value low">{summary.get('low_risk_count', 0)}</div>
                <div class="stat-label">低危预警</div>
            </div>
        </div>

        <div class="charts-row">
            <div class="chart-card">
                <div class="chart-title">风险评分分布</div>
                <div class="chart-container">
                    <canvas id="riskScoreChart"></canvas>
                </div>
            </div>
            <div class="chart-card">
                <div class="chart-title">预警等级分布</div>
                <div class="chart-container">
                    <canvas id="riskLevelChart"></canvas>
                </div>
            </div>
        </div>

        <div class="charts-row">
            <div class="chart-card">
                <div class="chart-title">科室分布</div>
                <div class="chart-container">
                    <canvas id="deptChart"></canvas>
                </div>
            </div>
            <div class="chart-card">
                <div class="chart-title">DRG类型分布</div>
                <div class="chart-container">
                    <canvas id="drgChart"></canvas>
                </div>
            </div>
        </div>

        <div class="charts-row">
            <div class="chart-card" style="grid-column: span 2;">
                <div class="chart-title">超期天数趋势分布</div>
                <div class="chart-container">
                    <canvas id="overrunChart"></canvas>
                </div>
            </div>
        </div>

        <div class="table-card">
            <div class="chart-title">预警患者详情</div>
            <table>
                <thead>
                    <tr>
                        <th>患者ID</th>
                        <th>姓名</th>
                        <th>科室</th>
                        <th>DRG</th>
                        <th>住院天数</th>
                        <th>超期天数</th>
                        <th>风险评分</th>
                        <th>预警等级</th>
                    </tr>
                </thead>
                <tbody id="alertsTableBody">
                </tbody>
            </table>
        </div>

        <div class="footer">
            <p>DRG住院天数超转预警系统 | 数据仅供参考，请以实际临床判断为准</p>
        </div>
    </div>

    <script>
        // 图表配色方案
        const chartColors = {{
            red: 'rgba(231, 76, 60, 0.8)',
            orange: 'rgba(243, 156, 18, 0.8)',
            green: 'rgba(39, 174, 96, 0.8)',
            blue: 'rgba(52, 152, 219, 0.8)',
            purple: 'rgba(155, 89, 182, 0.8)',
            yellow: 'rgba(241, 196, 15, 0.8)',
            teal: 'rgba(26, 188, 156, 0.8)',
            pink: 'rgba(255, 99, 132, 0.8)',
        }};

        // 风险评分分布柱状图
        new Chart(document.getElementById('riskScoreChart'), {{
            type: 'bar',
            data: {{
                labels: {list(risk_score_buckets.keys())},
                datasets: [{{
                    label: '患者数量',
                    data: {list(risk_score_buckets.values())},
                    backgroundColor: [
                        'rgba(39, 174, 96, 0.8)',
                        'rgba(46, 204, 113, 0.8)',
                        'rgba(241, 196, 15, 0.8)',
                        'rgba(243, 156, 18, 0.8)',
                        'rgba(231, 76, 60, 0.8)'
                    ],
                    borderWidth: 0,
                    borderRadius: 4
                }}]
            }},
            options: {{
                responsive: true,
                maintainAspectRatio: false,
                plugins: {{
                    legend: {{ display: false }}
                }},
                scales: {{
                    y: {{
                        beginAtZero: true,
                        ticks: {{ stepSize: 1 }}
                    }}
                }}
            }}
        }});

        // 预警等级分布饼图
        new Chart(document.getElementById('riskLevelChart'), {{
            type: 'doughnut',
            data: {{
                labels: ['高危', '中危', '低危'],
                datasets: [{{
                    data: [
                        {risk_level_counts['high']},
                        {risk_level_counts['medium']},
                        {risk_level_counts['low']}
                    ],
                    backgroundColor: [
                        chartColors.red,
                        chartColors.orange,
                        chartColors.green
                    ],
                    borderWidth: 0
                }}]
            }},
            options: {{
                responsive: true,
                maintainAspectRatio: false,
                plugins: {{
                    legend: {{
                        position: 'bottom'
                    }}
                }}
            }}
        }});

        // 科室分布饼图
        new Chart(document.getElementById('deptChart'), {{
            type: 'pie',
            data: {{
                labels: {dept_labels},
                datasets: [{{
                    data: {dept_data},
                    backgroundColor: Object.values(chartColors).slice(0, {len(dept_labels)}),
                    borderWidth: 0
                }}]
            }},
            options: {{
                responsive: true,
                maintainAspectRatio: false,
                plugins: {{
                    legend: {{
                        position: 'right',
                        labels: {{ boxWidth: 12 }}
                    }}
                }}
            }}
        }});

        // DRG类型分布饼图
        new Chart(document.getElementById('drgChart'), {{
            type: 'pie',
            data: {{
                labels: {drg_labels},
                datasets: [{{
                    data: {drg_data},
                    backgroundColor: Object.values(chartColors).slice(0, {len(drg_labels)}),
                    borderWidth: 0
                }}]
            }},
            options: {{
                responsive: true,
                maintainAspectRatio: false,
                plugins: {{
                    legend: {{
                        position: 'right',
                        labels: {{ boxWidth: 12 }}
                    }}
                }}
            }}
        }});

        // 超期天数趋势折线图
        new Chart(document.getElementById('overrunChart'), {{
            type: 'line',
            data: {{
                labels: {list(overrun_distribution.keys())},
                datasets: [{{
                    label: '患者数量',
                    data: {list(overrun_distribution.values())},
                    borderColor: chartColors.blue,
                    backgroundColor: 'rgba(52, 152, 219, 0.1)',
                    fill: true,
                    tension: 0.4,
                    pointRadius: 6,
                    pointBackgroundColor: chartColors.blue
                }}]
            }},
            options: {{
                responsive: true,
                maintainAspectRatio: false,
                plugins: {{
                    legend: {{ display: false }}
                }},
                scales: {{
                    y: {{
                        beginAtZero: true,
                        ticks: {{ stepSize: 1 }}
                    }}
                }}
            }}
        }});

        // 填充患者表格
        const alerts = {alerts_json};
        const tableBody = document.getElementById('alertsTableBody');

        alerts.forEach(alert => {{
            const tr = document.createElement('tr');

            let overrunClass = 'zero';
            let overrunText = alert.overrun_days.toString();
            if (alert.overrun_days > 0) {{
                overrunClass = 'positive';
                overrunText = '+' + alert.overrun_days;
            }} else if (alert.overrun_days < 0) {{
                overrunClass = 'negative';
            }}

            tr.innerHTML = `
                <td>${{alert.patient_id}}</td>
                <td>${{alert.patient_name}}</td>
                <td>${{alert.dept_name}}</td>
                <td>${{alert.drg_code}}</td>
                <td>${{alert.current_day}}/${{alert.benchmark_days}}</td>
                <td><span class="overrun-text ${{overrunClass}}">${{overrunText}}</span></td>
                <td>${{alert.risk_score.toFixed(1)}}</td>
                <td><span class="risk-badge ${{alert.risk_level}}">${{
                    alert.risk_level === 'high' ? '高危' :
                    alert.risk_level === 'medium' ? '中危' : '低危'
                }}</span></td>
            `;
            tableBody.appendChild(tr);
        }});

        if (alerts.length === 0) {{
            tableBody.innerHTML = '<tr><td colspan="8" style="text-align:center;color:#666;">暂无预警数据</td></tr>';
        }}
    </script>
</body>
</html>'''

        # 确定输出路径
        if output_path is None:
            project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            output_path = os.path.join(project_root, 'dashboard.html')

        # 写入文件
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(html_content)

        return output_path


def generate_dashboard(
    output_path: str = None,
    date_str: str = None,
    threshold_days: int = 3,
    drg_path: str = None,
    patient_path: str = None,
    demo_mode: bool = False
) -> Dict[str, Any]:
    """
    便捷函数：生成预警仪表盘

    Returns:
        包含 html_path 和 data 的字典
    """
    generator = DashboardGenerator(
        drg_path=drg_path,
        patient_path=patient_path,
        demo_mode=demo_mode
    )

    # 生成数据
    alerts_data = generator.generate_alerts_data(
        date_str=date_str,
        threshold_days=threshold_days
    )

    # 生成 HTML
    html_path = generator.generate_dashboard_html(
        alerts_data=alerts_data,
        output_path=output_path
    )

    return {
        'success': True,
        'html_path': html_path,
        'alerts_count': len(alerts_data.get('alerts', [])),
        'summary': alerts_data.get('summary', {})
    }