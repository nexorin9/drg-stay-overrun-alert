"""
预警报告导出工具

支持导出为 CSV、JSON、Markdown 格式。
接受字典列表（来自 to_dict() 序列化结果）或 OverrunAlert 对象。
"""

import csv
import json
from datetime import datetime
from typing import List, Dict, Any, Optional
from pathlib import Path


def _is_dict(alert) -> bool:
    """判断 alert 是否是字典类型"""
    return isinstance(alert, dict)


def export_alerts_to_csv(alerts: List, filepath: str) -> Dict[str, Any]:
    """
    导出预警列表到 CSV 文件

    Args:
        alerts: 预警列表（字典列表或 OverrunAlert 对象列表）
        filepath: 目标文件路径

    Returns:
        导出结果字典
    """
    try:
        filepath = Path(filepath)
        filepath.parent.mkdir(parents=True, exist_ok=True)

        with open(filepath, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f)

            # 写入表头
            writer.writerow([
                '患者ID',
                '患者姓名',
                '科室',
                'DRG代码',
                'DRG名称',
                '入院日期',
                '当前住院天数',
                '标杆天数',
                '超期天数',
                '风险评分',
                '风险等级',
                '推动事件',
                '整改建议'
            ])

            # 写入数据
            for alert in alerts:
                if _is_dict(alert):
                    # 处理字典格式
                    driver_events = alert.get('driver_events', []) or []
                    driver_events_str = '; '.join([
                        f"[{e.get('event_type', '')}] {e.get('description', '')} (延迟: {e.get('delay_reason', '')}, {e.get('delay_days', 0)}天)"
                        for e in driver_events
                    ]) if driver_events else ''

                    recommendations = alert.get('recommendations', []) or []
                    recommendations_str = '; '.join(recommendations) if recommendations else ''

                    writer.writerow([
                        alert.get('patient_id', ''),
                        alert.get('patient_name', ''),
                        alert.get('dept_name', ''),
                        alert.get('drg_code', ''),
                        alert.get('drg_name', ''),
                        alert.get('admission_date', ''),
                        alert.get('current_day', 0),
                        alert.get('benchmark_days', 0),
                        alert.get('overrun_days', 0),
                        alert.get('risk_score', 0),
                        alert.get('risk_level', ''),
                        driver_events_str,
                        recommendations_str
                    ])
                else:
                    # 处理 OverrunAlert 对象格式
                    driver_events_str = '; '.join([
                        f"[{e.event.event_type.value}] {e.event.description} (延迟: {e.delay_reason.value}, {e.delay_days}天)"
                        for e in alert.driver_events
                    ]) if alert.driver_events else ''

                    recommendations_str = '; '.join(alert.recommendations) if alert.recommendations else ''

                    writer.writerow([
                        alert.patient_id,
                        alert.patient_name,
                        alert.dept_name,
                        alert.drg_code,
                        alert.drg_name,
                        alert.admission_date.strftime('%Y-%m-%d') if hasattr(alert.admission_date, 'strftime') else str(alert.admission_date),
                        alert.current_day,
                        alert.benchmark_days,
                        alert.overrun_days,
                        round(alert.risk_score, 1),
                        alert.risk_level,
                        driver_events_str,
                        recommendations_str
                    ])

        return {
            'success': True,
            'filepath': str(filepath.absolute()),
            'count': len(alerts),
            'format': 'csv'
        }

    except Exception as e:
        return {
            'success': False,
            'error': str(e),
            'format': 'csv'
        }


def export_alerts_to_json(alerts: List, filepath: str, include_summary: Dict = None) -> Dict[str, Any]:
    """
    导出预警列表到 JSON 文件

    Args:
        alerts: 预警列表（字典列表或 OverrunAlert 对象列表）
        filepath: 目标文件路径
        include_summary: 可选的预警摘要字典

    Returns:
        导出结果字典
    """
    try:
        filepath = Path(filepath)
        filepath.parent.mkdir(parents=True, exist_ok=True)

        # 序列化 alerts
        if alerts and _is_dict(alerts[0]):
            alerts_data = alerts
        else:
            alerts_data = [alert.to_dict() if hasattr(alert, 'to_dict') else alert for alert in alerts]

        data = {
            'export_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'total_count': len(alerts),
            'alerts': alerts_data
        }

        if include_summary:
            data['summary'] = include_summary

        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        return {
            'success': True,
            'filepath': str(filepath.absolute()),
            'count': len(alerts),
            'format': 'json'
        }

    except Exception as e:
        return {
            'success': False,
            'error': str(e),
            'format': 'json'
        }


def export_alerts_to_markdown(alerts: List, filepath: str, summary: Dict = None) -> Dict[str, Any]:
    """
    导出预警列表到 Markdown 格式报告

    Args:
        alerts: 预警列表（字典列表或 OverrunAlert 对象列表）
        filepath: 目标文件路径
        summary: 可选的预警摘要字典

    Returns:
        导出结果字典
    """
    try:
        filepath = Path(filepath)
        filepath.parent.mkdir(parents=True, exist_ok=True)

        lines = []

        # 标题
        lines.append('# 住院天数超转预警报告')
        lines.append('')
        lines.append(f'**生成时间**: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}')
        lines.append('')

        # 摘要
        if summary:
            lines.append('## 预警摘要')
            lines.append('')
            lines.append(f'- **预警总数**: {summary.get("total_alerts", 0)}')
            lines.append(f'- **高危**: {summary.get("high_risk_count", 0)} | **中危**: {summary.get("medium_risk_count", 0)} | **低危**: {summary.get("low_risk_count", 0)}')
            lines.append(f'- **平均风险评分**: {summary.get("avg_risk_score", 0):.1f}')
            lines.append('')

            dept_dist = summary.get('dept_distribution', {})
            if dept_dist:
                lines.append('### 科室分布')
                lines.append('')
                for dept, count in sorted(dept_dist.items(), key=lambda x: x[1], reverse=True):
                    lines.append(f'- {dept}: {count}人')
                lines.append('')

            drg_dist = summary.get('drg_distribution', {})
            if drg_dist:
                lines.append('### DRG类型分布')
                lines.append('')
                for drg, count in sorted(drg_dist.items(), key=lambda x: x[1], reverse=True):
                    lines.append(f'- {drg}: {count}人')
                lines.append('')

        # 预警列表
        lines.append('## 预警患者详情')
        lines.append('')

        for i, alert in enumerate(alerts, 1):
            if _is_dict(alert):
                # 处理字典格式
                risk_level = alert.get('risk_level', 'low')
                risk_emoji = '🔴' if risk_level == 'high' else '🟡' if risk_level == 'medium' else '🟢'
                overrun_days = alert.get('overrun_days', 0)
                overrun_text = f"+{overrun_days}" if overrun_days > 0 else str(overrun_days)
                patient_name = alert.get('patient_name', '')
                patient_id = alert.get('patient_id', '')
                dept_name = alert.get('dept_name', '')
                drg_code = alert.get('drg_code', '')
                drg_name = alert.get('drg_name', '')
                admission_date = alert.get('admission_date', '')
                current_day = alert.get('current_day', 0)
                benchmark_days = alert.get('benchmark_days', 0)
                risk_score = alert.get('risk_score', 0)
                driver_events = alert.get('driver_events', []) or []
                recommendations = alert.get('recommendations', []) or []
            else:
                # 处理 OverrunAlert 对象格式
                risk_level = alert.risk_level
                risk_emoji = '🔴' if risk_level == 'high' else '🟡' if risk_level == 'medium' else '🟢'
                overrun_days = alert.overrun_days
                overrun_text = f"+{overrun_days}" if overrun_days > 0 else str(overrun_days)
                patient_name = alert.patient_name
                patient_id = alert.patient_id
                dept_name = alert.dept_name
                drg_code = alert.drg_code
                drg_name = alert.drg_name
                admission_date = alert.admission_date.strftime('%Y-%m-%d') if hasattr(alert.admission_date, 'strftime') else str(alert.admission_date)
                current_day = alert.current_day
                benchmark_days = alert.benchmark_days
                risk_score = alert.risk_score
                driver_events = alert.driver_events
                recommendations = alert.recommendations

            lines.append(f"### {i}. {patient_name} ({patient_id}) {risk_emoji}")
            lines.append('')
            lines.append(f'- **科室**: {dept_name}')
            lines.append(f'- **DRG**: {drg_code} ({drg_name})')
            lines.append(f'- **入院日期**: {admission_date}')
            lines.append(f'- **住院天数**: {current_day}天 / 标杆{benchmark_days}天')
            lines.append(f'- **超期天数**: {overrun_text}天')
            lines.append(f'- **风险评分**: {risk_score:.1f}/100 ({risk_level})')
            lines.append('')

            if driver_events:
                lines.append('**推动事件**:')
                lines.append('')
                for e in driver_events:
                    if _is_dict(e):
                        lines.append(f'- [{e.get("event_type", "")}] {e.get("description", "")}')
                        lines.append(f'  - 延迟原因: {e.get("delay_reason", "")}, 延迟天数: {e.get("delay_days", 0):.1f}天')
                    else:
                        lines.append(f'- [{e.event.event_type.value}] {e.event.description}')
                        lines.append(f'  - 延迟原因: {e.delay_reason.value}, 延迟天数: {e.delay_days:.1f}天')
                lines.append('')

            if recommendations:
                lines.append('**整改建议**:')
                lines.append('')
                for j, rec in enumerate(recommendations, 1):
                    lines.append(f'{j}. {rec}')
                lines.append('')

            lines.append('---')
            lines.append('')

        with open(filepath, 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines))

        return {
            'success': True,
            'filepath': str(filepath.absolute()),
            'count': len(alerts),
            'format': 'markdown'
        }

    except Exception as e:
        return {
            'success': False,
            'error': str(e),
            'format': 'markdown'
        }


def generate_default_filename(format: str, prefix: str = 'alerts') -> str:
    """
    生成带日期戳的默认文件名

    Args:
        format: 文件格式 (csv, json, markdown)
        prefix: 文件名前缀

    Returns:
        默认文件名，如 alerts_20260329.csv
    """
    date_str = datetime.now().strftime('%Y%m%d')
    extension = {
        'csv': 'csv',
        'json': 'json',
        'markdown': 'md'
    }.get(format, 'txt')

    return f'{prefix}_{date_str}.{extension}'


# 导出主要函数
__all__ = [
    'export_alerts_to_csv',
    'export_alerts_to_json',
    'export_alerts_to_markdown',
    'generate_default_filename'
]