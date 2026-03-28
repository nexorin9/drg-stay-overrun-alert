"""科室日报生成器 - 按科室汇总预警数据，生成适合科主任阅读的日报摘要"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Dict, Any, Optional

from src.alert_engine import OverrunAlert, sort_alerts_by_risk, generate_summary
from src.patient_event import Patient


@dataclass
class DepartmentDailyReport:
    """科室级超转预警日报"""
    dept_name: str                          # 科室名称
    date: str                               # 报表日期 (YYYY-MM-DD)
    total_patients: int                    # 科室在院患者总数
    alert_count: int                        # 预警患者数
    high_risk_patients: List[Dict[str, Any]] # 高危患者列表
    top_drivers: List[Dict[str, Any]]       # 推动超期的主要原因（归因）
    top_recommendations: List[str]           # 优先整改事项（TOP 3 建议）
    llm_summary: Optional[str] = None        # LLM 生成的摘要（可选）

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典（用于JSON序列化）"""
        return {
            'dept_name': self.dept_name,
            'date': self.date,
            'total_patients': self.total_patients,
            'alert_count': self.alert_count,
            'high_risk_patients': self.high_risk_patients,
            'top_drivers': self.top_drivers,
            'top_recommendations': self.top_recommendations,
            'llm_summary': self.llm_summary
        }

    def to_console_text(self) -> str:
        """生成适合控制台输出的文本格式"""
        lines = []
        lines.append("━" * 50)
        lines.append(f"科室超转预警日报")
        lines.append("━" * 50)
        lines.append(f"科室: {self.dept_name}")
        lines.append(f"日期: {self.date}")
        lines.append("")
        lines.append("【概览】")
        lines.append(f"  在院患者总数: {self.total_patients}")
        lines.append(f"  预警患者数: {self.alert_count}")
        if self.high_risk_patients:
            lines.append(f"  高危患者: {len(self.high_risk_patients)}")
        lines.append("")

        if self.high_risk_patients:
            lines.append("【高危患者列表】")
            for i, p in enumerate(self.high_risk_patients, 1):
                overrun_text = f"+{p['overrun_days']}天" if p['overrun_days'] > 0 else f"{p['overrun_days']}天"
                lines.append(f"  {i}. {p['patient_name']} ({p['patient_id']})")
                lines.append(f"     DRG: {p['drg_code']} | 住院: {p['current_day']}天/标杆{p['benchmark_days']}天 | 超期: {overrun_text}")
                lines.append(f"     风险评分: {p['risk_score']:.1f}")
            lines.append("")

        if self.top_drivers:
            lines.append("【超期主要原因（归因分析）】")
            for i, d in enumerate(self.top_drivers, 1):
                lines.append(f"  {i}. {d['reason']}: {d['count']}例 ({d['percentage']:.1f}%)")
            lines.append("")

        if self.top_recommendations:
            lines.append("【优先整改事项（TOP 3）】")
            for i, rec in enumerate(self.top_recommendations, 1):
                lines.append(f"  {i}. {rec}")
        lines.append("")
        lines.append("━" * 50)
        return "\n".join(lines)

    def to_markdown_text(self) -> str:
        """生成 Markdown 格式，便于复制到科主任汇报材料"""
        lines = []
        lines.append(f"# {self.dept_name} 住院天数超转预警日报")
        lines.append("")
        lines.append(f"**日期**: {self.date}")
        lines.append("")
        lines.append("## 概览")
        lines.append("")
        lines.append(f"| 指标 | 数值 |")
        lines.append(f"|------|------|")
        lines.append(f"| 在院患者总数 | {self.total_patients} |")
        lines.append(f"| 预警患者数 | {self.alert_count} |")
        lines.append(f"| 高危患者数 | {len(self.high_risk_patients)} |")
        lines.append("")

        if self.high_risk_patients:
            lines.append("## 高危患者列表")
            lines.append("")
            lines.append(f"| 患者姓名 | 患者ID | DRG | 住院天数 | 标杆天数 | 超期天数 | 风险评分 |")
            lines.append(f"|----------|--------|-----|----------|----------|----------|----------|")
            for p in self.high_risk_patients:
                overrun_text = f"+{p['overrun_days']}" if p['overrun_days'] > 0 else str(p['overrun_days'])
                lines.append(f"| {p['patient_name']} | {p['patient_id']} | {p['drg_code']} | {p['current_day']} | {p['benchmark_days']} | {overrun_text} | {p['risk_score']:.1f} |")
            lines.append("")

        if self.top_drivers:
            lines.append("## 超期原因归因分析")
            lines.append("")
            for d in self.top_drivers:
                lines.append(f"- **{d['reason']}**: {d['count']}例 ({d['percentage']:.1f}%)")
            lines.append("")

        if self.top_recommendations:
            lines.append("## 优先整改事项")
            lines.append("")
            for i, rec in enumerate(self.top_recommendations, 1):
                lines.append(f"{i}. {rec}")
            lines.append("")

        if self.llm_summary:
            lines.append("## AI 分析摘要")
            lines.append("")
            lines.append(self.llm_summary)
            lines.append("")

        return "\n".join(lines)


def generate_dept_report(
    dept_name: str,
    alerts: List[OverrunAlert],
    all_patients: List[Patient],
    date: str,
    llm_summary: Optional[str] = None
) -> DepartmentDailyReport:
    """
    生成指定科室的日报

    Args:
        dept_name: 科室名称
        alerts: 所有预警列表（将被筛选）
        all_patients: 所有患者列表（用于统计科室在院患者总数）
        date: 报表日期 (YYYY-MM-DD)
        llm_summary: LLM 生成的摘要（可选）

    Returns:
        DepartmentDailyReport 科室日报对象
    """
    # 筛选本科室的预警
    dept_alerts = [a for a in alerts if dept_name.lower() in a.dept_name.lower()]

    # 统计本科室在院患者总数
    dept_patients = [p for p in all_patients if dept_name.lower() in p.dept_name.lower()]
    total_patients = len(dept_patients)

    # 高危患者列表
    high_risk_alerts = [a for a in dept_alerts if a.risk_level == 'high']
    high_risk_patients = []
    for a in high_risk_alerts:
        high_risk_patients.append({
            'patient_id': a.patient_id,
            'patient_name': a.patient_name,
            'drg_code': a.drg_code,
            'drg_name': a.drg_name,
            'current_day': a.current_day,
            'benchmark_days': a.benchmark_days,
            'overrun_days': a.overrun_days,
            'risk_score': a.risk_score,
            'risk_level': a.risk_level
        })

    # 按风险评分排序
    high_risk_patients.sort(key=lambda x: x['risk_score'], reverse=True)

    # 超期原因归因分析
    top_drivers = _analyze_top_drivers(dept_alerts)

    # TOP 3 整改建议
    top_recommendations = _get_top_recommendations(dept_alerts)

    return DepartmentDailyReport(
        dept_name=dept_name,
        date=date,
        total_patients=total_patients,
        alert_count=len(dept_alerts),
        high_risk_patients=high_risk_patients,
        top_drivers=top_drivers,
        top_recommendations=top_recommendations,
        llm_summary=llm_summary
    )


def _analyze_top_drivers(alerts: List[OverrunAlert]) -> List[Dict[str, Any]]:
    """分析推动超期的主要原因（归因）"""
    from collections import Counter
    from src.alert_engine import DelayReason

    driver_reasons: List[str] = []
    for alert in alerts:
        for event_with_delay in alert.driver_events:
            driver_reasons.append(event_with_delay.delay_reason.value)

    if not driver_reasons:
        return []

    # 统计各原因数量
    reason_counts = Counter(driver_reasons)
    total = len(driver_reasons)

    # 转换为列表并按数量降序排列
    driver_list = []
    for reason, count in reason_counts.most_common():
        driver_list.append({
            'reason': reason,
            'count': count,
            'percentage': (count / total) * 100 if total > 0 else 0
        })

    return driver_list


def _get_top_recommendations(alerts: List[OverrunAlert]) -> List[str]:
    """获取最常见的整改建议（TOP 3）"""
    from collections import Counter

    all_recommendations: List[str] = []
    for alert in alerts:
        for rec in alert.recommendations:
            # 提取建议关键词用于归类
            all_recommendations.append(rec)

    if not all_recommendations:
        return []

    # 归类相似建议
    categorized_recs = _categorize_recommendations(all_recommendations)

    # 按出现频率降序，取 TOP 3
    return [rec for rec, _ in categorized_recs[:3]]


def _categorize_recommendations(recommendations: List[str]) -> List[tuple]:
    """
    将相似建议归类，返回 (代表建议文本, 出现次数) 列表

    这是一个简化实现，实际生产环境可能需要更复杂的语义归类
    """
    from collections import Counter

    # 定义建议类别关键词
    category_keywords = {
        '调整检查顺序，加快检查进度': ['检查', '加快检查', '调整检查', '优化检查'],
        '提前预约手术，协调手术室排期': ['手术', '排期', '协调手术', '提前预约'],
        '联系药剂科，协调药品供应': ['药品', '缺货', '药剂科', '协调药品', '供药'],
        '协调床位，加快转科/转床': ['床位', '转科', '转床', '病房'],
        '加快会诊响应速度': ['会诊', '会诊等待', '加快会诊'],
        '评估提前出院可能性': ['出院', '提前出院', '评估出院'],
    }

    categorized: Dict[str, int] = {}
    uncategorized: List[str] = []

    for rec in recommendations:
        found = False
        for category, keywords in category_keywords.items():
            if any(kw in rec for kw in keywords):
                categorized[category] = categorized.get(category, 0) + 1
                found = True
                break
        if not found:
            uncategorized.append(rec)

    # 添加未归类建议
    if uncategorized:
        counter = Counter(uncategorized)
        for rec, count in counter.most_common(3):
            categorized[rec] = categorized.get(rec, 0) + count

    # 按出现次数降序排列
    return sorted(categorized.items(), key=lambda x: x[1], reverse=True)


def get_all_departments(alerts: List[OverrunAlert]) -> List[str]:
    """获取所有有预警的科室列表"""
    dept_set = set()
    for alert in alerts:
        dept_set.add(alert.dept_name)
    return sorted(list(dept_set))