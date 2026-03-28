"""批量预警扫描测试"""

import pytest
from datetime import datetime, timedelta
from src.patient_event import Patient, PatientEvent, EventType
from src.benchmark_loader import DRGBenchmark
from src.alert_engine import (
    AlertEngine, AlertSummary,
    sort_alerts_by_risk,
    filter_alerts_by_dept,
    filter_alerts_by_drg,
    generate_summary
)


@pytest.fixture
def sample_benchmarks():
    """示例 DRG 标杆数据"""
    return {
        'DRG001': DRGBenchmark(drg_code='DRG001', drg_name='胆囊切除术', benchmark_days=7, avg_cost=15000.0, weight=1.5),
        'DRG002': DRGBenchmark(drg_code='DRG002', drg_name='肺炎', benchmark_days=10, avg_cost=12000.0, weight=1.2),
        'DRG003': DRGBenchmark(drg_code='DRG003', drg_name='阑尾炎', benchmark_days=5, avg_cost=8000.0, weight=1.0),
    }


@pytest.fixture
def sample_patients():
    """示例患者数据"""
    base_date = datetime(2026, 3, 20)

    patients = [
        # 患者1: 超期患者 - DRG001，住院10天（标杆7天），超期3天
        Patient(
            patient_id='P001',
            name='张三',
            admission_date=base_date - timedelta(days=10),
            drg_code='DRG001',
            drg_name='胆囊切除术',
            dept_name='普外科',
            events=[
                PatientEvent(
                    event_id='E001', patient_id='P001', event_type=EventType.ADMISSION,
                    event_time=base_date - timedelta(days=10), drg_code='DRG001',
                    dept_name='普外科', description='入院', cost=0, is_milestone=True
                ),
                PatientEvent(
                    event_id='E002', patient_id='P001', event_type=EventType.EXAM,
                    event_time=base_date - timedelta(days=9), drg_code='DRG001',
                    dept_name='普外科', description='术前检查', cost=500, is_milestone=False
                ),
                PatientEvent(
                    event_id='E003', patient_id='P001', event_type=EventType.SURGERY,
                    event_time=base_date - timedelta(days=7), drg_code='DRG001',
                    dept_name='普外科', description='胆囊切除手术', cost=5000, is_milestone=True
                ),
                PatientEvent(
                    event_id='E004', patient_id='P001', event_type=EventType.MEDICATION,
                    event_time=base_date - timedelta(days=6), drg_code='DRG001',
                    dept_name='普外科', description='术后用药等待', cost=300, is_milestone=False
                ),
            ],
            expected_discharge=base_date - timedelta(days=3),
            actual_discharge=None
        ),
        # 患者2: 接近超期 - DRG002，住院9天（标杆10天），剩余1天
        Patient(
            patient_id='P002',
            name='李四',
            admission_date=base_date - timedelta(days=9),
            drg_code='DRG002',
            drg_name='肺炎',
            dept_name='呼吸内科',
            events=[
                PatientEvent(
                    event_id='E005', patient_id='P002', event_type=EventType.ADMISSION,
                    event_time=base_date - timedelta(days=9), drg_code='DRG002',
                    dept_name='呼吸内科', description='入院', cost=0, is_milestone=True
                ),
                PatientEvent(
                    event_id='E006', patient_id='P002', event_type=EventType.EXAM,
                    event_time=base_date - timedelta(days=8), drg_code='DRG002',
                    dept_name='呼吸内科', description='CT检查', cost=800, is_milestone=False
                ),
                PatientEvent(
                    event_id='E007', patient_id='P002', event_type=EventType.MEDICATION,
                    event_time=base_date - timedelta(days=7), drg_code='DRG002',
                    dept_name='呼吸内科', description='抗生素治疗', cost=400, is_milestone=False
                ),
            ],
            expected_discharge=base_date - timedelta(days=1),
            actual_discharge=None
        ),
        # 患者3: DRG003，阑尾炎，基准天数5天
        # base_date - 3天 = 3月17日，距离参考日期3月29日 = 12天，已超期7天
        Patient(
            patient_id='P003',
            name='王五',
            admission_date=base_date - timedelta(days=3),
            drg_code='DRG003',
            drg_name='阑尾炎',
            dept_name='普外科',
            events=[
                PatientEvent(
                    event_id='E008', patient_id='P003', event_type=EventType.ADMISSION,
                    event_time=base_date - timedelta(days=3), drg_code='DRG003',
                    dept_name='普外科', description='入院', cost=0, is_milestone=True
                ),
                PatientEvent(
                    event_id='E009', patient_id='P003', event_type=EventType.SURGERY,
                    event_time=base_date - timedelta(days=2), drg_code='DRG003',
                    dept_name='普外科', description='阑尾切除术', cost=3000, is_milestone=True
                ),
            ],
            expected_discharge=base_date + timedelta(days=2),
            actual_discharge=None
        ),
        # 患者4: 刚超期 - DRG001，住院8天（标杆7天），超期1天
        Patient(
            patient_id='P004',
            name='赵六',
            admission_date=base_date - timedelta(days=8),
            drg_code='DRG001',
            drg_name='胆囊切除术',
            dept_name='肝胆外科',
            events=[
                PatientEvent(
                    event_id='E010', patient_id='P004', event_type=EventType.ADMISSION,
                    event_time=base_date - timedelta(days=8), drg_code='DRG001',
                    dept_name='肝胆外科', description='入院', cost=0, is_milestone=True
                ),
                PatientEvent(
                    event_id='E011', patient_id='P004', event_type=EventType.EXAM,
                    event_time=base_date - timedelta(days=7), drg_code='DRG001',
                    dept_name='肝胆外科', description='术前检查等待', cost=500, is_milestone=False
                ),
                PatientEvent(
                    event_id='E012', patient_id='P004', event_type=EventType.SURGERY,
                    event_time=base_date - timedelta(days=4), drg_code='DRG001',
                    dept_name='肝胆外科', description='手术', cost=5000, is_milestone=True
                ),
            ],
            expected_discharge=base_date - timedelta(days=1),
            actual_discharge=None
        ),
    ]

    return patients


class TestScanAllPatients:
    """测试批量扫描功能"""

    def test_scan_all_patients_basic(self, sample_patients, sample_benchmarks):
        """测试批量扫描基本功能"""
        engine = AlertEngine()
        reference_date = datetime(2026, 3, 29)

        alerts = engine.scan_all_patients(
            sample_patients,
            sample_benchmarks,
            reference_date,
            threshold_days=3
        )

        # 应该返回4条预警
        # P001: 超期12天 (19-7)
        # P002: 超期0天，已到标杆 (10-10)，剩余0天 <= 3天阈值
        # P003: 剩余2天 (5-3) <= 3天阈值
        # P004: 超期10天 (17-7)
        assert len(alerts) == 4

        # 验证所有预警的患者ID
        alert_patient_ids = [a.patient_id for a in alerts]
        assert 'P001' in alert_patient_ids
        assert 'P002' in alert_patient_ids
        assert 'P003' in alert_patient_ids
        assert 'P004' in alert_patient_ids

    def test_scan_all_patients_empty_list(self, sample_benchmarks):
        """测试空患者列表"""
        engine = AlertEngine()
        reference_date = datetime(2026, 3, 29)

        alerts = engine.scan_all_patients(
            [],
            sample_benchmarks,
            reference_date,
            threshold_days=3
        )

        assert len(alerts) == 0

    def test_scan_all_patients_no_matching_benchmark(self, sample_patients):
        """测试患者DRG代码无对应标杆数据的情况"""
        engine = AlertEngine()
        reference_date = datetime(2026, 3, 29)

        # 使用空的 benchmarks
        alerts = engine.scan_all_patients(
            sample_patients,
            {},
            reference_date,
            threshold_days=3
        )

        assert len(alerts) == 0

    def test_scan_all_patients_with_different_thresholds(self, sample_patients, sample_benchmarks):
        """测试不同阈值下的扫描结果"""
        engine = AlertEngine()
        reference_date = datetime(2026, 3, 29)

        # 阈值为1天时：
        # P001: 超期12天 (19-7) -> 预警
        # P002: 0天剩余 <= 1天 -> 预警
        # P003: 超期7天 (12-5) -> 预警（已超期任何阈值都触发）
        # P004: 超期10天 (17-7) -> 预警
        alerts_strict = engine.scan_all_patients(
            sample_patients,
            sample_benchmarks,
            reference_date,
            threshold_days=1
        )
        assert len(alerts_strict) == 4
        patient_ids_strict = [a.patient_id for a in alerts_strict]
        assert 'P001' in patient_ids_strict
        assert 'P002' in patient_ids_strict
        assert 'P003' in patient_ids_strict
        assert 'P004' in patient_ids_strict

        # 阈值为5天时，所有患者都应该触发预警
        alerts_lenient = engine.scan_all_patients(
            sample_patients,
            sample_benchmarks,
            reference_date,
            threshold_days=5
        )
        assert len(alerts_lenient) == 4


class TestGenerateSummary:
    """测试预警摘要生成"""

    def test_generate_summary_basic(self, sample_patients, sample_benchmarks):
        """测试生成预警摘要基本功能"""
        engine = AlertEngine()
        reference_date = datetime(2026, 3, 29)

        alerts = engine.scan_all_patients(
            sample_patients,
            sample_benchmarks,
            reference_date,
            threshold_days=3
        )

        summary = generate_summary(alerts)

        assert summary.total_alerts == 4
        assert summary.high_risk_count >= 0
        assert summary.medium_risk_count >= 0
        assert summary.low_risk_count >= 0
        assert summary.high_risk_count + summary.medium_risk_count + summary.low_risk_count == 4
        assert summary.avg_risk_score > 0

    def test_generate_summary_empty(self):
        """测试空预警列表的摘要"""
        summary = generate_summary([])

        assert summary.total_alerts == 0
        assert summary.high_risk_count == 0
        assert summary.medium_risk_count == 0
        assert summary.low_risk_count == 0
        assert summary.avg_risk_score == 0.0
        assert summary.dept_distribution == {}
        assert summary.drg_distribution == {}

    def test_generate_summary_dept_distribution(self, sample_patients, sample_benchmarks):
        """测试科室分布统计"""
        engine = AlertEngine()
        reference_date = datetime(2026, 3, 29)

        alerts = engine.scan_all_patients(
            sample_patients,
            sample_benchmarks,
            reference_date,
            threshold_days=3
        )

        summary = generate_summary(alerts)

        # P001 普外科, P004 肝胆外科, P002 呼吸内科
        assert '普外科' in summary.dept_distribution
        assert '呼吸内科' in summary.dept_distribution
        assert '肝胆外科' in summary.dept_distribution

    def test_generate_summary_drg_distribution(self, sample_patients, sample_benchmarks):
        """测试 DRG 类型分布统计"""
        engine = AlertEngine()
        reference_date = datetime(2026, 3, 29)

        alerts = engine.scan_all_patients(
            sample_patients,
            sample_benchmarks,
            reference_date,
            threshold_days=3
        )

        summary = generate_summary(alerts)

        # P001 DRG001, P002 DRG002, P004 DRG001
        assert 'DRG001' in summary.drg_distribution
        assert 'DRG002' in summary.drg_distribution
        assert summary.drg_distribution['DRG001'] == 2
        assert summary.drg_distribution['DRG002'] == 1

    def test_summary_to_dict(self, sample_patients, sample_benchmarks):
        """测试摘要转换为字典"""
        engine = AlertEngine()
        reference_date = datetime(2026, 3, 29)

        alerts = engine.scan_all_patients(
            sample_patients,
            sample_benchmarks,
            reference_date,
            threshold_days=3
        )

        summary = generate_summary(alerts)
        summary_dict = summary.to_dict()

        assert 'total_alerts' in summary_dict
        assert 'high_risk_count' in summary_dict
        assert 'dept_distribution' in summary_dict
        assert 'drg_distribution' in summary_dict
        assert 'avg_risk_score' in summary_dict


class TestSortAlertsByRisk:
    """测试预警排序"""

    def test_sort_by_risk_descending(self, sample_patients, sample_benchmarks):
        """测试按风险评分降序排列"""
        engine = AlertEngine()
        reference_date = datetime(2026, 3, 29)

        alerts = engine.scan_all_patients(
            sample_patients,
            sample_benchmarks,
            reference_date,
            threshold_days=3
        )

        sorted_alerts = sort_alerts_by_risk(alerts)

        # 验证降序排列
        for i in range(len(sorted_alerts) - 1):
            assert sorted_alerts[i].risk_score >= sorted_alerts[i + 1].risk_score

    def test_sort_empty_list(self):
        """测试空列表排序"""
        sorted_alerts = sort_alerts_by_risk([])
        assert sorted_alerts == []

    def test_sort_single_item(self, sample_patients, sample_benchmarks):
        """测试单元素列表排序"""
        engine = AlertEngine()
        reference_date = datetime(2026, 3, 29)

        alerts = engine.scan_all_patients(
            sample_patients,
            sample_benchmarks,
            reference_date,
            threshold_days=3
        )

        # 筛选出只有一个患者的预警
        filtered = [a for a in alerts if a.patient_id == 'P001']
        sorted_alerts = sort_alerts_by_risk(filtered)

        assert len(sorted_alerts) == 1
        assert sorted_alerts[0].patient_id == 'P001'


class TestFilterAlertsByDept:
    """测试按科室筛选"""

    def test_filter_by_dept_exact(self, sample_patients, sample_benchmarks):
        """测试精确科室筛选"""
        engine = AlertEngine()
        reference_date = datetime(2026, 3, 29)

        alerts = engine.scan_all_patients(
            sample_patients,
            sample_benchmarks,
            reference_date,
            threshold_days=3
        )

        # 筛选普外科（P001和P003都是普外科）
        filtered = filter_alerts_by_dept(alerts, '普外科')

        assert len(filtered) == 2
        patient_ids = [a.patient_id for a in filtered]
        assert 'P001' in patient_ids
        assert 'P003' in patient_ids
        for f in filtered:
            assert f.dept_name == '普外科'

    def test_filter_by_dept_partial_match(self, sample_patients, sample_benchmarks):
        """测试科室模糊匹配"""
        engine = AlertEngine()
        reference_date = datetime(2026, 3, 29)

        alerts = engine.scan_all_patients(
            sample_patients,
            sample_benchmarks,
            reference_date,
            threshold_days=3
        )

        # 筛选包含"外科"的科室（普外科、肝胆外科）
        # P001 普外科, P003 普外科, P004 肝胆外科
        filtered = filter_alerts_by_dept(alerts, '外科')

        assert len(filtered) == 3
        patient_ids = [a.patient_id for a in filtered]
        assert 'P001' in patient_ids
        assert 'P003' in patient_ids
        assert 'P004' in patient_ids

    def test_filter_by_dept_case_insensitive(self, sample_patients, sample_benchmarks):
        """测试科室筛选大小写不敏感"""
        engine = AlertEngine()
        reference_date = datetime(2026, 3, 29)

        alerts = engine.scan_all_patients(
            sample_patients,
            sample_benchmarks,
            reference_date,
            threshold_days=3
        )

        # 使用小写筛选
        filtered = filter_alerts_by_dept(alerts, '内科')

        assert len(filtered) == 1
        assert filtered[0].patient_id == 'P002'

    def test_filter_by_dept_no_match(self, sample_patients, sample_benchmarks):
        """测试无匹配科室"""
        engine = AlertEngine()
        reference_date = datetime(2026, 3, 29)

        alerts = engine.scan_all_patients(
            sample_patients,
            sample_benchmarks,
            reference_date,
            threshold_days=3
        )

        filtered = filter_alerts_by_dept(alerts, '不存在的科室')

        assert len(filtered) == 0

    def test_filter_empty_list(self):
        """测试空列表筛选"""
        filtered = filter_alerts_by_dept([], '普外科')
        assert filtered == []


class TestFilterAlertsByDrg:
    """测试按 DRG 筛选"""

    def test_filter_by_drg_exact(self, sample_patients, sample_benchmarks):
        """测试精确 DRG 代码筛选"""
        engine = AlertEngine()
        reference_date = datetime(2026, 3, 29)

        alerts = engine.scan_all_patients(
            sample_patients,
            sample_benchmarks,
            reference_date,
            threshold_days=3
        )

        # 筛选 DRG001
        filtered = filter_alerts_by_drg(alerts, 'DRG001')

        assert len(filtered) == 2
        patient_ids = [a.patient_id for a in filtered]
        assert 'P001' in patient_ids
        assert 'P004' in patient_ids

    def test_filter_by_drg_no_match(self, sample_patients, sample_benchmarks):
        """测试无匹配 DRG"""
        engine = AlertEngine()
        reference_date = datetime(2026, 3, 29)

        alerts = engine.scan_all_patients(
            sample_patients,
            sample_benchmarks,
            reference_date,
            threshold_days=3
        )

        filtered = filter_alerts_by_drg(alerts, 'DRG999')

        assert len(filtered) == 0

    def test_filter_empty_list(self):
        """测试空列表筛选"""
        filtered = filter_alerts_by_drg([], 'DRG001')
        assert filtered == []


class TestIntegration:
    """集成测试"""

    def test_full_batch_scan_workflow(self, sample_patients, sample_benchmarks):
        """测试完整的批量扫描工作流"""
        engine = AlertEngine()
        reference_date = datetime(2026, 3, 29)

        # 1. 批量扫描
        alerts = engine.scan_all_patients(
            sample_patients,
            sample_benchmarks,
            reference_date,
            threshold_days=3
        )

        # 2. 生成摘要
        summary = generate_summary(alerts)

        # 3. 按风险排序
        sorted_alerts = sort_alerts_by_risk(alerts)

        # 4. 筛选高危
        high_risk = [a for a in sorted_alerts if a.risk_level == 'high']

        # 5. 按科室筛选
        surgery_dept = filter_alerts_by_dept(alerts, '外科')

        # 验证流程完整性
        assert len(alerts) == 4
        assert summary.total_alerts == 4
        assert len(sorted_alerts) == 4
        assert sorted_alerts[0].risk_score >= sorted_alerts[-1].risk_score
        assert len(surgery_dept) == 3  # 普外科(P001) + 肝胆外科(P004) + 普外科(P003)

    def test_combined_filters(self, sample_patients, sample_benchmarks):
        """测试组合筛选"""
        engine = AlertEngine()
        reference_date = datetime(2026, 3, 29)

        alerts = engine.scan_all_patients(
            sample_patients,
            sample_benchmarks,
            reference_date,
            threshold_days=3
        )

        # 先按科室筛选，再按 DRG 筛选
        filtered = filter_alerts_by_dept(alerts, '外科')
        filtered = filter_alerts_by_drg(filtered, 'DRG001')

        assert len(filtered) == 2
