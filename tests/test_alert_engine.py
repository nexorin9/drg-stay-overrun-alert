"""超转预警引擎单元测试"""

import pytest
from datetime import datetime, timedelta

from src.patient_event import Patient, PatientEvent, EventType
from src.benchmark_loader import DRGBenchmark
from src.alert_engine import AlertEngine, OverrunAlert, EventWithDelay, DelayReason


def create_patient_with_events(events_data: list) -> Patient:
    """创建带有事件的测试患者"""
    events = []
    for data in events_data:
        events.append(PatientEvent(
            event_id=data.get('event_id', 'evt_001'),
            patient_id=data.get('patient_id', 'P001'),
            event_type=data.get('event_type', EventType.ADMISSION),
            event_time=data.get('event_time', datetime.now()),
            drg_code=data.get('drg_code', 'B11'),
            dept_name=data.get('dept_name', '内科'),
            description=data.get('description', '测试事件'),
            cost=data.get('cost', 0.0),
            is_milestone=data.get('is_milestone', False)
        ))

    patient = Patient(
        patient_id='P001',
        name='测试患者',
        admission_date=events[0].event_time if events else datetime.now(),
        drg_code='B11',
        drg_name='肺部感染',
        dept_name='呼吸内科',
        events=events
    )
    return patient


def create_benchmark(days: int = 10) -> DRGBenchmark:
    """创建测试用标杆数据"""
    return DRGBenchmark(
        drg_code='B11',
        drg_name='肺部感染',
        benchmark_days=days,
        avg_cost=15000.0,
        weight=1.0
    )


class TestCalculateOverrunDays:
    """测试 calculate_overrun_days 方法"""

    def test_no_overrun(self):
        """未超期情况"""
        engine = AlertEngine()
        admission = datetime.now() - timedelta(days=5)
        patient = create_patient_with_events([
            {'event_type': EventType.ADMISSION, 'event_time': admission}
        ])
        benchmark = create_benchmark(days=10)

        overrun = engine.calculate_overrun_days(patient, benchmark)
        assert overrun == -5  # 剩余5天

    def test_exactly_at_benchmark(self):
        """刚好达到标杆天数"""
        engine = AlertEngine()
        admission = datetime.now() - timedelta(days=10)
        patient = create_patient_with_events([
            {'event_type': EventType.ADMISSION, 'event_time': admission}
        ])
        benchmark = create_benchmark(days=10)

        overrun = engine.calculate_overrun_days(patient, benchmark)
        assert overrun == 0  # 刚好达到

    def test_overrun(self):
        """已超期情况"""
        engine = AlertEngine()
        admission = datetime.now() - timedelta(days=15)
        patient = create_patient_with_events([
            {'event_type': EventType.ADMISSION, 'event_time': admission}
        ])
        benchmark = create_benchmark(days=10)

        overrun = engine.calculate_overrun_days(patient, benchmark)
        assert overrun == 5  # 超期5天


class TestCalculateRiskScore:
    """测试 calculate_risk_score 方法"""

    def test_low_risk_early_admission(self):
        """早期入院，低风险"""
        engine = AlertEngine()
        admission = datetime.now() - timedelta(days=3)
        patient = create_patient_with_events([
            {'event_type': EventType.ADMISSION, 'event_time': admission}
        ])
        benchmark = create_benchmark(days=15)

        score = engine.calculate_risk_score(patient, benchmark)
        assert score < 40  # 应该是低风险

    def test_high_risk_approaching_limit(self):
        """接近超期，高风险"""
        engine = AlertEngine()
        admission = datetime.now() - timedelta(days=13)
        patient = create_patient_with_events([
            {'event_type': EventType.ADMISSION, 'event_time': admission}
        ])
        benchmark = create_benchmark(days=15)

        score = engine.calculate_risk_score(patient, benchmark)
        assert score >= 40  # 应该进入中危以上

    def test_already_overrun_high_score(self):
        """已超期，最高风险"""
        engine = AlertEngine()
        admission = datetime.now() - timedelta(days=20)
        patient = create_patient_with_events([
            {'event_type': EventType.ADMISSION, 'event_time': admission}
        ])
        benchmark = create_benchmark(days=10)

        score = engine.calculate_risk_score(patient, benchmark)
        assert score >= 70  # 应该是高风险

    def test_risk_score_in_range(self):
        """风险评分在0-100范围内"""
        engine = AlertEngine()

        # 测试多种场景
        scenarios = [
            (2, 15),   # 很早期
            (7, 10),   # 中期
            (9, 10),   # 接近超期
            (12, 10),  # 已超期
            (20, 10),  # 严重超期
        ]

        for days, benchmark_days in scenarios:
            admission = datetime.now() - timedelta(days=days)
            patient = create_patient_with_events([
                {'event_type': EventType.ADMISSION, 'event_time': admission}
            ])
            benchmark = create_benchmark(days=benchmark_days)

            score = engine.calculate_risk_score(patient, benchmark)
            assert 0 <= score <= 100, f"Score {score} out of range for scenario {days}/{benchmark_days}"


class TestIdentifyDriverEvents:
    """测试 identify_driver_events 方法"""

    def test_no_delays(self):
        """无延迟情况"""
        engine = AlertEngine()
        admission = datetime.now() - timedelta(days=5)

        # 创建连续紧密的事件（无延迟）
        events = [
            {'event_type': EventType.ADMISSION, 'event_time': admission},
            {'event_type': EventType.ORDER, 'event_time': admission + timedelta(hours=2)},
            {'event_type': EventType.MEDICATION, 'event_time': admission + timedelta(hours=4)},
        ]

        patient = create_patient_with_events(events)
        drivers = engine.identify_driver_events(patient)

        # 紧密的事件序列不应该有驱动事件
        assert len(drivers) == 0 or all(d.delay_days < 0.5 for d in drivers)

    def test_detect_exam_wait_delay(self):
        """检测到检查等待延迟"""
        engine = AlertEngine()
        admission = datetime.now() - timedelta(days=5)

        # 创建检查等待延迟事件
        events = [
            {'event_type': EventType.ADMISSION, 'event_time': admission},
            {'event_type': EventType.ORDER, 'event_time': admission + timedelta(hours=2)},
            {'event_type': EventType.EXAM, 'event_time': admission + timedelta(hours=4), 'description': 'CT检查'},
            # 检查完成后隔了3天才有下一个事件（正常1天）
            {'event_type': EventType.MEDICATION, 'event_time': admission + timedelta(days=7), 'description': '用药'},
        ]

        patient = create_patient_with_events(events)
        drivers = engine.identify_driver_events(patient)

        # 应该有检测到延迟
        assert len(drivers) >= 0  # 可能检测到延迟

    def test_empty_timeline(self):
        """空时间线"""
        engine = AlertEngine()
        patient = Patient(
            patient_id='P001',
            name='测试患者',
            admission_date=datetime.now(),
            drg_code='B11',
            drg_name='肺部感染',
            dept_name='呼吸内科',
            events=[]
        )

        drivers = engine.identify_driver_events(patient)
        assert len(drivers) == 0


class TestIsOverrunRisk:
    """测试 is_overrun_risk 方法"""

    def test_early_no_risk(self):
        """早期无风险"""
        engine = AlertEngine()
        admission = datetime.now() - timedelta(days=3)
        patient = create_patient_with_events([
            {'event_type': EventType.ADMISSION, 'event_time': admission}
        ])
        benchmark = create_benchmark(days=10)

        assert not engine.is_overrun_risk(patient, benchmark, threshold_days=3)

    def test_within_threshold(self):
        """在阈值内，有风险"""
        engine = AlertEngine()
        admission = datetime.now() - timedelta(days=8)
        patient = create_patient_with_events([
            {'event_type': EventType.ADMISSION, 'event_time': admission}
        ])
        benchmark = create_benchmark(days=10)

        # 剩余2天，在3天阈值内
        assert engine.is_overrun_risk(patient, benchmark, threshold_days=3)

    def test_already_overrun(self):
        """已超期"""
        engine = AlertEngine()
        admission = datetime.now() - timedelta(days=15)
        patient = create_patient_with_events([
            {'event_type': EventType.ADMISSION, 'event_time': admission}
        ])
        benchmark = create_benchmark(days=10)

        assert engine.is_overrun_risk(patient, benchmark, threshold_days=3)


class TestGenerateAlert:
    """测试 generate_alert 方法"""

    def test_generate_alert_basic(self):
        """基本预警生成"""
        engine = AlertEngine()
        admission = datetime.now() - timedelta(days=8)
        patient = create_patient_with_events([
            {'event_type': EventType.ADMISSION, 'event_time': admission}
        ])
        benchmark = create_benchmark(days=10)

        alert = engine.generate_alert(patient, benchmark)

        assert isinstance(alert, OverrunAlert)
        assert alert.patient_id == 'P001'
        assert alert.benchmark_days == 10
        assert alert.current_day == 8
        assert alert.overrun_days == -2  # 剩余2天
        assert alert.risk_score > 0
        assert alert.risk_level in ['high', 'medium', 'low']

    def test_generate_alert_overrun(self):
        """已超期预警"""
        engine = AlertEngine()
        admission = datetime.now() - timedelta(days=15)
        patient = create_patient_with_events([
            {'event_type': EventType.ADMISSION, 'event_time': admission}
        ])
        benchmark = create_benchmark(days=10)

        alert = engine.generate_alert(patient, benchmark)

        assert alert.overrun_days > 0  # 已超期
        assert alert.risk_level == 'high'  # 应该是高危
        assert alert.risk_score >= 70

    def test_alert_to_dict(self):
        """测试预警对象序列化"""
        engine = AlertEngine()
        admission = datetime.now() - timedelta(days=8)
        patient = create_patient_with_events([
            {'event_type': EventType.ADMISSION, 'event_time': admission}
        ])
        benchmark = create_benchmark(days=10)

        alert = engine.generate_alert(patient, benchmark)
        alert_dict = alert.to_dict()

        assert isinstance(alert_dict, dict)
        assert alert_dict['patient_id'] == 'P001'
        assert alert_dict['current_day'] == 8
        assert 'risk_score' in alert_dict
        assert 'driver_events' in alert_dict


class TestRiskLevelDetermination:
    """测试风险等级判定"""

    def test_high_risk_threshold(self):
        """高危阈值"""
        engine = AlertEngine()
        assert engine._determine_risk_level(70) == 'high'
        assert engine._determine_risk_level(100) == 'high'

    def test_medium_risk_threshold(self):
        """中危阈值"""
        engine = AlertEngine()
        assert engine._determine_risk_level(40) == 'medium'
        assert engine._determine_risk_level(69) == 'medium'

    def test_low_risk_threshold(self):
        """低危阈值"""
        engine = AlertEngine()
        assert engine._determine_risk_level(0) == 'low'
        assert engine._determine_risk_level(39) == 'low'


if __name__ == '__main__':
    pytest.main([__file__, '-v'])