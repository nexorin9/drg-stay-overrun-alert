"""整改建议生成器 - 根据超转事件类型生成针对性的整改建议清单"""

from dataclasses import dataclass
from enum import Enum
from typing import List, Dict, Tuple
import re

from src.alert_engine import OverrunAlert, EventWithDelay, DelayReason
from src.patient_event import EventType


class RecommendationUrgency(Enum):
    """建议紧急程度"""
    HIGH = "high"      # 高优先级，需立即处理
    MEDIUM = "medium"  # 中优先级，24小时内处理
    LOW = "low"        # 低优先级，可择期处理


@dataclass
class Recommendation:
    """整改建议对象"""
    text: str                              # 建议文本
    estimated_savings_days: float           # 预计节省天数
    action_required: str                    # 需要采取的行动
    urgency: RecommendationUrgency         # 紧急程度

    def to_dict(self) -> Dict:
        """转换为字典"""
        return {
            'text': self.text,
            'estimated_savings_days': round(self.estimated_savings_days, 1),
            'action_required': self.action_required,
            'urgency': self.urgency.value
        }


class RecommendationGenerator:
    """
    整改建议生成器

    根据超转预警事件类型和延迟原因，生成针对性的整改建议清单
    """

    # 事件类型 + 延迟原因 -> 建议模板
    RECOMMENDATION_TEMPLATES: Dict[Tuple[EventType, DelayReason], Dict] = {
        # 检查等待类
        (EventType.EXAM, DelayReason.EXAM_WAIT): {
            'text': "优化检查预约流程，协调检查科室优先安排",
            'action': "联系检查科室预约负责人，确认可提前的检查档期",
            'savings': 1.5,
            'urgency': RecommendationUrgency.HIGH
        },
        (EventType.EXAM, DelayReason.OTHER): {
            'text': "梳理检查流程，排查等待环节瓶颈",
            'action': "分析检查等待原因，确认阻塞环节",
            'savings': 1.0,
            'urgency': RecommendationUrgency.MEDIUM
        },

        # 手术排期类
        (EventType.SURGERY, DelayReason.SURGERY_SCHEDULE): {
            'text': "加快手术室排期，协调优先手术",
            'action': "联系手术室护士长或麻醉科，确认手术室可用时间",
            'savings': 2.0,
            'urgency': RecommendationUrgency.HIGH
        },
        (EventType.SURGERY, DelayReason.OTHER): {
            'text': "评估手术备血/术前准备情况，加快手术进程",
            'action': "确认术前准备是否完备，联系主刀医生评估",
            'savings': 1.5,
            'urgency': RecommendationUrgency.HIGH
        },

        # 药品缺货类
        (EventType.MEDICATION, DelayReason.MEDICATION_STOCKOUT): {
            'text': "协调药剂科紧急采购或调拨同类药品",
            'action': "联系药剂科，确认药品库存及替代方案",
            'savings': 1.0,
            'urgency': RecommendationUrgency.HIGH
        },
        (EventType.MEDICATION, DelayReason.OTHER): {
            'text': "审核用药方案，确认是否可调整用药计划",
            'action': "联系主诊医生，评估用药调整可行性",
            'savings': 0.5,
            'urgency': RecommendationUrgency.MEDIUM
        },

        # 转科延迟类
        (EventType.TRANSFER, DelayReason.TRANSFER_WAIT): {
            'text': "加快转科协调，确认转入科室床位",
            'action': "联系转入科室，确认接收床位及接收时间",
            'savings': 1.5,
            'urgency': RecommendationUrgency.HIGH
        },
        (EventType.TRANSFER, DelayReason.OTHER): {
            'text': "推进转科流程，跟进转科审批",
            'action': "联系医务科或转入科室，加速转科协调",
            'savings': 1.0,
            'urgency': RecommendationUrgency.MEDIUM
        },

        # 会诊延迟类
        (EventType.CONSULTATION, DelayReason.CONSULTATION_WAIT): {
            'text': "催促会诊进度，联系会诊科室优先处理",
            'action': "联系会诊医生或医务科，加急会诊流程",
            'savings': 0.5,
            'urgency': RecommendationUrgency.MEDIUM
        },
        (EventType.CONSULTATION, DelayReason.OTHER): {
            'text': "重新评估会诊必要性，或更换会诊专家",
            'action': "联系主诊医生，评估会诊是否可替代或更换",
            'savings': 0.5,
            'urgency': RecommendationUrgency.LOW
        },

        # 床位等待类
        (EventType.ADMISSION, DelayReason.BED_WAIT): {
            'text': "协调床位安排，加快患者流转",
            'action': "联系护士长或住院处，确认空床可用情况",
            'savings': 1.0,
            'urgency': RecommendationUrgency.MEDIUM
        },
        (EventType.TRANSFER, DelayReason.BED_WAIT): {
            'text': "协调目标科室床位，加快转入",
            'action': "联系目标科室护士长，确认床位可用时间",
            'savings': 1.0,
            'urgency': RecommendationUrgency.MEDIUM
        },

        # 医嘱类（通用）
        (EventType.ORDER, DelayReason.OTHER): {
            'text': "梳理待执行医嘱，加快执行进度",
            'action': "联系护士站，确认医嘱执行状态",
            'savings': 0.5,
            'urgency': RecommendationUrgency.LOW
        },

        # 出院类
        (EventType.DISCHARGE, DelayReason.OTHER): {
            'text': "评估是否可以提前办理出院手续",
            'action': "联系住院处，确认出院结算流程",
            'savings': 0.5,
            'urgency': RecommendationUrgency.LOW
        },
    }

    # 延迟原因 -> 通用建议
    DELAY_REASON_GENERAL_RECOMMENDATIONS: Dict[DelayReason, Dict] = {
        DelayReason.EXAM_WAIT: {
            'text': "检查预约等待时间过长，建议建立检查绿色通道",
            'action': "与检查科室建立沟通机制，优先安排本科室患者",
            'savings': 1.0,
            'urgency': RecommendationUrgency.MEDIUM
        },
        DelayReason.SURGERY_SCHEDULE: {
            'text': "手术排期效率有提升空间，建议优化手术室利用率",
            'action': "与手术室沟通，增加每日手术排台量",
            'savings': 1.5,
            'urgency': RecommendationUrgency.MEDIUM
        },
        DelayReason.MEDICATION_STOCKOUT: {
            'text': "药品库存管理待加强，建议建立短缺药品预警机制",
            'action': "联系药剂科，建立重点药品安全库存",
            'savings': 0.5,
            'urgency': RecommendationUrgency.LOW
        },
        DelayReason.TRANSFER_WAIT: {
            'text': "转科流程耗时较长，建议优化科间转科协调机制",
            'action': "建立转科微信群，加快信息传递",
            'savings': 1.0,
            'urgency': RecommendationUrgency.MEDIUM
        },
        DelayReason.CONSULTATION_WAIT: {
            'text': "会诊等待时间偏长，建议建立会诊时效考核",
            'action': "向医务科反馈，推动会诊时效改进",
            'savings': 0.5,
            'urgency': RecommendationUrgency.LOW
        },
        DelayReason.BED_WAIT: {
            'text': "床位周转效率有提升空间，建议加强出院管理",
            'action': "评估患者出院条件，加快符合出院条件患者的流转",
            'savings': 1.0,
            'urgency': RecommendationUrgency.MEDIUM
        },
        DelayReason.OTHER: {
            'text': "建议全面梳理住院流程，识别效率瓶颈",
            'action': "建立流程优化小组，分析住院各环节耗时",
            'savings': 0.5,
            'urgency': RecommendationUrgency.LOW
        }
    }

    # 超期风险等级 -> 额外建议
    RISK_LEVEL_RECOMMENDATIONS: Dict[str, Dict] = {
        'high': {
            'text': "【高危预警】该患者已超转或即将超转，需立即介入处理",
            'action': "上报科主任，必要时启动专项整改",
            'savings': 0.0,
            'urgency': RecommendationUrgency.HIGH
        },
        'medium': {
            'text': "【中危预警】该患者需密切关注，建议本周内处理",
            'action': "主治医生需每日跟踪整改进度",
            'savings': 0.0,
            'urgency': RecommendationUrgency.MEDIUM
        },
        'low': {
            'text': "【低危预警】该患者风险可控，建议持续关注",
            'action': "纳入常规巡房关注",
            'savings': 0.0,
            'urgency': RecommendationUrgency.LOW
        }
    }

    def _generate_by_event_type(self, event_type: EventType, delay_reason: DelayReason, event_desc: str = "") -> Recommendation:
        """
        根据事件类型和延迟原因生成建议

        Args:
            event_type: 事件类型
            delay_reason: 延迟原因
            event_desc: 事件描述（用于个性化建议）

        Returns:
            Recommendation 整改建议对象
        """
        # 查找精确匹配模板
        key = (event_type, delay_reason)
        if key in self.RECOMMENDATION_TEMPLATES:
            template = self.RECOMMENDATION_TEMPLATES[key]
            return Recommendation(
                text=template['text'],
                estimated_savings_days=template['savings'],
                action_required=template['action'],
                urgency=template['urgency']
            )

        # 查找事件类型+OTHER（泛匹配）
        generic_key = (event_type, DelayReason.OTHER)
        if generic_key in self.RECOMMENDATION_TEMPLATES:
            template = self.RECOMMENDATION_TEMPLATES[generic_key]
            return Recommendation(
                text=template['text'],
                estimated_savings_days=template['savings'],
                action_required=template['action'],
                urgency=template['urgency']
            )

        # 使用延迟原因的通用建议
        if delay_reason in self.DELAY_REASON_GENERAL_RECOMMENDATIONS:
            template = self.DELAY_REASON_GENERAL_RECOMMENDATIONS[delay_reason]
            return Recommendation(
                text=template['text'],
                estimated_savings_days=template['savings'],
                action_required=template['action'],
                urgency=template['urgency']
            )

        # 默认兜底建议
        return Recommendation(
            text=f"分析{event_type.value}环节，优化流程减少等待",
            estimated_savings_days=0.5,
            action_required=f"排查{event_type.value}环节具体阻塞原因",
            urgency=RecommendationUrgency.MEDIUM
        )

    def generate_recommendations(self, alert: OverrunAlert) -> List[Recommendation]:
        """
        生成多条整改建议

        Args:
            alert: 超转预警对象

        Returns:
            整改建议列表
        """
        recommendations: List[Recommendation] = []
        seen_texts = set()  # 用于去重

        # 1. 首先添加基于风险等级的总体建议
        risk_rec = self.RISK_LEVEL_RECOMMENDATIONS.get(alert.risk_level)
        if risk_rec:
            recommendations.append(Recommendation(
                text=risk_rec['text'],
                estimated_savings_days=risk_rec['savings'],
                action_required=risk_rec['action'],
                urgency=risk_rec['urgency']
            ))
            seen_texts.add(risk_rec['text'])

        # 2. 根据推动事件生成具体建议
        for driver_event in alert.driver_events:
            rec = self._generate_by_event_type(
                event_type=driver_event.event.event_type,
                delay_reason=driver_event.delay_reason,
                event_desc=driver_event.event.description
            )
            # 去重
            if rec.text not in seen_texts:
                recommendations.append(rec)
                seen_texts.add(rec.text)

        # 3. 如果没有推动事件但已超期，给出通用建议
        if not alert.driver_events and alert.overrun_days > 0:
            rec = Recommendation(
                text="该患者已超转但无明显延迟事件，建议复核病历及诊疗计划",
                estimated_savings_days=0.5,
                action_required="主治医生复核患者诊疗计划，确认是否可以加快出院",
                urgency=RecommendationUrgency.HIGH
            )
            if rec.text not in seen_texts:
                recommendations.append(rec)

        # 4. 添加基于超期天数的紧急建议
        if alert.overrun_days > 3:
            rec = Recommendation(
                text=f"超期已达{alert.overrun_days}天，建议评估是否启动DRG超期专项审核",
                estimated_savings_days=0.0,
                action_required="联系医务科/医保办，了解超期费用处理流程",
                urgency=RecommendationUrgency.HIGH
            )
            if rec.text not in seen_texts:
                recommendations.append(rec)

        return recommendations

    def _estimate_savings_days(self, recommendation: Recommendation) -> float:
        """
        估算该建议能节省的天数

        Args:
            recommendation: 整改建议

        Returns:
            预计节省天数
        """
        return recommendation.estimated_savings_days

    def rank_recommendations(self, recommendations: List[Recommendation]) -> List[Recommendation]:
        """
        按节省天数降序排列建议

        Args:
            recommendations: 整改建议列表

        Returns:
            排序后的建议列表（按节省天数降序）
        """
        # 按节省天数降序，相同则按紧急程度排序
        urgency_order = {
            RecommendationUrgency.HIGH: 0,
            RecommendationUrgency.MEDIUM: 1,
            RecommendationUrgency.LOW: 2
        }

        return sorted(
            recommendations,
            key=lambda r: (-r.estimated_savings_days, urgency_order.get(r.urgency, 2))
        )

    def generate_text_report(self, recommendations: List[Recommendation]) -> str:
        """
        生成文本格式的建议报告

        Args:
            recommendations: 整改建议列表

        Returns:
            格式化的建议文本
        """
        if not recommendations:
            return "暂无整改建议"

        lines = []
        for i, rec in enumerate(recommendations, 1):
            urgency_tag = {
                RecommendationUrgency.HIGH: "[高危]",
                RecommendationUrgency.MEDIUM: "[中危]",
                RecommendationUrgency.LOW: "[低危]"
            }.get(rec.urgency, "")

            lines.append(f"{i}. {urgency_tag} {rec.text}")
            lines.append(f"   预计节省: {rec.estimated_savings_days} 天")
            lines.append(f"   行动: {rec.action_required}")
            lines.append("")

        return "\n".join(lines)


# 导出主要类和函数
__all__ = ['RecommendationGenerator', 'Recommendation', 'RecommendationUrgency']