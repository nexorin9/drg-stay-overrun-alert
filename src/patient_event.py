"""患者住院事件数据模型"""

from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional, Dict
import csv
import os
from datetime import datetime, date


class EventType(Enum):
    """事件类型枚举"""
    ADMISSION = "入院"           # 入院
    ORDER = "医嘱"              # 医嘱下达
    EXAM = "检查"               # 检查（检验、影像等）
    SURGERY = "手术"            # 手术
    CONSULTATION = "会诊"        # 会诊
    MEDICATION = "用药"          # 用药
    TRANSFER = "转科"           # 转科
    DISCHARGE = "出院"          # 出院


@dataclass
class PatientEvent:
    """患者住院事件"""
    event_id: str                    # 事件唯一标识
    patient_id: str                   # 患者ID
    event_type: EventType            # 事件类型
    event_time: datetime             # 事件时间
    drg_code: str                    # DRG代码
    dept_name: str                   # 当前科室
    description: str                 # 事件描述
    cost: float = 0.0               # 事件费用
    is_milestone: bool = False       # 是否为关键里程碑事件


@dataclass
class Patient:
    """患者模型"""
    patient_id: str                           # 患者ID
    name: str                                 # 患者姓名
    admission_date: datetime                   # 入院日期
    drg_code: str                             # DRG代码
    drg_name: str                             # DRG名称
    dept_name: str                            # 主治科室
    events: List[PatientEvent] = field(default_factory=list)  # 事件列表
    expected_discharge: Optional[datetime] = None  # 预期出院日期
    actual_discharge: Optional[datetime] = None    # 实际出院日期

    def get_event_timeline(self) -> List[PatientEvent]:
        """返回患者事件时间线（按时间排序）"""
        return sorted(self.events, key=lambda e: e.event_time)

    def get_days_since_admission(self, reference_date: datetime = None) -> int:
        """计算住院天数（截至 reference_date，默认当前时间）"""
        if reference_date is None:
            reference_date = datetime.now()

        # 计算天数差异
        delta = reference_date - self.admission_date
        return delta.days


class PatientEventRepository:
    """患者事件仓库 - 从CSV批量加载患者事件"""

    def __init__(self, csv_path: str):
        self.csv_path = csv_path
        self._patients: Dict[str, Patient] = {}
        self._load()

    def _load(self) -> None:
        """从CSV文件加载患者事件数据"""
        if not os.path.exists(self.csv_path):
            raise FileNotFoundError(f"患者事件数据文件不存在: {self.csv_path}")

        # 按患者ID分组的事件
        patient_events: Dict[str, List[PatientEvent]] = {}
        patient_info: Dict[str, Dict] = {}

        with open(self.csv_path, mode='r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                patient_id = row['patient_id'].strip()

                # 解析事件类型
                event_type_str = row['event_type'].strip()
                try:
                    event_type = EventType(event_type_str)
                except ValueError:
                    # 如果无法解析，使用 ORDER 作为默认值
                    event_type = EventType.ORDER

                # 解析事件时间
                event_time_str = row['event_time'].strip()
                event_time = datetime.strptime(event_time_str, '%Y-%m-%d %H:%M:%S')

                # 解析费用
                cost = float(row['cost']) if row['cost'] else 0.0

                # 解析里程碑标记
                is_milestone = row.get('is_milestone', '').strip().lower() in ('true', '1', 'yes')

                event = PatientEvent(
                    event_id=row['event_id'].strip(),
                    patient_id=patient_id,
                    event_type=event_type,
                    event_time=event_time,
                    drg_code=row['drg_code'].strip(),
                    dept_name=row['dept_name'].strip(),
                    description=row['description'].strip(),
                    cost=cost,
                    is_milestone=is_milestone
                )

                if patient_id not in patient_events:
                    patient_events[patient_id] = []
                patient_events[patient_id].append(event)

                # 保存患者基础信息（从第一条事件获取）
                if patient_id not in patient_info:
                    patient_info[patient_id] = {
                        'name': row.get('patient_name', f'患者{patient_id}').strip(),
                        'admission_date': event_time,
                        'drg_code': row['drg_code'].strip(),
                        'drg_name': row.get('drg_name', '').strip(),
                        'dept_name': row['dept_name'].strip(),
                    }

        # 构建患者对象
        for patient_id, events in patient_events.items():
            info = patient_info[patient_id]
            patient = Patient(
                patient_id=patient_id,
                name=info['name'],
                admission_date=info['admission_date'],
                drg_code=info['drg_code'],
                drg_name=info['drg_name'],
                dept_name=info['dept_name'],
                events=events
            )
            self._patients[patient_id] = patient

    def get_patient(self, patient_id: str) -> Optional[Patient]:
        """获取指定患者"""
        return self._patients.get(patient_id)

    def get_all_patients(self) -> List[Patient]:
        """获取所有患者列表"""
        return list(self._patients.values())

    def get_patients_by_dept(self, dept_name: str) -> List[Patient]:
        """按科室筛选患者"""
        return [p for p in self._patients.values() if p.dept_name == dept_name]

    def get_patients_by_drg(self, drg_code: str) -> List[Patient]:
        """按DRG筛选患者"""
        return [p for p in self._patients.values() if p.drg_code == drg_code]

    def get_active_patients(self, reference_date: datetime = None) -> List[Patient]:
        """获取在院患者（未出院）"""
        if reference_date is None:
            reference_date = datetime.now()
        return [p for p in self._patients.values()
                if p.actual_discharge is None or p.actual_discharge > reference_date]
