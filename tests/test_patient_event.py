"""患者事件数据模型单元测试"""

import pytest
from datetime import datetime, timedelta
import csv
import os
import tempfile

from src.patient_event import (
    EventType, PatientEvent, Patient, PatientEventRepository
)


class TestEventType:
    """EventType 枚举测试"""

    def test_event_type_values(self):
        """测试事件类型枚举值"""
        assert EventType.ADMISSION.value == "入院"
        assert EventType.ORDER.value == "医嘱"
        assert EventType.EXAM.value == "检查"
        assert EventType.SURGERY.value == "手术"
        assert EventType.CONSULTATION.value == "会诊"
        assert EventType.MEDICATION.value == "用药"
        assert EventType.TRANSFER.value == "转科"
        assert EventType.DISCHARGE.value == "出院"


class TestPatientEvent:
    """PatientEvent 数据类测试"""

    def test_patient_event_creation(self):
        """测试创建患者事件"""
        event_time = datetime(2026, 3, 1, 10, 0, 0)
        event = PatientEvent(
            event_id="E001",
            patient_id="P001",
            event_type=EventType.ADMISSION,
            event_time=event_time,
            drg_code="F11",
            dept_name="心内科",
            description="患者入院",
            cost=500.0,
            is_milestone=True
        )

        assert event.event_id == "E001"
        assert event.patient_id == "P001"
        assert event.event_type == EventType.ADMISSION
        assert event.event_time == event_time
        assert event.drg_code == "F11"
        assert event.dept_name == "心内科"
        assert event.description == "患者入院"
        assert event.cost == 500.0
        assert event.is_milestone is True

    def test_patient_event_defaults(self):
        """测试患者事件默认值"""
        event_time = datetime(2026, 3, 1, 10, 0, 0)
        event = PatientEvent(
            event_id="E001",
            patient_id="P001",
            event_type=EventType.ORDER,
            event_time=event_time,
            drg_code="F11",
            dept_name="心内科",
            description="医嘱下达"
        )

        assert event.cost == 0.0
        assert event.is_milestone is False


class TestPatient:
    """Patient 数据类测试"""

    def test_patient_creation(self):
        """测试创建患者"""
        admission_date = datetime(2026, 3, 1, 10, 0, 0)
        patient = Patient(
            patient_id="P001",
            name="张三",
            admission_date=admission_date,
            drg_code="F11",
            drg_name="急性心肌梗死",
            dept_name="心内科"
        )

        assert patient.patient_id == "P001"
        assert patient.name == "张三"
        assert patient.admission_date == admission_date
        assert patient.drg_code == "F11"
        assert patient.drg_name == "急性心肌梗死"
        assert patient.dept_name == "心内科"
        assert patient.events == []
        assert patient.expected_discharge is None
        assert patient.actual_discharge is None

    def test_get_event_timeline(self):
        """测试获取事件时间线（按时间排序）"""
        admission_date = datetime(2026, 3, 1, 10, 0, 0)
        patient = Patient(
            patient_id="P001",
            name="张三",
            admission_date=admission_date,
            drg_code="F11",
            drg_name="急性心肌梗死",
            dept_name="心内科"
        )

        # 添加乱序事件
        event1 = PatientEvent(
            event_id="E003", patient_id="P001", event_type=EventType.EXAM,
            event_time=datetime(2026, 3, 3, 8, 0, 0),
            drg_code="F11", dept_name="心内科", description="超声检查"
        )
        event2 = PatientEvent(
            event_id="E001", patient_id="P001", event_type=EventType.ADMISSION,
            event_time=datetime(2026, 3, 1, 10, 0, 0),
            drg_code="F11", dept_name="心内科", description="入院"
        )
        event3 = PatientEvent(
            event_id="E002", patient_id="P001", event_type=EventType.ORDER,
            event_time=datetime(2026, 3, 2, 9, 0, 0),
            drg_code="F11", dept_name="心内科", description="医嘱"
        )

        patient.events = [event1, event2, event3]

        timeline = patient.get_event_timeline()
        assert len(timeline) == 3
        assert timeline[0].event_id == "E001"  # 入院最早
        assert timeline[1].event_id == "E002"  # 医嘱次之
        assert timeline[2].event_id == "E003"  # 检查最后

    def test_get_days_since_admission(self):
        """测试计算住院天数"""
        admission_date = datetime(2026, 3, 1, 10, 0, 0)
        patient = Patient(
            patient_id="P001",
            name="张三",
            admission_date=admission_date,
            drg_code="F11",
            drg_name="急性心肌梗死",
            dept_name="心内科"
        )

        # 3月5日计算，住院4天
        reference_date = datetime(2026, 3, 5, 10, 0, 0)
        days = patient.get_days_since_admission(reference_date)
        assert days == 4

        # 默认参考日期（当前）应该能正常计算
        days_default = patient.get_days_since_admission()
        assert days_default >= 0


class TestPatientEventRepository:
    """PatientEventRepository 测试"""

    def _create_test_csv(self, rows):
        """创建临时CSV文件"""
        fd, path = tempfile.mkstemp(suffix='.csv')
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            fieldnames = ['event_id', 'patient_id', 'event_type', 'event_time',
                          'drg_code', 'drg_name', 'dept_name', 'description',
                          'cost', 'is_milestone', 'patient_name']
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        return path

    def test_load_from_csv(self):
        """测试从CSV加载数据"""
        rows = [
            {
                'event_id': 'E001', 'patient_id': 'P001',
                'event_type': '入院', 'event_time': '2026-03-01 10:00:00',
                'drg_code': 'F11', 'drg_name': '急性心肌梗死',
                'dept_name': '心内科', 'description': '入院',
                'cost': '500', 'is_milestone': 'true', 'patient_name': '张三'
            },
            {
                'event_id': 'E002', 'patient_id': 'P001',
                'event_type': '检查', 'event_time': '2026-03-02 08:00:00',
                'drg_code': 'F11', 'drg_name': '急性心肌梗死',
                'dept_name': '心内科', 'description': '心电图检查',
                'cost': '200', 'is_milestone': 'false', 'patient_name': '张三'
            }
        ]
        csv_path = self._create_test_csv(rows)

        try:
            repo = PatientEventRepository(csv_path)
            patient = repo.get_patient('P001')

            assert patient is not None
            assert patient.patient_id == 'P001'
            assert patient.name == '张三'
            assert patient.drg_code == 'F11'
            assert len(patient.events) == 2
        finally:
            os.unlink(csv_path)

    def test_get_all_patients(self):
        """测试获取所有患者"""
        rows = [
            {
                'event_id': 'E001', 'patient_id': 'P001',
                'event_type': '入院', 'event_time': '2026-03-01 10:00:00',
                'drg_code': 'F11', 'drg_name': '急性心肌梗死',
                'dept_name': '心内科', 'description': '入院',
                'cost': '500', 'is_milestone': 'true', 'patient_name': '张三'
            },
            {
                'event_id': 'E003', 'patient_id': 'P002',
                'event_type': '入院', 'event_time': '2026-03-02 10:00:00',
                'drg_code': 'G15', 'drg_name': '肺炎',
                'dept_name': '呼吸内科', 'description': '入院',
                'cost': '400', 'is_milestone': 'true', 'patient_name': '李四'
            }
        ]
        csv_path = self._create_test_csv(rows)

        try:
            repo = PatientEventRepository(csv_path)
            patients = repo.get_all_patients()

            assert len(patients) == 2
            patient_ids = [p.patient_id for p in patients]
            assert 'P001' in patient_ids
            assert 'P002' in patient_ids
        finally:
            os.unlink(csv_path)

    def test_get_patients_by_dept(self):
        """测试按科室筛选患者"""
        rows = [
            {
                'event_id': 'E001', 'patient_id': 'P001',
                'event_type': '入院', 'event_time': '2026-03-01 10:00:00',
                'drg_code': 'F11', 'drg_name': '急性心肌梗死',
                'dept_name': '心内科', 'description': '入院',
                'cost': '500', 'is_milestone': 'true', 'patient_name': '张三'
            },
            {
                'event_id': 'E003', 'patient_id': 'P002',
                'event_type': '入院', 'event_time': '2026-03-02 10:00:00',
                'drg_code': 'G15', 'drg_name': '肺炎',
                'dept_name': '呼吸内科', 'description': '入院',
                'cost': '400', 'is_milestone': 'true', 'patient_name': '李四'
            }
        ]
        csv_path = self._create_test_csv(rows)

        try:
            repo = PatientEventRepository(csv_path)
            cardio_patients = repo.get_patients_by_dept('心内科')

            assert len(cardio_patients) == 1
            assert cardio_patients[0].patient_id == 'P001'
        finally:
            os.unlink(csv_path)

    def test_get_patients_by_drg(self):
        """测试按DRG筛选患者"""
        rows = [
            {
                'event_id': 'E001', 'patient_id': 'P001',
                'event_type': '入院', 'event_time': '2026-03-01 10:00:00',
                'drg_code': 'F11', 'drg_name': '急性心肌梗死',
                'dept_name': '心内科', 'description': '入院',
                'cost': '500', 'is_milestone': 'true', 'patient_name': '张三'
            },
            {
                'event_id': 'E003', 'patient_id': 'P002',
                'event_type': '入院', 'event_time': '2026-03-02 10:00:00',
                'drg_code': 'G15', 'drg_name': '肺炎',
                'dept_name': '呼吸内科', 'description': '入院',
                'cost': '400', 'is_milestone': 'true', 'patient_name': '李四'
            }
        ]
        csv_path = self._create_test_csv(rows)

        try:
            repo = PatientEventRepository(csv_path)
            f11_patients = repo.get_patients_by_drg('F11')

            assert len(f11_patients) == 1
            assert f11_patients[0].patient_id == 'P001'
        finally:
            os.unlink(csv_path)

    def test_file_not_found(self):
        """测试文件不存在时抛出异常"""
        with pytest.raises(FileNotFoundError):
            PatientEventRepository('/nonexistent/path/patient_events.csv')


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
