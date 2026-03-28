"""PatientSimulator 单元测试"""

import pytest
import os
import sys
import tempfile
import csv
import shutil
from datetime import datetime, timedelta

# 添加 src 目录到路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from patient_simulator import PatientSimulator, SURGICAL_DRGS, DEPT_MAPPING, DELAY_REASONS
from patient_event import EventType, Patient


class TestPatientSimulator:
    """PatientSimulator 测试"""

    def test_simulator_initialization(self):
        """测试模拟器初始化"""
        sim = PatientSimulator()
        assert sim.event_counter == 0
        assert sim.patient_counter == 0

    def test_simulator_with_seed(self):
        """测试带随机种子的初始化"""
        sim = PatientSimulator(seed=42)
        # 相同种子在同一实例内产生相同结果
        p1 = sim.generate_patient('BT21')
        p2 = sim.generate_patient('BT21')
        # 患者ID应该递增
        assert p1.patient_id != p2.patient_id
        # 但用相同种子重置后，应产生相同序列
        sim2 = PatientSimulator(seed=42)
        p1_repeat = sim2.generate_patient('BT21')
        p2_repeat = sim2.generate_patient('BT21')
        assert p1.patient_id == p1_repeat.patient_id
        assert p2.patient_id == p2_repeat.patient_id

    def test_generate_patient_id(self):
        """测试生成唯一患者ID"""
        sim = PatientSimulator()
        ids = set()
        for _ in range(100):
            pid = sim._new_patient_id()
            assert pid not in ids
            ids.add(pid)
        assert len(ids) == 100

    def test_generate_event_id(self):
        """测试生成唯一事件ID"""
        sim = PatientSimulator()
        ids = set()
        for _ in range(100):
            eid = sim._new_event_id()
            assert eid not in ids
            ids.add(eid)
        assert len(ids) == 100

    def test_get_dept_by_drg(self):
        """测试从DRG推断科室"""
        sim = PatientSimulator()
        assert sim._get_dept_by_drg('BT21') == '心内科'
        assert sim._get_dept_by_drg('FT21') == '呼吸内科'
        assert sim._get_dept_by_drg('GT21') == '普外科'
        assert sim._get_dept_by_drg('KT21') == '骨科'
        assert sim._get_dept_by_drg('VT21') == '眼科'

    def test_generate_patient_name(self):
        """测试生成患者姓名"""
        sim = PatientSimulator(seed=42)
        name = sim._generate_patient_name('P001')
        assert isinstance(name, str)
        assert len(name) >= 2

    def test_generate_patient_basic(self):
        """测试生成单个患者"""
        sim = PatientSimulator(seed=42)
        patient = sim.generate_patient('BT21', '心内科')

        assert isinstance(patient, Patient)
        assert patient.patient_id is not None
        assert patient.name is not None
        assert patient.drg_code == 'BT21'
        assert patient.dept_name == '心内科'
        assert len(patient.events) > 0

    def test_generate_patient_has_admission_event(self):
        """测试患者有入院事件"""
        sim = PatientSimulator(seed=42)
        patient = sim.generate_patient('BT21')
        event_types = [e.event_type for e in patient.events]
        assert EventType.ADMISSION in event_types

    def test_generate_patient_has_discharge_event(self):
        """测试患者有出院事件"""
        sim = PatientSimulator(seed=42)
        patient = sim.generate_patient('BT21')
        event_types = [e.event_type for e in patient.events]
        assert EventType.DISCHARGE in event_types

    def test_generate_patient_surgical_drg(self):
        """测试手术DRG患者生成"""
        sim = PatientSimulator(seed=42)
        # 髋关节置换是手术DRG
        patient = sim.generate_patient('KT21')
        event_types = [e.event_type for e in patient.events]
        assert EventType.SURGERY in event_types

    def test_generate_patient_non_surgical_drg(self):
        """测试非手术DRG患者生成"""
        sim = PatientSimulator(seed=42)
        # 心力衰竭是非手术DRG
        patient = sim.generate_patient('BT31')
        event_types = [e.event_type for e in patient.events]
        # 非手术患者可能没有手术事件
        assert len(event_types) > 0

    def test_generate_patient_with_custom_admission_date(self):
        """测试指定入院日期"""
        sim = PatientSimulator()
        admission = datetime(2026, 3, 1, 10, 0, 0)
        patient = sim.generate_patient('BT21', admission_date=admission)

        assert patient.admission_date == admission

    def test_generate_patient_overrun(self):
        """测试生成超期患者"""
        sim = PatientSimulator(seed=42)
        patient = sim.generate_patient('BT21', force_overrun=True)

        assert patient.actual_discharge is not None
        assert patient.expected_discharge is not None

    def test_generate_patient_not_overrun(self):
        """测试生成非超期患者"""
        sim = PatientSimulator(seed=42)
        patient = sim.generate_patient('BT21', force_overrun=False)

        assert patient.actual_discharge is None

    def test_generate_population_count(self):
        """测试批量生成患者数量"""
        sim = PatientSimulator(seed=42)
        patients = sim.generate_population(30)

        assert len(patients) == 30

    def test_generate_population_drg_coverage(self):
        """测试批量生成覆盖多个DRG"""
        sim = PatientSimulator(seed=42)
        patients = sim.generate_population(50)

        drg_codes = set(p.drg_code for p in patients)
        assert len(drg_codes) >= 5  # 至少覆盖5种DRG

    def test_generate_population_different_patients(self):
        """测试批量生成患者ID不同"""
        sim = PatientSimulator(seed=42)
        patients = sim.generate_population(30)

        patient_ids = set(p.patient_id for p in patients)
        assert len(patient_ids) == 30  # 所有ID都唯一

    def test_save_to_csv(self):
        """测试保存到CSV"""
        sim = PatientSimulator(seed=42)
        patients = sim.generate_population(5)

        tmpdir = tempfile.mkdtemp()
        csv_path = os.path.join(tmpdir, 'patient_events.csv')

        try:
            sim.save_to_csv(patients, csv_path)
            assert os.path.exists(csv_path)

            # 验证CSV内容
            with open(csv_path, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                rows = list(reader)

            assert len(rows) > 0  # 有数据
            assert 'event_id' in rows[0]
            assert 'patient_id' in rows[0]
            assert 'event_type' in rows[0]

            # 验证每个患者都有入院和出院事件
            for patient in patients:
                patient_events = [r for r in rows if r['patient_id'] == patient.patient_id]
                event_types = [r['event_type'] for r in patient_events]
                assert '入院' in event_types
                assert '出院' in event_types
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)

    def test_event_timeline_sorted(self):
        """测试事件时间线按时间排序"""
        sim = PatientSimulator(seed=42)
        patient = sim.generate_patient('BT21')

        timeline = patient.get_event_timeline()
        times = [e.event_time for e in timeline]

        # 验证时间递增
        for i in range(len(times) - 1):
            assert times[i] <= times[i + 1]

    def test_milestone_events(self):
        """测试里程碑事件存在"""
        sim = PatientSimulator(seed=42)
        patient = sim.generate_patient('BT21')

        milestones = [e for e in patient.events if e.is_milestone]
        assert len(milestones) >= 2  # 入院和出院

        milestone_types = [m.event_type for m in milestones]
        assert EventType.ADMISSION in milestone_types
        assert EventType.DISCHARGE in milestone_types

    def test_add_hours(self):
        """测试添加小时"""
        sim = PatientSimulator()
        dt = datetime(2026, 3, 1, 10, 0, 0)
        result = sim._add_hours(dt, 5)
        assert result == datetime(2026, 3, 1, 15, 0, 0)

    def test_add_days(self):
        """测试添加天"""
        sim = PatientSimulator()
        dt = datetime(2026, 3, 1, 10, 0, 0)
        result = sim._add_days(dt, 3)
        assert result == datetime(2026, 3, 4, 10, 0, 0)

    def test_patient_events_have_drg_code(self):
        """测试所有事件都有DRG代码"""
        sim = PatientSimulator(seed=42)
        patient = sim.generate_patient('BT21')

        for event in patient.events:
            assert event.drg_code == 'BT21'

    def test_patient_events_have_dept(self):
        """测试所有事件都有科室"""
        sim = PatientSimulator(seed=42)
        patient = sim.generate_patient('BT21', '心内科')

        for event in patient.events:
            assert event.dept_name == '心内科'

    def test_surgical_vs_non_surgical_events(self):
        """测试手术vs非手术患者事件差异"""
        sim = PatientSimulator(seed=42)

        # 手术患者
        surgical = sim.generate_patient('KT21')  # 髋关节置换
        surgical_types = [e.event_type for e in surgical.events]

        # 非手术患者
        non_surgical = sim.generate_patient('BT31')  # 心力衰竭
        non_surgical_types = [e.event_type for e in non_surgical.events]

        # 手术患者应该有手术事件
        assert EventType.SURGERY in surgical_types


class TestOverrunRate:
    """超期率测试"""

    def test_default_overrun_rate_approximately_30_percent(self):
        """测试默认超期率约30%"""
        # 模拟器内部的标杆天数映射（与 generate_patient 方法一致）
        internal_benchmark_map = {
            'BT11': 14, 'BT21': 8, 'BT23': 6, 'BT31': 10, 'BT41': 7,
            'FT13': 9, 'FT21': 10, 'FT31': 7, 'FT41': 9,
            'GT11': 12, 'GT21': 13, 'GT31': 6, 'GT41': 5,
            'HT11': 6, 'HT21': 12, 'HT31': 14,
            'JT21': 10, 'JT31': 6, 'JT41': 7,
            'KT11': 14, 'KT21': 15, 'KT31': 16, 'KT41': 10,
            'LT11': 8, 'LT21': 7, 'LT31': 6,
            'MT11': 12, 'MT21': 8, 'MT31': 5,
            'NT11': 16, 'NT21': 10, 'NT31': 18,
            'OT11': 14, 'OT21': 16,
            'PT11': 12, 'PT21': 7, 'PT31': 8,
            'QT11': 12, 'QT21': 10,
            'RT11': 30, 'RT21': 21, 'RT31': 25,
            'ST11': 11, 'ST21': 14,
            'UT11': 7, 'UT21': 12, 'UT31': 8,
            'VT11': 3, 'VT21': 4, 'VT31': 5,
        }

        sim = PatientSimulator(seed=42)
        patients = sim.generate_population(100)

        overrun_count = 0
        for p in patients:
            benchmark_days = internal_benchmark_map.get(p.drg_code, 10)
            days = p.get_days_since_admission()
            if days > benchmark_days:
                overrun_count += 1

        overrun_rate = overrun_count / len(patients)
        # 允许一定误差（15%-45%，考虑随机性和内部标杆映射）
        assert 0.15 <= overrun_rate <= 0.45


if __name__ == '__main__':
    pytest.main([__file__, '-v'])