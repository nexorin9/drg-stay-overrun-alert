"""LLM 报告生成器单元测试"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import patch, MagicMock

from src.report_generator import ReportGenerator, ReportConfig
from src.patient_event import Patient, PatientEvent, EventType
from src.alert_engine import OverrunAlert, EventWithDelay, DelayReason
from src.recommendation_generator import Recommendation, RecommendationUrgency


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
        event_time=datetime.now() - timedelta(days=2),
        drg_code="E11",
        dept_name="内分泌科",
        description=description,
        cost=500.0,
        is_milestone=False
    )
    next_event_time = event.event_time + timedelta(days=2)
    return EventWithDelay(
        event=event,
        delay_start_time=event.event_time,
        delay_reason=delay_reason,
        expected_duration_days=1.0,
        actual_duration_days=2.0,
        excess_days=1.0
    )


def create_sample_recommendation(
    text: str = "优化检查预约流程",
    savings_days: float = 1.5,
    urgency: RecommendationUrgency = RecommendationUrgency.HIGH
) -> Recommendation:
    """创建示例建议"""
    return Recommendation(
        text=text,
        estimated_savings_days=savings_days,
        action_required="联系检查科室",
        urgency=urgency
    )


class TestReportGeneratorConfig:
    """测试 ReportConfig 配置"""

    def test_default_config(self):
        """测试默认配置"""
        config = ReportConfig()
        assert config.use_llm is True
        assert config.model == "gpt-3.5-turbo"
        assert config.temperature == 0.7
        assert config.max_tokens == 1000

    def test_custom_config(self):
        """测试自定义配置"""
        config = ReportConfig(
            use_llm=False,
            model="gpt-4",
            temperature=0.5,
            max_tokens=500
        )
        assert config.use_llm is False
        assert config.model == "gpt-4"
        assert config.temperature == 0.5
        assert config.max_tokens == 500


class TestReportGeneratorInit:
    """测试 ReportGenerator 初始化"""

    def test_init_default(self):
        """测试默认初始化"""
        generator = ReportGenerator()
        assert generator.config.use_llm is True
        assert generator.rec_generator is not None

    def test_init_with_config(self):
        """测试使用自定义配置初始化"""
        config = ReportConfig(use_llm=False)
        generator = ReportGenerator(config)
        assert generator.config.use_llm is False


class TestGenerateAlertNarrative:
    """测试 generate_alert_narrative 方法"""

    def test_template_narrative_high_risk(self):
        """测试高危预警的模板叙述生成"""
        generator = ReportGenerator(ReportConfig(use_llm=False))

        event1 = create_driver_event(EventType.EXAM, DelayReason.EXAM_WAIT, "CT检查")
        event2 = create_driver_event(EventType.SURGERY, DelayReason.SURGERY_SCHEDULE, "手术")

        alert = create_sample_alert(
            patient_id="P001",
            risk_level="high",
            overrun_days=2,
            driver_events=[event1, event2]
        )

        recommendations = [
            create_sample_recommendation("优化检查预约", 1.5, RecommendationUrgency.HIGH),
            create_sample_recommendation("加快手术排期", 2.0, RecommendationUrgency.HIGH)
        ]

        narrative = generator.generate_alert_narrative(alert, recommendations)

        assert "P001" in narrative
        assert "高危" in narrative
        assert "内分泌科" in narrative
        assert "超期" in narrative
        assert "推动" in narrative or "事件" in narrative

    def test_template_narrative_no_driver_events(self):
        """测试无推动事件的叙述生成"""
        generator = ReportGenerator(ReportConfig(use_llm=False))
        alert = create_sample_alert(driver_events=[])
        recommendations = [create_sample_recommendation()]

        narrative = generator.generate_alert_narrative(alert, recommendations)

        assert "P001" in narrative
        assert "高危" in narrative

    def test_template_narrative_medium_risk(self):
        """测试中危预警的叙述生成"""
        generator = ReportGenerator(ReportConfig(use_llm=False))

        event = create_driver_event(EventType.CONSULTATION, DelayReason.CONSULTATION_WAIT, "会诊")

        alert = create_sample_alert(
            patient_id="P002",
            risk_level="medium",
            overrun_days=-2,
            driver_events=[event]
        )

        recommendations = [create_sample_recommendation("催促会诊", 0.5, RecommendationUrgency.MEDIUM)]

        narrative = generator.generate_alert_narrative(alert, recommendations)

        assert "P002" in narrative
        assert "中危" in narrative

    def test_narrative_with_llm_fallback(self):
        """测试 LLM 调用失败时降级到模板"""
        generator = ReportGenerator(ReportConfig(use_llm=True))

        # 模拟 LLM 调用失败
        with patch.object(generator, '_call_llm', return_value=None):
            alert = create_sample_alert()
            recommendations = [create_sample_recommendation()]
            narrative = generator.generate_alert_narrative(alert, recommendations)

            # 应该返回模板生成的叙述
            assert "P001" in narrative
            assert "预警" in narrative

    def test_narrative_with_llm_success(self):
        """测试 LLM 调用成功时返回 LLM 结果"""
        # Patch OPENAI_API_KEY in the report_generator module
        import src.report_generator as rg_module
        with patch.object(rg_module, 'OPENAI_API_KEY', 'test-key'):
            generator = ReportGenerator(ReportConfig(use_llm=True))

            mock_llm_response = "这是一个由LLM生成的详细分析报告..."
            with patch.object(generator, '_call_llm', return_value=mock_llm_response):
                alert = create_sample_alert()
                recommendations = [create_sample_recommendation()]
                narrative = generator.generate_alert_narrative(alert, recommendations)

                assert narrative == mock_llm_response


class TestGenerateBatchSummary:
    """测试 generate_batch_summary 方法"""

    def test_batch_summary_empty(self):
        """测试空列表"""
        generator = ReportGenerator(ReportConfig(use_llm=False))
        summary = generator.generate_batch_summary([])
        assert summary == "暂无预警数据。"

    def test_batch_summary_single_alert(self):
        """测试单个预警的批量摘要"""
        generator = ReportGenerator(ReportConfig(use_llm=False))

        alert = create_sample_alert(
            patient_id="P001",
            risk_level="high",
            overrun_days=2
        )

        summary = generator.generate_batch_summary([alert])

        assert "P001" in summary
        assert "1" in summary
        assert "高危" in summary

    def test_batch_summary_multiple_alerts(self):
        """测试多个预警的批量摘要"""
        generator = ReportGenerator(ReportConfig(use_llm=False))

        alerts = [
            create_sample_alert("P001", risk_level="high", overrun_days=2),
            create_sample_alert("P002", risk_level="medium", overrun_days=-1),
            create_sample_alert("P003", risk_level="low", overrun_days=-5),
        ]

        summary = generator.generate_batch_summary(alerts)

        assert "3" in summary
        assert "高危" in summary
        assert "中危" in summary
        assert "内分泌科" in summary

    def test_batch_summary_with_dept_distribution(self):
        """测试科室分布统计"""
        generator = ReportGenerator(ReportConfig(use_llm=False))

        alert1 = create_sample_alert("P001", "E11", "high")
        alert1.dept_name = "内分泌科"
        alert2 = create_sample_alert("P002", "E11", "medium")
        alert2.dept_name = "内分泌科"
        alert3 = create_sample_alert("P003", "G45", "high")
        alert3.dept_name = "心内科"

        alerts = [alert1, alert2, alert3]

        summary = generator.generate_batch_summary(alerts)

        assert "内分泌科" in summary
        assert "心内科" in summary


class TestGenerateAlertWithNarrative:
    """测试 generate_alert_with_narrative 方法"""

    def test_alert_with_narrative_structure(self):
        """测试返回结构"""
        generator = ReportGenerator(ReportConfig(use_llm=False))

        alert = create_sample_alert()
        result = generator.generate_alert_with_narrative(alert)

        assert "patient_id" in result
        assert "narrative" in result
        assert "recommendations" in result
        assert result["patient_id"] == "P001"

    def test_alert_with_narrative_auto_generate_recs(self):
        """测试自动生成建议"""
        generator = ReportGenerator(ReportConfig(use_llm=False))

        event = create_driver_event()
        alert = create_sample_alert(driver_events=[event])

        result = generator.generate_alert_with_narrative(alert)

        assert "recommendations" in result
        assert len(result["recommendations"]) > 0


class TestGenerateBatchWithNarrative:
    """测试 generate_batch_with_narrative 方法"""

    def test_batch_with_narrative_structure(self):
        """测试返回结构"""
        generator = ReportGenerator(ReportConfig(use_llm=False))

        alerts = [
            create_sample_alert("P001"),
            create_sample_alert("P002"),
        ]

        result = generator.generate_batch_with_narrative(alerts)

        assert "alerts" in result
        assert "summary" in result
        assert "narrative" in result
        assert len(result["alerts"]) == 2

    def test_batch_with_narrative_summary_stats(self):
        """测试摘要统计"""
        generator = ReportGenerator(ReportConfig(use_llm=False))

        alerts = [
            create_sample_alert("P001", risk_level="high"),
            create_sample_alert("P002", risk_level="medium"),
        ]

        result = generator.generate_batch_with_narrative(alerts)

        assert result["summary"]["total_alerts"] == 2
        assert result["summary"]["high_risk_count"] == 1
        assert result["summary"]["medium_risk_count"] == 1


class TestPromptBuilding:
    """测试 prompt 构建"""

    def test_build_alert_prompt(self):
        """测试预警 prompt 构建"""
        generator = ReportGenerator()

        event = create_driver_event()
        alert = create_sample_alert(driver_events=[event])
        recommendations = [create_sample_recommendation()]

        prompt = generator._build_alert_prompt(alert, recommendations)

        assert "P001" in prompt
        assert "内分泌科" in prompt
        assert "2型糖尿病" in prompt
        assert "12" in prompt  # 当前天数
        assert "10" in prompt  # 标杆天数

    def test_build_batch_prompt(self):
        """测试批量预警 prompt 构建"""
        generator = ReportGenerator()

        alerts = [
            create_sample_alert("P001", risk_level="high"),
            create_sample_alert("P002", risk_level="medium"),
        ]

        prompt = generator._build_batch_prompt(alerts)

        assert "2" in prompt
        assert "高危" in prompt
        assert "内分泌科" in prompt


if __name__ == '__main__':
    pytest.main([__file__, '-v'])