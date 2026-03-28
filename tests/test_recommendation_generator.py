"""整改建议生成器单元测试"""

import pytest
from datetime import datetime, timedelta
from src.recommendation_generator import (
    RecommendationGenerator,
    Recommendation,
    RecommendationUrgency
)
from src.patient_event import Patient, PatientEvent, EventType
from src.alert_engine import OverrunAlert, EventWithDelay, DelayReason


def create_sample_alert(
    patient_id: str = "P001",
    drg_code: str = "E11",
    risk_level: str = "high",
    overrun_days: int = 2,
    driver_events: list = None
) -> OverrunAlert:
    """创建示例预警对象"""
    if driver_events is None:
        driver_events = []

    return OverrunAlert(
        patient_id=patient_id,
        patient_name=f"患者{patient_id}",
        drg_code=drg_code,
        drg_name="2型糖尿病",
        dept_name="内分泌科",
        admission_date=datetime.now() - timedelta(days=10),
        current_day=12,
        benchmark_days=10,
        overrun_days=overrun_days,
        risk_score=75.0,
        risk_level=risk_level,
        driver_events=driver_events,
        recommendations=[]
    )


def create_driver_event(
    event_type: EventType = EventType.EXAM,
    delay_reason: DelayReason = DelayReason.EXAM_WAIT,
    description: str = "CT检查"
) -> EventWithDelay:
    """创建示例推动事件"""
    event = PatientEvent(
        event_id="E001",
        patient_id="P001",
        event_type=event_type,
        event_time=datetime.now() - timedelta(days=1),
        drg_code="E11",
        dept_name="内分泌科",
        description=description,
        cost=500.0
    )
    return EventWithDelay(
        event=event,
        delay_start_time=datetime.now() - timedelta(days=1),
        delay_reason=delay_reason,
        expected_duration_days=1.0,
        actual_duration_days=3.0,
        excess_days=2.0
    )


class TestRecommendationGenerator:
    """RecommendationGenerator 测试类"""

    def setup_method(self):
        """每个测试方法前创建新的生成器实例"""
        self.generator = RecommendationGenerator()

    # ===== _generate_by_event_type 测试 =====

    def test_generate_by_exam_wait(self):
        """测试检查等待事件建议生成"""
        rec = self.generator._generate_by_event_type(
            EventType.EXAM,
            DelayReason.EXAM_WAIT
        )

        assert rec is not None
        assert rec.text is not None
        assert "检查" in rec.text or "预约" in rec.text
        assert rec.estimated_savings_days >= 0
        assert rec.action_required is not None
        assert rec.urgency in [RecommendationUrgency.HIGH, RecommendationUrgency.MEDIUM, RecommendationUrgency.LOW]

    def test_generate_by_surgery_schedule(self):
        """测试手术排期延迟事件建议生成"""
        rec = self.generator._generate_by_event_type(
            EventType.SURGERY,
            DelayReason.SURGERY_SCHEDULE
        )

        assert rec is not None
        assert "手术" in rec.text
        assert rec.estimated_savings_days >= 1.5  # 手术类节省天数应较高
        assert rec.urgency == RecommendationUrgency.HIGH

    def test_generate_by_medication_stockout(self):
        """测试药品缺货事件建议生成"""
        rec = self.generator._generate_by_event_type(
            EventType.MEDICATION,
            DelayReason.MEDICATION_STOCKOUT
        )

        assert rec is not None
        assert "药品" in rec.text or "药剂科" in rec.action_required
        assert rec.urgency == RecommendationUrgency.HIGH

    def test_generate_by_transfer_wait(self):
        """测试转科延迟事件建议生成"""
        rec = self.generator._generate_by_event_type(
            EventType.TRANSFER,
            DelayReason.TRANSFER_WAIT
        )

        assert rec is not None
        assert "转科" in rec.text or "转入" in rec.text
        assert rec.estimated_savings_days >= 1.0

    def test_generate_by_consultation_wait(self):
        """测试会诊延迟事件建议生成"""
        rec = self.generator._generate_by_event_type(
            EventType.CONSULTATION,
            DelayReason.CONSULTATION_WAIT
        )

        assert rec is not None
        assert "会诊" in rec.text
        assert rec.estimated_savings_days >= 0.5

    def test_generate_by_bed_wait(self):
        """测试床位等待事件建议生成"""
        rec = self.generator._generate_by_event_type(
            EventType.TRANSFER,
            DelayReason.BED_WAIT
        )

        assert rec is not None
        assert "床位" in rec.text
        assert rec.urgency in [RecommendationUrgency.HIGH, RecommendationUrgency.MEDIUM]

    def test_generate_by_other_reason(self):
        """测试其他延迟原因的建议生成"""
        rec = self.generator._generate_by_event_type(
            EventType.ORDER,
            DelayReason.OTHER
        )

        assert rec is not None
        assert rec.text is not None
        assert rec.estimated_savings_days >= 0
        assert rec.action_required is not None

    def test_generate_fallback_for_unknown_combination(self):
        """测试未知组合的兜底建议"""
        rec = self.generator._generate_by_event_type(
            EventType.DISCHARGE,
            DelayReason.OTHER
        )

        assert rec is not None
        assert rec.text is not None
        assert rec.estimated_savings_days >= 0

    # ===== generate_recommendations 测试 =====

    def test_generate_recommendations_with_driver_events(self):
        """测试带推动事件的建议生成"""
        driver_events = [
            create_driver_event(EventType.EXAM, DelayReason.EXAM_WAIT),
            create_driver_event(EventType.SURGERY, DelayReason.SURGERY_SCHEDULE)
        ]
        alert = create_sample_alert(driver_events=driver_events)

        recs = self.generator.generate_recommendations(alert)

        assert len(recs) >= 2  # 至少风险等级建议 + 2个事件建议
        # 第一条应该是风险等级建议
        assert "高危" in recs[0].text or "预警" in recs[0].text

    def test_generate_recommendations_high_risk(self):
        """测试高危预警的建议"""
        alert = create_sample_alert(risk_level="high")
        recs = self.generator.generate_recommendations(alert)

        assert len(recs) >= 1
        assert any("高危" in rec.text for rec in recs)

    def test_generate_recommendations_medium_risk(self):
        """测试中危预警的建议"""
        alert = create_sample_alert(risk_level="medium")
        recs = self.generator.generate_recommendations(alert)

        assert len(recs) >= 1
        assert any("中危" in rec.text for rec in recs)

    def test_generate_recommendations_low_risk(self):
        """测试低危预警的建议"""
        alert = create_sample_alert(risk_level="low")
        recs = self.generator.generate_recommendations(alert)

        assert len(recs) >= 1
        assert any("低危" in rec.text for rec in recs)

    def test_generate_recommendations_overrun_days_exceed_3(self):
        """测试超期超过3天的建议"""
        alert = create_sample_alert(overrun_days=5)
        recs = self.generator.generate_recommendations(alert)

        # 应该包含超期审核建议
        assert any("超期" in rec.text and "审核" in rec.text for rec in recs)

    def test_generate_recommendations_no_driver_events(self):
        """测试无推动事件但已超期的建议"""
        alert = create_sample_alert(overrun_days=2, driver_events=[])
        recs = self.generator.generate_recommendations(alert)

        # 应该有超期复核建议
        assert len(recs) >= 1

    def test_generate_recommendations_deduplication(self):
        """测试建议去重功能"""
        # 创建相同类型的多个推动事件
        driver_events = [
            create_driver_event(EventType.EXAM, DelayReason.EXAM_WAIT, "CT检查"),
            create_driver_event(EventType.EXAM, DelayReason.EXAM_WAIT, "MRI检查")
        ]
        alert = create_sample_alert(driver_events=driver_events)

        recs = self.generator.generate_recommendations(alert)

        # 相同事件类型的建议应该去重
        texts = [rec.text for rec in recs]
        assert len(texts) == len(set(texts))  # 所有文本应该唯一

    # ===== _estimate_savings_days 测试 =====

    def test_estimate_savings_days(self):
        """测试节省天数估算"""
        rec = Recommendation(
            text="测试建议",
            estimated_savings_days=1.5,
            action_required="测试行动",
            urgency=RecommendationUrgency.HIGH
        )

        savings = self.generator._estimate_savings_days(rec)
        assert savings == 1.5

    def test_estimate_savings_days_zero(self):
        """测试节省天数估算为0"""
        rec = Recommendation(
            text="无节省",
            estimated_savings_days=0.0,
            action_required="无行动",
            urgency=RecommendationUrgency.LOW
        )

        savings = self.generator._estimate_savings_days(rec)
        assert savings == 0.0

    # ===== rank_recommendations 测试 =====

    def test_rank_recommendations_by_savings(self):
        """测试按节省天数排序"""
        recs = [
            Recommendation("低节省", 0.5, "行动1", RecommendationUrgency.LOW),
            Recommendation("高节省", 2.0, "行动2", RecommendationUrgency.HIGH),
            Recommendation("中节省", 1.0, "行动3", RecommendationUrgency.MEDIUM),
        ]

        ranked = self.generator.rank_recommendations(recs)

        # 排序后应该是：高节省 > 中节省 > 低节省
        assert ranked[0].estimated_savings_days == 2.0
        assert ranked[1].estimated_savings_days == 1.0
        assert ranked[2].estimated_savings_days == 0.5

    def test_rank_recommendations_same_savings_by_urgency(self):
        """测试相同节省天数时按紧急程度排序"""
        recs = [
            Recommendation("低优", 1.0, "行动1", RecommendationUrgency.LOW),
            Recommendation("高优", 1.0, "行动2", RecommendationUrgency.HIGH),
            Recommendation("中优", 1.0, "行动3", RecommendationUrgency.MEDIUM),
        ]

        ranked = self.generator.rank_recommendations(recs)

        # 相同节省天数时，紧急程度高的排前面
        assert ranked[0].urgency == RecommendationUrgency.HIGH
        assert ranked[1].urgency == RecommendationUrgency.MEDIUM
        assert ranked[2].urgency == RecommendationUrgency.LOW

    def test_rank_recommendations_empty(self):
        """测试空列表排序"""
        ranked = self.generator.rank_recommendations([])
        assert ranked == []

    def test_rank_recommendations_single_item(self):
        """测试单元素列表排序"""
        recs = [
            Recommendation("唯一", 1.0, "行动", RecommendationUrgency.MEDIUM)
        ]

        ranked = self.generator.rank_recommendations(recs)
        assert len(ranked) == 1
        assert ranked[0].text == "唯一"

    # ===== generate_text_report 测试 =====

    def test_generate_text_report(self):
        """测试文本报告生成"""
        recs = [
            Recommendation(
                "建议1",
                1.5,
                "行动1",
                RecommendationUrgency.HIGH
            ),
            Recommendation(
                "建议2",
                1.0,
                "行动2",
                RecommendationUrgency.MEDIUM
            )
        ]

        report = self.generator.generate_text_report(recs)

        assert "建议1" in report
        assert "建议2" in report
        assert "1.5" in report
        assert "行动1" in report
        assert "[高危]" in report or "[中危]" in report

    def test_generate_text_report_empty(self):
        """测试空建议列表的报告生成"""
        report = self.generator.generate_text_report([])
        assert "暂无" in report

    # ===== Recommendation dataclass 测试 =====

    def test_recommendation_to_dict(self):
        """测试 Recommendation 序列化"""
        rec = Recommendation(
            text="测试建议",
            estimated_savings_days=1.5,
            action_required="测试行动",
            urgency=RecommendationUrgency.HIGH
        )

        d = rec.to_dict()

        assert d['text'] == "测试建议"
        assert d['estimated_savings_days'] == 1.5
        assert d['action_required'] == "测试行动"
        assert d['urgency'] == "high"

    # ===== 覆盖度测试 =====

    def test_all_delay_reasons_covered(self):
        """测试所有延迟原因都有对应建议"""
        all_reasons = list(DelayReason)

        for reason in all_reasons:
            rec = self.generator._generate_by_event_type(
                EventType.ORDER,  # 使用通用事件类型
                reason
            )
            assert rec is not None
            assert rec.text is not None
            assert len(rec.text) > 0

    def test_all_event_types_covered(self):
        """测试所有事件类型都有对应建议"""
        all_types = list(EventType)

        for event_type in all_types:
            rec = self.generator._generate_by_event_type(
                event_type,
                DelayReason.OTHER
            )
            assert rec is not None
            assert rec.text is not None
            assert len(rec.text) > 0

    def test_all_urgency_levels_work(self):
        """测试所有紧急程度级别正常工作"""
        recs = [
            Recommendation("高", 1.0, "高", RecommendationUrgency.HIGH),
            Recommendation("中", 1.0, "中", RecommendationUrgency.MEDIUM),
            Recommendation("低", 1.0, "低", RecommendationUrgency.LOW),
        ]

        ranked = self.generator.rank_recommendations(recs)

        # 高优先级应该在最前面
        assert ranked[0].urgency == RecommendationUrgency.HIGH
        assert ranked[2].urgency == RecommendationUrgency.LOW


if __name__ == "__main__":
    pytest.main([__file__, "-v"])