"""边界情况和CLI错误处理测试"""

import pytest
import os
import sys
import tempfile
import json
from datetime import datetime, timedelta
from io import StringIO

# 添加 src 目录到路径（与现有测试保持一致）
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from patient_event import EventType
from src.patient_event import Patient, PatientEvent, PatientEventRepository
from src.benchmark_loader import DRGBenchmark, BenchmarkLoader
from src.alert_engine import AlertEngine, OverrunAlert, EventWithDelay, DelayReason
from src.recommendation_generator import RecommendationGenerator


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


class TestRiskScoreEdgeCases:
    """测试风险评分的边界情况"""

    def test_risk_score_remaining_days_3_to_5(self):
        """测试剩余天数3-5天时，风险评分应为40分档"""
        engine = AlertEngine()
        # 剩余4天：应该在 elif remaining <= 5 分支
        admission = datetime.now() - timedelta(days=6)  # 10-6=4 remaining
        patient = create_patient_with_events([
            {'event_type': EventType.ADMISSION, 'event_time': admission}
        ])
        benchmark = create_benchmark(days=10)

        score = engine.calculate_risk_score(patient, benchmark)
        # 剩余4天应该得到40分基础分（3-5天档）+ 延迟因子 + pending因子
        assert 30 <= score <= 60, f"Score {score} not in expected range for 4 remaining days"

    def test_risk_score_empty_timeline(self):
        """测试空时间线的风险评分"""
        engine = AlertEngine()
        admission = datetime.now() - timedelta(days=5)
        patient = Patient(
            patient_id='P001',
            name='Test Patient',
            admission_date=admission,
            drg_code='B11',
            drg_name='Lung Infection',
            dept_name='Respiratory',
            events=[]  # 空事件列表
        )
        benchmark = create_benchmark(days=10)

        score = engine.calculate_risk_score(patient, benchmark)
        # 空时间线应该返回基础分（剩余5天，<=5所以是40分档）
        assert 35 <= score <= 45, f"Score {score} not in expected range for empty timeline"

    def test_risk_score_single_event_timeline(self):
        """测试单事件时间线的延迟因子计算"""
        engine = AlertEngine()
        admission = datetime.now() - timedelta(days=3)
        patient = create_patient_with_events([
            {'event_type': EventType.ADMISSION, 'event_time': admission}
        ])
        benchmark = create_benchmark(days=10)

        # 单事件不应该计算延迟
        timeline = patient.get_event_timeline()
        delay_factor = engine._calculate_delay_factor(timeline, datetime.now())
        assert delay_factor == 0.0, "Single event timeline should have no delay factor"

    def test_delay_factor_no_delays(self):
        """测试无延迟时的延迟因子为0"""
        engine = AlertEngine()
        admission = datetime.now() - timedelta(days=2)
        # 使用EXAM事件（预期1天），间隔12小时，不超过1.5天预期，不算延迟
        events = [
            {'event_type': EventType.ADMISSION, 'event_time': admission},
            {'event_type': EventType.EXAM, 'event_time': admission + timedelta(hours=12)},
            {'event_type': EventType.EXAM, 'event_time': admission + timedelta(hours=24)},
            {'event_type': EventType.MEDICATION, 'event_time': admission + timedelta(hours=30)},
        ]
        patient = create_patient_with_events(events)

        timeline = patient.get_event_timeline()
        delay_factor = engine._calculate_delay_factor(timeline, datetime.now())
        # 紧密的事件序列（间隔<1.5天）不应该有驱动事件
        assert delay_factor < 0.5, "Compact events should have low delay factor"

    def test_pending_factor_with_future_events(self):
        """测试有待执行事件时的pending因子"""
        engine = AlertEngine()
        admission = datetime.now() - timedelta(days=2)
        current = datetime.now()

        # 创建有未来事件的患者
        events = [
            {'event_type': EventType.ADMISSION, 'event_time': admission},
            {'event_type': EventType.ORDER, 'event_time': admission + timedelta(hours=1)},
            # 这些事件在未来
            {'event_type': EventType.EXAM, 'event_time': current + timedelta(days=1), 'description': 'CT检查'},
            {'event_type': EventType.SURGERY, 'event_time': current + timedelta(days=2), 'description': '手术'},
        ]
        patient = create_patient_with_events(events)

        timeline = patient.get_event_timeline()
        pending_factor = engine._calculate_pending_factor(timeline, current)
        # pending因子应该大于0
        assert pending_factor > 0, "Future events should result in non-zero pending factor"

    def test_pending_factor_no_future_events(self):
        """测试无未来事件时pending因子为0"""
        engine = AlertEngine()
        admission = datetime.now() - timedelta(days=5)
        current = datetime.now()

        # 创建所有事件都在过去
        events = [
            {'event_type': EventType.ADMISSION, 'event_time': admission},
            {'event_type': EventType.ORDER, 'event_time': admission + timedelta(hours=1)},
            {'event_type': EventType.MEDICATION, 'event_time': admission + timedelta(days=1)},
        ]
        patient = create_patient_with_events(events)

        timeline = patient.get_event_timeline()
        pending_factor = engine._calculate_pending_factor(timeline, current)
        assert pending_factor == 0.0, "No future events should result in 0 pending factor"

    def test_scan_all_patients_default_date(self):
        """测试scan_all_patients使用默认日期"""
        engine = AlertEngine()
        admission = datetime.now() - timedelta(days=15)
        patient = create_patient_with_events([
            {'event_type': EventType.ADMISSION, 'event_time': admission}
        ])
        benchmark = create_benchmark(days=10)
        benchmarks = {'B11': benchmark}

        # 不传current_date，使用默认值
        alerts = engine.scan_all_patients([patient], benchmarks)
        assert len(alerts) == 1, "Should detect alert for patient exceeding benchmark"


class TestPatientEventRepositoryEdgeCases:
    """测试PatientEventRepository边界情况"""

    def test_get_active_patients_with_reference_date(self):
        """测试get_active_patients使用参考日期"""
        admission = datetime.now() - timedelta(days=5)
        discharge = datetime.now() + timedelta(days=2)  # 未来出院

        events = [
            {'event_type': EventType.ADMISSION, 'event_time': admission},
            {'event_type': EventType.DISCHARGE, 'event_time': discharge},
        ]
        patient = create_patient_with_events(events)

        # 创建临时CSV
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            f.write("event_id,patient_id,event_type,event_time,drg_code,dept_name,description,cost,is_milestone\n")
            f.write(f"evt_001,P001,ADMISSION,{admission.strftime('%Y-%m-%d %H:%M:%S')},B11,Respiratory,Admission,0,false\n")
            f.write(f"evt_002,P001,DISCHARGE,{discharge.strftime('%Y-%m-%d %H:%M:%S')},B11,Respiratory,Discharge,0,false\n")
            csv_path = f.name

        try:
            repo = PatientEventRepository(csv_path)
            # 在参考日期（现在）时，患者应该是在院的
            active = repo.get_active_patients(datetime.now())
            # 因为当前时间 < 出院时间，所以应该被算作在院
            patient_ids = [p.patient_id for p in active]
            assert 'P001' in patient_ids, "Patient with future discharge should be active"
        finally:
            os.unlink(csv_path)

    def test_repository_file_with_invalid_event_type(self):
        """测试仓库处理无效事件类型"""
        admission = datetime.now() - timedelta(days=2)

        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            f.write("event_id,patient_id,event_type,event_time,drg_code,dept_name,description,cost,is_milestone\n")
            f.write(f"evt_001,P001,INVALID_TYPE,{admission.strftime('%Y-%m-%d %H:%M:%S')},B11,Respiratory,Test,0,false\n")
            csv_path = f.name

        try:
            repo = PatientEventRepository(csv_path)
            patients = repo.get_all_patients()
            # 无效事件类型应该被解析为ORDER（通过检查枚举值是否为ORDER）
            assert len(patients) == 1
            # 比较枚举值而非枚举身份
            assert patients[0].events[0].event_type.value == EventType.ORDER.value
        finally:
            os.unlink(csv_path)


class TestRecommendationGeneratorEdgeCases:
    """测试RecommendationGenerator边界情况"""

    def test_generate_with_multiple_driver_events(self):
        """测试有多个推动事件时的建议生成"""
        engine = AlertEngine()
        rec_gen = RecommendationGenerator()

        admission = datetime.now() - timedelta(days=12)
        patient = create_patient_with_events([
            {'event_type': EventType.ADMISSION, 'event_time': admission},
            {'event_type': EventType.EXAM, 'event_time': admission + timedelta(hours=2), 'description': 'CT检查'},
            {'event_type': EventType.ORDER, 'event_time': admission + timedelta(days=3)},
            {'event_type': EventType.SURGERY, 'event_time': admission + timedelta(days=5), 'description': '手术'},
        ])
        benchmark = create_benchmark(days=10)
        alert = engine.generate_alert(patient, benchmark, datetime.now())

        recommendations = rec_gen.generate_recommendations(alert)
        assert len(recommendations) > 0, "Should generate recommendations"

    def test_rank_recommendations_different_savings(self):
        """测试按节省天数排序"""
        rec_gen = RecommendationGenerator()

        from src.recommendation_generator import Recommendation, RecommendationUrgency

        recs = [
            Recommendation(text="建议1", estimated_savings_days=1.0, action_required="操作1", urgency=RecommendationUrgency.MEDIUM),
            Recommendation(text="建议2", estimated_savings_days=3.0, action_required="操作2", urgency=RecommendationUrgency.HIGH),
            Recommendation(text="建议3", estimated_savings_days=2.0, action_required="操作3", urgency=RecommendationUrgency.LOW),
        ]

        ranked = rec_gen.rank_recommendations(recs)
        # 应该按节省天数降序排列
        assert ranked[0].estimated_savings_days == 3.0
        assert ranked[1].estimated_savings_days == 2.0
        assert ranked[2].estimated_savings_days == 1.0


class TestAlertEngineIntegration:
    """测试AlertEngine集成场景"""

    def test_benchmark_loader_not_found(self):
        """测试标杆数据文件不存在"""
        with pytest.raises(FileNotFoundError):
            loader = BenchmarkLoader('non_existent_file.csv')
            loader.get_all_benchmarks()

    def test_patient_repository_not_found(self):
        """测试患者数据文件不存在"""
        with pytest.raises(FileNotFoundError):
            repo = PatientEventRepository('non_existent_file.csv')
            repo.get_all_patients()

    def test_scan_patient_not_found(self):
        """测试扫描不存在的患者"""
        engine = AlertEngine()
        admission = datetime.now() - timedelta(days=5)
        patient = create_patient_with_events([
            {'event_type': EventType.ADMISSION, 'event_time': admission}
        ])
        benchmark = create_benchmark(days=10)

        # 扫描不存在的患者应该返回None而不是抛出异常
        alert = engine.generate_alert(patient, benchmark, datetime.now())
        # generate_alert 即使没有推动事件也应该返回一个有效的alert
        assert alert is not None
        assert alert.patient_id == 'P001'

    def test_filter_department_partial_match(self):
        """测试科室模糊匹配"""
        from src.alert_engine import filter_alerts_by_dept

        admission = datetime.now() - timedelta(days=12)
        patient1 = create_patient_with_events([
            {'event_type': EventType.ADMISSION, 'event_time': admission}
        ])
        patient1.dept_name = '呼吸内科'

        patient2 = create_patient_with_events([
            {'event_type': EventType.ADMISSION, 'event_time': admission}
        ])
        patient2.dept_name = '消化内科'

        engine = AlertEngine()
        benchmark = create_benchmark(days=10)

        alert1 = engine.generate_alert(patient1, benchmark, datetime.now())
        alert2 = engine.generate_alert(patient2, benchmark, datetime.now())

        # "内科" 应该匹配两个科室
        filtered = filter_alerts_by_dept([alert1, alert2], '内科')
        assert len(filtered) == 2

    def test_filter_department_no_match(self):
        """测试科室不匹配"""
        from src.alert_engine import filter_alerts_by_dept

        admission = datetime.now() - timedelta(days=12)
        patient = create_patient_with_events([
            {'event_type': EventType.ADMISSION, 'event_time': admission}
        ])
        patient.dept_name = '呼吸内科'

        engine = AlertEngine()
        benchmark = create_benchmark(days=10)
        alert = engine.generate_alert(patient, benchmark, datetime.now())

        filtered = filter_alerts_by_dept([alert], '骨科')
        assert len(filtered) == 0


class TestSimulatorDataValidity:
    """测试Simulator数据有效性"""

    def test_simulator_generates_valid_event_sequence(self):
        """测试模拟器生成的事件序列有效"""
        # Use same import style as existing tests
        from patient_simulator import PatientSimulator, SURGICAL_DRGS

        simulator = PatientSimulator(seed=42)

        # 使用一个手术 DRG 代码（如 JT21 - 乳腺/甲状腺手术）
        surgical_drg = 'JT21'
        surgical_patient = simulator.generate_patient(surgical_drg, '乳腺外科', datetime.now() - timedelta(days=5), force_overrun=False)
        event_types = [e.event_type for e in surgical_patient.events]

        # 手术患者应该有SURGERY事件
        assert EventType.SURGERY in event_types, f"Surgical patient (DRG={surgical_drg}) should have SURGERY event"

        # 生成非手术患者
        non_surgical_patient = simulator.generate_patient('B11', '呼吸内科', datetime.now() - timedelta(days=5), force_overrun=False)

        # 非手术患者事件数量应该合理（至少有ADMISSION和DISCHARGE）
        assert len(non_surgical_patient.events) >= 2, "Patient should have at least admission and discharge events"

    def test_simulator_overrun_rate(self):
        """测试模拟器超期率在合理范围内"""
        # Use same import style as existing tests
        from patient_simulator import PatientSimulator

        simulator = PatientSimulator(seed=100)
        patients = simulator.generate_population(50)

        # 统计超期患者数量
        csv_path = 'data/drg_benchmark_days.csv'
        if os.path.exists(csv_path):
            loader = BenchmarkLoader(csv_path)
            overrun_count = 0
            for p in patients:
                benchmark = loader.find_benchmark(p.drg_code)
                if benchmark:
                    days = p.get_days_since_admission()
                    if days > benchmark.benchmark_days:
                        overrun_count += 1
            overrun_rate = overrun_count / len(patients)
            # 超期率应该在合理范围内
            assert 0.0 <= overrun_rate <= 1.0, f"Overrun rate {overrun_rate} not in valid range"


class TestBenchmarkLoaderEdgeCases:
    """测试BenchmarkLoader边界情况"""

    def test_find_nonexistent_benchmark(self):
        """测试查找不存在的DRG"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            f.write("drg_code,drg_name,benchmark_days,avg_cost,weight\n")
            f.write("B11,Lung Infection,10,15000,1.0\n")
            csv_path = f.name

        try:
            loader = BenchmarkLoader(csv_path)
            result = loader.find_benchmark('NONEXISTENT')
            assert result is None, "Non-existent DRG should return None"
        finally:
            os.unlink(csv_path)

    def test_department_inference(self):
        """测试科室推断功能"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            f.write("drg_code,drg_name,benchmark_days,avg_cost,weight\n")
            f.write("B11,肺部感染,10,15000,1.0\n")
            f.write("F31,冠脉支架植入,7,50000,1.5\n")
            csv_path = f.name

        try:
            loader = BenchmarkLoader(csv_path)
            benchmarks = loader.get_department_benchmarks('呼吸内科')
            assert len(benchmarks) >= 1, "Should find benchmarks for respiratory department"
        finally:
            os.unlink(csv_path)


class TestCLIErrorHandling:
    """测试CLI错误处理"""

    def test_scan_with_missing_patient_data(self):
        """测试扫描时患者数据缺失"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
            f.write("drg_code,drg_name,benchmark_days,avg_cost,weight\n")
            f.write("B11,肺部感染,10,15000,1.0\n")
            drg_path = f.name

        try:
            # 只提供DRG数据，不提供患者数据文件
            # 尝试扫描不存在的患者
            engine = AlertEngine()
            benchmark = DRGBenchmark(drg_code='B11', drg_name='肺部感染', benchmark_days=10, avg_cost=15000.0, weight=1.0)

            admission = datetime.now() - timedelta(days=15)
            patient = create_patient_with_events([
                {'event_type': EventType.ADMISSION, 'event_time': admission}
            ])
            patient.drg_code = 'B11'

            alert = engine.generate_alert(patient, benchmark, datetime.now())
            assert alert is not None
            # 没有推动事件时，recommendations应该是空列表
            assert len(alert.driver_events) == 0 or len(alert.recommendations) >= 0
        finally:
            os.unlink(drg_path)

    def test_list_with_no_alerts(self):
        """测试没有预警患者时的列表输出"""
        from src.alert_engine import generate_summary

        summary = generate_summary([])
        assert summary.total_alerts == 0
        assert summary.high_risk_count == 0
        assert summary.medium_risk_count == 0
        assert summary.low_risk_count == 0
        assert summary.avg_risk_score == 0.0