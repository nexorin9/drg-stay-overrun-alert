"""LLM 报告生成器 - 为预警报告生成 LLM 叙述性分析"""

import os
import json
from typing import List, Dict, Any, Optional
from dataclasses import dataclass

from src.alert_engine import OverrunAlert
from src.recommendation_generator import Recommendation, RecommendationGenerator


# OpenAI API 配置
OPENAI_API_KEY = os.environ.get('OPENAI_API_KEY', '')
OPENAI_API_URL = os.environ.get('OPENAI_API_URL', 'https://api.openai.com/v1/chat/completions')
OPENAI_MODEL = os.environ.get('OPENAI_MODEL', 'gpt-3.5-turbo')


@dataclass
class ReportConfig:
    """报告生成配置"""
    use_llm: bool = True           # 是否使用 LLM 生成
    model: str = OPENAI_MODEL      # LLM 模型
    temperature: float = 0.7      # 生成温度
    max_tokens: int = 1000         # 最大 token 数


class ReportGenerator:
    """
    LLM 报告生成器

    为预警报告生成叙述性分析，包括：
    - 超期原因归因（哪些事件类型最危险）
    - 整改优先级说明（哪些建议节省天数最多）
    - 风险趋势（未来3天预警密度预测）
    """

    def __init__(self, config: ReportConfig = None):
        self.config = config or ReportConfig()
        self.rec_generator = RecommendationGenerator()

    def _build_alert_prompt(self, alert: OverrunAlert, recommendations: List[Recommendation]) -> str:
        """
        构建单条预警的 prompt

        Args:
            alert: 超转预警对象
            recommendations: 整改建议列表

        Returns:
            构造的 prompt 字符串
        """
        # 分析推动事件的类型分布
        event_types: Dict[str, int] = {}
        total_delay_days = 0.0
        for e in alert.driver_events:
            event_type = e.event.event_type.value
            event_types[event_type] = event_types.get(event_type, 0) + 1
            total_delay_days += e.delay_days

        event_type_summary = ", ".join([f"{k}({v}次)" for k, v in event_types.items()])

        # 建议摘要
        top_recommendations = recommendations[:3] if len(recommendations) > 3 else recommendations
        rec_summary = "\n".join([
            f"- {r.text}（预计节省{r.estimated_savings_days}天）"
            for r in top_recommendations
        ])

        # 构建 prompt
        prompt = f"""你是医院DRG管理部门的AI助理，负责分析住院天数超转预警数据。

## 患者信息
- 患者ID: {alert.patient_id}
- 姓名: {alert.patient_name}
- 科室: {alert.dept_name}
- DRG: {alert.drg_code} ({alert.drg_name})
- 入院日期: {alert.admission_date.strftime('%Y-%m-%d')}
- 当前住院天数: {alert.current_day}天
- DRG标杆天数: {alert.benchmark_days}天
- 超期天数: {alert.overrun_days}天
- 风险评分: {alert.risk_score:.1f}/100
- 风险等级: {'高危' if alert.risk_level == 'high' else '中危' if alert.risk_level == 'medium' else '低危'}

## 推动事件分析
- 推动事件总数: {len(alert.driver_events)}个
- 事件类型分布: {event_type_summary}
- 总延迟天数: {total_delay_days:.1f}天

## 整改建议（按优先级排序）
{rec_summary}

## 分析要求
请生成一段简洁的分析报告，包含：
1. 超期主要原因归因（哪些事件类型最危险）
2. 整改优先级说明（哪些建议应该优先执行）
3. 简要风险评估

请用专业但易懂的语言输出报告。"""
        return prompt

    def _build_batch_prompt(self, alerts: List[OverrunAlert]) -> str:
        """
        构建批量预警的 prompt

        Args:
            alerts: 预警列表

        Returns:
            构造的 prompt 字符串
        """
        # 统计摘要
        high_risk = sum(1 for a in alerts if a.risk_level == 'high')
        medium_risk = sum(1 for a in alerts if a.risk_level == 'medium')
        low_risk = sum(1 for a in alerts if a.risk_level == 'low')

        # 科室分布
        dept_counts: Dict[str, int] = {}
        for a in alerts:
            dept_counts[a.dept_name] = dept_counts.get(a.dept_name, 0) + 1
        dept_summary = ", ".join([f"{k}({v}人)" for k, v in sorted(dept_counts.items(), key=lambda x: -x[1])])

        # DRG 分布
        drg_counts: Dict[str, int] = {}
        for a in alerts:
            drg_counts[a.drg_code] = drg_counts.get(a.drg_code, 0) + 1
        top_drgs = sorted(drg_counts.items(), key=lambda x: -x[1])[:5]
        drg_summary = ", ".join([f"{k}({v}人)" for k, v in top_drgs])

        # 风险最高的3个患者
        sorted_alerts = sorted(alerts, key=lambda a: -a.risk_score)
        top3 = sorted_alerts[:3]
        top3_summary = "\n".join([
            f"- {a.patient_id}({a.drg_name}): 超期{a.overrun_days}天, 风险评分{a.risk_score:.1f}"
            for a in top3
        ])

        prompt = f"""你是医院DRG管理部门的AI助理，负责分析批量住院天数超转预警数据。

## 预警统计
- 预警患者总数: {len(alerts)}人
- 高危: {high_risk}人, 中危: {medium_risk}人, 低危: {low_risk}人
- 高危占比: {high_risk * 100 / len(alerts):.1f}%

## 科室分布
{dept_summary}

## DRG类型分布（前5）
{drg_summary}

## 风险最高的患者（TOP3）
{top3_summary}

## 分析要求
请生成一段科室/医院管理层的汇报摘要，包含：
1. 当前预警形势总体评估
2. 主要风险科室和DRG类型分析
3. 重点关注患者（风险最高的3例）
4. 整改建议重点方向

请用专业但易懂的语言输出报告，便于向科主任或院领导汇报。"""
        return prompt

    def _call_llm(self, prompt: str) -> Optional[str]:
        """
        调用 LLM API 生成报告

        Args:
            prompt: 输入的 prompt

        Returns:
            LLM 生成的报告文本，失败时返回 None
        """
        if not self.config.use_llm or not OPENAI_API_KEY:
            return None

        try:
            import urllib.request
            import urllib.error

            headers = {
                'Content-Type': 'application/json',
                'Authorization': f'Bearer {OPENAI_API_KEY}'
            }

            data = {
                'model': self.config.model,
                'messages': [
                    {'role': 'system', 'content': '你是一个专业的医院DRG管理助手。'},
                    {'role': 'user', 'content': prompt}
                ],
                'temperature': self.config.temperature,
                'max_tokens': self.config.max_tokens
            }

            req = urllib.request.Request(
                OPENAI_API_URL,
                data=json.dumps(data).encode('utf-8'),
                headers=headers,
                method='POST'
            )

            with urllib.request.urlopen(req, timeout=30) as response:
                result = json.loads(response.read().decode('utf-8'))
                return result['choices'][0]['message']['content'].strip()

        except Exception as e:
            # LLM 调用失败，降级到模板
            print(f"LLM API 调用失败: {e}", file=__import__('sys').stderr)
            return None

    def _generate_template_narrative(self, alert: OverrunAlert, recommendations: List[Recommendation]) -> str:
        """
        使用模板生成预警叙述（降级模式）

        Args:
            alert: 超转预警对象
            recommendations: 整改建议列表

        Returns:
            模板生成的叙述文本
        """
        # 分析推动事件的类型分布
        event_type_counts: Dict[str, int] = {}
        for e in alert.driver_events:
            event_type = e.event.event_type.value
            event_type_counts[event_type] = event_type_counts.get(event_type, 0) + 1

        # 找出最危险的事件类型
        most_dangerous = max(event_type_counts.items(), key=lambda x: x[1]) if event_type_counts else (None, 0)

        # 风险等级描述
        risk_desc = {
            'high': '高危',
            'medium': '中危',
            'low': '低危'
        }.get(alert.risk_level, '未知')

        # 超期状态描述
        if alert.overrun_days > 0:
            status = f"已超期 {alert.overrun_days} 天"
        elif alert.overrun_days > -3:
            status = f"距超期仅剩 {abs(alert.overrun_days)} 天"
        else:
            status = f"距超期还有 {abs(alert.overrun_days)} 天"

        # 构建叙述
        lines = [
            f"【{risk_desc}预警】患者 {alert.patient_id}（{alert.patient_name}）",
            f"科室：{alert.dept_name} | DRG：{alert.drg_code}（{alert.drg_name}）",
            f"当前状态：住院 {alert.current_day} 天，标杆 {alert.benchmark_days} 天，{status}",
            f"风险评分：{alert.risk_score:.1f}/100",
            "",
            "■ 超期原因归因：",
        ]

        # 添加推动事件分析
        if alert.driver_events:
            lines.append(f"  该患者存在 {len(alert.driver_events)} 个推动超期的关键事件，")
            if most_dangerous[0]:
                lines.append(f"  其中 {most_dangerous[0]} 类事件最为突出（{most_dangerous[1]}次），")
            lines.append("  建议优先处理以降低超期风险。")
        else:
            lines.append("  该患者无明显延迟事件，但已超转，建议复核诊疗计划。")

        lines.append("")
        lines.append("■ 整改优先级说明：")

        # 添加建议摘要
        if recommendations:
            total_savings = sum(r.estimated_savings_days for r in recommendations[:3])
            lines.append(f"  TOP建议可累计节省约 {total_savings:.1f} 天住院时间：")
            for i, rec in enumerate(recommendations[:3], 1):
                lines.append(f"  {i}. {rec.text}（预计节省 {rec.estimated_savings_days:.1f} 天）")
        else:
            lines.append("  暂无具体建议，建议持续观察。")

        return "\n".join(lines)

    def _generate_template_batch_summary(self, alerts: List[OverrunAlert]) -> str:
        """
        使用模板生成批量预警摘要（降级模式）

        Args:
            alerts: 预警列表

        Returns:
            模板生成的摘要文本
        """
        total = len(alerts)
        high_risk = sum(1 for a in alerts if a.risk_level == 'high')
        medium_risk = sum(1 for a in alerts if a.risk_level == 'medium')
        low_risk = sum(1 for a in alerts if a.risk_level == 'low')

        # 科室分布
        dept_counts: Dict[str, int] = {}
        for a in alerts:
            dept_counts[a.dept_name] = dept_counts.get(a.dept_name, 0) + 1
        top_depts = sorted(dept_counts.items(), key=lambda x: -x[1])[:3]

        # DRG 分布
        drg_counts: Dict[str, int] = {}
        for a in alerts:
            drg_counts[a.drg_code] = drg_counts.get(a.drg_code, 0) + 1
        top_drgs = sorted(drg_counts.items(), key=lambda x: -x[1])[:3]

        # 风险最高的患者
        sorted_alerts = sorted(alerts, key=lambda a: -a.risk_score)
        top_patients = sorted_alerts[:3]

        lines = [
            f"【批量预警摘要】共 {total} 名预警患者",
            "",
            "■ 预警分布：",
            f"  高危：{high_risk}人（{high_risk * 100 / total:.1f}%）",
            f"  中危：{medium_risk}人（{medium_risk * 100 / total:.1f}%）",
            f"  低危：{low_risk}人（{low_risk * 100 / total:.1f}%）",
            "",
            "■ 高风险科室：",
        ]

        for dept, count in top_depts:
            lines.append(f"  - {dept}：{count}人")

        lines.append("")
        lines.append("■ 高风险DRG类型：")
        for drg, count in top_drgs:
            lines.append(f"  - {drg}：{count}人")

        lines.append("")
        lines.append("■ 重点关注患者（TOP3）：")
        for a in top_patients:
            lines.append(f"  - {a.patient_id}（{a.drg_name}）：超期{a.overrun_days}天，风险{a.risk_score:.1f}")

        lines.append("")
        lines.append("■ 风险趋势提示：")
        lines.append(f"  未来3天内，预计有 {high_risk} 名患者需要重点关注。")

        return "\n".join(lines)

    def generate_alert_narrative(
        self,
        alert: OverrunAlert,
        recommendations: List[Recommendation] = None
    ) -> str:
        """
        生成单条预警的 LLM 叙述

        Args:
            alert: 超转预警对象
            recommendations: 整改建议列表（可选，如果不提供则自动生成）

        Returns:
            叙述性分析报告
        """
        if recommendations is None:
            recommendations = self.rec_generator.generate_recommendations(alert)
            recommendations = self.rec_generator.rank_recommendations(recommendations)

        # 尝试使用 LLM
        if self.config.use_llm and OPENAI_API_KEY:
            prompt = self._build_alert_prompt(alert, recommendations)
            llm_result = self._call_llm(prompt)
            if llm_result:
                return llm_result

        # 降级到模板
        return self._generate_template_narrative(alert, recommendations)

    def generate_batch_summary(self, alerts: List[OverrunAlert]) -> str:
        """
        生成批量预警的 LLM 摘要报告

        Args:
            alerts: 预警列表

        Returns:
            批量预警摘要报告
        """
        if not alerts:
            return "暂无预警数据。"

        # 尝试使用 LLM
        if self.config.use_llm and OPENAI_API_KEY:
            prompt = self._build_batch_prompt(alerts)
            llm_result = self._call_llm(prompt)
            if llm_result:
                return llm_result

        # 降级到模板
        return self._generate_template_batch_summary(alerts)

    def generate_alert_with_narrative(
        self,
        alert: OverrunAlert,
        recommendations: List[Recommendation] = None
    ) -> Dict[str, Any]:
        """
        生成带叙述的单条预警报告

        Args:
            alert: 超转预警对象
            recommendations: 整改建议列表

        Returns:
            包含原始数据和分析叙述的字典
        """
        if recommendations is None:
            recommendations = self.rec_generator.generate_recommendations(alert)
            recommendations = self.rec_generator.rank_recommendations(recommendations)

        result = alert.to_dict()
        result['narrative'] = self.generate_alert_narrative(alert, recommendations)
        # 保持 recommendations 为字符串格式（与原有 to_dict 格式一致）
        result['recommendations'] = [r.text for r in recommendations]
        # 同时保留完整的 recommendation 对象（用于程序化调用）
        result['recommendations_detail'] = [r.to_dict() for r in recommendations]
        return result

    def generate_batch_with_narrative(
        self,
        alerts: List[OverrunAlert]
    ) -> Dict[str, Any]:
        """
        生成带叙述的批量预警报告

        Args:
            alerts: 预警列表

        Returns:
            包含原始数据和摘要叙述的字典
        """
        from src.alert_engine import generate_summary

        # 为每个预警生成建议
        for alert in alerts:
            recommendations = self.rec_generator.generate_recommendations(alert)
            ranked_recs = self.rec_generator.rank_recommendations(recommendations)
            alert.recommendations = [r.text for r in ranked_recs]

        summary = generate_summary(alerts)

        return {
            'alerts': [alert.to_dict() for alert in alerts],
            'summary': summary.to_dict(),
            'narrative': self.generate_batch_summary(alerts)
        }


# 导出主要类和函数
__all__ = ['ReportGenerator', 'ReportConfig']